"""Trace ships as a standalone debugging agent: no benchmark runner, dataset or scorer inside it.

Evaluation is SWE-bench Lite with the official harness. The small integration that launches Trace
on SWE-bench instances lives in integrations/swebench/, outside the trace_agent package, and drives
Trace as an external process (docs/BENCHMARKS.md). These tests keep that boundary from eroding.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from typer.testing import CliRunner

import trace_agent
from trace_agent.cli.app import app

PACKAGE_ROOT = Path(trace_agent.__file__).parent


def test_no_benchmark_module_ships_with_trace() -> None:
    assert importlib.util.find_spec("trace_agent.benchmark") is None
    assert not (PACKAGE_ROOT / "benchmark").exists()


def test_cli_has_no_benchmark_or_scoring_command() -> None:
    names = {cmd.name for cmd in app.registered_commands} | {grp.name for grp in app.registered_groups}
    assert not any(n and ("bench" in n or "score" in n or "eval" in n) for n in names), names
    result = CliRunner().invoke(app, ["benchmark"])
    assert result.exit_code != 0


def test_runtime_code_never_mentions_benchmark_tooling() -> None:
    offenders = [
        str(path.relative_to(PACKAGE_ROOT))
        for path in PACKAGE_ROOT.rglob("*.py")
        if any(word in path.read_text(encoding="utf-8").lower() for word in ("benchmark", "swe-bench", "swebench", "trace_bench"))
    ]
    assert offenders == []
