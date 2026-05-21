using Microsoft.Win32;

namespace Inventor.Mcp.Server.Detection;

/// <summary>
/// A single Inventor install found on the machine.
/// </summary>
public sealed record InventorInstall(
    string RegistryVersion,   // e.g. "26.0"
    string YearVersion,       // e.g. "2025"
    string ProductVersion,    // e.g. "26.0.21000.0000"
    string InstallPath);      // e.g. "C:\Program Files\Autodesk\Inventor 2025\Bin\Inventor.exe"

/// <summary>
/// Discovers Inventor installations from the Windows registry.
/// </summary>
/// <remarks>
/// Adapted (and extended) from Inventor.Instance.Manager's
/// SystemUtilities/Detection/InstallationDetection.cs. The original code returned
/// the "Current Version" (the install Autodesk marks active). This version
/// enumerates ALL installs under HKLM\SOFTWARE\Autodesk\Inventor so callers
/// can pick a specific year when multiple Inventors are installed side-by-side.
///
/// Registry layout we rely on:
///
///   HKLM\SOFTWARE\Autodesk\Inventor
///     ├─ Current Version
///     │    RegistryVersion = "26.0"
///     │    Executable      = "...\Inventor.exe"
///     ├─ 26.0
///     │    ProductVersion  = "26.0.21000.0000"
///     │    Executable      = "...\Inventor.exe"
///     ├─ 25.0
///     │    ...
///     └─ 24.0
///          ...
/// </remarks>
public static class InventorInstallations
{
    /// <summary>
    /// Stable map from Inventor's internal "RegistryVersion" (semantic major+minor)
    /// to the marketed Year version. Update when Autodesk ships a new year.
    /// </summary>
    private static readonly Dictionary<string, string> YearByRegistryVersion = new()
    {
        ["27.0"] = "2026",
        ["26.0"] = "2025",
        ["25.0"] = "2024",
        ["24.0"] = "2023",
        ["23.0"] = "2022",
        ["22.0"] = "2021",
    };

    private const string AutodeskInventorRoot = @"SOFTWARE\Autodesk\Inventor";

    /// <summary>
    /// Returns every Inventor install registered under HKLM\SOFTWARE\Autodesk\Inventor.
    /// Sorted with the highest-version (newest) install first.
    /// </summary>
    public static IReadOnlyList<InventorInstall> ListInstalled()
    {
        var results = new List<InventorInstall>();

        using var root = Registry.LocalMachine.OpenSubKey(AutodeskInventorRoot);
        if (root is null)
            return results;

        foreach (var subkeyName in root.GetSubKeyNames())
        {
            // Skip the "Current Version" pointer and any non-version subkeys
            if (!LooksLikeRegistryVersion(subkeyName))
                continue;

            using var versionKey = root.OpenSubKey(subkeyName);
            if (versionKey is null) continue;

            var productVersion = versionKey.GetValue("ProductVersion") as string ?? "";
            var executable = versionKey.GetValue("Executable") as string ?? "";

            // Skip half-installed entries — we need at least a real executable path
            if (string.IsNullOrWhiteSpace(executable))
                continue;

            results.Add(new InventorInstall(
                RegistryVersion: subkeyName,
                YearVersion: YearByRegistryVersion.TryGetValue(subkeyName, out var y) ? y : "",
                ProductVersion: productVersion,
                InstallPath: executable));
        }

        // Descending so callers default to the newest install
        results.Sort((a, b) => CompareRegistryVersionDesc(a.RegistryVersion, b.RegistryVersion));
        return results;
    }

    /// <summary>
    /// Picks an install by year (e.g. "2025") or registry version (e.g. "26.0").
    /// Returns null if no match.
    /// </summary>
    public static InventorInstall? Find(IReadOnlyList<InventorInstall> installs, string? yearOrRegistryVersion)
    {
        if (installs.Count == 0)
            return null;
        if (string.IsNullOrWhiteSpace(yearOrRegistryVersion))
            return installs[0]; // newest

        return installs.FirstOrDefault(i =>
            string.Equals(i.YearVersion,       yearOrRegistryVersion, StringComparison.OrdinalIgnoreCase) ||
            string.Equals(i.RegistryVersion,   yearOrRegistryVersion, StringComparison.OrdinalIgnoreCase));
    }

    private static bool LooksLikeRegistryVersion(string name)
    {
        // Match "26.0", "27.0", etc. — semantic version with at least one dot.
        if (string.IsNullOrEmpty(name) || !char.IsDigit(name[0])) return false;
        var dotIdx = name.IndexOf('.');
        if (dotIdx <= 0) return false;
        return name[(dotIdx + 1)..].All(c => char.IsDigit(c) || c == '.');
    }

    private static int CompareRegistryVersionDesc(string a, string b)
    {
        if (Version.TryParse(a, out var va) && Version.TryParse(b, out var vb))
            return vb.CompareTo(va);
        return string.CompareOrdinal(b, a);
    }
}
