"""Shared training harness.

Every member's training script calls `run_training()` with their own
model factory. The data loading, splitting, evaluation, MLflow logging
and artifact generation are therefore IDENTICAL across all three
members — which is exactly what makes the comparison table valid.

A member only writes:
    * which estimator to build
    * which hyperparameters to vary
"""

from __future__ import annotations

import gc
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import joblib
import mlflow
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.config import (
    DATA_CFG,
    MODEL_CFG,
    PROJECT_ROOT,
    resolve,
    settings,
    split_dates,
)
from src.features.preprocessing import feature_columns
from src.features.splits import describe_splits
from src.models import plots
from src.models.evaluate import (
    check_quality_gate,
    evaluate_model,
    metrics_by_group,
    summarise,
)
from src.models.tracking import (
    log_artifact_if_exists,
    log_metrics_safe,
    log_params_safe,
    start_run,
    verify_required_metrics,
)

log = logging.getLogger(__name__)


class Estimator(Protocol):
    def fit(self, X, y, **kwargs) -> Any: ...
    def predict(self, X) -> np.ndarray: ...


ModelFactory = Callable[[dict[str, Any]], Estimator]


def _arrow_to_pandas(table: pa.Table) -> pd.DataFrame:
    """Convert an Arrow table to pandas without doubling the memory.

    `categories` keeps the string columns (city_id, city_name,
    province, data_source) dictionary-encoded instead of one Python
    string object per row, and `self_destruct` lets Arrow release each
    column's buffer as it is converted rather than holding the whole
    table alongside the finished DataFrame.

    Measured on the 11.3 M-row table: 8.4 GB the plain way, 4.5 GB this
    way, with every column kept.
    """
    categories = [
        name
        for name, dtype in zip(table.schema.names, table.schema.types, strict=True)
        if pa.types.is_string(dtype) or pa.types.is_large_string(dtype)
    ]
    return table.to_pandas(categories=categories, split_blocks=True, self_destruct=True)


def load_feature_table(path: str | Path | None = None) -> pd.DataFrame:
    p = resolve(path or DATA_CFG["paths"]["processed"])
    if not p.exists():
        raise FileNotFoundError(
            f"Feature table not found: {p}\n"
            "Run:  python -m src.features.build_features\n"
            "(or:  dvc repro features)"
        )
    log.info("Loading %s", p)
    # Read through Arrow rather than pd.read_parquet so the string
    # columns land as categories and the Arrow buffers are released as
    # the conversion proceeds.
    #
    # Plain pd.read_parquet materialises city_id, city_name, province
    # and data_source as Python object columns -- one pointer and one
    # string object per row, for tens of millions of rows -- and holds
    # the whole Arrow table alongside the finished DataFrame. Measured
    # on the 11.3M-row table: 8.4 GB that way, 4.5 GB this way, with
    # every column kept. On a 16 GB laptop that is the difference
    # between training and swapping.
    table = pq.read_table(p)
    df = _arrow_to_pandas(table)
    del table
    log.info("Loaded %d rows x %d columns", len(df), df.shape[1])
    return df


def _to_utc(stamp: str) -> pd.Timestamp:
    ts = pd.Timestamp(stamp)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts


def split_boundaries() -> tuple[pd.Timestamp, pd.Timestamp]:
    """The two split instants, from the one config every member reads."""
    train_end, val_end = split_dates()
    t_end, v_end = _to_utc(train_end), _to_utc(val_end)
    if t_end >= v_end:
        raise ValueError(f"train_end ({t_end}) must be before val_end ({v_end})")
    return t_end, v_end


