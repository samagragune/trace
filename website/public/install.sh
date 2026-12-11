#!/bin/sh
# Trace installer for macOS, Linux and WSL.
#
#   curl -fsSL https://trace-debugger.vercel.app/install.sh | sh
#
# Installs Trace from GitHub into its own isolated environment, using the first of:
#   1. uv     (uv tool install)
#   2. pipx   (pipx install)
#   3. a private virtual environment in ~/.trace/venv, with a `trace` launcher in ~/.local/bin
# Needs Python 3.11 or newer. Rerun it to update. Read it first if you like: it is short.
#
# Environment overrides:
#   TRACE_SOURCE   what to install (default: git+https://github.com/samagragune/trace)
#   TRACE_BIN_DIR  where the launcher goes for the venv method (default: ~/.local/bin)

set -eu

SOURCE="${TRACE_SOURCE:-git+https://github.com/samagragune/trace}"
BIN_DIR="${TRACE_BIN_DIR:-$HOME/.local/bin}"
VENV_DIR="${TRACE_HOME:-$HOME/.trace}/venv"

say() { printf '\033[1;33mtrace\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31merror\033[0m %s\n' "$*" >&2; exit 1; }

find_python() {
    for candidate in python3.13 python3.12 python3.11 python3 python; do
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
            echo "$candidate"
            return 0
        fi
    done
    return 1
}

command -v git >/dev/null 2>&1 || fail "git is needed to fetch Trace. Install git and run this again."

if command -v uv >/dev/null 2>&1; then
    say "installing with uv"
    uv tool install --force --python ">=3.11" "trace-agent @ $SOURCE"
    METHOD="uv"
else
    PYTHON="$(find_python)" || fail "Python 3.11 or newer was not found. Install it (https://www.python.org/downloads/) or install uv (https://docs.astral.sh/uv/), then run this again."
    if command -v pipx >/dev/null 2>&1; then
        say "installing with pipx ($("$PYTHON" --version))"
        pipx install --force --python "$PYTHON" "$SOURCE"
        METHOD="pipx"
    else
        say "installing into $VENV_DIR ($("$PYTHON" --version))"
        "$PYTHON" -m venv "$VENV_DIR" || fail "could not create a virtual environment (on Debian/Ubuntu: sudo apt install python3-venv)"
        "$VENV_DIR/bin/python" -m pip install --quiet --upgrade pip
        "$VENV_DIR/bin/python" -m pip install --quiet --upgrade "$SOURCE"
        mkdir -p "$BIN_DIR"
        ln -sf "$VENV_DIR/bin/trace" "$BIN_DIR/trace"
        METHOD="venv"
    fi
fi

say "installed ($METHOD)"
if command -v trace >/dev/null 2>&1 && trace --version >/dev/null 2>&1; then
    say "ready ($(trace --version)). Open a project folder and run: trace"
else
    case "$METHOD" in
        venv) DIR="$BIN_DIR" ;;
        *) DIR="$HOME/.local/bin" ;;
    esac
    say "add $DIR to your PATH, open a new terminal, then run: trace"
    say "  e.g.  echo 'export PATH=\"$DIR:\$PATH\"' >> ~/.profile"
fi
