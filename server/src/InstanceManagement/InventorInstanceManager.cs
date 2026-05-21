using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using Inventor.Mcp.Server.Detection;
using Inventor.Mcp.Server.WindowsInterop;
using Microsoft.Extensions.Logging;
using InvApplication = Inventor.Application;
using SysFile      = System.IO.File;
using SysPath      = System.IO.Path;
using SysDirectory = System.IO.Directory;


namespace Inventor.Mcp.Server.InstanceManagement;

/// <summary>
/// Manages a fleet of Inventor processes started by the MCP server, keyed by
/// session GUID. Every Inventor-touching tool resolves its Application COM
/// reference through this manager — we deliberately never call
/// Marshal.GetActiveObject, which has no way to distinguish multiple Inventor
/// instances and gives the caller whichever one is at the top of the ROT.
/// </summary>
/// <remarks>
/// <para>
/// Slimmed adaptation of Inventor.Instance.Manager's SessionService/SessionSvc.cs.
/// What's preserved: session-as-GUID identity, the SessionWithApp wrapper, the
/// 3-tier COM lookup (HWND → custom moniker → ROT enumeration), ROT
/// registration on create + revoke on terminate, ReleaseComObject on teardown.
/// </para>
/// <para>
/// What's dropped: job slot accounting, project file management as part of
/// session creation, parameter file handling, the Web API and Console
/// controllers. Those are job-orchestration concerns and the MCP doesn't need
/// them — each MCP tool is a single RPC call.
/// </para>
/// </remarks>
public sealed class InventorInstanceManager : IDisposable
{
    private readonly ILogger<InventorInstanceManager> _log;
    private readonly ConcurrentDictionary<Guid, ManagedInstance> _sessions = new();

    public InventorInstanceManager(ILogger<InventorInstanceManager> log)
    {
        _log = log;
    }

    // ---------------------------------------------------------------------
    //  Public DTO surface (what MCP tools expose to clients)
    // ---------------------------------------------------------------------

    public sealed record InstanceInfo(
        Guid     SessionId,
        int      ProcessId,
        string   YearVersion,
        string   RegistryVersion,
        string   InstallPath,
        DateTime StartedAtUtc,
        bool     IsVisible);

    public sealed record StartResult(
        bool          Success,
        Guid          SessionId,
        int           ProcessId,
        string?       YearVersion,
        string?       Error);

    // ---------------------------------------------------------------------
    //  Session lifecycle
    // ---------------------------------------------------------------------

    /// <summary>
    /// Starts a new Inventor instance from the chosen install and registers
    /// it in our session table. The Application COM object is retrieved via
    /// the 3-tier lookup chain after the process spins up.
    /// </summary>
    /// <param name="install">Which Inventor version to launch.</param>
    /// <param name="visible">If false, Inventor runs hidden (good for batch).</param>
    /// <param name="startupTimeout">How long to wait for the COM surface to come up.</param>
    public StartResult Start(InventorInstall install, bool visible = true, TimeSpan? startupTimeout = null)
    {
        var timeout = startupTimeout ?? TimeSpan.FromSeconds(60);
        var sessionId = Guid.NewGuid();

        try
        {
            _log.LogInformation("Starting Inventor {Year} ({Path}) for session {SessionId}",
                install.YearVersion, install.InstallPath, sessionId);

            // We launch Inventor.exe directly rather than going through COM
            // CoCreateInstance — direct launch lets us hold the Process handle
            // (for clean termination, process-level health checks, and PID-based
            // ROT moniker construction).
            var psi = new ProcessStartInfo(install.InstallPath)
            {
                UseShellExecute = false,
                CreateNoWindow = !visible,
                WindowStyle = visible ? ProcessWindowStyle.Normal : ProcessWindowStyle.Hidden,
            };
            var process = Process.Start(psi);
            if (process is null)
                return new StartResult(false, sessionId, 0, install.YearVersion,
                    "Process.Start returned null — Inventor.exe may not be executable.");

            // Connect to the COM Application surface
            var app = ConnectToApplication(process.Id, timeout);
            if (app is null)
            {
                // Couldn't connect — kill the orphan
                try { if (!process.HasExited) process.Kill(); } catch { /* swallow */ }
                return new StartResult(false, sessionId, process.Id, install.YearVersion,
                    "Inventor process started but COM Application surface never became available within the timeout.");
            }

            // Force visibility match — Inventor sometimes ignores the WindowStyle
            try { app.Visible = visible; } catch { /* non-critical */ }

            // Register in ROT under our custom moniker so other components
            // (debuggers, sibling tools) can find this exact instance.
            var rotCookie = RegisterInRot(app, process.Id);

            var managed = new ManagedInstance
            {
                SessionId    = sessionId,
                Process      = process,
                Application  = app,
                Install      = install,
                StartedAtUtc = DateTime.UtcNow,
                RotCookie    = rotCookie,
                LastVerifiedUtc = DateTime.UtcNow,
            };
            _sessions[sessionId] = managed;

            _log.LogInformation("Session {SessionId} ready (PID {Pid}, ROT cookie {Cookie})",
                sessionId, process.Id, rotCookie);

            return new StartResult(true, sessionId, process.Id, install.YearVersion, null);
        }
        catch (Exception ex)
        {
            _log.LogError(ex, "Failed to start Inventor for session {SessionId}", sessionId);
            return new StartResult(false, sessionId, 0, install.YearVersion, ex.Message);
        }
    }

