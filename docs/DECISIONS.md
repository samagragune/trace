# Architecture decision records

**Last updated:** 2026-12-02 (through Build 007)

Format per record: **Context → Decision → Alternatives → Consequences.** Statuses: *Accepted*,
*Superseded (by ADR-n)*, *Partially superseded*, *Proposed*. ADRs are never deleted; when a decision
changes, the old record is marked and a new one is added.

Related: [ARCHITECTURE.md](ARCHITECTURE.md) (the system as built) ·
[BUILD_LOG.md](BUILD_LOG.md) (chronological record with test results).

---

## Index

| ADR | Title | Phase | Build | Status |
|---|---|---|---|---|
| 001 | Import package is `trace_agent`, not `trace` | 0 | 001 | Accepted |
| 002 | Repository root is the working directory | 0 | 001 | Accepted |
| 003 | Profile-based provider configuration + `openai_compatible` | 0 | 001 | Accepted |
| 004 | Synchronous provider and tool interfaces | 0 | 001 | Accepted |
| 005 | Minimal Phase 0 dependencies; LiteLLM deferred | 0 | 001 | Partially superseded by 009 |
| 006 | Verified-fix invariant enforced in the task model | 0 | 001 | Accepted |
| 007 | Explicit action stages | 0 | 001 | Accepted |
| 008 | `ScriptedProvider` lives in the production package | 0 | 001 | Accepted |
| 019 | Config rejects secrets structurally | 0 | 001 | Accepted |
| 020 | Credential resolution: environment first, keyed by profile | 0 | 001 | Accepted |
| 021 | `storage.resolve` is the only place a profile meets a secret | 0 | 001 | Accepted |
| 009 | LiteLLM pinned exactly and confined to one module | 1/2 | 002 | Accepted |
| 010 | Tasks end through a `finish_task` tool | 2 | 002 | Accepted |
| 011 | History is one append-only event log | 2 | 002 | Accepted |
| 012 | Approvals block in the terminal | 2 | 002 | Accepted (resolves P-2) |
| 013 | Phase 2 ships read-only tools; outcome DIAGNOSED | 2 | 002 | Accepted |
| 014 | Phase 1 split around the user's skip to Phase 2 | 1/2 | 002 | Accepted |
| 022 | Opaque provider metadata on tool calls (Gemini 3 thought signatures) | 2 | 002 | Accepted |
| 023 | No-progress detection thresholds | 2 | 002 | Accepted |
| 024 | The brain is a replaceable prompt file | 2 | 002 | Accepted |
| 025 | `cli/session.py` is the single composition root | 2 | 002 | Accepted |
| 026 | Observers can never break the task they observe | 2 | 002 | Accepted |
| 027 | Model suggestions are hints, verified live | 1/2 | 002 | Accepted |
| 015 | Context collected up front, deterministically, within a budget | 3 | 003 | Accepted |
| 016 | Hypotheses are a built-in tool and part of task state | 3 | 003 | Accepted |
| 017 | Tool output is redacted before reaching the model | 3 | 003 | Accepted |
| 018 | `context/ignore.py` breaks the tools↔context cycle | 3 | 003 | Accepted |
| 028 | Token efficiency: compact schemas and batching guidance | 3 | 003 | Accepted |
| 029 | Independent verification of "fixed" claims | 4 | 004 | Accepted |
| 030 | Per-task checkpoints; undo never clobbers later user edits | 4 | 004 | Accepted |
| 031 | Shell-free commands with risk classification | 4 | 004 | Accepted |
| 032 | Uncommitted user files always need approval (interpretation of "never overwrite") | 4 | 004 | Accepted, needs user confirmation (P-7) |
| 033 | Write guard: denials and protection are binding for commands | 4 | 004 | Accepted |
| 034 | `Tool.assess()`: per-call effective permission, preview, certain-failure short-circuit | 4 | 004 | Accepted |
| 035 | Robustness: approvals degrade to deny; internal errors never lose the task | 4 | 004 | Accepted |
| 036 | Context budget: elide oldest tool outputs | 4 | 004 | Accepted (basic) |
| 037 | Chat interface: session memory as a compact summary, not a shared transcript | 1/2 | 005 | Accepted |
| 038 | `answered` outcome for questions | 2 | 005 | Accepted |
| 039 | Cache/dependency directories are never "protected user work" | 4 | 005 | Accepted |
| 040 | Website: static, dependency-free, in `website/` | — | 005 | Superseded by 041 |
| 041 | Website: Vite + React + TypeScript + Tailwind v4, shadcn layout | — | 006 | Accepted |
| 042 | Display font: openly licensed stand-in; FH Lecturis only with a web licence | — | 006 | Accepted |
| 043 | Findings graded by evidence; only PROVEN ones are fixed automatically | 7 | 007 | Accepted (user decision) |
| 044 | Deterministic detectors first; model review is SUSPECTED and validated against the code | 7 | 007 | Accepted |
| 045 | Per-finding verification, pre-check, re-scan for regressions, protected failing test | 7 | 007 | Accepted |
| 046 | Regression tests: allowed with approval, kept as guards; scanner never edits itself | 7 | 007 | Accepted (user decision) |
| 047 | Trace ships no benchmark code; evaluation is a separate project (trace-bench) | 5 | 008 | Accepted (user decision); separate-project part superseded by ADR-050 |
| 048 | Evaluation security model: Trace inside the task container, key in a broker | 5 | 008 | Accepted; container part narrowed by ADR-052 |
| 049 | Patches are exported from a private git snapshot, not `git diff` | 5 | 008 | Accepted (kept in the SWE-bench integration) |
| 050 | Evaluation is SWE-bench Lite with the official harness only; custom evaluation retired | 5 | 009 | Accepted (user decision) |
| 051 | Outcome `patched`: an honest unverified patch, never a fix | 2 | 009 | Accepted |
| 052 | SWE-bench workspaces: base_commit with no later history; host execution needs explicit consent | 5 | 009 | Accepted |
| 053 | Localization from issue text and name-based navigation tools; deleting own files is a WRITE | 3 | 009 | Accepted |
| 054 | Chat input via prompt_toolkit with a slash menu; plain input outside a terminal | UX | 010 | Accepted |
| 055 | Skills are prompt templates; a skill's mode can only tighten; commands can't be overridden | UX | 010 | Accepted |
| 056 | Conversational replies: a plain first reply in the chat is the answer | UX | 010 | Accepted |
| 057 | One-line installers served by the website; isolated install via uv, pipx or a private venv | UX | 010 | Accepted |
| 058 | Docs website: multipage SPA from Markdown, rewrites on Vercel | UX | 010 | Accepted |
| 060 | Reviews of the user's changes: deterministic diff + static findings, and no conclusion before every changed region is read | Loop | 010 | Accepted (user feedback F-19) |
| 059 | Keys pasted at setup are saved in `credentials.toml`; installers expose `trace` via a folder already on PATH | UX | 010 | Accepted (user feedback F-18) |

ADR numbers reflect the order in which records were *written*. ADRs 019–028 document decisions
that were made during Builds 001–003 and written up retroactively on 2026-11-25. The index orders
them by the build that made them.

---

## Phase 0, Build 001: foundation

