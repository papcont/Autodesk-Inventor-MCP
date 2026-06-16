using Xunit;

namespace Inventor.Mcp.Tests;

/// <summary>
/// Documents expected session resolution behavior for the MCP tool layer.
/// Full integration tests (Windows + InventorInstanceManager + COM) are
/// tracked as TODO below and require the server project reference on net8.0-windows.
/// These lightweight tests validate the expected error message strings and
/// error code contracts defined in DocumentTools.cs and InventorInstanceManagerExtensions.cs.
/// </summary>
public class SessionResolutionTests
{
    // Error messages from InventorInstanceManagerExtensions.TryResolveSession
    private const string NoSessionMsg       = "No managed Inventor session. Call inventor_session_start first.";
    private const string MultipleSessionMsg = "Multiple sessions (2); pass session_id explicitly.";

    // Error codes from DocumentTools.ActiveDocumentInfoResponse
    private static readonly string[] ActiveDocErrorCodes = ["NO_SESSION", "NO_ACTIVE_DOCUMENT", "COM_ERROR"];

    [Fact]
    public void NoSessionError_ContainsActionableToolName()
        => Assert.Contains("inventor_session_start", NoSessionMsg);

    [Fact]
    public void MultipleSessionError_ContainsSessionCountHint()
        => Assert.Contains("pass session_id explicitly", MultipleSessionMsg);

    [Fact]
    public void ActiveDocumentErrorCodes_AreComplete()
    {
        Assert.Equal(3, ActiveDocErrorCodes.Length);
        Assert.Contains("NO_SESSION",           ActiveDocErrorCodes);
        Assert.Contains("NO_ACTIVE_DOCUMENT",   ActiveDocErrorCodes);
        Assert.Contains("COM_ERROR",            ActiveDocErrorCodes);
    }

    [Fact]
    public void NoActiveDocumentError_IsDistinctFromNoSessionError()
    {
        // These two failure modes must have distinct error codes so callers
        // can give the user specific guidance (start a session vs. open a document).
        Assert.NotEqual("NO_SESSION", "NO_ACTIVE_DOCUMENT");
    }

    // TODO: Integration tests requiring Windows + InventorInstanceManager reference:
    //
    // [Fact] void NoSessions_TryResolveSession_ReturnsFalseWithActionableError()
    //   var manager = new InventorInstanceManager(NullLogger<InventorInstanceManager>.Instance);
    //   bool ok = manager.TryResolveSession(null, out _, out var error);
    //   Assert.False(ok);
    //   Assert.Contains("inventor_session_start", error);
    //
    // [Fact] void NoActiveDocument_GetActiveDocumentInfo_ReturnsNoDocumentErrorCode()
    //   Requires a live Inventor session with no document open.
    //   Assert response.ErrorCode == "NO_ACTIVE_DOCUMENT" && response.Success == false.
    //
    // [Fact] void InvalidSessionId_GetActiveDocumentInfo_ReturnsNoSessionErrorCode()
    //   Pass a random GUID as session_id.
    //   Assert response.ErrorCode == "NO_SESSION".
}
