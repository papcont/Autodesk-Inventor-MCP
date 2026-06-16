# Architecture

Technical design of the `autodesk-inventor` plugin and its bundled MCP server.

Audience: senior software engineers maintaining or extending the plugin. Conventions: Clean Architecture, SOLID, modern .NET 8.

---

## 1. System context

The plugin is a Cowork / Claude Code plugin (a zip with `plugin.json` at the root). Its centerpiece is a .NET 8 MCP server that drives one or more Autodesk Inventor processes via COM. Skills installed alongside the server expose human-readable workflows that prefer the server's typed tools and fall back to documented CLI / COM snippets when the server isn't reachable.

```mermaid
flowchart LR
    subgraph Client["Claude (Cowork / Code)"]
        plugin["plugins/autodesk-inventor<br/>(.claude-plugin/plugin.json)"]
        skills["skills/inventor-*<br/>(9 skill folders)"]
    end

    subgraph Server["Inventor.Mcp.Server<br/>.NET 8 self-contained, STA"]
        program["Program.cs"]
        tools["Tools/*<br/>(7 [McpServerToolType] classes)"]
        manager["InventorInstanceManager<br/>(singleton)"]
    end

    subgraph Processes["Inventor processes"]
        inv1["Inventor.exe (PID 1)"]
        inv2["Inventor.exe (PID 2)"]
        invN["..."]
    end

    Client -- "stdio JSON-RPC<br/>(MCP)" --> Server
    program --> tools
    program --> manager
    tools --> manager
    manager -- "COM<br/>(STA, ROT-registered)" --> Processes
```

A single MCP server can drive multiple Inventor instances concurrently. Every Inventor-touching tool takes an optional `session_id`; when omitted and exactly one session is managed, that one is used; otherwise the tool returns an error listing options.

---

## 2. Plugin filesystem layout

```
autodesk-inventor/
  .claude-plugin/
    plugin.json                     # name, version, repo URL
  .mcp.json                         # stdio entry: ${CLAUDE_PLUGIN_ROOT}/server/dist/Inventor.Mcp.Server.exe
  README.md                         # user-facing intro
  REQUIREMENTS.md                   # feature-by-feature requirements spec
  CHANGELOG.md                      # version history
  CONTRIBUTING.md                   # branch / PR workflow
  knowledge/
    raw/                            # unprocessed API docs and SDK excerpts
    normalized/                     # structured API entries
    skills/
      inventor.skills.jsonl         # skill database MVP (JSONL)
  prompts/
    inventor-skill-extraction.md    # prompt for extracting/defining skills
    inventor-tool-generation.md     # prompt for generating tool code from a skill
  docs/
    ARCHITECTURE.md                 # you are here
    API.md                          # MCP tool surface contract
    BUILD.md                        # build + publish + package
    ROADMAP.md                      # outstanding + future work
    SKILL_SCHEMA.md                 # skill entry field-by-field reference
    LOOP_ENGINEERING.md             # loop engineering process
    TOOL_GOVERNANCE.md              # governance levels 0-4
  scripts/
    crash_store.py                  # SQLite shim shared by analyzer + trends
  server/
    src/                            # C# source (see §3)
    stubs/
      InventorInteropStub.cs        # compile-only stand-in for Autodesk.Inventor.Interop
    tests/                          # xunit test project (net8.0, cross-platform)
    build.ps1                       # one-liner publish to server/dist/
    dist/
      README.md                     # explains why the exe isn't shipped
      Inventor.Mcp.Server.exe       # produced by build.ps1; not in source control
  skills/
    inventor-cer-analyzer/          # diagnose one CER bundle
    inventor-crash-trends/          # aggregate many bundles
    inventor-addin-scaffold/        # generate new add-in project
    inventor-addin-manager/         # toggle add-ins (MCP-first)
    inventor-project-editor/        # manage .ipj (MCP-first)
    inventor-task-scheduler/        # batch jobs (MCP-first)
    inventor-reset/                 # reset settings (MCP-first)
    inventor-pack-and-go/           # bundle docs (MCP-first)
    inventor-readonly-viewer/       # preview docs (MCP-first)
```

---

## 3. MCP server design

