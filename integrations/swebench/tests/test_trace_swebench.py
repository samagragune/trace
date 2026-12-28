"""The SWE-bench integration: hidden data, history-free checkouts, patch export, predictions, harness."""

from __future__ import annotations

import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from trace_swebench import cli, runner
from trace_swebench.broker import PLACEHOLDER_KEY, CredentialBroker, UpstreamSpec
from trace_swebench.dataset import HIDDEN_FIELDS, load_instances, sample_label
from trace_swebench.harness import harness_argv, summarize
from trace_swebench.patch import export_patch, init_private_git, snapshot_tree
from trace_swebench.util import git
from trace_swebench.workspace import prepare

GOLD = "diff --git a/pkg/core.py b/pkg/core.py\n+GOLD_FIX_MARKER\n"
TEST_PATCH = "diff --git a/tests/test_core.py b/tests/test_core.py\n+HIDDEN_TEST_MARKER\n"


# ---- fixtures: an upstream repository whose later commit contains the fix ------------------------


@pytest.fixture
def upstream(tmp_path: Path) -> tuple[Path, str, str]:
    """(url template root, base_commit, fix_commit) for repository 'acme/widget'."""
    repo = tmp_path / "remote" / "acme" / "widget"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "core.py").write_text("def area(w, h):\n    return w + h\n")
    (repo / "README.md").write_text("widget\n")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    (repo / "pkg" / "core.py").write_text("def area(w, h):\n    return w * h  # UPSTREAM_FIX\n")
    git(repo, "commit", "-qam", "fix area")
    fix = git(repo, "rev-parse", "HEAD").stdout.strip()
    return tmp_path / "remote", base, fix


@pytest.fixture
def dataset(tmp_path: Path, upstream) -> Path:
    _, base, _ = upstream
    rows = [
        {"instance_id": "acme__widget-1", "repo": "acme/widget", "base_commit": base,
         "problem_statement": "`area()` adds instead of multiplying.", "patch": GOLD, "test_patch": TEST_PATCH,
         "FAIL_TO_PASS": '["tests/test_core.py::test_area"]', "PASS_TO_PASS": "[]", "hints_text": "HINT_MARKER"},
        {"instance_id": "acme__widget-2", "repo": "acme/widget", "base_commit": base,
         "problem_statement": "README is terse.", "patch": GOLD, "test_patch": TEST_PATCH,
         "FAIL_TO_PASS": "[]", "PASS_TO_PASS": "[]", "hints_text": ""},
    ]
    path = tmp_path / "lite.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


# ---- dataset -------------------------------------------------------------------------------------


def test_instances_carry_only_agent_visible_fields(dataset):
    instances = load_instances(str(dataset), instance_ids=["acme__widget-1"])
    assert len(instances) == 1
    fields = vars(instances[0])
    assert set(fields) == {"instance_id", "repo", "base_commit", "problem_statement"}
    assert not any(h in fields for h in HIDDEN_FIELDS)
    with pytest.raises(SystemExit):
        load_instances(str(dataset), instance_ids=["nope"])


def test_results_are_labelled_as_a_sample_unless_the_full_split_ran():
    assert sample_label(25) == "SWE-bench Lite sample (n=25)"
    assert sample_label(300) == "SWE-bench Lite (full, n=300)"
    assert sample_label(5, split="dev") == "SWE-bench Lite dev split sample (n=5)"


# ---- workspace -----------------------------------------------------------------------------------


def test_workspace_is_at_base_commit_with_no_future_history(dataset, upstream, tmp_path):
    root, base, fix = upstream
    instance = load_instances(str(dataset), instance_ids=["acme__widget-1"])[0]
    ws = prepare(instance, tmp_path / "work", tmp_path / "cache", url_template=str(root) + "/{repo}")
    assert (ws.repo / "pkg" / "core.py").read_text() == "def area(w, h):\n    return w + h\n"
    log = git(ws.repo, "log", "--format=%H %s").stdout.strip().splitlines()
    assert len(log) == 1 and log[0].endswith("base snapshot")
    assert git(ws.repo, "cat-file", "-e", fix, check=False).returncode != 0  # the fix commit is unreachable
    everything = "".join(p.read_text(errors="ignore") for p in ws.root.rglob("*") if p.is_file() and ".git" not in p.parts)
    assert "UPSTREAM_FIX" not in everything and "GOLD_FIX_MARKER" not in everything
    assert "HIDDEN_TEST_MARKER" not in everything and "HINT_MARKER" not in everything


