# 2612 会话网关验收

[使用示例](<../usage.md#读取修改或执行一组明确操作>) · [选择执行引擎](<../tech/generic-execution.md#选择执行引擎>) · [会话生命周期](<../tech/bridge-session.md#2612-网关生命周期>)

2026-12-16，Linux，本机 STAR-CCM+ 2612 Build `21.06.007` R8，使用原生安装、随附 Python 和 JDK。各场景使用独立运行根、端口和自建空白会话或测试副本，不接管用户窗口。下文为开发期间的脱敏实测记录，不把单机计时当作性能保证，不随仓库交付商业软件、算例、登录材料或运行目录。

## 普通 GUI 与后台

- **启动兼容**：2612 与 2602 Build `21.02.007` 均通过 `open_session(create=true)` 建立后台空算例，核对实际版本、加载对象和所有权，再显式丢弃测试会话。2612 自建服务用 `-assignport`，2602 用 `-port`，接入已有服务仍用 `-port`。两个服务都已停止且端口释放。未将 2612 登记为新的结构化目录版本。
- **普通 GUI**：在隔离显示环境启动未预载宏、未开网关的 2612 GUI，按文件和端口接入，确认为 `external`。前 3 个请求复用同一工作进程，读出区域名、改成 `BridgeGui2612`、立即回读。空闲策略为 8 秒，复测在 9.26 秒观察到整个专属进程组已退出，GUI 和服务身份未变。新工作进程读到未保存的改名，恢复为 `SB_GUI_Phase_1` 并再读确认。6 个请求均完成，树截图与读取相符。`close_session` 返回 `disconnected`，网关退出、原窗口及服务仍在。测试监督器随后单独关闭自建 GUI，端口可重新绑定，原件和副本 SHA-256 未变。GUI 可能暂显 `Batch Running`，并非完全无感的并发编辑。
- **后台跨进程**：JSON CLI 先读，独立 Service 用 Python 创建区域，预编译 Java 追加名称并读回。再次由 CLI 提交同 ID 及内容只读旧凭据，名称未重复追加。另一步 Java 改名后主动抛错，结果为 `uncertain`，新写入被拒；Python 读到修改，仍未解除限制。审阅后显式接受当前状态，原始凭据和历史未知状态保留。切回默认批处理时旧工作进程和 JVM 退出。显式另存新文件，关闭自建服务，用另一端口的新服务重载后核对路径、区域名称 `ConfirmedAfterThrow` 和文件摘要，再显式关闭。无遗留受管进程。

## 连续读取的成本

复测使用同一份已加载的通道算例副本，不求解、不保存。顺序为首次 Python、热 Python、Java 网关、独立合成数组、默认批处理。每次使用全新 `request_id` 和一个 `read` 步骤，从 `Service.execute_macro(result_view='full')` 调用到完整返回，包含请求准备、派发、实际读取、凭据和资源摘要，不含解释器启动、MCP、模型推理和外部测量。同期本机另有隔离验收，未控制 CPU 负载，也未随机化顺序。

| 阶段 | 次数 | 观测耗时 |
|---|---:|---|
| `open_session` 启动并加载副本，候选为 0 | 1 | 11.457 秒 |
| `python_gateway` 首次，含客户端启动 | 1 | 4.192 秒 |
| `python_gateway` 热请求 | 30 | 合计 310.851 毫秒；中位 10.057 毫秒，P95 14.361 毫秒 |
| `java_gateway`，复用同一 JVM，逐次编译 | 3 | 789 / 855 / 822 毫秒 |
| `java_batch`，省略 `engine` | 2 | 7.026 秒（含网关退役）/ 6.367 秒 |

36 个真实读取的结果逐字段相等，全部为有效终态、非重放。比较版本、路径、Simulation key、5 次迭代、909 个单元、1 个区域、6 个边界、8 个报告及其中两个值、7 个监视器、2 个图和空场景列表。Python 用 `bulk_doubles(monitor.getAllYValues())` 取得 5 个真实历史点，逐项与 Java 一致；末值 `1.0160449747173127e-5` 与出口质量流量报告相同。未覆盖非空场景渲染或大规模求解，原件和副本摘要未变。

**另计的合成样本**：在 JVM 内用 `java.util.Random(2612).doubles(100000).toArray()` 生成一份数组，先 `bulk_doubles(array)` 再 `list(array)`，取数分别为 40.399 和 3104.747 毫秒，逐项相等。该请求只返回摘要；不是十万点真实历史，也不含把十万个数送回宿主的开销。

**驻留成本**：打开后自建进程树 RSS 约 463.5 MiB；第 30 个热请求后约 1011.0 MiB，增加 547.5 MiB，其中网关 JVM 约 455.2 MiB。切回批处理并返回后约 464.6 MiB。早期只登记启动器会漏算 JVM；补入握手时的进程树后，35 个网关响应都登记了同一 JVM，6 个网关采样点的 Core 汇总与独立采样的自有子树一致。RSS 不是 PSS 或峰值，共享页可能重复计入，后启动且未登记的子进程不保证覆盖。

## 故障与恢复

独立后台测试分别在改名后强制工作进程 `os._exit(71)`、改名后等待 15 秒并设 2 秒预算。两次都没有完整终态，返回写入未知；故障返回时原工作进程树、私有配置目录和认证条目均为零，服务仍活。新网关分别读回 `SB_Initial_Exit`、`SB_Initial_Exit_Timeout`，说明不能把断线当作回滚。相同 ID 同内容只回原凭据，换内容或新写入被拒绝。显式 `reconcile_execution` 后才恢复可写，原凭据摘要和历史未知状态不变。显式关闭后端口可复用。

上述超时发生在写入之后，不能证明取消在途 Java 方法。实际运行中应检查活动及业务结果，不以单次早期读取、断线或工作进程退出代替确认。下面的半帧、超额输出等回归也不是向真实运行中的 STAR 注入故障。

## 离线回归

用带 MCP 及 JSON Schema 依赖的 Python，在 `PATH` 中提供所选安装的 `javac` 和 `java`。`STAR_BIN` 指向包含 `ccmpython3` 的 2612 安装目录：

```bash
python -m unittest discover -s tests -v
"$STAR_BIN/ccmpython3" -pythonpath "$PWD/src" -P -B -m unittest discover -s tests -p test_gateway_runtime.py -v
```

系统 Python 没有安装随附的 Py4J 时，两项帧测试跳过，第二条命令用真实 Py4J 与本地成对套接字核对认证和业务半帧、空 EOF、正常 Java 异常、禁止重发。隔离会话测试跨进程核对锁传递、控制端消失、重连和审阅记录变化。Java 程序用小预算与模拟会话桩验证超限停止、已完成结果保留和写后未知，不验证任意用户代码的内存占用。没有启用全局守护进程或修改用户环境。

实现提交 `dbc6e18` 的全量套件共 144 项，在带 JDK 25.0.2 的常规环境通过 142 项，另两项在 2612 随附解释器通过。后者同时通过网关运行时、会话和 Python 步骤三个测试模块的全部 29 项。以 MCP SDK 方法目录核对，公开入口仍为 3 个、业务方法 31 个；`work` 的 9 个方法一次展开为 29056 字节，未超过 32 KiB。使用示例已通过参数 schema 和 Python 步骤编译检查。此项度量不含协议封套，不等同于实际会话 token 消耗。

## Phase 1–2 端到端实测（2026-12-29，提交 `69b6eb2` / `510d815`）

在同一本机 STAR-CCM+ 2612 Build `21.06.007` R8 环境下，使用临时副本（原件 SHA-256 验证不变、事后清理全部临时目录与进程）复测默认 `python_gateway`、Python 内置配方、可复用 `helpers` 与显式/原子 `release_gateway`：

### Phase 1：默认引擎、Python 配方与网关释放

| 场景（通道副本 909 单元 / 隔离普通 GUI） | 引擎（自动选择） | 观测结果 |
|---|---|---|
| 后台 `open_session(..., gateway_idle_seconds=60)` | — | **11.396 s**，`default_engine="python_gateway"`，服务 RSS 451.1 MiB |
| 省略 `engine` 的首次冷连与 5 次热读 | `python_gateway` | 冷连 **4.206 s**（RSS 970.0 MiB）；热读中位 **4.47 ms**（区间 3.74–7.05 ms） |
| `solver.status` / `report.export` / `solver.step(1)` | `python_gateway` | **26.31 ms** / **38.84 ms**（重复目标被 `CREATE_NEW` 拒绝）/ **34.54 ms**（迭代 5→6） |
| `objects.gui_locations`（省略 `engine`） | `java_gateway` | **908.02 ms**，正常返回标准树定位 |
| `execute_macro(..., release_gateway=True)` 与显式 `release_gateway` | `python_gateway` | 释放耗时 **628.5–727.9 ms**，RSS 从 970.0 回落至 **454.9 MiB**（回收约 515 MiB），会话保持 `ready`；空闲重复调用幂等（0.001 ms） |
| 隔离普通 2612 GUI（私有 `Xvfb`，无 `-pygateway`/`-macro`） | `python_gateway` | 接入 **7.432 s**，默认读取 **4.113 s**，显式 `release_gateway` **728.9 ms** 后原 GUI 与 STAR 服务保持存活 |

### Phase 2：`helpers` 辅助模块与端到端工作流

- **工作流 A（后台批量，8 轮工具调用，端到端总墙钟 18.091 s）**：`open_session` **11.411 s**（RSS 451.3 MiB）→ `helpers=["cfd"]` 全量摘要冷连 **4.376 s**（RSS 962.4 MiB，且验证 `get_field_function` 缺失返回 `None` 不静默创建）→ `"cfd"` + 自定义 `.py` 辅助模块创建 `<1 deg>` 全局角度参数并回读 **47.37 ms** → `solver.step(1)` **35.50 ms**（迭代 5→6）→ `report.export` **23.04 ms** → `bulk_doubles` 读 6 点历史 **15.45 ms**（5 次热操作合计 **121.36 ms**）→ `release_gateway` **1.379 s**（RSS 回收至 456.0 MiB）→ `close_session`。
- **工作流 B（隔离普通 2612 GUI，3 轮 Bridge 调用，总 Bridge 墙钟 12.268 s）**：`open_session(..., gateway_idle_seconds=3.0)` 接入 **7.381 s** → 单次 `execute_macro(helpers=["cfd"], release_gateway=True)` 合并完成区域/自动保存检查、区域改名、回读、恢复与同锁网关释放（合计 **4.886 s**，其中释放 **628.1 ms**，原 GUI 与 STAR 服务保持存活）→ `close_session` 干净断开。
- **离线回归（`510d815`）**：171 项常规 + 2612 `ccmpython3` 单元测试全部通过（含 `helpers`、`skills/starbridge-starccm` 规范与 `dsh_local_install.py --pack-only` 装箱核对）。
