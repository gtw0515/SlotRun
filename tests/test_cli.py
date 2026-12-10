import subprocess
import sys

import pytest

from slotrun.cli import main


def test_cli_rejects_dry_run_with_overwrite():
    with pytest.raises(SystemExit) as exc:
        main(["run", "experiment.yaml", "--dry-run", "--overwrite", "20261207T010203000000Z-123456789abc"])
    assert exc.value.code == 2


def test_module_cli_has_run_without_compare():
    proc = subprocess.run([sys.executable, "-m", "slotrun", "--help"],
                          stdout=subprocess.PIPE, timeout=10)
    assert proc.returncode == 0
    assert b"run" in proc.stdout
    assert b"compare" not in proc.stdout

