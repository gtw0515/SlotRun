import pytest

from conftest import config_for, git
from slotrun.source import MAX_FILE_BYTES, hash_source


def test_hash_tracks_content_and_respects_gitignore(project):
    config = config_for(project)
    first = hash_source(config)
    assert first["file_count"] >= 2 and len(first["sha256"]) == 64

    (project / "ignored").mkdir()
    (project / "ignored" / "data.txt").write_text("ignored\n")
    assert hash_source(config)["sha256"] == first["sha256"]

    (project / "extra.py").write_text("print('extra')\n")
    added = hash_source(config)
    assert added["sha256"] != first["sha256"]
    assert added["file_count"] == first["file_count"] + 1

    (project / "main.py").write_text("print('changed')\n")
    assert hash_source(config)["sha256"] != added["sha256"]


def test_record_collection_is_not_hashed(project):
    config = config_for(project)
    first = hash_source(config)
    run = project / "runs" / "20260101T000000000000Z-0123456789ab"
    run.mkdir(parents=True)
    (run / "record.json").write_text("{}\n")
    assert hash_source(config)["sha256"] == first["sha256"]


def test_large_files_are_skipped_and_reported(project):
    config = config_for(project)
    baseline = hash_source(config)
    (project / "big.bin").open("wb").truncate(MAX_FILE_BYTES + 1)
    result = hash_source(config)
    assert [item["path"] for item in result["skipped"]] == ["big.bin"]
    assert result["skipped"][0]["size"] == MAX_FILE_BYTES + 1
    assert result["sha256"] == baseline["sha256"]
    assert result["file_count"] == baseline["file_count"]
    (project / "big.bin").unlink()
    assert hash_source(config)["skipped"] == []


def test_experiment_file_is_identified_by_its_configuration(project):
    config = config_for(project)
    first = hash_source(config)
    config_for(project, "params: {seed: 2}\n")
    assert hash_source(config)["sha256"] == first["sha256"]


def test_symlink_target_is_part_of_the_hash(project):
    config = config_for(project)
    link = project / "link"
    link.symlink_to("main.py")
    first = hash_source(config)
    link.unlink()
    link.symlink_to("extra.py")
    assert hash_source(config)["sha256"] != first["sha256"]


def test_submodules_are_rejected(project):
    (project / "vendor").mkdir()
    head = git(project, "rev-parse", "HEAD").decode().strip()
    git(project, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor")
    with pytest.raises(ValueError, match="submodule"):
        hash_source(config_for(project))
