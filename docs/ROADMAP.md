# Roadmap

What's left to ship the current version, what's next, and what's deliberately out of scope.

---

## 1. Snapshot

```mermaid
gantt
    title autodesk-inventor plugin roadmap
    dateFormat  YYYY-MM-DD
    axisFormat  %Y-%m

    section v0.4.0 ship gates
    Build server.exe on Windows Inventor 2025 dev box    :active, g1, 2026-05-20, 5d
    /mcp list verification inside Claude Code            :g2, after g1, 2d
    Smoke test 1 tool per class against real Inventor    :g3, after g2, 3d
    Build .plugin zip with exclusions                    :g4, after g3, 1d
    Push v0.4.0 tag to Cadtastic-Solutions repo          :g5, after g4, 1d

    section Nice-to-have (v0.5.0)
    LoggerMessage source-gen logging (lift CA1848)       :n1, 2026-06-01, 7d
    Sourcelink + debug symbols in published exe          :n2, 2026-06-01, 5d
    xUnit project for Detection helpers                  :n3, 2026-06-08, 7d
    GitHub Actions: Linux stub-compile on push           :n4, 2026-06-08, 5d

    section Future surface (v1.0+)
    iLogic rule-library MCP class                        :f1, 2026-07-01, 21d
    Apprentice custom task type for Task Scheduler       :f2, 2026-07-15, 14d
    Vault project creation (COM-driven)                  :f3, 2026-08-01, 21d
    Document open/close/save as MCP tools                :f4, 2026-08-15, 14d
```

Dates above are placeholders for cadence, not commitments. The single hard gate is **v0.4.0 ship**.

---

## 2. v0.4.0 ship gates

The plugin is shippable as v0.4.0 when ALL of these are true:

- [ ] `server\build.ps1` succeeds against a real Inventor 2025 install (`HasInventorInterop=true` in build log)
- [ ] `server\dist\Inventor.Mcp.Server.exe` exists and is ~70 MB
- [ ] From inside Claude Code with the plugin installed, `/mcp list` shows the `autodesk-inventor` server connected
- [ ] At least one tool from each of the 7 tool classes returns a successful response against a real Inventor 2025 instance
- [ ] `autodesk-inventor.plugin` zip built without the excluded files ([BUILD.md §5](BUILD.md#5-packaging-the-plugin))
- [ ] Repository pushed to `Cadtastic-Solutions/Autodesk-Inventor-MCP` with v0.4.0 tag
- [ ] CHANGELOG.md updated with the v0.4.0 entry
- [ ] README.md links to the repo and CHANGELOG

### Validation matrix (manual smoke tests)

| Tool class | Smoke test |
|---|---|
| `SessionTools` | `inventor_session_start` → session_id returned; `inventor_session_list` shows 1; `inventor_session_terminate` cleans up |
| `AddInTools` | `inventor_addins_list` returns the install's add-ins (verify count > 0); spot-check that `LoadsOnStartup` aligns with the Add-In Manager dialog |
| `ProjectTools` | `inventor_project_active_get` returns the user's active project with non-empty `WorkspacePath` |
| `PackAndGoTools` | `inventor_pack_and_go_preview` on a tiny `.iam` returns `FilesToInclude > 0` |
| `ReadOnlyViewerTools` | `inventor_readonly_info` returns `FileDescription` containing `"Read-only Mode"` |
| `TaskSchedulerTools` | `inventor_task_scheduler_logs_list` returns logs (or correctly reports "no tasks have run") |
| `ResetTools` | `inventor_reset_paths_list` returns `SettingsFolder` with `Exists=true` and `SizeBytes > 0` |

---

## 3. Nice-to-have (next minor)

| # | Item | Notes |
|---|---|---|
| 1 | LoggerMessage-source-generated logging across the codebase | Lifts the `CA1848` suppression; modest perf win, bigger consistency win |
| 2 | Sourcelink + debug symbols in the published exe | Stack-trace usability when end-users hit a server crash |
| 3 | xUnit project for `InventorInstallations` and `InventorBinaries` | The pure-Win32 helpers are testable without Inventor installed |
| 4 | GitHub Actions workflow: Linux stub-compile on every push | Catches the `Inventor.File`-shadow class of bug ([ARCHITECTURE.md §5.1](ARCHITECTURE.md#51-inventorfile-shadows-systemiofile)) without needing a Windows runner |

---

## 4. Future surface (not v0.4.0)

| # | Item | Sketch |
|---|---|---|
| 1 | iLogic rule-library management | Separate skill + MCP class. List rules, add/remove from libraries, validate XML. |
| 2 | `Apprentice` custom task type for `TaskScheduler.exe` | Lets users run iLogic-shaped operations as scheduled batch jobs. Requires authoring a custom .NET assembly and registering it as a custom task type with Inventor. |
| 3 | Vault project creation | Currently flagged in the project tools' notes as out of scope. Requires a working Vault client and proper Vault server URL plumbed through `VaultSettings`. |
| 4 | Document open / close / save as MCP tools | Today the server only exposes file-resolution / lifecycle ops. Direct doc manipulation is the natural next surface. |

---

## 5. Non-goals (explicit "won't do")

These are non-goals on purpose. Pushing back on these requests in PR reviews is correct.

| Non-goal | Reason |
|---|---|
| Older Inventor (< 2025, .NET Framework) | The plugin's whole reason for existing is to encode the new patterns for 2025+ (.NET 8, CoreCLR, modern P/Invoke). Backporting would force compromises. |
| Vault project **creation** via COM as a v0.4.0 feature | Requires a working Vault server config; out of scope for the initial ship. See §4 for the future plan. |
| Shipping a prebuilt `Inventor.Mcp.Server.exe` in the `.plugin` distribution | Size (~70 MB) and license redistribution rules (`Autodesk.Inventor.Interop.dll`) rule this out. Users rebuild on their own machines. |
| Blanket LoggerMessage-source-gen rewrite across all logging calls | Separate refactor with its own PR. Tracked as a nice-to-have, not a v0.4.0 gate. |

---

## 6. Tracking

- v0.4.0 ship gates and per-feature work each live on their own `feature/inventor-<name>` branch on the GitHub repo. See [CONTRIBUTING.md](../CONTRIBUTING.md) for the branch workflow.
- Major version bumps are flagged in [CHANGELOG.md](../CHANGELOG.md) per Keep a Changelog conventions.
- Open items in this doc are converted to GitHub issues as they get picked up.
