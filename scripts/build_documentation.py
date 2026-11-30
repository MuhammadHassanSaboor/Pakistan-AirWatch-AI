"""Build the submission document: one self-contained HTML, then a PDF.

    python -m scripts.build_documentation

Images are inlined as data URIs, so the HTML renders anywhere and the
PDF build never depends on relative paths resolving. The PDF is
printed by headless Chrome, which preserves hyperlinks -- the contents
page and every external link stay clickable, which a LaTeX-free
Markdown-to-PDF route does not give you.

Every figure is a real capture from the running system. Every number
comes from REPORT.md, which in turn cites the committed artefact it
was read from. Nothing here is illustrative.
"""

import base64
import datetime
import html
import mimetypes
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "Documents" / "Pakistan-AirWatch-AI-Project-Documentation.html"
PDF = ROOT / "Documents" / "Pakistan-AirWatch-AI-Project-Documentation.pdf"

LIVE = "http://54.253.19.131/"
REPO = "https://github.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI"
DAGSHUB = "https://dagshub.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI"
MLFLOW = f"{DAGSHUB}/experiments"

_fig_n = 0


def img(rel, caption, *, full=False):
    """Inline an image as a numbered figure."""
    global _fig_n
    _fig_n += 1
    p = ROOT / rel
    assert p.exists(), f"missing image: {rel}"
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode()
    cls = "fig full" if full else "fig"
    return (
        f'<figure class="{cls}">'
        f'<img src="data:{mime};base64,{b64}" alt="{html.escape(caption)}">'
        f"<figcaption><b>Figure {_fig_n}.</b> {caption}</figcaption>"
        f"</figure>"
    )


def section(sid, number, title, body):
    return (
        f'<section id="{sid}">'
        f'<h2><span class="num">{number}</span>{title}</h2>'
        f"{body}</section>"
    )


TOC = []


def toc(sid, number, title):
    TOC.append((sid, number, title))


# ══════════════════════════════════════════════════════════════
# Content
# ══════════════════════════════════════════════════════════════

parts = []

for sid, number, title in [
    ("s1", "1", "Problem and scope"),
    ("s2", "2", "Data"),
    ("s3", "3", "Feature engineering"),
    ("s4", "4", "The model"),
    ("s5", "5", "Results"),
    ("s6", "6", "Experiment tracking and the model registry"),
    ("s7", "7", "The quality gate"),
    ("s8", "8", "Orchestration"),
    ("s9", "9", "Containers and Kubernetes"),
    ("s10", "10", "Monitoring and drift detection"),
    ("s11", "11", "Testing and CI/CD"),
    ("s12", "12", "Serving and the dashboard"),
    ("s13", "13", "Cloud deployment"),
    ("s14", "14", "Security"),
    ("s15", "15", "Limitations"),
    ("s16", "16", "Status against the requirements"),
    ("s17", "17", "How to reproduce this"),
]:
    toc(sid, number, title)

# ── 1 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s1",
        "1",
        "Problem and scope",
        """
<p>Pakistan has among the worst air quality in the world and very
little public sensing. Our reference table holds <b>134 cities</b>;
reference-grade instruments exist in <b>two</b> of them. The gap
between where people live and where air quality is measured is the
problem this project addresses.</p>

<p class="lead"><b>The task.</b> For a given city and a horizon of
<b>1, 6, 12 or 24 hours</b> ahead, predict the PM2.5 concentration in
&micro;g/m&sup3;.</p>

<p><b>Why PM2.5.</b> It is the pollutant most strongly linked to
mortality, and the one that drives the EPA Air Quality Index most
often in this region.</p>

<p><b>How it is framed.</b> One global regression model with
<code>horizon</code> as an input feature, rather than four separate
models. That keeps a single artefact to deploy, lets every horizon
share the same learned structure, and means a new horizon would need
no new model.</p>

<div class="callout">
<b>This is an academic prototype, not a public-health warning
system.</b> It gives no medical advice. Most cities show
<i>modelled estimates</i> rather than sensor readings, and every value
in both the API and the dashboard carries a <code>source</code> label
saying which it is.
</div>
""",
    )
)

# ── 2 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s2",
        "2",
        "Data",
        """
<h3>2.1 Sources</h3>
<ul>
<li><b>Open-Meteo</b> — hourly weather and air-chemistry reanalysis.
No API key, no account, no rate limit worth planning around. This is
the backbone of the dataset.</li>
<li><b>OpenAQ</b> — reference-grade ground sensors, used
<b>only for validation</b>, never for training.</li>
<li><b>GeoNames</b> — city coordinates, elevation and population.</li>
</ul>

<h3>2.2 What was actually collected</h3>
<table>
<tr><td>Raw rows</td><td><b>4,087,584</b></td></tr>
<tr><td>Raw columns</td><td>26</td></tr>
<tr><td>Cities with history</td><td><b>108</b> of 134 defined</td></tr>
<tr><td>Period</td><td>2022-08-05 &rarr; 2026-11-28, hourly</td></tr>
<tr><td>Missing values in the target</td><td>0</td></tr>
<tr><td>Schema validation</td><td><b>pass</b></td></tr>
<tr><td>Feature rows</td><td><b>16,335,324</b> (4.09 M &times; 4 horizons)</td></tr>
<tr><td>Model features</td><td><b>100</b></td></tr>
<tr><td>Dataset version (DVC md5)</td><td><code>be78c9d1300c4a9ad0dd051cdf765c43</code></td></tr>
</table>

<p>The row count is exact rather than approximate:
<b>108 cities &times; 37,848 hours = 4,087,584</b>. Of the 26 cities
without history, 12 were part-way through their backfill when it was
stopped and 14 were never started. We state this rather than rounding
it away, because the model is still served for all 134 &mdash; see
&sect;3 on why that works.</p>

<h3>2.3 The target reads low, and we say so</h3>
<p>The training target is a <b>reanalysis product</b>, not a sensor
reading. Compared against OpenAQ ground truth it is biased low. We did
not correct for this, because correcting against two cities' sensors
would overfit the correction to those two cities. The honest position
is to report the bias and label every value with its source.</p>

<h3>2.4 Versioning</h3>
<p>Every dataset is tracked with <b>DVC</b> against a DagsHub
S3-compatible remote, and every training run records the dataset's
DVC md5 as <code>dataset_version</code>. This is what lets us say that
three people on three laptops trained on the same bytes &mdash; and
it is what caught the comparability problem described in &sect;5.</p>
""",
    )
)

