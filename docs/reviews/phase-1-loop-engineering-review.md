# Phase 1 Loop-Engineering Review

**Branch:** `claude/inventor-mcp-loop-engineering-br0lvn`  
**Reviewed commits:** `5288c27` and `cde3f55` (2026-06-16)  
**Review type:** Static code review (no live build — see §2)  
**Reviewer:** Claude (automated review round)

---

## 1. Repo Status

| Item | Value |
|---|---|
| Branch | `claude/inventor-mcp-loop-engineering-br0lvn` |
| Base commit (main HEAD) | `d4cd3c05` — Merge PR #3 feature/inventor-addin-scaffold |
| Commit 1 | `5288c271` — feat: add knowledge structure, skill database, governance docs, DocumentTools, tests |
| Commit 2 | `cde3f556` — feat: wire DocumentTools into Program.cs, extend stubs, update README and ARCHITECTURE |
| Uncommitted changes | None (clean push via GitHub MCP API) |
| Files added | 14 new files |
| Files modified | 4 existing files |

### Changed files

**New files (commit 1):**
- `knowledge/raw/.gitkeep`
- `knowledge/normalized/.gitkeep`
- `knowledge/skills/inventor.skills.jsonl`
- `docs/SKILL_SCHEMA.md`
- `docs/LOOP_ENGINEERING.md`
- `docs/TOOL_GOVERNANCE.md`
- `prompts/inventor-skill-extraction.md`
- `prompts/inventor-tool-generation.md`
- `server/src/Tools/DocumentTools.cs`
- `server/src/Skills/ToolGovernance.cs`
- `server/tests/Inventor.Mcp.Tests.csproj`
- `server/tests/SkillSchemaTests.cs`
- `server/tests/ToolGovernanceTests.cs`
- `server/tests/SessionResolutionTests.cs`

**Modified files (commit 2):**
- `server/src/Program.cs`
- `server/stubs/InventorInteropStub.cs`
- `README.md`
- `docs/ARCHITECTURE.md`

---

## 2. Build / Test Result

### Execution status

**Cannot execute** in this environment. Reasons:

1. `dotnet` SDK is not available on the Linux remote execution host.
2. The server project (`Inventor.Mcp.Server.csproj`) targets `net8.0-windows` and requires `win-x64` — it cannot compile on Linux by design.
3. The test project (`Inventor.Mcp.Tests.csproj`) targets `net8.0` (cross-platform) and has no Windows or COM dependencies, so it *could* run on Linux if dotnet were available.

### Static build analysis

The following was verified by reading source code:

| Check | Result | Notes |
|---|---|---|
| `DocumentTools.cs` usings | ✅ Correct | No `SysFile/SysPath` aliases needed (no `System.IO` access) |
| `CA1707` (underscores) | ✅ Suppressed | `session_id` parameter follows established pattern |
| `CA1822` (can be static) | ✅ No violation | `GetActiveDocumentInfo` uses `_manager` and `_log` — instance state is accessed |
| `CA1848` (LoggerMessage) | ✅ Suppressed | Consistent with existing codebase |
| Nullable correctness | ✅ Correct | `resolveError!` is safe: TryResolveSession always sets non-null error on false return |
| Stub extension | ✅ Correct | `DocumentTypeEnum`, `Document`, `Documents`, `ActiveDocument`, `Documents` added |
| `TreatWarningsAsErrors` | ✅ No new warnings detected | Static analysis only |
| Test project compiles | ✅ Expected to compile | `net8.0`, no server project reference, only `System.Text.Json` + xunit |

### Build commands to run locally (Windows with Inventor 2025 SDK)

```powershell
# Server
cd server\src
dotnet build -c Debug
# => Expected: 0 errors, 0 warnings

# Tests (cross-platform)
cd server\tests
dotnet test
# => Expected: 25+ tests pass

# Full publish
cd server
.\build.ps1
```

---

## 3. MCP Server Wiring Check

### Entry point

```json
// .mcp.json
{
  "mcpServers": {
    "autodesk-inventor": {
      "command": "${CLAUDE_PLUGIN_ROOT}/server/dist/Inventor.Mcp.Server.exe"
    }
  }
}
```

### Tool registration (`Program.cs`)

```csharp
builder.Services
    .AddMcpServer()
    .WithStdioServerTransport()
    .WithTools<SessionTools>()      // 5 tools
    .WithTools<DocumentTools>();    // 1 tool (NEW)
```

