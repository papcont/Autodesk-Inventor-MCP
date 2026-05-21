---
name: inventor-cer-analyzer
license: Apache-2.0
compatibility: Requires Python 3.10+; downloads minidump-stackwalk (rust-minidump) and protoc on first run via scripts/setup_tools.sh.
description: >
  Diagnose an Autodesk Inventor 2025+ (.NET 8) crash bundle — the zip Autodesk
  CER / Microsoft WER produces after Inventor crashes. Decodes the minidump,
  parses the protobuf telemetry to recover the managed stack, queries
  Install.db, and writes ANALYSIS.md (plus optional ANALYSIS.docx) naming the
  exception type, faulting binary, environment, and fix recommendations.

  Trigger whenever a user attaches a zip containing Inventor*.dmp(.zip),
  rawdata-t*.pb, graphic-data-t*.pb, Install.db, or *.extra.zip files, or says
  "Inventor crash", "CER bundle", "WER bundle", "Inventor dump", "Autodesk
  crash", "Inventor crashed", or asks to diagnose/analyze/triage an Inventor
  crash. Even bare "analyze this zip" should fire when the zip is a CER bundle.

  Scope is Inventor 2025+ (CoreCLR, CER 7.2.x). For older Inventor or other
  Autodesk products, flag the mismatch and proceed with caveats.
---

# Inventor CER Analyzer

Triage an Autodesk Inventor CER bundle end-to-end and produce a structured
diagnosis. The deterministic work — extracting archives, walking the minidump,
decoding Autodesk's protobufs, querying Install.db — lives in
`scripts/analyze_bundle.py`. This document tells you how to drive that
pipeline and turn its `findings.json` into a high-quality report.

## When to use this skill

Trigger on the conditions in the description. The cheapest signal is the
bundle's contents: an Inventor CER bundle looks like

```
<numeric-id>.zip
└── <numeric-id>/
    ├── Inventor<...>.dmp.zip          ← Windows minidump
    ├── Inventor<...>.txt.extra.zip    ← GDI/USER counters
    ├── Summary.log.extra.zip          ← ODIS installer log
    ├── Install.db.extra.zip           ← SQLite install inventory
    ├── rawdata-t1.pb, rawdata-t2.pb   ← Protobuf telemetry (the gold)
    └── graphic-data-t1.pb             ← GPU/D3D telemetry
```

The protobuf telemetry — specifically `rawdata-t2.pb` — is the single most
valuable artifact: Autodesk's CER client serializes the full managed
stack trace, command/request history, GDI/USER counters, and the active
document path into XML inside the `RP/AppCData` field. The minidump is
secondary; it gives loaded modules and (sometimes) the exception type
string, but the protobuf has already done most of the work for us.

## Procedure

The pipeline is one Python script. You run it, read its `findings.json`,
then write the report from the template. Don't reinvent the extraction or
parsing logic — it's already in the script and changing it risks subtle bugs
(e.g., the nested-zip layout, the Autodesk XML escape rules).

### Step 1: Verify tooling is present (idempotent)

The pipeline needs `minidump-stackwalk` (rust-minidump) and `protoc` (Google
Protobuf). They install on demand from official GitHub releases, cached
under `~/.cache/inventor-cer-analyzer/`. `minidump-stackwalk` is sha256-verified
against the release's `SHA256SUMS` file; `protoc` releases don't publish a
checksums file, so the install logs that it's skipping verification.

The installer is cross-platform — it detects the host OS (Windows / Linux /
macOS) and pulls the matching binaries. Run:

```bash
python3 scripts/setup_tools.py
```

This is safe to call every time — it's a no-op if the tools are already
present and current. It prints the resolved paths and exits non-zero on
failure.

If `setup_tools.py` can't reach the GitHub release URLs (offline / firewalled
sandbox), tell the user what's missing and stop. Don't try to fall back to
parsing the minidump by hand — the result will be unreliable.

### Step 2: Run the analyzer

```bash
python3 scripts/analyze_bundle.py \
    --bundle <path-to-CER-zip> \
    --out <output-directory> \
    [--db <path-to-crashes.db>]
```

The script:

