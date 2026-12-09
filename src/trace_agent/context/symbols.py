"""Code navigation without an index: identifiers in issue text, definitions, file outlines.

Real issue reports rarely contain a stack trace. They name things instead: "``Model.save()``
ignores ``update_fields``", "``separability_matrix`` gives the wrong result for nested
CompoundModels". This module turns those names into locations:

* ``extract_identifiers`` pulls likely code identifiers out of free text (backticked code,
  dotted names, CamelCase, snake_case, ``name()`` calls), most specific first;
* ``find_definitions`` scans source files once for ``def``/``class``/``function``/... lines that
  define any of those names, so the agent starts at the right place in a large repository;
* ``outline`` lists the classes and functions of one file with line numbers (Python via ``ast``,
  other languages via conservative regexes), which is far cheaper than reading the whole file.

Everything is bounded (files scanned, bytes per file, hits returned) and skips sensitive files.
"""

from __future__ import annotations

import ast
import keyword
import re
from dataclasses import dataclass
from pathlib import Path

from trace_agent.context.project import iter_project_files
from trace_agent.safety.paths import is_sensitive_path

SOURCE_SUFFIXES = frozenset(
    {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".rb", ".php",
     ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".swift", ".scala"}
)
MAX_SCAN_FILES = 20_000
MAX_SCAN_FILE_BYTES = 1_500_000
MAX_IDENTIFIERS = 12

# Definition patterns; group "name" is the defined identifier.
_DEF_PATTERNS = (
    re.compile(r"^\s*(?:async\s+)?def\s+(?P<name>[A-Za-z_]\w*)\s*\("),  # python
    re.compile(r"^\s*class\s+(?P<name>[A-Za-z_]\w*)\b"),  # python, js/ts, java, ruby, php, c#, kotlin...
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)\s*\("),  # js/ts
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"),
    re.compile(r"^\s*(?:export\s+)?(?:interface|type|enum)\s+(?P<name>[A-Za-z_$][\w$]*)\b"),  # ts
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*[\[(]"),  # go
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait)\s+(?P<name>[A-Za-z_]\w*)"),  # rust
    re.compile(r"^\s*def\s+(?:self\.)?(?P<name>[A-Za-z_]\w*[?!]?)"),  # ruby
    # java/c#/kotlin methods: at least one modifier keyword, so plain calls never match
    re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|synchronized)\s+)+"
               r"(?:[\w<>\[\],.?]+\s+)?(?P<name>[A-Za-z_]\w*)\s*\([^;]*$"),
)
# Module-level constants/assignments in Python, e.g. ``DEFAULT_TIMEOUT = 30``.
_PY_ASSIGN = re.compile(r"^(?P<name>[A-Za-z_]\w*)\s*(?::[^=]+)?=(?!=)")

_BACKTICK = re.compile(r"`{1,3}([^`\n]{2,120})`{1,3}")
_TOKEN = re.compile(r"[A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)*")
_PATH_IN_TEXT = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]{1,5})(?![\w/])")

# Words that look like identifiers but are almost never the code the issue is about.
_STOPWORDS = frozenset(
    {"self", "cls", "none", "true", "false", "null", "print", "return", "import", "from", "def", "class", "the",
     "this", "that", "python", "error", "exception", "traceback", "github", "http", "https", "www", "com", "org",
     "todo", "note", "example", "issue", "bug", "test", "tests", "expected", "actual", "result", "output", "input",
     "value", "values", "list", "dict", "str", "int", "float", "bool", "type", "object", "len", "range", "pip",
     "install", "version", "versions", "master", "main", "code", "file", "line", "lines", "assert", "raise",
     "lambda", "args", "kwargs", "foo", "bar", "baz", "np", "pd", "plt", "numpy", "pandas"}
)


@dataclass(frozen=True)
class Definition:
    name: str
    path: str  # project-relative, POSIX
    line: int
    signature: str

    def label(self) -> str:
        return f"{self.path}:{self.line}: {self.signature}"


# --------------------------------------------------------------------------- identifiers


def _is_interesting(token: str) -> bool:
    last = token.rsplit(".", 1)[-1]
    if len(last) < 3 or last.lower() in _STOPWORDS or keyword.iskeyword(last):
        return False
    has_case_hump = bool(re.search(r"[a-z][A-Z]|[A-Z][a-z]+[A-Z]", last))
    return "_" in last.strip("_") or has_case_hump or "." in token


