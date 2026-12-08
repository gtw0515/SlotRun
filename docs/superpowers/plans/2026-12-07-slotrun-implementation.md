# SlotRun v0.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付不依赖特定训练项目的 SlotRun 包，以通用 CPU 示例完成 Linux／WSL 全部验收，再进入独立的训练项目重构阶段。

**Architecture:** CLI 统一管理一次顶层命令的生命周期；配置、真实插槽加载、快照、记录、进程控制和比较按职责拆分。只有 `use_slot`、`slot_params` 是公共 Python API，launcher 和磁盘 schema 是版本化协议，不开放编排 SDK。

**Tech Stack:** Python 3.11+、标准库、PyYAML；测试使用 pytest，构建使用 setuptools 和 build。运行平台 Linux／WSL，现有可用发行版 Ubuntu。

**Spec:** [已批准设计](../specs/2026-12-07-slotrun-design.md)，含用户 2026-12-07 两项批注：重复／同配置代码变化不启动，归档过大仅 warning。

## Global Constraints

- Linux／WSL 是完整运行与验收平台，所有 dry-run 和测试均在此完成；首版不实现或调试 Windows 原生支持。
- 在调用者的当前工作目录运行，启动前归档源码；不切换到源码副本执行。
- 自包含源码快照：仅凭运行记录即可恢复纳入范围的源码，不依赖原 Git 仓库仍然存在。
- 插槽加载真实入口，参数显式传递；不自动绑定参数或包装调用。
- CLI 为主，只公开最小插槽 API；不提供分步创建、启动、结束运行的公共编排 SDK。
- 重复实验或相同配置下的关注代码变化时，默认都不启动训练；用户可用 --force 显式新建运行。
- 提供归档大小检查；文件过大或归档总量过大时给出 warning，大小本身不阻止运行，也不静默丢弃文件。
- 包自身不得导入 torch；业务 params 不做训练专属 schema 校验，不加入目标训练项目的专用分支。
- `version: 1`、产物 `schema_version: 1`；Python 3.11+；单文件预警 10 MiB、总未压缩量预警 100 MiB；默认终止宽限 10 秒。
- 不初始化或提交用户的 SlotRun 仓库，不修改目标训练项目。本计划的 Git 初始化／提交只发生在测试创建的 Linux 临时夹具中，用来验证产品行为；不替用户管理开发历史。
- 以下任务是一个独立包的依赖链，不拆成多个相互重复配置／存储的产品。训练项目的重构属于后续单独计划。

## Review Focus

1. 空格、Unicode、换行和 shell 字符出现在路径／argv 中，不得在 Git 枚举、归档或 replay 中变成其他路径或命令；任务 3、8、11 验证。
2. SIGINT 在启动窗口到达，或孙进程持有管道但顶层已退出，不得挂死、遗留普通同组进程或错误记录成功；任务 6、7 验证。
3. 下游 preparing 与上游 overwrite 并发，以及覆盖事务中进程被杀，应保持引用保护与可恢复审计；任务 5、8 验证。
4. 快照期间源码被替换、目标目录为软链接、归档有重复成员或链接穿越，不得误称快照一致或写出恢复根目录；任务 3、8 验证。
5. 配置的重复键、bool 被当成整数、非有限数、缺失/null，以及 CSV 公式字符串，必须保持严格类型和明确表示；任务 1、4、10 验证。

## 环境与执行约定

源码保留在 `C:\Users\gtw\projects\SlotRun`，WSL 路径是 `/mnt/c/Users/gtw/projects/SlotRun`。虚拟环境、pytest tmp_path 和临时 Git 仓库都放在 Linux 本地文件系统。实际执行改用 `/var/tmp`，以便跨 WSL 调用保留同一测试环境。

实施开始时只读检查 `wsl -d Ubuntu -- bash -lc 'python3 --version; git --version'`。如系统 python3 低于 3.11，先查找已安装的 python3.11/3.12/3.13；无可用版本才报告具体环境阻塞，不切回 Windows 执行。

