---
name: inventor-crash-trends
license: Apache-2.0
description: >
  Build a cross-bundle dashboard from the Inventor CER crash store. Reads the
  SQLite database that inventor-cer-analyzer's --db flag populates and emits
  three deliverables: a self-contained dashboard.html (Chart.js), a TRENDS.md
  report with matplotlib charts, and a Cowork live artifact.

  Trigger when the user has more than one Inventor CER bundle and asks for
  trends, a summary, a dashboard, a roll-up, "what's been crashing", "which
  add-in is the worst", "which Inventor version is most affected", or
  anything that implies aggregating across multiple crashes. Also trigger on
  requests to refresh or regenerate the dashboard.

  Scope is the plugin's shared crashes.db. If the store is empty or missing,
  tell the user to run inventor-cer-analyzer with --db first.
---

# Inventor Crash Trends

Build a cross-bundle dashboard from the plugin's shared crash store.

## When to use this skill

The companion to `inventor-cer-analyzer`. That skill diagnoses one bundle at
a time and (with `--db`) accumulates findings into `crashes.db`. This skill
reads that store and produces a roll-up across all bundles.

Fire whenever the user implies aggregation across many crashes: "what's been
crashing this week", "which add-in is the worst", "show me the trends",
"build a dashboard", "give me a crash report for the team meeting", or any
ask phrased about multiple bundles rather than a single one. If the user
gives you one bundle and asks "what's been crashing", suggest they run
`inventor-cer-analyzer --db` over their backlog first, then come back.

## Inputs

The store lives at the workspace-root `crashes.db` by convention. If you're
unsure where it is, search the workspace for `crashes.db`:

```bash
find <workspace-root> -name "crashes.db" -maxdepth 3
```

If nothing is found, surface a clear empty-state response to the user:

> The crash store is empty (no `crashes.db` found in this workspace, or it
> exists but has zero rows). Run `inventor-cer-analyzer` with `--db
> <workspace>/crashes.db` against each CER bundle you have, then ask me
> again.

Don't generate an empty dashboard.

## Procedure

The pipeline is a single Python script. You point it at `crashes.db` and an
output directory, and it produces every deliverable in one pass. Don't open
the SQLite directly to do your own aggregation — the script uses the
plugin-level `crash_store.py` helpers so the queries stay consistent across
both skills.

### Step 1: Ensure matplotlib is available

`scripts/build_dashboard.py` needs matplotlib for the markdown PNGs. It will
auto-install on first run via:

```bash
pip install --quiet --break-system-packages matplotlib
```

This is idempotent — subsequent runs skip the install if matplotlib is
importable.

### Step 2: Run the dashboard builder

```bash
python3 scripts/build_dashboard.py \
    --db <path-to-crashes.db> \
    --out <output-directory>
```

The script:

1. Opens the crash store via the shared `crash_store.py` helpers.
2. Runs `total_bundles`, `top_exception_types`, `top_faulting_modules`,
   and `version_breakdown` to produce a `summary.json`.
3. Writes `dashboard.html` — a single-file HTML with Chart.js loaded from
   cdnjs and all the data inlined. Opens in any browser, no server needed.
4. Writes `figures/top_exceptions.png`, `figures/top_addins.png`,
   `figures/version_breakdown.png` via matplotlib.
5. Writes `TRENDS.md` with the PNG figures inline, plus a markdown summary
   table and an "All bundles" table for grep-ability.
6. Writes `artifact_data.json` — the same summary the HTML uses, in the
   shape the Cowork artifact expects.

### Step 3: Create the Cowork live artifact

After the script finishes, read `artifact_data.json` and create a Cowork
artifact via `mcp__cowork__create_artifact`. The artifact body should be a
self-contained HTML page that:

- Embeds the data as a literal JS object (no MCP calls needed since the data
  is already a static snapshot from the SQLite query),
- Renders the same three charts as `dashboard.html` using Chart.js,
- Has a button labeled "Re-run analyzer" that calls `sendPrompt("Rebuild the
  crash trends dashboard")` so the user can refresh after ingesting more
  bundles.

Use the artifact's title format `inventor_crash_trends_<YYYYMMDD>` (e.g.
`inventor_crash_trends_20260518`).

### Step 4: Present the deliverables

Surface `computer://` links to each output the user can open:

- `TRENDS.md` (markdown — copy-paste into Confluence / a wiki / a ticket)
- `dashboard.html` (open in a browser tab; works offline)
- The Cowork artifact (live in chat)

Lead the chat reply with one sentence each on the three biggest signals
(top exception type, top faulting binary, version that dominates), then
links. Keep it under 8 lines.

## Verification

Before declaring done:

- [ ] `summary.json` exists and has `total_bundles > 0`
- [ ] All three figure PNGs exist and are non-zero bytes
- [ ] `TRENDS.md` contains all three `![](figures/*.png)` references and
      they resolve to the files on disk
- [ ] `dashboard.html` is valid HTML (no template placeholders left)
- [ ] The Cowork artifact rendered (the create call returned without error)

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `crash_store` import fails | Running outside the plugin layout | Confirm `crash_store.py` lives at `<plugin-root>/scripts/`. The script walks up from its own location to find it. |
| All counts are 1 | Only one bundle has been ingested | Tell the user to feed more bundles through `inventor-cer-analyzer --db` |
| `pip install matplotlib` fails | Sandbox blocks pip | Skip the markdown PNGs; emit HTML + Cowork artifact only, note the gap in the chat reply |
| Figures are crowded / labels overlap | Many distinct values | Increase `--top-n` (default 10) or tighten the figure size in build_dashboard.py |

## Reference files

- `references/schema.md` — the SQLite schema documented column by column. Read this if you need to do an ad-hoc query that the helpers don't already cover.

## Tips

- The dashboard is a snapshot. If the user wants it to refresh on its own,
  point them at scheduled-tasks (Cowork's `create_scheduled_task` tool) —
  re-running this skill daily and re-emitting the artifact is the cleanest
  pattern.
- Don't over-interpret the data with <100 bundles. Three faulting binaries
  in a 12-bundle dataset isn't a trend; it's a sample. Note this in the
  chat reply when the count is low.
- Lead with the actionable thing. If 80% of crashes are a single add-in,
  say so before listing the chart titles.