### 3.1 Stack

| Concern | Choice | Why |
|---|---|---|
| Language / runtime | C# / .NET 8 (`net8.0-windows`) | Inventor is Windows-only COM; modern .NET 8 SDK for source-gen P/Invoke and AOT-friendly publish |
| MCP SDK | `ModelContextProtocol` 0.3.0-preview.4 | Official Anthropic .NET SDK; pinned to a stable preview |
| Hosting | `Microsoft.Extensions.Hosting` 9.0.0 | Familiar generic host, easy DI |
| Logging | `Microsoft.Extensions.Logging.Console` 9.0.0 → stderr only | MCP needs stdout clean for JSON-RPC |
| Threading | `[STAThread]` on `Main` | Inventor's COM API is STA; mandatory before first `Application.*` call |
| Publish | `dotnet publish -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true` | One file, no .NET runtime install required on user machines |
| Interop | `Autodesk.Inventor.Interop.dll` (real on Windows, local stub elsewhere) | Lets the project compile-check on non-Windows / non-Inventor CI |

### 3.2 csproj-level guarantees

The project sets these to make drift back into legacy patterns a build break:

| Property | Value | Effect |
|---|---|---|
| `Nullable` | `enable` | Catches null reference bugs |
| `TreatWarningsAsErrors` | `true` | Every warning is a build failure |
| `EnableNETAnalyzers` + `AnalysisLevel=latest` + `AnalysisMode=Recommended` | on | CA2101, SYSLIB1054, CA1707 etc. caught at compile time |
| `AllowUnsafeBlocks` | `true` | Required by the LibraryImport source generator's emitted stubs |
| `NoWarn=CA1707;CA1822;CA1848` | targeted suppressions, each with an architectural justification in the csproj comment block |

If a future change re-introduces a `[DllImport]` with a `StringBuilder` parameter (CA2101 / SYSLIB1054), or adds an `OBJID_NEW_THING` constant (CA1707), the build fails.

### 3.3 Component layout

```mermaid
flowchart TB
    Program["Program.cs<br/>[STAThread] Main<br/>Host + DI + tool registration"]

    subgraph Tools["Tools/"]
        ST["SessionTools<br/>(shared infrastructure)"]
        DT["DocumentTools<br/>(read-only, Level 1)"]
        AT["AddInTools"]
        PT["ProjectTools"]
        PGT["PackAndGoTools"]
        ROT["ReadOnlyViewerTools"]
        TST["TaskSchedulerTools"]
        RT["ResetTools"]
    end

    subgraph Skills["Skills/"]
        TG["ToolGovernance<br/>(Level 0-4 classifier)"]
    end

    subgraph IM["InstanceManagement/"]
        IIM["InventorInstanceManager<br/>(singleton, DI)"]
        IIMExt["InventorInstanceManagerExtensions<br/>TryResolveSession"]
    end

    subgraph Det["Detection/"]
        Inst["InventorInstallations"]
        Bin["InventorBinaries"]
    end

    subgraph WI["WindowsInterop/"]
        WA["WindowsApi<br/>[LibraryImport] P/Invoke"]
    end

    subgraph Stubs["stubs/"]
        IIS["InventorInteropStub<br/>(compile-only fallback)"]
    end

    Program --> ST
    Program --> DT
    Program --> AT
    Program --> PT
    Program --> PGT
    Program --> ROT
    Program --> TST
    Program --> RT
    Program --> IIM

    DT --> IIM
    AT --> IIM
    PT --> IIM
    PGT --> IIM
    ROT --> IIM
    TST --> IIM
    RT --> IIM
    ST --> IIM
    ST --> Inst

    IIM --> WA
    IIM --> Bin
    Bin --> Inst
    WA -. "includes (when Inventor SDK absent)" .-> IIS
```

### 3.4 Session model

`InventorInstanceManager` (singleton, DI-registered) owns the fleet of Inventor processes. Every Inventor-touching tool resolves its COM `Application` reference through it.

Key properties:

