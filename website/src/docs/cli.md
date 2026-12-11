## Overview

```text
trace                                   open the chat in the current folder
trace "<problem>"                       shorthand for trace run "<problem>"
trace run "<problem>" [options]         one task, then exit
trace scan [options]                    find bugs; fix the proven ones
trace undo [TASK_ID] [--force]          restore files a task changed
trace history                           recent tasks
trace history show TASK_ID [--full]     one task's full event log
trace status                            active profile, and whether its key is found
trace config ...                        providers, profiles and mode
trace --version
```

## trace

Opens the interactive chat in the current folder. The first run starts a guided setup. See [Talking to Trace](/docs/chat).

## trace run

```bash
trace run "<problem>" [options]
trace run --description-file issue.md [options]
```

Investigates a problem, fixes it when the mode allows, verifies, and prints the result. Give the description either as an argument or with `--description-file`, not both.

| Option | Does |
|---|---|
| `-C, --project DIR` | project directory (default: the current one) |
| `-f, --description-file FILE` | read the problem description from a file, e.g. a long issue report |
| `--mode plan\|confirm\|auto` | override the mode for this run |
| `--profile P` | use this provider profile instead of the active one |
| `--max-iterations N` | override the iteration limit (1 to 200) |
| `--test-command CMD` | the command used to verify fixes (default: detected) |
| `-v, --verbose` | show model text, tool output and diffs |

Exit code 0 when the task completed (fixed, patched, diagnosed, answered or no fix needed); 2 when it stopped, failed or was cancelled.

`trace "<problem>"` does the same as `trace run "<problem>"`.

## trace scan

```bash
trace scan [-C DIR] [--fix | --report-only] [--fix-id ID]... [--max-fixes N]
           [--review | --no-review] [--mode MODE] [--profile P] [-v]
```

Exit code 2 when proven problems or regressions remain. Details: [Finding bugs with scan](/docs/scan).

## trace undo

```bash
trace undo [TASK_ID] [--force]
```

Restores the files a task changed. Without an id: the most recent task with changes. An id prefix is enough. Files you edited after Trace changed them are skipped unless you pass `--force`.

## trace history

```bash
trace history [--limit N]            # default 20
trace history show TASK_ID [--full]  # --full prints complete event payloads
```

Every task is saved to `~/.trace/history.db` with its outcome, token usage, report and the full, redacted sequence of events. Old tasks are pruned after `history_retention_days` if you set it.

## trace status

Shows the active profile, its provider and model, and *where* its key was found (never the key).

## trace config

| Command | Does |
|---|---|
| `trace config providers` | list the provider types Trace knows |
| `trace config show` | print the current configuration |
| `trace config set-profile NAME -p PROVIDER -m MODEL` | create or replace a profile (and make it active, unless `--no-activate`) |
| `trace config use NAME` | make a profile active |
| `trace config remove-profile NAME` | delete a profile |
| `trace config set-mode MODE` | set the default mode |
| `trace config test [NAME]` | one tiny real request to a profile (default: the active one) |

Options for `set-profile`:

| Option | Does |
|---|---|
| `-p, --provider ID` | `gemini`, `groq`, `openrouter`, `ollama` or `openai_compatible` |
| `-m, --model NAME` | the model as the provider names it |
| `--base-url URL` | a custom endpoint; required for `openai_compatible` |
| `--api-key-env VAR` | read the key from this environment variable |
| `--timeout S` | request timeout in seconds (default 60) |
| `--max-retries N` | retries for transient errors (default 3) |
| `-o, --option key=value` | a provider option such as `temperature=0.2`; repeatable |
| `--activate / --no-activate` | make it the active profile (default: yes) |

## Chat commands

`/help`, `/mode`, `/model`, `/status`, `/undo`, `/scan`, `/history`, `/skills`, `/verbose`, `/clear`, `/exit`, and the skills `/fix`, `/explain`, `/review`, `/test`, `/why`. See [Slash commands and skills](/docs/commands).

## Environment variables

| Variable | Used for |
|---|---|
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | provider keys |
| any name you set with `--api-key-env` | a profile's key |
| `TRACE_HOME` | use this directory instead of `~/.trace` |

## Running as a module

`python -m trace_agent` runs the same CLI. That helps when another program called `trace` comes first on your PATH.
