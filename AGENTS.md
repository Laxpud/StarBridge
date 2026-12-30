# AGENTS.md

按当前任务需要阅读相关部分：

| 任务涉及 | 阅读入口 |
| --- | --- |
| 文档总览与归档索引 | [文档入口](<docs/index.md>) |
| 设计取舍与评审标准 | [基本哲学](<PHILOSOPHY.md>) |
| 当前工作与任务状态 | [TODO.md](<TODO.md>) |
| 项目用法与安装 | [中文说明](<README.zh-CN.md>)、[英文说明](<README.md>) |
| MCP 与 CLI 业务接口契约 | [MCP 与 CLI 契约参考](<docs/reference.md>) |
| 当前实现、架构与源码分工 | [技术文档索引](<docs/tech/index.md>) |
| 项目定位与需求 | [需求规格](<docs/specs/spec-2026-11-12-starbridge-requirements.md>) |
| 后续候选与未来安排 | [路线图](<docs/roadmap.md>) |
| 版本变更记录 | [CHANGELOG.md](<CHANGELOG.md>)、[CHANGELOG.zh-CN.md](<CHANGELOG.zh-CN.md>) |
| 分支、发版清单与渠道状态 | [发版与渠道流程](<docs/releasing.md>) |
| 发行包、启动器与宿主 manifest 维护 | [发行包与插件维护](<docs/tech/distribution.md>) |

## 本地安装与市场同步

- [DSH 本地安装脚本](<scripts/dsh_local_install.py>)：将本地源码打包并安装到指定 DSH profile。
- [Antigravity 本地安装脚本](<scripts/antigravity_local_install.py>)：暂存纯净插件目录、执行严格校验并安装到本机 Antigravity。
- Vibekits 市场同步由 `Laxpud/my-awesome-vibekits` 从本仓库正式 GitHub Release 集中拉取，本仓库不维护跨仓推送脚本或 Token。

## 分支与发版红线

- `dev` 为日常开发分支，大改动或并行实验按需从 `dev` 切特性分支（`feat/*`、`fix/*`、`refactor/*`）或 `git worktree` 完成后合回 `dev`；`main` 仅保留正式发布态，若当前位于 `main`/`master`，修改前先提醒并切回开发分支，未经明确授权不直接编辑。
- 开发期在 `dev`（或特性分支）产生公开或实质改动时，及时同步追加到 [CHANGELOG.md](<CHANGELOG.md>) 和 [CHANGELOG.zh-CN.md](<CHANGELOG.zh-CN.md>) 的 `## [Unreleased]` 下，不提前写入正式版本号与发布日期。
- 唯一版本校验与同步入口为 `python3 scripts/release_version.py`（统一核对或 `--set` 更新 `package.json`、`.codex-plugin/plugin.json`、`.claude-plugin/plugin.json`、`.antigravity-plugin/plugin.json`、`server.json` 与 `src/starbridge/__init__.py`，不手改单个版本声明）；关键检查命令为 `uv run --extra mcp python -m unittest discover -s tests`、`python3 scripts/release_version.py` 与文档审计 `audit_docs.py . --strict`（只读静态检查，可安全自动运行）。发版清单、渠道状态与市场同步细节见 [发版与渠道流程](<docs/releasing.md>)。
- 准备发版、升版本号或合入 `main` 前，主动提醒用户显式调用 `git-release-standard` 执行发版预检与清单。
- `git merge`、`git rebase`、`git tag`、`git push`、创建远端 Release 与删除分支须先列出完整命令与影响范围，获用户明确授权后执行。

## README 维护

- 修改公开内容导致与 README 已有内容产生冲突时，仅同步修正 [README.md](<README.md>) 和 [README.zh-CN.md](<README.zh-CN.md>) 中受影响的已有内容，使其与公共事实对齐；无冲突不顺带修改。未经用户明确授权，不新增内容；删除任何 README 现有内容前须征得用户同意。
- 本次改动产生值得补充或调整的 README 内容时，主动沿用现有章节、格式和语气提出具体修改草案，说明位置与理由，并询问是否同步更新 [README.md](<README.md>) 和 [README.zh-CN.md](<README.zh-CN.md>)；确认前不写入，不仅等待用户提出要求。
