# Pakistan AirWatch AI — Project Report

**Hourly PM2.5 forecasting for Pakistani cities, built as an end-to-end
MLOps system.**

| | |
|---|---|
| Team | Hassan · Mudassar · Ifraz |
| Repository | https://github.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI |
| Experiment tracking | https://dagshub.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI/experiments |
| Data versioning | DVC → DagsHub S3-compatible remote |
| Report generated | 2026-11-28 |

Every number in this report is taken from a committed artefact in the
repository — `reports/*.json`, `dvc.lock`, `models/production/metadata.json`,
or the MLflow server — and the source is named so each one can be
checked. Where something is incomplete it is marked **OPEN** rather
than rounded up.

---

## 1. Problem and scope

Pakistan has among the worst air quality in the world and very little
public sensing: 134 cities in our reference table, and reference-grade
instruments in two of them. The gap between "where people live" and
"where air quality is measured" is the problem this project addresses.

**Task.** For a given city and a horizon of 1, 6, 12 or 24 hours
ahead, predict PM2.5 concentration in µg/m³.

**Why PM2.5.** It is the pollutant most strongly linked to mortality,
and the one the EPA AQI is most often driven by in this region.

**Framing.** One global regression model with `horizon` as an input
feature, rather than four separate models. This keeps a single artefact
to deploy, lets all horizons share the same learned structure, and
means a new horizon needs no new model.

---

## 2. Data

### 2.1 Sources

| Source | Role | Licence / key |
|---|---|---|
| Open-Meteo Air Quality (CAMS reanalysis) | PM2.5 target + chemistry | free, **no API key**, non-commercial |
| Open-Meteo ERA5 Archive | weather history | free, no API key |
| OpenAQ v3 | ground-truth validation **only** | free key |
| GeoNames | city coordinates, elevation, population | CC BY |

Open-Meteo was chosen over paid providers because it needs no key at
all, which removes a credential from a public repository and lets any
examiner reproduce the ingestion without signing up for anything.

### 2.2 What was actually collected

Source: `reports/data_quality.json`, `reports/feature_summary.json`.

| | |
|---|---|
| Raw rows | **4,087,584** |
| Raw columns | 26 |
| Cities with history | **108** (of 134 defined) |
| Period | 2022-08-05 00:00 → 2026-11-28 23:00 UTC, hourly |
| Missing values in target | 0 |
| Schema validation | **pass** |
| Feature rows | **16,335,324** (4.09 M × 4 horizons) |
| Model features | **100** |
| Dataset version (DVC md5) | `be78c9d1300c4a9ad0dd051cdf765c43` |

**108 of 134 cities now have history.** 26 do not: 12 were part-way
through their backfill when it was stopped (including Karachi,
Hyderabad and Larkana) and 14 were never started. The consequence is
stated rather than hidden: the model is *trained* on 108 cities and
*serves* all 134, which it can do because city identity is encoded
continuously (latitude, longitude, elevation, log-population) and not
as a categorical, so there is no per-city parameter that could be
missing. Predictions for the other 26 are genuine model output, but
they carry uncertainty the test metrics in section 5 do **not**
measure.

**A defect the data-quality gate did not catch.** While capturing
screenshots, Ifraz noticed that Lahore's series stopped in January
2025 while the dataset as a whole ran to November 2026 -- a 22-month
hole in one of the most important cities in the country, which every
check had passed.

It passed because `per_city_coverage` measured the *fraction of
non-null target values among the rows a city had*. A city whose series
simply stops has no rows for the missing period, so it has nothing to
be null: the old measure scored truncated Lahore at **1.00**, a
perfect result for data that was 22 months short.

The measure now counts observations against the **calendar** -- the
hours the dataset spans, not the rows the city happens to have -- and a
second check, `per_city_series_reaches_end`, fails any city whose last
observation is more than 30 days behind the dataset's own end. Both
are in `src/data/validation.py` and both are covered by tests,
including one that asserts the *old* measure scored the truncated city
1.00, so the blind spot cannot silently return.

The backfill was then completed for the affected cities and the whole
pipeline re-run. The combined dataset is exactly
`108 cities x 37,848 hours = 4,087,584 rows`, with zero cities below
50% coverage and zero truncated.

Closing it is one resumable command, because `fetch.resume: true`
makes ingestion skip the city-chunks already downloaded:

```bash
dvc repro            # ingest (≈450 requests) → validate → features → train
dvc push
```

### 2.3 The target is a reanalysis product, and it reads low

This is the most important caveat in the project and is stated first
rather than buried. We forecast *CAMS reanalysis* PM2.5, not sensor
readings. Validated against OpenAQ (source:
`reports/ground_truth_validation.json`):

| Tier | Hours compared | MAE | Bias | Correlation | Mean observed |
|---|---|---|---|---|---|
| **Reference-grade** (US Diplomatic Posts, Islamabad + Lahore) | 19,327 | **27.38** | **−12.54** | 0.665 | 55.75 |
| Low-cost sensors | 2,911 | 82.76 | −82.02 | 0.710 | 138.89 |

The reanalysis tracks the *shape* of Pakistani air quality (r ≈ 0.67)
but **understates its magnitude**, and the gap widens in dirtier air.

