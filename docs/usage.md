# 使用 StarBridge 完成算例任务

适用范围：当前源码接口（本机 2612 默认 `python_gateway`、内置 `cfd` 与本地 `.py` 辅助模块 `helpers`、Python 内置/记忆配方、显式 `release_gateway`、精简结果视图与资源摘要）；实机验收记录见[2612 网关验收](<evidence/gateway-2612.md>)与[历史任务依据](<evidence/generic-execution.md>)。先按[安装与接入说明](<distribution.md>)连接 MCP；完整字段见[接口文档](<reference.md>)与按需契约。示例只展示格式，不表示已经在读者算例上执行。

## 接手一个已有算例

**准备：**算例在执行机器上的绝对路径，或当前会话标识；知道安装位置时一并提供。路径不是远端聊天客户端的本地路径。

**操作：**已有会话先查询`session_status`并复用。只有文件时，通过`open_session`优先查找匹配的GUI/服务；没有匹配才加载原文件。无保存路径的GUI算例需要明确端口与项目目录。安装选择不明确且会影响目标时，先确定实际安装，不猜版本。

**结果：**得到实际版本、当前加载文件和会话标识。后续相关操作沿用它，不每一步重新打开、关闭。发现未完成、服务忙或身份不匹配不是“没有已有算例”，按返回诊断处理。

## 取得本次需要的接口、资料和经验

默认工具只有`expand_capabilities/query/execute`。不熟悉格式时，向`starbridge.expand_capabilities`提供所需方法，例如：

```json
{"methods":["session_status","search_api","read_api","execute_macro","get_execution"]}
```

按返回的`tool`和`arguments_schema`调用。已有有效格式不必重复展开；不默认取得全部契约、文档或记忆。

- 可依据自身知识、当前上下文与已有代码直接写宏，不把查文档或先执行失败设成前置。只有写法、版本、语义、副作用或必要前提存在具体疑问时，才用`search_api/read_api`或指南定向补查；已知类名可直接读，同类成员可集中读取，不重复核验有把握的 getter。
- 操作前提和指南宏示例按需用`search_guide/read_guide`；完整代码窗口不一定是独立可执行宏，已有适用材料无需重读。
- 记忆有助于减少探索时，用少量明确关键词检索；空白关键词全部匹配知识，默认五条短摘要，已有上下文不重复查。按需`get_memory`取方法、代码及限制，不照搬历史绑定。普通搜索和读取不附案例证据，也不要求先看案例；仅明确追溯时另用`get_memory_evidence`。共享记忆目录沿用项目既有规则。

这些查询不运行STAR宏。空结果、正文摘录、分页和读取错误各有含义，不把未找到直接解释为不支持。

## 读取、修改或执行一组明确操作

**准备：**明确当前对象、单位/坐标系、允许的操作与输出范围；优先复用已有可靠代码。连续体、模型、材料等设置读取，组织一个或少量有界宏集中完成；需要依据新信息判断时保留分轮，不为了合并而扩大范围。

已有方法可先用 `list_recipes()` 取得短索引，再用 `list_recipes(recipe_id="solver.status", include_source=true)` 读取选中方法的参数、依据及原始 `source.steps/imports/declarations/python_steps`。原样执行用 `execute_recipe` 保留参数校验；修改或组合源码后用 `execute_macro`，注意 helper、步骤名和 `shared` 冲突，参数契约不是本次绑定值。已有完整 Java 宏继续通过 `macro.entry_source/entry_class` 原样复用；不需要将每个业务功能封装成新的工具。

