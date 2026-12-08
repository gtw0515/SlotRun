"""Prepare, run, and record one experiment."""
import hashlib
import json
import os
import signal
import sys
import traceback
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .config import frozen_config, load_config
from .disk import write_bytes_atomic, write_json_atomic
from .identity import (build_identity, experiment_location, freeze_inputs,
                       frozen_input_locations, inspect_inputs, resolve_source)
from .launch import resolve_launch
from .maintenance import begin_overwrite, finish_overwrite, require_clean_transactions
from .process import capture_signals, process_identity, run_process
from .replay import write_replay
from .source import MAX_FILE_BYTES, git, hash_file, hash_source
from .store import (classify_run, collection_lock, collection_path, create_preparing, new_run_id,
                    read_records, timestamp, update_record)


def _context(config, run_dir, source, frozen, inputs, *, dry_run):
    return {
        "schema_version": 1,
        "project_root": str(config["project_root"]),
        "cwd": str(config["invocation_cwd"]),
        "run_dir": str(run_dir),
        "checkpoint_dir": str(run_dir / "checkpoints"),
        "config_path": str(run_dir / "config.json"),
        "slots_dir": str(config["slots_dir"]),
        "slots": config["slots"],
        "params": config["params"],
        "source": source,
        "experiment": frozen,
        "inputs": inputs,
        "dry_run": dry_run,
    }


def _warn(skipped):
    for item in skipped:
        if item["reason"] == "large":
            print(f"warning: skipped large file {item['path']!r} ({item['size']} bytes; "
                  f"limit {MAX_FILE_BYTES}). Add it to .gitignore or move it out of the project.",
                  file=sys.stderr)
        elif item["reason"] == "symlink":
            print(f"warning: skipped symbolic link {item['path']!r}; its target is not hashed.",
                  file=sys.stderr)
        elif item["reason"] == "submodule":
            print(f"warning: skipped submodule directory {item['path']!r}; "
                  "its contents are not hashed.", file=sys.stderr)
        else:
            print(f"warning: skipped unsupported file {item['path']!r}.", file=sys.stderr)


def _show_conflict(verdict, experiment_file):
    old = verdict["matches"][-1]
    state = f"{old['run_id']} ({old['status']})"
    name = experiment_file.get("relative") or experiment_file.get("absolute")
    if verdict["kind"] == "duplicate":
        print(f"Duplicate experiment matches {state}. Use --force to start a new run.",
              file=sys.stderr)
    elif verdict["kind"] == "config_changed":
        print(f"Configuration file {name!r} changed since {state}. Create a new "
              "configuration file instead of editing this one; use --force only if you "
              "intend to rerun the same output.", file=sys.stderr)
    elif verdict["kind"] == "source_changed":
        print(f"Source changed since {state} for {name!r}. If the change is a bug fix, "
              f"use --overwrite {old['run_id']} to replace the wrong result; otherwise "
              "start a new run with --force.", file=sys.stderr)
    else:
        print(f"Configuration file {name!r} and its source both changed since {state}. "
              "Create a new configuration file, or use --force to start a new run. "
              "--overwrite requires an unchanged configuration.", file=sys.stderr)


def _versions(config):
    try:
        release = version("slotrun")
    except PackageNotFoundError:
        release = "source"
    return {"slotrun": release, "python": sys.version.split()[0],
            "git": git(config["project_root"], "--version").decode().strip()}


def _drift(config, tree, inputs, source):
    warnings = {}
    try:
        warnings["source_tree_changed"] = hash_source(config)["sha256"] != tree["sha256"]
    except (OSError, ValueError, RuntimeError) as exc:
        warnings["source_tree_error"] = str(exc)
    try:
        before = hashlib.sha256(config["original_bytes"]).hexdigest()
        warnings["experiment_file_changed"] = hash_file(config["source_path"]) != before
    except (OSError, ValueError) as exc:
        warnings["experiment_file_error"] = str(exc)
    try:
        warnings["inputs_changed"] = inspect_inputs(config) != inputs
    except (OSError, ValueError, RuntimeError) as exc:
        warnings["inputs_error"] = str(exc)
    try:
        changed = resolve_source(config) != source
    except (OSError, ValueError, RuntimeError) as exc:
        changed = True
        warnings["provenance_error"] = str(exc)
    return warnings, changed


class _Interrupted(Exception):
    pass


def _check_signal(received):
    if received:
        raise _Interrupted(f"Interrupted by {signal.Signals(received[0]).name}")


def run_experiment(path: Path, *, cwd: Path, dry_run=False, force=False, overwrite=None):
    with capture_signals() as received:
        return _execute(path, cwd, dry_run, force, overwrite, received)


