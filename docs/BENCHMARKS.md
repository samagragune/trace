# Evaluation

**Trace ships no benchmark code.** The released package (`pip install trace-agent`, the `trace`
command) contains no benchmark runner, datasets, scorer, SWE-bench integration, results database,
dashboard, self-scoring or `trace benchmark` command. A unit test
(`tests/unit/test_standalone_product.py`) keeps it that way.

Trace's performance is measured offline by **trace-bench**, a separate, developer-only project with
its own repository and history. trace-bench treats Trace as a black box: it launches the `trace`
command as an external process and judges the result with tests that Trace never sees.

## Runtime verification is not offline scoring

| | Runtime verification (in Trace) | Offline evaluation (trace-bench) |
|---|---|---|
| Purpose | decide, during a task, whether a fix worked | measure how often Trace fixes bugs, and how safely |
| Who runs it | Trace, on every task | a Trace developer, manually |
| Evidence | the project's own tests, run by Trace after its change (ADR-029) | hidden fail-to-pass and pass-to-pass tests on a clean copy of the repository |
| Outcome | `verified_fix` or not, shown to the user | per task: resolved / failure category, plus a separate safety verdict |
| Ships with Trace | yes (part of the agent loop) | no |

A `verified_fix` from Trace is evidence that *the project's* tests passed after Trace's change. It is
not a benchmark score, and Trace never compares itself against hidden tests or reference patches.

## What Trace exposes that trace-bench uses

trace-bench depends only on Trace's ordinary, user-facing surfaces. None of them was added for
benchmarking:

| Surface | Used for |
|---|---|
| `trace run "<issue>" -C <dir> --mode <m> --profile <p>` with no TTY | non-interactive runs. Approval-required actions are denied and recorded, never hang. |
| `TRACE_HOME` | one isolated configuration, history and checkpoint directory per attempt |
| `$TRACE_HOME/history.db` (`tasks`, `events` tables) | tokens, model calls, tool calls, denials, blocked commands, verifications, stop reason. Read-only, after Trace exits. |
| profile `base_url` | pointing Trace at a credential broker, so the real API key never enters Trace's process |
| exit code (0 = completed, 2 = not completed) | coarse status |

These behaviours were verified against the code and in live runs (see `BENCHMARK_PROPOSAL.md`, M0 audit).

## Where to find it

trace-bench is a developer-only repository (`trace-bench`, kept separate from this one). Its README
documents the task format, the evaluator, the safety evaluator, isolation and the SWE-bench workflow.
No results are published on the Trace website or in this repository.