    /// <summary>
    /// Adopts an Inventor instance that's already running (e.g. one the user
    /// launched manually). We don't own the process lifecycle in this case —
    /// adopted sessions skip the ROT registration step.
    /// </summary>
    public StartResult Adopt(int processId, TimeSpan? connectTimeout = null)
    {
        var timeout = connectTimeout ?? TimeSpan.FromSeconds(10);
        var sessionId = Guid.NewGuid();
        try
        {
            var process = Process.GetProcessById(processId);
            if (process.HasExited)
                return new StartResult(false, sessionId, processId, null,
                    $"Process {processId} has already exited.");

            var app = ConnectToApplication(processId, timeout);
            if (app is null)
                return new StartResult(false, sessionId, processId, null,
                    $"Couldn't reach the COM surface of Inventor PID {processId}.");

            // Figure out which install this PID belongs to (for accurate reporting)
            var installs = InventorInstallations.ListInstalled();
            var install = installs.FirstOrDefault(i =>
                process.MainModule?.FileName?.StartsWith(
                    SysPath.GetDirectoryName(i.InstallPath) ?? "", StringComparison.OrdinalIgnoreCase) == true)
                ?? new InventorInstall("", "", "", process.MainModule?.FileName ?? "");

            var managed = new ManagedInstance
            {
                SessionId       = sessionId,
                Process         = process,
                Application     = app,
                Install         = install,
                StartedAtUtc    = process.StartTime.ToUniversalTime(),
                RotCookie       = 0,   // we didn't register; we don't revoke
                LastVerifiedUtc = DateTime.UtcNow,
            };
            _sessions[sessionId] = managed;

            return new StartResult(true, sessionId, processId, install.YearVersion, null);
        }
        catch (Exception ex)
        {
            return new StartResult(false, sessionId, processId, null, ex.Message);
        }
    }

    /// <summary>
    /// Cleanly close a session: revoke ROT registration, release the COM
    /// object, optionally force-kill the Inventor process.
    /// </summary>
    public bool Terminate(Guid sessionId, bool forceKill = false)
    {
        if (!_sessions.TryRemove(sessionId, out var managed))
            return false;

        // Revoke ROT entry
        if (managed.RotCookie != 0)
        {
            try
            {
                if (WindowsApi.GetRunningObjectTable(0, out var rot) == 0)
                    rot.Revoke(managed.RotCookie);
            }
            catch (Exception ex)
            {
                _log.LogWarning(ex, "Revoke ROT failed for session {SessionId}", sessionId);
            }
        }

        // Release the COM object
        if (managed.Application is not null)
        {
            try { Marshal.ReleaseComObject(managed.Application); }
            catch (Exception ex) { _log.LogWarning(ex, "ReleaseComObject failed for session {SessionId}", sessionId); }
        }

        // Terminate / close the process
        try
        {
            if (managed.Process is { HasExited: false } proc)
            {
                if (forceKill) proc.Kill();
                else           proc.CloseMainWindow();
            }
        }
        catch (Exception ex)
        {
            _log.LogWarning(ex, "Terminate process for session {SessionId} had a problem", sessionId);
        }

        return true;
    }

    /// <summary>
    /// Resolves the COM Application reference for a session. Health-checks
    /// the cached reference first; if the check fails, attempts a fresh
    /// connection before giving up.
    /// </summary>
    public InvApplication? GetApplication(Guid sessionId)
    {
        if (!_sessions.TryGetValue(sessionId, out var managed))
            return null;

        if (VerifyHealth(managed))
            return managed.Application;

        // Stale — try to reconnect
        _log.LogWarning("Session {SessionId} COM ref failed health check, reconnecting", sessionId);
        var fresh = ConnectToApplication(managed.Process!.Id, TimeSpan.FromSeconds(5));
        if (fresh is not null)
        {
            managed.Application = fresh;
            managed.LastVerifiedUtc = DateTime.UtcNow;
            return fresh;
        }

        return null;
    }

