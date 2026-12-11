## The core rule

**A model's tool call is never authorization by itself.** It is a request. Trace's policy, and you when the policy says so, decide what runs. Everything below is enforced in code, not in the prompt.

## Authorization policy

Every action has a permission level. The mode decides what happens at each level:

| | Read | Write | Execute | Destructive |
|---|---|---|---|---|
| **plan** | allow | deny | ask | deny |
| **confirm** (default) | allow | ask | ask | ask |
| **auto** | allow | allow | allow | ask |

The policy is a small, pure table with exhaustive tests. A tool's `assess()` step can raise the level for a specific call (deleting a pre-existing file, a destructive command) or force an approval (a file with your uncommitted changes).

## Commands: no shell, classified by risk

Commands are split into arguments and run **without a shell**, so pipes, `&&` and redirection don't work and can't be used for injection. Before authorization each command is classified:

| Class | Examples | Behaviour |
|---|---|---|
| safe | known test runners, linters, read-only git | runs in every mode |
| normal | other commands | asks in `confirm` and `plan`; runs in `auto` |
| destructive | `rm`, `git reset --hard` and similar | always asks |
| blocked | `sudo`, disk tools, `git push`, `npm publish`, nested shells | never runs |

Running commands through a shell was rejected: Trace couldn't know what would actually run.

## The project boundary

Every path is resolved (symlinks and `..` included) **before** it is checked against the project root. Relative traversal, absolute paths outside the project, symlinks pointing out, other Windows drives, empty paths and null bytes are all rejected. Every file tool and the stack-trace mapper go through this one function.

## Sensitive files

`.env*`, private keys (`*.pem`, `*.key`, `id_rsa*`...), `.netrc`, `.npmrc`, `.pypirc`, `credentials.json` and `secrets.*` are flagged as sensitive. `read_file` refuses them, `search_code` skips them, and the opening context never reads them.

## Your work is protected

- **Backups.** Before the first change to any file, the original is saved. `trace undo` restores it and won't overwrite a file you edited afterwards unless you pass `--force`.
- **Uncommitted work.** Files with uncommitted git changes at the start of a task need your explicit approval to change, even in `auto`. Without a terminal, they are denied. (A literal "never touch uncommitted files" was rejected: it would block the most common debugging case, a bug in the file you're working on.)
- **Binding denials.** Each command runs inside a write guard. Protected files (your uncommitted work and anything you denied) are backed up and the project is fingerprinted. If a command changes a protected file, the file is restored at once and the attempt counts as a violation. Three violations stop the task.

## Keys and secrets

- Keys are never stored in `config.toml`. The config schema has no field for one, and credential-like option names are rejected.
- In memory, keys are held as masked secret values. `trace status` reports *where* a key was found, never its value.
- The live key and common key formats (Google `AIza...`, Groq `gsk_...`, OpenRouter, `sk-...`, GitHub, AWS, PEM private keys, bearer tokens) are replaced with `[REDACTED]` in every event before it reaches the terminal or `history.db`, and in provider error messages.
- Tool output and the opening context are redacted before they are sent to the model, so secrets in your project don't go to a cloud provider. The model is told when that happens.
- Trace's provider key variables are removed from the environment of every command the agent runs.
- `.env` files are not loaded automatically.

## Approvals degrade to "no"

When stdin isn't a terminal, every approval request is denied and recorded. If the terminal closes mid-prompt, that's a denial too, and so is every later request in the task. Any unexpected error inside the loop ends the task as `INTERNAL_ERROR` with the traceback recorded; the task is never lost.

## Skills are just text

A [skill](/docs/commands#custom-skills) is a Markdown file whose body is sent to the model as an instruction. A project skill comes from the repository, so it has the same trust as any other file in the repository: none. It gets no extra permissions. Its `mode:` can only make a run stricter than your session's mode, never looser, so a cloned repository can't turn off your approvals with `mode: auto`. Built-in chat commands can't be replaced by skills.

## Prompt injection

Files and logs Trace reads are sent to the model and could contain instructions. The defence is structural: the model can only *propose* actions, and the policy above decides what runs. A successful injection can make the model ask for something; it can't make Trace do something the policy forbids.

## What Trace does not do

- **There is no sandbox.** Commands Trace runs execute as you, and can reach files outside the project and the network. The write guard covers the project directory only. Sandboxing is planned.
- **Files changed by commands can't be undone** with `trace undo` (they are detected and reported; git can restore them).
- **Keys come from environment variables.** OS-keyring storage is planned.

For untrusted repositories, run Trace itself inside a container or VM, not just its commands. The SWE-bench integration refuses to run outside a container unless you pass `--allow-host-execution`.
