"""Existing-style CLI writing output into SLOTRUN_RUN_DIR when present."""
import argparse
import json
import os
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, default=Path(os.environ.get("SLOTRUN_RUN_DIR", ".")))
parser.add_argument("--value", type=int, required=True)
args = parser.parse_args()
(args.output / "result.json").write_text(json.dumps({"squared": args.value ** 2}))
