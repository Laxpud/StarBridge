**English** | [简体中文][zh]

# Changelog

Public user-facing release notes in reverse chronological order.

## [Unreleased]

### Breaking Changes

- Remove the legacy structured catalog, runtime Bean discovery, Inspector snapshot, and standalone file-bridge layers, along with the 10 `structured` MCP/CLI methods (`get_capabilities`, `find_objects`, `browse_tree`, `search_settings`, `relocate_object`, `describe_object`, `read_properties`, `modify_property`, `execute_operation`, `inspect_session`), the `starbridge://catalog/{release}` resource, `object_parameters` binding in `execute_macro`, and the `starbridge-file` / `starbridge-catalog` CLI scripts. Historical implementations remain archived under tag `archive/structured-catalog`.
- Reject execution of legacy `memory:*` recipes declaring `type: "object_reference"` in `execute_recipe` (existing records remain readable via `get_memory`).

### Added

- Add optional local STAR-CCM+ 2612 session gateway engines (`python_gateway` and `java_gateway`) in `execute_macro`, supporting reusable GUI and headless sessions, bulk `double[]` retrieval via `bulk_doubles`, and cross-process request recovery.
- Add pre-write credential and secret checks to `record_memory` and `update_memory`, returning safe field-path diagnostics without echoing raw values.
- Separate reusable working-memory knowledge from concise case evidence (`get_memory_evidence`), with explicit migration support for legacy mixed records.
- Add `compact`/`full` result transfer views (`result_view`) for macro execution and receipts, short-index and raw-source retrieval options for `list_recipes`, and read-only session process resource summaries (`resources`).
- Add local DSH snapshot installation (`scripts/dsh_local_install.py`) and release version synchronization (`scripts/release_version.py`).

### Changed

- Converge the public MCP/CLI surface to 21 business methods across 5 capability groups (`work`, `api`, `memory`, `recipes`, `reference`) behind the 3 progressive-disclosure tools, move capability metadata into `get_contract` / `starbridge://contract`, and report `gateway_available` in `discover_installations`.
- Update built-in `objects.gui_locations` recipe to navigate directly from the current `Simulation` root `SimulationProcessNode` via optional `child_path` (`java_class`/`name`) and `property_name` with no `object_id` or `DiscoveryRuntime` dependency.
- Relocate shared utilities (`core/json_io.py`, `core/javadoc.py`, `java_literal` in `java_runtime.py`, `ModificationRejected` in `session_bridge.py`) and remove legacy `inspect`/`describe`/`read`/`modify` subcommands from `session_bridge.py` (`--catalog-release` replaced by `--release` on `start`).

### Removed

- Remove bundled static catalog JSONs for STAR-CCM+ `2510` and `2602` (~9.4 MiB), `BridgeFileMacro.java`, `CatalogRuntime.java`, `DiscoveryRuntime.java`, and stale `tools/validation/discovery_*.py` scripts; archive the 8 legacy structured/file-bridge tech docs under `docs/archive/`.

### Fixed

- Select `-assignport` instead of `-port` when launching new STAR-CCM+ 2612 background servers based on detected installation version, while keeping `-port` when attaching to existing servers.

[zh]: CHANGELOG.zh-CN.md
