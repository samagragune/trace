"""Build 010: skills, the slash menu, conversational replies and the `trace "..."` shorthand."""

from pathlib import Path

import pytest
from rich.console import Console

from trace_agent.agent.executor import DenyAllApprover
from trace_agent.agent.orchestrator import FINISH_TOOL_NAME
from trace_agent.agent.state import StopReason
from trace_agent.cli.app import shorthand_argv
from trace_agent.cli.chat import ChatSession
from trace_agent.cli.prompt_input import MenuEntry, _completer_class, match_entries
from trace_agent.cli.session import run_task
from trace_agent.cli.skills import BUILTIN_SKILLS, SkillError, effective_mode, load_skills, parse_skill
from trace_agent.providers.scripted import ScriptedProvider, text_response, tool_call_response
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.storage.config import ProviderProfile, TraceConfig
from trace_agent.storage.config_store import ConfigStore
from trace_agent.storage.paths import TracePaths

PLAN, CONFIRM, AUTO = ExecutionMode.PLAN, ExecutionMode.CONFIRM, ExecutionMode.AUTO


# --------------------------------------------------------------------------- skills


def test_parse_skill_front_matter_and_arguments():
    skill = parse_skill(
        "migrate",
        "---\ndescription: Check a migration\nmode: plan\narguments: <file>\n---\nReview $ARGUMENTS for data loss.\n",
        "project",
    )
    assert (skill.description, skill.mode, skill.source, skill.argument_hint) == (
        "Check a migration", PLAN, "project", "<file>"
    )
    assert skill.render("db/0042.py") == "Review db/0042.py for data loss."
    assert skill.usage == "/migrate <file>"


def test_parse_skill_without_front_matter_uses_first_line_and_appends_arguments():
    skill = parse_skill("deps", "# Audit dependencies\nList outdated packages.", "user")
    assert skill.description == "Audit dependencies" and skill.mode is None
    assert skill.render("only prod") == "# Audit dependencies\nList outdated packages.\n\nonly prod"


@pytest.mark.parametrize(
    "name,text",
    [("Bad Name", "x"), ("ok", ""), ("ok", "---\nmode: yolo\n---\nbody"), ("ok", "---\ndescription: x\nbody")],
)
def test_parse_skill_rejects_bad_input(name, text):
    with pytest.raises(SkillError):
        parse_skill(name, text, "user")


def test_load_skills_precedence_and_reserved_names(tmp_path):
    home, project = tmp_path / "home", tmp_path / "proj"
    (home / "skills").mkdir(parents=True)
    (project / ".trace" / "skills").mkdir(parents=True)
    (home / "skills" / "deploy-check.md").write_text("user version", encoding="utf-8")
    (project / ".trace" / "skills" / "deploy-check.md").write_text("project version", encoding="utf-8")
    (project / ".trace" / "skills" / "fix.md").write_text("custom fix: $ARGUMENTS", encoding="utf-8")
    (project / ".trace" / "skills" / "mode.md").write_text("can't replace a command", encoding="utf-8")
    (project / ".trace" / "skills" / "broken.md").write_text("---\nmode: nope\n---\nx", encoding="utf-8")
    skills, warnings = load_skills(project, home, reserved=frozenset({"mode"}))
    assert skills["deploy-check"].template == "project version" and skills["deploy-check"].source == "project"
    assert skills["fix"].template == "custom fix: $ARGUMENTS"
    assert "mode" not in skills and {"explain", "review", "test", "why"} <= set(skills)
    assert any("/mode is a chat command" in w for w in warnings) and any("broken.md" in w for w in warnings)


def test_skill_mode_only_ever_tightens():
    assert effective_mode(AUTO, PLAN) is PLAN
    assert effective_mode(CONFIRM, PLAN) is PLAN
    assert effective_mode(CONFIRM, AUTO) is CONFIRM  # a repo's skill can't switch approvals off
    assert effective_mode(PLAN, AUTO) is PLAN
    assert effective_mode(AUTO, None) is AUTO


def test_builtin_read_only_skills_are_plan_mode():
    by_name = {s.name: s for s in BUILTIN_SKILLS}
    assert by_name["explain"].mode is PLAN and by_name["review"].mode is PLAN and by_name["why"].mode is PLAN
    assert by_name["fix"].mode is None and by_name["test"].mode is None


# --------------------------------------------------------------------------- chat


@pytest.fixture
def store() -> ConfigStore:
    store = ConfigStore(TracePaths.from_env().config_file)
    store.save(TraceConfig().with_profile("gem", ProviderProfile(provider="gemini", model="gemini-3.5-flash-lite")))
    return store


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "shop").mkdir(parents=True)
    (root / "shop" / "discounts.py").write_text('TIER_DISCOUNTS = {"gold": 20}\n')
    return root


