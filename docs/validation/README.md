# Real-world validation: pallets/click and psf/requests

TestLedger's own tests use synthetic data. To see how it behaves on real test suites and real git
history, it was run on two well-known Python projects. This page records what was run, how to repeat
it, the pass/fail results of every run, what TestLedger reported, and the problems found.

**Run date:** 25 December 2026 · **TestLedger:** 0.2.0, commit `8bf5b5a` · **Platform:** Linux, Python 3.13 and 3.12

The same history was replayed on 28 December 2026 after several of the problems were fixed; see
[Re-run after the fixes](#re-run-after-the-fixes). Everything else on this page describes the first run.

## Summary

| | pallets/click | psf/requests |
|---|---|---|
| Repository | [pallets/click](https://github.com/pallets/click) | [psf/requests](https://github.com/psf/requests) |
| Commits replayed | 12 (`2247b35` … `433aba8`) | 12 (`69f8484` … `76dfda3`) |
| Commit dates | 4 Oct – 24 Dec 2026 | 20 Jul – 3 Dec 2026 |
| CI jobs | `linux-py313`, `linux-py312` | `linux-py313` |
| CI runs | 24 (12 commits × 2 jobs) | 24 (12 commits × 2 attempts) |
| Test executions | 62,512 | 15,240 |
| Passed / failed / skipped | 61,912 / **0** / 600 | 14,760 / **96** / 384 |
| Tests on TestLedger's books | 2,835 | 635 |
| TestLedger verdicts | 2,835 `hold` | 635 `hold` |
| TestLedger run time | 4 s | 2 s |
| Problems found | 5 new issues | 1 new issue, evidence added to 4 |

The two projects cover different situations. click is an active project with a green suite, many
parametrised tests, a two-job matrix and a large test rewrite in the window. requests had little code
change in the window, but four tests fail on every run, so every commit was rerun.

## Re-run after the fixes

**Run date:** 28 December 2026 · **TestLedger:** commit `1fb7681` (unreleased) · **Platform:** Linux containers
(`python:3.13` and `python:3.12`)

The same commits of both projects were replayed, and every total matched the first run: 62,512 click
executions with no failures, and 15,240 requests executions with the same 4 failures on every run.
Both TestLedger commits then analysed these same reports, so the differences below come from the
engine and the analysis date, not from the test runs.

| | click `8bf5b5a` | click `1fb7681` | requests `8bf5b5a` | requests `1fb7681` |
|---|---|---|---|---|
| Tests | 2,835 | 2,835 | 635 | 635 |
| Layers | 2,458 `unknown`, 359 `ui`, 12 `unit`, 6 `service` | 2,835 `unit` | 630 `unknown`, 4 `ui`, 1 `service` | 634 `unit`, 1 `service` |
| Carrying cost | $0.00 | $8,719.75 | $0.31 | $0.31 |
| Fix commits detected | 8 | 5 | 1 | 0 |
| Verdicts | all `hold` | all `hold` | all `hold` | all `hold` |

- click now books maintenance, because pytest tests get their `file` from the classname (#65). The
  total is close to the $8,809.75 of the `xunit1` replay below.
- The false `ui` and `service` matches in click are gone (#66). The one `service` test left in requests,
  `test_cookie_persists_via_api`, has `api` as a whole word.
- The docs-only commit in requests is no longer a fix (#74), and `pr-comment` shows `-$0.31`
  where it showed `$-0` (#69).
- click's fix count is 8 with the old engine, not the 10 of the first run. The 120-day window is
  counted back from the analysis date, so commits from late August have dropped out of it.
- Still the same: every test is `hold`. The costliest click test id is $13.12, under the $25 retire
  floor (#42), and nothing points at the four always-failing requests tests (#38).

To make the four requests tests fail as they did the first time, the containers were given no route
to `10.255.255.1` (`ip route add unreachable 10.255.255.1/32`), and `less` was installed for click's
pager test. The summaries are in [click](click/summary-rerun.json) and
[requests](requests/summary-rerun.json).

## How to reproduce

The harness is [`examples/real_world/run_history.py`](../../examples/real_world/run_history.py); the
[step-by-step guide](../../examples/real_world/README.md) covers setup, Windows paths and options.
The exact commands used:

```bash
# click: two matrix jobs into one folder
git clone https://github.com/pallets/click ../click
python3.13 -m venv ../venv-click    && ../venv-click/bin/pip install -e ../click pytest
python3.12 -m venv ../venv-click312 && ../venv-click312/bin/pip install -e ../click pytest
python examples/real_world/run_history.py --repo ../click --python ../venv-click/bin/python    --commits 12 --job linux-py313 --out ../click-ci
python examples/real_world/run_history.py --repo ../click --python ../venv-click312/bin/python --commits 12 --job linux-py312 --out ../click-ci
testledger analyze --config docs/validation/click/testledger.yml --reports ../click-ci --out ../click-out

# requests
git clone https://github.com/psf/requests ../requests
python3.13 -m venv ../venv-requests && (cd ../requests && ../venv-requests/bin/pip install -r requirements-dev.txt)
python examples/real_world/run_history.py --repo ../requests --python ../venv-requests/bin/python --commits 12 --job linux-py313 --out ../requests-ci
testledger analyze --config docs/validation/requests/testledger.yml --reports ../requests-ci --out ../requests-out

# then, for either project
testledger memo ../click-out
testledger dashboard ../click-out
testledger pr-comment ../click-out
```

Each project's folder here holds the config used (`testledger.yml`), every run's counts (`runs.csv`),
and TestLedger's output (`memo.md`, `summary.json`). The JUnit XML files aren't committed (about 50 MB);
the commands above regenerate them. Newer commits in either project will change the numbers.

## Project 1: pallets/click

### Test runs

| Commit | Date | Subject | linux-py313 | linux-py312 |
|---|---|---|---|---|
| `2247b35` | 2026-10-04 | Add `Parameter.spec` and deprecate `human_readable_name` (#3877) | 2262 passed, 0 failed, 25 skipped | 2262 passed, 0 failed, 25 skipped |
| `ac0e297` | 2026-11-06 | Print `\x04` and `\x1a` input bytes as `^D` and `^Z` in `CliRunner` (#3878) | 2270 passed, 0 failed, 25 skipped | 2270 passed, 0 failed, 25 skipped |
| `dd149eb` | 2026-11-06 | Merge stable into main (#3910) | 2605 passed, 0 failed, 25 skipped | 2605 passed, 0 failed, 25 skipped |
| `fdb65f4` | 2026-11-06 | Add `context_settings` parameter to `CliRunner.invoke` (#3896) | 2623 passed, 0 failed, 25 skipped | 2623 passed, 0 failed, 25 skipped |
| `8abb77a` | 2026-11-06 | Merge stable into main (#3911) | 2623 passed, 0 failed, 25 skipped | 2623 passed, 0 failed, 25 skipped |
| `a46a95c` | 2026-11-12 | Help pages no longer break a line within a hyphenated word (#3902) | 2626 passed, 0 failed, 25 skipped | 2626 passed, 0 failed, 25 skipped |
| `8d0cd41` | 2026-11-12 | The parameter receives an open file object, not a path (#3918) | 2626 passed, 0 failed, 25 skipped | 2626 passed, 0 failed, 25 skipped |
| `e38188e` | 2026-11-12 | Drop support for Python 3.10 (#3920) | 2626 passed, 0 failed, 25 skipped | 2626 passed, 0 failed, 25 skipped |
| `08b803c` | 2026-11-16 | Python 3.11 cleanups (#3921) | 2628 passed, 0 failed, 25 skipped | 2628 passed, 0 failed, 25 skipped |
| `4f776f2` | 2026-12-09 | Parser rewrite 2 (#3924) | 2703 passed, 0 failed, 25 skipped | 2703 passed, 0 failed, 25 skipped |
| `656c391` | 2026-12-10 | Remove deprecations 9.0 (#3929) | 2682 passed, 0 failed, 25 skipped | 2682 passed, 0 failed, 25 skipped |
| `433aba8` | 2026-12-24 | Uncap `flit_core` version requirement (#3936) | 2682 passed, 0 failed, 25 skipped | 2682 passed, 0 failed, 25 skipped |

All 24 runs passed. No reruns, so no flakes to detect.

### What TestLedger reported

- 2,835 test ids (2,707 at the last commit; the rest were added or removed in the window), all `hold`.
- Carrying cost **$0.00** and maintenance **$0.00**, although git found churn in 41 test files.
- Layers: 2,458 `unknown`, 359 `ui`, 12 `unit`, 6 `service`. click has no UI or service tests.
- "Fix commits detected: 10" where there are 5 distinct fixes.

The same history replayed with `pytest -o junit_family=xunit1` (adds `file` to each test case) books
**$8,809.75** of maintenance ([summary-xunit1.json](click/summary-xunit1.json)), which shows how
much the missing `file` hides (#65). Even then every test stays `hold`: the costliest single test id
is $13.12, below the $25 retire floor, because the churn of each file is spread over its many
parametrised cases (evidence added to #42).

`testledger diff` between the first half of the window and the whole window correctly listed the 113
tests added. `testledger dashboard` built a 1.9 MB offline page for 2,835 tests in 0.3 s.

## Project 2: psf/requests

### Test runs

| Commit | Date | Subject | Attempt 1 | Attempt 2 (rerun) |
|---|---|---|---|---|
| `69f8484` | 2026-07-20 | Bump the actions group with 3 updates (#7591) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `ded3287` | 2026-07-27 | Bump astral-sh/ruff-pre-commit (#7597) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `414f051` | 2026-07-27 | Bump the actions group with 2 updates (#7596) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `1f6589e` | 2026-08-03 | Bump astral-sh/ruff-pre-commit (#7598) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `8068356` | 2026-08-11 | Bump astral-sh/ruff-pre-commit (#7603) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `8f8b212` | 2026-08-17 | Bump astral-sh/ruff-pre-commit (#7606) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `6af0b94` | 2026-08-24 | Bump astral-sh/ruff-pre-commit (#7608) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `5460f46` | 2026-08-25 | Update lock-issues.yml to latest dependencies (#7609) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `dae7ef6` | 2026-09-02 | Bump astral-sh/ruff-pre-commit (#7616) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `611c616` | 2026-09-21 | Bump the actions group with 3 updates (#7628) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `3c7baaa` | 2026-10-26 | Bump the actions group with 4 updates (#7636) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |
| `76dfda3` | 2026-12-03 | Bump the actions group with 2 updates (#7640) | 615 passed, **4 failed**, 16 skipped | 615 passed, **4 failed**, 16 skipped |

The 4 failures are the same tests every time:

```
tests.test_requests.TestTimeout.test_connect_timeout[timeout0]
tests.test_requests.TestTimeout.test_connect_timeout[timeout1]
tests.test_requests.TestTimeout.test_total_timeout_connect[timeout0]
tests.test_requests.TestTimeout.test_total_timeout_connect[timeout1]
```

They expect a connection to a non-routable address to hang until the timeout; the test machine's
network refuses it at once. They pass in requests' own CI. Here they behave like a broken test that
nobody fixes, which is a useful case to have.

### What TestLedger reported

- 635 tests, all `hold`; carrying cost $0.24, all of it CI and rerun compute.
- The rerun cost of all 12 extra suite runs is charged to the 4 failing tests only ($0.03 each), as
  designed (#34). They are not called flaky: they never pass on a rerun.
- Nothing in the memo says that 12 of 24 runs were red because of 4 tests (evidence added to #38).
- The only fix commit found is a one-line change to `.github/CONTRIBUTING.md` (#74).
- CODEOWNERS was read. No test got an owner, which is correct: requests' CODEOWNERS covers only
  CI and release files.
- 4 `ui` tests and 1 `service` test, none correct (`test_basic_b`**`ui`**`lding`, `http-eq`**`ui`**`v`; evidence on #66).
- The PR comment shows `Net: $-0 on $0 carrying cost` for a $0.24 cost (evidence on #69; fixed since in #73).

## What worked as expected

- JUnit XML from pytest parsed for 48 runs and 77,752 test executions, including parametrised ids
  with brackets, quotes and HTML in them.
- Two matrix jobs of one commit were kept apart (`linux-py313`, `linux-py312`), not mistaken for reruns.
- Always-failing tests were not called flaky, and the rerun cost went to the tests that caused it.
- No regression credit was given in either project, which is right: nothing failed and then recovered after a fix.
- `memo`, `dashboard`, `diff` and `pr-comment` all ran on real data.
- TestLedger's own suite on the same commit: 158 passed; `ruff check` and `ruff format --check` clean.

## Problems found

| Issue | Problem | Project | Labels | Status |
|---|---|---|---|---|
| [#65](https://github.com/surkuar/testledger/issues/65) | pytest JUnit has no `file`, so no maintenance cost is booked ($0 vs $8,809.75) | click | bug, good first issue, help wanted | fixed in #78 |
| [#66](https://github.com/surkuar/testledger/issues/66) | Layer rules match inside words (`ui` in required, `api` in capital) | click, requests | bug, help wanted | fixed in #77 |
| [#67](https://github.com/surkuar/testledger/issues/67) | Rounding each CI entry to 4 decimals drops ~70% of CI cost for fast tests | click | bug, good first issue, help wanted | open |
| [#68](https://github.com/surkuar/testledger/issues/68) | Fix commits counted twice when they land through a merge commit | click | bug, good first issue, help wanted | fixed in #70 |
| [#69](https://github.com/surkuar/testledger/issues/69) | `pr-comment` prints an empty table; shows `$-0` | click, requests | bug, good first issue, help wanted | fixed in #73 |
| [#74](https://github.com/surkuar/testledger/issues/74) | Docs-only commits count as product bug fixes | requests | bug, good first issue, help wanted | fixed in #76 |
| [#38](https://github.com/surkuar/testledger/issues/38) (existing) | Always-failing tests get no signal | requests | evidence added | open |
| [#42](https://github.com/surkuar/testledger/issues/42) (existing) | Parametrised cases dilute cost below every threshold | click | evidence added | open |

All new issues carry the `real-world-validation` label. Status is as of 28 December 2026.

## Not covered by this run

- The GitHub Actions, GitLab, Jenkins and Azure DevOps ingesters. They need API access to each
  project's CI, so reports were produced locally instead. The engine and reports are the same either way.
- Cucumber JSON, Allure, NUnit and TestNG input, mutation reports, and AI-generated test detection
  (neither project marks AI-written tests).
- Flaky tests: neither project had a test that failed and then passed on a rerun of the same commit.
  A project with a known flaky suite would be a good third run.
