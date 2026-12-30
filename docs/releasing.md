# 发版与渠道流程

[文档入口](index.md) · [用户安装说明](distribution.md) · [发行包与插件维护](tech/distribution.md) · [当前工作](../TODO.md)

本页维护 StarBridge 的分支与版本策略、各分发渠道当前发布状态（单点真相）、发版前后检查清单及外部发布准备。打包资源、共享启动器与宿主 manifest 内部机制见[发行包与插件维护](tech/distribution.md)；用户侧安装与接入步骤见[分发与 Harness 接入](distribution.md)。

## 1. 分支与版本策略

- **`dev` 为日常开发分支**：大改动或并行实验按需从 `dev` 切特性分支（`feat/*`、`fix/*`、`refactor/*`）或使用 `git worktree`，完成后合回 `dev`。
- **`main` 仅保留正式发布态**：仓库 [`.githooks/pre-commit`](../.githooks/pre-commit) 默认拦截对 `main`/`master` 的直接提交（合并解决冲突提交与显式设置 `ALLOW_MAIN_COMMIT=1` 除外）。
- **不可变 Tag**：每个正式发版节点在 `main` 上打不可变 `vX.Y.Z` tag 并发布对应 GitHub Release，永久绑定该提交快照。合入后续变更准备新发布时须先严格递增版本号，不得把新提交复用同一旧版本重新发布。
- **SemVer 口径**：

| 级别 | 版本变化 | 适用改动 |
| --- | --- | --- |
| **Patch** | `0.2.x` | 文档与文案修正、缺陷修复、依赖小更新，以及不改变公开接口或命令契约的内部改进 |
| **Minor** | `0.x.0` | 向后兼容的新业务方法、参数、内置辅助模块、新宿主插件适配或工作流增强（0.x 阶段破坏性改动亦须在变更记录 `Breaking Changes` 中显式公告） |
| **Major** | `x.0.0` | 破坏性接口/方法移除、默认入口或协议契约不兼容变更 |

### 唯一版本校验与同步入口

在仓库根目录通过 [release_version.py](../scripts/release_version.py) 统一核对或同步全部 6 处版本声明（`src/starbridge/__init__.py`、`package.json`、`.codex-plugin/plugin.json`、`.claude-plugin/plugin.json`、`.antigravity-plugin/plugin.json`、`server.json`），禁止手改单个文件；版本号只接受严格递增的 `X.Y.Z`：

```bash
python3 scripts/release_version.py                # 检查 6 处声明一致
python3 scripts/release_version.py --set X.Y.Z    # 仅准备本地版本修改
```

脚本不执行 Git 操作，也不改写历史记录或正文中的版本示例；确认差异后，提交、合并、打 tag 与推送仍须维护者明确授权。

## 2. 分发渠道与发布状态

下表是各分发渠道与外部市场发布状态的唯一维护位置；其他活动文档统一链接至本页，不重复拷贝发布状态。