# ── 3 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s3",
        "3",
        "Feature engineering",
        """
<p>100 features, built from the raw 26 columns.</p>

<table class="grid">
<tr><th>Group</th><th>Count</th><th>Why it is there</th></tr>
<tr><td>Weather &amp; chemistry, current hour</td><td>31</td>
<td>the physical state driving dispersion</td></tr>
<tr><td>Lags (1 h &rarr; 168 h)</td><td>21</td>
<td>PM2.5 autocorrelation is &asymp;0.9 at 1 h and decays slowly</td></tr>
<tr><td>Rolling windows</td><td>20</td>
<td>recent level <i>and</i> volatility</td></tr>
<tr><td>Binary regime flags</td><td>11</td>
<td>sharp regime changes a tree can split on cheaply</td></tr>
<tr><td>Cyclical encodings</td><td>6</td>
<td>hour 23 and hour 0 are adjacent; integers place them 23 apart</td></tr>
<tr><td>Static per-city</td><td>4</td>
<td>continuous city identity &mdash; why unseen cities can be served</td></tr>
<tr><td>Calendar integers</td><td>4</td>
<td>raw ordinals alongside the cyclical pair</td></tr>
<tr><td>Spatial</td><td>2</td>
<td>pollution advects between nearby cities</td></tr>
<tr><td>Horizon</td><td>1</td>
<td>makes one model serve 1 / 6 / 12 / 24 h</td></tr>
</table>

<p>Two derived features are worth naming.
<code>ventilation_index</code> is wind speed multiplied by
boundary-layer height &mdash; the atmosphere's capacity to disperse
pollution &mdash; and together with <code>log_ventilation</code> it
encodes the winter-inversion mechanism directly, rather than making
the model rediscover it from raw wind and temperature.</p>

<div class="callout">
<b>Why unseen cities still work.</b> City identity is encoded
<i>continuously</i> &mdash; latitude, longitude, elevation,
population &mdash; not as a categorical ID. A city absent from
training is not an unknown category; it is a point in a space the
model has already learned. That is why the dashboard serves all 134
cities from a model trained on 108.
</div>

<h3>Leakage prevention</h3>
<p>The highest-risk area in any time-series project, so it is enforced
by <b>tests</b> rather than by care. Lags and rolling windows are
computed per city and shifted strictly into the past; the splits are
chronological; and a test asserts that the feature set the API builds
at serving time matches the one used at training time, name for name
and order for order.</p>
""",
    )
)

# ── 4 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s4",
        "4",
        "The model",
        """
<h3>4.1 Choice and configuration</h3>
<p><b>XGBoost</b>, configured in <code>configs/model_params.yaml</code>:</p>
<table class="grid">
<tr><th>Parameter</th><th>Value</th><th>Reason</th></tr>
<tr><td><code>objective</code></td><td><code>reg:absoluteerror</code></td>
<td>the target is strongly right-skewed; squared error lets the thin
upper tail dominate and drags predictions up for the ordinary hours
that are most of the data</td></tr>
<tr><td><code>max_depth</code></td><td>8</td><td></td></tr>
<tr><td><code>learning_rate</code></td><td>0.05</td><td></td></tr>
<tr><td><code>n_estimators</code></td><td>400</td>
<td>an upper bound &mdash; early stopping at 50 rounds decides the real number</td></tr>
<tr><td><code>subsample</code> / <code>colsample_bytree</code></td><td>0.8 / 0.8</td><td></td></tr>
<tr><td><code>min_child_weight</code></td><td>5</td><td></td></tr>
<tr><td><code>random_state</code></td><td>42</td><td>reproducibility</td></tr>
</table>

<p>Gradient-boosted trees rather than a deep sequence model because
the signal is dominated by tabular interactions between lags and
weather, the dataset is wide and shallow in time per city, and a tree
ensemble trains in about half an hour on a laptop &mdash; which is the
hardware the team actually has.</p>

<h3>4.2 Splits</h3>
<table class="grid">
<tr><th>Split</th><th>Rows</th><th>Period</th></tr>
<tr><td>Train</td><td>10,679,040</td><td>&rarr; 2025-05-31</td></tr>
<tr><td>Validation</td><td>2,218,752</td><td>2025-06-01 &rarr; 2025-12-31</td></tr>
<tr><td>Test</td><td>3,437,532</td><td>2026-01-01 &rarr; 2026-11-28</td></tr>
</table>
<p>Chronological, never random. The test set is the most recent
period, so the reported error is the error on data the model could not
have seen &mdash; the same situation it faces in production.</p>
""",
    )
)

