# Autodesk Inventor plugin

MCP server and skill toolkit for Autodesk Inventor 2025+ add-in developers, packaged as a Claude Cowork / Claude Code plugin.

Repository: <https://github.com/Cadtastic-Solutions/Autodesk-Inventor-MCP>

> **This is the boilerplate scaffold.** Per-feature capabilities (crash analysis, add-in management, project editor, task scheduler, reset, pack-and-go, read-only viewer, add-in scaffolding, crash trend dashboards) land on their own `feature/inventor-*` branches. See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch model.

## What ships on `main`

| Component | Description |
|---|---|
| **MCP server skeleton** | `.NET 8` self-contained executable hosting the `Inventor.Mcp.Server` infrastructure: STA-pinned main thread, DI host, stderr-only logging, `SessionTools` (`inventor_versions_list`, `inventor_session_start`, `inventor_session_adopt`, `inventor_session_list`, `inventor_session_terminate`) |
| **DocumentTools** | Read-only document inspection: `inventor_active_document_info` (governance Level 1). Reports documentType, displayName, fullFileName, isDirty, isReadOnly, internalName for the currently active document. Never saves or modifies. |
| **Shared infrastructure** | `InventorInstanceManager` (3-tier COM lookup, ROT registration, health verification, reconnect-once), `InventorInstallations` + `InventorBinaries` (Inventor SDK + sibling-binary discovery), `WindowsApi` (source-gen P/Invoke) |
| **ToolGovernance** | Runtime tool risk classifier (`server/src/Skills/ToolGovernance.cs`). Classifies every tool by governance level 0–4; unknown tools default to Level 4 (blocked). |
| **Crash store** | `scripts/crash_store.py` — SQLite shim shared between the diagnosis / trends features (those features ship on their own branches) |
| **Plugin manifest** | `.claude-plugin/plugin.json` advertising the plugin, `.mcp.json` pointing at the published exe |
| **Documentation** | Architecture, API, build, roadmap (`docs/`); skill schema, governance, loop engineering (`docs/`); feature-by-feature requirements (`REQUIREMENTS.md`); contribution workflow (`CONTRIBUTING.md`) |

## MCP server architecture

```
+-----------------------------+              +------------------------+
|   Claude (Cowork / Code)    |  stdio MCP   |  Inventor.Mcp.Server   |
|                             | <==========> |  .NET 8, [STAThread]   |
|   plugins/autodesk-inventor |              |  - SessionTools        |
+-----------------------------+              |  - DocumentTools       |
                                             +-----------+------------+
                                                         | COM
                                                         v
                                             +------------------------+
                                             |  InventorInstanceMgr   |
                                             |  - per-session GUID    |
                                             |  - 3-tier COM lookup   |
                                             |    (HWND / moniker /   |
                                             |     ROT enumeration)   |
                                             |  - health verification |
                                             +-----------+------------+
                                                         | starts / adopts
                                                         v
                                             +------------------------+
                                             |  Inventor.exe (PID 1)  |
                                             |  Inventor.exe (PID 2)  |
                                             |  ...                   |
                                             +------------------------+
```

Mermaid versions and full sequence diagrams: see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Install + build

1. Install the plugin in Cowork or Claude Code (drag `autodesk-inventor.plugin` onto the app or use the plugins UI).
2. On a Windows machine with .NET 8 SDK and Autodesk Inventor 2025+ installed:

   ```powershell
   cd <plugin root>\server
   .\build.ps1
   ```

   This runs `dotnet publish -c Release -r win-x64 --self-contained true` and drops the self-contained exe at `server\dist\Inventor.Mcp.Server.exe` — the path `.mcp.json` points at.

3. Restart Cowork / Claude Code. The MCP server starts on first tool call.

Full build, packaging, and exclusion rules: see [docs/BUILD.md](docs/BUILD.md).

The plugin distribution does NOT ship a prebuilt exe — `Autodesk.Inventor.Interop.dll` isn't redistributable, and the self-contained exe is ~70 MB. Build time on a modern machine is under 10 seconds.

## Scope

- **Inventor 2025+** (CoreCLR / .NET 8, CER service 7.2.x). Older Inventor (.NET Framework) is out of scope; see [REQUIREMENTS.md §4.3 Constraints](REQUIREMENTS.md).
- **MCP-first design** — every feature wrapper leads with a typed MCP call; documented CLI / COM fallbacks let scripts still work when the server isn't running.

## Skills Database and Loop Engineering

The Inventor MCP includes a **knowledge-driven loop engineering system** that builds on top of the raw MCP tools:

```
knowledge/
  raw/            # Raw Inventor API knowledge (docs, SDK excerpts, COM type info)
  normalized/     # Cleaned and structured API entries
  skills/
    inventor.skills.jsonl   # Skill database MVP (JSONL, one entry per line)
prompts/
  inventor-skill-extraction.md    # Prompt: extract a skill from API docs
  inventor-tool-generation.md     # Prompt: generate an MCP tool from a skill
```

A **Skill** is a structured description of a safe CAD capability — not a raw API method. Each skill in `inventor.skills.jsonl` specifies:

