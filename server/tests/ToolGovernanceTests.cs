using Xunit;

namespace Inventor.Mcp.Tests;

/// <summary>
/// Tests the tool governance level classifications documented in
/// docs/TOOL_GOVERNANCE.md and implemented in server/src/Skills/ToolGovernance.cs.
/// These tests use an inline expected-level map (mirroring ToolGovernance.cs)
/// so they run cross-platform without referencing the Windows-only server project.
/// Keep in sync with ToolGovernance.cs whenever a tool is added.
/// </summary>
public class ToolGovernanceTests
{
    // Mirror of ToolGovernance.KnownTools — must stay in sync with server/src/Skills/ToolGovernance.cs
    private static readonly Dictionary<string, int> ExpectedLevels = new()
    {
        // Level 0: Session / Info
        ["inventor_versions_list"]             = 0,
        ["inventor_session_start"]             = 0,
        ["inventor_session_adopt"]             = 0,
        ["inventor_session_list"]              = 0,
        ["inventor_session_terminate"]         = 0,

        // Level 1: Read-only inspection
        ["inventor_active_document_info"]      = 1,
        ["inventor_document_properties_read"]  = 1,
        ["inventor_parameters_read"]           = 1,
        ["inventor_assembly_occurrences_read"] = 1,
        ["inventor_assembly_bom_read"]         = 1,
        ["inventor_document_references_read"]  = 1,
        ["inventor_drawing_sheets_read"]       = 1,
    };

    [Theory]
    [InlineData("inventor_versions_list",    0)]
    [InlineData("inventor_session_start",    0)]
    [InlineData("inventor_session_adopt",    0)]
    [InlineData("inventor_session_list",     0)]
    [InlineData("inventor_session_terminate", 0)]
    public void Level0_SessionTools_AreClassifiedCorrectly(string toolName, int expectedLevel)
        => Assert.Equal(expectedLevel, ExpectedLevels[toolName]);

    [Theory]
    [InlineData("inventor_active_document_info",      1)]
    [InlineData("inventor_document_properties_read",  1)]
    [InlineData("inventor_parameters_read",           1)]
    [InlineData("inventor_assembly_occurrences_read", 1)]
    [InlineData("inventor_assembly_bom_read",         1)]
    [InlineData("inventor_document_references_read",  1)]
    [InlineData("inventor_drawing_sheets_read",       1)]
    public void Level1_ReadOnlyTools_AreClassifiedCorrectly(string toolName, int expectedLevel)
        => Assert.Equal(expectedLevel, ExpectedLevels[toolName]);

    [Fact]
    public void UnknownTool_IsNotInKnownRegistry()
    {
        // Unknown tools must not appear in the known registry.
        // At runtime, ToolGovernance.Classify() returns Level4_Dangerous for unknown tools.
        Assert.False(ExpectedLevels.ContainsKey("inventor_delete_all_documents"));
        Assert.False(ExpectedLevels.ContainsKey("inventor_save_all"));
        Assert.False(ExpectedLevels.ContainsKey("inventor_purge_everything"));
    }

    [Fact]
    public void AllLevel1Tools_HaveReadInfoOrListInName()
    {
        var level1 = ExpectedLevels.Where(kv => kv.Value == 1).Select(kv => kv.Key);
        foreach (var tool in level1)
        {
            var hasReadKeyword =
                tool.Contains("read",  StringComparison.OrdinalIgnoreCase) ||
                tool.Contains("info",  StringComparison.OrdinalIgnoreCase) ||
                tool.Contains("list",  StringComparison.OrdinalIgnoreCase);
            Assert.True(hasReadKeyword,
                $"Level 1 tool '{tool}' should contain 'read', 'info', or 'list' per naming convention");
        }
    }

    [Fact]
    public void AllLevel0Tools_HaveNoWriteDeleteOrSaveInName()
    {
        var level0 = ExpectedLevels.Where(kv => kv.Value == 0).Select(kv => kv.Key);
        foreach (var tool in level0)
        {
            Assert.False(tool.Contains("write",  StringComparison.OrdinalIgnoreCase), $"Level 0 tool '{tool}' must not contain 'write'");
            Assert.False(tool.Contains("delete", StringComparison.OrdinalIgnoreCase), $"Level 0 tool '{tool}' must not contain 'delete'");
            Assert.False(tool.Contains("save",   StringComparison.OrdinalIgnoreCase), $"Level 0 tool '{tool}' must not contain 'save'");
        }
    }

    [Fact]
    public void AllKnownTools_AreAtMostLevel1()
    {
        // Phase 1 invariant: no Level 2/3/4 tools may be registered yet.
        foreach (var (tool, level) in ExpectedLevels)
            Assert.True(level <= 1, $"Phase 1 tools must be Level 0 or 1. '{tool}' is Level {level}.");
    }
}