在 WSL 中创建本次执行专用临时虚拟环境，记录其绝对路径为 `$SLOTRUN_TEST_PY`。下面所有 `python`／`pytest`／构建命令均使用该解释器，从上述 WSL 源码目录运行。`TMPDIR` 指向本次 Linux 临时目录；不持久修改用户 shell 配置。设置 `PYTHONDONTWRITEBYTECODE=1` 仅作用于测试环境，产品不得强制给训练子进程设置该变量。

每个任务先写有区分力的失败测试，再实现并运行对应测试。针对权限、信号、并发和恢复的测试使用真实 Linux 子进程，不能只用 mock 替代。每个阻塞型测试有截止时间与 finally 清理，失败时输出进程身份。pytest fixture 可做 Git 临时提交，其 author/committer 配置只作用于临时仓库。

下列条目保留实施前的验收步骤，实际执行证据见[独立包验收](../../validation.md)。

## 文件结构与内部约定

```text
pyproject.toml                       安装、入口、测试开发依赖
src/slotrun/__init__.py              仅导出 use_slot / slot_params
src/slotrun/__main__.py              python -m slotrun
src/slotrun/config.py                静态配置解析、严格验证、路径规则
src/slotrun/slot.py                  冻结配置读取、真实模块导入
src/slotrun/launch.py                launcher 调用及启动描述校验
src/slotrun/snapshot.py              文件选择、Git 元数据、源码归档
src/slotrun/restore.py               校验与安全恢复
src/slotrun/identity.py              配置／资产／代码身份与差异
src/slotrun/store.py                 集合锁、原子 JSON、记录与审计
src/slotrun/process.py               Linux 进程身份、信号、日志
src/slotrun/runner.py                顺序编排与 dry-run
src/slotrun/maintenance.py           status/reconcile/overwrite 事务恢复
src/slotrun/replay.py                等效命令与安全 shell 转义
src/slotrun/compare.py               只读字段展开、比较与输出
src/slotrun/cli.py                   argparse 路由、退出码
tests/conftest.py                    临时 Git 项目与子进程清理夹具
tests/test_*.py                      下列任务指定测试
examples/plain/                     无 slotrun import 的普通程序
examples/slots/                     两个真实入口变体与 CPU launcher
README.md                           快速使用及明确边界
docs/configuration.md               字段／默认值／路径／身份规则
docs/records.md                     产物格式、恢复、血缘与覆盖
docs/validation.md                  Linux 验证命令与实际结果
```

内部用 `dict[str, Any]` 表示磁盘映射；不把这些函数宣传为稳定 SDK。路径参数用 pathlib.Path。内部字段如下，后续任务不得自行改名：

- 已解析配置：`schema_version, project_root, invocation_cwd, runs_dir, slots_dir, command, slots, params, snapshot, inputs, metrics, capture_env, process, source, source_path, original_bytes`；Path 和 bytes 在落盘时显式转换，冻结业务配置不包含 original_bytes。
- 启动描述：`argv: list[str], cwd: str, env: dict[str, str | None]`，env 仅保存增删项。
- 文件清单成员：`path, kind, sha256, size, executable, link_target`，path 为根内 POSIX 相对路径；普通文件 link_target 为 null。
- 快照描述：`files, snapshot_sha256, code_sha256, git, patch, warnings, total_bytes`；Git patch 为 bytes，warnings 为结构化列表。
- 身份：`config_sha256, code_sha256, snapshot_sha256`。
- 进程身份：`host_id, boot_id, pid, start_ticks, pgid`。
- 进程结果：`returncode, signal, interrupted, cleanup, error`。
- 记录：`schema_version, run_id, status, created_at, started_at, ended_at, identity, controller, child, source, exit_code, error, warnings, provenance_changed, replaces_run_id, transaction`。

---

### Task 1: 可安装包与严格静态配置

