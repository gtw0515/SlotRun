"""Static experiment configuration and common JSON validation."""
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


def relative_path(value, label):
    path = Path(string(value, label))
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"{label} must stay within its base directory")
    return path.as_posix()


def fingerprint_mode(value):
    if value not in ("none", "metadata", "sha256"):
        raise ValueError(f"Invalid fingerprint mode: {value!r}")
    return value


RUNTIME_ENV = ("SLOTRUN_CONFIG", "SLOTRUN_RUN_DIR", "SLOTRUN_CKPT_DIR")
TOP_FIELDS = ("version", "project_root", "runs_dir", "slots_dir", "command", "slots",
              "params", "inputs", "metrics", "capture_env", "process", "source")


def _inputs(value, root):
    value = mapping(value, "inputs", ("configs", "assets"))
    configs = [path_from(root, item, "inputs.configs")
               for item in strings(value.get("configs", []), "inputs.configs")]
    assets = value.get("assets", [])
    if not isinstance(assets, list):
        raise ValueError("inputs.assets must be a list")
    parsed_assets = []
    for asset in assets:
        mapping(asset, "asset", ("path", "fingerprint"))
        parsed_assets.append({
            "path": path_from(root, asset.get("path"), "asset.path", resolve=False),
            "fingerprint": fingerprint_mode(asset.get("fingerprint", "none")),
        })
    return {"configs": configs, "assets": parsed_assets}


def _source(value, root):
    if value is None:
        return None
    mapping(value, "source", ("run", "artifact", "path", "fingerprint"))
    mode = fingerprint_mode(value.get("fingerprint", "sha256"))
    if "path" in value and not {"run", "artifact"} & value.keys():
        return {"path": path_from(root, value["path"], "source.path", resolve=False),
                "fingerprint": mode}
    if "path" not in value and {"run", "artifact"} <= value.keys():
        return {"run": path_from(root, value["run"], "source.run", resolve=False),
                "artifact": relative_path(value["artifact"], "source.artifact"),
                "fingerprint": mode}
    raise ValueError("source requires either path or both run and artifact")


def load_config(path: Path, *, cwd: Path):
    cwd = cwd.resolve(strict=True)
    path = (cwd / path).resolve(strict=True)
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
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Configuration requires version: 1")
    root = path_from(cwd, data.get("project_root", "."), "project_root")
    if not root.is_dir():
        raise ValueError(f"Project root is not a directory: {root}")
    runs = path_from(root, data.get("runs_dir", "runs"), "runs_dir", resolve=False)
    if root.is_relative_to(runs.resolve()):
        raise ValueError("runs_dir may not contain the project root")
    slots_dir = path_from(root, data.get("slots_dir", "slots"), "slots_dir")
    if not slots_dir.is_relative_to(root):
        raise ValueError("slots_dir must stay within project_root")
    slots = {}
    for category, selection in mapping(data.get("slots", {}), "slots").items():
        identifier(category, "slot category")
        mapping(selection, "slot selection", ("variant", "params"))
        slots[category] = {"variant": identifier(selection.get("variant"), "slot variant"),
                           "params": mapping(selection.get("params", {}), "slot params")}
    if ("command" in data) == ("launcher" in slots):
        raise ValueError("Choose exactly one of command and slots.launcher")
    capture = sorted({env_name(name) for name in strings(data.get("capture_env", []), "capture_env")})
    if set(capture).intersection(RUNTIME_ENV):
        raise ValueError("capture_env cannot capture a reserved SlotRun variable")
    process = mapping(data.get("process", {}), "process", ("grace_seconds",))
    grace = process.get("grace_seconds", 10)
    if type(grace) not in (int, float) or grace < 0:
        raise ValueError("process.grace_seconds must be a nonnegative finite number")
    metrics = relative_path(data.get("metrics", "metrics.json"), "metrics")
    metrics_root = Path(metrics).parts[0]
    if metrics_root in {"inputs", "record.json", "config.json", "config_frozen.json",
                        "command.json", "replay.sh", "source.tar.gz", "source_manifest.json",
                        "git.json", "git.patch"} or metrics_root.startswith("config_original."):
        raise ValueError("metrics conflicts with a SlotRun record path")
    if metrics == "logs/console.log" or metrics.startswith("logs/console.log/"):
        raise ValueError("metrics conflicts with the console log")
    return {
        "schema_version": 1, "project_root": root, "invocation_cwd": cwd,
        "runs_dir": runs, "slots_dir": slots_dir, "slots": slots,
        "command": argv(data["command"]) if "command" in data else None,
        "params": mapping(data.get("params", {}), "params"),
        "inputs": _inputs(data.get("inputs", {}), root),
        "metrics": metrics,
        "capture_env": capture, "process": {"grace_seconds": grace},
        "source": _source(data.get("source"), root),
        "source_path": path, "original_bytes": raw,
    }


def frozen_config(config):
    def serialize(value):
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {key: serialize(item) for key, item in value.items()}
        if isinstance(value, list):
            return [serialize(item) for item in value]
        return copy.deepcopy(value)

    return serialize({key: value for key, value in config.items() if key != "original_bytes"})

