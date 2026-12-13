"""The interactive interface, driven end to end with scripted input and a scripted model."""

from pathlib import Path

import pytest
from rich.console import Console

from trace_agent.agent.executor import DenyAllApprover
from trace_agent.agent.orchestrator import FINISH_TOOL_NAME
from trace_agent.cli import session
from trace_agent.cli.chat import ChatSession, SessionMemory
from trace_agent.cli.session import run_task
from trace_agent.core.messages import Role
from trace_agent.providers.scripted import ScriptedProvider, tool_call_response
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.storage.config import ProviderProfile, TraceConfig
from trace_agent.storage.config_store import ConfigStore
from trace_agent.storage.credentials import InMemoryCredentialStore
from trace_agent.storage.paths import TracePaths


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "shop").mkdir(parents=True)
    (root / "shop" / "discounts.py").write_text('TIER_DISCOUNTS = {"gold": 20}\n')
    return root


@pytest.fixture
def store() -> ConfigStore:
    store = ConfigStore(TracePaths.from_env().config_file)
    store.save(TraceConfig().with_profile("gem", ProviderProfile(provider="gemini", model="gemini-3.5-flash-lite")))
    return store


def finish(outcome: str, summary: str):
    return tool_call_response(FINISH_TOOL_NAME, {"outcome": outcome, "summary": summary})


class Harness:
    """Feeds lines to the chat and records everything it prints."""

    def __init__(self, store, project, lines, steps=()):
        self.console = Console(record=True, width=120, force_terminal=False, color_system=None)
        self.lines = list(lines)
        self.provider = ScriptedProvider(list(steps))
        self.calls: list[dict] = []

        def run_fn(*args, **kwargs):
            self.calls.append(kwargs | {"options": args[2]})
            return run_task(*args, **kwargs, provider=self.provider)

        self.chat = ChatSession(self.console, store, project, input_fn=self._input, run_fn=run_fn,
                                approver_factory=DenyAllApprover,
                                credentials=InMemoryCredentialStore({"gem": "k" * 30}))

    def _input(self, prompt: str) -> str:
        if not self.lines:
            raise EOFError
        return self.lines.pop(0)

    def run(self) -> int:
        return self.chat.start()

    @property
    def text(self) -> str:
        return self.console.export_text(clear=False)


