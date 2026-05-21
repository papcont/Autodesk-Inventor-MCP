#!/usr/bin/env python3
"""
setup_tools.py — idempotent, cross-platform installer for the Inventor CER
analyzer toolchain.

Installs (if missing) into the cache directory:
  - minidump-stackwalk  (rust-minidump GitHub release, sha256-verified against
                         the release's SHA256SUMS file)
  - protoc              (protobuf GitHub release; protoc releases don't publish
                         a checksums file, so we download without verification
                         and log a notice)

Cache: $INVENTOR_CER_ANALYZER_CACHE if set, else ~/.cache/inventor-cer-analyzer
Exit:  0 on success, non-zero on failure.

Safe to call repeatedly. Existing installs are detected by version probe so
re-running is a no-op once the toolchain is present.

Cross-platform: detects Windows / Linux / macOS at runtime and pulls the
matching binaries. Stdlib only — no pip install required.
"""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# --------------------------------------------------------------------------
# Versions (pin these; bump by hand when you want a newer toolchain).
# --------------------------------------------------------------------------

MSW_VERSION = "0.26.1"
PROTOC_VERSION = "28.3"

# --------------------------------------------------------------------------
# Cache layout
# --------------------------------------------------------------------------

CACHE_DIR = Path(os.environ.get(
    "INVENTOR_CER_ANALYZER_CACHE",
    Path.home() / ".cache" / "inventor-cer-analyzer",
))


def _log(msg: str) -> None:
    print(f"[setup_tools] {msg}", file=sys.stderr)


