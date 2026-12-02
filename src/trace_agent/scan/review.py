"""Model code review: the one detector that uses an LLM, so its output is only ever SUSPECTED.

Guard rails, because the classic failure of AI bug-finders is confident fiction:

* the model sees a bounded, redacted set of files (recent changes first, then files next to proven
  findings), with line numbers;
* it must answer with strict JSON; anything else yields no findings, not a guess;
* every finding is checked against the real code: the file must be one it was shown and the line
  must exist, otherwise the finding is dropped;
* at most ``MAX_REVIEW_FINDINGS`` survive, and none is ever fixed without a reproducing test (the
  fix task enforces that, see ``Finding.task_description``).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from trace_agent.context.project import LANGUAGE_BY_EXTENSION, iter_project_files
from trace_agent.core.messages import Message
from trace_agent.providers.base import CompletionRequest, ModelProvider
from trace_agent.providers.errors import ProviderError
from trace_agent.safety.paths import is_sensitive_path
from trace_agent.safety.redaction import Redactor
from trace_agent.scan.detectors import DetectorReport
from trace_agent.scan.findings import Evidence, Finding, Severity, Source

MAX_FILES = 6
MAX_LINES_PER_FILE = 400
MAX_TOTAL_CHARS = 40_000
MAX_REVIEW_FINDINGS = 5
TEST_NAME = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_[^/]+$|_test\.\w+$|\.(test|spec)\.\w+$")

SYSTEM = """You are a meticulous senior engineer reviewing code for real bugs.
Report ONLY concrete defects that make the program behave incorrectly or crash: wrong logic, off-by-one,
wrong units, unhandled None/empty input, wrong comparisons, resource leaks, broken error handling.
Do NOT report style, naming, missing docs, performance, or anything speculative or "could be clearer".
If you are not confident a defect is real, leave it out. An empty list is a good answer.
Answer with JSON only, no prose and no code fences:
{"findings": [{"file": "<path exactly as shown>", "line": <int>, "severity": "high|medium|low",
  "title": "<one line>", "reason": "<why this is a bug>", "how_to_reproduce": "<input or test that would fail>"}]}"""


@dataclass
class ReviewFile:
    rel: str
    lines: list[str]


def choose_files(root: Path, recent: frozenset[str], near: set[str], limit: int = MAX_FILES) -> list[str]:
    """Recently changed source files first, then files next to proven findings, then small central files."""
    def is_source(rel: str) -> bool:
        p = root / rel
        return (
            p.is_file() and LANGUAGE_BY_EXTENSION.get(p.suffix.lower()) is not None
            and not TEST_NAME.search(rel) and not is_sensitive_path(p)
            and p.stat().st_size > 0  # found live: an empty __init__.py used up a review slot
        )

    ordered: list[str] = []
    for rel in [*sorted(recent), *sorted(near)]:
        if rel not in ordered and is_source(rel):
            ordered.append(rel)
    if len(ordered) < limit:
        candidates = []
        for count, path in enumerate(iter_project_files(root)):
            if count > 2000:
                break
            rel = path.relative_to(root).as_posix()
            if rel not in ordered and is_source(rel):
                candidates.append((path.stat().st_size, rel))
        # Mid-sized files hold most logic; skip tiny stubs and huge generated files.
        candidates.sort(key=lambda c: abs(c[0] - 4000))
        ordered += [rel for _, rel in candidates[: limit - len(ordered)]]
    return ordered[:limit]


def _render(files: list[ReviewFile]) -> str:
    blocks = []
    for f in files:
        numbered = "\n".join(f"{i:>4} | {line}" for i, line in enumerate(f.lines, start=1))
        blocks.append(f"=== {f.rel} ===\n{numbered}")
    return "\n\n".join(blocks)


def _extract_json(text: str) -> dict | None:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def review(
    provider: ModelProvider,
    root: Path,
    recent: frozenset[str],
    near: set[str],
    redactor: Redactor | None = None,
) -> DetectorReport:
    report = DetectorReport("review")
    redactor = redactor or Redactor()
    chosen = choose_files(root, recent, near)
    if not chosen:
        report.skipped = "no source files to review"
        return report
    files: list[ReviewFile] = []
    total = 0
    for rel in chosen:
        lines = (root / rel).read_text(encoding="utf-8", errors="replace").splitlines()[:MAX_LINES_PER_FILE]
        lines = [redactor.text(line) for line in lines]
        size = sum(len(line) for line in lines)
        if total + size > MAX_TOTAL_CHARS and files:
            break
        total += size
        files.append(ReviewFile(rel, lines))
    report.ran = f"model review of {len(files)} file(s): {', '.join(f.rel for f in files)}"

    request = CompletionRequest(
        messages=(Message.system(SYSTEM), Message.user("Review these files for real bugs.\n\n" + _render(files))),
        temperature=0.0,
    )
    try:
        response = provider.complete(request)
    except ProviderError as exc:
        report.skipped, report.ok = f"model unavailable: {exc}", False
        return report
    data = _extract_json(response.message.content or "")
    if data is None:
        report.skipped = "the reviewer did not return valid JSON; no findings were assumed"
        return report

    shown = {f.rel: f for f in files}
    for item in (data.get("findings") or [])[:20]:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("file", "")).replace("\\", "/").removeprefix("./")
        try:
            line = int(item.get("line", 0))
        except (TypeError, ValueError):
            continue
        target = shown.get(rel)
        if target is None or not 1 <= line <= len(target.lines):
            continue  # hallucinated location: dropped
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        severity = str(item.get("severity", "medium")).lower()
        report.findings.append(Finding(
            source=Source.REVIEW,
            evidence=Evidence.SUSPECTED,
            severity=Severity(severity) if severity in {s.value for s in Severity} else Severity.MEDIUM,
            title=title[:160],
            location=f"{rel}:{line}",
            detail=(
                f"Code: {target.lines[line - 1].strip()}\n"
                f"Why: {str(item.get('reason', '')).strip()}\n"
                f"How to reproduce: {str(item.get('how_to_reproduce', '')).strip()}"
            ),
            tool="reviewer",
            recently_changed=rel in recent,
        ))
        if len(report.findings) >= MAX_REVIEW_FINDINGS:
            break
    return report
