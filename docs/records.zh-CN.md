# 运行记录与恢复

[English](records.md) | 简体中文

每次运行在集合中有一个唯一的、基于 UTC 的 ID。运行目录包含：

| 文件 | 内容 |
| --- | --- |
| `record.json` | 状态、所属配置文件、身份、源码、参与哈希与跳过的路径、进程身份、退出结果和漂移检查。 |
| `config_original.*` | 原始实验字节。 |
| `config_frozen.json` | 启动时保存的解析后实验。 |
| `config.json` | 给子进程的静态运行时上下文，包括选中的插槽和输入副本。 |
| `inputs/` | 单独冻结的配置输入的原始字节。 |
| `command.json`, `replay.sh` | 实际 argv、cwd、环境改动，以及等效的调试命令。 |
| `logs/console.log`, `checkpoints/` | 合并后的控制台字节和本次运行的检查点目录。 |
| `metrics.json` | 应用指标，写入默认路径时存在。 |

SlotRun 不保存源码。`record.json` 保存一个 `source_sha256`，覆盖 Git 会跟踪的项目文件，计算时应用 `.gitignore`，并排除大文件、符号链接和子模块且予以报告。它还列出参与哈希的相对路径（`source_files`）以及每个被跳过路径及其原因（`source_skipped`）。要恢复或移动源码，请使用 Git。

一次运行从 `preparing` 进入 `running`，然后进入 `completed`、`failed` 或 `interrupted`。`completed` 要求子进程干净退出且日志处理成功。SlotRun 把 SIGINT、SIGTERM 和 SIGHUP 转发给受管理的 Linux 进程组。如果控制器在更新记录之前被杀，`slotrun status --runs-dir runs --reconcile` 可以把该运行标记为 `lost`，并报告仍存活的已知后代。这种修复不会向进程发信号。离开受管进程组的程序不在组清理保证范围内。

运行退出码 2 表示 SlotRun 错误，3 表示同一配置文件内的身份冲突导致 SlotRun 阻止启动：完全相同的实验、源码变化、配置变化，或两者都变。被启动的进程也可能独立返回相同的退出码。用诊断信息或记录的状态与退出结果来区分。信号退出表示为 128 加信号编号。

`slotrun inspect`、不带 `--reconcile` 的 `slotrun status` 以及 `slotrun compare` 都是只读的。运行中的子进程仍可能写自己的日志和指标；SlotRun 本身不写。比较会展开嵌套键并使用 JSON Pointer 转义，例如键 `a/b` 显示为 `a~1b`。终端和 Markdown 把缺失值渲染为 `<missing>`，把 JSON null 渲染为 `null`。CSV 对缺失值使用空单元格，对 null 使用 `null`。比较多条记录时，所有记录都存在且相等的参数会被隐藏。指标行包含任一记录中出现的指标的并集。

## 重放

`replay.sh` 打印 argv、工作目录和记录的环境改动。`replay.sh --execute` 使用原始的 SlotRun 解释器，把精确的参数和环境传给子进程，使用原 cwd 和输出路径。它读取静态 `config.json`，因此不依赖存活的控制器。要使用新目录，请用 `slotrun run EXPERIMENT --force`。

重放命令依赖已安装的解释器、依赖以及未记录的环境继承。它不会重建源码文件；请先检出匹配的 Git 提交。

## 来源与覆盖

显式 `source.run` 引用当前集合中一个已完成的运行记录。它的 `artifact` 标识该记录内的一个文件或目录。另一个集合或外部检查点使用 `source.path`，它没有受管理的上游记录。每个下游运行记录所选指纹。运行会根据指纹强度检测变化，并标记为来源漂移。

运行还会在退出后检查项目源码哈希、实验文件、声明的输入或上游产物是否变化。结果记录在 `drift` 中。

`slotrun run EXPERIMENT --overwrite RUN_ID` 要求相同的配置身份，且目标在集合内处于非活动状态。由于配置文件的位置属于该身份，覆盖只能针对由同一文件启动、且配置未变的运行。带下游引用的记录受到保护，即使那些下游运行失败。集合的 `overwrites.jsonl` 保留原始元数据和替换 ID。如果控制器在覆盖过程中停止，`status --reconcile` 会修复被中断的事务。
