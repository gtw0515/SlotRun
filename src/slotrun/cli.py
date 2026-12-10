"""Command-line entry point."""
import argparse
import json
import sys
from pathlib import Path

from .init import init_project, write_default_yaml
from .maintenance import inspect_record, list_status
from .runner import run_experiment


def main(argv=None):
    parser = argparse.ArgumentParser(prog="slotrun", description="Manage local experiment runs")
    parser.add_argument(
        "--write-default",
        action="store_true",
        help="write a complete default.yaml template in the current directory",
    )
    commands = parser.add_subparsers(dest="command")
    init = commands.add_parser("init", help="initialize a recommended project skeleton")
    init.add_argument("directory", nargs="?", default=Path("."), type=Path)
    run = commands.add_parser("run", help="prepare and run an experiment")
    run.add_argument("experiment", type=Path)
    run.add_argument("--dry-run", action="store_true")
    inspect = commands.add_parser("inspect", help="show one run record")
    inspect.add_argument("run_dir", type=Path)
    status = commands.add_parser("status", help="show run status in a collection")
    status.add_argument("--runs-dir", required=True, type=Path)
    status.add_argument("--reconcile", action="store_true")
    args = parser.parse_args(argv)
    if args.write_default:
        if args.command is not None:
            parser.error("--write-default cannot be combined with a subcommand")
        try:
            written = write_default_yaml(Path.cwd())
            print(json.dumps({"written": str(written)}, ensure_ascii=True, indent=2))
            return 0
        except (OSError, ValueError) as exc:
            print(f"SlotRun: {exc}", file=sys.stderr)
            return 2
    if args.command is None:
        parser.error("one of --write-default or a subcommand is required")
    if args.command == "run":
        return run_experiment(args.experiment, cwd=Path.cwd(), dry_run=args.dry_run)
    try:
        if args.command == "init":
            result = {"initialized": str(init_project(args.directory))}
        elif args.command == "inspect":
            result = inspect_record(args.run_dir)
        else:
            result = list_status(args.runs_dir, reconcile=args.reconcile)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"SlotRun: {exc}", file=sys.stderr)
        return 2
