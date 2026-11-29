# Evidence

Captured output from real runs, kept so each claim in
[`REPORT.md`](../../REPORT.md) can be checked without re-running
anything. Every file records the date and the commit it was taken at.

## What is here

| File | Proves | Specification |
|---|---|---|
| [`dvc_data_recovery.log`](dvc_data_recovery.log) | A dataset is corrupted on purpose, DVC detects it, and `dvc checkout` restores it **byte for byte** (md5 matches `dvc.lock`) | §3.2 "Demonstrate retrieving an earlier code version and its corresponding dataset" |
| [`quality_gate_pass_and_fail.log`](quality_gate_pass_and_fail.log) | 7 runs passed the gate, **14 were rejected** with the reason recorded, and none of the rejected ones ever became a registered version | §3.6 "evidence of successful and failed quality gates" · §6.5 |
| [`drift_control_vs_real.log`](drift_control_vs_real.log) | The detector separates a quiet window from a real shift: control 0.125 (no retrain), seasonal 0.250, simulated event 0.750 | §3.12 monitoring and retraining |
| [`drift_simulated_event.log`](drift_simulated_event.log) | A controlled smog event drives 6 of 8 features past PSI 0.25 and raises `retrain_recommended` | §3.12 |
| [`evidently_drift_report.html`](evidently_drift_report.html) | The full Evidently report for that event (open in a browser) | §3.12 "Evidently drift report" |

## Why the control case matters most

`drift_control_vs_real.log` is the file to read first. Two adjacent
weeks of real data produce `retrain_recommended = False`, while both a
genuine seasonal shift and a simulated smog event produce `True`.

A detector that fires on everything is an alarm with no information,
and ours used to be exactly that: the flag came from Evidently's count
of statistically significant columns, which saturates at 100% on
samples this size. It was always `True`, even on the control. It now
thresholds on PSI, an effect size, which does not saturate.

## Still to capture

These need a running UI, so they cannot be produced from a terminal.
They are listed here so the gap is explicit rather than hidden:

| Needed | Owner |
|---|---|
| Airflow UI — DAG list and one DAG's graph view, all green | Mudassar |
| Kubeflow — the pipeline run, tasks succeeded | Mudassar |
| Kubernetes — 3 pods Running, one deleted, replacement Ready | Mudassar |
| Grafana — the dashboard and an alert firing | Ifraz |
| Feast — `materialize` output | Ifraz |
| GitHub Actions — a red check blocking a merge | Hassan |

Save them in this folder as PNGs with descriptive names, for example
`airflow_dag_graph_green.png`.

## Regenerating

```bash
conda activate airwatch

# data recovery
./scripts/demo_dvc_rollback.sh

# drift
python -m src.monitoring.drift --simulate

# quality gate summary (read-only; trains nothing)
python -m src.models.registry compare
```
