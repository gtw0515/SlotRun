# Run records and recovery

English | [简体中文](records.zh-CN.md)

Every run has a unique UTC-based ID in its collection. A run directory contains:

| File | Content |
| --- | --- |
| `record.json` | Status, the configuration file it belongs to, identity, source, the hashed and skipped paths, process identity, exit result, and drift checks. |
| `config_original.*` | Original experiment bytes. |
| `config_frozen.json` | Resolved experiment saved at launch. |
| `config.json` | Static runtime context for the child, including selected slots and input copies. |
| `inputs/` | Original bytes of separately frozen configuration inputs. |
| `command.json`, `replay.sh` | Actual argv, cwd, environment changes, and the equivalent debugging command. |
| `logs/console.log`, `checkpoints/` | Merged console bytes and the per-run checkpoint directory. |
| `metrics.json` | Application metrics, when written to the default path. |

SlotRun does not store source code. `record.json` holds one `source_sha256` over the project files Git would track, computed with `.gitignore` applied and with large files, symbolic links, and submodules left out and reported. It also lists the relative paths that entered the hash (`source_files`) and every skipped path with its reason (`source_skipped`). To recover or move source, use Git.

A run goes from `preparing` to `running`, then `completed`, `failed`, or `interrupted`. `completed` requires a clean child exit and successful log handling. SlotRun forwards SIGINT, SIGTERM, and SIGHUP to the managed Linux process group. If the controller is killed before it can update the record, `slotrun status --runs-dir runs --reconcile` can mark that run `lost` and report still-live known descendants. This repair does not signal processes. Programs that leave the managed group fall outside group cleanup.

Run exit code 2 reports a SlotRun error and 3 reports an identity conflict within one configuration file when SlotRun blocks launch: an identical experiment, a changed source, a changed configuration, or both. A launched process can independently return those same codes. Use the diagnostic or the recorded status and exit result to distinguish them. A signal exit is expressed as 128 plus the signal number.

`slotrun inspect`, `slotrun status` without `--reconcile`, and `slotrun compare` are read-only. The running child may still write its own logs and metrics; SlotRun itself does not. Comparison expands nested keys with JSON Pointer escaping, for example the key `a/b` appears as `a~1b`. The terminal and Markdown render missing values as `<missing>` and JSON null as `null`. CSV uses an empty cell for a missing value and `null` for null. Identical present parameters are hidden when comparing multiple records. Metric rows include the union of metrics present in any record.

## Replay

`replay.sh` prints argv, the working directory, and recorded environment changes. `replay.sh --execute` uses the original SlotRun interpreter to pass the exact arguments and environment to the child, using the original cwd and output paths. It reads the static `config.json`, so it does not depend on a live controller. For a fresh directory, use `slotrun run EXPERIMENT --force`.

The replay command depends on the installed interpreter, dependencies, and unrecorded inherited environment. It does not recreate source files; check out the matching Git commit first.

## Sources and overwrite

An explicit `source.run` references a completed upstream record in the current collection. Its `artifact` identifies a file or directory within that record. A different collection or external checkpoint uses `source.path`, which has no managed upstream record. Each downstream run records the selected fingerprint. A run detects changes according to the fingerprint strength and marks them as provenance drift.

A run also checks after exit whether the project source hash, the experiment file, declared inputs, or the upstream artifact changed. The result is recorded in `drift`.

`slotrun run EXPERIMENT --overwrite RUN_ID` requires the same configuration identity and an inactive target within the collection. Because the configuration file's location is part of that identity, overwrite only targets runs started from the same file with an unchanged configuration. Records with downstream references are protected even when those downstream runs failed. The collection's `overwrites.jsonl` retains the original metadata and the replacement ID. If a controller stops partway through an overwrite, `status --reconcile` repairs the interrupted transaction.
