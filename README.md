# swe-task-builder

[![tests](https://github.com/shivssingh2026/swe-task-builder/actions/workflows/tests.yml/badge.svg)](https://github.com/shivssingh2026/swe-task-builder/actions/workflows/tests.yml)

`swebuild` turns a bug-fix commit in any Python repository into a **validated SWE-bench-style task
instance**, and optionally into a Harbor / Terminal-Bench task folder that an AI coding agent can
be run against.

It does the part of SWE-bench-style task authoring that is easy to get wrong by hand: splitting
the fix from its tests, proving that the new tests really fail before the fix and pass after it,
and rejecting fixes that break other tests or give different results on identical runs.

## How it works

```
base commit ──► + test_patch ──────────► run tests ─► "before"
            └─► + patch + test_patch ──► run tests ─► "after"   (run twice)

FAIL_TO_PASS = passing after  −  passing before
PASS_TO_PASS = passing after  ∩  passing before
PASS_TO_FAIL = passing before −  passing after      (must be empty)
```

1. `git diff base fix` is split into `patch` (source) and `test_patch` (anything under `tests/` or
   `testing/`, `test_*.py`, `*_test.py`, `conftest.py`).
2. Each variant is checked out from `git archive` into a fresh temp directory, so your working copy
   is never touched.
3. pytest runs with `-rA` and per-test outcomes are parsed by node id. A file that fails to import
   counts as failing for every test in it.
4. The instance is rejected if:
   - there are no FAIL_TO_PASS tests;
   - it breaks a passing test (PASS_TO_FAIL);
   - the patch or the test patch is empty;
   - the two "after" runs disagree (a flaky test).

Output follows the SWE-bench schema (`instance_id`, `repo`, `base_commit`, `patch`, `test_patch`,
`problem_statement`, `FAIL_TO_PASS`, `PASS_TO_PASS` as JSON-encoded strings, and so on).

## Quick start

```bash
pip install -e ".[dev]"
bash examples/make_demo_repo.sh /tmp/tinydur      # small repo with a real bug and three candidate fixes
swebuild /tmp/tinydur --base bug --fix fix --repo-name demo/tinydur --problem examples/issue.md --harbor
```

```
instance      demo__tinydur-be37dcda
patch         1 file(s)   test_patch 1 file(s)
FAIL_TO_PASS  2
    tests/test_duration.py::test_combined_units
    tests/test_duration.py::test_minutes
PASS_TO_PASS  3
wrote instances/demo__tinydur-be37dcda.json
wrote instances/harbor/demo__tinydur-be37dcda
```

A fix that repairs minutes but breaks seconds is refused:

```
$ swebuild /tmp/tinydur --base bug --fix bad-fix
FAIL_TO_PASS  1
    tests/test_duration.py::test_minutes
PASS_TO_PASS  2
INVALID:
    - fix breaks 1 passing test(s): tests/test_duration.py::test_seconds
```

So is a fix with no tests:

```
$ swebuild /tmp/tinydur --base bug --fix untested-fix
INVALID:
    - fix commit changes no test files
    - no FAIL_TO_PASS tests: the new tests do not fail before the fix
```

## Harbor export

`--harbor` writes a task folder:

- `environment/` holds the repository at the base commit.
- `instruction.md` holds the issue text.
- `solution/` holds the gold patch.
- `tests/test.sh` applies the hidden test patch on top of the agent's work and runs exactly the
  FAIL_TO_PASS and PASS_TO_PASS tests.

The test suite runs the exported task end to end and checks that the oracle scores 1 and doing
nothing scores 0.

## Options

| Option | Meaning |
|---|---|
| `--base`, `--fix` | the buggy commit and the fix commit (any git revision) |
| `--repo-name owner/name` | used for `repo` and `instance_id` |
| `--problem FILE` | issue text for `problem_statement` |
| `--test-cmd "..."` | test command (default `python -m pytest`); `-rA -q` is appended |
| `-o DIR` | output folder (default `instances/`) |
| `--harbor` | also export a Harbor task folder |

Exit codes: 0 valid instance, 1 invalid instance (reasons printed), 2 build error.

## License

MIT
