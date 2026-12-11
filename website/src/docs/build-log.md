Trace was built in numbered builds. Each one has a goal, ships with tests, and was run for real against a model before it was called done. Bugs that only showed up in live runs are listed, because most of Trace's safety rules exist because of one. The full record, with every test count and measurement, is [BUILD_LOG.md](https://github.com/samagragune/trace/blob/main/docs/BUILD_LOG.md).

## Build 001: Foundation

**2026-11-24.** An installable package with tested interfaces, and no model connectivity yet.

The package (`trace-agent`, imported as `trace_agent` so it doesn't clash with Python's built-in `trace` module) got its interfaces first: model provider, provider registry, credential store, tool, tool registry, event sink. Provider choice was made fully configurable through named profiles, with a fifth provider type, `openai_compatible`, added to the original four so any OpenAI-style endpoint works. The task state machine shipped with the verified-fix invariant from day one.

122 tests. Running the CLI for real found two bugs: a table that truncated provider ids at 80 columns, and raw validation errors shown to users.

## Build 002: The agent loop

**2026-11-24 to 25.** A real agent: it receives a task, chooses tools, executes them under authorization, and decides what to do next from what actually happened.

Added: the LiteLLM adapter for all five providers (one module, exact version pin, Trace's own retry policy), the orchestrator, the tool executor, the `finish_task` tool that rejects unverified "fixed" claims, repeat and idle detection, three read-only tools, redaction of every event, SQLite history, and the interactive session. Tools were read-only on purpose: without backups and command screening, write tools weren't safe yet.

First live run, on a planted multi-file bug (a percentage stored as a whole number in one file, crashing in another): correct root cause and all four evidence references right, in 9 steps, honestly labelled "Diagnosis only". The key was confirmed absent from history and config.

Found live: a Windows console that couldn't print `→` crashed the whole run from inside the display code. Fixed at three levels, and turned into a rule: observers can never break the task they observe. Also found: the suggested Gemini models were retired ones; a rate limit with `limit: 0` was reported in 15 seconds instead of a 3.4-hour wait.

## Build 003: Project understanding

**2026-11-25.** Start every task oriented, and make the agent's reasoning visible.

Added: project detection, stack-trace parsing for six languages (including CI and Windows paths), a bounded opening context, `get_project_info`, `parse_stack_trace`, `inspect_logs`, hypotheses as task state, and redaction of tool output before it reaches the model.

Measured honestly: the first cut used *more* tokens (30.9k against a 16.8k baseline). After compacting tool schemas and asking for batched calls, runs used 12.1k to 26.0k, with high variance. On a 5-file project the opening context did not reliably cut cost; its value should show in large repositories, which this fixture couldn't test. All seven live runs diagnosed correctly, including one from a pasted pytest trace, where the model never needed to open the crashing file.

## Build 004: Code editing and execution

**2026-11-26.** Let the agent change code and run commands, and verify its fixes, without ever being able to destroy your work.

Added: backups and `trace undo`, the git guard for uncommitted work, shell-free commands with risk classes, the four editing tools, `run_command`, `run_tests`, `inspect_git`, approvals with a coloured diff, the fix-attempt limit, and **independent verification**: Trace re-runs the tests itself before accepting "fixed".

Live: the first real `verified_fix`. Trace reproduced the failure, traced it across three files, made one 3-line edit, and passed both its own test run and the independent one, in 8 steps and 53 seconds. `git diff` confirmed exactly the three changed values, and `trace undo` restored the file.

Found live, and the most important bug in the project's history: **denials weren't binding.** After an edit to a protected file was denied, the model tried more than 15 times to write it through `python -c`. The file survived only because Windows quote parsing broke those commands. The fix is the write guard: every command runs with protected files backed up, and any change to them is reverted and counted as a violation. Also found: a closed terminal crashed the approval prompt (now a denial), and Windows command parsing broke escaped quotes.

## Build 005: The chat and the first website

**2026-12-01.** Running `trace` should meet you with an interface you can talk to.

Added: the chat with a welcome screen, a first-run setup wizard, slash commands, and session memory (the last six turns as a compact summary, not one endless conversation). A new `answered` outcome means questions get answers instead of bug reports. The first landing page went live on Vercel.

Live: a follow-up question used the session memory to work out that a 100.00 cart would total -1900. Found live: tracked `__pycache__` files counted as your uncommitted work, so every test run was flagged as a violation. Cache and dependency directories are now never protected.

## Build 006: Website redesign

**2026-12-02.** The first site "looked very much AI". It was rebuilt on Vite, React, TypeScript and Tailwind, with the GridPulse component, stencil display type and an editorial layout, then darkened to a near-black ground with the headline "From stack trace to passing tests."

The supplied display font was a personal-use trial with 67 glyphs, so it could not be published. Allerta Stencil, an openly licensed lookalike, stands in, with a ready slot for the real font once a web licence exists. The site moved to `trace-debugger.vercel.app`.

## Build 007: Finding bugs on its own

**2026-12-02.** Trace finds bugs without being told what's broken.

Added `trace scan`: findings graded proven, strong or suspected; deterministic detectors first (tests, syntax, the analysers your project already uses, logged tracebacks); a model review validated line by line against the real code; proven findings fixed automatically; a pre-check, a re-scan and a regression report; and the failing test protected during its own fix.

Live, with `trace scan` as the only input: it found three failing tests, a logged crash and two suspected bugs, fixed both root causes in one task, skipped the findings that fix had already solved, and found zero regressions. A second scan reproduced the logged crash with a new failing test before fixing it. The reviewer also surfaced a real bug nobody had planted, and correctly left it as suspected.

## Build 008: Evaluation moved out of Trace

**2026-12-07.** Trace stays a standalone product. Its evaluation moved to a separate project, trace-bench, that drives Trace only through the surfaces a user has. A test now fails if benchmark or scoring code is added to Trace.

An audit verified those surfaces: unattended runs work, denials are recorded, `TRACE_HOME` fully isolates each run, and a plain `git diff` misses untracked files (so patches are exported from a private snapshot). trace-bench itself, with 20 self-authored tasks, ran a handful of them. Those were development signals, never performance claims, and the next build retired them.

## Build 009: SWE-bench Lite only, and a sharper loop

**2026-12-09.** Self-authored tasks scored by our own evaluator are not credible. Evaluation is now SWE-bench Lite with the official harness, nothing else; trace-bench was retired. See [Evaluation](/docs/evaluation).

The effort went into the agent loop instead: localization from issue text (files and identifiers the report names), `find_symbol` and `file_outline`, the honest `patched` outcome for changes tests couldn't confirm, turn-budget notes, a prompt that asks for reproduce, root-cause fix, no test edits, narrowed verification and cleanup, and `trace run --description-file`.

382 tests. A live end-to-end run of the SWE-bench integration on a local toy instance produced a `verified_fix` and an official-format prediction with the key found nowhere in the run's files. No SWE-bench instance has been run yet: the harness needs Linux or WSL2 with Docker.

## Build 010: Easier to use

**2026-12-11.** Easier to use: one-line installer, slash menu with skills, plain conversational replies, `trace "..."` shorthand, multipage docs website.

- **One-line install** with `curl ... | sh` or `irm ... | iex`, into an isolated environment (uv, pipx, or a private venv). See [Install](/docs/install).
- **Slash menu.** Typing `/` lists every command and skill; filter as you type, pick with the arrow keys.
- **Skills.** `/fix`, `/explain`, `/review`, `/test` and `/why` are built in, and a Markdown file in `.trace/skills/` becomes your own command. A skill's mode can only make a run stricter. See [Slash commands and skills](/docs/commands).
- **Plain talk.** Conversation and quick questions get a direct reply without starting an investigation; problems still get investigated and fixed.
- **`trace "..."`** is shorthand for `trace run "..."`.
- **This documentation site.**
