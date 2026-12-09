"""Process and filesystem helpers (stdlib only)."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# Environment variables a child process may inherit. Everything else (including every API key and
# token in the developer's shell) is dropped; what Trace needs is added back explicitly.
_BASE_ENV_ALLOW = (
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR",
    "LANG", "LC_ALL", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "VIRTUAL_ENV",
)


def clean_env(extra: dict[str, str] | None = None, *, home: Path | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in _BASE_ENV_ALLOW}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    if home is not None:
        # A throwaway home: nothing under the developer's real home directory is discoverable.
        home.mkdir(parents=True, exist_ok=True)
        env["HOME"] = env["USERPROFILE"] = str(home)
    if extra:
        env.update(extra)
    return env


@dataclass
class Proc:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool
    seconds: float


def run(argv: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None, timeout: float | None = None,
        stdout_path: Path | None = None, stderr_path: Path | None = None, check: bool = False) -> Proc:
    """Run without a shell, stdin closed, with a hard timeout that kills the whole process tree."""
    start = time.monotonic()
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    out_f = open(stdout_path, "w", encoding="utf-8", errors="replace") if stdout_path else None
    err_f = open(stderr_path, "w", encoding="utf-8", errors="replace") if stderr_path else None
    try:
        proc = subprocess.Popen(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=out_f or subprocess.PIPE, stderr=err_f or subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", **kwargs,
        )
        timed_out = False
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc)
            stdout, stderr = proc.communicate()
    finally:
        for f in (out_f, err_f):
            if f:
                f.close()
    if stdout_path:
        stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
    if stderr_path:
        stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
    result = Proc(None if timed_out else proc.returncode, stdout or "", stderr or "", timed_out, time.monotonic() - start)
    if check and (timed_out or proc.returncode != 0):
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(argv[:6])}\n{result.stderr[-2000:]}")
    return result


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


GIT_IDENTITY = {
    "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "trace-swebench", "GIT_AUTHOR_EMAIL": "swebench@localhost",
    "GIT_COMMITTER_NAME": "trace-swebench", "GIT_COMMITTER_EMAIL": "swebench@localhost",
}


def git(cwd: Path | None, *args: str, env: dict[str, str] | None = None, check: bool = True,
        timeout: float | None = None) -> Proc:
    base = clean_env(env)
    base.update(GIT_IDENTITY)
    return run(["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "-c", "core.longpaths=true", *args],
               cwd=cwd, env=base, check=check, timeout=timeout)


def git_output_bytes(*args: str, env: dict[str, str] | None = None, cwd: Path | None = None) -> bytes:
    """git stdout as raw bytes. Text mode would turn CRLF into LF and corrupt patches of CRLF files."""
    base = clean_env(env)
    base.update(GIT_IDENTITY)
    proc = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", *args], cwd=cwd,
                          env=base, stdin=subprocess.DEVNULL, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed ({proc.returncode}): {proc.stderr.decode(errors='replace')[-2000:]}")
    return proc.stdout


def rmtree(path: Path) -> None:
    def _onerror(func, p, _exc):  # read-only files (git objects on Windows)
        os.chmod(p, 0o700)
        func(p)

    if path.exists():
        shutil.rmtree(path, onexc=_onerror) if sys.version_info >= (3, 12) else shutil.rmtree(path, onerror=_onerror)


def in_container() -> bool:
    """Best-effort: are we inside a Docker/Podman container (where host execution is contained)?"""
    if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
        return True
    try:
        return any(k in Path("/proc/1/cgroup").read_text() for k in ("docker", "containerd", "kubepods", "podman"))
    except OSError:
        return False
