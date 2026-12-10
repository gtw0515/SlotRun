# MNIST example

English | [简体中文](README.zh-CN.md)

A small NumPy training project to try SlotRun on a real training command. It has two
slot categories — `model` (`mlp`, `linear`) and `optimizer` (`sgd`, `adam`) — so an
ablation is a one-line change in an experiment file.

## Setup

Copy the directory out of this repository so the example is a project of its own: its
MNIST data, run outputs, and Git history then stay out of the SlotRun checkout.

```bash
cp -r examples/mnist ~/mnist-runs
cd ~/mnist-runs
python -m pip install -r requirements.txt
git init -q
```

SlotRun only needs the directory to be a Git work tree; `git init` is enough, and
neither a commit nor `git add` is required. It hashes the tracked files under the
project directory plus any untracked files that `.gitignore` does not exclude. The
hash is scoped to the project directory: running this example in place would hash
`examples/mnist` itself, not the whole SlotRun repository — though `data/` and `runs/`
would then live inside the SlotRun checkout.

Install NumPy into the same interpreter that has SlotRun: `slots/launcher/local.py` starts
`train.py` with that interpreter.

## First run

```bash
slotrun run mlp_adam.yaml --dry-run
slotrun run mlp_adam.yaml
```

The first real run downloads about 11 MB of MNIST files into `data/mnist/`, then trains
for three epochs on the CPU, roughly half a minute. The download is cached, so later
runs start training immediately. `data/` and `runs/` are gitignored: downloaded data
and run outputs must not enter the source hash.

Each run directory contains:

| File | Content |
| --- | --- |
| `logs/console.log` | One line per epoch: training loss and test accuracy. |
| `metrics.json` | Final test accuracy, loss, epochs, selected variants, and the per-epoch history. |
| `checkpoints/model.npz` | The trained weights. |
| `record.json` | Status, identity hashes, the files that entered the source hash, and drift checks. |

```bash
slotrun status --runs-dir runs
slotrun inspect runs/RUN_ID
```

`mlp_adam.yaml` and `mlp_sgd.yaml` reach about 0.97 test accuracy; the `linear` model
reaches about 0.92.

## Ablations

Each experiment file is one experiment. Run all three, then compare them:

```bash
slotrun run mlp_sgd.yaml
slotrun run linear_adam.yaml
slotrun compare runs/FIRST_ID runs/SECOND_ID runs/THIRD_ID --format markdown
```

`compare` shows the differing parameters, slot selections, and metrics side by side.

Adding an experiment file changes the source hash recorded by the other experiments:
every project file except the current experiment file enters the hash. Each
configuration is normally run once, so this only matters if you rerun an existing one
after adding a file; SlotRun then reports a source change, and `--force` starts a new
record.

## What SlotRun refuses, and why

Run `slotrun run mlp_adam.yaml` a second time. SlotRun exits 3 and reports a duplicate
matching the first run; `--force` starts a new record of the same experiment.

Edit `epochs` inside `mlp_adam.yaml` and run it again. SlotRun refuses and asks you to
create a new configuration file: one configuration file owns one experiment output.
Copy the file to `mlp_adam_e5.yaml`, change it there, and both experiments coexist.

Edit `train.py` — for example to fix a bug — and run the unchanged `mlp_adam.yaml`.
SlotRun refuses and prints the old run ID. If the change is a bug fix in code that
already has a run, `slotrun run mlp_adam.yaml --overwrite RUN_ID` replaces the wrong
result; otherwise create a new run with `--force`. `--overwrite` requires that the
configuration itself is unchanged, which it is here.

## Where the pieces are

- `train.py` reads the static run context from `SLOTRUN_CONFIG`, builds the selected
  model and optimizer with `use_slot` and `slot_params`, and writes `metrics.json` to
  `SLOTRUN_RUN_DIR` and weights to `SLOTRUN_CKPT_DIR`.
- `slots/launcher/local.py` starts `train.py` with the interpreter that runs SlotRun, so
  the experiment files need no `command` and no `python` on `PATH`.
- `slots/model/*.py` and `slots/optimizer/*.py` export `entry`; each is a small class
  with `forward`/`backward` or `step`.
- `mnist_data.py` downloads and parses the IDX files. It uses only the standard library
  and NumPy.
- `*.yaml` files are the experiments. Global `params` hold the seed, epochs, batch size,
  and data directory; slot `params` hold the model and optimizer settings.
