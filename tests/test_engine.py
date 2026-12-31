from __future__ import annotations

from datetime import timedelta

import pytest
from conftest import NOW, make_run
from pydantic import ValidationError

from testledger.config import Config
from testledger.ledger import build_ledger
from testledger.ledger.engine import classify_layer
from testledger.models import ChurnRecord, EntryKind, FixCommit, Layer, Outcome, Verdict

P, F = Outcome.PASSED, Outcome.FAILED
UNIT = "com.acme.unit.CalcTest.adds"
UI = "com.acme.ui.CheckoutSeleniumTest.full_flow"


@pytest.mark.parametrize(
    ("test_id", "file", "expected"),
    [
        ("tests.test_arguments.test_required_argument", None, Layer.UNIT),
        ("test_requires_value", None, Layer.UNIT),
        ("test_termui_echo", None, Layer.UNIT),
        ("test_parameter_name_transform[capital-sharp-s-argument]", None, Layer.UNIT),
        ("tests.test_requests.TestRequests.test_basic_building", None, Layer.UNIT),
        ("tests.test_utils.test_pragmas[<meta http-equiv=...>]", None, Layer.UNIT),
        ("capital", "src/required/termui.py", Layer.UNKNOWN),
        ("test_login", "tests/ui/test_login.py", Layer.UI),
        ("LoginSeleniumTest", None, Layer.UI),
        ("checkout.e2e.spec.ts", None, Layer.UI),
        ("com.acme.uitests.LoginTest", None, Layer.UI),
        ("com.acme.e2etests.LoginTest", None, Layer.UI),
        ("test_a", "tests/webui/test_a.py", Layer.UI),
        ("UIsTest", None, Layer.UI),
        ("UserAPIsTest", None, Layer.SERVICE),
        ("OrderApiTest", None, Layer.SERVICE),
        ("OrderAPITest", None, Layer.SERVICE),
        ("com.acme.CalcTest.add", None, Layer.UNIT),
        ("com.acme.integrationtests.CalcTest.add", None, Layer.SERVICE),
        ("com.acme.contracttest.CalcTest.add", None, Layer.SERVICE),
        ("test_user", "src/services/user_test.py", Layer.SERVICE),
        ("test_user", "src/apis/user_test.py", Layer.SERVICE),
        ("test_user", "src/integrations/user_test.py", Layer.SERVICE),
        ("test_user", "src/contracts/user_test.py", Layer.SERVICE),
        ("test_uid", "src/serviceable/user_test.py", Layer.UNIT),
        ("test_checkout", "src/features/cart.feature", Layer.UI),
        ("checkout", "src/test/cart.py", Layer.UNIT),
    ],
)
def test_classify_layer_matches_whole_tokens(test_id, file, expected, cfg):
    assert classify_layer(test_id, file, cfg) == expected


def test_classify_layer_custom_rules(cfg):
    cfg.layers.ui = ["browser-tests/", "web flow"]
    assert classify_layer("unit", r"src\browser-tests\login.py", cfg) == Layer.UI
    assert classify_layer("test_web_flow", None, cfg) == Layer.UI
    assert classify_layer("test_web_flowing", None, cfg) == Layer.UNIT
    assert classify_layer("web", "flow", cfg) == Layer.UNKNOWN
    assert classify_layer("unit", "src/notbrowser-tests/login.py", cfg) == Layer.UNIT
    cfg.layers.service = ["shop"]
    assert classify_layer("shop.test_order", None, cfg) == Layer.SERVICE
    assert classify_layer("shopfront.test_order", None, cfg) == Layer.UNIT
    assert classify_layer("shops.test_order", None, cfg) == Layer.UNIT


def test_same_sha_rerun_is_flake_and_books_triage(cfg):
    runs = [
        make_run("r1", "sha1", 1, 10, {UI: F, UNIT: P}, duration=60),
        make_run("r1b", "sha1", 2, 10, {UI: P, UNIT: P}, duration=60),
    ] + [make_run(f"r{i}", f"sha{i}", 1, i, {UI: P, UNIT: P}, duration=60) for i in range(2, 8)]
    ledger = build_ledger(runs, cfg, now=NOW)
    ui = ledger.accounts[UI]
    assert ui.rerun_passes == 1
    assert ui.flake_rate > 0
    kinds = {e.kind for e in ui.entries}
    assert (
        EntryKind.TRIAGE_TIME in kinds and EntryKind.RERUN_COMPUTE in kinds and EntryKind.CI_COMPUTE in kinds
    )
    assert ledger.accounts[UNIT].rerun_passes == 0


