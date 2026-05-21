# Build & package

How to build the MCP server and produce the `.plugin` distribution zip.

---

## 1. Prerequisites (Windows dev machine)

- Windows 10 / 11 x64
- .NET 8 SDK (`dotnet --list-sdks` shows `8.0.x`)
- Autodesk Inventor 2025+ installed (provides `C:\Program Files\Autodesk\Inventor 2025\Bin\Public Assemblies\Autodesk.Inventor.Interop.dll`)
- PowerShell 5.1+ or 7+
- Visual Studio 2026 (optional — `dotnet` CLI is sufficient; VS gives you the IDE for editing/debugging)

---

## 2. Build pipeline

```mermaid
flowchart TB
    start([build.ps1])
    clean{-Clean<br/>switch?}
    wipeArtifacts[Remove bin/, obj/, dist/]
    locateSdk[Locate Inventor SDK<br/>via -InventorSdkDir<br/>or default install path]
    sdkExists{Autodesk.Inventor.Interop.dll<br/>present?}
    refReal[Reference real interop]
    refStub[Reference stubs/InventorInteropStub.cs<br/>HasInventorInterop=false]
    restore[dotnet restore]
    publish[dotnet publish<br/>-c Release<br/>-r win-x64<br/>--self-contained true<br/>-p:PublishSingleFile=true]
    output[server/dist/Inventor.Mcp.Server.exe<br/>~70 MB self-contained]
    verify[Smoke test: exe boots,<br/>advertises tools, exits on stdin EOF]
    done([Build complete])

    pack{Want a .plugin?}
    copyTree[Copy autodesk-inventor/<br/>to scratch dir]
    excludeArtifacts[Delete bin/, obj/, .vs/,<br/>__pycache__/, .git/<br/>from scratch dir]
    compress[Compress-Archive<br/>-> autodesk-inventor.plugin]
    pluginDone([Plugin distributable ready])

    start --> clean
    clean -- yes --> wipeArtifacts --> locateSdk
    clean -- no --> locateSdk
    locateSdk --> sdkExists
    sdkExists -- yes --> refReal --> restore
    sdkExists -- no --> refStub --> restore
    restore --> publish --> output --> verify --> done
    done --> pack
    pack -- yes --> copyTree --> excludeArtifacts --> compress --> pluginDone
    pack -- no --> pluginDone
```

---

## 3. Build steps

```powershell
cd <plugin root>\server
.\build.ps1
```

Produces `server\dist\Inventor.Mcp.Server.exe` (~70 MB, self-contained, no .NET runtime required on the user's machine).

### Switches

| Switch | Effect |
|---|---|
| `-Clean` | Wipe `bin\`, `obj\`, `dist\` before building |
| `-InventorSdkDir "C:\Program Files\Autodesk\Inventor 2026"` | Target a different Inventor year's interop DLL |
| `-Configuration Debug` | Debug build (not for distribution) |

### Stub fallback

If `Autodesk.Inventor.Interop.dll` is missing under `-InventorSdkDir`, the csproj falls back to `server\stubs\InventorInteropStub.cs`. The resulting exe **links** but throws `PlatformNotSupportedException` at runtime for every Inventor call. Useful for CI / Linux compile-check; useless for real Inventor work.

The csproj prints `HasInventorInterop=true` or `false` during build so you can verify which path was taken.

---

## 4. Verification

```powershell
# Confirm the exe was produced
Get-Item server\dist\Inventor.Mcp.Server.exe | Format-List FullName, Length, LastWriteTime

# Quick smoke test — the server should start, advertise tools, then exit on stdin EOF
server\dist\Inventor.Mcp.Server.exe < $null
```

A full MCP integration smoke test belongs inside Claude Code (`/mcp list` once the plugin is installed) — see [ROADMAP.md](ROADMAP.md) for the per-tool validation matrix.

---

## 5. Packaging the `.plugin`

A Cowork `.plugin` is a `.zip` of the plugin folder. Build it with the standard exclusions:

```powershell
# From the parent of autodesk-inventor/
$src     = "$PSScriptRoot\autodesk-inventor"
$scratch = "$env:TEMP\autodesk-inventor-pkg"

# Copy to scratch, then strip artifacts that shouldn't ship
if (Test-Path $scratch) { Remove-Item $scratch -Recurse -Force }
Copy-Item $src $scratch -Recurse
Get-ChildItem $scratch -Recurse -Force -Directory |
    Where-Object { $_.Name -in 'bin','obj','.vs','__pycache__','.git' } |
    Remove-Item -Recurse -Force

Compress-Archive -Path "$scratch\*" -DestinationPath "autodesk-inventor.plugin" -Force
Remove-Item $scratch -Recurse -Force
```

### What MUST NOT be in the `.plugin` zip

| Path | Why |
|---|---|
| `server\src\bin\` | Build output, regenerated |
| `server\src\obj\` | Intermediate build files |
| `server\src\.vs\` | Visual Studio IDE state |
| `__pycache__\` | Python bytecode caches |
| `.git\` | Git metadata (if the plugin folder is under git) |

### What MUST be in the zip

| Path | Why |
|---|---|
| `server\dist\Inventor.Mcp.Server.exe` | The whole point — the MCP server users will run |
| `server\dist\README.md` | Explains why the exe lives there |
| Every other file the working tree | All skills, configs, manifests |

The exe is ~70 MB and links against Autodesk's `Autodesk.Inventor.Interop.dll`, which Autodesk's redistribution license generally restricts — **builders must rebuild from source on a machine with Inventor installed**. We do not redistribute prebuilt exes from this repo. Build time on a modern machine is under 10 seconds.

---

## 6. CI considerations

Today there is no CI. The local stub-compile path (§3 fallback) is the testable bit on a Linux runner — see ROADMAP §2 for the GitHub Actions workflow proposal.

For now: contributors who don't have Inventor installed can still verify the codebase compiles by running:

```powershell
cd server
dotnet build src/Inventor.Mcp.Server.csproj -c Release
```

With no Inventor SDK present, the stub is referenced and the build succeeds. The resulting exe is throwaway but the compile-check is real.
