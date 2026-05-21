# MCP tool surface — API contract

The `Inventor.Mcp.Server` exposes **22 typed tools across 7 classes**. This document is the contract the LLM (and any client) can depend on.

Conventions:

- All tool names are snake_case `inventor_<area>_<verb>`.
- Every tool returns a JSON-serialized sealed record with at least `Success` (bool) and `Error` (string?) properties — they never throw across the MCP boundary.
- Inventor-touching tools take an optional `session_id`. When omitted and exactly one session is managed, that one is used; otherwise the tool returns an error listing options. See [ARCHITECTURE.md §3.4](ARCHITECTURE.md#34-session-model).
- For COM resolution and lifecycle, see [ARCHITECTURE.md §3.4–§3.6](ARCHITECTURE.md#34-session-model).

---

## Session state model

```mermaid
stateDiagram-v2
    [*] --> Unmanaged

    Unmanaged --> Starting : inventor_session_start
    Starting --> Active : Inventor.exe launched<br/>+ ROT-registered
    Starting --> Failed : timeout / no install / launch error

    Unmanaged --> Adopting : inventor_session_adopt(process_id)
    Adopting --> Active : COM bind succeeded
    Adopting --> Failed : process not Inventor or unreachable

    Active --> Active : tool call (health probe OK)
    Active --> Reconnecting : health probe stale
    Reconnecting --> Active : reconnect-once OK
    Reconnecting --> Lost : reconnect-once failed

    Active --> Terminated : inventor_session_terminate
    Lost --> Terminated : inventor_session_terminate (cleanup)
    Failed --> [*]
    Terminated --> [*]
```

`Active` is the only state in which other tool calls succeed. `Adopted` sessions skip ROT registration (the MCP didn't start them and doesn't own their lifecycle) but otherwise behave identically.

---

## 1. SessionTools

Session lifecycle. **Always available on `main` — this is shared infrastructure.**

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_versions_list` | — | — | `InventorInstall[]` (RegistryVersion, YearVersion, ProductVersion, InstallPath) |
| `inventor_session_start` | — | `year_or_version`, `visible` (default true), `startup_timeout_seconds` (default 60) | `StartSessionResponse` — Success, SessionId, ProcessId, YearVersion, Error, AvailableVersions (populated when ambiguous) |
| `inventor_session_adopt` | `process_id` (int) | — | `StartSessionResponse` |
| `inventor_session_list` | — | — | `InstanceInfo[]` (SessionId, ProcessId, YearVersion, RegistryVersion, InstallPath, StartedAtUtc, IsVisible) |
| `inventor_session_terminate` | `session_id` (string GUID) | `force_kill` (default false) | `TerminateResponse` (Success, Error) |

### Notes

- `inventor_session_start` returns `Ambiguous` (a `StartSessionResponse` with `AvailableVersions` populated) when multiple Inventor years are installed and `year_or_version` was omitted.
- `inventor_session_adopt` skips ROT registration; the adopted session works for read/write COM calls but the MCP won't try to kill the process on terminate unless `force_kill: true`.
- `inventor_session_terminate` always cleans up the manager's state (revokes ROT registration, releases the COM reference) even if the process couldn't be closed gracefully.

---

## 2. AddInTools

Add-in lifecycle. Wraps the same registry / COM surface as `AddInMgr.exe`.

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_addins_list` | — | `session_id`, `include_orphaned` (default false) | `AddInInfo[]` (ClassId, DisplayName, Description, LoadBehavior, LoadsOnStartup, Assembly, AssemblyExists, Manifest, IsLoadedRightNow) |
| `inventor_addins_set_load_behavior` | `class_id`, `behavior` (0 / 1 / 3) | — | `SetLoadBehaviorResponse` |
| `inventor_addins_hot_toggle` | `class_id`, `loaded` (bool) | `session_id` | `HotToggleResponse` |

### LoadBehavior values

| Value | Meaning |
|---|---|
| `0` | Unloaded — won't load on startup |
| `1` | Loaded once for this session; not on startup |
| `3` | Loaded + load on startup (the dialog's "checked" state) |

### Notes

- `inventor_addins_set_load_behavior` writes to `HKCU\Software\Autodesk\Inventor\Addins\<ClassId>\LoadBehavior` — no Inventor session required, takes effect next launch.
- `inventor_addins_hot_toggle` calls `ApplicationAddIns.ItemById(<class_id>).Load()` or `.Unload()` — **requires** a session, takes effect immediately, doesn't persist across restarts.
- `include_orphaned: true` adds entries that have a registry `LoadBehavior` key but no matching `.addin` manifest (useful for cleanup).

---

## 3. ProjectTools

Inventor `.ipj` project management. Wraps `DesignProjectManager` and `Ipj.exe`.

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_projects_list` | — | `session_id` | `ListProjectsResponse` (Projects[]) |
| `inventor_project_active_get` | — | `session_id` | `ProjectDetailResponse` (FullFileName, IsActive, IsVaultProject, WorkspacePath, LibrarySearchPaths[], WorkgroupSearchPaths[]) |
| `inventor_project_active_set` | `ipj_path` | `session_id` | `GenericResponse` |
| `inventor_project_create` | `name`, `project_folder` | `workspace_path`, `library_paths[]` (each `Name\|Path`), `workgroup_paths[]`, `make_active` (default true), `session_id` | `CreateProjectResponse` (IpjPath) |
| `inventor_project_editor_open` | — | `ipj_path`, `year_or_version` | `GenericResponse` |

### Notes

- `inventor_project_active_set` will fail if any document is open in the target session. The response's `Error` carries the COM error message plus a hint to close docs first.
- `inventor_project_create` writes a new `.ipj` to `<project_folder>/<name>.ipj`. `IsVaultProject` is always `false` from this tool — Vault project creation is intentionally out of scope (see ROADMAP §3).
- `inventor_project_editor_open` shells out to `Ipj.exe`; no Inventor session required.

---

## 4. PackAndGoTools

Bundle a document with every file it references. Wraps `DTCPexe.exe` and the COM `PackAndGoTool`.

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_pack_and_go_preview` | `source_file` | `include_libraries`, `include_content_center`, `include_linked`, `session_id` | `PreviewResponse` (FilesToInclude[], Count) |
| `inventor_pack_and_go_run` | `source_file`, `destination_folder` | `include_libraries`, `include_content_center`, `include_linked`, `keep_folder_hierarchy`, `session_id` | `RunResponse` (DestinationFolder, FileCount) |
| `inventor_pack_and_go_dialog_open` | — | `year_or_version` | `GenericResponse` |

### Notes

- Recommended workflow: **preview → inspect FilesToInclude → run**. Preview is cheap (walks the graph but copies nothing); run is the destructive op.
- `include_*` flags default to `true` — preserve the GUI defaults.
- `keep_folder_hierarchy: true` is the safe default for complex assemblies (avoids filename collisions).

---

## 5. ReadOnlyViewerTools

Open documents in Inventor Read-Only Mode (`InvRO.exe`).

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_readonly_open` | — | `document_path`, `year_or_version` | `OpenResponse` (ProcessId, ExePath) |
| `inventor_readonly_info` | — | `year_or_version` | `InfoResponse` (Path, FileVersion, ProductName, FileDescription) |

### Notes

- No Inventor session required — these tools shell out to `InvRO.exe` directly.
- Calling `inventor_readonly_open` with no `document_path` launches the viewer with an empty session (user picks File → Open inside).
- `inventor_readonly_info.FileDescription` should read `"Autodesk® Inventor® Read-only Mode <year>"`; useful for distinguishing the viewer build from full Inventor at runtime.

---

## 6. TaskSchedulerTools

Drive `TaskScheduler.exe` for batch operations. Authoring of `.its` task files happens in the GUI (the schema is undocumented and version-sensitive); these tools dispatch and observe.

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_task_scheduler_open` | — | `task_file`, `year_or_version` | `LaunchResponse` (ProcessId, ExePath) |
| `inventor_task_scheduler_run` | `task_file` | `wait_for_exit`, `timeout_seconds`, `year_or_version` | `RunResponse` (ProcessId, ExitCode, TimedOut) |
| `inventor_task_scheduler_logs_list` | — | `limit` (default 25), `year_or_version` | `LogsResponse` (LogFolder, Logs[]) |

### Notes

- `inventor_task_scheduler_run` with `wait_for_exit: true` blocks until the scheduler exits or `timeout_seconds` elapses; `TimedOut` in the response distinguishes the cases.
- `inventor_task_scheduler_logs_list` reads `%LOCALAPPDATA%\Autodesk\Inventor\<version>\TaskScheduler\`. Logs are returned most-recent first.

---

## 7. ResetTools

Reset per-user Inventor settings via `InventorReset.exe`. **Destructive** — the `run` tool has a confirm gate.

| Tool | Required params | Optional params | Returns |
|---|---|---|---|
| `inventor_reset_paths_list` | — | `year_or_version` | `PathsResponse` (YearVersion, SettingsFolder, Exists, SizeBytes, FileCount) |
| `inventor_reset_backup` | — | `destination_folder`, `year_or_version` | `BackupResponse` (SourceFolder, BackupFolder) |
| `inventor_reset_run` | — | `confirm` (default false; without it returns a dry-run report), `year_or_version` | `ResetResponse` (DryRunMode, ResetExePath, ProcessId, SettingsFolder, BlockingProcesses[]) |

### Notes

- `inventor_reset_run` **without** `confirm: true` returns a dry-run report including any blocking processes — does not execute the reset.
- The tool refuses to launch if `Inventor.exe` or `InventorReset.exe` is already running; `BlockingProcesses` lists what to close.
- `inventor_reset_backup` defaults to a timestamped folder under `%USERPROFILE%\Desktop\InventorSettings-backup-<YYYYMMDD-HHMMSS>` if `destination_folder` is omitted.

---

## DTO contracts

Every response DTO is a sealed record. Common fields:

```csharp
public sealed record GenericResponse(bool Success, string? Error);

public sealed record StartSessionResponse(
    bool                            Success,
    Guid?                           SessionId,
    int?                            ProcessId,
    string?                         YearVersion,
    string?                         Error,
    IReadOnlyList<InventorInstall>? AvailableVersions);

public sealed record TerminateResponse(bool Success, string? Error);
```

For full DTO shapes, see the source: each tool class declares its response records nested inside the class. Example: `Tools/SessionTools.cs:132-153`.

---

## Error semantics

| Class of failure | How the tool reports it |
|---|---|
| Validation (bad GUID, missing required param) | `Success=false`, `Error="<param>: <reason>"` |
| Ambiguous session (no `session_id` and multiple managed) | `Success=false`, `Error="Multiple sessions managed; pass session_id (options: …)"` |
| Inventor not running / COM unreachable | `Success=false`, `Error="<HRESULT>: <message>"` |
| Inventor refused the op (doc open, license, etc.) | `Success=false`, `Error="<COM error message + hint>"` |
| Process-conflict gate (reset / addin hot toggle) | `Success=false`, `Error="<conflict>"`, plus typed payload listing the conflict |

Tools never throw across the MCP boundary. The LLM should treat `Success=false` as a structured failure and use the `Error` text (plus any typed payload) to recover or surface to the user.

---

## Tool naming and stability

- The 22 tool names listed here are part of the v1 stable surface. They will not be renamed in a minor version.
- Adding optional parameters (with defaults that preserve current behavior) is non-breaking.
- Adding new tool classes is non-breaking. New tools are tracked in the ROADMAP.
- Removing or renaming a tool is a major-version change and will be flagged in the CHANGELOG.
