import io
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from slotrun.process import probe_identity, process_identity, run_process


def test_raw_output_and_exit_code(tmp_path):
    log = tmp_path / "console.log"
    output = io.BytesIO()
    code = "import os; assert os.read(0, 1) == b''; os.write(1, bytes([255]) * 120000); os.write(2, b'end'); raise SystemExit(7)"
    observed = []
    result = run_process({"argv": [sys.executable, "-c", code], "env": {}, "cwd": str(tmp_path)},
                         runtime_env={}, log_path=log, grace_seconds=.2,
                         on_start=observed.append, output=output)
    assert result["returncode"] == 7
    assert output.getvalue() == log.read_bytes() == b"\xff" * 120000 + b"end"
    assert probe_identity(observed[0]) == "dead"


def test_proc_identity_avoids_pid_reuse():
    identity = process_identity(os.getpid())
    assert probe_identity(identity) == "alive"
    assert probe_identity({**identity, "start_ticks": identity["start_ticks"] - 1}) == "dead"
    assert probe_identity({**identity, "boot_id": "old"}) == "dead"
    assert probe_identity({**identity, "host_id": "another"}) == "unknown"


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP, None])
def test_terminates_process_tree(tmp_path, sig):
    wrapper = Path(__file__).parent / "fixtures" / "process_tree.py"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    proc = subprocess.Popen([sys.executable, str(wrapper), str(tmp_path), "signal" if sig else "exit"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    try:
        deadline = time.monotonic() + 8
        leaf = tmp_path / "leaf"
        while not leaf.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(.02)
        assert leaf.exists(), proc.communicate(timeout=3)
        if sig:
            proc.send_signal(sig)
        out, err = proc.communicate(timeout=5)
        assert proc.returncode == (128 + sig if sig else 0), (out, err)
        assert probe_identity(__import__("json").loads(leaf.read_text())) == "dead"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)


def test_on_start_error_reaps_child(tmp_path):
    identities = []
    def broken(identity):
        identities.append(identity)
        raise OSError("start metadata failed")

    with pytest.raises(OSError, match="metadata failed"):
        run_process({"argv": [sys.executable, "-c", "import time; time.sleep(60)"],
                     "env": {}, "cwd": str(tmp_path)}, runtime_env={},
                    log_path=tmp_path / "log", grace_seconds=.1, on_start=broken)
    assert probe_identity(identities[0]) == "dead"