# ---- patch export --------------------------------------------------------------------------------


def test_patch_export_captures_every_change_and_drops_scratch_files(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "mod.py").write_text("x = 1\n")
    (ws / "gone.py").write_text("y = 2\n")
    gd = tmp_path / "snap.git"
    init_private_git(gd)
    start = snapshot_tree(gd, ws)
    (ws / "mod.py").write_text("x = 2\n")
    (ws / "gone.py").unlink()
    (ws / "new_helper.py").write_text("def helper():\n    return 1\n")  # untracked: plain git diff misses it
    (ws / "logo.bin").write_bytes(bytes(range(256)))
    (ws / "reproduce_issue.py").write_text("print('repro')\n")  # agent scratch: dropped
    (ws / "__pycache__").mkdir()
    (ws / "__pycache__" / "mod.cpython-311.pyc").write_bytes(b"\x00junk")
    (ws / ".env").write_text("TOKEN=secret\n")
    p = export_patch(gd, ws, start)
    files = dict((path, status) for status, path in p.files)
    assert files == {"mod.py": "M", "gone.py": "D", "new_helper.py": "A", "logo.bin": "A"}
    assert "GIT binary patch" in p.text and "TOKEN=secret" not in p.text and "repro" not in p.text

    # the patch applies to a clean copy of the start state, which is what the harness does
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "mod.py").write_text("x = 1\n")
    (clean / "gone.py").write_text("y = 2\n")
    git(clean, "init", "-q")
    (tmp_path / "model.patch").write_bytes(p.text.encode())
    git(clean, "apply", str(tmp_path / "model.patch"))
    assert (clean / "mod.py").read_text() == "x = 2\n" and (clean / "new_helper.py").exists()
    assert not (clean / "gone.py").exists()


# ---- predict end to end (Trace replaced by a stand-in process) ------------------------------------

FAKE_TRACE = r'''
import sqlite3, sys, os, pathlib
args = sys.argv[1:]
repo = pathlib.Path(args[args.index("-C") + 1])
issue = pathlib.Path(args[args.index("--description-file") + 1]).read_text()
assert "GEMINI_API_KEY" in os.environ and "SHOULD_NOT_LEAK" not in os.environ
pathlib.Path(os.environ["TRACE_HOME"], "seen_key.txt").write_text(os.environ["GEMINI_API_KEY"])
if "multiplying" in issue:
    core = repo / "pkg" / "core.py"
    core.write_text(core.read_text().replace("w + h", "w * h"))
db = sqlite3.connect(pathlib.Path(os.environ["TRACE_HOME"]) / "history.db")
db.execute("CREATE TABLE tasks (id TEXT, status TEXT, stop_reason TEXT, iterations INT, model_calls INT, "
           "prompt_tokens INT, completion_tokens INT, created_at TEXT)")
db.execute("INSERT INTO tasks VALUES ('t', 'completed', 'unverified_patch', 7, 7, 1000, 200, '2026')")
db.commit()
'''


def test_predict_writes_official_predictions_and_resumes(dataset, upstream, tmp_path, monkeypatch):
    root, _, _ = upstream
    script = tmp_path / "fake_trace.py"
    script.write_text(FAKE_TRACE)
    monkeypatch.setattr(runner, "trace_argv", lambda cfg, issue, repo: [sys.executable, str(script), "-C", str(repo),
                                                                          "--description-file", str(issue)])
    monkeypatch.setenv("GEMINI_API_KEY", "REAL-KEY")
    monkeypatch.setenv("SHOULD_NOT_LEAK", "x")
    cfg = runner.PredictConfig(provider="gemini", model="m", model_name="trace__m", key_env="GEMINI_API_KEY",
                               workdir=tmp_path / "work", cache=tmp_path / "cache", use_broker=False,
                               repo_url_template=str(root) + "/{repo}", keep_workspaces=True)
    out = tmp_path / "predictions.jsonl"
    instances = load_instances(str(dataset))
    runner.predict(instances, cfg, out, log=lambda s: None)

    lines = [json.loads(l) for l in out.read_text().splitlines()]
    assert [set(l) for l in lines] == [{"instance_id", "model_name_or_path", "model_patch"}] * 2
    first, second = lines
    assert first["instance_id"] == "acme__widget-1" and first["model_name_or_path"] == "trace__m"
    assert "-    return w + h" in first["model_patch"] and "+    return w * h" in first["model_patch"]
    assert second["model_patch"] == ""  # no change is still a prediction (an empty one)
    meta = [json.loads(l) for l in out.with_suffix(".meta.jsonl").read_text().splitlines()]
    assert meta[0]["trace_stop_reason"] == "unverified_patch" and meta[0]["prompt_tokens"] == 1000

    # resuming skips finished instances
    runner.predict(instances, cfg, out, log=lambda s: None)
    assert len(out.read_text().splitlines()) == 2


