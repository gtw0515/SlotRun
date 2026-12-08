import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import git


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
    for name in ("plain", "slots"):
        project = tmp_path / name
        shutil.copytree(ROOT / "examples" / name, project)
        git(project, "init", "-q")
        git(project, "add", ".")
        git(project, "commit", "-qm", "Example")
        _exec(["slotrun", "run", "experiment.yaml", "--dry-run"], cwd=project, env=env)
        assert not (project / "runs").exists()
        _exec(["slotrun", "run", "experiment.yaml"], cwd=project, env=env)
        run, = (path for path in (project / "runs").iterdir() if path.is_dir())
        assert (run / "metrics.json").exists()
        assert "completed" in _exec(["slotrun", "inspect", str(run)], cwd=project, env=env)
        assert "completed" in _exec(["slotrun", "status", "--runs-dir", "runs"], cwd=project, env=env)
        assert "metrics" in _exec(["slotrun", "compare", str(run), "--format", "csv"], cwd=project, env=env)
        if name == "slots":
            _exec(["slotrun", "run", "variant.yaml", "--force"], cwd=project, env=env)

