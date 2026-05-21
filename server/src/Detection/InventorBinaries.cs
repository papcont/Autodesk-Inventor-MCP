using SysFile      = System.IO.File;
using SysPath      = System.IO.Path;
using SysDirectory = System.IO.Directory;

namespace Inventor.Mcp.Server.Detection;

/// <summary>
/// Resolves sibling-binary paths inside an Inventor install's <c>Bin</c>
/// directory. All of <c>InvRO.exe</c>, <c>DTCPexe.exe</c>, <c>Ipj.exe</c>,
/// <c>TaskScheduler.exe</c>, <c>InventorReset.exe</c>, <c>AddInMgr.exe</c>
/// live next to <c>Inventor.exe</c> — this helper centralizes the
/// SysPath.Combine to keep the tool classes terse.
/// </summary>
public static class InventorBinaries
{
    /// <summary>The Inventor.exe path's containing folder — i.e. <c>{install}\Bin</c>.</summary>
    public static string BinDirectory(InventorInstall install) =>
        SysPath.GetDirectoryName(install.InstallPath)
            ?? throw new InvalidOperationException(
                $"Inventor install path '{install.InstallPath}' has no parent directory.");

    /// <summary>Absolute path to a named binary in the install's <c>Bin</c> folder.</summary>
    public static string Resolve(InventorInstall install, string binaryFileName) =>
        SysPath.Combine(BinDirectory(install), binaryFileName);

    /// <summary>
    /// Same as <see cref="Resolve"/> but also verifies the file exists, so the
    /// MCP tool can return a precise error rather than letting the shell-out
    /// fail with a generic "command not found".
    /// </summary>
    public static string? ResolveIfExists(InventorInstall install, string binaryFileName)
    {
        var p = Resolve(install, binaryFileName);
        return SysFile.Exists(p) ? p : null;
    }

    /// <summary>
    /// Picks an install for tools that don't need an active Inventor session —
    /// they just need to know which Inventor's Bin folder to reach into. The
    /// version selector follows the same convention as session_start.
    /// </summary>
    /// <returns>Chosen install, or null on no-match.</returns>
    public static InventorInstall? ChooseInstall(string? yearOrVersion, out string? error)
    {
        var installs = InventorInstallations.ListInstalled();
        if (installs.Count == 0)
        {
            error = "No Autodesk Inventor installation detected on this machine.";
            return null;
        }
        var chosen = InventorInstallations.Find(installs, yearOrVersion);
        if (chosen is null)
        {
            error = $"No Inventor install matches '{yearOrVersion}'. " +
                    "Use inventor_versions_list to see installed years.";
            return null;
        }
        error = null;
        return chosen;
    }

    /// <summary>
    /// Standard per-user Inventor settings folder, e.g.
    /// <c>%LOCALAPPDATA%\Autodesk\Inventor 2025</c>.
    /// </summary>
    public static string UserSettingsFolder(InventorInstall install) =>
        SysPath.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Autodesk",
            $"Inventor {install.YearVersion}");

    /// <summary>
    /// Task Scheduler logs folder. Note Autodesk uses the slash-separated
    /// layout here, *not* the spaced-name layout — i.e.
    /// <c>%LOCALAPPDATA%\Autodesk\Inventor\2025\TaskScheduler</c>.
    /// </summary>
    public static string TaskSchedulerLogFolder(InventorInstall install) =>
        SysPath.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Autodesk",
            "Inventor",
            install.YearVersion,
            "TaskScheduler");
}
