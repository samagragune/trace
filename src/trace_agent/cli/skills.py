"""Skills: named, reusable instructions invoked with a slash in the chat (Build 010).

A skill is a prompt template plus an optional execution mode. ``/fix the login test`` sends the
``fix`` template to the agent with ``$ARGUMENTS`` replaced by "the login test".

Sources, later ones replacing earlier ones of the same name:

1. built-in skills (``fix``, ``explain``, ``review``, ``test``, ``why``);
2. user skills: ``~/.trace/skills/<name>.md`` (``$TRACE_HOME/skills``), for every project;
3. project skills: ``<project>/.trace/skills/<name>.md``, for this project only.

A skill file is Markdown. Optional front matter between ``---`` lines sets ``description``
(shown in the slash menu) and ``mode`` (plan, confirm or auto). The body is the instruction.

A skill is only text sent to the agent: it gets no extra permissions. Its ``mode`` can only make
a run *stricter* than the session's mode (plan < confirm < auto), never looser: a project skill
comes from the repository, which may not be trusted, so ``mode: auto`` in a cloned repo must not
turn off approvals. Chat commands (``/help``, ``/mode``...) can't be overridden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from trace_agent.safety.permissions import ExecutionMode

ARGUMENTS = "$ARGUMENTS"
NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
MAX_SKILL_BYTES = 32_000


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    template: str
    mode: ExecutionMode | None = None
    source: str = "built-in"  # built-in | user | project
    argument_hint: str = ""
    requires_arguments: bool = False

    def render(self, arguments: str) -> str:
        arguments = arguments.strip()
        if ARGUMENTS in self.template:
            return self.template.replace(ARGUMENTS, arguments or "(none given)").strip()
        return (self.template.strip() + (f"\n\n{arguments}" if arguments else "")).strip()

    @property
    def usage(self) -> str:
        return f"/{self.name}" + (f" {self.argument_hint}" if self.argument_hint else "")


BUILTIN_SKILLS: tuple[Skill, ...] = (
    Skill(
        "fix",
        "investigate a problem, fix the root cause and verify it with the tests",
        "Investigate and fix this problem. Reproduce it, find the root cause, make the smallest fix "
        "and verify it with the project's tests.\n\nProblem: $ARGUMENTS",
        argument_hint="<what's broken>",
        requires_arguments=True,
    ),
    Skill(
        "explain",
        "explain code or answer a question about the project (read-only)",
        "Answer this question about the project, using its code as the source of truth. Read what you "
        "need, cite file:line where it helps, and finish with outcome 'answered'. Do not change files."
        "\n\nQuestion: $ARGUMENTS",
        mode=ExecutionMode.PLAN,
        argument_hint="<question or path>",
        requires_arguments=True,
    ),
    Skill(
        "review",
        "review uncommitted changes for bugs (read-only)",
        "Review the uncommitted changes in this repository for bugs. Use inspect_git with 'diff' and "
        "'diff_staged' to see them, read the surrounding code, and report concrete problems (wrong "
        "logic, missed cases, broken callers, missing tests) with file:line evidence, most severe "
        "first. Say plainly if you find nothing. Do not change files; finish with outcome 'answered'."
        "\n\nExtra focus from the user: $ARGUMENTS",
        mode=ExecutionMode.PLAN,
        argument_hint="[focus]",
    ),
    Skill(
        "test",
        "run the tests and fix whatever fails",
        "Run the project's tests (narrowed to this filter if one is given: $ARGUMENTS). If everything "
        "passes, say so and finish with outcome 'no_fix_needed'. Otherwise investigate each failure, "
        "fix the root cause in the code (not the tests) and re-run the tests to verify.",
        argument_hint="[test filter]",
    ),
    Skill(
        "why",
        "find the root cause of an error without changing files",
        "Find the root cause of this error. Reproduce it if you can, trace it to the line that causes "
        "it, and finish with outcome 'diagnosed': the root cause, file:line evidence and a concrete "
        "recommended fix. Do not change files.\n\nError: $ARGUMENTS",
        mode=ExecutionMode.PLAN,
        argument_hint="<error or symptom>",
        requires_arguments=True,
    ),
)


class SkillError(ValueError):
    pass


def parse_skill(name: str, text: str, source: str) -> Skill:
    """Parse a skill file's text. Raises SkillError with a user-facing message."""
    if not NAME_PATTERN.match(name):
        raise SkillError(f"invalid skill name {name!r}: use lowercase letters, digits, '-' and '_'")
    meta: dict[str, str] = {}
    body = text.lstrip("﻿")
    lines = body.splitlines()
    if lines and lines[0].strip() == "---":
        try:
            end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
        except StopIteration:
            raise SkillError(f"skill {name!r}: front matter has no closing '---'") from None
        for raw in lines[1:end]:
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            key, sep, value = raw.partition(":")
            if not sep:
                raise SkillError(f"skill {name!r}: front matter line {raw.strip()!r} is not 'key: value'")
            meta[key.strip().lower()] = value.strip().strip("\"'")
        body = "\n".join(lines[end + 1 :])
    body = body.strip()
    if not body:
        raise SkillError(f"skill {name!r} has no instructions")
    mode = None
    if meta.get("mode"):
        try:
            mode = ExecutionMode(meta["mode"].lower())
        except ValueError:
            raise SkillError(f"skill {name!r}: mode must be plan, confirm or auto") from None
    description = meta.get("description") or _first_line(body)
    return Skill(
        name=name,
        description=description[:120],
        template=body,
        mode=mode,
        source=source,
        argument_hint=meta.get("arguments", "[arguments]" if ARGUMENTS in body else ""),
    )


def _first_line(text: str) -> str:
    for line in text.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line if len(line) <= 80 else line[:77] + "..."
    return ""


def skill_dirs(project_root: Path, home: Path) -> list[tuple[str, Path]]:
    return [("user", home / "skills"), ("project", project_root / ".trace" / "skills")]


def load_skills(
    project_root: Path, home: Path, *, reserved: frozenset[str] = frozenset()
) -> tuple[dict[str, Skill], list[str]]:
    """All skills by name, plus warnings for files that couldn't be loaded (never fatal)."""
    skills = {s.name: s for s in BUILTIN_SKILLS}
    warnings: list[str] = []
    for source, directory in skill_dirs(project_root, home):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.md")):
            name = path.stem.lower()
            if name in reserved:
                warnings.append(f"{path}: /{name} is a chat command and can't be replaced by a skill")
                continue
            try:
                if path.stat().st_size > MAX_SKILL_BYTES:
                    raise SkillError(f"skill {name!r} is larger than {MAX_SKILL_BYTES} bytes")
                skills[name] = parse_skill(name, path.read_text(encoding="utf-8"), source)
            except (OSError, UnicodeDecodeError, SkillError) as exc:
                warnings.append(f"{path}: {exc}")
    return skills, warnings


_STRICTNESS = {ExecutionMode.PLAN: 0, ExecutionMode.CONFIRM: 1, ExecutionMode.AUTO: 2}


def effective_mode(session: ExecutionMode, skill: ExecutionMode | None) -> ExecutionMode:
    """The mode a skill runs in: the stricter of the session's mode and the skill's own."""
    if skill is None or _STRICTNESS[skill] >= _STRICTNESS[session]:
        return session
    return skill
