# SlotRun

[English](README.md) | 简体中文

SlotRun 运行一条本地实验命令，并为每次尝试保留一份独立记录：精确的 argv、工作目录、环境变量改动、控制台输出、退出码，以及项目目录的一个内容哈希。它面向消融实验管理：同一实验、同一源码哈希会被拒绝，除非显式传入 `--force`。

它运行于 Linux 和 WSL，需要 Python 3.11+、Git 和一个项目工作树。唯一的 Python 运行时依赖是 PyYAML。源码始终留在你的 Git 仓库里；SlotRun 只记录哈希，不保存副本。

## 安装与运行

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

命令在你调用 SlotRun 的目录下执行。示例中的 `params` 会写进运行的静态 `config.json`；只有你的项目读取它们、或 launcher 把它们传进去时，它们才会成为训练参数。要让输出写入本次运行目录，可在脚本中读取 `SLOTRUN_RUN_DIR` 和 `SLOTRUN_CKPT_DIR`，或通过 launcher 传入项目已有的输出参数。

一份配置文件对应一份实验产出。除非传入 `--force`，SlotRun 会拒绝同一文件的第二次运行：它会拦截完全相同的实验、源码哈希发生变化（如果这次变化是 bug 修复，会建议用 `--overwrite RUN_ID`）、配置被就地修改（会建议新建配置文件），以及两者同时变化。不同的配置文件属于不同实验，可以正常启动。

## 源码哈希

SlotRun 对项目目录中 Git 会跟踪的每个文件，按项目相对路径与内容计算哈希。`.gitignore` 规则生效，因此输出、数据和权重应写进那里。运行集合与 `.git` 始终排除。路径均相对于项目根，所以位于不同绝对位置的相同文件树会得到相同哈希。

大于 10 MiB 的文件、符号链接和子模块目录不参与哈希，并在启动前以警告形式报告。实验文件本身被排除，因为它的解析后内容已经属于配置身份的一部分。

`record.json` 保存 `source_files`（参与哈希的相对路径）和 `source_skipped`（每个被跳过条目的路径与原因）。它不保存文件内容、归档或补丁：恢复源码是 Git 的职责。

## 选择 Python 入口

把真实可调用对象放在 `slots/<category>/<variant>.py` 中并导出为 `entry`，在实验的 `slots` 下声明变体及其参数。

```python
from slotrun import slot_params, use_slot

build_prompt = use_slot("prompt")
prompt = build_prompt(sample, **slot_params("prompt"))
```

参考[普通 Python 示例](examples/plain)（launcher 把输出参数传给一个零依赖导入的脚本）、[插槽示例](examples/slots)（两个可切换的实现），以及 [MNIST 示例](examples/mnist)（一个带模型与优化器消融的 NumPy 训练项目）。把示例文件复制进一个 Git 工作树，在副本中运行 `slotrun run experiment.yaml`。

## 查看与比较

```bash
slotrun status --runs-dir runs
slotrun inspect runs/RUN_ID
slotrun compare runs/FIRST_ID runs/SECOND_ID --format markdown
```

精确行为请阅读[配置](docs/configuration.zh-CN.md)与[运行记录与恢复](docs/records.zh-CN.md)。
