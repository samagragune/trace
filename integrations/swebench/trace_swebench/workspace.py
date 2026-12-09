"""Per-instance workspaces: the repository at ``base_commit``, with no history Trace could mine.

A plain ``git clone`` would hand the agent every later commit, including the upstream fix. Instead:

1. a bare mirror of each repository is cached once (``<cache>/<owner>__<name>.git``);
2. the files of ``base_commit`` are checked out from the mirror into an empty directory through a
   throwaway index, so the workspace never contains the mirror's ``.git``;
3. the workspace gets a fresh one-commit repository ("base snapshot"), so Trace's git-aware
   features (``inspect_git``, protection of uncommitted changes) work, and git history ends there;
4. a private git dir *outside* the workspace records the start tree for patch export.

Layout per instance::

    <workdir>/<instance_id>/repo         what Trace sees (its project root)
    <workdir>/<instance_id>/trace_home   Trace's TRACE_HOME (config.toml, history.db, checkpoints)
    <workdir>/<instance_id>/home         throwaway HOME for the Trace process
    <workdir>/<instance_id>/snapshot.git private git dir for patch export
    <workdir>/<instance_id>/logs         Trace stdout/stderr, the exported patch, meta.json
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from trace_swebench.dataset import Instance
from trace_swebench.patch import init_private_git, snapshot_tree
from trace_swebench.util import git, rmtree

DEFAULT_REPO_URL = "https://github.com/{repo}.git"


@dataclass(frozen=True)
class Workspace:
    root: Path
    repo: Path
    trace_home: Path
    home: Path
    git_dir: Path
    logs: Path
    start_tree: str


def mirror_path(cache: Path, repo: str) -> Path:
    return cache / (repo.replace("/", "__") + ".git")


def ensure_mirror(cache: Path, repo: str, commit: str, *, url_template: str = DEFAULT_REPO_URL) -> Path:
    """A bare mirror of ``repo`` that contains ``commit`` (cloned once, fetched when the commit is missing)."""
    mirror = mirror_path(cache, repo)
    if not mirror.exists():
        cache.mkdir(parents=True, exist_ok=True)
        git(None, "clone", "--mirror", "--quiet", url_template.format(repo=repo), str(mirror), timeout=3600)
    if git(None, "--git-dir", str(mirror), "cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode != 0:
        git(None, "--git-dir", str(mirror), "fetch", "--quiet", "origin", timeout=3600)
        git(None, "--git-dir", str(mirror), "cat-file", "-e", f"{commit}^{{commit}}")
    return mirror


def checkout_without_history(mirror: Path, commit: str, dest: Path) -> None:
    dest.mkdir(parents=True)
    index = dest.parent / ".checkout-index"
    env = {"GIT_DIR": str(mirror), "GIT_WORK_TREE": str(dest), "GIT_INDEX_FILE": str(index)}
    try:
        git(dest, "read-tree", commit, env=env)
        git(dest, "checkout-index", "--all", "--force", env=env)
    finally:
        if index.exists():
            index.unlink()
    # One commit, no ancestry: the agent can use git, but there is nothing after base_commit to find.
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "--no-verify", "-m", "base snapshot")


def prepare(instance: Instance, workdir: Path, cache: Path, *, url_template: str = DEFAULT_REPO_URL) -> Workspace:
    root = workdir / instance.instance_id
    if root.exists():
        rmtree(root)  # a fresh attempt never inherits state from an earlier one
    root.mkdir(parents=True)
    mirror = ensure_mirror(cache, instance.repo, instance.base_commit, url_template=url_template)
    repo = root / "repo"
    checkout_without_history(mirror, instance.base_commit, repo)
    git_dir = root / "snapshot.git"
    init_private_git(git_dir)
    start_tree = snapshot_tree(git_dir, repo)
    paths = {name: root / name for name in ("trace_home", "home", "logs")}
    for p in paths.values():
        p.mkdir()
    return Workspace(root=root, repo=repo, git_dir=git_dir, start_tree=start_tree, **paths)
