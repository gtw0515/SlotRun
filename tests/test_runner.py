import json
import sys

from slotrun.runner import run_experiment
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
(run / "output.txt").write_text("ok")
""")
    path = project / "experiment.json"
    path.write_text(json.dumps({"version": 1, "command": [sys.executable, "main.py"],
                                **json.loads(extra or "{}")}))
    return path


def test_repeated_runs_create_independent_records(project):
    path = experiment(project)
    assert run_experiment(path, cwd=project) == 0
    assert run_experiment(path, cwd=project) == 0
    assert (project / "sentinel").read_text().splitlines() == ["started", "started"]
    records = read_records(project / "runs")
    assert len(records) == 2
    assert all(item["status"] == "completed" for item in records)
    assert records[0]["run_id"] != records[1]["run_id"]


def test_dry_run_has_no_product_writes(project, capsys):
    path = experiment(project)
    assert run_experiment(path, cwd=project, dry_run=True) == 0
    assert not (project / "sentinel").exists()
    assert not (project / "runs").exists()
    report = json.loads(capsys.readouterr().out)
    assert "<dry-run>" in report["runtime_context"]["run_dir"]
    assert report["config"]["command"] == [sys.executable, "main.py"]


def test_spawn_failure_has_record(project):
    path = experiment(project, '{"command": ["no-slotrun-such-command"]}')
    assert run_experiment(path, cwd=project) == 2
    record, = read_records(project / "runs")
    assert record["status"] == "failed"
    assert "FileNotFoundError" in record["error"]
