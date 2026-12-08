import os
import signal
import subprocess
import sys
import time

from conftest import config_for
from slotrun.process import run_process
from slotrun.replay import write_replay
from slotrun.runner import run_experiment
from slotrun.source import hash_source
from slotrun.store import read_records


def test_invalid_utf8_filenames_keep_collection_readable(project):
    filename = os.fsdecode(b"nonutf8-\xff.py")
    (project / filename).write_text("pass\n")
    config = config_for(project)
    assert run_experiment(config["source_path"], cwd=project) == 0
    record, = read_records(project / "runs")
    assert record["identity"]["source_sha256"] == hash_source(config)["sha256"]
    assert run_experiment(config["source_path"], cwd=project) == 3


def test_dry_run_context_has_frozen_input_locations(project):
    (project / "params.json").write_text("{}")
    launcher = project / "slots" / "launcher"
    launcher.mkdir(parents=True)
    (launcher / "local.py").write_text("""
def entry(context):
    assert context["experiment"]["params"]["flag"]
    assert context["inputs"]["configs"][0]["frozen_path"].endswith("params.json")
    return {"argv": ["python", "main.py"], "env": {}}
""")
    path = project / "experiment.yaml"
    path.write_text("version: 1\nslots: {launcher: {variant: local}}\n"
                    "params: {flag: true}\ninputs: {configs: [params.json]}\n")
    assert run_experiment(path, cwd=project, dry_run=True) == 0
    assert not (project / "runs").exists()


def test_replay_passes_shell_special_env_names(tmp_path):
    target = tmp_path / "result"
    program = tmp_path / "child=hello"
    program.symlink_to(sys.executable)
    launch = {"argv": [str(program), "-c",
                       "import os,sys; open(sys.argv[1],'w').write(os.environ['UID']+' '+os.environ['RANDOM'])",
                       str(target)],
              "cwd": str(tmp_path), "env": {"UID": "literal", "RANDOM": "untouched"}}
    write_replay(tmp_path, launch, {}, {})
    subprocess.run([str(tmp_path / "replay.sh"), "--execute"], check=True, timeout=5)
    assert target.read_text() == "literal untouched"


def test_spawn_window_signal(monkeypatch, tmp_path):
    from slotrun import process

    spawn = process.subprocess.Popen
    def signal_during_spawn(*args, **kwargs):
        child = spawn(*args, **kwargs)
        os.kill(os.getpid(), signal.SIGTERM)
        return child

    monkeypatch.setattr(process.subprocess, "Popen", signal_during_spawn)
    result = run_process({"argv": [sys.executable, "-c", "import time; time.sleep(30)"],
                          "cwd": str(tmp_path), "env": {}}, runtime_env={},
                         log_path=tmp_path / "log", grace_seconds=.1, on_start=lambda _: None)
    assert result["signal"] == signal.SIGTERM and result["interrupted"]


def test_sigterm_during_preparation_is_recorded(project):
    path = config_for(project)["source_path"]
    # A separate process keeps a regression from terminating pytest.
    program = """
import os, signal, sys
from pathlib import Path
from slotrun import runner
original = runner.freeze_inputs
def request_shutdown(*args, **kwargs):
    signal.raise_signal(signal.SIGTERM)
    return original(*args, **kwargs)
runner.freeze_inputs = request_shutdown
raise SystemExit(runner.run_experiment(Path(sys.argv[1]), cwd=Path.cwd()))
"""
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    proc = subprocess.run([sys.executable, "-c", program, str(path)], cwd=project, env=env,
                          capture_output=True, timeout=5)
    assert proc.returncode == 143
    record, = read_records(project / "runs")
    assert record["status"] == "interrupted" and record["child"] is None


def test_unread_terminal_pipe_does_not_block_sigterm(project):
    pid_file = project / "pid"
    (project / "main.py").write_text(
        "import os\nfrom pathlib import Path\n"
        "Path('pid').write_text(str(os.getpid()))\n"
        "while True: os.write(1, b'output' * 4096)\n")
    path = config_for(project, "process: {grace_seconds: 0.1}\n")["source_path"]
    with (project / ".git/info/exclude").open("a") as stream:
        stream.write("\npid\n")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    proc = subprocess.Popen([sys.executable, "-m", "slotrun", "run", path.name],
                            cwd=project, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 6
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        assert pid_file.exists()
        time.sleep(.1)
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=3) == 143
    finally:
        if proc.poll() is None:
            proc.kill()
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text()), signal.SIGKILL)
                except ProcessLookupError:
                    pass
        proc.communicate(timeout=3)
