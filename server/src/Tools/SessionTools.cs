using System.ComponentModel;
using Inventor.Mcp.Server.Detection;
using Inventor.Mcp.Server.InstanceManagement;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Server;

namespace Inventor.Mcp.Server.Tools;

/// <summary>
/// Session-lifecycle MCP tools: list installed Inventor versions, start a
/// new managed instance, list / terminate active sessions, adopt a running
/// Inventor process.
/// </summary>
[McpServerToolType]
public sealed class SessionTools
{
    private readonly InventorInstanceManager _manager;
    private readonly ILogger<SessionTools> _log;

    public SessionTools(InventorInstanceManager manager, ILogger<SessionTools> log)
    {
        _manager = manager;
        _log = log;
    }

    // ---------------------------------------------------------------------
    //  Discovery — what Inventor versions are installed?
    // ---------------------------------------------------------------------

    [McpServerTool(Name = "inventor_versions_list")]
    [Description(
        "List every Autodesk Inventor version installed on this machine, " +
        "newest first. Use this when the user has multiple Inventor years " +
        "installed and you need to pick one before calling inventor_session_start.")]
    public IReadOnlyList<InventorInstall> ListInstalledVersions()
    {
        return InventorInstallations.ListInstalled();
    }

    // ---------------------------------------------------------------------
    //  Session lifecycle
    // ---------------------------------------------------------------------

    [McpServerTool(Name = "inventor_session_start")]
    [Description(
        "Start a new managed Inventor instance. Returns a session_id (GUID) " +
        "that every other Inventor-touching tool uses to disambiguate which " +
        "instance to act on. " +
        "If 'year_or_version' is omitted: uses the newest installed Inventor " +
        "when only one is installed, otherwise returns an error listing the " +
        "available versions so the user can pick. " +
        "If 'visible' is false, Inventor runs hidden — useful for batch automation.")]
    public StartSessionResponse StartSession(
        [Description("Inventor year (e.g. '2025') or registry version (e.g. '26.0'). Omit to use the newest installed.")]
        string? year_or_version = null,
        [Description("If true (default), Inventor's main window is visible. Set false for headless batch work.")]
        bool visible = true,
        [Description("Seconds to wait for Inventor's COM surface to come up. Default 60.")]
        int startup_timeout_seconds = 60)
    {
        var installs = InventorInstallations.ListInstalled();

        if (installs.Count == 0)
        {
            return StartSessionResponse.Failure(
                "No Autodesk Inventor installation detected on this machine. " +
                "Confirm Inventor 2025+ is installed and that HKLM\\SOFTWARE\\Autodesk\\Inventor exists.");
        }

        if (string.IsNullOrWhiteSpace(year_or_version) && installs.Count > 1)
        {
            return StartSessionResponse.Ambiguous(
                "Multiple Inventor versions are installed. Re-call with 'year_or_version' set.",
                installs);
        }

        var chosen = InventorInstallations.Find(installs, year_or_version);
        if (chosen is null)
        {
            return StartSessionResponse.Failure(
                $"No Inventor install matches '{year_or_version}'. Use inventor_versions_list to see installed years.");
        }

        var result = _manager.Start(chosen, visible, TimeSpan.FromSeconds(startup_timeout_seconds));
        if (!result.Success)
            return StartSessionResponse.Failure(result.Error ?? "Unknown start error");

        return StartSessionResponse.Ok(result, chosen);
    }

    [McpServerTool(Name = "inventor_session_adopt")]
    [Description(
        "Adopt a running Inventor process that this MCP server didn't start " +
        "(e.g. one the user launched manually). Returns a session_id you can " +
        "use in other tools. Note: adopted sessions skip ROT registration — " +
        "you can drive them but you don't own their lifecycle.")]
    public StartSessionResponse AdoptSession(
        [Description("Process ID of a running Inventor.exe.")]
        int process_id)
    {
        var result = _manager.Adopt(process_id);
        if (!result.Success)
            return StartSessionResponse.Failure(result.Error ?? "Unknown adopt error");
        return StartSessionResponse.Ok(result, install: null);
    }

    [McpServerTool(Name = "inventor_session_list")]
    [Description("List every Inventor session currently managed by this MCP server.")]
    public IReadOnlyList<InventorInstanceManager.InstanceInfo> ListSessions() => _manager.List();

    [McpServerTool(Name = "inventor_session_terminate")]
    [Description(
        "Terminate a managed Inventor session: revoke its ROT registration, " +
        "release the COM object, and close (or kill) the underlying process.")]
    public TerminateResponse TerminateSession(
        [Description("Session GUID returned by inventor_session_start.")]
        string session_id,
        [Description("If true, force-kill the process instead of asking it to close gracefully.")]
        bool force_kill = false)
    {
        if (!Guid.TryParse(session_id, out var guid))
            return new TerminateResponse(false, $"'{session_id}' is not a valid session GUID.");

        var ok = _manager.Terminate(guid, force_kill);
        return new TerminateResponse(ok, ok ? null : $"No managed session with id {guid}.");
    }

    // ---------------------------------------------------------------------
    //  Response DTOs (MCP serializes these to JSON automatically)
    // ---------------------------------------------------------------------

    public sealed record StartSessionResponse(
        bool                   Success,
        Guid?                  SessionId,
        int?                   ProcessId,
        string?                YearVersion,
        string?                Error,
        IReadOnlyList<InventorInstall>? AvailableVersions)
    {
        public static StartSessionResponse Ok(
            InventorInstanceManager.StartResult r, InventorInstall? install)
            => new(true, r.SessionId, r.ProcessId, install?.YearVersion ?? r.YearVersion, null, null);

        public static StartSessionResponse Failure(string error)
            => new(false, null, null, null, error, null);

        public static StartSessionResponse Ambiguous(string error,
            IReadOnlyList<InventorInstall> availableVersions)
            => new(false, null, null, null, error, availableVersions);
    }

    public sealed record TerminateResponse(bool Success, string? Error);
}
