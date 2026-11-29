"""DVC pipeline stage: raw observations -> model-ready feature table.

Run
---
    python -m src.features.build_features
    python -m src.features.build_features --sample-cities 10   # fast dev loop
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.config import DATA_CFG, MODEL_CFG, resolve
from src.data.cities import load_cities
from src.features.preprocessing import (
    drop_rows_without_history,
    engineer_features,
    feature_columns,
)

log = logging.getLogger(__name__)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the feature table")
    ap.add_argument("--input", default=DATA_CFG["paths"]["raw_combined"])
    ap.add_argument("--output", default=DATA_CFG["paths"]["processed"])
    ap.add_argument(
        "--sample-cities",
        type=int,
        help="only use N cities (fast iteration during development)",
    )
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    src = resolve(args.input)
    log.info("Reading %s", src)
    raw = pd.read_parquet(src)
    cities = load_cities()

    if args.sample_cities:
        keep = cities.nlargest(args.sample_cities, "population")["city_id"].tolist()
        raw = raw[raw["city_id"].isin(keep)]
        log.info("Sampling %d cities", len(keep))

    log.info("Raw: %d rows, %d cities", len(raw), raw.city_id.nunique())

    horizons = list(MODEL_CFG["horizons"])
    target = MODEL_CFG["target"]

    # Engineer once, then stream one horizon at a time.
    #
    # Building the whole table in memory holds four copies of the
    # engineered frame plus the concatenated result — five times a
    # table that is already gigabytes, which does not fit on a laptop
    # once the dataset covers every city. Staging the engineered frame
    # to disk and re-reading it per horizon caps peak memory at roughly
    # one copy, at the cost of a few seconds of I/O per horizon.
    base = engineer_features(raw, cities=cities, target=target)
    del raw

    stage = resolve("data/interim/_feature_base.parquet")
    stage.parent.mkdir(parents=True, exist_ok=True)
    base.to_parquet(stage, index=False, compression="snappy")
    base_rows, base_cols = len(base), base.shape[1]
    del base
    log.info(
        "Staged engineered base: %d rows x %d cols -> %s", base_rows, base_cols, stage
    )

    out = resolve(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    writer = None
    cols: list[str] = []
    total_rows = 0
    try:
        for h in horizons:
            part = pd.read_parquet(stage)
            part["horizon"] = np.int16(h)
            part["y"] = (
                part.groupby("city_id", sort=False)[target].shift(-h).astype("float32")
            )
            part["valid_time"] = part["timestamp"] + pd.to_timedelta(h, unit="h")
            part = part.dropna(subset=["y"])
            part = drop_rows_without_history(part, target=target)

            if not cols:
                cols = feature_columns(part)
            table = pa.Table.from_pandas(part, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(out, table.schema, compression="snappy")
            writer.write_table(table)
            total_rows += len(part)
            log.info(
                "horizon %sh -> %d rows (running total %d)", h, len(part), total_rows
            )
            del part, table
    finally:
        if writer is not None:
            writer.close()
        stage.unlink(missing_ok=True)

    log.info(
        "Features: %d rows x %d model columns -> %s (%.1f MB)",
        total_rows,
        len(cols),
        out,
        out.stat().st_size / 1e6,
    )

    # Summary statistics are read back one column at a time so the
    # whole table never has to be in memory again.
    stats = pd.read_parquet(out, columns=["y"])["y"]
    meta = pd.read_parquet(out, columns=["city_id", "timestamp"])
    features_rows, features_cities = total_rows, meta["city_id"].nunique()
    t_min, t_max = meta["timestamp"].min(), meta["timestamp"].max()
    del meta

    # Machine-readable summary for DVC metrics and the report.
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "rows": int(features_rows),
        "cities": int(features_cities),
        "n_model_features": len(cols),
        "horizons": horizons,
        "time_range": {"start": str(t_min), "end": str(t_max)},
        "target_stats": {
            "mean": round(float(stats.mean()), 3),
            "std": round(float(stats.std()), 3),
            "p50": round(float(stats.quantile(0.5)), 3),
            "p95": round(float(stats.quantile(0.95)), 3),
            "max": round(float(stats.max()), 3),
        },
        "feature_names": cols,
    }
    report = resolve("reports/feature_summary.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"\nFeature table: {features_rows:,} rows x {len(cols)} model features")
    print(f"Cities : {features_cities}")
    print(f"Range  : {t_min} -> {t_max}")
    print(f"Target y: mean={stats.mean():.1f} p95={stats.quantile(0.95):.1f}")
    print(f"\nSummary -> {report}")


if __name__ == "__main__":
    main()
