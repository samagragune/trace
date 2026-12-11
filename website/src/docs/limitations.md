Trace is at version 0.1.0. This page lists what it doesn't do yet, and what's known to be rough. Most of it is also tracked in the architecture document's list of known gaps.

## Safety

| Limitation | Effect |
|---|---|
| No sandbox for commands | commands Trace runs execute as you and can reach files outside the project and the network. The write guard covers the project only. |
| Files changed by commands aren't undoable | they're detected and reported, but `trace undo` restores only changes made by the editing tools |
| The write guard fingerprints unprotected files by size and modification time | an unprotected file rewritten with the same size and time would go unnoticed (protected files are compared byte for byte) |
| Keys come from environment variables only | OS-keyring storage is planned |

## The agent

| Limitation | Effect |
|---|---|
| Token cost | about 40k to 60k tokens for a task on a small project with a small model; a question still offers all tools |
| Variable efficiency | the same task can take 4 to 8 steps depending on how the model batches calls |
| Lexical context selection | it may miss relevant code in large repositories; there's no semantic search |
| Context management is basic | the oldest tool outputs are dropped by character count, not by tokens |
| In-process read tools have no timeout | they are bounded by size limits instead; commands do time out |
| Session memory isn't saved | a new chat starts fresh |
| No line editing beyond your terminal's | no history recall across sessions, no multi-line input |

## Bug finding

| Limitation | Effect |
|---|---|
| Review precision is unmeasured | treat suspected findings as leads, which is why they're never fixed automatically |
| Analysers only if your project has them | Trace doesn't install or configure linters |
| TS, Go and Rust analyser findings are verified project-wide | slower than per-file checks |

## Evaluation

| Limitation | Effect |
|---|---|
| No SWE-bench result yet | the integration is ready; the harness needs Linux or WSL2 with Docker. See [Evaluation](/docs/evaluation). |
| Repository tests rarely run during SWE-bench prediction | dependencies usually aren't installed, so most patches there end as `unverified_patch` |

## Other

- Not on PyPI yet; install from GitHub. The package name may change before a PyPI release.
- History rows are written when a task ends, so a hard crash leaves the events but no task row.
- The `logs/` directory under `~/.trace` is created but unused.
- The symlink-escape test is skipped on Windows without Developer Mode.
