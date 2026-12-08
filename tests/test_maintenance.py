import os

import pytest

from slotrun.maintenance import begin_overwrite, list_status
from slotrun.process import process_identity
from slotrun.store import collection_lock, create_preparing, read_record, update_record
from test_store import IDENTITY


@pytest.fixture
def old_run(tmp_path):
    root = tmp_path / "runs"
    controller = process_identity(os.getpid())
    with collection_lock(root):
        path = create_preparing({"runs_dir": root}, IDENTITY, None, controller)
    dead = {**controller, "boot_id": "old"}
    update_record(path, status="completed", controller=dead)
    (path / "artifact").write_bytes(b"prior")
    return path, dead


@pytest.mark.parametrize("stage", ["prepared", "moved", "published"])
def test_overwrite_reconcile_recovers_each_stage(old_run, stage, monkeypatch):
    from slotrun import maintenance

    old, dead = old_run
    root = old.parent
    new_id = "20261207T010203000000Z-123456789abc"
    if stage == "prepared":
        replace = maintenance._move_old
        def fail(*_args):
            raise OSError("injected")
        monkeypatch.setattr(maintenance, "_move_old", fail)
    with collection_lock(root):
        if stage == "prepared":
            with pytest.raises(OSError, match="injected"):
                begin_overwrite(root, old.name, IDENTITY, new_id)
            monkeypatch.setattr(maintenance, "_move_old", replace)
        else:
            transaction = begin_overwrite(root, old.name, IDENTITY, new_id)
            if stage == "published":
                new = create_preparing({"runs_dir": root}, IDENTITY, None, dead,
                                       run_id=new_id, transaction=transaction)
    list_status(root, reconcile=True)
    list_status(root, reconcile=True)
    assert (root / "overwrites.jsonl").read_text().count(old.name) >= 1
    if stage == "published":
        assert not old.exists()
        assert read_record(new)["replaces_run_id"] == old.name
        assert read_record(new)["status"] == "lost"
    else:
        assert (old / "artifact").read_bytes() == b"prior"


def test_overwrite_refuses_live_or_referenced(old_run):
    old, dead = old_run
    root = old.parent
    new_id = "20261207T010203000000Z-123456789abc"
    with collection_lock(root):
        update_record(old, controller=process_identity(os.getpid()))
        with pytest.raises(ValueError, match="inactive"):
            begin_overwrite(root, old.name, IDENTITY, new_id)
        update_record(old, controller=dead)
        ref = create_preparing({"runs_dir": root}, IDENTITY, {"source_run_id": old.name}, dead)
        with pytest.raises(ValueError, match="referenced"):
            begin_overwrite(root, old.name, IDENTITY, new_id)
    assert old.is_dir() and ref.is_dir()


def test_status_is_read_only_before_reconcile(old_run):
    path, dead = old_run
    update_record(path, status="running", controller=dead)
    old = (path / "record.json").read_bytes()
    assert list_status(path.parent, reconcile=False)[0]["liveness"]["controller"] == "dead"
    assert (path / "record.json").read_bytes() == old
    list_status(path.parent, reconcile=True)
    assert read_record(path)["status"] == "lost"

