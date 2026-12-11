"""Static experiment configuration, default inheritance, and JSON validation."""
import copy
import json
import keyword
import math
import re
from pathlib import Path

import yaml


class StrictLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        pairs = [(self.construct_object(key, deep=True), value)
                 for key, value in node.value]
        result = {}
        for key, value in pairs:
            if not isinstance(key, str):
                raise ValueError("YAML mapping keys must be strings")
            if key in result:
                raise ValueError(f"Duplicate key: {key!r}")
            result[key] = self.construct_object(value, deep=deep)
        return result


def object_from_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate key: {key!r}")
        result[key] = value
    return result


def validate_json(value, active=None, *, filesystem_strings=False):
    if active is None:
        active = set()
    if type(value) in (dict, list):
        if id(value) in active:
            raise ValueError("Cyclic configuration")
        active.add(id(value))
        if isinstance(value, dict):
            for key in value:
                if not isinstance(key, str):
                    raise ValueError("Mapping keys must be strings")
                validate_json(key, filesystem_strings=filesystem_strings)
            children = value.values()
        else:
            children = value
        for item in children:
            validate_json(item, active, filesystem_strings=filesystem_strings)
        active.remove(id(value))
    elif type(value) is float:
        if not math.isfinite(value):
            raise ValueError("Non-finite JSON number")
    elif type(value) is str:
        value.encode("utf-8", "surrogateescape" if filesystem_strings else "strict")
    elif type(value) not in (type(None), bool, int):
        raise ValueError(f"Unsupported JSON value: {type(value).__name__}")
    return value


def read_json(path, *, filesystem_strings=False):
    value = json.loads(path.read_bytes(), object_pairs_hook=object_from_pairs)
    return validate_json(value, filesystem_strings=filesystem_strings)


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"),
                      ensure_ascii=True).encode("ascii")


def mapping(value, label, allowed=None):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    if allowed is not None and (unknown := value.keys() - set(allowed)):
        raise ValueError(f"Unknown {label} field(s): {', '.join(sorted(unknown))}")
    return value


def string(value, label, *, empty=False):
    if not isinstance(value, str) or (not empty and not value) or "\0" in value:
        raise ValueError(f"{label} must be a {'valid' if empty else 'nonempty'} string")
    return value


def strings(value, label, *, empty_items=False):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    return [string(item, label, empty=empty_items) for item in value]


def argv(value):
    args = strings(value, "argv", empty_items=True)
    if not args or not args[0]:
        raise ValueError("argv requires a nonempty executable")
    return args


def identifier(value, label):
    name = string(value, label)
    if not name.isidentifier() or keyword.iskeyword(name) or name.startswith("__"):
        raise ValueError(f"Invalid {label}: {name!r}")
    return name


def env_name(value):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", string(value, "Environment name")):
        raise ValueError(f"Invalid environment name: {value!r}")
    return value


def path_from(base, value, label, *, resolve=True):
    path = base / string(value, label)
    return path.resolve() if resolve else Path(str(path.absolute()))


RUNTIME_ENV = ("SLOTRUN_CONFIG", "SLOTRUN_RUN_DIR", "SLOTRUN_CKPT_DIR")
TOP_FIELDS = ("default", "command", "env", "slots", "params", "slotrun")
SLOTRUN_FIELDS = ("project_root", "runs_dir", "slots_dir", "checkpoints_dir",
                  "inputs", "process")


def _inputs(value, root):
    value = mapping(value, "inputs", ("configs",))
    configs = [path_from(root, item, "inputs.configs")
               for item in strings(value.get("configs", []), "inputs.configs")]
    return {"configs": configs}


def _env(value):
    env = mapping(value, "env")
    if set(env).intersection(RUNTIME_ENV):
        raise ValueError("env cannot override a reserved SlotRun variable")
    for key, item in env.items():
        env_name(key)
        string(item, f"env.{key}", empty=True)
    return dict(env)


def _read_raw_config(path: Path):
    raw = path.read_bytes()
    if path.suffix.lower() == ".json":
        data = json.loads(raw, object_pairs_hook=object_from_pairs)
    elif path.suffix.lower() in (".yaml", ".yml"):
        try:
            data = yaml.load(raw, Loader=StrictLoader)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in {path}: {exc}") from exc
    else:
        raise ValueError("Experiment must use .yaml, .yml or .json")
    mapping(validate_json(data), "configuration", TOP_FIELDS)
    return data, raw


def _deep_merge(base, override):
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _merge_slots(base_slots, override_slots):
    result = copy.deepcopy(base_slots)
    for category, override_selection in override_slots.items():
        base_selection = result.get(category)
        if isinstance(override_selection, dict) and isinstance(base_selection, dict):
            if "variant" in override_selection and override_selection["variant"] != base_selection.get("variant"):
                result[category] = copy.deepcopy(override_selection)
            else:
                result[category] = _deep_merge(base_selection, override_selection)
        else:
            result[category] = copy.deepcopy(override_selection)
    return result


