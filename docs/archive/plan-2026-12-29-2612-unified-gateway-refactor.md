# STAR-CCM+ 2612 统一网关与架构瘦身计划

**状态：主体已完成（Phase 0–2 全部完成并验收；可选 Phase 3 保持非阻塞待决）**

- 计划日期：2026-12-29
- 工作分支：`dev`（删除旧模块前已在 `main` 基线 `7eaea1a` 创建本地留档标签 `archive/structured-catalog`）
- 依据文档：[需求文档](<../specs/spec-2026-11-12-starbridge-requirements.md>) · [基本哲学](<../../PHILOSOPHY.md>) · [2612 网关验收](<../evidence/gateway-2612.md>) · [当前任务](<../../TODO.md>)

## 一、背景与已确认决策

StarBridge 早期围绕 `2510` / `2602` 建立了静态属性目录、运行时 Bean 发现与独立 File Bridge 层。随着 2026-11 转向通用宏工作流、2026-12-16 完成 STAR-CCM+ 2612 Build `21.06.007-R8` 会话网关实机验证，当前代码库出现明显失衡：旧结构化层占 `src/starbridge/` 源码约 41.7%（其中占全部 Java 源码约 82.7%）并附带约 9.4 MiB 静态目录 JSON，但在 2612 上完全不生效；而真正决定 2612 体验的 `python_gateway` 仍处于次要可选位置，内置配方与工作记忆配方也未接入网关。

围绕“STAR-CCM+ 2612 原生 Python Console 前提下 StarBridge 应如何演进”，以下三项决策已确认：

### 1. 统一执行通道：GUI 与后台均走独立 `-batch pygateway`，不走 GUI 原生 Python Console

GUI 协同场景与后台独立场景**统一**通过受管 `ccmpython3` 启动独立的 `-host localhost -port <P> -batch pygateway -pygatewayport 0 -noexit` 客户端执行（对外部 GUI 配合短空闲自动释放），明确**不采用**“GUI 走原生 Python Console、后台走 Python Gateway”的双轨架构。基于 2026-12-16 在本机 2612 Build `21.06.007-R8` 上的实测与随附源码核对，原因如下：

- **无官方外部 IPC**：GUI 的 `Tools > Python Console` 通过父子进程私有 `stdin`/`stdout` 管道运行 `DualConsole` NDJSON 协议（`star_macro.py --console`），不对外暴露 Socket、HTTP 或 Jupyter 端点；普通启动的 GUI 也不会创建 `PythonGateway` 或 `var/py4j/` 认证文件。
- **Console 协议与官方客户端缺乏写入安全语义**：`DualConsole` 把标准输出和异常堆栈混入纯文本 `output`，代码改完状态再抛错时仍返回 `exec_response`、`more=false`，且与人工交互共享可变命名空间；官方 `StarMacro` 默认 Py4J 客户端在传输 EOF 时会静默重发写请求，Py4J 0.10.9.9 还存在半帧截断误解码风险。
- **共享 GUI JVM 缺乏故障隔离**：即使通过 `-pygateway`（实测首客户端断开即关闭，属一次性）或内部 `@Internal` `star.common.PythonGateway` 接入 GUI 进程，AI 代码挂死、内存溢出或类加载器泄漏也会直接影响用户带未保存改动的 GUI 窗口；西门子 2612 发行说明也明确 Python 宏不保证向后兼容。
- **独立 `pygateway` 的代价可控且收益明确**：在普通 2612 GUI 实测中，独立客户端的冷连耗时约 4.53 秒、驻留额外内存约 547.5 MiB（其中客户端 JVM 约 455.2 MiB，退出即归还），连接期间窗口暂显 `Batch Running`；但热请求中位耗时仅 10.057 ms（批量取 10 万 `double[]` 仅 40.4 ms，比逐项 Py4J 读取快约 77 倍），空闲 8 秒后（实测 9.26 秒）或显式断开（0.6 秒）即完全释放窗口并回收内存，且崩溃/超时可安全强杀客户端而不波及用户 GUI。

### 2. 直接停用并移除旧结构化目录、运行时发现与独立 File Bridge 层

