---
name: inventor-addin-scaffold
license: Apache-2.0
compatibility: Requires Python 3.10+ to run the scaffold script. The generated project additionally requires .NET 8 SDK + Autodesk Inventor 2025+ (for the Autodesk.Inventor.Interop reference) when the user wants to build it.
description: >
  Scaffold a production-quality Autodesk Inventor 2025+ add-in project targeting
  .NET 8 (`net8.0-windows`). Generates a Clean-Architecture-shaped solution
  with a COM-hosted entry point, a ribbon installer, an example command that
  demonstrates the boundary try/catch pattern, an Application layer with
  testable services, Serilog rolling-file logging, the unhandled-exception
  handler trio (Dispatcher / AppDomain / TaskScheduler) baked into Activate,
  and an xUnit test project.

  Trigger whenever the user wants to create, scaffold, bootstrap, or start a
  new Inventor add-in. Phrases include "new Inventor add-in", "scaffold an
  Inventor plugin", "create an Inventor 2025 add-in", ".NET 8 Inventor
  project", "boilerplate for an Inventor add-in", "start an Inventor add-in
  with COM hosting", or "generate the ApplicationAddInServer". Pairs
  naturally with inventor-cer-analyzer and inventor-crash-trends — the
  scaffold's defaults already implement the patterns those skills recommend
  as fixes.
---

# Inventor Add-In Scaffold

Generate a new Autodesk Inventor 2025+ add-in project, .NET 8, with Clean
Architecture baked in and the unhandled-exception trio pre-installed so the
first crash diagnoses itself.

## When to use this skill

Trigger on any phrasing implying the user wants to start a new add-in. The
deterministic generation lives in `scripts/scaffold_addin.py`. This document
tells you how to drive it and the few user-facing parameters worth
clarifying first.

## Procedure

### Step 1: Gather the parameters

You need two things from the user (name and output directory); the other
three knobs default sensibly. If anything required is missing from the
initial request, ask in a single message — don't drip-feed clarifying
questions.

| Parameter | Required | Default | Notes |
|---|---|---|---|
| Add-in name | yes | — | PascalCase identifier, e.g. `CTMLabeling`. Becomes the assembly name, namespace, ribbon panel id. |
| Output directory | yes | — | A path where `<Name>/` will be created. The skill won't write into a non-empty directory. |
| Vendor / company | no | (= add-in name) | Used in copyright, log path, default namespace. |
| Description | no | "An Autodesk Inventor add-in." | One sentence — surfaced in `.addin` and README. |
| Installation scope | no | per-machine | `per-machine` or `per-user`. Affects README install instructions. |

Other knobs the script exposes (rarely worth asking about unless the user
brings them up): `--guid` to pin a specific GUID, `--namespace` to override
the `<Vendor>.<AddinName>` default, and `--display-name` for the ribbon
button text.

### Step 2: Run the scaffold

On Windows stock Python is invoked as `python` (or `py -3`); on Linux/macOS
it's `python3`. Use whichever your host provides:

```bash
python scripts/scaffold_addin.py \
    --name "<PascalCaseName>" \
    --out  "<output-directory>" \
    --vendor "<Vendor>" \
    --description "<one-sentence description>" \
    --scope <per-machine|per-user>
```

Optional flags example (custom GUID + namespace):

```bash
python scripts/scaffold_addin.py \
    --name "CTMLabeling" --out C:\projects \
    --vendor "Acme" --namespace "Acme.Engineering.Labeling" \
    --guid 11111111-2222-3333-4444-555555555555
```

The script:

1. Validates `--name` (PascalCase only), `--scope` (one of two values),
   and `--guid` (if given).
2. Auto-generates a UUID if `--guid` wasn't passed.
3. Reads each `.tmpl` from `assets/`, substitutes `${Var}` placeholders,
   and writes the result under `<out>/<Name>/`.
4. Prints a summary and next-step commands.

It will refuse to write into a non-empty output directory — the user has
to remove or rename whatever's there first.

### Step 3: Surface what got generated

After the script finishes, give the user a 5–8 line summary with the
project path, the `dotnet build` command, and a link to the generated
README. Don't paste the whole tree; the README explains the structure.

If the user mentioned a specific Inventor command or workflow they want
the add-in to do, point at the file they should edit first:

- A new ribbon button → add to `src/Boundary/RibbonInstaller.cs`
- A new command implementation → mirror `ExampleCommand.cs` in `src/Boundary/Commands/`
- The business logic → `src/Application/<NewService>.cs` (interface + impl)
- Logging path / level → `src/Infrastructure/Logging.cs`

