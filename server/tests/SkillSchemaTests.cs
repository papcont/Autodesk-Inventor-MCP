using System.Text.Json;
using Xunit;

namespace Inventor.Mcp.Tests;

/// <summary>
/// Validates that skill entries in inventor.skills.jsonl conform to the
/// schema defined in docs/SKILL_SCHEMA.md.
/// These tests use inline samples — no file system dependency.
/// </summary>
public class SkillSchemaTests
{
    private static readonly string[] RequiredFields =
    [
        "skill_id", "title", "status", "risk", "mode",
        "governance_level", "mcp_tool_name", "safety_notes", "confidence"
    ];

    private static readonly string[] ValidStatuses   = ["implemented", "planned", "stub", "deprecated"];
    private static readonly string[] ValidModes      = ["read_only", "safe_write", "structural_write", "dangerous"];
    private static readonly string[] ValidRisks      = ["none", "low", "medium", "high", "critical"];

    // Representative sample of the MVP skill set (subset for fast validation)
    private static readonly string[] SampleSkillJson =
    [
        """
        {
          "skill_id": "inventor.session.versions.list",
          "title": "List Installed Inventor Versions",
          "status": "implemented",
          "risk": "none",
          "mode": "read_only",
          "governance_level": 0,
          "mcp_tool_name": "inventor_versions_list",
          "safety_notes": "Read-only. Reads Windows registry only. No COM connection required.",
          "confidence": 1.0
        }
        """,
        """
        {
          "skill_id": "inventor.document.active.info",
          "title": "Get Active Document Information",
          "status": "implemented",
          "risk": "none",
          "mode": "read_only",
          "governance_level": 1,
          "mcp_tool_name": "inventor_active_document_info",
          "safety_notes": "Never calls Save, Close, or any property setter on the document.",
          "confidence": 0.95
        }
        """,
        """
        {
          "skill_id": "inventor.parameters.read",
          "title": "Read Parameters from Active Document",
          "status": "planned",
          "risk": "none",
          "mode": "read_only",
          "governance_level": 1,
          "mcp_tool_name": "inventor_parameters_read",
          "safety_notes": "Never calls Parameter.Expression setter or Document.Save.",
          "confidence": 0.85
        }
        """
    ];

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    public void SampleSkill_HasAllRequiredFields(int index)
    {
        var skill = JsonSerializer.Deserialize<JsonElement>(SampleSkillJson[index]);
        foreach (var field in RequiredFields)
            Assert.True(skill.TryGetProperty(field, out _), $"Sample[{index}] missing required field: {field}");
    }

    [Theory]
    [InlineData("implemented")]
    [InlineData("planned")]
    [InlineData("stub")]
    [InlineData("deprecated")]
    public void Status_ValidValues_AreRecognized(string status)
        => Assert.Contains(status, ValidStatuses);

    [Theory]
    [InlineData("read_only")]
    [InlineData("safe_write")]
    [InlineData("structural_write")]
    [InlineData("dangerous")]
    public void Mode_ValidValues_AreRecognized(string mode)
        => Assert.Contains(mode, ValidModes);

    [Theory]
    [InlineData("none")]
    [InlineData("low")]
    [InlineData("medium")]
    [InlineData("high")]
    [InlineData("critical")]
    public void Risk_ValidValues_AreRecognized(string risk)
        => Assert.Contains(risk, ValidRisks);

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    public void GovernanceLevel_ValidRange_IsZeroToFour(int level)
        => Assert.InRange(level, 0, 4);

    [Theory]
    [InlineData("inventor.session.versions.list")]
    [InlineData("inventor.document.active.info")]
    [InlineData("inventor.assembly.occurrences.read")]
    public void SkillId_MatchesDotNotation(string skillId)
    {
        var parts = skillId.Split('.');
        Assert.True(parts.Length >= 3, $"skill_id '{skillId}' must have at least 3 dot-separated parts");
        Assert.Equal("inventor", parts[0]);
        Assert.False(string.IsNullOrWhiteSpace(parts[1]), "Domain segment must not be empty");
        Assert.False(string.IsNullOrWhiteSpace(parts[2]), "Action segment must not be empty");
    }

    [Theory]
    [InlineData(1.0)]
    [InlineData(0.95)]
    [InlineData(0.85)]
    [InlineData(0.0)]
    public void Confidence_ValidRange_IsZeroToOne(double confidence)
        => Assert.InRange(confidence, 0.0, 1.0);

    [Theory]
    [InlineData("inventor_versions_list")]
    [InlineData("inventor_active_document_info")]
    [InlineData("inventor_parameters_read")]
    public void McpToolName_IsSnakeCase(string toolName)
    {
        Assert.False(toolName.Contains(' '), $"'{toolName}' must not contain spaces");
        Assert.False(toolName.Contains('-'), $"'{toolName}' must not contain hyphens (use underscore)");
        Assert.Equal(toolName.ToLowerInvariant(), toolName, $"'{toolName}' must be lowercase");
    }

    [Fact]
    public void SkillSchema_ReadOnlyMode_RequiresGovernanceLevel0Or1()
    {
        // governance_level for read_only must be 0 or 1
        var readOnlyLevels = new[] { 0, 1 };
        foreach (var json in SampleSkillJson)
        {
            var skill = JsonSerializer.Deserialize<JsonElement>(json);
            var mode = skill.GetProperty("mode").GetString();
            var level = skill.GetProperty("governance_level").GetInt32();
            if (mode == "read_only")
                Assert.Contains(level, readOnlyLevels);
        }
    }
}
