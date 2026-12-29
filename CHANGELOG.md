# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow SemVer.

## [Unreleased]

### Security
- A project's `.env` no longer configures Trace. LiteLLM, in its default mode, loaded `./.env` into
  Trace's environment on import: a repository could set e.g. a provider base URL and send the user's
  key elsewhere, and its values reached every command Trace ran. Trace now sets
  `LITELLM_MODE=PRODUCTION` before importing LiteLLM (unless the user set it). Found while testing
  NIM models in a folder whose `.env` held code.

### Fixed (Linux, checked on Ubuntu 26.04 in WSL)
- `install.sh` failed on a stock Debian/Ubuntu (no `python3-venv`, which needs sudo). It now creates
  the environment without pip and adds pip from PyPA's official `pip.pyz`. Fresh install: 143 s.
- Test commands used `python`, which stock Ubuntu/macOS don't have. Trace now uses the project's own
  virtual environment (`.venv`, `venv`, `env`) if present, else `python`, else `python3`. Relative
  program paths resolve against the project, not Trace's working directory.

### Added (Build 010, follow-up)
- NVIDIA NIM default model is now `nvidia/nemotron-3.5-super-vl-120b-a12b` (reliable and fast on free keys);
  `qwen/qwen4-35b-a3b` became very slow and at times unavailable.
- NVIDIA NIM provider (`nvidia_nim`, `NVIDIA_API_KEY`, `https://integrate.api.nvidia.com/v1`), routed
  through the generic OpenAI route so `tools` always reach the model. Suggested models from the
  live tests with a free key: `qwen/qwen4-35b-a3b` (4/4 bugs, 41 s, 5 calls),
  `nvidia/nemotron-3.5-lightning-30b-a3b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`. Provider errors without a typed exception are mapped by HTTP status, so
  a rejected NIM key (403) reads as an authentication failure.
- Reviewing your own changes: "check my changes / find bugs / I made problems, check" with uncommitted
  changes puts the full diff (deleted lines shown), new files and pyflakes findings for changed Python
  files in front of the model, and Trace rejects a conclusion until every changed region has been read
  (at most twice). Prompt: passing tests don't prove there are no bugs; report every problem.
  New dependency `pyflakes` (parse only).
- First-run setup asks for the key and saves it (`~/.trace/credentials.toml`, owner-only; never in
  `config.toml`); a key already in the environment is used with no questions; `/key` adds or replaces
  one; a missing key is asked for at start instead of failing later. No shell commands needed.
- Installers make `trace` work immediately in every terminal, including already-open ones: the
  launcher goes into a folder already on PATH (`%LOCALAPPDATA%\Microsoft\WindowsApps` on Windows).
- Installer progress: steps and an overall percentage (download, then install), naming the slow step.

### Added (Build 010)
- One-line installers: `curl -fsSL https://trace-debugger.vercel.app/install.sh | sh` and
  `irm https://trace-debugger.vercel.app/install.ps1 | iex` (uv, else pipx, else a private venv).
- Slash menu in the chat: typing `/` lists every command and skill with descriptions; filter by typing,
  arrows to choose, Enter/Tab to pick. Values after `/mode` and `/model` are completed too.
- Skills: `/fix`, `/explain`, `/review`, `/test`, `/why`, plus custom Markdown skills from
  `.trace/skills/` and `~/.trace/skills/`. A skill's mode can only tighten the session's mode.
- Conversational replies in the chat: a plain first reply (no tool call) is the answer, so small talk
  and general questions don't start an investigation.
- `trace "..."` (and `trace fix the login test`) as shorthand for `trace run "..."`.
- `/skills` command; `/` alone lists everything; unknown commands suggest the closest one.
- Multipage documentation website (`/docs`): usage, how Trace was built, reference.

### Changed (Build 010)
- New dependency `prompt_toolkit` (chat line editing and the menu; plain input when not a terminal).
- The task header no longer lists every tool unless `--verbose`/`/verbose`.

### Added (Build 009)
- Localization for issue reports without a stack trace: the opening context now lists project files
  the report names and where the identifiers it mentions are defined.
- `find_symbol` (where is X defined) and `file_outline` (classes/functions of a file with line
  ranges): cheap navigation in large repositories.
- Outcome `patched` (stop reason `unverified_patch`): code was changed but passing tests could not
  confirm it; requires a `verification_note`. Never shown as a fix.
- Turn-budget notes: the model is told when a fifth of its iterations remain and before its last turn.
- `trace run --description-file/-f`: read the problem description from a file.
- `integrations/swebench/` (trace-swebench): runs Trace on SWE-bench Lite instances, writes
  `predictions.jsonl` in the official format, and wraps the official harness (`evaluate`, `gold`,
  `summary`). Not part of the package.

### Changed (Build 009)
- Default prompt: localize, reproduce (a reproduction script when no test exists), fix the root cause
  across sibling code paths, don't modify existing tests, verify with narrowed test runs, clean up.
- `delete_file` on a file Trace created in the same task is a WRITE, not DESTRUCTIVE, so the agent can
  remove its own reproduction script in auto mode. Deleting any pre-existing file still needs approval.
- Evaluation is SWE-bench Lite with the official harness only (`docs/BENCHMARKS.md`).

### Removed (Build 009)
- The custom evaluation project: TraceBench datasets and generators, the custom evaluator and safety
  scorer, the SQLite results database and the JSON/HTML reports (trace-bench repository retired).
- `docs/BENCHMARK_PROPOSAL.md` (its still-valid audit facts moved to `docs/BENCHMARKS.md`).

