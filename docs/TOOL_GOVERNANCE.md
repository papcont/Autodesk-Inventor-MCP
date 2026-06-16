# Tool Governance

Every MCP tool in the Inventor MCP server is classified into one of five governance levels. The level determines what safeguards and confirmation mechanisms are required before the tool can execute.

The runtime classification is implemented in `server/src/Skills/ToolGovernance.cs`.

See also: [SKILL_SCHEMA.md](SKILL_SCHEMA.md), [LOOP_ENGINEERING.md](LOOP_ENGINEERING.md).

---

## Governance Levels

### Level 0 — Session / Info

**What it covers:** Session lifecycle and discovery tools. No active Inventor document required.

**Allowed operations:**
- Enumerate installed Inventor versions (registry read)
- Start, adopt, list, or terminate managed Inventor sessions
- No COM interaction with open documents

**Safeguards:** None required beyond valid inputs.

**Examples:**
- `inventor_versions_list`
- `inventor_session_start`
- `inventor_session_adopt`
- `inventor_session_list`
- `inventor_session_terminate`

---

### Level 1 — Read-Only Inspection

**What it covers:** Tools that read data from an open Inventor document or session. No writes, no saves.

**Allowed operations:**
- Read properties, parameters, BOM rows, sheet names, occurrence trees
- Read file names, document type, dirty/read-only status
- Enumerate COM collections (read-only traversal)

**Prohibited operations (hard rules):**
- No COM property setters (e.g. `Parameter.Expression = ...`)
- No `Document.Save()`, `Document.Close()`, `Document.Update()`
- No `Document.Open()` on referenced files
- No Content Center access that triggers network calls

**Safeguards:**
- All COM access wrapped in `try/catch`
- COM errors returned as `ErrorCode=COM_ERROR`, never rethrown
- Session resolved via `TryResolveSession` — never bypassed

**Examples:**
- `inventor_active_document_info`
- `inventor_document_properties_read` (planned)
- `inventor_parameters_read` (planned)
- `inventor_assembly_occurrences_read` (planned)
- `inventor_assembly_bom_read` (planned)
- `inventor_document_references_read` (planned)
- `inventor_drawing_sheets_read` (planned)

---

### Level 2 — Safe Write (with dryRun gate)

**What it covers:** Non-structural writes that can be previewed and easily undone.

**Examples of safe writes:**
- Update an iProperty value
- Change a parameter expression (non-structural, if model doesn't regenerate)
- Set document properties (Author, Title, etc.)

**Required safeguards:**
- `dryRun: true` input parameter — tool reports what would change without making changes
- Tool returns a change summary before applying
- No cascading saves (do not save referenced documents)
- `dryRun` defaults to `true`; caller must explicitly pass `dryRun: false` to apply

**Status:** Not yet implemented. Phase 2.

---

### Level 3 — Structural Write (with Confirmation Gate)

**What it covers:** Operations that modify document geometry, structure, or constraint topology. Changes are significant and potentially hard to undo without a backup.

**Examples:**
- Add or delete a component occurrence in an assembly
- Change a sketch dimension that drives geometry
- Reorder BOM items

**Required safeguards:**
- Explicit `confirm: true` parameter required (tool errors if omitted or false)
- Tool must verify no other session has the document open
- Document backup check recommended before write
- Undo is not guaranteed — tool must warn the user

**Status:** Not yet implemented. Phase 3.

---

### Level 4 — Dangerous (Blocked by Default)

**What it covers:** Destructive, irreversible, or high blast-radius operations.

**Examples:**
- Delete files or purge versions from the project
- Batch-save or batch-export across many documents
- Content Center modifications
- Any operation that touches files outside the active project workspace

**Default behavior:** `ToolGovernance.IsBlockedByDefault(toolName)` returns `true` for any tool not in the known registry. Unknown tools are treated as Level 4.

**To implement a Level 4 tool:** Requires an explicit Architectural Decision Record (ADR) in `docs/decisions/`, reviewed and approved separately.

**Status:** Blocked indefinitely for Phase 1.

---

## Classification Table

| Tool Name | Level | Mode | Phase |
|---|---|---|---|
| `inventor_versions_list` | 0 | read_only | 1 |
| `inventor_session_start` | 0 | read_only | 1 |
| `inventor_session_adopt` | 0 | read_only | 1 |
| `inventor_session_list` | 0 | read_only | 1 |
| `inventor_session_terminate` | 0 | read_only | 1 |
| `inventor_active_document_info` | 1 | read_only | 1 |
| `inventor_document_properties_read` | 1 | read_only | 1 (planned) |
| `inventor_parameters_read` | 1 | read_only | 1 (planned) |
| `inventor_assembly_occurrences_read` | 1 | read_only | 1 (planned) |
| `inventor_assembly_bom_read` | 1 | read_only | 1 (planned) |
| `inventor_document_references_read` | 1 | read_only | 1 (planned) |
| `inventor_drawing_sheets_read` | 1 | read_only | 1 (planned) |
| `inventor_document_properties_write` | 2 | safe_write | 2 (not started) |
| `inventor_parameters_write` | 2 | safe_write | 2 (not started) |
| *(structural write tools)* | 3 | structural_write | 3 (not started) |
| *(dangerous tools)* | 4 | dangerous | blocked |

---

## Runtime Enforcement

`server/src/Skills/ToolGovernance.cs` provides:

```csharp
// Classify a tool by name
GovernanceLevel level = ToolGovernance.Classify("inventor_active_document_info");
// => GovernanceLevel.Level1_ReadOnly

// Check if blocked by default
bool blocked = ToolGovernance.IsBlockedByDefault("inventor_delete_everything");
// => true (unknown tool = Level 4)

// Check if allowed up to a given level
bool allowed = ToolGovernance.IsAllowed("inventor_active_document_info", GovernanceLevel.Level1_ReadOnly);
// => true
```

---

## Enforcement in CI

The `server/tests/ToolGovernanceTests.cs` test project validates that:
- All known Level 0 tools are classified correctly
- All known Level 1 tools are classified correctly
- Unknown tools default to Level 4
- Level 0 tool names never contain `write`, `delete`, or `save`
- Level 1 tool names always contain `read`, `info`, or `list`

These tests are part of the loop: when a new tool is added, its governance classification must be added to `ToolGovernance.cs` **and** a corresponding test must pass before the tool ships.
