"""Initialize a recommended SlotRun project skeleton and write default templates."""
from pathlib import Path

from .disk import write_bytes_atomic


ALLOWED_EXISTING = frozenset({
    ".DS_Store",
    ".env",
    ".git",
    ".gitattributes",
    ".gitignore",
    ".python-version",
    ".venv",
    "README.md",
    "README.zh-CN.md",
    "pyproject.toml",
    "uv.lock",
    "venv",
})

_MAIN_PY = """import json
import os
from pathlib import Path

from slotrun import slot_params, use_slot

fn = use_slot("example")
result = fn(**slot_params("example"))
run_dir = Path(os.environ["SLOTRUN_RUN_DIR"])
(run_dir / "output.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
"""

_SLOT_PY = """def entry(message="hello"):
    return {"message": message}
"""

DEFAULT_CONFIG_YAML = """command: [python, main.py]
env: {}

slots:
  example:
    variant: hello
    params:
      message: baseline

params:
  seed: 0

slotrun:
  project_root: .
  runs_dir: runs
  slots_dir: src/slots
  checkpoints_dir: resource/checkpoints
  inputs:
    configs: []
  process:
    grace_seconds: 10
"""

_ABLATION_YAML = """default: ../main.yaml
params:
  seed: 1
"""

_GITIGNORE = """runs/
resource/
__pycache__/
.venv/
"""


def write_default_yaml(cwd: Path, *, filename: str = "default.yaml") -> Path:
    target = cwd.resolve() / filename
    if target.exists() or target.is_symlink():
        raise ValueError(f"Refusing to overwrite existing file: {target}")
    write_bytes_atomic(target, DEFAULT_CONFIG_YAML.encode("utf-8"))
    return target


def init_project(target: Path) -> Path:
    root = target.resolve() if target.exists() else Path(target.absolute())
    if root.exists():
        if not root.is_dir():
            raise ValueError(f"Target is not a directory: {root}")
        unexpected = sorted(item.name for item in root.iterdir() if item.name not in ALLOWED_EXISTING)
        if unexpected:
            raise ValueError(
                f"Refusing to initialize non-empty directory ({', '.join(unexpected)})"
            )
    else:
        root.mkdir(parents=True)

    for rel in (
        "experiments/ablation",
        "src/slots/example",
        "resource/data",
        "resource/pretrained",
        "resource/checkpoints",
        "runs",
    ):
        (root / rel).mkdir(parents=True, exist_ok=True)

    files = {
        "main.py": _MAIN_PY,
        "src/slots/example/hello.py": _SLOT_PY,
        "experiments/main.yaml": DEFAULT_CONFIG_YAML,
        "experiments/ablation/variant.yaml": _ABLATION_YAML,
    }
    for rel, content in files.items():
        write_bytes_atomic(root / rel, content.encode("utf-8"))
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        write_bytes_atomic(gitignore, _GITIGNORE.encode("utf-8"))
    return root