def _cost(acc, kind):
    return sum(e.amount_usd for e in acc.entries if e.kind == kind)


def test_rerun_minutes_are_booked_once(cfg):
    # 4 tests x 60 s on attempt 1, rerun of the whole job on attempt 2: 8 CI minutes in all.
    tests = {UI: F, UNIT: P, "t.a": P, "t.b": P}
    runs = [
        make_run("r1", "sha1", 1, 5, tests, duration=60),
        make_run("r1b", "sha1", 2, 5, dict.fromkeys(tests, P), duration=60),
    ]
    ledger = build_ledger(runs, cfg, now=NOW)
    compute = sum(
        _cost(a, EntryKind.CI_COMPUTE) + _cost(a, EntryKind.RERUN_COMPUTE) for a in ledger.accounts.values()
    )
    assert compute == pytest.approx(8 * cfg.rates.ci_minute_usd)


def test_rerun_is_charged_to_the_test_that_caused_it(cfg):
    tests = {UI: F, UNIT: P, "t.a": P, "t.b": P}
    runs = [
        make_run("r1", "sha1", 1, 5, tests, duration=60),
        make_run("r1b", "sha1", 2, 5, dict.fromkeys(tests, P), duration=60),
    ]
    ledger = build_ledger(runs, cfg, now=NOW)
    # The flaky test pays for the whole 4-minute rerun; the stable ones only came along.
    assert _cost(ledger.accounts[UI], EntryKind.RERUN_COMPUTE) == pytest.approx(4 * cfg.rates.ci_minute_usd)
    for stable in (UNIT, "t.a", "t.b"):
        assert _cost(ledger.accounts[stable], EntryKind.RERUN_COMPUTE) == 0
        assert _cost(ledger.accounts[stable], EntryKind.CI_COMPUTE) == pytest.approx(cfg.rates.ci_minute_usd)


def test_rerun_cost_is_split_between_tests_that_failed(cfg):
    tests = {UI: F, UNIT: F, "t.a": P, "t.b": P}
    runs = [
        make_run("r1", "sha1", 1, 5, tests, duration=60),
        make_run("r1b", "sha1", 2, 5, dict.fromkeys(tests, P), duration=60),
    ]
    ledger = build_ledger(runs, cfg, now=NOW)
    for culprit in (UI, UNIT):
        assert _cost(ledger.accounts[culprit], EntryKind.RERUN_COMPUTE) == pytest.approx(
            2 * cfg.rates.ci_minute_usd
        )


def test_rerun_with_no_failure_before_it_charges_each_test_its_own_time(cfg):
    # A manual rerun: nothing failed on attempt 1, so no test caused it.
    runs = [
        make_run("r1", "sha1", 1, 5, {UI: P, UNIT: P}, duration=60),
        make_run("r1b", "sha1", 2, 5, {UI: P, UNIT: P}, duration=60),
    ]
    ledger = build_ledger(runs, cfg, now=NOW)
    for test_id in (UI, UNIT):
        assert _cost(ledger.accounts[test_id], EntryKind.RERUN_COMPUTE) == pytest.approx(
            cfg.rates.ci_minute_usd
        )


def _matrix_history(failing_job_on_sha2: str) -> list:
    """Six commits, each tested on a windows and a linux job; one commit fails on one job."""
    runs = []
    for i in range(1, 7):
        for job in ("windows", "linux"):
            outcome = F if (i == 2 and job == failing_job_on_sha2) else P
            runs.append(make_run(f"{job}{i}", f"sha{i}", 1, 10 - i, {UNIT: outcome}, job=job))
    return runs


