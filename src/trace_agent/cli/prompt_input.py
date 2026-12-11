"""The chat prompt: line editing plus a slash menu (Build 010).

Typing ``/`` opens a menu of every chat command and skill with a one-line description. Typing
filters it, Up/Down choose, Tab completes, Enter picks the highlighted entry (adding a space when
it takes arguments, otherwise running it), Esc closes it. After ``/mode `` and ``/model `` the
possible values are offered too.

Uses prompt_toolkit when both stdin and stdout are terminals; otherwise (pipes, tests, CI) the
chat falls back to a plain ``input()``-style prompt, so nothing here is needed to use Trace.
"""

from __future__ import annotations

import io
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from rich.console import Console
from rich.text import Text


@dataclass(frozen=True)
class MenuEntry:
    name: str  # without the slash
    hint: str  # argument hint, e.g. "[plan|confirm|auto]"
    description: str
    takes_arguments: bool = False


def match_entries(entries: Iterable[MenuEntry], typed: str) -> list[MenuEntry]:
    """Entries for what follows the slash: prefix matches first, then substring matches."""
    typed = typed.lower()
    entries = list(entries)
    prefix = [e for e in entries if e.name.startswith(typed)]
    inner = [e for e in entries if typed and typed in e.name and e not in prefix]
    return prefix + inner


def _completer_class():  # imported lazily: prompt_toolkit is only needed in a real terminal
    from prompt_toolkit.completion import Completer, Completion

    class SlashCompleter(Completer):
        def __init__(self, entries: Callable[[], list[MenuEntry]], values: Callable[[str], list[tuple[str, str]]]):
            self.entries = entries
            self.values = values

        def get_completions(self, document, complete_event):  # noqa: ANN001, ANN201
            text = document.text_before_cursor
            if not text.startswith("/") or "\n" in text:
                return
            if " " not in text:
                for e in match_entries(self.entries(), text[1:]):
                    yield Completion(
                        "/" + e.name,
                        start_position=-len(text),
                        display="/" + e.name + (f" {e.hint}" if e.hint else ""),
                        display_meta=e.description,
                    )
                return
            command, _, rest = text.partition(" ")
            if " " in rest:
                return
            for value, meta in self.values(command[1:].lower()):
                if value.lower().startswith(rest.lower()):
                    yield Completion(value, start_position=-len(rest), display_meta=meta)

    return SlashCompleter


def _markup_to_ansi(markup: str, console: Console) -> str:
    buffer = io.StringIO()
    Console(file=buffer, force_terminal=True, color_system=console.color_system or "standard", width=10_000).print(
        Text.from_markup(markup), end=""
    )
    return buffer.getvalue()


def make_terminal_input(
    console: Console,
    entries: Callable[[], list[MenuEntry]],
    values: Callable[[str], list[tuple[str, str]]],
    toolbar: Callable[[], str] | None = None,
    *,
    chat_prompt: str,
) -> Callable[[str], str] | None:
    """A prompt function with the slash menu, or None when it can't be used here."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    try:
        from prompt_toolkit import PromptSession
        from prompt_toolkit.filters import completion_is_selected, has_completions
        from prompt_toolkit.formatted_text import ANSI
        from prompt_toolkit.history import InMemoryHistory
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.shortcuts import CompleteStyle
        from prompt_toolkit.styles import Style
    except ImportError:
        return None

    takes_arguments = lambda text: any(  # noqa: E731
        "/" + e.name == text and e.takes_arguments for e in entries()
    )
    bindings = KeyBindings()

    @bindings.add("enter", filter=has_completions & completion_is_selected)
    def _pick(event) -> None:  # noqa: ANN001
        buffer = event.current_buffer
        completion = buffer.complete_state.current_completion
        buffer.apply_completion(completion)
        text = buffer.text
        if text.startswith("/") and " " not in text and takes_arguments(text):
            buffer.insert_text(" ")
        else:
            buffer.validate_and_handle()

    style = Style.from_dict(
        {
            "completion-menu": "bg:#1c1c1c #d8d6cc",
            "completion-menu.completion.current": "bg:#fff44f #2e2e2e bold",
            "completion-menu.meta.completion": "bg:#1c1c1c #8a887f",
            "completion-menu.meta.completion.current": "bg:#fff44f #2e2e2e",
            "bottom-toolbar": "noreverse #7d7b74",
        }
    )
    try:
        session = PromptSession(
            completer=_completer_class()(entries, values),
            complete_while_typing=True,
            complete_style=CompleteStyle.COLUMN,
            history=InMemoryHistory(),  # chat text can contain pasted secrets: never written to disk
            key_bindings=bindings,
            style=style,
            reserve_space_for_menu=8,
        )
    except Exception:  # noqa: BLE001 - e.g. an unsupported Windows console: fall back to plain input
        return None

    def ask(prompt_markup: str) -> str:
        bottom = (lambda: ANSI(_markup_to_ansi(toolbar(), console))) if toolbar else None
        # Only the main chat prompt gets the menu; setup questions ("Model:") are plain.
        is_chat_prompt = prompt_markup == chat_prompt
        return session.prompt(
            ANSI(_markup_to_ansi(prompt_markup, console)),
            bottom_toolbar=bottom if is_chat_prompt else None,
            complete_while_typing=is_chat_prompt,
        )

    return ask