不采取“保留代码但隐藏入口”的折中做法，直接移除旧结构化目录、运行时发现、Inspector 独立快照与独立 File Bridge 层：

- 该层硬绑定 `2510`（`20.06.007`）与 `2602`（`21.02.007`），在 2612 上 `catalog_target=null`、`runtime_discovery=false`；
- 保留 10 个结构化方法会持续增加契约体积、维护负担，并诱使 AI 退回逐节点浏览的高延迟陷阱；
- 删除前已在 `main`（`7eaea1a`）创建本地留档标签 `archive/structured-catalog`，历史实现可随时按标签查阅或迁回。

### 3. 先剥离跨层公用依赖，再移除旧模块

删除旧模块前，必须先将仍在通用主路径中被调用的工具函数、异常与文档解析器迁出并解耦，确保通用宏执行、2612 网关、离线 API/指南检索与工作记忆零回归。经核对当前 `dev` 源码，实际跨层依赖如下：

| 依赖项 | 当前所在位置 | 活跃调用方（不可破坏） | 剥离动作 |
|---|---|---|---|
| `read_json` | `src/starbridge/core/catalog.py` | `src/starbridge/cli.py`、`src/starbridge/core/service.py`、`src/starbridge/core/api_docs.py`、`src/starbridge/core/macros.py` | 迁入核心公用存储/JSON 模块（如 `session_store.py` 或独立小模块） |
| `java_literal` | `src/starbridge/bridge/runner/modifier.py` | `src/starbridge/bridge/runner/lifecycle_execution.py`、`src/starbridge/bridge/runner/macro_execution.py`、`src/starbridge/core/macros.py` | 迁入通用执行/Java 渲染辅助模块 |
| `ModificationRejected`、`same_value` | `src/starbridge/bridge/runner/modifier.py` | `src/starbridge/bridge/runner/session_bridge.py`（`OperationBusy`、`ConnectionDiscoveryIncomplete` 基类及拒绝异常）、`src/starbridge/core/service.py`、`src/starbridge/core/recipes.py` | 分别迁入会话错误定义与配方校验辅助模块 |
| `Element`、`Page`、`installation_version` | `src/starbridge/tools/catalog/javadoc.py` | `src/starbridge/core/api_docs.py`、`src/starbridge/core/guide_docs.py` | **保留并迁入 `src/starbridge/core/`**，不随离线目录生成器删除 |
| `DiscoveryRuntime.java` 与 `objects.py` | `src/starbridge/bridge/java/DiscoveryRuntime.java`、`src/starbridge/core/objects.py` | `src/starbridge/bridge/runner/macro_execution.py`（`object_bindings` 内联）、`src/starbridge/core/recipes.py`（`object_reference` 校验及 `objects.gui_locations`） | 随旧对象引用体系同步收敛：移除依赖旧 `object_id` 的 `object_parameters` 绑定，并将 `objects.gui_locations` 改为接受显式名称/类路径目标或另定纯通用实现 |
| 其余零散引用 | `catalog_bundle.py`、`discovery_policy.py`、`file_bridge.py`、`execution.py` | `src/starbridge/core/environment.py`、`src/starbridge/bridge/runner/session_bridge.py`、`src/starbridge/core/interface_contract.py`（`QUERY_OPERATORS`） | 清理探测返回字段中的旧目录标记、`session_bridge.py` 旧结构化动作分支与契约枚举 |

## 二、分阶段实施步骤

每个阶段均按可验证交付结果验收，完成后再进入下一阶段。

### Phase 0：瘦身与工具面收敛（已完成）

**交付结果**：已按计划完成全部剥离、删除、接口收敛、打包清理与文档同步——共享工具迁至 `src/starbridge/core/json_io.py`、`src/starbridge/core/javadoc.py`、`src/starbridge/bridge/runner/java_runtime.py`（`java_literal`）与 `session_bridge.py`（`ModificationRejected`）；`src/starbridge/` 源码从 17,961 行（53 文件）降至 9,706 行（37 文件，-46.0%），Java 从 4,279 行（7 文件）降至 716 行（4 文件，-83.3%），移除约 9.4 MiB 静态 JSON 与 10 个 `structured` 方法（剩余 21 个业务方法、5 个能力组、1 个 `starbridge://contract` 资源承载 `capabilities`）；`objects.gui_locations` 已改用 `SimulationProcessNode` + `child_path` 脱离旧 `object_id` 依赖。验证通过：常规环境 + 2612 `ccmpython3` 共 152 项单元测试全部通过、2612 `javac` 模板编译通过、`scripts/release_version.py` 通过、8 篇旧技术文档归档至 `docs/archive/` 且活动文档审计零报错。

