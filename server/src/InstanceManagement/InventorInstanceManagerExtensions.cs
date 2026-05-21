namespace Inventor.Mcp.Server.InstanceManagement;

/// <summary>
/// Convenience helpers for MCP tools that need to resolve a session_id input
/// (which may be empty / null / malformed) to a concrete <see cref="Guid"/>.
/// Centralizes the error-text the user sees when the resolution fails so
/// every tool reports the same messages.
/// </summary>
public static class InventorInstanceManagerExtensions
{
    /// <summary>
    /// Resolve an MCP-supplied session_id to a concrete session GUID.
    /// <para>
    /// Behavior:
    /// <list type="bullet">
    ///   <item><description>Non-empty input → parse as GUID; reject malformed.</description></item>
    ///   <item><description>Empty input → fall back to the single managed session, if exactly one exists.</description></item>
    ///   <item><description>Empty input + 0 or &gt;1 sessions → error with a clear next-step.</description></item>
    /// </list>
    /// </para>
    /// </summary>
    public static bool TryResolveSession(
        this InventorInstanceManager manager,
        string? sessionIdInput,
        out Guid sessionId,
        out string? error)
    {
        if (!string.IsNullOrEmpty(sessionIdInput))
        {
            if (!Guid.TryParse(sessionIdInput, out sessionId))
            {
                error = $"'{sessionIdInput}' is not a valid session GUID.";
                return false;
            }
            error = null;
            return true;
        }

        var defaultSession = manager.ResolveDefaultSession();
        if (defaultSession is null)
        {
            error = manager.Count == 0
                ? "No managed Inventor session. Call inventor_session_start first."
                : $"Multiple sessions ({manager.Count}); pass session_id explicitly.";
            sessionId = Guid.Empty;
            return false;
        }
        sessionId = defaultSession.Value;
        error = null;
        return true;
    }
}
