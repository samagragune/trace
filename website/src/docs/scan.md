## Let Trace look for itself

You don't have to know what's broken. `trace scan` looks for bugs, grades each finding by how strong the evidence is, and fixes the ones it can prove.

```bash
trace scan                    # find bugs; fix the proven ones (your mode's approvals apply)
trace scan --report-only      # just the findings table, change nothing
trace scan --fix-id 35cdd1    # also fix a specific logged or suspected finding
```

In the chat: `/scan`, or `/scan report` for the table only.

## Where findings come from

| Source | Evidence | Fixed |
|---|---|---|
| your test suite (failing tests) | proven | automatically, verified by that test |
| a syntax check, plus analysers your project already uses (ruff bug rules, mypy, tsc, go vet, cargo check) | proven | automatically, verified by the analyser |
| recent tracebacks in log files, mapped to your code | strong | on request, after Trace reproduces it with a new failing test |
| a model review of recently changed files, checked against the real code | suspected | on request, only after Trace writes a failing test that proves it |

Deterministic detectors run first. They cost nothing in model calls and produce facts. Analysers are only used if your project already has them; Trace doesn't impose a toolchain or report style noise as bugs. Skipped detectors say why.

The model review looks at up to six recently changed or nearby source files (no tests, no sensitive or empty files, redacted). It must answer in strict JSON, and every file and line it reports is checked against the real code; invented locations are dropped. It reports at most five findings, always graded suspected.

## Why only proven findings are fixed automatically

The classic failure of AI bug finders is "fixing" code that wasn't broken. A failing test or an analyser error is reproducible right now. A model's opinion is not. So strong and suspected findings are only fixed when you ask (`--fix-id`), and then only after the agent writes a test that fails because of the bug. Those regression tests (`test_trace_regression_<topic>`) are created with your approval and stay as guards.

## What a scan does, step by step

1. **Detect.** Run every available detector.
2. **Select.** Proven findings, plus any you named with `--fix-id`, up to `--max-fixes` (default 5).
3. **Pre-check.** Re-run each finding's reproduce command first. One root cause often fails several tests, so findings an earlier fix already solved are skipped.
4. **Fix.** Each fix is an ordinary Trace task with backups, approvals, verification and `trace undo`. It is verified with that finding's own reproduce command (the test node, or the analyser on that file), because fixing one of several failing tests can't make the whole suite pass.
5. **Re-scan** (without the model review) and report what was resolved, what is still open, what needs a re-check, and **regressions**: tests or proven problems that weren't failing before.

## Rules

- The failing test's file is protected during its fix. Changing it needs your approval, so a fix can't pass by weakening the test.
- `trace scan` exits with code 2 when proven problems or regressions remain, so you can use it in a script.
- A scan with several fixes can use about 50k tokens per fix on a small model.

## Options

| Option | Does |
|---|---|
| `-C, --project DIR` | scan this directory (default: the current one) |
| `--fix / --report-only` | fix proven findings (default), or only report |
| `--fix-id ID` | also fix this finding; repeatable |
| `--max-fixes N` | most findings to fix in one scan (default 5) |
| `--review / --no-review` | include the model review (default on) |
| `--mode MODE` | mode for the fixes |
| `--profile P` | provider profile to use |
| `-v, --verbose` | show model text, tool output and diffs |
