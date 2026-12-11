## The short answer

**There is no SWE-bench score for Trace yet.** The integration that produces one is built and tested, but no SWE-bench instance has been run through the official harness. Nothing on this site or in the repository claims a score.

## One benchmark, one scorer

Trace is evaluated on one public benchmark, **SWE-bench Lite**, and scored only by the **official SWE-bench harness**. There is no custom dataset, scorer, evaluator, results database or report generator.

| Piece | Where | Role |
|---|---|---|
| Trace | the shipped package | the agent. It contains no benchmark code, and a test fails if any is added. |
| trace-swebench | `integrations/swebench/` in the repository, not shipped | runs Trace on SWE-bench instances and writes `predictions.jsonl` in the official format |
| the official harness | `pip install swebench` | applies each patch in the instance's Docker image, runs the hidden tests, decides resolved or not |

## Why the custom benchmark was retired

Build 008 built a separate project, trace-bench, with 20 self-authored tasks (TraceBench), a custom evaluator, a safety scorer, a results database and HTML reports. A few runs on it were resolved and safe. In Build 009 it was all retired: results from our own tasks, scored by our own evaluator, are not credible to anyone else. Those numbers are not reported anywhere as performance claims.

## How a prediction is made

```text
SWE-bench Lite instance ─► repo at base_commit (no later history) ─► trace run (auto mode, no terminal)
                                                                          │
predictions.jsonl ◄── patch from a private start-state snapshot ◄─────────┘
      │
      └──► python -m swebench.harness.run_evaluation (unmodified) ──► resolved / unresolved
```

- **Trace sees only the problem statement and the repository files** at `base_commit`. The gold patch, the test patch, the hidden test lists and the hints are dropped when the dataset is loaded and never written to disk.
- **No later history.** The workspace is re-created as a one-commit repository, so no later commit (and so no upstream fix) is reachable.
- **Trace runs as an ordinary user would:** `trace run --description-file ... --mode auto`, with no terminal, so anything that needs approval is denied and recorded. It gets its own `TRACE_HOME`, a throwaway home directory and a scrubbed environment.
- **The key stays out of Trace.** A small local credential broker holds the real key; Trace is configured with the broker's `base_url` and a placeholder.
- **The patch is byte-faithful.** It's a diff between private git snapshots taken before and after, so new, deleted, renamed and binary files are captured (a plain `git diff` misses untracked files). Scratch reproduction scripts and caches are excluded.

The patch is submitted whatever Trace's outcome. Only the harness decides whether it resolves the instance.

## Runtime verification is not a score

| | Runtime verification | SWE-bench evaluation |
|---|---|---|
| Question | did this fix work? | how often does Trace resolve real issues? |
| Evidence | your project's tests, run by Trace after its change | the harness's hidden tests in the instance's environment |
| Outcome | `verified_fix`, `unverified_patch`, `diagnosed`... | resolved or not, per instance |
| Ships with Trace | yes | no |

During prediction the repository's dependencies are usually not installed, so Trace often can't run the tests. It then ends with `patched` (`unverified_patch`) and says why, instead of claiming a fix it didn't see. Trace's own `verified_fix` rate is never reported as a SWE-bench score.

## What has been verified

- The integration has unit tests: hidden fields stripped, no future history, patch export and `git apply`, prediction format and resume, broker key isolation, the exact harness command, summary labelling, and that it never imports Trace.
- One live end-to-end run on a local toy instance (not a SWE-bench instance): real Trace with Gemini through the broker produced a `verified_fix` and one prediction line in the official format, and the API key was found in none of the run's files.

## Why there is no result yet

The official harness needs x86_64 Linux or WSL2 with Docker, about 120 GB of free disk, 16 GB of RAM and 8 or more cores. The development machine doesn't have that set up yet, and running third-party repositories' code on the host without a container was not done.

## How results will be reported

Only what the official harness produced, labelled **"SWE-bench Lite sample (n=...)"** unless all 300 test instances ran, with the model, Trace commit, iteration limit and date.

## Run it yourself

```bash
# inside WSL2 or Linux
git clone https://github.com/samagragune/trace && cd trace
python -m venv .venv && . .venv/bin/activate
pip install -e . -e "integrations/swebench[hub,harness]"
trace-swebench check

trace-swebench gold     --run-id gold-check --instance-ids sympy__sympy-20590
trace-swebench predict  --model gemini-3.5-flash-lite --limit 25 --output preds.jsonl
trace-swebench evaluate --predictions preds.jsonl --run-id trace-lite-25
trace-swebench summary  --predictions preds.jsonl --run-id trace-lite-25
```

Use a dedicated, spend-limited key, and run `predict` inside a disposable container or VM: it executes code from third-party repositories. Full details: [integrations/swebench/README.md](https://github.com/samagragune/trace/blob/main/integrations/swebench/README.md).
