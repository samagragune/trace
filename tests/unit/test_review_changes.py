"""Build 010 follow-up: "check my changes" reviews the diff and can't conclude without reading it."""

import subprocess
from pathlib import Path

import pytest

from trace_agent.agent.orchestrator import FINISH_TOOL_NAME, Orchestrator, OrchestratorSettings
from trace_agent.agent.state import StopReason
from trace_agent.context.changes import collect_changes, is_review_request, parse_diff
from trace_agent.observability.events import EventType, InMemoryEventSink
from trace_agent.providers.scripted import ScriptedProvider, tool_call_response
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.tools.builtin import default_registry

ORIGINAL = '''\
def total(items, discount):
    subtotal = sum(i["price"] for i in items)
    if discount < 0:
        raise ValueError("discount must be positive")
    rate = discount / 100
    return subtotal * (1 - rate)


def label(user):
    name = user.get("name", "anonymous")
    return name.title()
'''

# The user's edit: deleted the validation and the line that defines `rate`, and the label's return.
EDITED = '''\
def total(items, discount):
    subtotal = sum(i["price"] for i in items)
    return subtotal * (1 - rate)


def label(user):
    name = user.get("name", "anonymous")
'''


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "shop").mkdir(parents=True)
    (root / "shop" / "cart.py").write_text(ORIGINAL, encoding="utf-8")
    (root / "README.md").write_text("shop\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    git(root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init")
    (root / "shop" / "cart.py").write_text(EDITED, encoding="utf-8")
    (root / "shop" / "new_helper.py").write_text("def helper():\n    return undefined_thing\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("text", [
    "I have made some problems in the code, check and fix. Report what was wrong?",
    "Check for minor bugs in the current code",
    "review my changes",
    "any bugs?",
    "what's wrong with what I changed",
])
def test_review_intent_detected(text):
    assert is_review_request(text)


@pytest.mark.parametrize("text", ["Checkout fails with ValueError, fix it", "where is the retry logic?", "hi"])
def test_ordinary_requests_are_not_reviews(text):
    assert not is_review_request(text)


def test_collect_changes_shows_deleted_lines_new_files_and_static_findings(repo):
    changes = collect_changes(repo)
    paths = [f.path for f in changes.files]
    assert paths[:2] == ["shop/cart.py", "shop/new_helper.py"]
    cart = changes.files[0]
    assert cart.status == "modified" and cart.removed == 4
    text = changes.render()
    assert '      -     if discount < 0:' in text and "      -     rate = discount / 100" in text
    assert "undefined name 'rate'" in text and "undefined name 'undefined_thing'" in text
    assert "[in or next to a changed line]" in text
    targets = changes.review_targets()
    assert set(targets) == {"shop/cart.py", "shop/new_helper.py"}


def test_parse_diff_line_numbers():
    diff = (
        "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -3,4 +3,2 @@ def f():\n"
        "     a = 1\n-    b = 2\n-    c = 3\n     return a\n"
    )
    [change] = parse_diff(diff)
    assert change.hunks[0].new_range == (3, 4) and change.removed == 2


def _run(repo, steps):
    provider = ScriptedProvider(steps)
    sink = InMemoryEventSink()
    task = Orchestrator(
        provider, default_registry(), settings=OrchestratorSettings(mode=ExecutionMode.PLAN), sink=sink
    ).run("I made some changes, check them for bugs", repo)
    return task, provider, sink


def finish(outcome="no_fix_needed", summary="looks fine"):
    return tool_call_response(FINISH_TOOL_NAME, {"outcome": outcome, "summary": summary})


def test_review_context_is_in_the_first_prompt(repo):
    _, provider, _ = _run(repo, [finish(), finish()])
    first = provider.requests[0].messages[1].content
    assert "This is a review of the user's own changes" in first and "undefined name 'rate'" in first


def test_all_good_is_rejected_until_every_changed_region_is_read(repo):
    def read(path, a, b):
        return tool_call_response("read_file", {"path": path, "start_line": a, "end_line": b})

    task, provider, sink = _run(repo, [
        finish(),                                   # rejected: nothing read
        read("shop/cart.py", 1, 8),
        finish(),                                   # rejected: new_helper.py not read
        read("shop/new_helper.py", 1, 2),
        finish("diagnosed", "rate is undefined"),   # accepted
    ])
    assert task.stop_reason is StopReason.DIAGNOSED
    rejected = [e.payload["reason"] for e in sink.events
                if e.type is EventType.AGENT_DECISION and e.payload.get("decision") == "finish_rejected"]
    assert len(rejected) == 2
    assert "shop/cart.py" in rejected[0] and "shop/new_helper.py" in rejected[0]
    assert "shop/cart.py" not in rejected[1] and "shop/new_helper.py" in rejected[1]


def test_review_guard_gives_up_after_two_rejections(repo):
    task, _, _ = _run(repo, [finish(), finish(), finish()])
    assert task.stop_reason is StopReason.NO_FIX_NEEDED  # never an endless loop


def test_non_review_request_has_no_guard(repo):
    provider = ScriptedProvider([finish("answered", "it computes totals")])
    task = Orchestrator(provider, default_registry(), settings=OrchestratorSettings(mode=ExecutionMode.PLAN)).run(
        "where is the total computed?", repo
    )
    assert task.stop_reason is StopReason.ANSWERED
    assert "review of the user's own changes" not in provider.requests[0].messages[1].content