**目标**：彻底移除在 2612 上失效的旧结构化层，保证通用主路径、2612 网关、文档检索与工作记忆全部测试通过，显著精简包体积与接口面。

1. **剥离公用基础代码并解除耦合**：按上表迁出 `read_json`、`java_literal`、`same_value`、`ModificationRejected` 和 `javadoc.py`，清理 `environment.py`、`session_bridge.py`、`macro_execution.py`、`interface_contract.py` 与 `recipes.py` 对旧模块的引用。
2. **删除旧结构化目录、运行时发现与独立 File Bridge 代码及数据**：
   - Python 模块：`src/starbridge/core/catalog.py`、`catalog_bundle.py`、`coverage.py`、`discovery.py`、`discovery_policy.py`、`discovery_rules.py`、`discovery_write.py`、`execution.py`、`objects.py`、`snapshot.py`；`src/starbridge/bridge/runner/file_bridge.py`、`modifier.py`；`src/starbridge/tools/catalog/catalog.py`（迁移 `javadoc.py` 后清理空目录）；
   - Java 模板：`src/starbridge/bridge/java/BridgeFileMacro.java`、`CatalogRuntime.java`、`DiscoveryRuntime.java`；
   - 静态目录数据：`src/starbridge/catalogs/2510/` 与 `src/starbridge/catalogs/2602/` 下全部 10 个 JSON 文件（约 9.4 MiB）；
   - 根兼容入口与过时校验脚本：`bridge/runner/file_bridge.py`、`tools/catalog/catalog.py`、`tools/validation/discovery_acceptance.py`、`discovery_contract_checks.py`、`discovery_java_contracts.py`、`discovery_write_contracts.py`。
3. **收敛 MCP / CLI / Service 公开接口**：
   - 移除 `structured` 能力组的 10 个方法（`get_capabilities`、`find_objects`、`browse_tree`、`search_settings`、`relocate_object`、`describe_object`、`read_properties`、`modify_property`、`execute_operation`、`inspect_session`）及资源 `starbridge://catalog/{release}`；
   - 若外部客户端仍需探测通用执行引擎与版本能力，在 Phase 0 实现时明确是保留精简版 `get_capabilities`（放入 `work` 或 `reference`）还是统一由 `get_contract` 提供；
   - 业务方法数从 31 个收拢至约 20–21 个后，同步评估简化 `interface_exposure.py` 分组与说明，减少不必要的展开轮次。
4. **同步打包与分发配置**：
   - `pyproject.toml`：移除 `starbridge-file`、`starbridge-catalog` CLI 入口及 `catalogs/*/*.json`、`catalogs/*/generated/*.json` 包数据配置，更新项目描述；
   - `MANIFEST.in`：移除 `bridge/runner/file_bridge.py`、`tools/catalog/catalog.py`；
   - `package.json`：移除 `src/starbridge/catalogs/**/*.json`。
5. **Phase 0 验收门禁**：
   - 常规环境运行 `python3 -m unittest discover -s tests -v` 全部通过（覆盖网关契约、Java 预编译、凭据、会话恢复、记忆与敏感信息检查）；
   - 使用 2612 随附 `ccmpython3` 运行 `test_gateway_runtime.py` 全部通过；
   - 运行 `python3 scripts/release_version.py` 校验版本元数据一致；
   - 运行文档审计脚本确认同步后的活动技术文档无断链或失效源码路径。

### Phase 1：2612 `python_gateway` 一等公民化（已完成）

