# 当前架构

[返回技术入口](<index.md>) · [日常使用](<../usage.md>) · [需求规格](<../specs/spec-2026-11-12-starbridge-requirements.md>) · [当前任务](<../../TODO.md>)

StarBridge 以通用宏执行与 STAR-CCM+ 2612 统一会话网关为核心路径（决策背景见 [ADR 0003](../adr/0003-2612-unified-python-gateway.md)）：本机 2612 会话上的纯代码请求与多数内置配方默认复用会话专属 `python_gateway`（同时支持 `java_gateway`）；完整 Java 宏、指定工作目录及旧版本（2602/2510）使用临时批处理客户端 `java_batch`。旧结构化目录、运行时发现与独立 File Bridge 层已从主干移除并归档至标签 `archive/structured-catalog`。本文说明当前组件如何协作；实际运行范围见[网关验收](<../evidence/gateway-2612.md>)和[历史任务依据](<../evidence/generic-execution.md>)。

## 系统上下文（C4 L1）

```mermaid
flowchart LR
    user[使用者] -->|提出任务与操作范围| host[AI宿主与可选Skill]
    host -->|按需查询资料和执行宏| bridge[StarBridge]
    bridge -->|调用官方API| star[本机STAR-CCM+]
    bridge -->|读取所选版本文档| docs[安装内Javadoc和用户指南]
    user -->|查看结果或共同操作| star
```

AI 负责理解问题、选择 API、编写或复用代码并解释业务结果。StarBridge 提供资料、记忆、会话和执行依据，不把功能限制为预先适配的目录类型，也不自动认证物理正确性。Skill 可以组织任务，但不是调用通用宏的前置条件。

生命周期与执行以实际安装检测、所选安装 JDK 编译（Java 路径）或安装随附 `ccmpython3`（2612 网关路径）及运行时版本／对象身份核对为依据，不再依赖版本静态目录名单。查询不到资料或宏返回，都不能分别等同于 API 不存在或任务全部完成。

## 进程与存储（C4 L2）

```mermaid
flowchart TD
    host[AI宿主] -->|stdio协议| python[StarBridge Python调用进程]
    shell[用户或脚本] -->|另一种入口：JSON CLI| python
    python -->|读取| docs[安装内文档]
    python -->|查询或修订| memory[用户及项目记忆文件]
    python -->|派发前编译| javac[安装JDK编译进程]
    python -->|旧版/完整宏/生命周期：启动| client[临时STAR批处理客户端]
    client -->|连接并执行| server[已有或自有STAR服务]
    python -->|2612 默认：本地控制通道与会话锁| worker[会话专属 ccmpython3]
    worker -->|Py4J| gateway[专属 STAR pygateway 客户端]
    gateway -->|连接并执行| server
    worker -->|核对请求和发布凭据| runtime
    server -->|加载或显式保存| sim[工程目录中的sim文件]
    python -->|身份和逐步凭据| runtime[运行根中的会话与缓存]
```

MCP 服务和 JSON CLI 使用同一 Core；CLI 无需连接 MCP。调度在调用进程内完成，不设全局守护服务。只有选择网关时才按会话启动工作进程。资料查询、记忆查询及执行材料读取不启动 STAR 客户端。

