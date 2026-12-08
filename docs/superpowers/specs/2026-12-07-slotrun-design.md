# SlotRun v0.1 独立包设计

> **2026-12-08 变更**：源码归档与恢复、`snapshot:` 配置已移除。现在每次运行只对项目目录（Git 跟踪 + 未忽略文件，遵循 `.gitignore`）计算一个内容哈希，路径一律相对项目根；超过 10 MiB 的文件、软链接、子模块跳过并告警。`record.json` 记录 `source_sha256`、实际参与哈希的相对路径 `source_files`、被跳过的路径及原因 `source_skipped`，以及所属配置文件 `experiment_file`；不生成 `source.tar.gz`、`source_manifest.json`、`git.json`、`git.patch`，不提供 `slotrun restore`。设计原则改为“一份配置文件对应一份实验产出”：判重只在同一配置文件内进行，完全重复、源码变化、配置就地修改、两者都变都会被拦截；配置变化提示新建配置文件，源码变化提示用 `--overwrite` 覆盖错误的实验产物（仅当配置未变时可用），其余情况需 `--force`。源码的保存与恢复由 Git 负责。以下正文保留为设计历史，§8–§10 中与归档、指纹、恢复相关的内容按此变更失效。

状态：用户已批准，已纳入“重复／代码变化默认不启动”和“归档过大仅 warning”两项批注。实施结果见[独立包验收](../../validation.md)。日期：2026-12-07。

## 1. 目标与开发顺序

SlotRun 是面向科研实验与论文复现的轻量 Python 包：原样启动命令，按目录加载算法变体，保存配置与源码，管理独立运行产物，提供只读比较。

开发顺序固定为：独立包设计 → 独立实现与验收 → 在 fitness_cloud_train_v3 上全面重构并验证。包的需求来自产品定义，不从该训练项目抽取业务框架。包内不得出现 KFE、LLaVA、项目专属阶段、模型类型或指标定义。

第一阶段交付可安装的包、CLI、最小 Python API、文档、普通 Python 示例与自动化验收；无需训练项目、GPU 或 torch 即可验证。第二阶段另行制定项目重构方案，不能以一个项目成功接入代替通用包验收。

## 2. 已由用户决定的约束

- Linux／WSL 是完整运行与验收平台，所有 dry-run 和测试均在此完成；首版不实现或调试 Windows 原生支持。
- 在调用者的当前工作目录运行，启动前归档源码；不切换到源码副本执行。
- 自包含源码快照：仅凭运行记录即可恢复纳入范围的源码，不依赖原 Git 仓库仍然存在。
- 插槽加载真实入口，参数显式传递；不自动绑定参数或包装调用。
- CLI 为主，只公开最小插槽 API；不提供分步创建、启动、结束运行的公共编排 SDK。
- 包完成之后，全面重新组织目标训练项目；项目适配代码不进入包。
- 重复实验或相同配置下的关注代码变化时，默认都不启动训练；用户可用 --force 显式新建运行。
- 提供归档大小检查；文件过大或归档总量过大时给出 warning，大小本身不阻止运行，也不静默丢弃文件。

## 3. 非目标与诚实边界

- 不管理模型、优化器、调度器、混合精度、训练随机性或分布式通信；包自身不导入 torch。
- 不提供 YAML 继承、通用插值、动态配置表达式、反射对象工厂或自动环境切换。
- 不部署数据库、常驻服务或 Web UI；不实现任务队列、集群调度和超参数搜索。
- 配置错误、缺失变体、入口错误和依赖错误直接失败，不猜测、不静默回退。需要记录失败时捕获异常，记录后保留原始异常链；业务执行不会因捕获而继续。
- 不以原需求的约 300 行作为硬指标。轻量指职责、依赖与公开接口小，不以省略恢复和并发逻辑换行数。
- 启动快照不等于执行隔离。运行中编辑文件可能影响后续导入；结束检查只发现最终仍存在的变化，不能识别修改后又恢复的全过程。
- 不宣称按位数值一致。保证不暗改计算参数、选卡和启动环境；底层硬件、库与算法的非确定性由项目负责。
- 原代码零修改可实现命令启动和日志归档；输出归档需要原程序接受输出路径参数，或读取 SlotRun 环境变量。包不会自动搬走任意位置的产物。
- 外层遭 SIGKILL/OOM 后不承诺立即清除全部后代进程；能够恢复状态并报告仍存活的已知进程。逃逸进程组的守护进程不在普通进程组清理保证内。

