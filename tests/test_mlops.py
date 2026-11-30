"""Tests for the MLOps layer: tracking, registry governance, drift.

No MLflow server and no network. The MLflow client is stubbed, so
these verify *our* logic — the quality gate, the promotion rules, the
rollback selection — rather than MLflow's.

The governance tests are the important ones: they assert that a bad
model genuinely cannot reach production, which is the requirement the
whole registry exists to satisfy.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src.models import registry, tracking
from src.monitoring import drift


# ──────────────────────────────────────────────────────────────
# Tracking helpers
# ──────────────────────────────────────────────────────────────
def test_git_commit_returns_a_short_sha_or_unknown():
    sha = tracking.git_commit()
    assert isinstance(sha, str)
    assert sha == "unknown" or 6 <= len(sha) <= 12


def test_git_dirty_returns_a_bool():
    assert isinstance(tracking.git_dirty(), bool)


def test_dataset_version_reads_the_dvc_md5(tmp_path):
    data = tmp_path / "features.parquet"
    (tmp_path / "features.parquet.dvc").write_text(
        "outs:\n- md5: abc123def456\n  size: 1234\n", encoding="utf-8"
    )
    assert tracking.dataset_version(data) == "abc123def456"


def test_dataset_version_reports_untracked_data(tmp_path):
    """An untracked dataset means the run is not reproducible."""
    assert tracking.dataset_version(tmp_path / "nothing.parquet") == "untracked"


# Datasets produced by a DVC *pipeline* stage have no `.dvc` sidecar --
# their hashes live in dvc.lock. Only the sidecar was read for a while,
# so every pipeline output looked untracked and every MLflow run was
# tagged `dataset_version: untracked`, which is precisely the tag that
# makes a three-member comparison table trustworthy.
LOCK = """\
schema: '2.0'
stages:
  features:
    cmd: python -m src.features.build_features
    deps:
    - path: data/raw/airquality_hourly.parquet
      md5: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    outs:
    - path: data/processed/features.parquet
      hash: md5
      md5: b3dce04aad6b7bb9d829a9ffd94edce2
      size: 1324635702
    - path: reports/feature_summary.json
      hash: md5
      md5: e4452bc2497e3f16ff742f958a2209b6
