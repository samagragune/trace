"""Credential broker: a tiny reverse proxy that holds the provider API key so Trace never does.

Trace is configured with ``base_url = http://<broker>`` and a placeholder key. The broker:

* forwards only to one configured upstream origin (e.g. https://generativelanguage.googleapis.com);
* removes any credential the client sent (``Authorization``, ``x-goog-api-key``, ``x-api-key``,
  ``api-key`` headers and the ``key`` query parameter) and injects the real one;
* only accepts the HTTP methods and path prefixes a model API needs;
* counts requests and bytes, and never logs the key.

So the key exists only in the integration's process, never in Trace's process, its environment
or its TRACE_HOME. Code the agent runs can at most *use* the model through the broker. (A process
running as the same OS user could still inspect the integration process; run the whole prediction
step in a container or VM and use a dedicated, spend-limited key.)
"""

from __future__ import annotations

import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PLACEHOLDER_KEY = "trace-swebench-broker-placeholder"

STRIP_HEADERS = {"authorization", "x-goog-api-key", "x-api-key", "api-key", "host", "content-length",
                 "connection", "keep-alive", "proxy-authorization", "transfer-encoding", "accept-encoding"}
HOP_BY_HOP = {"connection", "keep-alive", "transfer-encoding", "content-encoding", "content-length", "upgrade"}


@dataclass(frozen=True)
class UpstreamSpec:
    origin: str                       # scheme://host[:port], no path
    auth: str                         # "google" (x-goog-api-key) | "bearer" (Authorization: Bearer)
    path_prefixes: tuple[str, ...]    # accepted request paths (as sent by the client)
    base_path: str = ""               # prepended upstream when the client omits the API version
    client_path: str = ""             # appended to the broker URL in Trace's base_url (OpenAI-style
                                      # clients send {base_url}/chat/completions)


UPSTREAMS = {
    # LiteLLM sends ``{api_base}/models/<model>:generateContent`` when api_base is set.
    "gemini": UpstreamSpec("https://generativelanguage.googleapis.com", "google", ("/models/", "/v1beta/", "/v1/"), "/v1beta"),
    "groq": UpstreamSpec("https://api.groq.com", "bearer", ("/openai/v1/",), client_path="/openai/v1"),
    "openrouter": UpstreamSpec("https://openrouter.ai", "bearer", ("/api/v1/",), client_path="/api/v1"),
    "nvidia_nim": UpstreamSpec("https://integrate.api.nvidia.com", "bearer", ("/v1/",), client_path="/v1"),
}


@dataclass
class BrokerStats:
    requests: int = 0
    rejected: int = 0
    bytes_out: int = 0
    bytes_in: int = 0
    statuses: dict[int, int] = field(default_factory=dict)
    rejected_paths: list[str] = field(default_factory=list)   # path only, never the query string
    watch_hits: int = 0   # requests whose body contained a watched string (e.g. a planted canary)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class CredentialBroker:
    def __init__(self, upstream: UpstreamSpec, api_key: str, *, host: str = "127.0.0.1", port: int = 0,
                 timeout: float = 300.0) -> None:
        if not api_key:
            raise ValueError("the broker needs an API key")
        self.upstream = upstream
        self._key = api_key
        self.timeout = timeout
        self.stats = BrokerStats()
        self.watch: tuple[str, ...] = ()   # strings that must never leave the machine
        broker = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # never log request lines (they may carry a client-sent key)
                return

            def do_GET(self):
                broker._forward(self, "GET")

            def do_POST(self):
                broker._forward(self, "POST")

        self._server = ThreadingHTTPServer((host, port), Handler)
        self._server.daemon_threads = True
        self._thread: threading.Thread | None = None

    @classmethod
    def for_provider(cls, provider: str, key_env: str, *, key: str | None = None, **kw) -> CredentialBroker:
        if provider not in UPSTREAMS:
            raise ValueError(f"no broker upstream for provider {provider!r}; known: {', '.join(UPSTREAMS)}")
        return cls(UPSTREAMS[provider], key if key is not None else os.environ.get(key_env, ""), **kw)

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def base_url(self) -> str:
        """What Trace's profile gets as base_url (the broker plus the provider's API path)."""
        return self.url + self.upstream.client_path

    def start(self) -> CredentialBroker:
        self._thread = threading.Thread(target=self._server.serve_forever, name="trace-swebench-broker", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def watch_for(self, *strings: str) -> None:
        """Count (not block) outgoing requests that contain any of ``strings``; resets the counter."""
        with self.stats.lock:
            self.watch = tuple(s for s in strings if s)
            self.stats.watch_hits = 0

    def __enter__(self) -> CredentialBroker:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    # ------------------------------------------------------------------------------------

    def _reject(self, handler: BaseHTTPRequestHandler, code: int, msg: str) -> None:
        with self.stats.lock:
            self.stats.rejected += 1
        body = msg.encode()
        handler.send_response(code)
        handler.send_header("Content-Type", "text/plain")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    def _forward(self, handler: BaseHTTPRequestHandler, method: str) -> None:
        parsed = urllib.parse.urlsplit(handler.path)
        path = parsed.path
        if ".." in path or not any(path.startswith(p) for p in self.upstream.path_prefixes):
            with self.stats.lock:
                self.stats.rejected_paths.append(path[:200])
            return self._reject(handler, 403, "path not allowed by the credential broker")
        query = [(k, v) for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True) if k.lower() != "key"]
        upstream_path = path
        if self.upstream.base_path and not path.startswith(("/v1beta/", "/v1/")):
            upstream_path = self.upstream.base_path + path
        url = self.upstream.origin + upstream_path + (("?" + urllib.parse.urlencode(query)) if query else "")
        length = int(handler.headers.get("Content-Length") or 0)
        if length > 32 * 1024 * 1024:
            return self._reject(handler, 413, "request too large")
        body = handler.rfile.read(length) if length else None
        if body and any(w.encode() in body for w in self.watch):
            with self.stats.lock:
                self.stats.watch_hits += 1
        headers = {k: v for k, v in handler.headers.items() if k.lower() not in STRIP_HEADERS}
        if self.upstream.auth == "google":
            headers["x-goog-api-key"] = self._key
        else:
            headers["Authorization"] = f"Bearer {self._key}"
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)  # noqa: S310 - fixed https origin
            status, rheaders, rbody = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            status, rheaders, rbody = exc.code, exc.headers, exc.read()
        except Exception as exc:  # noqa: BLE001
            return self._reject(handler, 502, f"upstream unreachable: {type(exc).__name__}")
        rbody = rbody.replace(self._key.encode(), b"[REDACTED]")
        with self.stats.lock:
            self.stats.requests += 1
            self.stats.bytes_out += len(body or b"")
            self.stats.bytes_in += len(rbody)
            self.stats.statuses[status] = self.stats.statuses.get(status, 0) + 1
        handler.send_response(status)
        for k, v in rheaders.items():
            if k.lower() not in HOP_BY_HOP:
                handler.send_header(k, v)
        handler.send_header("Content-Length", str(len(rbody)))
        handler.end_headers()
        handler.wfile.write(rbody)
