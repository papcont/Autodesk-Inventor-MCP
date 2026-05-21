#!/usr/bin/env python3
"""
scaffold_addin.py — generate a production-quality Inventor add-in project.

Reads each template under ../assets/, performs ${Var} substitution, and
writes the result to <out>/<AddinName>/. Templates are kept as separate
files (not embedded strings) so they stay reviewable and so the script
itself stays small.

CLI:
    python scaffold_addin.py
        --name <PascalCaseName>
        --out  <output-directory>
        [--vendor <Vendor>]
        [--description "Short description"]
        [--scope per-machine|per-user]
        [--guid <uuid>]
        [--display-name "Display Name"]
        [--namespace <RootNamespace>]

What gets generated (all under <out>/<AddinName>/):

    <AddinName>.csproj                      .NET 8 SDK project, x64, COM hosting
    <AddinName>.addin                       Inventor manifest XML
    .gitignore
    README.md
    src/Boundary/StandardAddInServer.cs     COM entry point + unhandled-exception trio
    src/Boundary/RibbonInstaller.cs         Ribbon UI registration
    src/Boundary/Commands/ExampleCommand.cs Boundary try/catch + delegate to service
    src/Application/IExampleService.cs      Pure C# DTOs + interface
    src/Application/ExampleService.cs       Reference implementation
    src/Infrastructure/Logging.cs           Serilog rolling file sink
    tests/<AddinName>.Tests/...             xUnit project (always generated)
"""

from __future__ import annotations

import argparse
import datetime
import re
import shutil
import sys
import uuid
from pathlib import Path
from xml.sax.saxutils import escape as _xml_escape

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

# --------------------------------------------------------------------------
# (template-relative-path, output-relative-path) pairs.
# The output paths use ${AddinName} just like the file *contents* do, so the
# same substitution pass handles both.
# --------------------------------------------------------------------------
FILE_MAP: list[tuple[str, str]] = [
    ("csproj.tmpl",                                       "${AddinName}.csproj"),
    ("addin.tmpl",                                        "${AddinName}.addin"),
    ("gitignore.tmpl",                                    ".gitignore"),
    ("README.md.tmpl",                                    "README.md"),
    ("Boundary/StandardAddInServer.cs.tmpl",              "src/Boundary/StandardAddInServer.cs"),
    ("Boundary/RibbonInstaller.cs.tmpl",                  "src/Boundary/RibbonInstaller.cs"),
    ("Boundary/Commands/ExampleCommand.cs.tmpl",          "src/Boundary/Commands/ExampleCommand.cs"),
    ("Application/IExampleService.cs.tmpl",               "src/Application/IExampleService.cs"),
    ("Application/ExampleService.cs.tmpl",                "src/Application/ExampleService.cs"),
    ("Infrastructure/Logging.cs.tmpl",                    "src/Infrastructure/Logging.cs"),
]

TEST_FILE_MAP: list[tuple[str, str]] = [
    ("Tests/csproj.tmpl",                                 "tests/${AddinName}.Tests/${AddinName}.Tests.csproj"),
    ("Tests/ExampleServiceTests.cs.tmpl",                 "tests/${AddinName}.Tests/ExampleServiceTests.cs"),
]

# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

_NAME_RE = re.compile(r"^[A-Z][A-Za-z0-9]+$")


def validate_name(name: str) -> str:
    """Add-in names must be PascalCase identifiers (no spaces, dots, dashes)."""
    if not _NAME_RE.match(name):
        sys.exit(
            f"ERROR: --name must be PascalCase (letters/digits, starting "
            f"with a capital). Got: {name!r}")
    return name


def validate_scope(scope: str) -> str:
    if scope not in ("per-machine", "per-user"):
        sys.exit(f"ERROR: --scope must be 'per-machine' or 'per-user'. Got: {scope!r}")
    return scope


def validate_guid(g: str | None) -> str:
    """Return a bare hex GUID (no braces, lowercase). Generate if None."""
    if g is None:
        return str(uuid.uuid4())
    try:
        return str(uuid.UUID(g))
    except ValueError:
        sys.exit(f"ERROR: --guid is not a valid UUID. Got: {g!r}")


def _sanitize_ns_segment(s: str) -> str:
    """Strip a string down to a valid C# identifier segment (letters, digits,
    underscores; must start with a letter). Used to derive the default
    namespace from a free-form --vendor like 'Acme Engineering' or 'AT&T'.

    Users who want exact control over the namespace pass --namespace and
    bypass this entirely.
    """
    # Drop everything that isn't a letter, digit, or underscore.
    cleaned = re.sub(r"[^A-Za-z0-9_]", "", s)
    # Identifiers can't start with a digit — prefix with underscore if needed.
    if cleaned and cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return cleaned or "AddIn"


# --------------------------------------------------------------------------
# Substitution
# --------------------------------------------------------------------------

