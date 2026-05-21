#!/usr/bin/env python3
"""
build_dashboard.py — render trends dashboard from the plugin's crash store.

Outputs (under --out):
  summary.json          — the aggregates the HTML/MD share
  dashboard.html        — self-contained Chart.js dashboard
  figures/*.png         — matplotlib renders for the markdown deliverable
  TRENDS.md             — markdown report referencing the PNGs
  artifact_data.json    — shape for the Cowork live artifact (the LLM passes
                          this to `mcp__cowork__create_artifact`)

The script does no synthesis — it only aggregates and renders. The skill
instructions handle anything that requires judgment (e.g. summary prose,
empty-state messaging).
"""

from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Make the plugin-level scripts/ importable so we can use crash_store helpers.
_PLUGIN_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_PLUGIN_ROOT / "scripts"))
import crash_store  # type: ignore[import-not-found]  # noqa: E402


# --------------------------------------------------------------------------
# matplotlib bootstrap
# --------------------------------------------------------------------------

def ensure_matplotlib() -> Any:
    """Import matplotlib; install on the fly if missing."""
    try:
        return importlib.import_module("matplotlib")
    except ImportError:
        sys.stderr.write("[build_dashboard] matplotlib not found, installing...\n")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet",
             "--break-system-packages", "matplotlib"],
            check=True,
        )
        return importlib.import_module("matplotlib")


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------

def build_summary(db_path: Path, top_n: int) -> dict[str, Any]:
    conn = crash_store.open_store(db_path)
    try:
        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "db_path": str(db_path),
            "total_bundles": crash_store.total_bundles(conn),
            "top_exceptions": crash_store.top_exception_types(conn, top_n),
            "top_faulting_modules": crash_store.top_faulting_modules(conn, top_n),
            "version_breakdown": crash_store.version_breakdown(conn),
            "bundles": crash_store.list_bundles(conn, limit=500),
        }
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Matplotlib figures
# --------------------------------------------------------------------------

def render_figures(summary: dict[str, Any], figures_dir: Path) -> dict[str, Path]:
    """Render the three PNG figures. Returns map of name → path."""
    ensure_matplotlib()
    import matplotlib
    matplotlib.use("Agg")  # headless backend
    import matplotlib.pyplot as plt

    figures_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    # --- Top exception types — horizontal bar (long labels) ---
    if summary["top_exceptions"]:
        labels = [r["exception_type"] for r in summary["top_exceptions"]]
        counts = [r["count"] for r in summary["top_exceptions"]]
        fig, ax = plt.subplots(figsize=(9, max(3, 0.5 * len(labels) + 1.5)))
        ax.barh(labels[::-1], counts[::-1], color="#3b82f6")
        ax.set_xlabel("Crash count")
        ax.set_title("Top exception types")
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        fig.tight_layout()
        p = figures_dir / "top_exceptions.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        paths["top_exceptions"] = p

    # --- Top faulting binaries — horizontal bar ---
    if summary["top_faulting_modules"]:
        labels = [r["faulting_module_name"] for r in summary["top_faulting_modules"]]
        counts = [r["count"] for r in summary["top_faulting_modules"]]
        fig, ax = plt.subplots(figsize=(9, max(3, 0.5 * len(labels) + 1.5)))
        ax.barh(labels[::-1], counts[::-1], color="#f59e0b")
        ax.set_xlabel("Crash count")
        ax.set_title("Top faulting binaries")
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        fig.tight_layout()
        p = figures_dir / "top_addins.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        paths["top_addins"] = p

    # --- Inventor version breakdown — pie ---
    if summary["version_breakdown"]:
        labels = [
            f"{r['version_label']}\n({r['build']})" if r["build"] else r["version_label"]
            for r in summary["version_breakdown"]
        ]
        counts = [r["count"] for r in summary["version_breakdown"]]
        fig, ax = plt.subplots(figsize=(7, 5))
        # Pull a small ramp of blues/oranges/greens for visual distinction
        palette = ["#3b82f6", "#f59e0b", "#10b981", "#a855f7", "#ef4444",
                   "#0ea5e9", "#84cc16", "#ec4899"]
        ax.pie(
            counts,
            labels=labels,
            colors=palette[: len(counts)],
            autopct=lambda pct: f"{pct:.1f}%",
            startangle=90,
            counterclock=False,
        )
        ax.set_title("Inventor version / build breakdown")
        ax.axis("equal")
        fig.tight_layout()
        p = figures_dir / "version_breakdown.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        paths["version_breakdown"] = p

    return paths


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------

