using Inventor.Mcp.Server.InstanceManagement;
using Inventor.Mcp.Server.Tools;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Server;

namespace Inventor.Mcp.Server;

internal static class Program
{
    // Inventor's COM API is STA. [STAThread] keeps the main thread's
    // apartment state STA -- required before the first Application.* call.
    [STAThread]
    public static async Task<int> Main(string[] args)
    {
        var builder = Host.CreateApplicationBuilder(args);

        // MCP servers MUST keep stdout clean for JSON-RPC. Route log output
        // to stderr so logging never corrupts the protocol channel.
        builder.Logging.ClearProviders();
        builder.Logging.AddConsole(opts =>
        {
            opts.LogToStandardErrorThreshold = LogLevel.Trace;
        });
        builder.Logging.SetMinimumLevel(LogLevel.Information);

        // Long-lived singleton holding every Inventor session's COM reference.
        builder.Services.AddSingleton<InventorInstanceManager>();

        // [McpServerTool] methods on these types are registered as MCP tools.
        // On main, SessionTools is the shared session-lifecycle infrastructure.
        // DocumentTools provides read-only document inspection (governance Level 1).
        // Per-feature tool classes (AddInTools, ProjectTools, PackAndGoTools,
        // ReadOnlyViewerTools, TaskSchedulerTools, ResetTools) live on their own
        // feature/inventor-* branches. See CONTRIBUTING.md for the branch model.
        // Loop-engineering tools follow docs/LOOP_ENGINEERING.md and must have
        // a corresponding skill entry in knowledge/skills/inventor.skills.jsonl.
        builder.Services
            .AddMcpServer()
            .WithStdioServerTransport()
            .WithTools<SessionTools>()
            .WithTools<DocumentTools>();

        var host = builder.Build();
        await host.RunAsync();
        return 0;
    }
}
