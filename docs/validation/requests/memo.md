# Quality Investment Memo — psf/requests (real-world validation)

**Period:** last 180 days · **Generated:** 2026-12-25T07:13:00+00:00 · **Runs analysed:** 24 · **Tests on the books:** 635



## 1. Bottom line

| | USD |
|---|---:|
| Carrying cost of the test estate (CI, reruns, triage, maintenance) | 0.24 |
| Value delivered (regressions caught × cost of a production defect) | 0.00 |
| **Net** | **-0.24** |
| Portfolio ROI | -1.0 |

0 regression(s) were caught before production in the window.
0 tests are net assets; 10 are net liabilities.

## 2. Recommended reallocation

| Action | Tests | Annualised impact |
|---|---:|---:|
| Retire / quarantine | 0 | save ≈ $0 |
| Demote UI tests to service/unit layer | 0 | save ≈ $0 |
| Fix (flaky or slow but valuable) | 0 | protects value already being delivered |
| Keep as assets | 0 | — |
| Hold (insufficient evidence) | 635 | re-evaluate next quarter |

## 3. Where the money goes

| Cost category | USD |
|---|---:|
| ci compute | 0.08 |
| rerun compute | 0.12 |


| By layer | Tests | Cost | Value | Regressions |
|---|---:|---:|---:|---:|
| unknown | 630 | 0.20 | 0.00 | 0 |
| ui | 4 | 0.00 | 0.00 | 0 |
| service | 1 | 0.00 | 0.00 | 0 |



## 4. Top liabilities (act on these first)

| Test | Layer | Flake | Avg s | Cost | Value | Verdict |
|---|---|---:|---:|---:|---:|---|
| `tests.test_requests.TestTimeout.test_connect_timeout[timeout0]` | unknown | 0% | 0.0 | 0.03 | 0.00 | **hold** |
| `tests.test_requests.TestTimeout.test_connect_timeout[timeout1]` | unknown | 0% | 0.0 | 0.03 | 0.00 | **hold** |
| `tests.test_requests.TestTimeout.test_total_timeout_connect[timeout0]` | unknown | 0% | 0.0 | 0.03 | 0.00 | **hold** |
| `tests.test_requests.TestTimeout.test_total_timeout_connect[timeout1]` | unknown | 0% | 0.0 | 0.03 | 0.00 | **hold** |
| `tests.test_requests.TestTimeout.test_encoded_methods` | unknown | 0% | 19.6 | 0.03 | 0.00 | **hold** |
| `tests.test_lowlevel.test_json_decode_compatibility_for_alt_utf_encodings` | unknown | 0% | 5.5 | 0.01 | 0.00 | **hold** |
| `tests.test_requests.TestTimeout.test_none_timeout[None]` | unknown | 0% | 8.0 | 0.01 | 0.00 | **hold** |
| `tests.test_requests.TestPreparingURLs.test_different_connection_pool_for_tls_settings_verify_bundle_unexpired_cert` | unknown | 0% | 6.0 | 0.01 | 0.00 | **hold** |
| `tests.test_testserver.TestTestServer.test_server_finishes_on_error` | unknown | 0% | 4.4 | 0.01 | 0.00 | **hold** |
| `tests.test_testserver.TestTestServer.test_server_finishes_when_no_connections` | unknown | 0% | 5.0 | 0.01 | 0.00 | **hold** |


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
- Window: 180 days, 24 runs analysed.
- Rates: engineer $75.0/h, CI $0.008/min, regression value $2000.0.
- Fix commits detected: 1; test files with churn: 0.


*Method: every test is booked like an account. Debits are CI minutes, rerun minutes, engineer triage time on flaky failures and maintenance churn from git history. Credits are genuine first-attempt failures followed within 3.0 days by a product fix commit, valued at the organisation's cost of a production defect. Full method: docs/methodology.md.*