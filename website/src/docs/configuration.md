## Where configuration lives

Everything is in `~/.trace/config.toml`, or `$TRACE_HOME/config.toml` if you set `TRACE_HOME`. You rarely need to edit it by hand: the first-run setup and the `trace config` commands write it for you. It never contains a key.

## A complete example

```toml
schema_version = 1
active_profile = "gem"

[profiles.gem]
provider = "gemini"                # gemini | groq | openrouter | ollama | openai_compatible
model = "gemini-3.5-flash-lite"
base_url = "..."                   # optional; required for openai_compatible
api_key_env = "MY_KEY_VAR"         # optional: read the key from this variable
timeout_seconds = 60.0             # more than 0, at most 600
max_retries = 3                    # 0 to 10, for retryable errors only
options = { temperature = 0.2 }    # passed through to the provider

[agent]
execution_mode = "confirm"         # plan | confirm | auto
max_iterations = 30
command_timeout_seconds = 60.0     # per command or test run; the process tree is killed on timeout
max_output_chars = 20000           # tool output is cut to this (keeping the head and the tail)
max_retry_attempts = 3             # failed post-edit test runs allowed before the task stops
test_command = "python -m pytest"  # optional: override the detected test command
system_prompt_file = "brain.md"    # optional: replace the agent's system prompt

[storage]
history_retention_days = 90        # pruned at the start of each run; omit to keep forever
```

## Settings that matter most

| Setting | Default | Notes |
|---|---|---|
| `execution_mode` | `confirm` | also `trace config set-mode <mode>` |
| `max_iterations` | 30 | model turns per task; `trace run --max-iterations N` for one run |
| `test_command` | detected | the command Trace runs to verify a fix; `--test-command` for one run |
| `max_retry_attempts` | 3 | stops a task that keeps failing its own tests |
| `command_timeout_seconds` | 60 | per command |
| `system_prompt_file` | none | a custom "brain" |

## What is rejected

Configuration is validated when it is loaded and when it is saved. These are refused:

- unknown fields, so `api_key = "..."` can't be stored by mistake;
- credential-like keys in `options` (`api_key`, `token`, `secret`, `password` and similar);
- URLs that aren't http or https, blank model names and unknown providers;
- a `schema_version` newer than this Trace understands.

## A custom brain

The agent's instructions live in a system prompt. Set `[agent] system_prompt_file` to a Markdown file to replace it. The guarantees (authorization, the verified-fix rule, limits) are enforced in code and don't depend on the prompt, so a custom brain can change how Trace investigates but not what it is allowed to do.

## Test command detection

Trace detects your languages, package managers, frameworks and test framework, and picks a likely test command (for example `python -m pytest`). If it guesses wrong, or your tests need flags, set `test_command`. Test output is summarised for pytest, jest, vitest, mocha, unittest, cargo, go and maven.

## Commands

```bash
trace config providers         # the provider types Trace knows
trace config show              # the current configuration
trace config set-profile NAME -p PROVIDER -m MODEL [--base-url URL] [--api-key-env VAR]
                               [--timeout S] [--max-retries N] [-o key=value] [--no-activate]
trace config use NAME
trace config remove-profile NAME
trace config set-mode plan|confirm|auto
trace config test [NAME]
```

Your own skills live in `.trace/skills/` (per project) and `~/.trace/skills/` (everywhere). See [Slash commands and skills](/docs/commands#custom-skills).
