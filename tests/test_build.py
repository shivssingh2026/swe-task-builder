import json

import pytest

from swebuild import BuildError, build_instance, split_patch
from swebuild.cli import main

DIFF = """diff --git a/pkg/core.py b/pkg/core.py
--- a/pkg/core.py
+++ b/pkg/core.py
@@ -1 +1 @@
-x = 1
+x = 2
diff --git a/tests/test_core.py b/tests/test_core.py
--- a/tests/test_core.py
+++ b/tests/test_core.py
@@ -1 +1 @@
-assert 1
+assert 2
diff --git a/pkg/conftest.py b/pkg/conftest.py
--- a/pkg/conftest.py
+++ b/pkg/conftest.py
@@ -1 +1 @@
-a
+b
diff --git a/src/widget_test.py b/src/widget_test.py
--- a/src/widget_test.py
+++ b/src/widget_test.py
@@ -1 +1 @@
-a
+b
"""


def test_split_patch_by_path():
    src, tests = split_patch(DIFF)
    assert src.count("diff --git") == 1 and "pkg/core.py" in src
    assert tests.count("diff --git") == 3
    assert "conftest.py" in tests and "widget_test.py" in tests


def test_valid_fix(demo_repo):
    res = build_instance(demo_repo, "bug", "fix", repo_name="demo/tinydur", problem_statement="minutes broken")
    assert res.valid, res.problems
    inst = res.instance
    assert json.loads(inst["FAIL_TO_PASS"]) == ["tests/test_duration.py::test_combined_units",
                                                "tests/test_duration.py::test_minutes"]
    assert json.loads(inst["PASS_TO_PASS"]) == ["tests/test_duration.py::test_hours",
                                                "tests/test_duration.py::test_rejects_garbage",
                                                "tests/test_duration.py::test_seconds"]
    assert inst["instance_id"].startswith("demo__tinydur-")
    assert "tinydur/duration.py" in inst["patch"] and "tests/" not in inst["patch"]
    assert "test_minutes" in inst["test_patch"]
    assert isinstance(inst["FAIL_TO_PASS"], str)  # SWE-bench stores JSON-encoded strings


def test_regression_is_rejected(demo_repo):
    res = build_instance(demo_repo, "bug", "bad-fix")
    assert not res.valid
    assert any("breaks 1 passing test" in p and "test_seconds" in p for p in res.problems)


def test_fix_without_tests_is_rejected(demo_repo):
    res = build_instance(demo_repo, "bug", "untested-fix")
    assert "fix commit changes no test files" in res.problems
    assert any(p.startswith("no FAIL_TO_PASS") for p in res.problems)


def test_unknown_commit(demo_repo):
    with pytest.raises(BuildError):
        build_instance(demo_repo, "bug", "does-not-exist")


def test_cli(demo_repo, tmp_path, capsys):
    assert main([str(demo_repo), "--base", "bug", "--fix", "fix", "-o", str(tmp_path)]) == 0
    assert list(tmp_path.glob("*.json"))
    assert main([str(demo_repo), "--base", "bug", "--fix", "bad-fix", "-o", str(tmp_path)]) == 1
