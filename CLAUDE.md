# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

TestLedger turns CI test results + git history into a per-test P&L (cost vs. value), assigns each test a verdict (`retire / demote / fix / quarantine / asset / hold`), and renders an executive "Quality Investment Memo". Python ≥ 3.11, src-layout package `testledger`, Typer CLI entry point `testledger = testledger.cli:app`. Also ships as a composite GitHub Action: the root `action.yml` (installs from the action path, tested in CI) and the Marketplace listing, which is the separate repo `surkuar/testledger-action` (installs this engine from git at its `testledger-version` input).

## Commands

```bash
pip install -e ".[dev]"                     # setup (use .venv; Windows: .venv\Scripts\activate)
pytest                                      # full suite, offline
pytest tests/test_engine.py                 # one file
pytest tests/test_engine.py -k flake        # one test / pattern
ruff format src tests examples
ruff check src tests examples               # run both before PRs (CI does)
mypy src

# End-to-end demo (also run by CI)
python examples/generate_demo.py demo-estate
cd demo-estate && testledger analyze --config testledger.yml --reports . --mutation mutation.json --out reports
testledger memo reports
testledger dashboard reports
```

CLI commands: `init`, `analyze`, `memo`, `pr-comment`, `diff` (compare two `ledger.json` files), `dashboard` (offline `dashboard.html` from `ledger.json`). `analyze --fail-on-quarantine` exits 2 when any test is quarantine-grade; `analyze --narrative` adds the optional LLM paragraph.

## Architecture

Pipeline: **ingest → `list[TestRun]` + churn/fix commits + AI scan → ledger engine → report builder → output folder**.

- `models.py` — domain model shared by everything: `TestRun`/`TestResult` (normalised input), `ChurnRecord`, `FixCommit`, `LedgerEntry` (one debit/credit with an `EntryKind`), `TestAccount` (per-test book with `total_cost/total_value/net/roi`), `Ledger`, `Verdict`, `Layer`.
- `config.py` — pydantic schema for `testledger.yml` (`Rates`, thresholds, `sources`, `layers`). Every number in the memo must trace to a rate/threshold here.
- `ingest/` — each ingester returns `list[TestRun]`. `junit.py` parses JUnit, TestNG and NUnit 3 XML (auto-detected by root element), `cucumber.py` Cucumber JSON, `allure.py` an `allure-results/` folder (retries become reruns); these are local files found via `sources.*_globs` under `--reports`. `github_actions.py`, `gitlab.py`, `jenkins.py` and `azure_devops.py` are REST clients that set `TestRun.job` (artifact name, job name, Jenkins job, stage/phase/job). `gitlog.py` shells out to `git log` for test-file churn and product-code fix commits. `codeowners.py` resolves owners with GitHub's CODEOWNERS rules; the engine fills `TestAccount.owners` so the memo can group by team.
- `cli.py` — orchestrates. For local report folders, rerun metadata comes from the directory name `<YYYYMMDD>[THHMM]-<sha>-attempt<N>` (`_meta_from_path`), and the subfolder below it is the `job`; without it there is no rerun/flake detection.
- `aitest/detector.py` — flags AI-generated tests (provenance markers, assertion density) and joins mutation scores (PIT XML, Stryker JSON, or `{file: score}`) by `FooTest ↔ Foo`.
- `ledger/engine.py` — the core logic (`build_ledger`, `_assign_verdicts`):
  - **Flake** = same-SHA, same-job (`TestRun.job`) fail→pass across attempts. This is the only flake signal; jobs of a CI matrix are separate executions.
  - **Regression credit** = attempt-1 failure not in a flaky (sha,test) pair, followed within `thresholds.fix_window_days` (default 3) by a product-code commit whose subject matches `sources.fix_commit_pattern`, after which the test's next attempt-1 run in the same job passes. A fix commit is consumed once per test, and its `regression_value_usd` is split evenly between the tests credited for it; summary counts are distinct fix commits.
  - Layer classification via substring rules; UI is checked first.
  - Verdict decision tree is documented in `docs/design.md` §6.4.