1. Extracts the outer zip and the four nested `.extra.zip` / `.dmp.zip` archives.
2. Runs `minidump-stackwalk --human` → `stackwalk.txt`.
3. Runs `protoc --decode_raw` on each `.pb` → `*.decoded.txt`.
4. Opens `Install.db` with Python's `sqlite3` (stdlib) → `install_db.txt`.
5. Greps the dump for managed exception type strings and the faulting binary path.
6. Cross-references everything into `findings.json` (the structured summary).
7. Stages the raw extracted artifacts under `<out>/extracted/` and analysis under `<out>/analysis/`.
8. **If `--db <path>` is given**, upserts the findings into the plugin's shared
   crash store (a SQLite database). Re-analyzing the same bundle updates its
   row in place — bundles are keyed by their numeric id, so duplicates are
   impossible. The store schema lives in the plugin-level `crash_store.py`
   (see its module docstring + the `bundles` table definition).

### Step 2a (optional): accumulate for trend analysis

The `--db` flag is optional. Two cases:

- **Single bundle, no follow-up planned.** Skip `--db`. The diagnosis lands in
  `findings.json` and `ANALYSIS.md`; nothing else is needed.
- **More than one bundle, or the user might add bundles later.** Pass `--db
  <workspace>/crashes.db`. By convention the store lives at the workspace
  root. Subsequent runs against the same `crashes.db` accumulate findings
  without duplicates (re-analyzing a bundle updates its row in place).

If the user already has a `crashes.db` in their workspace, pass `--db` even
for a one-off run — keeping the store populated lets a future aggregation
skill build a cross-bundle dashboard over the full history.

If the script fails, **read its stderr** — common failure modes are handled
inline in `scripts/analyze_bundle.py` and printed clearly. Don't catch and
ignore.

### Step 3: Read `findings.json`

It is the source of truth for the report. The schema is documented in the
script itself (see the `Findings` dataclass) but the fields you'll always
have are:

| Field | What it is |
|---|---|
| `bundle.id`, `bundle.crash_time_utc` | Bundle identity |
| `product.name`, `product.version_label`, `product.build` | Inventor build |
| `runtime.clr_version`, `runtime.dotnet_runtime_installed` | .NET versions |
| `crash.exception_code` | Always `0xE0434352` for managed exceptions |
| `crash.exception_type` | e.g. `System.InvalidCastException` (from strings scan; may be null) |
| `crash.exception_message` | The exception's `.Message` text, recovered from the `RP/AppCData` XML (may be null on impoverished bundles) |
| `crash.managed_stack` | The CLR stack frames from `rawdata-t2.pb` |
| `crash.faulting_module_path` | Path to the offending DLL (from strings scan) |
| `runtime.last_command`, `runtime.last_request` | What the user did right before crash |
| `runtime.active_document` | Path to the open .ipt/.iam/.idw at crash time |
| `runtime.handles` | GDI/USER counters (start, at crash, peak) |
| `runtime.crashes_counter`, `runtime.session_*` | Recurrence indicators |
| `modules.autodesk[]`, `modules.dotnet[]`, `modules.third_party[]` | Bucketed module list |
| `install.bundles[]`, `install.applications[]` | Authoritative inventory |

If `crash.exception_type` is null, that means the strings scan didn't find a
managed exception type name in the (small) code-segs dump. Don't make one up.
Say so in the report and recommend the user enable better logging in their
add-in (see "Troubleshooting" below).

### Step 4: Write ANALYSIS.md from the template

Read `references/report_template.md` and fill it in from `findings.json`.
The template is the same shape as the report we worked off in the original
session — TL;DR, environment, diagnosis, hypotheses, fix recommendations,
files staged, open questions. Don't restructure it without reason; the shape
is deliberately consistent so a reviewer can scan many reports quickly.

Two places in the template require judgment (LLM, not just template-fill):

1. **"Why it likely happened (hypotheses)"** — given `crash.exception_type`,
   `crash.managed_stack`, the last command/request, and which add-in is faulting,
   list 2-4 ranked hypotheses. Use `references/interpretation_guide.md` —
   it's a cheat sheet from exception type + context → typical cause.

2. **"Fix recommendations"** — be specific and code-shaped. For a WPF button
   handler that escapes an exception (the canonical case), show the `try/catch`
   pattern AND the process-wide `DispatcherUnhandledException` /
   `AppDomain.CurrentDomain.UnhandledException` / `TaskScheduler.UnobservedTaskException`
   trio. The interpretation guide has copy-pasteable snippets for the common cases.