**交付结果**：已全部落地并通过离线与实机 2612 验收——
- **默认引擎**：本机 2612 纯 `code` 请求省略 `engine` 时自动选用 `python_gateway`（含 Java 字段或非 2612 维持 `java_batch`），有效引擎绑定进 `request_id` 指纹，会话元数据返回 `default_engine`；
- **Python 配方与工作记忆**：`execute_recipe` 支持 `engine` 与 `release_gateway`，7/8 内置配方补齐原生 `python_gateway` 实现（保留自动保存预检与 `CREATE_NEW` 不覆盖保护），`objects.gui_locations` 在 2612 默认 `java_gateway`；工作记忆及 `memory_safety.py` 扩展支持 Python 配方并拦截其中凭据；
- **GUI 释放优化**：外部 GUI 默认空闲释放缩短为 5.0 秒（支持 `open_session(..., gateway_idle_seconds=...)` 及环境变量覆盖），新增 `release_gateway(session_id)`（共 22 个业务方法）与 `execute_macro`/`execute_recipe` 的 `release_gateway=true` 同锁原子释放；
- **验证通过**：164 项离线 + 2612 `ccmpython3` 单测全部通过；本机 STAR 2612 Build `21.06.007-R8` 后台实测（`channel.sim` 副本）：冷连 4.21 s、热读中位 4.47 ms、`solver.status` 26.31 ms、`report.export` 38.84 ms（重复目标拒绝）、`solver.step` 34.54 ms（迭代 5→6）、`objects.gui_locations` 908 ms（`java_gateway`）、内联与显式释放网关 0.63–0.73 s（RSS 从 970→455 MiB 完整回收）；隔离 Xvfb 2612 GUI 实测：普通 GUI 接入默认 `python_gateway` 读取成功，显式 `release_gateway` 0.73 s 释放且原 GUI 与服务保持存活。

**目标**：让 2612 会话的日常探索、读写与高频内置/记忆配方默认享受 10 ms 级常驻网关，并进一步降低 GUI 协同时的窗口占用感。

1. **默认引擎切换策略**：
   - 当会话绑定到本机 STAR 2612 且请求为纯 `code` 步骤（不含完整 Java `macro` 源码、不传 `working_directory`、`imports`、`declarations`）且调用方未显式指定 `engine` 时，评估并切换为默认 `python_gateway`（或在契约中给出清晰可预测的默认规则）；
   - 保留 `java_gateway`（JVM 内大循环/复杂 Java 重载）与 `java_batch`（完整宏、显式 JAR、指定工作目录及 2602/2510 旧版）的显式选择，确保请求指纹与历史凭据兼容规则不发生歧义。
2. **配方与工作记忆接入网关**：
   - 为 `execute_recipe` 增加可选 `engine` 支持，并扩展内置配方与工作记忆 `recipe` schema 以支持 Python 步骤（与既有 Java 配方并存）；
   - 将高频内置配方（`solver.status`、`solver.step`、`solver.run`、`mesh.generate`、`plot.export`、`table.export`、`report.export`）补齐 `python_gateway` 版本，保留自动保存预检查和导出 `CREATE_NEW` 不覆盖保护，避免高频调用仍触发 6–7 秒 `java_batch` 冷启。
3. **优化 GUI 会话的网关释放体验**：
   - 外部 GUI 会话的空闲释放时长（当前在 `gateway_worker.py` 固定为 8 秒）改为可配置并评估适当缩短（如 3–5 秒），同时支持在成批操作完成后显式即时释放网关（仅退出网关客户端，不关闭会话、不断开 `external` 绑定），减少 GUI 显示 `Batch Running` 的体感时间。
4. **Phase 1 验收门禁**：
   - 补充引擎默认选择、Python 配方校验/执行、显式释放网关的离线单元测试；
   - 在本机 STAR 2612 普通 GUI 与自有后台会话上实测默认引擎读写、Python 配方执行、GUI 释放与超时/异常恢复，记录实测结果。

### Phase 2：攻克准备成本与端到端提速（已完成）

