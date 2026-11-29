# Merge conflict handling

Required by specification §3.2: *"Document handling of merge conflicts,
including conflicts involving `.dvc` files."*

Everything below is a real event in this repository's history, not a
worked example. Every commit hash can be checked with `git show`.

---

## 1. What a merge conflict is

Git merges two branches automatically when they changed *different*
parts of a file. It stops and asks a human when the two sides changed
the *same* lines, or when both sides created the same file
independently. Until a person resolves it, the merge is incomplete and
nothing is committed.

Conflicts are normal on a three-person team. The thing that matters is
resolving them so that **neither person's work is silently lost**.

---

## 2. The real conflict: `.dvc/config` and `.dvcignore`

**Commit:** `faab26e` — *"Merge remote-tracking branch 'origin/main'
into mudassar_working"*, 28 Nov 2026, by Mudassar.

Git recorded the conflict in the commit message itself:

```
Merge: 2400420 9641057

    Merge remote-tracking branch 'origin/main' into mudassar_working

    # Conflicts:
    #       .dvc/config
    #       .dvcignore
```

### Why it happened

Two people initialised DVC independently, a day apart, without knowing
the other had:

| When | Who | Commit | What |
|---|---|---|---|
| 27 Nov 20:07 | Mudassar | `99b1671` | `dvc init` on his branch — created `.dvc/config`, `.dvc/.gitignore`, `.dvcignore` |
| 28 Nov (earlier) | Hassan | `3c5df69` | `dvc init` on `main` — created the same files |

Git had no common ancestor for those files: each side *added* them. That
is an **add/add conflict**, and git cannot guess which to keep.

### The two sides

`.dvc/config` — Mudassar's version (`2400420`):

```ini
[core]
    remote = origin
['remote "origin"']
    url = s3://dvc
    endpointurl = https://dagshub.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI.s3
```

`.dvc/config` — `main`'s version (`9641057`):

```ini
[core]
    autostage = true
    analytics = false
    remote = origin
['remote "origin"']
    url = s3://dvc
    endpointurl = https://dagshub.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI.s3
```

`.dvcignore` differed far more: 3 lines on his side (the default comment
header) against 30 lines on `main` (real ignore patterns for
`node_modules`, `__pycache__`, `mlruns/` and scratch output).

### How it was resolved

**The critical check came first:** both sides named the *same remote*
— `s3://dvc` at the same DagsHub endpoint. That is the only line in
this file that can destroy data if resolved wrongly, because it decides
where `dvc push` and `dvc pull` read and write. Since both agreed, no
data was ever at risk.

With that settled, the resolution was to take `main`'s version of both
files, because each was a strict superset:

- `.dvc/config` — `main` had everything Mudassar had, **plus**
  `autostage = true` (stages `.dvc` files automatically) and
  `analytics = false` (no telemetry).
- `.dvcignore` — `main`'s 30 lines versus 3. Keeping his would have
  made every DVC command walk `node_modules`, which is tens of
  thousands of files that can never be a pipeline dependency.

Resolved content (`faab26e`), identical to `main`'s:

```ini
[core]
    autostage = true
    analytics = false
    remote = origin
['remote "origin"']
    url = s3://dvc
    endpointurl = https://dagshub.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI.s3
```

Nothing of Mudassar's was lost: his settings were a subset of what was
kept.

### How the resolution was verified

A `.dvc` conflict is not resolved when the file merely *looks* right.
It is resolved when DVC agrees:

```bash
dvc status          # "Data and pipelines are up to date."
dvc status -c       # "Cache and remote 'origin' are in sync."
```

The second command is the one that matters: it contacts the remote and
compares md5 hashes, proving the merged config still points at the same
data everyone else has. Both passed.

---

## 3. Why `.dvc` conflicts are more dangerous than code conflicts

A conflict in a `.py` file breaks loudly — tests fail, imports fail.
A conflict in a DVC file can resolve "cleanly" and quietly destroy work:

| File | What a bad resolution costs |
|---|---|
| `.dvc/config` | The wrong `url`/`endpointurl` points at a different bucket. `dvc push` appears to succeed and uploads to nowhere the team can read. |
| `dvc.lock` | Each `outs.md5` identifies the exact bytes of a dataset. Picking one side at random silently points the project at a dataset nobody has, and `dvc pull` then fails or restores the wrong data. |
| `<file>.dvc` | Same risk for a standalone tracked file. |

### Our rules