## 4. 路线选择

### 已选择：CLI 为主，最小插槽 API

生命周期由 CLI 统一完成。内部模块可独立测试，但不把内部记录、锁和进程控制函数作为稳定 SDK。用户仅在需要算法切换时导入 use_slot 和 slot_params。

### 未选择：SDK 为主，CLI 封装 SDK

允许用户编排每一个生命周期步骤，但会扩大稳定接口和状态组合，并要求处理漏掉结束记录等情况。当前目标不需要这份复杂度。

### 已选择的其他路线

- 当前目录执行而非快照目录执行：保持已有命令与调试路径；接受运行时源码变化的边界。
- 自包含归档而非仅 HEAD＋补丁：牺牲少量存储，换取不依赖原仓库的源码恢复。
- 真实入口＋显式参数而非自动绑定：保持普通 Python 调用语义和错误堆栈。

## 5. 随设计获批的补充决定

1. 首版使用 Python 3.11+，支持静态 YAML 和 JSON；除 YAML 解析依赖外优先标准库。不引入训练、配置框架或后台服务。
2. 运行项目需要可读取 HEAD 的普通 Git 工作树；无 Git 仓库或尚无提交时明确报错。包不会自动 git init、提交或修复仓库。
3. `run` 默认不交互：重复实验或相同配置下的关注代码变化时均不启动训练，返回非零并给出原因／差异及 --force 提示；`--force` 表示创建新记录，`--overwrite RUN_ID` 表示显式替换目标记录。
4. 默认源码候选为项目根目录内 Git 跟踪及未跟踪、未忽略的文件；提供显式快照范围和排除项，以及单文件／总量大小 warning，帮助发现误装入归档的数据与权重。
5. 配置路径相对调用时 cwd 解释；不隐式切换到配置文件目录。launcher 可显式指定 cwd，其他相对路径仍按各自明确的规则解析。
6. 单次运行只执行一个顶层命令。多阶段流程由项目脚本负责；独立训练、评估分别创建记录，不构建通用 DAG 引擎。
7. 完整冻结配置全部保存，但比较默认仅展开业务参数和插槽选择／参数，运行状态、代码版本和指标作为固定信息展示。
8. 首版的受管理血缘限定在同一 runs_dir 集合内，建立引用与覆盖共享集合锁。跨集合模型作为外部产物引用，保留路径和指纹，但不承诺阻止它被另一集合删除；不引入全局引用数据库。

## 6. 配置与路径契约

一个实验配置描述一次顶层命令。配置中的 `params` 是项目自有的静态 JSON 可表示数据，包不理解其业务含义。SlotRun 字段严格校验，未知字段和重复 YAML 键报错；不执行自定义 YAML 标签，拒绝循环结构及非 JSON 值。

示例，字段名称以本设计为准：

```yaml
version: 1
project_root: .
runs_dir: runs
command: [python, train.py]
slots_dir: slots
slots:
  prompt:
    variant: paper_v1
    params:
      include_time: true
params:
  seed: 42
  epochs: 3
snapshot:
  include: ["**"]
  exclude: ["data/**", "weights/**"]
  fingerprint: ["train.py", "src/**", "slots/**"]
inputs:
  configs: [configs/model.json]
  assets:
    - path: weights/model.bin
      fingerprint: metadata
metrics: metrics.json
```

规则：

