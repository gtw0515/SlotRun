"""Resolve one command without importing algorithm slots."""
import sys
from pathlib import Path
from types import MappingProxyType

from .config import RUNTIME_ENV, argv, env_name, mapping, string
from .slot import load_entry


def _readonly(value):
    if isinstance(value, dict):
        return MappingProxyType({key: _readonly(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(map(_readonly, value))
    return value


def resolve_launch(config, context):
    cwd = config["invocation_cwd"]
    if config["command"] is not None:
        return {"argv": config["command"].copy(), "cwd": str(cwd), "env": {}}

    launcher = config["slots"]["launcher"]
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        entry = load_entry(config["slots_dir"], "launcher", launcher["variant"])
        result = entry(_readonly(dict(context)), **launcher["params"])
    finally:
        sys.dont_write_bytecode = old

    mapping(result, "launcher result", ("argv", "env", "cwd"))
    env = mapping(result.get("env"), "launcher env")
    if set(env).intersection(RUNTIME_ENV):
        raise ValueError("Launcher cannot modify a reserved SlotRun variable")
    for key, value in env.items():
        env_name(key)
        if value is not None:
            string(value, f"env.{key}", empty=True)
    if "cwd" in result:
        cwd = (cwd / string(result["cwd"], "launcher cwd")).resolve()
        if not cwd.is_dir():
            raise ValueError(f"Launcher cwd is not a directory: {cwd}")
    return {"argv": argv(result.get("argv")), "cwd": str(Path(cwd)), "env": env.copy()}