def extract_identifiers(text: str, limit: int = MAX_IDENTIFIERS) -> list[str]:
    """Likely code identifiers mentioned in ``text``, most specific first, deduplicated.

    Backticked code is trusted most; then dotted names, ``name(`` calls, CamelCase and snake_case.
    Dotted names also contribute their last component (``Model.save`` -> ``save``), because that is
    what a definition line contains.
    """
    ranked: list[tuple[int, int, str]] = []  # (priority, position, token)

    def add(token: str, priority: int, position: int) -> None:
        token = token.strip(".")
        if not token or not _is_interesting(token) and priority > 0:
            return
        ranked.append((priority, position, token))
        if "." in token:
            last = token.rsplit(".", 1)[-1]
            if len(last) >= 3 and last.lower() not in _STOPWORDS and not keyword.iskeyword(last):
                ranked.append((priority, position + 1, last))

    for match in _BACKTICK.finditer(text):
        for token in _TOKEN.findall(match.group(1)):
            if len(token) >= 3 and token.rsplit(".", 1)[-1].lower() not in _STOPWORDS and not keyword.iskeyword(token):
                add(token, 0, match.start())
    for match in re.finditer(r"([A-Za-z_][\w.]*)\s*\(", text):
        add(match.group(1), 1, match.start())
    for match in _TOKEN.finditer(text):
        add(match.group(0), 2, match.start())

    seen: set[str] = set()
    out: list[str] = []
    for _, _, token in sorted(ranked):
        if token not in seen:
            seen.add(token)
            out.append(token)
        if len(out) >= limit:
            break
    return out


def mentioned_paths(text: str, root: Path, limit: int = 8) -> list[str]:
    """Project files named in ``text`` (e.g. ``django/db/models/query.py``) that actually exist."""
    found: list[str] = []
    for match in _PATH_IN_TEXT.finditer(text):
        candidate = match.group(1).lstrip("./")
        path = root / candidate
        try:
            if path.is_file() and not is_sensitive_path(path) and candidate not in found:
                found.append(candidate)
        except OSError:
            continue
        if len(found) >= limit:
            break
    return found


# --------------------------------------------------------------------------- definitions


def _definition_name(line: str, suffix: str) -> str | None:
    if suffix in (".py", ".pyi"):
        for pattern in _DEF_PATTERNS[:2]:
            m = pattern.match(line)
            if m:
                return m.group("name")
        m = _PY_ASSIGN.match(line)
        return m.group("name") if m else None
    for pattern in _DEF_PATTERNS[1:]:
        m = pattern.match(line)
        if m:
            return m.group("name")
    return None


def find_definitions(
    root: Path,
    names: list[str],
    *,
    start: Path | None = None,
    limit: int = 20,
    per_name: int = 5,
    max_files: int = MAX_SCAN_FILES,
) -> list[Definition]:
    """Definitions of any of ``names`` (last dotted component), in deterministic path order.

    Results are grouped by the order of ``names``; at most ``per_name`` per name. Test files are
    listed after non-test files for the same name, since the fix almost always lives in source.
    """
    wanted = {}
    for name in names:
        short = name.rsplit(".", 1)[-1]
        wanted.setdefault(short, name)
    if not wanted:
        return []
    # Cheap pre-filter: a file can only define a name it contains.
    needles = [n.encode() for n in wanted]
    hits: dict[str, list[Definition]] = {n: [] for n in wanted}
    root = root.resolve()
    walk_root = (start or root).resolve()
    for count, path in enumerate(iter_project_files(walk_root)):
        if count >= max_files:
            break
        if path.suffix not in SOURCE_SUFFIXES or is_sensitive_path(path):
            continue
        try:
            if path.stat().st_size > MAX_SCAN_FILE_BYTES:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if not any(n in raw for n in needles):
            continue
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), start=1):
            name = _definition_name(line, path.suffix)
            if name in hits:
                hits[name].append(Definition(name=name, path=rel, line=number, signature=line.strip()[:160]))

    def is_test(d: Definition) -> bool:
        parts = d.path.lower().split("/")
        return any(p in ("test", "tests", "testing") for p in parts[:-1]) or parts[-1].startswith("test_") or "_test." in parts[-1]

    out: list[Definition] = []
    for name in wanted:
        ordered = sorted(hits[name], key=lambda d: (is_test(d), d.path.count("/"), d.path, d.line))
        out.extend(ordered[:per_name])
    return out[:limit]


# --------------------------------------------------------------------------- outline


def outline(path: Path, text: str | None = None) -> list[tuple[int, int, str]]:
    """(line, depth, signature) for each class/function in a file, in source order."""
    if text is None:
        text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix in (".py", ".pyi"):
        try:
            return _python_outline(text)
        except SyntaxError:
            pass  # fall through to the regex outline
    entries: list[tuple[int, int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if _definition_name(line, path.suffix if path.suffix not in (".py", ".pyi") else ".py"):
            indent = len(line) - len(line.lstrip())
            entries.append((number, indent // 4 if indent else 0, line.strip()[:160]))
    return entries


def _python_outline(text: str) -> list[tuple[int, int, str]]:
    tree = ast.parse(text)
    lines = text.splitlines()
    entries: list[tuple[int, int, str]] = []

    def signature(node: ast.AST) -> str:
        first = lines[node.lineno - 1].strip() if node.lineno - 1 < len(lines) else ""
        return first[:160]

    def visit(body: list[ast.stmt], depth: int) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                start = min([d.lineno for d in node.decorator_list] + [node.lineno])
                end = getattr(node, "end_lineno", None)
                span = f"  [lines {start}-{end}]" if end else ""
                entries.append((node.lineno, depth, signature(node) + span))
                if depth < 2:
                    visit(node.body, depth + 1)

    visit(tree.body, 0)
    return entries
