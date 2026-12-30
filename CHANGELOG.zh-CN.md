[English][en] | **简体中文**

# 变更记录

面向用户的公开变更记录，按版本倒序排列。

## [Unreleased]

### 调整

- 按统一文档规范整理仓库文档布局：新增统一入口 `docs/index.md` 与独立发版指南 `docs/releasing.md`，将 `docs/tech/mcp.md` 提升为 `docs/reference.md`，将 `StarBridge.md` 迁入 `docs/specs/spec-2026-11-12-starbridge-requirements.md`，将 `CLAUDE.md` 软链接替换为含 `@AGENTS.md` 的普通文件，将渠道与发布状态收敛为单点真相，并清理活动文档相对 `v0.2.0`（`dev @ 3bdca02`）的事实漂移。
- 清空内置工作记忆种子证据中易失效的仓库内部文档路径（`references: []`），并在记忆接口契约与文档中明确 `evidence.references` 应填写运行期可解析的稳定引用（官方 STAR-CCM+ API 类/方法名、用户指南主题、公开 URL 或执行 `request_id`/`evidence` 标识）。

### 移除

- 移除跨仓库推送的 Vibekits 市场同步工作流（`.github/workflows/release-vibekits.yml`）与脚本（`scripts/sync_vibekits_release.py`）；市场快照改由 `Laxpud/my-awesome-vibekits` 从正式 GitHub Release 集中拉取同步。

## [0.2.0] - 2026-12-30

### 破坏性变更

- 移除旧静态属性目录、运行时 Bean 发现、Inspector 快照与独立 File Bridge 层，一并移除 10 个 `structured` MCP/CLI 方法（`get_capabilities`、`find_objects`、`browse_tree`、`search_settings`、`relocate_object`、`describe_object`、`read_properties`、`modify_property`、`execute_operation`、`inspect_session`）、`starbridge://catalog/{release}` 资源、`execute_macro` 的 `object_parameters` 绑定以及 `starbridge-file` / `starbridge-catalog` CLI 入口。完整旧实现留档于标签 `archive/structured-catalog`。
- `execute_recipe` 拒绝执行仍声明 `type: "object_reference"` 的旧 `memory:*` 配方（原记忆记录仍可通过 `get_memory` 正常读取）。

### 新增

- 新增原生 Antigravity 插件适配（`.antigravity-plugin/plugin.json`、仓库根目录 `mcp_config.json` 通过 `${PLUGIN_ROOT}` 复用共享启动器 `integrations/plugin/launch.py`，以及纯净目录安装脚本 `scripts/antigravity_local_install.py`），同步纳入 `scripts/release_version.py` 与 `MANIFEST.in`，并补充 Antigravity 本地安装与校验文档（`my-awesome-vibekits` 市场同步仍面向 Codex / Claude Code / DSH 三端）。
- 为 `python_gateway` 的 `execute_macro` 增加 `helpers` 可复用 Python 辅助模块参数（支持内置 `"cfd"` 辅助包 `src/starbridge/helpers/cfd.py` 与本地 `.py` 绝对路径，派发前语法编译、按 SHA-256 纳入 `request_id` 指纹、按请求隔离加载且不污染 `sys.modules`），并在 `get_contract`（`capabilities.generic_execution.builtin_helpers`）中暴露内置列表。
- 新增 STAR-CCM+ 2612 领域工作流 Skill `skills/starbridge-starccm/`（`SKILL.md` 与 `agents/openai.yaml`），覆盖统一网关选型、`helpers=["cfd"]`、GUI 释放、单位表达式、场函数静默创建防坑、自动保存/防覆盖与工作记忆规范，并纳入四端分发清单。
- 新增 `release_gateway(session_id)` 业务方法（收敛后的公开接口共 22 个业务方法、5 个能力组），并在 `execute_macro` 与 `execute_recipe` 增加可选 `release_gateway=true` 标志，支持执行完毕后立即释放常驻网关而不关闭会话或原 GUI。
- 支持通过 `open_session(..., gateway_idle_seconds=...)` 与环境变量（`STARBRIDGE_GUI_GATEWAY_IDLE_SECONDS`、`STARBRIDGE_OWNED_GATEWAY_IDLE_SECONDS`）配置网关空闲释放时长，并将外部 GUI 默认空闲释放从 8 秒缩短至 5 秒。
- 为 8 个内置配方中的 7 个（`solver.status`、`solver.step`、`solver.run`、`mesh.generate`、`plot.export`、`table.export`、`report.export`）补齐原生 `python_gateway` 实现（保留自动保存预检与 `CREATE_NEW` 不覆盖保护），并扩展工作记忆配方及写前密钥检查以支持 Python 配方。
- 为 `execute_macro` 增加本机 STAR-CCM+ 2612 可选会话网关引擎（`python_gateway` 与 `java_gateway`），支持 GUI 与自有后台会话复用、通过 `bulk_doubles` 批量取回 `double[]` 数组及跨进程请求恢复。
- 为 `record_memory` 和 `update_memory` 增加写前认证凭据与密钥拦截检查，拒绝时只返回安全字段位置与类别，不回显原文。
- 分离工作记忆中的可复用知识与精简案例证据（新增 `get_memory_evidence`），并提供旧混合记录的显式迁移与备份支持。
- 为宏执行与凭据查询增加 `compact`/`full` 结果传输视图（`result_view`）、为 `list_recipes` 增加短索引与源码读取模式，并在会话与宏结果中增加只读登记进程资源摘要（`resources`）。
- 新增本地 DSH 快照安装脚本（`scripts/dsh_local_install.py`）与多端版本号核对同步脚本（`scripts/release_version.py`）。

### 调整

- 本机 STAR-CCM+ 2612 会话在省略 `engine` 时，纯 `code` 的 `execute_macro` 请求及支持 Python 网关的 `execute_recipe` 请求默认自动选用 `python_gateway`（仅支持 Java 的 `objects.gui_locations` 自动选用 `java_gateway`），有效引擎纳入 `request_id` 指纹并在会话元数据中返回 `default_engine`。
- 将公开 MCP/CLI 业务方法收敛至 22 个（5 个能力组：`work`、`api`、`memory`、`recipes`、`reference`，仍由 3 个按需入口承载），将能力汇总迁入 `get_contract` 与 `starbridge://contract` 的 `capabilities` 字段，并在 `discover_installations` 中报告 `gateway_available`。
- 调整内置 `objects.gui_locations` 配方，改为从当前 `Simulation` 根节点 `SimulationProcessNode` 按可选 `child_path`（`java_class`/`name`）与 `property_name` 定位，不再依赖 `object_id` 或 `DiscoveryRuntime`。
- 移除 `session_bridge.py` 中的旧 `inspect`/`describe`/`read`/`modify` 子命令（`start` 的 `--catalog-release` 改为 `--release`），并将中文 README 路径从 `docs/README.cn.md` 规范化至仓库根目录 `README.zh-CN.md`。

### 移除

- 移除 STAR-CCM+ `2510` / `2602` 随包静态目录 JSON（约 9.4 MiB）、`BridgeFileMacro.java`、`CatalogRuntime.java`、`DiscoveryRuntime.java`、过时的 `tools/validation/discovery_*.py` 脚本以及冗余的 `skills/starbridge-install-test/` 测试 Skill（由 `skills/starbridge-starccm/` 替代）；将旧结构化/文件桥接文档与过时快照归档至 `docs/archive/`。

### 修复

- 按实际检测到的 STAR-CCM+ 版本为 2612 新建后台服务选用 `-assignport` 参数（旧版本与接入已有服务继续使用 `-port`）。

[en]: CHANGELOG.md
