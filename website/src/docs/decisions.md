Every significant choice in Trace is written down as an architecture decision record (ADR): the context, the decision, the alternatives and the consequences. Records are never deleted; when a decision changes, the old one is marked superseded and a new one is added. There are more than fifty. These are the ones that shape Trace most. All of them are in [DECISIONS.md](https://github.com/samagragune/trace/blob/main/docs/DECISIONS.md).

## Trust and verification

| ADR | Decision | Why |
|---|---|---|
| 006 | The verified-fix invariant lives in the task model | a "fixed" result must be impossible without a change and a later passing test, whatever the prompt says |
| 010 | Tasks end only through a `finish_task` tool | treating a text reply as "done" ends tasks on "let me check..." |
| 029 | Trace re-runs the tests itself before accepting "fixed" | the model could verify with a narrow or irrelevant subset |
| 051 | Outcome `patched`: an honest unverified patch, never a fix | without it, a change that couldn't be tested is either overclaimed or mislabelled |

## Safety

| ADR | Decision | Why |
|---|---|---|
| 030 | Per-task backups; undo never overwrites your later edits | undo must not destroy newer work |
| 031 | Commands run without a shell and are classified by risk | with a shell, Trace can't know what will actually run, and injection is possible |
| 032 | Uncommitted files need explicit approval, even in auto | a literal "never touch them" would block the most common debugging case |
| 033 | The write guard makes denials binding for commands | in a live run the model tried to bypass a denied edit with `python -c` |
| 035 | Approvals degrade to "no"; internal errors never lose the task | unattended runs must be safe, and every run must leave a record |
| 017 | Tool output is redacted before reaching the model | your project's secrets shouldn't go to a cloud provider |
| 019, 020 | Config rejects secrets structurally; keys come from the environment | a key can't be saved to disk by mistake |

## The agent

| ADR | Decision | Why |
|---|---|---|
| 004 | Synchronous provider and tool interfaces | the loop is sequential; async adds complexity without throughput |
| 015 | Context collected up front, deterministically, within a budget | embeddings and a vector index are heavy and non-deterministic at this scale |
| 016 | Hypotheses are a built-in tool and part of task state | the root cause should be stated with evidence, and be inspectable |
| 023 | Repeat and idle thresholds (warn at 3, stop at 4) | stop loops early without cutting off real work |
| 024 | The brain is a replaceable prompt file | strategy can change; guarantees stay in code |
| 026 | Observers can never break the task they observe | a console encoding error once killed a whole run |
| 037 | Chat memory is a compact summary of recent turns, not one long conversation | bounded cost, independent tasks, clear undo |
| 053 | Localization from issue text; name-based navigation tools | most real reports name code instead of pasting a trace |

## Providers

| ADR | Decision | Why |
|---|---|---|
| 003 | Named profiles, plus an `openai_compatible` provider | switch models without re-entering everything; use any OpenAI-style endpoint |
| 009 | LiteLLM pinned exactly and confined to one module | LiteLLM's own retries can sleep through hour-long quota waits; one module keeps it replaceable |
| 027 | Suggested models are hints, verified live | the original suggestions were already retired models |

## Bug finding

| ADR | Decision | Why |
|---|---|---|
| 043 | Findings graded by evidence; only proven ones fixed automatically | "fixing" correct code is the classic AI bug-finder failure |
| 044 | Deterministic detectors first; model review is "suspected" and validated against the code | facts are free; a model's opinion has unmeasured precision |
| 045 | Each fix verified on its own, then a re-scan for regressions; the failing test is protected | the whole suite can't pass while other unrelated tests fail; a fix mustn't weaken the test |

## Evaluation

| ADR | Decision | Why |
|---|---|---|
| 047 | Trace ships no benchmark code | the product and its measurement stay separate |
| 049 | Patches are exported from a private git snapshot | a plain `git diff` misses untracked files |
| 050 | SWE-bench Lite with the official harness only; custom evaluation retired | our own tasks scored by our own evaluator aren't credible |
| 052 | SWE-bench workspaces have no later history; running on the host needs explicit consent | the upstream fix must be unreachable; third-party code must be contained |

## The website

| ADR | Decision | Why |
|---|---|---|
| 041 | Vite, React, TypeScript and Tailwind | to use the supplied GridPulse component as is |
| 042 | An openly licensed stand-in for the display font | the supplied font was a personal-use trial and may not be published |

## Rejected alternatives

| Alternative | Reason |
|---|---|
| naming the package `trace` | shadowed by Python's built-in `trace` module |
| loading `.env` automatically | it would read the secrets of the project being debugged |
| shipping write tools before backups and command screening existed | nothing to undo with |
| auto-fixing model-suspected bugs | unproven |
| one endless model conversation for the chat | unbounded cost; mixes tasks; muddles undo |
| shipping the trial font | its licence forbids it |
