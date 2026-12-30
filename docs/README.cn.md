<a id="readme-top"></a>

<div align="right">
  <a href="../README.md">English</a> | <strong>简体中文</strong>
</div>

<div align="center">
<h1>StarBridge</h1>
<p><strong>帮助 AI Agent 使用 STAR-CCM+ Java API 和宏完成算例工作的桥接层。</strong></p>
</div>

## 适合做什么

StarBridge 帮助 AI Agent 通过本机 [MCP 或共享 JSON CLI](tech/mcp.md) 检查、修改和自动化 STAR-CCM+ 算例，在本机 STAR 2612 上默认使用持久 Python 网关，并支持各已安装版本的 Java 执行。项目目前处于早期开发阶段。

- **读取设置**：通过有界 Python 或 Java 执行步骤（及内置 `cfd` 等可复用辅助模块）一次读取任务相关的设置、对象关系与大数组，并按需检索本机 Javadoc 与用户指南。详见[使用说明](<usage.md>)与[通用执行](tech/generic-execution.md)。
- **受控修改**：先核对目标与约束，在有界步骤或现成配方中执行修改与回读；发生未决异常后经显式核对再恢复写入。详见[通用执行与工作记忆接口](tech/generic-execution.md)。
- **显式保存**：内存中的修改在收到显式保存请求前不会写回文件，可覆盖当前文件或另存新路径；宏执行和 STAR 既有自动保存仍有其自身影响，现成网格／计算配方执行前会先检查自动保存设置，导出配方拒绝覆盖已有文件。详见[会话说明](tech/bridge-session.md)。

生命周期与执行依赖运行时身份核对和所选本机 STAR 安装（本机 STAR 2612 使用持久 Python／预编译 Java 网关，或批处理 Java 执行）。[通用执行与工作记忆接口](tech/generic-execution.md)提供正常工作路径、可复用 Python 辅助模块、现成配方与带场景的经验复用，不再依赖锁版本的结构化目录适配。后台从零创建、请求重放、保存及重新加载已在 STAR 2602 实际执行；在 STAR 2612 上，909 单元层流通道与隔离普通 GUI 会话也已实测默认 Python 网关执行、现成配方、内置辅助模块与显式释放网关。这些是操作通路证据，不是收敛或工程精度验证；其他窗口的自定义布局、子菜单及全部写入链路仍未覆盖，见[验证边界](tech/bridge-session.md#验证边界)、[需求文档](<../StarBridge.md>)和[当前工作](../TODO.md)。

## 参与贡献

欢迎补充具体算例工作流、澄清需求或改进文档。可从[当前里程碑](../TODO.md)查看剩余工作，从[路线图](roadmap.md)查看范围仍待讨论的候选方向。

## 许可证

[MIT](../LICENSE) © 2026 Laxpud。