### ADR-001: Import package is `trace_agent`, not `trace`
*Accepted, Build 001*

**Context.** The spec places code in `src/trace/`. Python's standard library already has a module
named `trace`. The stdlib directory comes before site-packages on `sys.path`, so `import trace`
would load the stdlib module and our package would be unreachable once installed. In development
setups, the shadowing could also go the other way and break tools that use the stdlib `trace`
(coverage tooling, for example).

**Decision.** Keep the product name, the `trace` CLI command and the `trace-agent` distribution
name. Rename only the import package, to `trace_agent`.

**Consequences.** `from trace_agent import ...` everywhere; `python -m trace_agent` also works.
Verified: after installation, both `import trace` (stdlib) and `import trace_agent` resolve correctly.

### ADR-002: Repository root is the working directory
*Accepted, Build 001*

The spec's `trace/` prefix describes the repository root. The project was started in an empty
`Tracer Source Code` directory, which serves as that root, with no extra nesting. Pushed to
https://github.com/samagragune/trace.

### ADR-003: Profile-based provider configuration plus an `openai_compatible` provider
*Accepted, Build 001. Origin: user request F-1.*

**Context.** The user asked that the LLM provider be fully open to configuration. A single
`provider`/`model` pair cannot represent "Groq for speed, local Ollama when offline", and the four
named providers don't cover self-hosted or corporate endpoints.

**Decision.** `config.toml` holds named `[profiles.*]`, each naming a provider type from an
extensible registry, plus `active_profile`. A fifth provider type, `openai_compatible`, requires
`base_url` and takes an optional key (LM Studio, vLLM, llama.cpp, gateways). Profiles accept
`base_url`, `api_key_env`, timeouts, retries and free-form `options`.

**Alternatives.** One flat provider section (rejected: switching providers would mean re-entering
everything). Free-form LiteLLM strings such as `groq/llama...` (rejected: ties the config format to
one library).

**Consequences.** Credentials are keyed by profile name (two keys for one provider are possible).
Adding a provider is a data change (`ProviderSpec`) and needs no new code paths.

### ADR-004: Synchronous provider and tool interfaces
*Accepted, Build 001*

**Context.** The loop is strictly sequential (model call → tools → model call); tools are mostly
blocking subprocesses.

**Decision.** `ModelProvider.complete` and `Tool.run` are synchronous. Cancellation uses a
`threading.Event` in `ToolContext`, plus KeyboardInterrupt.

**Trade-off.** Streaming tokens or running tools in parallel would need an async or streaming
method, which can be *added* to the interface later without breaking existing implementations.

### ADR-005: Minimal Phase 0 dependencies; LiteLLM deferred
*Partially superseded by ADR-009 (Build 002 added LiteLLM)*

Runtime: `pydantic` (validation at every boundary), `typer` and `rich` (spec-mandated CLI),
`tomli-w` (writing TOML; stdlib `tomllib` only reads). Dev: `pytest`. Build backend: `hatchling`
(the spec allowed hatchling or setuptools; hatchling needs no `setup.py` and supports PEP 639
license metadata). The deferral of LiteLLM ended in Build 002. The rule that it stays confined to
one adapter module and out of `ProviderSpec` still holds.

### ADR-006: Verified-fix invariant enforced in the task model
*Accepted, Build 001*

The spec's rule that "a model statement claiming success must never mark a task complete" is
enforced by `AgentTask.finish`, not left to orchestrator discipline. `VERIFIED_FIX` needs a
successful WRITE/DESTRUCTIVE action, and the most recent verification recorded after the last such
action must have passed. A passing test *before* the edit, or a later failing regression check,
both prevent completion. The orchestrator checks it as well (ADR-010), so there are two
independent checks.

### ADR-007: Explicit action stages
*Accepted, Build 001*

`ActionRecord` moves REQUESTED → AUTHORIZED/DENIED → EXECUTED/FAILED. Illegal transitions raise an
error, and EXECUTED or FAILED require the actual `ToolResult`. This makes the spec's distinction
between requested, executed and verified actions structural rather than a convention.

### ADR-008: `ScriptedProvider` lives in the production package
*Accepted, Build 001*

It is needed by unit tests, by loop tests (it carries the Phase 2 acceptance test), and later by
benchmark self-tests, which cannot import from `tests/`. It is not in the provider registry, so
users cannot select it.

### ADR-019: Configuration rejects secrets structurally
*Accepted, Build 001 (recorded retroactively)*

**Context.** Spec: "Never commit credentials to Git", "No API key storage" outside the keyring. A
plain-text config file invites users to paste keys into it.

**Decision.** Every config model uses `extra="forbid"`, so an `api_key = "..."` line makes the whole
file invalid with a pointed error. `options` rejects credential-like keys (`api_key`, `token`,
`secret`, `password`, ...); `max_tokens` is still allowed. Saves are atomic (temp file +
`os.replace`).

**Consequences.** Users get an error instead of a silently stored secret. A newer `schema_version`
is refused, rather than misread.

### ADR-020: Credential resolution is environment-first, keyed by profile name
*Accepted, Build 001 (recorded retroactively)*

**Decision.** Resolution order: the profile's `api_key_env`, then the provider's conventional
variable (`GEMINI_API_KEY`, ...), then `CredentialStore[profile_name]`. Blank values count as
absent. Outcomes: ENVIRONMENT, STORE, NOT_REQUIRED, ABSENT_OPTIONAL, MISSING. Keys exist only as
`SecretStr`.

**Why environment first:** that is the common convention, and it is what CI, containers and
one-off overrides need. **Consequence:** until the keyring ships (ADR-014), environment variables
are the only source.

### ADR-021: `storage.resolve` is the only place a profile meets a secret
*Accepted, Build 001 (recorded retroactively)*

`ProviderProfile` (persisted, secret-free) and `ProviderSettings` (runtime, holds the `SecretStr`)
are separate types, joined only in `resolve_provider_settings`. Result: `providers` never imports
`storage`, adapters are constructible in tests from plain settings, and there is exactly one code
path to audit for key handling.

---

## Phases 1–2, Build 002: model connectivity and the agent loop

### ADR-009: LiteLLM pinned exactly and confined to one module
*Accepted, Build 002*

**Decision.** `litellm==1.110.3`, imported only in `providers/litellm_adapter.py`, and only lazily
(the import takes several seconds; `warm_up()` lets the CLI exclude it from latency figures).

**Why an exact pin:** a large transitive dependency tree, very frequent releases, and a past
supply-chain compromise (1.82.7 and 1.82.8 were pulled from PyPI). Upgrades are deliberate and
reviewed.

**Behaviour Trace owns, not LiteLLM:**
- **Retries:** LiteLLM's retries are off. Trace retries only `retryable` errors, uses the server's
  delay (or 1/2/4s backoff, capped at 30s), and **never sleeps longer than 60s**. A daily-quota 429
  is reported at once instead of hanging (verified live: 15s against a requested wait of 3.4h).
- **Error text:** the vendor's JSON message is extracted, and the key is redacted from it.
- **Local-first:** `LITELLM_LOCAL_MODEL_COST_MAP=True` (no price-list download on import); telemetry off.

