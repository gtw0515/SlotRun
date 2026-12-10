import pytest

from slotrun.store import collection_lock, create_preparing, read_records, update_record


def test_store_lifecycle(tmp_path):
    collection = tmp_path / "runs"
    with collection_lock(collection):
        run_dir = create_preparing({"runs_dir": collection}, {"pid": 1})
        records = read_records(collection)
        assert len(records) == 1
        assert records[0]["status"] == "preparing"
    update_record(run_dir, status="failed")
    assert read_records(collection)[0]["status"] == "failed"
    (run_dir / ".slotrun" / "record.json").write_text('{"schema_version": 2}')
    with pytest.raises(ValueError, match="schema"):
        read_records(collection)
