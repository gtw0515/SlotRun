# SlotRun

English | [简体中文](README.zh-CN.md)

SlotRun runs one local experiment command and keeps an independent record for every attempt: the exact argv, working directory, environment changes, console output, exit code, and one content hash of the project directory. It is built for managing ablations: the same experiment with the same source hash is refused unless you pass `--force`.

It runs on Linux and WSL with Python 3.11+, Git, and a project work tree. Its only Python runtime dependency is PyYAML. Source code stays in your Git repository; SlotRun records a hash, not a copy.

## Install and run

```bash
python -m pip install /path/to/SlotRun
cd /path/to/your/project
slotrun run experiment.yaml --dry-run
slotrun run experiment.yaml
```

```yaml
version: 1
command: [python, train.py]
params:
  seed: 42
```

Commands execute from the directory where you invoke SlotRun. The example's `params` are available in the run's static `config.json`. They become training arguments only when your project reads them or a launcher passes them. To direct output to the run, read `SLOTRUN_RUN_DIR` and `SLOTRUN_CKPT_DIR` in your script, or use a launcher to pass its existing output arguments.

One configuration file owns one experiment output. SlotRun refuses a second run of the same file unless you pass `--force`: it blocks an identical experiment, a changed source hash (suggesting `--overwrite RUN_ID` when the change is a bug fix), a configuration edited in place (suggesting a new configuration file), and both at once. A different configuration file is a different experiment and starts normally.

## Source hash

SlotRun hashes the project-relative path and content of every file Git would track in the project directory. `.gitignore` rules apply, so put outputs, data, and weights there. The run collection and `.git` are always excluded. Paths are relative to the project root, so identical trees at different absolute locations produce the same hash.

Files larger than 10 MiB, symbolic links, and submodule directories are left out of the hash and reported as warnings before launch. The experiment file itself is excluded because its parsed content is already part of the configuration identity.

`record.json` stores `source_files` (the relative paths that entered the hash) and `source_skipped` (path and reason for each skipped entry). It stores no file contents, archive, or patch: recovering source code is Git's job.

## Select a Python entry

Place the real callable in `slots/<category>/<variant>.py` and export it as `entry`. Declare the variant and its arguments under `slots` in the experiment.

```python
from slotrun import slot_params, use_slot

build_prompt = use_slot("prompt")
prompt = build_prompt(sample, **slot_params("prompt"))
```

See [the plain Python example](examples/plain) for a launcher passing output arguments to a zero-import script, [the slot example](examples/slots) for two selectable implementations, and [the MNIST example](examples/mnist) for a NumPy training project with model and optimizer ablations. Copy the example files into a Git work tree and run `slotrun run experiment.yaml` from the copy.

## Inspect and compare

```bash
slotrun status --runs-dir runs
slotrun inspect runs/RUN_ID
slotrun compare runs/FIRST_ID runs/SECOND_ID --format markdown
```

Read [configuration](docs/configuration.md) and [records and recovery](docs/records.md) for exact behavior.
