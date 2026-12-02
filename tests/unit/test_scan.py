"""Proactive scanning (Build 007): detectors, review validation, ranking, scan -> fix -> re-scan."""

import json
import os
import sys
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from trace_agent.agent.executor import DenyAllApprover
from trace_agent.agent.orchestrator import FINISH_TOOL_NAME, Orchestrator, OrchestratorSettings
from trace_agent.agent.state import ActionStage, AgentTask, StopReason
from trace_agent.context.project import detect_project
from trace_agent.core.messages import ToolCall
from trace_agent.safety.permissions import PermissionLevel
from trace_agent.tools.base import ToolResult
from trace_agent.providers.scripted import ScriptedProvider, text_response, tool_call_response
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.scan import Evidence, Finding, Severity, Source, detect, rank, run_scan, select
from trace_agent.scan.detectors import (
    ScanEnv,
    detect_logs,
    detect_python_syntax,
    detect_tests,
    parse_cargo,
    parse_go_vet,
    parse_mypy,
    parse_pytest_failures,
    parse_ruff,
    parse_tsc,
)
from trace_agent.scan.review import review
from trace_agent.tools.builtin import default_registry

PY = f'"{sys.executable}"'


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    """Two real bugs, each caught by a failing test; one healthy test."""
    root = tmp_path / "shop"
    (root / "shop").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "shop" / "__init__.py").write_text("")
    (root / "shop" / "pricing.py").write_text(
        "def total(prices):\n    return sum(prices) - 1\n\n\ndef discount(tier):\n    return {'gold': 20}.get(tier, 0)\n"
    )
    (root / "tests" / "test_pricing.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parents[1]))\n"
        "from shop.pricing import total, discount\n\n"
        "def test_total():\n    assert total([1, 2]) == 3\n\n"
        "def test_discount():\n    assert discount('gold') == 0.2\n\n"
        "def test_unknown_tier():\n    assert discount('none') == 0\n"
    )
    (root / "pytest.ini").write_text("[pytest]\n")
    return root


def env_for(root: Path, **kw) -> ScanEnv:
    project = detect_project(root)
    project.test_command = f"{PY} -m pytest"
    return ScanEnv(root, project, timeout=120, **kw)


# ---- detectors ------------------------------------------------------------------------------------


def test_failing_tests_become_proven_findings(shop):
    report = detect_tests(env_for(shop))
    assert report.failing_tests == {"tests/test_pricing.py::test_total", "tests/test_pricing.py::test_discount"}
    by_loc = {f.location: f for f in report.findings}
    f = by_loc["tests/test_pricing.py::test_total"]
    assert (f.source, f.evidence, f.severity) == (Source.TESTS, Evidence.PROVEN, Severity.HIGH)
    assert "test_pricing.py::test_total" in f.reproduce and f.protect == ["tests/test_pricing.py"]
    assert "assert" in f.detail  # the per-test failure section was captured


def test_green_suite_has_no_findings(shop):
    (shop / "shop" / "pricing.py").write_text(
        "def total(prices):\n    return sum(prices)\n\n\ndef discount(tier):\n    return {'gold': 0.2}.get(tier, 0)\n")
    report = detect_tests(env_for(shop))
    assert report.findings == [] and report.failing_tests == set()


def test_no_test_command_is_reported_as_skipped(tmp_path):
    (tmp_path / "x.py").write_text("x = 1\n")
    env = ScanEnv(tmp_path, detect_project(tmp_path))
    assert detect_tests(env).skipped == "no test command detected"


def test_pytest_summary_parser():
    out = (
        "____ test_total ____\n\n    def test_total():\n>       assert total([1, 2]) == 3\nE       assert 2 == 3\n\n"
        "tests/t.py:5: AssertionError\n=========== short test summary info ===========\n"
        "FAILED tests/t.py::test_total - assert 2 == 3\nERROR tests/t.py::test_db - RuntimeError: no db\n"
    )
    rows = parse_pytest_failures(out)
    assert [(n, k) for n, k, _ in rows] == [("tests/t.py::test_total", "FAILED"), ("tests/t.py::test_db", "ERROR")]
    assert "assert 2 == 3" in rows[0][2] and ">       assert total" in rows[0][2]


def test_python_syntax_errors_found_in_process(shop):
    (shop / "shop" / "broken.py").write_text("def f(:\n    pass\n")
    report = detect_python_syntax(env_for(shop))
    [f] = report.findings
    assert f.location == "shop/broken.py:1" and f.evidence is Evidence.PROVEN and "SyntaxError" in f.title
    assert f.reproduce == "python -m py_compile shop/broken.py"
    assert not (shop / "shop" / "__pycache__").exists()  # nothing written to the project


