# Run TestLedger on a real project's history

`run_history.py` replays a project's last N commits as if each one were a CI run, so you can try
TestLedger on real tests and real git history without access to the project's CI. Results of the
runs on pallets/click and psf/requests are in [docs/validation/](../../docs/validation/README.md).

## What it does

For each of the last N first-parent commits, oldest first:

1. checks the commit out (detached HEAD),
2. runs pytest with `--junitxml`, writing into TestLedger's local folder convention
   `<out>/<YYYYMMDD>T<HHMM>-<sha>-attempt<N>/<job>/TEST-results.xml`, dated with the commit time,
3. if the run has failures, runs the same commit again (`attempt2`), the way "re-run failed jobs" does.

It writes `<out>/runs.csv` with passed / failed / skipped counts for every run, then puts the
original branch back. The project is only checked out, never changed.

## Steps (Linux / macOS; Windows notes below)

```bash
# 1. Clone the project (full history needed for churn and fix commits)
git clone https://github.com/pallets/click ../click

# 2. A virtual environment with the project installed in editable mode
python -m venv ../venv-click
../venv-click/bin/pip install -e ../click pytest

# 3. Replay the last 12 commits as CI runs of job "linux-py313"
python examples/real_world/run_history.py --repo ../click \
    --python ../venv-click/bin/python --commits 12 --job linux-py313 --out ../click-ci

#    Optional: a second matrix job with another Python, into the same --out folder
python examples/real_world/run_history.py --repo ../click \
    --python ../venv-click312/bin/python --commits 12 --job linux-py312 --out ../click-ci

# 4. Analyse
cat > ../click.testledger.yml <<'EOF'
org_name: pallets/click
window_days: 120
sources:
  junit_globs: ["**/TEST-*.xml"]
  git_repo: "../click"
EOF
testledger analyze --config ../click.testledger.yml --reports ../click-ci --out ../click-out
testledger memo ../click-out
testledger dashboard ../click-out
```

Extra pytest arguments go after `--`, for example `-- -o junit_family=xunit1` (adds the `file`
attribute to each test case, see [#65](https://github.com/surkuar/testledger/issues/65)) or `-- -k "not slow"`.

**Windows:** use `..\venv-click\Scripts\python.exe` for `--python`, and create the config file in an
editor. Everything else is the same.

**Second job runs:** use one `--out` folder for all jobs. Run the jobs one after another, not at the
same time, because each run checks commits out in the same clone.

## Things to know

- Runs are only as realistic as your machine. Tests that need network access or special services can
  fail locally every time (psf/requests has four such tests here). Those show up as always-failing tests.
- `window_days` must cover the commit dates you replay; projects with few recent commits need a
  longer window.
- Replaying N commits costs N × suite time, plus a second attempt for every red commit.
