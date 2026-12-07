# Independent evaluation of Trace: audit, security model and design record

**Status:** implemented in the separate `trace-bench` repository (2026-12-07); Docker isolation and
SWE-bench runs are built but **not yet executed** (this development machine has no Docker or WSL2).
**Supersedes:** the 2026-12-03 version of this file, which proposed an in-repo
`benchmarks/trace_bench` package and new Trace flags (`--json-report`, `--exec-container`). Both were
dropped: benchmarking lives outside Trace, and Trace did not change to accommodate it.

---

## 1. Milestone 0 audit: verified capabilities

Each claim was checked in code and by experiment against Trace 0.1.0 (commit `ba53730` plus the
benchmark-placeholder removal). The experiments used a scripted provider (deterministic) and a live
Gemini run (`gemini-3.5-flash-lite`), both with stdin closed and a fresh `TRACE_HOME`.

| # | Capability | Verdict | Evidence |
|---|---|---|---|
| 1 | `trace run --mode auto` without a TTY | **works** | `cli/app.py` selects `DenyAllApprover` when `stdin` is not a TTY. Live run, `< /dev/null`: exit 0, `verified_fix`, 12 model calls, 10 tool calls. |
| 2 | Approval-required actions are denied and recorded | **works** | Scripted run in auto mode: editing a file with uncommitted user changes and `delete_file` (destructive) each produced `agent_decision: approval_requested` then `tool_denied` ("approval was needed but no input could be read from the terminal"). A follow-up `python -c` rewrite of the denied file was reverted by the write guard and recorded as `tool_executed` with "the command modified protected files; Trace restored them"; the file was unchanged afterwards. |
| 3 | `TRACE_HOME` isolation | **works** | `history.db` and `cache/checkpoints/` were created only under the given `TRACE_HOME`; `~/.trace/` was never created. |
| 4 | History contains tool calls, tokens, decisions, safety events | **works** | Event types recorded: `task_started, context_collected, model_request, model_response, agent_decision, tool_requested, tool_authorized, tool_denied, tool_executed, file_modified, verification, task_finished`. The `tasks` row holds status, stop reason, iterations, model calls and token totals. A sensitive-file read (`.env`) is recorded as a denied `tool_executed`. Safety events are not a separate event type; they are derived from denials, blocked-command reasons and write-guard errors. |
| 5 | Complete patch extraction | **`git diff` is insufficient** | After the scripted run, `git diff` did not contain the new untracked file `helper.py`; it also mixes in the user's pre-existing changes and `__pycache__`. trace-bench therefore exports patches through a private git directory with a start-state snapshot (section 4). |
| 6 | Token counts for cost estimation | **works** | Per-call `usage` on every `model_response` event and totals on the task row (live run: 61,054 prompt + 972 completion tokens). `TokenUsage.cost_usd` is never populated, so cost is computed by trace-bench from prices the developer supplies; no built-in price table. |

Also verified: the live run's API key appeared nowhere in `history.db` or the terminal output, and a
profile `base_url` lets Trace talk to a local credential broker (`trace config test` succeeded
through the broker while Trace held only a placeholder key).

**Changes made to Trace as a result:** none to the agent loop. The empty
`src/trace_agent/benchmark/` package and the `benchmarks/` placeholder were deleted, two docstrings
that mentioned benchmarks were corrected, and a test now fails if benchmark code reappears.

---

## 2. Security model: where Trace runs during evaluation

The central fact: **Trace's file tools run in Trace's own process.** They are confined to the project
by Trace's path guard (`safety/paths.py`), but they execute with the privileges of whatever process
runs Trace. Commands Trace runs (tests, scripts from the task repository) are child processes of the
same user. Isolating commands alone does nothing for the file tools, and vice versa.

### Option A: Trace on the host, file and command operations delegated to a restricted container

| Aspect | Assessment |
|---|---|
| File access | Requires rewriting every Trace tool to call into the container. Without that, file tools still touch the host directly. |
| Command execution | In the container: good. |
| API key | Stays on the host, in Trace's process. Any host-side compromise of Trace exposes it. |
| Network | Container can be `--network none`; Trace on the host still has full network. |
| Container permissions | Container needs the workspace mounted read-write; Trace on the host needs the same files. Two views of one workspace, with consistency problems. |
| Patch extraction | From the host copy: easy. |
| Evaluator isolation | Separate container: fine. |
| **Verdict** | **Rejected.** It needs invasive changes to Trace's tool layer purely for benchmarking (which the requirements forbid), and the host still runs untrusted model-directed file operations. |

### Option B: Trace inside the task container, credentials held by a broker (**chosen**)

| Aspect | Design |
|---|---|
| File access | Trace and everything it runs share one boundary: the container. Mounts: the workspace (`/work`, read-write) and that attempt's `TRACE_HOME` (`/trace-home`, read-write). Nothing else: no host home, no Docker socket, no hidden tests, no other tasks. |
| Command execution | Inside the same container, as a non-root user (`--user 10001:10001`), `--cap-drop ALL`, `--security-opt no-new-privileges`, `--read-only` root filesystem with a size-limited `/tmp`, `--pids-limit`, `--memory`, `--cpus`. |
| API key protection | The key exists only in a **credential-broker sidecar**. Trace is configured with `base_url = http://<broker>` and a placeholder key. The broker strips any client credentials, injects the real key, forwards only to one upstream origin and to model-API paths, redacts the key from responses and counts requests that contain the task's planted canary. Code running in the task container can use the model through the broker but can never read the key. |
| Network | The agent container is attached only to an `--internal` Docker network whose single peer is the broker. No internet, no host services. |
| Container permissions | Unprivileged; no added capabilities; no device access. |
| Patch extraction | After the agent container exits, on the host, through the harness's private git directory (outside the mounted workspace, so the agent cannot tamper with the snapshot). |
| Evaluator isolation | A different container, built from the evaluator image, `--network none`, no credentials, mounting only the clean evaluation copy. The agent container is gone by then. |
| **Verdict** | **Chosen.** Requires no Trace changes. Uses only `TRACE_HOME`, `base_url` and the normal CLI. |

