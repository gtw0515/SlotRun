"""Read and reconcile run status and manage explicit overwrite transactions."""
import shutil

from .config import canonical_bytes
from .disk import sync_directory, write_bytes_atomic, write_json_atomic
from .process import group_members, probe_identity
from .store import (RUN_ID, TERMINAL, collection_lock, collection_path, read_record,
                    read_records, run_path, timestamp, update_record, versioned_json)


def _liveness(record):
    child = record.get("child")
    return {"controller": probe_identity(record.get("controller")),
            "child": probe_identity(child) if child is not None else None,
            "active_group": group_members(child) if child else []}


def inspect_record(run_dir):
    record = read_record(run_dir)
    return {**record, "liveness": _liveness(record)}


def _safe_dir(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"Unsafe overwrite directory: {path}")
    return path


def _journal(root):
    return _safe_dir(root / ".slotrun-overwrite")


def _transaction_dir(root, transaction_id):
    if not isinstance(transaction_id, str) or not RUN_ID.fullmatch(transaction_id):
        raise ValueError("Invalid overwrite transaction ID")
    return _safe_dir(_journal(root) / transaction_id)


def _save(directory, transaction, state):
    updated = {**transaction, "state": state, "updated_at": timestamp()}
    write_json_atomic(directory / "transaction.json", updated)
    return updated


def _move_old(old, backup):
    old.rename(backup)
    sync_directory(old.parent)
    sync_directory(backup.parent)


def _transactions(root):
    journal = _journal(root)
    if not journal.exists():
        return
    for directory in sorted(journal.iterdir()):
        if not RUN_ID.fullmatch(directory.name):
            continue
        directory = _transaction_dir(root, directory.name)
        if not (directory / "transaction.json").exists() and not any(directory.iterdir()):
            # No move can precede publication of the transaction.
            continue
        transaction = versioned_json(directory / "transaction.json")
        if (transaction.get("new_id") != directory.name
                or transaction.get("transaction_id") != directory.name
                or transaction.get("target_id") == directory.name
                or transaction.get("state") not in {"prepared", "moved", "published", "cleaned", "rolled_back"}):
            raise ValueError(f"Invalid overwrite journal: {directory}")
        run_path(root, transaction.get("target_id"))
        if transaction["state"] not in {"cleaned", "rolled_back"}:
            yield transaction


def require_clean_transactions(root):
    if next(_transactions(root), None) is not None:
        raise ValueError("An overwrite is pending. Run slotrun status --reconcile for this collection.")


def begin_overwrite(runs_dir, target_id, identity, new_run_id):
    root = collection_path(runs_dir)
    target = run_path(root, target_id)
    old = read_record(target)
    if old["identity"]["config_sha256"] != identity["config_sha256"]:
        raise ValueError("Overwrite requires the same effective experiment configuration")
    live = _liveness(old)
    if (live["controller"] != "dead" or live["child"] not in (None, "dead")
            or live["active_group"]):
        raise ValueError("Overwrite requires an inactive run with a known process identity")
    for other in read_records(root):
        if (other.get("source") or {}).get("source_run_id") == target_id:
            raise ValueError(f"Run is referenced by {other['run_id']}")
    if new_run_id == target_id or run_path(root, new_run_id).exists():
        raise ValueError("Overwrite requires a new run ID")
    directory = _transaction_dir(root, new_run_id)
    if not directory.parent.exists():
        directory.parent.mkdir(mode=0o700)
        sync_directory(root)
    directory.mkdir(mode=0o700)
    sync_directory(directory.parent)
    audit = root / "overwrites.jsonl"
    if audit.is_symlink() or (audit.exists() and not audit.is_file()):
        raise ValueError("Unsafe overwrite audit file")
    transaction = {
        "schema_version": 1, "transaction_id": new_run_id, "target_id": target_id,
        "new_id": new_run_id, "requested_at": timestamp(), "reason": "explicit --overwrite",
    }
    previous = audit.read_bytes() if audit.exists() else b""
    if previous and not previous.endswith(b"\n"):
        raise ValueError("Invalid overwrite audit JSONL")
    write_bytes_atomic(audit, previous + canonical_bytes({**transaction, "old_record": old}) + b"\n")
    transaction = _save(directory, transaction, "prepared")
    _move_old(target, directory / "old")
    return _save(directory, transaction, "moved")


def finish_overwrite(runs_dir, transaction):
    root = collection_path(runs_dir)
    directory = _transaction_dir(root, transaction["transaction_id"])
    saved = versioned_json(directory / "transaction.json")
    if any(saved.get(key) != transaction.get(key) for key in ("transaction_id", "new_id", "target_id")):
        raise ValueError("Overwrite journal mismatches the replacement")
    replacement = read_record(run_path(root, saved["new_id"]))
    if (replacement.get("transaction") != saved["transaction_id"]
            or replacement.get("replaces_run_id") != saved["target_id"]):
        raise ValueError("Replacement does not belong to the overwrite transaction")
    if run_path(root, saved["target_id"]).exists():
        raise ValueError("Original run unexpectedly still exists")
    backup = _safe_dir(directory / "old")
    saved = _save(directory, saved, "published")
    if backup.exists():
        shutil.rmtree(backup)
        sync_directory(directory)
    _save(directory, saved, "cleaned")


def _recover(root, transaction):
    directory = _transaction_dir(root, transaction["transaction_id"])
    old = run_path(root, transaction["target_id"])
    new = run_path(root, transaction["new_id"])
    backup = _safe_dir(directory / "old")
    if new.exists():
        finish_overwrite(root, transaction)
    elif transaction["state"] == "published":
        raise ValueError(f"Published overwrite replacement is missing: {new}")
    elif backup.exists() and not old.exists():
        _move_old(backup, old)
        _save(directory, transaction, "rolled_back")
    elif old.exists() and not backup.exists():
        _save(directory, transaction, "rolled_back")
    else:
        raise ValueError(f"Cannot reconcile overwrite transaction: {directory}")


def list_status(runs_dir, *, reconcile):
    root = collection_path(runs_dir)
    if not root.exists():
        return []
    if not reconcile:
        return [{**record, "liveness": _liveness(record)} for record in read_records(root)]
    with collection_lock(root):
        for transaction in list(_transactions(root)):
            _recover(root, transaction)
        statuses = []
        for record in read_records(root):
            live = _liveness(record)
            if record["status"] not in TERMINAL and live["controller"] == "dead":
                changes = {"status": "lost", "ended_at": timestamp(),
                           "lost_processes": live["active_group"],
                           "error": "Controller exited without publishing a terminal state"}
                update_record(run_path(root, record["run_id"]), **changes)
                record.update(changes)
            statuses.append({**record, "liveness": live})
        return statuses

