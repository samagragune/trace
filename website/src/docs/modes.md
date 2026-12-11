## The three modes

The mode decides what Trace may do without asking you.

| Mode | Reads, searches, tests | Edits files | Other commands | Destructive actions |
|---|---|---|---|---|
| `plan` | yes | never | asks | never |
| `confirm` (default) | yes | asks, showing the diff | asks | asks |
| `auto` | yes | yes | yes | asks |

Tests, linters and read-only git commands run in every mode.

Set the mode:

```bash
trace config set-mode auto          # the default for every run
trace run "..." --mode plan         # one run
```

```text
trace > /mode auto                  # this chat session
```

A [skill](/docs/commands#custom-skills) can make its own run stricter than your session's mode, never looser.

## Approvals

When an action needs your approval, Trace shows what it wants to do (for an edit, a coloured diff) and waits. You answer:

| Answer | Means |
|---|---|
| `y` | yes, this once |
| `n` | no (the default) |
| `a` | yes, and allow this tool for the rest of the task |

`a` is never offered for destructive actions, or for requests with a special reason such as a file holding your uncommitted changes.

**When nobody can answer, the answer is no.** If Trace isn't attached to a terminal (CI, piped input, a script), every approval request is denied, and the denial is recorded in history. This is what makes unattended runs safe by default.

A denial is reported to the model as "denied" with the reason, so it can change approach. It cannot work around it: see binding denials below.

## What always needs approval

Some actions ask even in `auto` mode:

- **Changing a file that had uncommitted git changes when the task started.** That's your work in progress. Trace backs it up first either way.
- **A file whose change you already denied** in this task.
- **The failing test during a scan fix**, so a fix can't "pass" by weakening the test.
- **Destructive actions:** deleting a file that existed before the task, `rm`, `git reset --hard` and similar commands.

Some commands never run, whatever you answer: `sudo`, disk tools, `git push`, `npm publish`, nested shells and similar.

## Binding denials

If you deny a change to a file, no command may change it either. Every command runs inside a write guard: protected files are backed up first, the project is fingerprinted, and after the command any change to a protected file is reverted and counted as a violation. Three violations (or three blocked commands) stop the task with `SAFETY_VIOLATION`.

This rule exists because it happened: in live testing, after an edit was denied, the model tried to write the same file through `python -c`. See [Build 004](/docs/build-log#build-004-code-editing-and-execution).

## Undo

Before Trace first changes a file in a task, it saves the original.

```bash
trace undo               # the most recent task that changed files
trace undo df16d42a      # a specific task (an id prefix is enough)
trace undo --force       # also restore files you edited after Trace changed them
```

```text
trace > /undo
```

`trace undo` skips any file you edited after Trace changed it, unless you pass `--force`, so it never throws away your later work. The final report of every task prints the undo command.

One gap: files changed by a *command* (not by Trace's editing tools) are detected and reported, but `trace undo` can't restore them. Git can.
