# ANALYSIS.md Template

Fill in this template from `findings.json` after running `analyze_bundle.py`.
The shape is deliberately consistent across bundles — a reviewer should be
able to compare two ANALYSIS.md files side by side without their eyes having
to remap structure.

Substitute `{{...}}` placeholders with values from `findings.json`. Leave a
section empty (with a one-line note) if the corresponding finding is null —
**don't fabricate**.

---

```markdown
# Inventor CER Bundle {{bundle.id}} — Analysis

**Source archive:** `{{path/to/input.zip}}`
**Crash time:** {{bundle.crash_time_utc}}
**Analyst:** Claude (Inventor CER Analyzer skill), {{today}}

---

## TL;DR

{{One paragraph, 3-5 sentences. Lead with the exception type and the
faulting binary. If exception_type is null, say so explicitly. Mention
the recurrence counter if ≥ 5. Example:}}

An unhandled **`{{crash.exception_type}}`** was thrown from
**`{{first managed_stack frame's symbol}}`**, a method in
`{{basename of crash.faulting_module_path}}` — a custom Inventor add-in
loaded from `{{dirname of crash.faulting_module_path}}`. The CLR rethrew
it as SEH `{{crash.exception_code}}` and took Inventor down. This was
crash #{{crashes_counter + 1}} in the accumulated counter window —
{{interpret: "clearly recurring and likely reproducible" if ≥5; else
"may be a one-off"}}.

---

## Environment

| | |
|---|---|
| Product | {{product.name}} {{product.version_label}} (build `{{product.build}}`, registry version {{product.registry_version}}, locale {{product.locale}}) |
| CLR running in-process | **{{runtime.clr_version}}** |
| .NET Desktop Runtime installed (Install.db) | {{runtime.dotnet_runtime_installed}} |
| ASP.NET Core Runtime installed (Install.db) | {{runtime.asp_net_core_installed}} |
| Active document at crash | `{{runtime.active_document}}` |
| Last completed command | {{runtime.last_command}} |
| Last completed request | {{runtime.last_request}} |
| Session uptime | {{runtime.session_length_s}} s |
| Sessions / clean closes / crashes counter | {{session_start_count}} / {{session_clean_close_count}} / {{crashes_counter}} |
| GDI handles (start → crash, peak) | n/a → {{handles.gdi_at_crash}} (peak {{handles.gdi_peak}}) |
| USER handles (crash, peak) | {{handles.user_at_crash}} (peak {{handles.user_peak}}) |
| GPU | {{hardware.gpu}}, {{hardware.gpu_memory}} |
| Hardware | {{hardware.system_model}} |

{{If runtime.clr_version != runtime.dotnet_runtime_installed, surface the
discrepancy as a brief note — it means a separate system-wide .NET update
is in play, often benign but worth flagging.}}

---

## Diagnosis

### 1. Crash signature (from the minidump)

```
Exception code:  {{crash.exception_code}}
Exception type:  {{crash.exception_type}}
Crash address:   {{crash.crash_address}}
Top native frame: {{crash.crash_module_native}}
```

`{{crash.exception_code}}` is the well-known SEH code the CLR raises when a
managed exception is dispatched to native code. The top frame
(`{{crash.crash_module_native}}!RaiseException`) is the OS bridge, not the
bug site — the real fault is in the managed stack below.

### 2. Managed stack trace (from `rawdata-t2.pb` → `RP/AppCData`)

```
{{paste crash.managed_stack verbatim, one frame per line, with leading "at "}}
```

The top frame is your point of failure. Frames below it are the WPF/runtime
plumbing that surfaced the exception.

### 3. Faulting binary

```
{{crash.faulting_module_path}}
```

{{Identify: is this an Autodesk-shipped add-in, a 3rd-party add-in, or the
user's own code? Use known_modules.md as a cheat sheet. State your read in
one sentence.}}

### 4. Recent activity (last ~20 commands/requests)

{{Pull the <Commands> and <Requests> from the AppXMLFile if useful — they
show what the user was doing in the minutes leading up to the crash.
Optional; include if it adds context to the hypothesis.}}

---

## Why it likely happened (hypotheses, ranked)

{{2-4 hypotheses, ranked by likelihood. Use interpretation_guide.md to map
exception_type + last_command + active_document type → typical cause. Be
specific; vague hypotheses like "a bug in the add-in" are not useful.}}

1. **Most likely:** {{explanation tied to specific code patterns}}
2. **Plausible:** {{...}}
3. **Less likely but worth ruling out:** {{...}}

---

## Recommendations

### Immediate — improve diagnosability

{{If exception_message was null, this is recommendation #1. Include the
try/catch pattern AND the process-wide handler trio. See
interpretation_guide.md for copy-pasteable code.}}

### Likely fix

{{Specific code-level guidance. If hypothesis #1 is an unsafe cast, show
the is-pattern replacement. If it's a missing null check, show that.}}

### Secondary findings

{{Handle leak commentary — if GDI/USER counters grew significantly during
the session, mention it as a separate latent issue worth scrubbing. Tie
the magnitude to the session length (e.g. "~400 GDI / 230 USER per
9-minute session").}}

### Long-term — telemetry hygiene

{{If recurrence ≥ 10, recommend procdump for a richer next dump. Mention
DispatcherUnhandledException + AppDomain.UnhandledException +
TaskScheduler.UnobservedTaskException as a standard "net" the add-in
should have.}}

---

## Files staged

```
{{relative paths to ANALYSIS.md, findings.json, extracted/, analysis/}}
```

Direct links worth surfacing:
- `extracted/{{name of .dmp}}` — the minidump (open with WinDbg + SOS for deeper analysis)
- `analysis/rawdata-t2.pb.decoded.txt` — the protobuf with the managed stack
- `analysis/stackwalk.txt` — full minidump-stackwalk output
- `analysis/install_db.txt` — Inventor / .NET / Vault / Licensing install inventory

---

## Open questions

{{2-3 specific questions to move forward. Examples:}}

1. Do you have source/repo access for `{{basename of faulting_module_path}}`? If yes, the offending code path is `{{first managed_stack frame's class.method}}`.
2. Is the user's workflow that hit this reproducible on a dev workstation? If so, capture a full-memory dump (`procdump -e -ma`) so the exception object's `Message` and `InnerException` are recoverable.
3. {{If applicable: do you have other CER bundles like this one? With {{crashes_counter}} prior crashes there should be plenty — multiple bundles would confirm the recurrence pattern points to the same code path.}}
```

---

## Writing tips

- **Don't paraphrase the managed stack.** Paste it verbatim. Frame names matter for grep/issue search.
- **Don't restate the CLR plumbing as if it were the bug.** The "Crash address: KERNELBASE.dll" line is correct but it's not where the work happens; the managed stack is.
- **Lead with the actionable thing.** TL;DR's first sentence should name the exception type and the faulting binary. A senior dev should be able to triage from the headline alone.
- **Use code blocks for paths.** Windows paths with backslashes mangle markdown if inline. Code-block them.
- **Be honest about gaps.** If `exception_type` is null, say "exception type not captured in this bundle". Don't guess.