# ── 5 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s5",
        "5",
        "Results",
        """
<table class="grid headline">
<tr><th>Metric</th><th>Value</th></tr>
<tr><td><b>Test MAE</b></td><td><b>9.66 &micro;g/m&sup3;</b></td></tr>
<tr><td>Test RMSE</td><td>17.36</td></tr>
<tr><td>Test R&sup2;</td><td>0.811</td></tr>
<tr><td>Validation MAE</td><td>9.03</td></tr>
<tr><td>Persistence baseline MAE</td><td>16.68</td></tr>
<tr><td><b>Improvement over baseline</b></td><td><b>+42.0%</b></td></tr>
<tr><td>Training time</td><td>2,286 s (38 min, laptop CPU)</td></tr>
<tr><td>Registry version</td><td><code>pm25-forecaster</code> v2</td></tr>
</table>

<h3>5.1 Error grows with horizon, as it should</h3>
<table class="grid">
<tr><th>Horizon</th><th>Test MAE</th></tr>
<tr><td>+1 h</td><td>3.04</td></tr>
<tr><td>+24 h</td><td>12.74</td></tr>
</table>
<p>A model whose 24-hour error matched its 1-hour error would be a
model that had learned nothing about time.</p>

<h3>5.2 The MAE rose from 8.25 to 9.66 &mdash; and that is not a regression</h3>
<p>This is the most important paragraph in the report, because the
headline number moved in the wrong direction and the honest
explanation is not obvious.</p>

<p>The 8.25 was measured on an <b>84-city</b> dataset. This run is
measured on <b>108</b>, and the added cities include the volatile air
of the lower Indus belt. The persistence baseline is the control for
exactly this: scored on the same test split it moved from 14.04 to
<b>16.68</b>, so <b>the forecasting problem itself became 19%
harder</b>. Against that harder problem the model's relative skill
went <i>up</i>.</p>

<p><b>We then checked that argument rather than leaving it as an
argument.</b> The previously deployed model was re-scored on the
candidate's own test split &mdash; the only comparison between the two
that means anything:</p>

<table class="grid">
<tr><th>On the same 3,437,532 test rows</th><th>Test MAE</th><th>Test R&sup2;</th></tr>
<tr><td>v1 (trained on 84 cities)</td><td>9.7679</td><td>0.8053</td></tr>
<tr><td><b>v2 (trained on 108 cities)</b></td><td><b>9.6632</b></td><td><b>0.8114</b></td></tr>
</table>

<p>Like for like, <b>v2 is better</b>. The apparent regression was
entirely an artefact of comparing scores from two different test sets
&mdash; which is precisely why <code>dataset_version</code> is
recorded on every run.</p>

<h3>5.3 Baselines</h3>
<p>Persistence, seasonal naive and rolling mean were all run on the
current dataset. Ridge, decision tree and global mean do not fit in
16 GB of memory at this scale and remain scored on the older dataset;
this is recorded as an open item rather than quietly omitted.</p>
""",
    )
)

# ── 6 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s6",
        "6",
        "Experiment tracking and the model registry",
        f"""
<p>All experiments are tracked on a <b>shared MLflow server hosted on
DagsHub</b>, so three people training on three laptops write to one
place and can be compared directly. Every run is tagged with the
member who launched it.</p>

<p>Tracked per run: parameters, metrics for every horizon, the
dataset's DVC md5, the git commit, the model signature, and an input
example.</p>

{img("screenshots/05-mlflow-registry/experiments_by_member.png",
     "The shared MLflow experiment page on DagsHub. The populated "
     "<i>member</i> column is the point: every run is attributable, "
     "and runs from different machines are directly comparable "
     "because they record the dataset version they used.")}

{img("screenshots/05-mlflow-registry/model_version_governance.png",
     "The model registry. Versions carry stage transitions and "
     "governance tags &mdash; who approved a promotion, when, whether "
     "the quality gate passed, and if it was overridden, the reason "
     "recorded at the time.")}

<div class="callout">
<b>The comparability problem, found the hard way.</b> Two early runs
predate DVC tracking and were trained on a superseded feature table.
They are tagged <code>dataset_provenance: pre-dvc-tracking</code> and
<b>kept rather than deleted</b>, because the discrepancy is the
clearest demonstration we have of why the dataset needed versioning in
the first place.
</div>

<p class="links">Live experiment tracking:
<a href="{MLFLOW}">{MLFLOW}</a></p>
""",
    )
)

# ── 7 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s7",
        "7",
        "The quality gate",
        """
<p>A model is not deployable just because it trained. Promotion to
production runs through a single function that every entry point
&mdash; the Airflow DAG, the Kubeflow pipeline and the CLI &mdash;
must call, so the gate cannot be bypassed by using a different door.</p>

<p>The gate checks that the candidate beats the deployed model by a
margin, that it beats the persistence baseline, and that its metrics
are present and sane. <b>14 runs have been rejected by it and never
registered.</b></p>

<h3>The gate said no, and it was right to</h3>
<p>Our v2 candidate was <i>rejected</i>. It scored 9.66 against the
incumbent's recorded 8.25 &mdash; a 17% regression, on the face of
it. But the two numbers came from different test sets (&sect;5.2), and
the gate compares a single number it cannot put in context.</p>

<p>Rather than weaken the gate, we did two things. We re-scored the
incumbent on the candidate's test split to get a real comparison, and
we added an <b>audited break-glass override</b>: promotion over the
gate's objection is possible, but it is impossible to do quietly. It
requires a written reason, and it writes
<code>gate_overridden</code>, <code>override_reason</code> and the
full list of <code>gate_objections</code> onto the model version as
permanent tags.</p>

<div class="callout">
<b>Why this matters more than a passing gate.</b> A gate that only
ever approves is decoration. A gate that blocks a model you believe in
forces you either to prove the belief or to record that you overrode
it. We did both, and the record is still attached to the deployed
version.
</div>
""",
    )
)

