# SlotRun 推荐项目结构

SlotRun 遵循**约定优于强制**：只要配置中声明了 `command`（以及需要用到的 `slots_dir`、`runs_dir` 等），任何目录布局都能运行。对于从零开始的新项目（或通过 `slotrun init` 初始化的项目），推荐采用以下结构：

```text
my_project/
├── main.py                              # 主入口脚本（根目录仅保留入口脚本）
├── experiments/                         # 实验配置目录（嵌套目录表示消融分组）
│   ├── main.yaml                        # 基线实验配置（也可再继承 _base.yaml 等不完整基线）
│   └── ablation/
│       └── lr_1e4.yaml                  # 消融配置（通过 default: ../main.yaml 继承）
├── src/                                 # 业务代码目录
│   ├── slots/                           # 默认插槽目录（slots_dir 默认值: src/slots）
│   │   ├── model/
│   │   └── optimizer/
│   └── ...                              # 其他模块（数据处理、训练循环等）
├── resource/                            # 静态数据与大体积模型权重（建议整体加入 .gitignore）
│   ├── data/                            # 静态数据集
│   ├── pretrained/                      # 预训练底座权重
│   └── checkpoints/                     # 默认 SLOTRUN_CKPT_DIR 输出根目录（按 <run_id>/ 分隔）
└── runs/                                # 实验运行记录根目录
    └── <config>__<YYYYMMDD-HHMM>-<6hex>/
        ├── .slotrun/                    # 框架元数据、配置链快照与 logs/console.log
        └── ...                          # 用户脚本写入 SLOTRUN_RUN_DIR 的其他产物
```

## 设计要点

1. **配置与继承**：`experiments/main.yaml` 等入口配置合并后必须完整可运行；子实验通过 `default: ../main.yaml` 单亲继承（父配置可省略 `command` 作为纯参数/环境基线），字典递归键级覆盖，列表与标量整体替换。
2. **权重与日志分离**：框架元数据与日志收在 `runs/<run_id>/.slotrun/`，大体积 Checkpoint 默认写入 `resource/checkpoints/<run_id>/`，避免在 `runs/` 下维护复杂的嵌套 `.gitignore`。
3. **插槽默认位置**：`slots_dir` 默认为 `src/slots`，保持业务代码与插槽代码统一归入 `src/`。
