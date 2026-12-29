[English][en] | **简体中文**

# 变更记录

面向用户的公开变更记录，按版本倒序排列。

## [Unreleased]

### 新增

- 为 `execute_macro` 增加本机 STAR-CCM+ 2612 可选会话网关引擎（`python_gateway` 与 `java_gateway`），支持 GUI 与自有后台会话复用、通过 `bulk_doubles` 批量取回 `double[]` 数组及跨进程请求恢复。
- 为 `record_memory` 和 `update_memory` 增加写前认证凭据与密钥拦截检查，拒绝时只返回安全字段位置与类别，不回显原文。
- 分离工作记忆中的可复用知识与精简案例证据（新增 `get_memory_evidence`），并提供旧混合记录的显式迁移与备份支持。
- 为宏执行与凭据查询增加 `compact`/`full` 结果传输视图（`result_view`）、为 `list_recipes` 增加短索引与源码读取模式，并在会话与宏结果中增加只读登记进程资源摘要（`resources`）。
- 新增本地 DSH 快照安装脚本（`scripts/dsh_local_install.py`）与多端版本号核对同步脚本（`scripts/release_version.py`）。

### 修复

- 按实际检测到的 STAR-CCM+ 版本为 2612 新建后台服务选用 `-assignport` 参数（旧版本与接入已有服务继续使用 `-port`）。

[en]: CHANGELOG.md
