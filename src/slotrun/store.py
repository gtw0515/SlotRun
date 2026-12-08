"""Local run collections, locks and atomic record publication."""
import fcntl
import os
import re
import secrets
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import read_json
from .disk import sync_directory, write_json_atomic


RUN_ID = re.compile(r"[0-9]{8}T[0-9]{12}Z-[0-9a-f]{12}")
TERMINAL = frozenset({"completed", "failed", "interrupted", "lost"})
STATUSES = TERMINAL | {"preparing", "running"}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def new_run_id():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + secrets.token_hex(6)


def collection_path(path):
    normalized = Path(os.path.abspath(path))
    if ".git" in normalized.parts or normalized.resolve() != normalized:
        raise ValueError(f"Unsafe runs_dir: {path}")
    if normalized.exists() and not normalized.is_dir():
        raise ValueError(f"runs_dir is not a directory: {path}")
    return normalized


@contextmanager
def collection_lock(runs_dir):
    root = collection_path(runs_dir)
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root / ".slotrun.lock", os.O_CREAT | os.O_RDONLY | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def run_path(runs_dir, run_id):
    root = collection_path(runs_dir)
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise ValueError(f"Invalid run ID: {run_id!r}")
    path = root / run_id
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"Unsafe run directory: {path}")
    return path


def versioned_json(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or unsafe record file: {path}")
    raw = read_json(path, filesystem_strings=True)
    if not isinstance(raw, dict) or type(raw.get("schema_version")) is not int or raw["schema_version"] != 1:
        raise ValueError(f"Unsupported schema in {path}")
    return raw


def _record_at(path, expected_id):
    record = versioned_json(path / "record.json")
    identity = record.get("identity")
    if (record.get("run_id") != expected_id or record.get("status") not in STATUSES
            or not isinstance(identity, dict)
            or set(identity) != {"config_sha256", "source_sha256"}
            or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                   for value in identity.values())):
        raise ValueError(f"Invalid run record: {path}")
    return record


def read_record(run_dir):
    path = run_path(run_dir.parent, run_dir.name)
    return _record_at(path, path.name)


def read_records(runs_dir):
    root = collection_path(runs_dir)
    if not root.exists():
        return []
    return [read_record(path) for path in sorted(root.iterdir()) if RUN_ID.fullmatch(path.name)]


def classify_run(records, identity, experiment_file):
    """Compare within one configuration file: one file owns one experiment output."""
    same_file = [record for record in records if record.get("experiment_file") == experiment_file]
    if not same_file:
        return {"kind": "new", "matches": []}
    same_config = [record for record in same_file
                   if record["identity"]["config_sha256"] == identity["config_sha256"]]
    same_source = [record for record in same_file
                   if record["identity"]["source_sha256"] == identity["source_sha256"]]
    if same_config and same_source:
        return {"kind": "duplicate", "matches": same_config}
    if same_config:
        return {"kind": "source_changed", "matches": same_config}
    if same_source:
        return {"kind": "config_changed", "matches": same_source}
    return {"kind": "both_changed", "matches": same_file}


def create_preparing(config, identity, source, controller, *, run_id=None, transaction=None,
                     source_files=None, source_skipped=None, experiment_file=None):
    root = collection_path(config["runs_dir"])
    run_id = run_id or new_run_id()
    path = run_path(root, run_id)
    if path.exists():
        raise FileExistsError(path)
    record = {
        "schema_version": 1, "run_id": run_id, "status": "preparing",
        "created_at": timestamp(), "started_at": None, "ended_at": None,
        "experiment_file": experiment_file,
        "identity": identity, "controller": controller, "child": None, "source": source,
        "exit_code": None, "error": None, "provenance_changed": False,
        "source_files": source_files or [], "source_skipped": source_skipped or [],
        "replaces_run_id": transaction["target_id"] if transaction else None,
        "transaction": transaction["transaction_id"] if transaction else None,
    }
    with tempfile.TemporaryDirectory(prefix=".slotrun-prepare-", dir=root) as temporary:
        staging = Path(temporary) / "record"
        staging.mkdir(mode=0o700)
        write_json_atomic(staging / "record.json", record)
        staging.rename(path)
        sync_directory(root)
    return path


def update_record(run_dir, **changes):
    path = run_path(run_dir.parent, run_dir.name)
    record = read_record(path)
    record.update(changes)
    write_json_atomic(path / "record.json", record)

