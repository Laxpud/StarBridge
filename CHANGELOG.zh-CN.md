[English][en] | **简体中文**

# 变更记录

面向用户的公开变更记录，按版本倒序排列。

## [Unreleased]

### 破坏性变更

- 移除旧静态属性目录、运行时 Bean 发现、Inspector 快照与独立 File Bridge 层，一并移除 10 个 `structured` MCP/CLI 方法（`get_capabilities`、`find_objects`、`browse_tree`、`search_settings`、`relocate_object`、`describe_object`、`read_properties`、`modify_property`、`execute_operation`、`inspect_session`）、`starbridge://catalog/{release}` 资源、`execute_macro` 的 `object_parameters` 绑定以及 `starbridge-file` / `starbridge-catalog` CLI 入口。完整旧实现留档于标签 `archive/structured-catalog`。
- `execute_recipe` 拒绝执行仍声明 `type: "object_reference"` 的旧 `memory:*` 配方（原记忆记录仍可通过 `get_memory` 正常读取）。

### 新增

- 为 `execute_macro` 增加本机 STAR-CCM+ 2612 可选会话网关引擎（`python_gateway` 与 `java_gateway`），支持 GUI 与自有后台会话复用、通过 `bulk_doubles` 批量取回 `double[]` 数组及跨进程请求恢复。
- 为 `record_memory` 和 `update_memory` 增加写前认证凭据与密钥拦截检查，拒绝时只返回安全字段位置与类别，不回显原文。
- 分离工作记忆中的可复用知识与精简案例证据（新增 `get_memory_evidence`），并提供旧混合记录的显式迁移与备份支持。
- 为宏执行与凭据查询增加 `compact`/`full` 结果传输视图（`result_view`）、为 `list_recipes` 增加短索引与源码读取模式，并在会话与宏结果中增加只读登记进程资源摘要（`resources`）。
- 新增本地 DSH 快照安装脚本（`scripts/dsh_local_install.py`）与多端版本号核对同步脚本（`scripts/release_version.py`）。

### 调整

- 将公开 MCP/CLI 业务方法从 31 个收敛至 21 个（5 个能力组：`work`、`api`、`memory`、`recipes`、`reference`，仍由 3 个按需入口承载），将能力汇总迁入 `get_contract` 与 `starbridge://contract` 的 `capabilities` 字段，并在 `discover_installations` 中报告 `gateway_available`。
- 调整内置 `objects.gui_locations` 配方，改为从当前 `Simulation` 根节点 `SimulationProcessNode` 按可选 `child_path`（`java_class`/`name`）与 `property_name` 定位，不再依赖 `object_id` 或 `DiscoveryRuntime`。
- 迁出共用基础设施（`core/json_io.py`、`core/javadoc.py`、`java_runtime.py` 中的 `java_literal`、`session_bridge.py` 中的 `ModificationRejected`），移除 `session_bridge.py` 中的旧 `inspect`/`describe`/`read`/`modify` 子命令（`start` 的 `--catalog-release` 改为 `--release`）。

### 移除

- 移除 STAR-CCM+ `2510` / `2602` 随包静态目录 JSON（约 9.4 MiB）、`BridgeFileMacro.java`、`CatalogRuntime.java`、`DiscoveryRuntime.java` 及过时的 `tools/validation/discovery_*.py` 脚本；将 8 篇旧结构化与文件桥接技术文档移入 `docs/archive/` 归档。

### 修复

- 按实际检测到的 STAR-CCM+ 版本为 2612 新建后台服务选用 `-assignport` 参数（旧版本与接入已有服务继续使用 `-port`）。

[en]: CHANGELOG.md
