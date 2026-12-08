import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from slotrun.config import load_config


def config_for(root, extra=""):
    path = root / "experiment.yaml"
    path.write_text("version: 1\ncommand: [python, main.py]\n" + extra)
    return load_config(path, cwd=root)


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args],
        env={**os.environ, "GIT_AUTHOR_NAME": "SlotRun Tests",
             "GIT_AUTHOR_EMAIL": "tests@example.invalid",
             "GIT_COMMITTER_NAME": "SlotRun Tests",
             "GIT_COMMITTER_EMAIL": "tests@example.invalid"},
        stderr=subprocess.PIPE,
    )


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    (root / "main.py").write_text("print('hello')\n")
    (root / ".gitignore").write_text("runs/\nignored/\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "Fixture")
    return root
