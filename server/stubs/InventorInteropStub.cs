// ---------------------------------------------------------------------------
//  Autodesk.Inventor.Interop stub.
//
//  This file ONLY participates in the build when the real
//  Autodesk.Inventor.Interop.dll is NOT present (i.e. we're building outside
//  a Windows machine that has Inventor 2025+ installed). The csproj selects
//  between this stub and the real reference based on the presence of
//  Autodesk.Inventor.Interop.dll under $(InventorSdkDir).
//
//  Purpose: let CI / sandbox / non-Windows machines compile-check the MCP
//  server's source. Produces a binary that LINKS but will NOT RUN against a
//  real Inventor (the stub bodies are empty / throw).
//
//  Coverage: only the surface my Tool classes touch. If a new tool reaches
//  for an Inventor type not stubbed here, add it.
//
//  Conventions matched to the real tlbimp output:
//   - Reference-type returns the caller already null-checks are typed `?`.
//   - Reference-type returns the caller treats as always-present are `T`.
//   - Properties are all `{ get; set; }` even when our code only reads, so
//     a future tool that needs to write doesn't get a build break here.
// ---------------------------------------------------------------------------

#pragma warning disable CS8625 // null literal assigned to non-nullable — stub throws at runtime anyway
#pragma warning disable CA1822 // intentionally instance members to mirror COM shape

using System.Collections;
using System.Collections.Generic;

namespace Inventor;

// ---------------------------------------------------------------------------
//  Document types (added for DocumentTools / inventor_active_document_info)
// ---------------------------------------------------------------------------

/// <summary>Stub for Inventor.DocumentTypeEnum.</summary>
public enum DocumentTypeEnum
{
    kUnknownDocumentObject       = 0,
    kPartDocumentObject          = 12290,
    kAssemblyDocumentObject      = 12291,
    kDrawingDocumentObject       = 12292,
    kPresentationDocumentObject  = 12293,
    kForeignModelDocumentObject  = 12294,
    kDesignElementDocumentObject = 12295,
}

/// <summary>Stub for Inventor.Document.</summary>
public class Document
{
    public DocumentTypeEnum DocumentType { get; set; }
    public string           DisplayName  { get; set; } = "";
    public string           FullFileName { get; set; } = "";
    public bool             Dirty        { get; set; }
    public bool             IsModifiable { get; set; } = true;
    public string           InternalName { get; set; } = "";
}

/// <summary>Stub for Inventor.Documents collection.</summary>
public class Documents : IEnumerable<Document>
{
    public int Count => 0;

    public IEnumerator<Document> GetEnumerator() =>
        ((IEnumerable<Document>)System.Array.Empty<Document>()).GetEnumerator();
    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

// ---------------------------------------------------------------------------
//  Application
// ---------------------------------------------------------------------------

/// <summary>Stub for Inventor.Application.</summary>
public class Application
{
    public bool   Visible         { get; set; }
    public object SoftwareVersion { get; set; } = new();
    public int    MainFrameHWND   { get; set; }

    public ApplicationAddIns    ApplicationAddIns    { get; } = new();
    public DesignProjectManager DesignProjectManager { get; } = new();

    /// <summary>
    /// The document currently in focus. Null when no document is open.
    /// Read-only in our tools — never assign this property.
    /// </summary>
    public Document? ActiveDocument { get; set; }

    /// <summary>All open documents in this session.</summary>
    public Documents Documents { get; } = new();

    public PackAndGoTool GetPackAndGoTool(string SourceFileName) =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub — not runnable.");
}

// ---------------------------------------------------------------------------
//  Add-ins
// ---------------------------------------------------------------------------

/// <summary>Stub for Inventor.ApplicationAddIn.</summary>
public class ApplicationAddIn
{
    public bool   Loaded        { get; set; }
    public string ClassIdString { get; set; } = "";
    public string DisplayName   { get; set; } = "";

    public void Load()   => throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
    public void Unload() => throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
}

/// <summary>
/// Stub for Inventor.ApplicationAddIns. Enumerable as ApplicationAddIn and
/// exposes a parameterized ItemById indexer.
/// </summary>
public class ApplicationAddIns : IEnumerable<ApplicationAddIn>
{
    public int Count => 0;

    /// <summary>Indexer-bearing accessor — supports <c>x.ItemById["..."]</c>.</summary>
    public ApplicationAddInItemByIdAccessor ItemById { get; } = new();

