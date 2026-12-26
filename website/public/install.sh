#!/bin/sh
# Trace installer for macOS, Linux and WSL.
#
#   curl -fsSL https://trace-debugger.vercel.app/install.sh | sh
#
# Installs Trace from GitHub into its own isolated environment, using the first of:
#   1. uv     (uv tool install)
#   2. pipx   (pipx install)
#   3. a private virtual environment in ~/.trace/venv
# then links `trace` into a folder that is already on your PATH (~/.local/bin, ~/bin, Homebrew's
# bin...), so it works at once. Only if none is writable does it add ~/.local/bin to your shell files.
# Needs Python 3.11 or newer and git. Rerun it to update. Read it first if you like.
#
# Uninstall: rm -rf ~/.trace/venv and the `trace` link it reports (rm -rf ~/.trace for settings,
# history and the saved key).
#
# Environment overrides:
#   TRACE_SOURCE          what to install (default: git+https://github.com/samagragune/trace)
#   TRACE_BIN_DIR         preferred folder for the `trace` link (default: ~/.local/bin)
#   TRACE_NO_MODIFY_PATH  set to 1 to skip linking and shell-file edits

set -eu

SOURCE="${TRACE_SOURCE:-git+https://github.com/samagragune/trace}"
BIN_DIR="${TRACE_BIN_DIR:-$HOME/.local/bin}"
VENV_DIR="${TRACE_HOME:-$HOME/.trace}/venv"

say() { printf '\033[1;33mtrace\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31merror\033[0m %s\n' "$*" >&2; exit 1; }
fetch() {  # fetch URL FILE, with curl or wget (one of them is everywhere this script runs)
    if command -v curl >/dev/null 2>&1; then curl -fsSL -o "$2" "$1"; else wget -q -O "$2" "$1"; fi
}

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

# pip has no overall progress bar, so Trace builds one:
#   0-50%   download: resolve once (--dry-run --report) to learn how many packages are needed, then
#           count pip's "Collecting" lines as the real run fetches them;
#   50-100% install: count packages that have landed in site-packages (pip is silent while unpacking).
install_with_progress() {
    py="$1"; spec="$2"
    venv="$(dirname "$(dirname "$py")")"
    work="$(mktemp -d 2>/dev/null || mktemp -d -t trace-install)"
    count_installed() { find "$venv" -maxdepth 5 -type d -name '*.dist-info' -path '*site-packages*' 2>/dev/null | wc -l | tr -d ' '; }
    tty=0; [ -t 1 ] && tty=1

    say "resolving dependencies..."
    total=0
    if "$py" -m pip install --dry-run --ignore-installed --quiet --disable-pip-version-check \
        --report "$work/report.json" "$spec" >/dev/null 2>&1; then
        total="$("$py" -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["install"]))' "$work/report.json" 2>/dev/null || echo 0)"
    fi
    [ "$total" -gt 0 ] 2>/dev/null || total=70
    before="$(count_installed)"
    say "downloading and installing $total packages"

    "$py" -m pip install --upgrade --progress-bar off --disable-pip-version-check "$spec" >"$work/log" 2>&1 &
    pid=$!
    last=-1; started=$(date +%s)
    while :; do
        running=1; kill -0 "$pid" 2>/dev/null || running=0
        collected=$(grep -cE '^(Collecting|Requirement already satisfied)' "$work/log" 2>/dev/null || true)
        [ "${collected:-0}" -gt "$total" ] && collected=$total
        if grep -q '^Installing collected packages' "$work/log" 2>/dev/null; then
            done_=$(( $(count_installed) - before )); [ "$done_" -lt 0 ] && done_=0; [ "$done_" -gt "$total" ] && done_=$total
            pct=$(( 50 + 49 * done_ / total )); note="installing: $done_ of $total packages unpacked"
            # pip installs in the order it lists; the next one without a dist-info is in progress.
            now=$(grep -m1 '^Installing collected packages: ' "$work/log" | sed 's/^Installing collected packages: //' |
                tr ',' '\n' | sed 's/^ *//' | sed -n "$(( done_ + 1 ))p")
            [ -n "$now" ] && note="$note  $now"
            [ "$now" = litellm ] && note="$note (large: a few minutes)"
        else
            pct=$(( 50 * ${collected:-0} / total )); note="downloading: ${collected:-0} of $total packages"
        fi
        [ "$running" = 0 ] && break
        if [ $(( pct / 10 )) -gt "$last" ]; then
            last=$(( pct / 10 ))
            [ "$tty" = 1 ] && printf '\r\033[K'
            printf '      %3d%%  %s  (%ss)\n' "$pct" "$note" "$(( $(date +%s) - started ))"
        elif [ "$tty" = 1 ]; then
            printf '\r\033[K      %3d%%  %s  (%ss)' "$pct" "$note" "$(( $(date +%s) - started ))"
        fi
        sleep 1
    done
    [ "$tty" = 1 ] && printf '\r\033[K'
    if wait "$pid"; then
        printf '      100%%  done  (%ss)\n' "$(( $(date +%s) - started ))"
        rm -rf "$work"
    else
        tail -n 25 "$work/log" >&2
        rm -rf "$work"
        fail "pip install failed (last lines above)"
    fi
}

