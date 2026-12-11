Trace is an open-source debugging agent that runs in your terminal, on your machine. You describe what's broken in plain language. Trace investigates the project, finds the root cause, makes the smallest change that fixes it, and runs your tests itself before it reports anything as fixed.

It uses the model provider you choose, with your own key. There is no Trace account and no Trace server. If you use a local model through Ollama or another OpenAI-compatible server, nothing leaves your machine.

```bash
curl -fsSL https://trace-debugger.vercel.app/install.sh | sh
cd my-project
trace
```

## What it does

- **Fixes bugs you describe.** `trace "the checkout test fails"` reproduces the failure, reads and searches the code, records hypotheses with `file:line` evidence, edits the code, and reruns the tests.
- **Answers questions about your code.** Ask "where is the retry logic for payments?" and you get an answer, not a bug report.
- **Finds bugs on its own.** `trace scan` runs your tests and the analysers your project already uses, reads recent tracebacks from logs, and fixes the problems it can prove.
- **Reads stack traces.** Python, JavaScript/Node, Java/Kotlin, Go, Rust and Ruby traces are parsed and mapped onto your files, including paths from a CI machine.

## The rules it works by

These are enforced in code, not in the prompt, so a bad model answer can't switch them off.

| Rule | What it means |
|---|---|
| A tool call is a request | The model proposes actions. Trace's safety policy and, when needed, you decide what runs. |
| Fixed means verified | "Fixed" is accepted only after a code change followed by a passing test run that Trace executed itself. |
| Everything is undoable | Every file Trace edits is backed up first. `trace undo` restores them. |
| Your work is protected | Files with uncommitted git changes need your explicit approval, even in `auto` mode. |
| No shell | Commands run without a shell, are classified by risk, and some never run at all. |
| Keys stay private | Never written to config or history, redacted from output, removed from every command's environment. |

## What it is not

Trace is not a hosted service, an IDE plugin or an autocomplete tool. It does not commit or push for you. It is a single CLI that works on the project in the current folder, one task at a time, and tells you exactly what it did.

## Where to go next

- New here: [Quickstart](/docs/quickstart), then [Talking to Trace](/docs/chat).
- Choosing a model: [Choosing a model](/docs/models).
- Curious how it works inside: start with [Architecture](/docs/architecture) and [How "fixed" is proven](/docs/verification).
- The full history of how it was built: [Build log](/docs/build-log).

Trace is MIT licensed. Source: [github.com/samagragune/trace](https://github.com/samagragune/trace).
