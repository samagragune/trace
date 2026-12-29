## Bring your own model

Trace has no model of its own and no server. It talks to the provider you choose, with your key. Six provider types are built in:

| id | API key | Key variable | Default endpoint |
|---|---|---|---|
| `gemini` | required | `GEMINI_API_KEY` | the library default |
| `groq` | required | `GROQ_API_KEY` | the library default |
| `openrouter` | required | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` |
| `nvidia_nim` | required | `NVIDIA_API_KEY` | `https://integrate.api.nvidia.com/v1` |
| `ollama` | none | none | `http://localhost:11434` |
| `openai_compatible` | optional | any variable you name | required: `--base-url` |

`openai_compatible` covers LM Studio, vLLM, llama.cpp server, a LiteLLM proxy or a company gateway. With Ollama or a local OpenAI-compatible server, nothing leaves your machine.

## Profiles

A profile is a named choice of provider, model and settings. You can keep several and switch between them.

```bash
trace config set-profile gem   -p gemini     -m gemini-3.5-flash-lite
trace config set-profile local -p ollama     -m qwen2.5-coder:7b
trace config set-profile work  -p openai_compatible -m qwen2.5-coder-32b \
      --base-url https://llm.corp/v1 --api-key-env CORP_LLM_KEY

trace config use gem          # make it the active profile
trace config test             # one tiny real request to the active profile
trace run "..." --profile local
```

In the chat, `/model` lists profiles and `/model local` switches for the session.

## Which model?

The agent needs a model that supports **tool calling**. `trace config test` tells you whether the model reports it.

Suggested models are hints only; any model name the provider accepts will work. These are the suggestions built into Trace:

| Provider | Suggested |
|---|---|
| Gemini | `gemini-3.5-flash-lite`, `gemini-3-flash-preview`, `gemini-3.8-flash` |
| Groq | `llama-3.3-70b-versatile`, `openai/gpt-oss-120b` |
| OpenRouter | `qwen/qwen3-coder`, `openai/gpt-oss-120b` |
| NVIDIA NIM | `nvidia/nemotron-3.5-super-vl-120b-a12b`, `nvidia/nemotron-3.5-lightning-30b-a3b`, `qwen/qwen4-35b-a3b` |
| Ollama | `qwen2.5-coder:7b`, `llama3.1:8b` |

Most of Trace's live testing so far used `gemini-3.5-flash-lite` and `gemini-3-flash-preview`. A task on a small project used roughly 40k to 60k tokens on Flash-Lite. Larger models will reason better and cost more; there are no published comparisons yet.

### NVIDIA NIM

Get a free key (it starts with `nvapi-`) at build.nvidia.com, then run `trace` and paste it, or set `NVIDIA_API_KEY`. The NIM suggestions were tested live with a free key (December 2026) on a review of four bugs hidden in deleted lines. Nemotron 3.5 Super found all four both times we ran it and answered in seconds, so it's the default. Lightning is faster but missed one bug on the second run. Qwen4 found all four the first time but then became very slow (25 to 90 seconds per call) and at times unavailable. Some catalogue models don't work on a free key: `nvidia/nemotron-3-ultra-550b-a55b` answers "not found for account", and Kimi, GLM, MiniMax and Step didn't answer within 90 seconds. Laguna XS 2.1 found the bugs but kept checking instead of finishing.

## Keys

The easy way: run `trace` and paste the key when it asks (or type `/key` in the chat to add or replace one). It is saved in `~/.trace/credentials.toml`, a file only you can read, separate from `config.toml`.

For a profile, Trace looks in this order:

1. the variable named by the profile's `api_key_env`, if set;
2. the provider's usual variable (`GEMINI_API_KEY` and so on);
3. the key you pasted (`~/.trace/credentials.toml`).

So an environment variable, if you set one, wins over a saved key. Keys are never written to `config.toml` or history, are redacted from all output, and are removed from the environment of every command the agent runs. Trace does not load `.env` files automatically, because that would also read the secrets of the project you're debugging. An OS keyring backend is planned.

## Errors and retries

Every provider error is turned into one of a few kinds: authentication, rate limit, timeout, unavailable, context window exceeded, malformed response. Retryable errors are retried up to the profile's `max_retries` (default 3), waiting as long as the server asks or 1s, 2s, 4s and so on. A wait longer than 60 seconds, such as an exhausted daily free-tier quota, is reported immediately instead of slept through.

Trace never silently switches to a different provider when one fails.

## Adding a provider in code

All six built-ins go through one adapter built on LiteLLM (pinned to an exact version and imported in exactly one module). A new provider type is a registry entry plus an adapter; the agent loop doesn't change. See [Architecture](/docs/architecture).
