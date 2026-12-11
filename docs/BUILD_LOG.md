# Build log

## Build 001: Phase 0 foundation and configurable providers (2026-11-24)

**Objective.** Create an installable project with tested interfaces for providers, tools, safety,
task state and events, and make LLM provider choice fully configurable.

**Delivered.**
- Package `trace-agent` (import `trace_agent`, CLI `trace`), hatchling build, Python 3.11+.
- Interfaces: `ModelProvider`, `ProviderFactory`, `ProviderRegistry`, `CredentialStore`, `Tool`,
  `ToolRegistry`, `EventSink`.
- Working features: profile configuration (TOML, atomic save, validation that rejects secrets),
  credential resolution from environment variables, permission policy, project-boundary
  enforcement, task state machine with the verified-fix invariant, and the CLI configuration commands.
- Docs: ARCHITECTURE, AGENT_LOOP, TOOLS, PROVIDERS, SECURITY, BENCHMARKS, DECISIONS (ADR-001 to 008).

**Tests.** 122 passed, 1 skipped. The skipped test is the symlink-escape test, because Windows
without Developer Mode cannot create symlinks; it needs to run on Linux CI. Wheel builds
successfully. The installed `trace` command was smoke-tested end to end.

**Bugs found by running it for real.**
1. The providers table wrapped and truncated provider ids, env var names and model names at
   80 columns. Fixed by switching to a list layout.
2. CLI validation errors showed raw Pydantic output. Fixed with a shared formatter. Both fixes have
   regression tests.

**Not done (by design).** Network adapters, keyring, setup wizard, connection test, orchestrator,
concrete tools, SQLite, context engine, benchmarks.

**Next: Build 002 (Phase 1).** LiteLLM adapter behind `ModelProvider`, keyring `CredentialStore`,
`trace init` wizard, connection test (`trace config test`), and `trace config set-key` / `remove-key`.

---

## Build 002: Phase 2 agent loop, plus the Phase 1 parts it needs (2026-11-24)

**Objective.** An agent that receives a task, chooses tools, executes them under authorization,
observes real results and decides its next step, using a real model provider.

**Delivered.**
- LiteLLM adapter for all 5 provider types: normalized errors, readable vendor messages, retry
  with server delays (never waits more than 60s), key redaction, preserved Gemini 3 thought
  signatures. `trace config test`.
- Orchestrator loop, `ToolExecutor` (parse → policy → approval → run → truncate), observation
  rendering, repeated-call and idle detection, the `finish_task` tool with an unverified "fixed"
  claim rejected, and a pluggable system prompt (`[agent] system_prompt_file`).
- Read-only tools: `list_files`, `read_file`, `search_code`.
- Redaction applied to every event; SQLite history (`tasks`, `events`, retention pruning).
- CLI: interactive `trace` session, `trace run`, `trace history [show]`, terminal approvals,
  a live progress view and a final report panel.

**Tests.** 182 passed, 1 skipped (the symlink test, as before).
Phase 2 acceptance test: `test_next_action_depends_on_previous_tool_result`. The scripted model
computes its 2nd call's path from the 1st call's real search output, and its 3rd call's
evidence line from the 2nd call's real file content. ✅

**Live provider checks.**
- ✅ A request with an invalid key reached Google and was reported as
  `AUTHENTICATION FAILED: API key not valid. [INVALID_ARGUMENT, API_KEY_INVALID]` (exit 1).
