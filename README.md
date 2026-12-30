<a id="readme-top"></a>

<!-- mcp-name: io.github.Laxpud/starbridge -->

<div align="right">
  <strong>English</strong> | <a href="README.zh-CN.md">简体中文</a>
</div>

<div align="center">

<h1>StarBridge</h1>

<p><strong>Connect AI coding agents directly to local STAR-CCM+ sessions with a persistent 2612 Python gateway, zero-touch GUI collaboration, offline version-locked docs, and crash-safe receipts.</strong></p>

</div>

## What It Does

StarBridge exposes a local MCP server (3 progressive-disclosure tools: `expand_capabilities`, `query`, `execute` covering 22 methods) and a shared JSON CLI. Instead of wrapping STAR-CCM+ into a rigid fixed tool list, it attaches to an already-open local GUI or launches an owned background server and executes bounded Python or Java steps directly against the installed STAR-CCM+ API. On STAR-CCM+ 2612, both GUI and background sessions use an isolated `-batch pygateway` client by default—leaving STAR's interactive GUI Python Console untouched while giving AI millisecond round-trips and full process isolation.

| Dimension | Plain AI + STAR 2612 Native Python / Batch | With StarBridge (STAR 2612) |
| --- | --- | --- |
| **Live GUI collaboration** | GUI Python Console uses private `stdin`/`stdout` pipes with no external IPC; batch CLI forces closing GUI or reloading multi-GB `.sim` files | Zero-touch attach to an open GUI session; **5 s** idle auto-release or **~0.6–0.7 s** instant `release_gateway` returns full GUI control while isolating crashes from the user's window |
| **Multi-turn iteration speed** | **6–7 s/call** ephemeral batch clients, or **11–43 s+** per `.sim` reload; naive Py4J `list(double[])` takes **3.1 s** for 100k doubles | **4.5–10 ms** hot `python_gateway` calls (**~630×** faster than batch), **40.4 ms** for 100k `double[]` via `bulk_doubles` (**~77×** faster), 5 hot E2E ops in **121 ms** |
| **API accuracy & workflow reuse** | Guessing APIs or grepping thousands of local HTML files; repeating boilerplate every chat | Version-locked local Javadoc (with inheritance) & User Guide search (32 KiB bounded), built-in `helpers=["cfd"]` (prevents `getFunction()` silent creation), plus the `starbridge-starccm` domain skill |
| **Write & large-case safety** | Default Py4J 0.10.9.9 risks half-frame truncation and silent write replay on EOF; timeouts leave unknown mutations | Hardened Py4J framing & no-retry writes, `request_id` idempotency, autosave & atomic `CREATE_NEW` export guards, `uncertain` write-lock + `reconcile_execution`, no default `.sim` copying |
| **Cross-session memory** | Re-discovering unit syntax (`<1 deg>`) and solver quirks in every conversation | Project/user working memory separating reusable knowledge & Python/Java recipes from concise case evidence, with pre-write secret/credential blocking |

**Scope & limits:** Managed sessions currently require Linux. Live operation paths are verified on STAR-CCM+ 2612 (909-cell channel and isolated ordinary GUI) and 2602 (`java_batch`); operation success does not certify mesh independence or CFD convergence. See [validation boundaries](docs/tech/bridge-session.md#验证边界).

## Prerequisites

- **OS & Python:** Linux, Python 3.11+, and [`uv`](https://docs.astral.sh/uv/) on `PATH`.
- **STAR-CCM+:** A licensed local installation. **STAR-CCM+ 2612** (with bundled `ccmpython3` and JDK) unlocks the default `python_gateway`, `java_gateway`, `helpers`, and Python recipes; **2602 / 2510** run through `java_batch` and offline docs/memory.

## Quick Start

Install as a plugin in your AI harness (shares `src/starbridge/`, `uv.lock`, and the `starbridge-starccm` skill):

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

**DeepSeek Harness (local workspace snapshot)**

```bash
python3 scripts/dsh_local_install.py --profile <your-profile>
```

**Antigravity (local checkout)**

```bash
python3 scripts/antigravity_local_install.py
```

For standalone wheel, `starbridge-mcp`, or JSON CLI setup without a plugin, see [Installation & Harness Setup](docs/distribution.md).

### Verify It Works

1. Confirm your host sees the 3 MCP entry tools (`starbridge.expand_capabilities`, `starbridge.query`, `starbridge.execute`) and the `starbridge-starccm` skill (or run `python3 starbridge.py contract` from the repo root and expect `"status": "ok"`).
2. Ask your AI agent to connect to an open or saved `.sim` file (`open_session`) and inspect it in one call (`execute_macro` with `helpers=["cfd"]` and `release_gateway=true` for an open GUI).

## Documentation

| Document | Purpose |
| --- | --- |
| [Installation & Harness Setup](docs/distribution.md) | Plugin install for Codex / Claude Code / DSH / Antigravity, standalone CLI/MCP setup, timeouts |
| [Usage Guide](docs/usage.md) | Day-to-day workflows, engine selection, helpers, recipes, and failure recovery |
| [MCP & CLI Reference](docs/reference.md) | 3 entry tools, 22 business methods, 32 KiB pagination, artifact reading, and JSON CLI |
| [STAR-CCM+ Workflow Skill](skills/starbridge-starccm/SKILL.md) | Domain instructions, common STAR-CCM+ traps, and GUI release rules |
| [Technical Docs](docs/tech/index.md) | Architecture, 2612 gateway lifecycle, generic execution, packaging, and local dev checks |
| [Changelog](CHANGELOG.md) | User-facing changes and breaking migrations |
| [Current Work & Roadmap](TODO.md) | Active milestone status; future backlog in [docs/roadmap.md](docs/roadmap.md) |
| [Documentation Index](docs/index.md) | Complete index of active docs, requirements spec, releasing guide, ADRs, and archives |

## Contributing

Contributions describing concrete simulation workflows, clarifying requirements, or improving code and documentation are welcome. Check [TODO.md](TODO.md), [docs/roadmap.md](docs/roadmap.md), and [Technical Docs](docs/tech/index.md) before opening a PR.

## License

Released under the [MIT License](LICENSE) © 2026 Laxpud.
