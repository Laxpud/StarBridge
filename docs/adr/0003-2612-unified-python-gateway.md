# 0003：采用 STAR-CCM+ 2612 统一独立 Python 网关并移除旧结构化层

状态：已接受（替代 [ADR 0001](0001-runtime-discovery.md)，部分替代 [ADR 0002](0002-plugins-sessions-and-storage.md)）。

日期：2026-12-29

关联：[当前架构](../tech/architecture.md) · [会话网关](../tech/bridge-session.md) · [2612 网关实测证据](../evidence/gateway-2612.md) · [归档重构计划](../archive/plan-2026-12-29-2612-unified-gateway-refactor.md)

## 背景

StarBridge 早期为 STAR-CCM+ 2510/2602 构建了静态属性目录、运行时 Bean 发现、Inspector 快照与独立 File Bridge 层，占全部源码约 41.7%（Java 源码约 82.7%）并附带约 9.4 MiB 静态 JSON，但在 STAR-CCM+ 2612 上完全不生效（`catalog_target=null`、`runtime_discovery=false`）。

另一方面，STAR-CCM+ 2612 随附原生 Python API 与 GUI Python Console，需要明确 GUI 协同与后台执行通道的架构选择，以及如何消除通用宏批处理的 6–7 秒冷启与准备成本。

## 决定

1. **GUI 协同与后台独立执行统一走独立 `-batch pygateway`，不接入 GUI 原生 Python Console**：统一通过受管 `ccmpython3` 启动独立的 `-host localhost -port <P> -batch pygateway -pygatewayport 0 -noexit` 客户端连接目标 STAR 服务；外部 GUI 会话配合默认 5 秒空闲自动释放及显式 `release_gateway` 即时归还窗口与 JVM 内存。
2. **直接移除旧结构化目录、运行时发现、Inspector 快照与独立 File Bridge 层**：剥离仍在通用路径使用的公用工具后，彻底删除旧结构化模块、9.4 MiB 静态 JSON 及 10 个 `structured` 方法（历史完整实现保留在本地 Git 标签 `archive/structured-catalog`），将公开接口收敛为 3 个按需入口承载的 22 个业务方法。
3. **将本机 2612 的 `python_gateway` 确立为默认执行引擎并补齐复用层**：本机 2612 会话省略 `engine` 时，纯 `code` 的 `execute_macro` 与 7/8 内置配方默认走 `python_gateway`（仅 Java 专用场景保留 `java_gateway` / `java_batch`）；提供请求隔离的 Python `helpers`（内置 `"cfd"` 辅助包与本地 `.py` 文件）、Python 工作记忆配方及领域工作流 Skill `skills/starbridge-starccm/`。

## 原因与否定方案

- **否定“GUI 走原生 Python Console + 后台走网关”的双轨方案**：实测 2612 Build `21.06.007-R8` 确认，GUI `Tools > Python Console` 仅通过父子进程私有 `stdin`/`stdout` 管道运行 `DualConsole` NDJSON 协议，无官方外部 IPC，混排标准输出与异常且与人工交互共享可变命名空间；官方 `StarMacro` 默认 Py4J 客户端在传输 EOF 时会静默重发写请求，Py4J 0.10.9.9 亦存在半帧误解码风险；在 GUI 进程内运行 AI 代码缺乏故障隔离，挂死或内存泄漏会直接波及用户未保存窗口。
- **否定“保留旧结构化层但隐藏入口”的折中方案**：2612 已全面转向通用官方 API，继续保留近半数失效代码与 9.4 MiB 静态 JSON 会持续抬高维护和打包成本，并诱使 Agent 退回逐节点浏览的低效模式。

## 后果与代价

- **收益**：`src/starbridge/` 精简约 46%、Java 源码精简约 83%、移除 9.4 MiB 目录数据；本机 2612 热请求降至毫秒级（实测中位 4.5–10 ms，`bulk_doubles` 取 10 万项约 40 ms），同时保留 `request_id` 幂等、禁重发、半帧防护、`uncertain` 写锁与崩溃隔离。
- **代价**：普通 GUI 首次接入独立网关需约 4.2–4.5 秒冷连与约 500 MiB 客户端 JVM 临时内存，执行期间窗口暂显 `Batch Running`（经 5 秒空闲自动释放或约 0.6–0.7 秒显式 `release_gateway` 即归还）；需要跨平台（如 Windows）支持时，仍需后续抽离 Linux `/proc` 与 `AF_UNIX` 通道依赖。
