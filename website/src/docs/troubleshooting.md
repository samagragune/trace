## Installing

**The installer stops because Python is missing or too old.** Trace needs Python 3.11 or newer. Install a current Python from python.org or your package manager, then rerun the installer.

**Ubuntu or Debian says `ensurepip is not available` / `apt install python3-venv`.** You don't need to install anything: the installer handles this by creating the environment without pip and adding pip from PyPA's official `pip.pyz`. If that download is blocked on your network, run `sudo apt install python3-venv` and rerun the installer.

**On Linux, `trace` works only in a new terminal.** The installer puts `trace` in `~/.local/bin`. Ubuntu adds that folder to your PATH when a shell starts, but only if it already existed. Open a new terminal, or run `exec $SHELL -l`.

**`trace: command not found` after installing.** Open a new terminal so your PATH is re-read. Terminals inside VS Code, Cursor or an already-open Windows Terminal keep the old PATH until you fully restart that app; on Windows you can reload it in place with `$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')`. If the installer printed a line to add to your PATH (for example `~/.local/bin`), add it to your shell profile. If you installed with pipx, `pipx ensurepath` adds its directory to PATH.

**The installer was stopped before it finished.** If it was interrupted after downloading, Trace may be installed but not on your PATH. Run the installer again: it reuses what is already there and finishes the PATH step. On Windows you can check with `& "$HOME\.trace\venv\Scripts\trace.exe" --version`.

**`trace` runs a different program.** Some Linux distributions ship a `trace` tool (from bcc, or `perf trace`). Check with `which trace` (or `Get-Command trace` in PowerShell), put Trace's directory first on your PATH, or use `python -m trace_agent` from the environment Trace is installed in.

## Keys and models

Start with:

```bash
trace status          # which profile is active, and where the key was found
trace config test     # one tiny real request
```

| `config test` says | What to do |
|---|---|
| needs an API key: set the `GEMINI_API_KEY` environment variable | set the variable in the shell you run Trace from, or name another variable with `--api-key-env` |
| AUTHENTICATION FAILED | the key is wrong or revoked; the provider's own message is shown |
| MODEL NOT FOUND | check the model name; some older models are no longer offered to new users |
| RATE LIMITED | wait the time shown, or switch models; a free tier with `limit: 0` has no quota for that model |
| OK, but no tool calling | pick another model; the agent needs tool calling |

Trace doesn't load `.env` files. Export the key in your shell, or set it in your shell profile.

A wait longer than 60 seconds (for example, an exhausted daily quota) is reported immediately instead of slept through. Trace never switches provider on its own.

## Tasks

**It keeps asking for approval.** That's `confirm` mode, the default. Use `/mode auto` or `--mode auto` to let it edit and run commands without asking. Destructive actions, and files with your uncommitted changes, still ask.

**Everything is denied in CI or a script.** Without a terminal, every approval request is answered "no". Use `--mode auto` for unattended runs; anything that still needs approval will be denied and recorded.

**It says the patch is NOT verified (`unverified_patch`).** Trace changed code but couldn't confirm it with passing tests, often because dependencies aren't installed or no test command was found. Review the change, or set `--test-command` / `[agent] test_command` and run again.

**It ran the wrong test command.** Set `[agent] test_command` in config, or pass `--test-command` for one run.

**A command with a pipe or `&&` fails.** Commands run without a shell, on purpose. Ask for the steps separately.

**The task stopped with `NO_PROGRESS`.** The model repeated the same call, kept replying without acting, or failed its own tests too many times. Rephrase with more detail (the error text, the file, how to reproduce), or try a stronger model.

**The task stopped at the iteration limit.** Large investigations may need more turns: `--max-iterations 50`.

**`SAFETY_VIOLATION`.** The model tried blocked commands, or tried to change protected files through commands, three times. Nothing protected was changed; the write guard restored it.

## Undo

**`trace undo` skipped a file.** You edited it after Trace did. Use `trace undo --force` to restore Trace's backup anyway.

**A file changed by a command wasn't restored.** `trace undo` covers changes made by Trace's editing tools. Files a command changed are listed in the report; restore them with git.

## Looking at what happened

```bash
trace history
trace history show <id> --full
```

Every tool call, decision, approval, denial and result is in the log, with secrets redacted. In the chat, `/verbose` shows model text, tool output and diffs as they happen.

Still stuck? [Open an issue](https://github.com/samagragune/trace/issues) with the output of `trace history show <id>`.
