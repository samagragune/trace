"""Deterministic bug detectors: failing tests, static analysers, syntax errors, logs.

No model is involved here. Every finding comes from a tool's actual output, so these are
PROVEN (or STRONG, for logs). Each detector:

* runs only what the project already has (its test command; analysers that are installed and,
  for opinionated ones, configured), so a scan never invents a toolchain;
* is read-only: commands are SAFE-class, run without a shell, time-limited, and given no provider
  keys;
* reports why it was skipped, so "no findings" is never confused with "didn't look".

Parsers are pure functions of tool output, so they are unit-tested against real formats.
"""

from __future__ import annotations

import os
import re
import shutil
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from trace_agent.context.project import ProjectInfo, iter_project_files
from trace_agent.context.stacktrace import locate_frames, parse_stack_traces
from trace_agent.safety.commands import split_command
from trace_agent.scan.findings import Evidence, Finding, Severity, Source
from trace_agent.tools.process import ProcessResult, run_process

MAX_PER_DETECTOR = 15
SYNTAX_SCAN_LIMIT = 3_000
LOG_MAX_AGE_DAYS = 14
LOG_MAX_BYTES = 2_000_000


@dataclass
class DetectorReport:
    name: str
    findings: list[Finding] = field(default_factory=list)
    ran: str | None = None  # the command, if one was run
    skipped: str | None = None  # why it did not run
    failing_tests: set[str] = field(default_factory=set)  # tests detector only (baseline for regressions)
    ok: bool = True


@dataclass
class ScanEnv:
    root: Path
    project: ProjectInfo
    timeout: float = 300.0
    scrub_env: frozenset[str] = frozenset()
    recent_files: frozenset[str] = frozenset()

    def run(self, command: str) -> ProcessResult:
        return run_process(split_command(command), self.root, timeout=self.timeout, scrub_env=self.scrub_env)


def _rel(root: Path, raw: str) -> str:
    """Normalize a tool-reported path to project-relative posix."""
    path = Path(raw.strip())
    if path.is_absolute():
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()
    return path.as_posix().removeprefix("./")


def _quote(arg: str) -> str:
    return f'"{arg}"' if any(c.isspace() for c in arg) else arg


# =============================================================================== tests

_PYTEST_FAILED = re.compile(r"^(FAILED|ERROR) (\S+?)(?: - (.*))?$", re.M)
_PYTEST_SECTION = re.compile(r"^_{3,} (.+?) _{3,}$", re.M)
_GO_FAIL = re.compile(r"^--- FAIL: (\S+)", re.M)
_CARGO_FAIL = re.compile(r"^test (\S+) \.\.\. FAILED$", re.M)
_JEST_FAIL = re.compile(r"^\s+● (.+)$", re.M)


def parse_pytest_failures(output: str) -> list[tuple[str, str, str]]:
    """[(node id, kind FAILED|ERROR, message)] from pytest's short summary, plus each test's section."""
    sections: dict[str, str] = {}
    heads = list(_PYTEST_SECTION.finditer(output))
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(output)
        body = output[head.end():end]
        body = body.split("\n=", 1)[0]  # stop at "=== short test summary" etc.
        sections[head.group(1).strip()] = body.strip()
    results = []
    for kind, node, msg in _PYTEST_FAILED.findall(output):
        name = node.split("::")[-1]
        detail = next((v for k, v in sections.items() if k.endswith(name) or name.endswith(k.split(".")[-1])), "")
        results.append((node, kind, (msg or "").strip() + ("\n" + detail if detail else "")))
    return results


def detect_tests(env: ScanEnv) -> DetectorReport:
    report = DetectorReport("tests")
    command = env.project.test_command
    if not command:
        report.skipped = "no test command detected"
        return report
    pytest = "pytest" in command
    run_cmd = f"{command} -rfE --tb=short -q -p no:cacheprovider" if pytest else command
    report.ran = run_cmd
    proc = env.run(run_cmd)
    output = proc.combined_output()
    if proc.not_found:
        report.skipped, report.ok = proc.stderr, False
        return report
    if proc.timed_out:
        report.skipped, report.ok = f"test suite timed out after {env.timeout:.0f}s", False
        return report
    if proc.exit_code == 0:
        return report
    if pytest and proc.exit_code == 5:
        report.skipped = "pytest collected no tests"
        return report

    if pytest:
        for node, kind, detail in parse_pytest_failures(output)[:MAX_PER_DETECTOR]:
            test_file = node.split("::", 1)[0]
            report.failing_tests.add(node)
            report.findings.append(Finding(
                source=Source.TESTS, evidence=Evidence.PROVEN, severity=Severity.HIGH,
                title=f"Test {'error' if kind == 'ERROR' else 'fails'}: {node.split('::')[-1]}" + (
                    f" ({detail.splitlines()[0][:120]})" if detail.strip() else ""),
                location=node, detail=detail, tool="pytest",
                reproduce=f"{command} {_quote(node)} -q", protect=[test_file],
                recently_changed=test_file in env.recent_files,
            ))
    else:
        names = (_GO_FAIL.findall(output) or _CARGO_FAIL.findall(output) or _JEST_FAIL.findall(output))
        for name in names[:MAX_PER_DETECTOR]:
            report.failing_tests.add(name)
            report.findings.append(Finding(
                source=Source.TESTS, evidence=Evidence.PROVEN, severity=Severity.HIGH,
                title=f"Test fails: {name.strip()}", location=name.strip(), detail=output[-1500:],
                tool=command.split()[0], reproduce=command,
            ))
    if not report.findings:  # failed, but in a format we don't parse: still one proven finding
        report.failing_tests.add("<suite>")
        report.findings.append(Finding(
            source=Source.TESTS, evidence=Evidence.PROVEN, severity=Severity.HIGH,
            title=f"Test suite fails (exit code {proc.exit_code})", detail=output[-2000:],
            tool=command.split()[0], reproduce=command,
        ))
    return report