    public IEnumerator<ApplicationAddIn> GetEnumerator() =>
        ((IEnumerable<ApplicationAddIn>)System.Array.Empty<ApplicationAddIn>()).GetEnumerator();
    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

/// <summary>Backs <c>ApplicationAddIns.ItemById["..."]</c>.</summary>
public class ApplicationAddInItemByIdAccessor
{
    public ApplicationAddIn this[string ClassId] =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
}

// ---------------------------------------------------------------------------
//  Projects
// ---------------------------------------------------------------------------

/// <summary>Stub for Inventor.DesignProjectManager.</summary>
public class DesignProjectManager
{
    public DesignProjects  DesignProjects      { get; } = new();
    public DesignProject?  ActiveDesignProject { get; set; }

    public DesignProject CreateNewProject(
        string  Name,
        string  ProjectFolder,
        object? ParentProjects,
        bool    IsVaultProject) =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
}

/// <summary>Stub for Inventor.DesignProjects. Enumerable as DesignProject.</summary>
public class DesignProjects : IEnumerable<DesignProject>
{
    public DesignProject AddExisting(string FullFileName) =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");

    public IEnumerator<DesignProject> GetEnumerator() =>
        ((IEnumerable<DesignProject>)System.Array.Empty<DesignProject>()).GetEnumerator();
    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

/// <summary>Stub for Inventor.DesignProject.</summary>
public class DesignProject
{
    public string?           FullFileName         { get; set; }
    public bool              IsVaultProject       { get; set; }
    public string?           WorkspacePath        { get; set; }
    public UserFileLibraries LibrarySearchPaths   { get; } = new();
    public UserFileLibraries WorkgroupSearchPaths { get; } = new();

    public void Save() => throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
}

/// <summary>Stub for Inventor.UserFileLibraries.</summary>
public class UserFileLibraries : IEnumerable<UserFileLibrary>
{
    public int Count => 0;

    public UserFileLibrary Add(string Name, string Path) =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");

    public IEnumerator<UserFileLibrary> GetEnumerator() =>
        ((IEnumerable<UserFileLibrary>)System.Array.Empty<UserFileLibrary>()).GetEnumerator();
    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

/// <summary>Stub for Inventor.UserFileLibrary.</summary>
public class UserFileLibrary
{
    public string? Name { get; set; }
    public string? Path { get; set; }
}

// ---------------------------------------------------------------------------
//  Pack and Go
// ---------------------------------------------------------------------------

/// <summary>Stub for Inventor.PackAndGoTool.</summary>
public class PackAndGoTool
{
    public string    DestinationFolder         { get; set; } = "";
    public bool      SearchForReferences       { get; set; }
    public bool      IncludeLinkedFiles        { get; set; }
    public bool      IncludeContentCenterFiles { get; set; }
    public bool      IncludeLibraries          { get; set; }
    public bool      KeepFolderHierarchy       { get; set; }
    public bool      SkipLibraries             { get; set; }
    public bool      SkipStyles                { get; set; }
    public bool      SkipTemplates             { get; set; }
    public IEnumerable? FilesToInclude         { get; set; }

    public void SearchForReferencedFiles() =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
    public void CreatePackageFolder() =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
    public void AddFilesToPackage() =>
        throw new System.PlatformNotSupportedException("Inventor.Interop stub.");
}

// ---------------------------------------------------------------------------
//  Shadow-type sentinels
//
//  These types exist to catch accidental use of bare File/Path/Directory
//  identifiers, which in this namespace resolve to Inventor types, not
//  System.IO types. See docs/ARCHITECTURE.md §5.1.
// ---------------------------------------------------------------------------

/// <summary>
/// Stub for Inventor.File. Deliberately has no overlap with System.IO.File
/// so that unqualified use of "File" in tool code produces a compile error,
/// forcing use of the SysFile alias.
/// </summary>
public class File
{
    public string FullFileName { get; set; } = "";
    public string DisplayName  { get; set; } = "";
}

/// <summary>
/// Stub for Inventor.Path — a 3D geometric path. Deliberately has no overlap
/// with System.IO.Path; forces use of the SysPath alias in tool code.
/// </summary>
public class Path
{
    public int  Count    { get; set; }
    public bool IsClosed { get; set; }
}

/// <summary>
/// Stub for Inventor.Directory. Inventor's API does not currently have a
/// Directory type, but this stub ensures that if a future SDK adds one, tool
/// code remains disambiguated and uses SysDirectory explicitly.
/// </summary>
public class Directory
{
    public string Name { get; set; } = "";
}
