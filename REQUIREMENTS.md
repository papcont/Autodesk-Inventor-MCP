# Autodesk Inventor MCP Plugin — Requirements Specification

Version: 0.4.0-draft
Status: Draft
Last revised: 2026-05-20

---

## 1. Document purpose, audience, conventions

### 1.1 Purpose

This document is the canonical, feature-by-feature requirements specification for the `autodesk-inventor` Cowork / Claude Code plugin and its bundled `Inventor.Mcp.Server`. It captures the business, functional, non-functional, and acceptance requirements for every feature in the plugin, plus the cross-cutting and shared-infrastructure requirements that apply to all of them.

It complements — and does not replace — these adjacent docs:

| Doc | Role |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the system is built (component layout, session model, lookup tiers). |
| [docs/API.md](docs/API.md) | The MCP tool contract (22 tools, 7 classes). |
| [docs/BUILD.md](docs/BUILD.md) | How to build and package the plugin. |
| [docs/ROADMAP.md](docs/ROADMAP.md) | What's planned next; what's deliberately out of scope. |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Branch, PR, and code conventions. |

### 1.2 Audience

- Product / engineering teams scoping new features for the plugin.
- Senior engineers picking up a feature branch.
- Reviewers validating that an implementation matches the agreed scope.
- Future contributors evaluating whether a proposal fits or extends the existing surface.

### 1.3 Conventions

- Every requirement has a unique identifier of the form `<KIND>-<feature>.<n>`. Kinds: **BR** (business), **FR** (functional), **NFR** (non-functional), **AC** (acceptance).
- Cross-cutting NFRs use feature number `0`, e.g. `NFR-0.1`.
- Identifiers are stable. If a requirement is removed, its number is retired rather than reused.
- Requirements use **MUST**, **SHOULD**, **MAY** per RFC 2119.
- Where a requirement is inferred from existing code or skill content rather than direct stakeholder input, it's flagged `(inferred)` so a reviewer can correct.

---

## 2. Glossary

| Term | Definition |
|---|---|
| **MCP** | Model Context Protocol — the JSON-RPC over stdio protocol the plugin uses to expose tools to Claude. |
| **MCP server** | `Inventor.Mcp.Server.exe`, the .NET 8 self-contained executable bundled with this plugin. |
| **MCP tool** | A method annotated `[McpServerTool]` on a `[McpServerToolType]` class. |
| **Session** | A managed Inventor process tracked by `InventorInstanceManager`. Identified by a GUID. |
| **CER bundle** | Customer Error Reporting zip emitted by Autodesk's CER client after Inventor crashes. Contains a minidump, protobuf telemetry, install inventory, etc. |
| **WER bundle** | Windows Error Reporting zip — superset / sometimes substitute for a CER bundle. |
| **Crash store** | The SQLite database (`crashes.db`) accumulated by `inventor-cer-analyzer --db` and consumed by `inventor-crash-trends`. |
| **Add-in** | A .NET assembly that implements `Inventor.ApplicationAddInServer`, registered via a `.addin` manifest. |
| **`.ipj`** | Inventor project file — XML describing workspace, library, and workgroup search paths. |
| **`.its`** | Inventor Task Scheduler task file — XML defining a batch job. |
| **ROT** | Running Object Table (a Windows COM infrastructure for finding running objects by name). |
| **Pack and Go** | Inventor feature that bundles a document with every file it references into a self-contained folder. |
| **STA** | Single-threaded apartment, the COM threading model required by Inventor. |

---

## 3. Product overview

### 3.1 Vision

