"""Patch export through a *private* git directory that lives outside the workspace.

``git diff`` in the workspace misses untracked files and depends on the workspace's own index and
history, which the agent's commands can change. Instead the integration keeps its own git dir next
to the workspace:

* before Trace starts, ``snapshot_tree`` stages the whole start state into a fresh index and writes
  a tree object: the **start tree**;
* after Trace exits, the same procedure, seeded from the start tree, gives the **end tree**;
* the patch is ``git diff --binary --full-index --find-renames <start> <end>``, which is what the
  SWE-bench harness applies with ``git apply``.

This captures additions, modifications, deletions, renames and binary files. New files matching
``EXCLUDE_PATTERNS`` (caches, logs, credentials, editor leftovers) never enter the patch, and
``path_excludes`` drops further paths from the diff (by default: the agent's own reproduction
scripts at the repository root, in case it forgot to delete them).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from trace_swebench.util import git, git_output_bytes

EXCLUDE_PATTERNS = (
    # credentials and secrets
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", ".netrc", ".npmrc", ".pypirc",
    "credentials*.json", "*secret*.json",
    # Trace's own state, if it ever lands in a project
    ".trace/", "history.db", "history.db-*",
    # logs, caches, environments, build output, editor/patch leftovers
    "*.log", "__pycache__/", "*.pyc", "*.pyo", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/", ".hypothesis/",
    ".venv/", "venv/", "node_modules/", ".tox/", ".nox/", "*.egg-info/", ".eggs/", "*.orig", "*.rej", "*.swp",
    ".DS_Store", ".coverage", "htmlcov/",
    # atomic-write temp files
    ".*.trace-*",
)

# Repository-root scratch files an agent creates to reproduce an issue (git glob pathspecs; a
# pattern without "/" matches the top level only).
DEFAULT_PATH_EXCLUDES = ("reproduce*.py", "repro_*.py", "repro.py", "scratch*.py", "debug_*.py")


class PatchExportError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExportedPatch:
    text: str
    start_tree: str
    end_tree: str
    files: tuple[tuple[str, str], ...]  # (status letter, path) from --name-status, e.g. ("A", "new.py")

    @property
    def empty(self) -> bool:
        return not self.text.strip()

    @property
    def changed_lines(self) -> int:
        return sum(1 for line in self.text.splitlines()
                   if line[:1] in "+-" and not line.startswith(("+++", "---")))


def init_private_git(git_dir: Path) -> None:
    git(None, "init", "-q", "--bare", str(git_dir))
    # Not really bare: it describes a work tree that lives elsewhere (passed via GIT_WORK_TREE).
    git(None, "--git-dir", str(git_dir), "config", "core.bare", "false")
    (git_dir / "info").mkdir(exist_ok=True)
    (git_dir / "info" / "exclude").write_text("\n".join(EXCLUDE_PATTERNS) + "\n", encoding="utf-8")


def _env(git_dir: Path, work_tree: Path, index_name: str) -> dict[str, str]:
    return {"GIT_DIR": str(git_dir), "GIT_WORK_TREE": str(work_tree), "GIT_INDEX_FILE": str(git_dir / index_name)}


def snapshot_tree(git_dir: Path, work_tree: Path, *, seed_tree: str | None = None, index_name: str = "index-snap") -> str:
    env = _env(git_dir, work_tree, index_name)
    index = git_dir / index_name
    if index.exists():
        index.unlink()
    if seed_tree:
        git(work_tree, "read-tree", seed_tree, env=env)
    # -A: additions, modifications and deletions; a nested .git directory is never added.
    git(work_tree, "add", "-A", "--", ".", env=env)
    return git(work_tree, "write-tree", env=env).stdout.strip()


def export_patch(git_dir: Path, work_tree: Path, start_tree: str,
                 path_excludes: tuple[str, ...] = DEFAULT_PATH_EXCLUDES) -> ExportedPatch:
    pathspec = ["--", ".", *(f":(exclude,glob){p}" for p in path_excludes)]
    try:
        end_tree = snapshot_tree(git_dir, work_tree, seed_tree=start_tree, index_name="index-end")
        env = {"GIT_DIR": str(git_dir)}
        raw = git_output_bytes("diff", "--binary", "--full-index", "--find-renames", "--no-color", "--no-ext-diff",
                               start_tree, end_tree, *pathspec, env=env)
        # Byte-faithful (CRLF kept); non-UTF-8 text is rare in source and would need --binary anyway.
        text = raw.decode("utf-8", errors="replace")
        names = git(None, "diff", "--name-status", "--find-renames", start_tree, end_tree, *pathspec, env=env).stdout
    except Exception as exc:  # noqa: BLE001 - reported as an integration failure, not an agent failure
        raise PatchExportError(str(exc)) from exc
    files = []
    for line in names.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            files.append((parts[0], " -> ".join(parts[1:])))
    return ExportedPatch(text=text, start_tree=start_tree, end_tree=end_tree, files=tuple(files))
