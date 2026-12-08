import json
import sys

from slotrun.runner import run_experiment
from slotrun.store import read_records


def spec(root, name, **params):
    file = root / name
    file.write_text(json.dumps({"version": 1, "command": [sys.executable, "main.py"], **params}))
    return file


def test_one_source_multiple_evaluations_are_isolated(project):
    (project / "main.py").write_text("""
import json, os
from pathlib import Path
config = json.loads(Path(os.environ["SLOTRUN_CONFIG"]).read_text())
if config["source"] is None:
    (Path(config["checkpoint_dir"]) / "model.bin").write_bytes(b'model')
else:
    assert Path(config["source"]["path"]).read_bytes() == b'model'
    (Path(config["run_dir"]) / "metrics.json").write_text(json.dumps(config["params"]))
""")
    train = spec(project, "train.json")
    assert run_experiment(train, cwd=project) == 0
    parent, = read_records(project / "runs")
    source = {"run": "runs/" + parent["run_id"], "artifact": "checkpoints/model.bin"}
    for index in (1, 2):
        evaluate = spec(project, f"eval_{index}.json", source=source, params={"index": index})
        assert run_experiment(evaluate, cwd=project) == 0
    records = read_records(project / "runs")
    assert len(records) == 3
    sources = [item["source"] for item in records if item["source"]]
    assert sources[0] == sources[1]
    assert sources[0]["source_run_id"] == parent["run_id"]
    assert sources[0]["mode"] == "sha256" and sources[0]["digest"]
    assert run_experiment(train, cwd=project, overwrite=parent["run_id"]) == 2


def test_cross_collection_requires_an_explicit_path(project):
    (project / "main.py").write_text("""
from pathlib import Path
import os
(Path(os.environ["SLOTRUN_CKPT_DIR"]) / "model.bin").write_bytes(b'model')
""")
    train = spec(project, "train.json")
    assert run_experiment(train, cwd=project) == 0
    parent, = read_records(project / "runs")
    run = "runs/" + parent["run_id"]
    evaluate = spec(project, "eval.json", runs_dir="eval_runs",
                    source={"run": run, "artifact": "checkpoints/model.bin"})
    assert run_experiment(evaluate, cwd=project) == 2
    assert read_records(project / "eval_runs") == []
    evaluate = spec(project, "eval.json", runs_dir="eval_runs",
                    source={"path": run + "/checkpoints/model.bin", "fingerprint": "none"})
    assert run_experiment(evaluate, cwd=project) == 0
    record, = read_records(project / "eval_runs")
    assert record["source"]["source_run_id"] is None
    assert record["source"]["digest"] is None