**Files:** 创建 `pyproject.toml`, `src/slotrun/__init__.py`, `config.py`, `tests/conftest.py`, `tests/test_config.py`。

**Interfaces:** 产出 `load_config(path: Path, *, cwd: Path) -> dict[str, Any]`；`frozen_config(config: dict[str, Any]) -> dict[str, Any]`。解析错误使用 ValueError/TypeError/原始文件异常，保留原因。

- [ ] 写测试 `test_config_defaults_and_paths`：project_root 使用传入 cwd，runs_dir 和 slots_dir 按 project_root，阈值分别为 `10*1024**2`、`100*1024**2`，grace_seconds 为 10，command 与 launcher 恰好一个。
- [ ] 写参数化测试 `test_reject_invalid_static_config`：重复 YAML/JSON 键、未知字段、version=True、NaN/Infinity、循环 YAML、非标量映射键、保留 env 字段类型错误均失败；自由 params 中普通 JSON 值保留原样。
- [ ] 运行 `python -m pytest tests/test_config.py -q`，确认因为未实现加载契约而失败。
- [ ] 实现两个函数；严格验证配置所有自有嵌套字段，PyYAML safe loader 自定义重复键检查，JSON 同样检查重复键与非有限数。`warn_*` 接受非负整数（不接受 bool），零表示对所有非空内容预警，不是禁用。添加 setuptools 包发现与 PyYAML 运行依赖、pytest/build 开发依赖，先不虚构未实现 CLI。
- [ ] 用 WSL 专用虚拟环境安装 `python -m pip install -e '.[dev]'`，再运行上述测试，要求全部通过；此阶段包不得导入任何训练框架。

### Task 2: 真实插槽与 CPU launcher 契约

**Files:** 创建 `src/slotrun/slot.py`, `launch.py`, `tests/test_slot.py`, `tests/test_launch.py`；修改 `__init__.py`。

**Interfaces:** 公共 `use_slot(category: str) -> Callable[..., Any]`、`slot_params(category: str) -> dict[str, Any]`；内部 `load_entry(slots_dir: Path, category: str, variant: str) -> Callable[..., Any]`；`resolve_launch(config: dict[str, Any], context: Mapping[str, Any]) -> dict[str, Any]`。消费任务 1 的 config。

- [ ] 写 `test_entry_is_real_callable_and_params_are_copied`：`entry is imported_module.entry`，两次 params 字典修改互不污染；错误调用参数得到 Python TypeError，traceback 指向真实变体文件。
- [ ] 写测试覆盖缺少配置／类别／文件／entry、不可调用 entry、原始 ModuleNotFoundError、根内相对导入、两槽根同名模块隔离、越界软链接、修改已读取 config.json 不热更新。
- [ ] 写 `test_launcher_changes_only_declared_environment`：返回 argv 原样、相对 cwd 按 invocation_cwd、env null 表示删除；三个 SLOTRUN 保留键不可覆盖，算法槽不被导入。context 含 dry_run、source 和 params，传给 launcher 的映射只读。
- [ ] 运行 `python -m pytest tests/test_slot.py tests/test_launch.py -q`，确认缺实现的预期失败。
- [ ] 通过 importlib 创建以槽根稳定哈希命名的包命名空间，保持真实文件路径；不改 sys.path。实现公共 API 和 resolve_launch；command 模式不需要 launcher 文件。
- [ ] 重跑两个测试文件，全部通过；新增公共导出仅两个 API，不公开内部编排函数。

### Task 3: 自包含源码快照、大小预警与恢复

**Files:** 创建 `src/slotrun/snapshot.py`, `restore.py`, `tests/test_snapshot.py`, `tests/test_restore.py`。