# ── 8 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s8",
        "8",
        "Orchestration",
        f"""
<p>Two orchestrators, because the requirement asks for scheduled
pipelines and we wanted the comparison.</p>

<h3>8.1 Airflow</h3>
<p>Four DAGs: hourly ingestion, daily retraining, a full ML
orchestrator and a retraining trigger.</p>

{img("screenshots/01-airflow/dag_list.png",
     "All four DAGs registered in Airflow with owners, schedules and "
     "run history.")}

{img("screenshots/01-airflow/daily_retrain_graph.png",
     "A complete run of <code>daily_retrain_dag</code>. Read the "
     "colours carefully: <code>promote_candidate</code> is "
     "<b>skipped</b> while <code>keep_champion</code> <b>succeeds</b>. "
     "The pipeline trained a model, the quality gate judged it not "
     "good enough, and the DAG kept the existing champion. This is "
     "the gate working inside the automation, not a failure.")}

<h3>8.2 Kubeflow</h3>
<p>The same pipeline expressed as Kubeflow components, executed
locally.</p>

{img("screenshots/02-kubeflow/pipeline_run.png",
     "A Kubeflow pipeline run: ingest, validate, build features, "
     "train, evaluate, gate.")}
""",
    )
)

# ── 9 ─────────────────────────────────────────────────────────
parts.append(
    section(
        "s9",
        "9",
        "Containers and Kubernetes",
        f"""
<p>The API and the dashboard are both containerised. Kubernetes
manifests cover a Deployment, Service, HorizontalPodAutoscaler,
PodDisruptionBudget and NetworkPolicy, demonstrated on minikube.</p>

{img("screenshots/03-kubernetes/pods_3_running.png",
     "Three replicas running with readiness and liveness probes "
     "passing.")}

{img("screenshots/03-kubernetes/pod_killed_and_replaced.png",
     "Self-healing: a pod is deleted and Kubernetes replaces it "
     "automatically, with no manual intervention and no downtime for "
     "the Service.")}

{img("screenshots/03-kubernetes/scaled_to_5.png",
     "Horizontal scaling from 3 replicas to 5 and back.")}

<div class="callout">
<b>Why Kubernetes stays on minikube and not on AWS.</b> A managed
Kubernetes control plane (EKS) costs roughly <b>$73 per month just to
exist</b>, before a single workload runs. That is not a defensible use
of a student credit budget, and the orchestration requirement is
demonstrated equally well locally. The cloud deployment (&sect;13)
therefore runs Docker Compose on one small instance &mdash; a
deliberate engineering trade-off, documented rather than hidden.
</div>
""",
    )
)

# ── 10 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s10",
        "10",
        "Monitoring and drift detection",
        f"""
<p>The API exposes Prometheus metrics: request counts, latency
histograms, prediction distributions, upstream data age and the
deployed model version. Prometheus scrapes them; Grafana displays
them; alert rules fire on real conditions.</p>

{img("screenshots/04-monitoring/grafana_dashboard.png",
     "The Grafana dashboard: request rate, latency and prediction "
     "distribution for the serving API.")}

{img("screenshots/04-monitoring/prometheus_alerts_inactive.png",
     "Prometheus alert rules loaded and healthy &mdash; the normal "
     "state, shown so the firing state below can be compared against "
     "it.")}

{img("screenshots/04-monitoring/prometheus_alert_firing.png",
     "The same rules with an alert actively firing, triggered "
     "deliberately to prove the path works end to end rather than "
     "merely being configured.")}

<h3>Drift detection</h3>
{img("screenshots/04-monitoring/evidently_drift_report.png",
     "An Evidently drift report comparing a recent window against the "
     "training reference distribution.")}

<p>The retraining trigger was <b>wrong and was fixed</b>. It
originally recommended retraining on any detected drift, which fires
on ordinary seasonal movement and would have retrained constantly. It
now thresholds on the <b>Population Stability Index</b>, and the fix
was verified against three scenarios:</p>

<table class="grid">
<tr><th>Scenario</th><th>PSI</th><th>Retrain recommended?</th></tr>
<tr><td>Control (two adjacent weeks)</td><td>0.125</td><td><b>no</b></td></tr>
<tr><td>Seasonal shift (90 d vs 14 d)</td><td>0.25</td><td>yes</td></tr>
<tr><td>Simulated smog event</td><td>0.75</td><td>yes</td></tr>
</table>
""",
    )
)

# ── 11 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s11",
        "11",
        "Testing and CI/CD",
        f"""
<p><b>315 tests</b>, run on every push by GitHub Actions: lint, the
full test suite with coverage, and a Docker build that is gated behind
them. 314 pass; one is skipped unless a Postgres instance is provided
for the ETL integration test.</p>

{img("screenshots/06-ci/test_failure_detail.png",
     "CI catching a real defect on <code>main</code>. The failing "
     "assertion is visible in full, along with the coverage figure "
     "and the Docker build blocked behind it.")}

{img("screenshots/06-ci/red_then_green.png",
     "The workflow history: red, then green after the fix.")}

<div class="callout">
<b>This is the strongest evidence in the document.</b> A test asserted
that the API's upstream back-off is always longer than 65 seconds
&mdash; which is false during the last 35 seconds of any hour. CI
caught it on <code>main</code>, the test was rewritten against a
frozen clock, and the next run went green. A wall of passing builds
proves nothing; a gate that caught a genuine time-dependent bug, and a
team that fixed it properly rather than deleting the test, proves the
process works.
</div>
""",
    )
)

