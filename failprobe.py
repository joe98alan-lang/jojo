"""D-10 fault-injection stubs. TEST-ONLY, no exceptions.

Every entry REFUSES unless JOJO_TEST=1 is set in the environment, so a
stray import in production can never arm a fault. Production code must
NEVER import this module; only audit harnesses run under JOJO_TEST=1.

Two fault classes per provider (the counter-brief's amendment #1):
  absent — the key/ Uppipe is gone: fast fail (401/connection-refused).
  sick   — the provider is ill: 503 / 429 / timeout AFTER a delay, so
           retry/timeout paths actually execute instead of skipping.

Seams (all verified against tonight's code, see
output/.forge/fallback_audit_static.json):
  gemini     -> google.genai.Client (script_ai imports it lazily)
  groq       -> groq.Groq (lazy import inside _groq_draft)
  openai     -> openai.OpenAI (lazy import inside _openai_draft)
  ollama     -> requests.post to OLLAMA_HOST (script_ai _ollama_draft)
  elevenlabs -> requests.post to api.elevenlabs.io (tts_engine)
  pexels     -> requests.get to api.pexels.com (image_engine)
  pixabay    -> requests.get to pixabay.com (image_engine)
  youtube_auth    -> upload_engine.get_authenticated_service
  youtube_publish -> upload_engine.upload_video
"""
import contextlib
import os
import time
from unittest import mock

OLLAMA_URL = "localhost:11434"
ELEVEN_URL = "api.elevenlabs.io"
PEXELS_URL = "api.pexels.com"
PIXABAY_URL = "pixabay.com"


def _armed():
    if os.getenv("JOJO_TEST", "").lower() not in (
            "1", "true", "yes", "on"):
        raise RuntimeError(
            "failprobe refuses: set JOJO_TEST=1 first (never in "
            "production). Not armed.")
    return True


class _FakeResponse:
    def __init__(self, status=200, payload=None, text="", content=b""):
        self.status_code = status
        self._payload = payload or {}
        self.text = text
        self.content = content

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests as _rq
            raise _rq.HTTPError(f"failprobe {self.status_code}")


def _after(delay, fn, *a, **k):
    if delay > 0:
        time.sleep(delay)
    return fn(*a, **k)


def _sdk_raise(exc, delay=0.2):
    def _boom(*a, **k):
        return _after(delay, _do_raise, exc)
    return _boom


def _do_raise(exc):
    raise exc


def _fake_chat_client(exc, delay=0.2):
    """Mimics Groq/OpenAI client.chat.completions.create raising."""
    class _Completions:
        def create(self, *a, **k):
            return _after(delay, _do_raise, exc)

    class _Chat:
        completions = _Completions()

    class _Client:
        def __init__(self, *a, **k):
            self.chat = _Chat()

    return _Client


def _fake_gemini_client(exc, delay=0.2):
    """Mimics google.genai.Client(...).chats.create(...).send_message."""
    class _Chat:
        def send_message(self, *a, **k):
            return _after(delay, _do_raise, exc)

    class _Chats:
        def create(self, *a, **k):
            return _Chat()

    class _Client:
        def __init__(self, *a, **k):
            self.chats = _Chats()

    return _Client


def _exc_for(mode):
    import requests as _rq
    if mode == "sick_503":
        return RuntimeError("503 Service Unavailable (failprobe)")
    if mode == "sick_429":
        return RuntimeError("429 Too Many Requests (failprobe)")
    if mode == "sick_timeout":
        return _rq.Timeout("timed out (failprobe)")
    return ConnectionError("refused (failprobe absent)")


