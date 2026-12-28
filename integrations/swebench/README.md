# trace-swebench

A small integration that runs Trace on **SWE-bench Lite** instances and writes predictions in the
official format, for scoring by the **official SWE-bench harness**. It does not score anything itself.

```
SWE-bench Lite instance ──► repo @ base_commit (no later history) ──► trace run (external process, auto mode)
                                                                         │
predictions.jsonl ◄── patch from a private start-state snapshot ◄────────┘
      │
      └──► python -m swebench.harness.run_evaluation (unmodified) ──► resolved / unresolved
```

It is not part of the `trace-agent` package (the wheel ships only `src/trace_agent`) and it never
imports Trace: it drives the `trace` command like any user would.

## Requirements

| For | Needs |
|---|---|
| `predict` | Python 3.11+, git, Trace installed in the interpreter given by `--trace-python`, a provider key, network access to GitHub (repository mirrors) and the model API. Run it inside a container or VM (see Security). |
| `evaluate`, `gold` | The official harness requirements: **x86_64 Linux or WSL2**, **Docker**, **~120 GB free disk**, **16 GB RAM**, **8+ CPU cores**, and `pip install swebench`. |
| loading the dataset by name | `pip install datasets` (or pass a local `.jsonl` export with `--dataset`). |

`trace-swebench check` reports what is missing.

## Install

```bash
# inside WSL2 / Linux
git clone https://github.com/samagragune/trace && cd trace
python -m venv .venv && . .venv/bin/activate
pip install -e . -e "integrations/swebench[hub,harness]"
trace-swebench check
```

## Run

```bash
export GEMINI_API_KEY=...            # a dedicated, spend-limited key is recommended
# or NVIDIA NIM: export NVIDIA_API_KEY=nvapi-... and add  --provider nvidia_nim --model qwen/qwen4-35b-a3b

# 1. validate the harness itself on gold patches (should resolve every instance)
trace-swebench gold --run-id gold-check --instance-ids sympy__sympy-20590 django__django-11099

# 2. predictions: Trace on a sample of SWE-bench Lite (resumable; rerun to continue)
trace-swebench predict --model gemini-3.5-flash-lite --limit 25 --output preds.jsonl

# 3. the official harness on those predictions
trace-swebench evaluate --predictions preds.jsonl --run-id trace-lite-25

# 4. the harness's own summary, labelled as a sample
trace-swebench summary --predictions preds.jsonl --run-id trace-lite-25
# prints e.g. "SWE-bench Lite sample (n=25): <resolved>/25 resolved - official harness"
```

`evaluate` runs exactly
`python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Lite --split test --predictions_path preds.jsonl --max_workers N --run_id ID --instance_ids ...`
(`--dry-run` prints it). You can run that command yourself instead; the predictions file is the
standard format:

```json
{"instance_id": "astropy__astropy-12907", "model_name_or_path": "trace__gemini-3.5-flash-lite", "model_patch": "diff --git a/..."}
```

Useful `predict` options: `--instance-ids a b c`, `--split dev`, `--max-iterations 50`,
`--timeout 1800` (seconds per instance), `--keep-workspaces`, `--no-broker`, `--exclude <glob>`.

## What Trace sees, and what it never sees

* Only `problem_statement` (as the task description) and the repository files at `base_commit`.
* The gold `patch`, `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS` and `hints_text` are dropped when
  the dataset is loaded; they are never written to the workspace.
* The workspace is checked out from a cached mirror through a throwaway index and re-initialised as a
  **one-commit repository**: no later commit (and so no upstream fix) is reachable.
* Trace runs with `--mode auto` and no TTY: anything that needs approval (deleting pre-existing files,
  destructive commands) is denied by Trace and recorded. It gets its own `TRACE_HOME`, a throwaway
  `HOME`, and a scrubbed environment.

## How the patch is produced

A private git directory outside the workspace snapshots the start state before Trace runs and the
end state after it exits; the prediction is
`git diff --binary --full-index --find-renames <start> <end>` (byte-faithful, CRLF preserved). This
captures new, deleted, renamed and binary files, which a plain `git diff` misses. Caches, logs,
credential files and root-level `reproduce*.py` / `repro_*.py` scratch scripts are excluded.

The patch is exported **whatever Trace's outcome**: `verified_fix`, `unverified_patch` (Trace changed
code but the repository's tests could not run in the prediction environment), or a stop at the
iteration limit. Only the harness decides whether it resolves the instance. Trace's own stop reason,
tokens and time are written to `<predictions>.meta.jsonl` for analysis and never alter a prediction.

## Security

Trace executes commands from third-party repositories (their tests, the agent's reproduction
scripts). `predict` therefore refuses to run outside a container unless you pass
`--allow-host-execution`. Recommended: run `predict` inside WSL2 in a disposable container or VM.

On WSL2, note that by default Linux processes can read and write your Windows drives (`/mnt/c`)
and start Windows programs. For SWE-bench, turn both off in the distribution's `/etc/wsl.conf`
(`[automount] enabled=false` and `[interop] enabled=false`), run `predict` as a user without Docker
access, and run `evaluate` as a different user that has it.

Providers: `gemini`, `groq`, `openrouter`, `nvidia_nim`. The provider key is held by a local **credential broker** (a small reverse proxy in the integration's
process). Trace is configured with the broker's `base_url` and a placeholder key, so the real key is
never in Trace's process, environment, `TRACE_HOME`, logs or the workspace. `predict` removes the key from its
own environment as its first step and keeps it in memory only, so no child process (git, Trace, a
library's helper process) inherits it or exposes it through `/proc/<pid>/environ`. A process running as the
same OS user could still inspect the integration process, which is one more reason to run in a
container and to use a dedicated, spend-limited key.

## Reporting results

Report only what the official harness produced, with its label: **"SWE-bench Lite sample (n=…)"**
unless all 300 test instances were evaluated. Give the model, Trace commit, `--max-iterations` and
date. Never report Trace's own `verified_fix` rate as a SWE-bench score.