- `project_root` 默认为调用 cwd，必须处于可用 Git 工作树内；快照范围不跨越该根目录。
- `runs_dir` 默认是 project_root/runs；`slots_dir` 默认是 project_root/slots。这两个字段相对 project_root 解析。
- `command` 是非空 argv 字符串列表，禁止隐式 shell；需要 shell 的用户显式写 `bash -c ...` 并承担其 shell 语义。
- 命令中的普通字符串不进行模板替换。输出目录需通过环境变量读取或项目 launcher 加入 argv。
- `command` 与 `slots.launcher` 恰好选一项。launcher 与普通插槽使用相同目录发现机制。
- `inputs.configs` 指向必须一起冻结的小型外部配置文件；解析为相对 project_root 的路径，归档原始字节并计入实验身份。项目可以通过静态 config.json 的冻结文件清单找到归档副本；包不自动改写原命令中的路径。
- 原实验文件及 inputs.configs 的实际路径始终记录。原地执行若继续读取这些原路径，同样存在运行期变化边界；结束时检查这些文件的哈希变化。
- `inputs.assets` 的 fingerprint 支持 `none`、`metadata`、`sha256`，默认 none。metadata 是路径、大小、mtime 的清单，不能声称为内容身份；sha256 才是完整内容指纹。
- inputs.configs 的内容摘要，以及 assets 的规范化路径、所选指纹方式和指纹结果参与判重。未做内容哈希的资产被原地替换可能无法可靠区分，记录中明确指纹强度。
- `metrics` 默认为 run_dir/metrics.json，只允许 run_dir 内的相对路径。
- `capture_env` 是环境变量名列表，默认空；`process.grace_seconds` 是非负秒数，默认 10。缺失的被捕获变量以明确的 unset 状态记录和重放，不等同空字符串。
- 主实验文件的语义内容冻结为 config_frozen.json，原文件字节另存。启动上下文写入 config.json，包括冻结配置、run 路径、cwd、槽目录和输入副本路径；不存在运行器连接或 IPC。
- 不完整保存继承环境中的全部变量，避免收集无关凭据。记录 launcher 显式设置的环境变量以及用户显式列入 `capture_env` 的继承变量；不得把密钥放进配置或 launcher 的静态环境设置中。
- 自由业务配置由项目读取 config.json 中的 params；不新增万能配置 API。已存在的脚本也可以继续接受自己的配置文件。

## 7. 插槽和 launcher

目录结构：`slots/<category>/<variant>.py`。category 和 variant 为简单 Python 标识符；不允许路径分隔符和任意文件路径。选择的路径必须解析在 slots_dir 内。

```python
# slots/prompt/paper_v1.py
def build_prompt(sample, *, include_time):
    ...

entry = build_prompt
```

```python
from slotrun import use_slot, slot_params

build_prompt = use_slot("prompt")
prompt = build_prompt(sample, **slot_params("prompt"))
```

- `use_slot(category)` 通过 SLOTRUN_CONFIG 读取静态 config.json，返回模块的真实 entry；entry 须为可调用对象，函数和类均可。
- `slot_params(category)` 返回该槽 params 的独立字典；缺省 params 为 `{}`。不注入全局 params，不修改参数，不预判算法签名。
- 缺少 SLOTRUN_CONFIG、类别、变体文件或 entry 均立即报错；模块内 import 错误保持原始异常。
- 支持变体中的包内相对导入，模块名与项目槽根路径关联，防止多个槽根在同一解释器中发生缓存冲突。真实代码文件名与行号保持不变；不生成代码，不自动修改 sys.path。
- 同一配置路径在进程内首次读取后保持固定；需要不同配置时使用新的进程。冻结文件在运行期间不应被修改。
- 实现可以使用普通 importlib 加载和内部缓存；具体缓存结构留给实现者，不能改变这些可见语义。

launcher 使用同样的 entry 导出约定，调用为 `entry(context, **slot_params)`。context 是普通只读映射，含 project_root、调用 cwd、run_dir、checkpoint_dir、config_path、业务 params、已解析的 source（无来源时为 null）及 dry_run 布尔标志。返回严格映射：`argv: list[str]`、`env: dict[str, str | null]`，可选 `cwd`。null 表示显式删除继承变量；返回的相对 cwd 按调用 cwd 解析，省略则使用调用 cwd。

launcher 只生成启动描述，不创建训练组件、启动子进程或写产物；它在 CPU 外层导入，因此项目必须保持它的依赖为 CPU 外壳依赖。SlotRun 不导入任何其他算法插槽来预检，因为这些变体可能依赖 torch。

外层默认继承环境，仅加入 SLOTRUN_CONFIG、SLOTRUN_RUN_DIR、SLOTRUN_CKPT_DIR；launcher 不得覆盖或删除这三个保留变量。CUDA_VISIBLE_DEVICES、OMP_NUM_THREADS、PYTHONPATH 等只有在 launcher 显式声明时才变更。不会自动设置随机种子或 PYTHONUNBUFFERED。

