# 技术文档

[项目入口](../../README.zh-CN.md) · [文档入口](../index.md) · [当前任务](../../TODO.md) · [需求规格](<../specs/spec-2026-11-12-starbridge-requirements.md>)

核对基线：`v0.2.0`（`dev @ 3bdca02`）。StarBridge 以 STAR-CCM+ 2612 统一会话网关（默认 `python_gateway`，支持 `java_gateway`）、Java 批处理兼容路径、离线精准版本资料检索与工作记忆为核心架构。设计取舍见[基本哲学](<../../PHILOSOPHY.md>)与 [ADR 0003](../adr/0003-2612-unified-python-gateway.md)，当前任务见[TODO](<../../TODO.md>)。版本及工作流的实际验证范围以各证据页为准。

先读[当前架构](architecture.md)，了解系统上下文、进程、组件和源码分工，再按下列主题查阅。实现状态与历史实测证据的区别见[接口与文档边界](architecture.md#接口与文档边界)。

## 通用工作流与会话网关

| 文档 | 负责的内容 |
|---|---|
| [MCP 与共享 Core API](../reference.md) | 三个按需入口、22 个业务方法、参数、32 KiB 分页预算、材料读取、JSON CLI 与恢复约定 |
| [通用执行与工作记忆](<generic-execution.md>) | Python／Java 步骤、可复用 `helpers`、完整宏、编译加载、API 与指南用法、凭据，以及分离的知识和精简案例证据；历史运行记录另见[任务依据](<../evidence/generic-execution.md>) |
| [2612 网关验收](<../evidence/gateway-2612.md>) | 普通 GUI 与后台实测、三引擎同字段计时、数组传输、Phase 1–2 端到端实测、驻留成本和故障恢复 |
| [STAR 会话接入](bridge-session.md) | 连接已有 STAR、启动自有服务、2612 网关生命周期、保存、断开及运行数据 |

## 分发维护

- [发行包与插件维护](distribution.md)：随包资源、多端插件入口（Codex / Claude Code / DSH / Antigravity）、共享启动器与宿主 manifest 维护。
- [发版与渠道流程](../releasing.md)：分支与版本策略、6 处版本同步、各渠道发布状态与发版前后检查清单。

## 架构决策（ADR）

- [ADR 0003](../adr/0003-2612-unified-python-gateway.md)：采用 STAR-CCM+ 2612 统一独立 Python 网关并移除旧结构化层（已接受）。
- [ADR 0002](../adr/0002-plugins-sessions-and-storage.md)：三端插件、会话复用、存储和运行简化（部分被 ADR 0003 替代）。
- [ADR 0001](../adr/0001-runtime-discovery.md)：早期运行时对象树与属性发现决策（已被 ADR 0003 替代）。

## 已归档旧文档与历史复查

旧结构化目录、运行时发现、Inspector 快照与独立 File Bridge 代码及 9.4 MiB 静态 JSON 已从主干移除，完整历史实现保留在标签 `archive/structured-catalog`（提交 `7eaea1a`）。相关历史文档均已归档至 `docs/archive/` 供追溯，不再作为当前架构或计划承诺：

- 结构化与文件桥接原技术说明：[目录版本选择](<../archive/catalog-versions.md>) · [离线目录工具](<../archive/catalog.md>) · [目录描述与读取](<../archive/catalog-runtime.md>) · [目录修改](<../archive/catalog-modifier.md>) · [运行时发现](<../archive/runtime-discovery.md>) · [文件 Bridge](<../archive/bridge-file.md>) · [Inspector 快照](<../archive/inspector.md>) · [旧修改入口迁移](<../archive/modifier.md>)（对应旧实测证据已移入 `docs/archive/evidence/`）。
- 已完成计划、历史快照与早期调研：[2612 统一网关与架构瘦身计划](<../archive/plan-2026-12-29-2612-unified-gateway-refactor.md>) · [2026-11-10 目标/差距快照](<../archive/spec-2026-11-10-10-07.md>) · [2026-10-20 早期参考项目调研](<../archive/references-2026-10-20.md>) · [2026-11-04 读取覆盖复查](<../archive/evidence/2026-11-04-read-coverage-recheck.md>) · [旧读取覆盖与性能改进分析](<../archive/read-coverage-and-performance.md>) · [旧分发规格](<../archive/spec-2026-11-03-14-23.md>) · [旧分发计划](<../archive/plan-2026-11-03-14-23.md>)。

用户安装和客户端接入见[分发说明](<../distribution.md>)，日常任务见[使用说明](<../usage.md>)。
