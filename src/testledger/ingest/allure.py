"""Allure results parser (``allure-results/`` folders from JUnit 5, TestNG, pytest, Playwright, …).

One folder is one run. Each test execution is a ``*-result.json`` file with
``fullName``, ``status``, ``start``/``stop`` (epoch milliseconds), ``labels`` and
``statusDetails``. Container files (``*-container.json``) and attachments are ignored.

Retries share a test case and, when supplied, a ``historyId``. A pytest case
suffix takes precedence because generated values can change the history ID.
They are returned as extra ``TestRun`` objects with increasing ``attempt``, ordered
by ``start``, so the ledger engine treats a fail→pass retry like a same-SHA rerun.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from testledger.ingest.source import java_files, pytest_file
from testledger.models import Outcome, TestResult, TestRun

_STATUS = {
    "passed": Outcome.PASSED,
    "failed": Outcome.FAILED,
    "broken": Outcome.ERROR,
    "skipped": Outcome.SKIPPED,
    # "unknown" (no status recorded) is not evidence either way: never a flake or a catch.
    "unknown": Outcome.SKIPPED,
}


def _label(labels: list[dict[str, Any]], name: str) -> str | None:
    for lab in labels:
        if lab.get("name") == name and lab.get("value"):
            return str(lab["value"])
    return None


def _ms_to_dt(ms: Any) -> datetime | None:
    if not isinstance(ms, int | float):
        return None
    try:
        return datetime.fromtimestamp(ms / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):  # out-of-range timestamps
        return None


def _case_key(data: dict[str, Any], name: str) -> tuple[str, str | None]:
    """Return the ledger ID and any extra history constraint for grouping retries."""
    base = data.get("fullName") or name
    history = data.get("historyId") or None
    parameters = data.get("parameters")
    if not isinstance(parameters, list):
        return base, history
    params = [
        (str(p["name"]), str(p["value"]))
        for p in parameters
        if isinstance(p, dict) and "name" in p and "value" in p and not p.get("excluded")
    ]
    if not params:
        return base, history
    # allure-pytest writes module#function and function[case]. A generated
    # value (e.g. a UUID) can change on every run of the same case.
    function, bracket, case = name.partition("[")
    framework = _label(data.get("labels") or [], "framework")
    if framework in (None, "pytest") and bracket and case.endswith("]") and base.endswith(f"#{function}"):
        suffix = bracket + case
        if any(isinstance(p, dict) and p.get("mode") in ("masked", "hidden") for p in parameters):
            suffix = f"[{hashlib.sha256(suffix.encode()).hexdigest()[:16]}]"
        return base + suffix, None
    # Without a pytest case ID, distinguish equal names without exposing raw values.
    identity = json.dumps([name, sorted(params)], separators=(",", ":"))
    suffix = hashlib.sha256(identity.encode()).hexdigest()[:16]
    return f"{base}[{suffix}]", history


def _file_hints(full_name: str, labels: list[dict[str, Any]]) -> tuple[str, ...]:
    """Use the report's original name before the retry and parameter suffixes are added."""
    container, sep, _ = full_name.partition("#")
    if not sep:
        container = full_name.rpartition(".")[0]
    framework = _label(labels, "framework")
    hints = (
        () if framework == "pytest" else java_files(container) + java_files(_label(labels, "testClass") or "")
    )
    if sep and framework in (None, "pytest") and all(part.isidentifier() for part in container.split(".")):
        module = pytest_file(container)
        if module:
            hints += (module,)
    return hints


def _to_result(data: dict[str, Any], name: str, test_id: str) -> TestResult:
    labels = data.get("labels") or []
    start, stop = data.get("start"), data.get("stop")
    duration = (
        (stop - start) / 1000 if isinstance(start, int | float) and isinstance(stop, int | float) else 0.0
    )
    message = ((data.get("statusDetails") or {}).get("message") or "")[:300] or None
    return TestResult(
        test_id=test_id,
        name=name,
        suite=_label(labels, "testClass") or _label(labels, "suite") or _label(labels, "package") or "",
        file_hints=_file_hints(data.get("fullName") or "", labels),
        outcome=_STATUS.get(str(data.get("status", "")).lower(), Outcome.SKIPPED),
        duration_s=max(duration, 0.0),
        message=message,
        tags=[str(lab["value"]) for lab in labels if lab.get("name") == "tag" and lab.get("value")],
    )


def parse_allure_results(
    directory: str | Path,
    *,
    run_id: str | None = None,
    started_at: datetime | None = None,
    commit_sha: str | None = None,
    branch: str | None = None,
    attempt: int = 1,
) -> list[TestRun]:
    """Parse one ``allure-results`` folder into a run plus one run per retry round.

    Returns ``[]`` for a folder with no result files. Raises ``ValueError`` naming the
    file if a result file is not valid JSON.
    """
    folder = Path(directory)
    executions: dict[tuple[str, str | None], list[tuple[float, TestResult]]] = defaultdict(list)
    earliest: float | None = None
    for f in sorted(folder.glob("*-result.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError(f"{f.name} is not valid Allure result JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{f.name} is not valid Allure result JSON: expected an object")
        start = data.get("start")
        order = float(start) if isinstance(start, int | float) else float("inf")
        if isinstance(start, int | float):
            earliest = start if earliest is None else min(earliest, start)
        name = data.get("name") or "unnamed test"
        key = _case_key(data, name)
        result = _to_result(data, name, key[0])
        executions[key].append((order, result))

    if not executions:
        return []

    # Round k holds the k-th execution of every test; round 0 is the run itself.
    rounds: dict[int, list[tuple[float, TestResult]]] = defaultdict(list)
    for runs_of_test in executions.values():
        runs_of_test.sort(key=lambda item: item[0])
        for k, item in enumerate(runs_of_test):
            rounds[k].append(item)

    base_id = run_id or folder.parent.name or folder.name
    base_time = started_at or _ms_to_dt(earliest) or datetime.fromtimestamp(folder.stat().st_mtime, tz=UTC)
    out: list[TestRun] = []
    for k in sorted(rounds):
        items = rounds[k]
        if k == 0:
            when = base_time
        else:
            first = min((o for o, _ in items if o != float("inf")), default=None)
            when = max(base_time, _ms_to_dt(first) or base_time)
        out.append(
            TestRun(
                run_id=base_id if k == 0 else f"{base_id}-retry{k}",
                started_at=when,
                commit_sha=commit_sha,
                branch=branch,
                attempt=attempt + k,
                source="allure",
                results=[r for _, r in items],
            )
        )
    return out