@pytest.mark.parametrize("failing_job", ["windows", "linux"])
def test_matrix_jobs_of_one_sha_are_not_reruns(cfg, failing_job):
    # A genuine failure on one OS for sha2 must not be cleared by the other OS passing.
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=7), message="fix: path handling")]
    ledger = build_ledger(_matrix_history(failing_job), cfg, fixes=fixes, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.rerun_passes == 0 and acc.flake_rate == 0
    assert acc.regressions_caught == 1
    assert _cost(acc, EntryKind.RERUN_COMPUTE) == 0


def test_rerun_within_one_matrix_job_is_still_a_flake(cfg):
    runs = _matrix_history("windows") + [make_run("windows2b", "sha2", 2, 8, {UNIT: P}, job="windows")]
    ledger = build_ledger(runs, cfg, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.rerun_passes == 1
    assert acc.flake_rate == pytest.approx(1 / 12, abs=1e-3)  # 1 flaky job run of 12 tested
    assert acc.regressions_caught == 0


def test_rerun_of_one_matrix_job_is_charged_to_failures_in_that_job(cfg):
    # windows fails UI and reruns; linux fails UNIT and is not rerun. Only UI caused the rerun.
    runs = [
        make_run("w1", "sha1", 1, 5, {UI: F, UNIT: P}, duration=60, job="windows"),
        make_run("l1", "sha1", 1, 5, {UI: P, UNIT: F}, duration=60, job="linux"),
        make_run("w1b", "sha1", 2, 5, {UI: P, UNIT: P}, duration=60, job="windows"),
    ]
    ledger = build_ledger(runs, cfg, now=NOW)
    assert _cost(ledger.accounts[UI], EntryKind.RERUN_COMPUTE) == pytest.approx(2 * cfg.rates.ci_minute_usd)
    assert _cost(ledger.accounts[UNIT], EntryKind.RERUN_COMPUTE) == 0


def test_genuine_failure_followed_by_fix_commit_is_credited(cfg):
    runs = [make_run("r1", "sha1", 1, 20, {UNIT: F})] + [
        make_run(f"r{i}", f"sha{i}", 1, i, {UNIT: P}) for i in range(2, 8)
    ]
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=19), message="fix: rounding bug")]
    ledger = build_ledger(runs, cfg, fixes=fixes, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.regressions_caught == 1
    assert acc.total_value == cfg.rates.regression_value_usd
    assert acc.verdict == Verdict.ASSET


def test_fix_commit_outside_window_is_not_credited(cfg):
    runs = [make_run("r1", "sha1", 1, 20, {UNIT: F})] + [
        make_run(f"r{i}", f"sha{i}", 1, i, {UNIT: P}) for i in range(2, 8)
    ]
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=10), message="fix: unrelated")]
    ledger = build_ledger(runs, cfg, fixes=fixes, now=NOW)
    assert ledger.accounts[UNIT].regressions_caught == 0


def _fix_five_days_after_failure():
    runs = [make_run("r1", "sha1", 1, 20, {UNIT: F})] + [
        make_run(f"r{i}", f"sha{i}", 1, i, {UNIT: P}) for i in range(2, 8)
    ]
    return runs, [FixCommit(sha="f1", timestamp=NOW - timedelta(days=15), message="fix: calc")]


def test_fix_window_is_configurable():
    runs, fixes = _fix_five_days_after_failure()
    default = build_ledger(runs, Config(window_days=90), fixes=fixes, now=NOW)
    assert default.accounts[UNIT].regressions_caught == 0
    week = Config.model_validate({"window_days": 90, "thresholds": {"fix_window_days": 7}})
    ledger = build_ledger(runs, week, fixes=fixes, now=NOW)
    assert ledger.accounts[UNIT].regressions_caught == 1


@pytest.mark.parametrize("days", [0, -1])
def test_fix_window_must_be_positive(days):
    with pytest.raises(ValidationError, match="fix_window_days"):
        Config.model_validate({"thresholds": {"fix_window_days": days}})


