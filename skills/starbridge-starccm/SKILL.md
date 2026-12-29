---
name: starbridge-starccm
description: "通过 StarBridge 操作、检查、修改、运行或导出本机 STAR-CCM+（尤其是 2612）仿真算例、查询所选安装官方 Javadoc/用户指南、管理 GUI 协同或后台会话与工作记忆时使用（Use when inspecting, modifying, meshing, solving, or exporting local STAR-CCM+ simulations via StarBridge MCP/CLI）。仅测试 Skill 安装加载（改用 starbridge-install-test）或处理与 STAR-CCM+ 无关的普通代码/文档任务时不使用（Do not use when only testing skill loading or working on non-STAR-CCM+ tasks）。"
disable-model-invocation: false
---

# StarBridge STAR-CCM+ 算例工作流

指导 AI 通过 StarBridge 三个稳定 MCP 入口（`expand_capabilities`、`query`、`execute`）或同源 JSON CLI，安全、低往返地完成本机 STAR-CCM+ 算例任务。

## 1. 会话接入与按需展开

- **按需展开接口**：先用 `expand_capabilities` 只展开当前所需分组（`work`、`api`、`memory`、`recipes`、`reference`）或少量方法名；不要默认拉取全部契约。
- **优先复用已有会话**：已有 `session_id` 先查 `session_status`；只有 `.sim` 文件时用 `open_session(input=...)` 优先接手已打开的匹配 GUI/服务，无匹配才启自有后台服务；无保存路径的 GUI 算例传 `port` + `project_dir`；从零建模传 `create=true` + `project_dir`。
- **不反复开关算例**：连续读取、修改和验证复用同一 `session_id`，避免重复支付数十秒加载开销。

## 2. 执行引擎选型与 2612 统一网关

GUI 协同与后台任务**统一走受管会话网关**；**禁止**把 STAR 2612 GUI 原生 Python Console 当作自动化写入通道（其 `DualConsole` 无外部 IPC、吞异常混入纯文本输出且与用户 GUI 共享 JVM 缺乏崩溃隔离）。

| 场景 | 引擎选择 | 做法与边界 |
|---|---|---|
| 本机 2612 日常探索、读写回读、参数/边界/报告/监视器批量操作 | `python_gateway`（**纯 `code` 省略 `engine` 即默认**） | 把相关读、判断、改与回读合并为单次 `execute_macro` 的多步骤；优先传 `helpers=["cfd"]` 复用内置辅助函数；取 Java `double[]` 用 `bulk_doubles(arr)`（最多 100 万有限值），**不用** `list(arr)` 逐项 RPC。 |
| 网格/求解/导出/标准 GUI 树路径等高频动作 | `execute_recipe`（2612 自动选最优引擎） | 7 个内置配方（`solver.status/step/run`、`mesh.generate`、`plot/table/report.export`）在 2612 默认走 `python_gateway`；`objects.gui_locations` 自动走 `java_gateway`。 |
| JVM 内大对象遍历、Py4J 重载歧义、已有 Java 方法体 | 显式传 `engine="java_gateway"` | 复用常驻网关 JVM，由安装 JDK 预编译加载；不支持 `working_directory` 或完整 `macro`。 |
| 原样完整 `StarMacro` 源码、显式辅助源码/JAR、自定义 `working_directory`、或 2602/2510 旧版 | `engine="java_batch"`（非 2612 或含完整宏时默认） | 每次派发启动独立临时客户端。 |

### 内置 `cfd` 辅助模块与项目辅助脚本

- 传入 `helpers=["cfd"]` 后，步骤内可直接调用 `helpers.cfd.*`（或 `helpers["cfd"]`），免去手写样板代码：
  - 安全查找：`has_object(manager, name)`、`find_object(manager, name)`、`get_field_function(sim, name)`
  - 物理量读写：`read_quantity(quantity)`、`set_quantity(quantity, value, unit=None, *, sim=None)`、`set_definition(quantity, definition, unit=None, *, sim=None)`
  - 算例摘要：`summarize_regions(sim)`、`summarize_continua(sim)`、`summarize_reports(sim)`、`summarize_monitors(sim)`、`list_parameters(sim)`、`autosave_status(sim)`
