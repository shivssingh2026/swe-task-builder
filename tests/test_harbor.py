"""Run the exported Harbor task end to end without Docker by rewriting its absolute paths."""
import subprocess
import tarfile
from pathlib import Path

from swebuild import build_instance
from swebuild.harbor import export_harbor


def localize(task: Path, root: Path):
    """Copy solve.sh / test.sh with /app, /solution, /tests, /logs pointed into `root`."""
    for name in ("app", "solution", "tests", "logs"):
        (root / name).mkdir(parents=True, exist_ok=True)
    with tarfile.open(task / "environment" / "data" / "repo.tar.gz") as tf:
        tf.extractall(root / "app", filter="data")
    subprocess.run(["git", "init", "-q"], cwd=root / "app", check=True)  # git apply needs a work tree or plain dir
    scripts = {}
    for rel in ("solution/solve.sh", "tests/test.sh"):
        text = (task / rel).read_text()
        for name in ("app", "solution", "tests", "logs"):
            text = text.replace(f"/{name}", str(root / name))
        dest = root / rel.replace("/", "_")
        dest.write_text(text)
        scripts[rel] = dest
    for f in ("fix.patch",):
        (root / "solution" / f).write_text((task / "solution" / f).read_text())
    (root / "tests" / "test.patch").write_text((task / "tests" / "test.patch").read_text())
    return scripts


def reward(root: Path) -> str:
    return (root / "logs" / "verifier" / "reward.txt").read_text().strip()


def export(demo_repo, tmp_path):
    inst = build_instance(demo_repo, "bug", "fix", repo_name="demo/tinydur", problem_statement="Minutes are wrong.")
    return export_harbor(inst.instance, demo_repo, tmp_path / "harbor")


def test_layout(demo_repo, tmp_path):
    task = export(demo_repo, tmp_path)
    for rel in ("instruction.md", "task.toml", "environment/Dockerfile", "environment/data/repo.tar.gz",
                "solution/solve.sh", "solution/fix.patch", "tests/test.sh", "tests/test.patch", "instance.json"):
        assert (task / rel).exists(), rel
    instr = (task / "instruction.md").read_text()
    assert "Minutes are wrong." in instr and instr.endswith("hints specific to this task.\n")
    assert "-e ." not in (task / "environment" / "Dockerfile").read_text()  # demo repo has no packaging


def test_oracle_passes_and_nop_fails(demo_repo, tmp_path):
    task = export(demo_repo, tmp_path)
    oracle, nop = tmp_path / "oracle", tmp_path / "nop"
    s = localize(task, oracle)
    subprocess.run(["bash", s["solution/solve.sh"]], check=True)
    subprocess.run(["bash", s["tests/test.sh"]], check=True, capture_output=True)
    assert reward(oracle) == "1"
    s = localize(task, nop)
    subprocess.run(["bash", s["tests/test.sh"]], check=True, capture_output=True)
    assert reward(nop) == "0"
