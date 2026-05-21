using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

namespace Inventor.Mcp.Server.WindowsInterop;

/// <summary>
/// Windows API declarations for ROT (Running Object Table) and HWND-based
/// COM lookup. Adapted from the Inventor.Instance.Manager project's
/// SessionService/WindowsApi.cs.
/// </summary>
/// <remarks>
/// <para>
/// All flat Win32 functions use the source-generated P/Invoke
/// (<see cref="LibraryImportAttribute"/>) introduced in .NET 7. The
/// generator emits IL-trimmable, NAOT-friendly stubs and validates marshaling
/// at compile time (resolves CA2101 / SYSLIB1054-1069 warnings the legacy
/// <c>[DllImport]</c> declarations would surface). Encoding is explicit:
/// <c>StringMarshalling.Utf16</c> + the W-suffixed entry points where
/// strings cross the boundary.
/// </para>
/// <para>
/// One exception: <c>AccessibleObjectFromWindow</c> uses
/// <c>[MarshalAs(UnmanagedType.IUnknown)] out object</c>, a pattern the
/// LibraryImport generator does not yet support — it stays on classic
/// <c>[DllImport]</c> with the marshaling spelled out explicitly.
/// </para>
/// </remarks>
internal static partial class WindowsApi
{
    // -----------------------------------------------------------------
    //  user32.dll
    // -----------------------------------------------------------------

    [LibraryImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    internal static partial bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

    [LibraryImport("user32.dll")]
    internal static partial uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

    /// <summary>
    /// Wide variant — returns the count of characters written (excluding the
    /// terminating null). Buffer must be at least <paramref name="nMaxCount"/>
    /// chars; caller is responsible for sizing it.
    /// </summary>
    [LibraryImport("user32.dll", EntryPoint = "GetClassNameW", StringMarshalling = StringMarshalling.Utf16)]
    internal static partial int GetClassName(IntPtr hWnd, [Out] char[] lpClassName, int nMaxCount);

    [LibraryImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    internal static partial bool IsWindowVisible(IntPtr hWnd);

    // -----------------------------------------------------------------
    //  oleacc.dll — kept on classic DllImport (see <remarks> above).
    // -----------------------------------------------------------------

    [DllImport("oleacc.dll", PreserveSig = true)]
    internal static extern int AccessibleObjectFromWindow(
        IntPtr hwnd,
        uint dwObjectID,
        ref Guid riid,
        [MarshalAs(UnmanagedType.IUnknown)] out object ppvObject);

    // -----------------------------------------------------------------
    //  ole32.dll
    // -----------------------------------------------------------------

    [LibraryImport("ole32.dll")]
    internal static partial int GetRunningObjectTable(
        int reserved,
        [MarshalAs(UnmanagedType.Interface)] out IRunningObjectTable prot);

    [LibraryImport("ole32.dll", EntryPoint = "CreateItemMoniker", StringMarshalling = StringMarshalling.Utf16)]
    internal static partial int CreateItemMoniker(
        string lpszDelim,
        string lpszItem,
        [MarshalAs(UnmanagedType.Interface)] out IMoniker ppmk);

    [LibraryImport("ole32.dll")]
    internal static partial int CreateBindCtx(
        int reserved,
        [MarshalAs(UnmanagedType.Interface)] out IBindCtx ppbc);

    // -----------------------------------------------------------------
    //  Delegate
    //
    //  Source-generated P/Invoke requires the callback delegate type to
    //  carry [UnmanagedFunctionPointer]; otherwise SYSLIB1054 fires.
    // -----------------------------------------------------------------

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    internal delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    // -----------------------------------------------------------------
    //  Constants — PascalCase per .NET naming rules (CA1707).
    //  Original Win32 identifiers kept in the doc comment so the mapping
    //  back to Microsoft documentation stays obvious.
    // -----------------------------------------------------------------

    /// <summary>
    /// <c>OBJID_NATIVEOM</c> — the object id we pass to
    /// <see cref="AccessibleObjectFromWindow"/> to ask for the application's
    /// COM native object model (the Inventor.Application IDispatch in our
    /// case).
    /// </summary>
    internal const uint ObjidNativeom = 0xFFFFFFF0;

    /// <summary>
    /// <c>ROTFLAGS_REGISTRATIONKEEPSALIVE</c> — passed to
    /// <see cref="IRunningObjectTable.Register"/> so our entry survives the
    /// lifetime of our process even if no external client holds a reference
    /// to the moniker.
    /// </summary>
    internal const int RotflagsRegistrationKeepsAlive = 1;

    /// <summary>
    /// The IID we ask for when calling <see cref="AccessibleObjectFromWindow"/>
    /// — <c>IID_IDispatch</c>. The returned object is the
    /// Inventor.Application late-bound dispatch interface, which we cast to
    /// <see cref="global::Inventor.Application"/>.
    /// </summary>
    internal static readonly Guid IidIDispatch = new("{00020400-0000-0000-C000-000000000046}");
}
