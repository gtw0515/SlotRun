import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _exec(argv, *, cwd, env=None):
    result = subprocess.run(argv, cwd=cwd, env=env, text=True, errors="replace",
                            capture_output=True, timeout=60)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


def test_installed_cli_and_examples(tmp_path):
    source = tmp_path / "package"
    source.mkdir()
    shutil.copy(ROOT / "pyproject.toml", source)
    shutil.copy(ROOT / "README.md", source)
    shutil.copytree(ROOT / "src" / "slotrun", source / "src" / "slotrun",
                    ignore=shutil.ignore_patterns("__pycache__"))
    dist = tmp_path / "dist"
    _exec([sys.executable, "-m", "build", "--no-isolation", "--wheel", "--outdir", str(dist)], cwd=source)
    venv = tmp_path / "isolated"
    _exec([sys.executable, "-m", "venv", str(venv)], cwd=tmp_path)
    py = venv / "bin" / "python"
    wheel, = dist.glob("*.whl")
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["PATH"] = str(py.parent) + os.pathsep + env["PATH"]
    _exec([str(py), "-m", "pip", "install", str(wheel)], cwd=tmp_path, env=env)
    _exec([str(py), "-c",
           "import importlib.util, slotrun; assert slotrun.__all__ == ['use_slot', 'slot_params']; "
           "assert importlib.util.find_spec('torch') is None"], cwd=tmp_path, env=env)
    for path in (source / "src" / "slotrun").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                assert all(item.name.split(".")[0] != "torch" for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert not node.module or node.module.split(".")[0] != "torch"
    _exec(["slotrun", "--help"], cwd=tmp_path, env=env)
    project = tmp_path / "demo"
    _exec(["slotrun", "init", str(project)], cwd=tmp_path, env=env)
    _exec(["slotrun", "run", "experiments/main.yaml", "--dry-run"], cwd=project, env=env)
    assert list((project / "runs").iterdir()) == []
    _exec(["slotrun", "run", "experiments/main.yaml"], cwd=project, env=env)
    _exec(["slotrun", "run", "experiments/ablation/variant.yaml"], cwd=project, env=env)
    runs = sorted(path for path in (project / "runs").iterdir() if path.is_dir())
    assert len(runs) == 2
    assert any(path.name.startswith("main__") for path in runs)
    assert any(path.name.startswith("ablation_variant__") for path in runs)
    assert "completed" in _exec(["slotrun", "inspect", str(runs[0])], cwd=project, env=env)
    assert "completed" in _exec(["slotrun", "status", "--runs-dir", "runs"], cwd=project, env=env)

    mnist = tmp_path / "mnist"
    shutil.copytree(ROOT / "examples" / "mnist", mnist,
                    ignore=shutil.ignore_patterns("data", "runs", "resource"))
    _exec(["slotrun", "run", "experiments/main.yaml", "--dry-run"], cwd=mnist, env=env)
    _exec(["slotrun", "run", "experiments/ablation/linear_adam.yaml", "--dry-run"], cwd=mnist, env=env)

