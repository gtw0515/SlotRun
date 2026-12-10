"""Read and reconcile run status."""
from .process import group_members, probe_identity
from .store import (TERMINAL, collection_lock, collection_path, read_record,
                    read_records, run_path, timestamp, update_record)


def _liveness(record):
    child = record.get("child")
    return {"controller": probe_identity(record.get("controller")),
            "child": probe_identity(child) if child is not None else None,
            "active_group": group_members(child) if child else []}


def inspect_record(run_dir):
    record = read_record(run_dir)
    return {**record, "liveness": _liveness(record)}


def list_status(runs_dir, *, reconcile):
    root = collection_path(runs_dir)
    if not root.exists():
        return []
    if not reconcile:
        return [{**record, "liveness": _liveness(record)} for record in read_records(root)]
    with collection_lock(root):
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