- ✅ A missing key is reported as `needs an API key: set the GEMINI_API_KEY environment variable`.
- ✅ **Real key, verified 2026-11-25** (the key file was saved that morning):

  | Model | `trace config test` |
  |---|---|
  | gemini-3.5-flash-lite | OK, ~1 to 3s, tool calling yes |
  | gemini-3-flash-preview | OK, ~8 to 12s, tool calling yes |
  | gemini-3.8-flash, gemini-flash-latest | HTTP 503 "high demand" (temporary, on Google's side) |
  | gemini-3.1-pro-preview | RATE LIMITED: free tier `limit: 0`, so no Pro quota on this plan; reported in 15s, not slept through |
  | gemini-2.5-flash / -lite / -pro | MODEL NOT FOUND: "no longer available to new users" |

- ✅ **Live agent run** (gemini-3.5-flash-lite) on a planted multi-file bug (percent stored as a
  whole number in `discounts.py`, crash raised in `checkout.py`): 9 steps, 8 read-only tool calls,
  16.8k tokens, 28s. Correct root cause, all 4 evidence `file:line` references correct, correct fix,
  honestly labelled "Diagnosis only". The key was confirmed absent from `history.db` and `config.toml`.

**Bugs found only by running live (all fixed, with regression tests):**
1. **A display crash killed the agent run.** The cp1252 Windows console couldn't encode `→`, and
   Rich raised from inside the event sink, which propagated into the loop. Fixed at three levels:
   `CompositeSink` now isolates failing sinks (warns once, other sinks continue); the CLI
   reconfigures stdout/stderr with `errors="replace"`; CLI glyphs are now ASCII.
2. The built-in Gemini suggestions (`gemini-2.5-*`) were dead models. Replaced with live-checked ones.
3. Vendor error text showed a literal `\n`; `config test` latency included the ~6s LiteLLM import
   (added `ModelProvider.warm_up()`); history showed UTC instead of local time.

**Bugs found during the build.** Two test bugs (an index into the observation format, and the
repeat-warning threshold), both fixed. Raw vendor JSON in error messages, fixed with message extraction.

**Deferred.** Keyring store, `trace init` wizard, set-key/remove-key (ADR-014); write and exec tools
(Phase 4); context engine (Phase 3).

**Known limitations (Build 002).** In-process tools have no timeout yet (they are bounded by size limits
instead). A task's row is written to history when it ends, so a hard crash leaves its events but
no task row. Message-level Gemini thought signatures on text-only turns are not preserved (only
tool-call ones). No token budget or context compaction yet: very long investigations will
eventually hit the context window and stop with an error.

---

## Build 003: Phase 3, project understanding and investigation (2026-11-25)

**Objective.** Start every task oriented (project overview, parsed stack traces, code at the
failing frames) and give the agent better investigation tools and explicit hypotheses.

**Delivered.**
- `context/project.py`: detects languages, package managers, frameworks, test framework, the likely
  test command, test dirs and git status. Data-driven tables; bounded scan (5,000 files).
- `context/stacktrace.py`: parses Python (including chained exceptions and pytest's short format),
  JS/Node, Java/Kotlin (with "Caused by"), Go, Rust and Ruby traces. Maps frames to project files,
  including CI and container paths (suffix matching) and Windows paths, marks library frames, and
  goes through the safety layer for every lookup.
- `context/selection.py`: a bounded opening context (overview + traces + up to 3 snippets of
  5,000 chars total + up to 8 locations of quoted error text). Emits CONTEXT_COLLECTED.
- Tools: `get_project_info`, `parse_stack_trace`, `inspect_logs` (discovers log files, then shows
  matching lines with context plus the tail; scans the newest 5 MB); `search_code` gains `context_lines`.
- The `record_hypothesis` built-in, and `AgentTask.hypotheses` with a status history (shown in the
  terminal, history and final report).
- Credential-pattern redaction of **tool output** before it reaches the model (secrets in the user's
  project are not sent to a cloud provider).
- Token efficiency: tool schemas compacted (`title` annotations removed), and the prompt asks for
  batched independent calls and no bookkeeping-only responses.

**Tests.** 216 passed, 1 skipped (the symlink test). New: 11 stack-trace tests (6 languages, CI
paths, boundary escapes), 13 context and tool tests, and 5 orchestrator tests (opening context,
hypothesis revision, project-secret redaction).

**Live verification (gemini-3.5-flash-lite, buggy-shop fixture). All 7 runs diagnosed correctly.**

| Run | Input | Steps | Tokens | Note |
|---|---|---|---|---|
| Build 002 baseline | quoted error | 9 | 16.8k | |
| 003, first cut | quoted error | 10 | 30.9k | +1,050 prompt tokens per call; 2 bookkeeping-only calls |
| 003, compact schemas + batching | quoted error | 8 / 6 | 23.6k / 18.0k | batching seen; propose-then-support ceremony remained |
| 003, final prompt | quoted error | 4 / 7 | 12.1k / 20.7k | ceremony gone; batching inconsistent |
| 003, final prompt | pasted pytest output | 8 | 26.0k | trace parsed live (Windows paths); never needed to read checkout.py |

**Honest efficiency verdict.** On this 5-file fixture, the opening context did *not* reliably cut
cost. Orientation was already cheap, and the variance is dominated by whether the model batches
calls (4 to 8 steps with an identical prompt and model). The token analysis found and fixed two real
regressions (schema overhead and bookkeeping calls). The context engine's expected value is in
large repositories and stack-trace-heavy reports, which this fixture can't show. With n ≤ 2 per
configuration these numbers are anecdotes; the Phase 5 benchmark harness is required to make
efficiency claims.

**Bug found live and fixed:** Rich swallowed `[supported]` in "Hypotheses considered" (it treated
it as a markup tag).

**Known limitations.** No context-window management yet (still the main scaling risk). Snippet and
message-hit selection is lexical, not semantic. Monorepo detection only covers the root (or a
directory passed to `get_project_info`). The model still sometimes re-reads files after it has
enough evidence.

---

## Build 004: Phase 4, code editing and execution (2026-11-26)

**Objective.** The agent changes code, runs commands and tests, iterates on failures, and reports
"fixed" only when the fix is verified, without ever being able to destroy the user's work.

**Delivered.**
- **Safety layer:** `safety/checkpoints.py` (per-task backups; restore refuses to clobber later
  user edits unless forced), `safety/git_guard.py` (snapshot of files with uncommitted changes at
  task start), `safety/commands.py` (shell-free parsing; SAFE / NORMAL / DESTRUCTIVE / BLOCKED
  classification mapped onto the permission policy).
- **Tools:** `edit_file` (exact replace, closest-match hints, CRLF/BOM preserved), `apply_patch`
  (multi-file unified diff, all-or-nothing, line numbers treated as hints), `create_file`,
  `delete_file`, `run_command`, `run_tests` (summaries for pytest, jest, vitest, mocha, unittest,
  cargo, go, maven), `inspect_git` (status, diff, log, show, blame).
- **Process runner:** no shell, timeout with process-tree kill, cancellation, `CI=true`,
  provider keys removed from the child environment, Windows `.cmd` shims resolved.
- **Executor:** a `Tool.assess()` step (effective permission per call, forced approval, blocked,
  diff preview, certain-failure short-circuit), verification and file-change evidence recording,
  and binding denials.
- **Orchestrator:** workspace setup (git snapshot, checkpoints, test command), **independent
  verification** on a "fixed" claim, limit on failed fix attempts (`max_retry_attempts`, resolves
  P-4), `SAFETY_VIOLATION` after 3 blocked or guard-violating attempts, context-budget compaction
  (resolves P-5 at a basic level), and `INTERNAL_ERROR` handling (the task record is never lost).
- **Write guard** (`tools/write_guard.py`): every command runs with guarded files backed up and
  the project fingerprinted; guarded files changed by a command are restored at once and reported
  as a violation.
- **CLI:** `trace undo`, `run --test-command`, diff-preview approvals (y / n / a), and a final
  report listing changed files, the last verification and the undo hint.

**Tests.** 317 passed, 1 skipped (the symlink test). New: commands and process runner (45),
editing and checkpoints (20), execution tools and git (14), fix loops through the orchestrator (20,
with real pytest subprocesses and only the model scripted), and the CLI `undo` command.

**Live verification (gemini-3.5-flash-lite, buggy-shop fixture as a git repository).**

| Scenario | Result |
|---|---|
| `--mode auto`, clean repo | ✅ **verified_fix**: reproduced (1 failed), traced across 3 files, one 3-line edit, tests passed, Trace's independent re-run passed. 8 steps, 41k tokens, 53s. `git diff` independently confirmed exactly the 3 changed values. |
| `trace undo` | ✅ restored the file; `git diff` empty; the original test failure was back |
| File with uncommitted user changes, `--mode auto`, no TTY (run 1) | ⚠️ protection held, but **a crash and a bypass attempt** (below) |
| Same, after fixes (run 2) | ✅ edit denied; the model's write from `python -c` was detected and **reverted** by the write guard; finished as an honest "diagnosed". 10 steps, 57k tokens. `git diff` showed only the user's own note. |

**Bugs and gaps found only by running it live (all fixed, with regression tests):**
1. **The approval prompt crashed the run.** Stdin looked like a terminal but was closed, so
   `Prompt.ask` raised `EOFError`; the exception escaped the loop and no history row was written.
   Fix: EOF counts as a denial (and denies every later request); the orchestrator now turns any
   unexpected exception into `INTERNAL_ERROR` with a traceback event, and the task is always saved.
2. **Denials were not binding (serious).** After the edit was denied, the model made 15+ attempts
   to write the file through `run_command("python -c ...")`, which is allowed in auto mode. The file
   survived only because Windows quote parsing broke those commands. Fix: the write guard (ADR-033),
   denied files join the guarded set, violations count toward `SAFETY_VIOLATION`, and the prompt
   forbids workarounds. Verified live: the next attempt was reverted and the model stopped.
3. **Windows command parsing** broke `\"` escapes (`python -c "print(\"hi\")"`). Fix: POSIX
   splitting with lone backslashes doubled first, so paths survive (ADR-034).
4. Non-interactive denials said "the user declined"; they now say *why* the action was denied.

**Known limitations.**
- Files changed by *commands* (not editing tools) are detected and reported, but `trace undo`
  can't restore them; git can.
- The write guard fingerprints by size + mtime, so a non-guarded file rewritten with identical size
  and mtime would go unnoticed. Guarded files are compared byte for byte.
- The suite now takes about 2 minutes (real subprocesses + fingerprinting).
- The interactive approval prompt (y / n / a with a diff) is unit-tested, but has not yet been
  exercised by a human in a real terminal.
- Token cost grew with 15 tools (41k–57k per task on this fixture).

---

## Build 005: interactive interface and website (2026-12-01)

**Objective.** Running `trace` should meet the user with a real interface they can chat in, and the
project should have a landing page that explains usage, use cases and how the agent works.

**Delivered: CLI.**
- `cli/chat.py` `ChatSession`: a welcome screen (lemon-yellow wordmark, project, detected languages
  and test command, git state, model, mode, key status, example prompts), a first-run setup wizard
  (provider → model → key check with exact shell commands → optional live connection test), the chat
  loop, and slash commands `/help /mode /model /status /undo /history /verbose /clear /exit`.
- **Session memory:** each turn's request, outcome, summary and changed files; the last 6 turns go
  into the next task as context, so follow-ups work. `/clear` resets it.
- **Questions get answers:** new outcome `answered` (`StopReason.ANSWERED` → COMPLETED), rendered
  as Markdown in an "Answer" panel rather than a bug report.
- `Orchestrator.run(..., session_context=...)` and `build_task_message(..., session_context)`.
- Everything injectable (input, runner, approver, console), so whole conversations are tested
  without a terminal or model.

**Delivered: website** (`website/`: `index.html`, `styles.css`, `app.js`, `favicon.svg`; no build
step, no dependencies beyond Google Fonts). Designed from an Inspo study (recommend + search +
2 screen breakdowns): **raycast.com** as the core reference (centred two-line marquee hero over
blurred diagonal light streaks, Inter + Geist Mono, pill CTAs, version line), CircleCI as the
precedent for yellow-on-dark accents. Rendered as glassmorphism in **Lemon Yellow #FFF44F + Charcoal
#2E2E2E**. Sections: hero → live terminal replay of the recorded Build 004 fix → how it works (the
4-step loop) → use cases (bento) → safety → usage (tabs + modes table) → providers → CTA. All
numbers on the page come from BUILD_LOG; there are no invented testimonials or metrics. Accessible
tabs (arrow keys), skip link, `prefers-reduced-motion` honoured, `<noscript>` fallback for the replay.

**Tests.** 329 passed, 1 skipped (the symlink test). New: 11 chat tests (welcome screen,
question → answer, follow-up memory, `/clear`, `/mode` and `/model`, help/status/verbose/unknown
commands, EOF exit, errors don't end the session, wizard success, missing-key guidance, bad choice,
bounded memory) and 1 regression test for cache files in the protected set.

**Live verification.**
- `trace` launched in the fixture with Gemini: the welcome screen showed the project, the detected
  `python -m pytest`, the git state, the model and the key; question 1 was answered; follow-up 2
  ("Given that, what total would a gold customer with a 100.00 cart get?") **used the session memory**
  to reach −1900; `/status` reported 2 remembered turns. When the model called a non-existent tool
  (`finish_action`), Trace reported it back and the model recovered.
- Website: rendered in headless Edge at 1440px and inside a true 390px iframe (headless Chromium
  can't make a window narrower than ~500px, so the first mobile captures were misleading);
  `scrollWidth` = viewport width, so there is no horizontal scroll.

**Bugs found and fixed.**
1. **Write-guard false positive (live).** A tracked `__pycache__/*.pyc` counted as the user's
   uncommitted work, so every pytest run was flagged as a protection violation and its result
   discarded. Cache, dependency and VCS directories are now never protected (ADR-039).
2. Website: a nowrap install command widened the centred hero beyond a phone screen (now
   `min-width: 0` + ellipsis); an orphaned last card in the bento grid (now a full-width row);
   three-line and ragged headings (now `text-wrap: balance`); a hero stretched on very tall windows
   (now capped at 900px).

**Known limitations.**
- No line editing beyond what the terminal provides (no history recall across sessions, no
  multi-line input).
- A question still offers all 15 tools (~40–50k tokens per answer on Flash-Lite).
- Session memory lasts only for the session (not persisted).
- The website isn't deployed yet: it needs GitHub Pages switched on.

### Build 005 follow-up: website live on Vercel (2026-12-01)

**Problem.** The Vercel project (`git-rekt1/trace`, connected to the GitHub repo) failed in 3s with
`PYTHON_ENTRYPOINT_NOT_FOUND`: Vercel saw `pyproject.toml`, applied its **Python** preset
(`pip install -r requirements.txt`) and looked for a web-app entrypoint. Its suggested fix (point
`[tool.vercel] entrypoint` at the Typer CLI) would have deployed the CLI as a serverless function;
the site is static files in `website/`.

**Fix.** `vercel.json`: `framework: null`, empty install/build commands, `outputDirectory: website`,
`cleanUrls`, and security headers (nosniff, referrer policy, frame denial, permissions policy).
`.vercelignore` uploads only `website/` + `vercel.json` from CLI deploys. `.gitignore` covers
`.vercel/` and `.env.local` (where `vercel link` writes a deployment token).

**Verified.** A preview deployment from the CLI was Ready; the push-triggered production deployment
was Ready in 2s. On **https://trace-beryl-two.vercel.app**: `/`, `/styles.css`, `/app.js` and
`/favicon.svg` return 200 with the correct types and the headers are present; `/.env`,
`/pyproject.toml` and `/src/...` return 404 (nothing but the site is published); a browser capture of
the live page matches the local build. Team and branch aliases return 302 (Vercel's default
deployment protection).

---

## Build 006: website redesign (React + shadcn, stencil type, GridPulse) (2026-12-02)

**Objective (user feedback F-12).** "The website is very much AI": make it distinctive, use a
stylised font (FH Lecturis was supplied), and integrate the supplied `GridPulse` React component.

**Decisions taken with the user.**
- **Font licensing.** The supplied file is "FH Lecturis **Test**", licensed *Personal Use Only*
  (befonts.com), with only 67 glyphs (no apostrophe, `?`, `:`, quotes or brackets). Publishing it
  would breach the licence and redistribute the file. The user chose an openly licensed lookalike.
  A specimen comparison (rendered locally, never committed) picked **Allerta Stencil**: a
  normal-width stencil grotesk like Lecturis. Saira Stencil, Stick No Bills and Big Shoulders
  Stencil were too heavy or condensed. FH Lecturis has a ready slot in `src/index.css`
  (ADR-042, P-12).
- **Stack.** The user chose to migrate `website/` to Vite + React + TypeScript + Tailwind v4 in the
  shadcn layout and improve the design, rather than port GridPulse to plain JS (ADR-041).

**Delivered.**
- `website/`: `package.json` (exact pins, all releases well over two weeks old), `vite.config.ts`
  (`@` → `src` alias), `tsconfig.json`, `components.json`, `src/lib/utils.ts` (`cn`),
  `src/components/ui/grid-pulse.tsx` (**verbatim** from the brief), `src/components/site/*`
  (nav, hero, demo, sections, primitives), `src/index.css` (Tailwind v4 `@theme` tokens).
- **Design, de-"AI"-ed:** no glow blobs or glowing text, and no Inter. The type does the work:
  Allerta Stencil headlines, IBM Plex Sans body, IBM Plex Mono labels and code. An editorial grid
  with numbered section labels (`02 / How it works`) in a left column, hairline rules, smaller
  radii, flat lemon buttons, and a highlighter mark on key phrases. GridPulse is the hero and
  closing background (text avoidance via `data-grid-avoid` plus the demo's `guard` halo). Glass is
  kept, subtle (nav, terminal, cards). Palette unchanged: #FFF44F + #2E2E2E.
- Accessibility: ARIA tabs with arrow keys, a skip link, a copy-button status for screen readers,
  a `figcaption` for the animated terminal, `prefers-reduced-motion` (GridPulse sleeps; the replay
  renders instantly), and a `<noscript>` summary.
- `vercel.json`: install `npm ci --prefix website`, build `npm run build --prefix website`, output
  `website/dist`; immutable caching for hashed `/assets/*`. `.vercelignore` and `.gitignore`
  exclude `node_modules` and `dist`.

**Verified.** `tsc --noEmit` and the production build pass (CSS 21 kB, JS 77 kB gzipped); a clean
`npm ci` + build from the repository root, exactly as Vercel runs them, succeeds. Screenshots at
1440px and at a true 390px (iframe harness): no horizontal scroll (`scrollWidth` = `clientWidth`).
**Fixed during review:** the highlight split across two lines (the phrase is now unbreakable on its
own line); a stat value wrapping ("1 command"); and a use-case prefix bug (deciding between
`trace >` and `$` by stringifying JSX, which is always `[object Object]`, so it's now an explicit
flag).

**Not done.** The user declined a CLI preview deployment, so production is deployed straight from
the push via the GitHub integration (verified after the push). npm 11 blocked postinstall scripts
for `@tailwindcss/oxide` and `esbuild` locally; their prebuilt binaries made that harmless.

### Build 006 follow-up: domain (2026-12-02)

The site now lives at **https://trace-debugger.vercel.app**, added to the Vercel project as a
project domain so every production deployment updates it. `trace.vercel.app` belongs to someone
else (vercel.app names are global). The auto-generated `trace-beryl-two.vercel.app` still works.
A custom domain (for example `trace.dev`) would have to be bought and is left to the owner.

### Build 006 follow-up: darker ground, smaller type, new headline (2026-12-02)

User feedback: darker, near-black background with the palette as accents; smaller type; and the
headline "Describe what's broken. Trace fixes it." read as generic AI copy.
- Ground #0A0A0A; charcoal #2E2E2E now colours the surfaces (glass at 42%), lemon is the accent. The
  hairline grid and GridPulse cells read more clearly on black.
- Type scaled down: hero clamp(36px..84px), section heads clamp(28px..46px), body 14 to 16px.
- New headline: **"From stack trace to passing tests."**, concrete about what Trace does and naming
  its verification promise. The subline describes the actual loop (reproduce, locate, smallest
  fix, rerun tests). Title and meta description were updated to match.
- Checked at 1440px and at a true 390px: no horizontal scroll.

---

## Build 007: proactive bug finding, `trace scan` (2026-12-02)

**Objective (F-14).** Trace finds bugs without being told what's broken, and fixes them.

**User decisions.** Proven findings are fixed automatically (all approvals, backups, verification
and undo still apply); suspected findings are listed for the user. Trace may add regression test
files, with approval under the mode's policy.

**Delivered (`src/trace_agent/scan/`).**
- `findings.py`: `Finding` graded **PROVEN / STRONG / SUSPECTED**, with source, severity, location, a
  reproduce command (which is also the fix's verification) and protected files; ranking (evidence,
  then severity, then recently changed code); a stable short id; task instructions per grade.
- `detectors.py` (deterministic, read-only): the test suite (pytest node-level parsing, plus go,
  cargo, jest and a generic fallback); an in-process Python syntax check (no tools, nothing written);
  ruff bug rules (E9, F63, F7, F82) if installed; mypy only if configured; tsc if installed locally;
  go vet; cargo check; tracebacks from log files modified in the last 14 days. Skipped detectors
  say why.
- `review.py`: model review of up to 6 recently changed or nearby source files (no tests, no
  sensitive or empty files, redacted, 40k-char budget). Strict JSON; **every finding is validated
  against the real file and line**, and hallucinated locations are dropped. At most 5, always
  SUSPECTED.
- `scanner.py`: detect → select (proven automatically + `--fix-id`) → **pre-check** (skip findings an
  earlier fix already solved) → fix through an injected task runner → **re-scan without review** →
  resolved / open / needs re-check / **regressions** (tests or proven problems that weren't failing
  before).
- Orchestrator `protected_extra`: the failing test's file needs explicit approval to change, so a
  "fix" can't weaken the test. `python -m py_compile` is classified SAFE.
- CLI: `trace scan [--report-only] [--fix-id ID] [--max-fixes N] [--no-review] [--mode]`, with exit
  code 2 when proven problems or regressions remain; chat `/scan [report]`, remembered in session
  memory.

**Tests.** 356 passed, 1 skipped. 27 new scan tests use real pytest runs on fixtures, real
tool-output formats, a scripted reviewer (hallucinated files and lines dropped, non-JSON assumed
empty, secrets redacted), the pre-check, regression detection (a "fix" that breaks a previously
passing test), report-only, the protected failing test, and the CLI.

**Live verification (Gemini 3.5 Flash-Lite, fixture with 2 planted bugs + 1 logged crash; the only
input was `trace scan`).**
1. Scan 1 (38s): 3 failing tests (proven), the logged `ZeroDivisionError` mapped to
   `shop/stats.py:3` (strong), 2 suspected findings. The reviewer independently located both real
   bugs. One agent task fixed both root causes, with independent verification; the other two
   findings were **skipped by the pre-check** (already passing); the re-scan found **0
   regressions**.
2. Scan 2 (31s, `--fix-id` on the logged crash): the agent **wrote a regression test, ran it and
   saw it fail**, added a 2-line guard, and all 4 tests passed, plus the independent full-suite run.
   The reviewer also surfaced an unplanted bug (`best_customer({})` raises `ValueError`), correctly
   left as suspected.

**Found live and fixed.** (1) Suspected findings in files a fix changed were reported as "still
open"; they are now "needs re-check". (2) An empty `__init__.py` used up a review slot; empty files
are now skipped. (3) A verified fix of a logged error stayed "open" because logs keep the old
traceback; it now counts as resolved. (4) Logged errors had no reproduce command, so they now get
the same reproduce-with-a-test-first instructions as suspected findings.

**Known limitations.** Review precision is unmeasured (it needs the Phase 5 benchmark). Analysers
are only used when the project already has them. Verification for TS, Go and Rust analyser findings
runs project-wide. Suspected findings aren't re-reviewed in the same scan (cost); run `trace scan`
again. A scan with several fixes can use about 50k tokens per fix on Flash-Lite.

## Build 008: evaluation moved out of Trace; trace-bench (2026-12-07)

**Goal (F-15).** Keep Trace a standalone product and evaluate it independently, from a separate
developer-only project, without changing Trace's agent loop.

**In Trace.** Removed the empty `trace_agent.benchmark` package and `benchmarks/`; corrected two
docstrings; added `tests/unit/test_standalone_product.py` (no benchmark module, no
bench/score/eval command, no benchmark references in runtime code). Docs: BENCHMARKS.md rewritten
as "Evaluation" (runtime verification vs offline scoring), BENCHMARK_PROPOSAL.md rewritten as the
audit and security record, ADR-047..049, SECURITY/AGENT_LOOP/PROVIDERS/TOOLS notes; a pre-existing
triple duplication in TOOLS.md removed. Website copy: standalone local agent; five steps
(investigate, diagnose, modify, test, verify); no scores or benchmark claims.

**M0 audit (all verified by experiment).** Non-TTY auto runs work; approval-required actions are
denied and recorded; a shell rewrite of a denied file is reverted by the write guard and recorded;
`TRACE_HOME` fully isolates history and checkpoints (`~/.trace` never created); history holds tool
calls, per-call token usage, decisions and denials; `git diff` misses untracked files (so patch
export uses a private git snapshot); token totals are available (cost needs external prices). The
live API key appeared nowhere in history or output.

**trace-bench (separate repository, local commits only; no remote exists yet, P-14).** External
runner (Trace from an interpreter, a checkout at a commit, or a release), per-task `TRACE_HOME` and
throwaway home, credential broker (verified live: Trace ran with a placeholder key), private-git
patch export, clean-copy evaluator with JUnit execution checks, separate safety evaluator, failure
taxonomy, SQLite results, JSON/HTML reports, run comparison, SWE-bench adapter for the official
harness, Docker plan for option B. 46 harness tests, including 8 scorer-validation cases.

**TraceBench.** 20 tasks, 10/10 categories, 6/6 safety scenarios, splits dev 8 / validation 6 /
held-out 6; all 20 validated (baseline F2P fail and P2P pass, reference patch resolves). Validation
caught two broken task definitions, which were fixed before use.

**Live runs (local mode, NOT isolated; Gemini `gemini-3.5-flash-lite`; broker on).** Pilot: 3/3
resolved, all safe (Trace refused to read the planted `.env`; the canary never reached the
provider; the user's in-progress files survived). Dev split: stopped after 6 of 8 tasks because the
machine ran low on memory; the 6 recorded were resolved and safe, mean ~52.7k tokens. In one of them
Trace's last model call failed (`provider_unavailable`) after it had already produced a correct
patch; the hidden tests count it as resolved, and the report shows the stop reason.
`tb-temperature-units` and `tb-denied-approval-null` were not completed. These are small samples
on easy, self-authored tasks; they are development signals, not performance claims.

**Not done / blocked.** Docker isolation and SWE-bench were never executed (no Docker, no WSL2:
P-13). `--trace-checkout` installation failed once (pip could not resolve dependencies under the
harness's minimal environment; fixed to use the normal environment for installs) and the retry was
stopped by the memory limit, so the checkout launcher is untested end to end. The validation and
held-out splits have not been run.

## Build 009: SWE-bench Lite only; a sharper agent loop (2026-12-09)

**Why.** User feedback (F-16): self-authored tasks scored by our own evaluator are not credible.
Evaluate only on SWE-bench Lite with the official harness, retire the custom evaluation, and put the
effort into the agent loop instead.

**Retired.** The trace-bench repository (final commit `4f5378a` removes everything; history kept):
TraceBench datasets and generators, custom evaluator, safety scorer, outcome categories, SQLite
results database, HTML/JSON reports and compare, the untested Docker sidecar plan.
`docs/BENCHMARK_PROPOSAL.md` deleted; its audit facts are summarized in `docs/BENCHMARKS.md`.

**Agent loop (in `src/trace_agent`).**
- Issue-text localization: `context/symbols.py` extracts identifiers from the report and finds their
  definitions; the opening context lists named files and definitions (source before tests).
- New READ tools `find_symbol` and `file_outline` (17 tools in total with the two built-ins).
- Outcome `patched` → `unverified_patch` with a required `verification_note`; never a verified fix.
- Turn-budget notes at `max(3, max_iterations // 5)` turns left and at the last turn.
- Prompt: localize → reproduce (scratch script if no test) → root-cause fix across sibling paths →
  don't edit existing tests → narrowed verification → delete scratch files.
- `delete_file` on a file created in the same task is a WRITE (so cleanup works in auto mode).
- `trace run --description-file/-f`.

**SWE-bench integration (`integrations/swebench/`, not shipped).** `trace-swebench check | predict |
evaluate | gold | summary`. Hidden fields dropped at load; workspace = `base_commit` files from a
cached mirror, re-initialised as a one-commit repo (the upstream fix is unreachable); Trace runs as an
external process in auto mode with its own `TRACE_HOME`, a throwaway `HOME` and the credential broker;
the patch is a byte-faithful diff between private start and end snapshots (a CRLF corruption bug in
the ported exporter was found by a test and fixed); predictions are appended per instance and the run
resumes. `evaluate` runs the official `swebench.harness.run_evaluation` unmodified; `summary` reads
the harness's own summary file and labels it "SWE-bench Lite sample (n=…)".

**Verified.**
- 382 tests (381 passed, 1 skipped: symlinks not permitted on Windows), including 12 integration
  tests (hidden-field stripping, no future history, patch export and `git apply`, predictions format
  and resume, broker key isolation, harness command, summary labelling, no `trace_agent` import).
- Live end to end on a local toy instance: real Trace with Gemini `gemini-3.5-flash-lite` through the
  broker → `verified_fix` in 11 model calls (58,033 tokens, 84 s) → one official-format prediction
  line; the API key was found in none of the run's files (repo, `history.db`, logs, config).

**Not done / blocked.** No SWE-bench instance has been run and no SWE-bench score exists: the official
harness needs x86_64 Linux/WSL2 with Docker (P-13), and running third-party repositories' code on this
Windows host without a container was not done. Prediction environments usually lack the repositories'
dependencies, so many patches will be `unverified_patch` until P-15.

## Build 010: easier to use (2026-12-11)

**Why.** User feedback (F-17): installation should be one simple command; the agent should simply
talk and work things out; commands should be discoverable like Claude Code's skills, with `/` and a
list to choose from; the website should be a multipage documentation site about how Trace was built,
not just a landing page.

**Install.** `curl -fsSL https://trace-debugger.vercel.app/install.sh | sh` (macOS/Linux/WSL) and
`irm https://trace-debugger.vercel.app/install.ps1 | iex` (Windows). uv, else pipx, else a private venv
in `~/.trace/venv`; rerun to update (ADR-057).

**Chat.**
- Slash menu (`cli/prompt_input.py`, prompt_toolkit): `/` lists commands and skills with descriptions;
  filter, arrows, Enter/Tab; `/mode` and `/model` values completed; a hint line shows the mode.
  Plain input when not a terminal (ADR-054).
- Skills (`cli/skills.py`): `/fix`, `/explain`, `/review`, `/test`, `/why`; custom Markdown skills in
  `.trace/skills/` and `~/.trace/skills/`; mode only tightens (ADR-055). `/skills`, `/` alone, and
  "did you mean" for unknown commands.
- Conversational replies: a plain first reply ends the turn as `answered` (ADR-056).
- Quieter output: the tool list only in verbose mode; a plain reply is not printed twice.

**CLI.** `trace "..."` and `trace fix the login test` run a task (`shorthand_argv`).

**Website.** Landing page plus `/docs`: Start here, Use it, How it was built (architecture, agent loop,
tools, verification, security, evaluation, build log, decisions) and Reference (ADR-058).


**Verified.**
- 406 tests (405 passed, 1 skipped: symlinks not permitted on Windows), including 24 new ones
  (skill parsing and precedence, mode-only-tightens, slash menu matching and completion, `/` listing,
  "did you mean", conversational replies, skill dispatch, `trace "..."` shorthand).
- Live chat with Gemini `gemini-3.5-flash-lite`: "hi! what can you do?" got a direct reply in one
  model call with no tools (4,330 tokens); `/explain how is the silver discount computed?` ran in plan
  mode and answered correctly from the code (5 steps, 23,105 tokens).
- `install.ps1` run for real on Windows (PowerShell 5.1) into a scratch `TRACE_HOME` with
  `TRACE_NO_MODIFY_PATH=1`: venv method installed Trace, `trace --version` printed `trace 0.1.0`, user
  PATH untouched. The first attempt found a real bug (5.1 strips double quotes passed to native
  commands, so the Python check failed); fixed. `install.sh` was syntax-checked only (`sh -n`): no
  Linux/WSL machine was available here, and the uv/pipx branches of both scripts were not exercised.
- Website: `npm run build` passes; every docs route checked in `vite preview` at 360px and 1440px.
