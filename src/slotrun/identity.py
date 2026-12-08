"""Fingerprint the explicit inputs and normalize experiment identity."""
import stat
from pathlib import Path

from .config import frozen_config
from .disk import write_bytes_atomic
from .source import digest, hash_file


def _asset_entry(path, name, mode):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"Asset contains a symbolic link: {path}")
    if mode == "none" and not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValueError(f"Unsupported asset type: {path}")
    if stat.S_ISDIR(info.st_mode):
        result = {"path": name, "kind": "directory"}
        if mode == "metadata":
            result["mtime_ns"] = info.st_mtime_ns
        return result
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Unsupported asset type: {path}")
    result = {"path": name, "kind": "file", "size": info.st_size}
    if mode == "sha256":
        result["sha256"] = hash_file(path)
    if mode == "metadata":
        result["mtime_ns"] = info.st_mtime_ns
    return result


def _asset(path, mode):
    first = _asset_entry(path, ".", mode)
    result = {"path": str(path), "mode": mode, "kind": first["kind"], "digest": None}
    if mode == "none":
        return result
    entries = [first]
    if first["kind"] == "directory":
        pending = [path]
        while pending:
            directory = pending.pop()
            for child in directory.iterdir():
                entry = _asset_entry(child, child.relative_to(path).as_posix(), mode)
                entries.append(entry)
                if entry["kind"] == "directory":
                    pending.append(child)
    result["digest"] = digest(sorted(entries, key=lambda item: item["path"]))
    return result


def inspect_inputs(config):
    return {
        "configs": [{"path": str(path), "sha256": hash_file(path)}
                    for path in config["inputs"]["configs"]],
        "assets": [_asset(item["path"], item["fingerprint"]) for item in config["inputs"]["assets"]],
    }


def frozen_input_locations(inputs):
    configs = []
    for index, item in enumerate(inputs["configs"]):
        relative = Path("inputs") / str(index) / Path(item["path"]).name
        configs.append({**item, "frozen_path": relative.as_posix()})
    return {"configs": configs, "assets": inputs["assets"]}


def freeze_inputs(inputs, dest):
    import hashlib

    frozen = frozen_input_locations(inputs)
    for item in frozen["configs"]:
        source = Path(item["path"])
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Input config changed while freezing: {source}")
        target = dest / item["frozen_path"]
        target.parent.mkdir(parents=True)
        write_bytes_atomic(target, data)
    return frozen


def resolve_source(config):
    source = config["source"]
    if source is None:
        return None
    record_path = None
    record = None
    if "path" in source:
        artifact = source["path"]
    else:
        from .store import read_record, run_path

        collection = config["runs_dir"]
        record_path = run_path(collection, source["run"].name)
        if source["run"].resolve() != record_path or source["run"].is_symlink():
            raise ValueError("source.run must be in this runs_dir collection")
        record = read_record(record_path)
        if record["status"] != "completed":
            raise ValueError(f"Source run must be completed: {record['run_id']}")
        artifact = record_path / source["artifact"]
        if not artifact.resolve().is_relative_to(record_path):
            raise ValueError(f"Source artifact escapes its run: {artifact}")
    result = _asset(artifact, source["fingerprint"])
    result.update({
        "source_run_id": record["run_id"] if record else None,
        "record_path": str(record_path) if record else None,
        "identity": record["identity"] if record else None,
    })
    return result


def experiment_location(config):
    root = config["project_root"]
    path = config["source_path"]
    if path.is_relative_to(root):
        return {"relative": path.relative_to(root).as_posix()}
    return {"absolute": str(path)}


def build_identity(config, tree, inputs, source, captured_env):
    frozen = frozen_config(config)
    root = config["project_root"]

    def location(path):
        path = Path(path)
        if path.is_relative_to(root):
            return {"relative": path.relative_to(root).as_posix()}
        return {"absolute": str(path)}

    meaningful = {key: value for key, value in frozen.items()
                  if key not in {"runs_dir", "metrics", "source_path", "inputs", "source"}}
    meaningful["experiment_file"] = experiment_location(config)
    meaningful["project_root"] = location(root)
    meaningful["invocation_cwd"] = location(config["invocation_cwd"])
    meaningful["slots_dir"] = location(config["slots_dir"])
    meaningful["inputs"] = {key: [{**item, "path": location(item["path"])} for item in items]
                            for key, items in inputs.items()}
    if source:
        meaningful["source"] = {key: value for key, value in source.items() if key != "record_path"}
        meaningful["source"]["path"] = (config["source"]["artifact"] if source["source_run_id"]
                                        else location(source["path"]))
    meaningful["captured_env"] = captured_env
    return {"config_sha256": digest(meaningful), "source_sha256": tree["sha256"]}