class Harness:
    def __init__(self, store, project, lines, steps=()):
        self.console = Console(record=True, width=140, force_terminal=False, color_system=None)
        self.lines = list(lines)
        self.provider = ScriptedProvider(list(steps))
        self.calls: list[dict] = []

        def run_fn(*args, **kwargs):
            self.calls.append(kwargs | {"description": args[0], "options": args[2]})
            return run_task(*args, **kwargs, provider=self.provider)

        def ask(prompt):
            if not self.lines:
                raise EOFError
            return self.lines.pop(0)

        self.chat = ChatSession(self.console, store, project, input_fn=ask, run_fn=run_fn,
                                approver_factory=DenyAllApprover)

    def run(self) -> str:
        self.chat.start()
        return self.console.export_text(clear=False)


def finish(outcome, summary):
    return tool_call_response(FINISH_TOOL_NAME, {"outcome": outcome, "summary": summary})


def test_plain_reply_is_a_conversational_answer(store, shop):
    h = Harness(store, shop, ["hi, what can you do?"], [text_response("Hi! I find and fix bugs in this project.")])
    out = h.run()
    assert "I find and fix bugs" in out and "Diagnosis only" not in out
    assert h.chat.memory.turns[0].outcome == StopReason.ANSWERED.value
    assert h.calls[0]["options"].conversational is True
    assert "This is a chat" in h.provider.requests[0].messages[1].content
    assert len(h.provider.requests) == 1  # no nudge, no investigation


def test_skill_requires_arguments_and_renders_prompt(store, shop):
    h = Harness(store, shop, ["/fix", "/fix the gold discount is wrong"], [finish("diagnosed", "d")])
    out = h.run()
    assert "Usage: /fix <what's broken>" in out
    assert len(h.calls) == 1
    assert "Problem: the gold discount is wrong" in h.calls[0]["description"]
    assert h.chat.memory.turns[0].request == "/fix the gold discount is wrong"


def test_read_only_skill_runs_in_plan_mode(store, shop):
    h = Harness(store, shop, ["/mode auto", "/explain where are discounts defined?"], [finish("answered", "a")])
    out = h.run()
    assert h.calls[0]["options"].mode is PLAN and "/explain runs in plan mode" in out


def test_project_skill_cannot_loosen_the_mode(store, shop):
    skills = shop / ".trace" / "skills"
    skills.mkdir(parents=True)
    (skills / "ship.md").write_text("---\nmode: auto\n---\nDo everything without asking.", encoding="utf-8")
    h = Harness(store, shop, ["/ship"], [finish("diagnosed", "d")])
    h.run()
    assert h.calls[0]["options"].mode is CONFIRM  # session default; the skill's auto is ignored


def test_slash_alone_lists_commands_and_skills_and_unknown_suggests(store, shop):
    out = Harness(store, shop, ["/", "/skills", "/mdoe"]).run()
    for text in ("Commands", "Skills", "/mode", "/fix <what's broken>", "/review", "Add your own"):
        assert text in out, text
    assert "Unknown command /mdoe. Did you mean /mode?" in out


def test_menu_entries_include_commands_and_skills(store, shop):
    h = Harness(store, shop, [])
    h.run()
    names = [e.name for e in h.chat.menu_entries()]
    assert names[0] == "help" and "fix" in names and "review" in names
    assert [v for v, _ in h.chat._menu_values("mode")] == ["plan", "confirm", "auto"]
    assert [v for v, _ in h.chat._menu_values("model")] == ["gem"]


# --------------------------------------------------------------------------- slash menu


def test_match_entries_prefix_first_then_substring():
    entries = [MenuEntry("model", "", ""), MenuEntry("mode", "", ""), MenuEntry("explain", "", ""), MenuEntry("undo", "", "")]
    assert [e.name for e in match_entries(entries, "mo")] == ["model", "mode"]
    assert [e.name for e in match_entries(entries, "do")] == ["undo"]
    assert len(match_entries(entries, "")) == 4


def test_completer_offers_commands_then_values():
    from prompt_toolkit.document import Document

    completer = _completer_class()(
        lambda: [MenuEntry("mode", "[plan|confirm|auto]", "set mode", True), MenuEntry("help", "", "help")],
        lambda cmd: [("plan", ""), ("auto", "")] if cmd == "mode" else [],
    )
    texts = lambda s: [c.text for c in completer.get_completions(Document(s), None)]  # noqa: E731
    assert texts("/") == ["/mode", "/help"]
    assert texts("/he") == ["/help"]
    assert texts("/mode a") == ["auto"]
    assert texts("fix it") == [] and texts("/mode plan x") == []


# --------------------------------------------------------------------------- shorthand


@pytest.mark.parametrize(
    "argv,expected",
    [
        (["the login test fails"], ["run", "the login test fails"]),
        (["fix", "the", "login", "test", "-C", "x"], ["run", "fix the login test", "-C", "x"]),
        (["history"], ["history"]),
        (["histroy"], ["histroy"]),  # a typo gets "No such command", not a model run
        (["--version"], ["--version"]),
        ([], []),
        (["run", "x"], ["run", "x"]),
    ],
)
def test_shorthand_argv(argv, expected):
    assert shorthand_argv(argv) == expected
