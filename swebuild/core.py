"""Build a SWE-bench-style instance from a local git repository and two commits.

Given a base commit (the bug) and a fix commit (code change + new or changed tests):

1. Split the base..fix diff into `patch` (source changes) and `test_patch` (test changes).
2. Run the test suite on base + test_patch   -> "before" results.
3. Run the test suite on base + patch + test_patch -> "after" results (twice, to catch flakiness).
4. FAIL_TO_PASS = tests that pass after but not before; PASS_TO_PASS = tests that pass in both.
5. Reject the instance if it has no FAIL_TO_PASS tests, breaks a passing test (PASS_TO_FAIL),
   has an empty patch or test patch, or gives different results on the two "after" runs.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$")
SUMMARY = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(\S+)")


class BuildError(RuntimeError):
    pass


def git(repo: Path, *args: str, input: str | None = None) -> str:
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, input=input)
    if res.returncode != 0:
        raise BuildError(f"git {' '.join(args)} failed: {res.stderr.strip()}")
    return res.stdout


def split_patch(diff: str) -> tuple[str, str]:
    """Split a unified git diff into (source_patch, test_patch) by file path."""
    chunks = re.split(r"(?m)^(?=diff --git )", diff)
    src, tests = [], []
    for chunk in chunks:
        if not chunk.startswith("diff --git "):
            continue
        m = re.match(r"diff --git a/(\S+) b/(\S+)", chunk)
        path = m.group(2) if m else ""
        (tests if TEST_PATH.search(path) else src).append(chunk)
    return "".join(src), "".join(tests)


def _checkout(repo: Path, commit: str, dest: Path) -> None:
    archive = subprocess.run(["git", "-C", str(repo), "archive", commit], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)


def _apply(dest: Path, patch: str) -> None:
    if not patch:
        return
    res = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=dest, input=patch, text=True,
                         capture_output=True)
    if res.returncode != 0:
        raise BuildError(f"patch does not apply: {res.stderr.strip()}")


def run_tests(workdir: Path, test_cmd: list[str], timeout: int = 900) -> dict[str, str]:
    """Run pytest with -rA and return {nodeid: outcome}. Collection errors mark the whole file ERROR."""
    cmd = test_cmd + ["-rA", "-p", "no:cacheprovider", "-q"]
    res = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=timeout)
    out: dict[str, str] = {}
    for line in res.stdout.splitlines():
        m = SUMMARY.match(line)
        if m:
            out[m.group(2)] = m.group(1)
    if not out and res.returncode not in (0, 1, 5):
        raise BuildError(f"test command crashed (exit {res.returncode}):\n{res.stdout[-2000:]}{res.stderr[-2000:]}")
    return out


def _passing(results: dict[str, str]) -> set[str]:
    return {t for t, o in results.items() if o in ("PASSED", "XPASS")}


@dataclass
class BuildResult:
    instance: dict
    before: dict[str, str]
    after: dict[str, str]
    problems: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.problems


def build_instance(repo: str | Path, base: str, fix: str, *, repo_name: str | None = None,
                   problem_statement: str = "", test_cmd: list[str] | None = None,
                   version: str = "0.1") -> BuildResult:
    repo = Path(repo).resolve()
    test_cmd = test_cmd or [sys.executable, "-m", "pytest"]
    base_sha = git(repo, "rev-parse", f"{base}^{{commit}}").strip()
    fix_sha = git(repo, "rev-parse", f"{fix}^{{commit}}").strip()
    diff = git(repo, "diff", "--binary", base_sha, fix_sha)
    patch, test_patch = split_patch(diff)

    with tempfile.TemporaryDirectory(prefix="swebuild-") as tmp:
        runs = {}
        for name, patches in (("before", [test_patch]), ("after", [patch, test_patch]),
                              ("after_again", [patch, test_patch])):
            d = Path(tmp) / name
            d.mkdir()
            _checkout(repo, base_sha, d)
            for p in patches:
                _apply(d, p)
            runs[name] = run_tests(d, test_cmd)

    before, after = runs["before"], runs["after"]
    f2p = sorted(_passing(after) - _passing(before))
    p2p = sorted(_passing(after) & _passing(before))
    p2f = sorted(_passing(before) - _passing(after))
    problems = []
    if not patch:
        problems.append("fix commit changes no source files")
    if not test_patch:
        problems.append("fix commit changes no test files")
    if not f2p:
        problems.append("no FAIL_TO_PASS tests: the new tests do not fail before the fix")
    if p2f:
        problems.append(f"fix breaks {len(p2f)} passing test(s): {', '.join(p2f[:5])}")
    if runs["after"] != runs["after_again"]:
        changed = sorted(t for t in set(after) | set(runs["after_again"])
                         if after.get(t) != runs["after_again"].get(t))
        problems.append(f"flaky: results changed between identical runs for {', '.join(changed[:5])}")

    name = repo_name or repo.name
    instance = {
        "instance_id": f"{name.replace('/', '__')}-{fix_sha[:8]}",
        "repo": name,
        "base_commit": base_sha,
        "patch": patch,
        "test_patch": test_patch,
        "problem_statement": problem_statement.strip(),
        "hints_text": "",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": version,
        "environment_setup_commit": base_sha,
        # SWE-bench stores these two as JSON-encoded strings
        "FAIL_TO_PASS": json.dumps(f2p),
        "PASS_TO_PASS": json.dumps(p2p),
    }
    return BuildResult(instance, before, after, problems)