- 需要复用项目自定义辅助函数时，将本地 `.py` 绝对路径加入 `helpers`（派发前做语法检查并按 SHA-256 纳入 `request_id` 指纹，改文件后必须换新 `request_id`）。

### GUI 协同释放规则

- 外部 GUI 会话连接网关期间窗口可能短暂显示 `Batch Running`，空闲默认 **5 秒**自动释放（可通过 `open_session(..., gateway_idle_seconds=...)` 或环境变量 `STARBRIDGE_GUI_GATEWAY_IDLE_SECONDS` 调整）。
- 在外部 GUI 完成一组操作后，**在最后一次 `execute_macro` / `execute_recipe` 传 `release_gateway=true`**，或显式调用 `release_gateway(session_id)` 立即释放网关与客户端 JVM 内存，同时保持会话与原 GUI 窗口存活。

## 3. STAR-CCM+ 高频坑位与安全红线

- **表达式单位语法**：带单位数值写成 `<1 deg>`、`<0.02 m/s>`，**不要**写成 `1 <deg>`。
- **场函数静默创建陷阱**：`sim.getFieldFunctionManager().getFunction(name)` 在缺失时可能静默创建派生场函数。**不做**直接 `getFunction` 探测，**改用** `helpers.cfd.get_field_function(sim, name)` 或先 `hasObject(name)` / `hasFunction(name)`。
- **Py4J 类与枚举引用**：Python 中用 `macro.getJavaClass('star.material.SingleComponentGasModel')` 替代 Java `.class`，用 `macro.jvm().star.common.<Enum>.<VALUE>` 访问枚举或静态字段；不确定签名或继承关系时，用 `search_api` / `read_api`（同类多成员用 `members=[...]`）或 `search_guide` / `read_guide` 查所选安装文档，不凭猜测硬试。
- **自动保存与防覆盖保护**：网格/求解配方默认 `allow_existing_autosave=false`，遇已有自动保存会拒绝且不擅自改用户配置；内置导出使用原子 `CREATE_NEW`，不覆盖已有文件。
- **大算例与保存红线**：不默认复制多 GB `.sim` 算例；不擅自覆盖用户原始 `.sim` 文件或删除网格/求解数据；外部 GUI 会话结束只调用 `close_session` 断开（不终止用户窗口）；自有后台有未保存改动时先请示保存或明确授权 `discard=true`。
- **失败与未知写入恢复**：`effect=read` 仅用于不改算例且不写文件的步骤，写任何诊断/导出文件必须标 `effect=mutate`。遇超时、崩溃或写后抛错进入 `uncertain` 时，**禁止**重发写操作或换引擎重试：先用 `get_execution` 与 `read_execution_artifact` 核对凭据和只读回查实际状态，确认后再调用 `reconcile_execution` 恢复写入。

## 4. 工作记忆规范

- 遇到不熟悉的 STAR API、版本差异或工程约定前，先用少量关键词查 `search_memory`；命中后再用 `get_memory` 读完整方法，不必先读案例证据（仅追溯时读 `get_memory_evidence`）。
- 沉淀新经验时，用 `record_memory` / `update_memory` 只保存可迁移的问题、适用条件、调用顺序、Python/Java 配方与限制（知识与精简 `evidence` 分开），**禁止**写入认证凭据、个人隐私或未授权项目机密。

## 5. 交付核对

任务结束回复用户前确认：
1. 逐项核对 `execution.steps[].status` 与真实回读值（`result_view="compact"` 有省略时用 `get_execution(result_view="full")` 补读），不把顶层 `ok` 或入口返回当成物理正确或求解收敛；
2. 外部 GUI 会话已通过 `release_gateway=true` 或 `release_gateway(session_id)` 交还窗口控制；
3. 向用户报告 `session_state.resources`、保存状态（内存修改 / 已写回 / 已另存路径）及会话保留或断开边界。
