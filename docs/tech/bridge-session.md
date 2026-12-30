# STAR 会话接入

[返回项目入口](../../README.zh-CN.md) · [技术文档](index.md) · [当前架构](architecture.md) · [MCP 契约](../reference.md)

StarBridge 优先连接与目标算例匹配的本机 STAR GUI／服务器；可见候选均完成核对且没有匹配时，才启动自有后台服务并直接加载原算例。探测未完成不会被解释为没有已有会话。连接与生命周期操作不自动保存，也不创建 `working.sim` 或备份副本；通用宏及 STAR 既有自动保存的边界见[通用执行](<generic-execution.md#修改保存与探索的边界>)。本机 2612 会话上的纯代码宏与多数内置配方默认复用会话专属 `python_gateway`（支持 `java_gateway`）；完整 Java 宏、指定工作目录及旧版本（2602/2510）使用临时批处理客户端。客户端退出或网关退役后 STAR 服务继续运行。

需要 Linux、Python 3.11+、可明确定位安装内 JDK／库的 STAR 安装和许可证。共享 CLI、MCP 与会话 CLI 均先检测实际程序版本并核对可选 `release/build` 预期；加载前独立预编译最小生命周期模板，接入后再核对 server 版本与加载对象。不依赖静态目录版本名单，但不代表该版本全部 API 已验证；不替换安装、借用邻近目录或系统 JDK。

## 连接与使用

MCP `open_session` 或共享 CLI 的参数示例：

```json
{
  "input": "/absolute/case.sim",
  "star": "/absolute/STAR-CCM+/star/bin/starccm+"
}
```

返回 `session_id`、`default_engine`（本机 2612 且具备可执行 `ccmpython3` 时为 `python_gateway`，否则为 `java_batch`）及可选 `gateway_idle_seconds`，后续调用原样传回 `session_id`，不再要求调用者创建会话目录。项目位置默认采用算例所在目录，也可用 `project_dir` 指定既有目录。位置在连接时固定，另存为不会迁移项目目录。`open_session` 可选传 `gateway_idle_seconds`（有限正数）为本次会话定制网关空闲释放时长。

自动发现限于同一用户、所选安装的原生进程以及 Linux `/proc` 可见的监听套接字。仅当进程有唯一有效的 `-port P -portrange 1` 声明，且确实拥有正在监听的 P 时，默认只探测 P，不再把同进程的辅助端口一并当作接入端口。依据不足时保留实际监听候选，不猜端口用途；显式 `port` 只选择实际监听该端口的候选。

候选仍须通过只读宏核对实际加载路径、精确版本和 Simulation key，并在探测前后检查进程及监听身份。启动参数中的文件名可能因 GUI 另存而过时，不能代替实际路径读取；Simulation key 也不单独标识不同进程中的实例。同一文件有多个匹配会话时，用 `port` 选择。没有指定端口且需要启动新服务时，自动选择空闲端口；启动时仍用 `-portrange 1` 防止悄悄换端口。远程服务、不可见的进程和不可读的 `/proc` 信息不在完整性保证内。

`connection_discovery` 返回候选数、匹配数、未决数、耗时及详细记录路径。超时、缺失元数据、活动请求或身份变化均保留为未决；未决不为零时拒绝自动启动新服务。应检查记录、已有 `session_status`，或明确目标 `port`，而不是把拒绝当作可安全新开的依据。显式 `create=true` 不执行已有会话探测。

连接没有保存路径的 GUI 算例时，省略 `input`，明确给出 `port` 和 `project_dir`。找不到已有服务会拒绝，不擅自创建空白算例。同一个已登记连接会复用会话 ID、互斥锁和引用世代。

显式从零创建使用 `open_session(create=true, project_dir=...)`，不传 `input`。该模式通过 `-server -new` 创建自有空算例，不复用其他会话、不复制文件、不自动保存。新建服务时，实测版本 2612 的启动器用 `-assignport`，旧版仍用 `-port`；加入已有服务一律用 `-port`。后续在同一会话中执行[通用步骤](<generic-execution.md#选择执行引擎>)。

源码会话 CLI 示例（`start` 可选 `--release` 核对版本预期；`build` 预期核对通过 MCP / JSON CLI 的 `open_session` 传入）：

```bash
python3 bridge/runner/session_bridge.py start '/absolute/case.sim' \
  --star '/absolute/STAR-CCM+/star/bin/starccm+'

# 将返回的 session_id 填入后续命令。
python3 bridge/runner/session_bridge.py status --session-id SESSION_ID
python3 bridge/runner/session_bridge.py save --session-id SESSION_ID
python3 bridge/runner/session_bridge.py save --session-id SESSION_ID \
  --output '/absolute/case-edited.sim'
```

`status` 读取会话记录并核对进程身份，不启动 Java 客户端；`modified` 是最近成功请求的值。读取与修改算例统一通过[通用宏与配方](<generic-execution.md>)完成；旧结构化 `inspect/describe/read/modify` 子命令已在 Phase 0 移除。

## 2612 网关生命周期

1. 当会话首次派发需要 `python_gateway`（本机 2612 纯代码与多数内置配方默认）或 `java_gateway` 的请求时，按需启动所选安装的 `ccmpython3`。它通过 `-host localhost -port P -batch pygateway -pygatewayport 0 -noexit` 加入当前服务，不要求 GUI 预装宏，不使用 GUI 自身的 Console 或任意现存网关。只从自建客户端的管道取得握手，核对私有配置目录和端口，读取后移除认证文件。控制通道、调试日志和结果不传递握手内容；业务代码及自行写入的输出仍由调用者负责。
2. 同一用户、运行根和会话的 CLI／MCP 调用可交替复用。控制端从 Linux 本地套接字核对对端 UID、PID 和进程身份；工作进程核对会话世代、当前请求、指纹和控制端身份。每次派发前重新确认服务进程、STAR 版本、端口、Simulation key 和路径。GUI 另存导致路径不一致时拒绝本次代码，重新核实目标和绑定后再继续。
3. 派发前持久登记，工作进程取得同一会话锁的副本后才能执行。调用者消失不会让另一个请求插队。`gateway_returned` 表示本次同步调用已结束，不是工作进程退出；会话保留最近请求及未决、已审阅的活动依据，普通历史活动可从请求目录的 `activity.json` 读取。传输中断不自动重发；即使工作进程已退出，也要检查批处理进程组，不能据此认定发给 STAR 的写入没发生。
4. **空闲自动释放与显式即时释放**：外部 GUI 会话默认空闲 **5 秒**、自有后台默认空闲 **300 秒**后开始释放专属网关，下次按需重建；优先级为会话级 `open_session(..., gateway_idle_seconds=...)` > 环境变量 `STARBRIDGE_GUI_GATEWAY_IDLE_SECONDS` / `STARBRIDGE_OWNED_GATEWAY_IDLE_SECONDS` > 上述默认值（非正数、`NaN`、`inf` 均拒绝）。除空闲释放外，也可随时调用 `release_gateway(session_id)` 或在 `execute_macro` / `execute_recipe` 中传 `release_gateway=true` 立即释放网关并回收 JVM 内存，**不关闭原 GUI 或 STAR 服务、不保存、不放弃未保存改动**；空闲时重复调用保持幂等（`was_running=false`）。改用独立客户端、重新探测已登记会话、显式保存或关闭时也先释放网关。GUI 期间可能显示 `Batch Running`，部分操作暂时不可用；会话锁不能阻止人在 GUI 中修改目标。需要断开外部会话绑定时用 `close_session`。

## 任务结束时的资源说明

共享Core的会话结果增加 `resources`；宏执行及查询结果位于 `session_state.resources`。摘要只读取本机登记的服务器、启动器、已知请求客户端和网关握手时登记的进程（用 `role` 区分），`client_activity` 另说明记录中的请求状态而非整个客户端进程组已停止的证明；核对PID、启动时刻、进程组和系统启动标识后取得RSS；读取前后身份变化、退出、不可读均明确保留状态。`observed_rss_bytes` 只汇总成功观察的登记进程，不代表完整进程树或PSS，共享页可能重复计算；没有读到数值时返回 `null`，不猜零占用。

`modified`、活动请求及恢复标志来自调用方已有会话记录，资源摘要本身不新建STAR客户端、不刷新dirty状态、不保存或关闭。任务交付须说明 `ownership`、`disposition` 和 `close_considerations`：外部服务只允许断开；自有服务存在dirty、活动或未知状态时保留并由用户决定。即使没有已知阻碍，真正关闭仍须显式调用，并由原生命周期逻辑重新检查。连接已断开也不等于所有进程已退出。

## 保存和断开

`save_session(session_id)` 写回 STAR 当前加载文件。给出 `output` 时另存为；目标必须是新的 `.sim` 文件且父目录已存在，避免覆盖无关算例。没有保存路径时必须指定 `output`。保存前会刷新同一加载对象的当前路径，以跟随用户在 GUI 中的另存为；结果的 `output` 是实际绝对路径。保存不自动关闭或重新加载。保存与关闭前检查只读取会话身份、路径和修改标志，结果使用 `session_metadata`；需要审查具体算例内容时通过 `execute_macro` 按需读取。

`close_session` 根据 `ownership` 处理：

- `external`：退役本连接专属网关并标为 `disconnected`，不向原 GUI 或服务发送终止信号，不丢弃用户 STAR 中的修改。
- `owned`：核对未保存修改后停止本次拥有的进程，返回 `stopped`。只有明确授权放弃内存状态时才使用 `discard=true`。

历史实测中，STAR 另存后 `isModified()` 仍可能为真；程序不擅自清零或自动丢弃。细分 CLI 使用 `stop --session-id SESSION_ID`，需要放弃自有服务的未保存修改时添加 `--discard`。

## 身份和失败处理

进程身份由 PID、Linux 启动时刻及系统启动标识共同确定。连接还绑定 Simulation key，后续调用核对加载对象；用户 GUI 另存为可以改变文件路径。探测已登记候选时取得同一运行根中相应会话的锁，客户端活动尚未结束或活动未知时不并发探测。客户端已结束但活动标记尚未收尾时，先按原恢复规则收尾；这不解除未知写入限制。复用时重新核对登记状态摘要，拒绝用较早探测到的路径／修改标志覆盖期间其他请求更新的状态。锁不能阻止 GUI 或其他运行根同时操作，读取也不是原子快照。

请求使用 `-batch`、`-noexit` 和会话专属客户端配置。通用接入、保存与关闭使用独立生命周期宏，最小模板预编译凭据位于 `~/.starbridge/cache/lifecycle/`，实际请求再用所选安装 JDK 编译（同时保留对历史 `~/.starbridge/cache/java/` 过期目录的顺带清理）。子进程使用 `en_US.UTF-8`，不修改用户全局设置。当前默认超时 180 秒；候选发现共用该时长预算，单个短客户端最多使用剩余预算中的 15 秒，预算用尽不再派发新探测。编译、终止和后续加载仍可能超出这一阶段预算，因此它不是整个连接流程的硬截止。

请求活动记录保存派发阶段与客户端进程身份。启动尝试前记录准备状态，尝试启动后缺少 PID 也不能证明未派发。客户端或其进程组仍在执行时保留活动记录，新的操作返回 `busy`；`session_status` 可以读取正在执行的状态。启动器退出、操作超时或取得步骤终态，都不单独证明整个客户端已结束。外部断开可以使会话为 `disconnected`，但不把仍活动的执行凭据误报成停止。控制端中断后，在确认客户端已结束时收尾活动记录。只读失败不新增未知写入限制，也不解除此前的限制。

写入结果未确认时记录 `uncertain_request`，允许读取和状态查询，阻止新的修改、保存及默认停止；成功读取不会自动解除写入限制。不得自动重试或回滚。外部会话可以断开，但重连同一加载对象仍保留未确认记录；自有服务只有明确 `discard` 才能放弃内存状态。

## 运行数据与项目产物

| 内容 | 位置与保留方式 |
|---|---|
| 会话记录、请求及客户端配置 | `~/.starbridge/sessions/<session_id>/` |
| 可重建的生命周期预编译缓存 | `~/.starbridge/cache/`，跨会话复用 |
| 报告、导出位置约定 | 显式位置优先，其次项目已有 `reports/`、`exports/`、`analysis/`，否则项目 `.starbridge/reports/` 或 `.starbridge/exports/` |

运行根默认 `~/.starbridge`，可通过绝对路径环境变量 `STARBRIDGE_HOME` 显式隔离开发环境。持久工作记忆位于运行根的 `memory/`，不参加会话清理；显式项目记忆写入项目 `.starbridge/memory/`。

连接不会创建项目 `.starbridge`。检查结果直接返回；通用宏可以按任务导出文件，输出位置须由调用者明确提供。产物路径解析本身不代表已有各类专用报告导出工具。

发现记录及其引用的只读探测材料不因 `debug=false` 而删除；复用已有会话时，本次临时连接目录记为已断开并指向原会话，便于追溯发现过程，不产生新的活动会话。它们遵循同一清理周期。

通用宏请求始终保留源码、参数和逐步凭据，供 `get_execution` 与相同请求标识重放读取；这些运行数据遵循下述清理周期，长期方法应另外记入工作记忆。`open_session(debug=true)` 或会话 CLI `start --debug` 保留宏、日志和完整结果，调用结果还会给出 `request_result` 路径。保存的算例始终位于工程路径或用户指定位置。

新连接时顺便清理超过 30 天、已结束且不需要恢复的新版会话数据；含算例文件的目录不删除。只有所有登记会话均已结束时才清理超过 30 天的 JSON 缓存和未复用的 Java 编译目录；Java 编译与清理共用目录锁。运行中、结果未确认、记录损坏或被其他请求占用的数据保留，不运行额外清理服务。

## 验证边界

- **STAR-CCM+ 2612（当前主路径）**：普通 GUI 接入与释放、后台批量工作流、默认 `python_gateway` 与内置 `cfd` 辅助模块、三引擎同字段计时、10 万 `double[]` 批量传输、驻留内存回收及超时/异常恢复的实际测量与范围见[2612 网关验收](<../evidence/gateway-2612.md>)。
- **STAR-CCM+ 2602 / 2510（批处理兼容路径）**：后台新建、多实例端口发现、连续宏操作、完整源宏与 JAR 加载、GUI 接入与失败恢复的历史实测记录集中保留在[历史任务依据](<../evidence/generic-execution.md>)（早期工具与检查记录见[早期会话检查记录](<../evidence/generic-execution.md#早期会话检查记录>)），不将旧阶段运行记录直接推广为全版本或全异常路径已覆盖。
- **未覆盖边界**：当前受管会话接入仅支持 Linux；并发状态变化、未知活动拒绝和未决预算等部分防御分支主要经离线单测与源码复核覆盖，且执行成功只证明操作路径完成，不认证仿真收敛或物理结果正确。当前公开接口与能力以[MCP 契约](<../reference.md>)为准，剩余未完成项见[当前实际证据与未完成项](<generic-execution.md#当前实际证据与未完成项>)。
