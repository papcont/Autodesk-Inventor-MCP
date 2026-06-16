using System.ComponentModel;
using Inventor.Mcp.Server.InstanceManagement;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Server;

namespace Inventor.Mcp.Server.Tools;

/// <summary>
/// Read-only document inspection tools. Governance Level 1.
/// Never writes, saves, closes, or modifies any Inventor document.
/// </summary>
[McpServerToolType]
public sealed class DocumentTools
{
    private readonly InventorInstanceManager _manager;
    private readonly ILogger<DocumentTools> _log;

    public DocumentTools(InventorInstanceManager manager, ILogger<DocumentTools> log)
    {
        _manager = manager;
        _log = log;
    }

    [McpServerTool(Name = "inventor_active_document_info")]
    [Description(
        "Return metadata about the document currently active (in focus) in an Inventor session. " +
        "Reports documentType, displayName, fullFileName, isDirty, isReadOnly, and internalName. " +
        "Read-only: never saves, modifies, or closes the document. " +
        "Returns an error if no document is open or the session is unavailable.")]
    public ActiveDocumentInfoResponse GetActiveDocumentInfo(
        [Description("Session GUID returned by inventor_session_start. Omit if exactly one session is managed.")]
        string? session_id = null)
    {
        if (!_manager.TryResolveSession(session_id, out var sid, out var resolveError))
            return ActiveDocumentInfoResponse.NoSession(resolveError!);

        var app = _manager.GetApplication(sid);
        if (app is null)
            return ActiveDocumentInfoResponse.NoSession(
                $"Session {sid} not found or COM reference lost. " +
                "Call inventor_session_start or inventor_session_adopt first.");

        try
        {
            var doc = app.ActiveDocument;
            if (doc is null)
                return ActiveDocumentInfoResponse.NoDocument();

            return ActiveDocumentInfoResponse.Ok(
                documentType: doc.DocumentType.ToString(),
                displayName:  doc.DisplayName,
                fullFileName: doc.FullFileName,
                isDirty:      doc.Dirty,
                isReadOnly:   !doc.IsModifiable,
                internalName: doc.InternalName);
        }
        catch (Exception ex)
        {
            _log.LogWarning(ex, "COM error reading active document info for session {SessionId}", sid);
            return ActiveDocumentInfoResponse.ComError(ex.Message);
        }
    }

    // -------------------------------------------------------------------------
    //  Response DTO
    // -------------------------------------------------------------------------

    public sealed record ActiveDocumentInfoResponse(
        bool    Success,
        string? DocumentType,
        string? DisplayName,
        string? FullFileName,
        bool?   IsDirty,
        bool?   IsReadOnly,
        string? InternalName,
        string? Error,
        string? ErrorCode)
    {
        public static ActiveDocumentInfoResponse Ok(
            string documentType,
            string displayName,
            string fullFileName,
            bool   isDirty,
            bool   isReadOnly,
            string internalName)
            => new(true, documentType, displayName, fullFileName, isDirty, isReadOnly, internalName, null, null);

        public static ActiveDocumentInfoResponse NoDocument()
            => new(false, null, null, null, null, null, null,
                "No active document in this Inventor session. Open a document first.",
                "NO_ACTIVE_DOCUMENT");

        public static ActiveDocumentInfoResponse NoSession(string error)
            => new(false, null, null, null, null, null, null, error, "NO_SESSION");

        public static ActiveDocumentInfoResponse ComError(string message)
            => new(false, null, null, null, null, null, null,
                $"COM error reading active document: {message}",
                "COM_ERROR");
    }
}