def _execute(path, cwd, dry_run, force, overwrite, received):
    run_dir = None
    try:
        if (dry_run and (force or overwrite is not None)) or (force and overwrite is not None):
            raise ValueError("--dry-run, --force and --overwrite cannot be combined")
        config = load_config(path, cwd=cwd)
        collection = collection_path(config["runs_dir"])
        tree = hash_source(config)
        inputs = inspect_inputs(config)
        captured = {key: os.environ.get(key) for key in config["capture_env"]}
        _check_signal(received)
        _warn(tree["skipped"])
        frozen = frozen_config(config)
        if dry_run:
            source = resolve_source(config)
            identity = build_identity(config, tree, inputs, source, captured)
            context = _context(config, collection / "<dry-run>", source, frozen,
                               frozen_input_locations(inputs), dry_run=True)
            launch = resolve_launch(config, context)
            _check_signal(received)
            print(json.dumps({"dry_run": True, "config": frozen, "identity": identity,
                              "tree": {key: tree[key] for key in
                                       ("sha256", "file_count", "total_bytes", "files", "skipped")},
                              "launch": launch, "runtime_context": context,
                              "provenance": source, "inputs": inputs},
                             indent=2, ensure_ascii=True))
            return 0

        with collection_lock(collection):
            _check_signal(received)
            require_clean_transactions(collection)
            source = resolve_source(config)
            identity = build_identity(config, tree, inputs, source, captured)
            transaction = None
            identifier = None
            if overwrite is not None:
                if source and source["source_run_id"] == overwrite:
                    raise ValueError("Cannot overwrite the source of the replacement")
                identifier = new_run_id()
                transaction = begin_overwrite(collection, overwrite, identity, identifier)
            elif not force:
                verdict = classify_run(read_records(collection), identity,
                                       experiment_location(config))
                if verdict["kind"] != "new":
                    _show_conflict(verdict, experiment_location(config))
                    return 3
            run_dir = create_preparing(config, identity, source, process_identity(os.getpid()),
                                       run_id=identifier, transaction=transaction,
                                       source_files=tree["files"],
                                       source_skipped=tree["skipped"],
                                       experiment_file=experiment_location(config))
            if transaction:
                finish_overwrite(collection, transaction)
            print(f"Run {run_dir}", file=sys.stderr)
            _check_signal(received)
            versions = _versions(config)
            update_record(run_dir, metrics=config["metrics"], versions=versions)
            for name in ("checkpoints", "logs"):
                (run_dir / name).mkdir()
            write_bytes_atomic(run_dir / ("config_original" + config["source_path"].suffix.lower()),
                               config["original_bytes"])
            write_json_atomic(run_dir / "config_frozen.json", frozen)
            frozen_inputs = freeze_inputs(inputs, run_dir)
            _check_signal(received)
            if (hash_file(config["source_path"]) != hashlib.sha256(config["original_bytes"]).hexdigest()
                    or inspect_inputs(config) != inputs):
                raise ValueError("Experiment configuration or inputs changed during preparation")
            context = _context(config, run_dir, source, frozen, frozen_inputs, dry_run=False)
            write_json_atomic(run_dir / "config.json", context)
            launch = resolve_launch(config, context)
            runtime_env = {"SLOTRUN_CONFIG": context["config_path"],
                           "SLOTRUN_RUN_DIR": str(run_dir),
                           "SLOTRUN_CKPT_DIR": context["checkpoint_dir"]}
            write_json_atomic(run_dir / "command.json", {"schema_version": 1, **launch,
                              "runtime_env": runtime_env, "captured_env": captured,
                              "versions": versions})
            write_replay(run_dir, launch, runtime_env, captured)

        def on_start(child):
            update_record(run_dir, status="running", child=child, started_at=timestamp())

        result = run_process(launch, runtime_env=runtime_env, log_path=run_dir / "logs" / "console.log",
                             grace_seconds=config["process"]["grace_seconds"], on_start=on_start,
                             interruptions=received)
        drift, provenance = _drift(config, tree, inputs, source)
        if received:
            result.update(signal=received[0], interrupted=True)
        returncode = result["returncode"]
        signal_number = result["signal"] or (-returncode if returncode is not None and returncode < 0 else None)
        exit_code = 128 + signal_number if signal_number else returncode
        if result["interrupted"]:
            status = "interrupted"
        elif exit_code == 0 and result["error"] is None:
            status = "completed"
        else:
            status = "failed"
        error = result["error"]
        if error and not result["interrupted"]:
            exit_code = 2
            print(f"SlotRun: {error}", file=sys.stderr)
        update_record(run_dir, status=status, exit_code=exit_code, ended_at=timestamp(), error=error,
                      process_result=result, drift=drift, provenance_changed=provenance)
        return exit_code
    except (Exception, KeyboardInterrupt) as exc:
        interrupted = isinstance(exc, (_Interrupted, KeyboardInterrupt))
        code = 128 + (received[0] if received else signal.SIGINT) if interrupted else 2
        error = "".join(traceback.format_exception(exc)).strip()
        if run_dir is not None:
            try:
                update_record(run_dir, status="interrupted" if interrupted else "failed",
                              ended_at=timestamp(), exit_code=code, error=error)
            except Exception as record_error:
                print(f"SlotRun could not update {run_dir}: {record_error}", file=sys.stderr)
        print(f"SlotRun: {error}", file=sys.stderr)
        return code

