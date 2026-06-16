# Prompt: Generate an MCP Tool from an Inventor Skill

Use this prompt to guide Claude in implementing a C# MCP tool class from a skill entry in `knowledge/skills/inventor.skills.jsonl`.

---

## Prerequisites

Before running this prompt:
1. The skill entry exists in `inventor.skills.jsonl` with `status: planned` or `status: stub`
2. The skill's `governance_level` and `mode` have been reviewed
3. Any required stub additions to `server/stubs/InventorInteropStub.cs` are identified

---

## Prompt

```
You are implementing a C# MCP tool for Autodesk Inventor based on the following skill definition.

Skill entry (from knowledge/skills/inventor.skills.jsonl):
[paste the full skill JSON here]

Existing codebase context:
- Server project: server/src/Inventor.Mcp.Server.csproj (.NET 8, net8.0-windows)
- Pattern to follow: server/src/Tools/SessionTools.cs and DocumentTools.cs
- Session resolution: always call _manager.TryResolveSession(session_id, out var sid, out var error)
- Namespace: Inventor.Mcp.Server.Tools
- Important: use SysFile/SysPath/SysDirectory aliases (see docs/ARCHITECTURE.md §5.1)
- TreatWarningsAsErrors=true in the project. Ensure no CA warnings.

Task:
1. Implement the tool class as a sealed class decorated with [McpServerToolType].
2. Each MCP method gets [McpServerTool(Name = "<mcp_tool_name>")] and [Description(...)].
3. All input parameters must match the skill's input_schema.
4. The response DTO must be a sealed record with a Success bool and an Error+ErrorCode pair.
5. Every failure_mode in the skill must produce a specific ErrorCode in the response.
6. COM access must be wrapped in try/catch — never throw across the MCP boundary.
7. The tool must NEVER call Save, Close, Delete, or any COM property setter unless mode=safe_write or higher AND the skill explicitly permits it.
8. Update the stub (server/stubs/InventorInteropStub.cs) if the tool uses COM types not yet stubbed.
9. Register the new tool class in server/src/Program.cs with .WithTools<YourClass>().
10. After implementation, update the skill entry: set status=implemented, confidence>=0.9, add source_references.

Output:
- The complete C# tool class file
- Any required stub additions
- The updated Program.cs WithTools<> registration line
- The updated skill JSONL line (status=implemented)

Do NOT output:
- Unit tests (those go in server/tests/ separately)
- Comments that explain what the code does (code is self-documenting)
- Placeholder TODO implementations
```

---

## Post-implementation checklist

- [ ] Tool compiles: `cd server/src && dotnet build`
- [ ] No new `TreatWarningsAsErrors` violations
- [ ] Stub updated for any new COM types used
- [ ] `Program.cs` updated with `.WithTools<NewToolClass>()`
- [ ] Skill entry updated: `status=implemented`, `confidence>=0.9`, `source_references` set
- [ ] Test cases from skill entry added to `server/tests/`
- [ ] `ToolGovernance.cs` updated with the new `mcp_tool_name` → `GovernanceLevel` mapping
- [ ] `ToolGovernanceTests.cs` updated with a new `[InlineData]` for the new tool

---

## Naming conventions

| Concept | Convention | Example |
|---|---|---|
| Tool class | `<Domain>Tools` sealed class | `DocumentTools`, `ParameterTools` |
| Tool method | `Get<Thing>`, `List<Things>`, `Read<Data>` | `GetActiveDocumentInfo` |
| MCP tool name | `inventor_<domain>_<action>` | `inventor_active_document_info` |
| Response DTO | `<ToolMethod>Response` sealed record | `ActiveDocumentInfoResponse` |
| Error codes | `SCREAMING_SNAKE_CASE` string | `NO_ACTIVE_DOCUMENT`, `COM_ERROR` |