**The dominant error is the target, not the model.** Our model
forecasts the reanalysis to 9.66 µg/m³, while the reanalysis itself
sits 27.38 µg/m³ away from reference instruments. Every number on the
dashboard should be read as "reanalysis scale"; real air is likely
dirtier. Low-cost sensors are used for validation only and never for
training — they over-report humidity-affected particulate, visible in
the −82 bias above.

### 2.4 Versioning (how we know we all trained on the same bytes)

The dataset is versioned with DVC and stored on a DagsHub
S3-compatible remote. `dvc.lock` records an md5 for every pipeline
output:

| Path | md5 | Size |
|---|---|---|
| `data/raw/airquality_hourly.parquet` | `c44c27395799c1bc4df9e44c0d3cef26` | 60.8 MB |
| `data/processed/features.parquet` | `b3dce04aad6b7bb9d829a9ffd94edce2` | 1.32 GB |

Both are present on the remote (1.388 GB total, verified by listing
the bucket). `dvc status -c` reports *"Cache and remote 'origin' are in
sync."*

This matters more than it sounds. The Open-Meteo archive is **not a
fixed dataset**: the start date is pinned but the end date is "now",
and CAMS reanalysis is *revised retroactively*. Three people running
ingestion on three days get three different datasets, and a comparison
table built across them ranks models by which snapshot they happened
to download. Section 6.2 shows that this already happened to us and
how it was caught.

**Recovery demo:** `./scripts/demo_dvc_rollback.sh` corrupts the raw
dataset on purpose, shows `dvc status` detecting it, restores it with
`dvc checkout`, and confirms the md5 matches again — byte for byte,
from the local cache, offline. Verified working.

---

## 3. Feature engineering

All logic lives in `src/features/preprocessing.py`. There are **no
notebooks doing the work**; the notebooks in `notebooks/` import from
`src/` and analyse, nothing more.

Each design choice below is justified by a measurement in
[`notebooks/01_exploratory_data_analysis.ipynb`](notebooks/01_exploratory_data_analysis.ipynb),
which is committed with its outputs.

### 3.1 Inventory (100 features)

Source: `models/production/metadata.json`.

| Group | Count | Examples | Why |
|---|---|---|---|
| Weather & chemistry, current hour | 31 | `pm2_5`, `pm10`, `no2`, `temperature_2m`, `boundary_layer_height`, `ventilation_index`, `wind_u`/`wind_v` | the physical state driving dispersion |
| Lags | 21 | `pm2_5_lag_1h … lag_168h`, `pm10_lag_24h` | PM2.5 autocorrelation is ≈0.9 at 1 h and decays slowly |
| Rolling windows | 20 | `pm2_5_roll{3,6,12,24,72}_{mean,std,min,max}` | recent level *and* volatility |
| Binary regime flags | 11 | `is_smog_season`, `is_shallow_blh`, `is_monsoon`, `is_rush_hour`, `is_calm` | sharp regime changes a tree can split on cheaply |
| Cyclical encodings | 6 | `hour_sin/cos`, `month_sin/cos`, `doy_sin/cos` | hour 23 and hour 0 are adjacent; integers place them 23 apart |
| Static per-city | 4 | `latitude`, `longitude`, `elevation_m`, `population` | continuous city identity — why unseen cities can be served |
| Calendar integers | 4 | `hour`, `day_of_week`, `day_of_year`, `month` | raw ordinals alongside the cyclical pair |
| Spatial | 2 | `neighbour_pm25_lag1h`, `neighbour_diff` | pollution advects between nearby cities |
| Horizon | 1 | `horizon` | makes one model serve 1/6/12/24 h |

Derived physical features worth naming: `ventilation_index`
(wind speed × boundary-layer height — the atmosphere's capacity to
disperse pollution) and `log_ventilation`, which together encode the
winter-inversion mechanism directly rather than making the model
rediscover it.

### 3.2 Leakage prevention

The single highest-risk area in a time-series project, so it is
enforced by tests rather than by care:

- Every lag and rolling window is computed **per city**, after sorting
  by timestamp, so no city borrows another's history.
- Rolling windows are **trailing only** — never centred.
- The target is the value at `t + horizon`; all features are known at
  or before `t`.
- Splits are **chronological**, never random. A random split over
  autocorrelated hourly data leaks the answer directly.

Two tests guard this: one asserts no feature equals the label, and one
fails if *any* feature correlates with the label above 0.999. A leaking
model scores brilliantly and forecasts nothing.

### 3.3 Feature store

Feast, in `feature_store/feature_repo/`. Entity `city_id`; offline
source the Parquet feature table; online store SQLite for the demo.
Demonstrated as `feast apply` → `feast materialize` →
`get_online_features()`.

---

## 4. Model

### 4.1 Choice and configuration

**XGBoost**, `configs/model_params.yaml`:

