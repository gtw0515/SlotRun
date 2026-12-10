# Recommended Project Structure

SlotRun follows **convention over configuration**. For new projects (and those created via `slotrun init`), the recommended layout is:

```text
my_project/
├── main.py
├── experiments/
│   ├── main.yaml
│   └── ablation/
│       └── lr_1e4.yaml
├── src/
│   └── slots/
├── resource/
│   ├── data/
│   ├── pretrained/
│   └── model/
│       └── runs/
│           └── checkpoints/
└── runs/
```

- `slots_dir` defaults to `src/slots`.
- `checkpoints_dir` defaults to `resource/model/runs/checkpoints` (`SLOTRUN_CKPT_DIR` points to `<checkpoints_dir>/<run_id>`).
- Framework metadata, full `default` dependency chains, resolved configs, and `logs/console.log` live inside `runs/<run_id>/.slotrun/`.