def load_split(
    which: str,
    path: str | Path | None = None,
    columns: list[str] | None = None,
) -> pd.DataFrame:
    """Read one chronological split straight out of the Parquet file.

    The obvious implementation loads the whole feature table and then
    masks it three ways, which is what `chrono_split` does and what
    this harness used to do. That costs twice the table: the full frame
    stays referenced while train, val and test are each built from it,
    and the three of them together come to the same size again.

    At 16.3 M rows x 100 float32 features the table is ~6.5 GB, so the
    masking approach peaks near 13 GB and fails outright on a 16 GB
    machine -- before XGBoost has allocated anything of its own.
    Pushing the time window down into the Parquet read means the rows
    outside the split are never materialised at all.

    The windows are bounded exactly as `chrono_split` defines them --
    train is `<= train_end`, val is `(train_end, val_end]`, test is
    `> val_end` -- so each split holds the same rows it held before, in
    the same file order.
    """
    t_end, v_end = split_boundaries()
    bounds = {
        "train": [("timestamp", "<=", t_end)],
        "val": [("timestamp", ">", t_end), ("timestamp", "<=", v_end)],
        "test": [("timestamp", ">", v_end)],
    }
    if which not in bounds:
        raise ValueError(f"unknown split {which!r}; expected one of {list(bounds)}")

    p = resolve(path or DATA_CFG["paths"]["processed"])
    if not p.exists():
        raise FileNotFoundError(
            f"Feature table not found: {p}\n"
            "Run:  python -m src.features.build_features\n"
            "(or:  dvc repro features)"
        )

    table = pq.read_table(p, columns=columns, filters=bounds[which])
    df = _arrow_to_pandas(table)
    del table
    if df.empty:
        raise ValueError(
            f"The {which!r} split is empty. Check the split dates in "
            "configs/model_params.yaml against your data's date range."
        )
    log.info("Loaded %s split: %d rows", which, len(df))
    return df.reset_index(drop=True)


def cast_features_float32(df: pd.DataFrame, feats: list[str]) -> None:
    """Make every model feature float32, in place.

    The feature table stores calendar fields and boolean flags as
    integers, which is right for storage but wrong for a dense fit.
    Selecting a mixed-dtype set of columns forces pandas to promote
    them to a single common type, and the only type that holds both
    int64 and float32 is float64 -- twice the memory. On the training
    split that is an 8 GB allocation where 4 GB would do, and it is
    what made scikit-learn's pipeline fail outright where XGBoost,
    which converts column by column internally, did not.

    No value changes. Every integer feature here is exactly
    representable in float32: the largest, population, peaks at
    11,126,285 against float32's exact-integer limit of 16,777,216,
    and all of its distinct values were checked to round-trip.
    """
    for col in feats:
        if df[col].dtype != np.float32:
            df[col] = df[col].astype(np.float32)


def is_sampled(sample_frac: float | None) -> bool:
    """True when a run saw only part of the feature table."""
    return bool(sample_frac is not None and 0 < sample_frac < 1)


def should_register(register: bool, sample_frac: float | None) -> bool:
    """Whether a run may become a registered deployment candidate.

    A model fitted on a fraction of the data is an experiment, not a
    release candidate, so it is never registered however good its score
    looks — its score is not even comparable with a full run's, because
    it was computed on a fraction of the test split.

    This matters because hyperparameter sweeps run sampled for speed.
    Left unguarded, one sweep registers dozens of versions and buries
    the genuine candidates among models that never saw the full dataset.
    The run is still logged to MLflow in full, so the sweep stays
    reviewable and comparable within itself.
    """
    return bool(register) and not is_sampled(sample_frac)