def _broken_then_fixed(n_tests: int) -> list:
    """One bad commit breaks n tests, then five green commits."""
    tests = [f"com.acme.unit.T{i}Test.case" for i in range(n_tests)]
    runs = [make_run("bad", "sha1", 1, 20, dict.fromkeys(tests, F))]
    runs += [make_run(f"r{i}", f"sha{i}", 1, 20 - i, dict.fromkeys(tests, P)) for i in range(2, 7)]
    return runs


def test_one_fix_commit_is_worth_one_regression_in_total(cfg):
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=19), message="fix: pricing")]
    ledger = build_ledger(_broken_then_fixed(40), cfg, fixes=fixes, now=NOW)
    accounts = list(ledger.accounts.values())
    # Every test still records that it caught the regression...
    assert all(a.regressions_caught == 1 and a.credited_fixes == ["f1"] for a in accounts)
    # ...but the defect is worth regression_value_usd once, split 40 ways.
    assert ledger.total_value == pytest.approx(cfg.rates.regression_value_usd)
    assert all(a.total_value == pytest.approx(cfg.rates.regression_value_usd / 40) for a in accounts)
    entry = next(e for e in accounts[0].entries if e.kind == EntryKind.REGRESSION_CAUGHT)
    assert entry.quantity == pytest.approx(1 / 40) and entry.note == "fix f1 shared by 40 tests"


def test_shared_and_solo_fixes_are_valued_separately(cfg):
    # A and B both fail before fix f1 and go green; later only A fails before fix f2.
    a, b = "com.acme.unit.ATest.case", "com.acme.unit.BTest.case"
    runs = [
        make_run("r1", "sha1", 1, 20, {a: F, b: F}),
        make_run("r1g", "sha1g", 1, 15, {a: P, b: P}),
        make_run("r2", "sha2", 1, 10, {a: F, b: P}),
    ]
    runs += [make_run(f"r{i}", f"sha{i}", 1, 10 - i, {a: P, b: P}) for i in range(3, 7)]
    fixes = [
        FixCommit(sha="f1", timestamp=NOW - timedelta(days=19), message="fix: one"),
        FixCommit(sha="f2", timestamp=NOW - timedelta(days=9), message="fix: two"),
    ]
    ledger = build_ledger(runs, cfg, fixes=fixes, now=NOW)
    value = cfg.rates.regression_value_usd
    assert ledger.accounts[a].regressions_caught == 2
    assert ledger.accounts[a].total_value == pytest.approx(1.5 * value)
    assert ledger.accounts[b].regressions_caught == 1
    assert ledger.accounts[b].total_value == pytest.approx(0.5 * value)
    assert ledger.total_value == pytest.approx(2 * value)


def test_two_fix_commits_at_the_same_time_both_count(cfg):
    # Two failures of one test, two fixes with the same timestamp (e.g. a rebase-merge).
    runs = [make_run("r1", "sha1", 1, 20, {UNIT: F}), make_run("r2", "sha2", 1, 20, {UNIT: F})]
    runs += [make_run(f"r{i}", f"sha{i}", 1, 19 - i, {UNIT: P}) for i in range(3, 8)]
    when = NOW - timedelta(days=19)
    fixes = [
        FixCommit(sha="f1", timestamp=when, message="fix: one"),
        FixCommit(sha="f2", timestamp=when, message="fix: two"),
    ]
    assert build_ledger(runs, cfg, fixes=fixes, now=NOW).accounts[UNIT].regressions_caught == 2


def _always_red_with_unrelated_fixes() -> tuple[list, list]:
    """BROKEN fails on 20 consecutive commits while the team lands 5 unrelated fixes."""
    broken, ok = "com.acme.unit.BrokenTest.case", UNIT
    runs = [make_run(f"r{i}", f"sha{i:03d}", 1, 20 - i, {broken: F, ok: P}) for i in range(20)]
    fixes = [
        FixCommit(sha=f"f{i}", timestamp=NOW - timedelta(days=19 - 4 * i), message="fix: other")
        for i in range(5)
    ]
    return runs, fixes


def test_test_that_never_recovers_earns_no_credit(cfg):
    runs, fixes = _always_red_with_unrelated_fixes()
    acc = build_ledger(runs, cfg, fixes=fixes, now=NOW).accounts["com.acme.unit.BrokenTest.case"]
    assert acc.regressions_caught == 0 and acc.total_value == 0
    assert acc.verdict != Verdict.ASSET


