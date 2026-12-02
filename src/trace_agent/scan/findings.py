"""What a scan reports: findings, graded by how strong their evidence is.

The grading drives everything downstream (ADR-043):

* PROVEN    - a real, reproducible failure: a failing test, an analyser error, a syntax error.
              Fixed automatically by ``trace scan``.
* STRONG    - an error recorded in a log, mapped onto project code. Fixed only on request.
* SUSPECTED - a model reviewer's opinion. Never fixed unless the user picks it, and then only
              after the agent reproduces it with a new failing test.
"""

from __future__ import annotations

import hashlib
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class Evidence(StrEnum):
    PROVEN = "proven"
    STRONG = "strong"
    SUSPECTED = "suspected"


class Source(StrEnum):
    TESTS = "tests"
    STATIC = "static"
    LOGS = "logs"
    REVIEW = "review"


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


_EVIDENCE_RANK = {Evidence.PROVEN: 0, Evidence.STRONG: 1, Evidence.SUSPECTED: 2}
_SEVERITY_RANK = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}

MAX_DETAIL_CHARS = 2_500
TRIMMED = "\n... [trimmed]"


class Finding(BaseModel):
    source: Source
    evidence: Evidence
    severity: Severity
    title: str = Field(min_length=1)
    location: str | None = Field(default=None, description="path:line, or a test id such as tests/test_a.py::test_x")
    detail: str = Field(default="", description="Tool output or reasoning, trimmed.")
    tool: str | None = Field(default=None, description="What produced it: pytest, ruff, mypy, reviewer...")
    reproduce: str | None = Field(default=None, description="Command that shows the problem; also the fix's verification.")
    protect: list[str] = Field(default_factory=list, description="Files the fix must not edit without approval (e.g. the failing test).")
    recently_changed: bool = False

    @property
    def id(self) -> str:
        """Short, stable id, so `--fix <id>` works across runs of the same scan."""
        raw = f"{self.source}|{self.location}|{self.title}"
        return hashlib.sha1(raw.encode()).hexdigest()[:6]

    @property
    def path(self) -> str | None:
        """The file part of the location ("a.py:12" -> "a.py", "tests/t.py::test_x" -> "tests/t.py")."""
        if not self.location:
            return None
        if "::" in self.location:
            return self.location.split("::", 1)[0]
        head, _, tail = self.location.rpartition(":")
        return head if head and tail.isdigit() else self.location

    @field_validator("detail")
    @classmethod
    def _bounded(cls, value: str) -> str:
        return value if len(value) <= MAX_DETAIL_CHARS else value[:MAX_DETAIL_CHARS] + TRIMMED

    def task_description(self) -> str:
        """The instruction given to the agent to fix this finding."""
        lines = [
            f"Trace's scan found a problem ({self.source.value}, evidence: {self.evidence.value}, severity: {self.severity.value}).",
            f"Problem: {self.title}",
        ]
        if self.location:
            lines.append(f"Location: {self.location}")
        if self.reproduce:
            lines.append(f"Reproduce / verify with: {self.reproduce}")
        if self.detail:
            lines += ["Evidence:", self.detail.strip()]
        lines.append("")
        if self.evidence in (Evidence.SUSPECTED, Evidence.STRONG):
            lines += [
                ("This is only SUSPECTED (a reviewer's opinion)." if self.evidence is Evidence.SUSPECTED
                 else "This error was recorded in a log, but nothing reproduces it yet.")
                + " Before changing any application code:",
                "1. Read the code and decide whether the bug is real.",
                "2. Prove it: create a new regression test (in the project's test directory, named "
                "test_trace_regression_<topic>) that FAILS because of this bug, and run it to show the failure.",
                "3. If you cannot reproduce it, do not change code: finish with outcome 'no_fix_needed' or "
                "'insufficient_information' and explain why.",
                "4. Otherwise fix the root cause, then run the new test and the full test suite.",
            ]
        else:
            lines += [
                "Fix the root cause in the application code with the smallest correct change.",
                "Do not edit, weaken, skip or delete tests to make them pass.",
                "Verify with the reproduce command above, and check you didn't break other tests.",
            ]
        return "\n".join(lines)


def rank(findings: list[Finding]) -> list[Finding]:
    """Proven before strong before suspected; then severity; recently changed code first; stable order."""
    unique: dict[str, Finding] = {}
    for f in findings:
        unique.setdefault(f.id, f)
    return sorted(
        unique.values(),
        key=lambda f: (_EVIDENCE_RANK[f.evidence], _SEVERITY_RANK[f.severity], not f.recently_changed, f.location or ""),
    )