| Parameter | Value | Reason |
|---|---|---|
| `objective` | `reg:absoluteerror` | the target is strongly right-skewed; squared error lets the thin upper tail dominate and drags predictions up for the ordinary hours that are most of the data |
| `max_depth` | 8 | |
| `learning_rate` | 0.05 | |
| `n_estimators` | 400 | the value the deployed artefact was actually trained with |
| `early_stopping_rounds` | 50 | makes `n_estimators` an upper bound |
| `subsample` / `colsample_bytree` | 0.8 / 0.8 | |
| `min_child_weight` | 5 | |
| `random_state` | 42 | reproducibility |

Gradient-boosted trees rather than a deep sequence model because the
signal is dominated by tabular interactions between lags and weather,
the dataset is 11 M rows wide and shallow in time per city, and a
tree ensemble trains in half an hour on a laptop — which is what the
team actually has.

### 4.2 Splits

Chronological, from `configs/model_params.yaml`:

| Split | Rows | Period |
|---|---|---|
| Train | 10,679,040 | → 2025-05-31 |
| Validation | 2,218,752 | 2025-06-01 → 2025-12-31 |
| Test | 3,437,532 | 2026-01-01 → 2026-11-28 |

The test set is the most recent period, so the reported error is the
error on data the model could not have seen — the same situation it
faces in production.

---

## 5. Results

Source: `reports/train_metrics.json` and
`models/production/metadata.json`.

| Metric | Value |
|---|---|
| **Test MAE** | **9.66 µg/m³** |
| Test RMSE | 17.36 |
| Test R² | 0.811 |
| Validation MAE | 9.03 |
| Persistence baseline MAE | 16.68 |
| **Improvement over baseline** | **+42.0%** |
| Training time | 2286 s (38 min, laptop CPU) |
| Registry version | `pm25-forecaster` v2 |

**Why the MAE rose from 8.25 to 9.66, and why that is not a
regression.** The 8.25 was measured on the 84-city dataset. This run is
measured on 108 cities, and the 24 added ones include the volatile air
of the lower Indus belt. The persistence baseline is the control for
exactly this: scored on the same test split it moved from 14.04 to
**16.68**, so the forecasting problem itself became 19% harder. Against
that harder problem the model's relative skill went *up* (+42.0% vs
+41.3%) and it explains more of the variance (R² 0.811 vs 0.800). The
earlier figure was not wrong; it was measured on an easier subset,
which is precisely why `dataset_version` is recorded on every run.

**That explanation was then checked rather than left as an argument.**
The previously deployed model was re-scored on the candidate's own
test split (`reports/champion_rescore.json`), which is the only
comparison between the two that means anything:

| On the same 3,437,532 test rows | Test MAE | Test RMSE | Test R² |
|---|---|---|---|
| v1 — trained on 84 cities | 9.768 | 17.643 | 0.805 |
| **v2 — trained on 108 cities** | **9.663** | **17.364** | **0.811** |

The deployed model scores **9.77** on this data, not the 8.25 printed
on its own run. The gap between those two numbers is the dataset, not
the model, and it settles the question: nothing regressed.

**The gate refused the promotion, and was overridden on the record.**
v2 is better on every metric, but by **+1.1%**, and
`promote_to_production` requires **+2%** over the incumbent before it
will replace a deployed model. The gate therefore rejected it.

The first rejection it produced was in fact wrong-headed — it compared
9.66 against 8.25, two numbers from different datasets, which is the
very error documented in 6.2. Fixing that comparison did not rescue
the candidate: it produced a smaller, honest gain that still fails the
bar.

The candidate was nevertheless promoted, because the gate measures the
one thing this decision did not turn on. It compares test MAE, and the
test set contains only cities that appear in training. **The 26 cities
with no history are not in it at all**, so the gate is blind to the
difference that mattered: v1 had never seen 50 of the 134 cities it
serves, and v2 has never seen 26. For a system that forecasts every
city in the country, training coverage is the point, and no number in
the test set reports on it.

So this is a deliberate decision taken against the rule, not a gap in
it, and `promote_to_production` now records exactly that. Promotion
over the gate's objection requires `--override-reason`; without one it
still refuses outright. The reason, the approver, the timestamp and
the gate's own objection are written onto the model version as tags
(`gate_overridden`, `override_reason`, `gate_objections`), so anyone
inspecting what is deployed sees the disagreement rather than a clean
promotion that never happened.

| | |
|---|---|
| In Production | `pm25-forecaster` **v2** |
| Gate verdict | **fail** (+1.1%, needs +2%) |
| Overridden by | hassan, with reason recorded |
| Served by the API | 134 cities, `model_version: 2` |

The honest summary is that the threshold did its job — it forced the
gain to be measured properly and then argued for explicitly, instead
of a new model shipping because it was new.

### 5.1 Error grows with horizon

| Horizon | MAE (µg/m³) |
|---|---|
| +1 h | **3.04** |
| +6 h | 10.71 |
| +12 h | 12.17 |
| +24 h | **12.74** |

The 24-hour error is ~4× the 1-hour error, which is the honest shape of
this problem: persistence carries the first hour almost entirely, and
beyond that the model is working. Even at +24 h it beats persistence
(12.74 vs 16.68).

### 5.2 Baselines

Every training run evaluates a persistence baseline on its own test
split and logs it as `baseline_mae`, so "we beat the baseline" is
re-checked on every run rather than asserted once.