    /// <summary>
    /// Returns all currently-managed sessions as a flat list.
    /// </summary>
    public IReadOnlyList<InstanceInfo> List()
    {
        return _sessions.Values
            .Select(m => new InstanceInfo(
                m.SessionId,
                m.Process?.Id ?? 0,
                m.Install.YearVersion,
                m.Install.RegistryVersion,
                m.Install.InstallPath,
                m.StartedAtUtc,
                TryReadVisibility(m.Application)))
            .ToList();
    }

    /// <summary>
    /// Convenience for tools: when caller omits session_id, fall back to the
    /// single managed session. Returns null when ambiguous (0 or >1 sessions)
    /// so the caller can produce a clear error.
    /// </summary>
    public Guid? ResolveDefaultSession()
    {
        if (_sessions.Count == 1)
            return _sessions.Keys.First();
        return null;
    }

    public int Count => _sessions.Count;

    public void Dispose()
    {
        foreach (var sessionId in _sessions.Keys.ToList())
            Terminate(sessionId, forceKill: false);
    }

    // ---------------------------------------------------------------------
    //  Internals — the 3-tier COM lookup chain
    // ---------------------------------------------------------------------

    private InvApplication? ConnectToApplication(int processId, TimeSpan timeout)
    {
        var deadline = DateTime.UtcNow + timeout;
        var attempt = 0;

        while (DateTime.UtcNow < deadline)
        {
            attempt++;

            // Cheap guard — if the process is already gone, no point asking
            // any of the three lookup strategies.
            try
            {
                if (Process.GetProcessById(processId).HasExited)
                {
                    _log.LogWarning("Process {Pid} exited during startup wait", processId);
                    return null;
                }
            }
            catch (ArgumentException)
            {
                _log.LogWarning("Process {Pid} no longer exists", processId);
                return null;
            }

            // 1. HWND-based lookup — most reliable when the window is up.
            var app = LookupViaHwnd(processId);
            if (app is not null)
            {
                _log.LogDebug("Connected to PID {Pid} via HWND on attempt {N}", processId, attempt);
                return app;
            }

            // 2. Custom moniker — works if we already started this instance
            //    AND it's been running long enough for OUR ROT entry to be
            //    visible. (Won't help during cold-start; useful for reconnect.)
            app = LookupViaCustomMoniker(processId);
            if (app is not null)
            {
                _log.LogDebug("Connected to PID {Pid} via custom moniker on attempt {N}", processId, attempt);
                return app;
            }

            // 3. ROT enumeration — last resort. Finds Inventor.Application.X
            //    monikers Inventor itself publishes, scoped by matching PID.
            app = LookupViaRotEnumeration(processId);
            if (app is not null)
            {
                _log.LogDebug("Connected to PID {Pid} via ROT enumeration on attempt {N}", processId, attempt);
                return app;
            }

            // Back off — increase delay each attempt to avoid hammering during cold start
            Thread.Sleep(Math.Min(1000 * attempt, 5000));
        }

        _log.LogError("Gave up connecting to Inventor PID {Pid} after {Timeout}s", processId, timeout.TotalSeconds);
        return null;
    }

    private InvApplication? LookupViaHwnd(int processId)
    {
        var hwnd = FindMainInventorWindow(processId);
        if (hwnd == IntPtr.Zero) return null;

        try
        {
            var iid = WindowsApi.IidIDispatch;
            var hr = WindowsApi.AccessibleObjectFromWindow(
                hwnd, WindowsApi.ObjidNativeom, ref iid, out var obj);
            if (hr != 0 || obj is null) return null;

            var app = obj as InvApplication;
            return app is not null && VerifyApplication(app) ? app : null;
        }
        catch (Exception ex)
        {
            _log.LogTrace(ex, "HWND lookup failed for PID {Pid}", processId);
            return null;
        }
    }

    private InvApplication? LookupViaCustomMoniker(int processId)
    {
        var monikerName = $"Inventor.Application.{processId}";
        try
        {
            if (WindowsApi.GetRunningObjectTable(0, out var rot) != 0) return null;
            if (WindowsApi.CreateItemMoniker("!", monikerName, out var moniker) != 0) return null;

            var hr = rot.GetObject(moniker, out var obj);
            if (hr != 0 || obj is null) return null;

            var app = obj as InvApplication;
            return app is not null && VerifyApplication(app) ? app : null;
        }
        catch (Exception ex)
        {
            _log.LogTrace(ex, "Custom moniker lookup failed for {Moniker}", monikerName);
            return null;
        }
    }

