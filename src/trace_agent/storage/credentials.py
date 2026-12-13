"""Credential storage interface and API-key resolution.

Keys are looked up per *profile name* (so two OpenRouter profiles can hold two
different keys). Resolution order:

1. the environment variable named by the profile (``api_key_env``) or, failing
   that, the provider's conventional variable (e.g. ``GROQ_API_KEY``);
2. the credential store: ``~/.trace/credentials.toml`` (:class:`FileCredentialStore`, Build 010),
   written by the first-run setup or ``/key`` when the user pastes a key.

Environment first is the common convention (CI, containers, one-off overrides).
Phase 0 ships the :class:`CredentialStore` protocol and an in-memory store; the
keyring-backed store is Phase 1. Keys are returned as ``SecretStr`` only.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import SecretStr

from trace_agent.providers.registry import ApiKeyRequirement
from trace_agent.storage.config import ProviderProfile


@runtime_checkable
class CredentialStore(Protocol):
    def get(self, profile_name: str) -> str | None: ...

    def set(self, profile_name: str, secret: str) -> None: ...

    def delete(self, profile_name: str) -> bool: ...


class InMemoryCredentialStore:
    """Non-persistent store, for tests and embedding."""

    def __init__(self, initial: Mapping[str, str] | None = None) -> None:
        self._secrets: dict[str, str] = dict(initial or {})

    def get(self, profile_name: str) -> str | None:
        return self._secrets.get(profile_name)

    def set(self, profile_name: str, secret: str) -> None:
        if not secret:
            raise ValueError("secret must not be empty")
        self._secrets[profile_name] = secret

    def delete(self, profile_name: str) -> bool:
        return self._secrets.pop(profile_name, None) is not None


class FileCredentialStore:
    """Keys pasted into Trace, kept in ``credentials.toml`` next to the config (Build 010).

    Separate from ``config.toml`` (which structurally rejects secrets, ADR-019) so the config can be
    shared or printed safely. The file is created owner-only (0600 on POSIX; on Windows it lives in
    the user's profile, which other standard users cannot read). Writes are atomic. Same approach as
    ~/.aws/credentials or gh's hosts.yml; an OS keyring backend can replace it behind the protocol.
    """

    def __init__(self, path: Path) -> None:
        self.path = path

    def _read(self) -> dict[str, str]:
        try:
            data = tomllib.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
            return {}  # unreadable: behave as if empty; never crash a session over it
        keys = data.get("keys", {})
        return {k: v for k, v in keys.items() if isinstance(v, str)} if isinstance(keys, dict) else {}

    def _write(self, keys: dict[str, str]) -> None:
        import tomli_w

        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        text = "# API keys pasted into Trace. Keep this file private.\n" + tomli_w.dumps({"keys": keys})
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def get(self, profile_name: str) -> str | None:
        return self._read().get(profile_name)

    def set(self, profile_name: str, secret: str) -> None:
        secret = secret.strip()
        if not secret:
            raise ValueError("secret must not be empty")
        keys = self._read()
        keys[profile_name] = secret
        self._write(keys)

    def delete(self, profile_name: str) -> bool:
        keys = self._read()
        if keys.pop(profile_name, None) is None:
            return False
        self._write(keys)
        return True


def default_store() -> FileCredentialStore:
    from trace_agent.storage.paths import TracePaths

    return FileCredentialStore(TracePaths.from_env().credentials_file)


_KEY_PREFIXES = ("AIza", "AQ.", "sk-", "gsk_", "nvapi-", "hf_", "xai-", "pplx-")


def looks_like_api_key(text: str) -> bool:
    """True for strings that are almost certainly API keys rather than model names.

    Model names are short and structured (``gemini-3.5-flash-lite``, ``qwen/qwen3-coder``,
    ``llama3.1:8b``); keys are long opaque tokens, often with a well-known prefix. Used to catch a
    key pasted into the wrong prompt (found live: a key saved as the model name).
    """
    text = text.strip()
    if not text or any(c.isspace() for c in text):
        return False
    if text.startswith(_KEY_PREFIXES) and len(text) >= 20:
        return True
    opaque = "/" not in text and ":" not in text and "." not in text.rstrip(".")
    mixed = any(c.isupper() for c in text) and any(c.islower() for c in text) and any(c.isdigit() for c in text)
    return len(text) >= 32 and opaque and mixed


class CredentialSource(StrEnum):
    ENVIRONMENT = "environment"
    STORE = "store"
    NOT_REQUIRED = "not_required"  # provider never uses a key
    ABSENT_OPTIONAL = "absent_optional"  # provider may use a key; none set
    MISSING = "missing"  # provider requires a key; none found


@dataclass(frozen=True)
class ResolvedCredential:
    source: CredentialSource
    api_key: SecretStr | None = None
    env_var: str | None = None  # which variable was consulted, for user-facing hints

    def __repr__(self) -> str:  # belt and braces: never print the key
        return f"ResolvedCredential(source={self.source.value!r}, env_var={self.env_var!r})"


def resolve_credential(
    profile_name: str,
    profile: ProviderProfile,
    store: CredentialStore | None = None,
    environ: Mapping[str, str] | None = None,
) -> ResolvedCredential:
    env = os.environ if environ is None else environ
    requirement = profile.spec().api_key
    env_var = profile.effective_api_key_env

    if requirement is ApiKeyRequirement.NONE and profile.api_key_env is None:
        return ResolvedCredential(CredentialSource.NOT_REQUIRED)

    if env_var:
        value = env.get(env_var, "").strip()
        if value:
            return ResolvedCredential(CredentialSource.ENVIRONMENT, SecretStr(value), env_var)

    if store is not None:
        value = (store.get(profile_name) or "").strip()
        if value:
            return ResolvedCredential(CredentialSource.STORE, SecretStr(value), env_var)

    if requirement is ApiKeyRequirement.REQUIRED:
        return ResolvedCredential(CredentialSource.MISSING, None, env_var)
    return ResolvedCredential(CredentialSource.ABSENT_OPTIONAL, None, env_var)
