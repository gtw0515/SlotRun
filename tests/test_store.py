import pytest

from slotrun.store import classify_run, collection_lock, create_preparing, read_records, update_record

IDENTITY = {"config_sha256": "a" * 64, "source_sha256": "b" * 64}


def test_store_and_classification(tmp_path):
    collection = tmp_path / "runs"
    with collection_lock(collection):
        run_dir = create_preparing({"runs_dir": collection}, IDENTITY, None, {"pid": 1})
        assert classify_run(read_records(collection), IDENTITY)["kind"] == "duplicate"
        assert classify_run(read_records(collection), {**IDENTITY, "source_sha256": "d" * 64})["kind"] == "new"
        assert classify_run(read_records(collection), {**IDENTITY, "config_sha256": "e" * 64})["kind"] == "new"
    update_record(run_dir, status="failed")
    assert read_records(collection)[0]["status"] == "failed"
    (run_dir / "record.json").write_text('{"schema_version": 2}')
    with pytest.raises(ValueError, match="schema"):
        read_records(collection)

