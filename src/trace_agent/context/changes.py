"""Reviewing the user's own changes (Build 010 follow-up).

Found live: asked "I made some problems in the code, check and fix", the model ran the tests (they
passed), searched for model names thirteen times, and reported "no bugs". It never went through the
changed lines, and passing tests said nothing about the deleted ones.

When a request asks to check or review changes and the working tree has uncommitted changes, Trace
now does the deterministic part itself, before the first model call:

* :func:`collect_changes` lists every changed file with its hunks (removed lines shown explicitly)
  and new untracked source files, from ``git diff HEAD``;
* :func:`static_findings` runs pyflakes on changed Python files (parse only, never executes):
  undefined names, unused imports and variables, syntax errors, which are the usual traces of
  deleted lines;
* :meth:`ChangeSet.review_targets` gives the changed line ranges the model must have read before
  Trace accepts a conclusion (enforced in the orchestrator, like the verified-fix rule).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from trace_agent.context.ignore import is_excluded_dir

GIT_TIMEOUT_SECONDS = 15
MAX_FILES = 25
MAX_UNTRACKED_BYTES = 60_000
RENDER_BUDGET_CHARS = 16_000

REVIEW_INTENT = re.compile(
    r"\b(check|review|look (?:over|at|through)|go (?:over|through)|audit|inspect|verify|scan)\b"
    r"|\b(?:find|spot|catch)\b.{0,30}\b(?:bugs?|problems?|issues?|errors?|mistakes?)\b"
    r"|\bwhat(?:'s| is| did i)\b.{0,20}\b(?:wrong|broke|break)\b"
    r"|\b(?:i|we)\s+(?:have\s+)?(?:made|changed|edited|modified|deleted|removed|broke|introduced|added)\b"
    r"|\b(?:my|the|these|recent|uncommitted)\s+(?:changes|edits|modifications|diff)\b"
    r"|\bany\s+(?:bugs?|problems?|issues?|errors?)\b",
    re.IGNORECASE,
)

SOURCE_SUFFIXES = frozenset(
    ".py .pyi .js .jsx .mjs .cjs .ts .tsx .go .rs .rb .java .kt .kts .cs .php .c .h .cc .cpp .hpp "
    ".swift .scala .sh .bash .ps1 .lua .dart .vue .svelte .sql".split()
)
SKIP_NAMES = frozenset({"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock"})


def is_review_request(description: str) -> bool:
    return bool(REVIEW_INTENT.search(description))


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    lines: list[str] = field(default_factory=list)  # with their " ", "+", "-" prefixes

    @property
    def new_range(self) -> tuple[int, int]:
        """Lines of the current file this hunk touches (a pure deletion maps to the line after it)."""
        start = max(1, self.new_start)
        return start, start + max(self.new_len, 1) - 1

    @property
    def removed(self) -> int:
        return sum(1 for line in self.lines if line.startswith("-"))

    @property
    def added(self) -> int:
        return sum(1 for line in self.lines if line.startswith("+"))


@dataclass
class FileChange:
    path: str
    status: str  # modified | added | deleted | renamed | untracked
    hunks: list[Hunk] = field(default_factory=list)
    new_content: str | None = None  # untracked files

    @property
    def is_source(self) -> bool:
        return PurePosixPath(self.path).suffix.lower() in SOURCE_SUFFIXES

    @property
    def added(self) -> int:
        if self.new_content is not None:
            return self.new_content.count("\n") + 1
        return sum(h.added for h in self.hunks)

    @property
    def removed(self) -> int:
        return sum(h.removed for h in self.hunks)


@dataclass
class ChangeSet:
    files: list[FileChange] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)  # "path:line: message"
    omitted: int = 0

    def __bool__(self) -> bool:
        return bool(self.files)

    def review_targets(self) -> dict[str, list[tuple[int, int]]]:
        """Changed line ranges (current file numbering) of every existing changed source file."""
        targets: dict[str, list[tuple[int, int]]] = {}
        for change in self.files:
            if not change.is_source or change.status == "deleted":
                continue
            if change.new_content is not None:
                targets[change.path] = [(1, max(1, change.added))]
            elif change.hunks:
                targets[change.path] = [h.new_range for h in change.hunks]
        return targets

    def render(self, budget: int = RENDER_BUDGET_CHARS) -> str:
        out = [
            "Uncommitted changes in this repository (from `git diff HEAD`; '-' lines were deleted, "
            "'+' lines added, numbers are line numbers in the current file):"
        ]
        for change in self.files:
            out.append(f"- {change.path} ({change.status}, +{change.added}/-{change.removed})")
        if self.omitted:
            out.append(f"- ... and {self.omitted} more changed files (use inspect_git 'status' to list them)")
        if self.findings:
            out.append("\nStatic check of the changed Python files (pyflakes; these are facts, verify each one):")
            out.extend(f"- {f}" for f in self.findings[:40])
        used = sum(len(line) + 1 for line in out)
        for change in self.files:
            block = [f"\n=== {change.path} ({change.status}) ==="]
            if change.new_content is not None:
                block += [f"{n:5} + {line}" for n, line in enumerate(change.new_content.splitlines(), start=1)]
            for hunk in change.hunks:
                block.append(f"@@ lines {hunk.new_range[0]}-{hunk.new_range[1]} @@")
                new_no = hunk.new_start
                for line in hunk.lines:
                    if line.startswith("-"):
                        block.append(f"      - {line[1:]}")
                    else:
                        block.append(f"{new_no:5} {line[:1] or ' '} {line[1:]}")
                        new_no += 1
            text = "\n".join(block)
            if used + len(text) > budget:
                out.append(f"\n=== {change.path}: diff not shown here (budget); read it with read_file ===")
                continue
            out.append(text)
            used += len(text)
        return "\n".join(out)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-C", str(root), "-c", "core.quotepath=off", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_diff(text: str) -> list[FileChange]:
    files: list[FileChange] = []
    current: FileChange | None = None
    hunk: Hunk | None = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            match = re.match(r"diff --git a/(.+) b/(.+)$", line)
            current = FileChange(path=match.group(2) if match else line.split()[-1], status="modified")
            files.append(current)
            hunk = None
        elif current is None:
            continue
        elif line.startswith("new file mode"):
            current.status = "added"
        elif line.startswith("deleted file mode"):
            current.status = "deleted"
        elif line.startswith("rename from"):
            current.status = "renamed"
        elif line.startswith(("--- ", "+++ ", "index ", "similarity ", "rename to", "old mode", "new mode")):
            continue
        elif line.startswith("Binary files"):
            current.status += " (binary)"
        elif match := _HUNK.match(line):
            old_start, old_len, new_start, new_len = match.groups()
            hunk = Hunk(int(old_start), int(old_len or 1), int(new_start), int(new_len if new_len is not None else 1))
            current.hunks.append(hunk)
        elif hunk is not None and line[:1] in (" ", "+", "-"):
            hunk.lines.append(line)
        elif hunk is not None and line.startswith("\\"):
            continue  # "\ No newline at end of file"
    return files


def _wanted(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return not any(is_excluded_dir(p) for p in parts[:-1]) and parts[-1] not in SKIP_NAMES


def collect_changes(root: Path) -> ChangeSet:
    """Uncommitted changes (tracked and untracked), or an empty set outside git / with no changes."""
    root = root.resolve()
    head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    if head is None or head.returncode not in (0, 1):
        return ChangeSet()
    files: list[FileChange] = []
    if head.returncode == 0:
        diff = _git(root, "diff", "HEAD", "--no-color", "--no-ext-diff", "-U3", "--find-renames")
        if diff is not None and diff.returncode == 0:
            files = [f for f in parse_diff(diff.stdout) if _wanted(f.path)]
    untracked = _git(root, "ls-files", "--others", "--exclude-standard")
    if untracked is not None and untracked.returncode == 0:
        for rel in untracked.stdout.splitlines():
            if not rel or not _wanted(rel) or PurePosixPath(rel).suffix.lower() not in SOURCE_SUFFIXES:
                continue
            path = root / rel
            try:
                if path.stat().st_size > MAX_UNTRACKED_BYTES:
                    files.append(FileChange(path=rel, status="untracked (large; read it with read_file)"))
                    continue
                files.append(FileChange(path=rel, status="untracked", new_content=path.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
    # Source first (that's where bugs are), then the rest; keep the list bounded.
    files.sort(key=lambda f: (not f.is_source, f.path))
    changes = ChangeSet(files=files[:MAX_FILES], omitted=max(0, len(files) - MAX_FILES))
    changes.findings = static_findings(root, [f for f in changes.files if f.status != "deleted"])
    return changes


# Messages that point at real breakage; style-only ones are left out.
_PYFLAKES_KINDS = (
    "UndefinedName", "UndefinedLocal", "UndefinedExport", "UnusedVariable", "UnusedImport",
    "RedefinedWhileUnused", "ReturnOutsideFunction", "YieldOutsideFunction", "ContinueOutsideLoop",
    "BreakOutsideLoop", "DefaultExceptNotLast", "TooManyExpressionsInStarredAssignment",
    "DuplicateArgument", "MultiValueRepeatedKeyLiteral", "IsLiteral", "FStringMissingPlaceholders",
)


def static_findings(root: Path, changes: list[FileChange]) -> list[str]:
    """pyflakes on changed Python files. Parses only; never imports or runs project code."""
    try:
        from pyflakes import checker
    except ImportError:  # optional at runtime; the review still works without it
        return []
    import ast

    results: list[str] = []
    for change in changes:
        if not change.path.endswith((".py", ".pyi")):
            continue
        try:
            source = (root / change.path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        try:
            tree = ast.parse(source, filename=change.path)
        except SyntaxError as exc:
            results.append(f"{change.path}:{exc.lineno or 0}: syntax error: {exc.msg}")
            continue
        changed = [r for h in change.hunks for r in [h.new_range]] or [(1, 10**9)]
        for message in sorted(checker.Checker(tree, filename=change.path).messages, key=lambda m: m.lineno):
            if type(message).__name__ not in _PYFLAKES_KINDS:
                continue
            near = any(a - 3 <= message.lineno <= b + 3 for a, b in changed)
            text = message.message % message.message_args
            results.append(f"{change.path}:{message.lineno}: {text}" + ("  [in or next to a changed line]" if near else ""))
    # Findings next to the user's edits first.
    results.sort(key=lambda r: "changed line" not in r)
    return results
