# Quality Investment Memo — pallets/click (real-world validation)

**Period:** last 120 days · **Generated:** 2026-12-25T06:44:33+00:00 · **Runs analysed:** 24 · **Tests on the books:** 2835



## 1. Bottom line

| | USD |
|---|---:|
| Carrying cost of the test estate (CI, reruns, triage, maintenance) | 0.00 |
| Value delivered (regressions caught × cost of a production defect) | 0.00 |
| **Net** | **0.00** |
| Portfolio ROI | n/a |

0 regression(s) were caught before production in the window.
0 tests are net assets; 0 are net liabilities.

## 2. Recommended reallocation

| Action | Tests | Annualised impact |
|---|---:|---:|
| Retire / quarantine | 0 | save ≈ $0 |
| Demote UI tests to service/unit layer | 0 | save ≈ $0 |
| Fix (flaky or slow but valuable) | 0 | protects value already being delivered |
| Keep as assets | 0 | — |
| Hold (insufficient evidence) | 2835 | re-evaluate next quarter |

## 3. Where the money goes

| Cost category | USD |
|---|---:|
| ci compute | 0.00 |


| By layer | Tests | Cost | Value | Regressions |
|---|---:|---:|---:|---:|
| unknown | 2458 | 0.00 | 0.00 | 0 |
| ui | 359 | 0.00 | 0.00 | 0 |
| service | 6 | 0.00 | 0.00 | 0 |
| unit | 12 | 0.00 | 0.00 | 0 |



## 4. Top liabilities (act on these first)

| Test | Layer | Flake | Avg s | Cost | Value | Verdict |
|---|---|---:|---:|---:|---:|---|


## 5. Top assets (protect these)

| Test | Layer | Regressions caught | Cost | Value |
|---|---|---:|---:|---:|




## 7. Assumptions (challenge these)

- engineer hourly usd: 75.0
- ci minute usd: 0.008
- triage minutes per false alarm: 18.0
- maintenance minutes per line: 1.5
- regression value usd: 2000.0
- risk coverage value usd: 0.0

- regression fix window: 3.0 days
- Window: 120 days, 24 runs analysed.
- Rates: engineer $75.0/h, CI $0.008/min, regression value $2000.0.
- Fix commits detected: 10; test files with churn: 41.


*Method: every test is booked like an account. Debits are CI minutes, rerun minutes, engineer triage time on flaky failures and maintenance churn from git history. Credits are genuine first-attempt failures followed within 3.0 days by a product fix commit, valued at the organisation's cost of a production defect. Full method: docs/methodology.md.*