## 8. 运行记录与 CLI

公开命令：

```text
slotrun run EXPERIMENT [--dry-run] [--force | --overwrite RUN_ID]
slotrun inspect RUN_DIR
slotrun status --runs-dir DIR [--reconcile]
slotrun restore RUN_DIR --dest EMPTY_DIR
slotrun compare RUN_DIR... --format terminal|markdown|csv
```

run_id 使用 UTC 时间戳和随机后缀，不由实验名称决定唯一性。runs_dir 是一个记录集合；显式 overwrite ID 只在此次配置的集合内解析，比较和检查使用明确路径。

典型目录：

```text
runs/<run_id>/
  config_original.yaml       # JSON 输入则保留 JSON 后缀
  config_frozen.json
  config.json
  record.json
  command.json
  replay.sh
  source.tar.gz
  source_manifest.json
  git.json
  git.patch
  inputs/
  logs/console.log
  checkpoints/
  metrics.json
```

- record.json 含 schema_version、状态、时间、退出码、代码与配置身份、主机／进程身份、来源血缘、异常摘要和代码漂移检查结果。
- 状态为 preparing → running → completed / failed / interrupted；强杀后经核对转 lost。退出码 0 才是 completed；显式用户终止为 interrupted。
- 每次尝试有新 ID；冻结配置与启动快照一旦发布不重写。状态和日志可随生命周期更新，“不可变”不表示训练期间不能写文件。
- 先进行不产生记录的静态检查；持有集合锁后判重、分配记录、归档。创建 preparing 时即写入控制进程身份，之后的失败必须保留可检查的失败记录。
- 在快照确认完成、元数据落盘后才启动子进程；运行开始前以原子写更新进程身份。
- CLI 尽量返回顶层子进程退出码；信号终止采用 shell 惯例 128+信号编号，配置／判重／归档失败用文档化的非零工具退出码。
- dry-run 不创建记录、归档或运行训练，也不导入算法槽。展示有效配置、快照范围、指纹范围和启动描述。launcher 获得明确标记为 dry_run 的占位运行路径；输出标为示意计划，不能声称已分配真实 run_id；首版不允许 dry-run 与重跑标志同时使用。
- inspect 和默认 status 只读；`status --reconcile` 才修正失活记录。compare 永远只读，不触发 reconcile。
- command.json 保存最终 argv、实际 cwd、显式环境更改、已记录环境值和解释器／工具版本；replay.sh 采用安全 shell quoting，指向静态 config.json，不依赖外层存活。
- replay.sh 是直接调试子进程的入口，默认展示命令；必须显式 `--execute` 才执行，提示该直接命令复用原产物路径。正式重跑通过 slotrun run --force 创建新目录。手动复制命令同样复用原输出路径，不应声称会自动新建记录。
- 等效命令要求对应源码、外部资产和运行环境仍可用；没有捕获的继承环境变化可能改变行为，不能把源码快照解释为完整环境镜像。

## 9. 快照与恢复

快照必须包含纳入范围的实际文件字节，不只保存补丁。以 project_root 为边界，从 Git 跟踪和未跟踪、未忽略文件中按 include/exclude 选择。runs_dir 和 .git 始终排除；默认 exclude 为任意层级的 __pycache__、.pytest_cache、.mypy_cache、.ruff_cache、.venv、venv、node_modules 目录，以及项目根部的 data、datasets、weights、checkpoints 目录。用户显式提供 exclude 时替换默认列表，runs_dir／.git 的强制排除不变；有效规则完整保存到记录。glob 使用项目相对 POSIX 路径，`**` 递归匹配，目录模式表示其所有后代。

默认单文件 warning 阈值 10 MiB，总未压缩体积 warning 阈值 100 MiB，可通过 snapshot.warn_file_bytes、snapshot.warn_total_bytes 显式调整。严格大于阈值时输出 warning，包含过大文件的相对路径与大小、总量及阈值，建议调整范围或声明外部资产；不因大小返回失败、不等待确认、不要求 --force，仍完整归档所有选中文件。warning 在启动前给出并保存到运行记录，dry-run 同样检查并展示。忽略文件不会因修改阈值而自动纳入。磁盘满、读取失败等真实 I/O 错误仍直接失败，不能把不完整快照当成成功。

