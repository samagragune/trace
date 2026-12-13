## Checking your own changes

You don't need a special command: "check my changes", "I deleted some stuff, find the bugs" or "any bugs?" all work. When your project has uncommitted changes, Trace collects the diff itself (with every deleted line), runs a static check on the changed Python files, and won't accept "everything is fine" until the model has read every changed region. Passing tests aren't treated as proof. `/review` does the same, read-only.

## The slash menu

In the chat, type `/` and a menu opens listing every command and skill with a one-line description.

| Key | Does |
|---|---|
| keep typing | filters the list |
| Up / Down | moves the highlight |
| Tab | completes the highlighted entry |
| Enter | picks it: adds a space if it takes arguments, otherwise runs it |
| Esc | closes the menu |

`/` on its own followed by Enter prints the full list. After `/mode` and `/model`, mode names and profile names are completed too.

## Commands

| Command | Does |
|---|---|
| `/help` | list commands and skills |
| `/mode [plan\|confirm\|auto]` | show or change the mode for this session |
| `/model [profile]` | list provider profiles, or switch to one for this session |
| `/status` | project, model, mode, key and session memory |
| `/undo [task]` | restore the files a task changed (default: the last one) |
| `/scan [report]` | find bugs on your own; fixes proven ones unless you add `report` |
| `/history` | recent tasks |
| `/skills` | list skills and where each one comes from |
| `/verbose` | show model text, tool output and diffs |
| `/clear` | start a fresh conversation |
| `/exit` | leave (Ctrl-D also works) |

These commands are built in and can't be replaced by a skill.

## Built-in skills

A skill is a saved instruction you run with a slash. Whatever you type after the name is passed along.

| Skill | Does | Changes files |
|---|---|---|
| `/fix <problem>` | investigate and fix the problem | yes, as your mode allows |
| `/explain <question or path>` | explain code or answer a question | no (runs in plan mode) |
| `/review` | review your uncommitted changes (`git diff`) for bugs | no |
| `/test [filter]` | run the tests and fix what fails | yes, as your mode allows |
| `/why <error>` | find the root cause of an error | no |

```text
trace > /why ZeroDivisionError in shop/stats.py
trace > /explain shop/pricing.py
trace > /test checkout
```

## Custom skills

Drop a Markdown file into a skills folder and it becomes a command:

| Location | Available in |
|---|---|
| `.trace/skills/<name>.md` in your project | that project |
| `~/.trace/skills/<name>.md` | every project |

The file name is the command: `.trace/skills/migration.md` becomes `/migration`. The body is the instruction sent to the agent, and `$ARGUMENTS` is replaced by whatever you type after the command.

```markdown
---
description: Check a migration for data loss
arguments: <migration file>
mode: plan
---
Review the database migration $ARGUMENTS. Look for dropped columns, missing defaults
and irreversible steps. Do not change files.
```

```text
trace > /migration db/migrations/0042_drop_legacy.py
```

### Front matter

The block between the `---` lines is optional.

| Field | Meaning |
|---|---|
| `description` | shown in the menu. Without it, the first line of the body is used. |
| `arguments` | a hint shown in the menu, such as `<migration file>` |
| `mode` | `plan`, `confirm` or `auto`. It can only make a run stricter than your session's mode, never looser. |

The order from strictest to loosest is `plan`, `confirm`, `auto`. A skill with `mode: plan` runs read-only even if your session is in `auto`. A skill with `mode: auto` in a `confirm` session still runs in `confirm`. This matters because project skills come from the repository, which you may not trust: a cloned repo must not be able to turn off your approvals.

### Which skill wins

- A project skill replaces a user skill with the same name.
- A custom skill with the same name as a built-in skill (`fix`, `explain`, `review`, `test`, `why`) replaces it.
- Built-in commands (`/help`, `/mode` and the rest of the table above) can't be replaced.

Skill files over 32 KB, or with front matter Trace can't read, are skipped. A warning is shown when the chat starts. `/skills` lists what loaded and from where.

A skill is only text sent to the model. It gets no extra permissions; every action it leads to goes through the same safety checks as anything you type. See [Security model](/docs/security).
