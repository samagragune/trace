# Trace

> Describe what's broken. Trace investigates, fixes your code, and verifies the solution.

Trace is an open-source debugging agent that runs on your machine. It uses the model provider you
choose with your own key (BYOK). There is no Trace account and no Trace server.

**Status: v0.1.0, Build 010 (easier to use).** Trace investigates a bug, edits your
code, runs your tests, and only reports "fixed" after **it has re-run your tests itself** and they
pass. Every file it changes is backed up and can be restored with `trace undo`. Details and test
results: [docs/BUILD_LOG.md](docs/BUILD_LOG.md). Full docs: **https://trace-debugger.vercel.app/docs**

## Install

```bash
# macOS, Linux, WSL
curl -fsSL https://trace-debugger.vercel.app/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://trace-debugger.vercel.app/install.ps1 | iex
```

The installer needs Python 3.11+ and git. It installs Trace from GitHub into its own environment
(with `uv` if you have it, else `pipx`, else a private venv in `~/.trace/venv`) and makes `trace` work
at once in every terminal, including ones already open. Rerun it to update.
Prefer to do it yourself: `pipx install git+https://github.com/samagragune/trace`. Not on PyPI yet.
From a clone, for development: `pip install -e ".[dev]"`.

## Quick start

```bash
cd my-project
trace                              # first run: Enter, Enter, paste your key; then chat
```

Then just type. Describe what's broken ("checkout fails for gold customers with ValueError") and
Trace investigates, fixes and verifies; ask a question and it answers; say hi and it simply replies.
Type `/` to pick a command or skill from a menu. One-shot, without the chat:

```bash
trace "Checkout fails for gold customers with 'ValueError: order total cannot be negative'"
```

What a run looks like:

```
Context: Python | tests: python -m pytest | error text found at shop/checkout.py:7
Step 1  -> run_tests()                          tests failed: 1 failed in 0.12s
        -> read_file(shop/checkout.py) ...
Step 6  -> edit_file(shop/discounts.py)         modified shop/discounts.py +3/-3
Step 7  -> run_tests()                          tests passed: 1 passed
Step 8  Trace is verifying independently: python -m pytest      tests passed
Status: completed (verified_fix) ... Undo all changes: trace undo df16d42a
```

## Let Trace find the bugs: `trace scan`

You don't have to know what's broken. `trace scan` looks for itself:

```bash
trace scan                    # find bugs; fix the PROVEN ones automatically (your mode's approvals apply)
trace scan --report-only      # just the findings table
trace scan --fix-id 35cdd1    # also fix a specific logged or suspected finding
```

| Source | Evidence | Fixed |
|---|---|---|
| your test suite (failing tests) | **proven** | automatically, verified by that test |
| syntax check + analysers your project already uses (ruff bug rules, mypy, tsc, go vet, cargo check) | **proven** | automatically, verified by the analyser |
| recent tracebacks in log files, mapped to your code | **strong** | on request, after Trace reproduces it with a new failing test |
| a model review of recently changed files (validated against the real code) | **suspected** | on request, only after Trace writes a failing test that proves it |

Rules: Trace never edits the failing test to make it pass (that file needs your approval). It
re-checks each finding before spending a fix on it. After fixing, it re-scans and reports anything
resolved, still open, or **newly broken** (regressions). Every fix is a normal task with backups and
`trace undo`. In the chat: `/scan` or `/scan report`.

## The chat

Running `trace` in a project opens an interactive chat: a welcome screen showing the detected
project, model, mode and key status, then a prompt. Describe a problem and Trace fixes it, or ask a
question and it answers. Conversation ("hi", "what can you do?", "why did you change that?") gets a
direct reply without an investigation. Follow-ups remember the conversation.

Type **`/`** and a menu lists every command and skill; keep typing to filter, ↑/↓ to choose, Enter or
Tab to pick, Esc to close.

| Command | Does |
|---|---|
| `/help` (or `/` + Enter) | list commands and skills |
| `/mode [plan\|confirm\|auto]` | show or change the mode for this session |
| `/model [profile]` | list provider profiles or switch for this session |
| `/status` | project, model, mode, key and memory |
| `/undo [task]` | restore files changed by a task (default: the last one) |
| `/scan [report]` | find bugs on your own; fixes proven ones unless `report` |
| `/history` | recent tasks |
| `/skills` | list skills and where custom ones live |
| `/verbose` | show model text, tool output and diffs |
| `/clear` | start a fresh conversation |
| `/exit` | leave (Ctrl-D also works; Ctrl-C cancels a running task) |

### Skills

| Skill | Does |
|---|---|
| `/fix <what's broken>` | investigate, fix the root cause, verify with the tests |
| `/explain <question or path>` | answer from the code (plan mode: read-only) |
| `/review [focus]` | review uncommitted changes for bugs (plan mode) |
| `/test [filter]` | run the tests and fix what fails |
| `/why <error>` | find the root cause without changing files (plan mode) |

