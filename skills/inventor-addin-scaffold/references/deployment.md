# Deployment

How to get the built add-in onto a user's machine and have Inventor load it. Covers manifest placement, COM hosting, signing, and the install paths Inventor scans at startup.

## What Inventor needs at runtime

At startup, Inventor scans a fixed set of directories for `.addin`
manifest files. For each manifest it finds, it:

1. Parses the XML to get the `<Assembly>` path and the `<ClassId>` GUID.
2. Loads the assembly via the COM activation pipeline.
3. Calls `Activate(site, firstTime)` on the type whose `[Guid]` matches.

So a working install needs three things in place:

| File | Where | Why |
|---|---|---|
| `<AddinName>.addin` | One of the scan paths (below) | Inventor's manifest discovery |
| `<AddinName>.dll` | At the path the manifest's `<Assembly>` element points to | The actual add-in code |
| `<AddinName>.comhost.dll` | Same directory as the DLL | COM activation shim — emitted by `EnableComHosting` |

The `.comhost.dll` is the **non-obvious** one. Forgetting to deploy it
is a common mistake — Inventor logs "couldn't load class" with no
further detail. If your add-in installs fine on the dev box but not on
a clean machine, this is the first thing to check.

## Inventor's manifest scan paths

Inventor 2025 looks in these directories, in order:

| Order | Path | Scope |
|---|---|---|
| 1 | `%PROGRAMDATA%\Autodesk\Inventor 2025\Addins\` | Per-machine, year-specific |
| 2 | `%PROGRAMDATA%\Autodesk\Inventor Addins\` | Per-machine, version-agnostic |
| 3 | `%APPDATA%\Autodesk\Inventor 2025\Addins\` | Per-user, year-specific |
| 4 | `%APPDATA%\Autodesk\Inventor Addins\` | Per-user, version-agnostic |

A manifest can also live in a subdirectory under one of the above (e.g.
`%PROGRAMDATA%\Autodesk\Inventor Addins\<AddinName>\<AddinName>.addin`).
Inventor recurses one level.

**Pick exactly one path** for a given deployment. Having the same add-in
manifest in two scan paths registers the add-in twice — Inventor doesn't
error, but you get duplicate ribbon buttons and the second `Activate`
call inherits state from the first.

### When to use per-machine vs per-user

- **Per-machine** (`%PROGRAMDATA%`) for shared workstations, lab machines,
  and any deployment driven by IT. Requires admin rights to install.
- **Per-user** (`%APPDATA%`) for developer machines, single-user
  laptops, and anywhere admin rights aren't available.

The scaffold defaults to per-machine because production deployment is
the common case. Override with `--scope per-user` for dev workflows.

## How the `<Assembly>` path is resolved

Inventor resolves `<Assembly>` relative to the directory containing the
`.addin` file. So if your manifest is at:

```
%PROGRAMDATA%\Autodesk\Inventor Addins\CTMLabeling\CTMLabeling.addin
```

and the manifest contains:

```xml
<Assembly>bin\Release\net8.0-windows\CTMLabeling.dll</Assembly>
```

Inventor looks for the DLL at:

```
%PROGRAMDATA%\Autodesk\Inventor Addins\CTMLabeling\bin\Release\net8.0-windows\CTMLabeling.dll
```

That's the layout the scaffold generates by default — it makes a
copy-paste deployment straightforward: move the entire project folder
under `Addins\`, the relative path just works.

For production, you usually want a flatter install:

```
%PROGRAMDATA%\Autodesk\Inventor Addins\CTMLabeling\
    CTMLabeling.addin
    CTMLabeling.dll
    CTMLabeling.comhost.dll
    Serilog.dll
    (...other dependencies...)
```

Edit the `<Assembly>` element to `CTMLabeling.dll` (no path) when
deploying with this layout.

## What EnableComHosting does

When `<EnableComHosting>true</EnableComHosting>` is in the .csproj, the
.NET 8 SDK does two extra things at build:

1. Emits `<AssemblyName>.comhost.dll` next to your DLL. This is a native
   DLL that exposes the COM `DllGetClassObject` entry point Inventor
   looks for.
2. Embeds a `.clsidmap` resource in the comhost listing your COM-visible
   types and their GUIDs.

The comhost DLL needs the .NET 8 runtime on the machine. If your add-in
runs but Inventor can't load it on a fresh machine, run `dotnet
--list-runtimes` from cmd.exe and confirm `Microsoft.WindowsDesktop.App
8.0.x` is listed.

## Signing (for production)

For internal distribution, signing isn't strictly required — Inventor
will load unsigned add-ins. But Windows SmartScreen and corporate AV
will both complain.

Two levels of signing apply to add-ins:

| Layer | Tool | When |
|---|---|---|
| Authenticode signature on the DLL | `signtool sign` | Production deployment to any machine you don't directly control |
| Strong name on the assembly | `<AssemblyOriginatorKeyFile>` in the .csproj | If another signed assembly references yours; rarely needed for add-ins |

The signtool command for a typical EV code-signing cert:

```powershell
signtool sign /tr http://timestamp.digicert.com /td sha256 /fd sha256 ^
    /a CTMLabeling.dll
signtool sign /tr http://timestamp.digicert.com /td sha256 /fd sha256 ^
    /a CTMLabeling.comhost.dll
```

Sign **both** the DLL and the comhost. Inventor checks the comhost's
signature when loading.

## Uninstall

There's no Inventor add-in uninstaller per se. To remove:

1. Delete the `.addin` manifest from whichever scan path you put it in.
2. Optionally delete the DLL / comhost / dependencies.
3. Restart Inventor.

The user can also disable an add-in without removing it via **Tools →
Add-In Manager**. This sets the manifest's `LoadOnStartUp` to `0` and
keeps the files in place.

## CI / build server pipeline

A reasonable GitHub Actions / Azure Pipelines job:

```yaml
- run: dotnet restore
- run: dotnet build -c Release -p:InventorSdkDir="C:\Program Files\Autodesk\Inventor 2025"
- run: dotnet test
- run: dotnet publish -c Release -o publish/ src/
- name: Sign
  run: |
    signtool sign /tr http://timestamp.digicert.com /td sha256 /fd sha256 ^
      /sha1 ${{ secrets.SIGN_CERT_THUMBPRINT }} publish/*.dll
- name: Pack
  run: |
    Compress-Archive -Path publish\* -DestinationPath CTMLabeling-${{ github.sha }}.zip
```

The Inventor SDK has to be on the build agent. For self-hosted runners
that's fine; for hosted runners you'll need to either ship the
`Autodesk.Inventor.Interop.dll` in your repo (license-permitting) or
maintain a small private NuGet feed with it.