## What gets baked in

The scaffold isn't a generic template — it deliberately encodes patterns
from this plugin's `inventor-cer-analyzer` and its interpretation guide:

1. **The unhandled exception trio.** `StandardAddInServer.Activate` installs
   handlers on `Application.Current.DispatcherUnhandledException`,
   `AppDomain.CurrentDomain.UnhandledException`, and
   `TaskScheduler.UnobservedTaskException`. Every escaped managed exception
   ends up in the rolling Serilog file — no more empty `Message` fields in
   the next CER bundle.

2. **Boundary try/catch on every command handler.** `ExampleCommand.OnExecute`
   wraps the entire body in `try / catch (Exception ex)`, logs with
   `ex.ToString()` (which captures the InnerException chain), and surfaces
   to the user via a `MessageBox`. Copy this pattern for every command.

3. **Pattern-matching casts.** `ExampleCommand` shows `_inventor.ActiveDocument
   is not Document doc` instead of `(PartDocument)_inventor.ActiveDocument`.
   The most common Inventor add-in bug in the wild is the latter.

4. **Clean Architecture in three folders.** Boundary holds everything that
   touches the Inventor SDK or WPF. Application is pure C# with DTOs and
   service interfaces — no `Autodesk.Inventor.Interop` references. Tests
   target the Application layer so they run on any CI runner without
   Inventor installed.

5. **Serilog rolling file sink.** Logs go to
   `%LOCALAPPDATA%\<Vendor>\<AddinName>\Logs\` and roll daily, retaining
   7 files. The sink is wired behind `Microsoft.Extensions.Logging.ILogger<T>`
   so application code never depends on Serilog directly.

## Verification

Before declaring done:

- [ ] `<out>/<Name>/<Name>.csproj` exists, ends with `</Project>`, and contains `<TargetFramework>net8.0-windows</TargetFramework>`
- [ ] `<out>/<Name>/<Name>.addin` has both `ClassId` and `ClientId` set
      to the same GUID (the one bound to `[Guid(...)]` on
      `StandardAddInServer`)
- [ ] `src/Boundary/StandardAddInServer.cs` has all three unhandled
      exception handlers wired
- [ ] `tests/<Name>.Tests/<Name>.Tests.csproj` target framework is plain
      `net8.0` (not `-windows`) — the test project always ships
- [ ] README mentions both the build command and the install path
- [ ] `dotnet build` against the generated project succeeds with `Build succeeded` (run as the final acceptance check before handing off)

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Script exits "output directory exists and is not empty" | Re-running on the same target | Pick a different `--out`, or delete the existing folder first |
| User says "I need to target Inventor 2024" | Inventor 2024 is .NET Framework, not .NET 8 | This skill's scope is 2025+. Recommend Autodesk's official Inventor SDK samples instead — flag the scope mismatch. |
| User wants a different logging library | Personal preference | Either swap the Serilog calls in `Logging.cs` post-scaffold, or maintain a fork of the Infrastructure template. Don't try to parameterize this in the script — it adds complexity for thin value. |
| `dotnet build` fails with "couldn't find Autodesk.Inventor.Interop" | Inventor isn't installed at the default path, or installed for a different year | Pass `-p:InventorSdkDir="<path>"` to the build, or edit the `<InventorSdkDir>` property in the .csproj |

## Reference files

When you need depth beyond what SKILL.md gives you, read these:

- `references/architecture.md` — how Clean Architecture maps to Inventor
  add-ins specifically, and why the Boundary/Application/Infrastructure
  split is the right cut for this domain
- `references/inventor_api_quickref.md` — `ApplicationAddInServer` lifecycle,
  ribbon API patterns, common Inventor events, and the per-document context
  rules that bite COM event-handler authors
- `references/deployment.md` — where the `.addin` manifest goes, what
  COM hosting does at install time, and signing for production rollouts

## Tips

- **Name choice is sticky.** The PascalCase name becomes the namespace,
  the assembly name, the ribbon panel id, the COM ProgId. Renaming later
  is a chore — confirm with the user that they like the name before
  scaffolding.
- **Vendor matters for the log path.** If the user works for a company
  with a real namespace (e.g. "Acme.Engineering"), use that as the
  vendor — the logs will land somewhere their IT can find them.
- **The example command is intentionally trivial.** Resist the urge to
  scaffold "real" business logic. The scaffold's job is to get the
  architecture and the exception handling right; the user fills in the
  domain.
