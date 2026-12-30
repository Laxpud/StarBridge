# 分发与 Harness 接入

[返回项目入口](../README.zh-CN.md) · [文档入口](index.md) · [工具契约](reference.md) · [维护者分发说明](tech/distribution.md) · [发版与渠道流程](releasing.md)

本页说明如何在 Codex、Claude Code、DeepSeek Harness（DSH）、Antigravity 或独立环境中安装、连接和验证 StarBridge。首次连接后按[使用说明](<usage.md>)开展算例工作；打包资源与启动器内部机制见[维护者分发说明](tech/distribution.md)，发版流程与各渠道发布状态见[发版与渠道流程](releasing.md)。

Python 发行包名为 `starbridge-cfd`（各渠道当前发布状态见[发版与渠道流程](releasing.md#2-分发渠道与发布状态)）；各客户端的历史安装验证与限制集中在[分发验证记录](evidence/distribution.md)。

<a id="三端插件安装"></a>
<a id="三端插件安装推荐"></a>

## 插件安装（推荐）

Codex、Claude Code、DeepSeek Harness（DSH）与 Antigravity 插件共用仓库中的 `skills/starbridge-starccm/`、`src/starbridge/`、`uv.lock` 和 `integrations/plugin/launch.py`，初次启动由共享启动器通过 `uv sync --frozen` 在 `~/.starbridge/runtimes/plugin-<锁文件摘要>/` 准备依赖，后续启动直接复用，不要求手工安装 Python 包或单独复制 Skill。其中 Codex、Claude Code 与 DSH 通过 `Laxpud/my-awesome-vibekits` 市场分发，Antigravity 当前直接从本地检出目录原生安装。

执行机器需要：Linux、`python3`（3.11+）、PATH 中的 `uv`，以及带许可证的本机 STAR-CCM+ 安装（**2612** 具备完整默认 `python_gateway`、`helpers` 与 Python 配方能力；2602 / 2510 支持 `java_batch` 与离线文档/记忆）。插件启动本身不打开算例。

### Codex 与 Claude Code

添加 `Laxpud/my-awesome-vibekits` 市场，再安装 `starbridge`：

```bash
codex plugin marketplace add Laxpud/my-awesome-vibekits
codex plugin add starbridge@laxpud-vibekits
```

Claude Code 中：

```text
/plugin marketplace add Laxpud/my-awesome-vibekits
/plugin install starbridge@laxpud-vibekits
```

更新和移除使用客户端原生插件入口；已有单独配置的 `starbridge` MCP 或手动 Skill 应在确认插件可用后停用，避免重复加载。首次准备依赖受宿主启动超时限制时，可在插件目录先执行 `python3 integrations/plugin/launch.py --prepare`，完成后重连 MCP。

### DeepSeek Harness

从本地工作区打包并安装到指定 profile（不经过远端市场）：

```bash
# 在 StarBridge 仓库根目录执行；将 <profile> 替换为目标 profile 名。
python3 scripts/dsh_local_install.py --profile <profile>
# 仅打包为 .tgz 快照、不修改任何 profile：
python3 scripts/dsh_local_install.py --pack-only
```

脚本需要 Python 3、npm 和 DSH，会将当前工作区打包为独立 `.tgz` 快照（默认保存于 `${XDG_DATA_HOME:-~/.local/share}/starbridge/dsh-packages/`）并执行 `dsh plugin --profile ... add`。请保留已安装的快照文件，修改源码后重新运行脚本并在目标 profile 重载即可生效。也可在 DSH 的 **Discover**（开启 **Custom plugin indexes**）中添加 [Vibekits DSH 索引](https://raw.githubusercontent.com/Laxpud/my-awesome-vibekits/main/dsh/index.json)安装已发布版本；移除使用 `dsh plugin --profile <profile> remove @laxpud/dsh-starbridge`。

如需自定义超时或 STAR 许可证环境变量，在目标 profile 的用户 patch 中覆盖 `starbridge` 行的 `config`（`python`、`env`、`toolCallTimeoutMs`），不把凭据写进插件文件。

### Antigravity

推荐使用仓库自带的本地安装脚本（将插件运行所需的最小文件集暂存为干净目录、执行 `agy plugin validate --strict` 校验后再调用 `agy plugin install`，避免开发工作区中的 `.git/`、`outputs/` 或根目录 `AGENTS.md` 被整目录复制）：

```bash
# 在 StarBridge 仓库根目录执行：
python3 scripts/antigravity_local_install.py
# 若本机已安装旧版 starbridge，可加 --replace 先卸载再重装：
python3 scripts/antigravity_local_install.py --replace
# 仅暂存并严格校验，不安装：
python3 scripts/antigravity_local_install.py --stage-only
```

若检出目录本身纯净（不含 `outputs/`、断链或大型本地算例），也可直接执行 `agy plugin validate .` 与 `agy plugin install /absolute/path/to/StarBridge`（仓库根直接加 `--strict` 时，因根目录贡献者指南 `AGENTS.md` 有意不移入插件规则目录，会产生 1 条预期提示；通过上述脚本暂存的纯净包 `--strict` 为 `0 errors`、`0 warnings`）。

安装后可通过 `agy plugin list --json` 核对已安装插件，再按下方步骤确认 MCP 工具与 Skill 已加载。首次准备依赖受启动超时限制时，同样可在插件目录先执行 `python3 integrations/plugin/launch.py --prepare`。

### 确认安装可用

连接成功后应观察到：

1. MCP 工具列表包含 3 个稳定入口：`starbridge.expand_capabilities`、`starbridge.query`、`starbridge.execute`（22 个业务方法按需展开，不直接全部列出）；
2. 宿主发现领域工作流 Skill `starbridge-starccm`（位于 `skills/starbridge-starccm/SKILL.md`）；
3. 经 `query` 调用 `get_contract` 返回 `"status": "ok"` 及完整契约（含 `capabilities.generic_execution.builtin_helpers: ["cfd"]`）。

连接与 Skill 发现通过后，即可用 `open_session` 接入已有 GUI 或 `.sim` 算例。

## 源码与通用接入

不使用插件时，可在固定虚拟环境中安装本地构建的 wheel，并将 `starbridge-mcp` 接入任意支持 stdio 的 MCP 宿主，或直接使用共享 JSON CLI。

### 安装程序

需要 Linux、Python 3.11+ 和 `uv`。普通 CLI 仅依赖标准库；MCP extra 固定 Python SDK `2.3.0` 与 JSON Schema 依赖：

```bash
uv build --out-dir dist
uv venv /absolute/path/to/starbridge-env
uv pip install --python /absolute/path/to/starbridge-env/bin/python \
  '/absolute/path/to/starbridge_cfd-X.Y.Z-py3-none-any.whl[mcp]'
/absolute/path/to/starbridge-env/bin/starbridge contract
```

**仅在目标版本正式发布到 PyPI 后**，才可使用 `uvx --from 'starbridge-cfd[mcp]==X.Y.Z' starbridge-mcp`（将 `X.Y.Z` 替换为目标版本）。安装后提供以下稳定命令入口：

| 命令 | 用途 |
|---|---|
| `starbridge` | 共享 JSON CLI，`contract` 或业务方法名配合 `--arguments` |
| `starbridge-mcp` | 本机 stdio MCP 服务 |
| `starbridge-cfd` | 与 `starbridge-mcp` 相同，供按发行包名启动的 Registry 消费者使用 |
| `starbridge-session` | 后台会话 CLI |

源码仓库中的 `starbridge.py`、`interfaces/mcp_server.py` 与 `bridge/runner/session_bridge.py` 保留为转发入口。运行数据位于 `~/.starbridge/sessions/`，可重建缓存位于 `~/.starbridge/cache/`，升级或删除虚拟环境不会自动关闭正在运行的 STAR 服务。

### 接入 MCP 与超时配置

Codex 与 Claude Code 可用 `add-mcp 2.6.0` 注册固定环境可执行文件（默认项目作用域，用户作用域加 `--global`）：

```bash
npx add-mcp@2.6.0 /absolute/path/to/starbridge-env/bin/starbridge-mcp \
  --name starbridge -a codex -a claude-code
```

| Harness | 项目 MCP 配置 | 项目 Skill 位置 | 接入说明 |
|---|---|---|---|
| Codex CLI | `.codex/config.toml` | `.agents/skills/` | 需先信任项目目录；可在生成的服务表中补充 `tool_timeout_sec = 600` |
| Claude Code | `.mcp.json` | `.claude/skills/` | 项目 MCP 服务需客户端批准后连接 |
| DeepSeek Harness | profile 插件条目 | `.agents/skills/` 或 `.dsh/skills/` | 合并 [MCP 插件片段](../integrations/deepseek-harness/cordis.fragment.yml)，并在 `env` 中显式传入必要环境变量 |

若 Codex 未加载项目配置，先核对工作目录信任状态与配置层是否被 `disabledReason` 禁用，不要复制到全局配置掩盖问题。工具级 `timeout`（默认 180 秒）仅控制单次 STAR 等待，宿主总超时应更长；取消、断线或超时不代表 STAR 已撤销操作，重连后先查 `session_status` 与 `get_execution`。

### 独立安装与移除 Skill

使用源码或独立 MCP 接入时，可单独安装领域 Skill [starbridge-starccm](<../skills/starbridge-starccm/SKILL.md>)：

```bash
npx skills@1.7.4 add /absolute/path/to/StarBridge \
  --skill starbridge-starccm -a codex -a claude-code -a universal
```

用户级 DSH 需将 `skills/starbridge-starccm/` 放入 `~/.dsh/skills/` 或在 `customSkillDirs` 中显式指定。移除独立配置与 Skill：

```bash
npx add-mcp@2.6.0 remove starbridge -a codex -a claude-code
npx skills@1.7.4 remove starbridge-starccm
```

移除前请先显式处理活动 STAR 会话；移除配置不会关闭后台服务。

## 进一步阅读

- [使用说明](usage.md)：算例接入、引擎选型、`helpers`、配方与恢复流程。
- [会话使用说明](tech/bridge-session.md)：连接算例、2612 网关生命周期、保存、断开与数据保留。
- [维护者分发说明](tech/distribution.md)：打包资源、插件启动器与宿主 manifest 维护。
- [发版与渠道流程](releasing.md)：版本同步脚本、渠道发布状态、发版清单与发布准备。
- [分发验证记录](evidence/distribution.md)：历史安装批次、版本与未覆盖范围。
