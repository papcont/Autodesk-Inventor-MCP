#!/usr/bin/env python3
"""
analyze_bundle.py — deterministic pipeline for Inventor CER bundles.

Given an Autodesk Inventor CER zip, this script:
  1. Extracts the outer zip and the four nested .extra.zip / .dmp.zip archives.
  2. Runs `minidump-stackwalk --human` on the .dmp.
  3. Runs `protoc --decode_raw` on each protobuf telemetry file.
  4. Queries Install.db (SQLite) for the install inventory.
  5. Scans the dump for the managed exception type and faulting module path.
  6. Pulls the CLR stack trace and runtime context out of rawdata-t2.pb's
     RP/AppCData XML.
  7. Emits a structured findings.json that downstream synthesis (the LLM
     writing ANALYSIS.md) can consume.

Design notes
------------
- All deterministic logic is here. The LLM does the prose synthesis from
  findings.json + the report template. This keeps the LLM out of the
  parsing path where it would hallucinate field values.
- The protobuf wire format is read via `protoc --decode_raw`, not a generated
  Python stub, because Autodesk doesn't publish their .proto. decode_raw
  emits text-format prototext that we parse with regex — robust enough for
  the small set of fields we care about (key/value records of form
  `1 { 1: "KEY" 2 { 1: "VALUE" } }`).
- We never trust user-supplied paths blindly. Inputs are zipfile-resolved and
  outputs go under a single --out directory.
- Errors are loud. We don't swallow exceptions from the toolchain.

Usage:
    python3 analyze_bundle.py --bundle <input.zip> --out <output-dir>
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from xml.etree import ElementTree as ET

# --------------------------------------------------------------------------
# Tool discovery
# --------------------------------------------------------------------------

CACHE_DIR = Path(os.environ.get("INVENTOR_CER_ANALYZER_CACHE",
                                Path.home() / ".cache" / "inventor-cer-analyzer"))


def find_tool(name: str, cache_subpath: str) -> str:
    """Return absolute path to a required tool, preferring the analyzer's cache
    over PATH so we don't depend on what the user happens to have installed.

    On Windows the cache holds `.exe` binaries; we try the bare name first and
    fall back to the `.exe` variant so the same call site works on both
    Unix and Windows.
    """
    candidate = CACHE_DIR / cache_subpath
    if not candidate.is_file() and sys.platform == "win32":
        candidate_exe = candidate.with_suffix(".exe")
        if candidate_exe.is_file():
            candidate = candidate_exe
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    sys.exit(
        f"ERROR: '{name}' not found in cache ({CACHE_DIR / cache_subpath}) "
        "or on PATH. Run 'python3 scripts/setup_tools.py' first."
    )


# --------------------------------------------------------------------------
# Data model (mirrors what SKILL.md documents)
# --------------------------------------------------------------------------

@dataclass
class BundleInfo:
    id: str
    crash_time_utc: Optional[str] = None
    input_path: str = ""


@dataclass
class ProductInfo:
    name: Optional[str] = None
    version_label: Optional[str] = None
    build: Optional[str] = None
    registry_version: Optional[str] = None
    locale: Optional[str] = None


@dataclass
class RuntimeInfo:
    clr_version: Optional[str] = None
    dotnet_runtime_installed: Optional[str] = None
    asp_net_core_installed: Optional[str] = None
    last_command: Optional[str] = None
    last_request: Optional[str] = None
    active_document: Optional[str] = None
    session_length_s: Optional[int] = None
    session_start_count: Optional[int] = None
    session_clean_close_count: Optional[int] = None
    crashes_counter: Optional[int] = None
    handles: dict[str, Any] = field(default_factory=dict)
    hardware: dict[str, Any] = field(default_factory=dict)


@dataclass
class CrashInfo:
    exception_code: Optional[str] = None
    exception_type: Optional[str] = None
    exception_message: Optional[str] = None
    crash_address: Optional[str] = None
    crash_module_native: Optional[str] = None
    managed_stack: list[str] = field(default_factory=list)
    faulting_module_path: Optional[str] = None


@dataclass
class ModuleInfo:
    autodesk: list[dict[str, str]] = field(default_factory=list)
    dotnet: list[dict[str, str]] = field(default_factory=list)
    third_party: list[dict[str, str]] = field(default_factory=list)
    total: int = 0


@dataclass
class InstallInfo:
    bundles: list[dict[str, Any]] = field(default_factory=list)
    applications: list[dict[str, Any]] = field(default_factory=list)
    relevant_packages: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Findings:
    schema_version: str = "1.0"
    bundle: BundleInfo = field(default_factory=lambda: BundleInfo(id=""))
    product: ProductInfo = field(default_factory=ProductInfo)
    runtime: RuntimeInfo = field(default_factory=RuntimeInfo)
    crash: CrashInfo = field(default_factory=CrashInfo)
    modules: ModuleInfo = field(default_factory=ModuleInfo)
    install: InstallInfo = field(default_factory=InstallInfo)
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Extraction
# --------------------------------------------------------------------------

def _safe_extractall(zf: zipfile.ZipFile, target_dir: Path) -> None:
    """Extract zf into target_dir with path-traversal (zip-slip) protection.

    CER bundles arrive from the wild (Autodesk's CER pipeline, customer
    uploads). Untrusted member names could contain '../' or absolute Windows
    paths; both would escape target_dir under stock ZipFile.extractall.
    We resolve every member's destination against the target and refuse the
    whole archive if any member lands outside.
    """
    target = target_dir.resolve()
    for name in zf.namelist():
        dest = (target / name).resolve()
        if target != dest and target not in dest.parents:
            sys.exit(f"ERROR: refusing to extract archive member outside target: {name!r}")
    zf.extractall(target_dir)


def extract_bundle(zip_path: Path, work_dir: Path) -> Path:
    """Extract the outer zip and every nested .extra.zip / .dmp.zip in place.

    CER bundles consistently use a top-level directory named with the bundle's
    numeric id. We don't rely on that — we extract flat and then walk the
    result for nested zips.

    Extraction is zip-slip-safe (see _safe_extractall).
    """
    if not zip_path.is_file():
        sys.exit(f"ERROR: bundle not found: {zip_path}")

    work_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        _safe_extractall(z, work_dir)

    # The outer zip almost always has exactly one top-level directory; cd into
    # it if so, so subsequent paths are predictable.
    entries = [p for p in work_dir.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
    else:
        inner = work_dir

    # Recursively unpack any nested .zip (CER convention: *.extra.zip / *.dmp.zip).
    # Track which zips we've already extracted so we don't loop forever
    # re-extracting the same files — bundles are shallow in practice but we
    # still want to be safe against multi-level nesting.
    seen: set[Path] = set()
    while True:
        new_zips = [p for p in inner.rglob("*.zip") if p not in seen]
        if not new_zips:
            break
        for nested in new_zips:
            seen.add(nested)
            try:
                with zipfile.ZipFile(nested) as nz:
                    _safe_extractall(nz, nested.parent)
            except zipfile.BadZipFile:
                # Some files happen to end in .zip but aren't — be defensive.
                continue

    return inner


# --------------------------------------------------------------------------
# Minidump
# --------------------------------------------------------------------------

def run_stackwalk(msw_bin: str, dmp_path: Path, out_path: Path) -> str:
    """Run minidump-stackwalk and return the textual report (also written to disk)."""
    result = subprocess.run(
        [msw_bin, "--human", str(dmp_path)],
        capture_output=True, text=True, check=False,
    )
    out_path.write_text(result.stdout, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        # Don't abort — stackwalk often returns non-zero on partial success.
        sys.stderr.write(
            f"[warn] minidump-stackwalk exit={result.returncode}, "
            f"stderr (first 300 chars): {result.stderr[:300]}\n"
        )
    return result.stdout


def parse_stackwalk_header(stackwalk_text: str) -> dict[str, Optional[str]]:
    """Extract the crash reason / address / native top frame from the human report."""
    header = {"crash_reason": None, "crash_address": None, "top_native_module": None}
    m = re.search(r"^Crash reason:\s+(\S+)", stackwalk_text, re.M)
    if m:
        header["crash_reason"] = m.group(1)
    m = re.search(r"^Crash address:\s+(\S+)", stackwalk_text, re.M)
    if m:
        header["crash_address"] = m.group(1)
    # First non-blank line under "Thread 0  (crashed)" gives us the top frame
    m = re.search(r"Thread \d+\s+\(crashed\).*?\n\s*0\s+(\S+)\s*\+\s*0x", stackwalk_text, re.S)
    if m:
        header["top_native_module"] = m.group(1)
    return header


# 917 modules makes for a long list; bucketize.
_MODULE_LINE_RE = re.compile(
    r"^\s*0x[0-9a-f]+\s*-\s*0x[0-9a-f]+\s+(?P<name>\S+\.dll|\S+\.exe)\s+(?P<ver>\S+)?",
    re.M,
)
_AUTODESK_PATTERNS = ("autodesk", "inventor", "adsk", "anark", "cer ", "vault")
_DOTNET_PATTERNS = ("coreclr", "clrjit", "system.", "microsoft.", "hostpolicy",
                    "hostfxr", "mscordac", "mscoree", "windowsbase", "presentationcore",
                    "presentationframework")


def parse_modules(stackwalk_text: str) -> ModuleInfo:
    info = ModuleInfo()
    for match in _MODULE_LINE_RE.finditer(stackwalk_text):
        name = match.group("name").strip()
        ver = (match.group("ver") or "").strip()
        entry = {"name": name, "version": ver}
        lname = name.lower()
        if any(p in lname for p in _AUTODESK_PATTERNS):
            info.autodesk.append(entry)
        elif any(p in lname for p in _DOTNET_PATTERNS):
            info.dotnet.append(entry)
        else:
            info.third_party.append(entry)
        info.total += 1
    return info


def scan_dump_strings(dmp_path: Path) -> dict[str, Optional[str]]:
    """Strings-scan the dump for managed exception type and faulting binary path.

    MiniDumpWithCodeSegs captures code pages and thread stacks but not the
    managed heap. Exception type strings, however, are stored in CLR EE
    metadata pages which ARE in the dump. We look for:
      - A unique 'System.<Capital><...>Exception' string (the type name)
      - A path like '*\\Autodesk\\Inventor Addins\\*\\*.dll'  (the add-in DLL)
    """
    out: dict[str, Optional[str]] = {"exception_type": None, "faulting_dll": None}

    # ASCII first (CoreCLR stores type names as ASCII metadata strings)
    try:
        ascii_strings = subprocess.run(
            ["strings", str(dmp_path)], capture_output=True, text=True, check=True
        ).stdout
    except FileNotFoundError:
        return out  # `strings` not present — best-effort feature

    exc_types = sorted(set(re.findall(r"System\.[A-Z][A-Za-z]+Exception\b", ascii_strings)))
    # Filter out the very generic ones that show up in nearly every dump.
    NOISE = {"System.Exception", "System.SystemException"}
    exc_types = [e for e in exc_types if e not in NOISE]
    if exc_types:
        # If there's exactly one, take it. If there's more, take all and let
        # the caller decide (record in 'notes' field).
        out["exception_type"] = exc_types[0] if len(exc_types) == 1 else "; ".join(exc_types)

    # UTF-16 for the add-in path (Windows paths are UTF-16LE in memory).
    try:
        utf16_strings = subprocess.run(
            ["strings", "-el", str(dmp_path)], capture_output=True, text=True, check=True
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        utf16_strings = ""

    # Look for Inventor add-in DLL paths first (highest-signal pattern).
    addin_match = re.search(
        r"[A-Z]:\\[^\r\n]+?\\Inventor Addins\\[^\r\n]+?\.dll",
        utf16_strings,
    )
    if addin_match:
        out["faulting_dll"] = addin_match.group(0).strip()

    return out


# --------------------------------------------------------------------------
# Protobuf decoding
# --------------------------------------------------------------------------

# Autodesk encodes key/value pairs as repeating proto messages of shape:
#   1 {
#     1: "<KEY>"
#     2 {
#       1: "<VALUE>"      <- usually
#       1: "<VALUE_2>"    <- sometimes repeated for list-valued fields
#     }
#   }
# Some VALUES contain escaped characters (\n, \t, embedded quotes); they're
# emitted by `protoc --decode_raw` in C-string-escaped form which we then
# unescape.
_PB_RECORD_RE = re.compile(
    r"""1\s*\{\s*
        1:\s*"(?P<key>(?:[^"\\]|\\.)*)"\s*
        2\s*\{\s*
        (?P<values>(?:1:\s*"(?:[^"\\]|\\.)*"\s*)+)
        \}\s*
        \}""",
    re.X,
)
_PB_VALUE_RE = re.compile(r'1:\s*"((?:[^"\\]|\\.)*)"')


def _unescape_c(s: str) -> str:
    """Undo protoc --decode_raw's C-string escaping."""
    return (s
            .replace("\\n", "\n").replace("\\t", "\t").replace("\\r", "\r")
            .replace('\\"', '"').replace("\\\\", "\\"))


