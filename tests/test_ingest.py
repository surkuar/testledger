from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import NOW
from typer.testing import CliRunner

from testledger.cli import app
from testledger.config import Config
from testledger.ingest import parse_allure_results, parse_cucumber_json, parse_junit_xml
from testledger.ingest.codeowners import CodeOwners
from testledger.ledger import build_ledger
from testledger.models import ChurnRecord, EntryKind, Outcome


def test_parse_surefire_xml(fixtures):
    run = parse_junit_xml(fixtures / "junit/surefire.xml", run_id="r1", commit_sha="abc", attempt=1)
    assert run.run_id == "r1" and run.commit_sha == "abc" and run.source == "junit"
    assert len(run.results) == 12
    ids = {r.test_id for r in run.results}
    assert "com.acme.unit.PriceCalculatorTest.applies_discount" in ids
    failed = [r for r in run.results if r.outcome.is_failure]
    assert len(failed) == 2 and all(r.message for r in failed)
    assert all(r.file for r in run.results)


def test_pytest_xunit2_gets_file_from_classname(fixtures):
    run = parse_junit_xml(fixtures / "junit/pytest_xunit2.xml")
    by = {r.test_id: r for r in run.results}
    assert by["tests.test_sample.TestA.test_one"].file == "tests/test_sample.py"
    assert by["tests.test_sample.test_top"].file == "tests/test_sample.py"


def test_junit_without_file_from_other_tools_stays_unset(tmp_path):
    path = tmp_path / "TEST-gradle.xml"
    path.write_text(
        '<testsuite name="com.acme.PriceTest" tests="1">'
        '<testcase classname="com.acme.PriceTest" name="applies" time="0.1"/></testsuite>',
        encoding="utf-8",
    )
    assert parse_junit_xml(path).results[0].file is None