@contextlib.contextmanager
def kill(provider, mode="absent", delay=0.2):
    """Arm one fault: `with kill('groq', 'sick_503'): ...`.

    mode absent -> fast fail. sick_* -> fail after `delay` seconds.
    Times are the harness's to measure; this only produces conditions.
    """
    _armed()
    import requests as _rq
    exc = _exc_for(mode)
    patches = []

    def _post_router(url, *a, **k):
        if OLLAMA_URL in str(url) and provider == "ollama":
            if mode == "absent":
                raise ConnectionError("refused (failprobe absent)")
            if mode == "sick_429":
                return _FakeResponse(429, {}, "rate limited", b"")
            return _after(delay, _do_raise, exc)
        if ELEVEN_URL in str(url) and provider == "elevenlabs":
            if mode == "absent":
                return _FakeResponse(401, {}, "unauthorized", b"")
            return _after(delay, _do_raise, exc)
        # Any other POST passes through untouched (honest neighbors).
        return _real_post(url, *a, **k)

    def _get_router(url, *a, **k):
        if PEXELS_URL in str(url) and provider == "pexels":
            if mode == "absent":
                return _FakeResponse(403, {}, "invalid key", b"")
            if mode == "sick_429":
                return _FakeResponse(429, {}, "rate limited", b"")
            return _after(delay, _do_raise, exc)
        if PIXABAY_URL in str(url) and provider == "pixabay":
            if mode == "absent":
                return _FakeResponse(403, {}, "invalid key", b"")
            if mode == "sick_429":
                return _FakeResponse(429, {}, "rate limited", b"")
            return _after(delay, _do_raise, exc)
        return _real_get(url, *a, **k)

    try:
        if provider in ("ollama", "elevenlabs"):
            _real_post = _rq.post
            patches.append(mock.patch.object(
                _rq, "post", _post_router))
        elif provider in ("pexels", "pixabay"):
            _real_get = _rq.get
            patches.append(mock.patch.object(
                _rq, "get", _get_router))
        elif provider == "gemini":
            patches.append(mock.patch(
                "google.genai.Client",
                _fake_gemini_client(exc, delay)))
        elif provider == "groq":
            patches.append(mock.patch(
                "groq.Groq", _fake_chat_client(exc, delay)))
        elif provider == "openai":
            patches.append(mock.patch(
                "openai.OpenAI", _fake_chat_client(exc, delay)))
        elif provider == "youtube_auth":
            import upload_engine as _ue
            patches.append(mock.patch.object(
                _ue, "get_authenticated_service",
                side_effect=_exc_for(mode or "absent")))
            # main.py binds the names at MODULE top (line 15), so the
            # upload_engine patch alone never fires there (proven: a
            # test video shipped public during gate 4 — seam fixed,
            # video deleted, ledger scrubbed).
            try:
                import main as _mm
                patches.append(mock.patch.object(
                    _mm, "get_authenticated_service",
                    side_effect=_exc_for(mode or "absent")))
            except Exception:  # noqa: BLE001
                pass
        elif provider == "youtube_publish":
            import upload_engine as _ue
            patches.append(mock.patch.object(
                _ue, "upload_video",
                side_effect=_exc_for(mode or "absent")))
            try:
                import main as _mm
                patches.append(mock.patch.object(
                    _mm, "upload_video",
                    side_effect=_exc_for(mode or "absent")))
            except Exception:  # noqa: BLE001
                pass
        else:
            raise ValueError(f"failprobe: unknown provider {provider!r}")
        for _p in patches:
            try:
                _p.start()
            except ModuleNotFoundError as _e:
                # Package not installed: the provider is inert on this
                # machine (its lazy import already yields None). The
                # fault is real life, not simulation — record and go on.
                print(f"failprobe: {_e.name or _e} missing — "
                      f"{provider} inert here, nothing to patch.")
        yield {"provider": provider, "mode": mode}
    finally:
        for _p in reversed(patches):
            try:
                _p.stop()
            except Exception:  # noqa: BLE001
                pass


def timed(fn, *a, **k):
    """Run fn, return (result, seconds). The harness judges budgets."""
    t0 = time.time()
    try:
        return fn(*a, **k), time.time() - t0
    except Exception:
        raise
