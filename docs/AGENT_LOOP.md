# Agent loop: Observe → Reason → Act → Verify

**Status: implemented in Build 002** (`agent/orchestrator.py`, `agent/executor.py`,
`agent/observation.py`). With only read-only tools available, the best possible outcome today is a
*diagnosis*; fixes come with the write tools in Phase 4.

## Observe first: the opening context (Build 003)

Before the first model call, `context.selection.build_task_context` adds to the task message:
- a project overview,
- stack traces parsed from the user's report, mapped to project files,
- code around the innermost project frames,
- the project locations of quoted error text.

It is bounded (ADR-015), recorded as a CONTEXT_COLLECTED event, and can be turned off with
`OrchestratorSettings(collect_context=False)`.

## Hypotheses (Build 003)

`record_hypothesis` creates hypothesis #N or updates it (`id`) to supported or rejected with
evidence. Each transition is stored (`proposed@1`, `proposed->rejected@4`) and shown in the terminal,
the history and the final report.

## Changing code and verifying (Build 004)

Workspace prepared per task: a git snapshot of the user's uncommitted files, a checkpoint store,
and the project's test command (detected, or `[agent] test_command` / `--test-command`).

```
run_tests  (reproduce: failure recorded as a verification with passed=False)
   -> read / search / hypothesize
   -> edit_file | apply_patch   (assess -> approve with diff -> backup -> write -> verify write)
   -> run_tests  (pass/fail recorded after the modification)
   -> finish_task(fixed)
        -> Trace runs the test command ITSELF (independent verification)
        -> accepted only if the latest post-change verification passed
```

Limits that apply to this phase:
- **failed fix attempts:** more than `max_retry_attempts` failed post-change verifications stops the
  task (NO_PROGRESS), with a warning to the model before the last attempt;
- **safety:** 3 blocked commands or write-guard violations stop the task (SAFETY_VIOLATION);
- **context budget:** the oldest tool outputs are elided above 160k characters (ADR-036).

## Ending a task: the `finish_task` tool

The model ends a task only by calling the built-in `finish_task` tool, with `outcome`, `summary`,
`root_cause`, `evidence[]`, `recommended_fix` and `confidence`. The orchestrator checks the claim
before accepting it:

| outcome | accepted when | StopReason |
|---|---|---|
| `fixed` | a successful modification, then Trace's own test run passes (`is_fix_verified()`); otherwise rejected with the reason | VERIFIED_FIX |
| `diagnosed` | always (reported as "diagnosis only") | DIAGNOSED |
| `no_fix_needed` | always | NO_FIX_NEEDED |
| `insufficient_information` | always | INSUFFICIENT_INFORMATION |

`finish_task` sent in the same response as other tool calls is rejected, because the model hasn't
seen those calls' results yet. Every call still receives a tool result, as providers require.

## No-progress detection (implemented)
- **The same tool call (same name and arguments) repeated:** on the 3rd call a warning is appended
  to the result; on the 4th the task stops with NO_PROGRESS.
- **A response with no tool call:** the model is nudged ("continue or call finish_task"). After
  2 nudges, the 3rd text-only reply stops the task with NO_PROGRESS, and that text becomes the summary.

## The brain is pluggable
The system prompt lives in `agent/prompts.py` (`DEFAULT_SYSTEM_PROMPT`). Set
`[agent] system_prompt_file = "path/to/brain.md"` to replace it. The loop's guarantees
(authorization, the verification rule, limits) are enforced in code and don't depend on the prompt.

## One iteration

```
            ┌─────────────────────────────────────────────────────────────┐
            ▼                                                             │
 task.begin_iteration()            (raises at max_iterations)             │
            │                                                             │
 provider.complete(messages + registry.definitions(ctx))                  │
            │                                                             │
   no tool calls? ──► model wants to finish ──► task.finish(reason, summary)
            │               (VERIFIED_FIX is refused unless verified)     │
            ▼                                                             │
 for each ToolCall:                                                       │
   rec = task.record_action(call, permission)        stage = REQUESTED    │
   parsed = registry.parse_call(call)   ── ToolInputError ─► report to model
   decision = safety.decide(mode, tool.permission)                        │
     DENY ─► stage = DENIED, report "denied" to model                     │
     ASK  ─► prompt user (or finish APPROVAL_PENDING)                     │
     ALLOW─► stage = AUTHORIZED                                           │
   result = tool.run(args, ctx).truncated_to(ctx.max_output_chars)        │
   stage = EXECUTED (result.ok) or FAILED                                 │
   append Message.tool_result(call.id, render(result))                    │
   if the tool was a test run: task.add_verification(...)                 │
            └─────────────────────────────────────────────────────────────┘
```

