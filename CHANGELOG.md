**English** | [简体中文][zh]

# Changelog

Public user-facing release notes in reverse chronological order.

## [Unreleased]

### Changed

- Reorganize documentation layout to match repository conventions: add unified `docs/index.md` hub and dedicated `docs/releasing.md` release/channel guide, promote `docs/tech/mcp.md` to `docs/reference.md`, move `StarBridge.md` to `docs/specs/spec-2026-11-12-starbridge-requirements.md`, replace the `CLAUDE.md` symlink with a regular `@AGENTS.md` file, single-source release/channel status, and align active docs with `v0.2.0` (`dev @ 3bdca02`).
- Clear the volatile repo-internal doc path from the built-in working-memory seed evidence (`references: []`) and clarify in the memory contract/docs that `evidence.references` should hold durable runtime-resolvable references (official STAR-CCM+ API symbols, user guide topics, public URLs, or execution `request_id`/`evidence` identifiers).

### Removed

- Remove the cross-repository Vibekits release sync workflow (`.github/workflows/release-vibekits.yml`) and script (`scripts/sync_vibekits_release.py`); marketplace updates are now pulled centrally by `Laxpud/my-awesome-vibekits` from published GitHub Releases.

## [0.2.0] - 2026-12-30

### Breaking Changes

- Remove the legacy structured catalog, runtime Bean discovery, Inspector snapshot, and standalone file-bridge layers, along with the 10 `structured` MCP/CLI methods (`get_capabilities`, `find_objects`, `browse_tree`, `search_settings`, `relocate_object`, `describe_object`, `read_properties`, `modify_property`, `execute_operation`, `inspect_session`), the `starbridge://catalog/{release}` resource, `object_parameters` binding in `execute_macro`, and the `starbridge-file` / `starbridge-catalog` CLI scripts. Historical implementations remain archived under tag `archive/structured-catalog`.
- Reject execution of legacy `memory:*` recipes declaring `type: "object_reference"` in `execute_recipe` (existing records remain readable via `get_memory`).

### Added

- Add native Antigravity plugin adapter (`.antigravity-plugin/plugin.json`, repo-root `mcp_config.json` launching shared `integrations/plugin/launch.py` via `${PLUGIN_ROOT}`, and clean-bundle installer `scripts/antigravity_local_install.py`), wire it into `scripts/release_version.py` and `MANIFEST.in`, and document local Antigravity install/validate setup (Vibekits marketplace sync remains Codex / Claude Code / DSH).
- Add `helpers` parameter on `python_gateway` `execute_macro` calls (supporting built-in `"cfd"` helper pack `src/starbridge/helpers/cfd.py` and explicit local `.py` files, pre-dispatch syntax checked, SHA-256 bound into `request_id` fingerprints, and isolated per request without mutating `sys.modules`), exposed via `get_contract` (`capabilities.generic_execution.builtin_helpers`).
- Add domain workflow skill `skills/starbridge-starccm/` (`SKILL.md` + `agents/openai.yaml`) covering STAR-CCM+ 2612 unified gateway selection, `helpers=["cfd"]`, GUI `release_gateway`, expression unit syntax, `getFunction` trap avoidance, autosave/non-overwrite guards, and working-memory hygiene, packed across all four client manifests.
- Add `release_gateway(session_id)` method (bringing the converged surface to 22 business methods across 5 capability groups) and optional `release_gateway=true` flag on `execute_macro` / `execute_recipe` for immediate gateway retirement without closing the session or GUI.
- Add configurable per-session (`open_session(..., gateway_idle_seconds=...)`) and environment-variable (`STARBRIDGE_GUI_GATEWAY_IDLE_SECONDS`, `STARBRIDGE_OWNED_GATEWAY_IDLE_SECONDS`) gateway idle auto-release timeouts, tightening external GUI default idle timeout from 8s to 5s.
- Add native `python_gateway` implementations for 7 of 8 built-in recipes (`solver.status`, `solver.step`, `solver.run`, `mesh.generate`, `plot.export`, `table.export`, `report.export`) preserving autosave and `CREATE_NEW` non-overwrite guards, and extend working-memory recipes and `memory_safety` secret checks to support Python recipes.
- Add optional local STAR-CCM+ 2612 session gateway engines (`python_gateway` and `java_gateway`) in `execute_macro`, supporting reusable GUI and headless sessions, bulk `double[]` retrieval via `bulk_doubles`, and cross-process request recovery.
- Add pre-write credential and secret checks to `record_memory` and `update_memory`, returning safe field-path diagnostics without echoing raw values.
- Separate reusable working-memory knowledge from concise case evidence (`get_memory_evidence`), with explicit migration support for legacy mixed records.
- Add `compact`/`full` result transfer views (`result_view`) for macro execution and receipts, short-index and raw-source retrieval options for `list_recipes`, and read-only session process resource summaries (`resources`).
- Add local DSH snapshot installation (`scripts/dsh_local_install.py`) and release version synchronization (`scripts/release_version.py`).

### Changed

- Make `python_gateway` the default engine for pure `code` `execute_macro` calls (and supported `execute_recipe` calls, with `objects.gui_locations` defaulting to `java_gateway`) on local STAR-CCM+ 2612 sessions when `engine` is omitted, binding the resolved effective engine into the `request_id` fingerprint and exposing `default_engine` in session metadata.
- Converge the public MCP/CLI surface to 22 business methods across 5 capability groups (`work`, `api`, `memory`, `recipes`, `reference`) behind the 3 progressive-disclosure tools, move capability metadata into `get_contract` / `starbridge://contract`, and report `gateway_available` in `discover_installations`.
- Update built-in `objects.gui_locations` recipe to navigate directly from the current `Simulation` root `SimulationProcessNode` via optional `child_path` (`java_class`/`name`) and `property_name` with no `object_id` or `DiscoveryRuntime` dependency.
- Remove legacy `inspect`/`describe`/`read`/`modify` subcommands from `session_bridge.py` (`--catalog-release` replaced by `--release` on `start`), and normalize the Chinese README path from `docs/README.cn.md` to root `README.zh-CN.md`.

### Removed

- Remove bundled static catalog JSONs for STAR-CCM+ `2510` and `2602` (~9.4 MiB), `BridgeFileMacro.java`, `CatalogRuntime.java`, `DiscoveryRuntime.java`, stale `tools/validation/discovery_*.py` scripts, and the redundant `skills/starbridge-install-test/` smoke-test skill (replaced by `skills/starbridge-starccm/`); archive legacy structured/file-bridge docs and obsolete snapshots under `docs/archive/`.

### Fixed

- Select `-assignport` instead of `-port` when launching new STAR-CCM+ 2612 background servers based on detected installation version, while keeping `-port` when attaching to existing servers.

[zh]: CHANGELOG.zh-CN.md