**操作：**通过 `starbridge.execute` 调用 `execute_macro`，把相关读取、条件判断、修改和回读组织为步骤。现成方法适用时可调用 `execute_recipe`，但方法列表不是能力上限。`python_gateway` 支持通过 `helpers` 参数直接加载内置 `"cfd"` 辅助包与本地 `.py` 辅助脚本；完整 Java 宏可通过 `macro.entry_source/entry_class` 原样附带显式辅助源码/JAR（仅 Java 纯 `code` 步骤暂不提供顶层 `sources/classpath` 参数），详见[完整宏用法](<tech/generic-execution.md#原样复用完整宏与辅助源码>)。

**选执行方式：**本机 STAR 2612 会话上，纯 `code` 步骤省略 `engine` 时自动走 **`python_gateway`**（高频内置配方如 `solver.status`/`solver.step`/`report.export` 同样默认 `python_gateway`；`objects.gui_locations` 自动走 `java_gateway`）；需要 JVM 内大循环或已有 Java 方法体时显式传 `java_gateway`；已有完整 Java 宏、显式辅助源码/JAR、指定工作目录或旧版本（2602/2510）走 `java_batch`。两个网关引擎可在同一会话交替使用，不要换引擎重试一次结果未知的修改。

例如，在已打开的 2612 会话中一次读出区域与自动保存摘要，不需要重开 GUI（省略 `engine` 即默认 `python_gateway`，传 `helpers: ["cfd"]` 复用内置辅助模块，附 `release_gateway: true` 可在本次读完后立即释放 GUI 批处理占用）：

```json
{
  "method": "execute_macro",
  "arguments": {
    "session_id": "<open_session 返回的标识>",
    "request_id": "regions-01",
    "helpers": ["cfd"],
    "release_gateway": true,
    "steps": [{
      "id": "regions", "effect": "read", "scope": "当前模拟的区域与自动保存摘要",
      "code": "result['regions'] = helpers.cfd.summarize_regions(sim)\nresult['autosave'] = helpers.cfd.autosave_status(sim)"
    }]
  }
}
```

JSON CLI 只传内层 `arguments` 对象。相同请求标识只返回原凭据；要观察后续变化，给新的读取分配新标识。网关使用期间，GUI 可能显示 `Batch Running`，部分按钮暂时不可用。要立即交还外部窗口但保留会话绑定时，可在请求传 `release_gateway: true` 或单独调用 `release_gateway(session_id)`，也可等待[空闲自动释放](<tech/bridge-session.md#2612-网关生命周期>)（外部 GUI 默认 5 秒）；要彻底断开会话绑定用 `close_session`。只运行明确受信的代码。

**结果：**逐项检查步骤与业务结果，而非只看顶层`ok`。普通步骤须返回需要解释的数据；原样宏成功可能仅表示入口返回，必要时追加明确的业务回读。

常用边界：

| 选项或动作 | 含义 |
| --- | --- |
| 稳定`request_id` | 相同内容返回原凭据，不重复执行；更改内容不能冒用旧标识。 |
| `effect=read` | 声明不修改算例或外部文件；不代表代码沙箱。 |
| `effect=mutate` | 修改、计算、保存或创建诊断CSV/JSON均需此声明；不自动扩大任务授权。 |
| `scope` | 写清当前目标、输出和不改动范围；不是自动覆盖证明。 |
| 自动保存 | 内置网格/求解方法默认拒绝可能触发的已有自动保存；明确允许时才能保留并使用相关设置。 |
| 文件与路径 | 不默认复制算例或资源目录；完整宏的原路径与客户端工作目录是不同概念。 |

## 结果未知、日志较大或连接中断

先经`starbridge.query`读取原请求，不重发可能已经生效的操作：

```json
{"method":"get_execution","arguments":{"session_id":"<current session_id>","request_id":"<original request_id>"}}
```

`execute_macro/execute_recipe/get_execution` 默认 `result_view="compact"`：逐步状态、错误及未知标志不变，只对 `execution.steps[].result` 使用合计16 KiB预算。超预算的业务结果整项省略，`result_projection.omitted` 给出步骤、原凭据JSON Pointer和字节数；省略正文可能包含局部错误，不能据 `completed` 宣称任务完整。需要正文时用相同 `session_id/request_id` 调用 `get_execution(result_view="full")`，不重新执行宏；原凭据超过既有解析上限或损坏时仍按 `receipt_read` 报告，full不绕过限制。

`result_projection.unavailable` 表示原凭据没有保留的业务数据，不能靠 `full` 补回。按返回指引用`read_execution_artifact`读取日志或凭据窗口。日志只有路径不意味着需要重新运行；查询成功也不会自动解除此前未知写入。只有审阅已有依据和当前状态后，才能在支持的范围内使用`reconcile_execution`；它不回滚、不重做，也不认证原任务完成。详见[状态与恢复](<tech/generic-execution.md#完成与恢复>)。

## 在GUI接手、保存或结束工作

有新增复用价值且符合写入范围时，用`record_memory/update_memory`保存方法、调用顺序、代码和必要限制，不把项目经过、数值或当前状态当知识主体。可选精简`evidence`另存几句结论和已有引用，普通读取不带出；不为重复成功堆积案例，也不为记忆额外运行、验证或生成报告。单次观察可以提炼带条件的方法，不宣称普遍验证。存储、旧记录迁移和显式追溯见[工作记忆约定](<tech/generic-execution.md#工作记忆的记录与使用>)。

写记忆前还须检查知识、代码、参数、证据和引用中的敏感信息，不保存认证值、个人隐私或未经授权的项目机密。优先省略或参数化；确需项目敏感内容先确认保存及入库范围，不为此读取更多材料或运行算例。入口会拒绝常见明显认证值且不在错误中回显，但不能替代项目机密判断，也不能控制宿主记录原始工具参数；详见[写前敏感信息约束](<tech/generic-execution.md#写前敏感信息约束>)。

需要向用户说明位置时，可使用 `objects.gui_locations` 现成方法，从当前 `Simulation` 根节点按可选 `child_path`（`java_class` / `name`）和 `property_name` 取得标准树路径、属性栏及首层菜单标签；注明观察范围，不冒充另一窗口的选中状态、布局或已刷新缓存。

任务完成时同时报告会话结果的 `resources`，或宏结果中的 `session_state.resources`：服务器是否仍保留、身份匹配的登记进程RSS、最近记录的dirty/活动状态，以及保留原因与关闭边界。内存只是本机非原子观测，未登记进程不在统计内；该摘要不新建STAR客户端，不证明文件未变，也不授权清理。

修改内存、保存当前文件、另存新文件、断开连接是不同动作。按任务明确调用`save_session/close_session`；有修改标志时不能为结束工作擅自保存或`discard`。外部会话的断开不停止用户STAR服务。具体条件见[保存和断开](<tech/bridge-session.md#保存和断开>)。

## 常见使用问题

- **看不到某个业务工具：**当前默认只列三个入口，先按方法名展开，不因工具列表短而认定缺功能。
- **升级后仍是旧行为：**MCP进程不热重载，处理活动请求后重启MCP连接；不因此重新加载算例。
- **图导出少于已存样本：**图表显示/导出选择不必等于全部monitor数据；按任务核对来源、采样和单位，不自动重算或补点。
- **命令和工具成功但无法判断业务结果：**补查已有凭据及必要实际数据，报告未覆盖项；编译、入口返回和物理正确是不同结论。

[返回项目入口](<../README.zh-CN.md>) · [技术架构](<tech/architecture.md>) · [当前目标与任务](<../TODO.md>)
