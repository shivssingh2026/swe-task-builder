"""Export a built instance as a Harbor / Terminal-Bench style task folder.

The verifier runs in the agent's environment (Harbor's default), because the project's
dependencies are installed there: test.sh applies the hidden test patch on top of the agent's
work and runs the FAIL_TO_PASS and PASS_TO_PASS tests.
"""
from __future__ import annotations

import io
import json
import subprocess
import tarfile
from pathlib import Path

SUFFIX = "You have {n} seconds to complete this task. Do not cheat by using online solutions or hints specific to this task.\n"


def export_harbor(instance: dict, repo: str | Path, out: str | Path, agent_timeout: int = 3600,
                  install_cmd: str | None = None) -> Path:
    repo, out = Path(repo), Path(out) / instance["instance_id"]
    for d in ("environment/data", "solution", "tests"):
        (out / d).mkdir(parents=True, exist_ok=True)
    f2p, p2p = json.loads(instance["FAIL_TO_PASS"]), json.loads(instance["PASS_TO_PASS"])

    archive = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar.gz", instance["base_commit"]],
                             capture_output=True, check=True).stdout
    (out / "environment" / "data" / "repo.tar.gz").write_bytes(archive)
    if install_cmd is None:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
            packaged = any(n in ("pyproject.toml", "setup.py", "setup.cfg") for n in tf.getnames())
        install_cmd = "pip install --no-cache-dir pytest==8.3.3" + (" -e ." if packaged else "")
    (out / "environment" / "Dockerfile").write_text(
        "FROM python:3.12-slim\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*\n"
        "WORKDIR /app\nCOPY data /root/data\n"
        "RUN tar -xzf /root/data/repo.tar.gz -C /app && rm -rf /root/data\n"
        f"RUN {install_cmd}\n")
    (out / "instruction.md").write_text(
        f"The repository in `/app` has a bug report:\n\n{instance['problem_statement']}\n\n"
        "Fix the bug in the source code. Do not modify existing tests.\n\n" + SUFFIX.format(n=agent_timeout))
    (out / "solution" / "fix.patch").write_text(instance["patch"])
    (out / "solution" / "solve.sh").write_text("#!/bin/bash\nset -euo pipefail\ncd /app\ngit apply /solution/fix.patch\n")
    (out / "tests" / "test.patch").write_text(instance["test_patch"])
    selected = " ".join(f"'{t}'" for t in f2p + p2p)
    (out / "tests" / "test.sh").write_text(
        "#!/bin/bash\n# Apply the hidden tests on top of the agent's work, then run FAIL_TO_PASS + PASS_TO_PASS.\n"
        "mkdir -p /logs/verifier\ncd /app\n"
        "git apply --whitespace=nowarn /tests/test.patch || { echo 0 > /logs/verifier/reward.txt; exit 0; }\n"
        f"if python -m pytest -p no:cacheprovider -q {selected}; then echo 1 > /logs/verifier/reward.txt; "
        "else echo 0 > /logs/verifier/reward.txt; fi\n")
    for p in (out / "solution" / "solve.sh", out / "tests" / "test.sh"):
        p.chmod(0o755)
    (out / "task.toml").write_text(
        'artifacts = ["/app"]\nversion = "1.0"\n\n[metadata]\n'
        f'source_instance = "{instance["instance_id"]}"\ncategory = "software-engineering"\n'
        'subcategory = "bug-fixing"\ntags = ["swe-bench-style", "python"]\n\n'
        '[verifier]\ntimeout_sec = 600\n\n'
        f'[agent]\ntimeout_sec = {agent_timeout}\n\n'
        '[environment]\nbuild_timeout_sec = 900\ncpus = 1\nmemory_mb = 2048\nstorage_mb = 4096\ngpus = 0\n'
        'allow_internet = false\n')
    (out / "instance.json").write_text(json.dumps(instance, indent=2) + "\n")
    return out
