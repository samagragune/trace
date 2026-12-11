## Open the chat

Run `trace` in a project folder:

```bash
cd my-project
trace
```

The welcome screen shows the detected project (languages, test command, git state), the model, the mode and whether your key was found. The first time you run it, a short guided setup comes first: pick a provider, pick a model, check that the key is found (it prints the exact command to set one if not), and optionally send one tiny test request.

Below the prompt, a hint line shows the current mode.

## Just say what you want

You don't need special syntax. Trace works out what kind of message you sent:

| You write | Trace does |
|---|---|
| conversation or a quick question ("thanks", "what does this tool do?") | replies directly, without starting an investigation |
| a question about the code ("where is the retry logic for payments?") | reads and searches the project, then answers in an "Answer" panel |
| a problem ("the checkout test fails with ValueError...") | investigates, fixes when the mode allows, and verifies with your tests |

Paste a stack trace straight into the prompt. Trace parses it and maps the frames onto your files before the model reads anything.

## Follow-ups remember the conversation

Each message runs as its own task, with its own backups, verification, history entry and undo. The last six turns (what you asked, the outcome, the summary and the files changed) are passed to the next task as context, so you can say:

```text
trace > What discount does a gold customer get?
  Answer: 20, stored as a whole number in TIER_DISCOUNTS...
trace > Given that, what would a 100.00 cart total?
  Answer: 100 x (1 - 20) = -1900, which raises ValueError...
trace > Fix it.
```

Trace is told to re-check files instead of trusting memory, because you may have changed them in between. `/clear` starts a fresh conversation. Memory lasts only for the session; it is not saved.

Why not keep one long model conversation? It would grow without limit, mix results from different tasks, and make it unclear what `trace undo` should restore. See [Design decisions](/docs/decisions).

## Slash commands and skills

Type `/` to open a menu of every command and skill. Details are on [Slash commands and skills](/docs/commands).

## One-shot use from the shell

You don't have to open the chat:

```bash
trace "the checkout test fails"                # shorthand for trace run "..."
trace run "the checkout test fails" --mode plan
trace run -f issue.md                          # read a long report from a file
```

## Keys and interrupts

| Key | Does |
|---|---|
| Ctrl-C | cancels the running task (any running command is stopped) |
| Ctrl-D, or `/exit` | leaves the chat |

## Outcomes you'll see

| Status | Meaning |
|---|---|
| `verified_fix` | Trace changed code and its own test run passed afterwards |
| `unverified_patch` | code was changed, but passing tests could not confirm it; the reason is shown |
| `diagnosed` | the root cause is explained; no verified change was made ("Diagnosis only") |
| `answered` | you asked a question and got an answer |
| `no_fix_needed` | nothing was wrong |

More on what each one guarantees: [How "fixed" is proven](/docs/verification).