保存文件字节、相对路径、内容哈希和可执行位。拒绝指向 project_root 外的软链接；根内软链接保存链接本身，目标文件也必须纳入归档，否则报错。首版遇到选中的 Git 子模块时明确报错，要求用户将其作为外部依赖记录，或改成普通纳入的源码；不只记录 gitlink 却声称保存了其源码。

归档前后复核选中文件集合、内容与 Git 元数据，发现快照期间发生变化立即失败，让用户重新启动；哈希基于真正写入归档的字节。该检查尽量避免不一致，不承诺对并发编辑形成原子文件系统快照。开始训练前的短窗口仍遵守原地执行的边界。

git.json 保存 HEAD、仓库相对路径、Git 状态摘要；git.patch 保存相对 HEAD 的已跟踪变化（包含暂存和未暂存的最终工作区状态，支持二进制变化）。未跟踪文件由 source.tar.gz 完整覆盖。只读查询，不改索引、分支或工作树。

配置文件副本另行冻结，不因源码范围排除 YAML 而丢失。运行所引用的 launcher 文件、入口脚本以及其他项目依赖需要由用户纳入源码范围；可识别的 launcher 源文件必须被包含，否则拒绝启动。包不会假装能静态发现任意 Python import、shell 脚本或动态加载的全部依赖。

restore 校验归档与清单一致，只解包到不存在或空目录；拒绝路径穿越、绝对成员路径和逃逸链接，保留可执行位，不调用 Git。只恢复源码，不恢复数据／权重／解释器；输出缺失的外部依赖清单。

## 10. 实验身份、判重与覆盖

区分三个身份：

1. 完整快照身份：所有归档源码的路径、模式与内容，用于恢复核对。
2. 关注代码身份：snapshot.fingerprint 路径选择的源码集合；省略时使用所有归档源码。必须是归档范围的子集；空匹配报错。配置明确排除的目录不参与此身份。
3. 有效实验配置身份：规范化的用户配置、槽选择与参数、业务 params、命令／launcher、外部配置内容、资产声明、捕获的环境值及上游引用。

配置身份不含 run_id、时间、分配的输出路径、重跑标志、runs_dir、metrics 路径和归档大小 warning 阈值等管理字段。包含 project_root/cwd 的规范化逻辑位置、显式环境、源码／指纹范围及 slots_dir 的项目相对位置。范围规则改变应当作为配置变更，不能假装和旧实验完全一致。完整排除字段列表须集中实现并文档化，不接受任意业务字段的用户自定义忽略规则。

包不知道哪些业务参数仅是注释；params 内全部字段参与判重。同一 YAML 仅格式或键顺序不同不改变身份；inputs.configs 按原始字节指纹计算，格式变化也会改变身份。

- 相同配置＋相同关注代码：默认拒绝，无论旧记录成功、失败还是失活；提示状态及 `--force`。
- 相同配置＋不同关注代码：默认停止，列出新增／删除／改变的相对文件；`--force` 新建记录。差异依据已保存清单与当前快照比较，不依赖 Git 历史可用。
- 配置不同：正常新建记录。
- 完整快照不同、关注代码一致：视为关注范围内相同，保存差异原因；明确这是用户配置的范围，不等价于证明执行行为相同。
- force 始终追加记录，包括旧任务仍在运行时；这是显式重复运行意图。
- 判重与记录分配在 runs_dir 集合锁内完成，并将 preparing 纳入查重；不在训练全程持有集合锁。并发相同请求至多一个默认通过。
- 首版支持本机本地文件系统上的锁，不承诺跨主机 NFS 并发语义。

overwrite 是受限的破坏性操作：必须指定同一集合中的目标 ID，且有效配置身份相同；允许关注代码已变化。核对目标及其已知进程均不活跃；无法核对的其他主机记录拒绝覆盖。有同集合下游记录引用的目标拒绝覆盖，避免破坏受管理血缘。扫描包括 preparing、失败和失活的下游；只要记录仍存在，引用就有效。对目标的核对、引用检查和移动在集合锁内完成。

