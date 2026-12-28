"""Run Trace on SWE-bench instances and write predictions in the official format.

Per instance: fresh workspace at ``base_commit`` -> isolated TRACE_HOME with a generated profile ->
``python -m trace_agent run --description-file <issue> -C <repo> --mode auto`` as an external
process with no TTY (anything needing approval is denied by Trace and recorded) -> export the full
patch from the private snapshot -> append one line to ``predictions.jsonl``::

    {"instance_id": ..., "model_name_or_path": ..., "model_patch": ...}

The patch is exported whatever Trace's outcome (fixed, patched, iteration limit...): the official
harness, not Trace and not this integration, decides whether an instance is resolved. Run metadata
(Trace's stop reason, tokens, time) goes to a separate ``<predictions>.meta.jsonl``; it never
influences the prediction.

Predictions are appended as each instance finishes, so an interrupted run resumes where it stopped.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from trace_swebench.broker import PLACEHOLDER_KEY, CredentialBroker
from trace_swebench.dataset import Instance
from trace_swebench.patch import DEFAULT_PATH_EXCLUDES, PatchExportError, export_patch
from trace_swebench.util import clean_env, rmtree, run
from trace_swebench.workspace import DEFAULT_REPO_URL, prepare

# The environment variable *Trace* reads each provider's key from (Trace's provider registry).
TRACE_KEY_ENV = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY",
                 "nvidia_nim": "NVIDIA_API_KEY"}
PROFILE = "swebench"


@dataclass
class PredictConfig:
    provider: str
    model: str
    model_name: str  # model_name_or_path in predictions; names the harness's log directory
    key_env: str  # where THIS process reads the real key from
    workdir: Path
    cache: Path
    trace_python: str = sys.executable
    use_broker: bool = True
    max_iterations: int = 50
    trace_timeout: float = 1800.0  # wall clock per instance
    request_timeout: float = 180.0
    keep_workspaces: bool = False
    path_excludes: tuple[str, ...] = DEFAULT_PATH_EXCLUDES
    repo_url_template: str = DEFAULT_REPO_URL
    # The real key, held in memory only. take_key() moves it out of os.environ at startup so that no
    # child process (git, a library's helper process, Trace) can inherit it or expose it via /proc.
    api_key: str = field(default="", repr=False, compare=False)


def take_key(key_env: str) -> str:
    """Remove the provider key from this process's environment and return it."""
    return os.environ.pop(key_env, "").strip() if key_env else ""


@dataclass
class InstanceResult:
    instance_id: str
    patch_chars: int = 0
    patch_lines: int = 0
    patch_files: list[str] = field(default_factory=list)
    trace_exit: int | None = None
    trace_timed_out: bool = False
    trace_status: str | None = None
    trace_stop_reason: str | None = None
    iterations: int = 0
    model_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None  # setup / export failure (an integration problem, not an agent result)
    logs: str | None = None


def default_model_name(model: str) -> str:
    return "trace__" + re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-")


def _toml(s: str) -> str:
    return json.dumps(s)  # a JSON string is a valid TOML basic string for these inputs