# ── 12 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s12",
        "12",
        "Serving and the dashboard",
        f"""
<p>A Flask API served by gunicorn, with endpoints for health, model
metadata, single predictions and a full national forecast. The model
is loaded from a mounted file rather than fetched from the registry at
runtime, so the serving path imports neither MLflow nor Postgres and
carries no credentials.</p>

<p>The React dashboard calls the API on the <b>same origin</b> through
nginx, so there is no CORS to configure and no API hostname baked into
the bundle. Moving the site to a different address needs no rebuild.</p>

{img("screenshots/00-dashboard/live_dashboard.png",
     "The live dashboard at " + LIVE + " &mdash; national average and "
     "AQI, most polluted and cleanest cities, a map of all 134 cities "
     "at the selected horizon, distribution by EPA category, "
     "per-province means, population exposure, and the relationship "
     "between elevation and air quality. The header shows the "
     "deployed model (<code>xgboost v2</code>) and the data age.",
     full=True)}

<p>Note what the interface admits: the footer carries the deployed
model version and its MAE, and the header shows how old the data is.
A dashboard that hides its own uncertainty is worse than no
dashboard.</p>
""",
    )
)

# ── 13 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s13",
        "13",
        "Cloud deployment",
        f"""
<p class="lead">Live at <a href="{LIVE}">{LIVE}</a></p>

<p>One AWS EC2 <code>t4g.small</code> (2 vCPU Arm / Graviton, 2 GB
memory, Ubuntu 24.04) in <code>ap-southeast-2</code>, running two
containers via Docker Compose: nginx serving the React build and
proxying the API on one origin, with the API itself unpublished so
port 80 is the only way in.</p>

{img("screenshots/07-aws-deployment/ec2_instance_running.png",
     "The EC2 instance <code>airwatch-server</code> running.")}

{img("screenshots/07-aws-deployment/security_groups.png",
     "Security groups. <code>airwatch-sg</code> carries exactly two "
     "inbound rules: HTTP from anywhere, and SSH restricted to a "
     "single address.")}

{img("screenshots/07-aws-deployment/ebs_volume_30gb.png",
     "The 30 GiB gp3 root volume, in use and healthy. The account ID "
     "is redacted because this repository is public.")}

<h3>13.1 Cost control</h3>
<p>The budget was $100 of credits and a requirement to stay up for at
least six weeks. Planned spend is about <b>$33</b>.</p>

<table class="grid">
<tr><th>Item</th><th>Six weeks</th></tr>
<tr><td><code>t4g.small</code> instance</td><td>~$23</td></tr>
<tr><td>30 GB gp3 storage</td><td>~$4.30</td></tr>
<tr><td>Public IPv4 address</td><td>~$5.40</td></tr>
<tr><td>Data transfer out</td><td>$0 (100 GB/month free)</td></tr>
<tr><td><b>Total</b></td><td><b>~$33</b></td></tr>
</table>

{img("screenshots/07-aws-deployment/credits_and_plan.png",
     "The account plan and credit balance: $120 remaining against a "
     "$33 plan, and 182 days of plan life against a six-week need. "
     "Note the balance box &mdash; <i>no charges while on the free "
     "plan</i>, amount due $0.00.")}

{img("screenshots/07-aws-deployment/budgets.png",
     "Two cost budgets. <code>airwatch-monthly</code> at $25 with "
     "alerts at 50% and 80% actual and 100% forecasted; "
     "<code>airwatch-tripwire</code> at $5, deliberately set low so it "
     "fires early in normal running and proves the alert emails "
     "actually arrive. An alert nobody has ever seen work is not "
     "protection.")}

{img("screenshots/07-aws-deployment/cost_explorer.png",
     "Cost Explorer: total cost $0.00, entirely covered by credits.")}

<h3>13.2 The three services that destroy student credit budgets</h3>
<p>Named explicitly in the runbook, because each is one careless click
away and none of them is needed here:</p>
<table class="grid">
<tr><th>Service</th><th>Cost</th><th>Why people create it by accident</th></tr>
<tr><td>NAT Gateway</td><td>~$32/month</td><td>appears automatically when you create a &ldquo;custom VPC&rdquo;; we use the default VPC, which is free</td></tr>
<tr><td>Load Balancer</td><td>~$16/month</td><td>sounds necessary; it is not, with one server</td></tr>
<tr><td>EKS</td><td>~$73/month to exist</td><td>the repository contains Kubernetes manifests, so the temptation is real</td></tr>
</table>

<h3>13.3 What the deployment deliberately does not do</h3>
<ul>
<li><b>No HTTPS.</b> The site is addressed by IP, and a certificate
needs a domain name. Browsers will say <i>Not secure</i>. We state
this rather than implying the deployment is production-grade.</li>
<li><b>One server, no autoscaling.</b> If it fails, the site is down.
That is the honest consequence of choosing not to pay for a load
balancer.</li>
<li><b>No credentials on the host.</b> The model and the fallback data
are copied in with <code>scp</code> rather than pulled with
<code>dvc pull</code>, specifically so that no DagsHub token ever
lands on a public-facing server.</li>
</ul>

<p>The full runbook &mdash; every click, every command, and every trap
we actually hit &mdash; is <code>Documents/DEPLOYMENT.md</code> in the
repository.</p>
""",
    )
)

# ── 14 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s14",
        "14",
        "Security",
        """
<ul>
<li>The repository is <b>fully public</b>, and no secret has ever been
committed to it. <code>.env</code> is gitignored;
<code>.env.example</code> contains placeholders only.</li>
<li>The serving stack <b>needs no secrets at all</b>. The model is read
from a mounted read-only file and the upstream weather API takes no
key, so there is nothing to steal from the server even if it were
compromised.</li>
<li>The API container runs <b>read-only</b>, with
<code>no-new-privileges</code>, a tmpfs for <code>/tmp</code> and a
memory limit.</li>
<li>The API is <b>not published</b> to the host. Only nginx is
reachable, and <code>/metrics</code> is explicitly denied from
outside.</li>
<li>SSH is restricted to a single address. Monitoring, when enabled,
binds to loopback only and is reached over an SSH tunnel rather than
by opening ports.</li>
<li>The AWS account ID was redacted from one screenshot before
publication.</li>
</ul>
""",
    )
)

