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
        // On main, only SessionTools is registered — it is shared infrastructure
        // every Inventor-touching tool depends on. Per-feature tool classes
        // (AddInTools, ProjectTools, PackAndGoTools, ReadOnlyViewerTools,
        // TaskSchedulerTools, ResetTools) live on their own feature/inventor-*
        // branches and add their .WithTools<...>() registration here as part
        // of the branch's diff. See CONTRIBUTING.md for the branch model.
        builder.Services
            .AddMcpServer()
            .WithStdioServerTransport()
            .WithTools<SessionTools>();

        var host = builder.Build();
        await host.RunAsync();
        return 0;
    }
}