**Interfaces:** `inspect_source(config: dict[str, Any]) -> dict[str, Any]` 返回上述快照描述；`write_snapshot(config: dict[str, Any], inspected: dict[str, Any], dest: Path) -> dict[str, Any]` 返回与实际归档字节一致、复核后的描述；`restore_source(run_dir: Path, dest: Path) -> None`。快照描述供身份／判重使用，不能重新算出另一套文件选择。

- [ ] 写 `test_snapshot_restores_without_git_repository`：临时 Git 提交后分别暂存、未暂存、新增、删除文件，包含二进制和可执行位；归档后移走原项目，恢复结果逐路径与内容哈希吻合，不调用 Git 恢复。
- [ ] 写 `test_archive_size_only_warns_and_keeps_every_byte`：使用小阈值如 4/8 字节，单文件大于 4 和总量大于 8 都有 warning；等于阈值没有 warning；write_snapshot 成功且大文件完整，调整阈值不改变文件清单。
- [ ] 写范围与竞态测试：Git 忽略文件排除、默认与显式 exclude 替换、runs/.git 强制排除、fingerprint 为子集且不空、launcher 源文件遗漏拒绝、选中子模块拒绝、源文件变化使复核失败；含空格/Unicode/换行文件名使用 Git NUL 分隔解析。
- [ ] 写 restore 测试：根内链接与目标共同还原；外链、循环链接、非空目标、目标软链接、重复归档成员、路径穿越、模式异常、清单不一致、损坏归档均不写出目标根。归档途中 I/O 错误不能返回成功结果。
- [ ] 运行 `python -m pytest tests/test_snapshot.py tests/test_restore.py -q`，确认预期失败。
- [ ] 实现 Git 只读枚举／HEAD／binary diff，文件哈希分块读取，warning 在压缩前生成；保存 tar.gz、manifest、git.json、git.patch。还原前验证全部成员和内容，不使用未经验证的 extractall；归档前后核对工作区，不能通过捕获异常跳过文件。
- [ ] 重跑本任务测试，全部通过。文档阈值为 warning，不保留 `max_file_bytes`／`max_total_bytes` 硬限制别名。

### Task 4: 实验身份、冻结输入与来源描述

**Files:** 创建 `src/slotrun/identity.py`, `tests/test_identity.py`, `tests/test_inputs.py`。

**Interfaces:** `inspect_inputs(config: dict[str, Any]) -> dict[str, Any]`；`freeze_inputs(inputs: dict[str, Any], dest: Path) -> dict[str, Any]`；`resolve_source(config: dict[str, Any]) -> dict[str, Any] | None`；`build_identity(config: dict[str, Any], snapshot: dict[str, Any], inputs: dict[str, Any], source: dict[str, Any] | None, captured_env: dict[str, str | None]) -> dict[str, str]`；`code_changes(old_files: list[dict[str, Any]], new_files: list[dict[str, Any]]) -> dict[str, list[str]]`。inputs 明确含 configs 的路径/字节摘要与 assets 的路径/方式/指纹；不把大资产字节加载内存。

- [ ] 写 `test_identity_ignores_only_management_fields`：主 YAML 顺序和格式、runs_dir、metrics、warning 阈值不改变 config_sha256；params、选槽、范围规则、capture_env 的 unset/空字符串改变则身份改变。
- [ ] 写输入测试：外部配置原字节冻结后改变原文件可检测；冻结期间变化拒绝；资产 none/metadata/sha256 标明强度，sha256 能区分同大小同 mtime 的替换；目录清单顺序稳定、软链接不递归逃逸。
- [ ] 写来源测试：只接受同集合 completed 的 run/artifact；source.path 是明确外部来源；缺失或越界产物在计算启动前失败；默认 source 指纹 sha256；配置不同与代码不同可被分别辨识。
- [ ] 运行 `python -m pytest tests/test_identity.py tests/test_inputs.py -q`，确认预期失败。
- [ ] 实现规范化 JSON 哈希与显式排除表。规范化位置按设计使用项目相对位置，项目外实际 cwd/输入资产路径保留绝对位置；记录 missing/unset，不用 null 冒充文件缺失。输入副本按稳定索引目录保存原文件名，避免同 basename 覆盖。source 的锁保护由调用者任务 5/7 提供，不在本函数内部获取第二把锁。
- [ ] 重跑本任务测试，全部通过，确保并非仅比较完整配置文件原始文本。

