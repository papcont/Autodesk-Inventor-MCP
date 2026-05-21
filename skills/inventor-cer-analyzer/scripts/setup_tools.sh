#!/usr/bin/env bash
# setup_tools.sh — idempotent installer for the Inventor CER analyzer toolchain.
#
# Installs (if missing) into ~/.cache/inventor-cer-analyzer/:
#   - minidump-stackwalk  (rust-minidump GitHub release, sha256 verified)
#   - protoc              (protobuf-compiler GitHub release)
#
# Side effects: writes binaries under ~/.cache/inventor-cer-analyzer/{msw,protoc}.
# Stdout:       prints resolved paths and `export PATH=...` line to source.
# Exit:         0 on success, non-zero on any failure (including network).
#
# Safe to call repeatedly. Existing installs are detected by version probe.

set -euo pipefail

# --- versions (pin these; refresh by hand if you want a newer toolchain) ---
MSW_VERSION="0.26.1"
MSW_URL="https://github.com/rust-minidump/rust-minidump/releases/download/v${MSW_VERSION}/minidump-stackwalk-x86_64-unknown-linux-gnu.tar.xz"

PROTOC_VERSION="28.3"
PROTOC_URL="https://github.com/protocolbuffers/protobuf/releases/download/v${PROTOC_VERSION}/protoc-${PROTOC_VERSION}-linux-x86_64.zip"

CACHE_DIR="${INVENTOR_CER_ANALYZER_CACHE:-$HOME/.cache/inventor-cer-analyzer}"
mkdir -p "$CACHE_DIR"

log()  { printf '[setup_tools] %s\n' "$*" >&2; }
fail() { printf '[setup_tools] ERROR: %s\n' "$*" >&2; exit 1; }

# --- minidump-stackwalk ----------------------------------------------------
MSW_DIR="$CACHE_DIR/msw"
MSW_BIN="$MSW_DIR/minidump-stackwalk"

install_msw() {
    log "Installing minidump-stackwalk v$MSW_VERSION..."
    local tmp; tmp="$(mktemp -d)"
    trap "rm -rf '$tmp'" RETURN

    curl -fsSL "$MSW_URL" -o "$tmp/msw.tar.xz" || fail "Failed to download $MSW_URL"
    # Pull the publisher's sha256 alongside the artifact and verify
    local expected actual
    expected="$(curl -fsSL "$MSW_URL.sha256" | awk '{print $1}')" \
        || fail "Failed to fetch sha256 for $MSW_URL"
    actual="$(sha256sum "$tmp/msw.tar.xz" | awk '{print $1}')"
    [[ "$expected" == "$actual" ]] \
        || fail "sha256 mismatch for minidump-stackwalk (expected $expected, got $actual)"

    rm -rf "$MSW_DIR"
    mkdir -p "$MSW_DIR"
    tar -xf "$tmp/msw.tar.xz" -C "$MSW_DIR" --strip-components=1 \
        || fail "Failed to extract msw archive"
    chmod +x "$MSW_BIN"
}

if [[ -x "$MSW_BIN" ]] && "$MSW_BIN" --version 2>/dev/null | grep -q "$MSW_VERSION"; then
    log "minidump-stackwalk v$MSW_VERSION already installed ($MSW_BIN)"
else
    install_msw
fi

# --- protoc -----------------------------------------------------------------
PROTOC_DIR="$CACHE_DIR/protoc"
PROTOC_BIN="$PROTOC_DIR/bin/protoc"

install_protoc() {
    log "Installing protoc v$PROTOC_VERSION..."
    local tmp; tmp="$(mktemp -d)"
    trap "rm -rf '$tmp'" RETURN

    curl -fsSL "$PROTOC_URL" -o "$tmp/protoc.zip" \
        || fail "Failed to download $PROTOC_URL"

    rm -rf "$PROTOC_DIR"
    mkdir -p "$PROTOC_DIR"
    ( cd "$PROTOC_DIR" && unzip -oq "$tmp/protoc.zip" ) \
        || fail "Failed to extract protoc archive"
    chmod +x "$PROTOC_BIN"
}

if [[ -x "$PROTOC_BIN" ]] && "$PROTOC_BIN" --version 2>/dev/null | grep -q "$PROTOC_VERSION"; then
    log "protoc v$PROTOC_VERSION already installed ($PROTOC_BIN)"
else
    install_protoc
fi

# --- summary ---------------------------------------------------------------
log "Done."
log "  $($MSW_BIN --version)"
log "  $($PROTOC_BIN --version)"

# Print an export line the caller can `eval` if it wants to pull these onto PATH
echo "export PATH=\"$MSW_DIR:$PROTOC_DIR/bin:\$PATH\""