All four rows below were produced on the **same** dataset version
(`be78c9d1`) and scored on the same 3,437,532 test rows, so they are
directly comparable — which the previous version of this table could
not claim.

| Model | Test MAE | Test R² | vs persistence | Gate |
|---|---|---|---|---|
| **XGBoost (production)** | **9.66** | **0.811** | **+42.0%** | **PASS** |
| Rolling mean | 16.35 | 0.592 | +2.0% | fail |
| Persistence (tomorrow = today) | 16.68 | 0.505 | — | fail |
| Seasonal naive (same hour yesterday) | 19.91 | 0.356 | −19.4% | fail |

The three baselines failing the gate is the gate working: none of them
reaches the required +15% over persistence, and none was registered as
a deployment candidate.

Seasonal naive being *worse* than persistence (−19.4%) is worth
stating plainly — yesterday's value at the same hour is a poorer guide
than the last observed hour, because Pakistani PM2.5 is dominated by
multi-day smog episodes rather than by a clean daily cycle.

*(Ridge, decision tree and global mean are **not** in this table. They
are dense scikit-learn fits, and at 10.7 M x 100 features the
imputation step alone needs several copies of a 4 GB matrix; three
attempts exhausted the 16 GB development machine. Their last measured
figures are on the earlier cohort `b3dce04a` and are therefore not
comparable with the rows above, so they are deliberately omitted rather
than mixed in. **OPEN**, and it needs a larger machine, not more
code.)*

### 5.3 Quality gate

A model is not deployable just because it trained.
`src/models/evaluate.check_quality_gate` requires:

- test MAE ≤ 25.0 µg/m³
- ≥ 15% improvement over the persistence baseline
- ≥ 2% improvement over the model currently in production

The production model passes (`quality_gate_passed: true`). The gate is
demonstrated *failing* by `./scripts/demo_quality_gate.sh`, which
trains a deliberately crippled model (1 tree, depth 1) and shows it
being refused and left unregistered.

`registry.promote_to_production` is deliberately the **only** path to
Production, so the Airflow DAG, the Kubeflow pipeline and the CLI all
pass through the same gate and it cannot be bypassed by using a
different entry point.

### 5.4 Challenger: residual-target LightGBM + XGBoost blend (Mudassar)

Two changes to *what* is learned, not to the features
(`src/models/ensemble.py`):

1. **Residual target.** Predict the change from the PM2.5 value
   observed at *t* rather than the level at *t+h*. The level is mostly
   "what it is now"; the change is the hard part and is far better
   centred for trees. The reading at *t* is known at prediction time,
   so no leakage is introduced (and a zero residual reproduces
   persistence exactly, which is tested).
2. **Validation-weighted blend** of a residual LightGBM (127 leaves) and
   a residual XGBoost (depth 9), both with early stopping. The blend
   weight is chosen on the **validation** split only; the test split is
   untouched until the final score.

Head-to-head on **identical data**: the 36 largest cities, same
100 features, same chronological split, same harness
(`train_base.py`). Evidence: `reports/head_to_head_36_cities.json`.