# ── 15 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s15",
        "15",
        "Limitations",
        """
<p>Stated plainly, because a report that claims no limitations is not
credible.</p>
<ol>
<li><b>The target is a reanalysis product, not sensor truth</b>, and it
reads low against the two cities where ground sensors exist.</li>
<li><b>26 of 134 cities have no training history.</b> They are served
through continuous city encoding, which works, but they have never
been validated against their own data.</li>
<li><b>Ridge, decision-tree and global-mean baselines</b> do not fit in
16 GB at the current dataset scale and are still scored on the older
dataset.</li>
<li><b>Two historical MLflow runs are not comparable</b> with current
ones. They are tagged and kept deliberately.</li>
<li><b>No HTTPS</b> on the deployment, and a single point of failure.</li>
<li><b>The deployed model was promoted over a quality-gate
objection</b>, with the reason recorded. We believe the re-scoring
evidence justifies it; a reader is entitled to disagree, which is
exactly why the override is logged rather than hidden.</li>
</ol>
""",
    )
)

# ── 16 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s16",
        "16",
        "Status against the requirements",
        """
<table class="grid status">
<tr><th>Requirement</th><th>Status</th></tr>
<tr><td>Data collection from a real source</td><td class="ok">Done &mdash; 4.09 M rows, 108 cities, 4+ years</td></tr>
<tr><td>Data versioning</td><td class="ok">Done &mdash; DVC &rarr; DagsHub, md5 recorded per run</td></tr>
<tr><td>Feature engineering</td><td class="ok">Done &mdash; 100 features, leakage enforced by tests</td></tr>
<tr><td>Feature store</td><td class="ok">Done &mdash; Feast</td></tr>
<tr><td>Experiment tracking</td><td class="ok">Done &mdash; shared MLflow, tagged per member</td></tr>
<tr><td>Model comparison</td><td class="ok">Done &mdash; XGBoost vs LightGBM/XGBoost residual blend, plus baselines</td></tr>
<tr><td>Model registry with stages</td><td class="ok">Done &mdash; with governance tags</td></tr>
<tr><td>A quality gate that can block</td><td class="ok">Done &mdash; 14 runs rejected and never registered</td></tr>
<tr><td>Orchestration</td><td class="ok">Done &mdash; Airflow (4 DAGs) and Kubeflow</td></tr>
<tr><td>Containerisation</td><td class="ok">Done &mdash; API and frontend</td></tr>
<tr><td>Kubernetes with scaling and self-healing</td><td class="ok">Done &mdash; minikube, 3&rarr;5&rarr;3, pod-kill recovery</td></tr>
<tr><td>Monitoring and alerting</td><td class="ok">Done &mdash; Prometheus, Grafana, alert fired</td></tr>
<tr><td>Drift detection and retraining trigger</td><td class="ok">Done &mdash; Evidently, PSI-thresholded, verified on 3 scenarios</td></tr>
<tr><td>Automated testing and CI/CD</td><td class="ok">Done &mdash; 314 passing, CI caught a real defect</td></tr>
<tr><td>API</td><td class="ok">Done &mdash; Flask + gunicorn</td></tr>
<tr><td>Interactive dashboard</td><td class="ok">Done &mdash; React, map, charts, horizon selector</td></tr>
<tr><td>Cloud deployment</td><td class="ok">Done &mdash; AWS EC2, live and public</td></tr>
<tr><td>Reproducible by a stranger from the README</td><td class="ok">Done</td></tr>
</table>

<h3>Open items, stated rather than hidden</h3>
<ol>
<li>Ridge, decision-tree and global-mean baselines on the current
dataset &mdash; blocked on memory, not on effort.</li>
<li>Backfill of the remaining 26 cities.</li>
<li>Three stale MLflow runs still displaying as <i>Running</i>.</li>
</ol>
""",
    )
)

# ── 17 ────────────────────────────────────────────────────────
parts.append(
    section(
        "s17",
        "17",
        "How to reproduce this",
        f"""
<p>Everything below starts from a clean clone. No API key is required
at any point &mdash; Open-Meteo, the data source, needs no account.</p>

<pre><code>git clone {REPO}
cd Pakistan-AirWatch-AI
conda env create -f environment.yml
conda activate airwatch

# get the exact dataset the models were trained on
dvc pull

# or rebuild it from scratch
dvc repro

# train
python -m src.models.train_base

# serve
python -m src.models.registry export-production
python -m src.serving.app

# the dashboard, in a second terminal
cd frontend &amp;&amp; npm install &amp;&amp; npm run dev</code></pre>

<p>Or with Docker:</p>
<pre><code>docker compose up -d --build
curl localhost:5000/health</code></pre>

<p>And to deploy it as we did, follow
<code>Documents/DEPLOYMENT.md</code> start to finish.</p>

<p class="links">Every link for this project &mdash; the live
application, the repository, the experiment server and the DVC remote
&mdash; is on the title page.</p>
""",
    )
)


# ══════════════════════════════════════════════════════════════
# Assemble
# ══════════════════════════════════════════════════════════════

toc_html = "\n".join(
    f'<li><a href="#{sid}"><span class="tnum">{n}</span>'
    f'<span class="tt">{t}</span></a></li>'
    for sid, n, t in TOC
)

today = datetime.date.today().strftime("%d %B %Y")