**Confirmed:** `DocumentTools` is registered. ✅

### Currently registered MCP tools

| Class | Tool Name | Status |
|---|---|---|
| `SessionTools` | `inventor_versions_list` | pre-existing |
| `SessionTools` | `inventor_session_start` | pre-existing |
| `SessionTools` | `inventor_session_adopt` | pre-existing |
| `SessionTools` | `inventor_session_list` | pre-existing |
| `SessionTools` | `inventor_session_terminate` | pre-existing |
| `DocumentTools` | `inventor_active_document_info` | **NEW** |

**Total: 6 tools registered** (up from 5 on main).

> ⚠️ **Gap:** `docs/API.md` still states "22 typed tools across 7 classes" — this was aspirational forward-looking documentation from the original repo. It has not been updated to reflect (a) the current 6-tool reality or (b) the new `inventor_active_document_info` tool. See §7.

---

## 4. DocumentTools Verification

### Read-only audit (line-by-line)

| Check | File location | Result |
|---|---|---|
| No `doc.Save()` | `DocumentTools.cs` | ✅ Absent |
| No `doc.Close()` | `DocumentTools.cs` | ✅ Absent |
| No `doc.CheckIn()` | `DocumentTools.cs` | ✅ Absent |
| No COM property setter on `doc.*` | `DocumentTools.cs` | ✅ All reads only |
| No `app.ActiveDocument = ...` | `DocumentTools.cs` | ✅ Only reads `app.ActiveDocument` |
| No `_manager` write operations | `DocumentTools.cs` | ✅ Only `TryResolveSession` + `GetApplication` |
| COM exception handling | `DocumentTools.cs:46–55` | ✅ Full `try/catch(Exception ex)`, returns `ComError` |
| `GetApplication` null check | `DocumentTools.cs:37–42` | ✅ Checked before use |
| `app.ActiveDocument` null check | `DocumentTools.cs:44–46` | ✅ Checked before property access |

**Verdict: Strictly read-only.** No write operation of any kind exists in `DocumentTools.cs`.

### Error code consistency

| Error Code | Source in DocumentTools.cs | JSONL `failure_modes` | Test assertion |
|---|---|---|---|
| `NO_SESSION` | `NoSession(string error)` factory | ✅ Listed | ✅ `ActiveDocErrorCodes` |
| `NO_ACTIVE_DOCUMENT` | `NoDocument()` factory | ✅ Listed | ✅ `ActiveDocErrorCodes` |
| `COM_ERROR` | `ComError(string message)` factory | ✅ Listed | ✅ `ActiveDocErrorCodes` |

All three error codes are consistent across implementation, skill definition, and tests. ✅

### Edge cases

| Scenario | Behavior | Risk |
|---|---|---|
| New unsaved document | `FullFileName` may be empty string; `InternalName` is a transient GUID. Both are returned as-is — no crash. | LOW — not a failure mode, but not documented in JSONL |
| Read-only (checked-in) document | `IsModifiable=false` → `IsReadOnly=true`. Handled correctly. | NONE |
| `DocumentType` out-of-range enum value (future Inventor release adds new type) | `enum.ToString()` returns the integer as a string, e.g. `"12299"`. Not a crash. | LOW |
| COM disconnected mid-read | Caught by `catch(Exception ex)` → `ErrorCode=COM_ERROR` | NONE — handled |
| Document with long `FullFileName` path | Returned as-is. No truncation logic. | NONE |

---

## 5. ToolGovernance Analysis

### Classification registry

| Tool Name | Level | Correct? |
|---|---|---|
| `inventor_versions_list` | 0 (Session) | ✅ |
| `inventor_session_start` | 0 (Session) | ✅ |
| `inventor_session_adopt` | 0 (Session) | ✅ |
| `inventor_session_list` | 0 (Session) | ✅ |
| `inventor_session_terminate` | 0 (Session) | ✅ |
| `inventor_active_document_info` | 1 (ReadOnly) | ✅ |
| `inventor_document_properties_read` | 1 (ReadOnly) | ✅ (planned, pre-registered) |
| `inventor_parameters_read` | 1 (ReadOnly) | ✅ (planned, pre-registered) |
| `inventor_assembly_occurrences_read` | 1 (ReadOnly) | ✅ (planned, pre-registered) |
| `inventor_assembly_bom_read` | 1 (ReadOnly) | ✅ (planned, pre-registered) |
| `inventor_document_references_read` | 1 (ReadOnly) | ✅ (planned, pre-registered) |
| `inventor_drawing_sheets_read` | 1 (ReadOnly) | ✅ (planned, pre-registered) |
| Any unknown tool (e.g. `inventor_save_all`) | 4 (Dangerous) | ✅ Default fallback |

