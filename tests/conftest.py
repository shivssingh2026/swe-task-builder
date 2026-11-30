import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def demo_repo(tmp_path_factory):
    repo = tmp_path_factory.mktemp("demo") / "tinydur"
    subprocess.run(["bash", str(ROOT / "examples" / "make_demo_repo.sh"), str(repo)], check=True,
                   capture_output=True)
    return repo