command -v git >/dev/null 2>&1 || fail "git is needed to fetch Trace. Install git and run this again."

if command -v uv >/dev/null 2>&1; then
    say "installing with uv"
    uv tool install --force --reinstall-package trace-agent --python ">=3.11" "trace-agent @ $SOURCE"
    METHOD="uv"
    EXE="$(uv tool dir --bin)/trace"
else
    PYTHON="$(find_python)" || fail "Python 3.11 or newer was not found. Install it (https://www.python.org/downloads/) or install uv (https://docs.astral.sh/uv/), then run this again."
    if command -v pipx >/dev/null 2>&1; then
        say "installing with pipx ($("$PYTHON" --version))"
        pipx install --force --python "$PYTHON" "$SOURCE"
        METHOD="pipx"
        EXE="$(pipx environment --value PIPX_BIN_DIR)/trace"
    else
        say "[1/3] creating an environment in $VENV_DIR ($("$PYTHON" --version))"
        if ! "$PYTHON" -m venv "$VENV_DIR" >/dev/null 2>&1; then
            # Debian/Ubuntu ship Python without ensurepip (python3-venv needs sudo). Make the
            # environment without pip and add pip from PyPA's official zipapp instead.
            say "      this Python has no venv support built in (python3-venv); adding pip another way"
            rm -rf "$VENV_DIR"
            "$PYTHON" -m venv --without-pip "$VENV_DIR" \
                || fail "could not create a virtual environment (on Debian/Ubuntu: sudo apt install python3-venv)"
            PIP_PYZ="$(mktemp "${TMPDIR:-/tmp}/trace-pip.XXXXXX")"
            fetch https://bootstrap.pypa.io/pip/pip.pyz "$PIP_PYZ" \
                || fail "could not download pip (https://bootstrap.pypa.io/pip/pip.pyz); check your connection, or: sudo apt install python3-venv"
            "$VENV_DIR/bin/python" "$PIP_PYZ" install --quiet --disable-pip-version-check pip \
                || fail "could not set up pip in $VENV_DIR (on Debian/Ubuntu: sudo apt install python3-venv)"
            rm -f "$PIP_PYZ"
        fi
        "$VENV_DIR/bin/python" -m pip install --quiet --upgrade --disable-pip-version-check pip >/dev/null 2>&1 || true
        # Remove the previous Trace (not its dependencies) so a rerun always installs the latest code.
        "$VENV_DIR/bin/python" -m pip uninstall --yes --quiet trace-agent >/dev/null 2>&1 || true
        say "[2/3] installing Trace and its dependencies (about 70 packages; a few minutes on a slow connection)"
        install_with_progress "$VENV_DIR/bin/python" "$SOURCE"
        say "[3/3] making the trace command available"
        METHOD="venv"
        EXE="$VENV_DIR/bin/trace"
    fi
fi
[ -x "$EXE" ] || fail "the install finished but $EXE is missing"

# Make `trace` work at once in the terminal that ran this (and any other), without editing shell
# files: link it into a folder that is already on PATH and writable by you. Only if there is none,
# use ~/.local/bin (or TRACE_BIN_DIR) and add it to your shell's startup file.
on_path() { case ":$PATH:" in *":$1:"*) return 0 ;; esac; return 1; }
LINKED=""
if [ -z "${TRACE_NO_MODIFY_PATH:-}" ]; then
    for dir in ${TRACE_BIN_DIR:-} "$HOME/.local/bin" "$HOME/bin" /opt/homebrew/bin /usr/local/bin; do
        [ -n "$dir" ] && on_path "$dir" && [ -d "$dir" ] && [ -w "$dir" ] || continue
        if [ "$dir/trace" = "$EXE" ] || ln -sf "$EXE" "$dir/trace" 2>/dev/null; then LINKED="$dir"; break; fi
    done
    if [ -z "$LINKED" ]; then
        mkdir -p "$BIN_DIR" && ln -sf "$EXE" "$BIN_DIR/trace"
        line="export PATH=\"$BIN_DIR:\$PATH\""
        for rc in "$HOME/.zshrc" "$HOME/.bashrc" "$HOME/.profile"; do
            [ -f "$rc" ] || [ "$rc" = "$HOME/.profile" ] || continue
            grep -qsF "$line" "$rc" || printf '\n# added by the Trace installer\n%s\n' "$line" >>"$rc"
        done
    fi
fi

say "installed ($METHOD)"
VERSION="$("$EXE" --version 2>/dev/null | sed 's/^trace /Trace /' || echo Trace)"
echo
if [ -n "$LINKED" ] || [ -n "${TRACE_NO_MODIFY_PATH:-}" ]; then
    say "$VERSION is ready. Go to your project and type:  trace"
else
    say "$VERSION is installed. Open a new terminal (so it sees $BIN_DIR), then type:  trace"
fi