def render_markdown(summary: dict[str, Any], figure_paths: dict[str, Path],
                    out: Path) -> None:
    fig_relpath = lambda key: ("figures/" + figure_paths[key].name
                               if key in figure_paths else None)

    lines: list[str] = []
    lines.append("# Inventor crash trends")
    lines.append("")
    lines.append(f"_Generated {summary['generated_at_utc']} from "
                 f"`{summary['db_path']}` ({summary['total_bundles']} bundles)._")
    lines.append("")

    if summary["total_bundles"] < 10:
        lines.append(
            "> **Sample size note:** fewer than 10 bundles in the store. "
            "Trends below should be read as a *snapshot*, not a population.")
        lines.append("")

    # Top exceptions
    lines.append("## Top exception types")
    lines.append("")
    if fig_relpath("top_exceptions"):
        lines.append(f"![Top exception types]({fig_relpath('top_exceptions')})")
        lines.append("")
    lines.append("| Exception type | Count |")
    lines.append("|---|---|")
    for r in summary["top_exceptions"]:
        lines.append(f"| `{r['exception_type']}` | {r['count']} |")
    lines.append("")

    # Top faulting binaries
    lines.append("## Top faulting binaries")
    lines.append("")
    if fig_relpath("top_addins"):
        lines.append(f"![Top faulting binaries]({fig_relpath('top_addins')})")
        lines.append("")
    lines.append("| Binary | Count | Example path |")
    lines.append("|---|---|---|")
    for r in summary["top_faulting_modules"]:
        path = r.get("example_path") or ""
        lines.append(f"| `{r['faulting_module_name']}` | {r['count']} | `{path}` |")
    lines.append("")

    # Version breakdown
    lines.append("## Inventor version / build breakdown")
    lines.append("")
    if fig_relpath("version_breakdown"):
        lines.append(f"![Version breakdown]({fig_relpath('version_breakdown')})")
        lines.append("")
    lines.append("| Version label | Build | Count |")
    lines.append("|---|---|---|")
    for r in summary["version_breakdown"]:
        lines.append(f"| {r['version_label']} | `{r['build']}` | {r['count']} |")
    lines.append("")

    # All bundles (for grep-ability)
    lines.append("## All bundles")
    lines.append("")
    lines.append("| Bundle | Crash time | Version | Exception | Faulting binary | Crashes counter |")
    lines.append("|---|---|---|---|---|---|")
    for b in summary["bundles"]:
        lines.append(
            f"| `{b['bundle_id']}` "
            f"| {b.get('crash_time_utc') or '—'} "
            f"| {b.get('product_version_label') or '—'} "
            f"| `{b.get('exception_type') or '—'}` "
            f"| `{b.get('faulting_module_name') or '—'}` "
            f"| {b.get('crashes_counter') if b.get('crashes_counter') is not None else '—'} |"
        )
    lines.append("")

    out.write_text("\n".join(lines), encoding="utf-8")