Every step emits an `ExecutionEvent` to the configured `EventSink`.

## Why it is agentic and not scripted

The orchestrator contains **no debugging sequence**. It only:
1. asks the model what to do,
2. checks and executes what the model asked for, and
3. reports what *actually* happened.

The order of investigation, editing and testing comes entirely from model decisions that react to
observed results. Phase 2's acceptance test uses `ScriptedProvider` with a callable step that reads
the previous tool result from the request. That proves the loop forwards real observations.

## Requested ≠ executed ≠ verified

| Concept | Where it is recorded |
|---|---|
| Model *requested* an action | `ActionRecord.stage = REQUESTED` |
| Safety *authorized* or *denied* it | `AUTHORIZED` / `DENIED`, plus `decision` |
| It *ran* (and how it went) | `EXECUTED` / `FAILED`, plus the actual `ToolResult` |
| The fix was *verified* | `VerificationResult` recorded after the last modification |

Illegal transitions (for example, executing without authorization) raise `TaskStateError`.

## Runtime verification is not a benchmark score

The completion rule below is *runtime* verification: Trace runs the project's own tests after its
change before it may report a fix. It is evidence for the user, not a measurement of Trace. Trace is
evaluated on SWE-bench Lite by the official harness, outside Trace (`BENCHMARKS.md`). The loop has no
knowledge of it.

## Build 009 loop improvements

* **Localization from issue text.** Most real reports name code instead of pasting a stack trace.
  The opening context adds the project files the report names and the definitions of identifiers it
  mentions (backticked code, dotted names, `name()` calls, CamelCase, snake_case), source before tests
  (`context/symbols.py`). `find_symbol` and `file_outline` let the model keep navigating by name.
* **Reproduce, fix the root cause, clean up.** The default prompt asks for a reproduction script
  when no failing test exists, fixes across sibling code paths, forbids editing existing tests, asks
  for narrowed test runs, and has the agent delete its scratch files (allowed in auto mode because
  deleting a file Trace itself created is a WRITE).
* **Honest unverified patches.** Outcome `patched` -> `UNVERIFIED_PATCH`: requires a modification and a
  `verification_note`; it never satisfies the verified-fix rule below. When `fixed` is rejected for
  lack of a passing run, the rejection points at `patched`.
* **Turn budget.** At `max(3, max_iterations // 5)` turns left and at the last turn, Trace appends a
  note to the latest tool result (and records `budget_warning`), so long investigations end with a
  report instead of an iteration-limit stop with a half-made change.

## Completion rule (implemented)

`AgentTask.finish(StopReason.VERIFIED_FIX, ...)` succeeds only if:
- at least one WRITE or DESTRUCTIVE action executed successfully, **and**
- the most recent verification recorded after the last such action passed.

So "I fixed it" from the model, a passing test *before* the edit, or a later failing regression
check cannot produce a "completed" task.

## Loop controls (configured in `[agent]`)

| Control | Default | Status |
|---|---|---|
| `max_iterations` | 30 | ✅ enforced by `AgentTask.begin_iteration` |
| provider retries | profile `max_retries` = 3 | ✅ in the adapter: backoff 1s, 2s, 4s..., or the server's retry delay; never waits more than 60s |
| `command_timeout_seconds` | 60 | passed to `ToolContext`; enforced by the subprocess tools in Phase 4 |
| repeated-call / no-progress detection | warn at 3, stop at 4 | ✅ |
| Ctrl-C | n/a | ✅ sets `cancel_event`, finishes USER_INTERRUPTED |

## Stop reasons → task status

| StopReason | TaskStatus |
|---|---|
| VERIFIED_FIX, NO_FIX_NEEDED, DIAGNOSED | COMPLETED |
| ITERATION_LIMIT, NO_PROGRESS, INSUFFICIENT_INFORMATION | STOPPED |
| SAFETY_VIOLATION, PROVIDER_UNAVAILABLE, INTERNAL_ERROR | FAILED |
| USER_INTERRUPTED | CANCELLED |
| APPROVAL_PENDING | AWAITING_APPROVAL (resumable) |
