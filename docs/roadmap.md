# 路线图

[返回项目入口](README.cn.md)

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

[按最新需求重构AI宏工作流](<../TODO.md>)：本轮聚焦本机 2612 统一会话网关与架构瘦身；[2612 统一网关与架构瘦身计划](<plans/plan-2026-12-29-2612-unified-gateway-refactor.md>)已完成 Phase 0–2（旧结构化层移除、2612 默认 `python_gateway` 与 Python 配方、可复用 `helpers` 与领域 `starbridge-starccm` Skill 及实机端到端验收），可选 Phase 3（多实例端口发现加速、Windows GUI 协同）保持非阻塞待决候选。任务详情只在 TODO 维护；下列旧候选不自动成为下一阶段承诺。

## Backlog

下列原候选中已经具备的基础能力注明当前入口；其余仍未承诺，不自动纳入新任务。

### 运行验证与既有检查维护

GUI 接入、保存及特定恢复场景已取得真实运行证据；更广覆盖与过时验收脚本仍需另行确定维护范围，见[验证边界](<tech/bridge-session.md#验证边界>)。历史安装或局部任务结果不代替全部工作流验收。

### 区域运动绑定引用读取

价值：确认实际使用中遇到的读取缺口，作为后续排查依据。

历史反馈：2026-11-02用户报告AI表示“MCP当前无法读取区域的运动绑定引用”。此后生产翼型任务已通过原生MCP通用宏读取区域运动及关联，见[实际比较](<../outputs/requirements-first/airfoil-comparison/comparison.md>)；因此不能继续把“是否能通过MCP读取”整体标为未知。原反馈所用结构化入口的具体原因及便利读取体验仍待按需要核对，不把通用宏成功当成全部结构化路径已修复。

### 领域 Skills

价值：将已有读写能力组织成可复用的算例工作流。

旧`starbridge-case-audit`最初用于安装测试，已按用户要求删除；现已新增面向 STAR-CCM+ 2612 真实算例工作流的通用领域 Skill [starbridge-starccm](<../skills/starbridge-starccm/SKILL.md>)（保留[最小安装测试 Skill](<../skills/starbridge-install-test/SKILL.md>)作为加载烟雾测试）。更细分的场景 Skill（`mesh-setup`、`overset-mesh`、`rotor-case`、`oge-case`、`nwse-case`、`vof-setup`和`solver-setup`）仍只是历史候选，是否值得实现及交付范围另行确定。

Skills 按已有能力分批推进：只读审查使用发现和读取能力，配置工作流使用相应写入能力，无需等待所有功能齐备。

工作流使用当前对象和值，正常操作由AI依据实际版本Java API与资料组织宏；Bridge提供通用支持，不承诺逐API维护绑定。接口说明按需展开，旧[Skills设计](<archive/StarBridge.md#skills>)仅作历史参考，分工以[当前需求](<../StarBridge.md#职责边界>)为准。持久化工作记忆已提供独立接口；个性化生成仍为候选，不作为通用Skills的前置条件。

<a id="目录覆盖扩展与版本演进"></a>
<a id="覆盖范围与版本验证"></a>

### 待扩展能力与版本（已取消）

状态：按[2612 统一网关与架构瘦身计划](<plans/plan-2026-12-29-2612-unified-gateway-refactor.md>)，旧静态目录与运行时发现层的扩展方向已取消，对应代码、9.4 MiB 静态 JSON 与 10 个结构化方法已在 Phase 0 从主干移除（完整旧实现留档于本地标签 `archive/structured-catalog`）。以下保留原候选范围说明作为取消前记录，不再继续逐项扩展。

| 范围 | 待扩展内容 |
|---|---|
| Mesh Controls | 其他网格控制的值类型、单位、范围及关联 |
| Boundary Parameters | 常量标量／向量之外的 Profile 方法、当前方法条件及切换关系 |
| Selected Physics Settings | 其他物性与求解设置、张量布局与方向、材料及多系数方法、模型依赖 |
| Simulation Operations | 块关系读取、块修改及结构操作 |
| 其他算例内设置 | 几何、表格、报告、监视器、场景等缺失值类型、查询谓词和操作语义 |

旧归档说明见[运行时发现](archive/runtime-discovery.md)、[目录修改](archive/catalog-modifier.md)和[版本说明](archive/catalog-versions.md)。

### Python 包与 Registry 发布

价值：提供固定发行版本与标准发现入口。

原分发计划的本地交付已结束，PyPI、发布 tag／Git Release 和 MCP Registry 尚未发布。准备情况见[分发说明](tech/distribution.md#发布准备)。后续发布范围与时机另行确认，不因归档旧计划或已有插件 Git 推送而自动执行。

### 网格与求解执行接口

基础执行现已通过共享 Core 接入 MCP，并提供网格、求解、状态及导出现成方法；具体已实现范围见[通用执行](<tech/generic-execution.md#可直接使用的参数化方法>)。更细的运行控制按实际后续任务确定。

### 复杂结构操作

创建／删除、模型启停、方法切换、操作块修改和复杂查询可使用通用执行通道，不以普通属性接口为上限。后续候选是高频操作的参数化便利方法；具体操作及影响仍由实际任务确定，不因提供入口而自动取得修改授权。

### 持久化工作记忆

现已提供项目／用户范围的记录、检索和修订，保存场景、来源、实际效果、资料位置及可选参数化方法；使用边界见[工作记忆接口](<tech/generic-execution.md#工作记忆的记录与使用>)。自动生成个性化 Skill 仍是下方独立候选，不由记忆存储自动执行。

### 基于记忆的个性化 Skill 生成

价值：结合通用 Skill 和已有记忆形成个性化工作流。生成与维护方式待讨论，不预先承诺完整的更新、停用和回退机制，也不扩展底层操作能力；已有候选设计见[生成路线](archive/StarBridge.md#个性化-skill-生成路线)。
