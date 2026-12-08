"""Existing-style CLI using its own output argument."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--value", type=int, required=True)
args = parser.parse_args()
(args.output / "metrics.json").write_text(json.dumps({"squared": args.value ** 2}))

