import subprocess
import sys

from slotrun.cli import main


def test_cli_rejects_dry_run_with_force():
    assert main(["run", "experiment.yaml", "--dry-run", "--force"]) == 2


def test_module_cli_has_run():
    proc = subprocess.run([sys.executable, "-m", "slotrun", "--help"],
                          stdout=subprocess.PIPE, timeout=10)
    assert proc.returncode == 0
    assert b"run" in proc.stdout

