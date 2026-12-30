<a id="readme-top"></a>

<!-- mcp-name: io.github.Laxpud/starbridge -->

<div align="right">
  <strong>English</strong> | <a href="docs/README.cn.md">简体中文</a>
</div>

<div align="center">
<h1>StarBridge</h1>
<p><strong>A bridge for AI agents to use STAR-CCM+ Java APIs and macros for simulation work.</strong></p>
</div>

## What this project is for

StarBridge helps AI agents inspect, modify, and automate STAR-CCM+ simulations through a local [MCP interface or shared JSON CLI](docs/tech/mcp.md), defaulting to a persistent Python gateway on local STAR 2612 and supporting Java execution across installed versions. It is in early development.

- **Read settings:** use bounded Python or Java execution steps (and reusable helpers such as `cfd`) to read task-relevant settings, relationships, and bulk arrays in one call, with local Javadoc and User Guide lookup on demand. See [usage](<docs/usage.md>) and [generic execution](docs/tech/generic-execution.md).
- **Make controlled changes:** inspect targets and constraints, apply edits and readback in bounded steps or prepared recipes, and reconcile uncertain failures explicitly before further writes. See [generic execution and working memory](docs/tech/generic-execution.md).
- **Save explicitly:** in-memory edits remain unsaved until an explicit save writes the current file or saves to a new path. Macro execution and STAR's existing automatic-save settings have their own effects; prepared mesh and solver recipes check autosave settings before execution, and export recipes refuse to overwrite existing outputs. See [session operations](docs/tech/bridge-session.md).

Lifecycle and execution rely on runtime identity checks and the selected local STAR installation (using a persistent Python or precompiled Java gateway on local STAR 2612, or batch Java execution). The [generic execution and working-memory interfaces](docs/tech/generic-execution.md) provide the normal workflow, reusable Python helpers, prepared recipes, and contextual knowledge without version-locked catalog adaptation. Background creation, request replay, saving, and reloading were exercised on STAR 2602; on STAR 2612, a 909-cell laminar channel and an isolated ordinary GUI session have been exercised with default Python gateway execution, prepared recipes, built-in helpers, and explicit gateway release. This is operation-path evidence, not convergence or engineering validation; custom GUI layouts, nested-menu presentation, and exhaustive write-path validation remain outside verified coverage. See the [validation limits](docs/tech/bridge-session.md#验证边界), [requirements](<StarBridge.md>), and [current work](TODO.md).

## Contributing

Contributions can describe concrete simulation workflows, clarify requirements, or improve the documents. See the [current milestone](TODO.md) for remaining work and the [roadmap](docs/roadmap.md) for proposals whose scope is still open.

## License

[MIT](LICENSE) © 2026 Laxpud.
