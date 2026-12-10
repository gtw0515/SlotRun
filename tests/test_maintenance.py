import os

import pytest

from slotrun.maintenance import list_status
from slotrun.process import process_identity
from slotrun.store import collection_lock, create_preparing, read_record, update_record


@pytest.fixture
def stale_run(tmp_path):
    root = tmp_path / "runs"
    controller = process_identity(os.getpid())
    with collection_lock(root):
        path = create_preparing({"runs_dir": root}, controller)
    dead = {**controller, "boot_id": "old"}
    update_record(path, status="running", controller=dead)
    return path


def test_status_is_read_only_before_reconcile(stale_run):
    path = stale_run
    old = (path / ".slotrun" / "record.json").read_bytes()
    assert list_status(path.parent, reconcile=False)[0]["liveness"]["controller"] == "dead"
    assert (path / ".slotrun" / "record.json").read_bytes() == old
    list_status(path.parent, reconcile=True)
    assert read_record(path)["status"] == "lost"