# --------------------------------------------------------------------------
# HTML dashboard
# --------------------------------------------------------------------------

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Inventor crash trends</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.6/chart.umd.min.js"></script>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
         max-width: 1100px; margin: 2rem auto; padding: 0 1.5rem;
         color: #1f2937; background: #fff; }
  h1 { font-size: 1.6rem; font-weight: 500; margin-bottom: 0.25rem; }
  .meta { color: #6b7280; font-size: 0.9rem; margin-bottom: 2rem; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }
  .card { border: 1px solid #e5e7eb; border-radius: 12px; padding: 1.25rem; background: #fafafa; }
  .card.full { grid-column: span 2; }
  .card h2 { font-size: 1rem; font-weight: 500; margin: 0 0 1rem 0; }
  .kpi { display: flex; gap: 1.5rem; margin-bottom: 1.5rem; }
  .kpi .box { padding: 1rem 1.25rem; border-radius: 12px; background: #f3f4f6; }
  .kpi .num { font-size: 1.8rem; font-weight: 500; line-height: 1; }
  .kpi .lbl { font-size: 0.85rem; color: #6b7280; margin-top: 0.4rem; }
  table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
  th, td { text-align: left; padding: 0.4rem 0.5rem; border-bottom: 1px solid #e5e7eb; }
  th { font-weight: 500; color: #374151; }
  code { font-family: ui-monospace, SFMono-Regular, monospace; font-size: 0.85em;
         background: #f3f4f6; padding: 0.05em 0.35em; border-radius: 4px; }
  canvas { max-height: 320px; }
</style>
</head>
<body>
<h1>Inventor crash trends</h1>
<div class="meta">Generated __GENERATED__ from <code>__DBPATH__</code> · __TOTAL__ bundles</div>

<div class="kpi">
  <div class="box"><div class="num">__TOTAL__</div><div class="lbl">Total bundles</div></div>
  <div class="box"><div class="num">__N_EXC__</div><div class="lbl">Distinct exception types</div></div>
  <div class="box"><div class="num">__N_MOD__</div><div class="lbl">Distinct faulting binaries</div></div>
  <div class="box"><div class="num">__N_VER__</div><div class="lbl">Distinct Inventor builds</div></div>
</div>

<div class="grid">
  <div class="card"><h2>Top exception types</h2><canvas id="excChart"></canvas></div>
  <div class="card"><h2>Top faulting binaries</h2><canvas id="modChart"></canvas></div>
  <div class="card full"><h2>Inventor version / build breakdown</h2><canvas id="verChart"></canvas></div>
  <div class="card full">
    <h2>All bundles</h2>
    <table id="bundlesTable"><thead><tr>
      <th>Bundle</th><th>Crash time</th><th>Version</th>
      <th>Exception</th><th>Faulting binary</th><th>Crashes counter</th>
    </tr></thead><tbody></tbody></table>
  </div>
</div>

<script>
const DATA = __DATA__;

(function() {
  const fmt = v => (v === null || v === undefined ? "—" : String(v));

  // Top exceptions
  new Chart(document.getElementById("excChart"), {
    type: "bar",
    data: {
      labels: DATA.top_exceptions.map(r => r.exception_type),
      datasets: [{ data: DATA.top_exceptions.map(r => r.count),
                   backgroundColor: "#3b82f6" }]
    },
    options: { indexAxis: "y", responsive: true, maintainAspectRatio: false,
               plugins: { legend: { display: false } } }
  });

  // Top faulting binaries
  new Chart(document.getElementById("modChart"), {
    type: "bar",
    data: {
      labels: DATA.top_faulting_modules.map(r => r.faulting_module_name),
      datasets: [{ data: DATA.top_faulting_modules.map(r => r.count),
                   backgroundColor: "#f59e0b" }]
    },
    options: { indexAxis: "y", responsive: true, maintainAspectRatio: false,
               plugins: { legend: { display: false } } }
  });

  // Versions
  const verLabels = DATA.version_breakdown.map(r =>
    r.build ? r.version_label + " (" + r.build + ")" : r.version_label);
  new Chart(document.getElementById("verChart"), {
    type: "pie",
    data: {
      labels: verLabels,
      datasets: [{ data: DATA.version_breakdown.map(r => r.count),
                   backgroundColor: ["#3b82f6","#f59e0b","#10b981","#a855f7",
                                     "#ef4444","#0ea5e9","#84cc16","#ec4899"] }]
    },
    options: { responsive: true, maintainAspectRatio: false }
  });

  // Bundles table
  // SECURITY: every cell is built via textContent (not innerHTML) because the
  // values flow from arbitrary CER bundles — exception messages, document
  // paths, and third-party add-in names can contain HTML metacharacters or
  // event-handler attributes that would execute as DOM if we concatenated
  // strings into innerHTML.
  function appendCell(tr, value, asCode) {
    const td = document.createElement("td");
    const text = value === null || value === undefined ? "-" : String(value);
    if (asCode) {
      const code = document.createElement("code");
      code.textContent = text;
      td.appendChild(code);
    } else {
      td.textContent = text;
    }
    tr.appendChild(td);
  }
  const tbody = document.querySelector("#bundlesTable tbody");
  DATA.bundles.forEach(b => {
    const tr = document.createElement("tr");
    appendCell(tr, b.bundle_id, true);
    appendCell(tr, b.crash_time_utc, false);
    appendCell(tr, b.product_version_label, false);
    appendCell(tr, b.exception_type, true);
    appendCell(tr, b.faulting_module_name, true);
    appendCell(tr, b.crashes_counter, false);
    tbody.appendChild(tr);
  });
})();
</script>
</body></html>
"""

def render_html(summary: dict[str, Any], out: Path) -> None:
    # SECURITY: escape "</" inside the inlined JSON so the literal "</script>"
    # token never appears verbatim inside the <script> block. Arbitrary string
    # fields (exception_message, active_document, faulting_module_name) can
    # contain HTML in the wild; without this escape, a crash bundle could
    # terminate the script tag early and inject DOM. The "<\/" form is
    # JSON-safe (JSON allows redundant backslash escapes) and JS-equivalent.
    safe_data = json.dumps(summary, default=str).replace("</", "<\\/")
    html = (_HTML_TEMPLATE
            .replace("__GENERATED__", summary["generated_at_utc"])
            .replace("__DBPATH__", summary["db_path"])
            .replace("__TOTAL__", str(summary["total_bundles"]))
            .replace("__N_EXC__", str(len(summary["top_exceptions"])))
            .replace("__N_MOD__", str(len(summary["top_faulting_modules"])))
            .replace("__N_VER__", str(len(summary["version_breakdown"])))
            .replace("__DATA__", safe_data))
    out.write_text(html, encoding="utf-8")


# --------------------------------------------------------------------------
# Artifact payload
# --------------------------------------------------------------------------

def render_artifact_data(summary: dict[str, Any], out: Path) -> None:
    """The Cowork artifact uses the same summary, but trimmed to what the
    in-chat HTML widget needs (no need to embed all bundle rows since the
    artifact is meant for a quick glance)."""
    payload = {
        "generated_at_utc": summary["generated_at_utc"],
        "total_bundles": summary["total_bundles"],
        "top_exceptions": summary["top_exceptions"],
        "top_faulting_modules": summary["top_faulting_modules"],
        "version_breakdown": summary["version_breakdown"],
        # Cap at 50 most recent bundles to keep the artifact lean
        "bundles": summary["bundles"][:50],
    }
    out.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(
        description="Build the Inventor crash trends dashboard.")
    ap.add_argument("--db", required=True, type=Path,
                    help="Path to crashes.db (populated by inventor-cer-analyzer --db)")
    ap.add_argument("--out", required=True, type=Path,
                    help="Output directory (will be created if needed)")
    ap.add_argument("--top-n", type=int, default=10,
                    help="How many rows to keep in 'top exceptions' and "
                         "'top faulting binaries' charts (default 10)")
    args = ap.parse_args()

    if not args.db.is_file():
        sys.exit(f"ERROR: crashes.db not found at {args.db}. "
                 f"Run inventor-cer-analyzer with --db first.")

    args.out.mkdir(parents=True, exist_ok=True)
    figures_dir = args.out / "figures"

    summary = build_summary(args.db, args.top_n)
    if summary["total_bundles"] == 0:
        sys.exit("ERROR: crashes.db has zero rows. Run inventor-cer-analyzer "
                 "with --db on your bundles first.")

    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8")

    figure_paths = render_figures(summary, figures_dir)
    render_markdown(summary, figure_paths, args.out / "TRENDS.md")
    render_html(summary, args.out / "dashboard.html")
    render_artifact_data(summary, args.out / "artifact_data.json")

    print(f"OK: dashboard built in {args.out}")
    print(f"     {args.out / 'summary.json'}")
    print(f"     {args.out / 'dashboard.html'}")
    print(f"     {args.out / 'TRENDS.md'}  (with figures/{', '.join(p.name for p in figure_paths.values())})")
    print(f"     {args.out / 'artifact_data.json'}  (for Cowork live artifact)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
