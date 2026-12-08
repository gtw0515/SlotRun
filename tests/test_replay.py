import json
import os
import subprocess
import sys

from slotrun.replay import write_replay


def test_replay_uses_literal_argv_and_explicit_execute(tmp_path):
    payload = "a'\n$(touch SHOULD_NOT_EXIST) `touch SHOULD_NOT_EXIST`"
    result = tmp_path / "result.json"
    code = (
        "import json, os, sys; from pathlib import Path; "
        "Path(sys.argv[1]).write_text(json.dumps([sys.argv[2], os.getenv('DROP'), os.environ['STATE']]))"
    )
    launch = {"argv": [sys.executable, "-c", code, str(result), payload],
              "cwd": str(tmp_path), "env": {"STATE": "launcher"}}
    write_replay(tmp_path, launch, {}, {"DROP": None, "STATE": "captured"})
    script = tmp_path / "replay.sh"
    env = {**os.environ, "DROP": "from-caller"}
    subprocess.run([str(script)], env=env, check=True, timeout=10, capture_output=True)
    assert not result.exists()
    subprocess.run([str(script), "--execute"], env=env, check=True, timeout=10, capture_output=True)
    assert json.loads(result.read_text()) == [payload, None, "launcher"]
    assert not (tmp_path / "SHOULD_NOT_EXIST").exists()

