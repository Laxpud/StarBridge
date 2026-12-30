<a id="readme-top"></a>

<div align="right">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</div>

<div align="center">

<h1>StarBridge</h1>

<p><strong>将 AI Agent 安全接入本机 STAR-CCM+ 会话：2612 毫秒级统一 Python 网关、零侵入 GUI 协同、离线精准版本文档与可恢复执行凭据。</strong></p>

</div>

## 适合做什么

StarBridge 提供本机 MCP 服务（3 个按需展开入口 `expand_capabilities`、`query`、`execute`，承载 22 个业务方法）与同源 JSON CLI。它不把 STAR-CCM+ 限死在固定的专用工具清单里，而是优先接手已打开的本机 GUI 或启动自有后台服务，直接基于所选安装版本的官方 API 执行有界 Python 或 Java 步骤。在 STAR-CCM+ 2612 上，GUI 协同与后台会话统一默认通过独立的 `-batch pygateway` 客户端执行——不侵入 STAR 原生交互式 Python Console，同时为 AI 提供毫秒级往返与完整进程崩溃隔离。

| 维度 | 仅靠 AI + STAR 2612 原生 Python / 批处理 | 接入 StarBridge（STAR 2612） |
| --- | --- | --- |
| **GUI 实时协同** | 原生 Python Console 仅走私有父子管道、无外部 IPC；命令行批处理往往要关 GUI 或反复重载数 GB 算例 | 零配置接入已打开的普通 GUI；空闲 **5 秒**自动释放或 **~0.6–0.7 秒**显式 `release_gateway` 交还窗口，崩溃与用户 GUI 进程隔离 |
| **多轮探索速度** | 临时批处理每次 **6–7 秒**，重载算例 **11–43 秒+**；原生 Py4J `list(double[])` 读 10 万点需 **3.1 秒** | 热请求中位 **4.5–10 ms**（比批处理快 **~630 倍**），`bulk_doubles` 读 10 万点 **40.4 ms**（快 **~77 倍**），端到端 5 次热操作合计 **121 ms** |
| **API 准确度与复用** | 凭记忆猜 API 或在海量本地 HTML 中硬搜；每次对话重复写对象遍历样板 | 按所选安装离线检索官方 Javadoc（含继承链）与用户指南（32 KiB 有界分页），内置 `helpers=["cfd"]`（规避 `getFunction()` 静默创建陷阱）与 `starbridge-starccm` 领域 Skill |
| **写入与大算例安全** | 默认 Py4J 0.10.9.9 存在半帧截断与 EOF 静默重发写请求风险；超时后状态不明易盲目重试 | 修复半帧截断并禁止写路径重发，`request_id` 幂等、自动保存与原子 `CREATE_NEW` 防覆盖保护、`uncertain` 写锁 + `reconcile_execution` 显式核对，不默认复制多 GB `.sim` |
| **跨会话经验沉淀** | 每次重新踩坑单位语法（`<1 deg>`）、模型前提与版本差异 | 用户/项目分层工作记忆，分离可复用知识/Python·Java 配方与精简案例证据，写前自动拦截敏感凭据 |

**适用边界：** 受管会话当前仅支持 Linux。操作通路已在 STAR-CCM+ 2612（909 单元层流通道及隔离普通 GUI）和 2602（`java_batch`）实机验证；执行成功不代表网格无关性或 CFD 求解收敛，详见[验证边界](docs/tech/bridge-session.md#验证边界)。

## 环境准备

- **系统与 Python**：Linux、Python 3.11+，以及 PATH 中的 [`uv`](https://docs.astral.sh/uv/)。
- **STAR-CCM+**：带许可证的本机安装。**STAR-CCM+ 2612**（含随附 `ccmpython3` 与 JDK）支持默认 `python_gateway`、`java_gateway`、`helpers` 与 Python 配方；**2602 / 2510** 支持 `java_batch` 及离线文档/记忆能力。

## 快速开始

推荐通过插件安装（共用 `src/starbridge/`、`uv.lock` 与 `starbridge-starccm` 领域 Skill）：

**Codex CLI**

```bash
codex plugin marketplace add Laxpud/my-awesome-vibekits
codex plugin add starbridge@laxpud-vibekits
```

**Claude Code**

```text
/plugin marketplace add Laxpud/my-awesome-vibekits
/plugin install starbridge@laxpud-vibekits
```

**DeepSeek Harness（本地工作区打包安装）**

```bash
python3 scripts/dsh_local_install.py --profile <your-profile>
```

**Antigravity（本地检出目录原生安装）**

```bash
python3 scripts/antigravity_local_install.py
```

需要独立构建 wheel、手动接入 `starbridge-mcp` 或直接使用 JSON CLI 时，见[分发与 Harness 接入](docs/distribution.md)。

### 确认已跑通

1. 确认宿主已发现 3 个 MCP 入口（`starbridge.expand_capabilities`、`starbridge.query`、`starbridge.execute`）及 `starbridge-starccm` Skill（或在仓库根目录运行 `python3 starbridge.py contract`，预期返回 `"status": "ok"`）。
2. 让 AI 通过 `open_session` 连接已打开或磁盘上的 `.sim` 算例，并用一次 `execute_macro`（`helpers=["cfd"]`，外部 GUI 附 `release_gateway=true`）读取算例摘要。

## 更多文档

| 文档 | 用途 |
| --- | --- |
| [分发与 Harness 接入](docs/distribution.md) | Codex / Claude Code / DSH / Antigravity 插件安装、独立 CLI/MCP 接入与超时配置 |
| [使用说明](docs/usage.md) | 日常操作流程、执行引擎选型、`helpers`、配方与故障恢复 |
| [MCP 与 CLI 契约参考](docs/reference.md) | 3 个按需入口、22 个业务方法、32 KiB 分页预算、材料读取与同源 JSON CLI |
| [STAR-CCM+ 领域工作流 Skill](skills/starbridge-starccm/SKILL.md) | 2612 统一网关规则、高频坑位与 GUI 释放约定 |
| [技术文档](docs/tech/index.md) | 系统架构、2612 网关生命周期、通用执行、打包维护与本地开发检查 |
| [变更记录](CHANGELOG.zh-CN.md) | 面向用户的版本变更与破坏性迁移说明 |
| [当前工作与路线图](TODO.md) | 当前里程碑进度；未来候选见[路线图](docs/roadmap.md) |
| [文档总览](docs/index.md) | 全部活动文档、需求规格、发版流程、架构决策与历史归档总入口 |

## 参与贡献

欢迎补充具体算例工作流、澄清需求或改进代码与文档。提交前可先查阅 [TODO.md](TODO.md)、[路线图](docs/roadmap.md) 和[技术文档](docs/tech/index.md)。

## 许可证

本项目基于 [MIT 许可证](LICENSE)发布 © 2026 Laxpud。
