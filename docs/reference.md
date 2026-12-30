# MCP 与共享 Core API

[文档入口](<index.md>) · [任务用法](<usage.md>) · [技术入口](<tech/index.md>) · [当前架构](<tech/architecture.md>)

核对基线：`v0.2.0`（`dev @ 3bdca02`）。

当前源码契约提供 3 个稳定 MCP 入口、22 个业务方法（5 个能力组）和 1 个契约资源，涵盖本机 2612 默认 `python_gateway`、`helpers` 可复用 Python 辅助模块（内置 `"cfd"` 辅助包与本地 `.py` 文件）、Python 内置与记忆配方、显式网关释放（`release_gateway`）、方法短索引/源码读取、宏结果视图与会话资源摘要。旧结构化目录、运行时发现与独立 File Bridge 对应的 10 个方法和 `starbridge://catalog/{release}` 资源已移除。已安装的 MCP 需更新代码并重启连接才能使用新接口。

MCP 和 JSON CLI 共用 Core Service。正常任务以实际版本的官方 API／宏为主：按需取得资料和可靠代码，在同一已加载会话组织读取、判断、修改与回读，再检查逐步凭据和实际结果。具体契约与实际证据见[通用执行与工作记忆](<tech/generic-execution.md>)；实现与真实 STAR 验证的区别见[验证边界](tech/bridge-session.md#验证边界)。

## 安装与连接

多端插件（Codex / Claude Code / DSH / Antigravity）使用[插件安装入口](distribution.md#插件安装推荐)，源码与通用 stdio 接入见[独立安装说明](distribution.md#源码与通用接入)。stdout 仅承载协议消息；算例与输出路径均指 MCP 进程所在机器的绝对路径。

MCP 进程不热重载 Python。源码或插件升级后，应先处理执行中的请求，再重启 MCP 连接以取得新入口；这不要求重新加载已有 STAR 算例。

初始化提供简短说明，默认工具列表只含 `starbridge.expand_capabilities`、`starbridge.query`、`starbridge.execute`。AI 按任务明确选择所需能力或方法，取得相关参数格式后调用；不是按关键词触发，不要求每次重新展开，也不依赖客户端动态刷新工具列表。能力展开只返回接口元数据，API 正文读取和相关记忆检索分别由业务方法完成。完整 `get_contract` 与 `starbridge://contract` 保留为显式参考，并承载原 `capabilities` 元数据汇总（`session_lifecycle`、`generic_execution`、`prepared_methods`、`working_memory`），不再是默认前置步骤。已有有效会话、格式、资料和代码可以复用。

安装未知时用 `discover_installations` 探测实际程序；结果报告实际版本、`javadoc_root` 与 `gateway_available`（是否满足本机 2612 与可执行 `ccmpython3`）。用户已指定程序时可直接交给 `open_session`。`open_session` 从所选程序检测版本，并核对可选的 `release/build` 预期；无法检测或不匹配时在加载前拒绝，不自动换安装。接入前用所选安装内 JDK／库预编译最小生命周期模板，再核对实际 server 版本与加载对象；不借用邻近目录或系统 JDK，也不把成功接入推广成全部 API 已验证。接入、保存与关闭语义见[会话说明](<tech/bridge-session.md>)。

## 按需取得调用格式

`expand_capabilities` 的 `capabilities` 可选择 `work`（会话／通用宏，10 个方法）、`api`（版本资料，4 个方法）、`memory`（工作记忆，5 个方法）、`recipes`（现成方法，2 个方法）或 `reference`（完整契约，1 个方法）。也可只传 `methods` 选择已知业务方法；两种选择合并去重，均省略时只给简短索引，不列出全部参数说明。

```json
{"methods": ["read_api", "get_execution"]}
```

返回的 `methods[]` 给出 `method`、应使用的 `tool` 和完整 `arguments_schema`。例如，向 `starbridge.query` 传入：

```json
{"method": "get_execution", "arguments": {"session_id": "<current session_id>", "request_id": "<original request_id>"}}
```

向 `starbridge.execute` 传入的方法及参数使用同样结构。22 个业务方法分为 13 个只读查询方法（`starbridge.query`）和 9 个可能有副作用的执行方法（`starbridge.execute`）；`query` 明确拒绝执行类方法。Java 和 Python 代码即使声明 `effect=read` 仍走 `execute`，不把调用者声明当作代码沙箱。正常业务结果保持原封套、局部状态和 `isError`，不套第二层结果或自动重试；原 SDK 的 Strict 类型与默认值仍生效。

能力展开的成功 `result` 最多 32 KiB（32768 字节），按 `json.dumps(..., ensure_ascii=False, allow_nan=False)` 的默认分隔符计量 UTF-8 字节，不含外层封套及协议转义；只在完整方法之间分页，不截坏 schema。`limit` 默认 16、上限 100；展开 `work` 的 10 个方法一次即可返回（无续页），仍受字节预算约束。按 `next_offset` 继续并保持选择不变。末页只说明没有后续页，`coverage.selection_complete` 才表示本页包含整个选择。单项超预算会明确报错，不返回无法推进的空页。

这一层只改变入口和契约获取，不增加一次 STAR 往返。展开不读取 API 正文、记忆条目或算例；查询和执行才调用选定业务方法，已有方法格式可以直接复用。完整契约的 `usage.workflow.task` 描述正常宏任务；`usage.defaults` 来自 Core 签名，是可覆盖的省略行为。

## 业务方法与资源

下表是当前全部 22 个可按需取得的业务方法，不是默认工具列表。MCP 将方法名和参数交给上面的稳定入口；JSON CLI 继续使用原业务方法名。会话内操作需要 `session_id`；契约、安装发现、资料查询（传 `installation` 时）及工作记忆接口不需要。`timeout` 单位为秒，会话操作默认 180，安装发现默认 30；客户端超时应更长。超时或断开不证明 STAR 操作已取消。

| 方法 | 分组 / 入口 | 主要参数 | 结果与限制 |
|---|---|---|---|
| `get_contract` | `reference` / `query` | 无 | schema 2 调用流程、`capabilities` 能力汇总、默认值、结果位置与恢复约定 |
| `discover_installations` | `work` / `query` | `star` 或 `search_roots`，可选 `timeout` | 有界探测实际版本、`javadoc_root` 与 `gateway_available`，不加载算例、不自动选择 |
| `open_session` | `work` / `execute` | `input`、`port+project_dir` 或 `create=true+project_dir`，可选 `gateway_idle_seconds` | 优先连接匹配算例；显式 `create=true` 从零创建空算例；返回 `default_engine` |
| `session_status` | `work` / `query` | `session_id` | 状态、进程身份、`default_engine`、登记进程资源摘要与未确认请求；不启动 Java 客户端 |
| `release_gateway` | `work` / `execute` | `session_id` | 立即释放本会话常驻 2612 网关并回收 JVM 内存，保持会话与原 GUI/服务不变；空闲时幂等（`was_running=false`） |
| `save_session` | `work` / `execute` | `session_id`，可选 `output` | 省略写回，给新路径另存；`output` 为实际绝对路径 |
| `close_session` | `work` / `execute` | `session_id`，可选 `discard` | 外部会话断开并退役网关，自有服务检查修改状态后停止 |
| `execute_macro` | `work` / `execute` | `session_id/request_id/steps`，可选 `engine/helpers/release_gateway/parameters/imports/declarations/intent/working_directory/result_view` | 本机 2612 纯 `code` 请求省略 `engine` 时默认 `python_gateway`（仅 `python_gateway` 支持 `helpers`，含内置 `"cfd"` 与本地 `.py` 绝对路径）；含 Java 字段或非 2612 默认 `java_batch`；`release_gateway=true` 在执行后立即释放网关；见[引擎及参数边界](<tech/generic-execution.md#选择执行引擎>) |
| `get_execution` | `work` / `query` | `session_id/request_id`，可选 `result_view` | 原宏凭据、读取诊断、活动状态、可用审阅 token，以及固定材料清单与读取指引；不重做操作 |
| `read_execution_artifact` | `work` / `query` | `session_id/request_id/artifact`，可选 `offset/limit_bytes/tail/expected_version` | 按需读取固定执行材料的字节窗口；区分缺失、变化与正文不完整，见[材料读取](<#按需读取执行材料>)；不启动 STAR、不解除未知结果 |
| `reconcile_execution` | `work` / `execute` | `session_id/request_id/expected_review_token/assessment` | 根据已有依据显式接受当前状态；不重放、不保存、不追认旧任务完成，见[接受条件与边界](<tech/generic-execution.md#根据已有观察接受当前状态>) |
| `search_api` | `api` / `query` | `query`；`installation` 或 `session_id`，可选 `kind/offset/limit` | 官方类／成员索引候选及来源；不搜索正文，不连接 STAR；按[结果预算](<#api-资料的预算与续页>)分页 |
| `read_api` | `api` / `query` | `java_class`；`installation` 或 `session_id`，可选 `member` 或 `members`、`offset/limit` | 单成员或同类最多 32 个成员共享读取；`member/members` 互斥。保留签名、说明、继承及各选择器覆盖，见[资料使用](<tech/generic-execution.md#按任务取得实际版本的-api-资料>)和[续页规则](<#api-资料的预算与续页>) |
| `search_guide` | `api` / `query` | `query`；`installation` 或 `session_id`，可选 `language/offset/limit` | 实际安装用户指南标题/摘要检索；不是全文或独立宏库搜索，不连接 STAR |
| `read_guide` | `api` / `query` | `topic`；`installation` 或 `session_id`，可选 `language/offset/limit_chars/link_offset/link_limit/expected_sha256` | 有界正文、代码窗口与链接；代码块完整不代表宏可独立执行，见[指南读取](<tech/generic-execution.md#用户指南宏示例与操作前提>) |
| `list_recipes` | `recipes` / `query` | 可选 `recipe_id/include_source` | 默认短索引（含 `engines`）；指定 `recipe_id` 返回参数契约及证据，`include_source=true` 返回原始源码（含 `python_steps`）；不连接 STAR |
| `execute_recipe` | `recipes` / `execute` | `session_id/request_id/recipe_id`，可选 `engine/release_gateway/parameters/expected_revision/project_dir` | 执行内置方法或已审阅的 `memory:ID`（支持 Python 与 Java 配方）；2612 省略 `engine` 时优先 `python_gateway`（Java 专用方法自动选 `java_gateway`）；拒绝旧 `object_reference` 配方 |
| `search_memory` | `memory` / `query` | `query`，可选 `context/limit/offset/project_dir` | 默认五条知识摘要；空白关键词全部匹配知识，`context` 只排序，不搜索或返回案例证据 |
| `get_memory` | `memory` / `query` | `memory_id`，可选 `project_dir` | 方法、代码、参数与限制，不打开或返回案例证据 |
| `get_memory_evidence` | `memory` / `query` | `memory_id`，可选 `project_dir/evidence_id/offset/limit` | 仅明确追溯时分页读取关联的精简证据，不是复用前置，不打开引用材料 |
| `record_memory` | `memory` / `execute` | `entry`，可选 `project_dir` | 写前拒绝常见认证值（含 Python 配方代码），新建知识及可选精简证据（`evidence.references` 应填写官方 API／指南主题、公开 URL 或 `request_id`／`evidence` 等运行期可解析的稳定引用，避免易失效的仓库内部相对文档路径）；只返回确认，错误不回显原内容 |
| `update_memory` | `memory` / `execute` | `memory_id/expected_revision/changes`，可选 `project_dir` | 按修订更新；新输入、沿用知识及迁移备份均检查，见[敏感信息边界](<tech/generic-execution.md#写前敏感信息约束>) |

资源仅保留 `starbridge://contract`，与 `get_contract.result` 同源。

## API 资料的预算与续页

`read_api` 的 `members` 是同一类的非空成员选择器数组，最多 32 项，与 `member` 互斥。联合页共享类准备和预算，返回 `selectors` 及 `selected_by`，顺序沿官方声明而非输入数组；一个选择器成功不代表整组完整。指南采用正文字符窗口及独立链接分页，不套用本节的成员分页，见[指南读取规则](<tech/generic-execution.md#用户指南宏示例与操作前提>)。

`search_api/read_api` 的成功 `result` 也按上述 JSON 口径限制为 32 KiB，`budget.serialized_bytes` 包含计数字段本身。`limit` 默认 20、允许 1–100；它是条目上限，不保证一页能放下该数量。续页使用返回的 `next_offset`，不要按 `limit` 累加；整类读取还要兼顾下面的类链接游标。搜索按完整候选分页，读取按完整成员或其错误记录推进；`coverage.processed` 包含已经表达的读取错误，因此续页不能用成功成员数自行推算。`page_end_reason` 区分结果结束、条数上限、响应预算及越界起点。

整类读取还有正文引用链接：`next_offset` 对应成员列表，`links_next_offset` 对应类链接列表，两者共用输入 `offset`。两种游标同时非空时指向同一页边界；保持版本选择、类和成员筛选不变，将任一非空游标作为下一次 `offset`。某一列表已结束后，仍须根据另一游标继续。两者都为空只表示没有后续页，不抹去当前页的错误或正文摘录。

签名、版本、来源、继承组及错误不通过静默删除来压缩结果。最低一行连同上下文过大时，只对说明、注记正文、示例或弃用文字作明确摘录；类或各成员的 `content_truncations` 给出字段、原始与返回字符数及完整来源，`coverage.text_excerpted` 汇总正文是否有摘录。新增预算摘录的 `full_text_ref` 是相对当前 `result` 的 JSON Pointer，指向本页 `source` 或成员 `source`，不是外层协议封套；原类注记的 `full_text` 来源仍保留。摘录后的代码不是完整可执行示例。最低资料仍超预算时明确报错，不把它报告成无 API 或无法推进的空页。

分页、来源错误或摘录会体现在 `read_status/coverage` 中，原文未提供说明另看 `description_status`；`coverage.selection_complete` 描述本页是否包含整个候选选择，`coverage.truncated` 只描述对应候选列表后面是否还有条目，类链接另看 `links_coverage`。没有下一页不代表当前页就是完整资料。返回预算不限制索引全扫描与排序、整页 HTML 解析或缓存总内存；`budget.io_globally_bounded=false` 明示这一边界。

## 按需读取执行材料

`get_execution` 的 `artifacts` 列出固定材料的路径和可用状态，可读取项另带字节数与元数据版本；`artifact_reader` 给出读取方法及会话／请求参数。沿用这些参数的原有范围，不把返回的绝对会话位置改成另一个运行根下的短 ID。清单不重复塞入日志正文；已有会话和请求标识时，也可直接选择 `read_execution_artifact`，不必为了取日志重新执行任务。

| `artifact` | 材料 |
|---|---|
| `request` | 原请求快照，包括已冻结的源码与参数 |
| `compiler_log` | 编译日志 |
| `client_log` | 独立批处理客户端日志；网关不保存握手与控制台输出，材料可能不存在 |
| `compilation` | 编译元数据原文 |
| `receipt` | 原始执行凭据文本，不代替 `get_execution` 的解析与状态判断 |

该方法不接受任意文件路径，只读取选定请求下的固定普通文件，不启动 STAR、不轮询进程、不接受或清除未知写入。`offset` 是零起始字节位置，不是字符或行号；`limit_bytes` 默认 8192、允许 4–65536，是单次原始读取上限。成功 `result` 另受 32 KiB JSON 预算，转义、来源元数据或无效字节材料可能让返回窗口小于读取上限；`io_bytes` 与 `range.bytes` 分别说明实际读入和返回的字节数。

普通前向读取使用 `next_offset` 继续，不自行累加文本字符数。遇到跨窗口的 UTF-8 字符时，未完整的末尾字节留到下一页。无效 UTF-8 或起点落在字符中间时，`encoding.status=replacement` 明示替代解码，`encoding.raw_base64` 保留返回范围的原字节；`range.sha256` 只针对该字节范围。`tail=true` 要求 `offset=0`，从观察到的文件尾部选窗口；预算缩小时仍保留已读窗口的后缀，不自动追踪后续追加。

前页或材料清单的 `version` 可作为 `expected_version` 传回；省略它不保证跨页来自同一版本。它绑定材料位置与文件元数据，不是内容哈希、事务快照或 `reconcile_execution` 的审阅 token。文件可打开但版本不符时返回 `version_mismatch`，不读取正文、不发出续页位置；应重新选择窗口，不能把不同版本直接拼接。读取期间会核对已打开文件及当前逻辑路径的版本，报告 `changed_during_read/current_version`；这不能证明所有并发改写都已被捕获。

检查 `read_status`、`coverage`、`encoding` 和变化诊断，而不只看外层 `ok`。缺失或不可读材料的正文为 `null`，不冒充实际空文件；异常零字节短读不会发出指向自身的空续页。`next_offset=null` 不能替代读取状态或完整性判断，版本不符、异常短读也会不提供续页；`coverage.whole_file` 描述本次是否覆盖整个观察文件，即使完整取得日志或 JSON 原文，也不证明宏的业务目标已经完成。

## 结果和失败恢复

MCP `content` 中只返回一份 Core JSON 文本，不重复提供 `structuredContent`。成功封套为 `{status:"ok",result:...}`；错误包含 `error`、可用会话状态及 `recovery`。协议错误不保证经过 Core 封套。API 资料或材料窗口的 `result.read_status=partial` 可以同时对应外层 `status=ok`，它与原宏的 `execution.status` 不是同一层状态。

| 状态 | 含义与后续动作 |
|---|---|
| `ok` | 调用完成，继续检查逐项错误与完整性 |
| `rejected` | 输入不合法或执行器确认写入前拒绝；重新读取或纠正输入 |
| `busy` | 请求仍在执行，查询状态并等待，不重复提交 |
| `uncertain` | 写入结果未确认；允许状态与只读核对，不自动重试、回滚或保存 |
| `error` | 其他执行或生命周期错误，结合状态和诊断判断 |
| `partial` | 通用宏有已完成步骤和失败／未知步骤；保留未开始项，不重复执行整组任务 |

会话一次只接受一个 Bridge 请求；状态查询可同时读取记录。只读成功不会解除既有 `uncertain_request`。通用 Java／Python 代码及 STAR 既有自动保存可能写文件，现成网格／求解方法会先检查。`save_session` 返回实际 `output` 和保存时的 `session_metadata`。需要持久化验收时重新加载并读取核对。保存后仍可能 `modified=true`，不能为关闭而擅自丢弃状态。

## 迁移与兼容边界

Phase 0 架构瘦身带来以下显式接口收敛（旧实现保留在标签 `archive/structured-catalog`，提交 `7eaea1a`）：

- **移除 10 个 `structured` 方法与目录资源**：移除 `get_capabilities`、`find_objects`、`browse_tree`、`search_settings`、`relocate_object`、`describe_object`、`read_properties`、`modify_property`、`execute_operation`、`inspect_session` 及资源 `starbridge://catalog/{release}`；通用能力摘要统一合入 `get_contract` 与 `starbridge://contract` 的 `capabilities` 字段。
- **移除 `object_parameters` 绑定**：`execute_macro` 不再接受基于旧 `object_id` 的 `object_parameters`；`objects.gui_locations` 改为从 `Simulation` 根节点按可选 `child_path`（`java_class` / `name`）和 `property_name` 定位，不再依赖 `DiscoveryRuntime`。旧记忆中含 `object_reference` 的配方保持只读兼容，执行时拒绝。
- **按需入口与结果视图保持不变**：默认仍提供 `expand_capabilities`、`query`、`execute` 三个稳定入口（原始 MCP 协议的 `"tools/call"` 请求仍兼容直接按现存 22 个业务方法名调用，但不建议新接入依赖）；`list_recipes` 短索引/源码读取、`execute_macro/execute_recipe/get_execution` 的 `result_view=compact|full` 与 `resources` 摘要均保持兼容。
- 历史结构化与迁移文档归档于 `docs/archive/`（见[技术文档索引](<tech/index.md#已归档旧文档与历史复查>)）。

## 同源 JSON CLI

```bash
python3 starbridge.py contract
python3 starbridge.py session_status --arguments /absolute/status-arguments.json
```

参数文件直接装工具参数对象，不加 `arguments` 外层。stdout 是 Core 封套，成功退出码 0，其他状态 1。已移除的方法和参数会被拒绝。

## 验证范围

历史运行材料见[MCP 验证记录](evidence/mcp.md)，2612 网关实测见[2612 网关验收](evidence/gateway-2612.md)。当前接口与会话改造的验证范围及限制统一见[会话验证边界](tech/bridge-session.md#验证边界)。