### Task 5: 记录集合、判重和原子发布

**Files:** 创建 `src/slotrun/store.py`, `tests/test_store.py`, `tests/test_concurrency.py`。

**Interfaces:** `collection_lock(runs_dir: Path) -> ContextManager[None]`；`write_json_atomic(path: Path, value: dict[str, Any]) -> None`；`read_records(runs_dir: Path) -> list[dict[str, Any]]`；`classify_run(records: list[dict[str, Any]], identity: dict[str, str]) -> dict[str, Any]` 返回 kind=new/duplicate/code_changed 及 matches；`create_preparing(config: dict[str, Any], identity: dict[str, str], source: dict[str, Any] | None, controller: dict[str, Any]) -> Path`；`update_record(run_dir: Path, **changes: Any) -> None`。要求调用者持锁调用 create_preparing；临时文件不作为记录读取。

- [ ] 写分类测试：任意旧终态同配置同代码为 duplicate；同配置异代码为 code_changed；配置不同为 new；有同代码匹配时优先 duplicate；坏 record 或未知 schema 直接报错。
- [ ] 写 `test_concurrent_default_requests_publish_once`：两个独立 Linux 进程在同集合加锁、分类、分配，只有一个 preparing 记录成功，另一个报告重复；训练全程不持锁。
- [ ] 写 `test_source_reference_and_reservation_share_lock`：上游核对与下游 preparing 发布不可被删除操作插入；所有下游状态都保留引用。记录包含控制者身份，读取不因 controller 失活自动写入。
- [ ] 运行 `python -m pytest tests/test_store.py tests/test_concurrency.py -q`，确认预期失败。
- [ ] 用 fcntl.flock、同目录临时文件＋os.replace＋必要 fsync 实现集合与记录；新 ID 为 UTC 时间戳＋随机后缀。文件操作核对真实集合边界，拒绝伪造 ID/软链接记录目录；记录读写无训练项目字段。
- [ ] 重跑本任务测试，全部通过；自测锁异常释放，锁跨进程有效而非仅线程锁。

### Task 6: Linux 进程身份、信号和日志收尾

**Files:** 创建 `src/slotrun/process.py`, `tests/test_process.py`, `tests/fixtures/process_tree.py`。

**Interfaces:** `process_identity(pid: int) -> dict[str, Any]`；`probe_identity(identity: dict[str, Any]) -> str` 返回 alive/dead/unknown；`run_process(launch: dict[str, Any], *, runtime_env: dict[str, str], log_path: Path, grace_seconds: float, on_start: Callable[[dict[str, Any]], None]) -> dict[str, Any]` 返回进程结果。launch.env 覆盖继承环境，runtime_env 最后注入；on_start 持久记录子进程身份后再进入正常等待。

- [ ] 写 `test_raw_output_and_exit_code`：stdout/stderr 合并保留非 UTF-8 字节、大量无换行输出及无输出退出；stdin 为 DEVNULL；argv/cwd/继承环境无暗改，退出 7 原样记录。
- [ ] 写信号参数化测试：SIGINT、SIGTERM、SIGHUP 清理三级同组进程；忽略信号的后代在测试指定 0.2 秒宽限后被强杀。顶层正常退出但孙进程持有管道时，测试在有限超时内结束并清理。
- [ ] 写启动竞态测试：安装处理器与 spawn 窗口收到终止信号仍能回收；on_start 写入失败、日志磁盘故障、终端 BrokenPipe 均不遗留训练进程，记录明确错误而非成功。
- [ ] 写身份测试：PID 相同但 start_ticks 不同是 dead；host 不同为 unknown；同 host 不同 boot_id 表示原进程已死，不能对新启动 PID 发信号。/proc stat 中进程名含空格/括号仍正确取 starttime。
- [ ] 运行 `python -m pytest tests/test_process.py -q`，确认预期失败且夹具 finally 清理。
- [ ] 实现 start_new_session、信号转发、限时收尾和字节日志；推荐 selector 非阻塞读取。记录信号到达与失败原因，恢复原 signal handlers。发信号前核对所属 session/组，不能把不明 PID 当作目标。
- [ ] 重跑进程测试，全部通过，测试后显式核对测试创建的进程均已退出或已被夹具回收。