| Metric | XGBoost (Hassan's config) | **Residual blend** |
|---|---|---|
| **Test MAE** | 11.020 | **10.636** (−3.5%) |
| Test RMSE | 18.98 | **18.30** |
| Test R² | 0.800 | **0.814** |
| MAE +1 h / +6 h | 3.43 / 12.09 | **3.01 / 11.39** |
| MAE +12 h / +24 h | 13.92 / 14.66 | **13.60 / 14.56** |
| vs persistence (19.19) | +42.6% | **+44.6%** |
| Training time | **20 min** | 68 min |

The blend wins on every metric and every horizon; the gain is largest
at short horizons and shrinks towards +24 h, where weather dominates
and both models converge. The cost is 3.4× the training time.

Re-scored on the same 1,142,388 test rows by the champion/challenger
rule (`src/models/champion.py`), the XGBoost model is **rejected** as a
challenger to the blend (−3.6%; promotion requires ≥ +2%), which is
the governance working as intended.

*Scope note:* these are 36-city numbers, so they are not directly
comparable with the 108-city 9.66 in the table above (the largest
cities are the most polluted, so every model's MAE is higher there).

**Outcome — the blend was not confirmed on the full dataset.** The
like-for-like run was started and deliberately stopped after 2.5 hours,
with the team choosing to spend the remaining time on deliverables
rather than compute. So the position is:

* On identical 36-city data, under the same harness, the blend wins on
  every metric and every horizon. That comparison is sound.
* On the 108-city dataset the project actually deploys on, only
  XGBoost has been measured.
* **XGBoost therefore remains in Production**, because a model is not
  promoted on evidence from a different dataset — which is the same
  rule, applied to our own preferred result.

The cancelled run is on the server as `mudassar-blend`, left visible
rather than deleted.

### 5.5 What each run records (§3.3)

§3.3 lists six fields every run should carry. Checked against the
Production run (`49cf5b28`) on the shared server:

| §3.3 requirement | Recorded as | Value |
|---|---|---|
| Model type and algorithm | tag `model_family` | `xgboost` |
| Training parameters and hyperparameters | MLflow params | 18 params |
| **Dataset or DVC version** | tag `dataset_version` | `b3dce04aad6b7bb9d829a9ffd94edce2` |
| Evaluation metrics and training duration | metrics | 13 metrics, `train_seconds=2181` |
| Model artifacts, plots, relevant outputs | artifacts | `model`, `plots/`, `error_breakdown.json`, `split_summary.json`, `feature_names.json` |
| Code version or Git commit | tag `git_commit` | `7b5b022` |

The dataset field is the one most easily missed, and ours was broken
for a while — `dataset_version` read `untracked` on every run because
the lookup only understood `.dvc` sidecar files, which pipeline outputs
never have. It now reads `dvc.lock`. See 6.2.

---

## 6. MLOps

### 6.1 Reproducible pipeline

`dvc.yaml` defines five stages:

```
cities → ingest → validate → features → train
```

Each declares its dependencies, parameters and outputs, so DVC re-runs
only what actually changed: editing `preprocessing.py` rebuilds
features and retrains but does **not** re-download the data.

```bash
dvc repro      # reproduce everything stale
dvc dag        # print the dependency graph
dvc metrics show
```

> **Operational note.** `dvc repro -f <stage>` forces the whole
> upstream chain, not just the named stage — it will delete the raw
> dataset and restart the download. Use
> `dvc repro --single-item --force <stage>` to force exactly one.

### 6.2 Experiment tracking, and the comparability problem

All runs go to one MLflow server on DagsHub, experiment
`pm25-forecasting`. `src/models/tracking.py` is the only module that
talks to MLflow, so tag and metric names are identical across all
three members by construction rather than by remembering.

Every run carries `member`, `model_family`, `git_commit`, `git_dirty`,
`train_end`, `val_end`, and `dataset_version` — the DVC md5 of the
feature table it trained on. That last tag is what makes "we compared
these fairly" a checkable claim.

**A real defect this caught.** Two XGBoost runs exist from before DVC
was initialised:

| Run | Test MAE | Test R² |
|---|---|---|
| `xgboost-d8-lr0.05-n400` | 8.25 | 0.800 |
| `xgboost-d8-lr0.05-n600` | **6.80** | **0.696** |

The second has the *better* MAE and the *worse* R². That combination is
impossible for two models scored on the same test set — it is the
fingerprint of two different datasets. The `n600` run predates the
current feature table.

Because those runs recorded no dataset hash, they are grouped instead
by `dataset_cohort`, tagged with their `baseline_mae` — the error of a
persistence forecast on the run's own test split, which depends only on
the data. Runs that agree on it to the full float saw the same split.
This cleanly separates the two groups:

| Cohort (`baseline_mae`) | Runs |
|---|---|
| `14.040491370530798` | `xgboost-n400`, `baseline-persistence` |
| `10.775194832819201` | `xgboost-n600`, `baseline-rolling_mean`, `baseline-seasonal_naive`, `baseline-persistence` |

[`notebooks/02_model_comparison.ipynb`](notebooks/02_model_comparison.ipynb)
performs this check **before** it ranks anything, and refuses to
present a cross-cohort ranking. The stale runs are kept rather than
deleted because the discrepancy is the clearest available demonstration
of why the dataset needed versioning.

**Correction — there is no required run count.** An earlier draft of
this report, and our own `Documents/PROJECT_ROADMAP.md`, stated that the
specification expects "50+ runs". It does not. §3.3 contains no number;
it asks that each run record six specific fields, and that we *"compare
multiple experiments and justify the selected model"*. The figure came
from our own planning document and was repeated here as though it were
the requirement. It is corrected rather than quietly dropped, because
it changed what the team spent time on.

Against the actual wording: **26 runs, 21 of them scored**, across six
model families and three members, with the selection justified in 5.2
and 5.4 — and every run carrying the six required fields (5.5).

### 6.3 Model registry and governance

```
run → registered version → Staging → [quality gate] → [human approval] → Production
```

Registered model `pm25-forecaster`. Only runs that pass the gate are
registered at all. Promotion to Production records `approved_by` and
`promoted_at` as version tags, so the audit trail answers "who
deployed this, and when".

Current state, verified against the live server:

| | |
|---|---|
| Version | **1** |
| Stage | **Production** |
| Run | `49cf5b28` |
| `approved_by` | `hassan` |
| `dataset_version` | `b3dce04aad6b7bb9d829a9ffd94edce2` |
| Served by the API | `/model-info` reports v1 / Production / `49cf5b28`, 100 features |

**Two defects this promotion exposed, both fixed.** Worth recording
because both were invisible to a passing test suite:

1. `set_model_version_tag` was called with an *int* version. MLflow's
   REST store puts it into a protobuf string field, which raises
   `TypeError: bad argument type for built-in operation` -- but only
   against a real server, and only *after* the stage transition had
   already succeeded. The model reached Production with **no
   `approved_by` tag**: the governance record silently missing on the
   one operation that most needs it. Our tests stub the MLflow client
   and the stub coerced the version with `str()`, so it was strictly
   more forgiving than the real thing. The stub now preserves the type
   and a test asserts it.
2. `export_production` copied the registry artefacts (`model.xgb`,
   `MLmodel`) and rewrote `metadata.json`, but the offline serving path
   loads `model.pkl` -- which MLflow never writes. An export therefore
   left the *previous* version's `model.pkl` in place beside the new
   version's metadata, so `/model-info` advertised the new model while
   predictions came from the old weights. The exported metadata also
   dropped `feature_names`, which `ModelLoader.predict` uses to check
   and reorder columns; without it that guard is skipped, and a
   gradient-boosted model consumes columns positionally, so a
   differently-ordered frame would yield confident nonsense rather than
   an error. Export now syncs the pickle from the candidate matching
   the version's `run_id`, carries `feature_names`, and deletes a stale
   pickle it cannot replace rather than letting it be served. Four
   tests cover it.

`registry.rollback()` returns the most recently archived version to
Production in seconds; `./scripts/rollback.sh` demonstrates it against
a running API.

### 6.4 Orchestration

| Tool | Location | Role |
|---|---|---|
| Airflow | `pipelines/airflow/dags/` | `hourly_ingest`, `ml_orchestrator`, `retraining`, **`daily_retrain`** — scheduling, retries, logging |
| Kubeflow | `pipelines/kubeflow/` | `pipeline_definition.py` → `compiled_pipeline.yaml`; one module per step in `components/`; each ML step in its own container |

**Daily ETL + retraining (`daily_retrain_dag`, 02:00 UTC).**
`fetch_new_data` (incremental: only days missing from the warehouse)
→ `validate` (non-retryable) → `load_warehouse` (idempotent UPSERT into
Postgres) → `build_features` (from the warehouse, not loose files) →
`train_candidate` → `compare_with_champion` (re-scores champion and
candidate on the **same** current test split, because the test window
grows daily) → `promote_candidate` | `keep_champion`. Replaced
champions are archived; `python -m src.models.champion rollback`
restores the previous one. Runs in `docker/Dockerfile.airflow`, which
bakes the dependencies in instead of pip-installing on every start.

**ETL warehouse.** `src/data/load_db.py` loads validated observations
into a second database (`airwatch`) on the Airflow Postgres server:
tables `cities`, `observations` (PK `city_id, timestamp`) and
`etl_runs` (audit). First full load: 1,361,664 rows, 36 cities. The
load is idempotent and adds new columns automatically; CI runs it
against a throwaway Postgres service on every push.

**Kubeflow execution.** A full KFP install is several GB of images, so
the pipeline is executed with the KFP SDK local runner
(`pipelines/kubeflow/run_local.py`) inside a Linux container
(`docker/Dockerfile.kfp-local`) — the same component code, typed
artifacts and hand-offs. The local runner has no `dsl.If`, so each gate
is a `require` step that fails the run; registration depends on it.
Verified run (8 cities): 8/8 tasks succeeded, test MAE 13.45 vs
baseline 22.61 (+40.5%), quality gate passed, model registered to
Staging.

### 6.5 Serving

Flask + Gunicorn, `src/serving/app.py`. Endpoints: `/health`,
`/model-info`, `/predict`, `/api/forecast`, `/api/stats`,
`/api/city/<id>`, `/metrics`. BentoML service in
`src/serving/bentoml_service.py`.

A **degradation ladder** rather than a hard failure: `warming` →
`live` → `stale_cache` → `historical` → `none` (503). The dashboard
labels every value with its source, so a stale number is never shown as
a fresh one.

One detail worth recording, because it produced a false alarm:
`/health` only reads `store.status()` and never triggers a fetch, so on
a cold process the source was `none` and the dashboard rendered
*"Neither the upstream feed nor the local dataset is available"* — true
of the cache, alarming, and misleading. A `warming` state now
distinguishes "no fetch has been attempted yet" from "the fetch
failed".

### 6.6 Containers, Kubernetes, monitoring

- `docker/Dockerfile.api`, `docker-compose.yml`
- `k8s/`: deployment, service, HPA, PodDisruptionBudget, NetworkPolicy,
  ConfigMap, namespace; `kubectl apply -k k8s` (base) or
  `kubectl apply -k k8s-minikube` (local overlay: model mounted from the
  node, immutable image tag, NodePort 30081)
- **Demonstrated on minikube (2026-11-28):** 3/3 replicas Ready behind
  readiness/liveness/startup probes; `/predict` served through the
  Service; a deleted pod replaced in 3 s and Ready in 15 s; scaled to
  5/5 and back to 3. Lesson recorded: a node whose disk filled up mid
  image-import kept a corrupted image (`exec format error`) that
  re-imports could not replace — a fresh cluster fixed it, and the
  overlay now pins an immutable tag instead of `:latest`.
- Prometheus metrics including `airwatch_predicted_pm25_ugm3`, a
  distribution that doubles as an early drift signal
- Grafana dashboard in `monitoring/grafana/dashboards/airwatch.json`
- Evidently + PSI drift detection in `src/monitoring/drift.py`

### 6.7 Drift detection and the retraining trigger (fixed by Ifraz)

[`notebooks/03_drift_and_monitoring.ipynb`](notebooks/03_drift_and_monitoring.ipynb)
runs three cases: a control (two adjacent weeks), a real seasonal shift
(90 days vs the last fortnight), and a simulated smog event.

Ranked by features exceeding PSI 0.25, they separate exactly as they
should — control **1/8**, seasonal **2/8**, simulated event **6/8** —
and *diagnosably*: the seasonal case moved the **weather**
(`temperature_2m` PSI 1.65), the simulated case moved the
**pollutants** (`pm2_5` PSI 2.37).

**FIXED — the retrain flag now thresholds on PSI.** It previously came
from `drift_share`, Evidently's count of statistically significant
columns. At these sample sizes a Kolmogorov–Smirnov test rejects the
null on differences far too small to matter, so that share saturates at
100%: it read `1.00` even for the control window and `0.75` for the
simulated event, making the control look *worse* than a smog episode.
The flag was therefore always `True` — an alarm with no information.

`run_drift_check` now reports `psi_drift_share` (the fraction of
monitored features whose PSI exceeds 0.25) and derives
`retrain_recommended` from it. Evidently's share is still recorded for
reference but no longer drives any decision. `retraining_dag.py` reads
the detector's own decision rather than re-deriving a threshold, so the
DAG and the detector cannot disagree about what counts as drift.

Verified end to end on the real dataset:

| Case | Evidently share (saturated) | `psi_drift_share` | Features PSI > 0.25 | `retrain_recommended` |
|---|---|---|---|---|
| A — control, two adjacent weeks | 1.00 | **0.125** | 1/8 | **False** |
| B — seasonal, 90 d vs 14 d | 1.00 | 0.25 | 2/8 | True |
| C — simulated smog event | 0.75 | **0.75** | 6/8 | True |

The control no longer demands a retrain while both genuine shifts still
do, and the two kinds remain diagnosable: case B moved the **weather**
(`temperature_2m` PSI 1.65), case C the **pollutants** (`pm2_5` PSI
2.37).

### 6.8 Testing and CI

| | |
|---|---|
| Tests | **298 passing** (+1 skipped without a Postgres service) |
| Coverage | **71.3%** (gate: 70%) |
| CI | `.github/workflows/ci.yml` |

CI runs `ruff check src tests pipelines`, `ruff format --check`,
`pytest` with the coverage gate, `pip-audit`, ESLint at
`--max-warnings 0`, and the Vite production build. Six test categories:
unit, data, model, API, integration, regression.

### 6.9 Security

- No secrets in git. `.env` is gitignored; `.env.example` carries names
  and instructions only.
- DVC credentials live in `.dvc/config.local`, which is gitignored.
  The committed `.dvc/config` holds only the bucket and endpoint URL.
- Verified by scanning every file in each commit against the actual
  values in `.env` before committing.
- `pip-audit` runs in CI.
- `k8s/networkpolicy.yaml` restricts pod traffic;
  `k8s/secret.example.yaml` carries placeholders only.

---

## 7. Frontend

React 18 + Vite. Leaflet map of all 134 cities coloured by EPA band,
Plotly analytics, and a continuously scrolling city ticker.

Two cartographic decisions worth recording:

- The national outline is built by `scripts/build_pakistan_boundary.py`
  from Natural Earth 10m data (public domain), dissolving Pakistan,
  Azad Kashmir, Gilgit-Baltistan, Jammu & Kashmir and the Siachen
  Glacier into **one** polygon with `unary_union`. Verified: one
  mainland polygon, **zero interior holes**. Siachen is included
  specifically because omitting it punches a hole between
  Gilgit-Baltistan and J&K. Aksai Chin and the Shaksam Valley are
  excluded as Chinese-administered. Indian Occupied Kashmir is labelled
  and unshaded, inside the national border, per the official map
  published by the Government of Pakistan.
- Band colours come from one source of truth shared with the API
  (`src/serving/aqi.legend()`), so the map legend and the JSON response
  cannot drift apart. Text colour on each band chip is chosen by
  measured WCAG contrast rather than by eye — necessary because
  "Moderate" yellow gives 1.89:1 against white while "Hazardous"
  maroon gives 1.70:1 against dark, so no single fixed rule is readable
  in both themes.

---

## 8. Limitations

1. **The target is a reanalysis product and reads ~12.5 µg/m³ low**
   against reference instruments (section 2.3). This dominates total
   error.
2. **84 of 134 cities have training history** (section 2.2).
3. **Ground truth is sparse.** 493 OpenAQ stations match 61 cities, but
   only 2 are reference-grade and they stopped reporting in March 2025.
4. **3.3 years of history**, not 12 — the free archive begins
   2022-08-05.
5. **Coarse spatial resolution.** One grid extraction per city; not to
   be read as street-level.
6. **Uneven accuracy.** Error is lowest in well-observed Punjab cities
   and highest in Balochistan and Gilgit-Baltistan — exactly where
   people already have the least information.
7. **Non-commercial only** while on the free Open-Meteo tier.

---

## 9. Status against the acceptance criteria

| Criterion | Status |
|---|---|
| Model trains via a reproducible pipeline (`dvc repro`) | ✅ 5 stages, `dvc.lock` committed |
| Data + code versions recoverable | ✅ byte-for-byte, captured in [`Documents/evidence/dvc_data_recovery.log`](Documents/evidence/dvc_data_recovery.log) |
| Experiments in MLflow | ✅ shared DagsHub server — 26 runs, 21 scored, 6 model families, 3 members; §3.3 fields verified in 5.5 |
| Tests run in GitHub Actions | ✅ 298 tests incl. a real Postgres integration test (CI service container), coverage ≥ 70% enforced |
| A failing quality gate blocks deployment | ✅ 14 runs rejected by the gate, none registered — [`Documents/evidence/quality_gate_pass_and_fail.log`](Documents/evidence/quality_gate_pass_and_fail.log) |
| Model served by Flask in Docker | ✅ |
| Kubernetes deployment + scaling | ✅ minikube: 3 replicas, probes, pod-kill self-healing, scale 3→5→3 (6.6) |
| Airflow + Kubeflow shown | ✅ `daily_retrain_dag` ran end to end (8/8 tasks, champion kept); KFP pipeline executed 8/8 tasks (6.4) |
| ETL into a database | ✅ Postgres warehouse, 1,361,664 rows, idempotent upserts (6.4) |
| Monitoring, alert, retraining trigger, promotion, rollback | ✅ drift threshold fixed and verified on three cases — [`Documents/evidence/drift_control_vs_real.log`](Documents/evidence/drift_control_vs_real.log) |
| **Deployed on a cloud host, serving a real prediction** | ❌ **OPEN** |
| Architecture diagram and workflow diagram | ✅ [`architecture.png`](Documents/architecture.png) · [`workflow.png`](Documents/workflow.png) |
| Merge-conflict handling documented, incl. `.dvc` files | ✅ [`MERGE_CONFLICTS.md`](Documents/MERGE_CONFLICTS.md) — a real `.dvc/config` conflict |
| Final report and individual contribution statement | ✅ this file · [`CONTRIBUTIONS.md`](Documents/CONTRIBUTIONS.md) |
| A stranger can follow the README and reproduce it | ✅ |

### Open items

| # | Item | Owner |
|---|---|---|
| 1 | ~~**Cloud deployment.**~~ **Done, 30 November 2026.** §3.9 is explicit that *"local execution alone is insufficient"*. Live at [http://54.253.19.131/](http://54.253.19.131/) on one `t4g.small` (Arm, Ubuntu 24.04) in `ap-southeast-2`, serving `docker-compose.prod.yml` — nginx and the API on one origin, no credentials on the host. ~$33 of the $100 credits for six weeks. Runbook: [`Documents/DEPLOYMENT.md`](Documents/DEPLOYMENT.md) | all three |
| 2 | **Screenshots of the running systems** — Airflow, Kubeflow, Kubernetes, Grafana alert, Feast. The code and the runs exist; the UI captures do not. See [`Documents/evidence/README.md`](Documents/evidence/README.md) | Mudassar, Ifraz |
| 3 | ~~LightGBM / RandomForest runs~~ **Done** on 36 cities as a residual blend (5.4). The full-dataset confirmation was started and deliberately cancelled (5.4) | Mudassar |
| 4 | Baselines on the current dataset — **persistence, seasonal naive and rolling mean done** on `be78c9d1` (5.2). Ridge, decision tree and global mean do not fit in 16 GB at this scale and remain on the older `b3dce04a` | Ifraz |
| 5 | ~~Fix `retrain_recommended` to threshold on PSI~~ **Done** (6.7), verified on a control, a seasonal shift and a simulated event | Ifraz |
| 6 | Complete the backfill to all 134 cities (`dvc repro`); **108 have history today**, 12 are part-downloaded and 14 unstarted (2.2) | Hassan |

---

## 10. Division of work

| Member | Owns |
|---|---|
| **Hassan** | data pipeline, feature engineering, XGBoost, Flask API, React dashboard, DVC + MLflow infrastructure |
| **Mudassar** | Airflow (incl. daily ETL + retraining DAG), Kubeflow (component modules, local execution), Postgres ETL warehouse, champion/challenger promotion, residual LightGBM + XGBoost blend, Kubernetes minikube deployment, tests, CI/CD |
| **Ifraz** | Docker, Kubernetes, monitoring, drift detection, baseline models |

All three are expected to be able to explain any part of the system.

---

## 11. Attribution

- Weather and air quality: [Open-Meteo](https://open-meteo.com/)
  (CC BY 4.0), incorporating Copernicus Atmosphere Monitoring Service
  and ERA5 data
- Ground truth: [OpenAQ](https://openaq.org/) (CC BY 4.0)
- City coordinates, elevation, population:
  [GeoNames](https://www.geonames.org/) (CC BY 4.0)
- National boundary geometry:
  [Natural Earth](https://www.naturalearthdata.com/) (public domain)
- AQI breakpoints: US EPA, 2024 PM2.5 revision

**This is an academic project, not an official public-health warning
system.** Most displayed values are modelled estimates rather than
sensor readings, and every value in the API response is labelled with
its source.