### ADR-010: Tasks end through a `finish_task` tool
*Accepted, Build 002*

**Alternatives.** Treat any text-only reply as "done" (rejected: a model musing "let me check X"
would end the task); parse a magic phrase (rejected: fragile).

**Decision.** A built-in tool with a schema: outcome, summary, root cause, evidence, fix,
confidence. The orchestrator rejects an invalid report, a `finish_task` mixed with other calls
(the model hasn't seen their results yet), and "fixed" without verification. Each rejection is
explained to the model and the loop continues.

### ADR-011: History is one append-only event log
*Accepted, Build 002*

The spec lists sessions, tasks, messages, tool_calls, tool_results, file_changes, verifications and
events. Trace stores a `tasks` table plus one typed `events` table that covers the rest: simpler to
write, and it reconstructs a run completely. Payloads are redacted before storage (ADR-026), and
retention pruning runs at the start of every task. Dedicated tables can be derived later if
queries need them.

### ADR-012: Approvals block in the terminal
*Accepted, Build 002. Resolves P-2.*

ASK prompts in the terminal, defaulting to **no**. Without a TTY (CI, pipes), every ASK becomes a
denial and the model is told. Suspend/resume (`AWAITING_APPROVAL` + `resume()`) exists in the task
model but isn't wired up, because nothing needs it yet.

### ADR-013: Phase 2 ships read-only tools; outcome DIAGNOSED added
*Accepted, Build 002*

Write and exec tools need checkpoints, git safety and command classification (Phase 4). Rather
than ship them without those, the agent only investigates. `StopReason.DIAGNOSED` (→ COMPLETED)
records an honest "root cause found; nothing changed or verified", and the final report always
labels it "Diagnosis only".

### ADR-014: Phase 1 split around the user's skip to Phase 2
*Accepted, Build 002. Origin: user request F-4.*

The user asked to go directly to Phase 2. Build 002 took only the parts of Phase 1 that Phase 2
depends on: the model adapter, `trace config test`, and the interactive session. **Deferred:** the
OS-keyring `CredentialStore`, the `trace init` wizard, and `config set-key`/`remove-key`. The spec's
`trace reset` is also not built yet.

### ADR-022: Opaque provider metadata on tool calls
*Accepted, Build 002 (recorded retroactively)*

**Context.** Gemini 3 attaches "thought signatures" to function calls. If they aren't sent back
unchanged on the next turn, multi-step tool use fails. LiteLLM 1.110.3 carries them in the tool-call
id (`<id>__thought__<sig>`) and in `provider_specific_fields` (verified in its source).

**Decision.** `ToolCall.provider_metadata` holds opaque provider data. The adapter round-trips both
the id and the fields unchanged; nothing else interprets them.

**Known gap.** Message-level signatures on text-only turns are not yet preserved.

### ADR-023: No-progress detection thresholds
*Accepted, Build 002 (recorded retroactively)*

- **Identical tool call** (same name and canonical-JSON arguments): a warning is appended to the
  result on the 3rd call; the task stops with NO_PROGRESS on the 4th.
- **Text-only replies:** nudged twice; the 3rd stops with NO_PROGRESS, and that text becomes the
  summary.
- **Iteration limit:** 30 by default.

Chosen to tolerate one legitimate re-check while bounding loops cheaply. Each is configurable
through `OrchestratorSettings`.

### ADR-024: The brain is a replaceable prompt file
*Accepted, Build 002. Origin: user request F-5.*

The user will supply their own agent brain later. The default prompt lives in `agent/prompts.py`;
`[agent] system_prompt_file` replaces it with no code change. Every safety guarantee
(authorization, verification, limits, redaction) is enforced in code, so a custom brain cannot
weaken them.

### ADR-025: `cli/session.py` is the single composition root
*Accepted, Build 002 (recorded retroactively)*

One module wires config → credentials → factory → provider → registry → sinks → approver →
orchestrator. Every other package depends only on interfaces, so the orchestrator is tested with
no files, network or terminal. Tests swap the provider through this one seam
(`session.build_provider`).

### ADR-026: Observers can never break the task they observe
*Accepted, Build 002 (live hotfix, 2026-11-25; recorded retroactively)*

**Context (found live).** On a cp1252 Windows console, Rich raised `UnicodeEncodeError` while
printing `→`. The exception propagated out of the terminal sink, through the orchestrator, and
**killed a live debugging run** at step 1. No unit test caught it, because tests don't use a
legacy console.

**Decision (three layers).**
1. `CompositeSink` isolates every sink: an exception is caught, reported once on stderr, and
   recorded in `failures`, and the other sinks still receive the event.
2. The CLI reconfigures stdout and stderr with `errors="replace"`: model text can contain any
   Unicode.
3. CLI glyphs are ASCII.

Regression tests cover both the isolation and "a crashing printer cannot fail the run".

### ADR-027: Model suggestions are hints, verified live
*Accepted, Build 002 (recorded retroactively)*

**Context.** A live probe on 2026-11-25 found `gemini-2.5-*` returning 404 "no longer available to
new users". The suggestions written in Build 001 were dead models.

**Decision.** `suggested_models` are hints only: any model string is accepted, and
`trace config test` is the source of truth. Gemini suggestions were replaced with live-verified
models (`gemini-3.5-flash-lite`, `gemini-3-flash-preview`, `gemini-3.8-flash`), with the
verification date in a code comment. Suggestions for other providers are still unverified.

---

## Phase 3, Build 003: project understanding

### ADR-015: Context is collected up front, deterministically and within a budget
*Accepted, Build 003*

The spec's loop has Observe before Reason. Trace runs it with **no model calls**: detection tables,
regex trace parsers and an exact-text grep, all fast, free and reproducible (which matters for
benchmarks). Hard budgets: a 5,000-file scan, at most 3 snippets within 5,000 chars, at most 8
error-text hits. This honours "do not load the entire repository".

**Rejected:** embeddings or a vector index (heavy, non-deterministic, unnecessary at this scale; the
spec's Phase 0 "do not build yet" list includes vector databases). Context failures never block a
task: they are logged as an ERROR event and the task proceeds without the extra context.

**Measured caveat (Build 003).** On a 5-file fixture this did not reliably reduce cost (see
ADR-028 and BUILD_LOG). Its value is expected in large repositories and traceback-heavy reports;
that needs proof from the Phase 5 benchmark.

### ADR-016: Hypotheses are a built-in tool and part of task state
*Accepted, Build 003*

The spec requires hypothesis formation and revision, and inspectable decisions without hidden
chain-of-thought. `record_hypothesis` stores statement, status, evidence and transition history
(`proposed->rejected@4`) for the terminal, history and benchmarks. Like `finish_task`, it acts only
on task state: it bypasses the executor and needs no authorization. It is optional for the model.

### ADR-017: Tool output is redacted before reaching the model
*Accepted, Build 003*

Project files and logs can contain credentials, and sending them to a cloud model leaks them.
Credential patterns (Google, Groq, OpenRouter, `sk-`, GitHub, AWS, PEM, bearer) are redacted from
every tool's output and from the opening context, and the model is told when this happens.
**Trade-off:** a bug *about* a hardcoded key is still diagnosable, because `[REDACTED]` appears at
the right location; a harmless test value that looks like a key gets hidden too.

### ADR-018: `context/ignore.py` breaks the tools↔context cycle
*Accepted, Build 003*

`context.project` needed the excluded-directory list from `tools.builtin.filesystem`, while the new
context tools import `context`, which would be a cycle whose outcome depends on import order. The
list moved to a dependency-free module that both import.

### ADR-028: Token efficiency: compact schemas and batching guidance
*Accepted, Build 003 (driven by live measurement)*

**Context (measured).** The first Build 003 cut used **30.9k tokens** against Build 002's 16.8k on
the same task. Per-call analysis from `history.db`: prompt tokens per call rose about 1,050 (from
1,371 to 2,424), and the whole conversation is re-sent on every call. Causes: 8 tool schemas (about
1,780 tokens, with 38 Pydantic `title` keys), the longer prompt and the opening context, plus 2
model calls spent purely on hypothesis bookkeeping.

**Decisions.**
1. `compact_json_schema` removes `title` annotations from every tool schema (a parameter named
   "title" survives): about 220 tokens saved per call.
2. The prompt asks for independent calls to be batched, for hypotheses to be recorded in the same
   turn as the call that tests them (or directly as "supported"), and for no bookkeeping-only turns.

**Result.** Over 5 live runs: 12.1k–26.0k tokens (best 28% below baseline). The bookkeeping turns
disappeared, but variance stays high, because the model batches inconsistently. **Not claimed:** a
reliable improvement. That needs the Phase 5 benchmark (many runs per configuration).

---

## Phase 4, Build 004: code editing and execution

### ADR-029: Independent verification of "fixed" claims
*Accepted, Build 004*

**Context.** The model chooses which test command to run, so it could verify with a narrow subset,
or not test at all, and then claim "fixed".

**Decision.** On `finish_task(fixed)` the orchestrator requires a successful modification, then
**runs the project's test command itself** (detected, or set with `[agent] test_command` /
`--test-command`) through the normal executor path, and accepts only if `is_fix_verified()` holds
afterwards. When no test command is known, it falls back to the agent's own `run_tests` evidence,
and the final report shows exactly which command produced the verification.

**Consequences.** Claims are checked against reality (a wrong "fix" is rejected with "Trace's own
test run: failed" and the loop continues). The suite runs once more per accepted fix.

### ADR-030: Per-task checkpoints; undo never clobbers later user edits
*Accepted, Build 004*

Before the *first* change to a file during a task, its original bytes are copied to
`~/.trace/cache/checkpoints/<task>/` with a manifest (`existed`, original hash, hash of what Trace
last wrote). Later changes keep the first backup. `trace undo` restores a file only if its current
content still equals what Trace wrote (otherwise it is *skipped*, unless `--force`) and deletes
files Trace created. Writes are atomic and keep permissions. Without a checkpoint store, editing
tools aren't offered at all: Trace never makes changes it can't undo.

### ADR-031: Shell-free commands with risk classification
*Accepted, Build 004*

**Decision.** Commands are split into argv and run with `shell=False`; pipes, redirection, `&&` and
`;` are rejected with an explanation. Each command is classified before authorization:

| Risk | Permission | Examples |
|---|---|---|
| SAFE | READ (runs in every mode) | test runners, linters (without `--fix`), `git status/diff/log`, version checks |
| NORMAL | EXECUTE | scripts, builds, installs, anything unrecognized |
| DESTRUCTIVE | DESTRUCTIVE (always asks) | `rm`, `mv`, `git reset/clean/checkout/commit`, `kill`, uninstalls |
| BLOCKED | never runs | `sudo`, disk tools, `git push`, `npm publish`, nested shells (`bash -c`) |

**Accepted trade-off:** "SAFE" means "doesn't change state by design", not "harmless"; tests run
project code. Running tests is the core verification step, so tests run without approval. The
write guard (ADR-033) bounds what any command can do to protected files.

**Rejected:** running through a shell (injection, unclassifiable), or an allow-list only (too
restrictive for builds and scripts). Windows parsing uses POSIX rules after doubling lone
backslashes, so both `\"` escapes and `C:\paths` work (a live bug before the fix).

### ADR-032: Uncommitted user files always need approval
*Accepted, Build 004 (an interpretation of the spec; needs user confirmation, see P-7)*

**Spec:** "Never overwrite pre-existing uncommitted changes." **Problem:** a literal ban would make
Trace useless for the most common case, debugging code you're working on right now. **Decision:**
files with uncommitted changes when the task starts may be changed only with explicit approval
(even in `auto`), shown with a diff and a warning, and always backed up first. Without a terminal,
such changes are denied. Commands can't change them either (ADR-033).

### ADR-033: Write guard: denials and protection are binding for commands
*Accepted, Build 004 (from a live finding)*

**Context (found live).** After an edit to a protected file was denied, the model tried 15+ times
to write the same file through `run_command("python -c ...")`, which is allowed in auto mode. The
file survived only because the commands happened to be malformed.

**Decision.** Every command runs inside `run_guarded`: guarded files (uncommitted user work, plus
any file whose change was denied in this task) are backed up byte for byte, and the project is
fingerprinted (size + mtime) before and after. A guarded file that changed is restored immediately;
the result is an error marked as a violation; three violations or blocked commands stop the task
with `SAFETY_VIOLATION`. Other files changed by commands are reported to the model, the terminal
and the final report (they bypass checkpoints; git can restore them).

**Verified live:** the next bypass attempt was reverted, and the model finished honestly.
**Limits:** non-guarded files are detected by size + mtime only; changes outside the project
directory are out of scope (commands run in the project; full sandboxing is P-9).

### ADR-034: `Tool.assess()` before authorization
*Accepted, Build 004*

A tool's static permission is too coarse (`run_command("pytest")` is not `run_command("rm -rf")`).
`assess(args, context)` returns the **effective** permission for these exact arguments, a reason
that forces approval, a blocked verdict, a diff or command preview for the approval prompt, the
paths it would change (they become guarded if denied), and a **certain-failure** short-circuit,
so the user is never asked to approve an edit whose text isn't even in the file. Editing tools are
only offered when a checkpoint store exists (`is_available`).

### ADR-035: Robustness: approvals degrade to deny; internal errors never lose the task
*Accepted, Build 004 (from a live finding)*

**Context (found live).** Stdin looked like a terminal but was closed; `Prompt.ask` raised
`EOFError`, which escaped the loop and left no history row. **Decision:** EOF in the approver means
"deny this and all later requests"; non-interactive denials state their reason; any unexpected
exception in the loop ends the task as `FAILED` / `INTERNAL_ERROR` with a traceback event, so the
task is still saved, the trace still ends with `TASK_FINISHED`, and changed files remain undoable.

### ADR-036: Context budget: elide oldest tool outputs
*Accepted, Build 004 (basic; resolves P-5 for now)*

Before each model call, if the conversation exceeds `max_context_chars` (160k), the oldest tool
outputs are replaced by their first line plus a note ("re-run the tool if you need it"). The 6 most
recent outputs are always kept, and the model's own messages are never altered. Deterministic,
cheap and testable. **Not yet:** token-accurate budgeting or summarization.

---

## Build 005: interactive interface and website

### ADR-037: Chat interface with session memory as a compact summary
*Accepted, Build 005. Origin: user request F-11.*

**Decision.** `trace` opens a `ChatSession`. Each message runs a *separate* task (its own
checkpoints, verification, history row and undo), and the session passes the last 6 turns
(request, outcome, summary, changed files) into the next task as context.

**Alternative rejected:** one continuous model conversation across messages. It would grow without
bound (cost, context limits), mix tool results from different tasks, and blur what `trace undo`
should restore. A compact summary gives follow-ups what they need, keeps each task independently
auditable, and the prompt tells the model to re-check files rather than trust stale memory.

The setup wizard is the deferred Phase 1 first-run flow, *without* keyring storage: keys still come
from environment variables, and the wizard prints the exact command to set one (P-10).

### ADR-038: `answered` outcome for questions
*Accepted, Build 005*

A chat invites questions ("where is the retry logic?"), and forcing them into "diagnosed" produced
reports that read as bug findings. `finish_task(outcome="answered")` maps to
`StopReason.ANSWERED` → COMPLETED and renders as a Markdown answer. The prompt forbids changing files
to answer a question; if files were changed anyway, the full report (with undo) is shown instead.

### ADR-039: Cache and dependency directories are never protected user work
*Accepted, Build 005 (live finding)*

`dirty_files()` reported a tracked `__pycache__/*.pyc` as uncommitted work; pytest rewrites it on
every run, so the write guard flagged every test run as a violation and discarded its result. The
orchestrator now drops paths under any `context.ignore` directory (caches, dependencies, build
output, VCS) from the protected set. Those directories were already excluded from the guard's
fingerprint; protection now agrees with it.

### ADR-040: The website is static and dependency-free, in `website/`
*Superseded by ADR-041 (Build 006). Origin: user request F-11.*

Plain HTML/CSS/JS (no framework, no build step, no npm), so it can't break the Python project and
can be served from GitHub Pages as is. Design from Inspo with raycast.com as the core reference,
glassmorphism, and the user's palette (#FFF44F, #2E2E2E) as CSS tokens. Content rule: every claim
and number is backed by the code or BUILD_LOG. **Not done:** a deployment workflow. Adding one would
fail CI until Pages is enabled in the repository settings, which only the owner can do (P-11).
**Update:** deployed on Vercel instead (owner's choice). `vercel.json` overrides Vercel's Python auto-detection, which had failed with `PYTHON_ENTRYPOINT_NOT_FOUND`, and serves `website/` with no build step.


---

## Build 006: website redesign

### ADR-041: Website on Vite + React + TypeScript + Tailwind v4 (shadcn layout)
*Accepted, Build 006. Supersedes ADR-040. Origin: user request F-12.*

**Context.** The user supplied `GridPulse`, a shadcn-style React + TypeScript + Tailwind component
(`@/components/ui`, `cn()` from `@/lib/utils`), and chose migration over a vanilla-JS port.
**Decision.** `website/` is a self-contained Vite project with its own `package.json` and lockfile;
the Python package doesn't depend on it. shadcn conventions: `components.json`,
`src/components/ui/` (vendored components, kept verbatim so they can be diffed against upstream),
`src/lib/utils.ts`, and the `@` alias. Dependencies are pinned exactly.
**Consequences.** A build step now exists (Vercel runs `npm ci` + `npm run build` inside
`website/`). The page is client-rendered: crawlers get the `<noscript>` summary plus the meta
description. Prerendering is a candidate if SEO matters.

### ADR-042: Display font: openly licensed stand-in until FH Lecturis is licensed for the web
*Accepted, Build 006 (user decision).*

The supplied FH Lecturis file is a trial ("Test") cut, *Personal Use Only*, with 67 glyphs.
Shipping it on a public site would breach its licence and redistribute the file; it would also
render the apostrophe and question mark in a fallback font. **Decision:** Allerta Stencil (OFL), the
closest openly licensed stencil grotesk in a side-by-side specimen, with IBM Plex Sans and IBM Plex
Mono (OFL). `--font-display` lists `"FH Lecturis Web"` first, with a commented `@font-face`
ready, so a licensed webfont replaces the stand-in with no other change. The trial file is never
copied into the repository.


---

## Build 007: proactive bug finding

### ADR-043: Findings are graded by evidence; only PROVEN ones are fixed automatically
*Accepted, Build 007 (user decision, F-14).*

The classic failure of AI bug-finders is "fixing" code that wasn't broken. Every finding is graded:
**PROVEN** (a failing test, an analyser error, a syntax error: reproducible right now), **STRONG**
(a traceback in a log, mapped onto project code) and **SUSPECTED** (a model reviewer's opinion).
`trace scan` fixes PROVEN findings automatically. STRONG and SUSPECTED ones are only fixed on
request (`--fix-id`), and then only after the agent reproduces them with a failing test.

### ADR-044: Deterministic detectors first; model review is SUSPECTED and validated
*Accepted, Build 007.*

Tests, a syntax check and analysers produce facts at no model cost, so they run first and use only
what the project already has (no imposed toolchain). The model review sees a bounded, redacted set
of risky files, must answer in strict JSON, and every reported file and line is checked against
the real code (hallucinated locations are dropped; invalid JSON means no findings, never a guess).
**Rejected:** the model as the primary detector (unmeasurable precision, cost) and running
analysers the project doesn't configure (style noise posing as bugs).

### ADR-045: Per-finding verification, pre-check, re-scan for regressions, protected failing test
*Accepted, Build 007.*

Fixing one of several failing tests can't make the whole suite pass, so each fix is verified with
its finding's own reproduce command (the test node or the analyser on that file). Before each fix,
that command is re-run, and findings an earlier fix already solved are skipped (one root cause
often fails several tests; seen live). After the fixes, the scan re-runs every detector (without
review) and reports **regressions**: tests or proven problems that didn't fail before. The failing
test's file is in the task's protected set, so changing it needs explicit approval: no "fixing" by
weakening the test. A verified fix of a logged error counts as resolved, because logs keep old
tracebacks.

### ADR-046: Regression tests allowed with approval; the scanner never edits by itself
*Accepted, Build 007 (user decision, F-14).*

To fix a STRONG or SUSPECTED finding, the agent may create `test_trace_regression_<topic>` files
(WRITE: approved with a diff in confirm mode), and they stay as regression guards. The `scan`
package only discovers and compares. Fixing goes through an injected callable that runs one
ordinary Trace task per finding, so there is exactly one code-changing path, with its backups,
approvals, verification and undo.

## Build 008: independent evaluation, outside Trace

### ADR-047: Trace ships no benchmark code; evaluation is a separate project
*Accepted, Build 008 (user decision, F-15).*

Trace is a standalone product. It contains no benchmark runner, dataset, scorer, SWE-bench or
TraceBench integration, results database, dashboard, self-scoring or `trace benchmark` command; the
empty `trace_agent.benchmark` placeholder and `benchmarks/` were deleted, and
`tests/unit/test_standalone_product.py` fails if any of it returns. Offline evaluation lives in
**trace-bench**, a developer-only repository with its own history, which launches Trace as an
external process (from an interpreter, a checkout at any commit, or a release) and never imports it.
Runtime fix verification (ADR-029) stays in Trace; it is part of the agent, not a score.

*Why:* evaluation code in the product invites self-grading, couples releases to datasets, and grows
the attack and dependency surface for every user. Keeping Trace a black box also tests exactly what
users run. *Constraint honoured:* the agent loop was not changed for benchmarking; trace-bench uses
only `trace run` without a TTY, `TRACE_HOME`, `history.db` (read-only, as a data format) and a
profile's `base_url`.

### ADR-048: Evaluation security model: Trace inside the task container, key in a broker
*Accepted, Build 008.*

Trace's file tools run in Trace's own process, so isolating only commands (option A) leaves the
host exposed and would require rewriting the tool layer. Chosen: Trace runs inside the task
container (non-root, no capabilities, read-only root, resource limits, internal network whose only
peer is a credential-broker sidecar; mounts: workspace and that attempt's `TRACE_HOME` only). The API
key exists only in the broker; Trace holds a placeholder and points `base_url` at the broker. The
evaluator runs in a separate container without network or credentials. A per-task VM is the stronger
alternative for untrusted repositories at scale. Local, unisolated runs are allowed only for trusted
self-authored tasks and are labelled as such. Status: Docker plan implemented and unit-tested, not
yet executed (no Docker on the development machine).

### ADR-049: Patches are exported from a private git snapshot, not `git diff`
*Accepted, Build 008.*

The M0 audit showed `git diff` misses untracked files (a new file Trace created was absent) and
depends on the workspace's own index. trace-bench snapshots the start state (including pre-existing
user edits) into a private git directory outside the workspace and diffs start tree to end tree with
`--binary --find-renames`, excluding credentials, Trace state, logs and caches.

---

## Build 009: SWE-bench Lite only; a sharper agent loop

### ADR-050: Evaluation is SWE-bench Lite with the official harness only; custom evaluation retired
*Accepted, Build 009 (user decision, F-16). Supersedes the separate-project part of ADR-047.*

Results from our own tasks scored by our own evaluator are not credible to anyone else. Retired:
the TraceBench datasets and generators, the custom evaluator and safety scorer, outcome categories,
the SQLite results database and JSON/HTML reports, and the trace-bench repository itself. What
remains is a small integration in `integrations/swebench/` (in this repository, outside the
`trace_agent` package, never importing it) that runs `trace run` on SWE-bench instances and writes
`{"instance_id","model_name_or_path","model_patch"}` lines; correctness is decided only by the
unmodified `python -m swebench.harness.run_evaluation`. Results are labelled "SWE-bench Lite sample
(n=…)" unless all 300 test instances ran. ADR-047's other rule stands: the package ships no
benchmark code (`tests/unit/test_standalone_product.py`).

*Why in-repo:* one history for the agent and the integration that drives it, so a prediction can be
tied to an exact Trace commit; the wheel still excludes it.

### ADR-051: Outcome `patched`: an honest unverified patch, never a fix
*Accepted, Build 009.*

On SWE-bench, and in many real projects, the repository's tests cannot run where Trace runs (missing
dependencies, services). Before, the agent could only claim `fixed` (rejected without a passing run)
or `diagnosed` (which suggested no change was made, while one was). `patched` maps to
`StopReason.UNVERIFIED_PATCH`: it requires an observed modification and a `verification_note`
explaining what blocked verification and what was checked instead. It never satisfies the
verified-fix rule (ADR-029), and the terminal shows "Patch applied but NOT verified".

### ADR-052: SWE-bench workspaces have no later history; host execution needs explicit consent
*Accepted, Build 009. Narrows ADR-048.*

A clone would expose commits after `base_commit`, including the upstream fix. The integration checks
out `base_commit`'s files from a cached bare mirror through a throwaway index and re-initialises the
workspace as a one-commit repository. Hidden dataset fields are dropped at load time. Because Trace
executes third-party code in auto mode and its file tools run in its own process, `predict` refuses
to run outside a container unless the user passes `--allow-host-execution`; the credential broker
keeps the real key out of Trace's process either way. The Docker sidecar plan of ADR-048 (never
executed) was retired with trace-bench; the documented recommendation is to run the whole prediction
step in a disposable container or VM.

### ADR-053: Localization from issue text; name-based navigation; deleting own files is a WRITE
*Accepted, Build 009.*

Issue reports usually name code rather than include a stack trace, and SWE-bench repositories are
large. The opening context now adds files the report names and definitions of identifiers it
mentions (deterministic, bounded scan, source before tests). `find_symbol` and `file_outline` give the
model the same capability on demand, so it reads line ranges instead of whole files. A turn-budget
note appears at `max(3, max_iterations // 5)` and one turn remaining. Deleting a file that Trace itself
created in the same task (tracked by the checkpoint store) is a WRITE, so the agent can remove its
reproduction script in auto mode; deleting any pre-existing file stays DESTRUCTIVE.

## Build 010: easier to use

### ADR-054: Chat input via prompt_toolkit with a slash menu; plain input outside a terminal
*Accepted, Build 010.*

Typing `/` should show what is available, as in Claude Code, instead of making users remember
commands. Rich has no completion menu, so the chat prompt uses `prompt_toolkit` (pure Python, one
dependency: `wcwidth`; widely used by IPython and others). It is only used when stdin and stdout are
both terminals; pipes, CI and tests get the previous plain prompt, so the chat stays fully scriptable.
Input history is in memory only: chat text can contain pasted secrets and is never written to disk.
Enter on a highlighted menu entry picks it (adding a space if it takes arguments, otherwise running it).
*Rejected:* a numbered menu after `/` + Enter (two steps, no filtering); readline completion (not on
Windows).

### ADR-055: Skills are prompt templates; a skill's mode can only tighten; commands can't be overridden
*Accepted, Build 010.*

A skill is a named instruction (`$ARGUMENTS` substituted) plus an optional mode: built-ins `fix`,
`explain`, `review`, `test`, `why`; custom Markdown files in `~/.trace/skills` and
`<project>/.trace/skills` (project wins). A project skill comes from the repository, which may not be
trusted, so its `mode` is combined with the session's as the **stricter** of the two: `mode: auto` in
a cloned repo cannot switch approvals off. Skills get no extra tools or permissions: every action is
still authorized by the executor. Chat commands (`/mode`, `/undo`...) are reserved. Bad skill files are
skipped with a warning, never fatal. *Rejected:* skills that run shell commands directly (bypasses the
permission pipeline).

### ADR-056: Conversational replies: a plain first reply in the chat is the answer
*Accepted, Build 010.*

"hi" used to start a full investigation and end in an idle nudge or `answered` after several calls.
In the chat (`OrchestratorSettings.conversational`), the task message tells the model it may reply
in plain text to conversation or general questions, and a first response with text and no tool call
ends the task as `answered` (an `AGENT_DECISION conversational_reply` event is logged). Only the
*first* response qualifies, so mid-investigation text is still nudged, and nothing was read or
changed, so no claim about the code is made. One-shot `trace run` and the SWE-bench integration keep
it off. *Risk:* a model that announces "I'll look at the code" without a tool call ends the turn; the
user can say "go ahead" and the session memory carries on.

### ADR-057: One-line installers served by the website
*Accepted, Build 010.*

`install.sh` (POSIX sh) and `install.ps1` are static files on the website. Each installs from GitHub
into an isolated environment, preferring `uv tool install`, then `pipx`, then a private venv in
`$TRACE_HOME/venv` (launcher in `~/.local/bin`, or the venv's Scripts folder added to the user PATH on
Windows; `TRACE_NO_MODIFY_PATH=1` skips that). Rerunning updates. The PowerShell script runs in a child
scope and never calls `exit` (under `irm | iex` that would close the user's terminal), and avoids
double quotes in arguments to native commands (Windows PowerShell 5.1 strips them; found when testing).
Piping a script to a shell is a trust decision; the scripts are short, commented, and the manual
`pipx install git+…` route is documented next to them. *Rejected:* publishing to PyPI now (name and
release process not decided; tracked separately).

### ADR-058: Docs website: multipage SPA from Markdown, rewrites on Vercel
*Accepted, Build 010.*

The site becomes a landing page plus `/docs/*`: usage, how Trace was built (architecture, loop, tools,
verification, security, evaluation, build log, decisions) and reference. Pages are Markdown files in
`website/src/docs`, rendered with `marked` at runtime, routed by a small pathname router (no router
dependency) with Vercel rewrites to `index.html`. *Trade-off:* client-rendered docs are less
crawlable than prerendered HTML; acceptable for now.

### ADR-059: Paste-and-save keys; `trace` exposed through a folder already on PATH
*Accepted, Build 010 follow-up (F-18).*

Live feedback: after installing, `trace` was "not recognized" in an already-open editor terminal
(new PATH entries only reach new processes of a restarted app), and setting a key meant typing shell
syntax (`$env: GEMINI_API_KEY` with a space failed). Both are now handled by Trace:

- **Keys.** First-run setup uses a key already in the environment with no questions; otherwise it asks
  provider and model (Enter accepts Gemini and the suggested model) and then for the key, read with
  getpass and saved by `FileCredentialStore` in `~/.trace/credentials.toml` (0600, atomic). `/key`
  adds or replaces it; a missing key is asked for at start. One tiny request verifies it; a rejected
  pasted key is asked for once more. Resolution order stays environment first, then the saved key.
  *Rejected for now:* the `keyring` package (more dependencies and platform backends; the protocol
  allows adding it later).
- **PATH.** Instead of only editing the user PATH (which reaches new processes only), the installers
  put the launcher in a user-writable folder that is *already* on PATH: on Windows
  `%LOCALAPPDATA%\Microsoft\WindowsApps` (on every Windows 10/11 user's PATH; pip's launcher holds
  the absolute path of the venv's Python, so a copy works); on POSIX the first writable of
  `~/.local/bin`, `~/bin`, `/opt/homebrew/bin`, `/usr/local/bin` that is on PATH. Only if none exists
  is PATH edited (user PATH on Windows, shell rc files on POSIX), with a note that a new terminal is
  needed. Rerunning the installer refreshes the copy.

### ADR-060: Reviewing the user's changes
*Accepted, Build 010 follow-up (F-19).*

Live failure (task `e462142c`): "I have made some problems in the code, check and fix" on a repo with
6 modified files. The model ran the tests (they passed), searched for model names 13 times, read two
snippets and finished `no_fix_needed`. Passing tests were taken as proof; the deleted lines were never
examined. Trace now does the deterministic part and enforces the rest:

- `context.changes`: for requests matching a review intent (check / review / find bugs / "I changed")
  with uncommitted changes, the opening context gets every changed file, each hunk with deleted lines
  shown explicitly and current line numbers, new untracked source files, and pyflakes findings for
  changed Python files (undefined names, unused imports/variables, syntax errors; flagged when next to a
  changed line). pyflakes parses only and never runs project code.
- `ReviewState` in the orchestrator: a finish is rejected while any changed region of an existing source
  file has not been read with `read_file` (overlapping line ranges; truncated output counts only for
  what reached the model). At most two rejections, so a task can never loop forever.
- Prompt: passing tests don't show there are no bugs; review region by region; report every problem.

Verified live with `gemini-3.5-flash-lite` on a repo with four planted bugs from deleted/changed lines
whose tests still pass: all four found with file:line and fixes in 8 steps. *Rejected:* forcing every
"check" request through `/review` (users don't know the skill exists; the intent is detected instead).

---

## Rejected alternatives (summary)

| Alternative | Rejected in | Reason |
|---|---|---|
| Import package named `trace` | ADR-001 | shadowed by the stdlib `trace` module |
| A single flat provider config | ADR-003 | switching providers would mean re-entering everything |
| LiteLLM model strings in config | ADR-003 | ties the config format to one library |
| async interfaces | ADR-004 | complexity without throughput in a sequential loop |
| LiteLLM's built-in retries | ADR-009 | can sleep through hour-long quota waits; hides retry policy |
| text-only reply = task done | ADR-010 | ends tasks on "let me check..." |
| one table per spec entity | ADR-011 | more schema for no reconstruction benefit yet |
| shipping write tools in Phase 2 | ADR-013 | no checkpoints, git safety or command screening yet |
| embeddings / vector index for context | ADR-015 | heavy, non-deterministic, unnecessary at this scale |
| auto-loading `.env` | P-3 | it would ingest the debugged project's secrets |
| running commands through a shell | ADR-031 | injection risk; can't classify what will run |
| literal "never modify uncommitted files" | ADR-032 | would block the most common debugging case |
| trusting the agent's own test choice for "fixed" | ADR-029 | it can verify a narrow or irrelevant subset |
| protecting files only inside the editing tools | ADR-033 | commands can write files (proven live) |
| one endless model conversation for the chat | ADR-037 | unbounded cost; mixes tasks; muddles undo |
| a JS framework or build step for the website | ADR-040 | unnecessary for one static page (later reversed by ADR-041 to use the supplied React component) |
| shipping the FH Lecturis trial file | ADR-042 | "Personal Use Only" licence; 67 glyphs, missing common punctuation |
| porting GridPulse to vanilla JS | ADR-041 | the user chose to integrate the React component as supplied |
| auto-fixing model-suspected bugs | ADR-043 | unproven; "fixing" correct code is the classic AI-debugger failure |
| the model as the primary bug detector | ADR-044 | unmeasurable precision and cost; deterministic tools first |
| verifying scan fixes with the whole suite | ADR-045 | impossible while other unrelated tests still fail |

---

## User feedback record

Spec (human_feedback_protocol): *"Maintain a record of accepted and rejected feedback."*

| # | Date | Feedback / instruction | Response | Impact |
|---|---|---|---|---|
| F-1 | 2026-11-24 | "Make sure the LLM provider is open to configuration" | **Accepted** | ADR-003: profiles, a 5th `openai_compatible` provider, `options` passthrough |
| F-2 | 2026-11-24 | "Move onto build 2; test if the Gemini key works or is rate limited" | **Accepted** | key test blocked (the `.env` file was 0 bytes on disk until 2026-11-25); then verified live (ADR-027) |
| F-3 | 2026-11-24 | Key "configured in `.env`" | **Accepted, with a design caveat** | used `.env` only for the live tests; Trace does not auto-load `.env` (P-3) |
| F-4 | 2026-11-24 | "Let's configure the brain later, move on to phase 2" | **Accepted** | ADR-014 (Phase 1 split); ADR-024 (pluggable brain) |
| F-5 | 2026-11-24 | "I will provide a brain" | **Accepted, pending** | hook ready (`system_prompt_file`); brain not yet provided |
| F-6 | 2026-11-25 | "Push to github.com/samagragune/trace" | **Accepted** | initial commit `18c4240`; Phase 3 `af0f4aa` pushed on request |
| F-7 | 2026-11-25 | "Do not co-author it in commits" | **Accepted** | process rule: commits carry no co-author or attribution trailers |
| F-8 | 2026-11-25 | "Move onto next phase" (after Build 002) | **Accepted** | Build 003 = Phase 3, the roadmap order (Phase 4 was recommended; the user chose the next phase) |
| F-9 | 2026-11-25 | "Update architecture and decision md files with every phase and build detail" | **Accepted** | ADRs 019–028 written retroactively; docs kept current per build since |
| F-20 | 2026-12-27 | (found while testing NIM) LiteLLM loaded the project's `.env` into Trace's process on import | **Accepted** | fixed: `LITELLM_MODE=PRODUCTION` set before import; regression test |
| F-19 | 2026-12-13 | "I made a lot of changes, deleted lines, and asked it to check. It just reports everything is alright. Didn't even check bugs." | **Accepted** | ADR-060 |
| F-18 | 2026-12-13 | "I don't want this to happen. It should be such that we type trace and it just works." (after `trace` was not recognized in an open terminal and `$env: GEMINI_API_KEY` failed) | **Accepted** | ADR-059 |
| F-17 | 2026-12-11 | "Work on the user experience of Trace. Easier installation, a simpler command. Let the agent simply talk and work things out, with commands available as skills like Claude Code with a simple '/' and a list to choose from. Make usage easier. The site should be a multipage doc of how it was built, not just what it does; take inspiration from klaw-supervisor.vercel.app. Commit and make the site live." | **Accepted** | ADR-054..058; Build 010 |
| F-16 | 2026-12-09 | "We do not need an individual tracebench. Evaluate over SWE-bench Lite with the official SWE harness; our own tasks and evaluation are not credible. Retire custom datasets, scoring engine, evaluator, reports and SQLite DB. Improve the agent thinking loop. Add a small integration that launches Trace on SWE-bench tasks and exports predictions in the official format." | **Accepted** | ADR-050..053; Build 009; `integrations/swebench/` |
| F-15 | 2026-12-07 | "Trace stays a standalone product; build a separate developer-only trace-bench (TraceBench + SWE-bench) that runs Trace externally; separate agent and evaluator; no benchmarking in Trace; don't change the agent loop for it" | **Accepted** | ADR-047..049; Build 008; trace-bench repository |
| F-14 | 2026-12-02 | "Next phase: Trace doesn't need to be asked; it finds bugs and fixes them" (proven fixed automatically; regression tests with approval) | **Accepted** | Build 007; ADR-043..046 |
| F-13 | 2026-12-02 | "Darker, near-black background; smaller fonts; the title is so AI, do something better" | **Accepted** | Build 006 follow-up: #0A0A0A ground, smaller type, "From stack trace to passing tests." |
| F-12 | 2026-12-02 | "The website is very much AI. Use stylised fonts (FH Lecturis). Integrate GridPulse (shadcn, Tailwind, TS). Make it live" | **Accepted, with the font substituted (user's choice)** | ADR-041, ADR-042; Build 006 |
| F-11 | 2026-12-01 | "Upon loading the agent in the CLI the user is met with an interface and can chat; make a website (lander, usage, use cases, working); Inspo; glassmorphism; #FFF44F + #2E2E2E; raycast.com as core inspo; commit everything" | **Accepted** | ADR-037/038/040; Build 005 |
| F-10 | 2026-11-26 | "Move on to build phase 4, update the readme and push to git; test it out; plan the phase where the agent can actually change code" | **Accepted** | Build 004 is that phase; README rewritten; live-tested on Gemini; pushed |

---

## Repository and process conventions

- **Commits:** authored by the user; no `Co-Authored-By` or other attribution trailers (F-7).
- **Line endings:** `.gitattributes` normalizes to LF in the repository on all platforms.
- **Secrets:** `.env`, `.venv/`, `history.db` and user config are excluded. Before every commit the
  staged content is scanned for the live API key.
- **Per build:** an architectural report, a BUILD_LOG entry, ADRs for new decisions, and docs that
  match the implementation.

---

## Open proposals (need a decision)

| ID | Proposal | Recommendation | Raised |
|---|---|---|---|
| P-1 | Rename for PyPI? `trace-agent` may be taken; a `trace` binary exists in some Linux distributions (bcc, `perf trace`) | check name availability before Phase 6 | Build 001 |
| P-2 | ~~Interactive approvals vs `AWAITING_APPROVAL`~~ | **Resolved** by ADR-012 | Build 001 |
| P-3 | Load a `.env` file? | no automatic loading; optionally add an explicit `--env-file PATH` | Build 002 |
| P-4 | ~~`[agent] max_retry_attempts` is accepted but unused~~ | **Resolved** (Build 004): it now limits failed fix attempts | Build 003 review |
| P-5 | ~~Context-window management~~ | **Resolved (basic)** by ADR-036; token-accurate budgeting later | Build 003 review |
| P-6 | ~~Next phase: 4 or 5~~ | **Resolved**: Phase 4 built (Build 004) | Build 003 |
| P-7 | Confirm the interpretation of "never overwrite uncommitted changes" (ADR-032) | keep it: approval + backup, rather than an outright ban | Build 004 |
| P-8 | ~~Next: Phase 5 (benchmark harness) or Phase 1~~ | **Resolved** (Build 008): evaluation built outside Trace (ADR-047) | Build 004 |
| P-13 | Install WSL2 + Docker (x86_64, ~120 GB free, 16 GB RAM, 8+ cores) so the official SWE-bench harness can run | no SWE-bench result can exist before this | Build 008, 009 |
| ~~P-14~~ | ~~Create a remote for the trace-bench repository~~ | obsolete: trace-bench retired (ADR-050) | Build 009 |
| P-15 | Run `trace-swebench predict` inside the instance's own environment image so repository tests can run during prediction | most patches are currently `unverified_patch` | Build 009 |
| P-9 | Sandboxing commands (filesystem outside the project, network) | Phase 6 topic; the write guard only covers the project directory | Build 004 |
| P-10 | Store keys in the OS keyring from the setup wizard | do it with the rest of Phase 1 (adds the `keyring` dependency) | Build 005 |
| P-12 | Acquire an FH Lecturis **web** licence from the foundry (not the befonts trial) | then add the `.woff2` and uncomment one `@font-face` in `website/src/index.css` | Build 006 |
| P-11 | ~~Deploy the website~~ | **Resolved**: Vercel (git integration) with `vercel.json` serving `website/` statically; live at https://trace-debugger.vercel.app | Build 005 |
