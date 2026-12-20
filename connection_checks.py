"""Toolkit-neutral, read-only account probes.

No UI imports, no OAuth/browser launch, and no secrets in results. Network
callers inject a transport (or an already-authenticated vendor service) in
tests. Every result carries a generation so an older answer cannot repaint a
newer credential snapshot.
"""
from __future__ import annotations

import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional


CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 15.0
OVERALL_TIMEOUT = 25.0


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class ProbeResult:
    platform: str
    state: str = "unavailable"
    detail: str = "Connection not checked."
    identity: dict = field(default_factory=dict)
    capability: str = "unknown"
    missing_scopes: list[str] = field(default_factory=list)
    missing_permissions: list[str] = field(default_factory=list)
    permissions_verified: bool = False
    http_status: Optional[int] = None
    http_category: Optional[str] = None
    retry_after: Optional[float] = None
    checked_at: str = field(default_factory=utc_now)
    generation: int = 0
    refreshed: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def ok(self) -> bool:
        return self.state == "connected" and self.capability == "ready"


def _status_of(exc: BaseException) -> Optional[int]:
    """Inspect exception metadata only; never render an exception body."""
    for obj in (exc, getattr(exc, "resp", None), getattr(exc, "response", None)):
        try:
            value = getattr(obj, "status_code", None) or getattr(obj, "status", None)
            if value is not None:
                return int(value)
        except (TypeError, ValueError):
            pass
    return None


def _retry_after(exc: BaseException) -> Optional[float]:
    for obj in (exc, getattr(exc, "resp", None), getattr(exc, "response", None)):
        try:
            headers = getattr(obj, "headers", None) or {}
            value = headers.get("Retry-After")
            if value is not None:
                return max(0.0, float(value))
        except (TypeError, ValueError):
            pass
    return None


def _reason_of(exc: BaseException) -> str:
    # OAuth libraries expose machine-readable reasons as attributes. Do not
    # stringify the exception: refresh errors can echo request bodies/tokens.
    for name in ("reason", "error", "code"):
        try:
            value = getattr(exc, name, None)
            if isinstance(value, str) and value:
                return value.lower()
        except Exception:  # noqa: BLE001
            pass
    return ""


def http_category(status: Optional[int]) -> Optional[str]:
    if status is None:
        return None
    if status == 401:
        return "revoked"
    if status == 403:
        return "forbidden"
    if status == 429:
        return "quota"
    if 500 <= status <= 599:
        return "server"
    if 400 <= status <= 499:
        return "request"
    return "http"


def classify_error(exc: BaseException) -> tuple[str, str, Optional[int], Optional[float]]:
    """Return (state, category, status, retry_after), without raw error text."""
    cause = getattr(exc, "original_error", None) or getattr(exc, "__cause__", None)
    if cause is not None and cause is not exc:
        return classify_error(cause)
    status = _status_of(exc)
    retry = _retry_after(exc)
    if status is not None:
        category = http_category(status)
        state = {401: "login-needed", 403: "insufficient-scope",
                 429: "quota-exceeded"}.get(status, "unavailable")
        return state, category or "http", status, retry
    reason = _reason_of(exc)
    # RefreshError has no structured status. Inspect only for fixed vendor
    # reason codes; never return or log the exception text itself.
    try:
        text = str(exc).lower()
    except Exception:  # noqa: BLE001
        text = ""
    if any(word in reason or word in text for word in
           ("invalid_grant", "invalid_token", "revoked", "unauthorized")):
        return "login-needed", "revoked", None, retry
    if "access_denied" in reason or "access_denied" in text:
        return "insufficient-scope", "forbidden", None, retry
    if isinstance(exc, (socket.timeout, TimeoutError, FutureTimeout)):
        return "unavailable", "timeout", None, retry
    if isinstance(exc, socket.gaierror):
        return "unavailable", "dns", None, retry
    # requests/httplib2/google-auth wrap these differently. Class names and
    # errno are safe; their messages are not.
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return "unavailable", "timeout", None, retry
    if ("gaierror" in name or "nameresolution" in name or
            "name resolution" in name or "getaddrinfo" in name):
        return "unavailable", "dns", None, retry
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in {
            socket.EAI_AGAIN, getattr(socket, "EAI_NONAME", -2)}:
        return "unavailable", "dns", None, retry
    if any(word in name for word in ("connection", "protocol", "ssl", "oserror")):
        return "unavailable", "network", None, retry
    return "unavailable", "invalid-response" if isinstance(
        exc, (ValueError, KeyError, TypeError)) else "unknown", None, retry


