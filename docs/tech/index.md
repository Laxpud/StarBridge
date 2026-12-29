# 技术文档

[项目入口](../README.cn.md) · [当前任务](../../TODO.md) · [需求文档](<../../StarBridge.md>)

本轮完成 2612 统一网关与架构瘦身 Phase 0–2：移除旧静态属性目录、运行时 Bean 发现、Inspector 快照与独立 File Bridge 层，确立本机 2612 默认 `python_gateway`、Python 配方、内置 `cfd` 辅助模块与领域 `starbridge-starccm` Skill。设计取舍见[基本哲学](<../../PHILOSOPHY.md>)，后续工作见[TODO](<../../TODO.md>)，演进步骤与实测结果见[重构计划](<../plans/plan-2026-12-29-2612-unified-gateway-refactor.md>)。版本及工作流的实际验证范围以各项证据为准。

先读[当前架构](architecture.md)，了解系统上下文、进程、组件和源码分工，再按下列主题查阅。架构页记录核对基线；实现状态与历史实测证据的区别见[接口与文档边界](architecture.md#接口与文档边界)。

## 通用工作流与会话网关

| 文档 | 负责的内容 |
|---|---|
| [MCP 与共享 Core API](mcp.md) | 三个按需入口、22 个业务方法、参数、结果、JSON CLI 与恢复约定 |
| [通用执行与工作记忆](<generic-execution.md>) | Python／Java 步骤、完整宏、源码依赖、编译加载、API 与指南、凭据，以及分离的知识和精简案例证据；历史运行记录另见[任务依据](<../evidence/generic-execution.md>) |
| [2612 网关验收](<../evidence/gateway-2612.md>) | 普通 GUI 与后台实测、三引擎同字段计时、数组传输、驻留成本和故障恢复 |
| [STAR 会话接入](bridge-session.md) | 连接已有 STAR、启动自有服务、2612 网关生命周期、保存、断开及运行数据 |

## 分发维护

- [发行包与插件维护](distribution.md)：随包资源、三端入口、共享启动器和发布准备。

## 决策与参考

- [ADR 0001](../adr/0001-runtime-discovery.md)：早期采用运行时对象树与属性发现的决策记录（对应实现已在 Phase 0 停用归档）。
- [ADR 0002](../adr/0002-plugins-sessions-and-storage.md)：三端插件、会话复用、存储和运行简化。
- [参考项目](references.md)：设计来源、可借鉴内容及适用边界。

## 已归档旧文档与历史复查

旧结构化目录、运行时发现、Inspector 快照与独立 File Bridge 代码及 9.4 MiB 静态 JSON 已在 Phase 0 从主干移除，完整实现保留在本地标签 `archive/structured-catalog`（指向 `main` `7eaea1a`）。以下原技术文档移入 `docs/archive/` 保留原文供历史追溯：

- 结构化与文件桥接原说明：[目录版本选择](<../archive/catalog-versions.md>) · [离线目录工具](<../archive/catalog.md>) · [目录描述与读取](<../archive/catalog-runtime.md>) · [目录修改](<../archive/catalog-modifier.md>) · [运行时发现](<../archive/runtime-discovery.md>) · [文件 Bridge](<../archive/bridge-file.md>) · [Inspector 快照](<../archive/inspector.md>) · [旧修改入口迁移](<../archive/modifier.md>)
- [2026-11-04 读取覆盖复查](<../evidence/2026-11-04-read-coverage-recheck.md>)：`5d59f7d` 基线的结构化读取缺口、入口差异、性能观察及当时的会话交接；不代表当前通用宏能力或现存会话状态。
- [旧读取覆盖与性能改进分析](<../archive/read-coverage-and-performance.md>)：保留旧结构化读取方向的分析，已取消作为当前待实施方案；当前方向与差距见[目标/差距快照](<../specs/spec-2026-11-10-10-07.md>)。

用户安装和客户端接入见[分发说明](<../distribution.md>)，日常任务见[使用说明](<../usage.md>)。当前目标见[需求文档](<../../StarBridge.md>)与[目标/差距快照](<../specs/spec-2026-11-10-10-07.md>)；[旧分发规格](<../archive/spec-2026-11-03-14-23.md>)和[旧分发计划](<../archive/plan-2026-11-03-14-23.md>)仅保留历史安排，不是当前实现承诺。