arch = img(
    "Documents/architecture.png",
    "System architecture: ingestion, validation, feature building, "
    "training, the registry and gate, serving, and monitoring.",
    full=True,
)

HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Pakistan AirWatch AI — Project Documentation</title>
<style>
  @page {{ size: A4; margin: 16mm 14mm 18mm 14mm; }}
  @page :first {{ margin: 0; }}

  * {{ box-sizing: border-box; }}
  html {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  body {{
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 10.2pt; line-height: 1.55; color: #1b1f24;
    margin: 0;
  }}
  a {{ color: #0b63c5; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  code {{
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 0.88em; background: #f2f4f7;
    padding: 1px 4px; border-radius: 3px;
  }}
  pre {{
    background: #12161c; color: #e6edf3; padding: 12px 14px;
    border-radius: 6px; font-size: 8.6pt; line-height: 1.5;
    overflow-x: auto; white-space: pre-wrap;
  }}
  pre code {{ background: none; color: inherit; padding: 0; }}

  /* ── cover ───────────────────────────────────────────── */
  .cover {{
    height: 297mm; padding: 30mm 24mm 20mm 24mm;
    background: #fff; color: #1b1f24;
    page-break-after: always; position: relative;
    border-top: 4pt solid #0d1b2a;
  }}
  .cover .tag {{
    font-size: 8pt; letter-spacing: 2.4px; text-transform: uppercase;
    color: #6b7a8c; margin-bottom: 20px;
  }}
  .cover h1 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 33pt; line-height: 1.12; margin: 0 0 14px 0;
    font-weight: 400; color: #0d1b2a; letter-spacing: -0.2px;
  }}
  .cover .sub {{
    font-size: 12pt; line-height: 1.5; color: #44515f;
    max-width: 118mm; margin-bottom: 26px;
  }}
  .cover hr {{
    border: none; border-top: 1px solid #d5dbe2; margin: 0 0 24px 0;
  }}

  .block {{ margin-bottom: 24px; }}
  .block h3 {{
    font-size: 7.8pt; letter-spacing: 2px; text-transform: uppercase;
    color: #6b7a8c; margin: 0 0 9px 0; font-weight: 600;
  }}
  .block table {{
    width: 100%; border-collapse: collapse; margin: 0; font-size: 10pt;
  }}
  .block td {{
    border: none; border-bottom: 1px solid #edf0f3;
    padding: 7px 0; vertical-align: baseline;
  }}
  .block tr:last-child td {{ border-bottom: none; }}
  .block td.k {{
    width: 42mm; color: #6b7a8c; font-size: 9pt;
  }}
  .block td.roll {{
    width: 28mm; text-align: right; color: #44515f;
    font-family: Consolas, monospace; font-size: 9.4pt;
  }}
  .block td a {{ word-break: break-all; font-size: 9.4pt; }}
  .block td.name {{ font-weight: 600; }}

  .primary td {{ border-bottom: none; padding: 0; }}
  .primary {{
    border: 1px solid #c8d4e0; border-left: 4px solid #0d1b2a;
    border-radius: 3px; padding: 13px 16px; margin-bottom: 24px;
  }}
  .primary .lbl {{
    font-size: 7.8pt; letter-spacing: 2px; text-transform: uppercase;
    color: #6b7a8c; display: block; margin-bottom: 4px;
  }}
  .primary a {{ font-size: 13pt; font-weight: 600; }}

  .stats {{
    display: flex; border-top: 1px solid #d5dbe2;
    border-bottom: 1px solid #d5dbe2; margin-bottom: 24px;
  }}
  .stats div {{
    flex: 1; padding: 11px 6px 11px 0;
  }}
  .stats .v {{
    font-size: 14pt; font-weight: 700; display: block; color: #0d1b2a;
    font-family: Georgia, serif;
  }}
  .stats .k {{
    font-size: 6.9pt; letter-spacing: 0.9px; text-transform: uppercase;
    color: #6b7a8c;
  }}

  .note {{
    position: absolute; left: 24mm; right: 24mm; bottom: 20mm;
    background: #f7f9fb; border: 1px solid #e3e8ee;
    border-left: 3px solid #6b7a8c; border-radius: 3px;
    padding: 12px 16px; font-size: 8.6pt; line-height: 1.55;
    color: #44515f;
  }}
  .note b {{ color: #1b1f24; }}

  /* ── contents ────────────────────────────────────────── */
  .contents {{ page-break-after: always; }}
  .contents ol {{ list-style: none; padding: 0; margin: 0; }}
  .contents li {{ margin: 0; }}
  .contents a {{
    display: flex; align-items: baseline; gap: 10px;
    padding: 7px 2px; border-bottom: 1px solid #eceff3;
    color: #1b1f24;
  }}
  .contents .tnum {{
    min-width: 26px; font-weight: 700; color: #2c5f87;
    font-family: Consolas, monospace;
  }}

  /* ── body ────────────────────────────────────────────── */
  section {{ page-break-before: always; }}
  h2 {{
    font-size: 17pt; margin: 0 0 14px 0; padding-bottom: 8px;
    border-bottom: 2.5px solid #2c5f87; color: #0d1b2a;
    display: flex; align-items: baseline; gap: 10px;
  }}
  h2 .num {{
    font-size: 12pt; color: #6b7a8c; font-family: Consolas, monospace;
  }}
  h3 {{
    font-size: 11.5pt; margin: 20px 0 8px 0; color: #1b3a5c;
  }}
  p {{ margin: 0 0 10px 0; }}
  p.lead {{ font-size: 11.5pt; }}
  ul, ol {{ margin: 0 0 10px 0; padding-left: 20px; }}
  li {{ margin-bottom: 5px; }}

  table {{
    width: 100%; border-collapse: collapse; margin: 10px 0 14px 0;
    font-size: 9.3pt; page-break-inside: avoid;
  }}
  td, th {{
    border: 1px solid #dde2e8; padding: 6px 9px; text-align: left;
    vertical-align: top;
  }}
  th {{ background: #eef2f6; font-weight: 600; color: #0d1b2a; }}
  table.grid tr:nth-child(even) td {{ background: #fafbfc; }}
  table.headline td:last-child {{ font-family: Consolas, monospace; }}
  table.status td.ok {{ color: #15803d; font-weight: 600; }}

  .callout {{
    background: #f3f8fd; border-left: 4px solid #2c5f87;
    border-radius: 0 6px 6px 0; padding: 11px 15px;
    margin: 14px 0; font-size: 9.6pt; page-break-inside: avoid;
  }}

  figure.fig {{
    margin: 16px 0; page-break-inside: avoid; text-align: center;
  }}
  figure.fig img {{
    max-width: 100%; max-height: 118mm; border: 1px solid #d5dbe2;
    border-radius: 5px; object-fit: contain;
  }}
  figure.fig.full {{ page-break-before: auto; }}
  figure.fig.full img {{ max-height: 215mm; }}
  figcaption {{
    font-size: 8.5pt; color: #51606f; margin-top: 7px;
    text-align: left; line-height: 1.45;
  }}
  .links {{ font-size: 9pt; color: #51606f; }}
</style>
</head>
<body>

<div class="cover">
  <div class="tag">Project Documentation</div>
  <h1>Pakistan AirWatch AI</h1>
  <div class="sub">Hourly PM2.5 forecasting for Pakistani cities,
  built as an end-to-end MLOps system &mdash; from versioned data and
  tracked experiments through a quality gate, a containerised API and
  an interactive dashboard, to a public cloud deployment.</div>
  <hr>

  <div class="primary">
    <span class="lbl">Live application</span>
    <a href="{LIVE}">{LIVE}</a>
  </div>

  <div class="block">
    <h3>Submitted by</h3>
    <table>
      <tr><td class="name">Muhammad Hassan Saboor</td><td class="roll">25L-8014</td></tr>
      <tr><td class="name">Mudassar Zulfiqar</td><td class="roll">24L-8000</td></tr>
      <tr><td class="name">Ifraz Shoaib</td><td class="roll">24L-8011</td></tr>
    </table>
  </div>

  <div class="block">
    <h3>Project resources</h3>
    <table>
      <tr><td class="k">Source repository</td>
          <td><a href="{REPO}">{REPO}</a></td></tr>
      <tr><td class="k">Experiment tracking</td>
          <td><a href="{MLFLOW}">{MLFLOW}</a></td></tr>
      <tr><td class="k">Data &amp; model versioning</td>
          <td><a href="{DAGSHUB}">{DAGSHUB}</a></td></tr>
      <tr><td class="k">Deployment runbook</td>
          <td>Documents/DEPLOYMENT.md</td></tr>
      <tr><td class="k">Compiled</td><td>{today}</td></tr>
    </table>
  </div>

  <div class="stats">
    <div><span class="v">134</span><span class="k">cities</span></div>
    <div><span class="v">4.09 M</span><span class="k">rows</span></div>
    <div><span class="v">100</span><span class="k">features</span></div>
    <div><span class="v">9.66</span><span class="k">test MAE</span></div>
    <div><span class="v">+42%</span><span class="k">vs baseline</span></div>
    <div><span class="v">314</span><span class="k">tests</span></div>
  </div>

  <div class="note">
    <b>A note on tool use.</b> We used Claude as an assistant for some
    code writing and for formatting this documentation. The project
    design, the data decisions, the modelling choices, the analysis and
    every conclusion in this document are our own, and all three of us
    worked across the whole system rather than dividing it into
    separate pieces.
  </div>
</div>

<div class="contents">
  <h2><span class="num">&mdash;</span>Contents</h2>
  <ol>{toc_html}</ol>

  <h3>The project in one paragraph</h3>
  <p>We collect hourly weather and air-chemistry data for Pakistani
  cities, version it with DVC, build 100 features from it, train an
  XGBoost model to forecast PM2.5 at four horizons, track every
  experiment on a shared MLflow server, gate promotion to production
  on measured improvement, orchestrate the whole thing with Airflow
  and Kubeflow, serve it through a containerised API behind a React
  dashboard, monitor it with Prometheus, Grafana and Evidently, test
  it with 314 automated tests in CI, and deploy it to AWS where it is
  publicly reachable right now.</p>

  {arch}
</div>

{"".join(parts)}

</body>
</html>
"""

OUT.write_text(HTML, encoding="utf-8")
size_mb = OUT.stat().st_size / 1e6
print(f"figures embedded : {_fig_n}")
print(f"sections         : {len(TOC)}")
print(f"html written     : {OUT}  ({size_mb:.1f} MB)")


def to_pdf() -> bool:
    """Print OUT to PDF with whichever Chromium-family browser exists."""
    import shutil
    import subprocess

    candidates = [
        r"C:/Program Files/Google/Chrome/Application/chrome.exe",
        r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chrome"),
    ]
    browser = next((c for c in candidates if c and pathlib.Path(c).exists()), None)
    if browser is None:
        print("No Chrome or Edge found; open the HTML and print it to PDF.")
        return False

    subprocess.run(
        [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={PDF}",
            str(OUT),
        ],
        check=True,
        capture_output=True,
    )
    print(f"pdf written      : {PDF}  ({PDF.stat().st_size / 1e6:.1f} MB)")
    return True


to_pdf()