ERROR_DETAILS = {
    "revoked": "The service rejected the saved authorization. Reconnect explicitly.",
    "forbidden": "Access was refused. Check the account, API enablement, and permissions.",
    "quota": "Quota or rate limit reached. Wait before retrying.",
    "server": "The service is temporarily unavailable. Try again later.",
    "timeout": "The connection check timed out.",
    "dns": "The service hostname could not be resolved.",
    "network": "The service could not be reached.",
    "request": "The service rejected the request.",
    "http": "The service returned an unsuccessful response.",
    "invalid-response": "The service returned an invalid response.",
    "unknown": "The connection check failed.",
}


def failure_result(platform: str, exc: BaseException, generation: int = 0,
                   detail: str = "") -> ProbeResult:
    state, category, status, retry = classify_error(exc)
    return ProbeResult(platform=platform, state=state,
                       detail=detail or ERROR_DETAILS.get(category, ERROR_DETAILS["unknown"]),
                       http_status=status, http_category=category,
                       retry_after=retry, generation=generation)


def timeout_result(platform: str, generation: int = 0) -> ProbeResult:
    return ProbeResult(platform=platform, state="unavailable",
                       detail=ERROR_DETAILS["timeout"], http_category="timeout",
                       generation=generation)


def run_bounded(fn: Callable[[], Any], timeout: float = OVERALL_TIMEOUT) -> Any:
    """Run a blocking operation with an overall deadline.

    Python cannot forcibly kill a thread. The caller must also use socket
    timeouts; this wrapper bounds how long the caller waits and, importantly,
    prevents a hung transport from blocking a GUI pump indefinitely.
    """
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="account-probe")
    future = pool.submit(fn)
    try:
        return future.result(timeout=max(0.01, timeout))
    except FutureTimeout:
        raise TimeoutError("connection probe deadline exceeded") from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


class ProbeRunner:
    """Single-flight per credential snapshot; latest generation wins.

    Callbacks run on a worker and must only enqueue/schedule a GUI update.
    Snapshots stay in memory and are never placed in a result or log.
    """

    def __init__(self, timeout: float = OVERALL_TIMEOUT):
        self.timeout = timeout
        self._lock = threading.Lock()
        self._generations: dict[str, int] = {}
        self._inflight: dict[tuple[str, str], int] = {}

    def generation(self, key: str) -> int:
        with self._lock:
            return self._generations.get(key, 0)

    def invalidate(self, key: str) -> int:
        with self._lock:
            self._generations[key] = self._generations.get(key, 0) + 1
            return self._generations[key]

    def start(self, key: str, snapshot: str, probe: Callable[[int], ProbeResult],
              on_result: Callable[[ProbeResult], None]) -> int:
        with self._lock:
            current = self._generations.get(key, 0)
            token = (key, snapshot)
            if self._inflight.get(token) == current:
                return current
            generation = current + 1
            self._generations[key] = generation
            self._inflight[token] = generation

        def work():
            try:
                result = run_bounded(lambda: probe(generation), self.timeout)
                if not isinstance(result, ProbeResult):
                    raise TypeError("probe must return ProbeResult")
                result.generation = generation
            except Exception as exc:  # noqa: BLE001
                result = failure_result(key, exc, generation)
            finally:
                with self._lock:
                    if self._inflight.get(token) == generation:
                        self._inflight.pop(token, None)
            with self._lock:
                if self._generations.get(key) != generation:
                    return
            try:
                on_result(result)
            except Exception:  # noqa: BLE001 - a closed UI must not break a probe
                pass

        # Identical in-flight snapshots share the generation above; a changed
        # snapshot starts a new generation and supersedes the older answer.
        threading.Thread(target=work, daemon=True,
                         name=f"probe-{key}-{generation}").start()
        return generation
