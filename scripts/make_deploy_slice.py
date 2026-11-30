"""Cut the raw dataset down to the slice the deployed API actually reads.

    python -m scripts.make_deploy_slice --out /tmp/airquality_hourly.parquet

The API never reads the whole raw table. Its only use of it is
`LiveFeatureStore._load_historical(days=10)` in
`src/serving/live_features.py`: the fallback the dashboard falls back
to when the free Open-Meteo quota is exhausted, which on a free tier is
routine rather than exceptional.

Shipping all 37,848 hours to serve ten days of them costs twice. Once
on the upload -- 89 MB over a home connection to a server on the other
side of the world, which is slow enough that the transfer gets dropped
and restarted. And again at runtime, because `_load_historical` calls
`pd.read_parquet` on the whole file before filtering, so every fallback
load briefly expands the entire history in memory on a 2 GB instance.

The slice this writes is around 2 MB and keeps every city and every
column, so the fallback behaves identically. The default window is 45
days, a deliberate margin over the 10 the code asks for, so that a
server left running for a few weeks without a refresh still has more
history than it needs.

This is a deployment convenience, not a data step: the full table stays
in DVC and on the training machine, and nothing in the pipeline reads
what this writes. Re-run it whenever you refresh the model on the
server.
"""

from __future__ import annotations

import argparse
import pathlib

import pandas as pd

from src.config import DATA_CFG, resolve

DEFAULT_DAYS = 45


def build_slice(days: int = DEFAULT_DAYS) -> pd.DataFrame:
    src = resolve(DATA_CFG["paths"]["raw_combined"])
    if not src.exists():
        raise FileNotFoundError(
            f"No raw dataset at {src}. Run `dvc pull` or "
            "`python -m src.data.ingestion` first."
        )

    df = pd.read_parquet(src)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)

    cutoff = df["timestamp"].max() - pd.Timedelta(days=days)
    out = df[df["timestamp"] >= cutoff]
    return out.sort_values(["city_id", "timestamp"]).reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out",
        type=pathlib.Path,
        required=True,
        help="where to write the slice (NOT data/raw/, which holds the full table)",
    )
    ap.add_argument(
        "--days",
        type=int,
        default=DEFAULT_DAYS,
        help=f"days of history to keep (default {DEFAULT_DAYS})",
    )
    args = ap.parse_args()

    full = resolve(DATA_CFG["paths"]["raw_combined"])
    if args.out.resolve() == full.resolve():
        raise SystemExit(
            f"Refusing to overwrite the full dataset at {full}. "
            "Write the slice somewhere else."
        )

    sl = build_slice(args.days)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sl.to_parquet(args.out, index=False, compression="zstd")

    size_mb = args.out.stat().st_size / 1e6
    print(f"rows    : {len(sl):,}")
    print(f"cities  : {sl['city_id'].nunique()}")
    print(f"window  : {sl['timestamp'].min()} -> {sl['timestamp'].max()}")
    print(f"size    : {size_mb:.1f} MB")
    print(f"written : {args.out}")


if __name__ == "__main__":
    main()
