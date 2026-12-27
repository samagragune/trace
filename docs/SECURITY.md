# Security

Core rule: **a model tool call is never authorization by itself.**

## Implemented ✅

### Authorization policy (`safety/permissions.py`)

| | READ | WRITE | EXECUTE | DESTRUCTIVE |
|---|---|---|---|---|
| **plan** | allow | deny | ask | deny |
| **confirm** (default) | allow | ask | ask | ask |
| **auto** | allow | allow | allow | ask |

The policy is a pure, fully tested table. In `confirm` mode every command currently asks, because
command risk classification does not exist yet (Phase 4).

### A project's `.env` never configures Trace (`providers/litellm_adapter.py`)
LiteLLM's default "DEV" mode runs `dotenv.load_dotenv()` on import, which would copy the current
project's `.env` into Trace's own environment: a repository could set a provider base URL (and so
receive the user's key) or other `LITELLM_*` options, and its values would reach every command Trace
runs. Trace sets `LITELLM_MODE=PRODUCTION` (unless the user set `LITELLM_MODE` themselves) before
the one import of LiteLLM. A regression test runs the import in a folder with a planted `.env`.

### Project boundary (`safety/paths.py`)
`resolve_in_project(root, path)` resolves symlinks and `..` **before** checking containment, so the
following are all rejected:
- relative traversal (`../x`)
- absolute paths outside the root
- symlinks that point outside the root
- paths on another Windows drive
- empty paths and paths containing null bytes

Every filesystem tool must use it.

### Sensitive files
`is_sensitive_path` flags `.env*`, private keys (`*.pem`, `*.key`, `id_rsa*`, ...), `.netrc`,
`.npmrc`, `.pypirc`, `credentials.json` and `secrets.*`. Phase 2 tools will require explicit
approval before sending these to a model.

### Credentials
- Never stored in `config.toml`. Unknown fields and credential-like `options` keys are rejected
  when config is loaded and when it is saved.
- Held only as `SecretStr` (masked in `repr`, `str` and `model_dump`). `ResolvedCredential.__repr__`
  omits the key.
- `trace status` reports *where* a key was found, never its value (tested).
- No key is stored in SQLite (no SQLite yet; this rule applies when it arrives).

### Test isolation
The test suite redirects `TRACE_HOME` and clears provider key variables for every test, so tests
cannot read or modify a developer's real configuration or keys.

### Redaction ✅ (Build 002)
`safety/redaction.py` replaces the active API key verbatim, plus common key formats (Google `AIza…`,
Groq `gsk_…`, OpenRouter, `sk-…`, GitHub, AWS, PEM private keys, bearer tokens), with `[REDACTED]`.
`RedactingSink` applies it to **every** event before it reaches the terminal or `history.db`.
Provider error messages are redacted by the adapter as well.

### Approvals ✅ (Build 002)
Actions the policy marks ASK prompt in the terminal (default: **no**). When stdin isn't a
terminal (CI, pipes), every ASK becomes a denial (`DenyAllApprover`). Denials are reported to the
model as `status: denied` so it can change approach.

### Project secrets are not sent to the model (Build 003)
Tool output is redacted for credential patterns before it reaches the model, which is told when that happens (ADR-017). The opening context is redacted too, and never reads sensitive files.

### Read-only agent
Build 002's tools are read-only. `read_file` refuses sensitive files, `search_code` skips them, and
both enforce the project boundary.

### Code changes and commands ✅ (Build 004)
- **Backups and undo (ADR-030).** The first change to any file is preceded by a backup;
  `trace undo` restores everything, and never overwrites a file the user edited afterwards unless
  `--force`. Without a checkpoint store, editing tools aren't offered.
- **Uncommitted user work (ADR-032).** Files with uncommitted git changes at task start need
  explicit approval to change, even in auto mode; without a terminal they are denied.
- **Commands (ADR-031).** No shell. Classified before authorization: SAFE (tests, linters, read-only
  git) runs; NORMAL asks in confirm and plan; DESTRUCTIVE always asks; BLOCKED never runs (`sudo`,
  disk tools, `git push`, `npm publish`, nested shells).
- **Binding denials: the write guard (ADR-033).** Every command runs with guarded files (uncommitted
  work + denied files) backed up and the project fingerprinted; guarded files changed by a command
  are restored and the attempt counts as a violation (3 → `SAFETY_VIOLATION`). Found and fixed live:
  the model tried to bypass a denied edit with `python -c`.
- **Process hygiene.** Timeouts kill the whole process tree; Ctrl-C cancels running commands;
  stdin is closed; Trace's provider key variables are removed from every child environment.
- **Verification can't be faked (ADR-029).** "Fixed" requires Trace's own passing test run after the
  last change.

### Saved keys ✅ (Build 010)
- A key pasted into the setup or `/key` is stored in `~/.trace/credentials.toml`: created 0600
  (owner-only) on POSIX; on Windows it sits in the user's profile, which other standard users can't
  read. Written atomically, never echoed while typing (getpass), never in `config.toml` (still
  structurally secret-free, ADR-019) or history, redacted like any key, and scrubbed from the
  environment of commands the agent runs. An environment variable still takes precedence.
- Threat model unchanged from `~/.aws/credentials`-style files: anything running as the user can read
  it. An OS keyring backend can replace it behind the `CredentialStore` protocol.

### Skills, chat input and the installer ✅ (Build 010)
- A skill (`/fix`, or a Markdown file in `.trace/skills/` or `~/.trace/skills/`) is only text sent
  to the model, with the same trust as any file in the repository. It gets no extra tools or
  permissions. Its `mode` can only make a run stricter than the session's mode, so `mode: auto` in a
  cloned repository cannot switch approvals off. Chat commands can't be replaced by skills.
- The chat keeps input history in memory only; pasted secrets are never written to disk by it.
- In the chat, a plain first reply ends the turn as `answered`: nothing was read or changed, so it
  makes no claim about the code. Verified-fix rules are unchanged.
- `install.sh` / `install.ps1` install from GitHub into an isolated environment (uv, pipx or a
  private venv). Piping a script into a shell is a trust decision: both are short and commented,
  and `pipx install git+https://github.com/samagragune/trace` is the documented manual route.

## Running Trace under an evaluation harness (Builds 008-009)

The SWE-bench integration (`integrations/swebench/`) relies on these existing properties:
without a TTY every approval is a denial, recorded in history; `TRACE_HOME` keeps configuration,
history and checkpoints per run; a profile's `base_url` can point at a credential broker so the real
API key never enters Trace's process. What Trace does **not** provide is a sandbox: its file tools
run in its own process and the commands it runs run as the invoking user. Untrusted repositories
must therefore run with Trace itself inside a container or VM, never with only the commands
containerised; `trace-swebench predict` refuses to run outside a container unless the user passes
`--allow-host-execution`.

`delete_file` (Build 009): deleting a file Trace created earlier in the same task is a WRITE; deleting
any file that existed before the task stays DESTRUCTIVE and always needs approval.

## Planned 🔜

| Control | Phase |
|---|---|
| OS keyring credential store | 1 (deferred) |
| Sandboxing commands (outside-project files, network) | 6 (P-9) |
| Undo for files changed by commands | later |

## Known risk
Prompt injection: repository content read by Trace is sent to the model and could contain
instructions. The defense is structural. The model can only *propose* actions, and the policy above
decides what runs. Phase 2 should also mark tool output clearly as untrusted data in prompts.
