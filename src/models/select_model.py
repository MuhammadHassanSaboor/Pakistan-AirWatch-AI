"""Compare every trained candidate and select the best one that passed the gate.

Reads the per-model metrics files the training stages write
(``reports/train_metrics*.json``), ranks them by the frozen primary
metric (``test_mae``, tie-break ``mae_h24``) and writes
``reports/model_selection.json`` for ``dvc metrics show``.

Selection is a recommendation, not a promotion: moving a model to
Production still goes through ``src.models.registry promote-production``,
which re-checks the gate and requires a human.

Candidates must share a dataset
-------------------------------
Ranking two models by ``test_mae`` only means something if both were
scored on the *same* test split. Three people fetching from a rolling
API on three different days is exactly how that assumption breaks, and
the project has already been bitten by it: two XGBoost runs exist where
the one with the better MAE has the worse R2, which is impossible on a
shared test set.

So the candidates are grouped into cohorts first, and a winner is named
only when there is exactly one cohort. The cohort key is
``dataset_version`` (the DVC md5) when a run recorded it, otherwise
``baseline_mae`` -- the error of a persistence forecast on the run's own
test split, which depends on the data rather than the model. Baselines
are clustered within a 1% tolerance, because model families that impute
missing values evaluate marginally different rows and so land a
fraction of a percent apart on the same data, while a genuinely
different dataset is tens of percent away.

    python -m src.models.select_model
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from src.config import MODEL_CFG, PROJECT_ROOT

log = logging.getLogger(__name__)

REPORTS = PROJECT_ROOT / "reports"
PRIMARY = MODEL_CFG["metrics"]["primary"]
TIEBREAK = MODEL_CFG["metrics"]["tiebreaker"]


def load_candidates(reports_dir: Path = REPORTS) -> list[dict[str, Any]]:
    out = []
    for path in sorted(reports_dir.glob("train_metrics*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("Skipping unreadable %s: %s", path.name, exc)
            continue
        if PRIMARY not in data:
            log.warning("Skipping %s: no %s", path.name, PRIMARY)
            continue
        data["source_file"] = path.name
        out.append(data)
    return out


# How far two persistence baselines may differ and still count as the
# same dataset, as a fraction.
#
# Not arbitrary. Measured on this project's own runs, all carrying the
# identical DVC hash b3dce04a:
#
#   xgboost        baseline_mae = 14.040491...
#   decision_tree  baseline_mae = 14.026868...   (0.097% away)
#   ridge          baseline_mae = 14.026868...
#
# They differ because ridge and the tree run inside a Pipeline that
# imputes missing values, so marginally different rows survive into the
# evaluation. Meanwhile a genuinely different dataset is nowhere near:
# the 36-city subset scores 10.775, which is 23% away. 1% separates the
# two situations with three orders of magnitude to spare.
BASELINE_TOLERANCE = 0.01


def cohort_key(candidate: dict[str, Any]) -> str:
    """Identify the dataset a candidate was scored on.

    Prefers the DVC hash, which is exact. Falls back to the persistence
    baseline, which is a property of the data rather than of the model.
    Returns "unknown" when neither is recorded, so such a run is never
    silently assumed comparable with anything.
    """
    version = candidate.get("dataset_version")
    if version and version != "untracked":
        return f"dvc:{version}"
    baseline = candidate.get("baseline_mae")
    if baseline is not None:
        return f"baseline_mae:{float(baseline)!r}"
    return "unknown"


def group_by_cohort(candidates: list[dict[str, Any]]) -> dict[str, list[dict]]:
    """Group candidates by the dataset they were scored on.

    Exact keys (a DVC hash, or "unknown") group exactly. Baseline-only
    keys are clustered within ``BASELINE_TOLERANCE`` so that two model
    families on the *same* data are not split apart by a rounding-level
    difference in how many rows survived imputation.
    """
    groups: dict[str, list[dict]] = {}
    baseline_only: list[tuple[float, dict]] = []

    for c in candidates:
        key = cohort_key(c)
        if key.startswith("baseline_mae:"):
            baseline_only.append((float(c["baseline_mae"]), c))
        else:
            groups.setdefault(key, []).append(c)

    # Single pass over sorted values: start a new cluster whenever the
    # gap from the cluster's anchor exceeds the tolerance.
    anchor: float | None = None
    label = ""
    for value, candidate in sorted(baseline_only, key=lambda p: p[0]):
        if anchor is None or abs(value - anchor) > BASELINE_TOLERANCE * abs(anchor):
            anchor = value
            label = f"baseline_mae~{value:.4f}"
        groups.setdefault(label, []).append(candidate)

    return groups


def select(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    ranked = sorted(
        candidates,
        key=lambda c: (c[PRIMARY], c.get(TIEBREAK, float("inf"))),
    )
    cohorts = group_by_cohort(ranked)
    comparable = len(cohorts) == 1

    eligible = [c for c in ranked if c.get("quality_gate_passed")]
    # A winner is named only when every candidate saw the same data.
    # Picking one anyway -- by "most runs", say -- would eventually
    # crown a model that merely trained on an easier split.
    best = eligible[0] if (eligible and comparable) else None

    table = [
        {
            "rank": i,
            "model_family": c.get("model_family"),
            "member": c.get("member"),
            "run_name": c.get("run_name"),
            PRIMARY: c[PRIMARY],
            "test_rmse": c.get("test_rmse"),
            "test_r2": c.get("test_r2"),
            "mae_h1": c.get("mae_h1"),
            "mae_h24": c.get("mae_h24"),
            "improvement_pct": c.get("improvement_pct"),
            "quality_gate_passed": bool(c.get("quality_gate_passed")),
        }
        for i, c in enumerate(ranked, start=1)
    ]

    result: dict[str, Any] = {
        "n_candidates": len(candidates),
        "n_passed_gate": len(eligible),
        "comparable": comparable,
        "n_cohorts": len(cohorts),
        "cohorts": {
            key: [c.get("run_name") for c in members]
            for key, members in cohorts.items()
        },
        "selected_run": best.get("run_name") if best else None,
        "selected_family": best.get("model_family") if best else None,
        "selected_test_mae": best[PRIMARY] if best else None,
        "ranking": table,
    }
    if len(ranked) >= 2 and best is not None:
        runner_up = next((c for c in eligible[1:]), None)
        if runner_up:
            result["margin_over_runner_up_pct"] = round(
                100.0 * (runner_up[PRIMARY] - best[PRIMARY]) / runner_up[PRIMARY], 3
            )
    return result


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    # Read the module constant at call time, not from the default
    # argument, which is bound at import and cannot be redirected.
    candidates = load_candidates(REPORTS)
    if not candidates:
        raise SystemExit("No reports/train_metrics*.json found — train a model first.")

    result = select(candidates)
    out = REPORTS / "model_selection.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(f"{'rank':>4}  {'family':<14} {'run':<34} {PRIMARY:>9}  gate")
    for row in result["ranking"]:
        print(
            f"{row['rank']:>4}  {row['model_family'] or '-':<14} "
            f"{(row['run_name'] or '-')[:34]:<34} {row[PRIMARY]:>9.4f}  "
            f"{'PASS' if row['quality_gate_passed'] else 'FAIL'}"
        )
    if not result["comparable"]:
        print(f"\n{'=' * 68}")
        print(f"REFUSING to pick a winner: {result['n_cohorts']} dataset cohorts.")
        print("These candidates were scored on different test splits, so their")
        print("MAEs are not comparable and any ranking would be meaningless:")
        for key, runs in result["cohorts"].items():
            print(f"  {key}")
            for r in runs:
                print(f"      {r}")
        print("\nRetrain every candidate on the versioned dataset, then re-run:")
        print("    dvc pull && dvc repro")
        print("=" * 68)
        print(f"Written:  {out}")
        raise SystemExit(1)

    print(f"\nCohort:   {next(iter(result['cohorts']))}  (all candidates agree)")
    print(f"Selected: {result['selected_run']}  ({result['selected_family']})")
    print(f"Written:  {out}")


if __name__ == "__main__":
    main()
