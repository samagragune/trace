"""Build 009: issue-text localization, navigation tools, the 'patched' outcome, turn budget, cleanup."""

import sys
from pathlib import Path

import pytest

from trace_agent.agent.executor import DenyAllApprover
from trace_agent.agent.orchestrator import FINISH_TOOL_NAME, Orchestrator, OrchestratorSettings
from trace_agent.agent.state import ActionStage, StopReason, TaskStatus
from trace_agent.context.selection import build_task_context
from trace_agent.context.symbols import extract_identifiers, find_definitions, outline
from trace_agent.core.messages import Role
from trace_agent.observability.events import EventType, InMemoryEventSink
from trace_agent.providers.scripted import ScriptedProvider, tool_call_response
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.tools.base import ToolContext, ToolStatus
from trace_agent.tools.builtin import default_registry
from trace_agent.tools.builtin.navigation import FileOutlineInput, FileOutlineTool, FindSymbolInput, FindSymbolTool

TEST_CMD = f'"{sys.executable}" -m pytest -q -p no:cacheprovider'


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    root = tmp_path / "lib"
    (root / "pkg" / "tests").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("")
    (root / "pkg" / "query.py").write_text(
        "DEFAULT_BATCH = 100\n\n\nclass QuerySet:\n    def __init__(self, rows):\n        self.rows = rows\n\n"
        "    def bulk_create(self, objs, update_fields=None):\n        return len(objs)\n\n\n"
        "def separability_matrix(model):\n    return [[True]]\n"
    )
    (root / "pkg" / "tests" / "test_query.py").write_text("def bulk_create():\n    pass\n")
    (root / "web.js").write_text("export function renderWidget(x) {\n  return x;\n}\nconst toSlug = (s) => s;\n")
    (root / ".env").write_text("SECRET_bulk_create=1\n")
    return root


def ctx(root: Path) -> ToolContext:
    return ToolContext(project_root=root.resolve())


# ---- identifiers and definitions ---------------------------------------------------------------


def test_extract_identifiers_prefers_code_and_skips_prose():
    ids = extract_identifiers(
        "`QuerySet.bulk_create()` ignores update_fields. Consider the separability_matrix of CompoundModels."
    )
    assert ids[:3] == ["QuerySet.bulk_create", "bulk_create", "update_fields"] or ids[0] == "QuerySet.bulk_create"
    assert {"bulk_create", "update_fields", "separability_matrix", "CompoundModels"} <= set(ids)
    assert "Consider" not in ids and "the" not in ids


def test_find_definitions_python_js_and_source_before_tests(lib):
    defs = find_definitions(lib, ["QuerySet.bulk_create", "renderWidget", "toSlug", "DEFAULT_BATCH"])
    labels = [f"{d.path}:{d.line}" for d in defs]
    assert labels[0] == "pkg/query.py:8"  # source first, then the test helper with the same name
    assert "pkg/tests/test_query.py:1" in labels
    assert "web.js:1" in labels and "web.js:4" in labels and "pkg/query.py:1" in labels
    assert not any(d.path == ".env" for d in defs)


def test_outline_python_has_nesting_and_ranges(lib):
    entries = outline(lib / "pkg" / "query.py")
    assert [(line, depth) for line, depth, _ in entries] == [(4, 0), (5, 1), (8, 1), (12, 0)]
    assert "[lines 4-9]" in entries[0][2]


def test_find_symbol_and_file_outline_tools(lib):
    result = FindSymbolTool().run(FindSymbolInput(names=["bulk_create", "does_not_exist"]), ctx(lib))
    assert result.ok and "pkg/query.py:8:" in result.output and "not found: does_not_exist" in result.output
    out = FileOutlineTool().run(FileOutlineInput(path="pkg/query.py"), ctx(lib))
    assert out.ok and "class QuerySet" in out.output and "(13 lines)" in out.output
    denied = FileOutlineTool().run(FileOutlineInput(path=".env"), ctx(lib))
    assert denied.status is ToolStatus.DENIED
    escape = FindSymbolTool().run(FindSymbolInput(names=["x"], directory=".."), ctx(lib))
    assert escape.status is ToolStatus.DENIED