### CRITICAL GAP — Runtime enforcement is absent

`ToolGovernance.Classify()`, `IsAllowed()`, and `IsBlockedByDefault()` exist and are **correct**, but are **never called from any tool implementation, middleware, or DI pipeline**.

```
Search for ToolGovernance.Classify / ToolGovernance.IsAllowed / ToolGovernance.IsBlockedByDefault
in server/src/**:  0 call sites found (outside of ToolGovernance.cs itself)
```

**Consequence:** At runtime, any registered tool executes regardless of its governance level. The governance model is:
- ✅ Defined in `ToolGovernance.cs`
- ✅ Tested in `ToolGovernanceTests.cs`
- ✅ Documented in `docs/TOOL_GOVERNANCE.md`
- ❌ **NOT enforced at runtime**

This is acceptable for Phase 1 (all registered tools are Level 0–1 and are read-only by construction). However, this **must be addressed before any Level 2 or higher tool is registered**, to prevent accidental write-capable tools from executing without the required `dryRun` gate.

The ModelContextProtocol SDK (v0.3.0-preview.4) doesn't provide a built-in pre-call interceptor. Runtime enforcement would require either:
- A wrapper delegate registered in DI that intercepts all tool calls
- Per-tool guard code at the top of each tool method

**Recommended action:** Add a TODO comment to `ToolGovernance.cs` and document this as a Phase 2 prerequisite.

### Test–source synchronization risk

`ToolGovernanceTests.cs` maintains its own `ExpectedLevels` dictionary that **mirrors** `ToolGovernance.KnownTools`. If a developer adds a tool to `ToolGovernance.cs` without updating `ToolGovernanceTests.cs`, tests pass but the test coverage is stale. This is documented in the test file's summary comment but has no automated check.

---

## 6. Skills Database (JSONL)

### Coverage table

| Skill ID | MCP Tool Name | Implemented | Governance Level | Status | Confidence |
|---|---|---|---|---|---|
| `inventor.session.versions.list` | `inventor_versions_list` | ✅ Yes | 0 | implemented | 1.00 |
| `inventor.session.start` | `inventor_session_start` | ✅ Yes | 0 | implemented | 1.00 |
| `inventor.session.adopt` | `inventor_session_adopt` | ✅ Yes | 0 | implemented | 1.00 |
| `inventor.document.active.info` | `inventor_active_document_info` | ✅ Yes | 1 | implemented | 0.95 |
| `inventor.document.properties.read` | `inventor_document_properties_read` | ❌ No | 1 | planned | 0.85 |
| `inventor.parameters.read` | `inventor_parameters_read` | ❌ No | 1 | planned | 0.85 |
| `inventor.assembly.occurrences.read` | `inventor_assembly_occurrences_read` | ❌ No | 1 | planned | 0.80 |
| `inventor.assembly.bom.read` | `inventor_assembly_bom_read` | ❌ No | 1 | planned | 0.75 |
| `inventor.document.references.read` | `inventor_document_references_read` | ❌ No | 1 | planned | 0.80 |
| `inventor.drawing.sheets.read` | `inventor_drawing_sheets_read` | ❌ No | 1 | planned | 0.80 |

**Phase 1 implementation rate: 4/10 skills implemented (40%)**  
(3 session tools pre-existing + 1 new document tool = 4 implemented)

### JSONL validation

| Check | Result |
|---|---|
| Exactly 10 lines | ✅ 10 JSONL entries |
| All lines valid JSON | ✅ Each line parses independently |
| All `skill_id` unique | ✅ No duplicates |
| Required fields present on all 10 | ✅ All 9 required fields present per entry |
| `governance_level` ↔ `mode` consistency | ✅ All `read_only` → Level 0 or 1 |
| `mcp_tool_name` snake_case | ✅ All lowercase, underscores only |
| `confidence` range 0.0–1.0 | ✅ All in range |
| `skill_id` format `inventor.*.` | ✅ All 3+ dot segments, first = `inventor` |
| `status` values valid | ✅ Only `implemented` and `planned` used |

