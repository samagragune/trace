## Observe, reason, act, verify

Trace's loop is short: ask the model what to do, check and execute what it asked for, report what actually happened, repeat. The orchestrator contains **no debugging sequence**. The order of investigating, editing and testing comes entirely from the model's decisions, reacting to real results.

That is a testable claim. The acceptance test for the loop uses a scripted model whose second tool call is computed from the first call's real search output, and whose third call quotes a line from the second call's real file content. If the loop didn't forward real observations, the test would fail.

## Observe first: the opening context

Before the first model call, Trace builds a bounded briefing and appends it to the task:

- a project overview: languages, package managers, frameworks, test command, git state;
- stack traces in your report, parsed and mapped to project files (including CI and Windows paths);
- the code around the innermost project frames;
- where quoted error text appears in the project;
- files your report names, and where the identifiers it mentions are defined (source before tests).

The last item matters because most real reports name code instead of pasting a trace. It's deterministic and lexical, with a fixed budget. Embeddings and a vector index were rejected as heavy and non-deterministic at this scale.

## Hypotheses

The model records hypotheses with the `record_hypothesis` built-in, then marks them supported or rejected with `file:line` evidence. Every transition is stored (`proposed@1`, `proposed->rejected@4`) and shown in the terminal, the history and the final report. The root cause is stated, not guessed.

## Changing code

```text
run_tests            reproduce: the failure is recorded
  -> read / search / hypothesize
  -> edit_file | apply_patch     assess -> approve with diff -> backup -> write -> read back
  -> run_tests                   pass/fail recorded after the change
  -> finish_task(fixed)
       -> Trace runs the test command itself
       -> accepted only if the latest run after the change passed
```

The default prompt asks the agent to localize, reproduce (writing a small reproduction script when no failing test exists), fix the root cause across sibling code paths, not modify existing tests, verify with narrowed test runs, and clean up its scratch files. Deleting a file Trace created in the same task counts as an ordinary write, so cleanup works in `auto` mode; deleting anything that existed before still needs approval.

## Ending a task

The model ends a task only by calling `finish_task`, with an outcome, a summary, the root cause, evidence, a recommended fix and a confidence. Trace checks the claim:

| Outcome | Accepted when | Result |
|---|---|---|
| `fixed` | a successful change, then Trace's own test run passes | `verified_fix` |
| `patched` | a change was made and a `verification_note` explains why tests couldn't confirm it | `unverified_patch` |
| `diagnosed` | always ("Diagnosis only") | `diagnosed` |
| `answered` | always: you asked a question | `answered` |
| `no_fix_needed` | always | `no_fix_needed` |
| `insufficient_information` | always | stopped |

`finish_task` sent in the same response as other tool calls is rejected, because the model hasn't seen those results yet. A plain text reply is not "done": ending on "let me check..." would end tasks early.

## Limits

| Limit | Default | What happens |
|---|---|---|
| iterations | 30 | the task stops at the limit (`ITERATION_LIMIT`) |
| turn budget | at `max(3, max_iterations / 5)` turns left, and at the last turn | a note tells the model to wrap up, so it ends with a report instead of a half-made change |
| same call repeated | warn on the 3rd, stop on the 4th | `NO_PROGRESS` |
| text-only replies | nudged twice, stop on the 3rd | `NO_PROGRESS` |
| failed fix attempts | `max_retry_attempts` = 3 | `NO_PROGRESS`, with a warning before the last attempt |
| blocked commands or guard violations | 3 | `SAFETY_VIOLATION` |
| context size | oldest tool outputs elided above 160k characters | the task continues |
| provider errors | retried up to `max_retries` | `PROVIDER_UNAVAILABLE` after that |
| Ctrl-C | | `USER_INTERRUPTED`; running commands are cancelled |

Any unexpected exception becomes `INTERNAL_ERROR` with the traceback recorded. The task is still saved to history.

## Stop reasons

| Stop reason | Task status |
|---|---|
| `VERIFIED_FIX`, `UNVERIFIED_PATCH`, `DIAGNOSED`, `ANSWERED`, `NO_FIX_NEEDED` | completed |
| `ITERATION_LIMIT`, `NO_PROGRESS`, `INSUFFICIENT_INFORMATION` | stopped |
| `SAFETY_VIOLATION`, `PROVIDER_UNAVAILABLE`, `INTERNAL_ERROR` | failed |
| `USER_INTERRUPTED` | cancelled |

## The brain is pluggable

The system prompt is the only part of Trace that tells the model *how* to debug. Replace it with `[agent] system_prompt_file`. Authorization, the verified-fix rule and every limit above are enforced in code, so they hold whatever the prompt says.

## Token efficiency

The first cut of Build 003 added about 1,050 prompt tokens to every call and some bookkeeping-only turns. Two fixes followed: tool schemas are sent without `title` annotations, and the prompt asks the model to batch independent calls and skip bookkeeping-only turns. On a 5-file test project, the same prompt and model took anywhere from 4 to 8 steps, depending mostly on whether the model batched its calls. With so few runs those numbers are anecdotes, not measurements.