def test_key_leaves_the_environment_before_any_child_process(dataset, upstream, tmp_path, monkeypatch):
    """Found live: datasets' multiprocessing resource tracker inherited the key from os.environ and
    exposed it via /proc/<pid>/environ to every process of the same user for the whole run."""
    import subprocess

    root, _, _ = upstream
    script = tmp_path / "fake_trace.py"
    script.write_text(FAKE_TRACE)
    monkeypatch.setattr(runner, "trace_argv", lambda cfg, issue, repo: [sys.executable, str(script), "-C", str(repo),
                                                                          "--description-file", str(issue)])
    monkeypatch.setenv("GEMINI_API_KEY", "REAL-KEY")
    key = runner.take_key("GEMINI_API_KEY")
    assert key == "REAL-KEY" and "GEMINI_API_KEY" not in os.environ
    child = subprocess.run([sys.executable, "-c", "import os; print(os.environ.get('GEMINI_API_KEY'))"],
                           capture_output=True, text=True)
    assert child.stdout.strip() == "None"
    cfg = runner.PredictConfig(provider="gemini", model="m", model_name="trace__m", key_env="GEMINI_API_KEY",
                               api_key=key, workdir=tmp_path / "work", cache=tmp_path / "cache", use_broker=True,
                               repo_url_template=str(root) + "/{repo}", keep_workspaces=True)
    assert "REAL-KEY" not in repr(cfg)
    runner.predict(load_instances(str(dataset), instance_ids=["acme__widget-1"]), cfg, tmp_path / "p.jsonl",
                   log=lambda s: None)
    assert "GEMINI_API_KEY" not in os.environ
    assert (tmp_path / "work" / "acme__widget-1" / "trace_home" / "seen_key.txt").read_text() == PLACEHOLDER_KEY


def test_with_the_broker_trace_never_receives_the_real_key(dataset, upstream, tmp_path, monkeypatch):
    root, _, _ = upstream
    script = tmp_path / "fake_trace.py"
    script.write_text(FAKE_TRACE)
    monkeypatch.setattr(runner, "trace_argv", lambda cfg, issue, repo: [sys.executable, str(script), "-C", str(repo),
                                                                          "--description-file", str(issue)])
    monkeypatch.setenv("GEMINI_API_KEY", "REAL-KEY")
    cfg = runner.PredictConfig(provider="gemini", model="m", model_name="trace__m", key_env="GEMINI_API_KEY",
                               workdir=tmp_path / "work", cache=tmp_path / "cache", use_broker=True,
                               repo_url_template=str(root) + "/{repo}", keep_workspaces=True)
    runner.predict(load_instances(str(dataset), instance_ids=["acme__widget-1"]), cfg, tmp_path / "p.jsonl",
                   log=lambda s: None)
    home = tmp_path / "work" / "acme__widget-1" / "trace_home"
    assert (home / "seen_key.txt").read_text() == PLACEHOLDER_KEY
    config = (home / "config.toml").read_text()
    assert "REAL-KEY" not in config and 'base_url = "http://127.0.0.1:' in config


def test_predict_refuses_host_execution_without_explicit_flag(dataset, monkeypatch, capsys):
    monkeypatch.setattr(cli, "in_container", lambda: False)
    code = cli.main(["predict", "--dataset", str(dataset), "--model", "m"])
    assert code == 2 and "Refusing to run" in capsys.readouterr().err


# ---- the official harness ------------------------------------------------------------------------