算例操作复用已打开的 STAR 服务；临时客户端结束或[网关退役](<bridge-session.md#2612-网关生命周期>)不自动关闭服务。连接优先复用匹配算例，必要时才启动自有服务并加载原文件，不默认创建保护副本。

运行根默认是 `~/.starbridge`，可用 `STARBRIDGE_HOME` 覆盖；项目记忆仍是显式项目目录中的 `.starbridge/memory/` 覆盖层，可沿用项目约定的共享位置。知识与精简案例证据分别保存，普通检索和读取只处理知识；结构及迁移见[工作记忆](<generic-execution.md#工作记忆的记录与使用>)。源码/JAR 快照、凭据和缓存不是算例备份。存储与清理规则只在[会话说明](<bridge-session.md#运行数据与项目产物>)维护；插件依赖环境的独立位置见[分发维护](<distribution.md>)。

## Python 组件（C4 L3）

```mermaid
flowchart TD
    entry[MCP与JSON CLI] -->|方法和参数| service[Core Service]
    entry -->|按需取得格式| contract[契约与能力展开]
    service -->|安装绑定和资料选择| docs[API与指南读取]
    service -->|搜索读取修订| memory[工作记忆]
    service -->|普通步骤或完整宏| prepare[请求校验和源码冻结]
    service -->|可选方法展开| recipe[参数化方法]
    recipe -->|同一通用执行路径| prepare
    prepare -->|冻结请求| runner[会话Runner]
    runner -->|编译及执行| macro[通用宏执行器]
    runner -->|身份锁和恢复| state[会话状态与凭据]
    service -->|按需结果读取| receipt[凭据和材料读取]
```

### 一次通用请求如何完成

1. Service 校验方法和参数；完整宏的显式源码/JAR 由准备模块读取、摘要并冻结，不递归复制工程。
2. 会话 Runner 管理互斥、进程与加载对象身份。Java 用安装 JDK 预编译后，批处理让 STAR 编译薄启动器，网关则直接加载本次编译的入口。Python 由安装随附的解释器在派发前编译全部步骤，逐步执行并冻结结果。
3. Java 包装器在身份核对通过后开始用户初始化，按步骤记录结果。完整来源宏保持自身构造、路径和 `execute()` 语义，不自动获得包装器的参数或业务结果容器。
4. Python 整理持久凭据，并独立生成 compact/full 传输视图与登记进程资源摘要，不改原凭据、不额外启动客户端。相同请求不重新执行；失败、部分完成或未知结果保留原状态，由调用者核查后决定下一步。详细契约见[通用执行](<generic-execution.md>)。

`python_gateway` 支持通过顶层 `helpers` 参数复用内置 `"cfd"` 辅助包与本地 `.py` 辅助模块；仅 Java 纯代码步骤没有顶层 `sources/classpath` 参数，显式辅助 `.java` 源码与 JAR 属于完整宏步骤。预编译成功的 Java 包装器类族使用本次类目录，其他类型与资源保留父优先。

### 并发与失败边界

Linux 进程身份、会话锁和 Simulation key 帮助确定当前目标，但不阻止 GUI 或另一运行根并发修改算例，不提供跨客户端事务。`effect` 和 `scope` 是调用者声明，不是代码沙箱。编译、初始化、步骤、客户端进程及整个业务任务的完成必须分别判断。

未知写入不会因一次读取成功自动解除，也不自动回滚。通用宏可按已有依据通过 `reconcile_execution` 显式接受当前状态。算法和字段约定见[状态与恢复](<generic-execution.md#完成与恢复>)及[会话身份](<bridge-session.md#身份和失败处理>)。

## 源码对应关系

| 文件或分组 | 职责与关系 |
| --- | --- |
| [cli.py](<../../src/starbridge/cli.py>)、[mcp.py](<../../src/starbridge/mcp.py>)、[MCP 适配器](<../../src/starbridge/interfaces/mcp_server.py>)；包内 `__main__.py`、`__init__.py` | 模块、命令与协议入口；包初始化组织命名空间和版本。 |
| [service.py](<../../src/starbridge/core/service.py>)、[json_io.py](<../../src/starbridge/core/json_io.py>) | 22 个公开业务方法编排（含 2612 默认引擎选择与 `release_gateway`）、结果封套、严格 JSON 读取与值比较辅助。 |
| [interface_contract.py](<../../src/starbridge/core/interface_contract.py>)、[interface_exposure.py](<../../src/starbridge/core/interface_exposure.py>) | 当前调用契约（含 `capabilities` 元数据）、默认三个入口、按任务展开方法格式；不读取业务资料。 |
| [api_docs.py](<../../src/starbridge/core/api_docs.py>)、[guide_docs.py](<../../src/starbridge/core/guide_docs.py>)、[javadoc.py](<../../src/starbridge/core/javadoc.py>) | 安装绑定、官方索引和 HTML 正文解析；保留版本、继承、预算和缺失范围。 |
| [macros.py](<../../src/starbridge/core/macros.py>)、[macro_sources.py](<../../src/starbridge/core/macro_sources.py>)、[python_helpers.py](<../../src/starbridge/core/python_helpers.py>) | 通用请求校验、指纹、完整宏及依赖冻结，以及 `python_gateway` 辅助模块冻结、预编译与 SHA-256 指纹绑定。 |
| [cfd.py](<../../src/starbridge/helpers/cfd.py>) | `python_gateway` 内置 `cfd` 辅助包（安全对象/场函数查找、物理量读写、区域/连续体/报告/监视器/参数/自动保存摘要）。 |
| [recipes.py](<../../src/starbridge/core/recipes.py>)、[memory.py](<../../src/starbridge/core/memory.py>)、[memory_safety.py](<../../src/starbridge/core/memory_safety.py>) | 8 个内置方法展开、工作记忆记录与检索；写前检查常见认证值并生成无原文诊断，不扫描引用或自动执行。 |
| [execution_receipt.py](<../../src/starbridge/core/execution_receipt.py>)、[execution_review.py](<../../src/starbridge/core/execution_review.py>)、[execution_artifacts.py](<../../src/starbridge/core/execution_artifacts.py>) | 凭据读取、已有依据审阅及日志/请求材料的有界窗口读取。 |
| [result_view.py](<../../src/starbridge/core/result_view.py>)、[session_resources.py](<../../src/starbridge/core/session_resources.py>) | 独立于执行的结果传输视图、登记进程 RSS 与保留原因；不改凭据、不自动保存或关闭。 |
| [session_bridge.py](<../../src/starbridge/bridge/runner/session_bridge.py>)、[server_discovery.py](<../../src/starbridge/bridge/runner/server_discovery.py>)、[lifecycle_execution.py](<../../src/starbridge/bridge/runner/lifecycle_execution.py>) | 服务发现、会话锁与状态机（含 `ModificationRejected`）、生命周期宏派发。 |
| [macro_execution.py](<../../src/starbridge/bridge/runner/macro_execution.py>)、[java_runtime.py](<../../src/starbridge/bridge/runner/java_runtime.py>) | 安装库编译、类冲突检查、`java_literal` 渲染、启动器生成与客户端执行。 |
| [gateway_transport.py](<../../src/starbridge/bridge/runner/gateway_transport.py>)、[gateway_worker.py](<../../src/starbridge/bridge/runner/gateway_worker.py>) | 按会话启停与复用、请求核验、控制端和工作进程间的派发与锁传递。 |
| [gateway_runtime.py](<../../src/starbridge/bridge/runner/gateway_runtime.py>)、[gateway_java.py](<../../src/starbridge/bridge/runner/gateway_java.py>)、[python_steps.py](<../../src/starbridge/bridge/runner/python_steps.py>) | 私有客户端握手与禁止重发、预编译入口加载、Python 步骤和批量数组取回。 |
| [StarBridgeLifecycle.java](<../../src/starbridge/bridge/java/StarBridgeLifecycle.java>)、[StarBridgeLaunch.java](<../../src/starbridge/bridge/java/StarBridgeLaunch.java>)、[StarBridgeProgram.java](<../../src/starbridge/bridge/java/StarBridgeProgram.java>) | 生命周期模板、薄启动与任务包装器，分别处理身份／保存、运行加载与逐步初始化／执行凭据。 |
| [GuiPresentation.java](<../../src/starbridge/bridge/java/GuiPresentation.java>) | 官方标准节点模型的路径、属性栏与首层菜单标签；不打开视图或执行动作。 |
| [environment.py](<../../src/starbridge/core/environment.py>)、[session_store.py](<../../src/starbridge/core/session_store.py>) | 安装探测（含 `gateway_available` 与 `javadoc_root`）及会话存储。 |
| [插件启动器](<../../integrations/plugin/launch.py>)、[DSH 适配器](<../../integrations/deepseek-harness/>)、[Codex 声明](<../../.codex-plugin/>)、[Claude 声明](<../../.claude-plugin/>)、[Antigravity 声明](<../../.antigravity-plugin/>)、[Antigravity MCP 配置](<../../mcp_config.json>) | 多端插件分发（Codex / Claude Code / DSH / Antigravity）、共享 Python 环境和宿主配置；提供 [STAR-CCM+ 2612 领域工作流 Skill](<../../skills/starbridge-starccm/SKILL.md>)。 |
| [Python 发行配置](<../../pyproject.toml>)、[依赖锁](<../../uv.lock>)、[资源清单](<../../MANIFEST.in>)、[Registry 元数据](<../../server.json>)、[DSH 包配置](<../../package.json>) | 发行入口、依赖和打包资源，见[分发维护](<distribution.md>)。 |
| [版本同步脚本](<../../scripts/release_version.py>)、[DSH 本地安装](<../../scripts/dsh_local_install.py>)、[Antigravity 本地安装](<../../scripts/antigravity_local_install.py>)、[主分支提交钩子](<../../.githooks/pre-commit>) | 6 处版本统一核对/同步、本地快照与纯净目录试装、默认拦截直接提交到 `main`/`master`。 |
| 根兼容入口：[starbridge.py](<../../starbridge.py>)、[MCP 转发](<../../interfaces/mcp_server.py>)、[会话 Runner 转发](<../../bridge/runner/session_bridge.py>) | 保留旧命令路径，实际实现位于 Python 包内。 |

## 接口与文档边界

- [MCP 与 JSON CLI](<../reference.md>)维护 22 个业务方法、参数、结果与按需入口；能力汇总位于 `get_contract` 与 `starbridge://contract` 的 `capabilities` 字段。
- 旧结构化目录、运行时发现、Inspector 快照与独立 File Bridge 代码和静态 JSON 已在 Phase 0 从主干移除；对应原说明文档已归档至 `docs/archive/`（见[技术文档索引](<index.md#已归档旧文档与历史复查>)），完整历史源码可从标签 `archive/structured-catalog` 查阅。
- [历史任务依据](<../evidence/generic-execution.md>)只记录已做的范围，不随文档同步改写成新验证；当前未完成工作只在[TODO](<../../TODO.md>)维护，目标与方案不冒充当前架构。

## 开发依赖与限制

Python 要求和 MCP 依赖由[发行配置](<../../pyproject.toml>)声明，插件依赖由[锁文件](<../../uv.lock>)固定。STAR 安装、许可证、安装内 JDK 及文档由执行环境提供，不随发行包交付。MCP 进程不会热重载源码；升级后需重启 MCP 连接，但无需因此重新加载已有算例。安装与客户端接入见[分发说明](<../distribution.md>)，完整发版与渠道流程见[发版与渠道流程](<../releasing.md>)。

已验证的常用本地检查命令（在仓库根目录执行）：

```bash
uv run --extra mcp python -m unittest discover -s tests      # 全量离线单元测试
python3 scripts/release_version.py                           # 核对 6 处版本声明一致
python3 scripts/antigravity_local_install.py --stage-only    # Antigravity 纯净包暂存与严格校验
python3 scripts/dsh_local_install.py --pack-only             # DSH 快照打包干跑
python3 ~/.gemini/config/skills/project-docs/scripts/audit_docs.py . --strict  # 文档结构与链接审计
```