def test_opening_context_localizes_issue_without_stack_trace(lib):
    selected = build_task_context(
        "QuerySet.bulk_create() drops update_fields. See pkg/query.py and README.md.", lib
    )
    rendered = selected.render()
    assert "## Project files named in the report" in rendered and selected.mentioned_files == ["pkg/query.py"]
    assert "pkg/query.py:8: def bulk_create(self, objs, update_fields=None):" in rendered
    assert "README.md" not in selected.mentioned_files  # does not exist
    assert selected.summary()["definitions"][0] == "pkg/query.py:8"


# ---- orchestrator: patched outcome, budget notes, cleanup ---------------------------------------


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    root.mkdir()
    (root / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    return root


def run(proj, tmp_path, steps, *, test_command=None, **settings):
    provider = ScriptedProvider(steps)
    sink = InMemoryEventSink()
    orch = Orchestrator(
        provider,
        default_registry(),
        settings=OrchestratorSettings(
            mode=ExecutionMode.AUTO, checkpoint_dir=tmp_path / "cp", test_command=test_command, **settings
        ),
        sink=sink,
        approver=DenyAllApprover(),
    )
    return orch.run("add() subtracts", proj), provider, sink


EDIT = tool_call_response("edit_file", {"path": "calc.py", "expected_original": "return a - b", "replacement": "return a + b"})


def finish(outcome, **extra):
    return tool_call_response(FINISH_TOOL_NAME, {"outcome": outcome, "summary": "add() now adds.", **extra})


def tool_outputs(request):
    return [m.content for m in request.messages if m.role is Role.TOOL]


def test_patched_requires_a_change_and_a_verification_note(proj, tmp_path):
    steps = [
        finish("patched", verification_note="no tests"),  # nothing changed yet
        EDIT,
        finish("patched"),  # missing note
        finish("patched", verification_note="The project has no tests; a reproduction now prints 4."),
    ]
    task, provider, sink = run(proj, tmp_path, steps)
    assert task.status is TaskStatus.COMPLETED and task.stop_reason is StopReason.UNVERIFIED_PATCH
    assert task.report["verification_note"].startswith("The project has no tests")
    rejections = [e.payload["reason"] for e in sink.of_type(EventType.AGENT_DECISION) if e.payload["decision"] == "finish_rejected"]
    assert "requires a code change" in rejections[0] and "requires verification_note" in rejections[1]
    assert task.verifications == []  # never presented as verified


def test_fixed_without_runnable_tests_points_to_patched(proj, tmp_path):
    task, provider, _ = run(proj, tmp_path, [EDIT, finish("fixed"), finish("patched", verification_note="no tests")])
    assert task.stop_reason is StopReason.UNVERIFIED_PATCH
    assert "finish with 'patched'" in tool_outputs(provider.requests[2])[-1]


def test_budget_notes_at_fixed_points(proj, tmp_path):
    read = tool_call_response("read_file", {"path": "calc.py"})
    task, provider, sink = run(proj, tmp_path, [read, read, EDIT, finish("patched", verification_note="none")], max_iterations=4)
    # iteration 1 leaves 3 turns (warn point), iteration 3 leaves 1 turn (last-turn note)
    assert "3 model turns left" in tool_outputs(provider.requests[1])[-1]
    assert "2 model turns left" not in tool_outputs(provider.requests[2])[-1]
    last = tool_outputs(provider.requests[3])[-1]
    assert "one model turn left" in last and "'patched'" in last
    assert task.stop_reason is StopReason.UNVERIFIED_PATCH
    assert len([e for e in sink.of_type(EventType.AGENT_DECISION) if e.payload["decision"] == "budget_warning"]) == 2


def test_agent_can_delete_its_own_repro_script_but_not_user_files(proj, tmp_path):
    steps = [
        tool_call_response("create_file", {"path": "reproduce_issue.py", "content": "from calc import add\nprint(add(2, 2))\n"}),
        tool_call_response("delete_file", {"path": "reproduce_issue.py"}),
        tool_call_response("delete_file", {"path": "calc.py"}),
        finish("diagnosed", root_cause="subtraction"),
    ]
    task, _, _ = run(proj, tmp_path, steps)
    stages = [a.stage for a in task.actions]
    assert stages == [ActionStage.EXECUTED, ActionStage.EXECUTED, ActionStage.DENIED]
    assert not (proj / "reproduce_issue.py").exists() and (proj / "calc.py").exists()
    assert task.changed_files == []  # created then removed: no net change
