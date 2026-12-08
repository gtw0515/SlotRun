import shutil

from conftest import config_for, git
from slotrun.source import MAX_FILE_BYTES, hash_source


def test_hash_tracks_content_and_respects_gitignore(project):
    config = config_for(project)
    first = hash_source(config)
    assert first["file_count"] >= 2 and len(first["sha256"]) == 64
    assert first["files"] == sorted(first["files"])

    (project / "ignored").mkdir()
    (project / "ignored" / "data.txt").write_text("ignored\n")
    assert hash_source(config)["sha256"] == first["sha256"]

    (project / "extra.py").write_text("print('extra')\n")
    added = hash_source(config)
    assert added["sha256"] != first["sha256"]
    assert added["file_count"] == first["file_count"] + 1
    assert "extra.py" in added["files"]

    (project / "main.py").write_text("print('changed')\n")
    assert hash_source(config)["sha256"] != added["sha256"]


def test_record_collection_is_not_hashed(project):
    config = config_for(project)
    first = hash_source(config)
    run = project / "runs" / "20260101T000000000000Z-0123456789ab"
    run.mkdir(parents=True)
    (run / "record.json").write_text("{}\n")
    second = hash_source(config)
    assert second["sha256"] == first["sha256"]
    assert not any(path.startswith("runs/") for path in second["files"])


def test_large_files_are_skipped_and_reported(project):
    config = config_for(project)
    baseline = hash_source(config)
    (project / "big.bin").open("wb").truncate(MAX_FILE_BYTES + 1)
    result = hash_source(config)
    assert result["skipped"] == [{"path": "big.bin", "reason": "large",
                                  "size": MAX_FILE_BYTES + 1}]
    assert result["sha256"] == baseline["sha256"]
    assert result["files"] == baseline["files"]
    (project / "big.bin").unlink()
    assert hash_source(config)["skipped"] == []


def test_experiment_file_is_identified_by_its_configuration(project):
    config = config_for(project)
    first = hash_source(config)
    config_for(project, "params: {seed: 2}\n")
    assert hash_source(config)["sha256"] == first["sha256"]


def test_symbolic_links_are_skipped(project):
    config = config_for(project)
    baseline = hash_source(config)
    (project / "link").symlink_to("main.py")
    result = hash_source(config)
    assert result["sha256"] == baseline["sha256"]
    assert result["skipped"] == [{"path": "link", "reason": "symlink"}]
    assert "link" not in result["files"]


def test_submodules_are_skipped(project):
    (project / "vendor").mkdir()
    head = git(project, "rev-parse", "HEAD").decode().strip()
    git(project, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor")
    result = hash_source(config_for(project))
    assert {"path": "vendor", "reason": "submodule"} in result["skipped"]


def test_hash_uses_project_relative_paths(project, tmp_path):
    clone = tmp_path / "elsewhere"
    shutil.copytree(project, clone, symlinks=True)
    assert hash_source(config_for(project))["sha256"] == hash_source(config_for(clone))["sha256"]