### Minor semantic note

`inventor.session.start` and `inventor.session.adopt` have `mode: "read_only"` alongside `risk: "low"`. This is intentional: `mode` describes the Inventor *document* impact (no documents opened/modified), while `risk` captures OS-level side effects (new process creation, COM registration). The `docs/SKILL_SCHEMA.md` documents this distinction clearly. No action required.

### Unimplemented tools in ToolGovernance.cs

The 6 `planned` tools are **pre-registered in `ToolGovernance.cs`** at Level 1. This is correct and forward-looking: when those tools are implemented, their governance level is already declared. However, they are not yet registered in `Program.cs`. ✅ by design.

---

## 7. Documentation Review

### README.md

| Section | Verdict | Note |
|---|---|---|
| Skills Database section | ✅ Accurate | MVP skill table matches JSONL |
| Layout directory tree | ✅ Accurate | Reflects all new directories |
| DocumentTools bullet in "What ships" | ✅ Accurate | Read-only, Level 1 stated |
| ToolGovernance description | ⚠️ Minor overclaim | Says "unknown tools default to Level 4 (blocked)" — `IsBlockedByDefault` returns true, but nothing acts on that return value at runtime. Should add "(classification only, not yet enforced at runtime)". |

### docs/SKILL_SCHEMA.md

| Check | Result |
|---|---|
| Required fields documented | ✅ All 9 listed |
| Optional fields documented | ✅ All listed |
| `mode`/`governance_level` consistency table | ✅ Correct |
| `confidence` ranges documented | ✅ Correct |
| Consistency rules | ✅ 6 rules, all accurate |
| Migration path (JSONL → SQLite/vector) | ✅ Realistic and non-binding |

### docs/LOOP_ENGINEERING.md

| Check | Result |
|---|---|
| 7-step process documented | ✅ Clear and actionable |
| Prompt references valid | ✅ Both prompt files exist |
| Phase 1 constraint stated | ✅ "exclusively read-only" gate documented |
| Test run instructions | ✅ Correct `dotnet test` command |
| Directory reference | ✅ Matches actual filesystem |

### docs/TOOL_GOVERNANCE.md

| Check | Result |
|---|---|
| Level 0–4 documented | ✅ Complete |
| Classification table | ✅ Matches ToolGovernance.cs |
| "Runtime enforcement" code block | ⚠️ Misleading | Shows `ToolGovernance.Classify()` and `IsBlockedByDefault()` as if they were being called at runtime. They are not. The example shows the API but implies it's wired in. Should add a note: "NOTE: As of Phase 1, these methods are not yet called from the MCP pipeline. See open gap in §5 of the Phase 1 review." |

### docs/ARCHITECTURE.md

| Check | Result |
|---|---|
| Section 6 added without breaking existing content | ✅ Existing sections 1–5 intact |
| Component diagram updated | ✅ DocumentTools and ToolGovernance added |
| File-by-file responsibilities updated | ✅ DocumentTools and ToolGovernance listed |
| Dependency rule accurate | ✅ "ToolGovernance is the only production coupling point" — factually correct; the coupling exists but is not yet exercised |

### docs/API.md

| Check | Result |
|---|---|
| `inventor_active_document_info` documented | ❌ Missing | This is the most significant documentation gap |
| Tool count "22 tools across 7 classes" | ❌ Inaccurate | Current branch registers 6 tools from 2 classes |

> The API.md was inherited from the original repo and documents the feature-complete vision (including feature-branch tools). It was not updated in these commits. This is understandable but should be fixed in the next commit.

---

## 8. Risks and Open Gaps

### P0 — Must fix before Phase 2

| ID | Description | Impact |
|---|---|---|
| G1 | **ToolGovernance not enforced at runtime.** The class exists and is tested, but no tool or middleware calls `Classify()` / `IsBlockedByDefault()`. Any future Level 2+ tool will bypass the governance check unless this is wired in. | HIGH — would allow unsafe write operations to execute without the required dryRun gate |

### P1 — Fix in next commit

| ID | Description | Impact |
|---|---|---|
| G2 | **`docs/API.md` not updated.** `inventor_active_document_info` is not documented. The "22 tools / 7 classes" claim is inaccurate. | MEDIUM — API contract document is misleading |
| G3 | **ToolGovernance.md "Runtime enforcement" section implies active enforcement.** The code example implies it's wired in, but it isn't. | LOW — documentation mismatch |

