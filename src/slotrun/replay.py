"""Write a direct debugging command with literal argv and environment."""
import json
import sys
from shlex import join, quote

from .disk import write_bytes_atomic


def write_replay(run_dir, launch, runtime_env, captured_env):
    environment = {**captured_env, **launch["env"], **runtime_env}
    payload = json.dumps({"cwd": launch["cwd"], "argv": launch["argv"], "env": environment},
                         ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    program = """import json, os, sys
spec = json.loads(sys.argv[1])
environment = os.environ.copy()
for key, value in spec["env"].items():
    if value is None:
        environment.pop(key, None)
    else:
        environment[key] = value
os.chdir(spec["cwd"])
os.execvpe(spec["argv"][0], spec["argv"], environment)
"""
    command = "exec " + join([sys.executable, "-I", "-S", "-c", program, payload])
    preview = "\n".join(("cwd=" + quote(launch["cwd"]),
                         "argv=" + join(launch["argv"]),
                         "environment changes=" + json.dumps(environment, ensure_ascii=True)))
    script = (
        "#!/bin/sh\n"
        "set -e\n"
        'if [ "$#" -eq 0 ]; then\n'
        f"  printf '%s\\n' {quote(preview)}\n"
        "  exit 0\n"
        "fi\n"
        'if [ "$#" -ne 1 ] || [ "$1" != "--execute" ]; then\n'
        "  printf '%s\\n' 'Usage: replay.sh [--execute]' >&2\n"
        "  exit 2\n"
        "fi\n"
        "printf '%s\\n' 'Reusing the original run output paths.' >&2\n"
        f"{command}\n"
    )
    write_bytes_atomic(run_dir / "replay.sh", script.encode("utf-8"), mode=0o700)