def decode_protobuf(protoc_bin: str, pb_path: Path, out_path: Path) -> dict[str, list[str]]:
    """Return {key: [values]} from a CER protobuf telemetry file."""
    result = subprocess.run(
        [protoc_bin, "--decode_raw"],
        input=pb_path.read_bytes(),
        capture_output=True, check=False,
    )
    decoded = result.stdout.decode("utf-8", errors="replace")
    out_path.write_text(decoded, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        sys.stderr.write(
            f"[warn] protoc --decode_raw failed on {pb_path.name}, "
            f"stderr: {result.stderr.decode('utf-8', errors='replace')[:300]}\n"
        )

    kv: dict[str, list[str]] = {}
    for m in _PB_RECORD_RE.finditer(decoded):
        key = _unescape_c(m.group("key"))
        values = [_unescape_c(v) for v in _PB_VALUE_RE.findall(m.group("values"))]
        kv.setdefault(key, []).extend(values)
    return kv


# --------------------------------------------------------------------------
# The Autodesk CER 'AppCData' XML — the gold
# --------------------------------------------------------------------------

def parse_app_xml(xml_str: str, findings: Findings) -> None:
    """Parse the <CERData> XML embedded in rawdata-t2.pb's RP/AppXMLFile."""
    if not xml_str:
        return
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError as e:
        findings.notes.append(f"AppXMLFile XML parse failed: {e}")
        return

    pi = root.find("ProductInformation")
    if pi is not None:
        findings.product.name = pi.get("name") or findings.product.name
        findings.product.build = pi.get("build_version") or findings.product.build
        findings.product.version_label = pi.get("version_label") or findings.product.version_label
        findings.product.registry_version = pi.get("registry_version") or findings.product.registry_version
        findings.product.locale = pi.get("registry_localeID") or findings.product.locale
        cur = pi.get("current_session_length")
        if cur and cur.isdigit():
            findings.runtime.session_length_s = int(cur)
        ssc = pi.get("session_start_count")
        if ssc and ssc.isdigit():
            findings.runtime.session_start_count = int(ssc)
        scc = pi.get("session_clean_close_count")
        if scc and scc.isdigit():
            findings.runtime.session_clean_close_count = int(scc)

    ri = root.find("RuntimeInformation")
    if ri is not None:
        doc = ri.find("Document")
        if doc is not None:
            findings.runtime.active_document = doc.get("active")

        up = ri.find("Uptime")
        if up is not None:
            cc = up.get("crashes")
            if cc and cc.isdigit():
                findings.runtime.crashes_counter = int(cc)

        dump = ri.find("Dump")
        if dump is not None:
            cmds = dump.find("Commands")
            if cmds is not None:
                findings.runtime.last_command = cmds.get("last")
            reqs = dump.find("Requests")
            if reqs is not None:
                findings.runtime.last_request = reqs.get("last")
            misc = dump.find("Misc")
            if misc is not None:
                findings.runtime.handles = {
                    "gdi_at_crash": _to_int(misc.get("GDI_Objects")),
                    "user_at_crash": _to_int(misc.get("USEROBJECTS")),
                    "gdi_peak": _to_int(misc.get("GDIOBJECTSPEAK")),
                    "user_peak": _to_int(misc.get("USEROBJECTSPEAK")),
                }
                clr_v = misc.get("CLR_version") or ""
                m = re.search(r"CLR Version:\s*([\d\.]+)", clr_v)
                if m:
                    findings.runtime.clr_version = m.group(1)

            for exc in dump.findall(".//Exception"):
                if exc.get("code"):
                    findings.crash.exception_code = exc.get("code")
                if exc.get("text"):
                    findings.crash.exception_message = exc.get("text") or None
                if exc.get("address"):
                    findings.crash.crash_address = exc.get("address")


def _to_int(s: Optional[str]) -> Optional[int]:
    try:
        return int(s) if s and s.strip().isdigit() else None
    except (TypeError, ValueError):
        return None


def extract_managed_stack_from_appcdata(appcdata: str) -> list[str]:
    """RP/AppCData contains the CLR stack trace as plain text after 'CLR Stack Trace:'."""
    if not appcdata:
        return []
    m = re.search(r"CLR Stack Trace:\s*\n((?:\s*at .+\n?)+)", appcdata)
    if not m:
        return []
    block = m.group(1)
    return [line.strip() for line in block.splitlines() if line.strip().startswith("at ")]


# --------------------------------------------------------------------------
# Install.db (SQLite)
# --------------------------------------------------------------------------

def query_install_db(db_path: Path, txt_out: Path) -> InstallInfo:
    if not db_path.is_file():
        return InstallInfo()

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cur = con.cursor()
    info = InstallInfo()

    def cols(table: str) -> list[str]:
        return [c[1] for c in cur.execute(f"PRAGMA table_info('{table}')").fetchall()]

    KEEP = {"name", "version", "state", "displayname", "displayversion"}

    def fetch(table: str) -> list[dict[str, Any]]:
        present = [c for c in cols(table) if c.lower() in KEEP]
        if not present:
            return []
        sql = f"SELECT {', '.join(present)} FROM {table}"
        rows = []
        for row in cur.execute(sql):
            rows.append(dict(zip(present, row)))
        return rows

    try:
        info.bundles = fetch("Bundle")
        info.applications = fetch("Application")
        # Filter the (very long) Package list to Inventor-relevant entries
        pcols = [c for c in cols("Package") if c.lower() in KEEP]
        name_col = next((c for c in cols("Package") if c.lower() == "name"), None)
        if pcols and name_col:
            sql = (
                f"SELECT {', '.join(pcols)} FROM Package "
                f"WHERE {name_col} LIKE '%Inventor%' "
                f"   OR {name_col} LIKE '%CER%' "
                f"   OR {name_col} LIKE '%.NET%' "
                f"   OR {name_col} LIKE '%ASP%' "
                f"   OR {name_col} LIKE '%Vault%' "
                f"   OR {name_col} LIKE '%Licens%' "
                f"ORDER BY {name_col}"
            )
            for row in cur.execute(sql):
                info.relevant_packages.append(dict(zip(pcols, row)))
    finally:
        con.close()

    # Also write a flat text dump for the user to scan
    lines: list[str] = []
    for title, rows in (("Bundle", info.bundles),
                        ("Application", info.applications),
                        ("Package (Inventor / CER / .NET / Vault / Licensing)",
                         info.relevant_packages)):
        lines.append(f"=== {title} ===")
        for r in rows:
            lines.append(" | ".join(str(v) for v in r.values()))
        lines.append("")
    txt_out.write_text("\n".join(lines), encoding="utf-8")
    return info


# --------------------------------------------------------------------------
# Orchestrator
# --------------------------------------------------------------------------

def _trace(msg: str) -> None:
    """Phase tracer (off by default — set INVENTOR_CER_ANALYZER_TRACE=1 to enable).

    Useful for debugging hangs/slow phases. Off in normal use so the script's
    stdout stays clean for the user.
    """
    if os.environ.get("INVENTOR_CER_ANALYZER_TRACE", "0") != "0":
        sys.stderr.write(f"[analyze_bundle] {msg}\n")
        sys.stderr.flush()


def analyze(bundle_zip: Path, out_dir: Path) -> Findings:
    _trace("locating tools")
    msw = find_tool("minidump-stackwalk", "msw/minidump-stackwalk")
    protoc = find_tool("protoc", "protoc/bin/protoc")

    _trace(f"preparing output dirs under {out_dir}")
    work_dir = out_dir / "work"
    extracted_root = out_dir / "extracted"
    analysis_dir = out_dir / "analysis"
    for d in (work_dir, extracted_root, analysis_dir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    _trace("extracting bundle")
    bundle_root = extract_bundle(bundle_zip, work_dir)
    _trace(f"bundle_root={bundle_root}")

    # Locate canonical artifacts within the extracted tree
    def first_match(pattern: str) -> Optional[Path]:
        matches = list(bundle_root.rglob(pattern))
        return matches[0] if matches else None

    dmp = first_match("*.dmp")
    install_db = first_match("Install.db")
    rawdata_t1 = first_match("rawdata-t1.pb")
    rawdata_t2 = first_match("rawdata-t2.pb")
    graphic = first_match("graphic-data-t1.pb")
    txt_log = first_match("Inventor*.txt")
    summary_log = first_match("Summary.log")

    findings = Findings()
    findings.bundle.input_path = str(bundle_zip)
    findings.bundle.id = bundle_root.name

    if dmp is None:
        sys.exit("ERROR: no .dmp found inside bundle — wrong archive type?")

    # --- minidump
    _trace(f"running minidump-stackwalk on {dmp.name}")
    sw_text = run_stackwalk(msw, dmp, analysis_dir / "stackwalk.txt")
    _trace(f"  stackwalk: {len(sw_text)} chars")
    sw_header = parse_stackwalk_header(sw_text)
    findings.crash.crash_address = (
        sw_header["crash_address"] or findings.crash.crash_address
    )
    findings.crash.crash_module_native = sw_header["top_native_module"]
    if sw_header["crash_reason"]:
        findings.notes.append(f"minidump crash_reason: {sw_header['crash_reason']}")

    findings.modules = parse_modules(sw_text)

    # --- strings scan for exception type + faulting DLL
    _trace("scanning dump strings (ASCII + UTF-16)")
    scan = scan_dump_strings(dmp)
    _trace(f"  scan: type={scan['exception_type']!r} dll={scan['faulting_dll']!r}")
    findings.crash.exception_type = scan["exception_type"]
    findings.crash.faulting_module_path = scan["faulting_dll"]

    # --- protobufs
    _trace("decoding protobufs")
    pb_data: dict[str, dict[str, list[str]]] = {}
    for pb_path in filter(None, (rawdata_t1, rawdata_t2, graphic)):
        decoded_out = analysis_dir / f"{pb_path.name}.decoded.txt"
        pb_data[pb_path.name] = decode_protobuf(protoc, pb_path, decoded_out)
        _trace(f"  {pb_path.name}: {len(pb_data[pb_path.name])} keys")

    # The XML and CLR stack live inside rawdata-t2.pb
    if rawdata_t2 and rawdata_t2.name in pb_data:
        kv = pb_data[rawdata_t2.name]
        app_xml = (kv.get("RP/AppXMLFile") or [""])[0]
        app_cdata = (kv.get("RP/AppCData") or [""])[0]
        parse_app_xml(app_xml, findings)
        findings.crash.managed_stack = extract_managed_stack_from_appcdata(app_cdata)
        # CLR version may also live under AppCData if the Misc block didn't have it
        if findings.runtime.clr_version is None:
            m = re.search(r"CLR Version:\s*([\d\.]+)", app_cdata)
            if m:
                findings.runtime.clr_version = m.group(1)

    # Bundle crash timestamp from the minidump header is more reliable than the filename.
    # The `file` command (Linux/macOS) prints a parseable timestamp; on Windows it isn't
    # present, so we silently skip rather than crashing the whole analysis.
    # TODO: derive crash_time_utc from minidump-stackwalk --human output instead, which
    # would work cross-platform without shelling out to `file`.
    try:
        file_output = subprocess.run(
            ["file", str(dmp)], capture_output=True, text=True, check=False,
        ).stdout
        m = re.search(r"Mini DuMP crash report,.*?,\s*(.+?GMT|.+?\d{4})\s*,", file_output)
        if m:
            findings.bundle.crash_time_utc = m.group(1).strip()
    except FileNotFoundError:
        # `file` not available (typical on Windows). crash_time_utc stays None;
        # other extraction paths (filename, protobuf headers) may still populate it.
        pass

    # Graphic hardware
    if graphic and graphic.name in pb_data:
        kv = pb_data[graphic.name]
        findings.runtime.hardware = {
            "gpu": (kv.get("AI/d3d/Description") or [None])[0],
            "system_model": (kv.get("AI/dx.system/SystemModel") or [None])[0],
            "gpu_memory": (kv.get("AI/dx.graphic/GraphicsHWMemory") or [None])[0],
        }

    # --- Install.db
    if install_db:
        _trace(f"querying {install_db.name}")
        findings.install = query_install_db(install_db, analysis_dir / "install_db.txt")
        _trace(f"  bundles={len(findings.install.bundles)} apps={len(findings.install.applications)} pkg={len(findings.install.relevant_packages)}")
        # Pull installed .NET runtime versions out of the package table for cross-check
        for p in findings.install.relevant_packages:
            name = (p.get("name") or "").lower()
            ver = p.get("version") or ""
            if ".net windows desktop runtime" in name:
                findings.runtime.dotnet_runtime_installed = ver
            elif "asp.net core runtime" in name:
                findings.runtime.asp_net_core_installed = ver

    # --- stage extracted artifacts (one flat directory the user can browse)
    for src in filter(None, (dmp, install_db, rawdata_t1, rawdata_t2, graphic,
                             txt_log, summary_log)):
        shutil.copy2(src, extracted_root / src.name)

    # Clean up the staging directory — its contents are already mirrored in
    # extracted/ and the analysis/ files. Leaving it around just confuses
    # downstream consumers and (on some mounted filesystems) the perms make
    # it un-removable later. Best-effort: don't fail the run if cleanup errors.
    try:
        shutil.rmtree(work_dir, ignore_errors=True)
    except Exception:
        pass

    _trace("done")
    return findings


def _upsert_to_store(db_path: Path, findings_dict: dict) -> bool:
    """Write findings into the plugin's shared crash store. Return True on success.

    Imported lazily so analyze_bundle.py can still run standalone (e.g. for
    debugging) without the plugin layout being in place. The plugin layout
    looks like:
        autodesk-inventor/
            scripts/crash_store.py                                  <- target
            skills/inventor-cer-analyzer/scripts/analyze_bundle.py  <- this file
    So we walk up THREE directories from this file to reach the plugin root,
    then descend into 'scripts/'.
    """
    plugin_scripts = Path(__file__).resolve().parents[3] / "scripts"
    sys.path.insert(0, str(plugin_scripts))
    try:
        import crash_store  # type: ignore[import-not-found]
    except ImportError as e:
        sys.stderr.write(
            f"[warn] --db given but couldn't import crash_store from "
            f"{plugin_scripts}: {e}. Skipping store write.\n"
        )
        return False
    conn = crash_store.open_store(db_path)
    try:
        bundle_id = crash_store.upsert_findings(conn, findings_dict)
        _trace(f"upserted bundle_id={bundle_id} into {db_path}")
        return True
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Analyze an Autodesk Inventor CER bundle.")
    ap.add_argument("--bundle", required=True, type=Path,
                    help="Path to the CER zip (e.g. 1779121215277.zip)")
    ap.add_argument("--out", required=True, type=Path,
                    help="Output directory (will be created / overwritten)")
    ap.add_argument("--db", type=Path, default=None,
                    help="Optional path to crashes.db. When given, this run's "
                         "findings are upserted into the shared store so the "
                         "inventor-crash-trends skill can build a dashboard.")
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    findings = analyze(args.bundle, args.out)

    findings_dict = dataclasses.asdict(findings)
    findings_path = args.out / "findings.json"
    findings_path.write_text(
        json.dumps(findings_dict, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"OK: wrote {findings_path}")
    print(f"     extracted/   {args.out/'extracted'}")
    print(f"     analysis/    {args.out/'analysis'}")

    if args.db is not None:
        if _upsert_to_store(args.db, findings_dict):
            print(f"     store        upserted into {args.db}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
