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
from trace_agent.storage.credentials import CredentialSource, resolve_credential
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
    ) -> None:
        self.console = console
        self.store = store
        self.project_root = project_root.resolve()
        self.home = home or TracePaths.from_env().home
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

    @staticmethod
    def _key_text(name: str, profile: ProviderProfile) -> str:
        resolved = resolve_credential(name, profile, store=None)
        return {
            CredentialSource.ENVIRONMENT: f"[green]found[/green] [dim]({resolved.env_var})[/dim]",
            CredentialSource.STORE: "[green]found[/green] [dim](credential store)[/dim]",
            CredentialSource.NOT_REQUIRED: "not needed",
            CredentialSource.ABSENT_OPTIONAL: "none (optional)",
            CredentialSource.MISSING: f"[red]missing[/red] [dim](set {resolved.env_var})[/dim]",
        }[resolved.source]

    # ------------------------------------------------------------------ first-run setup

    def _setup_wizard(self) -> bool:
        c = self.console
        c.print(Panel(
            f"[bold {BRAND}]Welcome to Trace[/bold {BRAND}]\n"
            "Let's connect a model. Trace runs locally and uses your own provider key; no account needed.",
            border_style=BRAND,
        ))
        specs = list(DEFAULT_PROVIDERS)
        for i, spec in enumerate(specs, start=1):
            key = {"required": "API key", "optional": "key optional", "none": "no key, runs locally"}[spec.api_key.value]
            c.print(f"  [bold]{i}[/bold]. {escape(spec.display_name)} [dim]({key})[/dim]")
        try:
            choice = self._ask(f"Provider [1-{len(specs)}]", default="1")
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
            model = self._ask("Model", default=default_model)
            base_url = self._ask("Endpoint URL (e.g. http://localhost:1234/v1)") if spec.base_url_required else None
            profile = ProviderProfile(provider=spec.id, model=model, base_url=base_url or None)
        except (EOFError, KeyboardInterrupt):
            return False
        except ValueError as exc:
            c.print(f"[red]That configuration isn't valid: {escape(str(exc).splitlines()[0])}[/red]")
            return False
        name = spec.id
        self.config = self.config.with_profile(name, profile, activate=True)
        self.store.path.parent.mkdir(parents=True, exist_ok=True)
        self.store.save(self.config)
        c.print(f"[green]Saved[/green] profile [bold]{escape(name)}[/bold] to {escape(str(self.store.path))}", soft_wrap=True)

        resolved = resolve_credential(name, profile, store=None)
        if resolved.source is CredentialSource.MISSING:
            c.print(
                f"\n[yellow]No API key found.[/yellow] Set it in your shell, then run `trace` again:\n"
                f"  PowerShell:  $env:{resolved.env_var} = \"your-key\"\n"
                f"  bash/zsh:    export {resolved.env_var}=your-key\n"
                + (f"  Get a key:   {spec.docs_url}" if spec.docs_url else ""),
                soft_wrap=True,
            )
            return False
        if True:  # always offer a live check: it catches wrong model names and unreachable endpoints
            try:
                if self._ask("Send one tiny test request now? [y/n]", default="y").lower().startswith("y"):
                    self._connection_test()
            except (EOFError, KeyboardInterrupt):
                return False
        return True

    def _ask(self, label: str, default: str = "") -> str:
        suffix = f" [dim]({escape(default)})[/dim]" if default else ""
        answer = self.input_fn(f"{label}{suffix}: ").strip()
        return answer or default

    def _connection_test(self) -> None:
        from trace_agent.cli.session import build_provider
        from trace_agent.providers.errors import ProviderError

        try:
            provider = build_provider(self.config, profile=self.profile)
            with self.console.status("contacting the model"):
                provider.check_connection()
        except (TraceError, ProviderError) as exc:
            self.console.print(f"[red]Connection test failed:[/red] {escape(str(exc))}", soft_wrap=True)
            return
        self.console.print("[green]Connection OK.[/green]")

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
