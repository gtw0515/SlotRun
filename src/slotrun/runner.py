"""Prepare, run, and record one experiment."""
import hashlib
import json
import os
import signal
import sys
import traceback
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import yaml

from .config import frozen_config, load_config
from .disk import write_bytes_atomic, write_json_atomic
from .identity import freeze_inputs, frozen_input_locations, hash_file, inspect_inputs
from .launch import resolve_launch
from .process import capture_signals, process_identity, run_process
from .store import collection_lock, collection_path, create_preparing, timestamp, update_record


def _context(config, run_dir, checkpoint_dir, frozen, inputs, *, dry_run):
    meta = run_dir / ".slotrun"
    return {
        "schema_version": 1,
        "project_root": str(config["project_root"]),
        "cwd": str(config["invocation_cwd"]),
        "run_dir": str(run_dir),
        "checkpoint_dir": str(checkpoint_dir),
        "config_path": str(meta / "config.json"),
        "slots_dir": str(config["slots_dir"]),
        "slots": config["slots"],
        "params": config["params"],
        "experiment": frozen,
        "inputs": inputs,
        "dry_run": dry_run,
    }


def _versions():
    try:
        release = version("slotrun")
    except PackageNotFoundError:
        release = "source"
    return {"slotrun": release, "python": sys.version.split()[0]}


class _Interrupted(Exception):
    pass


def _check_signal(received):
    if received:
        raise _Interrupted(f"Interrupted by {signal.Signals(received[0]).name}")


def _archive_configs(meta, config):
    write_bytes_atomic(meta / ("config_original" + config["source_path"].suffix.lower()),
                       config["original_bytes"])
    chain_dir = meta / "config_chain"
    chain_dir.mkdir(exist_ok=True)
    chain_manifest = []
    for index, item in enumerate(config["config_chain"]):
        filename = f"{index:02d}_{item['path'].name}"
        write_bytes_atomic(chain_dir / filename, item["bytes"])
        chain_manifest.append({"path": str(item["path"]), "archived_path": f"config_chain/{filename}"})
    write_json_atomic(meta / "config_chain.json", chain_manifest)
    resolved_yaml = yaml.safe_dump(config["resolved_data"], sort_keys=False, allow_unicode=True)
    write_bytes_atomic(meta / "config_resolved.yaml", resolved_yaml.encode("utf-8"))


def run_experiment(path: Path, *, cwd: Path, dry_run=False):
    with capture_signals() as received:
        return _execute(path, cwd, dry_run, received)


def _execute(path, cwd, dry_run, received):
    run_dir = None
    try:
        config = load_config(path, cwd=cwd)
        collection = collection_path(config["runs_dir"])
        inputs = inspect_inputs(config)
        _check_signal(received)
        frozen = frozen_config(config)
        if dry_run:
            context = _context(config, collection / "<dry-run>",
                               config["checkpoints_dir"] / "<dry-run>",
                               frozen, frozen_input_locations(inputs), dry_run=True)
            launch = resolve_launch(config)
            _check_signal(received)
            print(json.dumps({"dry_run": True, "config": frozen,
                              "launch": launch, "runtime_context": context,
                              "inputs": inputs},
                             indent=2, ensure_ascii=True))
            return 0

        with collection_lock(collection):
            _check_signal(received)
            run_dir = create_preparing(config, process_identity(os.getpid()))
            meta = run_dir / ".slotrun"
            print(f"Run {run_dir}", file=sys.stderr)
            _check_signal(received)
            versions = _versions()
            checkpoint_dir = config["checkpoints_dir"] / run_dir.name
            checkpoint_dir.mkdir(parents=True, exist_ok=True)
            update_record(run_dir, versions=versions, checkpoint_dir=str(checkpoint_dir))
            (meta / "logs").mkdir()
            _archive_configs(meta, config)
            write_json_atomic(meta / "config_frozen.json", frozen)
            frozen_inputs = freeze_inputs(inputs, run_dir)
            _check_signal(received)
            if (hash_file(config["source_path"]) != hashlib.sha256(config["original_bytes"]).hexdigest()
                    or inspect_inputs(config) != inputs):
                raise ValueError("Experiment configuration or inputs changed during preparation")
            context = _context(config, run_dir, checkpoint_dir, frozen, frozen_inputs, dry_run=False)
            write_json_atomic(meta / "config.json", context)
            launch = resolve_launch(config)
            runtime_env = {"SLOTRUN_CONFIG": context["config_path"],
                           "SLOTRUN_RUN_DIR": str(run_dir),
                           "SLOTRUN_CKPT_DIR": context["checkpoint_dir"]}
            write_json_atomic(meta / "command.json", {"schema_version": 1, **launch,
                              "runtime_env": runtime_env, "versions": versions})

        def on_start(child):
            update_record(run_dir, status="running", child=child, started_at=timestamp())

        result = run_process(launch, runtime_env=runtime_env, log_path=meta / "logs" / "console.log",
                             grace_seconds=config["process"]["grace_seconds"], on_start=on_start,
                             interruptions=received)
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
                      process_result=result)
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
