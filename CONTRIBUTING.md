# Contributing

Branch model, PR workflow, and code conventions for `autodesk-inventor`.

---

## 1. Branch model

`main` is the integration branch and carries the shared boilerplate — plugin manifest, MCP server skeleton, shared infrastructure (Detection, InstanceManagement, WindowsInterop, SessionTools), shared `scripts/crash_store.py`, and all documentation. Each feature lives on a long-running feature branch named `feature/<skill-name>` that matches the skill folder under `skills/`.

```mermaid
gitGraph
    commit id: "Initial scaffold"
    branch feature/inventor-cer-analyzer
    checkout feature/inventor-cer-analyzer
    commit id: "Add cer-analyzer skill"
    checkout main
    branch feature/inventor-addin-manager
    checkout feature/inventor-addin-manager
    commit id: "Add addin-manager skill + AddInTools.cs"
    checkout main
    branch feature/inventor-project-editor
    checkout feature/inventor-project-editor
    commit id: "Add project-editor skill + ProjectTools.cs"
    checkout main
    merge feature/inventor-cer-analyzer
    commit id: "v0.x: cer-analyzer landed"
    checkout feature/inventor-addin-manager
    merge main
    commit id: "Sync with main"
    checkout main
    merge feature/inventor-addin-manager
    commit id: "v0.x: addin-manager landed"
```

### Branches

| Branch | What lives there |
|---|---|
| `main` | Boilerplate, shared infra, MCP server skeleton, docs |
| `feature/inventor-cer-analyzer` | `skills/inventor-cer-analyzer/` |
| `feature/inventor-crash-trends` | `skills/inventor-crash-trends/` |
| `feature/inventor-addin-scaffold` | `skills/inventor-addin-scaffold/` |
| `feature/inventor-addin-manager` | `skills/inventor-addin-manager/`, `server/src/Tools/AddInTools.cs`, `Program.cs` registration line |
| `feature/inventor-project-editor` | `skills/inventor-project-editor/`, `server/src/Tools/ProjectTools.cs`, `Program.cs` registration line |
| `feature/inventor-task-scheduler` | `skills/inventor-task-scheduler/`, `server/src/Tools/TaskSchedulerTools.cs`, `Program.cs` registration line |
| `feature/inventor-reset` | `skills/inventor-reset/`, `server/src/Tools/ResetTools.cs`, `Program.cs` registration line |
| `feature/inventor-pack-and-go` | `skills/inventor-pack-and-go/`, `server/src/Tools/PackAndGoTools.cs`, `Program.cs` registration line |
| `feature/inventor-readonly-viewer` | `skills/inventor-readonly-viewer/`, `server/src/Tools/ReadOnlyViewerTools.cs`, `Program.cs` registration line |

A feature branch is the only place the feature's code exists until it merges to `main`. While the branch is open: `main` does not contain that feature's `SKILL.md`, its Tool class, or its registration line.

---

## 2. Workflow: working on a feature

