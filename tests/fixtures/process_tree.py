import json
import signal
import subprocess
import sys
import time
from pathlib import Path

from slotrun.process import process_identity, run_process

root = Path(sys.argv[1])
mode = sys.argv[2]
script = Path(__file__).resolve()
if mode == "leaf":
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, signal.SIG_IGN)
    pending = root / "leaf.tmp"
    pending.write_text(json.dumps(process_identity(__import__("os").getpid())))
    pending.rename(root / "leaf")
    time.sleep(30)
elif mode == "middle":
    subprocess.Popen([sys.executable, str(script), str(root), "leaf"]).wait()
elif mode in ("leader-signal", "leader-exit"):
    child = subprocess.Popen([sys.executable, str(script), str(root), "middle"])
    if mode == "leader-signal":
        child.wait()
    else:
        while not (root / "leaf").exists():
            time.sleep(.01)
else:
    result = run_process({"argv": [sys.executable, str(script), str(root), "leader-" + mode],
                          "env": {}, "cwd": str(root)},
                         runtime_env={}, log_path=root / "console.log", grace_seconds=.2,
                         on_start=lambda _: None)
    assert result["error"] is None, result
    raise SystemExit(128 + result["signal"] if result["signal"] else result["returncode"])

