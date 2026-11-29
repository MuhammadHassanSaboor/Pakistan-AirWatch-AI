"""Baseline models — owned by IFRAZ.

Run these FIRST, before anybody trains a gradient-boosted model.
Nothing else in the project means anything until these numbers exist:
"MAE = 12" is meaningless; "MAE = 12 versus persistence at 18.9" is a
result.

Models here
-----------
persistence     : tomorrow equals the last observed value
seasonal_naive  : the same hour yesterday
rolling_mean    : the mean of the last 24 hours
ridge           : linear regression with L2 regularisation
decision_tree   : a single shallow tree

Run
---
    python -m src.models.train_baselines --all
    python -m src.models.train_baselines --model ridge --alpha 10
"""

from __future__ import annotations

import argparse
import logging
import time
from typing import Any

import mlflow
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor

from src.config import MODEL_CFG
from src.models.evaluate import (
    BASELINES,
    check_quality_gate,
    metrics_by_horizon,
    regression_metrics,
    summarise,
)
from src.models.tracking import log_metrics_safe, log_params_safe, start_run
from src.models.train_base import load_split, run_training

log = logging.getLogger(__name__)

MEMBER_DEFAULT = "ifraz"


# ──────────────────────────────────────────────────────────────
# Rule-based baselines (no fitting required)
# ──────────────────────────────────────────────────────────────
def run_rule_baseline(method: str) -> dict[str, float]:
    """Evaluate a formula-based baseline and log it to MLflow."""
    if method not in BASELINES:
        raise ValueError(f"Unknown baseline '{method}'. Options: {list(BASELINES)}")

    # A rule-based baseline is only ever evaluated, never fitted, so
    # the training split is not read at all. Loading the whole feature
    # table and discarding two thirds of it costs several GB for
    # nothing.
    val = load_split("val")
    test = load_split("test")

    with start_run(f"baseline-{method}", "baseline") as run:
        log_params_safe({"method": method, "trainable": False})

        t0 = time.time()
        val_pred = np.clip(BASELINES[method](val), 0, None)
        test_pred = np.clip(BASELINES[method](test), 0, None)
        elapsed = time.time() - t0

        # The persistence baseline is the reference every model is
        # measured against, so it is the comparison point here too.
        ref_pred = np.clip(BASELINES["persistence"](test), 0, None)
        ref_mae = float(np.mean(np.abs(test["y"].to_numpy() - ref_pred)))

        metrics: dict[str, float] = {}
        metrics.update(regression_metrics(val["y"], val_pred, prefix="val_"))
        metrics.update(regression_metrics(test["y"], test_pred, prefix="test_"))
        metrics.update(metrics_by_horizon(test, test_pred))
        metrics["baseline_mae"] = ref_mae
        metrics["improvement_pct"] = (
            100.0 * (ref_mae - metrics["test_mae"]) / ref_mae if ref_mae else 0.0
        )
        metrics["train_seconds"] = elapsed

        log_metrics_safe(metrics)
        passed, reasons = check_quality_gate(metrics)
        mlflow.set_tag("quality_gate", "pass" if passed else "fail")
        mlflow.set_tag("is_reference_baseline", str(method == "persistence").lower())

        print(summarise(metrics))
        print(f"  Baseline     : {method}")
        print(f"  MLflow run   : {run.info.run_id}")
        return metrics


