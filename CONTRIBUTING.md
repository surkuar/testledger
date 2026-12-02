# Contributing to TestLedger

Thanks for helping. TestLedger is small on purpose: every module has one job, and every number in the memo must be traceable to an input and a configurable rate.

## Setup

```bash
git clone https://github.com/surkuar/testledger.git
cd testledger
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Before you open a PR

```bash
ruff format src tests examples
ruff check src tests examples
pytest
```

CI runs the same commands on Linux and Windows with Python 3.11–3.13 and on macOS with Python 3.13, then runs the end-to-end demo.

If your change is something users would notice (a feature, a fix, a change to the numbers, config or output), add a line under `## [Unreleased]` in `CHANGELOG.md`, in the matching `Added` / `Changed` / `Fixed` subsection, ending with your PR number. Internal refactors and test-only changes don't need one.

## Ground rules

- **Platform independence:** use `pathlib`, pass `encoding="utf-8"` to every file read/write, call subprocesses with argument lists (never `shell=True`).
- **Offline tests:** network clients accept an injected `session`; stub it. Tests must never call real APIs.
- **Explainable numbers:** a new cost or value must be a new `EntryKind` with its rate in `config.Rates`, documented in `docs/methodology.md`.
- **Recommend, never act:** TestLedger never deletes or edits tests. Verdicts are advice for humans.

## Good first contributions

Open issues have acceptance criteria and the files involved. Comment on one before you start, so two people don't pick up the same issue.

- **[`good first issue`](https://github.com/surkuar/testledger/labels/good%20first%20issue)**: small and self-contained, a good place to start.
  - [#41](https://github.com/surkuar/testledger/issues/41) Validate the CI source settings like the rest of the config (`config.py`, `cli.py`)
  - [#39](https://github.com/surkuar/testledger/issues/39) Let teams protect critical tests from `retire`
- **Bigger changes**, most of them in the ledger engine (see also [`help wanted`](https://github.com/surkuar/testledger/labels/help%20wanted)):
  - [#38](https://github.com/surkuar/testledger/issues/38) A `broken` verdict for always-failing tests, and an "Always skipped" memo section
  - [#40](https://github.com/surkuar/testledger/issues/40) Show how much the verdicts depend on the rates
  - [#42](https://github.com/surkuar/testledger/issues/42) Keep a test's history across renames (test ID aliases)
  - [#43](https://github.com/surkuar/testledger/issues/43) Credit a fix to the tests that pass on the fix commit

The issue list and the labels above are always current; this list may lag behind.

## Releases

Maintainers cut releases from `main` by tagging; the steps are in [RELEASING.md](RELEASING.md).

## Reporting a problem

Open an issue with the command you ran, your `testledger.yml` (redact tokens), and the `summary.json` it produced.
