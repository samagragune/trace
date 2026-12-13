"""The interactive interface: what the user meets when they run ``trace``.

* **Welcome screen**: wordmark, project (language, test command, git state), provider/model,
  execution mode and whether the API key is found, plus a few example prompts.
* **First-run setup**: if no provider profile exists, a short guided setup (provider -> model ->
  key check -> optional live connection test) instead of a dead-end error.
* **Chat**: each message runs the agent in the current project. The session remembers earlier
  turns (request, outcome, files changed) and passes a compact summary to the next task, so
  follow-ups ("now also handle silver customers", "why did you change that?") work.
  A plain first reply (no tool call) is a conversational answer: "hi" doesn't start an investigation.
* **Slash menu**: typing ``/`` lists every command and skill (``prompt_input``). Commands:
  /help /mode /model /status /undo /scan /history /skills /verbose /clear /exit.
* **Skills**: prompt templates run with a slash (``/fix``, ``/explain``, ``/review``, ``/test``, ``/why``
  plus custom Markdown skills from ``~/.trace/skills`` and ``.trace/skills``; see ``skills``).

Everything that touches the outside world (input, the task runner, the console) is injectable,
so the whole conversation is testable without a terminal or a model.
"""

from __future__ import annotations

import difflib
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from trace_agent import __version__
from trace_agent.agent.executor import Approver, DenyAllApprover
from trace_agent.agent.state import AgentTask, StopReason
from trace_agent.cli.prompt_input import MenuEntry, make_terminal_input
from trace_agent.cli.session import RunOptions
from trace_agent.cli.skills import Skill, effective_mode, load_skills
from trace_agent.errors import TraceError
from trace_agent.providers.registry import DEFAULT_PROVIDERS
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.storage.config import ProviderProfile, TraceConfig
from trace_agent.storage.config_store import ConfigStore
from trace_agent.storage.credentials import (
    CredentialSource,
    CredentialStore,
    FileCredentialStore,
    looks_like_api_key,
    resolve_credential,
)
from trace_agent.storage.paths import TracePaths

BRAND = "#FFF44F"  # lemon yellow (shared with the website)

WORDMARK = r"""
 _
| |_ _ __ __ _  ___ ___
| __| '__/ _` |/ __/ _ \
| |_| | | (_| | (_|  __/
 \__|_|  \__,_|\___\___|
"""

EXAMPLES = (
    "Checkout crashes with 'ValueError: order total cannot be negative'. Fix it.",
    "The test_login test started failing after yesterday's merge. Why?",
    "What does the payments module do, and where is the retry logic?",
)

# (name, aliases, argument hint, description). Chat commands; skills can't replace these.
COMMANDS: tuple[tuple[str, tuple[str, ...], str, str], ...] = (
    ("help", ("?",), "", "list commands and skills"),
    ("mode", (), "[plan|confirm|auto]", "show or change the execution mode for this session"),
    ("model", ("profile",), "[profile]", "list provider profiles, or switch to one for this session"),
    ("status", (), "", "project, provider, model, mode and key status"),
    ("undo", (), "[task]", "restore files changed by a task (default: the last one)"),
    ("scan", (), "[report]", "find bugs on your own; fixes proven ones unless 'report'"),
    ("history", (), "", "recent tasks"),
    ("skills", (), "", "list skills and where custom skills live"),
    ("key", (), "", "paste or replace the API key for the current model"),
    ("verbose", (), "", "toggle showing model text, tool output and diffs"),
    ("clear", (), "", "forget earlier turns (start a fresh conversation)"),
    ("exit", ("quit", "q"), "", "leave (Ctrl-D works too; Ctrl-C cancels a running task)"),
)
COMMAND_NAMES = frozenset(n for name, aliases, _, _ in COMMANDS for n in (name, *aliases))
CHAT_PROMPT = f"\n[bold {BRAND}]trace[/bold {BRAND}] [dim]>[/dim] "
MODE_VALUES = (
    ("plan", "investigate only, never change files"),
    ("confirm", "ask before changing files or running commands"),
    ("auto", "change files and run commands; destructive actions still ask"),
)

MAX_MEMORY_TURNS = 6

RunFn = Callable[..., AgentTask]
InputFn = Callable[[str], str]


@dataclass
class Turn:
    request: str
    outcome: str
    summary: str
    changed_files: list[str] = field(default_factory=list)
    task_id: str = ""