### P2 — Nice to have

| ID | Description | Impact |
|---|---|---|
| G4 | **ToolGovernanceTests.cs duplicates ToolGovernance.KnownTools.** If one is updated without the other, tests pass with stale coverage. | LOW — manageable with code review discipline |
| G5 | **No `.sln` solution file.** `server/tests/Inventor.Mcp.Tests.csproj` is not in a solution. IDE tooling and CI scripts may not discover it automatically. | LOW — works with `dotnet test` directly |
| G6 | **Unsaved-document edge case not in JSONL `failure_modes`.** For a new document not yet saved to disk, `FullFileName` will be empty and `InternalName` may be transient. The `catch` block handles exceptions, but empty strings are silently returned. | LOW — not a crash, but callers should be aware |
| G7 | **No CI/CD pipeline.** No GitHub Actions workflow is configured to run `dotnet build` or `dotnet test` automatically on push. | LOW — manual verification required |

---

## 9. Recommendations for Next Commit

In priority order:

### 1. Update `docs/API.md` (P1 — G2)

Add a "DocumentTools" section documenting `inventor_active_document_info` with its full parameter, response DTO, and error semantics. Update the header to reflect the actual current tool count.

### 2. Add TODO to `ToolGovernance.cs` documenting the enforcement gap (P0 — G1)

Add a comment at the top of `ToolGovernance.cs`:

```csharp
// TODO (Phase 2 prerequisite): Wire ToolGovernance into the MCP call pipeline before
// registering any Level 2+ tool. No MCP middleware interceptor exists yet — the
// governance model is currently enforced by code discipline alone.
// Options: per-tool guard at method entry, or a DI-registered tool interceptor
// if the ModelContextProtocol SDK adds middleware support.
```

### 3. Fix `docs/TOOL_GOVERNANCE.md` "Runtime enforcement" section (P1 — G3)

Add a note below the code example:

```
> **Phase 1 status:** ToolGovernance methods are not yet called from the MCP pipeline.
> Governance is enforced by code discipline (no write methods in Level 1 tools) and
> by the test suite. Runtime enforcement is a Phase 2 prerequisite before any Level 2
> tool is registered.
```

### 4. Add `inventor.document.active.info.unsaved` edge case to JSONL (P2 — G6)

Add to the skill's `failure_modes`:
```json
"EMPTY_FILENAME: FullFileName is empty for new unsaved documents"
```

### 5. Consider adding a GitHub Actions workflow (P2 — G7)

A minimal workflow that runs `dotnet test` on `server/tests/` on every push to the branch would catch regressions automatically. The test project is `net8.0` (cross-platform) and would run on `ubuntu-latest` without Inventor.

---

## 10. Summary Verdict

| Area | Status | Notes |
|---|---|---|
| Repo / commits | ✅ Clean | 2 commits on top of main, no uncommitted changes |
| Build (static analysis) | ✅ Likely passes | No CA violations, nullable correct, stub complete |
| Build (live) | ⚪ Not executable | No dotnet on Linux host; requires Windows + Inventor SDK |
| Tests (static analysis) | ✅ Tests are correct | 25+ assertions across 3 test classes, all logic sound |
| Tests (live) | ⚪ Not executed | Requires dotnet on host |
| MCP wiring | ✅ Correct | `DocumentTools` registered, `inventor_active_document_info` exposed |
| DocumentTools read-only | ✅ Verified | No Save, Close, Delete, or setter anywhere |
| COM error handling | ✅ Correct | Full try/catch, 3 distinct error codes |
| ToolGovernance classification | ✅ Correct | All 12 known tools classified correctly |
| ToolGovernance runtime enforcement | ❌ **Not wired** | **Must be addressed before Phase 2** |
| Skills JSONL | ✅ Valid | 10 entries, all required fields, correct governance levels |
| Documentation accuracy | ⚠️ Mostly accurate | API.md not updated; TOOL_GOVERNANCE.md slightly overclaims enforcement |
| Safety (no write ops) | ✅ Confirmed | Zero Inventor write operations introduced in these commits |

**Overall:** Phase 1 MVP is structurally sound and defensively implemented. The critical gap (G1, runtime governance enforcement) is explicitly deferred and acceptable for Phase 1 since all registered tools are read-only by construction. The most important next step before Phase 2 begins is to wire `ToolGovernance` into the MCP call pipeline.
