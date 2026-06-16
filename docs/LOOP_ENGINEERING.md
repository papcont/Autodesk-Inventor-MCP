# Loop Engineering

Loop Engineering is the process by which raw Inventor API knowledge is incrementally refined into safe, tested, and documented MCP tools. It is a feedback loop — not a waterfall.

See also: [SKILL_SCHEMA.md](SKILL_SCHEMA.md), [TOOL_GOVERNANCE.md](TOOL_GOVERNANCE.md).

---

## Process Overview

```
  ┌─────────────────────────────────────────────────────────────────┐
  │                    LOOP ENGINEERING CYCLE                        │
  │                                                                  │
  │  1. EXTRACT        2. NORMALIZE       3. DEFINE SKILL           │
  │  Raw API docs  ──► Structured entry ──► Skill JSONL entry       │
  │  SDK samples       knowledge/          knowledge/skills/         │
  │  COM type info     normalized/         inventor.skills.jsonl     │
  │                                                                  │
  │         ▲                                       │               │
  │         │            LOOP                       ▼               │
  │  7. COLLECT        6. DEPLOY           4. IMPLEMENT TOOL        │
  │  Real-world    ◄── server/dist/    ◄── server/src/Tools/        │
  │  failures          Inventor.Mcp        DocumentTools.cs etc.    │
  │  COM errors        Server.exe                  │               │
  │                                                ▼               │
  │                                    5. TEST                     │
  │                                    server/tests/               │
  │                                    SkillSchemaTests.cs etc.    │
  └─────────────────────────────────────────────────────────────────┘
```

---

## Step-by-Step

### Step 1: Extract

**Goal:** Collect raw knowledge about a specific Inventor API surface.

**Sources:**
- Autodesk Inventor SDK documentation (`C:\Program Files\Autodesk\Inventor 2025\SDK\`)
- IntelliSense / `Autodesk.Inventor.Interop.dll` type browser
- Autodesk Knowledge Network articles
- Community-contributed snippets
- Observed COM errors from production use

**Output:** Raw text or code fragments in `knowledge/raw/`.

**Prompt:** Use `prompts/inventor-skill-extraction.md` to guide Claude in extracting and summarizing API knowledge.

```
prompts/inventor-skill-extraction.md
```

---

### Step 2: Normalize

**Goal:** Transform raw knowledge into a structured, deduplicated form.

**Rules:**
- One API object per file in `knowledge/normalized/`
- Document: COM type name, properties (read/write), methods (parameters, return types), exceptions thrown, version notes
- Strip example code that is unsafe (writes to disk, saves, deletes)
- Flag properties/methods that are write-capable, even if we only read them

**Output:** JSON or Markdown files in `knowledge/normalized/`.

---

### Step 3: Define Skill

**Goal:** Promote a normalized API entry into a Skill entry in `knowledge/skills/inventor.skills.jsonl`.

A skill is NOT a raw API wrapper. Ask:
- What is the user's intent? ("list all parameters", not "enumerate ParameterSet")
- What are the safety boundaries? (never call `.Value =` on Parameter)
- What can go wrong? (DrawingDocument has no ComponentDefinition.Parameters)
- How confident are we? (tested on Inventor 2025? 2024? Only documented?)

**Checklist before promoting to `status: planned`:**
- [ ] `skill_id` is unique
- [ ] `mode` and `governance_level` are consistent
- [ ] At least 2 `failure_modes` documented
- [ ] `safety_notes` states at least one thing the skill never does
- [ ] At least 1 `test_case` per failure mode

**Prompt:** Use `prompts/inventor-skill-extraction.md` with the "define skill" section.

---

### Step 4: Implement Tool

**Goal:** Create the MCP tool class that implements the skill contract exactly.

**Rules (non-negotiable):**
1. The tool's behavior must exactly match `input_schema`, `output_schema`, `preconditions`, and `postconditions` in the skill entry.
2. Every `failure_mode` must surface as a specific `ErrorCode` in the response DTO.
3. Wrap all COM access in `try/catch`. Never let COM exceptions cross the MCP boundary.
4. Use `SysFile`/`SysPath`/`SysDirectory` aliases (see ARCHITECTURE.md §5.1).
5. Resolve session via `_manager.TryResolveSession()` — never bypass this.
6. Never call `Save`, `Close`, `Delete`, or any property setter unless the skill `mode` explicitly permits it.
7. After implementation, update `status` in the skill JSONL from `planned` to `implemented` and set `confidence >= 0.9`.

**Location:** `server/src/Tools/<Domain>Tools.cs`

**Registration:** Add `.WithTools<YourNewToolClass>()` in `Program.cs`.

**Prompt:** Use `prompts/inventor-tool-generation.md`.

---

### Step 5: Test

**Goal:** Validate the implementation against the skill's `test_cases`.

**Test categories:**

| Category | Location | Runs without Inventor? |
|---|---|---|
| Schema validation | `server/tests/SkillSchemaTests.cs` | Yes |
| Governance classification | `server/tests/ToolGovernanceTests.cs` | Yes |
| Session resolution (unit) | `server/tests/SessionResolutionTests.cs` | Yes |
| Tool integration | (TODO: `server/tests/Integration/`) | No — requires Inventor |

**Run tests:**
```powershell
cd server\tests
dotnet test
```

**Acceptance criteria:**
- All schema tests pass
- All governance tests pass
- Tool handles `NO_SESSION`, `NO_ACTIVE_DOCUMENT`, and `COM_ERROR` failure modes without throwing
- No `Save`, `Close`, or property-setter COM calls appear in the tool code (code review)

---

### Step 6: Deploy

**Goal:** Build and publish the updated MCP server.

```powershell
cd server
.\build.ps1
```

This publishes `Inventor.Mcp.Server.exe` to `server/dist/`. Restart Claude Code or Cowork to pick up new tools.

---

### Step 7: Collect Feedback

**Goal:** Observe real-world behavior and route findings back to the knowledge base.

**What to collect:**
- COM error HRESULTs not anticipated in `failure_modes`
- Inventor versions where behavior differs from documented
- Edge cases in document state (document partially loaded, background task running)
- Performance observations on large assemblies (BOM, occurrences)

**Where to record:**
- New `failure_modes` → update skill entry in `knowledge/skills/inventor.skills.jsonl`
- New API facts → add to `knowledge/raw/` and re-normalize
- Systematic patterns → new skill entry or update `confidence`

---

## Governance during the loop

The loop has a hard constraint at every step:

> **Phase 1 of the loop is exclusively read-only (governance levels 0–1). No write skills may be promoted to `status: planned` until Phase 1 skills are stable and have `confidence >= 0.9`.**

Phase 2 (safe writes, Level 2) and Phase 3 (structural writes, Level 3) each require a separate review gate. Level 4 tools are never implemented without an explicit architectural decision record.

See [TOOL_GOVERNANCE.md](TOOL_GOVERNANCE.md) for the full governance specification.

---

## Directory Reference

```
knowledge/
  raw/                        # Step 1: raw API knowledge
  normalized/                 # Step 2: structured entries
  skills/
    inventor.skills.jsonl     # Step 3: skill definitions

prompts/
  inventor-skill-extraction.md   # Steps 1–3 prompt
  inventor-tool-generation.md    # Step 4 prompt

server/
  src/
    Tools/                    # Step 4: tool implementations
    Skills/
      ToolGovernance.cs       # Runtime governance classification
  tests/                      # Step 5: automated tests
```