Add your own: a Markdown file in `.trace/skills/<name>.md` (this project) or `~/.trace/skills/<name>.md`
(every project) becomes `/<name>`. Optional front matter sets `description`, `arguments` (menu hint)
and `mode`; `$ARGUMENTS` in the body is replaced by what you type after the command.

```markdown
---
description: Check a migration for data loss
arguments: <migration file>
mode: plan
---
Review the database migration $ARGUMENTS. Look for dropped columns, missing defaults and
irreversible steps. Do not change files.
```

A skill is only text sent to the model. Its `mode` can make a run stricter than your session's mode,
never looser, so a skill in a cloned repository can't switch approvals off.

## Website

**Live: https://trace-debugger.vercel.app**

The landing page lives in [`website/`](website/): Vite + React + TypeScript + Tailwind v4, in the
shadcn layout (`components.json`, `src/components/ui/`, `src/lib/utils.ts`). It deploys to Vercel on
every push to `main`. `vercel.json` builds `website/` and serves `website/dist`; without it, Vercel
sees `pyproject.toml` and tries to run the Python CLI as a web app.

```bash
cd website
npm ci
npm run dev       # local dev server
npm run build     # type-check + production build into website/dist
```

Fonts: Allerta Stencil (display), IBM Plex Sans and IBM Plex Mono, all SIL Open Font License.
The intended display face, FH Lecturis, needs a web licence first; see `src/index.css` for the
one-line swap.

## Execution modes

| Mode | Reads, searches, tests | Edits files | Other commands | Destructive actions |
|---|---|---|---|---|
| `plan` | yes | **never** | asks | **never** |
| `confirm` (default) | yes | asks, showing the diff | asks | asks |
| `auto` | yes | yes | yes | asks |

Set the default with `trace config set-mode <mode>`, or per run with `trace run --mode auto ...`.
When nobody can answer an approval (CI, piped input), the request is denied.

## Safety

- **Backups and undo:** before Trace first changes a file, the original is saved.
  `trace undo [task]` restores everything. A file you edited *after* Trace changed it is skipped
  unless you pass `--force`.
- **Your uncommitted work is protected:** files with uncommitted git changes when a task starts
  always need your explicit approval, even in `auto` mode.
- **Denials are binding:** if you deny a change, no command may change that file either. Trace
  checks the project after every command, reverts any change to a protected file, and stops a task
  that keeps trying.
- **Commands run without a shell**, so pipes and `&&` don't work and can't be used for injection.
  Known test and lint commands run freely. `rm`, `git reset --hard` and similar always ask.
  `sudo`, `git push`, `npm publish` and similar are blocked.
- **"Fixed" means verified:** Trace accepts "fixed" only after a successful change followed by a
  passing test run, and it runs the project's test command itself before accepting.
- **Keys stay private:** keys are never written to config or history, are redacted from all
  output, and are removed from the environment of every command the agent runs. Secrets found in
  your project are redacted before anything is sent to the model.

## Commands

```bash
trace run "<problem>" [-C DIR] [--mode plan|confirm|auto] [--test-command CMD] [--profile P] [-v]
trace                               # interactive chat (see above)
trace undo [TASK_ID] [--force]      # restore files changed by a task
trace history                       # past tasks; `trace history show <id>` for the full trace
trace status                        # active profile and whether its key is found
trace config providers | show | set-profile | use | remove-profile | set-mode | test
```

## Providers

| id | Key | Notes |
|---|---|---|
| `gemini` | required | Google AI Studio. Live-tested: `gemini-3.5-flash-lite`, `gemini-3-flash-preview` |
| `groq` | required | |
| `openrouter` | required | |
| `nvidia_nim` | required | NVIDIA's hosted catalog (`NVIDIA_API_KEY`, free `nvapi-` keys) |
| `ollama` | none | local models, no cloud |
| `openai_compatible` | optional | any OpenAI-style endpoint (LM Studio, vLLM, llama.cpp, gateways); needs `--base-url` |

Keys are read from environment variables (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`,
or any variable you name with `--api-key-env`); OS-keyring storage is planned. Configuration lives
in `~/.trace/config.toml` (override with `TRACE_HOME`). A custom agent prompt can be plugged in
with `[agent] system_prompt_file`.

## Development

```bash
python -m venv .venv
.venv/Scripts/activate      # Windows; use .venv/bin/activate elsewhere
pip install -e ".[dev]"
pytest                      # 382 tests; most use real files and real subprocesses (no network)
```

Trace is evaluated on **SWE-bench Lite** with the **official SWE-bench harness**. A small integration
in `integrations/swebench/` runs the `trace` command on each instance and writes predictions in the
official format; it is not part of the package. No SWE-bench result has been produced yet; see
[Evaluation](docs/BENCHMARKS.md).

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Agent loop](docs/AGENT_LOOP.md) · [Tools](docs/TOOLS.md) ·
[Providers](docs/PROVIDERS.md) · [Security](docs/SECURITY.md) · [Evaluation](docs/BENCHMARKS.md) ·
[Decisions](docs/DECISIONS.md) · [Build log](docs/BUILD_LOG.md)

## License

MIT
