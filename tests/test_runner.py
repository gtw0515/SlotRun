import json
import sys

from slotrun.runner import run_experiment
from slotrun.source import MAX_FILE_BYTES
from slotrun.store import read_records


def experiment(project, extra=""):
    main = project / "main.py"
    main.write_text("""
import os
from pathlib import Path
with open("sentinel", "a") as stream:
    stream.write("started\\n")
run = Path(os.environ["SLOTRUN_RUN_DIR"])
assert Path(os.environ["SLOTRUN_CONFIG"]).is_file()
assert Path(os.environ["SLOTRUN_CKPT_DIR"]).is_dir()
(run / "metrics.json").write_text('{"score": 1}')
""")
    with (project / ".gitignore").open("a") as stream:
        stream.write("sentinel\n")
    path = project / "experiment.json"
    path.write_text(json.dumps({"version": 1, "command": [sys.executable, "main.py"],
                                **json.loads(extra or "{}")}))
    return path


def test_same_config_file_changes_require_force(project, capsys):
    path = experiment(project)
    assert run_experiment(path, cwd=project) == 0
    assert run_experiment(path, cwd=project) == 3
    assert "Duplicate" in capsys.readouterr().err

    (project / "main.py").open("a").write("# changed\n")
    assert run_experiment(path, cwd=project) == 3
    err = capsys.readouterr().err
    assert "Source changed" in err and "--overwrite" in err
    assert run_experiment(path, cwd=project, force=True) == 0

    path.write_text(json.dumps({"version": 1, "command": [sys.executable, "main.py"],
                                "params": {"seed": 2}}))
    assert run_experiment(path, cwd=project) == 3
    err = capsys.readouterr().err
    assert "Configuration file" in err and "Create a new configuration file" in err
    assert run_experiment(path, cwd=project, force=True) == 0

    (project / "main.py").open("a").write("# fixed\n")
    path.write_text(json.dumps({"version": 1, "command": [sys.executable, "main.py"],
                                "params": {"seed": 3}}))
    assert run_experiment(path, cwd=project) == 3
    assert "both changed" in capsys.readouterr().err
    assert run_experiment(path, cwd=project, force=True) == 0

    assert (project / "sentinel").read_text().splitlines() == ["started"] * 4
    records = read_records(project / "runs")
    assert len(records) == 4 and all(item["status"] == "completed" for item in records)
    assert records[0]["experiment_file"] == {"relative": "experiment.json"}
    assert "main.py" in records[0]["source_files"]
    assert records[0]["source_skipped"] == []


def test_a_new_configuration_file_is_a_new_experiment(project):
    path = experiment(project)
    assert run_experiment(path, cwd=project) == 0
    other = project / "experiment2.json"
    other.write_text(path.read_text())
    assert run_experiment(other, cwd=project) == 0
    assert len(read_records(project / "runs")) == 2


def test_skipped_entries_are_recorded(project, capsys):
    path = experiment(project)
    (project / "link").symlink_to("main.py")
    (project / "big.bin").open("wb").truncate(MAX_FILE_BYTES + 1)
    assert run_experiment(path, cwd=project) == 0
    record, = read_records(project / "runs")
    assert record["source_skipped"] == [
        {"path": "big.bin", "reason": "large", "size": MAX_FILE_BYTES + 1},
        {"path": "link", "reason": "symlink"},
    ]
    err = capsys.readouterr().err
    assert "big.bin" in err and "symbolic link" in err


def test_dry_run_has_no_product_writes(project, capsys):
    path = experiment(project)
    assert run_experiment(path, cwd=project, dry_run=True) == 0
    assert not (project / "sentinel").exists()
    assert not (project / "runs").exists()
    report = json.loads(capsys.readouterr().out)
    assert "<dry-run>" in report["runtime_context"]["run_dir"]
    assert "main.py" in report["tree"]["files"]


def test_spawn_failure_has_record(project):
    path = experiment(project, '{"command": ["no-slotrun-such-command"]}')
    assert run_experiment(path, cwd=project) == 2
    record, = read_records(project / "runs")
    assert record["status"] == "failed"
    assert "FileNotFoundError" in record["error"]