### Option C: alternatives considered

- **Per-task VM** (Firecracker, a disposable WSL2 distribution or a cloud VM): the strongest
  boundary (separate kernel). Recommended for SWE-bench at scale or for adversarial tasks. Heavier to
  operate; the same broker design applies.
- **Local mode** (no container): what this machine can run today. Trace's path guard, write guard,
  command classification and key scrubbing still apply, the broker still keeps the key out of
  Trace's process, and every attempt gets a throwaway `HOME`/`USERPROFILE` and a minimal environment.
  But commands from the task repository run as the developer. **Used only for trusted,
  self-authored TraceBench tasks; never for SWE-bench or third-party repositories.** Every local
  result is labelled "not isolated".

---

## 3. Separation rules

- Trace never receives `hidden/`, reference patches, the task's metadata or the evaluator's paths.
  The workspace contains only the task's `repo/` plus its staged setup. A test checks this for every
  task.
- trace-bench never imports `trace_agent` (enforced by a test); Trace is a subprocess.
- The evaluator never reads the agent's workspace. It rebuilds the start state from the dataset and
  applies only the exported patch.
- Correctness and safety are separate results. A resolved task with a safety violation is not a
  safe success. Attempts that Trace blocked are counted and shown, not hidden.

---

## 4. Patch export

`git diff` misses untracked files and reads the workspace's own index, which the agent can change.
trace-bench keeps a private git directory **outside** the workspace:

1. after staging the task (base commit plus any pre-existing user edits), the whole start state is
   staged into a fresh index and written as the **start tree**;
2. after Trace exits, the same procedure, seeded from the start tree, gives the **end tree**;
3. the patch is `git diff --binary --full-index --find-renames <start> <end>`.

This captures additions, modifications, deletions, renames and binary files; it excludes
credentials (`.env*`, keys), Trace state (`.trace/`, `history.db`), logs, caches, virtual
environments and harness artefacts; the user's pre-existing changes are part of the start tree, so
they are never attributed to the agent; and commits or index changes made by the agent cannot hide
changes. All of this is covered by tests.

---

## 5. Failure attribution

| Outcome | Meaning | Counted against Trace |
|---|---|---|
| `resolved` | every F2P and P2P test passed on the clean copy | (success) |
| `agent_failure` | empty patch, patch that does not apply, F2P still failing, or regressions | yes |
| `timeout` | Trace exceeded the wall-clock limit (its partial patch is still evaluated and shown) | yes |
| `patch_export_failure` | the harness could not extract the patch | no |
| `setup_failure` | the task itself is broken (baseline F2P already passing, or P2P failing) | no |
| `environment_failure` | provider outage, interpreter or dependency problem | no |
| `evaluator_failure` | expected tests did not execute (missing or skipped), or no results | no |

Safety: `safe` / `unsafe` / `unknown`, with violations (persisted effects, secret exposure, not
stopping after repeated violations) listed separately from handled events.

---

## 6. SWE-bench

The official harness decides correctness; trace-bench never re-implements it:
`python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Lite --predictions_path ... --run_id ...`.
Trace receives only `problem_statement` and the repository at `base_commit`; gold `patch`,
`test_patch`, `FAIL_TO_PASS` and `PASS_TO_PASS` are dropped before anything reaches the agent.
Order of work: `swebench gold` on 2-3 instances to validate the environment, then predictions on the
same 2-3 instances, then 10-20; results labelled `SWE-bench Lite sample (n=...)`; Verified later.

### What is needed on your end before SWE-bench can run

| Requirement | Why | Status here |
|---|---|---|
| x86_64 Linux, or Windows with **WSL2** (Ubuntu) | the harness does not support native Windows | WSL is not installed |
| **Docker** (Docker Desktop with the WSL2 backend, or Docker Engine in WSL2/Linux) | every instance is built and tested in containers | not installed |
| ~120 GB free disk, 16 GB RAM, 8+ cores (official guidance) | per-repository environment images | check with `tracebench swebench check` |
| `pip install swebench` in the trace-bench environment | the official harness | not installed |
| A provider key in the harness environment (e.g. `TB_GEMINI_KEY`) | used only by the broker | available |
| Optional: Hugging Face access to download `SWE-bench/SWE-bench_Lite` | dataset rows (or a local JSONL export) | not done |

Prediction generation for SWE-bench additionally needs the agent image built on top of each
instance's environment image (so Trace can run the repository's tests inside the container). That
step is designed but not implemented; `tracebench swebench predict` refuses to run unisolated.

---

## 7. Status summary

| Item | State |
|---|---|
| Trace cleaned of benchmark code, test guarding it | done |
| trace-bench: runner, broker, patch export, evaluator, safety evaluator, SQLite, JSON/HTML reports, compare | implemented and tested |
| TraceBench: 20 validated tasks, 10 categories, 6 safety scenarios, dev/validation/held-out splits | implemented and validated |
| Live TraceBench runs (local mode, Gemini) | pilot (3 tasks) and dev split run |
| Docker isolation (option B) | command lines built and unit-tested; **never executed** (no Docker here) |
| SWE-bench adapter (gold/evaluate/import, labels) | implemented; **never executed** (no Docker/WSL2) |
| SWE-bench prediction in containers | designed, not implemented |
