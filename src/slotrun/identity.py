"""Fingerprint explicit input configurations."""
import hashlib
import os
import stat
from pathlib import Path

from .config import canonical_bytes
from .disk import write_bytes_atomic


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def hash_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"Expected a regular file: {path}")
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_inputs(config):
    return {
        "configs": [{"path": str(path), "sha256": hash_file(path)}
                    for path in config["inputs"]["configs"]],
    }


def frozen_input_locations(inputs):
    configs = []
    for index, item in enumerate(inputs["configs"]):
        relative = Path(".slotrun") / "inputs" / str(index) / Path(item["path"]).name
        configs.append({**item, "frozen_path": relative.as_posix()})
    return {"configs": configs}


def freeze_inputs(inputs, dest):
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