@pytest.mark.parametrize(
    ("parser", "output", "expected"),
    [
        (parse_ruff, "app/x.py:3:5: F821 Undefined name `foo`\nFound 1 error.\n", [("app/x.py", 3, "F821 Undefined name `foo`")]),
        (parse_mypy, "app/x.py:7:12: error: Incompatible return value type  [return-value]\napp/x.py:9: note: hi\n",
         [("app/x.py", 7, "Incompatible return value type [return-value]")]),
        (parse_tsc, "src/a.ts(4,10): error TS2322: Type 'string' is not assignable to type 'number'.\n",
         [("src/a.ts", 4, "TS2322: Type 'string' is not assignable to type 'number'.")]),
        (parse_go_vet, "# example.com/x\n./main.go:12:2: fmt.Printf format %d has arg s of wrong type string\n",
         [("./main.go", 12, "fmt.Printf format %d has arg s of wrong type string")]),
        (parse_cargo, "src/main.rs:5:9: error[E0308]: mismatched types\nsrc/main.rs:2:5: warning: unused variable\n",
         [("src/main.rs", 5, "E0308: mismatched types")]),
    ],
)
def test_static_parsers(parser, output, expected):
    assert parser(output) == expected


def test_logged_tracebacks_are_strong_findings(shop):
    (shop / "logs").mkdir()
    (shop / "logs" / "app.log").write_text(
        "INFO start\nTraceback (most recent call last):\n"
        '  File "/srv/shop/shop/pricing.py", line 2, in total\n    return sum(prices) - 1\n'
        "TypeError: unsupported operand type(s)\nINFO later\n"
    )
    old = shop / "logs" / "old.log"
    old.write_text('Traceback (most recent call last):\n  File "shop/pricing.py", line 5, in discount\nKeyError: x\n')
    stale = time.time() - 60 * 86400
    os.utime(old, (stale, stale))  # older than the 14-day window: ignored
    [f] = detect_logs(env_for(shop)).findings
    assert f.evidence is Evidence.STRONG and f.location == "shop/pricing.py:2" and "TypeError" in f.title


# ---- review ---------------------------------------------------------------------------------------------


def test_review_keeps_only_findings_that_point_at_real_code(shop):
    reply = json.dumps({"findings": [
        {"file": "shop/pricing.py", "line": 6, "severity": "high", "title": "Discount stored as percent",
         "reason": "20 is used as a fraction", "how_to_reproduce": "discount('gold') == 0.2"},
        {"file": "shop/ghost.py", "line": 1, "title": "Hallucinated file"},
        {"file": "shop/pricing.py", "line": 999, "title": "Line out of range"},
        {"file": "shop/pricing.py", "line": 2, "title": ""},
    ]})
    provider = ScriptedProvider([text_response(f"```json\n{reply}\n```")])
    report = review(provider, shop, recent=frozenset({"shop/pricing.py"}), near=set())
    [f] = report.findings
    assert (f.evidence, f.location, f.severity) == (Evidence.SUSPECTED, "shop/pricing.py:6", Severity.HIGH)
    assert "Code: return {'gold': 20}.get(tier, 0)" in f.detail and f.recently_changed
    sent = provider.requests[0].messages[1].content
    assert "=== shop/pricing.py ===" in sent and "tests/test_pricing.py" not in sent  # tests aren't reviewed


def test_review_without_valid_json_assumes_nothing(shop):
    report = review(ScriptedProvider([text_response("I think line 2 looks odd.")]), shop, frozenset(), set())
    assert report.findings == [] and "did not return valid JSON" in report.skipped


def test_review_redacts_secrets_before_sending(shop):
    key = "AIza" + "K" * 35
    (shop / "shop" / "settings.py").write_text(f"API_KEY = '{key}'\n")
    provider = ScriptedProvider([text_response('{"findings": []}')])
    review(provider, shop, frozenset({"shop/settings.py"}), set())
    assert key not in provider.requests[0].messages[1].content


# ---- ranking, selection, task text ------------------------------------------------------------------


def f(evidence, severity=Severity.MEDIUM, title="t", recent=False, loc=None):
    return Finding(source=Source.STATIC, evidence=evidence, severity=severity, title=title,
                   location=loc or title, recently_changed=recent)


def test_rank_and_select():
    findings = [f(Evidence.SUSPECTED, Severity.HIGH, "s"), f(Evidence.PROVEN, Severity.LOW, "p-low"),
                f(Evidence.PROVEN, Severity.HIGH, "p-high"), f(Evidence.STRONG, title="log"),
                f(Evidence.PROVEN, Severity.LOW, "p-low-recent", recent=True), f(Evidence.PROVEN, Severity.LOW, "p-low")]
    ranked = rank(findings)
    assert [x.title for x in ranked] == ["p-high", "p-low-recent", "p-low", "log", "s"]  # duplicate removed
    assert [x.title for x in select(ranked)] == ["p-high", "p-low-recent", "p-low"]
    assert [x.title for x in select(ranked, auto_proven=False, ids=[ranked[-1].id])] == ["s"]
    assert len(select(ranked, max_fixes=1)) == 1


