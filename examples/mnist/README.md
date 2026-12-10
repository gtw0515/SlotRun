# MNIST Example

This example trains a small NumPy MNIST classifier using SlotRun's recommended directory layout (`experiments/`, `src/slots/`, `resource/`, `runs/`).

## Run

```bash
slotrun run experiments/main.yaml
slotrun run experiments/ablation/linear_adam.yaml
slotrun run experiments/ablation/mlp_sgd.yaml
```

Inspect status or a single run:

```bash
slotrun status --runs-dir runs
slotrun inspect runs/<run_id>
```

## Outputs

- `runs/<config>__<YYYYMMDD-HHMM>-<6hex>/.slotrun/`: framework metadata (`record.json`, `config_chain/`, `config_resolved.yaml`, `config.json`, `command.json`, `logs/console.log`).
- `runs/<config>__<YYYYMMDD-HHMM>-<6hex>/metrics.json`: user-written metrics.
- `resource/model/runs/checkpoints/<run_id>/`: model checkpoints (`SLOTRUN_CKPT_DIR`).
