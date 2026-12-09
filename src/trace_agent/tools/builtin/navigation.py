"""Read-only code navigation tools: find_symbol, file_outline.

They exist to make localization in large repositories cheap: instead of reading a 3,000-line
file to find one method, the agent asks where ``bulk_create`` is defined, or for the outline of
``query.py`` with line ranges, and then reads only the lines it needs.
"""

from __future__ import annotations

from pydantic import Field

from trace_agent.context.symbols import find_definitions, outline
from trace_agent.safety.paths import UnsafePathError, is_sensitive_path, resolve_in_project
from trace_agent.safety.permissions import PermissionLevel
from trace_agent.tools.base import Tool, ToolContext, ToolInput, ToolResult, ToolStatus

MAX_OUTLINE_ENTRIES = 400
MAX_OUTLINE_BYTES = 2_000_000


class FindSymbolInput(ToolInput):
    names: list[str] = Field(
        min_length=1,
        max_length=10,
        description="Identifiers to find definitions of, e.g. ['bulk_create', 'QuerySet']. Dotted names "
        "like 'QuerySet.bulk_create' are looked up by their last part.",
    )
    directory: str = Field(default=".", description="Directory to search, relative to the project root.")


class FindSymbolTool(Tool):
    name = "find_symbol"
    description = (
        "Find where functions, classes, methods or constants are DEFINED (def/class/function/... lines), "
        "across the project. Faster and more precise than search_code for locating code by name. "
        "Returns path:line: signature; source files are listed before tests."
    )
    permission = PermissionLevel.READ
    input_model = FindSymbolInput

    def run(self, args: FindSymbolInput, context: ToolContext) -> ToolResult:
        try:
            start = resolve_in_project(context.project_root, args.directory)
        except UnsafePathError as exc:
            return ToolResult.failure(ToolStatus.DENIED, str(exc))
        if not start.is_dir():
            return ToolResult.failure(ToolStatus.ERROR, f"'{args.directory}' is not a directory")
        names = [n.strip() for n in args.names if n.strip()]
        found = find_definitions(context.project_root, names, start=start, limit=40, per_name=8)
        if not found:
            return ToolResult.success(
                "no definitions found (the name may be created dynamically, imported from a dependency, "
                "or spelled differently; try search_code)",
                count=0,
            )
        missing = [n for n in names if n.rsplit(".", 1)[-1] not in {d.name for d in found}]
        body = "\n".join(d.label() for d in found)
        if missing:
            body += "\nnot found: " + ", ".join(missing)
        return ToolResult.success(body, count=len(found))


class FileOutlineInput(ToolInput):
    path: str = Field(description="File path relative to the project root.")


class FileOutlineTool(Tool):
    name = "file_outline"
    description = (
        "List the classes, functions and methods in one file with their line numbers (and line ranges "
        "for Python). Use it before read_file on a large file, then read only the lines you need."
    )
    permission = PermissionLevel.READ
    input_model = FileOutlineInput

    def run(self, args: FileOutlineInput, context: ToolContext) -> ToolResult:
        try:
            target = resolve_in_project(context.project_root, args.path)
        except UnsafePathError as exc:
            return ToolResult.failure(ToolStatus.DENIED, str(exc))
        if is_sensitive_path(target):
            return ToolResult.failure(
                ToolStatus.DENIED, f"'{args.path}' may contain credentials; Trace does not send it to the model"
            )
        if not target.is_file():
            return ToolResult.failure(ToolStatus.ERROR, f"file not found: {args.path}")
        if target.stat().st_size > MAX_OUTLINE_BYTES:
            return ToolResult.failure(ToolStatus.ERROR, f"'{args.path}' is too large to outline")
        raw = target.read_bytes()
        if b"\x00" in raw[:8192]:
            return ToolResult.failure(ToolStatus.ERROR, f"'{args.path}' looks like a binary file")
        text = raw.decode("utf-8", errors="replace")
        entries = outline(target, text)
        total_lines = len(text.splitlines())
        if not entries:
            return ToolResult.success(f"(no classes or functions found; the file has {total_lines} lines)", count=0)
        shown = entries[:MAX_OUTLINE_ENTRIES]
        width = len(str(shown[-1][0]))
        body = "\n".join(f"{line:>{width}} {'    ' * depth}{sig}" for line, depth, sig in shown)
        if len(entries) > len(shown):
            body += f"\n... {len(entries) - len(shown)} more entries"
        return ToolResult.success(f"{args.path} ({total_lines} lines)\n{body}", count=len(entries), total_lines=total_lines)