- `skill_id` and `mcp_tool_name` (implementation contract)
- `mode`: `read_only` | `safe_write` | `structural_write` | `dangerous`
- `governance_level` (0–4): how restrictive the tool's execution guard is
- `preconditions`, `postconditions`, `failure_modes`, `test_cases`
- `safety_notes`: what this skill **never** does

See [`docs/SKILL_SCHEMA.md`](docs/SKILL_SCHEMA.md) for the complete schema, [`docs/TOOL_GOVERNANCE.md`](docs/TOOL_GOVERNANCE.md) for the governance model, and [`docs/LOOP_ENGINEERING.md`](docs/LOOP_ENGINEERING.md) for the engineering process.

### MVP Skills (Phase 1 — read-only)

| Skill ID | Tool Name | Status |
|---|---|---|
| `inventor.session.versions.list` | `inventor_versions_list` | implemented |
| `inventor.session.start` | `inventor_session_start` | implemented |
| `inventor.session.adopt` | `inventor_session_adopt` | implemented |
| `inventor.document.active.info` | `inventor_active_document_info` | implemented |
| `inventor.document.properties.read` | `inventor_document_properties_read` | planned |
| `inventor.parameters.read` | `inventor_parameters_read` | planned |
| `inventor.assembly.occurrences.read` | `inventor_assembly_occurrences_read` | planned |
| `inventor.assembly.bom.read` | `inventor_assembly_bom_read` | planned |
| `inventor.document.references.read` | `inventor_document_references_read` | planned |
| `inventor.drawing.sheets.read` | `inventor_drawing_sheets_read` | planned |

Phase 1 is exclusively **read-only** (governance levels 0–1). Write operations start in Phase 2, gated by the governance framework.

## Layout

```
autodesk-inventor/
  .claude-plugin/
    plugin.json                     # plugin manifest, name + version + repo
  .mcp.json                         # stdio MCP entry pointing at server/dist/Inventor.Mcp.Server.exe
  .gitignore                        # Visual Studio + .NET + AI-tool ignores
  LICENSE                           # Apache License 2.0
  NOTICE                            # Attribution to Cadtastic Solutions (propagates to derivatives)
  README.md                         # you are here
  REQUIREMENTS.md                   # feature-by-feature requirements specification
  CHANGELOG.md                      # version history
  CONTRIBUTING.md                   # branch model, PR workflow, code conventions
  knowledge/
    raw/                            # Step 1: raw Inventor API knowledge
    normalized/                     # Step 2: structured API entries
    skills/
      inventor.skills.jsonl         # Step 3: skill definitions (MVP, JSONL)
  prompts/
    inventor-skill-extraction.md    # Prompt for steps 1-3
    inventor-tool-generation.md     # Prompt for step 4
  docs/
    ARCHITECTURE.md                 # system design, session model, known gotchas
    API.md                          # MCP tool surface contract (DTOs, error semantics)
    BUILD.md                        # build pipeline + packaging
    ROADMAP.md                      # ship gates + future work
    SKILL_SCHEMA.md                 # skill entry schema reference
    LOOP_ENGINEERING.md             # loop engineering process
    TOOL_GOVERNANCE.md              # governance levels 0-4
  scripts/
    crash_store.py                  # SQLite shim (shared by future diagnosis features)
  server/
    src/
      Inventor.Mcp.Server.csproj    # net8.0-windows, self-contained publish
      Program.cs                    # Host + DI + STA main + tool registrations
      Detection/
        InventorInstallations.cs    # registry-based install discovery
        InventorBinaries.cs         # sibling-binary path resolution
      InstanceManagement/
        InventorInstanceManager.cs  # session lifecycle + 3-tier COM lookup
        InventorInstanceManagerExtensions.cs  # TryResolveSession helper
      Skills/
        ToolGovernance.cs           # runtime tool risk classification (Level 0-4)
      Tools/
        SessionTools.cs             # session lifecycle MCP tools
        DocumentTools.cs            # read-only document inspection (Level 1)
      WindowsInterop/
        WindowsApi.cs               # [LibraryImport] P/Invoke + COM lookup helpers
    stubs/
      InventorInteropStub.cs        # compile-only stub when Inventor isn't installed
    tests/
      Inventor.Mcp.Tests.csproj     # xunit test project (net8.0, cross-platform)
      SkillSchemaTests.cs           # validates skill JSONL schema rules
      ToolGovernanceTests.cs        # validates governance level classification
      SessionResolutionTests.cs     # documents expected session/document error codes
    build.ps1                       # one-liner to publish + drop into dist/
    dist/
      README.md                     # explains why the exe isn't shipped
  skills/
    inventor-cer-analyzer/          # diagnose one CER bundle
    inventor-crash-trends/          # aggregate many bundles
    inventor-addin-scaffold/        # generate new add-in project
```

Per-feature directories (`skills/inventor-*/`, additional `Tools/*.cs`) appear in feature branches; see [CONTRIBUTING.md §1](CONTRIBUTING.md).

## License

[Apache License 2.0](LICENSE). Derivatives must include the [`NOTICE`](NOTICE) file (§4(d)) — that's the mechanism that ensures Cadtastic Solutions remains credited downstream.

## Author

Addam Boord (addamboord@gmail.com) — Cadtastic Solutions