- `reports/builder.py` — `build_reports` → `ReportBundle` → `write_reports` emits `memo.md/html` (Jinja templates in `templates/`, loaded with `PackageLoader`, so they must ship in the wheel), `balance_sheet.json`, `income_statement.json`, `writeoffs.json`, `ai_liabilities.json`, `ledger.json`, `summary.json`. `reports/diff.py` (`compare_ledgers`) backs `testledger diff`; `templates/dashboard.html.j2` backs `testledger dashboard`.
- `narrative/` — optional, off by default (`pip install -e ".[narrative]"` for OpenAI). Sends only summary figures, top write-offs and assumptions to Ollama / an OpenAI-compatible endpoint / OpenAI, and rejects a reply containing numbers not in that payload (`untraced_figures`).

`docs/methodology.md` holds the cost/value formulas; `docs/design.md` holds architecture and decision diagrams. Keep both in sync with engine changes.

## Ground rules (from CONTRIBUTING.md)

- Platform-independent: `pathlib`, `encoding="utf-8"` on every file read/write, subprocesses with argument lists (never `shell=True`). CI runs Linux and Windows × Python 3.11–3.13, plus macOS on 3.13 (macOS runners are scarce).
- Tests are offline: network clients accept an injected `session`; stub it (see `tests/test_ci_clients.py` and `tests/test_gitlab.py`, fixtures in `tests/fixtures/ci/`). Narrative tests monkeypatch the HTTP call. Git tests use a throwaway repo. `tests/conftest.py` has `make_run(...)` and a fixed `NOW` for building synthetic runs.
- A new cost or value must be a new `EntryKind`, with its rate in `config.Rates`, documented in `docs/methodology.md`.
- Recommend, never act: the tool never deletes or edits tests.

## Real-world validation

`docs/validation/README.md` records a run on pallets/click and psf/requests (Dec 2026, engine `8bf5b5a`): commands, per-run results and the issues it found (#65–#69, #74, label `real-world-validation`). `examples/real_world/run_history.py` replays a project's commits as CI runs in the local folder convention; its guide is `examples/real_world/README.md`. When one of those issues is fixed, re-run the affected project and update the numbers on that page.

## CI and releases

- `main` is protected: PRs need the `CI OK` check, which passes only if every other job does. The jobs are lint + mypy, the pytest matrix (Linux and Windows × 3.11–3.13, macOS × 3.13) plus the end-to-end demo, `Composite action` (runs `uses: ./` on the demo) and `Build and install the package` (sdist → wheel, `twine check --strict`, demo run from the installed wheel). New jobs go in `ci-ok`'s `needs`.
- Changelog: user-visible PRs add a line under `## [Unreleased]` in `CHANGELOG.md`.
- Release: follow [RELEASING.md](RELEASING.md). In short: release PR (version in `pyproject.toml` and `src/testledger/__init__.py`, `[Unreleased]` renamed to the version), merge, push tag `vX.Y.Z` (`publish.yml` publishes to PyPI), then release `surkuar/testledger-action` (its `testledger-version` default, tag, Marketplace checkbox in the web UI).

## Corrections from the maintainer

When the maintainer (Suresh Babu, `surkuar`) corrects a decision, a fact or a piece of work, add it here as one dated line: what was wrong and what is right. Read this list before starting work; it overrides older text above.

- 2026-12-25: Git and GitHub rules for this repo:
  - Commit messages: no `Claude-Session:` and no `Co-authored-by: Claude` trailers. Author and committer are `surkuar` (use `13225521+surkuar@users.noreply.github.com`; GitHub rejects pushes with the private email).
  - Branch names: plain and descriptive (e.g. `docs/real-world-validation`), never `claude/project-thread-*`.
  - PR descriptions and issues: no "Generated with Claude Code" line, no Claude session links, no "Requested by" line.
  - When Suresh corrects something, record it in this section.
- 2026-12-25: Issues, PRs and comments posted through a Claude Code session's GitHub connection get a `_Generated by [Claude Code](https://claude.ai/code)_` footer appended, and editing through the API appends it again. Remove it by editing in the GitHub web UI while signed in as `surkuar`, then check with `gh api` that no issue, PR or comment contains `claude.ai/code`.