# =============================================================================== static analysis

_LINE_COL = re.compile(r"^(?P<path>[^:\n]+?):(?P<line>\d+):(?:(?P<col>\d+):)?\s*(?P<msg>.+)$", re.M)
_TSC = re.compile(r"^(?P<path>[^(\n]+)\((?P<line>\d+),(?P<col>\d+)\): error (?P<code>TS\d+): (?P<msg>.+)$", re.M)
_MYPY = re.compile(r"^(?P<path>[^:\n]+):(?P<line>\d+):(?:\d+:)? error: (?P<msg>.+?)(?:\s+\[(?P<code>[\w-]+)\])?$", re.M)
_CARGO = re.compile(r"^(?P<path>[^:\n]+):(?P<line>\d+):(?P<col>\d+): error(?:\[(?P<code>E\d+)\])?: (?P<msg>.+)$", re.M)

RUFF_BUG_RULES = "E9,F63,F7,F82"  # syntax errors, bad comparisons, statement errors, undefined names


def parse_ruff(output: str) -> list[tuple[str, int, str]]:
    return [(m["path"], int(m["line"]), m["msg"]) for m in _LINE_COL.finditer(output) if re.match(r"[A-Z]+\d+ ", m["msg"])]


def parse_mypy(output: str) -> list[tuple[str, int, str]]:
    return [(m["path"], int(m["line"]), m["msg"] + (f" [{m['code']}]" if m["code"] else "")) for m in _MYPY.finditer(output)]


def parse_tsc(output: str) -> list[tuple[str, int, str]]:
    return [(m["path"].strip(), int(m["line"]), f"{m['code']}: {m['msg']}") for m in _TSC.finditer(output)]


def parse_go_vet(output: str) -> list[tuple[str, int, str]]:
    return [(m["path"], int(m["line"]), m["msg"]) for m in _LINE_COL.finditer(output) if m["path"].endswith(".go")]


def parse_cargo(output: str) -> list[tuple[str, int, str]]:
    return [(m["path"], int(m["line"]), (f"{m['code']}: " if m["code"] else "") + m["msg"]) for m in _CARGO.finditer(output)]


def _mypy_configured(root: Path) -> bool:
    if (root / "mypy.ini").is_file() or (root / ".mypy.ini").is_file():
        return True
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        if "mypy" in data.get("tool", {}):
            return True
    except (OSError, tomllib.TOMLDecodeError):
        pass
    setup_cfg = root / "setup.cfg"
    return setup_cfg.is_file() and "[mypy" in setup_cfg.read_text(encoding="utf-8", errors="replace")


def _static_findings(env: ScanEnv, tool: str, rows: list[tuple[str, int, str]], severity: Severity,
                     verify: str) -> list[Finding]:
    findings = []
    for raw_path, line, msg in rows[:MAX_PER_DETECTOR]:
        rel = _rel(env.root, raw_path)
        findings.append(Finding(
            source=Source.STATIC, evidence=Evidence.PROVEN, severity=severity,
            title=f"{tool}: {msg.strip()[:160]}", location=f"{rel}:{line}", detail=msg.strip(), tool=tool,
            reproduce=verify.format(path=_quote(rel)), recently_changed=rel in env.recent_files,
        ))
    return findings


def detect_python_syntax(env: ScanEnv) -> DetectorReport:
    """Compile every Python file in-process: no tools needed, nothing written to disk."""
    report = DetectorReport("python-syntax")
    if not any(s.name == "Python" for s in env.project.languages):
        report.skipped = "no Python files"
        return report
    rows = []
    for count, path in enumerate(iter_project_files(env.root)):
        if count >= SYNTAX_SCAN_LIMIT or len(rows) >= MAX_PER_DETECTOR:
            break
        if path.suffix != ".py":
            continue
        try:
            compile(path.read_bytes(), str(path), "exec", dont_inherit=True)
        except SyntaxError as exc:
            rows.append((str(path), exc.lineno or 1, f"SyntaxError: {exc.msg}"))
        except (OSError, ValueError):
            continue
    report.findings = _static_findings(env, "python", rows, Severity.HIGH, "python -m py_compile {path}")
    return report


