# Architecture — Clean Architecture for Inventor add-ins

The scaffold uses a three-layer split. This doc explains why this particular cut, what goes where, and how to keep the boundaries clean as the add-in grows.

## The three layers

```
┌─────────────────────────────────────────────────────────────┐
│  Boundary                                                    │
│  ─────────                                                   │
│  Talks to: Inventor SDK, WPF, the user                       │
│  Holds:    StandardAddInServer, RibbonInstaller, Commands,   │
│            WPF windows / dialogs                              │
│  Imports:  Autodesk.Inventor.Interop, System.Windows.*        │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  Application                                                 │
│  ──────────                                                  │
│  Talks to: nothing — pure C# data + behavior                  │
│  Holds:    Use-case services, DTOs (records), interfaces      │
│  Imports:  Microsoft.Extensions.Logging.Abstractions ONLY     │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  Infrastructure                                              │
│  ──────────────                                              │
│  Talks to: OS, file system, libraries (Serilog, HTTP, etc.)  │
│  Holds:    Logging composition root, file storage, network   │
│            clients — wrapped behind Application interfaces    │
│  Imports:  Serilog, HttpClient, etc.                          │
└─────────────────────────────────────────────────────────────┘
```

## Why this cut (and not, say, MVVM or N-tier)

Inventor add-ins are unusual:

1. **They run inside someone else's process.** Inventor controls the
   lifecycle, threading, and message loop. Your add-in is a passenger.
2. **The "model" lives in the host.** `Document`, `PartFeature`, `iPart` —
   these aren't your types; they're Inventor's COM objects and they cannot
   be detached from a running Inventor instance.
3. **The user interface is shared with Inventor's.** Your ribbon button
   lives next to Autodesk's. Your dialog is a WPF window owned by an
   Inventor HWND.

That changes which boundaries actually matter:

- **MVVM** assumes you own the view-model lifetime and can bind it to a
  view you also own. In an add-in, Inventor often owns the activation
  context. Forcing MVVM everywhere makes simple commands gratuitously
  complicated.
- **N-tier** (presentation / business / data) assumes a database somewhere
  underneath. Most Inventor add-ins talk to Inventor's documents instead.
- **Clean Architecture with Boundary / Application / Infrastructure** maps
  naturally: the SDK lives at the boundary, the testable bits live in
  Application, and the side-effects (logs, files, HTTP) live in
  Infrastructure behind interfaces.

## What goes in each layer

### Boundary

Anything that imports `Autodesk.Inventor.Interop` or `System.Windows.*`.

- `StandardAddInServer` — the COM entry point. Composes the dependency
  graph, installs the unhandled exception trio, registers ribbon panels.
- `RibbonInstaller` — Inventor ribbon registration. Tightly coupled to
  the SDK; lives here.
- `Commands/*Command.cs` — one per ribbon button. Each command's
  `OnExecute` (a) reads inputs from the active session with **pattern
  matching, not unchecked casts**, (b) delegates to an `I*Service`
  interface, (c) catches every exception at the boundary.
- WPF windows / dialogs.

Rule of thumb: **if you delete the Inventor SDK reference, this file
should fail to compile.**

### Application

The actual business logic. Targets a plain CLR — no `using Inventor;`,
no `using System.Windows;`, no WPF.

- `I*Service.cs` — use-case interface ("what does this add-in do?").
- `*Service.cs` — reference implementation.
- Records / DTOs — the data passed across the boundary. `ExampleRequest`
  and `ExampleResult` are records, not classes, because they're immutable
  bags of values, not entities.

Rule of thumb: **if a unit test in `tests/` references this file, it
should compile and run without Inventor installed.**

### Infrastructure

Anything that has side effects on the world but is replaceable.

- `Logging.cs` — Serilog composition. The rest of the codebase sees
  only `ILogger<T>` from `Microsoft.Extensions.Logging.Abstractions`.
- File storage, HTTP clients, registry access — when you add them,
  put them here behind interfaces that live in Application.

Rule of thumb: **if you swap Serilog for NLog, only this folder
changes.**

## Dependency direction

The arrows only point inward. Concretely:

| File in | May import from |
|---|---|
| Boundary | Application, Infrastructure (only for composition), Inventor SDK, WPF |
| Application | Application, `Microsoft.Extensions.Logging.Abstractions` |
| Infrastructure | Application (the interfaces it implements), external libraries |

A `using ${AddinNamespace}.Application;` in a Boundary file is fine.
A `using ${AddinNamespace}.Boundary;` in an Application file is **not**.

## How this pays off

1. **Tests run anywhere.** The xUnit project in `tests/` targets `net8.0`,
   not `net8.0-windows`. CI runners without a Windows desktop can run
   them. Even on a developer's box, the tests don't open Inventor —
   they instantiate `ExampleService` directly with a `NullLogger`.

2. **Diagnostic-friendly crashes.** Boundary commands have a single
   try/catch each, plus the unhandled-exception trio above them. Every
   failure has both a logged stack trace and a `MessageBox` for the
   user.

3. **Refactor-friendly.** Renaming a service interface is a single-file
   change. Swapping the ribbon for a context menu changes Boundary
   only. The hard parts (Application logic) don't move.

4. **Onboard-friendly.** A new contributor can read one folder at a time.
   "Where's the actual logic?" → Application. "Where does the button
   live?" → Boundary/Commands. Three folders, three jobs.

## When NOT to do this

This split is overkill for an add-in with a single tiny command that
does one thing. If you're writing a five-line add-in to format selected
text, just put it in `StandardAddInServer.cs` and call it a day. The
scaffold's layering pays off starting around 200–300 lines of code, or
the moment you write your second command, or the moment you want a unit
test.