覆盖先持久保存目标元信息和请求原因到集合级 overwrites.jsonl，再将旧目录原子移动到集合内的受控回收区，创建新 ID 并记录 replaces_run_id。新记录发布成功后清理回收区；中途故障可由 reconcile 完成或报告。历史审计不被删除。首版 checkpoint 始终位于自身 run_dir 内，不删除任意外部资产。

## 11. Linux 进程生命周期与日志

- 顶层训练命令使用独立 session／进程组启动。记录 host 标识、Linux boot_id、PID、进程开始时间和 PGID，不能只凭 PID 判断归属。
- 捕获 SIGINT、SIGTERM、SIGHUP，向训练进程组转发；等待可配置宽限时间，默认 10 秒，再向该组发送 SIGKILL 并回收直接子进程。重复终止信号可缩短等待。
- 包退出前写入终态；子进程非零退出、启动失败、日志 I/O 失败分别记录。记录写入失败必须向 stderr 明确报告，并非静默成功。
- stdout 和 stderr 合并归档，保留实际输出字节；终端显示按字节转发，不强制训练子进程进入文本行缓冲。日志不提供 TTY 语义；交互式输入和依赖伪终端的程序不属于首版支持范围，stdin 使用 DEVNULL。
- 采用不会因后代持续持有管道而永久阻塞的读取机制；顶层进程退出后检查组内存活进程并清理，再限时排空日志、结束读取。退出成功但留下普通同组后代也要清理并记录。
- 启动和信号处理间的竞态、日志读线程／选择器收尾必须有测试。具体采用 selector 或线程留给实现者，但不得使用无限期阻塞的逐行读取作为唯一退出机制。
- reconcile 在同主机、同 boot_id 下结合开始时间核对进程。外层失活后记录为 lost，列出仍存活的已知进程，不自动杀死无法确认归属的 PID。跨主机或无法证明归属时显示 unknown，不假装已终止，也不允许覆盖。
- SIGKILL 后无法执行 finally；reconcile 是状态修复机制，不承诺还原没有落盘的终端尾部。

## 12. 血缘与指标比较

评估是普通独立运行，不引入专用评估引擎。可配置：

```yaml
source:
  run: runs/TRAIN_RUN_ID
  artifact: checkpoints/best.bin
  fingerprint: sha256
```

- source.run 相对 project_root，必须解析到此次 runs_dir 集合内的现有 SlotRun 记录；artifact 仅允许该记录目录内的路径。启动前要求上游 completed、目标存在。检查上游与发布含 source_run_id 的 preparing 记录在同一集合锁内完成，防止与 overwrite 竞争。
- 也支持 `source: {path: /absolute/model.bin, fingerprint: sha256}`；与 run/artifact 形式互斥，此时明确为外部来源，没有虚构的 source_run_id。
- 跨集合检查点使用外部 path 形式，明确不提供跨集合删除／覆盖保护；若用户需要受管理的训练—评估血缘，应将相关运行放在同一 runs_dir。无需全局数据库或额外后台索引。
- 文件或目录均可；目录按相对路径形成稳定清单。默认 sha256，用户可显式选择 metadata 降低大型检查点读取开销，强度记录在血缘中。选择 none 时只能证明路径引用。
- 静态上下文保存来源 run_id、记录路径、产物路径、指纹和上游配置／代码身份；launcher 或训练脚本自行使用该路径。
- 下游启动后外部或上游产物仍可能被用户修改，包不提供文件系统写保护；结束时复核所选指纹，发现变化标记 provenance_changed。无指纹时不能提供内容变化检测。
- 不自动选择“最新成功模型”；那是项目业务决策，需在启动前解析成明确来源。

metrics.json 是普通 JSON 对象，可有嵌套标量；由子进程写出。包不计算指标，不修正统计口径。

compare 读取冻结参数、槽选择、record 和 metrics；递归展开字段，用不会混淆点号键与层级的路径表示。仅隐藏所有记录都存在且相等的业务参数列，缺失与 null 不等价。槽选择、run_id、状态、代码身份始终显示；指标列使用所有记录的并集，缺失显示空值。

失败／中断运行允许比较，状态必须可见。指标文件缺失是合法的“无指标”；存在却 JSON 损坏则报错，不能伪装缺失。数组按完整值显示，不自行推断统计意义。终端、Markdown、CSV 对特殊字符分别正确转义，CSV 防止指标字符串被表格软件误当作公式执行。

