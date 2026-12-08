import json
import os
import signal
import subprocess
import sys
import time

from conftest import config_for
from slotrun.process import probe_identity, run_process
from slotrun.store import read_records


def _invoke(project, *arguments):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    return subprocess.Popen([sys.executable, "-m", "slotrun", *arguments],
                            cwd=project, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def test_sigkill_leaves_reconcilable_run_and_live_child(project):
    (project / "main.py").write_text("import time\ntime.sleep(60)\n")
    path = config_for(project)["source_path"]
    supervisor = _invoke(project, "run", path.name)
    identity = None
    try:
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            records = read_records(project / "runs")
            if records and records[0]["child"]:
                identity = records[0]["child"]
                break
            time.sleep(.03)
        assert identity is not None
        supervisor.kill()
        assert supervisor.wait(timeout=5) == -signal.SIGKILL
        assert read_records(project / "runs")[0]["status"] == "running"
        reconciler = _invoke(project, "status", "--runs-dir", "runs", "--reconcile")
        out, err = reconciler.communicate(timeout=5)
        assert reconciler.returncode == 0, err
        record, = json.loads(out)
        assert record["status"] == "lost"
        assert {item["pid"] for item in record["lost_processes"]} == {identity["pid"]}
        assert probe_identity(identity) == "alive"
    finally:
        if supervisor.poll() is None:
            supervisor.kill()
            supervisor.wait(timeout=3)
        if identity is not None and probe_identity(identity) == "alive":
            os.killpg(identity["pgid"], signal.SIGKILL)
        supervisor.communicate(timeout=3)


def test_cli_overwrite_clean_replacement(project):
    path = config_for(project)["source_path"]
    first = _invoke(project, "run", path.name)
    out, err = first.communicate(timeout=5)
    assert first.returncode == 0, (out, err)
    old, = read_records(project / "runs")
    (project / "main.py").write_text("print('new code')\n")
    replacement = _invoke(project, "run", path.name, "--overwrite", old["run_id"])
    out, err = replacement.communicate(timeout=5)
    assert replacement.returncode == 0, (out, err)
    new, = read_records(project / "runs")
    assert new["status"] == "completed" and new["replaces_run_id"] == old["run_id"]
    assert new["identity"]["source_sha256"] != old["identity"]["source_sha256"]
    assert (project / "runs" / "overwrites.jsonl").exists()


def test_broken_console_preserves_error_and_kills_child(tmp_path):
    class Broken:
        def write(self, _data):
            raise BrokenPipeError("console closed")

    child = []
    result = run_process({"argv": [sys.executable, "-c",
                                   "import os,time; os.write(1,b'start');time.sleep(60)"],
                          "cwd": str(tmp_path), "env": {}}, runtime_env={}, grace_seconds=.1,
                         log_path=tmp_path / "log", on_start=child.append, output=Broken())
    assert "BrokenPipeError" in result["error"]
    assert probe_identity(child[0]) == "dead"
    assert (tmp_path / "log").read_bytes() == b"start"

