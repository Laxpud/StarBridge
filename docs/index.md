# 文档入口

本页汇总 StarBridge 的活动文档、架构决策与实测证据，以及历史归档入口。

## 活动文档

| 材料 | 用途 |
| --- | --- |
| [README](../README.md) / [中文 README](../README.zh-CN.md) | 项目定位、核心能力、快速安装与文档导航。 |
| [基本哲学](../PHILOSOPHY.md) | 设计取舍、判断标准与架构边界原则。 |
| [分发与 Harness 接入](distribution.md) | Codex、Claude Code、DSH、Antigravity 多端插件安装与源码／通用接入指南。 |
| [使用说明](usage.md) | 算例接入、按需展开、引擎选型、`helpers`、配方复用、结果视图与恢复流程。 |
| [MCP 与 CLI 契约参考](reference.md) | 3 个按需入口、22 个业务方法、32 KiB 分页预算、执行材料读取与同源 JSON CLI 契约。 |
| [当前工作](../TODO.md) | 当前里程碑目标、完成条件与剩余任务状态。 |
| [路线图](roadmap.md) | 已完成里程碑索引、当前里程碑摘要与未承诺 Backlog。 |
| [需求规格](specs/spec-2026-11-12-starbridge-requirements.md) | 已确认的项目定位、职责边界、通用能力、性能、可靠性与工作记忆要求。 |
| [技术文档索引](tech/index.md) | 当前架构、会话接入、通用执行与工作记忆、发行包与启动器内部维护。 |
| [发版与渠道流程](releasing.md) | 分支与版本策略、多端渠道与发布状态单点真相、发版前后检查清单与 Registry 发布准备。 |
| [变更记录](../CHANGELOG.md) / [中文变更记录](../CHANGELOG.zh-CN.md) | 面向用户的中英双语公开版本变更记录。 |
| [STAR-CCM+ 领域 Skill](../skills/starbridge-starccm/SKILL.md) | 面向 AI 宿主的 STAR-CCM+ 2612 统一网关工作流与高频坑位指引。 |

## 架构决策与实测证据

| 材料 | 说明 |
| --- | --- |
| [ADR 0003](adr/0003-2612-unified-python-gateway.md) | 采用 STAR-CCM+ 2612 统一独立 Python 网关并移除旧结构化层（已接受）。 |
| [ADR 0002](adr/0002-plugins-sessions-and-storage.md) | 多端插件、会话复用、存储和运行简化（部分被 ADR 0003 替代）。 |
| [ADR 0001](adr/0001-runtime-discovery.md) | 早期运行时对象树与属性发现决策（已被 ADR 0003 替代）。 |
| [2612 网关验收](evidence/gateway-2612.md) | STAR-CCM+ 2612 普通 GUI 与后台实测、三引擎同字段计时、数组传输、Phase 1–2 端到端实测与故障恢复。 |
| [历史任务依据](evidence/generic-execution.md) | STAR-CCM+ 2602 / 2510 通用执行、完整源宏、批处理会话与恢复历史实测记录。 |
| [分发与客户端验证记录](evidence/distribution.md) | 各宿主历史安装批次、版本与覆盖边界。 |
| [MCP 与 Core API 验证记录](evidence/mcp.md) | 早期 MCP 握手、目录与生命周期验证历史记录。 |

## 历史归档

- 已完成里程碑索引见[路线图：已完成里程碑](roadmap.md#已完成里程碑)。
- 旧结构化目录、运行时发现、文件桥接原技术说明、已完成计划及历史快照统一索引见[技术文档索引：已归档旧文档与历史复查](tech/index.md#已归档旧文档与历史复查)（对应旧源码留档于标签 `archive/structured-catalog`，提交 `7eaea1a`）。