# ──────────────────────────────────────────────────────────────
# Trainable baselines
# ──────────────────────────────────────────────────────────────
class ColumnMedianImputer(BaseEstimator, TransformerMixin):
    """Median imputation that works one column at a time.

    A drop-in replacement for ``SimpleImputer(strategy="median")``,
    which cannot fit a table this size. scikit-learn computes the
    medians by wrapping the whole matrix in a ``numpy.ma`` masked
    array: that allocates a full copy of the data, a one-byte mask per
    cell, and then sort workspace on top. On the 10.7 M x 100 training
    split those three come to well over 9 GB and the fit dies in
    ``numpy.ma.median`` before the model is reached -- which is exactly
    where ridge and the decision tree were failing.

    Taking the columns one at a time needs one column of workspace
    (~43 MB here) instead of several copies of the table. The result is
    identical: scikit-learn's masked median over a column equals
    ``numpy.nanmedian`` of it, and that equality is asserted against
    the real implementation in the tests.

    Only columns that actually contain NaN are written to, so the 93 of
    100 features with none are left completely untouched.
    """

    def fit(self, X, y=None):
        frame = X if isinstance(X, pd.DataFrame) else pd.DataFrame(X)
        self.feature_names_in_ = np.asarray(frame.columns, dtype=object)
        self.n_features_in_ = frame.shape[1]
        statistics = np.empty(frame.shape[1], dtype=np.float64)
        for i in range(frame.shape[1]):
            statistics[i] = np.nanmedian(frame.iloc[:, i].to_numpy())
        self.statistics_ = statistics
        return self

    def transform(self, X):
        """Fill the gaps in place, like ``SimpleImputer(copy=False)``.

        Returning a filled copy would allocate a second full matrix --
        4 GB on the training split -- which is the very thing this
        class exists to avoid. The caller is the training harness,
        which discards the matrix straight after the fit.
        """
        frame = X if isinstance(X, pd.DataFrame) else pd.DataFrame(X)
        if frame.shape[1] != self.n_features_in_:
            raise ValueError(
                f"expected {self.n_features_in_} columns, got {frame.shape[1]}"
            )
        for i in range(frame.shape[1]):
            column = frame.iloc[:, i]
            if column.isna().any():
                frame.iloc[:, i] = column.fillna(self.statistics_[i]).astype(
                    column.dtype
                )
        return frame


def build_ridge(params: dict[str, Any]):
    """Linear model. Needs imputation + scaling; trees do not."""
    # copy=False throughout. Each step would otherwise allocate
    # another full copy of the training matrix, which at 10.7 M rows x
    # 100 float32 features is 4 GB a time -- three copies for a model
    # that exists only to be beaten.
    return Pipeline(
        [
            ("impute", ColumnMedianImputer()),
            ("scale", StandardScaler(copy=False)),
            (
                "model",
                Ridge(
                    alpha=params.get("alpha", 1.0),
                    random_state=None,
                    copy_X=False,
                ),
            ),
        ]
    )


def build_tree(params: dict[str, Any]):
    return Pipeline(
        [
            ("impute", ColumnMedianImputer()),
            (
                "model",
                DecisionTreeRegressor(
                    max_depth=params.get("max_depth", 12),
                    min_samples_leaf=params.get("min_samples_leaf", 50),
                    random_state=MODEL_CFG["random_seed"],
                ),
            ),
        ]
    )


def build_mean(params: dict[str, Any]):
    return Pipeline(
        [
            ("impute", ColumnMedianImputer()),
            ("model", DummyRegressor(strategy="mean")),
        ]
    )


TRAINABLE = {
    "ridge": (build_ridge, {"alpha": 1.0}),
    "decision_tree": (build_tree, {"max_depth": 12, "min_samples_leaf": 50}),
    "global_mean": (build_mean, {}),
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Train baseline models (Ifraz)")
    ap.add_argument(
        "--model",
        choices=[*BASELINES.keys(), *TRAINABLE.keys()],
        help="which baseline to run",
    )
    ap.add_argument("--all", action="store_true", help="run every baseline")
    ap.add_argument("--alpha", type=float, default=1.0, help="ridge alpha")
    ap.add_argument("--max-depth", type=int, default=12)
    ap.add_argument("--sample-frac", type=float)
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.all:
        for method in BASELINES:
            log.info("=== rule baseline: %s ===", method)
            run_rule_baseline(method)
        for name, (factory, defaults) in TRAINABLE.items():
            log.info("=== trainable baseline: %s ===", name)
            run_training(
                model_family=name,
                build_model=factory,
                params=defaults,
                run_name=f"baseline-{name}",
                sample_frac=args.sample_frac,
                register=False,  # baselines are never deployment candidates
            )
        return

    if not args.model:
        ap.error("pass --model NAME or --all")

    if args.model in BASELINES:
        run_rule_baseline(args.model)
    else:
        factory, defaults = TRAINABLE[args.model]
        params = {**defaults}
        if args.model == "ridge":
            params["alpha"] = args.alpha
        if args.model == "decision_tree":
            params["max_depth"] = args.max_depth
        run_training(
            model_family=args.model,
            build_model=factory,
            params=params,
            run_name=f"baseline-{args.model}-{args.alpha if args.model == 'ridge' else args.max_depth}",
            sample_frac=args.sample_frac,
            register=False,
        )


if __name__ == "__main__":
    main()
