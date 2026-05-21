<#
.SYNOPSIS
    Build a self-contained Inventor.Mcp.Server.exe and drop it where the
    plugin's .mcp.json expects it.

.DESCRIPTION
    Wraps `dotnet publish` so the produced exe has zero external runtime
    dependencies (no .NET runtime install required on the user's machine).
    Copies the result into server\dist\Inventor.Mcp.Server.exe — the path
    referenced by ..\.mcp.json.

    Requires:
        - Windows + PowerShell 5.1 or 7+
        - .NET 8 SDK (`dotnet --list-sdks` should show 8.0.x)
        - Autodesk Inventor 2025 installed (provides Autodesk.Inventor.Interop.dll)

    If Inventor isn't installed, the build falls back to the stub assembly
    under server\stubs\InventorInteropStub.cs. The resulting exe LINKS but
    every Inventor call throws PlatformNotSupportedException at runtime —
    useful only for verifying the package shape, not for actual driving of
    Inventor.

.PARAMETER Configuration
    Build configuration. Default Release.

.PARAMETER InventorSdkDir
    Override the Inventor install root used to locate Autodesk.Inventor.Interop.dll.
    Default 'C:\Program Files\Autodesk\Inventor 2025'.

.PARAMETER Clean
    Wipe server\src\bin, server\src\obj, and server\dist before building.

.EXAMPLE
    .\build.ps1
    Builds with default settings.

.EXAMPLE
    .\build.ps1 -Clean
    Clean rebuild from scratch.

.EXAMPLE
    .\build.ps1 -InventorSdkDir "C:\Program Files\Autodesk\Inventor 2026"
    Build against the Inventor 2026 SDK instead of 2025.
#>
[CmdletBinding()]
param(
    [string] $Configuration = 'Release',
    [string] $InventorSdkDir = 'C:\Program Files\Autodesk\Inventor 2025',
    [switch] $Clean
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$srcDir  = Join-Path $here 'src'
$distDir = Join-Path $here 'dist'
$proj    = Join-Path $srcDir 'Inventor.Mcp.Server.csproj'

if (-not (Test-Path $proj)) {
    throw "Project file not found at '$proj'. Are you running this from the plugin's server folder?"
}

# --- dotnet preflight ------------------------------------------------------
try {
    $sdks = & dotnet --list-sdks 2>$null
} catch {
    throw "dotnet CLI not found on PATH. Install the .NET 8 SDK from https://dotnet.microsoft.com/download/dotnet/8.0"
}
$has8 = $sdks | Where-Object { $_ -match '^8\.0\.' }
if (-not $has8) {
    throw "No .NET 8 SDK detected. `dotnet --list-sdks` shows:`n$($sdks -join "`n")"
}

# --- Inventor SDK preflight (warn-only) ------------------------------------
$interop = Join-Path $InventorSdkDir 'Bin\Public Assemblies\Autodesk.Inventor.Interop.dll'
if (Test-Path $interop) {
    Write-Host "  Inventor.Interop: real DLL found at '$interop'" -ForegroundColor Green
} else {
    Write-Warning ("Inventor.Interop NOT found at '$interop'. " +
        "Building against the local STUB - resulting exe will throw " +
        "PlatformNotSupportedException at runtime for every Inventor call. " +
        "Install Inventor 2025+ for a functional build, or pass -InventorSdkDir " +
        "pointing at your install.")
}

# --- Clean -----------------------------------------------------------------
if ($Clean) {
    foreach ($p in @((Join-Path $srcDir 'bin'), (Join-Path $srcDir 'obj'), $distDir)) {
        if (Test-Path $p) {
            Write-Host "  Cleaning $p"
            Remove-Item -LiteralPath $p -Recurse -Force
        }
    }
}

# --- Publish ---------------------------------------------------------------
Write-Host "  dotnet publish -c $Configuration -r win-x64 --self-contained true" -ForegroundColor Cyan
& dotnet publish $proj `
    -c $Configuration `
    -r win-x64 `
    --self-contained true `
    -p:InventorSdkDir="$InventorSdkDir"
if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed with exit code $LASTEXITCODE" }

# --- Copy to dist\ ---------------------------------------------------------
$publishDir = Join-Path $srcDir "bin\$Configuration\net8.0-windows\win-x64\publish"
$producedExe = Join-Path $publishDir 'Inventor.Mcp.Server.exe'
if (-not (Test-Path $producedExe)) {
    throw "Publish completed but '$producedExe' is missing. Inspect $publishDir for clues."
}

New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$destExe = Join-Path $distDir 'Inventor.Mcp.Server.exe'
Copy-Item -LiteralPath $producedExe -Destination $destExe -Force

$size = [int]((Get-Item $destExe).Length / 1MB)
Write-Host ""
Write-Host "  Built $destExe ($size MB)" -ForegroundColor Green
Write-Host "  The plugin's .mcp.json points here via `${CLAUDE_PLUGIN_ROOT}/server/dist/Inventor.Mcp.Server.exe"