def test_credit_goes_to_the_fix_after_which_the_test_recovered(cfg):
    # Red for 5 commits through an unrelated fix, then the real fix, then green.
    runs = [make_run(f"r{d}", f"sha{d}", 1, d, {UNIT: F}) for d in (20, 19, 18, 17, 16)]
    runs += [make_run(f"g{d}", f"shag{d}", 1, d, {UNIT: P}) for d in (14, 13, 12, 11, 10)]
    unrelated = FixCommit(sha="f-other", timestamp=NOW - timedelta(days=18.5), message="fix: other")
    real = FixCommit(sha="f-real", timestamp=NOW - timedelta(days=15), message="fix: rounding")
    acc = build_ledger(runs, cfg, fixes=[unrelated, real], now=NOW).accounts[UNIT]
    assert acc.credited_fixes == ["f-real"]


def test_unused_fix_stays_available_to_the_test_it_repaired(cfg):
    # BROKEN stays red through every fix; OTHER fails once and recovers after f1.
    runs, fixes = _always_red_with_unrelated_fixes()
    other = "com.acme.unit.OtherTest.case"
    runs[0].results.append(runs[0].results[1].model_copy(update={"test_id": other, "outcome": F}))
    for r in runs[1:]:
        r.results.append(r.results[1].model_copy(update={"test_id": other}))
    ledger = build_ledger(runs, cfg, fixes=fixes, now=NOW)
    assert ledger.accounts[other].credited_fixes == ["f0"]
    # f0 is not shared with the broken test, so OTHER gets its full value.
    assert ledger.accounts[other].total_value == pytest.approx(cfg.rates.regression_value_usd)


def test_recovery_is_judged_in_the_failing_job(cfg):
    # Fails on windows; after the fix linux passes but windows stays red: no credit.
    runs = [make_run("w1", "sha1", 1, 20, {UNIT: F}, job="windows")]
    runs += [make_run(f"w{i}", f"sha{i}", 1, 20 - i, {UNIT: F}, job="windows") for i in range(2, 7)]
    runs += [make_run(f"l{i}", f"sha{i}", 1, 20 - i, {UNIT: P}, job="linux") for i in range(1, 7)]
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=19.5), message="fix: path")]
    assert build_ledger(runs, cfg, fixes=fixes, now=NOW).accounts[UNIT].regressions_caught == 0


def test_flaky_failure_is_not_credited_even_with_nearby_fix(cfg):
    runs = [
        make_run("r1", "sha1", 1, 20, {UNIT: F}),
        make_run("r1b", "sha1", 2, 20, {UNIT: P}),
    ] + [make_run(f"r{i}", f"sha{i}", 1, i, {UNIT: P}) for i in range(2, 8)]
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=19), message="fix: something")]
    ledger = build_ledger(runs, cfg, fixes=fixes, now=NOW)
    assert ledger.accounts[UNIT].regressions_caught == 0


def test_quarantine_verdict_for_high_flake(cfg):
    runs = []
    for i in range(1, 11):
        runs.append(make_run(f"r{i}", f"sha{i}", 1, i, {UI: F if i % 2 else P}, duration=30))
        if i % 2:
            runs.append(make_run(f"r{i}b", f"sha{i}", 2, i, {UI: P}, duration=30))
    ledger = build_ledger(runs, cfg, now=NOW)
    assert ledger.accounts[UI].verdict == Verdict.QUARANTINE


