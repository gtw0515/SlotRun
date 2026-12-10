# MNIST 示例

本示例使用 SlotRun 推荐目录结构（`experiments/`、`src/slots/`、`resource/`、`runs/`）训练一个纯 NumPy 的 MNIST 分类器。

## 运行

```bash
slotrun run experiments/main.yaml
slotrun run experiments/ablation/linear_adam.yaml
slotrun run experiments/ablation/mlp_sgd.yaml
```

查看状态或单次运行详情：

```bash
slotrun status --runs-dir runs
slotrun inspect runs/<run_id>
```

## 产物布局

- `runs/<config>__<YYYYMMDD-HHMM>-<6hex>/.slotrun/`：框架元数据（`record.json`、`config_chain/`、`config_resolved.yaml`、`config.json`、`command.json`、`logs/console.log`）。
- `runs/<config>__<YYYYMMDD-HHMM>-<6hex>/metrics.json`：训练脚本输出指标。
- `resource/model/runs/checkpoints/<run_id>/`：模型权重目录（`SLOTRUN_CKPT_DIR`）。