Save as `<out>/ANALYSIS.md`.

### Step 5: Optional — produce ANALYSIS.docx for stakeholders

If the user asked for a .docx (or if the report will be shared with PMs /
customers — read the room), invoke the `docx` skill to convert the .md to
.docx. Don't redo the analysis; just convert.

### Step 6: Present the deliverables

Surface computer:// links to:

1. `ANALYSIS.md` (always)
2. `ANALYSIS.docx` (if produced)
3. `findings.json` (so the user can audit your synthesis)
4. The raw `stackwalk.txt`, `rawdata-t2.pb.decoded.txt`, `install_db.txt` (so a senior eng can verify)

Keep the summary text short — a 5-7 line headline with the exception type, the
faulting binary, and the recurrence indicator. The user can open the report for
the rest.

## Verification

Before declaring done, sanity check:

- [ ] `findings.json` exists and has non-null `product.version_label` and `crash.exception_code`
- [ ] The managed stack in the report matches `findings.json` — don't paraphrase frame names
- [ ] If `findings.json` says `crash.exception_type` is null, the report doesn't claim a type
- [ ] The faulting module path in the report is taken verbatim from `findings.json` (no hallucinated paths)
- [ ] Files are staged in the user's workspace folder, not just the sandbox tmp

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `setup_tools.sh` fails with HTTP 4xx/5xx | Sandbox firewalled or release URL moved | Print the URLs the script tried, ask the user to install minidump-stackwalk + protoc manually and set `PATH` |
| `minidump-stackwalk` errors with "header magic mismatch" | The file passed isn't a minidump (probably the wrong nested zip wasn't unpacked) | Run `file <path>`; must say `Mini DuMP crash report`. If not, the extraction failed — re-run `analyze_bundle.py --bundle` |
| `findings.json` has `crash.exception_type: null` | The exception message lived on the managed heap, and this dump is `MiniDumpWithCodeSegs` (no heap) | Normal limitation. Recommend the user add explicit try/catch + `DispatcherUnhandledException` handlers in the faulting add-in so the next crash captures the message |
| `findings.json.crash.managed_stack` is empty | `rawdata-t2.pb` didn't contain `RP/AppCData` (old CER client?) | Fall back to module list + stackwalk to identify which add-in faulted. Note the gap in the report |
| Active document path contains backslashes that break markdown rendering | Windows paths in `.md` | The template uses fenced code blocks for paths — keep them in code blocks, don't inline |
| 3rd-party add-in loaded but stack trace points to Inventor's own DLL | Likely an event handler subscribed by the add-in firing on an Inventor thread | Look at `modules.third_party[]` and recommend the user disable add-ins one at a time |

## Escalation

If you can't determine an exception type AND the managed stack is empty AND
the recurrence counter is high (≥10 crashes), the bundle is impoverished.
Recommend the user capture a **full-memory dump** with `procdump -e -ma` next
time the crash reproduces, and offer to analyze that dump if they can share it.
Don't fabricate findings from a thin bundle.

## Reference files

When you need depth beyond what SKILL.md gives you, read these in order:

- `references/report_template.md` — the exact ANALYSIS.md skeleton to fill in
- `references/interpretation_guide.md` — exception type + context → likely cause cheat sheet, plus copy-pasteable fix patterns (try/catch, Dispatcher handlers, etc.)
- `references/known_modules.md` — what each common Autodesk / 3rd-party DLL means when it shows up in the module list (e.g. AnarkCoreInventorAddIn = 3rd party visualization add-in)

## Tips

- The protobuf is more authoritative than the minidump for the managed stack. Trust `RP/AppCData` first.
- A `MANAGED_EXCEPTION_CODE_V4` crash whose top native frame is `KERNELBASE!RaiseException` is the **CLR bridge**, not the bug. Don't waste lines describing it as if it were the fault.
- The handle (GDI/USER) trend is a *separate* finding worth surfacing even when it isn't the proximate cause. Recurring crashes plus rising handle counts usually point at the same root cause (a leaky add-in window).
- If recurrence is high (≥10 crashes in counter), say so prominently. The user almost certainly has a reproducible case and that changes the fix priority.
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       