def test_suspected_task_requires_a_reproducing_test_first():
    text = f(Evidence.SUSPECTED, title="maybe").task_description()
    assert "SUSPECTED" in text and "regression test" in text and "FAILS" in text and "do not change code" in text
    logged = f(Evidence.STRONG, title="crash").task_description()
    assert "recorded in a log" in logged and "regression test" in logged  # logged errors must be reproduced too
    proven = Finding(source=Source.TESTS, evidence=Evidence.PROVEN, severity=Severity.HIGH, title="x",
                     reproduce="pytest t.py::x").task_description()
    assert "Do not edit, weaken, skip or delete tests" in proven and "pytest t.py::x" in proven


def test_path_property():
    assert Finding(source=Source.TESTS, evidence=Evidence.PROVEN, severity=Severity.HIGH, title="x",
                   location="tests/t.py::test_a").path == "tests/t.py"
    assert f(Evidence.PROVEN, loc="a/b.py:12").path == "a/b.py"


# ---- scan -> fix -> re-scan --------------------------------------------------------------------------------


def make_fix(root: Path, edits: dict[str, tuple[str, str]]):
    """A stand-in for the agent: applies a canned edit per finding (by test name)."""
    def fix(finding: Finding) -> AgentTask:
        name = (finding.location or "").split("::")[-1]
        path, (old, new) = "shop/pricing.py", edits[name]
        p = root / path
        p.write_text(p.read_text().replace(old, new))
        task = AgentTask(description="x", project_root=root)
        task.start()
        task.finish(StopReason.NO_FIX_NEEDED, "stand-in")
        return task
    return fix


def test_scan_fixes_then_rescans_and_reports_resolved(shop, monkeypatch):
    monkeypatch.setattr("trace_agent.scan.scanner.detect_project", lambda root: _with_pytest(root))
    fix = make_fix(shop, {"test_total": ("sum(prices) - 1", "sum(prices)"),
                          "test_discount": ("'gold': 20", "'gold': 0.2")})
    summary = run_scan(shop, fix, use_review=False, timeout=120)
    assert len(summary.fixes) == 2
    assert {x.location for x in summary.resolved} == {"tests/test_pricing.py::test_total", "tests/test_pricing.py::test_discount"}
    assert summary.remaining == [] and summary.regressions == []


def test_scan_detects_regressions_introduced_by_a_fix(shop, monkeypatch):
    monkeypatch.setattr("trace_agent.scan.scanner.detect_project", lambda root: _with_pytest(root))
    # "fixing" the discount by returning 0.2 for every tier breaks test_unknown_tier, which passed before
    fix = make_fix(shop, {"test_total": ("sum(prices) - 1", "sum(prices)"),
                          "test_discount": ("return {'gold': 20}.get(tier, 0)", "return 0.2")})
    summary = run_scan(shop, fix, use_review=False, timeout=120)
    assert summary.regressions == ["newly failing test: tests/test_pricing.py::test_unknown_tier"]


def test_findings_solved_by_an_earlier_fix_are_skipped(shop, monkeypatch):
    monkeypatch.setattr("trace_agent.scan.scanner.detect_project", lambda root: _with_pytest(root))
    calls = []

    def fix_everything(finding: Finding) -> AgentTask:  # the first fix happens to cure both failures
        calls.append(finding.id)
        p = shop / "shop" / "pricing.py"
        p.write_text(p.read_text().replace("sum(prices) - 1", "sum(prices)").replace("'gold': 20", "'gold': 0.2"))
        task = AgentTask(description="x", project_root=shop)
        task.start()
        task.finish(StopReason.NO_FIX_NEEDED, "stand-in")
        return task

    summary = run_scan(shop, fix_everything, use_review=False, timeout=120)
    assert len(calls) == 1  # no agent task spent on the already-solved finding
    assert [o.already_resolved for o in summary.fixes] == [False, True]
    assert summary.remaining == [] and summary.regressions == []