**交付结果**：已全部落地并通过离线测试、三端打包装箱与实机 2612 端到端验收——
- **可复用 Python 辅助模块（`helpers`）**：在 `execute_macro` 新增 `helpers` 参数（限 `python_gateway`，支持内置 `"cfd"` 及本地 `.py` 绝对路径，最多 16 个、每文件上限 256 KiB、派发前编译并按 SHA-256 纳入 `request_id` 指纹、按请求隔离在独立 `types.ModuleType` 中不污染 `sys.modules`）；内置 `src/starbridge/helpers/cfd.py` 提供 12 个防御性 CFD 辅助函数并在 `get_contract().capabilities.generic_execution.builtin_helpers` 声明；
- **领域工作流 Skill 与打包同步**：新增 `skills/starbridge-starccm/SKILL.md` 与 `agents/openai.yaml`（通过 `agent-skill-standard` `audit_skills.py --strict` 零错误零警告），保留 `skills/starbridge-install-test/`；更新 `package.json`、`.claude-plugin/plugin.json`、`.codex-plugin/plugin.json` 并经 `scripts/dsh_local_install.py --pack-only` 实测确认 `.tgz` 正确包含 `skills/starbridge-starccm/*` 与 `src/starbridge/helpers/cfd.py` 且不含已删除目录 JSON；
- **实机 STAR 2612 Build `21.06.007-R8` 端到端验收**（临时副本，事后清理干净且原件 SHA-256 未变）：
  - **工作流 A（后台批量，8 轮调用，总墙钟 18.091 s）**：`open_session` 11.411 s（RSS 451.3 MiB）→ `helpers=["cfd"]` 全量摘要冷连 4.376 s（RSS 962.4 MiB，且验证 `get_field_function` 缺失返回 `None` 不静默创建）→ `"cfd"` + 自定义 `.py` 辅助模块创建 `<1 deg>` 全局角度参数并回读 47.37 ms → `solver.step(1)` 35.50 ms（迭代 5→6）→ `report.export` 23.04 ms → `bulk_doubles` 读 6 点历史 15.45 ms（5 次热操作合计仅 **121.36 ms**）→ `release_gateway` 1.38 s（RSS 回落至 456.0 MiB）→ `close_session`；
  - **工作流 B（隔离普通 2612 GUI，3 轮 Bridge 调用，总 Bridge 墙钟 12.268 s）**：`open_session` 接入 7.381 s → 单次 `execute_macro(helpers=["cfd"], release_gateway=True)` 合并完成区域/自动保存检查、区域改名、回读与恢复并在同锁内释放网关（合计 4.886 s，其中网关释放 628.1 ms，原 GUI 进程与 STAR 服务保持存活）→ `close_session` 干净断开；
- **离线验证**：171 项离线 + 2612 `ccmpython3` 单测全部通过、`scripts/release_version.py` 通过、全部活动文档审计零报错零警告。

**目标**：解决历史复杂任务中“单次执行只要几秒，但查 API、拼辅助代码和排错花费数十分钟”的真正瓶颈。

1. **`python_gateway` 可复用 Python 辅助模块机制**：
   - 允许在 `python_gateway` 请求中显式引用可复用的项目级/内置 Python helper 模块（例如通用对象查找、物理量单位读改、监视器/报告汇总），将辅助源码摘要纳入请求指纹，派发前统一语法与路径校验，减少 AI 跨任务重复编写样板代码。
2. **落地真实领域 `SKILL.md`**：
   - 编写面向 STAR-CCM+ 2612 真实算例工作的领域 Skill，沉淀高频坑位与工作规范（对象树与 API 查法、表达式单位如 `<1 deg>`、Py4J 类型与枚举/重载写法、`bulk_doubles` 批量取数、大算例禁止默认复制与自动保存保护、GUI 协同分批执行与释放时机）；
   - 替代或补充当前仅返回固定标记的 `skills/starbridge-install-test/SKILL.md`，并同步三端插件清单。
3. **端到端总耗时实测验收**：
   - 设计并执行至少 1 项真实 GUI 协同修改任务与 1 项后台批量工况/后处理任务，记录端到端墙钟时间、工具调用轮次、API 查阅次数、人工介入次数与内存/磁盘占用，核验是否真正降低完成工程任务的总成本（不以单次 10 ms 热调用代替端到端结论）。
