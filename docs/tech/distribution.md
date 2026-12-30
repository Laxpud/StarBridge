# 发行包与插件维护

[技术入口](index.md) · [当前架构](architecture.md) · [用户安装说明](../distribution.md)

核对基线：多端插件交付的 `pyproject.toml`、`uv.lock`、各宿主插件声明、`mcp_config.json` 及启动器。本文说明程序、MCP 与 Skill 如何打包和启动；用户安装步骤见安装说明，任务状态见 [TODO](../../TODO.md)。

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

## 本地安装与版本发版

[本地安装脚本](../../scripts/dsh_local_install.py)将当前工作区打包为独立快照并安装到指定 DSH profile；使用和快照保留规则见[用户安装说明](../distribution.md#deepseek-harness)。[Antigravity 本地安装脚本](../../scripts/antigravity_local_install.py)将最小运行时文件集暂存到干净目录、运行 `agy plugin validate --strict` 并调用 `agy plugin install`（避免 `agy plugin install .` 复制 `.git/` 或本地 `outputs/`），详见[Antigravity 安装说明](../distribution.md#antigravity)。两者均不更新市场，也不提交、推送或创建发布。

### 准备版本

在仓库根目录执行以下命令；版本只接受严格递增的 `X.Y.Z`，示例版本需按实际情况替换：

```bash
python3 scripts/release_version.py                 # 检查现有声明一致
python3 scripts/release_version.py --set 0.2.1    # 只准备本地版本修改
```

[版本脚本](../../scripts/release_version.py)核对并修改 Python 包版本、DSH 包、Codex / Claude Code / Antigravity 插件 manifest 及 Registry 版本与依赖 pin，不执行 Git 操作。它不改写历史记录，也不自动调整本文和用户安装说明中带版本号的示例；发布前须人工检查这些说明、更新仍指当前版本的示例，并确认 `uv.lock` 与打包结果。确认差异后，提交及推送仍需维护者明确操作。

### 发布 GitHub Release 与 Vibekits 市场同步

正式版本合入 `main`、推送不可变 `vX.Y.Z` tag 并发布正式 GitHub Release（`vX.Y.Z` 与远端 `main` 指向同一完整提交）后，聚合市场仓库 `Laxpud/my-awesome-vibekits` 通过其集中同步工作流自动读取 Release 的 `publishedAt` 与 URL，回填 Codex、Claude Code 和 DSH 三端目录并提交待审阅 PR。本仓库不再维护跨仓同步工作流或 `VIBEKITS_SYNC_TOKEN`。已发布版本绑定固定提交；合入后续变更准备新发布时应先提升版本号，不能把新提交当成同一旧版本重新发布。

## 发布准备

[`server.json`](../../server.json) 使用 `io.github.Laxpud/starbridge` 和 PyPI 包 `starbridge-cfd`；README 的 `mcp-name` 与其一致。Registry 元数据通过官方 `2025-12-11` JSON Schema 校验。`runtimeArguments --with starbridge-cfd[mcp]==0.2.0` 安装 MCP extra，发行包同名入口启动服务；此前 `0.1.0` 本地 wheel 的 `uvx` 启动验证通过（用 `--find-links` 指向本地发行目录），该历史结果不代表 `0.2.0` 已重新构建或验收，发布后对应形式为 `uvx --with 'starbridge-cfd[mcp]==0.2.0' starbridge-cfd@0.2.0`。不同 Registry 消费者的实际解析仍需分别确认，Schema 通过不代表官方登记成功。[Registry PyPI 元数据规则](https://modelcontextprotocol.io/registry/package-types)要求已发布包的 README 中包含一致的身份标记。

发布物包括 wheel、源码包、同提交的 Skills、Registry 元数据和[安装兼容说明](../distribution.md)。三端历史安装证据及限制见[分发验证记录](../evidence/distribution.md)。外部发布仍须另获授权，并复核名称／身份可用性、生成固定发布 tag、记录最终校验和，再上传 PyPI、发布 Git Release 和登记 Registry。安装验收不代表“全部 Harness、模型与算例工作流均已覆盖”；PyPI 和 Registry 尚未发布；Git Release 状态以仓库为准，插件安装来源与市场同步状态见[插件安装](../distribution.md#三端插件安装推荐)。
