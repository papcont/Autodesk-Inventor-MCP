# Known Modules Cheat Sheet

What to think when you see a particular DLL in `findings.modules`. Read this when writing the **"Faulting binary"** identification and the hypothesis section.

## How to read the buckets

`findings.modules` is bucketed three ways:

- **`autodesk`** — anything matching `autodesk`, `inventor`, `adsk`, `anark`, `cer `, or `vault` in the DLL name. Autodesk-shipped or strongly associated.
- **`dotnet`** — `coreclr`, `clrjit`, `system.*`, `microsoft.*`, `hostpolicy`, `hostfxr`, `windowsbase`, `presentationcore/framework`. The .NET runtime and BCL.
- **`third_party`** — everything else. **Most are legitimate Windows components** (kernel32.dll, user32.dll, ole32.dll, etc.). The interesting ones are non-Microsoft binaries here.

Quick triage: scan `modules.third_party` for names that don't look like core Windows DLLs. Anything that loads from `C:\Program Files\` (not `C:\Windows\`) or `C:\ProgramData\` is worth a glance.

---

## Autodesk core (always present)

| Pattern | What it means |
|---|---|
| `Inventor.exe` | The main Inventor process. Build version in the module list is authoritative. |
| `Autodesk.Inventor.Interop.dll` | The COM interop wrapper for the Inventor API. Anything calling Inventor from managed code loads this. |
| `InventorVault.dll`, `Autodesk.DataManagement.*` | Vault integration. If loaded, Inventor was talking to a Vault server. The `30.4.28.x` version family matches Vault 2025.4.1. |
| `Connectivity.*.dll` | Vault transport layer. `Connectivity.Services.Inventor.dll` + `System.ServiceModel.NetTcp.dll` → active WCF NetTcp connection to Vault. |
| `AdskLicensingSDK_*.dll`, `Autodesk.Connectivity.LicenseWrapper.dll` | Autodesk licensing client. Crashes here are rare; if loaded but the stack doesn't touch them, ignore. |
| `Autodesk.DesktopConnector.API.dll` | Desktop Connector. If loaded AND active doc is on a synced folder, Desktop Connector is in the workflow. |

## iLogic (Inventor's rule engine)

If **any** of these are loaded, iLogic is at least initialized in the process:

```
Autodesk.iLogic.Automation.dll
Autodesk.iLogic.Common.dll
Autodesk.iLogic.dll
Autodesk.iLogic.Core.dll
Autodesk.iLogic.Exec.dll
Autodesk.iLogic.Runtime.dll
Autodesk.iLogic.UiBuilder.dll
Autodesk.iLogic.UI.dll
Autodesk.iLogic.Types.dll
autodesk.ilogic.language.text.wpf.dll
autodesk.ilogic.syntaxeditor.wpf.dll
System.Reflection.Emit.Lightweight.dll      ← strong signal iLogic is JIT-compiling rules
```

The presence of `System.Reflection.Emit.Lightweight` alongside iLogic is a strong tell that an iLogic rule is being compiled or executed. If the managed stack has `Autodesk.iLogic.Exec.*` frames, the crash happened *inside* an iLogic rule invocation — the user's VB/C# rule code is the suspect, not Inventor itself.

## Known 3rd-party add-ins

These are common 3rd-party Inventor add-ins. If one is loaded and is in the managed stack or `faulting_module_path`, identify it clearly in the report — the user's team is unlikely to want to debug 3rd-party code themselves.

| DLL pattern | Vendor / what it does |
|---|---|
| `AnarkCoreInventorAddIn.dll` | **Anark Core** — 3D visualization / interactive content publishing. |
| `KeyShotInventor*.dll` | **KeyShot** plugin for Inventor — rendering. |
| `iCopy*.dll`, `iAssembly*.dll` | Various Inventor helpers (some shipped by Autodesk, some not — check the publisher). |
| `*HoopsExchange*.dll`, `*TechSoft3D*.dll` | Tech Soft 3D's HOOPS Exchange — CAD interop. |
| Anything under `C:\Program Files\<Vendor>\...` that isn't Autodesk | Third party. Check the publisher in file properties. |

## Custom (in-house) add-ins

The strongest signal: the path. Custom add-ins almost always live under:

```
C:\ProgramData\Autodesk\Inventor Addins\<AddinName>\<TFM>\<AddinName>.dll
C:\ProgramData\Autodesk\Inventor <year>\Addins\<...>
C:\Users\<user>\AppData\Roaming\Autodesk\Inventor <year>\Addins\<...>
```

The `<TFM>` (target framework moniker — `net8.0-windows`, `net48`, etc.) tells you which CLR they target. For Inventor 2025+ you should see `net8.0-windows`; older add-ins may be `net48` or `netframework`. **A mismatch (e.g., `net48` add-in loaded into a `net8.0-windows` host) is a red flag and worth surfacing** — Inventor 2025 hosts both via separate worlds but type marshaling can get tricky.

Naming convention hint: company prefixes like `CTM*`, `<CompanyName>*`, or namespaces visible in the managed stack (e.g. `CTMLabelingApplicatorAutomation.NewJob`) are almost always in-house code.

## .NET runtime versions

| Module pattern | Family |
|---|---|
| `coreclr.dll` + `System.*` versions `8.x.x.x` | **.NET 8** (Inventor 2025+). |
| `clr.dll` + `mscorlib.dll` 4.x | **.NET Framework 4.x** (Inventor 2024 and earlier). The skill's scope is 2025+, but if you see this, note it and proceed with caveats. |
| Both loaded? | Inventor hosting both worlds (Autodesk does this during the .NET 8 transition). Add-ins may be in either world — check the add-in DLL's target framework. |

## CLR version vs installed runtime mismatch

If `runtime.clr_version` differs from `runtime.dotnet_runtime_installed` (e.g. 8.0.26 running, 8.0.21 installed by Autodesk), a separate machine-wide .NET 8 update is taking precedence. **Usually benign** — Microsoft ships forward-compatible updates — but worth mentioning in the report so the team can pin if needed.

---

## How this maps to the hypothesis section

Walk this decision tree:

1. Is `crash.faulting_module_path` in `C:\ProgramData\Autodesk\Inventor Addins\` or another add-in path?
   → **Custom in-house add-in. Top suspect.**
2. Otherwise, does the managed stack contain any user-namespace frames (something other than `System.*`, `Autodesk.*`, `Microsoft.*`)?
   → **The user-namespace frame is the bug site, even if it's not in `faulting_module_path`.**
3. Otherwise, is iLogic in the modules + iLogic frames in the stack?
   → **iLogic rule invocation. Recommend the user check their rules.**
4. Otherwise, is a 3rd-party add-in in the modules and in the stack?
   → **3rd-party add-in. Recommend the user disable it and retry.**
5. Otherwise (stack is all Autodesk/system, no add-in)?
   → **Inventor bug. Recommend opening an Autodesk support case with this bundle.**
