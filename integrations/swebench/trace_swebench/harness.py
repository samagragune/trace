"""The official SWE-bench harness, invoked unmodified; and reading what it reports.

This module never decides correctness. ``evaluate`` runs::

    python -m swebench.harness.run_evaluation --dataset_name ... --predictions_path ... \\
        --max_workers N --run_id ID [--instance_ids ...]

exactly as documented by SWE-bench, and ``summarize`` reads the summary file the harness writes
(``<model_name_or_path>.<run_id>.json`` in the directory it ran in), labelling the result as a
sample when fewer than all instances of the split were evaluated.

Official requirements: x86_64 Linux (or WSL2 on Windows), Docker, ~120 GB free disk, 16 GB RAM,
8+ CPU cores; ``max_workers`` at most ``min(0.75 * cpu_count, 24)``.
"""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from trace_swebench.dataset import DEFAULT_DATASET, DEFAULT_SPLIT, sample_label


def check_harness() -> list[str]:
    """Problems that prevent running the official harness here (empty list = ready)."""
    problems = []
    if sys.platform == "win32":
        problems.append("native Windows is not supported by the harness; run inside WSL2 (x86_64 Linux)")
    if platform.machine().lower() not in ("x86_64", "amd64"):
        problems.append(f"the harness's images target x86_64; this machine is {platform.machine()}")
    if shutil.which("docker") is None:
        problems.append("docker is not installed or not on PATH")
    else:
        info = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True)
        if info.returncode != 0:
            problems.append("the Docker daemon is not reachable (is it running, and may this user use it?)")
    if importlib.util.find_spec("swebench") is None:
        problems.append("the 'swebench' package is not installed in this interpreter (pip install swebench)")
    free_gb = shutil.disk_usage(Path.cwd()).free / 1e9
    if free_gb < 120:
        problems.append(f"only {free_gb:.0f} GB free here; SWE-bench recommends about 120 GB")
    return problems


def max_workers_limit() -> int:
    return max(1, min(int(0.75 * (os.cpu_count() or 1)), 24))


def harness_argv(*, predictions: str, run_id: str, max_workers: int, dataset: str = DEFAULT_DATASET,
                 split: str = DEFAULT_SPLIT, instance_ids: list[str] | None = None,
                 python: str | None = None) -> list[str]:
    argv = [python or sys.executable, "-m", "swebench.harness.run_evaluation",
            "--dataset_name", dataset, "--split", split, "--predictions_path", predictions,
            "--max_workers", str(max_workers), "--run_id", run_id]
    if instance_ids:
        argv += ["--instance_ids", *instance_ids]
    return argv


def instance_ids_in(predictions: Path) -> list[str]:
    return [json.loads(line)["instance_id"] for line in predictions.read_text(encoding="utf-8").splitlines() if line.strip()]


def model_names_in(predictions: Path) -> set[str]:
    return {json.loads(line)["model_name_or_path"] for line in predictions.read_text(encoding="utf-8").splitlines()
            if line.strip()}


def summary_path(cwd: Path, model_name: str, run_id: str) -> Path:
    return cwd / f"{model_name.replace('/', '__')}.{run_id}.json"


def summarize(cwd: Path, model_name: str, run_id: str, *, dataset: str = DEFAULT_DATASET, split: str = DEFAULT_SPLIT,
              meta: Path | None = None) -> dict:
    """The harness's own summary, plus a correct sample label and (optionally) Trace run metadata."""
    path = summary_path(cwd, model_name, run_id)
    if not path.exists():
        raise SystemExit(f"no harness summary at {path}; run the evaluation first (same --run-id, same directory)")
    report = json.loads(path.read_text(encoding="utf-8"))
    submitted = int(report.get("submitted_instances") or 0)
    resolved = int(report.get("resolved_instances") or 0)
    out = {
        "label": sample_label(submitted, dataset, split),
        "resolved": resolved,
        "submitted": submitted,
        "resolved_rate": round(resolved / submitted, 4) if submitted else None,
        "completed": report.get("completed_instances"),
        "empty_patches": report.get("empty_patch_instances"),
        "errors": report.get("error_instances"),
        "resolved_ids": report.get("resolved_ids", []),
        "harness_summary": str(path),
    }
    if meta is not None and meta.exists():
        rows = [json.loads(line) for line in meta.read_text(encoding="utf-8").splitlines() if line.strip()]
        rows = [r for r in rows if r.get("model_name_or_path") == model_name]
        stops: dict[str, int] = {}
        for r in rows:
            key = r.get("error") and "integration_error" or r.get("trace_stop_reason") or "no_record"
            stops[key] = stops.get(key, 0) + 1
        out["trace"] = {
            "instances": len(rows),
            "stop_reasons": stops,
            "total_tokens": sum((r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0) for r in rows),
            "mean_seconds": round(sum(r.get("seconds") or 0 for r in rows) / len(rows), 1) if rows else None,
        }
    return out