- **Session = GUID.** Tools take an optional `session_id`; when omitted and exactly one session is managed, that one is used; otherwise the tool returns an error listing options.
- **3-tier COM lookup** (`InventorInstanceManager.ConnectToApplication`): HWND → custom moniker → ROT enumeration. The first that resolves AND passes a cheap health probe wins.
- **ROT registration on start** under custom moniker `Inventor.Application.{PID}` with `ROTFLAGS_REGISTRATIONKEEPSALIVE`. Revoked on terminate.
- **Health verification** every 2 s on access; reconnect-once on stale reference.
- **Adopt** path for processes the MCP didn't start (skips ROT registration — we don't own that lifecycle).

This design is lifted from the user's `Inventor.Instance.Manager` project; the MCP just narrows the surface.

### 3.5 Session start lifecycle

```mermaid
sequenceDiagram
    actor Claude as Claude (LLM)
    participant ST as SessionTools
    participant Inst as InventorInstallations
    participant IIM as InventorInstanceManager
    participant Proc as Inventor.exe (new)
    participant ROT as Running Object Table

    Claude->>ST: inventor_session_start(year_or_version?, visible, timeout)
    ST->>Inst: ListInstalled()
    Inst-->>ST: InventorInstall[]

    alt zero installs found
        ST-->>Claude: Failure("No Inventor detected")
    else multiple installs, no year specified
        ST-->>Claude: Ambiguous(versions) — re-call with year
    else exactly one install or year specified
        ST->>Inst: Find(installs, year_or_version)
        Inst-->>ST: chosen InventorInstall
        ST->>IIM: Start(install, visible, timeout)
        IIM->>Proc: Launch Inventor.exe with STA apartment
        Proc-->>IIM: COM Application ready
        IIM->>ROT: Register("Inventor.Application.{PID}",<br/>REGISTRATIONKEEPSALIVE)
        ROT-->>IIM: cookie
        IIM-->>ST: StartResult{SessionId, ProcessId, YearVersion}
        ST-->>Claude: StartSessionResponse.Ok
    end
```

### 3.6 Tool-call resolution with 3-tier COM lookup

```mermaid
sequenceDiagram
    actor Claude as Claude (LLM)
    participant Tool as Any tool wrapper<br/>(e.g. AddInTools)
    participant Ext as TryResolveSession (extension)
    participant IIM as InventorInstanceManager
    participant App as Inventor.Application (COM)

    Claude->>Tool: inventor_addins_list(session_id?)
    Tool->>Ext: TryResolveSession(session_id)
    alt session_id given
        Ext-->>Tool: that session
    else exactly one managed session
        Ext-->>Tool: that single session
    else ambiguous (>1 sessions, no id)
        Ext-->>Tool: Error
    end

    Tool->>IIM: GetApplication(sid)
    Note over IIM: 3-tier lookup<br/>(first that passes health probe wins)
    IIM->>App: Tier 1: connect via HWND
    alt HWND OK + health probe OK
        App-->>IIM: Application
    else
        IIM->>App: Tier 2: custom moniker BindToObject
        alt moniker OK + health probe OK
            App-->>IIM: Application
        else
            IIM->>App: Tier 3: enumerate ROT entries
            alt found + health probe OK
                App-->>IIM: Application
            else stale
                IIM->>IIM: reconnect-once
                alt still stale
                    IIM-->>Tool: Error("Inventor session lost")
                end
            end
        end
    end
    IIM-->>Tool: Application

    Tool->>Tool: try { COM operations } catch (Exception ex)
    Tool-->>Claude: response DTO (Success, Error?, …)
```

### 3.7 Boundary discipline

Every MCP tool:

1. Validates inputs and returns a typed response DTO (sealed record) — never throws across the MCP boundary.
2. Uses snake_case parameter names because the C# parameter name becomes the JSON property name in the tool schema sent to the LLM. CA1707 is suppressed for this exact reason.
3. Resolves session via `_manager.TryResolveSession(session_id, out var sid, out var error)` (the shared extension) when COM is needed.
4. Wraps COM access in `try/catch` — COM errors surface as `RPC_E_DISCONNECTED` or other unpredictable HRESULTs; tools translate them into the response DTO's `Error` field.
5. Uses `SysFile` / `SysPath` / `SysDirectory` aliases for `System.IO.{File,Path,Directory}`. Bare `File`, `Path`, or `Directory` would resolve to `Inventor.File` / `Inventor.Path` due to namespace nesting (see §5.1).

