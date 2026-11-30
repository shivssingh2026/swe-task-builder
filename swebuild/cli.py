"""swebuild: turn a bug-fix commit into a SWE-bench-style instance (+ optional Harbor task)."""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from .core import BuildError, build_instance
from .harbor import export_harbor


def main(argv=None):
    ap = argparse.ArgumentParser(prog="swebuild", description=__doc__)
    ap.add_argument("repo", help="path to a local git repository")
    ap.add_argument("--base", required=True, help="commit with the bug")
    ap.add_argument("--fix", required=True, help="commit with the fix and its tests")
    ap.add_argument("--repo-name", help="owner/name for instance_id (default: folder name)")
    ap.add_argument("--problem", help="file with the issue text (problem_statement)")
    ap.add_argument("--test-cmd", default=f"{sys.executable} -m pytest", help="command that runs the test suite")
    ap.add_argument("-o", "--out", default="instances", help="output folder")
    ap.add_argument("--harbor", action="store_true", help="also export a Harbor task folder")
    a = ap.parse_args(argv)
    problem = Path(a.problem).read_text() if a.problem else ""
    try:
        res = build_instance(a.repo, a.base, a.fix, repo_name=a.repo_name, problem_statement=problem,
                             test_cmd=shlex.split(a.test_cmd))
    except BuildError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    inst = res.instance
    f2p, p2p = json.loads(inst["FAIL_TO_PASS"]), json.loads(inst["PASS_TO_PASS"])
    print(f"instance      {inst['instance_id']}")
    print(f"patch         {inst['patch'].count('diff --git')} file(s)   test_patch {inst['test_patch'].count('diff --git')} file(s)")
    print(f"FAIL_TO_PASS  {len(f2p)}")
    for t in f2p:
        print(f"    {t}")
    print(f"PASS_TO_PASS  {len(p2p)}")
    if not res.valid:
        print("INVALID:")
        for p in res.problems:
            print(f"    - {p}")
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{inst['instance_id']}.json").write_text(json.dumps(inst, indent=2) + "\n")
    print(f"wrote {out / (inst['instance_id'] + '.json')}")
    if a.harbor:
        print(f"wrote {export_harbor(inst, a.repo, out / 'harbor')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
