**English** | [简体中文][zh]

# Changelog

Public user-facing release notes in reverse chronological order.

## [Unreleased]

### Added

- Add optional local STAR-CCM+ 2612 session gateway engines (`python_gateway` and `java_gateway`) in `execute_macro`, supporting reusable GUI and headless sessions, bulk `double[]` retrieval via `bulk_doubles`, and cross-process request recovery.
- Add pre-write credential and secret checks to `record_memory` and `update_memory`, returning safe field-path diagnostics without echoing raw values.
- Separate reusable working-memory knowledge from concise case evidence (`get_memory_evidence`), with explicit migration support for legacy mixed records.
- Add `compact`/`full` result transfer views (`result_view`) for macro execution and receipts, short-index and raw-source retrieval options for `list_recipes`, and read-only session process resource summaries (`resources`).
- Add local DSH snapshot installation (`scripts/dsh_local_install.py`) and release version synchronization (`scripts/release_version.py`).

### Fixed

- Select `-assignport` instead of `-port` when launching new STAR-CCM+ 2612 background servers based on detected installation version, while keeping `-port` when attaching to existing servers.

[zh]: CHANGELOG.zh-CN.md
