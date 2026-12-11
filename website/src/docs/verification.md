## The problem

A model will happily say "I fixed it." It might have run no tests, a narrow subset of tests, or tests that passed before the change too. An agent that reports the model's word as success is reporting a guess.

## The verified-fix invariant

Trace accepts a task as **fixed** only when both of these are true:

1. at least one write or destructive action (an edit, a patch, a new file) **executed successfully**, and
2. the **most recent test run recorded after the last such action passed**.

This rule lives in the task state itself, not in the prompt. `AgentTask.finish(VERIFIED_FIX)` raises an error if it doesn't hold, and the orchestrator checks it again before accepting the model's `finish_task`. So none of these can produce a "fixed" result:

- the model saying so;
- a passing test run *before* the edit;
- a passing run followed by a later failing one.

## Independent verification

The model chooses which tests to run, so it could verify with something narrow or irrelevant. When the model calls `finish_task(fixed)`, Trace **runs the project's test command itself**, through the same executor path as any other command, and accepts only if the invariant holds afterwards.

The test command is the one Trace detected, or the one you set with `[agent] test_command` or `--test-command`. If no test command is known, Trace falls back to the agent's own test-run evidence, and the final report says exactly which command produced the verification.

If Trace's own run fails, the claim is rejected ("Trace's own test run: failed") and the loop continues. After `max_retry_attempts` failed attempts the task stops instead of trying forever.

```text
Step 7  -> run_tests()                          tests passed: 1 passed
Step 8  Trace is verifying independently: python -m pytest      tests passed
Status: completed (verified_fix)
```

## Three ways a task can end well

Not every task ends in a verified fix, and Trace says which one you got.

| Outcome | Status shown | What it guarantees |
|---|---|---|
| `fixed` | `verified_fix` | code changed, and Trace's own test run passed afterwards |
| `patched` | `unverified_patch` | code changed, but passing tests could not confirm it. The model must give a `verification_note` explaining why (for example, the project's dependencies aren't installed). Shown as "Patch applied but NOT verified." |
| `diagnosed` | `diagnosed` | the root cause is explained with evidence; no verified change. Labelled "Diagnosis only." |

There are also `answered` (you asked a question) and `no_fix_needed`.

`patched` was added in Build 009. Before it, an agent that changed code but couldn't run the tests had only two choices: claim a fix it hadn't seen, or call a real change a "diagnosis". Both are dishonest. When Trace rejects a `fixed` claim for lack of a passing run, the rejection now points the model at `patched`. A `patched` result is never counted or shown as a fix.

## In scans

`trace scan` verifies each fix with that finding's own reproduce command: the failing test node, or the analyser run on that file. That's because fixing one of several failing tests can't make the whole suite pass. After all fixes, the scan re-runs every detector and reports **regressions**, anything that wasn't failing before. See [Finding bugs with scan](/docs/scan).

## Runtime verification is not a benchmark score

Verification answers "did this fix work, here, now?" using your own tests. It is evidence for you, not a measurement of Trace. How often Trace resolves real issues is a separate question, answered only by an external benchmark. See [Evaluation](/docs/evaluation).