def _tool_detector(env: ScanEnv, name: str, command: str, parser, severity: Severity, verify: str) -> DetectorReport:
    report = DetectorReport(name, ran=command)
    proc = env.run(command)
    if proc.not_found:
        report.ran, report.skipped = None, f"{name} not installed"
        return report
    if proc.timed_out:
        report.skipped, report.ok = f"{name} timed out", False
        return report
    output = proc.combined_output()
    if "No module named" in output and proc.exit_code not in (0, None):
        report.ran, report.skipped = None, f"{name} is configured but not installed"
        return report
    report.findings = _static_findings(env, name, parser(output), severity, verify)
    return report


def detect_static(env: ScanEnv) -> list[DetectorReport]:
    root, langs = env.root, {s.name for s in env.project.languages}
    reports = [detect_python_syntax(env)]
    if "Python" in langs:
        if shutil.which("ruff"):
            reports.append(_tool_detector(
                env, "ruff", f"ruff check --select {RUFF_BUG_RULES} --output-format concise --no-cache .",
                parse_ruff, Severity.HIGH, f"ruff check --select {RUFF_BUG_RULES} --no-cache {{path}}"))
        else:
            reports.append(DetectorReport("ruff", skipped="ruff not installed"))
        if _mypy_configured(root):
            reports.append(_tool_detector(
                env, "mypy", "python -m mypy . --no-error-summary --show-column-numbers --no-pretty",
                parse_mypy, Severity.MEDIUM, "python -m mypy {path} --follow-imports=silent --no-error-summary"))
        else:
            reports.append(DetectorReport("mypy", skipped="mypy not configured in this project"))
    if (root / "tsconfig.json").is_file():
        tsc = root / "node_modules" / ".bin" / ("tsc.cmd" if os.name == "nt" else "tsc")
        if tsc.is_file():
            reports.append(_tool_detector(env, "tsc", f"{_quote(str(tsc))} --noEmit --pretty false", parse_tsc,
                                          Severity.MEDIUM, f"{_quote(str(tsc))} --noEmit --pretty false"))
        else:
            reports.append(DetectorReport("tsc", skipped="TypeScript not installed (node_modules/.bin/tsc)"))
    if (root / "go.mod").is_file():
        reports.append(_tool_detector(env, "go vet", "go vet ./...", parse_go_vet, Severity.MEDIUM, "go vet ./..."))
    if (root / "Cargo.toml").is_file():
        reports.append(_tool_detector(env, "cargo check", "cargo check --message-format short", parse_cargo,
                                      Severity.HIGH, "cargo check --message-format short"))
    return reports


# =============================================================================== logs


def detect_logs(env: ScanEnv) -> DetectorReport:
    """Recent tracebacks in project log files, mapped onto project code (evidence: STRONG)."""
    report = DetectorReport("logs")
    cutoff = datetime.now() - timedelta(days=LOG_MAX_AGE_DAYS)
    seen: set[tuple[str | None, str]] = set()
    looked = 0
    for path in iter_project_files(env.root):
        rel_parts = path.relative_to(env.root).parts
        in_log_dir = any(p.lower() in ("log", "logs") for p in rel_parts[:-1])
        if not (path.suffix.lower() in (".log", ".out", ".err") or (in_log_dir and path.suffix.lower() in (".txt", ""))):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        if datetime.fromtimestamp(stat.st_mtime) < cutoff:
            continue
        looked += 1
        with path.open("rb") as fh:
            if stat.st_size > LOG_MAX_BYTES:
                fh.seek(stat.st_size - LOG_MAX_BYTES)
            text = fh.read().decode("utf-8", errors="replace")
        rel_log = path.relative_to(env.root).as_posix()
        for trace in parse_stack_traces(text):
            located = locate_frames(trace, env.root)
            frame = located.innermost_project_frame
            if frame is None:
                continue
            key = (frame.label(), located.headline())
            if key in seen:
                continue
            seen.add(key)
            report.findings.append(Finding(
                source=Source.LOGS, evidence=Evidence.STRONG, severity=Severity.MEDIUM,
                title=f"Logged error: {located.headline()[:140]}",
                location=f"{frame.project_path}:{frame.line}" if frame.line else frame.project_path,
                detail=f"from {rel_log}\n" + "\n".join(f.label() for f in located.frames[-8:]),
                tool="logs", recently_changed=(frame.project_path or "") in env.recent_files,
            ))
            if len(report.findings) >= MAX_PER_DETECTOR:
                return report
    if looked == 0:
        report.skipped = f"no log files modified in the last {LOG_MAX_AGE_DAYS} days"
    return report
