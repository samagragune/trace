## 1. Install

You need Python 3.11 or newer (or [uv](https://docs.astral.sh/uv/), which brings its own).

**macOS, Linux, WSL:**

```bash
curl -fsSL https://trace-debugger.vercel.app/install.sh | sh
```

**Windows (PowerShell):**

```powershell
irm https://trace-debugger.vercel.app/install.ps1 | iex
```

The installer puts Trace in its own isolated environment and makes the `trace` command available (if a folder needs adding to your PATH, it says so). Other ways to install are on the [Install](/docs/install) page.

## 2. Get a model key

Trace works with Google Gemini, Groq, OpenRouter, Ollama and any OpenAI-compatible server. Pick one:

| Provider | Key | Get started |
|---|---|---|
| Google Gemini | `GEMINI_API_KEY` | a key from Google AI Studio |
| Groq | `GROQ_API_KEY` | a key from the Groq console |
| OpenRouter | `OPENROUTER_API_KEY` | a key from openrouter.ai |
| Ollama | none | a local model, e.g. `ollama pull qwen2.5-coder:7b` |

Keys are read from environment variables. Set one in your shell:

```bash
export GEMINI_API_KEY=...          # PowerShell: $env:GEMINI_API_KEY = "..."
```

## 3. Run `trace` in your project

```bash
cd my-project
trace
```

The first time, a short guided setup asks for your provider and model, checks that your key is found, and offers to send one tiny test request. Then you get a chat prompt:

```text
trace > the checkout test fails with ValueError: order total cannot be negative
```

Trace reproduces the failure, looks for the cause, and proposes a fix. In the default `confirm` mode it shows you the diff and waits for a yes before changing a file. When it's done you'll see a status line such as:

```text
Status: completed (verified_fix)
Files changed: shop/discounts.py
Originals are backed up. Undo all changes: trace undo df16d42a
```

## 4. Things to try next

```text
trace > where is the retry logic for payments?
trace > /review
trace > /scan report
trace > /mode auto
```

- Ask questions in plain language; follow-ups remember the conversation.
- Type `/` to see every command and skill. See [Slash commands and skills](/docs/commands).
- Learn what each mode allows: [Modes, approvals and undo](/docs/modes).

You don't have to open the chat. From your shell:

```bash
trace "the checkout test fails"          # same as: trace run "the checkout test fails"
trace scan --report-only                 # list bugs Trace can find, change nothing
```