@dataclass
class SessionMemory:
    turns: list[Turn] = field(default_factory=list)

    def add(self, request: str, task: AgentTask) -> None:
        changed = [c["path"] for c in task.changed_files] + list(task.command_changed_files)
        reason = task.stop_reason.value if task.stop_reason else task.status.value
        self.turns.append(Turn(request, reason, (task.summary or "").strip(), changed, task.id))

    def render(self) -> str | None:
        if not self.turns:
            return None
        lines = []
        for i, turn in enumerate(self.turns[-MAX_MEMORY_TURNS:], start=1):
            summary = turn.summary if len(turn.summary) <= 600 else turn.summary[:600] + "..."
            lines.append(f"{i}. User: {turn.request.strip()}")
            lines.append(f"   Outcome: {turn.outcome}. {summary}")
            if turn.changed_files:
                lines.append(f"   Files changed: {', '.join(turn.changed_files)}")
        return "\n".join(lines)

    def clear(self) -> None:
        self.turns.clear()


def _default_run(*args, **kwargs) -> AgentTask:  # noqa: ANN002, ANN003
    from trace_agent.cli.session import run_task

    return run_task(*args, **kwargs)


class ChatSession:
    def __init__(
        self,
        console: Console,
        store: ConfigStore,
        project_root: Path,
        *,
        input_fn: InputFn | None = None,
        run_fn: RunFn | None = None,
        approver_factory: Callable[[], Approver] | None = None,
        home: Path | None = None,
        secret_input_fn: InputFn | None = None,
        credentials: CredentialStore | None = None,
    ) -> None:
        self.console = console
        self.store = store
        self.project_root = project_root.resolve()
        self.home = home or TracePaths.from_env().home
        self.credentials: CredentialStore = credentials or FileCredentialStore(self.home / "credentials.toml")
        self._secret_input_override = secret_input_fn
        self._input_override = input_fn
        self.input_fn: InputFn = input_fn or (lambda prompt: console.input(prompt))
        self.skills: dict[str, Skill] = {}
        self.run_fn = run_fn or _default_run
        self.approver_factory = approver_factory or self._default_approver
        self.memory = SessionMemory()
        self.mode: ExecutionMode | None = None  # session override; None = config default
        self.profile: str | None = None  # session override; None = active profile
        self.verbose = False
        self.config = TraceConfig()
        self.scan_provider = None  # tests inject a scripted model here; None = build from config

    # ------------------------------------------------------------------ entry point

    def start(self) -> int:
        try:
            self.config = self.store.load_or_default()
        except TraceError as exc:
            self.console.print(f"[red]Error:[/red] {escape(str(exc))}", soft_wrap=True)
            return 1
        self._load_skills()
        if self._input_override is None:
            terminal = make_terminal_input(
                self.console, self.menu_entries, self._menu_values, self._toolbar, chat_prompt=CHAT_PROMPT
            )
            if terminal is not None:
                self.input_fn = terminal
        if self.config.active_profile is None and not self._setup_wizard():
            return 1
        self._repair_key_in_model_field()
        if not self._ensure_key():
            return 1
        self._welcome()
        while True:
            try:
                line = self.input_fn(CHAT_PROMPT).strip()
            except (EOFError, KeyboardInterrupt):
                self.console.print("\n[dim]Bye.[/dim]")
                return 0
            if not line:
                continue
            if line.startswith("/"):
                if not self._command(line):
                    self.console.print("[dim]Bye.[/dim]")
                    return 0
                continue
            self._chat(line)

    # ------------------------------------------------------------------ screens

    def _welcome(self) -> None:
        from trace_agent.context.project import detect_project

        info = detect_project(self.project_root)
        name, profile = self.config.get_profile(self.profile)
        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="dim", no_wrap=True)
        grid.add_column()
        lang = ", ".join(s.name for s in info.languages[:3]) or "no source files detected"
        git = "not a git repository"
        if info.git is not None:
            git = f"branch {info.git.branch or '?'}, " + ("clean" if not info.git.dirty else f"{info.git.modified} modified, {info.git.untracked} untracked")
        grid.add_row("project", escape(str(self.project_root)))
        grid.add_row("detected", escape(f"{lang} | tests: {info.test_command or 'none detected'} | git: {git}"))
        grid.add_row("model", escape(f"{profile.model} via {profile.spec().display_name} (profile {name})"))
        grid.add_row("mode", self._mode_text())
        grid.add_row("api key", self._key_text(name, profile))
        body = Table.grid()
        body.add_row(f"[bold {BRAND}]{escape(WORDMARK.strip(chr(10)))}[/bold {BRAND}]")
        body.add_row(f"[dim]v{__version__}  Describe what's broken. Trace investigates, fixes and verifies.[/dim]\n")
        body.add_row(grid)
        self.console.print(Panel(body, border_style=BRAND, padding=(1, 2)))
        self.console.print("[dim]Try:[/dim]")
        for example in EXAMPLES:
            self.console.print(f"  [dim]-[/dim] {escape(example)}", soft_wrap=True)
        self.console.print(
            "[dim]Just type: describe a problem or ask a question. Type / for commands and skills "
            "(/help lists them). Ctrl-C cancels a running task.[/dim]"
        )

    def _mode_text(self) -> str:
        mode = self.mode or self.config.agent.execution_mode
        meaning = {
            ExecutionMode.PLAN: "investigate only, never change files",
            ExecutionMode.CONFIRM: "asks before changing files or running commands",
            ExecutionMode.AUTO: "changes files and runs commands; destructive actions still ask",
        }[mode]
        return f"[bold]{mode.value}[/bold] [dim]({meaning})[/dim]"

    def _key_text(self, name: str, profile: ProviderProfile) -> str:
        resolved = resolve_credential(name, profile, store=self.credentials)
        return {
            CredentialSource.ENVIRONMENT: f"[green]found[/green] [dim]({resolved.env_var})[/dim]",
            CredentialSource.STORE: "[green]saved[/green] [dim](/key to change it)[/dim]",
            CredentialSource.NOT_REQUIRED: "not needed",
            CredentialSource.ABSENT_OPTIONAL: "none (optional)",
            CredentialSource.MISSING: "[red]missing[/red] [dim](type /key to add it)[/dim]",
        }[resolved.source]

    # ------------------------------------------------------------------ first-run setup

    def _setup_wizard(self) -> bool:
        """First run: pick a model and get a key in, with as few questions as possible.

        A key already present (environment variable or saved earlier) picks its provider and the
        suggested model with no questions. Otherwise: provider (Enter = Gemini), model (Enter =
        suggested), then paste the key; it is saved, never shown, and tested with one tiny request.
        """
        c = self.console
        c.print(Panel(
            f"[bold {BRAND}]Welcome to Trace[/bold {BRAND}]\n"
            "Let's connect a model. Trace runs locally and uses your own provider key; no account needed.",
            border_style=BRAND,
        ))
        specs = list(DEFAULT_PROVIDERS)
        for spec in specs:  # a key that is already there decides everything
            if spec.api_key.value == "required" and (
                (spec.api_key_env and os.environ.get(spec.api_key_env, "").strip()) or self.credentials.get(spec.id)
            ):
                model = spec.suggested_models[0] if spec.suggested_models else ""
                where = spec.api_key_env if os.environ.get(spec.api_key_env or "", "").strip() else "saved earlier"
                c.print(f"Found your {escape(spec.display_name)} key ({escape(where)}). Using [bold]{escape(model)}[/bold].")
                return self._save_profile(spec, ProviderProfile(provider=spec.id, model=model)) and self._verify(spec.id)

        for i, spec in enumerate(specs, start=1):
            key = {"required": "API key", "optional": "key optional", "none": "no key, runs locally"}[spec.api_key.value]
            c.print(f"  [bold]{i}[/bold]. {escape(spec.display_name)} [dim]({key})[/dim]")
        try:
            choice = self._ask(f"Provider [1-{len(specs)}], Enter for 1", default="1")
            index = int(choice) - 1
            if not 0 <= index < len(specs):
                raise ValueError
        except ValueError:
            c.print("[red]Please enter one of the listed numbers. Run `trace` again to retry.[/red]")
            return False
        except (EOFError, KeyboardInterrupt):
            return False
        spec = specs[index]
        try:
            default_model = spec.suggested_models[0] if spec.suggested_models else ""
            model = self._ask("Model, Enter for the suggested one", default=default_model)
            if looks_like_api_key(model):  # a key pasted one prompt too early: use it as the key
                self.credentials.set(spec.id, model)
                c.print(f"That looks like your API key, so I saved it as the key and will use [bold]{escape(default_model)}[/bold].")
                model = default_model
            base_url = self._ask("Endpoint URL (e.g. http://localhost:1234/v1)") if spec.base_url_required else None
            profile = ProviderProfile(provider=spec.id, model=model, base_url=base_url or None)
        except (EOFError, KeyboardInterrupt):
            return False
        except ValueError as exc:
            c.print(f"[red]That configuration isn't valid: {escape(str(exc).splitlines()[0])}[/red]")
            return False
        return self._save_profile(spec, profile) and self._ensure_key() and self._verify(spec.id)

    def _repair_key_in_model_field(self) -> None:
        """Earlier setups could save a key pasted at the "Model" prompt as the model name (found
        live). Move it to the credential store, where keys belong, and restore a real model."""
        changed = False
        for name, profile in list(self.config.profiles.items()):
            if not looks_like_api_key(profile.model):
                continue
            spec = profile.spec()
            if not self.credentials.get(name):
                self.credentials.set(name, profile.model)
            model = spec.suggested_models[0] if spec.suggested_models else "default"
            self.config = self.config.with_profile(
                name, profile.model_copy(update={"model": model}), activate=name == self.config.active_profile
            )
            changed = True
            self.console.print(
                f"[yellow]Fixed your setup:[/yellow] an API key had been saved as the model name for "
                f"{escape(spec.display_name)}. It's now stored as the key, and the model is "
                f"[bold]{escape(model)}[/bold].",
                soft_wrap=True,
            )
        if changed:
            self.store.save(self.config)

    def _save_profile(self, spec, profile: ProviderProfile) -> bool:  # noqa: ANN001
        self.config = self.config.with_profile(spec.id, profile, activate=True)
        self.store.path.parent.mkdir(parents=True, exist_ok=True)
        self.store.save(self.config)
        return True

    def _ensure_key(self) -> bool:
        """If the active profile needs a key and none is set, ask for it right here."""
        name, profile = self.config.get_profile(self.profile)
        if resolve_credential(name, profile, store=self.credentials).source is not CredentialSource.MISSING:
            return True
        return self._ask_for_key(name, profile)

    def _ask_for_key(self, name: str, profile: ProviderProfile) -> bool:
        c = self.console
        spec = profile.spec()
        c.print(f"\nTrace needs your {escape(spec.display_name)} API key.", soft_wrap=True)
        if spec.docs_url:
            c.print(f"Get one here (free): [bold]{escape(spec.docs_url)}[/bold]", soft_wrap=True)
        try:
            key = self._secret_input("Paste it and press Enter (it won't be shown): ").strip().strip("\"'")
        except (EOFError, KeyboardInterrupt):
            return False
        if not key:
            c.print("No key entered. Run `trace` again when you have one.")
            return False
        self.credentials.set(name, key)
        c.print(f"[green]Saved.[/green] [dim]Stored for you in {escape(str(getattr(self.credentials, 'path', 'the credential store')))}; "
                "type /key in the chat to change it.[/dim]", soft_wrap=True)
        return True

    def _secret_input(self, prompt: str) -> str:
        if self._secret_input_override is not None:
            return self._secret_input_override(prompt)
        if self._input_override is None and sys.stdin.isatty():
            import getpass

            return getpass.getpass(prompt)
        return self.input_fn(prompt)

    def _verify(self, name: str) -> bool:
        """One tiny request, so a wrong key or model shows up now, not in the middle of a task.

        A rejected key that the user pasted is asked for once more. Either way the chat opens:
        /status and /key are there to fix the rest.
        """
        from trace_agent.providers.errors import MissingCredentialError, ProviderAuthError

        ok, error = self._connection_test()
        if ok or not isinstance(error, ProviderAuthError) or isinstance(error, MissingCredentialError):
            return True
        profile_name, profile = self.config.get_profile(self.profile)
        if self.credentials.get(profile_name):
            self.console.print("That key was rejected. Let's try once more.")
            self.credentials.delete(profile_name)
            if self._ask_for_key(profile_name, profile):
                self._connection_test()
        return True

    def _ask(self, label: str, default: str = "") -> str:
        suffix = f" [dim]({escape(default)})[/dim]" if default else ""
        answer = self.input_fn(f"{label}{suffix}: ").strip()
        return answer or default

    def _connection_test(self) -> tuple[bool, Exception | None]:
        from trace_agent.cli.session import build_provider
        from trace_agent.providers.errors import ProviderError

        try:
            provider = build_provider(self.config, profile=self.profile, store=self.credentials)
            with self.console.status("checking the connection to the model"):
                provider.check_connection()
        except (TraceError, ProviderError) as exc:
            self.console.print(f"[red]Connection test failed:[/red] {escape(str(exc))}", soft_wrap=True)
            return False, exc
        self.console.print("[green]Connected.[/green]")
        return True, None

    # ------------------------------------------------------------------ chat

    def _chat(self, message: str, *, mode: ExecutionMode | None = None, request: str | None = None) -> None:
        from trace_agent.cli.render import render_final_report

        options = RunOptions(
            project_root=self.project_root,
            mode=mode or self.mode,
            profile=self.profile,
            verbose=self.verbose,
            conversational=True,
        )
        try:
            task = self.run_fn(
                message,
                self.config,
                options,
                console=self.console,
                approver=self.approver_factory(),
                session_context=self.memory.render(),
            )
        except TraceError as exc:
            self.console.print(f"[red]Error:[/red] {escape(str(exc))}", soft_wrap=True)
            return
        self.console.print()
        render_final_report(self.console, task)
        self.memory.add(request or message, task)

    def _default_approver(self) -> Approver:
        from trace_agent.cli.render import TerminalApprover

        return TerminalApprover(self.console) if sys.stdin.isatty() else DenyAllApprover()

    # ------------------------------------------------------------------ slash commands

    def _command(self, line: str) -> bool:
        """Handle a slash command. Returns False when the session should end."""
        parts = line.split()
        name, args = parts[0].lower(), parts[1:]
        c = self.console
        if name in ("/exit", "/quit", "/q"):
            return False
        if name in ("/", "/help", "/?"):
            self._print_help()
        elif name == "/skills":
            self._print_skills()
        elif name == "/key":
            profile_name, profile = self.config.get_profile(self.profile)
            if profile.spec().api_key.value == "none":
                c.print(f"{escape(profile.spec().display_name)} doesn't use a key.")
            elif self._ask_for_key(profile_name, profile):
                self._connection_test()
        elif name == "/mode":
            if args:
                try:
                    self.mode = ExecutionMode(args[0].lower())
                except ValueError:
                    c.print("[red]Mode must be plan, confirm or auto.[/red]")
                    return True
            c.print(f"Mode: {self._mode_text()}")
        elif name in ("/model", "/profile"):
            if args:
                if args[0] not in self.config.profiles:
                    c.print(f"[red]No profile named {escape(args[0])}.[/red] Create one with `trace config set-profile`.")
                    return True
                self.profile = args[0]
            active = self.profile or self.config.active_profile
            for pname, prof in self.config.profiles.items():
                marker = f"[bold {BRAND}]*[/bold {BRAND}]" if pname == active else " "
                c.print(f" {marker} {escape(pname)}: {escape(prof.model)} via {escape(prof.spec().display_name)}")
        elif name == "/status":
            name_, profile = self.config.get_profile(self.profile)
            c.print(f"project: {escape(str(self.project_root))}", soft_wrap=True)
            c.print(f"model:   {escape(profile.model)} via {escape(profile.spec().display_name)} (profile {escape(name_)})")
            c.print(f"mode:    {self._mode_text()}")
            c.print(f"api key: {self._key_text(name_, profile)}")
            c.print(f"memory:  {len(self.memory.turns)} earlier turn(s) in this session")
        elif name == "/undo":
            self._delegate("undo", task_id=args[0] if args else (self.memory.turns[-1].task_id[:8] if self.memory.turns else None), force=False)
        elif name == "/scan":
            self._scan(report_only=bool(args) and args[0].lower() in ("report", "--report-only"))
        elif name == "/history":
            self._delegate("history_list", ctx=_NoSubcommand(), limit=10)
        elif name == "/verbose":
            self.verbose = not self.verbose
            c.print(f"Verbose output {'on' if self.verbose else 'off'}.")
        elif name == "/clear":
            self.memory.clear()
            c.print("Started a fresh conversation (earlier turns forgotten).")
        elif name[1:] in self.skills:
            self._run_skill(self.skills[name[1:]], line.split(maxsplit=1)[1] if len(parts) > 1 else "", line)
        else:
            known = [e.name for e in self.menu_entries()]
            close = difflib.get_close_matches(name[1:], known, n=1)
            hint = f" Did you mean /{close[0]}?" if close else " Type / to see the list."
            c.print(f"[yellow]Unknown command {escape(name)}.[/yellow]{hint}")
        return True

    # ------------------------------------------------------------------ skills and the slash menu

    def _load_skills(self) -> None:
        self.skills, warnings = load_skills(self.project_root, self.home, reserved=COMMAND_NAMES)
        for warning in warnings:
            self.console.print(f"[yellow]Skipped a skill:[/yellow] {escape(warning)}", soft_wrap=True)

    def _run_skill(self, skill: Skill, arguments: str, line: str) -> None:
        if skill.requires_arguments and not arguments.strip():
            self.console.print(f"Usage: [bold]{escape(skill.usage)}[/bold]  [dim]{escape(skill.description)}[/dim]")
            return
        session_mode = self.mode or self.config.agent.execution_mode
        mode = effective_mode(session_mode, skill.mode)
        if mode is not session_mode:
            self.console.print(f"[dim]/{escape(skill.name)} runs in {mode.value} mode.[/dim]")
        self._chat(skill.render(arguments), mode=mode, request=line)

    def menu_entries(self) -> list[MenuEntry]:
        entries = [MenuEntry(name, hint, text, takes_arguments=bool(hint)) for name, _, hint, text in COMMANDS]
        for skill in sorted(self.skills.values(), key=lambda s: s.name):
            tag = "" if skill.source == "built-in" else f" ({skill.source} skill)"
            entries.append(MenuEntry(
                skill.name, skill.argument_hint, skill.description + tag, takes_arguments=bool(skill.argument_hint)
            ))
        return entries

    def _menu_values(self, command: str) -> list[tuple[str, str]]:
        if command == "mode":
            return list(MODE_VALUES)
        if command in ("model", "profile"):
            return [(n, f"{p.model} via {p.spec().display_name}") for n, p in self.config.profiles.items()]
        if command == "scan":
            return [("report", "only report findings, change nothing")]
        return []

    def _toolbar(self) -> str:
        mode = (self.mode or self.config.agent.execution_mode).value
        return f"[dim] mode {mode}  ·  / commands and skills  ·  Ctrl-D exit[/dim]"

    def _print_help(self) -> None:
        c = self.console
        table = Table(show_header=False, box=None, padding=(0, 2))
        for name, _, hint, text in COMMANDS:
            table.add_row(f"[bold {BRAND}]/{escape(name)}[/bold {BRAND}] [dim]{escape(hint)}[/dim]", text)
        c.print("[bold]Commands[/bold]")
        c.print(table)
        self._print_skills()
        c.print("[dim]Anything else is sent to the agent: describe a problem or ask a question.[/dim]")

    def _print_skills(self) -> None:
        c = self.console
        table = Table(show_header=False, box=None, padding=(0, 2))
        for skill in sorted(self.skills.values(), key=lambda s: s.name):
            source = "" if skill.source == "built-in" else f" [dim]({skill.source})[/dim]"
            table.add_row(f"[bold {BRAND}]{escape(skill.usage)}[/bold {BRAND}]", escape(skill.description) + source)
        c.print("[bold]Skills[/bold]")
        c.print(table)
        c.print(
            f"[dim]Add your own: a Markdown file in {escape(str(self.home / 'skills'))} (all projects) or "
            f".trace/skills/ (this project) becomes /<file name>.[/dim]",
            soft_wrap=True,
        )

    def _scan(self, report_only: bool) -> None:
        from trace_agent.cli.scan_view import execute_scan

        try:
            summary = execute_scan(
                self.console, self.config, self.project_root, approver_factory=self.approver_factory,
                mode=self.mode, profile=self.profile, fix=not report_only, verbose=self.verbose,
                provider=self.scan_provider,
            )
        except TraceError as exc:
            self.console.print(f"[red]Error:[/red] {escape(str(exc))}", soft_wrap=True)
            return
        # Remember the scan in the conversation, so "why did you change X?" works afterwards.
        fixed = [o.finding.title for o in summary.fixes if o.verified]
        open_ = [f"{f.id} {f.title}" for f in summary.remaining][:8]
        self.memory.turns.append(Turn(
            request="/scan" + (" report" if report_only else ""),
            outcome="scan",
            summary=f"Fixed and verified: {fixed or 'none'}. Still open: {open_ or 'none'}.",
            changed_files=[c["path"] for o in summary.fixes if o.task for c in o.task.changed_files],
        ))

    def _delegate(self, command: str, **kwargs: object) -> None:
        """Reuse the CLI's own command implementations (so behaviour is identical)."""
        import typer

        from trace_agent.cli import app as cli_app

        try:
            getattr(cli_app, command)(**kwargs)
        except typer.Exit:
            pass


class _NoSubcommand:
    invoked_subcommand = None
