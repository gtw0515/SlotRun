# SlotRun 0.3.1 验证

[English](validation.md) | 简体中文

在 WSL 的 Ubuntu 中验证，Python 3.14.4、Git 2.53.0，项目内虚拟环境位于 `.venv`。

```bash
python -m pip install -e '.[dev]'
python -m pytest -p no:cacheprovider -q tests
python -m build --no-isolation --outdir dist
```

最终测试套件通过 63 个测试。它在干净环境中用 wheel 运行两个独立示例，不依赖 torch 或任何训练项目源码在导入路径上；验证同一配置文件范围内对重复运行、源码变化、配置就地修改以及两者同时变化的拒绝；第二个配置文件作为新实验启动；force 与 overwrite；进程树关闭；SIGKILL 后的核对；非 UTF-8 输出与路径；源码漂移；大文件、符号链接和子模块跳过及警告；项目相对的哈希路径；以及全部三种比较格式。

MNIST 示例通过手工而非测试套件检查，因为它要下载数据并依赖 NumPy。复制到全新 Git 工作树后，`slotrun run mlp_adam.yaml` 把四个 IDX 文件下载到已被 gitignore 的 `data/mnist/`，在 CPU 上训练三个 epoch 约 17 秒，记录 0.966 测试准确率和 408 KB 检查点。同一文件第二次运行被作为重复拒绝；修改该文件中的 `epochs` 被作为配置变化拒绝；向 `train.py` 追加一行被作为源码变化拒绝并给出 `--overwrite` 提示，该覆盖用相同的 0.966 结果替换了记录并写入 `overwrites.jsonl`。`mlp_sgd.yaml` 与 `linear_adam.yaml` 作为独立实验启动（0.972 和 0.916），`compare` 显示了它们不同的插槽与指标。

本版本移除了源码归档、恢复以及 `snapshot:` 配置。记录保存一个覆盖 Git 会跟踪文件的哈希、参与其中的相对路径、每个被跳过路径及其原因，以及它所属的配置文件。源码恢复由 Git 负责。

分发包为 `dist/slotrun-0.3.1-py3-none-any.whl` 和 `dist/slotrun-0.3.1.tar.gz`。这些检查只在 Linux 上进行。Python 3.11–3.13 与分布式文件系统没有单独测试。
