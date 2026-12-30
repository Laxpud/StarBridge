# 路线图

[返回项目入口](../README.zh-CN.md) · [文档入口](index.md)

## 已完成里程碑

- [三端插件、会话接入与运行简化](archive/milestone-2026-11-04-12-33-plugins-sessions-and-interface.md)

<a id="分发与-harness-接入"></a>

- [分发与 Harness 接入（本地交付）](archive/milestone-2026-11-03-18-17-distribution.md)

<a id="运行时对象树与属性发现"></a>
<a id="通用规则驱动的受控写入迁移"></a>

- [运行时对象树与属性发现、通用规则驱动的受控写入迁移](archive/milestone-2026-10-30-15-28-runtime-discovery-and-writes.md)
- [MCP 与共享 Core API](archive/milestone-2026-10-29-17-30-mcp.md)
- [版本目录与通用读写基础、代表性扩展及 2510 版本绑定](archive/milestone-2026-10-29-17-27-catalog-foundations.md)
- [Inspector 对象快照](archive/milestone-2026-10-28-15-29-inspector.md)
- [后台常驻会话与临时客户端](archive/milestone-2026-10-21-10-08-background-session.md)
- [文件 Bridge 原型](archive/milestone-2026-10-21-10-02-file-bridge.md)

## 当前里程碑

[按最新需求重构 AI 宏工作流](<../TODO.md>)：2612 统一网关与架构瘦身 Phase 0–2 已完成（见[归档计划](<archive/plan-2026-12-29-2612-unified-gateway-refactor.md>)与[ADR 0003](<adr/0003-2612-unified-python-gateway.md>)），当前聚焦多样真实生产任务验证与恢复边界。任务详情只在 TODO 维护；下列 Backlog 候选均为未承诺项，不自动进入当前阶段。

## Backlog

### 多实例端口发现加速（待决）

价值：压缩本机同时运行多个 STAR 实例时 `open_session` 的顺序端口探测等待（历史多端口探测可达 19–27 秒）。

初步思路：优先消费显式端口提示与启动命令行精确过滤，避免对无关监听端口发起探测客户端；保持“未决不为零不自动新开服务”的安全约束。

### Windows STAR-CCM+ 2612 GUI 协同支持（待决）

价值：服务运行在 Windows 工作站上的 STAR-CCM+ GUI 工程师，消除当前受管会话仅支持 Linux 的限制。

初步思路：抽离当前绑定 Linux `/proc` 进程身份与 `AF_UNIX` `SOCK_SEQPACKET` 的发现与控制通道；GUI 侧可辅以一行只读的 Python Console 端口发现命令（仅输出或写入 `sim.getServerPort()` 与路径供外部统一 `pygateway` 连接），执行通道仍保持独立 `pygateway` 进程隔离，不将 GUI Console 改造成自动化写入通道。

### 细粒度领域 Skills

价值：在现有通用领域 Skill [starbridge-starccm](<../skills/starbridge-starccm/SKILL.md>) 之上，按高频仿真专题（如 `mesh-setup`、`overset-mesh`、`rotor-case`、`vof-setup`、`solver-setup`）沉淀可复用流程。

待决：先观察 `starbridge-starccm` 与 `helpers=["cfd"]` 在多样真实任务中的复用效果，确认真正需要拆分专题 Skill 时再立项，不预先堆砌模板。

### 基于记忆的个性化 Skill 生成

价值：结合通用 Skill 与用户/项目积累的工作记忆自动提炼个性化工作流。

待决：生成、更新、停用与回退边界尚待讨论，暂不承诺实现；历史构想见[早期设计归档](archive/StarBridge.md#个性化-skill-生成路线)。

### Python 包与 Registry 正式发布

价值：提供固定 PyPI 发行版本与官方 MCP Registry 标准发现入口。

当前状态：各渠道发布状态统一维护在[发版与渠道流程](releasing.md#2-分发渠道与发布状态)，PyPI 与 MCP Registry 外部发布须另行授权，详见[发布准备](releasing.md#发布准备)。

### 已取消方向（归档留痕）

<a id="目录覆盖扩展与版本演进"></a>
<a id="覆盖范围与版本验证"></a>

旧静态属性目录、运行时 Bean 发现与独立 File Bridge 的扩展候选已按 [ADR 0003](<adr/0003-2612-unified-python-gateway.md>) 正式取消，对应代码、9.4 MiB 静态 JSON 与 10 个结构化方法已在 Phase 0 从主干移除（完整源码留档于标签 `archive/structured-catalog`，提交 `7eaea1a`）。旧归档说明保留在 `docs/archive/`（[运行时发现](archive/runtime-discovery.md)、[目录修改](archive/catalog-modifier.md)、[版本说明](archive/catalog-versions.md)）。
