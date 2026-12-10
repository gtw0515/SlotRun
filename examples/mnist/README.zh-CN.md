# MNIST 示例

[English](README.md) | 简体中文

一个小型 NumPy 训练项目，用于在真实训练命令上试用 SlotRun。它有两个插槽类别——`model`（`mlp`、`linear`）和 `optimizer`（`sgd`、`adam`）——因此一次消融只需在实验文件里改一行。

## 准备

先把目录复制出本仓库，让示例成为独立项目：它的 MNIST 数据、运行产物和 Git 历史都不会落在 SlotRun 仓库里。

```bash
cp -r examples/mnist ~/mnist-runs
cd ~/mnist-runs
python -m pip install -r requirements.txt
git init -q
```

SlotRun 只要求该目录是 Git 工作树，`git init` 就够了，无需提交，也无需 `git add`。它会哈希项目目录下所有被 Git 跟踪的文件，以及未被 `.gitignore` 排除的未跟踪文件。哈希范围仅限项目目录：原地运行本示例时哈希的是 `examples/mnist` 本身，而不是整个 SlotRun 仓库，但 `data/` 与 `runs/` 会留在 SlotRun 仓库内。

把 NumPy 安装到与 SlotRun 相同的解释器：`slots/launcher/local.py` 用该解释器启动 `train.py`。

## 首次运行

```bash
slotrun run mlp_adam.yaml --dry-run
slotrun run mlp_adam.yaml
```

第一次真实运行会下载约 11 MB 的 MNIST 文件到 `data/mnist/`，然后在 CPU 上训练三个 epoch，大约半分钟。下载会被缓存，之后的运行直接开始训练。`data/` 与 `runs/` 已被 gitignore：下载的数据和运行产物不能进入源码哈希。

每个运行目录包含：

| 文件 | 内容 |
| --- | --- |
| `logs/console.log` | 每个 epoch 一行：训练损失与测试准确率。 |
| `metrics.json` | 最终测试准确率、损失、epoch 数、选中的变体，以及逐 epoch 历史。 |
| `checkpoints/model.npz` | 训练好的权重。 |
| `record.json` | 状态、身份哈希、进入源码哈希的文件，以及漂移检查。 |

```bash
slotrun status --runs-dir runs
slotrun inspect runs/RUN_ID
```

`mlp_adam.yaml` 和 `mlp_sgd.yaml` 约达到 0.97 测试准确率；`linear` 模型约 0.92。

## 消融

每个实验文件就是一个实验。运行全部三个，然后比较：

```bash
slotrun run mlp_sgd.yaml
slotrun run linear_adam.yaml
slotrun compare runs/FIRST_ID runs/SECOND_ID runs/THIRD_ID --format markdown
```

`compare` 会并排显示不同的参数、插槽选择和指标。

新增实验文件会改变其它实验记录的源码哈希：除当前实验文件外，项目中的每个文件都会进入哈希。每个配置通常只运行一次，所以这只有在新增文件后又重跑已有配置时才有影响；此时 SlotRun 会报告源码变化，`--force` 会启动一条新记录。

## SlotRun 会拒绝什么，以及为什么

再次运行 `slotrun run mlp_adam.yaml`。SlotRun 以退出码 3 结束，并报告与第一次运行匹配的重复；`--force` 会为同一实验启动一条新记录。

修改 `mlp_adam.yaml` 里的 `epochs` 再运行。SlotRun 拒绝并要求你新建配置文件：一份配置文件对应一份实验产出。把文件复制为 `mlp_adam_e5.yaml`，在那里修改，两个实验即可共存。

修改 `train.py`——例如修复一个 bug——然后运行未改动的 `mlp_adam.yaml`。SlotRun 拒绝并打印旧运行 ID。如果这是对已有运行代码的 bug 修复，`slotrun run mlp_adam.yaml --overwrite RUN_ID` 会替换错误结果；否则用 `--force` 创建新运行。`--overwrite` 要求配置本身未变，这里满足这一点。

## 各部分在哪里

- `train.py` 从 `SLOTRUN_CONFIG` 读取静态运行上下文，用 `use_slot` 和 `slot_params` 构建选中的模型与优化器，并把 `metrics.json` 写到 `SLOTRUN_RUN_DIR`、把权重写到 `SLOTRUN_CKPT_DIR`。
- `slots/launcher/local.py` 用运行 SlotRun 的解释器启动 `train.py`，因此实验文件不需要 `command`，也不要求 `python` 在 `PATH` 上。
- `slots/model/*.py` 与 `slots/optimizer/*.py` 导出 `entry`；每个都是带 `forward`/`backward` 或 `step` 的小类。
- `mnist_data.py` 下载并解析 IDX 文件。它只使用标准库和 NumPy。
- `*.yaml` 文件是实验。全局 `params` 保存 seed、epochs、batch size 和数据目录；插槽 `params` 保存模型与优化器设置。