def write_trace_config(home: Path, cfg: PredictConfig, base_url: str | None) -> None:
    lines = ["schema_version = 1", f"active_profile = {_toml(PROFILE)}", "", f"[profiles.{PROFILE}]",
             f"provider = {_toml(cfg.provider)}", f"model = {_toml(cfg.model)}",
             f"timeout_seconds = {float(cfg.request_timeout)}", "max_retries = 3"]
    if base_url:
        lines.append(f"base_url = {_toml(base_url)}")
    lines += ["", "[agent]", 'execution_mode = "auto"', f"max_iterations = {int(cfg.max_iterations)}"]
    (home / "config.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_trace_history(db: Path) -> dict:
    """The task row Trace wrote to its own history.db (opened read-only after Trace exited)."""
    if not db.exists():
        return {}
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 1").fetchone()
        return dict(row) if row else {}
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def trace_argv(cfg: PredictConfig, issue_file: Path, repo: Path) -> list[str]:
    return [cfg.trace_python, "-m", "trace_agent", "run", "--description-file", str(issue_file), "-C", str(repo),
            "--mode", "auto", "--profile", PROFILE, "--max-iterations", str(cfg.max_iterations)]


def run_instance(instance: Instance, cfg: PredictConfig, broker: CredentialBroker | None) -> tuple[str, InstanceResult]:
    """Returns (model_patch, result). The patch is "" when Trace changed nothing or setup failed."""
    result = InstanceResult(instance_id=instance.instance_id)
    started = time.monotonic()
    try:
        ws = prepare(instance, cfg.workdir, cfg.cache, url_template=cfg.repo_url_template)
    except Exception as exc:  # noqa: BLE001
        result.error = f"workspace setup failed: {exc}"
        return "", result
    result.logs = str(ws.logs)

    # The issue text goes in a file outside the repository (the agent cannot edit or diff it).
    issue_file = ws.root / "problem_statement.md"
    issue_file.write_text(instance.problem_statement, encoding="utf-8")
    trace_key_env = TRACE_KEY_ENV.get(cfg.provider, cfg.key_env)
    if broker is not None:
        write_trace_config(ws.trace_home, cfg, broker.base_url)
        key_value = PLACEHOLDER_KEY  # Trace's process never holds the real key
    else:
        write_trace_config(ws.trace_home, cfg, None)
        key_value = cfg.api_key
    env = clean_env({"TRACE_HOME": str(ws.trace_home), trace_key_env: key_value}, home=ws.home)
    proc = run(trace_argv(cfg, issue_file, ws.repo), cwd=ws.repo, env=env, timeout=cfg.trace_timeout,
               stdout_path=ws.logs / "trace.stdout.txt", stderr_path=ws.logs / "trace.stderr.txt")
    result.trace_exit, result.trace_timed_out = proc.returncode, proc.timed_out

    row = read_trace_history(ws.trace_home / "history.db")
    result.trace_status, result.trace_stop_reason = row.get("status"), row.get("stop_reason")
    for key in ("iterations", "model_calls", "prompt_tokens", "completion_tokens"):
        setattr(result, key, int(row.get(key) or 0))

    patch = ""
    try:
        exported = export_patch(ws.git_dir, ws.repo, ws.start_tree, cfg.path_excludes)
        patch = exported.text
        result.patch_chars, result.patch_lines = len(patch), exported.changed_lines
        result.patch_files = [f"{status} {path}" for status, path in exported.files]
        (ws.logs / "model.patch").write_text(patch, encoding="utf-8", newline="\n")
    except PatchExportError as exc:
        result.error = f"patch export failed: {exc}"
    result.seconds = round(time.monotonic() - started, 1)
    (ws.logs / "meta.json").write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")
    if not cfg.keep_workspaces:
        # Keep logs (small, useful); drop the checkout, Trace's home and the snapshot repository.
        for name in ("repo", "snapshot.git", "home"):
            rmtree(ws.root / name)
    return patch, result


def done_ids(predictions: Path) -> set[str]:
    if not predictions.exists():
        return set()
    out = set()
    for line in predictions.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.add(json.loads(line)["instance_id"])
    return out


def prediction_line(instance_id: str, model_name: str, patch: str) -> str:
    return json.dumps({"instance_id": instance_id, "model_name_or_path": model_name, "model_patch": patch})


def predict(instances: list[Instance], cfg: PredictConfig, predictions: Path, *,
            log=lambda s: print(s, flush=True)) -> list[InstanceResult]:
    predictions.parent.mkdir(parents=True, exist_ok=True)
    meta_path = predictions.with_suffix(".meta.jsonl")
    skip = done_ids(predictions)
    todo = [i for i in instances if i.instance_id not in skip]
    if skip:
        log(f"resuming: {len(instances) - len(todo)} of {len(instances)} instances already in {predictions.name}")
    broker = None
    if not cfg.api_key:
        cfg.api_key = take_key(cfg.key_env)
    else:
        os.environ.pop(cfg.key_env, None)
    if not cfg.api_key:
        raise SystemExit(f"${cfg.key_env} is not set" + (" (the broker needs the provider key)" if cfg.use_broker else ""))
    if cfg.use_broker:
        broker = CredentialBroker.for_provider(cfg.provider, cfg.key_env, key=cfg.api_key,
                                               timeout=cfg.request_timeout + 60).start()
    results = []
    try:
        for n, instance in enumerate(todo, 1):
            log(f"[{n}/{len(todo)}] {instance.instance_id} ...")
            patch, result = run_instance(instance, cfg, broker)
            with predictions.open("a", encoding="utf-8", newline="\n") as f:
                f.write(prediction_line(instance.instance_id, cfg.model_name, patch) + "\n")
            meta = {**asdict(result), "model_name_or_path": cfg.model_name, "provider": cfg.provider,
                    "model": cfg.model, "finished_at": datetime.now(UTC).isoformat()}
            with meta_path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(meta) + "\n")
            results.append(result)
            outcome = result.error or f"trace: {result.trace_stop_reason or 'no record'}"
            log(f"    {outcome}; patch {result.patch_lines} lines in {len(result.patch_files)} files; "
                f"{result.prompt_tokens + result.completion_tokens:,} tokens; {result.seconds:.0f}s")
    finally:
        if broker is not None:
            broker.stop()
    return results
