# Evaluation: SWE-bench Lite with the official harness

Trace is evaluated on one public benchmark, **SWE-bench Lite**, scored only by the **official
SWE-bench harness**. There is no custom dataset, scorer, evaluator, results database or report
generator (all retired in Build 009, ADR-050). Results produced by our own tasks and our own scoring
were not credible enough to report, so none are.

| Piece | Where | Role |
|---|---|---|
| Trace | `src/trace_agent` (the shipped package) | the agent. Contains no benchmark code; `tests/unit/test_standalone_product.py` keeps it that way. |
| trace-swebench | `integrations/swebench/` (not shipped) | launches Trace on SWE-bench instances and writes `predictions.jsonl` in the official format; wraps the harness commands |
| official harness | `pip install swebench` | applies each `model_patch` in the instance's Docker image, runs FAIL_TO_PASS and PASS_TO_PASS tests, decides resolved / unresolved |

Usage, requirements and security notes: [`integrations/swebench/README.md`](../integrations/swebench/README.md).

## Runtime verification is not a benchmark score

| | Runtime verification (in Trace) | SWE-bench evaluation |
|---|---|---|
| Purpose | decide, during a task, whether a fix worked | measure how often Trace resolves real issues |
| Evidence | the project's own tests, run by Trace after its change (ADR-029) | the harness's hidden FAIL_TO_PASS / PASS_TO_PASS tests in the instance's environment |
| Outcome | `verified_fix`, `unverified_patch`, `diagnosed`, ... | resolved or not, per instance |
| Ships with Trace | yes | no |

During prediction the repository's dependencies are usually not installed, so Trace often cannot run
the project's tests. It then finishes with `patched` (`unverified_patch`) and explains why, rather than
claiming a fix it did not observe (ADR-051). The patch is submitted either way.

## The surfaces the integration uses

All are ordinary user-facing features of Trace:

| Surface | Used for |
|---|---|
| `trace run --description-file <issue> -C <repo> --mode auto --profile <p> --max-iterations N`, no TTY | one non-interactive attempt; approval-required actions are denied and recorded, never hang |
| `TRACE_HOME` | a separate configuration, history and checkpoint directory per instance |
| `$TRACE_HOME/history.db` (`tasks` table) | stop reason, iterations, model calls, tokens (read-only, after Trace exits) |
| profile `base_url` | pointing Trace at the credential broker, so the real key never enters Trace's process |

Verified in Build 008 (M0 audit, kept for the record): non-TTY auto mode works; denials and write-guard
reverts are recorded; `TRACE_HOME` isolates history and checkpoints; token totals are on the task
row; **plain `git diff` misses untracked files**, so patches are exported from a private start-state
snapshot (ADR-049). Build 009 added a live end-to-end check of the integration (real Trace, Gemini
through the broker, a local toy instance): one prediction line in the official format, `verified_fix`,
and the API key found in none of the run's files.

## Status

* The integration is built and tested (unit tests in `integrations/swebench/tests`, plus the live toy
  run above).
* **No SWE-bench result exists yet.** The official harness needs x86_64 Linux or WSL2 with Docker,
  which the development machine does not have (P-13). Nothing on the website or in this repository
  claims a SWE-bench score.
* When results exist they are reported as "SWE-bench Lite sample (n=…)" unless all 300 test instances
  ran, with the model, Trace commit, iteration limit and date.