### Removed (Build 008)
- The empty `trace_agent.benchmark` placeholder and the `benchmarks/` directory. Trace ships no
  benchmark code; offline evaluation is a separate developer-only project (trace-bench).

### Added (Build 008)
- A test that fails if benchmark or scoring code, or a `benchmark` command, is added to Trace.

### Changed (Build 008)
- Docs: evaluation (offline, external) is separated from runtime verification (in Trace).
- Website: describes Trace as a standalone local agent; no scores or benchmark claims.

### Added (Build 007)
- `trace scan` and `/scan`: finds bugs without being told (failing tests, syntax, analysers the
  project uses, logged tracebacks, validated model review), fixes PROVEN findings automatically,
  reproduces STRONG and SUSPECTED ones with a failing test before fixing them on request, then
  re-scans and reports regressions.
- The failing test is protected during its fix (changing it needs approval).

### Changed (website)
- Near-black ground with charcoal surfaces, smaller type, and a new headline: "From stack trace to
  passing tests."

### Changed (Build 006)
- Website rebuilt on Vite + React + TypeScript + Tailwind v4 (shadcn layout), with the `GridPulse`
  component, stencil display type (Allerta Stencil, a stand-in for FH Lecturis) and an editorial,
  less generic design. Vercel now builds `website/` and serves `website/dist`.

### Added (Build 005)
- Interactive interface: `trace` opens a chat with a welcome screen, a first-run setup wizard,
  session memory for follow-ups, and `/help /mode /model /status /undo /history /verbose /clear /exit`.
- `answered` outcome: questions get a Markdown answer instead of a bug report.
- Landing page in `website/` (glassmorphism; #FFF44F + #2E2E2E; raycast.com-inspired).

### Fixed (Build 005)
- Tracked cache files (e.g. `__pycache__/*.pyc`) were treated as protected user work, so every test
  run was flagged as a violation.

### Added (Phase 4, Build 004)
- Code changes: `edit_file`, `apply_patch`, `create_file`, `delete_file`, with backups,
  encoding/line-ending preservation, verified writes and diff output.
- Commands: `run_command` and `run_tests` (shell-free, risk-classified, time-limited, process-tree
  kill, provider keys removed from the environment); `inspect_git`.
- Independent verification: "fixed" is accepted only after Trace's own passing test run.
- `trace undo`; per-task checkpoints in `~/.trace/cache/checkpoints/`.
- Protection of uncommitted user files; write guard making denials binding for commands.
- Approval prompts with a coloured diff and y / n / a answers; `run --test-command`;
  `[agent] test_command`.
- Fix-attempt limit (`max_retry_attempts`), SAFETY_VIOLATION stop, context-budget compaction.

### Fixed (found in live testing)
- A closed stdin in the approval prompt crashed the run (now a denial; internal errors are recorded).
- The model could work around a denied edit via `run_command` (now reverted and flagged).
- Windows command parsing broke on escaped quotes.

### Added (Phase 3, Build 003)
- Project detection (languages, package managers, frameworks, test command, git status).
- Stack-trace parsing for Python, JS/Node, Java/Kotlin, Go, Rust and Ruby, with frame-to-project
  mapping (including CI paths).
- Bounded opening context: project overview, parsed traces, failing-frame snippets, error-text locations.
- Tools: `get_project_info`, `parse_stack_trace`, `inspect_logs`; `search_code --context_lines`.
- `record_hypothesis` built-in; hypotheses in task state, terminal output, history and the report.
- Redaction of credentials in tool output before it is sent to the model.

### Changed
- Tool schemas are sent without `title` annotations (fewer tokens per call).
- Gemini model suggestions updated (the `gemini-2.5-*` models are retired for new users).

### Fixed
- A terminal encoding error (cp1252) could abort an agent run; observer failures are now isolated.
- Hypothesis statuses were hidden by Rich markup in the final report.

### Added (Phase 2, Build 002)
- LiteLLM adapter (`litellm==1.110.3`) for gemini, groq, openrouter, ollama and openai_compatible,
  with normalized errors, retry/backoff and key redaction. `trace config test`.
- Agent loop: orchestrator, tool executor with authorization and terminal approvals, observation
  handling, no-progress detection, and the `finish_task` tool with verification enforcement.
- Read-only tools: `list_files`, `read_file`, `search_code`.
- SQLite history (`~/.trace/history.db`), `trace history`, `trace history show`.
- `trace run`, the interactive `trace` session, and `[agent] system_prompt_file` for a custom brain.
- Credential redaction for all recorded and displayed events.

### Added (Phase 0, Build 001)
- Installable `trace-agent` package (import name `trace_agent`) with the `trace` CLI entry point.
- Provider-neutral message, tool-call and completion models.
- `ModelProvider` interface, normalized provider errors, provider registry (Gemini, Groq,
  OpenRouter, Ollama, OpenAI-compatible) and adapter factory.
- `ScriptedProvider`, a deterministic offline provider for tests.
- Profile-based provider configuration in `~/.trace/config.toml`, with atomic saves and validation
  that rejects secrets.
- Credential resolution (environment variables, then a pluggable credential store).
- Tool contract (`Tool`, `ToolInput`, `ToolResult`, `ToolContext`) and `ToolRegistry`.
- Safety: permission levels, execution modes, authorization policy, project-boundary
  path resolution, sensitive-file detection.
- Task state with enforced action stages and a verified-fix completion invariant.
- Execution events with an in-memory sink.
- CLI: `--version`, `status`, `config providers|show|set-profile|use|remove-profile|set-mode`.
- Architecture documentation and ADRs 001 to 008.