### Task 7: run 编排、预检、dry-run 与失败记录

**Files:** 创建 `src/slotrun/runner.py`, `cli.py`, `__main__.py`, `tests/test_runner.py`, `tests/test_cli.py`；修改 `pyproject.toml` 增加 slotrun 入口。

**Interfaces:** `run_experiment(path: Path, *, cwd: Path, dry_run: bool = False, force: bool = False, overwrite: str | None = None) -> int`；`main(argv: list[str] | None = None) -> int`。消费任务 1—6；overwrite 暂通过任务 8 的接口接入，禁止提供一个无保护删除的临时实现。

- [ ] 写 `test_duplicate_and_code_change_never_start_child`：子程序写 sentinel；首次成功后原样 run 及只改关注代码 run 均非零且 sentinel 不新增，stderr 含原因及 --force；分别加 force 都创建新 ID 并执行。
- [ ] 写 `test_dry_run_has_no_product_writes`：配置/范围/大小预警/命令示意可见，runs_dir 不存在，算法槽的 import sentinel 不出现；与 force/overwrite 组合失败。普通执行遇到大小 warning 仍创建完整快照并启动。
- [ ] 写编排测试：命令零 import 接入，静态 SLOTRUN_CONFIG 及目录环境正确；launcher 错误、归档错误、spawn 错误形成正确记录；preparing 发布前错误不留假运行；结束检查标记源码/配置/来源变化而不篡改启动快照。
- [ ] 运行 `python -m pytest tests/test_runner.py tests/test_cli.py -q`，确认预期失败。
- [ ] 实现顺序：解析和只读输入检查 → 取集合锁 → 核对上游和身份、阻止重复／变更 → 发布 preparing → 冻结与归档 → 持久化上下文和最终命令 → 释放锁 → 启动 → 写终态与漂移结果。归档复核失败不得执行。force 只跳过重复／变更阻止，不跳过配置、路径和快照错误。
- [ ] dry-run 路径不创建集合锁文件、不持久写上下文；launcher 使用内存只读 context 和明确占位路径。设置 sys.dont_write_bytecode 只覆盖外层加载 launcher 的期间，以免预检产生 pycache；不篡改训练环境。launcher 纯函数契约仍由项目遵守。
- [ ] CLI 工具错误固定 2，duplicate/code_changed 固定 3，训练退出码沿用设计；不按退出码猜测错误类型，stderr 和 record 说明来源。输出 warning 到 stderr；不吞原始异常链。重跑本任务和依赖测试，要求通过。

### Task 8: 显式覆盖、失活恢复与等效命令

**Files:** 创建 `src/slotrun/maintenance.py`, `replay.py`, `tests/test_maintenance.py`, `tests/test_replay.py`；修改 store.py、runner.py、cli.py。

**Interfaces:** `inspect_record(run_dir: Path) -> dict[str, Any]`；`list_status(runs_dir: Path, *, reconcile: bool) -> list[dict[str, Any]]`；`begin_overwrite(runs_dir: Path, target_id: str, identity: dict[str, str], new_run_id: str) -> dict[str, Any]`；`finish_overwrite(runs_dir: Path, transaction: dict[str, Any]) -> None`，后两函数要求调用者持集合锁；`write_replay(run_dir: Path, launch: dict[str, Any], runtime_env: dict[str, str], captured_env: dict[str, str | None]) -> None`。

