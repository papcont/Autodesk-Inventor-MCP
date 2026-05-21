# Interpretation Guide

How to turn `findings.json` into a high-quality hypothesis and fix recommendation. Read this when you're writing the **"Why it likely happened"** and **"Recommendations"** sections of ANALYSIS.md.

## Table of contents

- [How to read the managed stack](#how-to-read-the-managed-stack)
- [Exception type → likely cause cheat sheet](#exception-type--likely-cause-cheat-sheet)
- [Fix patterns (copy-pasteable)](#fix-patterns-copy-pasteable)
- [Handle-leak interpretation](#handle-leak-interpretation)
- [When the exception type is null](#when-the-exception-type-is-null)
- [Multiple plausible exception types](#multiple-plausible-exception-types)

---

## How to read the managed stack

`crash.managed_stack` is ordered top-to-bottom from the bug site outward to the runtime. Skim it once and bucket the frames:

1. **Top frames in the user's add-in namespace** (e.g. `CTMLabelingApplicatorAutomation.*`) — this is the bug site.
2. **WPF/Forms event-dispatch frames** (`System.Windows.EventRoute`, `Controls.Button.OnClick`, `Input.InputManager.ProcessStagingArea`, `HwndSource.InputFilterMessage`) — the framework calling back into the add-in.
3. **Dispatcher frames** (`Threading.Dispatcher.LegacyInvokeImpl`, `Threading.ExceptionWrapper.TryCatchWhen`) — the WPF UI thread.
4. **`HwndSubclass.SubclassWndProc`** at the bottom — the Win32 message loop.

If the top frame is in the user's add-in, the add-in is the suspect. If the top frame is `Autodesk.*` or `System.*` and the user's code isn't on the stack at all, suspect:

- **Late-bound COM event handlers**: an Inventor event the add-in subscribed to (e.g. `ApplicationEvents.OnDocumentChange`) fires on an Inventor-internal thread; the add-in's handler throws; the stack shows only Inventor frames because the user's frame got optimized away or wasn't captured.
- **iLogic rule compilation**: if `Autodesk.iLogic.Exec.*` or `System.Reflection.Emit` is high on the stack, the user's iLogic VB/C# rule is being compiled or invoked.
- **Vault/COM call back into managed code**: WCF NetTcp / `Autodesk.Connectivity.*` frames mean a Vault operation is in flight.

---

## Exception type → likely cause cheat sheet

Use `findings.crash.exception_type` + the top managed frame to pick a row.

### `System.InvalidCastException`
| Context | Most likely cause |
|---|---|
| Top frame is a WPF event handler, active doc is `.idw` or `.iam` | Cast against `_inventor.ActiveDocument` assuming a specific subtype (`PartDocument`/`AssemblyDocument`/`DrawingDocument`) — the actual doc type is something else. **Very common.** |
| Top frame is a click handler that operates on a Vault entity | `Connectivity.WebServices` returned `Entity[]` (or a base type); code cast to `File`/`Item`/`Folder` without checking `_EntityClassId`. |
| `Autodesk.iLogic.Exec.*` in stack | An iLogic rule returned an object the calling code cast to the wrong type. |
| `((Button)sender).DataContext` or similar in the failing line | `DataContext` is a different VM than expected because the template branched. |

### `System.NullReferenceException`
| Context | Most likely cause |
|---|---|
| Top frame is a click handler, just after the user opened/closed a document | The code captured a doc/component reference earlier; the doc closed and the field is now stale. |
| Inside an Inventor API call | An accessor returned null (e.g. `Document.PropertySets["Custom"]["Foo"]` when "Foo" doesn't exist). Inventor's COM API throws for missing collection items and the RCW maps it to NRE through the interop. |
| Inside a Vault call | A returned entity is null because the user lacks ACL access — Vault returns null rather than throwing in some APIs. |

### `System.IO.IOException` / `System.UnauthorizedAccessException` / `System.IO.FileNotFoundException`
| Context | Most likely cause |
|---|---|
| Active document path is on a mapped network drive or UNC | Latency / disconnect mid-operation; another process holding the file open; the path itself is stale. |
| Path under Desktop Connector workspace | Desktop Connector sync conflict. Confirm the file is in the right sync state. |

### `System.Runtime.InteropServices.COMException` (or `0x80004003` / `0x80020009` shown)
| Context | Most likely cause |
|---|---|
| Top frame talks to Inventor's COM API | Most Inventor COM errors map here. The HRESULT is the precise classification — see Autodesk Inventor SDK error code reference. **Especially with `0x80131193`** (`E_INVALIDOP`) or `0x80020005` (`DISP_E_TYPEMISMATCH`), check argument types and call ordering. |
| Top frame is in Vault DataManagement | WCF fault — check the inner ServiceModel exception if available. |

### `System.ArgumentException` / `ArgumentNullException` / `ArgumentOutOfRangeException`
| Context | Most likely cause |
|---|---|
| Top frame builds a `Transaction` / `Sketch` / `iFeature` | Programmatic geometry construction passed a degenerate input. Add validation upstream. |
| Top frame is `Autodesk.iLogic.*` | iLogic rule passed an invalid parameter name. |

### `System.OutOfMemoryException`
The crashing thread may not be the leaker — look at all threads in `stackwalk.txt`. If GDI/USER handles are also rising fast (`handles.gdi_peak` ≫ start), it's a long-running leak, not a single bad allocation.

### `System.TypeInitializationException`
A static constructor threw. The actual exception is in `InnerException`, which we don't have without a heap. Top frame is usually `cctor` or the first method that touched the type.

---

## Fix patterns (copy-pasteable)

### Pattern 1 — make the next crash diagnose itself

The single biggest issue with most CER bundles is the empty `exception_message`. Adding this trio in the faulting add-in pays for itself on the next crash:

```csharp
// In your AddInServer activation (StandardAddInServer.Activate, or equivalent)
Application.Current.DispatcherUnhandledException += (s, args) =>
{
    Log.Error(args.Exception, "Unhandled WPF dispatcher exception");
    args.Handled = true;             // keep Inventor alive
};
AppDomain.CurrentDomain.UnhandledException += (s, args) =>
    Log.Error(args.ExceptionObject as Exception, "Unhandled AppDomain exception");
TaskScheduler.UnobservedTaskException += (s, args) =>
{
    Log.Error(args.Exception, "Unobserved task exception");
    args.SetObserved();
};
```

These three together cover: the WPF UI thread (`Dispatcher`), every other managed thread (`AppDomain`), and async fire-and-forget (`Task`).

### Pattern 2 — shallow try/catch on event handlers

The WPF/Forms event boundary is where exceptions become process kills under Inventor's CER hook. Every click handler should look like this:

```csharp
// Boundary handler: gather inputs, delegate, surface errors.
private void Button_Create_Click(object sender, RoutedEventArgs e)
{
    try
    {
        var request = BuildRequestFromUi();   // pure UI -> DTO
        _jobService.Create(request);          // real work behind an interface
    }
    catch (Exception ex)
    {
        Log.Error(ex, "Create Job failed");
        MessageBox.Show(ex.ToString(),        // ToString() gets InnerException chain too
                        "Create Job failed",
                        MessageBoxButton.OK, MessageBoxImage.Error);
        // e.Handled = true; // if you want to keep Inventor alive
    }
}
```

The clean-architecture point: the click handler has two responsibilities only — translate UI to a DTO, and surface errors. All real work lives behind an interface (`IJobService`) so it's testable in isolation.

### Pattern 3 — replace defensive casts with pattern matching

For `InvalidCastException` in particular:

```csharp
// Before (unsafe):
var part = (PartDocument)_inventor.ActiveDocument;

// After (explicit failure mode):
if (_inventor.ActiveDocument is not PartDocument part)
    throw new InvalidOperationException(
        $"This command requires an active part document, but the active document is " +
        $"{_inventor.ActiveDocument?.DocumentType.ToString() ?? "null"}.");
```

The typed error tells the user *what* the actual document type is, which is exactly what's missing from the empty-message CER bundle.

---

## Handle-leak interpretation

`findings.runtime.handles` gives you four numbers. Read them together with `session_length_s`:

| Pattern | Interpretation |
|---|---|
| `gdi_peak - gdi_at_crash` is small (< 100) and `gdi_at_crash` < 1500 | Normal. No flag. |
| `gdi_peak - gdi_at_crash` is large AND session was short (< 10 min) | Spiky leak. Add-in is creating GDI objects in a loop and the GC isn't reaching them in time. Look for `Pen`/`Brush`/`Bitmap`/`Icon`/`Region` fields in long-lived objects. |
| `gdi_at_crash > 5000` | Approaching the 10,000-per-process Windows default. Crash is likely *correlated* with the leak even if the exception type isn't OOM. |
| `user_at_crash` rising sharply | Window/menu/cursor leak. Check that add-in WPF windows are explicitly `Close()`d or rely on `Owner=` so they release. |

Rule of thumb: handles should plateau in a healthy session. Sharp slopes are always a leak, even if they don't trigger the immediate crash.

---

## When the exception type is null

If `findings.crash.exception_type` is null, the strings scan didn't find a managed exception type name in the (code-segs-only) minidump. This happens when:

- The exception type's metadata pages weren't in the captured memory regions
- The dump was produced with very tight flags
- The exception is a custom exception class (e.g. `Autodesk.AdskFatalException`) whose name doesn't match the `System.*Exception` pattern

In the report:
- Say "exception type not captured in this bundle"
- Recommend Pattern 1 above (the unhandled-exception handler trio) as the primary fix
- Recommend `procdump -e -ma` next time the crash reproduces

**Don't guess at the type from context.** The cost of a wrong guess is much higher than the cost of saying you don't know.

---

## Multiple plausible exception types

If `exception_type` contains a semicolon-separated list (the scan found more than one type name), the dump has multiple managed exception type names in memory but we don't know which was active. In the report:

- List all candidates
- Cross-reference each against the top managed frame and rank
- Note the ambiguity explicitly

This is uncommon but happens when other exceptions are caught and held in the heap.
