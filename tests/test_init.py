import json
import subprocess
import sys

import pytest

from slotrun.cli import main
from slotrun.init import init_project


def test_init_creates_recommended_skeleton_and_runs(tmp_path):
    target = tmp_path / "demo"
    target.mkdir()
    (target / ".venv").mkdir()
    (target / ".gitignore").write_text("custom\n")
    root = init_project(target)
    assert root == target.resolve()
    assert (root / "main.py").is_file()
    assert (root / "experiments" / "main.yaml").is_file()
    assert (root / "experiments" / "ablation" / "variant.yaml").is_file()
    assert (root / "src" / "slots" / "example" / "hello.py").is_file()
    assert (root / "resource" / "data").is_dir()
    assert (root / "resource" / "pretrained").is_dir()
    assert (root / "resource" / "model" / "runs" / "checkpoints").is_dir()
    assert (root / "runs").is_dir()
    assert (root / ".gitignore").read_text() == "custom\n"

    assert main(["init", str(tmp_path / "fresh")]) == 0
    assert (tmp_path / "fresh" / "experiments" / "main.yaml").is_file()


def test_init_refuses_non_empty_project_dir(tmp_path):
    (tmp_path / "existing.py").write_text("print(1)\n")
    with pytest.raises(ValueError, match="non-empty"):
        init_project(tmp_path)
    assert main(["init", str(tmp_path)]) == 2
