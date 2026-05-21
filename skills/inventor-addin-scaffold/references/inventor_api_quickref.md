# Inventor API quick reference

The 80 / 20 of the Inventor COM API for add-in authors. Read this when you need to extend the scaffold beyond the example command.

## ApplicationAddInServer lifecycle

The interface every add-in implements (`Autodesk.Inventor.Interop.ApplicationAddInServer`):

| Member | When Inventor calls it | What to do |
|---|---|---|
| `Activate(site, firstTime)` | Once per session, after the add-in is loaded | Compose dependencies, install ribbon, install exception handlers. `firstTime=true` means this is the user's first activation of this add-in install (one-time setup). |
| `Deactivate()` | Once per session, on Inventor shutdown or user-driven unload | Detach event handlers, dispose loggers, call `Marshal.CleanupUnusedObjectsInCurrentContext()`. |
| `ExecuteCommand(commandID)` | Legacy. Never on modern add-ins. | Empty body. |
| `Automation { get; }` | When another add-in scripts yours | Return your scripting surface, or `null!` if you don't expose one. |

The scaffold's `StandardAddInServer.cs` implements all four correctly. **Don't make `Activate` slow** — Inventor blocks startup on it. Heavy initialization should go on a background Task and post results back to the UI thread via the Dispatcher.

## Threading

- **The Inventor API is single-threaded apartment (STA).** All COM calls
  must happen on the thread that loaded the add-in (Inventor's UI thread).
- WPF is also STA. Same thread.
- Background work is fine, but **don't touch Inventor objects off the UI
  thread**. Marshal results back via `Dispatcher.BeginInvoke`.
- COM event handlers (e.g. `ApplicationEvents.OnDocumentChange`) fire on
  the UI thread, but they fire *re-entrantly* — your handler can be
  called while another command is mid-execution. Be careful with shared
  state.

## Ribbon API

The `UserInterfaceManager.Ribbons` collection has one entry per Inventor
context:

| Ribbon name | When it shows |
|---|---|
| `"ZeroDoc"` | No document open |
| `"Part"` | A `.ipt` is active |
| `"Assembly"` | An `.iam` is active |
| `"Drawing"` | An `.idw` / `.dwg` is active |
| `"Presentation"` | An `.ipn` is active |
| `"PartDrawing"` | A drawing of a part is active |

For an add-in panel that should appear in multiple contexts, install the
panel into each ribbon's tab. The scaffold installs into `ZeroDoc` only —
extend `RibbonInstaller.Install()` to add panels for whichever ribbons
your add-in needs.

Common ribbon tab ids:

| Tab | Id |
|---|---|
| Tools | `id_TabTools` |
| Manage | `id_TabManage` |
| View | `id_TabView` |
| Sheet Metal | `id_TabSheetMetal` (Part only) |
| 3D Model | `id_TabModel` (Part / Assembly) |

`ButtonDefinition.OnExecute` is the modern click event. Don't use
`OnClick` (legacy). The handler receives a `NameValueMap` of context but
in 99 % of cases you don't need it — pull what you need off `_inventor`
directly.

## Common events

| Event | Fires when | Watch out for |
|---|---|---|
| `Application.ApplicationEvents.OnNewDocument` | Inventor creates a doc | Document isn't fully initialized yet; events fire again on `OnReady` |
| `Application.ApplicationEvents.OnOpenDocument` | A user opens a doc | Doc is opened in *read* mode — `IsModified` is irrelevant |
| `Application.ApplicationEvents.OnCloseDocument` | After close, document handle is invalid | Don't dereference the doc; you get its full file name only |
| `Document.DocumentEvents.OnSave` | User saves | Fires for each referenced doc when "Save All" is used |
| `Application.ApplicationEvents.OnActivateDocument` | Active doc changes | Most ribbon-state updates happen here |

**Detach every event handler in Deactivate.** Inventor's COM events leak
references and the add-in can keep running on a fresh activation if you
forget — manifesting as "phantom" event handlers firing twice. The
scaffold's `RibbonInstaller.Uninstall` shows the pattern.

## Document type checks (the #1 bug source)

The most common crash in CER bundles is an unchecked cast on
`_inventor.ActiveDocument`:

```csharp
// WRONG — throws InvalidCastException when active doc isn't a part
var part = (PartDocument)_inventor.ActiveDocument;
```

The right idiom:

```csharp
if (_inventor.ActiveDocument is not PartDocument part)
{
    throw new InvalidOperationException(
        $"This command needs a part. Active doc is " +
        $"{_inventor.ActiveDocument?.DocumentType.ToString() ?? "null"}.");
}
```

Use the same pattern for `AssemblyDocument`, `DrawingDocument`,
`PresentationDocument`. Inventor's `Document.DocumentType` returns a
`DocumentTypeEnum` you can also branch on if you support multiple types
in one command.

## Transactions

For any operation that modifies an Inventor document, wrap the work in a
transaction so undo works correctly and partial failures roll back:

```csharp
var txMgr = _inventor.TransactionManager;
var tx = txMgr.StartTransaction(doc, "Add labeling feature");
try
{
    // ... modify the doc ...
    tx.End();
}
catch
{
    tx.Abort();
    throw;
}
```

This is exception-safe (the `try/catch` always either commits or aborts)
and gives the user a single undo entry. The Boundary command's outer
try/catch will still catch the rethrown exception.

## RCWs and cleanup

Every Inventor object you touch is a Runtime Callable Wrapper around a
COM object. The CLR cleans these up on GC, but Inventor's COM lifetime
is finicky — you may see "RPC server unavailable" or "object disconnected
from its RCW" errors when an RCW lingers across an Inventor reset.

Defenses:

1. **Don't cache Inventor objects across calls.** Always read them fresh
   off `_inventor.ActiveDocument`.
2. **Call `Marshal.CleanupUnusedObjectsInCurrentContext()` in
   `Deactivate`.** The scaffold does this.
3. **Don't hold strong references in static fields.** A static field on
   your add-in survives across Activate/Deactivate cycles — but the RCWs
   inside it become invalid the moment Inventor closes the document.

## Where the SDK docs live

- Local: `C:\Program Files\Autodesk\Inventor 2025\SDK\` — contains
  `DeveloperTools.msi`, the help file, and the official C# samples.
- Online: <https://help.autodesk.com/view/INVNTOR/2025/ENU/?guid=GUID-0FE17F60-A7B2-4768-9D2C-9C3DA00C4EA8>

The official samples are the best reference for niche APIs (sketch
geometry, feature manipulation, parameter expressions). The patterns in
this scaffold cover the lifecycle and UI; for everything else, copy from
the SDK samples and apply the same Boundary/Application split.
