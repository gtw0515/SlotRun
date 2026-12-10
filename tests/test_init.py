import pytest

from slotrun.cli import main
from slotrun.config import load_config
from slotrun.init import init_project


def test_init_creates_recommended_skeleton_and_runs(tmp_path):
    target = tmp_path / "demo"
    target.mkdir()
    (target / ".venv").mkdir()
    (target / ".gitignore").write_text("custom\n")
    root = init_project(target)
    assert root == target.resolve()
    assert (root / "main.py").is_file()
    main_yaml = root / "experiments" / "main.yaml"
    assert main_yaml.is_file()
    text = main_yaml.read_text()
    assert text.index("command:") < text.index("slotrun:")
    assert "slots_dir: src/slots" in text
    assert "checkpoints_dir: resource/checkpoints" in text
    assert "process:" in text
    assert load_config(main_yaml, cwd=root)["checkpoints_dir"] == root / "resource" / "checkpoints"
    assert (root / "experiments" / "ablation" / "variant.yaml").is_file()
    assert (root / "src" / "slots" / "example" / "hello.py").is_file()
    assert (root / "resource" / "data").is_dir()
    assert (root / "resource" / "pretrained").is_dir()
    assert (root / "resource" / "checkpoints").is_dir()
    assert (root / "runs").is_dir()
    assert (root / ".gitignore").read_text() == "custom\n"

    assert main(["init", str(tmp_path / "fresh")]) == 0
    assert (tmp_path / "fresh" / "experiments" / "main.yaml").is_file()


def test_init_refuses_non_empty_project_dir(tmp_path):
    (tmp_path / "existing.py").write_text("print(1)\n")
    with pytest.raises(ValueError, match="non-empty"):
        init_project(tmp_path)
    assert main(["init", str(tmp_path)]) == 2


def test_write_default_option_generates_and_refuses_overwrite(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--write-default"]) == 0
    default_file = tmp_path / "default.yaml"
    assert default_file.is_file()
    assert "slotrun:" in default_file.read_text()
    assert "checkpoints_dir: resource/checkpoints" in default_file.read_text()
    assert main(["--write-default"]) == 2