def test_pytest_nested_class_maps_to_module_file(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite name="pytest" tests="1">'
        '<testcase classname="tests.test_a.TestA.TestInner" name="test_x" time="0.1"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    assert parse_junit_xml(path).results[0].file == "tests/test_a.py"


def test_pytest_file_attribute_is_kept_and_not_overwritten(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite name="pytest" tests="1">'
        '<testcase classname="tests.test_a.TestA" name="test_x" file="tests/other/test_a.py" time="0.1"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    assert parse_junit_xml(path).results[0].file == "tests/other/test_a.py"


def test_pytest_case_without_classname_gets_no_file(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite name="pytest" tests="1">'
        '<testcase name="test_x" time="0.1"/></testsuite></testsuites>',
        encoding="utf-8",
    )
    result = parse_junit_xml(path).results[0]
    assert result.file is None
    assert result.suite == "pytest"


def test_pytest_report_books_maintenance_cost_through_ledger(tmp_path, cfg):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite name="pytest" tests="1" timestamp="2026-10-30T10:00:00+00:00">'
        '<testcase classname="tests.test_sample.TestA" name="test_one" time="0.1"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    run = parse_junit_xml(path, run_id="r1", commit_sha="sha1")
    churn = {"tests/test_sample.py": ChurnRecord(file="tests/test_sample.py", commits=3, lines_changed=100)}
    ledger = build_ledger([run], cfg, churn=churn, now=NOW)
    acc = ledger.accounts["tests.test_sample.TestA.test_one"]
    assert sum(e.amount_usd for e in acc.entries if e.kind == EntryKind.MAINTENANCE) > 0


def test_parse_testng_xml(fixtures):
    run = parse_junit_xml(fixtures / "junit/testng-results.xml")
    by = {r.test_id: r for r in run.results}
    assert set(by) == {
        "com.acme.LoginTest.validLogin",
        "com.acme.LoginTest.lockedAccount",
        "com.acme.LoginTest.sso",
    }
    assert by["com.acme.LoginTest.lockedAccount"].outcome == Outcome.FAILED
    assert by["com.acme.LoginTest.sso"].outcome == Outcome.SKIPPED
    assert by["com.acme.LoginTest.validLogin"].duration_s == 1.2


def test_parse_cucumber_json(fixtures):
    ts = datetime(2026, 9, 15, tzinfo=UTC)
    run = parse_cucumber_json(fixtures / "cucumber/cucumber.json", started_at=ts, commit_sha="abc", attempt=2)
    assert run.source == "cucumber" and run.attempt == 2 and run.started_at == ts
    assert len(run.results) == 3
    checkout = [r for r in run.results if r.suite == "Checkout"]
    assert len(checkout) == 2 and all("@ui" in r.tags for r in checkout)
    assert all(r.file == "features/checkout.feature" for r in checkout)
    assert all(r.duration_s > 0 for r in run.results)


ALLURE = "allure/allure-results"
T0 = 1790000000000  # epoch ms used by the fixture's start/stop times
LOCKED = "com.acme.ui.LoginTest.locked_account"


def test_parse_allure_results(fixtures):
    runs = parse_allure_results(fixtures / ALLURE, run_id="r1", commit_sha="abc", branch="main")
    assert [(r.run_id, r.attempt) for r in runs] == [("r1", 1), ("r1-retry1", 2)]
    first, retry = runs
    assert all(r.source == "allure" and r.commit_sha == "abc" and r.branch == "main" for r in runs)
    by = {r.test_id: r for r in first.results}
    assert set(by) == {  # container, attachment and executor.json are ignored
        "com.acme.api.CartApiTest.adds_item",
        LOCKED,
        "tests/test_payments.py::test_refund",
        "com.acme.unit.TaxTest.vat_eu",
    }
    assert (
        by[LOCKED].outcome == Outcome.FAILED and by[LOCKED].message == "expected 'Locked' but was 'Welcome'"
    )
    assert by[LOCKED].duration_s == 2.5
    assert by["tests/test_payments.py::test_refund"].outcome == Outcome.ERROR
    assert by["com.acme.unit.TaxTest.vat_eu"].outcome == Outcome.SKIPPED
    # suite: testClass, then suite, then package
    assert by["com.acme.api.CartApiTest.adds_item"].suite == "com.acme.api.CartApiTest"
    assert by["tests/test_payments.py::test_refund"].suite == "test_payments"
    assert by["com.acme.unit.TaxTest.vat_eu"].suite == "com.acme.unit"
    assert by["com.acme.api.CartApiTest.adds_item"].tags == ["smoke"]
    # the retry round holds only the retried test, ordered by start, and starts later
    assert [(r.test_id, r.outcome) for r in retry.results] == [(LOCKED, Outcome.PASSED)]
    assert first.started_at == datetime.fromtimestamp((T0 + 500) / 1000, tz=UTC)  # earliest start
    assert retry.started_at > first.started_at


def test_allure_retries_are_ordered_by_start_and_offset_from_folder_attempt(tmp_path):
    for name, status, start in (("c", "passed", 3000), ("a", "failed", 1000), ("b", "broken", 2000)):
        (tmp_path / f"{name}-result.json").write_text(
            json.dumps(
                {
                    "historyId": "h",
                    "fullName": "T.t",
                    "name": "t",
                    "status": status,
                    "start": start,
                    "stop": start + 10,
                }
            ),
            encoding="utf-8",
        )
    runs = parse_allure_results(tmp_path, run_id="r", attempt=2)
    assert [(r.attempt, r.results[0].outcome) for r in runs] == [
        (2, Outcome.FAILED),
        (3, Outcome.ERROR),
        (4, Outcome.PASSED),
    ]


def test_allure_retry_is_a_flake_not_a_regression(fixtures):
    runs = parse_allure_results(fixtures / ALLURE, commit_sha="abc", started_at=NOW)
    ledger = build_ledger(runs, Config(window_days=90), now=NOW)
    acc = ledger.accounts[LOCKED]
    assert acc.rerun_passes == 1 and acc.flake_rate == 1.0
    assert acc.regressions_caught == 0


def _allure_cases(folder, *cases, commit_sha="abc"):
    for i, case in enumerate(cases):
        data = {"fullName": "tests.test_a#test_p", "name": "test_p", "status": "passed", "start": T0 + i}
        (folder / f"{i}-result.json").write_text(json.dumps(data | case), encoding="utf-8")
    return parse_allure_results(folder, commit_sha=commit_sha, started_at=NOW)


def test_surefire_resolves_only_unique_tracked_classes(tmp_path, cfg):
    report = tmp_path / "TEST-org.a.FooTest.xml"
    report.write_text(
        '<testsuite name="org.a.FooTest">'
        '<testcase classname="org.a.FooTest$Nested" name="one"/>'
        '<testcase classname="org.a.FooTest" name="two"/>'
        '<testcase classname="org.a.FooTest" name="three" file="custom/Other.java"/>'
        '<testcase name="no_class"/>'
        "</testsuite>",
        encoding="utf-8",
    )
    run = parse_junit_xml(report, started_at=NOW)
    source = "app/src/test/java/org/a/FooTest.java"
    churn = {source: ChurnRecord(file=source, commits=2, lines_changed=20)}
    tracked = {source, "src/test/java/other/org2/a/FooTest.java"}
    owners = CodeOwners.parse("/app/ @app")
    ledger = build_ledger([run], cfg, now=NOW, tracked_files=tracked, churn=churn, codeowners=owners)
    for key in ("org.a.FooTest$Nested.one", "org.a.FooTest.two"):
        acc = ledger.accounts[key]
        assert acc.file == source and acc.owners == ["@app"]
        assert acc.churn_lines == 10
        assert any(e.kind == EntryKind.MAINTENANCE and e.amount_usd > 0 for e in acc.entries)
    assert ledger.accounts["org.a.FooTest.three"].file == "custom/Other.java"
    assert ledger.accounts["org.a.FooTest.no_class"].file is None

    # A second module can have the same class without any recent edits.
    tracked.add("other/src/test/java/org/a/FooTest.java")
    ambiguous = build_ledger([run], cfg, now=NOW, tracked_files=tracked, churn=churn, codeowners=owners)
    account = ambiguous.accounts["org.a.FooTest.two"]
    assert account.file is None and not account.owners and account.churn_lines == 0


def test_allure_sources_use_original_names_and_tracked_files(tmp_path, cfg):
    runs = _allure_cases(
        tmp_path,
        {"fullName": "tests.test_api.TestClient#test_p", "parameters": [{"name": "port", "value": "1"}]},
        {"fullName": "org.a.FooTest.test_java"},
        {"fullName": "display", "labels": [{"name": "testClass", "value": "org.b.BarTest"}]},
        {"fullName": "tests.test_absent#test_p"},
    )
    tracked = {"tests/test_api.py", "src/test/java/org/a/FooTest.java", "src/test/java/org/b/BarTest.java"}
    ledger = build_ledger(runs, cfg, now=NOW, tracked_files=tracked)
    assert [ledger.accounts[r.test_id].file for r in runs[0].results] == [
        "tests/test_api.py",
        "src/test/java/org/a/FooTest.java",
        "src/test/java/org/b/BarTest.java",
        None,
    ]
    assert all(a.file is None for a in build_ledger(runs, cfg, now=NOW).accounts.values())


def test_allure_mixed_sources_do_not_guess_by_basename_or_language(tmp_path, cfg):
    runs = _allure_cases(
        tmp_path,
        {"fullName": "tests.test_api#test_p", "labels": [{"name": "framework", "value": "pytest"}]},
        {"fullName": "org.a.FooTest#method", "labels": [{"name": "framework", "value": "junit5"}]},
        {"fullName": "test_other#test_p"},
        {"fullName": "tests.test_top#test_p"},
    )
    tracked = {"tests/test_api.java", "org/a.py", "pkg/test_other.py", "app/tests/test_top.py"}
    ledger = build_ledger(runs, cfg, now=NOW, tracked_files=tracked)
    assert ledger.accounts["tests.test_top#test_p"].file == "app/tests/test_top.py"
    assert sum(a.file is not None for a in ledger.accounts.values()) == 1


@pytest.mark.parametrize("histories", [("a", "b", "c"), ("h", "h", "h")])
def test_allure_parameters_separate_cases_even_with_the_same_display_name(tmp_path, cfg, histories):
    runs = _allure_cases(
        tmp_path,
        *(
            {"historyId": history, "parameters": [{"name": "x", "value": f"private-{i}", "mode": "masked"}]}
            for i, history in enumerate(histories)
        ),
    )
    ledger = build_ledger(runs, cfg, now=NOW)
    assert len(runs) == 1 and len(ledger.accounts) == 3
    assert all("private-" not in test_id for test_id in ledger.accounts)


def test_allure_pytest_case_keeps_its_history_when_generated_values_change(tmp_path, cfg):
    runs = []
    for value in ("before", "after"):
        folder = tmp_path / value
        folder.mkdir()
        runs += _allure_cases(
            folder,
            {"name": "test_p[uuid]", "historyId": value, "parameters": [{"name": "x", "value": value}]},
            commit_sha=value,
        )
    ledger = build_ledger(runs, cfg, now=NOW)
    assert set(ledger.accounts) == {"tests.test_a#test_p[uuid]"}
    assert ledger.accounts["tests.test_a#test_p[uuid]"].executions == 2


def test_allure_pytest_retry_with_a_new_parameter_value(tmp_path, cfg):
    runs = _allure_cases(
        tmp_path,
        {
            "name": "test_p[uuid]",
            "historyId": "a",
            "parameters": [{"name": "x", "value": "one"}],
            "status": "failed",
        },
        {"name": "test_p[uuid]", "historyId": "b", "parameters": [{"name": "x", "value": "two"}]},
    )
    assert [run.attempt for run in runs] == [1, 2]
    (account,) = build_ledger(runs, cfg, now=NOW).accounts.values()
    assert account.rerun_passes == 1 and account.flake_rate == 1.0


@pytest.mark.parametrize("mode", ["masked", "hidden"])
def test_allure_protected_pytest_parameter_stays_out_of_ledger_id(tmp_path, mode):
    case = {"name": "test_p[private]", "parameters": [{"name": "x", "value": "private", "mode": mode}]}
    (run,) = _allure_cases(tmp_path, case)
    assert "private" not in run.results[0].test_id


def test_allure_other_framework_keeps_distinct_inputs_with_bracketed_titles(tmp_path):
    title = {"name": "test_p[fast]", "labels": [{"name": "framework", "value": "testng"}]}
    (run,) = _allure_cases(
        tmp_path,
        *(dict(title, parameters=[{"name": "x", "value": value}]) for value in ("a", "b")),
    )
    assert len({result.test_id for result in run.results}) == 2


def test_allure_shared_history_does_not_invent_a_retry(tmp_path, cfg):
    # pytest can give two cases with the same parameter value different ids.
    shared = {"historyId": "h", "parameters": [{"name": "x", "value": "1"}]}
    runs = _allure_cases(
        tmp_path,
        dict(shared, name="test_p[first]", status="failed"),
        dict(shared, name="test_p[second]"),
        {"historyId": "h", "fullName": "T.a"},
        {"historyId": "h", "fullName": "T.b"},
    )
    ledger = build_ledger(runs, cfg, now=NOW)
    assert len(runs) == 1 and len(ledger.accounts) == 4
    assert {"T.a", "T.b"} <= ledger.accounts.keys()
    assert all(acc.flake_rate == 0 for acc in ledger.accounts.values())


@pytest.mark.parametrize("history", ["h", None])
def test_allure_parameter_order_and_excluded_values_do_not_split_a_retry(tmp_path, cfg, history):
    x, y = {"name": "x", "value": "1"}, {"name": "y", "value": "2"}
    stamp = {"name": "time", "excluded": True}
    runs = _allure_cases(
        tmp_path,
        {"historyId": history, "status": "failed", "parameters": [x, y, dict(stamp, value="before")]},
        {"historyId": history, "parameters": [y, x, dict(stamp, value="after")]},
    )
    ledger = build_ledger(runs, cfg, now=NOW)
    assert [run.attempt for run in runs] == [1, 2]
    (account,) = ledger.accounts.values()
    assert account.rerun_passes == 1 and account.flake_rate == 1.0


def test_allure_empty_and_invalid_folders(tmp_path):
    assert parse_allure_results(tmp_path) == []
    (tmp_path / "x-result.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="x-result.json"):
        parse_allure_results(tmp_path)


def test_allure_unknown_status_and_missing_times(tmp_path):
    (tmp_path / "u-result.json").write_text(
        json.dumps({"fullName": "T.u", "name": "u", "status": "unknown"}), encoding="utf-8-sig"
    )
    [run] = parse_allure_results(tmp_path, started_at=NOW)
    assert run.results[0].outcome == Outcome.SKIPPED and run.results[0].duration_s == 0.0
    assert run.started_at == NOW


def test_cli_reads_allure_folders(tmp_path: Path, fixtures: Path):
    for sha, attempt in (("aaaaaaa", 1), ("bbbbbbb", 1)):
        shutil.copytree(
            fixtures / ALLURE, tmp_path / "ci" / f"20261001-{sha}-attempt{attempt}" / "allure-results"
        )
    (tmp_path / "testledger.yml").write_text(
        "window_days: 3650\nsources:\n  junit_globs: []\n  cucumber_globs: []\n  git_repo: null\n",
        encoding="utf-8",
    )
    res = CliRunner().invoke(
        app,
        [
            "analyze",
            "--config",
            str(tmp_path / "testledger.yml"),
            "--reports",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
            "--skip-ci",
            "--skip-git",
        ],
    )
    assert res.exit_code == 0, res.output
    summary = json.loads((tmp_path / "out/summary.json").read_text(encoding="utf-8"))
    assert summary["runs_analysed"] == 4 and summary["tests"] == 4  # 2 folders x (run + retry round)
    ledger = json.loads((tmp_path / "out/ledger.json").read_text(encoding="utf-8"))
    locked = next(a for a in ledger["accounts"] if a["test_id"] == LOCKED)
    assert locked["executions"] == 4 and locked["flake_rate"] == 1.0  # fail -> pass retry in each folder
    assert locked["regressions_caught"] == 0
    kinds = {e["kind"] for e in locked["entries"]}
    assert {"rerun_compute", "triage_time"} <= kinds


def test_parse_nunit3(fixtures):
    run = parse_junit_xml(fixtures / "nunit/nunit3.xml", commit_sha="abc", attempt=2)
    assert run.commit_sha == "abc" and run.attempt == 2
    assert run.started_at == datetime(2026, 11, 20, 12, tzinfo=UTC)
    assert [r.outcome for r in run.results] == [
        Outcome.PASSED,
        Outcome.FAILED,
        Outcome.ERROR,
        Outcome.SKIPPED,
        Outcome.SKIPPED,
        Outcome.SKIPPED,
        Outcome.PASSED,  # Warning
        Outcome.SKIPPED,  # Cancelled
        Outcome.ERROR,  # Invalid
        Outcome.PASSED,
    ]
    assert run.results[4].message == "not ready" and run.results[6].message == "slow"
    assert run.results[-1].test_id == "Shop.Other.Saves"  # no fullname: classname.name, like JUnit
    first, failed, *_ = run.results
    assert first.file == "Shop/Tests.cs"
    assert first.test_id == "Shop.Tests.pass(1)" and first.suite == "Shop.Tests"
    assert first.duration_s == 0.25 and failed.message == "expected true"
    override = datetime(2026, 11, 21, tzinfo=UTC)
    assert parse_junit_xml(fixtures / "nunit/nunit3.xml", started_at=override).started_at == override


def test_nunit2_is_rejected(tmp_path):
    path = tmp_path / "TestResult.xml"
    path.write_text("<test-results />", encoding="utf-8")
    with pytest.raises(ValueError, match="NUnit 2 XML is unsupported"):
        parse_junit_xml(path)


@pytest.mark.parametrize("timestamp", ["", "not-a-date"])
def test_nunit_timestamp_falls_back_to_mtime(tmp_path, timestamp):
    path = tmp_path / "TestResult.xml"
    path.write_text(f'<test-run start-time="{timestamp}" />', encoding="utf-8")
    run = parse_junit_xml(path)
    assert run.started_at == datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)


def test_default_glob_finds_nunit_results(tmp_path, fixtures):
    from testledger.cli import _load_local_runs

    shutil.copy(fixtures / "nunit/nunit3.xml", tmp_path / "TestResult.xml")
    [run] = _load_local_runs(Config(), tmp_path)
    assert len(run.results) == 10


def test_file_matched_by_two_globs_is_ingested_once(tmp_path: Path, fixtures: Path):
    from testledger.cli import _load_local_runs

    reports = tmp_path / "20260915-abc1234-attempt1" / "surefire-reports"
    reports.mkdir(parents=True)
    # Matches both **/surefire-reports/*.xml and **/TEST-*.xml from the defaults.
    shutil.copy(fixtures / "junit/surefire.xml", reports / "TEST-Foo.xml")
    cfg = Config()
    assert {"**/surefire-reports/*.xml", "**/TEST-*.xml"} <= set(cfg.sources.junit_globs)
    runs = _load_local_runs(cfg, tmp_path)
    assert len(runs) == 1


def test_overlapping_cucumber_globs_are_deduplicated(tmp_path: Path, fixtures: Path):
    from testledger.cli import _load_local_runs

    shutil.copy(fixtures / "cucumber/cucumber.json", tmp_path / "cucumber.json")
    cfg = Config.model_validate(
        {
            "sources": {
                "junit_globs": [],
                "allure_globs": [],
                "cucumber_globs": ["**/cucumber*.json", "*.json"],
            }
        }
    )
    assert len(_load_local_runs(cfg, tmp_path)) == 1


def test_xml_files_of_one_run_folder_are_one_run(tmp_path: Path, fixtures: Path):
    from testledger.cli import _load_local_runs

    reports = tmp_path / "20260915-abc1234-attempt1" / "surefire-reports"
    reports.mkdir(parents=True)
    shutil.copy(fixtures / "junit/surefire.xml", reports / "TEST-Price.xml")
    shutil.copy(fixtures / "junit/pytest_xunit2.xml", reports / "TEST-Sample.xml")
    [run] = _load_local_runs(Config(), tmp_path)
    assert run.commit_sha == "abc1234" and run.attempt == 1 and run.job == "surefire-reports"
    assert len(run.results) == 14  # 12 Surefire cases + 2 pytest cases, one CI execution


def test_junit_and_cucumber_reports_in_one_run_folder_are_one_run(tmp_path: Path, fixtures: Path):
    from testledger.cli import _load_local_runs

    run_folder = tmp_path / "20260915-abc1234-attempt1"
    run_folder.mkdir()
    shutil.copy(fixtures / "junit/surefire.xml", run_folder / "TEST-results.xml")
    shutil.copy(fixtures / "cucumber/cucumber.json", run_folder / "cucumber.json")
    [run] = _load_local_runs(Config(), tmp_path)
    assert run.job is None and len(run.results) == 15