1. **Never `git checkout --ours` or `--theirs` on `dvc.lock` or a
   `.dvc` file.** Open it and read the hashes.
2. **Resolve by intent, not by line.** Decide *which dataset version
   the project should be on*, keep that side's `md5` and `size`
   together, then run `dvc checkout` to make the working files match.
3. **`.dvc/config.local` never conflicts**, because it is gitignored.
   Credentials are per-person and are not in the repository at all —
   which is also why no token has ever appeared in a conflict.
4. **Always finish with `dvc status -c`.** If it does not say "in
   sync", the merge is not done.

### Worked example — resolving a `dvc.lock` conflict

If two members retrain and both commit `dvc.lock`, the conflict looks
like this:

```
<<<<<<< HEAD
    - path: data/processed/features.parquet
      md5: b3dce04aad6b7bb9d829a9ffd94edce2
      size: 1324635702
=======
    - path: data/processed/features.parquet
      md5: 7f1c2e90ab7744d0a1b35c9e0d44f118
      size: 1402118400
>>>>>>> their-branch
```

Resolve it by deciding which dataset the team is standardising on,
keeping that whole block (`md5` **and** `size` from the same side —
never mixed), then:

```bash
git add dvc.lock
dvc checkout        # rewrite the working files to match the chosen hash
dvc status -c       # confirm the remote has it
```

Mixing the `md5` of one side with the `size` of the other produces a
lock file that matches nothing, and DVC will refuse to check it out.

---

## 4. A second case: an overlap that did *not* conflict

Worth recording, because "no conflict" does not mean "no risk".

Mudassar and Ifraz both edited the same two files on the same day:

- `pipelines/airflow/dags/retraining_dag.py`
- `pipelines/airflow/dags/hourly_ingest_dag.py`

| Who | Commit | Change |
|---|---|---|
| Mudassar | `f21a69e` | Renamed `PROJECT_ROOT` → `_REPO` so the DAG resolves the project path correctly inside the Airflow container |
| Ifraz | `ba96ac8` | Changed the drift decision: pushes `psi_drift_share` and `retrain_recommended` through XCom instead of the saturated Evidently share |

Git merged both automatically (`55c95a4`) because the edits were in
different parts of the file: Mudassar's near the imports, Ifraz's inside
the task functions.

**An automatic merge still needs checking.** Git guarantees the text
combines; it guarantees nothing about whether the result makes sense.
We verified:

```bash
# 1. both changes actually survived
grep -n "_REPO" pipelines/airflow/dags/retraining_dag.py
grep -n "psi_drift_share\|retrain_recommended" pipelines/airflow/dags/retraining_dag.py

# 2. the key the DAG reads is the key the detector writes
grep -n "psi_drift_share" src/monitoring/drift.py

# 3. every DAG still parses
python -c "import py_compile; py_compile.compile('pipelines/airflow/dags/retraining_dag.py', doraise=True)"

# 4. the suite still passes
pytest -q
```

All four passed: `_REPO` present, `psi_drift_share` written by
`drift.py` and read by the DAG, all four DAGs compiled, tests green.

Had Ifraz renamed a key that Mudassar's half still referenced by its old
name, git would have merged it happily and the DAG would have failed at
**runtime**, in a scheduled job, where nobody is watching. That is the
case this check exists to catch.

---

## 5. Commands we use

```bash
# before starting work — fewer conflicts than merging later
git checkout main && git pull
git checkout -b yourname/short-description

# when a merge stops
git status                      # which files are conflicted
git diff                        # the <<<<<<< ======= >>>>>>> markers
git log --merge -p <file>       # the commits on each side

# after editing the file by hand
git add <file>
git merge --continue

# escape hatch — abandon and rethink
git merge --abort
```

For `.dvc` files, add the DVC-specific step before committing:

```bash
dvc checkout                    # working files match the resolved hashes
dvc status -c                   # the remote agrees
```

---

## 6. Summary

| | |
|---|---|
| Real conflicts so far | 2 files, both `.dvc` (`faab26e`) |
| Cause | two independent `dvc init` runs, a day apart |
| Resolved by | keeping `main`'s superset after confirming both sides named the same remote |
| Verified with | `dvc status`, `dvc status -c`, full test suite |
| Work lost | none |
| Auto-merged overlaps | 2 Airflow DAGs (`55c95a4`), verified by hand |

**The lesson we took from it:** one person sets up shared infrastructure
and the others pull it. Two people running `dvc init` independently
produced a conflict in the one file where a wrong answer sends the whole
team's data to the wrong place.
