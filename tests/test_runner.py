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


def test_duplicate_is_blocked_and_source_change_is_new(project, capsys):
    path = experiment(project)
    assert run_experiment(path, cwd=project) == 0
    assert run_experiment(path, cwd=project) == 3
    assert "--force" in capsys.readouterr().err
    assert run_experiment(path, cwd=project, force=True) == 0
    (project / "main.py").open("a").write("# changed\n")
    assert run_experiment(path, cwd=project) == 0
    assert (project / "sentinel").read_text().splitlines() == ["started"] * 3
    records = read_records(project / "runs")
    assert len(records) == 3 and all(item["status"] == "completed" for item in records)


def test_large_file_warning_and_dry_run(project, capsys):
    path = experiment(project)
    (project / "big.bin").open("wb").truncate(MAX_FILE_BYTES + 1)
    assert run_experiment(path, cwd=project, dry_run=True) == 0
    assert not (project / "sentinel").exists()
    assert not (project / "runs").exists()
    streams = capsys.readouterr()
    assert "big.bin" in streams.err and "warning" in streams.err.lower()
    assert "<dry-run>" in streams.out
    report = json.loads(streams.out)
    assert report["tree"]["skipped"][0]["path"] == "big.bin"


def test_spawn_failure_has_record(project):
    path = experiment(project, '{"command": ["no-slotrun-such-command"]}')
    assert run_experiment(path, cwd=project) == 2
    record, = read_records(project / "runs")
    assert record["status"] == "failed"
    assert "FileNotFoundError" in record["error"]