def test_suspected_findings_in_fixed_files_need_recheck_not_open(shop, monkeypatch):
    """Live finding: the reviewer flagged the very bugs the tests proved; after the fix they aren't 'open'."""
    from trace_agent.scan.scanner import FixOutcome, ScanResult, ScanSummary

    touched = Finding(source=Source.REVIEW, evidence=Evidence.SUSPECTED, severity=Severity.HIGH,
                      title="off by one", location="shop/pricing.py:2")
    elsewhere = Finding(source=Source.REVIEW, evidence=Evidence.SUSPECTED, severity=Severity.HIGH,
                        title="divide by zero", location="shop/stats.py:3")
    task = AgentTask(description="x", project_root=shop)
    task.changed_files = [{"path": "shop/pricing.py", "change": "modified"}]
    summary = ScanSummary(before=ScanResult([touched, elsewhere], [], set(), 0.0),
                          fixes=[FixOutcome(touched, task=task)], after=ScanResult([], [], set(), 0.0))
    assert [f.title for f in summary.remaining] == ["divide by zero"]
    assert [f.title for f in summary.recheck] == ["off by one"]


def test_verified_fix_of_a_logged_error_counts_as_resolved(shop):
    """Live finding: the old traceback stays in the log, so re-detection alone would call it 'open'."""
    from trace_agent.scan.scanner import FixOutcome, ScanResult, ScanSummary

    logged = Finding(source=Source.LOGS, evidence=Evidence.STRONG, severity=Severity.MEDIUM,
                     title="Logged error: ZeroDivisionError", location="shop/stats.py:3")
    task = AgentTask(description="x", project_root=shop)
    task.start()
    edit = task.record_action(ToolCall(id="1", name="edit_file"), PermissionLevel.WRITE)
    task.advance_action(edit.seq, ActionStage.AUTHORIZED)
    task.advance_action(edit.seq, ActionStage.EXECUTED, result=ToolResult.success("ok"))
    task.add_verification("pytest", passed=True)
    task.finish(StopReason.VERIFIED_FIX, "fixed")
    summary = ScanSummary(before=ScanResult([logged], [], set(), 0.0), fixes=[FixOutcome(logged, task=task)],
                          after=ScanResult([logged], [], set(), 0.0))  # the log still contains the traceback
    assert [f.id for f in summary.resolved] == [logged.id] and summary.remaining == []


def test_review_skips_empty_files(shop):
    from trace_agent.scan.review import choose_files

    assert "shop/__init__.py" not in choose_files(shop, frozenset({"shop/__init__.py"}), set())


def test_report_only_scan_fixes_nothing(shop, monkeypatch):
    monkeypatch.setattr("trace_agent.scan.scanner.detect_project", lambda root: _with_pytest(root))
    before = (shop / "shop" / "pricing.py").read_text()
    summary = run_scan(shop, None, use_review=False, timeout=120)
    assert summary.fixes == [] and len(summary.remaining) == 2
    assert (shop / "shop" / "pricing.py").read_text() == before


def _with_pytest(root: Path):
    info = detect_project(root)
    info.test_command = f"{PY} -m pytest"
    return info


def test_detect_runs_review_only_with_a_model(shop, monkeypatch):
    monkeypatch.setattr("trace_agent.scan.scanner.detect_project", lambda root: _with_pytest(root))
    result = detect(shop, provider=None, use_review=True, timeout=120)
    assert next(r for r in result.reports if r.name == "review").skipped == "no model configured"


# ---- the failing test can't be "fixed" by editing it ---------------------------------------------------------


def test_fix_cannot_edit_the_failing_test_without_approval(shop, tmp_path):
    cheat = tool_call_response("edit_file", {"path": "tests/test_pricing.py",
                                             "expected_original": "assert total([1, 2]) == 3",
                                             "replacement": "assert total([1, 2]) == 2"})
    provider = ScriptedProvider([cheat, tool_call_response(FINISH_TOOL_NAME, {"outcome": "diagnosed", "summary": "s"})])
    orch = Orchestrator(provider, default_registry(), approver=DenyAllApprover(), settings=OrchestratorSettings(
        mode=ExecutionMode.AUTO, checkpoint_dir=tmp_path / "cp", protected_extra=frozenset({"tests/test_pricing.py"})))
    task = orch.run("fix test_total", shop)
    assert task.actions[0].stage is ActionStage.DENIED
    assert "assert total([1, 2]) == 3" in (shop / "tests" / "test_pricing.py").read_text()


# ---- CLI ----------------------------------------------------------------------------------------------------


def test_cli_scan_report_only(shop, monkeypatch):
    from trace_agent.cli.app import app

    monkeypatch.setattr("trace_agent.scan.scanner.detect_project", lambda root: _with_pytest(root))
    result = CliRunner().invoke(app, ["scan", "-C", str(shop), "--report-only", "--no-review"])
    assert result.exit_code == 2, result.output  # proven problems remain
    out = result.output
    assert "tests: 2 findings" in out and "proven" in out and "test_total" in out
    assert "review: skipped (disabled (--no-review))" in out
