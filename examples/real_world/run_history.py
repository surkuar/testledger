"""Replay a project's recent commits as CI runs, so TestLedger can be tried on real history.

For each of the last N first-parent commits (oldest first) this checks the commit out,
runs pytest with JUnit XML output into TestLedger's local folder convention

    <out>/<YYYYMMDD>T<HHMM>-<sha>-attempt<N>/<job>/TEST-results.xml

and, when a run has failures, reruns the same commit (attempt 2, 3 ...) the way a
"re-run failed jobs" button would. The commit's committer date is the run date.
A CSV of every run is written to <out>/runs.csv. The original HEAD is restored at the end.

Usage:
    python examples/real_world/run_history.py --repo ../click --python ../venv-click/bin/python \
        --commits 12 --job linux-py313 --out ../click-ci-reports

The project must already be installed (editable) in the given Python, so each checkout is
what gets tested. Nothing is pushed or changed in the project beyond the temporary checkout.
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return out.stdout.strip()


def counts(xml_path: Path) -> dict[str, int]:
    root = ET.parse(xml_path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for s in suites:
        for k in total:
            total[k] += int(s.get(k, 0) or 0)
    return total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", type=Path, required=True, help="Clone of the project to replay")
    ap.add_argument("--python", required=True, help="Python with the project installed in editable mode")
    ap.add_argument("--commits", type=int, default=10, help="How many recent first-parent commits")
    ap.add_argument("--job", default="local", help="Job name (subfolder), e.g. linux-py313")
    ap.add_argument("--out", type=Path, required=True, help="Folder for the run folders and runs.csv")
    ap.add_argument("--max-attempts", type=int, default=2, help="Attempts per commit when a run fails")
    ap.add_argument("--timeout", type=int, default=1800, help="Seconds per pytest run")
    ap.add_argument("pytest_args", nargs="*", help="Extra pytest arguments (after --)")
    args = ap.parse_args()

    repo = args.repo.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    original = git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if original == "HEAD":
        original = git(repo, "rev-parse", "HEAD")
    if git(repo, "status", "--porcelain", "--untracked-files=no"):
        print(f"{repo} has uncommitted changes; stash them first", file=sys.stderr)
        return 1

    shas = git(repo, "log", "--first-parent", f"-{args.commits}", "--format=%H %cI").splitlines()
    rows: list[dict[str, object]] = []
    try:
        for line in reversed(shas):
            sha, when = line.split()
            ts = datetime.fromisoformat(when).astimezone(UTC)
            git(repo, "checkout", "--quiet", "--detach", sha)
            for attempt in range(1, args.max_attempts + 1):
                run_dir = out / f"{ts:%Y%m%dT%H%M}-{sha[:10]}-attempt{attempt}" / args.job
                run_dir.mkdir(parents=True, exist_ok=True)
                xml = run_dir / "TEST-results.xml"
                started = time.monotonic()
                try:
                    proc = subprocess.run(
                        [
                            args.python,
                            "-m",
                            "pytest",
                            "-q",
                            "-p",
                            "no:cacheprovider",
                            f"--junitxml={xml}",
                            *args.pytest_args,
                        ],
                        cwd=repo,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=args.timeout,
                        check=False,
                    )
                except subprocess.TimeoutExpired:
                    print(f"{sha[:10]} attempt{attempt}: pytest timed out after {args.timeout}s; skipping")
                    xml.unlink(missing_ok=True)
                    break
                wall = round(time.monotonic() - started, 1)
                if not xml.exists():
                    print(f"{sha[:10]} attempt{attempt}: pytest wrote no report (exit {proc.returncode})")
                    print(proc.stdout[-2000:], proc.stderr[-2000:], sep="\n")
                    break
                c = counts(xml)
                failed = c["failures"] + c["errors"]
                rows.append(
                    {
                        "commit": sha[:10],
                        "date": ts.isoformat(timespec="minutes"),
                        "attempt": attempt,
                        "job": args.job,
                        "tests": c["tests"],
                        "failed": failed,
                        "skipped": c["skipped"],
                        "passed": c["tests"] - failed - c["skipped"],
                        "wall_s": wall,
                        "pytest_exit": proc.returncode,
                    }
                )
                print(
                    f"{sha[:10]} {ts:%Y-%m-%d} attempt{attempt}: {c['tests']} tests, {failed} failed, {c['skipped']} skipped, {wall}s"
                )
                if failed == 0:
                    break
    finally:
        git(repo, "checkout", "--quiet", original)
        # Written even if the loop stopped early, so finished runs are not lost.
        with (out / "runs.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["commit"])
            w.writeheader()
            w.writerows(rows)
    print(f"{len(rows)} runs written under {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