## 13. 独立模块与公共兼容面

内部职责分为配置、插槽、快照、记录、进程执行、比较和 CLI；无需强凑成四个文件。具体文件拆分留给实现者。

首版兼容面包括 CLI 参数、配置 schema v1、record schema v1、launcher 契约、use_slot／slot_params 和归档恢复格式。内部函数不承诺兼容。产物文件标注 schema_version，未知高版本拒绝解释；不以默认值假装成功迁移。

## 14. 独立验收标准

所有验收在 Linux／WSL 的临时普通 Git 项目中执行，不导入目标训练项目。示例只是测试夹具，不成为包内特判。

1. 无任何 slotrun import 的普通脚本可通过命令启动，argv、cwd、显式环境和退出码正确；通过原有输出参数写入独立产物目录。
2. 两个变体放入目录即可选择，参数显式传递，真实 traceback 定位源文件；缺失变体／入口／依赖和错误参数各自失败。验证相对导入、缓存隔离及配置固定语义。
3. 假 launcher 生成单进程或多个子进程的命令，包不识别具体训练框架；除约定变量外环境不被改写。
4. 已提交、暂存、未暂存、未跟踪源码、二进制文件、删除和可执行位按约定归档；删除原仓库后仍可恢复并逐文件核对哈希。忽略文件按规则排除；越界链接、选中的子模块和损坏归档明确失败。大文件和总量过大给出 warning 后仍完整归档，dry-run 同样预警；真实 I/O 失败不得产出成功记录。
5. 相同配置／源码默认阻止，force 新建；关注代码变化明确阻止并报告，范围外变化不误触发；外部配置、资产指纹和来源变化按契约改变身份。
6. 两个并发默认请求只发布一个同身份运行；不同实验互不覆盖。失败 preparing 可识别。overwrite 的运行中保护、血缘保护、审计和故障恢复均验证。
7. SIGINT／SIGTERM／SIGHUP 清理普通多级同组进程；忽略信号的子进程超时强杀；后代持有日志管道不会挂死；无输出、非 UTF-8 输出、大量输出和日志故障覆盖。
8. 外层 SIGKILL 后 reconcile 识别 lost；PID 重用、boot_id 变化、跨主机身份不误杀、不误认成功。允许记录并展示强杀后仍存活的后代。
9. 训练与多个评估记录隔离，来源路径／指纹准确，缺失模型在启动计算前报错；同集合的上游覆盖受到保护，包括下游准备与上游覆盖并发时。跨集合 run 引用报错，显式外部 path 引用不声称具备删除保护。
10. compare 的差异列、指标并集、缺失/null、失败记录和三种输出正确，执行前后文件内容与元信息没有写入变化。
11. dry-run 不创建运行目录、不执行训练、不加载算法槽；静态 config.json 加上等效命令可在外层退出后独立运行，并保留源代码调试位置。
12. 验证包及通用示例不依赖 torch／训练框架，构建安装后的 CLI 和两个 API 在干净环境中可用。

第二阶段才进行真实训练项目配置、算法与 launcher 迁移，以及合适的真实计算验证。GPU 数值与训练性能验证不能由上述 CPU 测试替代，其数据、设备和运行预算在项目重构设计中明确。

## 15. 留给实现者的细节与后续步骤

实现者可决定内部文件布局、CLI 解析实现、日志读取机制、归档压缩级别和测试组织；不得改变公开语义、缩减验收或引入项目专用分支。

本文记录经独立审阅和用户批准的设计。后续实现和验收以[实施计划](../plans/2026-12-07-slotrun-implementation.md)和[独立包验收](../../validation.md)为准。

## 16. 设计审阅记录

独立审阅提出一项关键问题：跨 runs_dir 的来源引用与同集合锁之间存在保护范围缺口。已按轻量工具边界补充为“同集合受管理血缘，跨集合明确外部引用”，并补齐建立引用与覆盖的锁内原子顺序。该补充已随全文批准。

用户批准时再次明确：重复或同配置代码变化默认不启动训练，可用 --force 启动；归档大文件检查采用 warning。已将原稿的大小硬限制改为单文件／总量预警，并同步修改配置字段、判重排除字段和验收标准。