def run_training(
    *,
    model_family: str,
    build_model: ModelFactory,
    params: dict[str, Any],
    run_name: str | None = None,
    data_path: str | Path | None = None,
    supports_eval_set: bool = False,
    register: bool = True,
    sample_frac: float | None = None,
    save_local: bool = True,
    metrics_filename: str = "train_metrics.json",
) -> dict[str, float]:
    """Train one model, evaluate it and log everything to MLflow."""
    data_path = data_path or DATA_CFG["paths"]["processed"]

    sampled = is_sampled(sample_frac)
    if sampled and register:
        log.info("Sampled run — logging to MLflow but NOT registering")
    register = should_register(register, sample_frac)

    def take_sample(frame: pd.DataFrame) -> pd.DataFrame:
        """Thin a split for a sweep run; a full run is untouched."""
        if not sampled:
            return frame
        out = frame.sample(frac=sample_frac, random_state=MODEL_CFG["random_seed"])
        return out.sort_values(["city_id", "timestamp"]).reset_index(drop=True)

    train = take_sample(load_split("train", data_path))
    val = take_sample(load_split("val", data_path))
    feats = feature_columns(train)
    cast_features_float32(train, feats)
    cast_features_float32(val, feats)
    log.info("Training on %d features", len(feats))

    # The test split is described now but not read in full until the
    # fit has finished with the training data, so the two largest
    # frames never occupy memory at once. `describe_splits` needs only
    # these two columns.
    meta_columns = ["timestamp", "city_id"]
    test_meta = take_sample(load_split("test", data_path, columns=meta_columns))
    split_summary = describe_splits(train[meta_columns], val[meta_columns], test_meta)
    n_test_rows = len(test_meta)
    n_cities = int(
        pd.concat([train["city_id"], val["city_id"], test_meta["city_id"]]).nunique()
    )
    del test_meta
    gc.collect()

    run_name = run_name or f"{model_family}-{int(time.time())}"

    with start_run(run_name, model_family, data_path) as run:
        log_params_safe(params)
        log_params_safe(
            {
                "n_features": len(feats),
                "n_train_rows": len(train),
                "n_val_rows": len(val),
                "n_test_rows": n_test_rows,
                "n_cities": n_cities,
                "sample_frac": sample_frac or 1.0,
            }
        )
        # A tag, not just the param above, because this is a filter the
        # comparison has to apply. A sampled run carries the SAME
        # dataset_version as a full run -- it reads the same versioned
        # file -- but it is scored on a fraction of the test split, so
        # its MAE is not comparable with a full run's. Without this tag
        # a sweep would silently enter the champion ranking.
        mlflow.set_tag("sampled", str(sampled).lower())
        mlflow.log_dict(split_summary, "split_summary.json")
        mlflow.log_dict({"feature_names": feats}, "feature_names.json")

        model = build_model(params)

        # Select the feature matrix and drop the training frame before
        # fitting. `train[feats]` is a copy, so holding both means two
        # matrices resident -- 8 GB where 4 will do -- and the five
        # rows MLflow needs for the model signature are taken here so
        # nothing else refers to the split.
        x_train = train[feats]
        y_train = train["y"].to_numpy()
        signature_input = x_train.head(5).copy()
        del train
        gc.collect()

        log.info("Fitting %s ...", model_family)
        t0 = time.time()
        if supports_eval_set:
            model.fit(
                x_train,
                y_train,
                eval_set=[(val[feats], val["y"])],
                verbose=False,
            )
        else:
            model.fit(x_train, y_train)
        train_seconds = time.time() - t0
        log.info("Fitted in %.1fs", train_seconds)

        del x_train, y_train
        gc.collect()

        test = take_sample(load_split("test", data_path))
        cast_features_float32(test, feats)

        metrics, test_pred = evaluate_model(model, val, test, feats)
        metrics["train_seconds"] = train_seconds
        log_metrics_safe(metrics)

        missing = verify_required_metrics(metrics)
        if missing:
            log.warning(
                "Run is missing required metrics %s — it will not be "
                "comparable with other members' runs.",
                missing,
            )

        # ── Error breakdowns (required by the report) ──────────
        reports_dir = PROJECT_ROOT / "reports" / run_name
        reports_dir.mkdir(parents=True, exist_ok=True)

        breakdowns: dict[str, Any] = {}
        if "province" in test.columns:
            by_prov = metrics_by_group(test, test_pred, "province", top_n=20)
            breakdowns["by_province"] = by_prov.to_dict("index")
        test_month = test.assign(month=test["timestamp"].dt.month)
        by_month = metrics_by_group(test_month, test_pred, "month", top_n=12)
        breakdowns["by_month"] = {
            str(k): v for k, v in by_month.to_dict("index").items()
        }
        by_city = metrics_by_group(test, test_pred, "city_id", top_n=15)
        breakdowns["worst_cities"] = by_city.to_dict("index")
        mlflow.log_dict(breakdowns, "error_breakdown.json")

        # ── Plots ─────────────────────────────────────────────
        try:
            plots.residual_plot(
                test["y"],
                test_pred,
                reports_dir / "residuals.png",
                title=f"{model_family} — {run_name}",
            )
            plots.feature_importance_plot(
                model, feats, reports_dir / "feature_importance.png"
            )
            plots.horizon_error_plot(metrics, reports_dir / "horizon_error.png")
            busiest = test.city_id.value_counts().idxmax()
            plots.timeseries_plot(
                test, test_pred, busiest, reports_dir / "timeseries.png"
            )
            for png in reports_dir.glob("*.png"):
                log_artifact_if_exists(png, artifact_path="plots")
        except Exception as exc:
            log.warning("Plot generation failed: %s", exc)

        # ── Quality gate ──────────────────────────────────────
        passed, reasons = check_quality_gate(metrics)
        mlflow.set_tag("quality_gate", "pass" if passed else "fail")
        if reasons:
            mlflow.set_tag("quality_gate_reasons", " | ".join(reasons)[:480])

        # ── Model artifact ────────────────────────────────────
        try:
            flavour = _mlflow_flavour(model)
            kwargs: dict[str, Any] = {
                "artifact_path": "model",
                "input_example": signature_input,
            }
            # Only register models that passed the gate. A failing model
            # must never become a deployment candidate.
            if register and passed:
                kwargs["registered_model_name"] = MODEL_CFG["registry"]["model_name"]
            flavour(model, **kwargs)
        except Exception as exc:
            log.warning("MLflow model logging failed (%s); saving locally", exc)

        if save_local:
            local_dir = PROJECT_ROOT / "models" / "candidates" / run_name
            local_dir.mkdir(parents=True, exist_ok=True)
            joblib.dump(model, local_dir / "model.pkl")
            (local_dir / "metadata.json").write_text(
                json.dumps(
                    {
                        "run_name": run_name,
                        "run_id": run.info.run_id,
                        "model_family": model_family,
                        "member": settings.member,
                        "params": {k: str(v) for k, v in params.items()},
                        "metrics": metrics,
                        "feature_names": feats,
                        "quality_gate_passed": passed,
                        "quality_gate_reasons": reasons,
                        "target": MODEL_CFG["target"],
                        "horizons": MODEL_CFG["horizons"],
                    },
                    indent=2,
                    default=str,
                ),
                encoding="utf-8",
            )
            log.info("Local artifact -> %s", local_dir)

        # DVC reads this file for `dvc metrics show` and `metrics diff`.
        metrics_file = PROJECT_ROOT / "reports" / metrics_filename
        metrics_file.parent.mkdir(parents=True, exist_ok=True)
        metrics_file.write_text(
            json.dumps(
                {
                    **{k: round(float(v), 5) for k, v in metrics.items()},
                    "model_family": model_family,
                    "member": settings.member,
                    "run_name": run_name,
                    "quality_gate_passed": passed,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        print(summarise(metrics))
        print(f"  Quality gate : {'PASS' if passed else 'FAIL'}")
        for r in reasons:
            print(f"    - {r}")
        print(f"  MLflow run   : {run.info.run_id}")
        print(f"  Member       : {settings.member}")

        return metrics


def _mlflow_flavour(model) -> Callable:
    """Pick the right MLflow flavour so the model reloads correctly."""
    mod = type(model).__module__
    if mod.startswith("xgboost"):
        import mlflow.xgboost

        return mlflow.xgboost.log_model
    if mod.startswith("lightgbm"):
        import mlflow.lightgbm

        return mlflow.lightgbm.log_model
    import mlflow.sklearn

    return mlflow.sklearn.log_model


__all__ = [
    "ModelFactory",
    "cast_features_float32",
    "load_feature_table",
    "load_split",
    "run_training",
    "split_boundaries",
]
