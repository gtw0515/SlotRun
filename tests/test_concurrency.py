import os
import subprocess
import sys

from test_store import IDENTITY
from slotrun.store import read_records


def test_concurrent_default_requests_publish_once(tmp_path):
    root = tmp_path / "runs"
    script = """
import sys
import time
from pathlib import Path
from slotrun.store import classify_run, collection_lock, create_preparing, read_records
root = Path(sys.argv[1])
identity = dict(zip(("config_sha256", "source_sha256"), ("a"*64, "b"*64)))
experiment = {"relative": "experiment.yaml"}
with collection_lock(root):
    if classify_run(read_records(root), identity, experiment)["kind"] != "new":
        raise SystemExit(3)
    time.sleep(.1)
    create_preparing({"runs_dir": root}, identity, None, {"pid": 1}, experiment_file=experiment)
"""
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    processes = [subprocess.Popen([sys.executable, "-c", script, str(root)], env=env)
                 for _ in range(2)]
    try:
        assert sorted(proc.wait(timeout=8) for proc in processes) == [0, 3]
        assert [record["identity"] for record in read_records(root)] == [IDENTITY]
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)