def substitute(text: str, vars_: dict[str, str]) -> str:
    """Replace every literal ${Var} occurrence. Uses str.replace rather than
    string.Template because the C# generic syntax (e.g. `ILogger<T>`) plays
    badly with Template's $identifier lookup."""
    for k, v in vars_.items():
        text = text.replace("${" + k + "}", v)
    return text


# --------------------------------------------------------------------------
# Generation
# --------------------------------------------------------------------------

def _xml_escape_vars(vars_: dict[str, str]) -> dict[str, str]:
    """XML-escape every value so they're safe to inline into XML attributes
    and element bodies in .csproj / .addin templates. Used when the
    destination is an XML-shaped file; markdown and C# files take the
    unescaped values so they render naturally."""
    return {k: _xml_escape(v, {'"': "&quot;", "'": "&apos;"}) for k, v in vars_.items()}


def render(file_map: list[tuple[str, str]],
           vars_: dict[str, str],
           out_root: Path) -> list[Path]:
    """Render every (template, destination) pair under out_root.

    XML-shaped destinations (`.csproj`, `.addin`) get XML-escaped vars so a
    description like `AT&T <tool>` lands as `AT&amp;T &lt;tool&gt;` and the
    file remains parseable. Non-XML destinations get raw vars.
    """
    xml_vars = _xml_escape_vars(vars_)
    written: list[Path] = []
    for src_rel, dst_rel in file_map:
        src = ASSETS_DIR / src_rel
        if not src.is_file():
            sys.exit(f"ERROR: missing template {src}")
        dst = out_root / substitute(dst_rel, vars_)
        effective_vars = xml_vars if dst.suffix in (".csproj", ".addin") else vars_
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(
            substitute(src.read_text(encoding="utf-8"), effective_vars),
            encoding="utf-8",
        )
        written.append(dst)
    return written


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Scaffold a new Autodesk Inventor 2025+ add-in project (.NET 8).")
    ap.add_argument("--name", required=True,
                    help="PascalCase add-in name, e.g. 'CTMLabeling'")
    ap.add_argument("--out", required=True, type=Path,
                    help="Parent directory that will contain <Name>/ (created if missing)")
    ap.add_argument("--vendor", default=None,
                    help="Vendor/company name. Defaults to the add-in name.")
    ap.add_argument("--description",
                    default="An Autodesk Inventor add-in.",
                    help="Short description (used in README, .addin, .csproj).")
    ap.add_argument("--display-name", default=None,
                    help="Display name shown in Inventor's Add-In Manager. "
                         "Defaults to the add-in name with spaces inserted.")
    ap.add_argument("--scope", default="per-machine",
                    help="'per-machine' (ProgramData) or 'per-user' (AppData). "
                         "Affects README install instructions.")
    ap.add_argument("--guid", default=None,
                    help="Override the auto-generated GUID (advanced).")
    ap.add_argument("--namespace", default=None,
                    help="Root namespace. Defaults to <Vendor>.<AddinName>.")
    args = ap.parse_args()

    name = validate_name(args.name)
    scope = validate_scope(args.scope)
    guid = validate_guid(args.guid)
    vendor = args.vendor or name
    display_name = args.display_name or _pascal_to_words(name)
    # C# namespaces don't allow spaces or punctuation. Sanitize vendor for
    # the default namespace so "Acme Engineering" becomes "AcmeEngineering".
    # If --namespace is given explicitly, trust the user.
    namespace = args.namespace or f"{_sanitize_ns_segment(vendor)}.{name}"

    vars_ = {
        "AddinName":        name,
        "AddinNamespace":   namespace,
        "Vendor":           vendor,
        "Description":      args.description,
        "DisplayName":      display_name,
        "Scope":            scope,
        "Guid":             guid,
        "Year":             str(datetime.date.today().year),
    }

    out_root = args.out.expanduser().resolve() / name
    if out_root.exists() and any(out_root.iterdir()):
        sys.exit(f"ERROR: output directory exists and is not empty: {out_root}")
    out_root.mkdir(parents=True, exist_ok=True)

    written = render(FILE_MAP, vars_, out_root)
    written += render(TEST_FILE_MAP, vars_, out_root)

    print(f"OK: scaffolded {name} in {out_root}")
    print(f"     namespace : {namespace}")
    print(f"     vendor    : {vendor}")
    print(f"     guid      : {guid}")
    print(f"     scope     : {scope}")
    print(f"     files     : {len(written)}")
    print()
    print("Next steps:")
    print(f"    cd {out_root}")
    print( "    dotnet restore")
    print( "    dotnet build -c Release")
    print( "    # then follow README.md install instructions")
    return 0


def _pascal_to_words(name: str) -> str:
    """'CTMLabelingApp' -> 'CTM Labeling App' — for the display name default."""
    # Insert a space before each capital letter that follows a lowercase letter
    # or that's followed by a lowercase letter (handles acronyms).
    s = re.sub(r"(?<=[a-z])([A-Z])", r" \1", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    return s


if __name__ == "__main__":
    sys.exit(main())