"""


def test_dataset_version_reads_the_dvc_lock_for_pipeline_outputs(monkeypatch, tmp_path):
    monkeypatch.setattr(tracking, "PROJECT_ROOT", tmp_path)
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    assert (
        tracking.dataset_version("data/processed/features.parquet")
        == "b3dce04aad6b7bb9d829a9ffd94edce2"
    )


def test_dataset_version_matches_the_right_output_in_a_multi_output_stage(
    monkeypatch, tmp_path
):
    """A stage with several outs must not return the first hash blindly."""
    monkeypatch.setattr(tracking, "PROJECT_ROOT", tmp_path)
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    assert (
        tracking.dataset_version("reports/feature_summary.json")
        == "e4452bc2497e3f16ff742f958a2209b6"
    )


def test_dataset_version_does_not_match_a_dependency(monkeypatch, tmp_path):
    """Only `outs` identify what a stage produced; deps belong to others."""
    monkeypatch.setattr(tracking, "PROJECT_ROOT", tmp_path)
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    # The raw file is a dep of `features` but the out of `ingest`, which
    # this cut-down lock omits -- so it is genuinely not recorded here.
    assert tracking.dataset_version("data/raw/airquality_hourly.parquet") == "untracked"


@pytest.mark.parametrize(
    "given",
    [
        "data/processed/features.parquet",
        r"data\processed\features.parquet",
        "./data/processed/features.parquet",
    ],
)
def test_dataset_version_normalises_separators_on_every_platform(
    monkeypatch, tmp_path, given
):
    """Same answer for every spelling, on Windows and on Linux alike.

    DVC always writes POSIX paths into dvc.lock. Normalising the lookup
    key with `Path.as_posix()` looks right and is a trap: it is
    platform dependent. On Windows a backslash is a separator so it
    converts, but on Linux a backslash is an ordinary filename
    character, so the key keeps its backslashes, never matches, and the
    dataset silently reports as `untracked` -- losing the provenance
    tag precisely where nobody is watching.

    This is the bug that passed locally and failed on the Linux CI
    runner, so the spellings are parametrised rather than trusted.
    """
    monkeypatch.setattr(tracking, "PROJECT_ROOT", tmp_path)
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    assert tracking.dataset_version(given) == "b3dce04aad6b7bb9d829a9ffd94edce2"


def test_as_posix_is_the_wrong_tool_for_this(monkeypatch, tmp_path):
    """Pin down *why* the normalisation is done with str.replace.

    Asserts the platform difference directly, so nobody "simplifies"
    the implementation back to `Path(path).as_posix()` and reintroduces
    a failure that only shows up on Linux.
    """
    from pathlib import PurePosixPath, PureWindowsPath

    windows_style = r"data\processed\features.parquet"
    expected = "data/processed/features.parquet"

    # The trap: identical call, different answers per platform.
    assert PureWindowsPath(windows_style).as_posix() == expected
    assert PurePosixPath(windows_style).as_posix() != expected

    # Plain string replacement agrees with the POSIX form everywhere.
    assert windows_style.replace("\\", "/") == expected

    monkeypatch.setattr(tracking, "PROJECT_ROOT", tmp_path)
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    assert tracking.dataset_version(windows_style) == tracking.dataset_version(expected)


def test_dataset_version_survives_a_malformed_lock(monkeypatch, tmp_path):
    """A broken lock must not crash a training run that is otherwise fine."""
    monkeypatch.setattr(tracking, "PROJECT_ROOT", tmp_path)
    (tmp_path / "dvc.lock").write_text(": not: valid: yaml: [", encoding="utf-8")
    assert tracking.dataset_version("data/processed/features.parquet") == "untracked"


def test_the_real_feature_table_is_dvc_tracked():
    """Regression guard on the committed repo, not on a fixture.

    This is the assertion that would have caught the whole problem:
    the project's own feature table must resolve to a real md5, so no
    run can be logged against an unidentified dataset again.
    """
    version = tracking.dataset_version("data/processed/features.parquet")
    assert version != "untracked", (
        "data/processed/features.parquet is not recorded in dvc.lock -- "
        "run `dvc commit` (or `dvc repro`) and commit dvc.lock"
    )
    assert len(version) == 32, f"expected an md5, got {version!r}"
    int(version, 16)  # raises unless it is hexadecimal


def test_standard_tags_include_everything_the_comparison_needs(tmp_path):
    tags = tracking.standard_tags("xgboost", tmp_path / "x.parquet")
    for key in (
        "member",
        "model_family",
        "git_commit",
        "target",
        "horizons",
        "train_end",
        "val_end",
        "dataset_version",
    ):
        assert key in tags, f"runs must be tagged with {key}"
    assert tags["model_family"] == "xgboost"


def test_standard_tags_accept_extras():
    tags = tracking.standard_tags("ridge", extra={"alpha": 1.0})
    assert tags["alpha"] == "1.0"


def test_verify_required_metrics_spots_an_incomparable_run():
    """A run missing metrics cannot be compared against the others."""
    missing = tracking.verify_required_metrics({"test_mae": 10.0})
    assert "val_mae" in missing
    assert "baseline_mae" in missing


def test_verify_required_metrics_passes_a_complete_run():
    from src.config import MODEL_CFG

    complete = dict.fromkeys(MODEL_CFG["metrics"]["required"], 1.0)
    assert tracking.verify_required_metrics(complete) == []


def test_log_metrics_safe_drops_non_finite_values(monkeypatch):
    """MLflow rejects NaN and inf; dropping them must not lose the rest."""
    logged = {}
    monkeypatch.setattr(tracking.mlflow, "log_metrics", logged.update)

    tracking.log_metrics_safe(
        {
            "good": 1.5,
            "nan": float("nan"),
            "inf": float("inf"),
            "neg_inf": float("-inf"),
            "also_good": 2.0,
        }
    )
    assert set(logged) == {"good", "also_good"}


def test_log_params_safe_stringifies(monkeypatch):
    logged = {}
    monkeypatch.setattr(tracking.mlflow, "log_params", logged.update)
    tracking.log_params_safe({"depth": 8, "none": None, "lr": 0.05})
    assert logged == {"depth": "8", "lr": "0.05"}
    assert "none" not in logged


def test_log_artifact_if_exists_skips_missing(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        tracking.mlflow, "log_artifact", lambda p, artifact_path=None: calls.append(p)
    )
    tracking.log_artifact_if_exists(tmp_path / "absent.png")
    assert calls == []

    present = tmp_path / "there.png"
    present.write_bytes(b"x")
    tracking.log_artifact_if_exists(present)
    assert len(calls) == 1


# ──────────────────────────────────────────────────────────────
# Registry: comparison
# ──────────────────────────────────────────────────────────────
def _fake_runs() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "run_id": ["r1", "r2", "r3", "r4"],
            "tags.member": ["hassan", "mudassar", "ifraz", "ifraz"],
            "tags.model_family": ["xgboost", "lightgbm", "ridge", "persistence"],
            "tags.quality_gate": ["pass", "pass", "fail", "fail"],
            "tags.mlflow.runName": ["xgb-1", "lgb-1", "ridge-1", "base-1"],
            "metrics.test_mae": [8.2, 8.9, 17.9, 14.0],
            "metrics.test_rmse": [15.3, 16.1, 28.1, 24.0],
            "metrics.test_r2": [0.80, 0.78, 0.61, 0.52],
            "metrics.mae_h1": [2.6, 2.9, 9.8, 6.9],
            "metrics.mae_h24": [10.7, 11.2, 25.0, 12.8],
            "metrics.baseline_mae": [14.0, 14.0, 14.0, 14.0],
            "metrics.improvement_pct": [41.3, 36.4, -27.8, 0.0],
            "metrics.train_seconds": [1688.0, 420.0, 30.0, 1.0],
        }
    )


def test_comparison_table_sorts_best_first(monkeypatch):
    monkeypatch.setattr(registry, "search_runs", lambda *_a, **_k: _fake_runs())
    table = registry.comparison_table()
    assert table.iloc[0]["model_family"] == "xgboost"
    assert table["test_mae"].is_monotonic_increasing


def test_comparison_table_renames_mlflow_columns(monkeypatch):
    monkeypatch.setattr(registry, "search_runs", lambda *_a, **_k: _fake_runs())
    table = registry.comparison_table()
    assert "member" in table.columns
    assert "tags.member" not in table.columns


def test_comparison_table_handles_no_runs(monkeypatch):
    monkeypatch.setattr(registry, "search_runs", lambda *_a, **_k: pd.DataFrame())
    assert registry.comparison_table().empty


def test_best_run_picks_the_lowest_test_mae(monkeypatch):
    monkeypatch.setattr(registry, "search_runs", lambda *_a, **_k: _fake_runs())
    best = registry.best_run()
    assert best["run_id"] == "r1"
    assert best["member"] == "hassan"


def test_best_run_returns_none_without_runs(monkeypatch):
    monkeypatch.setattr(registry, "search_runs", lambda *_a, **_k: pd.DataFrame())
    assert registry.best_run() is None


def test_best_run_ignores_runs_with_no_metric(monkeypatch):
    runs = _fake_runs()
    runs.loc[0, "metrics.test_mae"] = np.nan
    monkeypatch.setattr(registry, "search_runs", lambda *_a, **_k: runs)
    assert registry.best_run()["run_id"] == "r2"


# ──────────────────────────────────────────────────────────────
# Registry: governance
# ──────────────────────────────────────────────────────────────
class _Version:
    def __init__(self, version, stage, run_id, created=0):
        self.version = str(version)
        self.current_stage = stage
        self.run_id = run_id
        self.status = "READY"
        self.creation_timestamp = created


class _Run:
    def __init__(self, metrics):
        self.data = type("D", (), {"metrics": metrics, "tags": {}})()
        self.info = type("I", (), {"start_time": 0, "run_id": "x"})()


class _Client:
    """Minimal MLflow client stub recording the transitions requested."""

    def __init__(self, versions, metrics_by_run=None):
        self._versions = versions
        self._metrics = metrics_by_run or {}
        self.transitions = []
        self.tags = []

    def search_model_versions(self, _filter):
        return self._versions

    def get_model_version(self, _name, version):
        return next(v for v in self._versions if v.version == str(version))

    def get_run(self, run_id):
        return _Run(self._metrics.get(run_id, {}))

    # Both of these record the version EXACTLY as it was passed. They
    # used to coerce it with str(), which quietly made the stub more
    # forgiving than the real REST store -- an int version sails
    # through here but raises inside protobuf against a live server.
    # That difference hid a real bug that put a model into Production
    # with no `approved_by` tag, so the stub now preserves the type and
    # the tests assert on it.
    def transition_model_version_stage(self, name, version, stage, **kwargs):
        self.transitions.append((name, version, stage, kwargs))

    def set_model_version_tag(self, _name, version, key, value):
        self.tags.append((version, key, value))


def _install_client(monkeypatch, client):
    monkeypatch.setattr(registry, "client", lambda: client)


def test_list_versions_is_newest_first(monkeypatch):
    client = _Client(
        [
            _Version(1, "Archived", "r1"),
            _Version(3, "Production", "r3"),
            _Version(2, "Staging", "r2"),
        ]
    )
    _install_client(monkeypatch, client)
    versions = registry.list_versions()
    assert [v["version"] for v in versions] == [3, 2, 1]


def test_production_version_finds_the_deployed_model(monkeypatch):
    client = _Client([_Version(1, "Archived", "r1"), _Version(2, "Production", "r2")])
    _install_client(monkeypatch, client)
    assert registry.production_version()["version"] == 2


def test_production_version_is_none_when_nothing_deployed(monkeypatch):
    _install_client(monkeypatch, _Client([_Version(1, "Staging", "r1")]))
    assert registry.production_version() is None


def test_promote_to_production_rejects_a_model_failing_the_gate(monkeypatch):
    """The core governance guarantee."""
    client = _Client(
        [_Version(5, "Staging", "bad")],
        {"bad": {"test_mae": 999.0, "improvement_pct": 1.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", dict)

    with pytest.raises(RuntimeError, match="REJECTED"):
        registry.promote_to_production(5)

    assert client.transitions == [], "a rejected model must not be transitioned"


def test_promote_to_production_accepts_a_good_model(monkeypatch):
    client = _Client(
        [_Version(6, "Staging", "good")],
        {"good": {"test_mae": 8.2, "improvement_pct": 41.3}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", dict)

    assert registry.promote_to_production(6) == 6
    name, version, stage, kwargs = client.transitions[0]
    assert version == "6"
    assert stage == "Production"
    assert kwargs["archive_existing_versions"] is True


def test_promote_to_production_rejects_a_candidate_no_better_than_live(monkeypatch):
    """Stops the pipeline churning production for noise."""
    client = _Client(
        [_Version(7, "Staging", "marginal")],
        {"marginal": {"test_mae": 8.19, "improvement_pct": 41.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", lambda: {"test_mae": 8.2})

    with pytest.raises(RuntimeError, match="REJECTED"):
        registry.promote_to_production(7)
    assert client.transitions == []


def test_promotion_records_who_approved_it(monkeypatch):
    client = _Client(
        [_Version(8, "Staging", "good")],
        {"good": {"test_mae": 8.0, "improvement_pct": 42.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", dict)

    registry.promote_to_production(8, approved_by="hassan")
    keys = {key: value for _v, key, value in client.tags}
    assert keys["approved_by"] == "hassan"
    assert "promoted_at" in keys


def test_registry_calls_pass_the_version_as_a_string(monkeypatch):
    """Regression guard: MLflow's REST store needs a string version.

    An int reaches a protobuf string field and raises "bad argument
    type for built-in operation" from inside protobuf -- but only
    against a real server, and only *after* the stage transition has
    already gone through. That left a model in Production with no
    `approved_by` tag: the audit trail silently missing on the one
    operation that most needs it.

    These tests stub the MLflow client, and a stub happily accepts an
    int, which is exactly why the original bug survived a green suite.
    So assert the type we send rather than trusting the stub.
    """
    client = _Client(
        [_Version(8, "Staging", "good")],
        {"good": {"test_mae": 8.0, "improvement_pct": 42.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", dict)

    registry.promote_to_production(8, approved_by="hassan")

    assert client.tags, "no version tags were set at all"
    for version, key, _value in client.tags:
        assert isinstance(version, str), (
            f"set_model_version_tag got {type(version).__name__} for {key!r}; "
            "MLflow's REST store requires a string version"
        )
    assert client.transitions, "no stage transition was requested"
    for _name, version, _stage, _kwargs in client.transitions:
        assert isinstance(version, str), (
            "transition_model_version_stage got "
            f"{type(version).__name__}; it must be a string"
        )


# ──────────────────────────────────────────────────────────────
# Local export: the served weights must match the served provenance
# ──────────────────────────────────────────────────────────────
class _Tags:
    def __init__(self, tags):
        self.tags = tags


class _TaggedRun:
    """Just enough of an MLflow Run to carry tags."""

    def __init__(self, **tags):
        self.data = _Tags(tags)


def _candidate(root, name, run_id, payload=b"new-weights"):
    d = root / "models" / "candidates" / name
    d.mkdir(parents=True)
    (d / "metadata.json").write_text(json.dumps({"run_id": run_id}), encoding="utf-8")
    (d / "model.pkl").write_bytes(payload)
    return d


def test_export_syncs_the_pickle_from_the_matching_candidate(monkeypatch, tmp_path):
    """The crux: MLflow writes model.xgb, the loader reads model.pkl.

    Without this sync an export leaves the previous version's
    model.pkl in place while replacing metadata.json, so /model-info
    advertises the new model and the API serves the old weights.
    """
    monkeypatch.setattr(registry, "PROJECT_ROOT", tmp_path)
    _candidate(tmp_path, "xgboost-run-b", "run-b", b"weights-for-run-b")

    dest = tmp_path / "models" / "production"
    dest.mkdir(parents=True)
    (dest / "model.pkl").write_bytes(b"weights-for-run-a")  # stale

    registry._sync_pickle(
        dest, "run-b", _TaggedRun(model_family="xgboost"), from_export=False
    )
    assert (dest / "model.pkl").read_bytes() == b"weights-for-run-b"


def test_export_never_takes_a_candidate_from_a_different_run(monkeypatch, tmp_path):
    """Matched on run_id, not on directory name."""
    monkeypatch.setattr(registry, "PROJECT_ROOT", tmp_path)
    _candidate(tmp_path, "xgboost-run-a", "run-a", b"weights-for-run-a")
    monkeypatch.setattr(registry, "_pickle_from_registry", lambda *a, **k: False)

    dest = tmp_path / "models" / "production"
    dest.mkdir(parents=True)
    (dest / "model.pkl").write_bytes(b"weights-for-run-a")

    registry._sync_pickle(
        dest, "run-b", _TaggedRun(model_family="xgboost"), from_export=False
    )
    # run-a's weights are not run-b's, so nothing may be served.
    assert not (dest / "model.pkl").exists()


def test_export_deletes_a_stale_pickle_it_cannot_replace(monkeypatch, tmp_path):
    """Refusing to start beats serving weights that are not the ones
    metadata.json claims."""
    monkeypatch.setattr(registry, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(registry, "_pickle_from_registry", lambda *a, **k: False)

    dest = tmp_path / "models" / "production"
    dest.mkdir(parents=True)
    (dest / "model.pkl").write_bytes(b"stale")

    registry._sync_pickle(dest, "run-x", _TaggedRun(), from_export=False)
    assert not (dest / "model.pkl").exists()


def test_export_keeps_a_pickle_the_registry_itself_provided(monkeypatch, tmp_path):
    monkeypatch.setattr(registry, "PROJECT_ROOT", tmp_path)
    dest = tmp_path / "models" / "production"
    dest.mkdir(parents=True)
    (dest / "model.pkl").write_bytes(b"from-registry")

    registry._sync_pickle(dest, "run-y", _TaggedRun(), from_export=True)
    assert (dest / "model.pkl").read_bytes() == b"from-registry"


def test_rollback_restores_the_most_recent_archived_version(monkeypatch):
    client = _Client(
        [
            _Version(1, "Archived", "r1"),
            _Version(2, "Archived", "r2"),
            _Version(3, "Production", "r3"),
        ]
    )
    _install_client(monkeypatch, client)

    assert registry.rollback() == 2, "must restore v2, not the older v1"
    assert client.transitions[0][2] == "Production"


def test_rollback_fails_clearly_with_nothing_to_restore(monkeypatch):
    _install_client(monkeypatch, _Client([_Version(1, "Production", "r1")]))
    with pytest.raises(RuntimeError, match="No archived version"):
        registry.rollback()


def test_version_for_run_errors_helpfully(monkeypatch):
    _install_client(monkeypatch, _Client([_Version(1, "None", "other")]))
    with pytest.raises(ValueError, match="No registered model version"):
        registry._version_for_run("missing-run")


# ──────────────────────────────────────────────────────────────
# Drift detection
# ──────────────────────────────────────────────────────────────
def test_psi_is_near_zero_for_identical_distributions():
    rng = np.random.default_rng(0)
    values = pd.Series(rng.normal(50, 10, 5000))
    assert drift._psi(values, values) < 0.01


def test_psi_detects_a_shifted_distribution():
    rng = np.random.default_rng(0)
    reference = pd.Series(rng.normal(50, 10, 5000))
    shifted = pd.Series(rng.normal(150, 10, 5000))
    assert drift._psi(reference, shifted) > 0.25


def test_psi_returns_zero_for_tiny_samples():
    """Too few points to say anything; claiming drift would be noise."""
    assert drift._psi(pd.Series([1.0, 2.0]), pd.Series([3.0, 4.0])) == 0.0


def test_psi_handles_nulls():
    rng = np.random.default_rng(1)
    reference = pd.Series(rng.normal(0, 1, 1000))
    current = pd.Series([*rng.normal(0, 1, 1000), *([np.nan] * 50)])
    assert drift._psi(reference, current) < 0.1


def test_drift_check_flags_a_smog_season_shift(tmp_path):
    """A physically coherent shift must trigger retraining."""
    rng = np.random.default_rng(42)
    n = 3000
    reference = pd.DataFrame(
        {
            "pm2_5": rng.gamma(4, 15, n),
            "pm10": rng.gamma(5, 25, n),
            "temperature_2m": rng.normal(28, 4, n),
            "wind_speed_10m": rng.gamma(2, 3, n),
        }
    )
    current = reference.copy()
    current["pm2_5"] *= 3.5
    current["pm10"] *= 3.0
    current["temperature_2m"] -= 12
    current["wind_speed_10m"] *= 0.4

    result = drift.run_drift_check(
        reference=reference, current=current, out_dir=tmp_path
    )
    assert result["psi_drift_share"] >= drift.DRIFT_THRESHOLD
    assert result["retrain_recommended"] is True
    assert (tmp_path / "drift_report.json").exists()


def _eight_feature_frame(rng, n):
    """The eight monitored features, with roughly realistic shapes."""
    return pd.DataFrame(
        {
            "pm2_5": rng.gamma(4, 15, n),
            "pm10": rng.gamma(5, 25, n),
            "nitrogen_dioxide": rng.gamma(3, 6, n),
            "ozone": rng.gamma(6, 12, n),
            "temperature_2m": rng.normal(25, 6, n),
            "relative_humidity_2m": rng.uniform(15, 95, n),
            "wind_speed_10m": rng.gamma(2, 3, n),
            "boundary_layer_height": rng.gamma(3, 300, n),
        }
    )


def _saturated_evidently(reference, current, out_html):
    """What Evidently reports at large sample sizes: everything drifted."""
    n = len(reference.columns)
    return {
        "n_features": n,
        "n_drifted": n,
        "drift_share": 1.0,
        "engine": "evidently",
        "html": str(out_html),
    }


def test_retrain_ignores_a_saturated_evidently_share(tmp_path, monkeypatch):
    """Regression test for the known issue in notebook 03, section 3.2.

    The control window (two adjacent weeks) had Evidently drift_share
    1.00 but significant PSI in only 1 of 8 features. The old code
    thresholded on drift_share and recommended retraining; it must not.
    """
    monkeypatch.setattr(drift, "_evidently_report", _saturated_evidently)
    rng = np.random.default_rng(11)
    reference = _eight_feature_frame(rng, 20_000)
    current = _eight_feature_frame(rng, 20_000)
    # One feature moves moderately, as humidity did in the control.
    current["relative_humidity_2m"] = np.clip(
        current["relative_humidity_2m"] + 18, 0, 100
    )

    result = drift.run_drift_check(
        reference=reference, current=current, out_dir=tmp_path
    )
    assert result["drift_share"] == 1.0  # Evidently still saturated
    assert result["drifted_features"] == ["relative_humidity_2m"]
    assert result["retrain_recommended"] is False


def test_retrain_fires_on_a_seasonal_shift(tmp_path, monkeypatch):
    """Two of eight features significantly drifted (the seasonal case)."""
    monkeypatch.setattr(drift, "_evidently_report", _saturated_evidently)
    rng = np.random.default_rng(12)
    reference = _eight_feature_frame(rng, 20_000)
    current = _eight_feature_frame(rng, 20_000)
    current["temperature_2m"] -= 15
    current["ozone"] *= 1.6

    result = drift.run_drift_check(
        reference=reference, current=current, out_dir=tmp_path
    )
    assert sorted(result["drifted_features"]) == ["ozone", "temperature_2m"]
    assert result["psi_drift_share"] == 0.25
    assert result["retrain_recommended"] is True


def test_psi_decision_is_the_same_with_or_without_evidently(tmp_path, monkeypatch):
    """The retrain decision must not depend on which engine ran."""
    rng = np.random.default_rng(13)
    reference = _eight_feature_frame(rng, 5_000)
    current = reference.copy()
    current["pm2_5"] *= 3.5
    current["pm10"] *= 3.0
    current["temperature_2m"] -= 12

    with_evidently = drift.run_drift_check(
        reference=reference, current=current, out_dir=tmp_path / "a"
    )
    monkeypatch.setattr(drift, "_evidently_report", lambda *a, **k: None)
    psi_only = drift.run_drift_check(
        reference=reference, current=current, out_dir=tmp_path / "b"
    )
    assert psi_only["engine"] == "psi"
    assert with_evidently["psi"] == psi_only["psi"]
    assert (
        with_evidently["retrain_recommended"] == psi_only["retrain_recommended"] is True
    )


def test_drift_check_is_quiet_when_nothing_changed(tmp_path):
    rng = np.random.default_rng(7)
    n = 3000
    reference = pd.DataFrame(
        {"pm2_5": rng.gamma(4, 15, n), "temperature_2m": rng.normal(25, 5, n)}
    )
    current = pd.DataFrame(
        {"pm2_5": rng.gamma(4, 15, n), "temperature_2m": rng.normal(25, 5, n)}
    )
    result = drift.run_drift_check(
        reference=reference, current=current, out_dir=tmp_path
    )
    assert result["retrain_recommended"] is False


def test_drift_check_reports_psi_per_feature(tmp_path):
    rng = np.random.default_rng(3)
    frame = pd.DataFrame({"pm2_5": rng.gamma(4, 15, 2000)})
    result = drift.run_drift_check(
        reference=frame, current=frame.copy(), out_dir=tmp_path
    )
    assert "pm2_5" in result["psi"]


def test_drift_check_rejects_non_overlapping_columns(tmp_path):
    with pytest.raises(ValueError, match="No monitored columns"):
        drift.run_drift_check(
            reference=pd.DataFrame({"a": [1, 2, 3]}),
            current=pd.DataFrame({"b": [1, 2, 3]}),
            out_dir=tmp_path,
        )


def test_drift_report_is_json_serialisable(tmp_path):
    rng = np.random.default_rng(5)
    frame = pd.DataFrame({"pm2_5": rng.gamma(4, 15, 1500)})
    drift.run_drift_check(reference=frame, current=frame.copy(), out_dir=tmp_path)
    payload = json.loads((tmp_path / "drift_report.json").read_text(encoding="utf-8"))
    assert "drift_share" in payload
    assert "psi_drift_share" in payload
    assert "drifted_features" in payload
    assert isinstance(payload["retrain_recommended"], bool)
    assert "generated_at" in payload


# ──────────────────────────────────────────────────────────────
# Sampled runs must never become deployment candidates
# ──────────────────────────────────────────────────────────────
def test_a_sampled_run_is_never_registered():
    """Hyperparameter sweeps run on a sample for speed.

    Their scores are computed on a fraction of the test split, so they
    are not comparable with a full run's. Registering them would bury
    the genuine candidates under dozens of models that never saw the
    whole dataset.
    """
    from src.models.train_base import should_register

    for frac in (0.01, 0.1, 0.3, 0.99):
        assert should_register(True, frac) is False, frac


def test_a_full_run_is_registered():
    from src.models.train_base import should_register

    for frac in (None, 1.0):
        assert should_register(True, frac) is True, frac


def test_register_false_is_still_honoured_on_a_full_run():
    """The guard narrows registration; it must never widen it."""
    from src.models.train_base import should_register

    assert should_register(False, None) is False
    assert should_register(False, 1.0) is False


def test_is_sampled_boundaries():
    from src.models.train_base import is_sampled

    assert is_sampled(None) is False
    assert is_sampled(1.0) is False  # the whole table is not a sample
    assert is_sampled(0.0) is False  # nonsense value, not a sample
    assert is_sampled(0.5) is True


# ──────────────────────────────────────────────────────────────
# Break-glass override
# ──────────────────────────────────────────────────────────────
def test_override_without_a_reason_is_still_refused(monkeypatch):
    """The override must not be reachable by accident.

    A rejected candidate stays rejected unless somebody states why it
    should go out anyway. Without that, this would just be a flag that
    turns the gate off.
    """
    client = _Client(
        [_Version(9, "Staging", "marginal")],
        {"marginal": {"test_mae": 9.66, "improvement_pct": 42.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", lambda: {"test_mae": 9.77})

    with pytest.raises(RuntimeError, match="REJECTED"):
        registry.promote_to_production(9, approved_by="hassan")
    assert client.transitions == []


def test_override_with_a_reason_promotes_and_records_the_objection(monkeypatch):
    """A deployment made over the gate's head must stay legible.

    The point is not that the override works -- it is that the model
    version afterwards carries the disagreement: that the gate failed,
    what it objected to, and the stated reason for going ahead. Someone
    looking at what is deployed should not see a clean promotion.
    """
    client = _Client(
        [_Version(9, "Staging", "marginal")],
        {"marginal": {"test_mae": 9.66, "improvement_pct": 42.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", lambda: {"test_mae": 9.77})

    reason = "trained on 108 cities; the gate cannot see the 26 unseen ones"
    assert registry.promote_to_production(9, "hassan", reason) == 9

    _name, version, stage, _kwargs = client.transitions[0]
    assert version == "9"
    assert stage == "Production"

    tags = {key: value for _v, key, value in client.tags}
    assert tags["approved_by"] == "hassan"
    assert tags["gate_passed"] == "false"
    assert tags["gate_overridden"] == "true"
    assert tags["override_reason"] == reason
    assert "needs" in tags["gate_objections"]


def test_a_passing_model_is_not_marked_as_overridden(monkeypatch):
    """The override tags must not appear on an ordinary promotion."""
    client = _Client(
        [_Version(10, "Staging", "good")],
        {"good": {"test_mae": 8.0, "improvement_pct": 42.0}},
    )
    _install_client(monkeypatch, client)
    monkeypatch.setattr(registry, "production_metrics", dict)

    registry.promote_to_production(10, approved_by="hassan")
    tags = {key: value for _v, key, value in client.tags}
    assert tags["gate_passed"] == "true"
    assert "gate_overridden" not in tags
    assert "override_reason" not in tags