### 3.8 File-by-file responsibilities

| File | Role |
|---|---|
| `Program.cs` | `[STAThread]` main; host builder; DI registration; tool-type registration |
| `Detection/InventorInstallations.cs` | Discovers Inventor installs from `HKLM\SOFTWARE\Autodesk\Inventor` |
| `Detection/InventorBinaries.cs` | Resolves sibling-binary paths (`Ipj.exe`, `DTCPexe.exe`, `InvRO.exe`, `TaskScheduler.exe`, `InventorReset.exe`, `AddInMgr.exe`) and chooses an install |
| `InstanceManagement/InventorInstanceManager.cs` | Session lifecycle + 3-tier COM lookup |
| `InstanceManagement/InventorInstanceManagerExtensions.cs` | `TryResolveSession` (shared error-text policy) |
| `WindowsInterop/WindowsApi.cs` | Source-gen P/Invoke for user32/ole32/oleacc + constants |
| `Skills/ToolGovernance.cs` | Runtime governance classifier; maps tool names to Level 0–4 |
| `Tools/SessionTools.cs` | Versions, start, adopt, list, terminate |
| `Tools/DocumentTools.cs` | `inventor_active_document_info` — read-only active document metadata (Level 1) |
| `Tools/AddInTools.cs` | List, set load behavior, hot toggle |
| `Tools/ProjectTools.cs` | List, get/set active, create, open editor |
| `Tools/PackAndGoTools.cs` | Preview, run, open dialog |
| `Tools/ReadOnlyViewerTools.cs` | Open, info |
| `Tools/TaskSchedulerTools.cs` | Open, run, logs list |
| `Tools/ResetTools.cs` | Paths list, backup, run (with confirm gate + process-conflict check) |

For the tool surface contract itself (parameters, return DTOs, error semantics), see [API.md](API.md).

---

## 4. Skills layer

Each skill under `skills/inventor-*/` is a self-contained workflow document (`SKILL.md`) plus optional `references/`, `scripts/`, and `templates/`. Skills are MCP-first: every tool-wrapper skill leads with the MCP call and demotes the PowerShell / C# snippet to a fallback path. Skills are intentionally **not** in the dependency graph of the MCP server — the server depends on no skill, and skills only depend on the server's published tool names.

The two crash-related skills (`inventor-cer-analyzer`, `inventor-crash-trends`) both depend on `scripts/crash_store.py`, the shared SQLite layer. `crash-trends` reads what `cer-analyzer` writes; see [REQUIREMENTS.md](../REQUIREMENTS.md) §7.3 for the crash store's contract.

---

## 5. Known gotchas (bug catalogue)

These cost time in the v0.3.0 → v0.4.0 development cycle. Documented so future contributors don't relearn them.

### 5.1 `Inventor.File` shadows `System.IO.File`

Because every file in the server project lives under the `Inventor.Mcp.Server.*` namespace, C#'s name resolution walks up to the `Inventor` namespace **before** consulting `using System.IO;`. `Inventor.File` is a real COM type (an Inventor document); it has no `Exists` method. Same trap for `Inventor.Path` (a 3D geometry path).

Fix: explicit aliases on every file that touches `System.IO`:

```csharp
using SysFile      = System.IO.File;
using SysPath      = System.IO.Path;
using SysDirectory = System.IO.Directory;
```

The stub at `server/stubs/InventorInteropStub.cs` defines `Inventor.File` and `Inventor.Path` **deliberately empty** so the Linux compile-check catches re-introductions of this bug.

### 5.2 `IRunningObjectTable.Register` arity

The .NET `System.Runtime.InteropServices.ComTypes.IRunningObjectTable.Register` signature returns the cookie via the `int` return value, not via an `out` parameter. Pre-v0.4.0 code was written assuming 4 args — it could not have compiled against the real interop. Fixed in `InventorInstanceManager.RegisterInRot`.

### 5.3 `LibraryImport` requires `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`

The source generator emits pointer-using stubs. Without unsafe blocks enabled, you get `SYSLIB1062` + `CS0227`.