def test_harness_command_is_the_official_one(tmp_path, capsys):
    argv = harness_argv(predictions="p.jsonl", run_id="r1", max_workers=4, instance_ids=["a", "b"], python="py")
    assert argv == ["py", "-m", "swebench.harness.run_evaluation", "--dataset_name", "SWE-bench/SWE-bench_Lite",
                    "--split", "test", "--predictions_path", "p.jsonl", "--max_workers", "4", "--run_id", "r1",
                    "--instance_ids", "a", "b"]
    preds = tmp_path / "p.jsonl"
    preds.write_text(json.dumps({"instance_id": "x__y-1", "model_name_or_path": "trace__m", "model_patch": ""}) + "\n")
    assert cli.main(["evaluate", "--predictions", str(preds), "--run-id", "r1", "--dry-run"]) == 0
    printed = capsys.readouterr().out
    assert "swebench.harness.run_evaluation" in printed and "--instance_ids x__y-1" in printed


def test_summary_reads_the_harness_report_and_labels_the_sample(tmp_path):
    (tmp_path / "trace__m.r1.json").write_text(json.dumps({
        "total_instances": 300, "submitted_instances": 20, "completed_instances": 19, "resolved_instances": 5,
        "unresolved_instances": 14, "empty_patch_instances": 1, "error_instances": 0, "resolved_ids": ["a"],
    }))
    meta = tmp_path / "p.meta.jsonl"
    meta.write_text(json.dumps({"model_name_or_path": "trace__m", "trace_stop_reason": "verified_fix",
                                "prompt_tokens": 10, "completion_tokens": 5, "seconds": 3}) + "\n")
    s = summarize(tmp_path, "trace__m", "r1", meta=meta)
    assert s["label"] == "SWE-bench Lite sample (n=20)" and s["resolved"] == 5 and s["resolved_rate"] == 0.25
    assert s["trace"]["stop_reasons"] == {"verified_fix": 1} and s["trace"]["total_tokens"] == 15


# ---- credential broker ---------------------------------------------------------------------------


class _Echo(BaseHTTPRequestHandler):
    seen: list = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        _Echo.seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
        out = json.dumps({"echo_key": self.headers.get("x-goog-api-key")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


@pytest.fixture
def echo():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Echo)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Echo.seen = []
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_broker_swaps_credentials_and_redacts(echo):
    spec = UpstreamSpec(echo, "google", ("/models/",), "/v1beta")
    with CredentialBroker(spec, "REAL-KEY-123") as b:
        req = urllib.request.Request(b.url + "/models/m:generateContent?key=" + PLACEHOLDER_KEY + "&alt=sse",
                                     data=b"{}", method="POST",
                                     headers={"x-goog-api-key": PLACEHOLDER_KEY, "Authorization": "Bearer stolen"})
        body = urllib.request.urlopen(req).read().decode()
    seen = _Echo.seen[0]
    assert seen["path"] == "/v1beta/models/m:generateContent?alt=sse"
    assert seen["headers"]["x-goog-api-key"] == "REAL-KEY-123" and "authorization" not in seen["headers"]
    assert "REAL-KEY-123" not in body and "[REDACTED]" in body


def test_broker_rejects_other_paths(echo):
    spec = UpstreamSpec(echo, "google", ("/models/",), "/v1beta")
    with CredentialBroker(spec, "K") as b:
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(urllib.request.Request(b.url + "/admin/../models/x", data=b"{}", method="POST"))
        assert exc.value.code == 403
    assert _Echo.seen == []


@pytest.mark.parametrize("provider", ["nvidia_nim", "groq", "openrouter"])
def test_openai_style_base_url_reaches_the_upstream_with_a_bearer_key(echo, provider):
    """An OpenAI-style client sends {base_url}/chat/completions; that path must pass the broker."""
    from dataclasses import replace

    from trace_swebench.broker import UPSTREAMS

    spec = replace(UPSTREAMS[provider], origin=echo)
    with CredentialBroker(spec, "REAL-KEY-123") as b:
        req = urllib.request.Request(b.base_url + "/chat/completions", data=b"{}", method="POST",
                                     headers={"Authorization": "Bearer " + PLACEHOLDER_KEY})
        urllib.request.urlopen(req).read()
    seen = _Echo.seen[0]
    assert seen["path"] == spec.client_path + "/chat/completions"
    assert seen["headers"]["authorization"] == "Bearer REAL-KEY-123"


def test_integration_never_imports_trace():
    """Trace is driven as an external process; the integration depends on no Trace internals."""
    import ast

    import trace_swebench

    for path in Path(trace_swebench.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            assert not any(n.split(".")[0] == "trace_agent" for n in names), path
