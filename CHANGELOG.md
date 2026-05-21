# Changelog

All notable changes to the `autodesk-inventor` plugin are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses semantic versioning.

## [0.1.0] -- 2026-05-20

### Added

- **Initial scaffold** — plugin manifest (`.claude-plugin/plugin.json`), MCP entry (`.mcp.json`), Apache 2.0 license, and `NOTICE` for attribution propagation.
- **`Inventor.Mcp.Server`** — .NET 8 self-contained MCP server skeleton with `[STAThread]` main, DI host, and stderr-only logging.
- **`SessionTools`** — five session-lifecycle MCP tools: `inventor_versions_list`, `inventor_session_start`, `inventor_session_adopt`, `inventor_session_list`, `inventor_session_terminate`.
- **`InventorInstanceManager`** — per-session COM lifecycle with 3-tier lookup (HWND / custom moniker / ROT enumeration), ROT registration on start, health verification on access, reconnect-once on stale references.
- **`InventorBinaries`** + **`InventorInstallations`** — registry-based install discovery and sibling-binary path resolution.
- **`WindowsApi`** — source-gen `[LibraryImport]` P/Invoke wrappers for user32 / ole32 / oleacc + COM lookup helpers.
- **`server/stubs/InventorInteropStub.cs`** — compile-only stand-in so non-Windows / non-Inventor CI can verify the codebase.
- **`server/build.ps1`** — one-liner publish to `server/dist/`.
- **`scripts/crash_store.py`** — SQLite shim for the future crash-analysis features (reserved on `main` as shared infrastructure).
- **Documentation**: `REQUIREMENTS.md` (feature-by-feature spec), `CONTRIBUTING.md` (branch model), `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/BUILD.md`, `docs/ROADMAP.md`.

### Notes

- Feature wrappers (CER analysis, crash trends, add-in scaffolding, add-in management, project editor, task scheduler, settings reset, pack-and-go, read-only viewer) ship on their own `feature/inventor-*` branches and will be folded in through subsequent minor releases.
