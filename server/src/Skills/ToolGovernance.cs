namespace Inventor.Mcp.Server.Skills;

/// <summary>
/// Governance level for an MCP tool. Higher levels require stricter safeguards.
/// See docs/TOOL_GOVERNANCE.md for the full specification.
/// </summary>
public enum GovernanceLevel
{
    Level0_Session         = 0,
    Level1_ReadOnly        = 1,
    Level2_SafeWrite       = 2,
    Level3_StructuralWrite = 3,
    Level4_Dangerous       = 4,
}

/// <summary>
/// Classifies MCP tools by governance level at runtime.
/// Unknown tools default to Level4_Dangerous (blocked by default).
/// Keep in sync with knowledge/skills/inventor.skills.jsonl and docs/TOOL_GOVERNANCE.md.
/// </summary>
public static class ToolGovernance
{
    private static readonly Dictionary<string, GovernanceLevel> KnownTools =
        new(StringComparer.Ordinal)
        {
            // Level 0: Session / Info
            ["inventor_versions_list"]             = GovernanceLevel.Level0_Session,
            ["inventor_session_start"]             = GovernanceLevel.Level0_Session,
            ["inventor_session_adopt"]             = GovernanceLevel.Level0_Session,
            ["inventor_session_list"]              = GovernanceLevel.Level0_Session,
            ["inventor_session_terminate"]         = GovernanceLevel.Level0_Session,

            // Level 1: Read-only inspection
            ["inventor_active_document_info"]      = GovernanceLevel.Level1_ReadOnly,
            ["inventor_document_properties_read"]  = GovernanceLevel.Level1_ReadOnly,
            ["inventor_parameters_read"]           = GovernanceLevel.Level1_ReadOnly,
            ["inventor_assembly_occurrences_read"] = GovernanceLevel.Level1_ReadOnly,
            ["inventor_assembly_bom_read"]         = GovernanceLevel.Level1_ReadOnly,
            ["inventor_document_references_read"]  = GovernanceLevel.Level1_ReadOnly,
            ["inventor_drawing_sheets_read"]       = GovernanceLevel.Level1_ReadOnly,
        };

    /// <summary>
    /// Returns the governance level for a tool. Unknown tools return Level4_Dangerous.
    /// </summary>
    public static GovernanceLevel Classify(string toolName)
        => KnownTools.TryGetValue(toolName, out var level) ? level : GovernanceLevel.Level4_Dangerous;

    /// <summary>
    /// Returns true if the tool's governance level is within the specified maximum.
    /// </summary>
    public static bool IsAllowed(string toolName, GovernanceLevel maxAllowedLevel)
        => Classify(toolName) <= maxAllowedLevel;

    /// <summary>
    /// Returns true if the tool is unknown or classified as Level 4 (blocked by default).
    /// </summary>
    public static bool IsBlockedByDefault(string toolName)
        => Classify(toolName) == GovernanceLevel.Level4_Dangerous;
}