A single plugin that covers the full Autodesk Inventor 2025+ add-in developer loop — diagnose crashes, see crash trends across a fleet, scaffold new add-in projects, and drive the tools Autodesk ships in `Bin\` — through MCP-typed calls when the server is running, with documented CLI / COM fallbacks otherwise.

### 3.2 Stakeholders

| Stakeholder | Interest |
|---|---|
| **Inventor add-in developers** (primary users) | Faster diagnosis loop, less time fighting Inventor's tooling. |
| **CAD support engineers** | Aggregating crash data across customers and triaging at scale. |
| **Inventor end users (indirect)** | Stable, well-debugged add-ins because their devs caught issues faster. |
| **The plugin's maintainer (Addam Boord, Cadtastic Solutions)** | Plugin remains coherent, documented, and shippable. |
| **Cowork / Claude Code platform** | Plugin is a well-behaved MCP citizen. |

### 3.3 Target personas

| Persona | Profile | Primary jobs |
|---|---|---|
| **Anna, Inventor Add-in Developer** | Mid-career .NET dev who builds add-ins for an Inventor design team. Familiar with COM, less so with low-level Windows internals. | Diagnose her own crashes, ship new add-ins, manage which add-ins load in dev vs prod. |
| **Bao, CAD Support Engineer** | Triages a backlog of CER bundles from customers. Less coding, more pattern-matching across many crashes. | Aggregate trends, identify the worst-offender add-in across the fleet, hand devs a focused list. |
| **Chris, Workstation / IT Admin** | Owns the workstation image. Scripts setup tasks. Doesn't write Inventor add-ins but deploys them. | Pre-register projects, toggle add-ins remotely, reset settings on misbehaving workstations. |

### 3.4 Success metrics

| Metric | Target |
|---|---|
| Time-to-diagnosis on a CER bundle | < 5 minutes from drop-in to ANALYSIS.md, for crashes with non-null exception type |
| Time-to-trend on N bundles | Single command produces dashboard + TRENDS.md in < 30 s for `N ≤ 500` |
| New add-in scaffold compile-on-first-build | 100 % (no manual fixes required between scaffold and `dotnet build`) |
| MCP server tool latency (P50) for read-only ops | < 500 ms |
| Bug-yield from analyzer | Recommendations are specific and code-shaped (not "improve error handling"), ≥ 80 % of reports |

---

## 4. Business requirements

### 4.1 Business objectives

| ID | Requirement |
|---|---|
| **BR-0.1** | The plugin MUST reduce the average time-to-diagnosis for an Inventor crash from days (manual minidump inspection) to minutes (automated triage). |
| **BR-0.2** | The plugin MUST give support engineers a fleet-wide view of crashes so prioritization decisions are data-driven, not gut-driven. |
| **BR-0.3** | The plugin MUST encode best-practice patterns for Inventor add-in development (exception trio, Clean Architecture, COM hosting) so new add-ins start with the right shape rather than inheriting common mistakes. |
| **BR-0.4** | The plugin MUST work both as an MCP-driven assistant (LLM-friendly) and as a documented set of fallback scripts (script-only deployments / air-gapped workstations). |
| **BR-0.5** | The plugin's distribution and licensing MUST respect Autodesk's redistribution rules — no bundling of `Autodesk.Inventor.Interop.dll` or prebuilt exes that link against it. |

### 4.2 Value proposition by persona

| Persona | Value |
|---|---|
| **Anna (add-in developer)** | Crash → diagnosis in minutes; new add-in scaffold that already has exception handling baked in; hot-toggle add-ins during dev without restarting Inventor. |
| **Bao (support)** | One dashboard summarizing top exceptions, faulting binaries, and version breakdown across the entire CER backlog. |
| **Chris (workstation admin)** | Scriptable project setup, scriptable add-in load-behavior changes, scriptable settings reset — all without opening Inventor's GUI. |

### 4.3 Constraints

| ID | Constraint |
|---|---|
| **C-1** | Inventor's COM API is STA. The MCP server MUST run on an STA-pinned main thread. |
| **C-2** | `Autodesk.Inventor.Interop.dll` is not redistributable. Builders MUST rebuild on a machine with Inventor installed. |
| **C-3** | The MCP server uses stdout for JSON-RPC. Logging MUST go to stderr only. |
| **C-4** | Tool parameter names become JSON property names in the schema sent to the LLM. Parameter naming MUST be snake_case despite C# conventions. |
| **C-5** | The plugin's distribution is a `.zip` (the `.plugin` file). It excludes build artifacts and license-restricted binaries. |
| **C-6** | Inventor < 2025 (.NET Framework) is out of scope. Backporting would force compromises on every modern .NET 8 pattern. |

### 4.4 Assumptions

| ID | Assumption |
|---|---|
| **A-1** | Users have Inventor 2025+ installed when they build / use the MCP server. |
| **A-2** | The target Windows host has .NET 8 SDK available for builds. |
| **A-3** | The crash store is sized for **50–500 bundles**. Higher scale is not a current goal. |
| **A-4** | Users run one MCP server at a time per Claude session (concurrency on the client side, not the server). |
| **A-5** | Inventor add-in development happens on Windows. No cross-platform expectation for end users. |

---

## 5. Cross-cutting non-functional requirements

These apply to **every** feature. Per-feature NFR sections only list deltas / additions.

### 5.1 Performance

| ID | Requirement |
|---|---|
| **NFR-0.1** | A read-only MCP tool (no COM call) MUST return in < 100 ms P50, < 500 ms P99 on a reference dev machine. |
| **NFR-0.2** | A COM-driven MCP tool MUST return in < 1 s P50, < 5 s P99 when the target Inventor session is healthy. |
| **NFR-0.3** | The MCP server MUST start advertising tools (handshake complete) within 2 s of process launch. |
| **NFR-0.4** | Crash store queries MUST complete in < 1 s for ≤ 500 bundles. |

### 5.2 Reliability

| ID | Requirement |
|---|---|
| **NFR-0.5** | MCP tools MUST NOT throw across the JSON-RPC boundary. Failures MUST be reported as `Success=false` with a populated `Error` field. |
| **NFR-0.6** | COM lookup MUST attempt all three lookup tiers (HWND → moniker → ROT enum) and a reconnect-once before declaring a session lost. |
| **NFR-0.7** | A destructive operation (settings reset, project change with open docs) MUST gate on an explicit confirm or auto-detected blocker; default behavior MUST be safe. |
| **NFR-0.8** | The crash store schema MUST be backward-compatible — older stores MUST work after a plugin upgrade without manual migration. |

### 5.3 Compatibility

| ID | Requirement |
|---|---|
| **NFR-0.9** | The MCP server MUST target `net8.0-windows`. |
| **NFR-0.10** | The MCP server MUST support every Inventor 2025+ year version installed on the host, with `year_or_version` as a tie-breaker when multiple are present. |
| **NFR-0.11** | The server's csproj MUST compile against either the real `Autodesk.Inventor.Interop.dll` or the bundled `InventorInteropStub.cs` so non-Windows / non-Inventor CI can still verify the codebase. |

### 5.4 Security

| ID | Requirement |
|---|---|
| **NFR-0.12** | The MCP server MUST NOT execute arbitrary code received over the JSON-RPC channel. Tool parameters MUST be validated to typed values. |
| **NFR-0.13** | Operations that modify per-user state (registry writes, settings reset, project change) MUST log their intent and outcome to stderr at `Information` level or higher. |
| **NFR-0.14** | The plugin MUST NOT exfiltrate user data. Crash store stays local; no telemetry leaves the user's machine without an explicit user action. |

### 5.5 Maintainability

| ID | Requirement |
|---|---|
| **NFR-0.15** | The server codebase MUST build with `TreatWarningsAsErrors=true` and `AnalysisMode=Recommended`. Each suppression MUST cite an architectural reason. |
| **NFR-0.16** | Public types follow "one type per file" — every class, record, interface, struct, and enum lives in a file named for it. |
| **NFR-0.17** | C# classes use primary constructors with unwrapped parameter references; no manual `_field` assignment or null-checks where the language and call site cover it. |
| **NFR-0.18** | Code MUST use the `SysFile` / `SysPath` / `SysDirectory` aliases for `System.IO.*` in any file that touches it ([ARCHITECTURE.md §5.1](docs/ARCHITECTURE.md#51-inventorfile-shadows-systemiofile)). |

### 5.6 Observability

| ID | Requirement |
|---|---|
| **NFR-0.19** | Every MCP tool invocation MUST emit a structured log line to stderr including tool name, session_id (if applicable), success/failure, and elapsed ms. |
| **NFR-0.20** | Skill scripts MUST emit clear progress messages on stderr (Python scripts: `print(..., file=sys.stderr)`). |

### 5.7 Usability (for the LLM client)

| ID | Requirement |
|---|---|
| **NFR-0.21** | Every tool MUST have a `[Description]` attribute on the method, and every parameter MUST have a `[Description]` describing what acceptable values look like. |
| **NFR-0.22** | Error messages MUST be specific enough that the LLM can decide what to do next (retry with different args, surface to user, fall back). |
| **NFR-0.23** | When a tool surfaces an ambiguous-input case (e.g. multiple Inventor versions, multiple sessions), it MUST return the options as structured data, not free-text. |

---

## 6. Feature requirements

### 6.0 Feature dependency graph

```mermaid
flowchart TB
    subgraph Shared["Shared infrastructure (main branch)"]
        srv[Inventor.Mcp.Server skeleton]
        sess[SessionTools / InventorInstanceManager]
        det[Detection helpers]
        store[scripts/crash_store.py]
    end

    subgraph Diag["Diagnosis loop"]
        cer[inventor-cer-analyzer]
        trends[inventor-crash-trends]
    end

    subgraph Scaffold["Add-in dev loop"]
        scaf[inventor-addin-scaffold]
        addin[inventor-addin-manager]
        proj[inventor-project-editor]
        task[inventor-task-scheduler]
        reset[inventor-reset]
        pack[inventor-pack-and-go]
        ro[inventor-readonly-viewer]
    end

    cer --> store
    trends --> store

    addin --> sess
    proj --> sess
    task --> sess
    reset --> sess
    pack --> sess
    ro --> sess

    sess --> det
    sess --> srv

    cer -. fix patterns inform .-> scaf
    pack -. produces bundles<br/>often inspected with .-> ro
    cer -. flags add-ins .-> addin
    addin -. confirms scaffold output .-> scaf
