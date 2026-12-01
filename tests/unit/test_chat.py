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
                                approver_factory=DenyAllApprover)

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


def test_first_run_setup_creates_a_profile(project, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g" * 30)
    store = ConfigStore(TracePaths.from_env().config_file)
    tested = []
    monkeypatch.setattr(ChatSession, "_connection_test", lambda self: tested.append(True))
    h = Harness(store, project, ["2", "", "y", "/exit"])  # Groq, default model, run the test
    assert h.run() == 0
    config = store.load()
    assert config.active_profile == "groq"
    assert config.profiles["groq"].model == "llama-3.3-70b-versatile"
    assert tested == [True]
    assert "Welcome to Trace" in h.text and "Saved" in h.text


def test_first_run_setup_explains_a_missing_key(project):
    store = ConfigStore(TracePaths.from_env().config_file)
    h = Harness(store, project, ["1", ""])  # Gemini, default model; no GEMINI_API_KEY in the test env
    assert h.run() == 1
    assert "No API key found" in h.text and "$env:GEMINI_API_KEY" in h.text and "export GEMINI_API_KEY" in h.text
    assert store.load().active_profile == "gemini"  # the profile is kept; only the key is missing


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