def _merge_config(base, override):
    result = copy.deepcopy(base)
    for key, value in override.items():
        if key == "default":
            continue
        if key == "slots" and isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge_slots(result[key], value)
        elif isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _validate_experiment(data, *, cwd: Path, path: Path, raw: bytes, chain: list):
    sys_cfg = mapping(data.get("slotrun", {}), "slotrun", SLOTRUN_FIELDS)
    root = path_from(cwd, sys_cfg.get("project_root", "."), "slotrun.project_root")
    if not root.is_dir():
        raise ValueError(f"Project root is not a directory: {root}")
    runs = path_from(root, sys_cfg.get("runs_dir", "runs"), "slotrun.runs_dir", resolve=False)
    if root.is_relative_to(runs.resolve()):
        raise ValueError("runs_dir may not contain the project root")
    slots_dir = path_from(root, sys_cfg.get("slots_dir", "src/slots"), "slotrun.slots_dir")
    if not slots_dir.is_relative_to(root):
        raise ValueError("slots_dir must stay within project_root")
    checkpoints_dir = path_from(root, sys_cfg.get("checkpoints_dir", "resource/checkpoints"),
                                "slotrun.checkpoints_dir", resolve=False)
    if root.is_relative_to(checkpoints_dir.resolve()):
        raise ValueError("checkpoints_dir may not contain the project root")
    slots = {}
    for category, selection in mapping(data.get("slots", {}), "slots").items():
        identifier(category, "slot category")
        mapping(selection, "slot selection", ("variant", "params"))
        slots[category] = {"variant": identifier(selection.get("variant"), "slot variant"),
                           "params": mapping(selection.get("params", {}), "slot params")}
    if "command" not in data:
        raise ValueError("Configuration requires command")
    process = mapping(sys_cfg.get("process", {}), "slotrun.process", ("grace_seconds",))
    grace = process.get("grace_seconds", 10)
    if type(grace) not in (int, float) or grace < 0:
        raise ValueError("slotrun.process.grace_seconds must be a nonnegative finite number")
    resolved = {key: copy.deepcopy(value) for key, value in data.items() if key != "default"}
    return {
        "schema_version": 1, "project_root": root, "invocation_cwd": cwd,
        "runs_dir": runs, "slots_dir": slots_dir, "checkpoints_dir": checkpoints_dir, "slots": slots,
        "command": argv(data["command"]),
        "env": _env(data.get("env", {})),
        "params": mapping(data.get("params", {}), "params"),
        "inputs": _inputs(sys_cfg.get("inputs", {}), root),
        "process": {"grace_seconds": grace},
        "source_path": path, "original_bytes": raw,
        "config_chain": chain, "resolved_data": resolved,
    }


def _resolve_chain(path: Path, *, cwd: Path, seen: set):
    path = path.resolve(strict=True)
    if path in seen:
        raise ValueError(f"Cyclic default configuration: {path}")
    active = seen | {path}
    data, raw = _read_raw_config(path)
    if "default" in data:
        raw_default = data["default"]
        if isinstance(raw_default, list):
            parent_refs = strings(raw_default, "default")
            if not parent_refs:
                raise ValueError("default must not be an empty list")
        else:
            parent_refs = [string(raw_default, "default")]
        merged = {}
        chain = []
        seen_chain_paths = set()
        # Earlier entries override later entries, so merge from back to front.
        for parent_ref in reversed(parent_refs):
            parent_path = (path.parent / parent_ref).resolve(strict=True)
            parent_merged, parent_chain = _resolve_chain(parent_path, cwd=cwd, seen=active)
            merged = _merge_config(merged, parent_merged)
            for item in parent_chain:
                if item["path"] not in seen_chain_paths:
                    seen_chain_paths.add(item["path"])
                    chain.append(item)
        merged = _merge_config(merged, data)
    else:
        chain = []
        merged = {key: copy.deepcopy(value) for key, value in data.items() if key != "default"}
    chain = [*chain, {"path": path, "bytes": raw}]
    return merged, chain


def load_config(path: Path, *, cwd: Path):
    cwd = cwd.resolve(strict=True)
    entry = (cwd / path).resolve(strict=True)
    merged, chain = _resolve_chain(entry, cwd=cwd, seen=set())
    return _validate_experiment(merged, cwd=cwd, path=entry, raw=chain[-1]["bytes"], chain=chain)


def frozen_config(config):
    def serialize(value):
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {key: serialize(item) for key, item in value.items()}
        if isinstance(value, list):
            return [serialize(item) for item in value]
        return copy.deepcopy(value)

    excluded = {"original_bytes", "config_chain", "resolved_data"}
    return serialize({key: value for key, value in config.items() if key not in excluded})
