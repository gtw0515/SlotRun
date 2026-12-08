"""Command-line entry point."""
import argparse
import json
import sys
from pathlib import Path

from .compare import collect_comparison, render_comparison
from .maintenance import inspect_record, list_status
from .runner import run_experiment


def main(argv=None):
    parser = argparse.ArgumentParser(prog="slotrun", description="Manage local experiment runs")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="prepare and run an experiment")
    run.add_argument("experiment", type=Path)
    run.add_argument("--dry-run", action="store_true")
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true")
    mode.add_argument("--overwrite", metavar="RUN_ID")
    inspect = commands.add_parser("inspect", help="show one run record")
    inspect.add_argument("run_dir", type=Path)
    status = commands.add_parser("status", help="show run status in a collection")
    status.add_argument("--runs-dir", required=True, type=Path)
    status.add_argument("--reconcile", action="store_true")
    compare = commands.add_parser("compare", help="compare frozen parameters and recorded metrics")
    compare.add_argument("run_dirs", type=Path, nargs="+")
    compare.add_argument("--format", choices=("terminal", "markdown", "csv"), default="terminal")
    args = parser.parse_args(argv)
    if args.command == "run":
        return run_experiment(args.experiment, cwd=Path.cwd(), dry_run=args.dry_run,
                              force=args.force, overwrite=args.overwrite)
    try:
        if args.command == "inspect":
            result = inspect_record(args.run_dir)
        elif args.command == "status":
            result = list_status(args.runs_dir, reconcile=args.reconcile)
        else:
            print(render_comparison(collect_comparison(args.run_dirs), args.format), end="")
            return 0
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"SlotRun: {exc}", file=sys.stderr)
        return 2

