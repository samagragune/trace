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

The installer puts Trace in its own isolated environment and makes the `trace` command work right away, in every terminal, including ones that are already open. Other ways to install are on the [Install](/docs/install) page.

## 2. Have a model key ready

Trace works with Google Gemini, Groq, OpenRouter, Ollama and any OpenAI-compatible server. Gemini is the default and has a free tier: get a key from [Google AI Studio](https://ai.google.dev/gemini-api/docs/api-key). With Ollama you need no key at all.

You don't set anything up in your shell: Trace asks for the key the first time you run it.

## 3. Run `trace` in your project

Open a terminal in the folder of the code you want help with (or `cd` into it) and type:

```bash
trace
```

The first time, setup asks two questions (press Enter to accept Gemini and the suggested model), then asks you to paste your key. The key isn't shown, is saved to `~/.trace/credentials.toml`, and is checked with one tiny request. If a key is already in your environment (for example `GEMINI_API_KEY`), Trace uses it and asks nothing. Then you get a chat prompt:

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