- [ ] 写 overwrite 测试：目标不在本集合、配置不同、控制者／已知组成员仍活跃、其他主机 unknown、有任意下游引用都拒绝；允许代码变化但不能跳过这些保护。旧产物外部路径从不删除。
- [ ] 写覆盖事务故障测试：审计 fsync 后、旧目录移动后、新 preparing 发布后分别模拟崩溃；reconcile 根据事务 ID 恢复可解释状态，不丢审计、不把不存在的新记录当成完成，不二次删除其他记录。审计保留旧元信息和 replaces_run_id。
- [ ] 写 status 测试：默认 status/inspect 不写；外层 SIGKILL 后 reconcile 标 lost，保留已知后代信息；PID 重用不误认活跃；其他主机 unknown 不覆盖。并发下游引用发布与 overwrite 最多一方获准，不产生 dangling 受管理来源。
- [ ] 写 replay 测试：参数含引号、换行、`$()`、反引号时执行结果仍为字面参数；默认脚本只打印，--execute 才执行；捕获环境的 unset 正确删除，外层退出后能从静态 config 解析真实插槽。
- [ ] 运行 `python -m pytest tests/test_maintenance.py tests/test_replay.py -q`，确认预期失败。
- [ ] 实现集合内受控回收区和持久事务状态；先校验、写审计并 fsync，再原子移动、发布新记录，成功发布后清理。事务阶段含 prepared/moved/published/cleaned，不能依赖内存状态。所有递归清理均再次核对根边界与软链接。
- [ ] 接入 inspect/status/restore CLI 和 runner 的 overwrite；生成安全转义 replay.sh 及 command.json。重跑本任务及并发/runner 测试，全部通过。

### Task 9: 训练—评估血缘端到端验证

**Files:** 创建 `tests/test_lineage.py`，按缺口修改 runner.py、identity.py、maintenance.py。

**Interfaces:** 不新增 API；使用 run_experiment、source schema 和 record.source。本任务验证前序模块联合行为，不把训练／评估概念写进运行器条件分支。

- [ ] 写 `test_one_source_multiple_evaluations_are_isolated`：普通程序输出模型字节，两个不同 params 的后续普通程序引用同一来源；run_id 和输出隔离，来源 ID/路径/sha256 与真实文件一致。
- [ ] 写来源变更／覆盖测试：上游非 completed、artifact 缺失、跨集合 source.run 均在子程序 sentinel 前失败；跨集合 source.path 成功但无 source_run_id；运行中来源内容变化产生 provenance_changed；none 模式不伪造内容保证。
- [ ] 运行 `python -m pytest tests/test_lineage.py -q`，确认测试能暴露刻意遗漏的血缘关联或前置校验；若现有实现已满足，记录实际 PASS，不为制造红灯改坏代码。
- [ ] 修正前序接线缺口，保持上游检查与下游 preparing 发布在一个集合锁内；补齐静态 context 中 source，禁止添加自动“最新检查点”逻辑。
- [ ] 重跑血缘、并发、维护相关测试，要求通过。

### Task 10: 只读比较和三种输出

**Files:** 创建 `src/slotrun/compare.py`, `tests/test_compare.py`；修改 cli.py。

**Interfaces:** `collect_comparison(run_dirs: list[Path]) -> dict[str, Any]` 返回 columns 和 rows；`render_comparison(table: dict[str, Any], format: str) -> str`。字段路径使用 JSON Pointer 转义，避免点号键混淆，数组显示规范 JSON。