def test_retire_requires_min_cost_and_hold_otherwise():
    cfg = Config(window_days=90)
    cheap = [make_run(f"r{i}", f"sha{i}", 1, i, {UNIT: P}, duration=0.1) for i in range(1, 8)]
    ledger = build_ledger(cheap, cfg, now=NOW)
    assert ledger.accounts[UNIT].verdict == Verdict.HOLD
    churn = {
        "src/test/java/com/acme/ui/CheckoutSeleniumTest.java": ChurnRecord(
            file="src/test/java/com/acme/ui/CheckoutSeleniumTest.java", commits=6, lines_changed=400
        )
    }
    expensive = [
        make_run(
            f"r{i}",
            f"sha{i}",
            1,
            i,
            {UI: P},
            duration=120,
            file="src/test/java/com/acme/ui/CheckoutSeleniumTest.java",
        )
        for i in range(1, 8)
    ]
    ledger = build_ledger(expensive, cfg, churn=churn, now=NOW)
    acc = ledger.accounts[UI]
    assert acc.layer == Layer.UI
    assert acc.churn_lines == 400 and any(e.kind == EntryKind.MAINTENANCE for e in acc.entries)
    assert acc.verdict == Verdict.RETIRE


@pytest.mark.parametrize(
    "reported",
    [
        "test/a.js",
        "./test/a.js",
        "test\\a.js",
        "/home/ci/repo/test/a.js",
        "C:\\ci\\repo\\test\\a.js",
    ],
)
def test_report_file_spellings_find_the_same_churn(cfg, reported):
    churn = {"test/a.js": ChurnRecord(file="test/a.js", commits=3, lines_changed=100)}
    run = make_run("r1", "sha1", 1, 5, {UNIT: P}, file=reported)
    ledger = build_ledger([run], cfg, churn=churn, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.file == "test/a.js" and acc.churn_lines == 100
    assert _cost(acc, EntryKind.MAINTENANCE) == pytest.approx(187.5)  # 100 lines x 1.5 min x $75/h


def test_longest_churn_suffix_wins_for_an_absolute_report_path(cfg):
    churn = {
        "a.js": ChurnRecord(file="a.js", commits=3, lines_changed=5),
        "test/a.js": ChurnRecord(file="test/a.js", commits=3, lines_changed=100),
    }
    run = make_run("r1", "sha1", 1, 5, {UNIT: P}, file="/home/ci/repo/test/a.js")
    ledger = build_ledger([run], cfg, churn=churn, now=NOW)
    assert ledger.accounts[UNIT].file == "test/a.js" and ledger.accounts[UNIT].churn_lines == 100


def test_nunit_namespace_path_is_resolved_against_tracked_files(cfg):
    churn = {
        "src/NodaTime.Test/Calendars/Foo.cs": ChurnRecord(
            file="src/NodaTime.Test/Calendars/Foo.cs",
            commits=3,
            lines_changed=100,
        ),
    }
    run = make_run("r1", "sha1", 1, 5, {UNIT: P}, file="NodaTime/Test/Calendars/Foo.cs")
    ledger = build_ledger([run], cfg, churn=churn, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.file == "src/NodaTime.Test/Calendars/Foo.cs"
    assert acc.churn_lines == 100


@pytest.mark.parametrize(
    ("reported", "tracked"),
    [
        ("Foo.cs", ["src/NodaTime.Test/Foo.cs"]),
        (
            "NodaTime/Test/Foo.cs",
            ["a/NodaTime.Test/Foo.cs", "b/NodaTime.Test/Foo.cs"],
        ),
        ("Acme/Billing/Tests/InvoiceTest.cs", ["src/Shipping.Tests/InvoiceTest.cs"]),
    ],
)
def test_nunit_namespace_path_ambiguous_or_bare_is_not_resolved(cfg, reported, tracked):
    churn = {path: ChurnRecord(file=path, commits=3, lines_changed=100) for path in tracked}
    run = make_run("r1", "sha1", 1, 5, {UNIT: P}, file=reported)
    ledger = build_ledger([run], cfg, churn=churn, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.file == reported
    assert acc.churn_lines == 0


@pytest.mark.parametrize(
    ("reported", "expected_file", "expected_lines"),
    [
        # A report made in another checkout of a monorepo still finds its own file.
        ("/ci/repo/packages/x/test/a.js", "test/a.js", 100),
        # A bare file name at the end of a foreign path names no tracked file here.
        ("/usr/lib/node_modules/foo/index.js", "/usr/lib/node_modules/foo/index.js", 0),
    ],
)
def test_absolute_report_path_is_resolved_through_the_tracked_files(
    cfg, reported, expected_file, expected_lines
):
    churn = {
        "test/a.js": ChurnRecord(file="test/a.js", commits=3, lines_changed=100),
        "index.js": ChurnRecord(file="index.js", commits=2, lines_changed=10),
    }
    tracked = {"test/a.js", "index.js"}
    run = make_run("r1", "sha1", 1, 5, {UNIT: P}, file=reported)
    ledger = build_ledger([run], cfg, churn=churn, tracked_files=tracked, now=NOW)
    acc = ledger.accounts[UNIT]
    assert acc.file == expected_file and acc.churn_lines == expected_lines
    assert _cost(acc, EntryKind.MAINTENANCE) == pytest.approx(expected_lines * 1.5 / 60 * 75)


def test_file_under_the_repo_root_is_stored_relative(cfg, tmp_path):
    repo = tmp_path / "repo"
    (repo / "test").mkdir(parents=True)
    run = make_run("r1", "sha1", 1, 5, {UNIT: P}, file=str(repo / "test" / "a.js"))
    ledger = build_ledger([run], cfg, repo_root=repo, now=NOW)
    assert ledger.accounts[UNIT].file == "test/a.js"


def test_demote_ui_test_that_is_far_costlier_per_catch_than_service_layer(cfg):
    svc = "com.acme.api.OrderServiceIT.creates_order"
    runs = [make_run("r1", "sha1", 1, 20, {svc: F, UI: F}, duration=1.0)]
    runs[0].results[1].duration_s = 300.0
    for i in range(2, 9):
        r = make_run(f"r{i}", f"sha{i}", 1, i, {svc: P, UI: P}, duration=1.0)
        r.results[1].duration_s = 300.0
        runs.append(r)
    fixes = [FixCommit(sha="f1", timestamp=NOW - timedelta(days=19), message="fix: order bug")]
    ledger = build_ledger(runs, cfg, fixes=fixes, now=NOW)
    assert ledger.accounts[svc].verdict == Verdict.ASSET
    assert ledger.accounts[UI].verdict == Verdict.DEMOTE


def test_insufficient_executions_is_hold(cfg):
    runs = [make_run("r1", "sha1", 1, 1, {UI: F}, duration=100)]
    ledger = build_ledger(runs, cfg, now=NOW)
    assert ledger.accounts[UI].verdict == Verdict.HOLD


def test_ai_signals_attach_to_account(cfg):
    f = "src/test/java/com/acme/ai/RecTest.java"
    runs = [
        make_run(f"r{i}", f"sha{i}", 1, i, {"com.acme.ai.RecTest.returns": P}, file=f) for i in range(1, 8)
    ]
    ledger = build_ledger(
        runs,
        cfg,
        ai_signals={f: {"ai_generated": True, "assertion_density": 0.0, "mutation_score": 0.2}},
        now=NOW,
    )
    acc = ledger.accounts["com.acme.ai.RecTest.returns"]
    assert acc.ai_generated and acc.mutation_score == 0.2 and acc.assertion_density == 0.0


def test_runs_outside_window_are_ignored(cfg):
    runs = [make_run("old", "shaold", 1, 200, {UNIT: F})] + [
        make_run(f"r{i}", f"sha{i}", 1, i, {UNIT: P}) for i in range(1, 6)
    ]
    ledger = build_ledger(runs, cfg, now=NOW)
    assert ledger.runs_analysed == 5 and ledger.accounts[UNIT].failures == 0


def test_flake_rate_is_per_commit_not_per_execution(cfg):
    # 10 commits; 4 of them fail then pass on a same-SHA rerun.
    # Executions = 14, but the honest flake rate is 4/10 commits = 0.40 (quarantine-grade).
    runs = []
    for i in range(1, 11):
        flaky = i <= 4
        runs.append(make_run(f"r{i}", f"sha{i}", 1, i, {UI: F if flaky else P}, duration=30))
        if flaky:
            runs.append(make_run(f"r{i}b", f"sha{i}", 2, i, {UI: P}, duration=30))
    acc = build_ledger(runs, cfg, now=NOW).accounts[UI]
    assert acc.executions == 14
    assert acc.flake_rate == 0.4
    assert acc.verdict == Verdict.QUARANTINE
