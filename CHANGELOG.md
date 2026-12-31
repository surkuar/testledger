# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

### Added
- Real-world validation on pallets/click and psf/requests: how to repeat it, every run's results and the problems found (`docs/validation/`), and `examples/real_world/run_history.py`, which replays a project's recent commits as CI runs.

### Changed
- **Behaviour change:** Existing custom layer rules in `testledger.yml` now match whole tokens. For example, `shop` no longer matches `shopfront`. This avoids false UI and service matches in `required` and `capital`. The default service rules cover plural directories and packages such as `integrationtests`, and `Test.` recognises pytest IDs such as `test_required_argument` (#77).
- The README's GitHub Action example uses the Marketplace action, `surkuar/testledger-action` (#53).
- The README installs from PyPI (`pip install testledger`), shows a PyPI badge and the dashboard screenshot.
- New look for `dashboard.html` and `memo.html`, with a Light / Dark / Auto theme switch (Auto follows the OS setting; the choice is remembered in the browser). The dashboard adds a verdict mix bar whose chips filter the table, a test count, a sticky table header and keyboard-expandable rows. The memo prints in the light theme.

### Fixed
- NUnit namespace-derived source paths are resolved against tracked `.cs` files, so layouts such as `src/NodaTime.Test/...` receive maintenance churn instead of matching nothing (#80).
- Surefire and Allure tests without a file now get maintenance costs and owners when their class or module identifies a single tracked source file (#95).
- Allure uses the pytest case ID when available so generated values no longer split a case across runs. Other parameterised cases use the name and non-excluded inputs. Parameterised Allure tests get new IDs after upgrading, so their history starts again. This includes every test in a named Playwright project, even without explicit test parameters, because the Allure reporter adds a `Project` parameter (#91).
- `pr-comment` shows `n/a` for ROI when there is no carrying cost instead of `ROI None` (#85).
- Local JUnit/Cucumber files are grouped into their CI run by run folder, commit, job and attempt, so a folder with one XML per test class (Surefire, Gradle) counts once instead of once per file: 10 commits with 48 files now report 10 runs, not 480. Matrix job subfolders stay separate runs, and files outside a run folder are unchanged (#89).
- Report `file` paths are normalised before the churn lookup: backslashes, `./` and absolute paths under the repo root (or from another checkout, by the longest suffix git tracks) now match, so mocha/Jest absolute paths and Cucumber on Windows stop reporting $0 maintenance and `ledger.json` stores repo-relative paths for them. A bare file name at the end of a foreign path is not a match, so a wrong file never absorbs another test's churn. Projects that saw missing maintenance will see costs rise (#90).
- cucumber-js Scenario Outline rows get distinct test IDs: the first row keeps the element id and later rows get `#2`, `#3`, … in row order across the whole report, so costs, failures and flakes of different rows no longer merge into one account (#87).
- pytest JUnit reports (`xunit2`, the default) get a `file` for each test, taken from the module in its classname, so maintenance cost is no longer left unbooked (#65). Heuristic limits: the `.py` suffix is always appended and capitalised segments are taken as class names, so directories with dots (`tests/v1.2/`), capitalised modules (`tests/Foo.py`) and `--doctest-glob` text files map to a wrong path. A wrong path matches no churn, so it books nothing; it is not a crash. A case without a `classname` gets no file. Reports made with `-o junit_suite_name=…` are not detected. After upgrading, pytest users will see maintenance cost for the first time, so a test that looked free may now show a cost (for example $0 → $8,809.75 in one case).
- `pr-comment` prints one line instead of an empty table when there are no write-offs (#73).
- `pr-comment` shows cents for amounts under $100 and never prints `$-0` (#73).
- `analyze` reports misspelled, missing or invalid CI source settings before fetching runs (#61).
- A fix that lands through a merge commit is counted once instead of twice when collecting fix commits (#70).
- Fix commits that touch only test or non-code files are now dropped entirely (previously a test-only fix stayed in the list with no files), so projects may see fewer fix commits and less regression credit after upgrading; `sources.non_code_path_patterns` configures which non-code paths are excluded (#74).
- Tighten CI source validation: identifiers (GitHub `repo` and `workflow`, GitLab `project`, Jenkins `job`, Azure DevOps `project`) reject path-traversal and query-string values, base URLs must use http(s), `token_env` must not be empty, and `max_runs`, `max_pipelines` and `max_builds` are capped at 10,000, so a config above that is now rejected (#64).

### CI
- macOS runs on Python 3.13 only; Linux and Windows still cover 3.11–3.13 (#55).

## [0.2.0] — 2026-12-02

### Changed — the numbers move
Results from 0.1.0 and 0.2.0 are not comparable; re-run `analyze` before comparing with `testledger diff`.
- Reruns are booked once: CI compute counts first attempts only, and a rerun's minutes are charged to the tests that failed and caused it, not to every test in the rerun job (#34).
- Flakes are detected per CI job: runs of one commit in different matrix jobs (OS, Python version, …) are separate executions, not reruns of each other. `TestRun` has a new optional `job` field (#35).
- A fix commit is worth `regression_value_usd` once, split evenly between the tests it credits; summary counts are distinct fix commits (#36).
- A fix is credited to a failing test only if the test's next first-attempt run in the same job passes after it (#44).

### Added
- Ingesters: GitLab CI pipelines (#26), Azure DevOps Pipelines (#29), NUnit 3 XML (#25), Allure results (#24).
- `testledger dashboard`: a self-contained, offline `dashboard.html` built from `ledger.json` (#32).
- `testledger diff`: compare two saved `ledger.json` files (#8).
- Memo grouped by team from CODEOWNERS (#30).
- Optional AI-written narrative paragraph for the memo, off by default: `analyze --narrative` with Ollama, any OpenAI-compatible endpoint, or OpenAI (`pip install "testledger[narrative]"`); it is sent summary figures, the top write-offs and the assumptions, never test code or failure messages (#31).
- Configurable `thresholds.fix_window_days` (#21), `sources.fix_commit_pattern` (#22) and `sources.test_path_patterns` (#23). Invalid settings are reported by name when the config loads.

### Fixed
- HTML memo escapes report data such as test ids and the org name (#33).
- A report file matched by two globs is ingested once, not twice (#27).
- Git `--since` uses the exact window start instead of a UTC date, which git read as local time (#28).
- `testledger memo` no longer crashes on consoles that are not UTF-8 (#18).
- mypy errors in the detector, JUnit and GitHub Actions ingesters and the report builder (#16).

### CI
- Required `CI OK` check; the composite action and the built wheel are tested on every PR; pip cache, coverage report, job timeouts; actions on Node 24 and Dependabot for action updates (#46, #48–#51).

## [0.1.0] — 2026-11-17

### Added
- Ledger engine: per-test debits (CI compute, rerun compute, triage time, maintenance churn) and credits (regressions caught, optional risk-coverage value).
- Same-SHA rerun flake detection; flake rate measured per commit tested.
- Regression credit: genuine first-attempt failure followed by a product-code fix commit within 3 days.
- Verdicts: quarantine, retire, demote, fix, asset, hold — all thresholds configurable.
- Ingesters: JUnit/Surefire XML, TestNG XML, Cucumber JSON, git history, GitHub Actions REST API, Jenkins JSON API.
- AI-generated test governance: provenance markers, assertion density, PIT/Stryker/mutmut mutation-score join.
- Reports: Quality Investment Memo (Markdown + HTML), balance sheet, income statement, write-offs, AI liabilities, full `ledger.json`.
- CLI: `init`, `analyze`, `memo`, `pr-comment`.
- Composite GitHub Action with job summary, artifact upload and a single upserted PR comment.
- Demo generator producing a 12-week synthetic test estate with git history.
- CI matrix: Windows, macOS, Linux × Python 3.11, 3.12, 3.13.