- [ ] 写 `test_only_equal_present_parameters_are_hidden`：相同 params 隐藏，差异／缺失／null 明确区分；槽选择、run_id、status、code_sha256 始终显示；metrics 使用字段并集，不比较当前活动配置。
- [ ] 写特殊值测试：失败运行无 metrics 合法，损坏 metrics/未知 schema 报错；Markdown 的管道与换行转义，CSV 正确引用和字符串公式防护，数字负值不被当成文本公式；终端控制字符转义不影响原始存储值。
- [ ] 写只读测试：比较前后记录树的字节、mtime、目录清单完全相同；不调用 reconcile、launcher 或算法 import。
- [ ] 运行 `python -m pytest tests/test_compare.py -q`，确认预期失败。
- [ ] 实现比较和 terminal/markdown/csv 渲染，接入 `slotrun compare`；stderr 错误不污染 stdout 表格，缺失值与 null 表示在文档说明。
- [ ] 重跑比较及 CLI 测试，全部通过。

### Task 11: 安装产物、通用示例与整体验收

**Files:** 创建 `examples/plain/train.py`, `examples/plain/experiment.yaml`, `examples/plain/slots/launcher/local.py`, `examples/slots/main.py`, `examples/slots/experiment.yaml`, `examples/slots/slots/prompt/paper_v1.py`, `examples/slots/slots/prompt/variant_v2.py`, `README.md`, `docs/configuration.md`, `docs/records.md`, `docs/validation.md`, `tests/test_installed_cli.py`。

**Interfaces:** 只使用公开 CLI、两个 Python API、配置和磁盘协议，不直接调用内部函数演示。

- [ ] 写安装后测试：构建 wheel、装到另一干净 Linux venv，通过 PATH 调用 slotrun --help 和六个命令；普通零 import 程序、两个插槽及 launcher 示例复制到临时 Git 项目后跑通，不借用源码目录 PYTHONPATH。
- [ ] 写依赖检查：干净环境没有 torch，slotrun import 和完整 CPU 示例仍通过；检查源码 AST 未导入训练框架且运行依赖只有批准项。包版本、Python 版本、Git 版本记入运行记录。
- [ ] 运行 `python -m pytest tests/test_installed_cli.py -q`，确认缺少公开打包或示例接线时能失败；完善 pyproject 与示例使其通过。
- [ ] 编写使用文档，覆盖现有脚本输出路径接入、Git 前提、全部字段与默认值、大小 warning、源码／指纹范围区别、直接调试可能复用旧输出路径、同集合血缘、SIGKILL 边界和外部环境依赖。示例不模拟特定训练框架。
- [ ] 运行 `python -m pytest tests -q` 和 `python -m build`，再在干净 venv 验证构建产物。整体 suite 通过后仅在新修改或新问题出现时重跑相关范围，不反复全量测试。
- [ ] 在 docs/validation.md 记录实际 Linux/WSL、解释器、测试统计和构建验证输出摘要；任何未运行项明确列出，不写成成功。进行最终独立代码审阅并修复实质问题、复验受影响测试。
- [ ] 交付包与可复现的验证结果；之后才启动训练项目的全面重构设计与实施计划，不在此任务夹带项目业务代码。

## 需求覆盖与自审记录

| 设计范围 | 实施任务 |
|---|---|
| 严格配置、最小 API、launcher | 1、2、7 |
| 自包含源码、大小 warning、安全恢复 | 3、8 |
| 配置／代码联合身份、输入冻结 | 4、5、7 |
| 记录状态、集合锁、覆盖审计 | 5、7、8 |
| Linux 信号、进程树、日志、强杀恢复 | 6、7、8 |
| 独立来源、血缘保护、变化检查 | 4、5、8、9 |
| 只读比较、三种输出 | 10 |
| 安装、零训练依赖、文档和完整验证 | 11 |

设计自审覆盖了各任务接口和五项 Review Focus。实际测试通过子程序启动标记验证了重复／代码变化的默认拦截，并验证了大小阈值预警后仍完整归档。

## 执行交接

本会话按依赖顺序实施，完成后由独立审阅者复核整个包。审阅发现的边界经回归测试复验。WSL 独立验收通过后，使用构建出的 wheel 迁移并验证训练项目。
