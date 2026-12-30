# 发行包与插件维护

[文档入口](../index.md) · [技术入口](index.md) · [当前架构](architecture.md) · [用户安装说明](../distribution.md) · [发版与渠道流程](../releasing.md)

核对基线：`v0.2.0`（`dev @ 3bdca02`），涵盖多端插件交付的 `pyproject.toml`、`uv.lock`、各宿主插件声明、`mcp_config.json` 及启动器。本文说明程序、MCP 与 Skill 的打包资源、共享启动器与本地试装机制；用户安装步骤见[用户安装说明](../distribution.md)，分支策略、版本同步、渠道发布状态与发版清单见[发版与渠道流程](../releasing.md)，任务状态见 [TODO](../../TODO.md)。

## 交付内容与启动过程

Python 生产代码统一位于 `src/starbridge/`（含内置辅助包 `src/starbridge/helpers/cfd.py`）。构建出的 `starbridge-cfd` 包包含 Python 模块及 4 个通用 Java 模板资源（`StarBridgeLifecycle`、`StarBridgeLaunch`、`StarBridgeProgram`、`GuiPresentation`）；不包含 STAR、许可证、完整 Javadoc、旧静态目录 JSON、用户算例或运行产物。源码根目录的兼容脚本只负责转发到包内实现，不提供原顶层内部模块的导入别名。

插件复用同一份源码、Skill 和锁文件，各宿主只适配声明、启动及 Skill 发现。共享启动器依次定位插件根目录、按锁文件摘要选择用户目录环境、运行 `uv sync --frozen --no-dev --extra mcp --no-install-project`，再从插件的 `src/` 启动 `starbridge.mcp`。依赖环境可以复用，业务源码始终来自当前插件安装位置。

`STARBRIDGE_PLUGIN_DATA` 可覆盖启动器的数据根目录，默认是 `~/.starbridge`；环境位于其 `runtimes/plugin-<锁文件摘要>/`。启动器设置 `PYTHONDONTWRITEBYTECODE=1`，Python 使用 `-P` 避免宿主工作目录中的同名脚本遮蔽包。准备信息写入 stderr，stdout 留给 MCP 协议；`--prepare` 只准备依赖。

| 文件或分组 | 维护职责 |
|---|---|
| [pyproject.toml](../../pyproject.toml)、[MANIFEST.in](../../MANIFEST.in) | Python 构建、命令入口和随包资源；版本来自包内 `__version__` |
| [uv.lock](../../uv.lock) | 插件依赖版本与复用环境标识的依据 |
| [launch.py](../../integrations/plugin/launch.py) | 多端（Codex / Claude Code / DSH / Antigravity）共用的依赖准备及 stdio 启动器 |
| [.codex-plugin/](../../.codex-plugin/)、[.claude-plugin/](../../.claude-plugin/) | Codex 和 Claude Code 插件声明 |
| [.antigravity-plugin/](../../.antigravity-plugin/)、[mcp_config.json](../../mcp_config.json) | Antigravity 原生插件声明与根目录 MCP 配置（Antigravity 仅从插件根目录加载 `mcp_config.json`，通过 `${PLUGIN_ROOT}/integrations/plugin/launch.py` 复用共享启动器） |
| [integrations/plugin/](../../integrations/plugin/) | Codex / Claude Code 宿主 MCP 启动配置 |
| [package.json](../../package.json)、[DSH 适配器](../../integrations/deepseek-harness/) | DSH bundle、provider 和可打包文件范围 |
| [STAR-CCM+ 工作流 Skill](<../../skills/starbridge-starccm/SKILL.md>)及 `agents/openai.yaml` | 多端共用的领域工作流 Skill（2612 统一网关、`helpers=["cfd"]`、高频坑位与安全红线） |
| [server.json](../../server.json) | 待发布的 MCP Registry 元数据 |

Python 要求 3.11+，普通 CLI 使用标准库；MCP extra 声明 SDK `2.3.0` 和 JSON Schema 依赖。STAR 安装、许可证、本机 Javadoc 与 Java 编译条件见[架构依赖](architecture.md#源码对应关系)。`my-awesome-vibekits` 仓库维护聚合 catalog 和三端（Codex / Claude Code / DSH）市场索引，不复制这里的业务源码；Antigravity 当前直接从本地检出目录原生安装，尚未纳入 Vibekits 市场同步。

## 本地安装脚本与发版衔接

- [DSH 本地安装脚本](../../scripts/dsh_local_install.py)：将当前工作区打包为独立 `.tgz` 快照并安装到指定 DSH profile（支持 `--pack-only` 干跑）；使用与快照保留规则见[用户安装说明](../distribution.md#deepseek-harness)。
- [Antigravity 本地安装脚本](../../scripts/antigravity_local_install.py)：将最小运行时文件集暂存到干净目录、运行 `agy plugin validate --strict` 并调用 `agy plugin install`（避免 `agy plugin install .` 复制 `.git/` 或本地 `outputs/`，支持 `--stage-only` 干跑），详见[Antigravity 安装说明](../distribution.md#antigravity)。
- 两个脚本均只作用于本机，不更新远端市场，也不执行 Git 提交、推送或创建发布。

分支策略、6 处版本统一同步（[release_version.py](../../scripts/release_version.py)）、各渠道当前发布状态（GitHub Releases / Vibekits 市场集中拉取 / PyPI / MCP Registry）、发版前后检查清单与 `server.json` 发布准备统一维护在[发版与渠道流程](../releasing.md)（含[发布准备](../releasing.md#发布准备)）。
