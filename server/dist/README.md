# server/dist/

This folder is the published build output. The plugin's `.mcp.json` points at
`server/dist/Inventor.Mcp.Server.exe` — that file ends up here after running
`server/build.ps1` from a Windows machine with the .NET 8 SDK installed.

The .plugin distribution intentionally does **NOT** ship a prebuilt exe:

  - The exe is ~70 MB; doubling the .plugin size is wasteful.
  - The exe needs to link against Autodesk's `Autodesk.Inventor.Interop.dll`
    on the build machine. We can't ship that DLL (Autodesk owns it).
  - A user who has Inventor 2025+ installed AND the .NET 8 SDK can produce a
    fully functional exe in ~10 seconds via `build.ps1`.

If you tried to start the MCP server and it failed with "Inventor.Mcp.Server.exe
not found", that means you skipped the build step. Run it now:

```powershell
cd <plugin root>\server
.\build.ps1
```

See `..\build.ps1` for parameters (custom Inventor SDK path, clean rebuild, etc.).
