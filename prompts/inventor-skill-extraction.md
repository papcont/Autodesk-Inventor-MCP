# Prompt: Extract and Define an Inventor Skill

Use this prompt to guide Claude in extracting API knowledge from Inventor documentation and converting it into a skill entry for `knowledge/skills/inventor.skills.jsonl`.

---

## Context to provide

Before running this prompt, provide:
1. The Inventor API object or method you want to cover (e.g. `Application.ActiveDocument`, `PartComponentDefinition.Parameters`)
2. Any relevant SDK documentation text, IntelliSense output, or SDK XML comments
3. Whether this is a read operation, write operation, or both
4. Any known failure cases or COM exceptions you have observed

---

## Prompt

```
You are analyzing Autodesk Inventor COM API documentation to define a safe, testable MCP skill.

Context:
- Inventor version: [2025 / 2026+]
- API object / method: [e.g. Application.ActiveDocument]
- Documentation:
  [paste SDK docs, XML comments, or IntelliSense output here]
- Known failure modes:
  [e.g. "throws COMException when no document is open"]
- Operation type: [read-only / write / both]

Task:
1. Summarize what this API object/method does in plain language (2–3 sentences).
2. List every property or method involved, noting which are read-only and which can write.
3. List all known failure conditions (null returns, COM exceptions, wrong document type, etc.).
4. Determine the appropriate governance_level:
   - 0 = session/info, no documents
   - 1 = read-only inspection of open document
   - 2 = safe write (non-structural, dryRun possible)
   - 3 = structural write (geometry, topology changes)
   - 4 = dangerous (delete, batch, irreversible)
5. Write a skill entry as a single-line JSON object conforming to the schema in docs/SKILL_SCHEMA.md.

Constraints:
- If the API can write, set mode=read_only only if our tool explicitly prohibits all writes.
- safety_notes must state at least one thing the skill NEVER does.
- Include at least one test_case per documented failure_mode.
- confidence should be <= 0.85 unless you have tested this on a running Inventor instance.

Output format:
First explain your analysis, then output the JSON on a single line.
```

---

## Example usage

**Input:**
```
API object: Application.ActiveDocument
Documentation: Returns the document currently in focus. Returns null if no document is open.
Known failures: Returns null when Inventor is open but no document loaded.
Operation type: read-only
```

**Expected output summary:**
- `skill_id`: `inventor.document.active.info`
- `mode`: `read_only`
- `governance_level`: 1
- `failure_modes`: `["NO_ACTIVE_DOCUMENT: ActiveDocument is null", "COM_ERROR: COM reference lost"]`
- `confidence`: 0.95 (if tested), 0.75 (if documentation only)

---

## Validation checklist before adding to JSONL

- [ ] `skill_id` is unique in `knowledge/skills/inventor.skills.jsonl`
- [ ] `governance_level` is consistent with `mode` (see TOOL_GOVERNANCE.md)
- [ ] `safety_notes` states at least one thing the skill NEVER does
- [ ] `failure_modes` covers at least 2 failure cases
- [ ] `test_cases` has at least one case per failure mode
- [ ] `confidence` reflects actual testing level (never 1.0 without a real Inventor test)
