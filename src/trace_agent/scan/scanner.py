"""Scan orchestration: detect -> select -> fix (through the normal agent loop) -> re-scan -> compare.

The scanner never edits anything itself. Fixing is delegated to an injected ``fix`` callable that
runs one ordinary Trace task per finding (backups, approvals, independent verification, undo), so
"scan" adds discovery and bookkeeping, not a second way to change code.

After the fixes, everything that ran before runs again (except the model review, to save cost),
and the two results are compared:

* resolved:    findings from before that no longer appear;
* remaining:   findings still present;
* regressions: failing tests or proven findings that did NOT exist before the fixes.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from trace_agent.agent.state import AgentTask, StopReason
from trace_agent.context.project import ProjectInfo, detect_project
from trace_agent.providers.base import ModelProvider
from trace_agent.safety.commands import split_command
from trace_agent.safety.git_guard import run_git
from trace_agent.safety.redaction import Redactor
from trace_agent.scan.detectors import DetectorReport, ScanEnv, detect_logs, detect_static, detect_tests
from trace_agent.scan.findings import Evidence, Finding, rank
from trace_agent.scan.review import review
from trace_agent.tools.process import run_process

FixFn = Callable[[Finding], AgentTask]
ProgressFn = Callable[[str], None]


@dataclass
class ScanResult:
    findings: list[Finding]
    reports: list[DetectorReport]
    failing_tests: set[str]
    duration_s: float

    def by_id(self) -> dict[str, Finding]:
        return {f.id: f for f in self.findings}


@dataclass
class FixOutcome:
    finding: Finding
    task: AgentTask | None = None
    error: str | None = None
    already_resolved: bool = False  # an earlier fix in this scan made its reproduce command pass

    @property
    def verified(self) -> bool:
        return self.task is not None and self.task.stop_reason is StopReason.VERIFIED_FIX


@dataclass
class ScanSummary:
    before: ScanResult
    fixes: list[FixOutcome] = field(default_factory=list)
    after: ScanResult | None = None

    @property
    def _verified_ids(self) -> set[str]:
        return {o.finding.id for o in self.fixes if o.verified}

    @property
    def resolved(self) -> list[Finding]:
        if self.after is None:
            return []
        still = set(self.after.by_id())
        gone = [f for f in self.before.findings if f.id not in still and f.evidence is Evidence.PROVEN]
        # A log is history: a fixed error stays in the file, so a logged (STRONG) finding counts as
        # resolved when its fix was verified, not when it vanishes (found live, Build 007).
        logged = [f for f in self.before.findings if f.evidence is Evidence.STRONG and f.id in self._verified_ids]
        return gone + logged

    @property
    def changed_files(self) -> set[str]:
        return {c["path"] for o in self.fixes if o.task for c in o.task.changed_files}

    def _unverified_suspected(self) -> list[Finding]:
        fixed = {o.finding.id for o in self.fixes if o.verified}
        return [f for f in self.before.findings if f.evidence is Evidence.SUSPECTED and f.id not in fixed]

    @property
    def remaining(self) -> list[Finding]:
        if self.after is None:
            return self.before.findings
        before_ids = set(self.before.by_id())
        kept = [f for f in self.after.findings if f.id in before_ids
                and not (f.evidence is Evidence.STRONG and f.id in self._verified_ids)]
        # Suspected findings aren't re-reviewed after fixes. Those pointing at unchanged code are
        # still open; those whose file a fix changed are reported separately (recheck), because the
        # fix may well have addressed them (found live: the reviewer flagged the same bugs the
        # failing tests proved, and calling them "open" after the fix was misleading).
        kept += [f for f in self._unverified_suspected() if f.path not in self.changed_files]
        return rank(kept)

    @property
    def recheck(self) -> list[Finding]:
        """Suspected findings in files a fix changed: possibly resolved; a new scan re-reviews them."""
        if self.after is None:
            return []
        return [f for f in self._unverified_suspected() if f.path in self.changed_files]

    @property
    def regressions(self) -> list[str]:
        if self.after is None:
            return []
        new_tests = sorted(self.after.failing_tests - self.before.failing_tests)
        before_ids = set(self.before.by_id())
        new_static = [
            f"{f.title} ({f.location})"
            for f in self.after.findings
            if f.id not in before_ids and f.evidence is Evidence.PROVEN and f.source.value != "tests"
        ]
        return [f"newly failing test: {t}" for t in new_tests] + [f"new problem: {s}" for s in new_static]


def recent_files(root: Path, commits: int = 10) -> frozenset[str]:
    """Files touched by the last few commits or currently uncommitted (bugs cluster in fresh code)."""
    paths: set[str] = set()
    log = run_git(root, ["log", f"-n{commits}", "--name-only", "--format="])
    if log is not None and log.returncode == 0:
        paths.update(p.strip() for p in log.stdout.splitlines() if p.strip())
    status = run_git(root, ["status", "--porcelain=v1"])
    if status is not None and status.returncode == 0:
        paths.update(line[3:].strip() for line in status.stdout.splitlines() if len(line) > 3)
    top = run_git(root, ["rev-parse", "--show-prefix"])  # repo-relative -> project-relative
    prefix = top.stdout.strip() if top is not None and top.returncode == 0 else ""
    return frozenset(p[len(prefix):] if prefix and p.startswith(prefix) else p for p in paths)


def detect(
    root: Path,
    *,
    provider: ModelProvider | None = None,
    use_review: bool = True,
    project: ProjectInfo | None = None,
    scrub_env: frozenset[str] = frozenset(),
    timeout: float = 300.0,
    redactor: Redactor | None = None,
    progress: ProgressFn | None = None,
) -> ScanResult:
    started = time.perf_counter()
    root = root.resolve()
    note = progress or (lambda _msg: None)
    env = ScanEnv(root, project or detect_project(root), timeout, scrub_env, recent_files(root))

    note("running the test suite")
    reports = [detect_tests(env)]
    note("running static checks")
    reports += detect_static(env)
    note("reading recent logs")
    reports.append(detect_logs(env))
    findings = [f for r in reports for f in r.findings]

    if use_review and provider is not None:
        note("asking the model to review the riskiest files")
        near = {f.path for f in findings if f.path and "::" not in (f.location or "")}
        reports.append(review(provider, root, env.recent_files, {p for p in near if p}, redactor))
        findings += reports[-1].findings
    elif use_review:
        reports.append(DetectorReport("review", skipped="no model configured"))
    else:
        reports.append(DetectorReport("review", skipped="disabled (--no-review)"))

    failing = set().union(*(r.failing_tests for r in reports))
    return ScanResult(rank(findings), reports, failing, time.perf_counter() - started)


def _passes_now(root: Path, command: str, scrub_env: frozenset[str], timeout: float) -> bool:
    try:
        return run_process(split_command(command), root, timeout=timeout, scrub_env=scrub_env).ok
    except Exception:  # noqa: BLE001 - if we can't tell, fix it rather than skip it
        return False


def select(findings: list[Finding], *, auto_proven: bool = True, ids: list[str] | None = None,
           max_fixes: int = 5) -> list[Finding]:
    """Proven findings automatically (if enabled) plus any explicitly requested ids, capped."""
    wanted = set(ids or [])
    chosen = [f for f in findings if (auto_proven and f.evidence is Evidence.PROVEN) or f.id in wanted]
    return chosen[:max_fixes]


def run_scan(
    root: Path,
    fix: FixFn | None,
    *,
    provider: ModelProvider | None = None,
    use_review: bool = True,
    auto_proven: bool = True,
    ids: list[str] | None = None,
    max_fixes: int = 5,
    scrub_env: frozenset[str] = frozenset(),
    timeout: float = 300.0,
    redactor: Redactor | None = None,
    progress: ProgressFn | None = None,
    on_findings: Callable[[ScanResult, list[Finding]], None] | None = None,
) -> ScanSummary:
    before = detect(root, provider=provider, use_review=use_review, scrub_env=scrub_env, timeout=timeout,
                    redactor=redactor, progress=progress)
    summary = ScanSummary(before)
    chosen = select(before.findings, auto_proven=auto_proven, ids=ids, max_fixes=max_fixes) if fix else []
    if on_findings is not None:
        on_findings(before, chosen)
    if not chosen:
        return summary

    for index, finding in enumerate(chosen):
        # One root cause often fails several tests: after the first fix, re-check the rest
        # cheaply instead of spending a whole agent task on something already solved.
        if index > 0 and finding.reproduce and _passes_now(root, finding.reproduce, scrub_env, timeout):
            summary.fixes.append(FixOutcome(finding, already_resolved=True))
            if progress:
                progress(f"{finding.id} already passes after the earlier fix; skipping")
            continue
        try:
            summary.fixes.append(FixOutcome(finding, task=fix(finding)))  # type: ignore[misc]
        except KeyboardInterrupt:
            summary.fixes.append(FixOutcome(finding, error="interrupted"))
            break
        except Exception as exc:  # noqa: BLE001 - one failed fix must not abort the scan report
            summary.fixes.append(FixOutcome(finding, error=f"{type(exc).__name__}: {exc}"))

    if progress:
        progress("re-checking the project after the fixes")
    summary.after = detect(root, provider=None, use_review=False, scrub_env=scrub_env, timeout=timeout,
                           progress=None)
    return summary