```

### 6.0.1 Closed-loop workflow

The deliberate "loop" the plugin is designed around — a single CER bundle drives diagnosis, which informs a scaffold for the next add-in, which is then driven through the rest of the dev loop:

```mermaid
flowchart LR
    bundle[CER / WER bundle]
    analyzer[inventor-cer-analyzer]
    store[(crashes.db<br/>shared SQLite)]
    trends[inventor-crash-trends]
    dash[dashboard.html + TRENDS.md]
    scaf[inventor-addin-scaffold]
    proj[New add-in project]
    devLoop[Inventor dev loop:<br/>addin-manager, project-editor,<br/>task-scheduler, reset,<br/>pack-and-go, readonly-viewer]

    bundle --> analyzer
    analyzer -- ANALYSIS.md/.docx --> outA[Diagnosis]
    analyzer -- upsert --> store
    store --> trends
    trends --> dash
    outA --> scaf
    scaf --> proj
    proj --> devLoop
    devLoop -- new crashes --> bundle
```

---

### 6.1 inventor-cer-analyzer

Triage a single Autodesk Inventor 2025+ CER / WER crash bundle and produce a structured diagnosis (`ANALYSIS.md`, optional `.docx`).

#### 6.1.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-1.1** | Reduce the time to extract actionable findings from a CER bundle from days to minutes. |
| **BR-1.2** | Make every analysis reproducible and auditable — the human-readable report MUST sit next to a machine-readable `findings.json`. |
| **BR-1.3** | Prevent the LLM from hallucinating exception types, HRESULTs, or faulting binaries — the deterministic extraction script is the source of truth. |

#### 6.1.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-1.1** | The skill MUST trigger on attachments resembling a CER bundle (`*.dmp.zip`, `rawdata-t*.pb`, `Install.db`, `*.extra.zip`) or on explicit phrases ("Inventor crash", "CER bundle", "diagnose this dump"). |
| **FR-1.2** | The pipeline MUST extract the outer zip and the four nested `.extra.zip` / `.dmp.zip` archives. |
| **FR-1.3** | The pipeline MUST decode the minidump via `minidump-stackwalk --human` and the protobuf telemetry via `protoc --decode_raw`. |
| **FR-1.4** | The pipeline MUST query `Install.db` (SQLite) via the Python stdlib `sqlite3` module — no external SQL client dependency. |
| **FR-1.5** | The pipeline MUST cross-reference findings into a single `findings.json` whose schema is documented in `scripts/analyze_bundle.py`'s `Findings` dataclass. |
| **FR-1.6** | When `--db <path>` is provided, the pipeline MUST upsert findings into the crash store; re-analyzing the same bundle MUST update its row in place (keyed on bundle id). |
| **FR-1.7** | The skill MUST produce `ANALYSIS.md` from `references/report_template.md` filled in from `findings.json`. |
| **FR-1.8** | When the user requests it (or context implies a stakeholder-facing share), the skill MUST also produce `ANALYSIS.docx` via the `docx` skill. |
| **FR-1.9** | The skill MUST present `computer://` links to `ANALYSIS.md`, `findings.json`, and raw `stackwalk.txt` / `rawdata-t2.pb.decoded.txt` / `install_db.txt`. |
| **FR-1.10** | If `crash.exception_type` is null (no managed type name in the dump's strings), the report MUST NOT claim a type. It MUST say so explicitly and recommend better logging. |
| **FR-1.11** | The skill MUST install `minidump-stackwalk` and `protoc` idempotently via `scripts/setup_tools.sh` on first run; subsequent runs MUST be no-ops. |

#### 6.1.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-1.1** | The pipeline MUST complete in < 2 minutes for a bundle ≤ 50 MB on a typical dev machine. |
| **NFR-1.2** | Tool downloads MUST be sha256-verified. |
| **NFR-1.3** | Tools MUST be cached under `~/.cache/inventor-cer-analyzer/` to avoid re-downloads. |
| **NFR-1.4** | The report's "managed stack" section MUST be verbatim from `findings.json` — no paraphrasing, no frame reordering. |

#### 6.1.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-1.1** | Against a known-good Inventor 2025 CER bundle, the skill produces `findings.json` with non-null `product.version_label` and `crash.exception_code`. |
| **AC-1.2** | The `ANALYSIS.md` faulting-module path matches `findings.json` exactly (no hallucinations). |
| **AC-1.3** | With `--db <path>` passed, the bundle's row exists in the store after the run; a re-run on the same bundle updates the row rather than duplicating it. |
| **AC-1.4** | When `minidump-stackwalk` or `protoc` is unreachable, the skill surfaces a clear error mentioning the missing tool and exits non-zero (no fabricated findings). |
| **AC-1.5** | Skill benchmarks against three realistic prompts at ≥ 95 % pass rate (current measured: 100 %, baseline 59 %). |

#### 6.1.5 Dependencies

- `minidump-stackwalk` (rust-minidump) v0.26.1
- `protoc` (Google Protobuf) v28.3
- Python 3 with stdlib only (no external deps)
- Shared: `scripts/crash_store.py` (when `--db` is used)

#### 6.1.6 Out of scope

- Older Inventor (< 2025, .NET Framework) — flag, don't refuse.
- Reverse-engineering Autodesk's proprietary protobuf schemas beyond what `--decode_raw` exposes.
- Network-based bundle ingestion. Input is local files.

#### 6.1.7 Open questions / risks

- **R-1.1**: If Autodesk changes the CER bundle layout in a future Inventor version, the extraction logic may need updating. Mitigation: the pipeline is centralized in one script with clear assertions on expected file presence.

---

### 6.2 inventor-crash-trends

Aggregate the crash store across many bundles and produce a dashboard, a markdown trends report, and a Cowork live artifact.

#### 6.2.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-2.1** | Give support engineers a single, shareable view of "what's been crashing" across all ingested bundles, refreshable on demand. |
| **BR-2.2** | Drive prioritization conversations with data, not anecdote: top exception types, top faulting binaries, and version breakdown all answerable in one place. |

#### 6.2.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-2.1** | The skill MUST trigger on aggregation language ("trends", "dashboard", "roll-up", "which add-in is the worst", "what's been crashing this week"). |
| **FR-2.2** | The skill MUST read the shared `crashes.db` via the `crash_store.py` helpers — no inline SQL. |
| **FR-2.3** | The skill MUST produce three deliverables in one pass: `dashboard.html` (Chart.js, self-contained), `TRENDS.md` (with matplotlib PNGs), and a Cowork live artifact. |
| **FR-2.4** | The skill MUST install matplotlib lazily on first run via `pip install --break-system-packages matplotlib`. |
| **FR-2.5** | When the crash store is empty or missing, the skill MUST surface an empty-state response pointing the user at `inventor-cer-analyzer --db` and MUST NOT emit empty charts. |
| **FR-2.6** | The chat reply MUST lead with one-sentence-each summaries of the three biggest signals (top exception, top faulting binary, dominant version). |

#### 6.2.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-2.1** | The dashboard build MUST complete in < 30 s for a store of ≤ 500 bundles. |
| **NFR-2.2** | The HTML dashboard MUST be self-contained — opens with no network connection (Chart.js CDN reference acceptable; charts MUST still render the data without it via inline fallback). |
| **NFR-2.3** | All chart data values MUST be derived from `crash_store.py` query helpers; no ad-hoc SQL in `build_dashboard.py`. |

#### 6.2.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-2.1** | Against a populated store of ≥ 12 bundles, the skill emits all three deliverables; `summary.json` has `total_bundles > 0`; all three figure PNGs are non-zero bytes. |
| **AC-2.2** | `TRENDS.md` contains three resolvable `![](figures/*.png)` references. |
| **AC-2.3** | The Cowork artifact's create call returns without error and the artifact renders in chat. |
| **AC-2.4** | Against an empty / missing store, the skill emits a clear empty-state message and exits without producing partial outputs. |

#### 6.2.5 Dependencies

- Python 3 + `matplotlib` (auto-installed)
- Shared: `scripts/crash_store.py`
- A populated `crashes.db` produced by `inventor-cer-analyzer --db`

#### 6.2.6 Out of scope

- Live data streaming. The dashboard is a snapshot at run time.
- Time-series forecasting. Counts and breakdowns only.
- Integration with external dashboards (Confluence, Datadog). Output is files + Cowork artifact only.

#### 6.2.7 Open questions / risks

- **R-2.1**: With < 100 bundles, "trends" are sampling noise. The skill should note low confidence in the chat reply when N is small (implementation already does this).

---

### 6.3 inventor-addin-scaffold

Generate a production-quality Autodesk Inventor 2025+ add-in project: .NET 8, Clean Architecture, COM hosting, Serilog logging, xUnit tests, and the unhandled-exception handler trio baked into `Activate`.

#### 6.3.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-3.1** | New add-ins MUST start with the right shape — exception handlers wired, Clean Architecture layered, COM hosting configured — so day-one quality is the floor not the ceiling. |
| **BR-3.2** | The scaffold MUST encode the exception-handling patterns the analyzer's interpretation guide recommends, so the first crash in a scaffolded add-in self-diagnoses. |

#### 6.3.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-3.1** | The skill MUST trigger on phrasing implying "new add-in" / "scaffold" / "start an Inventor project". |
| **FR-3.2** | The skill MUST require: add-in name (PascalCase), output directory. Optional: vendor, description, installation scope (`per-machine` / `per-user`), GUID override, namespace override. |
| **FR-3.3** | The script MUST refuse to write into a non-empty output directory. |
| **FR-3.4** | The script MUST auto-generate a GUID unless `--guid` is passed; the GUID MUST be consistent between the `.addin` manifest (`ClassId`, `ClientId`) and the `[Guid(...)]` attribute on `StandardAddInServer`. |
| **FR-3.5** | The generated project MUST install handlers on `Application.Current.DispatcherUnhandledException`, `AppDomain.CurrentDomain.UnhandledException`, and `TaskScheduler.UnobservedTaskException` in `StandardAddInServer.Activate`. |
| **FR-3.6** | The generated example command MUST demonstrate boundary try/catch with `ex.ToString()` and pattern-matching `is not <Type>` casts (no C-style `(Type)x` casts). |
| **FR-3.7** | The Application layer MUST have no `Autodesk.Inventor.Interop` reference. The test project MUST target plain `net8.0` (no `-windows`). |
| **FR-3.8** | Logging MUST go to `%LOCALAPPDATA%\<Vendor>\<AddinName>\Logs\` via Serilog rolling-file sink (daily, retain 7 files), wired behind `ILogger<T>`. |
| **FR-3.9** | The generated README MUST include the build command and the install path. |

#### 6.3.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-3.1** | The generated project MUST compile on first try with `dotnet build` (verified during the scaffold's own validation step). |
| **NFR-3.2** | Template substitution MUST be 100 % — no `${Var}` placeholders left in the output. |

#### 6.3.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-3.1** | `<out>/<Name>/<Name>.csproj` exists and is not truncated. |
| **AC-3.2** | The .addin manifest's `ClassId` and `ClientId` match the `[Guid]` on `StandardAddInServer`. |
| **AC-3.3** | All three unhandled-exception handlers are present in `StandardAddInServer.cs`. |
| **AC-3.4** | `tests/<Name>.Tests/<Name>.Tests.csproj` targets `net8.0` (not `-windows`). |
| **AC-3.5** | A sample scaffold (e.g. `CTMLabeling`) compiles cleanly under `dotnet 8.0.421` (matches current validation history). |

#### 6.3.5 Dependencies

- Python 3 (scaffold script)
- .NET 8 SDK (for verifying the output compiles)
- Templates under `skills/inventor-addin-scaffold/templates/`

#### 6.3.6 Out of scope

- Vault-integrated add-ins. The scaffold is for standalone add-ins.
- Non-Clean-Architecture project shapes. If a user wants a different shape, they fork the templates.
- Alternative logging libraries. Serilog only; users swap post-scaffold if needed.

#### 6.3.7 Open questions / risks

- **R-3.1**: PascalCase name is sticky — namespace, assembly name, ribbon panel id, COM ProgId all derive from it. The skill MUST confirm with the user before scaffolding.

---

### 6.4 inventor-addin-manager

Programmatic enable / disable / list / inspect for Inventor add-ins — wraps the registry + COM surface that `AddInMgr.exe` exposes.

#### 6.4.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-4.1** | Add-in load behavior MUST be scriptable so workstation provisioning and post-crash quarantine can be automated. |
| **BR-4.2** | Hot-toggle during development MUST not require restarting Inventor. |

#### 6.4.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-4.1** | `inventor_addins_list` MUST return every registered add-in joined with manifest data: ClassId, DisplayName, Description, LoadBehavior, LoadsOnStartup, Assembly, AssemblyExists, Manifest, IsLoadedRightNow. |
| **FR-4.2** | `inventor_addins_list` with `session_id` MUST also report the live `Loaded` state for that session. |
| **FR-4.3** | `inventor_addins_set_load_behavior` MUST write the persistent `LoadBehavior` DWORD (`0` / `1` / `3`) to `HKCU\Software\Autodesk\Inventor\Addins\<ClassId>\LoadBehavior`. No session required. |
| **FR-4.4** | `inventor_addins_hot_toggle` MUST call `ApplicationAddIns.ItemById(<class_id>).Load()` or `.Unload()` on the named session. |
| **FR-4.5** | `include_orphaned` MUST surface entries whose registry key exists but `.addin` manifest does not. |
| **FR-4.6** | The skill MUST also document the GUI fallback (`AddInMgr.exe`) and PowerShell registry / COM snippets. |

#### 6.4.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-4.1** | `inventor_addins_list` MUST return in < 1 s for ≤ 100 registered add-ins. |
| **NFR-4.2** | Registry writes MUST be atomic (single-key writes; no multi-step write that could leave the registry in an intermediate state). |

#### 6.4.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-4.1** | Against a real Inventor 2025 install, `inventor_addins_list` returns a count > 0 with at least one entry's `LoadsOnStartup` matching the Add-In Manager dialog's checkbox. |
| **AC-4.2** | After `inventor_addins_set_load_behavior` with `behavior: 3`, the registry value equals `3` and the next Inventor launch loads the add-in. |
| **AC-4.3** | After `inventor_addins_hot_toggle` with `loaded: true`, `ApplicationAddIns.ItemById(<id>).Loaded` returns `true` without an Inventor restart. |

#### 6.4.5 Dependencies

- Shared: `SessionTools` / `InventorInstanceManager` (for hot-toggle)
- `Tools/AddInTools.cs` (the per-feature server class)
- HKCU registry access

#### 6.4.6 Out of scope

- Per-Inventor-version `LoadBehavior` (the `Addins` registry key is version-agnostic — confirmed Autodesk design).
- Add-in installation. This tool toggles installed add-ins; installation is a separate concern.

#### 6.4.7 Open questions / risks

- **R-4.1**: Some Inventor versions may add new `LoadBehavior` values beyond `{0, 1, 3}`. The tool accepts and round-trips any DWORD but only documents the canonical three.

---

### 6.5 inventor-project-editor

Manage Inventor `.ipj` project files — create, edit search paths, switch active project, configure Vault settings. Wraps `DesignProjectManager` (COM) and `Ipj.exe` (GUI).

#### 6.5.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-5.1** | Project setup MUST be scriptable so workstation provisioning and per-customer environments can be automated. |
| **BR-5.2** | The 95 % case of "Inventor can't find a referenced file" (wrong project active) MUST be diagnosable and fixable from a single skill. |

#### 6.5.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-5.1** | `inventor_projects_list` MUST return all projects the session knows about. |
| **FR-5.2** | `inventor_project_active_get` MUST return the active project with `FullFileName`, `IsActive`, `IsVaultProject`, `WorkspacePath`, `LibrarySearchPaths[]`, `WorkgroupSearchPaths[]`. |
| **FR-5.3** | `inventor_project_active_set` MUST register the `.ipj` if not already known and set it active. |
| **FR-5.4** | `inventor_project_active_set` MUST surface a clear error (with hint to close docs) when Inventor refuses due to open documents. |
| **FR-5.5** | `inventor_project_create` MUST accept name, project folder, and optional workspace / library / workgroup paths (each as `Name\|Path`). |
| **FR-5.6** | `inventor_project_create` with `make_active: true` (default) MUST set the created project as active. |
| **FR-5.7** | `inventor_project_editor_open` MUST launch `Ipj.exe` (optionally with `ipj_path`), no session required. |

#### 6.5.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-5.1** | Project creation MUST persist via `project.Save()` — the tool MUST never return Success without writing the `.ipj`. |
| **NFR-5.2** | Search-path additions MUST be deduplicated by name (Inventor enforces uniqueness; the tool MUST not produce input that violates it). |

#### 6.5.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-5.1** | `inventor_project_active_get` returns the user's active project with non-empty `WorkspacePath`. |
| **AC-5.2** | `inventor_project_create` produces a valid `.ipj` on disk whose XML opens cleanly in the Project Editor. |
| **AC-5.3** | Setting a project active with open documents returns a structured error referencing the open-doc condition. |

#### 6.5.5 Dependencies

- Shared: `SessionTools` / `InventorInstanceManager` (all COM-driven tools)
- `Tools/ProjectTools.cs`
- `Ipj.exe` (resolved via `InventorBinaries`)

#### 6.5.6 Out of scope

- Vault project creation (`IsVaultProject=true`). Out of scope for v0.4.0 (see ROADMAP §4).
- Direct XML edits of `.ipj`. Tool goes through `DesignProjectManager` to preserve invariants.

#### 6.5.7 Open questions / risks

- **R-5.1**: `CreateNewProject`'s `ParentProjects` argument quirks ([ARCHITECTURE.md §5.7](docs/ARCHITECTURE.md#57-projecttoolscreatenewproject-parentprojects-argument)) — the tool MUST always pass `null` for standalone projects.

---

### 6.6 inventor-task-scheduler

Author and run Inventor Task Scheduler jobs (`.its`) for batch operations — exports, migrations, custom Apprentice tasks. Wraps `TaskScheduler.exe`.

#### 6.6.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-6.1** | Bulk file operations MUST be dispatchable from automation, not just the GUI. |
| **BR-6.2** | Authoring MUST stay in the GUI (the `.its` schema is undocumented and version-sensitive) — the MCP MUST avoid generating `.its` from scratch. |

#### 6.6.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-6.1** | `inventor_task_scheduler_open` MUST launch the Task Scheduler GUI, optionally with an `.its` pre-loaded. |
| **FR-6.2** | `inventor_task_scheduler_run` with `wait_for_exit: false` (default) MUST return immediately after dispatch. |
| **FR-6.3** | `inventor_task_scheduler_run` with `wait_for_exit: true` MUST block until exit or `timeout_seconds`; `TimedOut` MUST distinguish the cases. |
| **FR-6.4** | `inventor_task_scheduler_logs_list` MUST list logs from `%LOCALAPPDATA%\Autodesk\Inventor\<version>\TaskScheduler\` most-recent first, with `limit` (default 25). |
| **FR-6.5** | The skill MUST document the GUI-first authoring flow and explicitly recommend against generating `.its` from scratch. |

#### 6.6.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-6.1** | The dispatcher MUST not require an Inventor session (the scheduler manages its own Inventor lifecycle). |
| **NFR-6.2** | Log listing MUST handle missing folders gracefully (no exception; empty result). |

#### 6.6.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-6.1** | `inventor_task_scheduler_logs_list` returns logs or correctly reports "no tasks have run". |
| **AC-6.2** | `inventor_task_scheduler_run` with `wait_for_exit: true` against a small known-good `.its` returns `Success=true` with the expected `ExitCode`. |

#### 6.6.5 Dependencies

- `TaskScheduler.exe` (resolved via `InventorBinaries`)
- `Tools/TaskSchedulerTools.cs`

#### 6.6.6 Out of scope

- Authoring `.its` files. GUI-only.
- Custom Apprentice task type implementations. Documented; not exposed.

#### 6.6.7 Open questions / risks

- **R-6.1**: The fully headless invocation flag (`/run`, `/silent`?) is not verified across all Inventor versions. The skill documents this honestly and recommends Windows Task Scheduler integration for unattended runs.

---

### 6.7 inventor-reset

Reset per-user Inventor settings via `InventorReset.exe`. Destructive — the workflow gates on explicit confirm and a backup step.

#### 6.7.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-7.1** | Recovery from corrupted settings MUST be a one-flow operation that's safe by default (backup-first, confirm-required). |
| **BR-7.2** | Settings reset MUST never destroy user data (projects, libraries, documents) — only per-user app state. |

#### 6.7.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-7.1** | `inventor_reset_paths_list` MUST report the per-user settings folder path, existence, total size in bytes, and file count. |
| **FR-7.2** | `inventor_reset_backup` MUST copy the settings folder to a timestamped backup directory (default `%USERPROFILE%\Desktop\InventorSettings-backup-<YYYYMMDD-HHMMSS>`). |
| **FR-7.3** | `inventor_reset_run` without `confirm: true` MUST return a dry-run report (exe path, blocking processes) and MUST NOT execute the reset. |
| **FR-7.4** | `inventor_reset_run` with `confirm: true` MUST launch `InventorReset.exe`. |
| **FR-7.5** | The tool MUST refuse to execute if `Inventor.exe` or `InventorReset.exe` is already running, listing the blocking processes. |

#### 6.7.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-7.1** | The reset operation MUST NOT modify settings directly — only delegate to the vendor binary. |
| **NFR-7.2** | Backup MUST complete in < 30 s for a settings folder ≤ 500 MB. |

#### 6.7.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-7.1** | `inventor_reset_paths_list` returns `SettingsFolder` with `Exists=true` and `SizeBytes > 0` on a normal install. |
| **AC-7.2** | `inventor_reset_run` without `confirm` returns `DryRunMode=true` and does not start `InventorReset.exe`. |
| **AC-7.3** | When Inventor is running, `inventor_reset_run` with `confirm: true` returns `Success=false` with the blocking process listed. |
| **AC-7.4** | After a successful reset, `inventor_reset_paths_list` shows the folder re-created with a recent `LastWriteTime`. |

#### 6.7.5 Dependencies

- `InventorReset.exe` (resolved via `InventorBinaries`)
- `Tools/ResetTools.cs`

#### 6.7.6 Out of scope

- Resetting per-machine state, license info, or registry HKLM keys.
- Granular reset (specific subfolders / settings only). The vendor binary's scopes are all-or-nothing per category.

#### 6.7.7 Open questions / risks

- **R-7.1**: `InventorReset.exe`'s exact CLI surface for unattended use is version-specific and not fully verified. The skill documents this honestly.

---

### 6.8 inventor-pack-and-go

Bundle a document with every file it references, into a self-contained archive folder. Wraps `DTCPexe.exe` (GUI) and the `PackAndGoTool` COM surface.

#### 6.8.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-8.1** | Sharing or archiving an Inventor model with its full reference graph MUST be doable from one tool call. |
| **BR-8.2** | The preview step MUST let the user confirm scope before triggering the copy — assemblies can drag in hundreds of MB of Content Center. |

#### 6.8.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-8.1** | `inventor_pack_and_go_preview` MUST walk the reference graph and return `FilesToInclude[]` + `Count` without copying anything. |
| **FR-8.2** | `inventor_pack_and_go_run` MUST copy the resolved files to `destination_folder` and rewrite references in the copies to point at the local copies. |
| **FR-8.3** | Boolean options MUST control inclusion: `include_libraries`, `include_content_center`, `include_linked`, `keep_folder_hierarchy`. |
| **FR-8.4** | `inventor_pack_and_go_dialog_open` MUST launch `DTCPexe.exe` for manual interaction. No session required. |

#### 6.8.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-8.1** | The preview MUST not modify the filesystem under any circumstance. |
| **NFR-8.2** | Default `keep_folder_hierarchy` SHOULD be `true` to avoid filename collisions in complex assemblies. |

#### 6.8.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-8.1** | `inventor_pack_and_go_preview` on a tiny `.iam` returns `FilesToInclude > 0`. |
| **AC-8.2** | `inventor_pack_and_go_run` on the same `.iam` produces a folder whose top-level document opens cleanly in `InvRO.exe`. |
| **AC-8.3** | The packed bundle includes a freshly-generated `.ipj` that points at the bundled paths. |

#### 6.8.5 Dependencies

- Shared: `SessionTools` / `InventorInstanceManager`
- `Tools/PackAndGoTools.cs`
- `DTCPexe.exe` (resolved via `InventorBinaries`)

#### 6.8.6 Out of scope

- Bundling custom add-in `.addin` manifests automatically. Users do this manually for CER repros.
- iLogic rule libraries (configurable on the COM surface; not currently a parameter).

#### 6.8.7 Open questions / risks

- **R-8.1**: Pack and Go consumes a full license seat for the duration of the run; batched / scripted pack-and-go SHOULD pair with Task Scheduler to release the seat between docs.

---

### 6.9 inventor-readonly-viewer

Open Inventor documents in read-only mode (`InvRO.exe`) — full visual fidelity, no save/edit, uses a lighter license tier.

#### 6.9.1 Business requirements

| ID | Requirement |
|---|---|
| **BR-9.1** | Previewing models MUST not consume a full license seat — viewer-tier licensing MUST be the default for inspection workflows. |
| **BR-9.2** | Verifying a Pack-and-Go bundle MUST be a one-step action (open the bundled doc in InvRO and confirm references resolve). |

#### 6.9.2 Functional requirements

| ID | Requirement |
|---|---|
| **FR-9.1** | `inventor_readonly_open` MUST launch `InvRO.exe` with an optional `document_path`. |
| **FR-9.2** | `inventor_readonly_open` with no `document_path` MUST launch into the empty viewer environment. |
| **FR-9.3** | `inventor_readonly_info` MUST return the `InvRO.exe` path, `FileVersion`, `ProductName`, and `FileDescription` so callers can distinguish viewer from full Inventor at runtime. |
| **FR-9.4** | Both tools MUST accept `year_or_version` to pin a specific Inventor year. |

#### 6.9.3 Non-functional requirements

| ID | Requirement |
|---|---|
| **NFR-9.1** | The tools MUST not require an MCP-managed Inventor session — they shell out to the binary directly. |

#### 6.9.4 Acceptance criteria

| ID | Criterion |
|---|---|
| **AC-9.1** | `inventor_readonly_info` returns `FileDescription` containing `"Read-only Mode"`. |
| **AC-9.2** | `inventor_readonly_open` with a valid `.iam` launches `InvRO.exe` and returns its `ProcessId`. |

#### 6.9.5 Dependencies

- `InvRO.exe` (resolved via `InventorBinaries`)
- `Tools/ReadOnlyViewerTools.cs`

#### 6.9.6 Out of scope

- Save / edit operations (Inventor's read-only mode blocks these by design).
- iLogic rule execution (also blocked by read-only mode).
- Per-extension file association (documented as PowerShell snippet; not an MCP tool).

#### 6.9.7 Open questions / risks

- **R-9.1**: Whether viewer launches consume a network license seat varies by license configuration. The tool documents this honestly.

---

## 7. Shared infrastructure requirements

### 7.1 MCP server (`Inventor.Mcp.Server`)

| ID | Requirement |
|---|---|
| **NFR-S.1** | The server MUST be a single-file self-contained .NET 8 executable produced by `dotnet publish -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true`. |
| **NFR-S.2** | The server MUST run on STA via `[STAThread] Main`. |
| **NFR-S.3** | The server MUST route all logging to stderr; stdout is reserved for JSON-RPC. |
| **NFR-S.4** | The server MUST register `InventorInstanceManager` as a singleton via the DI container. |
| **NFR-S.5** | The server MUST register every tool class via `.WithTools<T>()` in `Program.cs`; new features add their registration line as part of their PR. |

### 7.2 Session management (`InventorInstanceManager`)

| ID | Requirement |
|---|---|
| **FR-S.1** | The manager MUST identify sessions by GUID. |
| **FR-S.2** | The manager MUST support `Start` (launch new Inventor.exe), `Adopt` (bind to an existing PID), `List` (enumerate managed sessions), and `Terminate` (revoke + close). |
| **FR-S.3** | On `Start`, the manager MUST register the new process in the ROT under the moniker `Inventor.Application.{PID}` with `ROTFLAGS_REGISTRATIONKEEPSALIVE`. |
| **FR-S.4** | On `Terminate`, the manager MUST revoke the ROT registration before releasing the COM reference. |
| **FR-S.5** | The manager's `ConnectToApplication` MUST attempt the 3 lookup tiers (HWND → moniker → ROT enumeration) and apply a cheap health probe at each tier. |
| **FR-S.6** | On a stale reference, the manager MUST reconnect once before reporting the session lost. |
| **NFR-S.6** | The health probe MUST cost < 50 ms in the healthy path. |

### 7.3 Crash store (`scripts/crash_store.py`)

| ID | Requirement |
|---|---|
| **FR-S.7** | The store MUST expose: `open_store`, `upsert_findings`, `total_bundles`, `top_exception_types`, `top_faulting_modules`, `version_breakdown`, `list_bundles`. |
| **FR-S.8** | `upsert_findings` MUST be keyed by `bundle.id`; re-analyzing the same bundle MUST update the row in place. |
| **FR-S.9** | The store MUST preserve the full `findings.json` as a column so denormalized projections can be re-derived without re-ingestion. |
| **NFR-S.7** | The store MUST be a single SQLite file using Python's stdlib `sqlite3` (no external Python deps). |
| **NFR-S.8** | Schema changes MUST be idempotent (`CREATE IF NOT EXISTS`); older DBs MUST survive a plugin upgrade without manual migration. |
| **NFR-S.9** | Indexes MUST exist on `exception_type`, `faulting_module_name`, `product_version_label`, `crash_time_utc` to keep top-N queries fast. |

---

## 8. Release & versioning strategy

| ID | Requirement |
|---|---|
| **REL-1** | The plugin uses semantic versioning per [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). |
| **REL-2** | The plugin's `version` is the source of truth in `.claude-plugin/plugin.json` and MUST be incremented as part of any merging PR that ships a user-visible change. |
| **REL-3** | Each feature lives on its own `feature/<skill-name>` branch off `main` (see [CONTRIBUTING.md](CONTRIBUTING.md) §1). Features land via squash-merge into `main`, each merge bumping the appropriate semver component. |
| **REL-4** | Tags `v<major>.<minor>.<patch>` MUST be pushed for every shipped version. |
| **REL-5** | The MCP tool surface (22 tools today) is part of the stable contract: renames and removals require a major-version bump. Additive changes (new optional params, new tools) are minor or patch. |

---

## 9. Traceability matrix

How features map to deliverables, tool calls, and verification.

| Feature # | Feature | Skill folder | Server tool class | MCP tools | Verification (AC group) |
|---|---|---|---|---|---|
| 0 | Cross-cutting infra | — | `SessionTools` | `inventor_versions_list`, `inventor_session_*` (5 tools) | NFR-0.* in §5, FR-S.* in §7 |
| 1 | inventor-cer-analyzer | `skills/inventor-cer-analyzer/` | (none — Python script) | (none) | AC-1.1 .. AC-1.5 |
| 2 | inventor-crash-trends | `skills/inventor-crash-trends/` | (none — Python script) | (none) | AC-2.1 .. AC-2.4 |
| 3 | inventor-addin-scaffold | `skills/inventor-addin-scaffold/` | (none — Python script) | (none) | AC-3.1 .. AC-3.5 |
| 4 | inventor-addin-manager | `skills/inventor-addin-manager/` | `Tools/AddInTools.cs` | `inventor_addins_list`, `_set_load_behavior`, `_hot_toggle` | AC-4.1 .. AC-4.3 |
| 5 | inventor-project-editor | `skills/inventor-project-editor/` | `Tools/ProjectTools.cs` | `inventor_projects_list`, `_project_active_get/_set`, `_project_create`, `_project_editor_open` | AC-5.1 .. AC-5.3 |
| 6 | inventor-task-scheduler | `skills/inventor-task-scheduler/` | `Tools/TaskSchedulerTools.cs` | `inventor_task_scheduler_open/_run/_logs_list` | AC-6.1 .. AC-6.2 |
| 7 | inventor-reset | `skills/inventor-reset/` | `Tools/ResetTools.cs` | `inventor_reset_paths_list/_backup/_run` | AC-7.1 .. AC-7.4 |
| 8 | inventor-pack-and-go | `skills/inventor-pack-and-go/` | `Tools/PackAndGoTools.cs` | `inventor_pack_and_go_preview/_run/_dialog_open` | AC-8.1 .. AC-8.3 |
| 9 | inventor-readonly-viewer | `skills/inventor-readonly-viewer/` | `Tools/ReadOnlyViewerTools.cs` | `inventor_readonly_open/_info` | AC-9.1 .. AC-9.2 |

For the full per-tool API contract, see [docs/API.md](docs/API.md).

---

## 10. Document change control

| Field | Value |
|---|---|
| Owner | Addam Boord (addamboord@gmail.com) |
| Reviewers | TBD per PR |
| Update cadence | This document is updated as part of any PR that changes feature scope, business value, or acceptance criteria. |
| Versioning | The doc's version (top of file) matches the plugin's `.claude-plugin/plugin.json` version when the doc is in sync. Draft revisions append `-draft`. |
| Source of truth | This file in the `main` branch is canonical. Feature branches MAY contain proposed edits ahead of merge; merges to `main` settle the spec. |

### 10.1 Change log

| Date | Version | Summary | Author |
|---|---|---|---|
| 2026-05-20 | 0.4.0-draft | Initial feature-by-feature requirements spec, derived from prior monolithic scope doc and per-skill SKILL.md content. | Addam Boord |