1. **Sync `main` first.** `git checkout main && git pull --ff-only`.
2. **Switch to the feature branch.** `git checkout feature/inventor-<name>`.
3. **Bring `main` in.** `git merge main` (or `git rebase main` if you prefer linear history on the feature branch). Resolve conflicts in `Program.cs` if `main` added/removed a tool registration since you last synced.
4. **Work.** Edit only the files this feature owns (its skill folder, its Tool class, the Program.cs registration line, optionally the CHANGELOG entry for this feature).
5. **Commit.** See [§4](#4-commit-conventions) below.
6. **Open a PR into `main`** when the feature is ready to land.

Avoid touching files outside the feature's scope from a feature branch. If a fix to shared infrastructure (e.g. `InventorInstanceManager`) is needed, do that work on `main` (or a short-lived `fix/<topic>` branch off `main`) and pull it into the feature branch via `git merge main`.

---

## 3. PR workflow

```mermaid
flowchart LR
    open([Open PR feature → main])
    review[Self-review<br/>+ teammate review]
    rebase[Rebase or merge main<br/>if behind]
    ci{CI green?<br/>(local stub-compile<br/>+ Windows build if available)}
    merge[Squash-merge to main]
    delete[Delete remote branch<br/>(keep local for archive)]
    closed([Done])

    open --> review --> rebase --> ci
    ci -- yes --> merge --> delete --> closed
    ci -- no --> review
```

### PR contents

A feature PR should include:

- The feature's `skills/inventor-<name>/` directory (with its `SKILL.md`, any references, scripts, templates)
- The feature's `Tools/<Class>.cs` if it has one
- One-line addition to `server/src/Program.cs`: the `.WithTools<Class>()` registration
- One-line addition to `.claude-plugin/plugin.json` `description` field (if relevant)
- A new entry in `CHANGELOG.md` under the appropriate version section
- An updated `README.md` table row, if the feature is user-facing
- Updated `REQUIREMENTS.md` section, if scope changed

A feature PR should NOT include:

- Refactors to shared infrastructure (Detection, InstanceManagement, WindowsInterop, SessionTools) — those belong on `main` directly or on their own `refactor/<topic>` PR.
- Unrelated formatting / lint fixes — keep diffs focused.
- New top-level docs — propose those on `main` first.

### Squash vs merge

Default: **squash-merge** to `main`. Feature branches accumulate WIP commits; the squash gives `main` one clean commit per feature. If a feature branch has multiple meaningful commits worth preserving, request a merge commit explicitly in the PR description.

---

## 4. Commit conventions

- Subject line in the imperative ("Add `inventor_addins_hot_toggle`"), 72 cols max.
- Body explains *why*, not *what* — the diff already shows the what.
- One logical change per commit. If you're tempted to use "and" in the subject line, split it.
- Reference issues / PRs by number when relevant: `Fixes #12`, `See #34`.

Example:

```
Add hot-toggle MCP tool for add-ins

Backs out the registry write that the existing set_load_behavior tool
does and adds a parallel surface that uses the COM ApplicationAddIns
collection so hot-load works without an Inventor restart.

Fixes #12
```

---

## 5. Code conventions

### C# (server)

- **Primary constructors.** Declare classes with constructor parameters on the type itself; reference them directly in the body. Don't assign to private `_field`s or null-check in the constructor. The compiler and call site handle that. Exception: capture into an explicit field if needed for `IDisposable` cleanup or post-construction mutation.
- **One type per file.** Every class, interface, record, struct, and enum lives in its own file named for the type.
- **`Sys*` aliases for `System.IO`** in every file that touches it — see [ARCHITECTURE.md §5.1](docs/ARCHITECTURE.md#51-inventorfile-shadows-systemiofile).
- **snake_case parameter names on MCP tools.** The C# parameter name becomes the JSON property name in the LLM-visible schema. `CA1707` is suppressed for this reason.
- **Return DTOs, never throw across the MCP boundary.** See [API.md → Error semantics](docs/API.md#error-semantics).
- **`TreatWarningsAsErrors=true`, `AnalysisMode=Recommended`.** A warning is a build failure. If you need to suppress one, suppress at the smallest scope possible and document the reason inline.

### Python (`scripts/`)

- Standard PEP 8.
- `from __future__ import annotations` at the top of every file.
- Type hints on every public function.
- No external deps if the standard library can do it.
- When an external dep is unavoidable (matplotlib for `inventor-crash-trends`), install it lazily inside the script — see `scripts/build_dashboard.py` for the pattern.

### Markdown (skills + docs)

- ATX-style headings (`#`, `##`, `###`); never setext (underlined).
- Code fences with language tag (` ```csharp `, ` ```powershell `).
- Mermaid diagrams use ` ```mermaid ` fence.
- Tables for >3 alternatives or comparisons; prose for narrative explanation.
- Don't include screenshots in skills — they decay and the docs grow stale.

---

## 6. License & attribution

This project is licensed under the **Apache License 2.0**. The full license text lives in [`LICENSE`](LICENSE); the attribution requirement that propagates to derivatives lives in [`NOTICE`](NOTICE).

Practical implications for contributors:

- **Every contribution you submit is licensed under Apache 2.0** unless you explicitly state otherwise. By opening a PR, you confirm you have the right to license your contribution under those terms (Apache 2.0 §5).
- **Modified files must carry a notice that you changed them** (Apache 2.0 §4(b)). Keep the existing copyright header in source files; add your own if you make substantive changes.
- **The `NOTICE` file must travel with derivatives** (Apache 2.0 §4(d)). Anyone who forks, repackages, or redistributes this plugin must include a readable copy of `NOTICE` — that's the mechanism that ensures Cadtastic Solutions remains credited as the originator downstream.
- **New skills added in feature branches should include `license: Apache-2.0`** in their `SKILL.md` frontmatter for consistency with the project license.

If you have questions about whether a particular use is allowed, read the LICENSE text first — it's authoritative. The bullets above are summaries, not legal advice.

## 7. When you're not sure what branch a change belongs on

Use this decision tree:

```mermaid
flowchart TB
    start([I want to change ...])
    onlyOneSkill{Only changes files<br/>inside ONE skill folder<br/>or its Tool class?}
    sharedInfra{Changes shared infra?<br/>(Detection, InstanceManagement,<br/>WindowsInterop, SessionTools,<br/>crash_store.py)}
    docs{Docs only?}

    onlyOneSkill -- yes --> goFeature[Use the feature branch for that skill]
    onlyOneSkill -- no --> sharedInfra
    sharedInfra -- yes --> goMain[Use main or a fix/refactor branch off main.<br/>Don't ship shared-infra changes inside a feature PR.]
    sharedInfra -- no --> docs
    docs -- yes --> goMain
    docs -- no --> goAsk[Ask in the PR description<br/>or open an issue first]

    start --> onlyOneSkill
```

When in doubt: smaller and more focused beats bundled and convenient.