    private InvApplication? LookupViaRotEnumeration(int processId)
    {
        try
        {
            if (WindowsApi.GetRunningObjectTable(0, out var rot) != 0) return null;
            if (WindowsApi.CreateBindCtx(0, out var bindCtx) != 0) return null;

            rot.EnumRunning(out var enumMoniker);
            var monikers = new IMoniker[1];
            while (enumMoniker.Next(1, monikers, IntPtr.Zero) == 0)
            {
                monikers[0].GetDisplayName(bindCtx, null!, out var displayName);
                if (string.IsNullOrEmpty(displayName)) continue;
                if (!displayName.Contains("Inventor.Application", StringComparison.OrdinalIgnoreCase))
                    continue;

                if (rot.GetObject(monikers[0], out var obj) != 0 || obj is null) continue;
                if (obj is not InvApplication app) continue;

                // Confirm this app belongs to OUR target PID by reading its HWND
                try
                {
                    var hwnd = (IntPtr)app.MainFrameHWND;
                    WindowsApi.GetWindowThreadProcessId(hwnd, out var pid);
                    if (pid == processId && VerifyApplication(app))
                        return app;
                }
                catch { /* try next moniker */ }
            }
        }
        catch (Exception ex)
        {
            _log.LogTrace(ex, "ROT enumeration failed for PID {Pid}", processId);
        }
        return null;
    }

    private int RegisterInRot(InvApplication app, int processId)
    {
        var monikerName = $"Inventor.Application.{processId}";
        try
        {
            if (WindowsApi.GetRunningObjectTable(0, out var rot) != 0) return 0;
            if (WindowsApi.CreateItemMoniker("!", monikerName, out var moniker) != 0) return 0;

            // IRunningObjectTable.Register in .NET ComTypes returns the
            // registration cookie directly. COM HRESULT failures surface
            // as exceptions, caught by the outer try/catch.
            return rot.Register(WindowsApi.RotflagsRegistrationKeepsAlive, app, moniker);
        }
        catch (Exception ex)
        {
            _log.LogWarning(ex, "Failed to register Inventor PID {Pid} in ROT", processId);
            return 0;
        }
    }

    // ---------------------------------------------------------------------
    //  HWND helpers
    // ---------------------------------------------------------------------

    private static IntPtr FindMainInventorWindow(int processId)
    {
        var found = IntPtr.Zero;
        WindowsApi.EnumWindows((hWnd, _) =>
        {
            WindowsApi.GetWindowThreadProcessId(hWnd, out var pid);
            if (pid != processId) return true;
            if (!WindowsApi.IsWindowVisible(hWnd)) return true;

            var className = GetWindowClassName(hWnd);
            // Inventor's main frame window class name historically has been
            // "AfxFrameOrView" + a suffix. Match defensively on both common patterns.
            if (className.Contains("Inventor", StringComparison.OrdinalIgnoreCase) ||
                className.Contains("AfxFrameOrView", StringComparison.OrdinalIgnoreCase))
            {
                found = hWnd;
                return false; // stop
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }

    private static string GetWindowClassName(IntPtr hwnd)
    {
        // GetClassNameW writes up to nMaxCount-1 chars + a null terminator
        // and returns the count of non-null chars actually written.
        const int Capacity = 256;
        var buffer = new char[Capacity];
        var written = WindowsApi.GetClassName(hwnd, buffer, Capacity);
        return written > 0 ? new string(buffer, 0, written) : string.Empty;
    }

    // ---------------------------------------------------------------------
    //  Health checks
    // ---------------------------------------------------------------------

    private bool VerifyHealth(ManagedInstance m)
    {
        if (m.Application is null || m.Process is null) return false;
        if (m.Process.HasExited) return false;

        // Avoid health-checking too often — the COM round-trip isn't free
        if (DateTime.UtcNow - m.LastVerifiedUtc < TimeSpan.FromSeconds(2))
            return true;

        var ok = VerifyApplication(m.Application);
        if (ok) m.LastVerifiedUtc = DateTime.UtcNow;
        return ok;
    }

    /// <summary>
    /// Touches a small handful of cheap properties to confirm the COM ref is
    /// still alive. If any throw (RPC_E_DISCONNECTED, RCW disconnected, etc.)
    /// the caller knows to drop and reconnect.
    /// </summary>
    private static bool VerifyApplication(InvApplication app)
    {
        try
        {
            _ = app.SoftwareVersion;
            _ = app.MainFrameHWND;
            return true;
        }
        catch
        {
            return false;
        }
    }

    private static bool TryReadVisibility(InvApplication? app)
    {
        try { return app?.Visible == true; }
        catch { return false; }
    }

    // ---------------------------------------------------------------------
    //  Internal record
    // ---------------------------------------------------------------------

    private sealed class ManagedInstance
    {
        public Guid             SessionId       { get; init; }
        public Process?         Process         { get; init; }
        public InvApplication?  Application     { get; set; }
        public InventorInstall  Install         { get; init; } = null!;
        public DateTime         StartedAtUtc    { get; init; }
        public int              RotCookie       { get; init; }
        public DateTime         LastVerifiedUtc { get; set; }
    }
}
