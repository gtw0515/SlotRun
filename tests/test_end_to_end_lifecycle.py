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


def test_cli_default_inheritance_and_dot_slotrun_layout(project):
    (project / "main.py").write_text(
        "import os\nfrom pathlib import Path\n"
        "assert os.environ['CUSTOM_FLAG'] == 'ablation'\n"
        "(Path(os.environ['SLOTRUN_RUN_DIR']) / 'user_output.txt').write_text('ok')\n"
    )
    base = project / "base.yaml"
    base.write_text(
        f"version: 1\ncommand: [{sys.executable}, main.py]\n"
        "env: {CUSTOM_FLAG: base}\nparams: {lr: 0.01, epochs: 10}\n"
    )
    child = project / "ablation.yaml"
    child.write_text("default: base.yaml\nenv: {CUSTOM_FLAG: ablation}\nparams: {lr: 0.001}\n")
    proc = _invoke(project, "run", child.name)
    out, err = proc.communicate(timeout=5)
    assert proc.returncode == 0, (out, err)
    record, = read_records(project / "runs")
    assert record["status"] == "completed"
    assert record["run_id"].startswith("ablation__")
    run_dir = project / "runs" / record["run_id"]
    ckpt_dir = project / "resource" / "model" / "runs" / "checkpoints" / record["run_id"]
    assert ckpt_dir.is_dir()
    assert record["checkpoint_dir"] == str(ckpt_dir)
    meta = run_dir / ".slotrun"
    assert (run_dir / "user_output.txt").read_text() == "ok"
    assert (meta / "record.json").is_file()
    assert (meta / "config.json").is_file()
    assert (meta / "command.json").is_file()
    assert (meta / "config_resolved.yaml").is_file()
    assert (meta / "logs" / "console.log").is_file()
    chain = json.loads((meta / "config_chain.json").read_text())
    assert len(chain) == 2
    for entry in chain:
        assert (meta / entry["archived_path"]).is_file()
    rejected = _invoke(project, "run", child.name, "--overwrite", record["run_id"])
    rejected.communicate(timeout=5)
    assert rejected.returncode == 2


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

