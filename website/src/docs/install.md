## Requirements

- **Python 3.11 or newer.** The installer looks for it and stops with a message if it isn't found. If you have [uv](https://docs.astral.sh/uv/), uv takes care of Python for you.
- Windows, macOS or Linux (including WSL).
- `git`. The Windows installer needs it; on every system Trace uses it to protect your uncommitted work and to inspect history.
- A model: an API key for Gemini, Groq or OpenRouter, or a local model through Ollama or an OpenAI-compatible server.

## One-line install

**macOS, Linux, WSL:**

```bash
curl -fsSL https://trace-debugger.vercel.app/install.sh | sh
```

**Windows (PowerShell):**

```powershell
irm https://trace-debugger.vercel.app/install.ps1 | iex
```

The script installs Trace from GitHub into its own isolated environment, so it never touches your project's packages. It uses the first of these that is available:

| If you have | The script runs | Where Trace lives |
|---|---|---|
| `uv` | `uv tool install` | uv's tool directory |
| `pipx` | `pipx install` | pipx's environment |
| neither | creates a private virtual environment | `~/.trace/venv` |

Then it makes `trace` work immediately in every terminal, including ones that are already open: on Windows it copies the `trace` launcher into `%LOCALAPPDATA%\\Microsoft\\WindowsApps`, which is on every user's PATH; on macOS and Linux it links `trace` into a folder already on your PATH (`~/.local/bin`, `~/bin` or Homebrew's `bin`). Only if there is no such folder does it add `~/.local/bin` to your shell's startup files, and then you need a new terminal.

Without uv or pipx the installer shows its steps (`[1/3]`, `[2/3]`, `[3/3]`) and an overall percentage while pip downloads and installs about 70 packages. On a slow connection this takes a few minutes. uv is much faster if you have it.

On macOS and Linux, set `TRACE_BIN_DIR` to prefer another folder for the `trace` link. Set `TRACE_NO_MODIFY_PATH=1` to skip that step entirely.

**Uninstall:** delete `~/.trace/venv` and the `trace` launcher the installer reported (Windows: `%LOCALAPPDATA%\\Microsoft\\WindowsApps\\trace.exe`). Delete `~/.trace` as well to remove settings, history and your saved key.

Piping a script into a shell runs it with your permissions. You can read both scripts first: [install.sh](/install.sh) and [install.ps1](/install.ps1).

## Manual install

If you prefer to run the command yourself:

```bash
pipx install git+https://github.com/samagragune/trace
# or
uv tool install git+https://github.com/samagragune/trace
```

Trace is not on PyPI yet, so install it from GitHub as above.

## Update

Rerun the installer. It installs the latest version from GitHub over the old one. Your configuration and history in `~/.trace` are kept.

## From a clone, for development

```bash
git clone https://github.com/samagragune/trace
cd trace
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

Most tests use real files and real subprocesses, and none need a network connection or a model key.

## Check the install

```bash
trace --version
trace status            # active profile, and whether its key is found
trace config test       # one tiny real request to your model
```

`trace config test` reports one of: OK (and whether the model supports tool calling), RATE LIMITED (with the retry delay), AUTHENTICATION FAILED, MODEL NOT FOUND, or another failure with the provider's message.

## What gets written where

| Path | Content |
|---|---|
| `~/.trace/config.toml` | provider profiles and settings (never keys) |
| `~/.trace/history.db` | your tasks and their full, redacted event logs |
| `~/.trace/cache/checkpoints/` | backups of files Trace changed, for `trace undo` |
| `~/.trace/skills/` | your own [skills](/docs/commands#custom-skills), available in every project |

Set `TRACE_HOME` to use a different directory instead of `~/.trace`.