### 5.4 `AnalysisMode=Recommended` is aggressive

Surfaces ~50 warnings on a fresh codebase. The three we suppress (`CA1707`, `CA1822`, `CA1848`) are each justified by an architectural reason in the csproj comments. Don't blanket-suppress more without explicit justification.

### 5.5 Tool-write of files containing Unicode em-dashes can truncate

Observed during development — some Edit/Write tool flows clipped files at the first non-ASCII character. Workaround: write via `bash` heredoc or pure-ASCII content. If a file is unexpectedly short after a code edit, `wc -l` and `xmllint --noout` on .csproj catch it fast.

### 5.6 Inventor refuses project changes with documents open

`inventor_project_active_set` will throw if any document is open in the target session. The tool wraps the COM error with a hint to close docs first.

### 5.7 `ProjectTools.CreateNewProject` `ParentProjects` argument

The COM signature is `CreateNewProject(string Name, string ProjectFolder, object ParentProjects, bool IsVaultProject)`. Pass `null` for `ParentProjects` when creating a standalone project; the source-gen happily accepts `object?`.

---

## 6. Skills Database and Loop Engineering

See [SKILL_SCHEMA.md](SKILL_SCHEMA.md), [LOOP_ENGINEERING.md](LOOP_ENGINEERING.md), and [TOOL_GOVERNANCE.md](TOOL_GOVERNANCE.md) for the full specifications.

### 6.1 Knowledge directory layout

```
knowledge/
  raw/           # Unprocessed API doc excerpts, SDK samples, COM type info
  normalized/    # Cleaned, deduplicated API entries ready for skill extraction
  skills/
    inventor.skills.jsonl   # MVP skill database (JSONL, one skill per line)
```

Skills are **not** documents. They are structured CAD capabilities with explicit risk, mode, input/output contract, and test cases. See [SKILL_SCHEMA.md](SKILL_SCHEMA.md) for the full schema.

### 6.2 Loop Engineering process

```
Extract API knowledge → Normalize → Define Skill → Implement Tool → Write Tests → Deploy → Collect Feedback → Loop
```

Full step-by-step: [LOOP_ENGINEERING.md](LOOP_ENGINEERING.md). Short version:

1. Raw Inventor API knowledge lands in `knowledge/raw/`.
2. Claude normalizes entries into `knowledge/normalized/`.
3. Engineer reviews and promotes to a skill entry in `knowledge/skills/inventor.skills.jsonl`.
4. Tool implementation follows the skill contract exactly.
5. Tests validate skill preconditions, happy path, and failure modes.
6. Ship. Collect real-world failures. Loop.

### 6.3 Tool governance levels

Every MCP tool is classified by `server/src/Skills/ToolGovernance.cs`:

| Level | Name | Examples |
|---|---|---|
| 0 | Session / Info | `inventor_versions_list`, `inventor_session_start` |
| 1 | Read-only | `inventor_active_document_info`, all `*_read` tools |
| 2 | Safe write | `*_write` tools with `dryRun` gate (Phase 2, not started) |
| 3 | Structural write | Geometry / topology changes with confirm gate (Phase 3, not started) |
| 4 | Dangerous | Blocked by default; unknown tools default to this level |

Full spec: [TOOL_GOVERNANCE.md](TOOL_GOVERNANCE.md).

### 6.4 Dependency rule

Skills (in `knowledge/`) depend on the server's published tool names. The server depends on no skill. `ToolGovernance` (in `server/src/Skills/`) is the **only** production coupling point between the knowledge layer and the server layer. It maps `mcp_tool_name` strings to governance levels at runtime.

---

## Appendix A — External resources

- Inventor API docs (reference your local SDK): `C:\Program Files\Autodesk\Inventor 2025\SDK\`
- MCP spec: <https://modelcontextprotocol.io/>
- MCP C# SDK: <https://github.com/modelcontextprotocol/csharp-sdk>
- Anthropic plugin docs: <https://docs.claude.com/en/docs/build-with-claude/plugins>
- The user's `Inventor.Instance.Manager` project (private) — the session-management code in this MCP is a slimmed adaptation