def test_welcome_screen_shows_project_model_mode_and_key(store, project, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k" * 30)
    h = Harness(store, project, ["/exit"])
    assert h.run() == 0
    out = h.text
    for expected in ("v0.1.0", str(project.resolve()), "gemini-3.5-flash-lite via Google Gemini", "confirm",
                     "found", "GEMINI_API_KEY", "Python", "Try:", "/help"):
        assert expected in out, expected
    assert "Bye." in out


def test_chat_answers_a_question_and_remembers_it_for_follow_ups(store, project):
    steps = [
        tool_call_response("read_file", {"path": "shop/discounts.py"}),
        finish("answered", "Gold customers get **20** off: `TIER_DISCOUNTS['gold']`."),
        finish("answered", "It is stored as a whole number (20), not a fraction."),
    ]
    h = Harness(store, project, ["What discount do gold customers get?", "Is that a percentage or a fraction?"], steps)
    h.run()
    out = h.text
    assert "Answer" in out and "Gold customers get 20 off" in out  # Markdown rendered, not a bug report
    assert "Diagnosis only" not in out
    # the second turn carried the first one as session context
    assert h.calls[0]["session_context"] is None
    second_prompt = h.provider.requests[2].messages[1].content
    assert "Earlier in this chat session" in second_prompt
    assert "What discount do gold customers get?" in second_prompt and "Outcome: answered" in second_prompt
    assert [t.outcome for t in h.chat.memory.turns] == ["answered", "answered"]


def test_clear_forgets_earlier_turns(store, project):
    steps = [finish("answered", "first"), finish("answered", "second")]
    h = Harness(store, project, ["q1", "/clear", "q2"], steps)
    h.run()
    assert h.calls[1]["session_context"] is None
    assert "fresh conversation" in h.text


def test_mode_and_model_commands_apply_to_following_tasks(store, project):
    store.save(store.load().with_profile("local", ProviderProfile(provider="ollama", model="llama3.1:8b")))
    h = Harness(store, project, ["/mode auto", "/mode yolo", "/model local", "/model nope", "fix it"],
                [finish("diagnosed", "d")])
    h.run()
    options = h.calls[0]["options"]
    assert options.mode is ExecutionMode.AUTO and options.profile == "local"
    out = h.text
    assert "Mode must be plan, confirm or auto" in out and "No profile named nope" in out
    assert "* local: llama3.1:8b via Ollama" in out


def test_help_status_verbose_and_unknown(store, project):
    h = Harness(store, project, ["/help", "/status", "/verbose", "/wat"])
    h.run()
    out = h.text
    for cmd in ("/mode", "/model", "/undo", "/history", "/clear", "/exit"):
        assert cmd in out
    assert "memory:  0 earlier turn(s)" in out and "Verbose output on" in out and "Unknown command /wat" in out
    assert h.chat.verbose


def test_ctrl_c_or_eof_at_the_prompt_exits_cleanly(store, project):
    h = Harness(store, project, [])
    assert h.run() == 0


def test_errors_are_shown_and_the_chat_continues(store, project):
    h = Harness(store, project, ["first", "second"])  # no scripted steps: provider fails each time
    h.run()
    assert len(h.calls) == 2  # still accepted the second message
    assert h.text.count("provider_unavailable") == 2  # both failures reported, the session kept going


def _wizard(project, lines, credentials, monkeypatch):
    store = ConfigStore(TracePaths.from_env().config_file)
    tested = []
    monkeypatch.setattr(ChatSession, "_connection_test", lambda self: (tested.append(True), (True, None))[1])
    h = Harness(store, project, lines)
    h.chat.credentials = credentials
    return h, store, tested


def test_first_run_setup_uses_a_key_that_is_already_set(project, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g" * 30)
    h, store, tested = _wizard(project, ["/exit"], InMemoryCredentialStore(), monkeypatch)
    assert h.run() == 0
    config = store.load()
    assert config.active_profile == "groq" and config.profiles["groq"].model == "llama-3.3-70b-versatile"
    assert tested == [True]  # tested automatically, no questions asked
    assert "Found your Groq key (GROQ_API_KEY)" in h.text


def test_first_run_setup_asks_for_the_key_and_saves_it(project, monkeypatch):
    creds = InMemoryCredentialStore()
    h, store, tested = _wizard(project, ["", "", "AIza-pasted-key", "/exit"], creds, monkeypatch)  # Enter, Enter, key
    assert h.run() == 0
    assert store.load().active_profile == "gemini" and store.load().profiles["gemini"].model == "gemini-3.5-flash-lite"
    assert creds.get("gemini") == "AIza-pasted-key" and tested == [True]
    assert "needs your Google Gemini API key" in h.text and "Saved." in h.text
    assert "AIza-pasted-key" not in h.text  # never echoed
    assert "$env:" not in h.text  # no shell instructions


def test_first_run_setup_without_a_key_stops_politely(project, monkeypatch):
    h, store, _ = _wizard(project, ["1", "", ""], InMemoryCredentialStore(), monkeypatch)
    assert h.run() == 1 and "No key entered" in h.text
    assert store.load().active_profile == "gemini"  # the profile is kept; next run asks for the key only


def test_missing_key_is_asked_for_at_start_and_key_command_replaces_it(store, project, monkeypatch):
    creds = InMemoryCredentialStore()
    monkeypatch.setattr(ChatSession, "_connection_test", lambda self: (True, None))
    h = Harness(store, project, ["first-key", "/key", "second-key", "/exit"])
    h.chat.credentials = creds
    assert h.run() == 0
    assert creds.get("gem") == "second-key"
    assert "api key" in h.text and "saved" in h.text


def test_first_run_setup_rejects_bad_choice(project):
    h = Harness(ConfigStore(TracePaths.from_env().config_file), project, ["9"])
    assert h.run() == 1 and "Please enter one of the listed numbers" in h.text


def test_session_memory_rendering_is_bounded():
    memory = SessionMemory()

    class FakeTask:
        changed_files = [{"path": "a.py", "change": "modified"}]
        command_changed_files = []
        stop_reason = None
        status = type("S", (), {"value": "completed"})()
        summary = "x" * 2000
        id = "abc"

    for i in range(10):
        memory.add(f"request {i}", FakeTask())
    text = memory.render()
    assert "request 0" not in text and "request 9" in text  # only the last 6 turns
    assert "Files changed: a.py" in text and len(text) < 6 * 800
