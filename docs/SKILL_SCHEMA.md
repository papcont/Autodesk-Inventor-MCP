# Skill Schema Reference

A **Skill** in the Inventor MCP Knowledge Database is a structured description of a safe, testable CAD capability. Skills are NOT raw API methods — they describe capabilities at the level of intent, risk, and verified correctness.

Skills are stored as JSONL in `knowledge/skills/*.jsonl`. Each line is a standalone JSON object conforming to this schema.

See also: [TOOL_GOVERNANCE.md](TOOL_GOVERNANCE.md), [LOOP_ENGINEERING.md](LOOP_ENGINEERING.md).

---

## Required Fields

| Field | Type | Description |
|---|---|---|
| `skill_id` | `string` | Dot-notation identifier. Format: `inventor.<domain>.<action>`. Must be unique. |
| `title` | `string` | Short human-readable title (max 80 chars). |
| `status` | `enum` | `implemented` \| `planned` \| `stub` \| `deprecated` |
| `risk` | `enum` | `none` \| `low` \| `medium` \| `high` \| `critical` |
| `mode` | `enum` | `read_only` \| `safe_write` \| `structural_write` \| `dangerous` |
| `governance_level` | `integer` | 0–4. See [TOOL_GOVERNANCE.md](TOOL_GOVERNANCE.md). |
| `mcp_tool_name` | `string` | The `snake_case` MCP tool name as declared in `[McpServerTool(Name = "...")]`. |
| `safety_notes` | `string` | Human-readable safety constraints. What this skill **never** does. |
| `confidence` | `number` | 0.0–1.0. Confidence in correctness and completeness. |

## Optional Fields

| Field | Type | Description |
|---|---|---|
| `supported_versions` | `string[]` | Inventor versions verified (e.g. `["2025", "2026+"]`). |
| `document_types` | `string[]` | Applicable types: `Part`, `Assembly`, `Drawing`, `Presentation`. Empty = session-level. |
| `related_api_objects` | `string[]` | Inventor COM API objects used (e.g. `Inventor.Application.ActiveDocument`). |
| `input_schema` | `object` | JSON Schema for the MCP tool's input parameters. |
| `output_schema` | `object` | JSON Schema for the MCP tool's response DTO. |
| `preconditions` | `string[]` | What must be true before this skill can succeed. |
| `postconditions` | `string[]` | What is guaranteed true after successful execution. |
| `failure_modes` | `string[]` | Known failure cases, with error codes or messages. |
| `test_cases` | `object[]` | Minimal test cases: `{name, input, expected}` or `{name, input, expected_error_code}`. |
| `source_references` | `string[]` | Source file paths or API doc references. |

---

## Field Details

### `skill_id`

Dot-notation with at minimum two segments:

- Segment 1: always `inventor`
- Segment 2: domain (`session`, `document`, `assembly`, `drawing`, `parameters`, `addins`, `project`)
- Segment 3+: action or sub-entity

Examples:
```
inventor.session.start
inventor.document.active.info
inventor.assembly.occurrences.read
inventor.drawing.sheets.read
```

### `mode`

| Value | Meaning | Governance Level |
|---|---|---|
| `read_only` | Only reads data. No COM setters called. No documents opened/closed/saved. | 0 or 1 |
| `safe_write` | Writes non-structural data with `dryRun` support (e.g. iProperty update). | 2 |
| `structural_write` | Modifies geometry or document structure. Requires confirmation gate. | 3 |
| `dangerous` | Destructive, irreversible, or high blast-radius. Blocked by default. | 4 |

### `risk`

| Value | Meaning |
|---|---|
| `none` | No risk to document data or Inventor state. |
| `low` | Minor side effects possible (e.g. process creation), easily reversed. |
| `medium` | Modifies in-memory state; reversible with Undo or re-open. |
| `high` | Modifies document on disk; may require backup. |
| `critical` | Irreversible or affects multiple documents / project structure. |

### `confidence`

| Range | Meaning |
|---|---|
| `1.0` | Fully implemented, tested, and stable. |
| `0.9–0.99` | Implemented and tested; minor edge cases may be missing. |
| `0.7–0.89` | Design known; partially tested or untested on all versions. |
| `0.5–0.69` | Planned; design mostly clear, implementation pending. |
| `< 0.5` | Early research; may change significantly. |

---

## Consistency Rules

1. `skill_id` must be unique across all JSONL files in `knowledge/skills/`.
2. `governance_level` must be consistent with `mode`:
   - `read_only` → Level 0 or 1
   - `safe_write` → Level 2
   - `structural_write` → Level 3
   - `dangerous` → Level 4
3. `mcp_tool_name` must be `snake_case`.
4. `confidence` must be in range `[0.0, 1.0]`.
5. `status=implemented` requires at least one `source_references` entry and `confidence >= 0.9`.
6. `safety_notes` must state at least one thing this skill **never** does.

---

## Example Entry

```json
{
  "skill_id": "inventor.document.active.info",
  "title": "Get Active Document Information",
  "status": "implemented",
  "risk": "none",
  "mode": "read_only",
  "governance_level": 1,
  "supported_versions": ["2025", "2026+"],
  "document_types": ["Part", "Assembly", "Drawing", "Presentation"],
  "related_api_objects": [
    "Inventor.Application.ActiveDocument",
    "Inventor.Document",
    "Inventor.DocumentTypeEnum"
  ],
  "mcp_tool_name": "inventor_active_document_info",
  "input_schema": {
    "type": "object",
    "properties": {
      "session_id": { "type": "string", "format": "uuid" }
    }
  },
  "output_schema": {
    "type": "object",
    "properties": {
      "Success": { "type": "boolean" },
      "DocumentType": { "type": "string" },
      "DisplayName": { "type": "string" },
      "FullFileName": { "type": "string" },
      "IsDirty": { "type": "boolean" },
      "IsReadOnly": { "type": "boolean" },
      "InternalName": { "type": "string" },
      "Error": { "type": "string" },
      "ErrorCode": { "type": "string" }
    }
  },
  "preconditions": [
    "Active Inventor session exists",
    "At least one document is open"
  ],
  "postconditions": [],
  "failure_modes": [
    "NO_SESSION: No active session or session_id unresolvable",
    "NO_ACTIVE_DOCUMENT: Session valid but no document open",
    "COM_ERROR: COM reference lost during property read"
  ],
  "safety_notes": "Never calls Save, Close, CheckIn, or any property setter on the document.",
  "test_cases": [
    { "name": "no_session", "input": {}, "expected_error_code": "NO_SESSION" },
    { "name": "no_document", "input": { "session_id": "<valid>" }, "expected_error_code": "NO_ACTIVE_DOCUMENT" },
    { "name": "part_open", "input": { "session_id": "<valid>" }, "expected": { "DocumentType": "kPartDocumentObject" } }
  ],
  "source_references": [
    "server/src/Tools/DocumentTools.cs",
    "Autodesk Inventor API: Application.ActiveDocument"
  ],
  "confidence": 0.95
}
```

---

## Storage and Migration

- **MVP:** `knowledge/skills/inventor.skills.jsonl` — one skill per line, append-only.
- **Phase 2:** Per-domain files (`inventor.assembly.jsonl`, `inventor.drawing.jsonl`, etc.) when a domain exceeds ~100 skills.
- **Phase 3:** SQLite or vector index when skill count exceeds ~500 entries or semantic search is needed.

The JSONL structure is deliberately migration-friendly: each line is a complete, self-describing JSON object.