def _fail(msg: str) -> None:
    print(f"[setup_tools] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


# --------------------------------------------------------------------------
# Platform detection
# --------------------------------------------------------------------------

def detect_platform() -> tuple[str, str, str, str]:
    """Return (msw_asset, msw_archive_type, protoc_asset, exe_suffix)."""
    sysname = platform.system()
    arch = platform.machine().lower()

    if sysname == "Windows":
        return (
            "minidump-stackwalk-x86_64-pc-windows-msvc.zip", "zip",
            f"protoc-{PROTOC_VERSION}-win64.zip",
            ".exe",
        )
    if sysname == "Linux":
        if arch in ("x86_64", "amd64"):
            return (
                "minidump-stackwalk-x86_64-unknown-linux-gnu.tar.xz", "tarxz",
                f"protoc-{PROTOC_VERSION}-linux-x86_64.zip",
                "",
            )
        _fail(f"Unsupported Linux architecture: {arch}")
    if sysname == "Darwin":
        if arch in ("x86_64", "amd64"):
            return (
                "minidump-stackwalk-x86_64-apple-darwin.tar.xz", "tarxz",
                f"protoc-{PROTOC_VERSION}-osx-x86_64.zip",
                "",
            )
        if arch in ("arm64", "aarch64"):
            return (
                "minidump-stackwalk-aarch64-apple-darwin.tar.xz", "tarxz",
                f"protoc-{PROTOC_VERSION}-osx-aarch_64.zip",
                "",
            )
        _fail(f"Unsupported macOS architecture: {arch}")
    _fail(f"Unsupported OS: {sysname}")
    return ("", "", "", "")  # unreachable; satisfies type checker


# --------------------------------------------------------------------------
# Download + verification
# --------------------------------------------------------------------------

def _download(url: str, dst: Path) -> None:
    _log(f"GET {url}")
    try:
        urllib.request.urlretrieve(url, dst)  # noqa: S310 (URLs are pinned to GitHub releases)
    except Exception as exc:  # broad: urlretrieve can throw a wide range of network errors
        _fail(f"failed to download {url}: {exc}")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_extract_zip(archive: Path, target: Path) -> None:
    """Extract a zip with path-traversal protection (zip-slip)."""
    target = target.resolve()
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            dest = (target / name).resolve()
            if target != dest and target not in dest.parents:
                _fail(f"refusing to extract member outside target dir: {name!r}")
        z.extractall(target)


def _safe_extract_tarxz(archive: Path, target: Path) -> None:
    """Extract a tar.xz with path-traversal protection (zip-slip)."""
    target = target.resolve()
    with tarfile.open(archive, "r:xz") as t:
        for m in t.getmembers():
            dest = (target / m.name).resolve()
            if target != dest and target not in dest.parents:
                _fail(f"refusing to extract member outside target dir: {m.name!r}")
        # Python 3.12+ supports `filter='data'`; older versions ignore it.
        try:
            t.extractall(target, filter="data")  # type: ignore[arg-type]
        except TypeError:
            t.extractall(target)


def _probe_version(binary: Path, expected: str) -> bool:
    try:
        out = subprocess.run(
            [str(binary), "--version"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        return expected in (out.stdout + out.stderr)
    except Exception:
        return False


# --------------------------------------------------------------------------
# minidump-stackwalk
# --------------------------------------------------------------------------

def install_msw(asset_name: str, archive_type: str, exe_suffix: str) -> Path:
    msw_dir = CACHE_DIR / "msw"
    msw_bin = msw_dir / f"minidump-stackwalk{exe_suffix}"

    if msw_bin.is_file() and _probe_version(msw_bin, MSW_VERSION):
        _log(f"minidump-stackwalk v{MSW_VERSION} already installed at {msw_bin}")
        return msw_bin

    base = f"https://github.com/rust-minidump/rust-minidump/releases/download/v{MSW_VERSION}"
    asset_url = f"{base}/{asset_name}"
    sums_url = f"{base}/SHA256SUMS"

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        archive = tmpdir / asset_name
        _download(asset_url, archive)

        # Best-effort verification against the release's SHA256SUMS file.
        # Not all rust-minidump release tags publish a SHA256SUMS sidecar; when
        # it's missing we proceed with a clear notice rather than failing the
        # install — the binary itself comes from a pinned GitHub release URL.
        sums_file = tmpdir / "SHA256SUMS"
        try:
            urllib.request.urlretrieve(sums_url, sums_file)  # noqa: S310
        except Exception as exc:
            _log(f"NOTE: SHA256SUMS not published for v{MSW_VERSION} ({exc}); "
                 "skipping sha256 verification")
        else:
            expected = None
            for line in sums_file.read_text().splitlines():
                parts = line.strip().split(maxsplit=1)
                if len(parts) == 2 and parts[1].lstrip("*") == asset_name:
                    expected = parts[0]
                    break
            if expected is None:
                _log(f"NOTE: SHA256SUMS did not list {asset_name}; "
                     "skipping sha256 verification")
            else:
                actual = _sha256(archive)
                if actual != expected:
                    _fail(f"sha256 mismatch for {asset_name}: "
                          f"expected {expected}, got {actual}")
                _log(f"sha256 verified: {asset_name}")

        # Extract into a clean msw_dir
        if msw_dir.exists():
            shutil.rmtree(msw_dir)
        msw_dir.mkdir(parents=True)
        if archive_type == "zip":
            _safe_extract_zip(archive, msw_dir)
        elif archive_type == "tarxz":
            _safe_extract_tarxz(archive, msw_dir)
        else:
            _fail(f"unknown archive type: {archive_type}")

        # The archives may nest the binary one directory deep. Find and canonicalize.
        found = next(msw_dir.rglob(f"minidump-stackwalk{exe_suffix}"), None)
        if found is None:
            _fail(f"minidump-stackwalk{exe_suffix} not found in extracted archive")
        if found != msw_bin:
            shutil.move(str(found), str(msw_bin))
        if not exe_suffix:  # Unix-style — ensure executable bit
            msw_bin.chmod(msw_bin.stat().st_mode | 0o111)

    _log(f"minidump-stackwalk installed at {msw_bin}")
    return msw_bin


# --------------------------------------------------------------------------
# protoc
# --------------------------------------------------------------------------

def install_protoc(asset_name: str, exe_suffix: str) -> Path:
    protoc_dir = CACHE_DIR / "protoc"
    protoc_bin = protoc_dir / "bin" / f"protoc{exe_suffix}"

    if protoc_bin.is_file() and _probe_version(protoc_bin, PROTOC_VERSION):
        _log(f"protoc v{PROTOC_VERSION} already installed at {protoc_bin}")
        return protoc_bin

    base = f"https://github.com/protocolbuffers/protobuf/releases/download/v{PROTOC_VERSION}"
    asset_url = f"{base}/{asset_name}"

    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / asset_name
        _download(asset_url, archive)
        _log("NOTE: protobuf release does not publish a SHA256SUMS file; "
             "downloaded without verification")

        if protoc_dir.exists():
            shutil.rmtree(protoc_dir)
        protoc_dir.mkdir(parents=True)
        _safe_extract_zip(archive, protoc_dir)

        if not protoc_bin.is_file():
            _fail(f"protoc binary not at expected path {protoc_bin}")
        if not exe_suffix:  # Unix-style — ensure executable bit
            protoc_bin.chmod(protoc_bin.stat().st_mode | 0o111)

    _log(f"protoc installed at {protoc_bin}")
    return protoc_bin


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    msw_asset, msw_archive_type, protoc_asset, exe_suffix = detect_platform()
    msw_bin = install_msw(msw_asset, msw_archive_type, exe_suffix)
    protoc_bin = install_protoc(protoc_asset, exe_suffix)

    _log("Done.")
    _log(f"  {_capture_version(msw_bin)}")
    _log(f"  {_capture_version(protoc_bin)}")

    # On Unix shells, emit a one-liner the caller can `eval` to put both on PATH.
    # On Windows we skip this — analyze_bundle.py finds these via the cache dir.
    if not exe_suffix:
        print(f'export PATH="{msw_bin.parent}:{protoc_bin.parent}:$PATH"')
    return 0


def _capture_version(binary: Path) -> str:
    out = subprocess.run(
        [str(binary), "--version"],
        capture_output=True, text=True, check=False,
    )
    return (out.stdout or out.stderr).strip()


if __name__ == "__main__":
    sys.exit(main())