4. **文档、变更日志与本地安装同步**：
   - 更新受影响技术文档、`CHANGELOG.md` 与 `CHANGELOG.zh-CN.md`（写入 `## [Unreleased]`）；
   - 使用 `scripts/dsh_local_install.py` 完成本地 DSH 安装复核。

### 可选 Phase 3（非阻塞候选，待决/按需）

> 以下两项为**待决候选，尚未获立项承诺**，不阻塞 Phase 0–2 交付；视后续真实使用痛点再决定是否启动。

- **多实例端口发现加速（待决）**：优先消费用户显式端口提示与启动命令行过滤，压缩本机运行多个 STAR 实例时 `open_session` 的顺序探测等待（历史实测 3–4 个端口探测耗时 18.95–26.58 秒）。
- **Windows GUI 协同支持（待决）**：抽离当前绑死 Linux `/proc` 进程身份与 `AF_UNIX` `SOCK_SEQPACKET` 的发现与本地控制通道；在 Windows 场景下，可在 GUI Python Console 中提供一行只读的“端口发现辅助命令”（仅输出或写入 `sim.getServerPort()` 与当前算例路径），供外部统一 `pygateway` 接入——即“Console 只做端口发现，执行仍走独立 `pygateway` 隔离”，不把 Console 改造成自动化写入通道。

## 三、受影响文档同步清单与回退路径

### 需同步处理的文档

| 阶段 | 文档位置 | 处理方式 |
|---|---|---|
| Phase 0 | `docs/tech/{catalog,catalog-modifier,catalog-runtime,catalog-versions,runtime-discovery,bridge-file,inspector,modifier}.md` | 随代码移除一并移入 `docs/archive/`（保留原文，机械修正必要相对链接），从 `docs/tech/index.md` 活动表格移出 |
| Phase 0–2 | `docs/tech/{index,architecture,mcp,generic-execution,bridge-session,distribution}.md`、`docs/usage.md` | 同步源码表、方法列表、默认引擎、Python 配方与打包清单 |
| Phase 0–2 | `TODO.md`、`docs/roadmap.md`、`CHANGELOG.md`、`CHANGELOG.zh-CN.md` | 按阶段推进勾选进度，并将面向用户的公开变化记入 `## [Unreleased]` |
| Phase 0–2 | `README.md`、`docs/README.cn.md` | 严格遵循 `AGENTS.md` 规则：出现事实冲突时仅同步修正冲突句；值得新增或删减的内容先提出具体修改草案并征得用户确认后才写入 |
| 冻结不动 | `docs/evidence/*`、`docs/archive/*` | 历史实测与归档文档保持原貌，不改写历史记录 |

### 历史追溯与回退路径

- 旧结构化目录、运行时发现、Inspector 快照与独立 File Bridge 的完整代码、静态 JSON 和验证脚本已完整保留在本地标签 `archive/structured-catalog`（指向 `main` `7eaea1a`）。
- 追溯旧实现：使用 `git show archive/structured-catalog:<path>` 查看任意历史文件；
- 局部恢复或整层回退：基于 `archive/structured-catalog` 创建分支对比或按需迁回，避免在日常开发分支持续背负与 2612 无关的旧代码。

## 四、非目标与约束

- **不改变项目核心定位**：继续遵循 [StarBridge.md](<../specs/spec-2026-11-12-starbridge-requirements.md>) 与 [PHILOSOPHY.md](<../../PHILOSOPHY.md>)，坚持“通用官方 API 能力优先、AI 负责判断、Bridge 负责连接/资料/执行与可靠凭据”。
- **不把 GUI Python Console 当作自动化写入通道**：所有写入操作继续通过带 `request_id` 幂等、半帧防护、禁重发与 `uncertain` 写锁的受控执行通道完成。
- **不提前扩大承诺范围**：未立项的 Windows 改造、语义向量检索或第三方云服务集成不作为本计划完成条件。
- **严守算例与运行安全边界**：不默认复制多 GB 算例，不擅自覆盖用户原始 `.sim` 文件，不静默删除求解数据或关闭用户自有 GUI 进程，遇到未知写入必须经显式核对（`reconcile_execution`）后才能恢复写入。