| 渠道 / 宿主 | 当前发布状态 | 分发与同步方式 |
| --- | --- | --- |
| **GitHub Releases (`vX.Y.Z`)** | **已公开发布**（已发布 `v0.1.2`、`v0.2.0`） | 与 `main` 同提交的不可变 tag 与正式 Release，是外部市场拉取同步的唯一上游事实源 |
| **Codex / Claude Code / DSH（Vibekits 市场）** | **已接入集中拉取同步** | 正式 GitHub Release 发布后，聚合市场仓库 `Laxpud/my-awesome-vibekits` 自动读取 Release 的 `publishedAt` 与 URL，回填三端目录并提交待审阅 PR（详见其[市场维护指南](https://github.com/Laxpud/my-awesome-vibekits/blob/main/docs/maintenance.md)）；本仓库不维护跨仓推送脚本或 Token |
| **DSH（本地快照）** | **本地打包安装已就绪** | 运行 [dsh_local_install.py](../scripts/dsh_local_install.py) 打包当前工作区 `.tgz` 快照并安装到指定 profile（不经过远端市场） |
| **Antigravity** | **原生本地安装已就绪**（尚未纳入 Vibekits 市场同步） | 运行 [antigravity_local_install.py](../scripts/antigravity_local_install.py) 暂存纯净目录、`agy plugin validate --strict` 校验并安装到本机 |
| **PyPI (`starbridge-cfd`)** | **尚未公开发布** | 本地 wheel / sdist 构建已就绪；首次公开发布须另获授权，见[发布准备](#发布准备) |
| **MCP Registry (`io.github.Laxpud/starbridge`)** | **尚未公开发布** | `server.json` 已通过官方 `2025-12-11` Schema 校验；随 PyPI 正式发布后另获授权登记，见[发布准备](#发布准备) |

## 3. 发版 Checklist

### 发版前准备与校验

1. **触发发版预检**：准备发版、升版本号或合入 `main` 前，主动提醒并显式调用 `git-release-standard` 执行发版预检。
2. **核对基线与文档漂移**：运行 `git diff <doc-baseline>..HEAD --stat`，核对受影响的活动文档（架构、契约、分发、使用说明），确保无残留的会话措辞或过时状态。
3. **升级版本与更新双语变更记录**：运行 `python3 scripts/release_version.py --set X.Y.Z`；将 [CHANGELOG.md](../CHANGELOG.md) 与 [CHANGELOG.zh-CN.md](../CHANGELOG.zh-CN.md) 中 `## [Unreleased]` 下的公开变更归入 `## [X.Y.Z] - YYYY-MM-DD`，确认 `uv.lock` 与打包结果一致。
4. **执行本地验证门禁**：
   ```bash
   uv run --extra mcp python -m unittest discover -s tests
   python3 scripts/release_version.py
   python3 ~/.gemini/config/skills/project-docs/scripts/audit_docs.py . --strict
   python3 scripts/antigravity_local_install.py --stage-only
   python3 scripts/dsh_local_install.py --pack-only
   ```
5. **合并、打 Tag 并发布正式 Release**：列出完整命令与影响范围并获得明确授权后，将 `dev` 合并至 `main`，推送 `main` 与 `vX.Y.Z` tag，并创建与 `main` 同提交的正式 GitHub Release，触发 `Laxpud/my-awesome-vibekits` 集中拉取同步。

### 发版后同步

1. **同步 `main` 回 `dev`**：获授权后切回 `dev` 并将 `main` 的发版提交合回（`git merge --ff-only main` 或常规 merge），保持双分支基线对齐。
2. **更新文档核对基线**：将 [技术文档索引](tech/index.md)、[MCP 与 CLI 契约参考](reference.md) 与 [发行包与插件维护](tech/distribution.md) 顶部的核对基线更新为 `vX.Y.Z（dev @ <sha>）`。
3. **翻转任务与路线图状态**：更新 [TODO.md](../TODO.md) 与 [路线图](roadmap.md) 中与本次发版相关的状态表述，确认不残留过时的待发版或临时会话措辞。

## 发布准备

[`server.json`](../server.json) 使用 `io.github.Laxpud/starbridge` 和 PyPI 包 `starbridge-cfd`；README 的 `mcp-name` 与其一致。Registry 元数据通过官方 `2025-12-11` JSON Schema 校验。`runtimeArguments --with starbridge-cfd[mcp]==X.Y.Z`（由 `scripts/release_version.py` 随版本同步）安装 MCP extra，发行包同名入口启动服务；此前 `0.1.0` 本地 wheel 的 `uvx` 启动验证通过（用 `--find-links` 指向本地发行目录），该历史结果不代表后续版本已重新构建或验收，PyPI 正式发布后对应形式为 `uvx --with 'starbridge-cfd[mcp]==X.Y.Z' starbridge-cfd@X.Y.Z`。不同 Registry 消费者的实际解析仍需分别确认，Schema 通过不代表官方登记成功。[Registry PyPI 元数据规则](https://modelcontextprotocol.io/registry/package-types)要求已发布包的 README 中包含一致的身份标记。

发布物包括 wheel、源码包、同提交的 Skills、Registry 元数据和[安装兼容说明](distribution.md)。历史安装证据及限制见[分发验证记录](evidence/distribution.md)。PyPI 上传与 MCP Registry 登记仍须另获授权，并在发布前复核名称／身份可用性、对应不可变发布 tag 与最终制品校验和。安装验收不代表“全部 Harness、模型与算例工作流均已覆盖”；多端插件安装与接入方式见[插件安装](distribution.md#插件安装推荐)。
