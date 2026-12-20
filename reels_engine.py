"""Instagram Reels publishing via the Meta Graph API.

How it works: Meta pulls the video from a PUBLIC direct .mp4 URL
(local files can't be pushed). Flow per reel:
  1. POST /{ig-user-id}/media {media_type: REELS, video_url, caption} -> container
  2. Poll container status until FINISHED (Meta fetches + transcodes)
  3. POST /{ig-user-id}/media_publish {creation_id} -> live reel

One-time setup (5 min, in a browser, no phone):
  1. developers.facebook.com -> My Apps -> Create App -> pick the
     Instagram API option -> add permissions instagram_business_basic +
     instagram_business_content_publish (the 2nd one enables uploads).
  2. Same page: Add your Instagram account (it must be Professional;
     instagram.com -> Settings -> Account type and tools can do that
     from a PC). Generate the token next to your name (60 days).
  3. Save IG_USER_ID + IG_ACCESS_TOKEN in the app's Reels panel.

  The other way works too, and is the one that survives Meta retiring the
  Instagram-login product for an app: Graph API Explorer with Facebook login,
  scopes instagram_basic + instagram_content_publish. That token is EAAB/EAA
  shaped, it needs the Instagram *business account* ID (or your @handle, which
  the app looks up through your Page), and host_for() sends it to
  graph.facebook.com instead of graph.instagram.com. A token of one shape sent
  to the other graph comes back as code 190 "session has been invalidated",
  which is indistinguishable on screen from a revoked login -- that misread
  costs hours, so the prefix decides the host here rather than a setting.


Good public hosts for the mp4: Dropbox "copy link" (works as-is for
small files), your own web space, Cloudinary. Google Drive share links
do NOT work (no direct file access).
"""
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Optional, Tuple

import requests
from dotenv import dotenv_values, load_dotenv
from connection_checks import (CONNECT_TIMEOUT, OVERALL_TIMEOUT, READ_TIMEOUT,
                               ERROR_DETAILS, ProbeResult, classify_error,
                               failure_result, run_bounded)

_BASE = Path(__file__).resolve().parent

API_VERSION = "v25.0"
# One request, one host. Retrying auth/quota/server failures against a
# different host leaks the same credential twice and hides the first error.
IG_HOST = f"https://graph.instagram.com/{API_VERSION}"
HOST = IG_HOST
HOSTS = (HOST,)  # compatibility for importers; deliberately no fallback
# The second product Meta sells under the same "Instagram" label.
FB_HOST = f"https://graph.facebook.com/{API_VERSION}"
REQUIRED_PERMISSIONS = ("instagram_business_basic",
                        "instagram_business_content_publish")
# What Facebook/Instagram-business login grants for the same job.
FB_PERMISSIONS = ("instagram_basic", "instagram_content_publish")
INSTAGRAM_SETUP_URL = "https://developers.facebook.com/"


def host_for(token: str) -> str:
    """Pick the Graph host a token actually speaks, from its own prefix.

    Measured 2026-12-16: the saved IGAA token died with code 190 "session has
    been invalidated", and the only live token the owner could mint from the
    Graph API Explorer was an EAAP one, which graph.instagram.com rejects
    outright. The engine asked Instagram's host for every credential, so a
    perfectly good Facebook/Instagram-business login token read on screen as
    "authorization was rejected; reconnect explicitly" -- the same words as a
    revoked session. The prefix tells the two products apart without a network
    call, and minting a token from either now reaches the right host.
    """
    return IG_HOST if str(token or "").upper().startswith("IGAA") else FB_HOST


def required_permissions(token: str) -> Tuple[str, ...]:
    """The scope names this token's product grants for publishing."""
    return (REQUIRED_PERMISSIONS if host_for(token) == IG_HOST
            else FB_PERMISSIONS)



def expired_token_hint(token: str) -> str:
    """What code 190 actually means for THIS kind of token, and the next move.

    Measured 2026-12-16 against Meta with the saved credential: the Instagram token
    in .env answers HTTP 400, OAuthException 190 "The session has been invalidated
    because the user changed their password or Facebook has changed the session for
    security reasons" on every endpoint, and Meta's own renewal
    (grant_type=ig_refresh_token) refuses it too, so no machine step can revive it.
    The old text said "authorization was rejected; reconnect explicitly", which is
    the sentence for a refused consent screen, and the owner read it as the app
    failing rather than a 60-day credential reaching its end. The route back differs
    per product, so the prefix decides the words.
    """
    if host_for(token) == IG_HOST:
        return ("That Instagram token has expired (Instagram lives 60 days, and a "
                "password change kills it sooner). Mint a fresh one in Meta's Graph "
                "API Explorer with instagram_business_content_publish, then paste it "
                "with the account ID printed beside it.")
    return ("That Facebook login token has expired (a password change or a session "
            "reset kills it). Mint a fresh Explorer token with "
            "instagram_content_publish, and paste the numeric Instagram account ID "
            "from the Page that holds the account.")


def open_instagram_setup() -> str:
    """Open Meta's official developer dashboard without reading saved credentials."""
    import webbrowser
    try:
        opened = webbrowser.open(INSTAGRAM_SETUP_URL, new=2)
    except Exception:  # noqa: BLE001
        opened = False
    return ("Meta for Developers opened. Choose your app, add Instagram, connect "
            "your Professional account, and generate a token with basic and content "
            "publishing permissions. Paste the user ID and token here, then Test "
            "connection." if opened else
            f"Open {INSTAGRAM_SETUP_URL}, add Instagram to your app, connect a "
            "Professional account, and generate a token with basic and content "
            "publishing permissions. Paste both fields here, then Test connection.")


class ReelsRequestError(RuntimeError):
    """Sanitized vendor failure: status/category only, never response bodies."""

    def __init__(self, exc: BaseException):
        state, category, status, retry = classify_error(exc)
        super().__init__(f"Instagram request failed ({category}"
                         f"{', HTTP ' + str(status) if status else ''}). "
                         f"{ERROR_DETAILS.get(category, ERROR_DETAILS['unknown'])}")
        self.state, self.category = state, category
        self.http_status, self.retry_after = status, retry
        self.status_code = status
        source = getattr(exc, "resp", None) or getattr(exc, "response", None) or exc
        self.headers = getattr(source, "headers", {}) or {}
        self.original_error = exc


def vendor_error(exc: BaseException) -> dict:
    """Meta's own ``error`` block from a failed call: code, subcode, type, message.

    ReelsRequestError is deliberately sanitized (status and category only), which
    also hid the one field that separates "this key lacks a permission" from "this
    API has no such field at all". ``original_error`` still holds the response, so
    the verdict is readable where it is needed. Nothing credential-shaped lives in
    this block, and only these four fields are ever returned.
    """
    # requests.Response defines __bool__ as `.ok`, so an error response is FALSY and
    # `a or b` here would silently drop the one object holding Meta's explanation.
    src = exc
    if not hasattr(src, "json"):
        for hop in ("original_error", "response"):
            cand = getattr(exc, hop, None)
            if cand is not None and hasattr(cand, "json"):
                src = cand
                break
    getter = getattr(src, "json", None)
    if not callable(getter):
        return {}
    try:
        body = getter() or {}
    except Exception:  # noqa: BLE001
        return {}
    err = body.get("error") if isinstance(body, dict) else None
    if not isinstance(err, dict):
        return {}
    return {"code": err.get("code"), "error_subcode": err.get("error_subcode"),
            "type": str(err.get("type") or ""),
            "message": str(err.get("message") or "")}


def proof_unavailable(exc: BaseException) -> bool:
    """True when Meta has no permission readout here, as opposed to refusing to
    answer or being unreachable. Measured on the owner's own key 2026-12-17:
    GET /me/permissions -> HTTP 400, code 100, "Tried accessing nonexisting field
    (permissions)". A bogus key at the same path gets 401 code 190 instead, so the
    400 is the product saying "no such question", not the key being refused.
    """
    err = vendor_error(exc)
    msg = str(err.get("message") or "").lower()
    if err.get("code") == 100 and "nonexisting field" in msg:
        return True
    return getattr(exc, "http_status", None) == 404 and "permission" in msg


def permission_refusal(exc: BaseException) -> bool:
    """True when Meta itself refused a call for want of permission.

    Code 10 + subcode 484 is a missing Instagram permission, 190 a dead login, 200
    an admin-role gap. Code 10 with a "nonexisting field" message is NOT a refusal.
    """
    err = vendor_error(exc)
    if not err:
        return False
    code, sub = err.get("code"), err.get("error_subcode")
    msg = str(err.get("message") or "").lower()
    if "nonexisting field" in msg or "unknown path" in msg:
        return False
    if code == 10 and sub == 484:
        return True
    if code in (190, 200):
        return True
    return bool(re.search(r"(missing|requires|do not have|don't have|need).*"
                          r"(permission|scope|access)|permission.*required", msg))


# A credential carried as a query parameter, which is how Meta builds the URL it
# later quotes back inside an error message. Matched by parameter name, not by
# the key's own characters, because the writer of a receipt rarely holds the key.
_SECRET_PARAM = re.compile(
    r"(?i)([?&]|\b)([a-z0-9_]*(?:token|secret|password|passwd|api[_-]?key|access[_-]?key)[a-z0-9_]*|sig)=([^&\s\"']+)"
)


def _scrub(text: str, *secrets: str) -> str:
    """Remove a key that a vendor echoed back before it can reach a receipt.

    Meta puts its own explanation into error bodies, and the renewal call carries
    the key as a query parameter -- so a message that quotes the request would
    otherwise print the credential into ``.reels_queue.json``, a log, or the app.

    Measured 2026-12-18: knowing the key was not enough. The held September row
    reads "Bad Request for url: ...&access_toke" because ``str(exc)`` was cut at
    120 characters and the cut landed three characters short of the credential.
    Had Meta's path been 20 characters shorter, the owner's live key would now be
    sitting in a file the app prints on screen. So the shape of a secret is removed
    as well as its value, and no caller has to remember to supply one.
    """
    out = _SECRET_PARAM.sub(lambda m: f"{m.group(1)}{m.group(2)}=<redacted>",
                            str(text or ""))
    for secret in secrets:
        secret = str(secret or "")
        if len(secret) > 8:
            out = out.replace(secret, "<redacted>")
    return out


def scrub_secrets(text) -> str:
    """Public door for any text that came from a vendor exception."""
    return _scrub(text)


def vendor_failure(exc: BaseException, token: str = "") -> str:
    """One actionable sentence for a refused publish, fit for the queue row.

    The sanitized exception can only say "Instagram request failed (request), HTTP
    400", and that is why five September reels are still parked under a reason nobody
    could act on. Meta's own code and message are what turn "HTTP 400" into "tick
    the publishing scope and re-mint the key".
    """
    err = vendor_error(exc)
    msg = _scrub(err.get("message"), token)
    code = err.get("code")
    if code == 190:
        return "Instagram says this login is dead. " + expired_token_hint(token or "")
    if permission_refusal(exc):
        return ("Instagram refused the publish for want of permission -- "
                + (msg[:170] or f"code {code}")
                + " Re-mint the key with the content-publishing scope ticked.")
    if code == 100:
        return ("Meta rejected the request itself -- "
                + (msg[:170] or "code 100") + ".")
    if code == 368 or code == 4:
        return (f"Instagram rate-limited this account (code {code}) -- "
                "the queue ships it on the next pass, not now.")
    return f"Instagram refused the publish ({_scrub(exc)})."


# Meta's token-lifetime endpoints. Every other Graph call authenticates with the
# Bearer header; these two read the key from the query string or they refuse.
_TOKEN_ENDPOINTS = ("/refresh_access_token", "/access_token")
IG_TOKEN_TTL_DAYS = 60      # a long-lived key's documented life at Meta
IG_RENEW_AFTER_DAYS = 30    # renew at half-life, unattended, while it still works
IG_RENEW_WARN_DAYS = 21     # and never let the last three weeks pass in silence


def _is_token_endpoint(path: str) -> bool:
    return str(path or "").startswith(_TOKEN_ENDPOINTS)


def _token_stamp(token: str) -> str:
    import hashlib as _hhS
    return _hhS.sha256((token or "").encode()).hexdigest()[:12]


def note_token_sighting(token: str, ttl_days: int = IG_TOKEN_TTL_DAYS) -> None:
    """Start the countdown on a key that works, so its death is foreseeable.

    Measured 2026-12-17: ``_token_days_left`` read a ``tokens`` table that no code
    had ever written -- ``.reels_health.json`` held ``{"fails": 0, "disabled":
    false}`` after three months of posting -- so the clock answered a full 60 days
    forever, the renewal gate never opened, and the key expired with nothing said.
    Recording the first sighting is what turns "expires in 60 days" from a comment
    into a countdown. A test run never writes, so a suite cannot date the owner's
    real key.
    """
    if not token or os.environ.get("JOJO_TEST") == "1":
        return
    try:
        d = _reels_health()
        table = d.get("tokens") or {}
        key = _token_stamp(token)
        if key in table:
            return
        table[key] = {"first_seen": time.time(), "ttl_days": int(ttl_days)}
        d["tokens"] = table
        _save_reels_health(d)
    except Exception:  # noqa: BLE001
        pass


def token_age_days(token: str) -> Optional[float]:
    """Days since this key was first seen working; None when the clock is dark."""
    try:
        entry = (_reels_health().get("tokens", {}) or {}).get(_token_stamp(token))
        if not isinstance(entry, dict):
            return None
        seen = entry.get("first_seen")
        if not seen:
            return None
        return max(0.0, (time.time() - float(seen)) / 86400.0)
    except Exception:  # noqa: BLE001
        return None


def renew_is_due(token: str) -> bool:
    """Half the key's life is spent, or its last three weeks have arrived.

    Silent under ``JOJO_TEST``: a suite must never spend the owner's renewal, and
    no clock seeded in a sandbox may aim a real request at Meta.
    """
    if os.environ.get("JOJO_TEST") == "1":
        return False
    if _token_days_left(token) <= IG_RENEW_WARN_DAYS:
        return True
    age = token_age_days(token)
    return age is not None and age >= IG_RENEW_AFTER_DAYS


def verify_key_lifetime(token: str = "", *, transport=None) -> dict:
    """Say on the day it is pasted whether this key lives 60 days or 24 hours.

    Measured 2026-12-17: ``.env`` holds no IG app secret, so JOJO cannot stretch a
    short-lived key into a long-lived one by itself. A 24-hour key pasted into
    Settings therefore reads "connected" all morning and "Instagram disconnected"
    by evening -- one of the two ways the owner's complaint can be literally true.
    Meta's renewal endpoint answers the lifetime question without changing
    anything, so it is asked once, at save time, with ``persist=False``. The new
    key it hands back is deliberately discarded and never returned to a caller.
    """
    current = token or creds()[1]
    if not current or os.environ.get("JOJO_TEST") == "1":
        return {}
    out = refresh_ig_token(current, transport=transport, persist=False)
    if out.get("ok"):
        days = int(out.get("days") or 0)
        return {"label": "long-lived", "days": days, "detail": (
            f"Long-lived key ({days}d). JOJO renews it by itself near day 30 -- "
            "you will not be asked to sign in again.")}
    why = str(out.get("detail") or "").lower()
    if "long-lived" in why or "short-lived" in why or "refresh" in why:
        return {"label": "short-lived", "detail": (
            "This key expires within a day and Meta will not renew it. Mint a "
            "long-lived one instead: Graph API Explorer -> Instagram API with "
            "Instagram Login -> Get Access Token, then paste that here.")}
    return {"label": "unknown", "detail": str(out.get("detail") or "")}


def _request(method: str, path: str, token: str, *, params=None, data=None,
             timeout: float = OVERALL_TIMEOUT, transport=None, bounded: bool = True):
    """Header-authenticated request with connect/read and overall deadlines."""
    client = transport or requests
    headers = {"Authorization": f"Bearer {token}"}
    clean_params = dict(params or {})
    clean_data = dict(data or {})
    # Defensive: callers must never put credentials in URLs or form bodies.
    clean_params.pop("access_token", None)
    clean_data.pop("access_token", None)
    # One measured exception. Meta's token-lifetime endpoints refuse header auth:
    # measured 2026-12-17 on the owner's live key, `GET /refresh_access_token`
    # with a Bearer header and no query token returns HTTP 400, code 100,
    # "The parameter access_token is required." Renewal therefore never worked,
    # and the key expired on schedule -- which is what "Instagram cuts off" was.
    # The token still travels over HTTPS only, and ReelsRequestError prints
    # category/status rather than the URL, so it cannot reach a log or a queue row.
    if _is_token_endpoint(path) and token:
        clean_params["access_token"] = token
    deadline = time.monotonic() + max(0.01, timeout)

    def send():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Instagram request deadline exceeded")
        socket_timeout = (min(CONNECT_TIMEOUT, remaining),
                          min(READ_TIMEOUT, remaining))
        kwargs = {"headers": headers, "timeout": socket_timeout}
        if params is not None:
            kwargs["params"] = clean_params
        if data is not None:
            kwargs["data"] = clean_data
        response = getattr(client, method)(
            f"{host_for(token)}{path}", **kwargs)
        if not 200 <= response.status_code < 300:
            raise ReelsRequestError(response)
        return response

    try:
        if bounded:
            return run_bounded(send, max(0.01, deadline - time.monotonic()))
        return send()
    except ReelsRequestError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ReelsRequestError(exc) from None


def _get(path: str, params: dict, token: str = "", timeout: float = READ_TIMEOUT,
         transport=None):
    if not token:
        raise RuntimeError("Instagram access token missing.")
    return _request("get", path, token, params=params, timeout=timeout,
                    transport=transport)


def _post(path: str, data: dict, token: str, timeout: float = READ_TIMEOUT,
          transport=None, bounded: bool = True):
    return _request("post", path, token, data=data, timeout=timeout,
                    transport=transport, bounded=bounded)


def _ensure_env(*names) -> None:
    """Read .env when a key this lane needs is not in the process yet.

    Lazy on purpose -- diagnostics and tests must not read the owner's .env
    merely on import -- but the laziness was written for the Instagram pair
    only. Measured 2026-12-17: a cold process that reached the mirror before
    anything called creds() raised "no DROPBOX_TOKEN (see setup in reels_engine
    docs)" while DROPBOX_REFRESH_TOKEN was sitting in .env the whole time. The
    owner's Instagram leg died of a variable that was set, and the message sent
    him hunting for a credential he had already pasted in.
    """
    if os.environ.get("JOJO_TEST") == "1":
        return
    if any(k not in os.environ for k in names):
        load_dotenv(_BASE / ".env")


def creds() -> Tuple[str, str]:
    # Lazy loading keeps diagnostics/tests from reading .env merely on import.
    _ensure_env("IG_USER_ID", "IG_ACCESS_TOKEN")
    return (os.getenv("IG_USER_ID", ""), os.getenv("IG_ACCESS_TOKEN", ""))


def media_host_note() -> str:
    """Say out loud when the middleman credential is the short-lived kind.

    A Dropbox access token generated by hand dies in about four hours, and when
    it does, the upload failure looks like a lost connection rather than an
    expired credential. Naming it here is the difference between a mystery and a
    fix he can make once.
    """
    # Read the file before answering about it: on a cold process both names were
    # missing from the environment, so this returned "" and the ~4h warning — the
    # one that tells the owner why a mirror upload died — vanished.
    _ensure_env("DROPBOX_TOKEN", "DROPBOX_REFRESH_TOKEN")
    if os.getenv("DROPBOX_REFRESH_TOKEN", "").strip():
        return ""
    if os.getenv("DROPBOX_TOKEN", "").strip():
        return (" Media host runs on a generated access token that dies in ~4h; "
                "store a Dropbox refresh token in Settings > Accounts to end this.")
    return ""


def _dropbox_client():
    """Authenticated Dropbox client. Prefers refresh-token auth (never
    expires); falls back to a generated access token (dies in ~4 hours).
    Raises plain-English errors, never prints secrets.

    The timeout is ours to state, not the SDK's to default: 12.2.1 ships
    `timeout=100`, and that single wall is what killed the first hand-pressed
    reel post on 2026-12-18 at 21:50 ("The write operation timed out").
    """
    import os as _os
    try:
        import dropbox as _dbx
    except Exception:
        raise RuntimeError("dropbox package missing (pip install dropbox)")
    _ensure_env("DROPBOX_REFRESH_TOKEN", "DROPBOX_APP_KEY", "DROPBOX_TOKEN")
    refresh = _os.getenv("DROPBOX_REFRESH_TOKEN", "").strip()
    if refresh:
        return _dbx.Dropbox(
            oauth2_refresh_token=refresh,
            app_key=_os.getenv("DROPBOX_APP_KEY", "").strip(),
            app_secret=_os.getenv("DROPBOX_APP_SECRET", "").strip(),
            timeout=DBX_TIMEOUT_S)
    token = _os.getenv("DROPBOX_TOKEN", "").strip()
    if not token:
        raise RuntimeError("no DROPBOX_TOKEN (see setup in reels_engine docs)")
    return _dbx.Dropbox(token, timeout=DBX_TIMEOUT_S)


# One 8 MB block per request: the Dropbox API wants chunk sizes that are a
# multiple of its block size, and a small request is what survives a home
# uplink -- and costs one chunk, not the whole reel, when it stalls.
DBX_CHUNK = 8 * 1024 * 1024
DBX_TIMEOUT_S = 600


def _dbx_try(label, fn, *a, **k):
    """One Dropbox call, tried three times before it is allowed to fail.

    Measured 2026-12-19 on this box: api.dropboxapi.com answered two requests in a
    row with ConnectionReset (10054) mid-body, and 2026-12-18's 21:50 press died
    the same way. One reset used to abort the whole reel; a chunk that comes back
    wrong is worth a second and third ask.
    """
    last = None
    for _i in range(3):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (_i + 1))
    raise RuntimeError(f"Dropbox {label} failed three times ({str(last)[:90]})")


def _dbx_send(dbx, local_path, dest, progress=None, _restart=True) -> None:
    """Upload one file to a Dropbox path, in pieces when it is big.

    `files_upload` posts the entire body in one request, so an 18.8 MB finished
    reel on an ordinary connection dies before it arrives -- and Instagram
    cannot take the file at all without a public link, so the reel silently
    never posts. An upload session sends 8 MB per request and reports each one,
    which is both the fix and the progress line the owner needs to see that the
    press is alive. Each request is retried, and a session whose offsets no longer
    agree gets one clean restart from byte zero.
    """
    from dropbox.files import CommitInfo as _CI, UploadSessionCursor as _CU
    from dropbox.files import WriteMode as _WM
    total = os.path.getsize(local_path)

    def _tell(done):
        if callable(progress):
            try:
                progress(min(int(done), total), total)
            except Exception:  # noqa: BLE001
                pass

    try:
        with open(local_path, "rb") as f:
            if total <= DBX_CHUNK:
                _dbx_try("upload", dbx.files_upload, f.read(), dest,
                         mode=_WM.overwrite)
                _tell(total)
                return
            first = f.read(DBX_CHUNK)
            sess = _dbx_try("session start", dbx.files_upload_session_start,
                            first, close=False)
            sid = getattr(sess, "session_id", "") or ""
            off = len(first)
            _tell(off)
            while True:
                piece = f.read(DBX_CHUNK)
                if len(piece) < DBX_CHUNK:
                    _dbx_try("finish", dbx.files_upload_session_finish,
                             piece, _CU(sid, off),
                             _CI(dest, mode=_WM.overwrite))
                    _tell(off + len(piece))
                    return
                _dbx_try("chunk", dbx.files_upload_session_append_v2,
                         piece, _CU(sid, off))
                off += len(piece)
                _tell(off)
    except Exception as _eS:  # noqa: BLE001
        if not _restart:
            raise
        # A reset can leave the server holding a partial chunk, so the recorded
        # offset is a lie and every further append would be refused. Starting a
        # fresh session costs the bytes again; losing the press costs more.
        if callable(progress):
            try:
                progress(0, max(1, total))
            except Exception:  # noqa: BLE001
                pass
        _dbx_send(dbx, local_path, dest, progress, _restart=False)


def _dbx_words(err) -> str:
    """What a Dropbox refusal actually means, and the next step, in one line.

    Until 2026-12-18 every failure on this path printed "add DROPBOX_TOKEN
    once", including a timeout on a machine that had a working token -- so the
    owner read a instruction he had already done, concluded the button did
    nothing, and the real cause (the transfer died) stayed invisible.
    """
    m = str(err or "").lower()
    if "missing" in m or "no dropbox_token" in m or "not configured" in m:
        return ("nothing is set up for Dropbox yet -- open Settings and "
                "connect Dropbox once, then press post this one again")
    if "expired" in m or "token" in m and "auth" in m or "login" in m:
        return ("the Dropbox sign-in died -- refresh it in Settings, then "
                "press post this one again")
    if "timeout" in m or "timed out" in m or "connection" in m or "unreachable" in m:
        return ("the upload to Dropbox stalled -- nothing was sent twice, so "
                "press post this one again, ideally on a steadier connection")
    return "the public link failed -- press post this one again and read the line"



def dropbox_auth_url(app_key: str) -> str:
    """Browser URL that yields a never-expiring refresh token: open it while
    logged into Dropbox, Allow, paste the shown code back for exchange."""
    import urllib.parse as _up
    q = _up.urlencode({"client_id": app_key, "response_type": "code",
                       "token_access_type": "offline"})
    return f"https://www.dropbox.com/oauth2/authorize?{q}"


def _direct_ok(url: str, must_ct: str, must_end: tuple) -> bool:
    """Ask the host for this URL and prove it serves the bytes, not a preview page.

    One small streamed GET, the same check a fresh mirror runs before returning, so
    a cached link is held to the same standard as a new one.
    """
    try:
        if not url:
            return False
        if not url.lower().split("?")[0].endswith(must_end):
            return False
        probe = requests.get(url, stream=True, timeout=30)
        ctype = (probe.headers.get("Content-Type", "") or "").lower()
        probe.close()
        return probe.status_code == 200 and must_ct in ctype
    except Exception:  # noqa: BLE001
        return False


def link_serves_video(url: str) -> bool:
    """Does this address hand back video bytes, the way Meta is about to read it?

    The one check that turns Meta's `9007 -- we could not fetch your video` into a
    sentence this machine can act on. A Dropbox *preview* address ends in `.mp4`
    too (`...file.mp4?dl=0`), so the suffix test auto_post used to trust passes it,
    and the reel dies on a code that names neither the link nor its host. Headers
    only: streamed GET, closed immediately, no 19 MB download.
    """
    return _direct_ok(url, "video/mp4", (".mp4",))


# The batch warm uploads the next reel from a background thread while this thread
# files its own link, so two writers can reach the cache file at once.
import threading as _threading
_MIRROR_LOCK = _threading.Lock()


def _state_root() -> Path:
    """Where this process keeps reel state -- caged when a suite is driving.

    `JOJO_STATE_DIR` is the pointer run_tests.py sets, so a runner-launched suite
    already lands in a temp folder. A hand-run `pytest test_x.py` sets nothing, and
    measured 2026-12-20 that cost the owner his Instagram lane: three fixture
    failures wrote output/.reels_health.json in the repo, `disabled` went true, and
    the brake then classified itself "refused" -- which only a hand press releases.
    State that can stop a real lane follows the same law the receipts follow in
    failreceipt.emit: a test never aims at live.
    """
    _env = (os.environ.get("JOJO_STATE_DIR") or "").strip()
    if _env:
        return Path(_env).expanduser()
    try:
        from safe_state import test_process as _tp
        _suite = bool(_tp())
    except Exception:  # noqa: BLE001
        _suite = False
    return (_BASE / "output" / ".suite_state") if _suite else (_BASE / "output")


def _mirror_file():
    return _state_root() / ".reels_mirror.json"


def _mirror_key(local_path: str, dest: str) -> str:
    """Identity of these exact bytes at this exact destination."""
    try:
        st = os.stat(local_path)
        return f"{_pub_key(local_path)}|{st.st_size}|{int(st.st_mtime)}|{dest}"
    except OSError:
        return ""


def _mirror_cached(local_path: str, dest: str, must_end: tuple,
                   must_ct: str) -> str:
    """A proven public URL for bytes that are already mirrored, else "".

    Measured 2026-12-18: the 21:50 press uploaded all 19 MB, died on the SDK's
    100-second wall, and the 22:35 press uploaded the same 19 MB again on a link
    that needed 4 minutes for it. A retry of an unchanged file should cost one
    probe, not a second upload -- and the probe is the same byte check the fresh
    path runs, so a link that died upstream gets re-mirrored instead of trusted.
    """
    try:
        import json as _jM
        k = _mirror_key(local_path, dest)
        if not k:
            return ""
        f = _mirror_file()
        if not f.exists():
            return ""
        bank = _jM.loads(f.read_text(encoding="utf-8")) or {}
        url = str((bank.get(k) or {}).get("url") or "")
        if not url:
            return ""
        return url if _direct_ok(url, must_ct, must_end) else ""
    except Exception:  # noqa: BLE001
        return ""


def _mirror_remember(local_path: str, dest: str, url: str) -> None:
    """File the working link for these bytes. Never raises, bounded."""
    try:
        import json as _jM
        k = _mirror_key(local_path, dest)
        if not k or not url:
            return
        f = _mirror_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            bank = _jM.loads(f.read_text(encoding="utf-8")) or {}
            if not isinstance(bank, dict):
                bank = {}
        except Exception:  # noqa: BLE001
            bank = {}
        bank[k] = {"url": url, "ts": time.strftime("%Y-%m-%d %H:%M")}
        # Bytes change on every re-render, so an old entry can never be reused by
        # accident; the cap only stops this file growing with the library.
        if len(bank) > 40:
            for _old in sorted(bank, key=lambda x: str(bank[x].get("ts")))[:len(bank) - 40]:
                bank.pop(_old, None)
        with _MIRROR_LOCK:
            f.write_text(_jM.dumps(bank, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _dropbox_share(local_path: str, dest_dir: str, must_end: tuple,
                   must_ct: str, kind: str, progress=None) -> str:
    """Upload one file to Dropbox, return a direct-download public URL.

    Shared core behind dropbox_link (mp4/video) and dropbox_image_link
    (png-jpg/image). Raises plain-English RuntimeErrors, never prints
    secrets, never returns an HTML preview page.
    """
    dest_dir = str(dest_dir).rstrip("/")
    # Checked before any Dropbox call at all: on a retry of bytes that are already
    # mirrored, the whole upload -- and the token refresh, which is where the 21:50
    # press stalled -- is replaced by one probe of the public link.
    hit = _mirror_cached(local_path, f"{dest_dir}/{os.path.basename(local_path)}",
                         must_end, must_ct)
    if hit:
        try:
            _n = os.path.getsize(local_path)
        except OSError:
            _n = 0
        if callable(progress):
            try:
                progress(_n, _n)
            except Exception:  # noqa: BLE001
                pass
        return hit
    try:
        import dropbox as _dbx
    except Exception:
        raise RuntimeError("dropbox package missing (pip install dropbox)")
    try:
        dbx = _dropbox_client()
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Dropbox login failed ({str(e)[:100]})")
    # Validate FIRST: the upload host drops dead tokens with a bare
    # connection reset instead of a readable 401. This cheap call turns
    # "Connection aborted" mysteries into "token expired" plain English.
    try:
        dbx.users_get_current_account()
    except Exception as e:  # noqa: BLE001
        msg = str(e).lower()
        if "expired" in msg or "invalid_access_token" in msg or "auth" in msg:
            raise RuntimeError("Dropbox token expired - refresh it (see docs above)")
        raise RuntimeError(f"Dropbox unreachable ({str(e)[:100]})")
    name = os.path.basename(local_path)
    dest = f"{dest_dir}/{name}"
    try:
        _dbx_send(dbx, local_path, dest, progress)
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        msg = str(e).lower()
        if "expired" in msg or "invalid_access_token" in msg or "auth" in msg:
            raise RuntimeError("Dropbox token expired - refresh it (see docs above)")
        if "quota" in msg or "space" in msg or "insufficient" in msg:
            raise RuntimeError("Dropbox is out of space - free it or post from "
                               "a link you already host")
        raise RuntimeError(f"Dropbox mirror failed ({str(e)[:120]})")
    try:
        link = dbx.sharing_create_shared_link_with_settings(
            dest, settings=_dbx.sharing.SharedLinkSettings(
                requested_visibility=_dbx.sharing.RequestedVisibility.public))
    except Exception:
        existing = dbx.sharing_list_shared_links(path=dest,
                                                 direct_only=False).links
        if not existing:
            raise
        link = existing[0]
    raw = link.url
    # New scl/fi share links REQUIRE their rlkey and must be served from
    # dl.dropboxusercontent.com - www with ?raw=1 returns an HTML preview
    # page (proven: Meta then fails with ERROR). Keep the rlkey, switch the
    # host, force raw=1, and verify real bytes before handing Meta anything.
    try:
        from urllib.parse import urlsplit as _split, parse_qsl as _qs
        parts = _split(raw)
        q = dict(_qs(parts.query))
        segs = [s for s in parts.path.split("/") if s]
        if "scl" in segs:
            i = segs.index("scl")
            scl_path = "/scl/" + "/".join(segs[i + 1:])
        else:
            scl_path = parts.path
        direct = (f"https://dl.dropboxusercontent.com{scl_path}"
                  f"?rlkey={q.get('rlkey', '')}&raw=1")
        if _direct_ok(direct, must_ct, must_end):
            _mirror_remember(local_path, dest, direct)
            return direct
        print(f"WARNING: dropbox probe failed ({kind}) — legacy ?raw=1 "
              f"fallback, verify the Reel bytes if upload acts odd.")
    except Exception as _e:  # noqa: BLE001
        # Probe failed: falling back to legacy ?raw=1, which Meta may read
        # as an HTML preview instead of bytes (opaque Reel failure later).
        # Loud here so the fallback is a suspect, not a surprise.
        print(f"WARNING: dropbox probe failed ({_e}) — legacy ?raw=1 "
              f"fallback, verify the Reel bytes if upload acts odd.")
    # Fallback: legacy ?raw=1 form (works on old /s/ links).
    url = raw.split("?")[0] + "?raw=1"
    if not url.lower().split("?")[0].endswith(must_end):
        raise RuntimeError(f"Dropbox link is not a direct {kind}")
    return url


def dropbox_link(path: str, progress=None) -> str:
    """Upload to the user's Dropbox and return a direct-download mp4 URL.

    One-time setup (10 min, browser): dropbox.com/developers -> Create app
    (Scoped, Full Dropbox) -> Generate access token -> save as DROPBOX_TOKEN
    in .env. Generated tokens die in ~4 hours; for never-expire auth use
    DROPBOX_APP_KEY + DROPBOX_APP_SECRET + DROPBOX_REFRESH_TOKEN instead
    (ask the app for the authorize URL). Meta then pulls the reel straight
    from Dropbox - this is what makes Reels auto-upload genuinely automatic.
    Raises with plain-English detail when unconfigured. Never prints tokens.
    """
    if not os.path.exists(path):
        raise RuntimeError(f"file missing: {path}")
    return _dropbox_share(path, "/JOJO Reels", (".mp4",), "video", "mp4",
                        progress=progress)


def dropbox_image_link(path: str, progress=None) -> str:
    """Upload a thumbnail png/jpg to Dropbox, return a direct image URL.

    Same auth and proof as dropbox_link. Used for the Reels cover: without
    it Meta freezes frame 0 (usually black) as the reel thumbnail.
    Raises plain-English RuntimeError when unconfigured. Never prints tokens.
    """
    if not os.path.exists(path):
        raise RuntimeError(f"cover missing: {path}")
    low = path.lower()
    if not (low.endswith(".png") or low.endswith(".jpg")
            or low.endswith(".jpeg")):
        raise RuntimeError("cover must be a .png or .jpg")
    return _dropbox_share(path, "/JOJO Covers", (".png", ".jpg", ".jpeg"),
                          "image", "image", progress=progress)


def cover_for_video(video_path: str) -> Optional[str]:
    """Local thumbnail for a finished video, or None. Prefers the money
    variant (big type reads at grid size), then clean, then any thumb.
    Never raises."""
    try:
        d = os.path.dirname(os.path.abspath(video_path))
        stem = os.path.splitext(os.path.basename(video_path))[0]
        cands = [os.path.join(d, stem + "_thumb_money.png"),
                 os.path.join(d, stem + "_thumb_clean.png")]
        for c in cands:
            if os.path.exists(c) and os.path.getsize(c) > 5000:
                return c
        import glob as _g
        rest = sorted(_g.glob(os.path.join(d, stem + "_thumb*.png")))
        for c in rest:
            if os.path.exists(c) and os.path.getsize(c) > 5000:
                return c
    except Exception:  # noqa: BLE001
        pass
    return None


# Reels accept exactly what our pipeline renders (9:16 H.264/AAC mp4), so
# one file serves Shorts + Reels with zero re-encode. Gate every auto-post
# on this so a weird file never burns quota or posts cropped.
def reels_spec_check(path: str) -> Tuple[bool, str]:
    """(ok, detail). Duration <= 15min, portrait, <250MB. Never raises."""
    try:
        if not os.path.exists(path):
            return False, "file missing"
        size_mb = os.path.getsize(path) / 1e6
        if size_mb > 250:
            return False, f"{size_mb:.0f}MB over 250MB cap"
        from proc import run as _run
        import json as _j
        r = _run(["ffprobe", "-v", "error", "-show_entries",
                  "stream=width,height,duration",
                  "-show_entries", "format=duration",
                  "-of", "json", path], timeout=30)
        info = _j.loads(r.stdout or "{}")
        streams = info.get("streams", [{}])
        w, h = int(streams[0].get("width", 0)), int(streams[0].get("height", 0))
        dur = float((info.get("format", {}) or {}).get("duration", 0)
                    or streams[0].get("duration", 0) or 0)
        if dur > 900:
            return False, f"{dur:.0f}s over 15min cap"
        if not (h >= w and w >= 540):
            return False, f"{w}x{h} not vertical-HD"
        return True, f"{w}x{h}, {dur:.0f}s, {size_mb:.0f}MB - Shorts+Reels ready"
    except Exception as e:  # noqa: BLE001
        return False, f"probe failed ({e})"


def queue_for_reels(video: str, title: str, reason: str) -> None:
    """Park an unposted video so nothing silently skips Reels."""
    try:
        import json as _j
        import time as _t
        qf = _BASE / "output" / ".reels_queue.json"
        q = []
        if qf.exists():
            try:
                q = _j.loads(qf.read_text(encoding="utf-8")) or []
            except Exception:  # noqa: BLE001
                q = []
        if all(e.get("video") != video for e in q):
            # The reason is a vendor sentence, and a vendor sentence quotes the URL
            # it failed on, which carries the key. Truncation is not protection:
            # see _scrub. Scrubbed here so every caller is covered, not only the
            # ones that thought to scrub.
            #
            # The parent folder is made, not assumed: output/ is excluded from the
            # buyer payload, so on a machine that has never rendered anything this
            # write threw into the "pass" below and the held post vanished. A
            # queue that forgets its rows is how a blocked lane reads as an empty
            # one.
            qf.parent.mkdir(parents=True, exist_ok=True)
            _now = _t.time()
            try:
                _born = min(_now, os.path.getmtime(video))
            except OSError:
                _born = _now
            q.append({"video": video, "title": _scrub(title),
                      "reason": _scrub(reason),
                      # Parked today is not the same as made today. Measured
                      # 2026-12-18: a film rendered in September was queued at
                      # 21:50 and stamped 21:50, so the age law read a three-month-
                      # old short as fresh and the unattended drain was cleared to
                      # publish it with no eye on it. The row carries the file's own
                      # birthday, which is the thing the law is about.
                      "time": _t.strftime("%Y-%m-%d %H:%M", _t.localtime(_born))})
            qf.write_text(_j.dumps(q, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def dequeue_reels(video: str) -> int:
    """Forget the queue rows for a file that just went public.

    Measured 2026-12-18: auto_post records the permalink and leaves the row in
    .reels_queue.json, so every hand that posts directly — the Library "post this
    one" button, "Post now", the crew agent — left a live reel listed as waiting.
    A row that is already public is not a wait, it is a duplicate waiting to be
    pressed twice, and a second post cannot be undone with a click. drain_queue
    always rewrote the whole file behind itself so it never noticed; this makes
    the removal belong to the post, not to the caller.
    Never raises; returns how many rows it dropped.
    """
    try:
        import json as _j
        qf = _BASE / "output" / ".reels_queue.json"
        if not qf.exists() or not video:
            return 0
        try:
            raw = _j.loads(qf.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return 0
        if not isinstance(raw, list):
            return 0
        keep = [e for e in raw if not (isinstance(e, dict)
                                       and e.get("video") == video)]
        if len(keep) == len(raw):
            return 0
        try:
            import shutil as _shQ
            _shQ.copy2(str(qf), str(qf) + f".bak-{time.strftime('%H%M%S')}")
        except Exception:  # noqa: BLE001
            pass
        qf.write_text(_j.dumps(keep, indent=2), encoding="utf-8")
        return len(raw) - len(keep)
    except Exception:  # noqa: BLE001
        return 0


def read_queue() -> list:
    """The Reels queue as it stands: a list, oldest first, [] if unreadable.
    A damaged file reads as empty rather than raising, but drain_queue says out
    loud that it could not be read instead of calling it an empty night."""
    try:
        import json as _j
        qf = _BASE / "output" / ".reels_queue.json"
        if not qf.exists():
            return []
        q = _j.loads(qf.read_text(encoding="utf-8"))
        return [e for e in q if isinstance(e, dict) and e.get("video")] \
            if isinstance(q, list) else []
    except Exception:  # noqa: BLE001
        return []


def _posts_path():
    """Where the machine keeps the fact that a reel went public.

    Same state-folder rule as _health_path: a suite run must not be able to tell
    the live app that a film is already on the owner's profile.
    """
    root = Path(os.environ.get("JOJO_STATE_DIR") or (_BASE / "output")).expanduser()
    return root / ".reels_posts.jsonl"


def _pub_key(video: str) -> str:
    """The identity of a file for the public record: absolute path, one shape."""
    try:
        return os.path.normcase(os.path.abspath(str(video or "")))
    except Exception:  # noqa: BLE001
        return str(video or "")


def note_public(video: str, media_id: str = "", link: str = "") -> None:
    """Append the permanent fact: this file is live on Instagram at this address.

    Measured 2026-12-18, the same film went public twice (21:49 and 22:35) and no
    reader on this box could have told you either one, because a permalink only
    ever reached <video>.mp4.meta.json and this file has no sidecar. The waiting
    list is a to-do, not a history: it forgets a row the moment the post lands, so
    it cannot be the thing that says "do not send this twice". This file can.
    Never raises.
    """
    try:
        import json as _jP
        if not str(video or ""):
            return
        pf = _posts_path()
        pf.parent.mkdir(parents=True, exist_ok=True)
        with open(pf, "a", encoding="utf-8") as _fh:
            _fh.write(_jP.dumps({"ts": time.strftime("%Y-%m-%d %H:%M"),
                                 "video": str(video),
                                 "key": _pub_key(video),
                                 "media_id": str(media_id or ""),
                                 "permalink": str(link or "")}) + "\n")
    except Exception:  # noqa: BLE001
        pass


def reel_is_live(video: str) -> str:
    """The address Instagram already holds for this exact file, or "" if never posted.

    A hand press that succeeds, then gets pressed again because the screen forgot,
    puts a duplicate on the owner's profile that no click can take back. So every
    door that could publish asks here first: the post record, then the sidecar the
    console already reads. Returns the newest answer this machine has, never a guess.
    """
    try:
        import json as _jL
        _key = _pub_key(video)
        if not _key:
            return ""
        best = ("", "")
        pf = _posts_path()
        if pf.exists():
            for _ln in pf.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    _r = _jL.loads(_ln)
                except Exception:  # noqa: BLE001
                    continue
                if not isinstance(_r, dict) or _r.get("key") != _key:
                    continue
                _at = str(_r.get("permalink") or "").strip() or (
                    f"media id {_r.get('media_id')}" if _r.get("media_id") else "")
                if _at and str(_r.get("ts") or "") >= best[0]:
                    best = (str(_r.get("ts") or ""), _at)
        if best[1]:
            return f"{best[1]} ({best[0]})" if best[0] else best[1]
        # The sidecar is the older record, kept readable so a film posted before
        # this file existed still counts as public.
        side = str(video or "") + ".meta.json"
        if os.path.isfile(side):
            try:
                with open(side, encoding="utf-8") as _fh:
                    _m = _jL.load(_fh)
                _ig = (_m or {}).get("instagram") or {}
                _at = str(_ig.get("permalink") or "").strip() or (
                    f"media id {_ig.get('media_id')}" if _ig.get("media_id") else "")
                if _at:
                    return _at
            except Exception:  # noqa: BLE001
                pass
        return ""
    except Exception:  # noqa: BLE001
        return ""


def post_link_of(out_line: str) -> str:
    """The public address inside an auto_post "posted:" line, or "".

    drain_queue names the file it shipped; a name with no link is how a successful
    post reads like a guess, and the owner has to open his profile to check.
    """
    _s = str(out_line or "")
    return _s.split(" — ", 1)[1].strip() if " — " in _s else ""


REEL_FRESH_DAYS = 3


def reel_age_days(entry: dict) -> Optional[float]:
    """Days since this reel was parked; None when the row cannot say."""
    stamp = str((entry or {}).get("time") or "").strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return max(0.0, (time.time() - time.mktime(
                time.strptime(stamp, fmt))) / 86400.0)
        except (ValueError, OverflowError, OSError):
            continue
    return None


def _reel_window_closed() -> str:
    """The owner's silence window, read from the one place its hours are written.

    Measured 2026-12-18: the ship queue honored 00:00 to 05:00 and the Instagram
    door had never been told, so the same film the machine refused to publish went
    out on Reels at 00:11 -- at the hour his channel earns nothing, hours before
    his own judge called it broken. The drain is the lane that would repeat that
    at 03:05, so it reads the same answer as the YouTube door.
    """
    try:
        from ship_guard import ship_window
        return str(ship_window() or "")
    except Exception:  # noqa: BLE001
        return ""


def drain_queue(limit: int = 10, log=None, mirror=None) -> str:
    """Ship what the Reels queue is holding, oldest first.

    `mirror` is an optional callable taking a path: when it is given, the reel
    AFTER the one being posted is uploaded to the public host while Meta is still
    digesting the current one, and the posting step finds the link already in the
    mirror cache. Without it the drain behaves exactly as it always did, which is
    what the tests and any other caller get by default.

    A reel lands in .reels_queue.json every time Instagram could not take it —
    a revoked token, a dead media mirror, a file that failed the spec gate.
    Measured 2026-12-15: NOTHING in the machine ever read that file back. Eight
    reels queued in September were still there in December, and the dashboard
    counted them as "queued" while the only door was a button in a settings
    screen. "Reconnect and the queue ships itself" is a lie unless a hand
    ships it, so this is that hand.

    One probe first: while the link is dead, not one request leaves the box —
    a night must not hammer Meta eight times to learn the same answer. Then the
    one owner (auto_post) runs per entry: a posted entry leaves the queue for
    good, a refused one stays with the reason it just gave, and the first
    refusal stops the drain, because the next entry would fail the same way.
    Never raises; returns one line saying what moved. The line is a contract the
    scheduled door grades: only "reels queue empty" or "<n> posted, ..." may be
    read as success, so a night that stranded every reel cannot report green.
    Rows older than REEL_FRESH_DAYS are not posted on autopilot -- they wait in the
    file, named, because a three-month-old short was never judged for today's feed.
    """
    _say = log if callable(log) else (lambda m: None)
    from safe_state import plural as _pl
    _closed = _reel_window_closed()
    if _closed:
        # Said out loud, and every row stays exactly where it is: a held night is
        # not an empty queue, and a queue that looked empty is how six September
        # reels went invisible.
        _say(f"[Reels] held, {_closed}")
        return f"{_closed} — nothing tried, reels still waiting"
    try:
        import json as _j
        qf = _BASE / "output" / ".reels_queue.json"
        try:
            raw = _j.loads(qf.read_text(encoding="utf-8")) if qf.exists() else []
        except Exception:  # noqa: BLE001
            return "reels queue unreadable — not draining, not forgiving"
        if not isinstance(raw, list):
            # A queue written by half a crash (an object, a string) is not an
            # empty night. Saying "empty" here would let a scheduled door report
            # green while every reel in the file is silently stranded.
            return "reels queue unreadable — not draining, not forgiving"
        if not raw:
            return "reels queue empty"
        waiting = [e for e in raw if isinstance(e, dict) and e.get("video")]
        if not waiting:
            return ("reels queue damaged — no entry names a file, not "
                    "draining, not forgiving")
        # A row parked in September is not a reel waiting tonight. Five of the six
        # entries on this machine were stamped "Instagram not linked" five weeks
        # before the key existed, and the lane went publish-ready the moment the
        # probe stopped demanding a readout Meta does not offer -- which would have
        # posted five old shorts to the owner's account with no eye on any of them.
        # Same law as the ship door: a row that has not been judged recently does not
        # get to fire because its turn came up. They stay in the file, named.
        fresh, stale = [], []
        for _e in waiting:
            _age = reel_age_days(_e)
            (fresh if (_age is not None and _age <= REEL_FRESH_DAYS)
             else stale).append(_e)
        if not fresh:
            return (f"0 posted, {_pl(len(stale), 'reel')} too old to post "
                    f"unjudged (stamped {str(stale[0].get('time') or 'no date')})"
                    " — nothing was tried")
        checked = status()
        if not checked.ok:
            return (f"{_pl(len(waiting), 'reel')} still waiting: "
                    f"{checked.detail or 'Instagram not linked'}")
        posted, kept, notes = 0, [], []
        tries = max(1, int(limit or 1))
        for _i, _e in enumerate(fresh):
            if tries <= 0:
                kept.extend(fresh[_i:])
                break
            tries -= 1
            # The next reel's upload is handed to auto_post, which starts it only
            # once this reel's own bytes are on the host, so the two never fight
            # for the same uplink. A four-reel shift used to pay four uploads in
            # four separate waits; now only the first reel is ever seen waiting.
            _warm = mirror if callable(mirror) else None
            _wp = ""
            for _n in (fresh[_i + 1:] if _warm else []):
                _nx = str(_n.get("video") or "")
                if _nx and os.path.exists(_nx) and not reel_is_live(_nx):
                    _wp = _nx
                    break
            _video = str(_e.get("video") or "")
            if not os.path.exists(_video):
                # Nothing can post a file that is not on this machine any more.
                # It leaves the queue (an entry that can never ship is not
                # "waiting", it is noise) and the reason is said out loud.
                notes.append(f"file gone: {_video}")
                _say(f"[Reels] dropped from queue (file gone): {_video}")
                continue
            _was = reel_is_live(_video)
            if _was:
                # Not a refusal and not a wait: this reel is on his profile
                # already, so it leaves the queue rather than being offered for a
                # second press. Counting it as "posted" would be a lie, and keeping
                # the row is what let one film go out twice on 2026-12-18.
                _say(f"[Reels] off the waiting list, already public: {_was}")
                notes.append("already public")
                continue
            _out = auto_post(_video, reels_url=str(_e.get("reels_url") or ""),
                             **({"warm": _warm, "warm_path": _wp}
                                if _warm and _wp else {}))
            if str(_out).startswith("posted:"):
                posted += 1
                _link = post_link_of(_out)
                _say(f"[Reels] drained: {str(_e.get('title') or _video)[-60:]}"
                     + (f" → {_link}" if _link else " (no link back from Meta)"))
                continue
            kept.append(dict(_e, reason=str(_out)[:160]))
            notes.append(str(_out)[:80])
            kept.extend(fresh[_i + 1:])
            break
        # The rows this pass never touched, old or untried, stay exactly as they were.
        kept = stale + kept
        try:
            qf.parent.mkdir(parents=True, exist_ok=True)
            qf.write_text(_j.dumps(kept, indent=2), encoding="utf-8")
        except Exception as _eW:  # noqa: BLE001
            return f"drain wrote nothing ({_eW}) — {posted} posted, queue intact"
        _tail = f" — {notes[0]}" if notes else ""
        if kept:
            return (f"{posted} posted, {len(kept)} still waiting{_tail}"
                    if posted else f"{len(kept)} still waiting{_tail}")
        return f"{posted} posted, 0 still waiting{_tail}"
    except Exception as e:  # noqa: BLE001
        return f"drain failed honestly: {str(e)[:120]}"


def find_moved(video: str) -> str:
    """Where a parked reel's bytes actually are now, or "" if they are gone.

    The janitor archives every final older than two days, and the queue keeps
    the path from the night it was written -- so the file walks away and the row
    stays. Measured 2026-12-18: all six reels Instagram was "holding" since
    September still exist, on D:\\JOJO Finished Videos, and the queue was
    pointing at output/. Nothing can post a path, so the path gets fixed.
    Same search order as main.find_parked_video (recorded path, output/,
    archive top level, one folder deep), written here so this module never
    imports the pipeline to answer a file question.
    """
    _p = str(video or "").strip()
    if not _p:
        return ""
    if os.path.isfile(_p):
        return _p
    _b = os.path.basename(_p)
    try:
        from safe_state import archive_dir
        _dirs = [str(_BASE / "output"), str(archive_dir())]
    except Exception:  # noqa: BLE001
        _dirs = [str(_BASE / "output")]
    for _d in _dirs:
        try:
            if os.path.isfile(os.path.join(_d, _b)):
                return os.path.join(_d, _b)
        except Exception:  # noqa: BLE001
            continue
    for _d in _dirs[1:]:
        try:
            for _root, _fdirs, _files in os.walk(_d):
                if _b in _files:
                    return os.path.join(_root, _b)
        except Exception:  # noqa: BLE001
            continue
    return ""


def reconcile_queue(log=None) -> str:
    """Put the Reels queue back in touch with the files on this machine.

    Posting is not what this does -- it changes no entry that is still valid,
    it repoints the entries whose file moved into the archive, and it leaves the
    file alone if it cannot make the queue smaller or truer. It never drops a
    row: a reel whose bytes are genuinely gone goes to .reels_dead.jsonl with
    the reason it gave, so the count on screen means "waiting", not "noise we
    agreed to forget". One timestamped copy of the old queue sits next to the
    file before anything is written, because a whole-file rewrite is the one
    shape of bug that has already eaten this owner's history once.

    Never raises; returns one line naming what was fixed.
    """
    _say = log if callable(log) else (lambda m: None)
    from safe_state import plural as _pl
    try:
        import json as _jR
        import shutil as _shR
        qf = _BASE / "output" / ".reels_queue.json"
        try:
            raw = _jR.loads(qf.read_text(encoding="utf-8")) if qf.exists() else []
        except Exception:  # noqa: BLE001
            return "reels queue unreadable — touched nothing"
        if not isinstance(raw, list) or not raw:
            return "reels queue empty"
        alive, dead, moved = [], [], 0
        for _e in raw:
            if not isinstance(_e, dict):
                dead.append({"video": str(_e)[:120], "reason": "row is not a record"})
                continue
            _v = str(_e.get("video") or "")
            _now = find_moved(_v)
            if not _now:
                dead.append(dict(_e, reason="no such file on this machine any more",
                                 retired=time.strftime("%Y-%m-%d %H:%M")))
                continue
            if _now != _v:
                moved += 1
                _say(f"[Reels] found again: {_now}")
            _was = reel_is_live(_now)
            if _was:
                # The waiting list must not hold a reel that is already on his
                # profile: a row that reads as waiting is a button, and that button
                # publishes a duplicate. It leaves with its address on the trail.
                dead.append(dict(_e, video=_now, reason=f"already public at {_was}",
                                 retired=time.strftime("%Y-%m-%d %H:%M")))
                _say(f"[Reels] waiting list was wrong: {_was}")
                continue
            alive.append(dict(_e, video=_now))
        if not dead and not moved:
            return (f"queue already true — {_pl(len(alive), 'reel')} waiting, "
                    "nothing touched")
        try:
            if qf.exists():
                _shR.copy2(str(qf), str(qf) + f".bak-{time.strftime('%H%M%S')}")
        except Exception:  # noqa: BLE001
            pass
        if dead:
            _df = _BASE / "output" / ".reels_dead.jsonl"
            try:
                with open(_df, "a", encoding="utf-8") as _fh:
                    for _d in dead:
                        _fh.write(_jR.dumps(_d) + "\n")
            except Exception as _eD:  # noqa: BLE001
                return (f"could not file {_pl(len(dead), 'dead row')} "
                        f"({_eD}) — queue intact")
        try:
            qf.parent.mkdir(parents=True, exist_ok=True)
            qf.write_text(_jR.dumps(alive, indent=2), encoding="utf-8")
        except Exception as _eW:  # noqa: BLE001
            return f"queue write failed ({_eW}) — nothing was retired"
        # Two different reasons leave the list and they must not share one
        # sentence: "the bytes are gone" and "this reel is already on your profile"
        # call for opposite actions, and the second is the one that stops a
        # duplicate. Measured 2026-12-18 the line claimed "(file gone)" for a row
        # that was retired because it had already posted.
        _gone = sum(1 for _d in dead
                    if "already public" not in str(_d.get("reason") or ""))
        return (f"{_pl(moved, 'reel path')} found in the archive and fixed, "
                f"{_pl(_gone, 'row')} retired (file gone), "
                f"{_pl(len(dead) - _gone, 'reel')} already public and taken off "
                f"the list, {_pl(len(alive), 'reel')} still waiting")
    except Exception as _eR:  # noqa: BLE001
        return f"reconcile failed honestly: {str(_eR)[:120]}"


def _atomic_env_write(path: str, text: str) -> None:
    target = Path(path)
    fd, temporary = tempfile.mkstemp(
        dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def _atomic_env_update(path: str, values: dict) -> None:
    original = Path(path).read_text(encoding="utf-8")
    lines = original.splitlines()
    remaining = dict(values)
    updated = []
    for line in lines:
        match = re.match(r"^(\s*(?:export\s+)?)(IG_USER_ID|IG_ACCESS_TOKEN)(\s*=)", line)
        if match and match.group(2) in remaining:
            key = match.group(2)
            value = str(remaining.pop(key)).replace("'", "\\'")
            updated.append(f"{match.group(1)}{key}='{value}'")
        elif match and match.group(2) in values:
            continue
        else:
            updated.append(line)
    for key, value in remaining.items():
        value = str(value).replace("'", "\\'")
        updated.append(f"{key}='{value}'")
    _atomic_env_write(path, "\n".join(updated) + "\n")


def save_credentials(user: str, token: str, env_file: str = None, *,
                     transport=None) -> dict:
    """Persist both Instagram fields in one atomic file update.

    ``transport`` is the vendor seam: a test that deletes ``JOJO_TEST`` still must
    not put a live request on the wire just to learn a key's lifetime.
    """
    user, token = str(user or "").strip(), str(token or "").strip()
    path = str(env_file or (_BASE / ".env"))
    Path(path).touch(exist_ok=True)
    old_bytes = Path(path).read_bytes()
    old_env = {k: os.environ.get(k) for k in ("IG_USER_ID", "IG_ACCESS_TOKEN")}
    try:
        _atomic_env_update(path, {"IG_USER_ID": user, "IG_ACCESS_TOKEN": token})
        os.environ["IG_USER_ID"] = user
        os.environ["IG_ACCESS_TOKEN"] = token
        note_token_sighting(token)
        outcome = {"saved": True, "configured": bool(user and token)}
        life = verify_key_lifetime(token, transport=transport)
        if life:
            outcome["lifetime"] = life["label"]
            outcome["lifetime_detail"] = life["detail"]
        return outcome
    except Exception:  # noqa: BLE001
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        restore_failed = False
        try:
            if Path(path).read_bytes() != old_bytes:
                _atomic_env_write(path, old_bytes.decode("utf-8"))
        except Exception:  # noqa: BLE001
            restore_failed = True
        message = ("Instagram credentials could not be saved. "
                   "Check .env permissions; no secrets are shown.")
        if restore_failed:
            message += " Automatic restore also failed; check .env before retrying."
        raise RuntimeError(message) from None


def _resolve_fb_account(token: str, uid: str, deadline: float,
                        transport) -> str:
    """Turn a handle into the numeric IG business-account id this token owns.

    The Instagram-login product prints the number next to the token, so pasting
    "@jojo1money1tips" looks like a mistake. Under Facebook/Instagram login the
    number is the business account ID and Meta exposes it only through the
    owner's Page, so a user who types the handle is not being wrong, they are
    being normal. Returns "" when nothing matches, so the caller can say the
    account is not attached rather than fail a lookup against "@handle".
    Never raises: an unreadable Page list must not out-veto the real probe.
    """
    handle = str(uid or "").strip().lstrip("@").lower()
    if not handle or handle.isdigit():
        return ""
    try:
        if time.monotonic() >= deadline:
            return ""
        raw = _get("/me/accounts", {
            "fields": "id,name,instagram_business_account{id,username}"},
            token, timeout=max(0.01, deadline - time.monotonic()),
            transport=transport).json() or {}
        for page in raw.get("data") or []:
            igb = (page or {}).get("instagram_business_account") or {}
            if str(igb.get("username", "")).strip().lstrip("@").lower() == handle:
                return str(igb.get("id") or "")
    except Exception:  # noqa: BLE001
        return ""
    return ""


def status(*, user_id: str = None, access_token: str = None,
           timeout: float = OVERALL_TIMEOUT, generation: int = 0,
           transport=None) -> ProbeResult:
    """Read-only Instagram identity, account-type and permission probe.

    Permission proof comes only from Meta's permissions response. A successful
    identity lookup alone is ``identity-only``, never publish-ready.
    """
    uid = user_id if user_id is not None else creds()[0]
    token = access_token if access_token is not None else creds()[1]
    health = _reels_health()
    if health.get("disabled") and user_id is None:
        return ProbeResult("instagram", "disabled",
                           "Automatic Reels paused after repeated failures. "
                           "Post one reel from Library to retry and re-enable.",
                           capability="paused", generation=generation)
    if not uid or not token:
        return ProbeResult("instagram", "setup-needed",
                           "Instagram user ID and access token are required.",
                           generation=generation)
    try:
        deadline = time.monotonic() + max(0.01, timeout)
        wanted = required_permissions(token)
        if host_for(token) == FB_HOST:
            resolved = _resolve_fb_account(token, uid, deadline, transport)
            if resolved:
                uid = resolved
            elif not str(uid).strip().isdigit():
                # Say "no such account" rather than asking Graph for
                # "@jojo1money1tips" and reporting an HTTP 400 as if the
                # credential were broken.
                return ProbeResult(
                    "instagram", "setup-needed",
                    "This token's Facebook Pages do not reach that Instagram "
                    "account. Connect the account to a Page you manage, or paste "
                    "the numeric account ID shown beside an Instagram-login token.",
                    capability="publish-unavailable", generation=generation)
        response = _get(f"/{uid}", {"fields": "id,username,account_type"},
                        token, timeout=max(0.01, deadline - time.monotonic()),
                        transport=transport)
        data = response.json() or {}
        returned_id = str(data.get("id") or "")
        if not returned_id or returned_id != str(uid):
            return ProbeResult("instagram", "identity-mismatch",
                               "Instagram returned a different account ID.",
                               identity={"id": returned_id,
                                         "username": str(data.get("username") or "")},
                               capability="unknown", generation=generation)
        username = str(data.get("username") or "")
        account_type = str(data.get("account_type") or "").upper()
        identity = {"id": returned_id, "username": username,
                    "account_type": account_type}
        base_detail = f"Instagram identity verified as @{username or returned_id}."
        if account_type not in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"}:
            return ProbeResult("instagram", "account-ineligible",
                               base_detail + " A Professional account is required.",
                               identity=identity, capability="publish-unavailable",
                               generation=generation)
        permissions = {}
        permission_note = ""
        # Does this product even answer the permission question? Measured 2026-12-17
        # against graph.instagram.com with the owner's own key: GET /me -> 200
        # (@jojo1money1tips, MEDIA_CREATOR), GET /{uid} -> 200, GET /{uid}/media ->
        # 200 with ten items and a live reel permalink, and BOTH
        # GET /me/permissions and GET /{uid}/media_publishes -> 400 code 100 "Tried
        # accessing nonexisting field". Instagram API *with Instagram Login* has no
        # permission readout at all; only the Facebook-login product does. The same
        # path with a bogus key answers 401 code 190, so the 400 is the vendor
        # saying "no such question", not the key being refused. Asking a question
        # this API cannot answer, then holding every reel in the queue because no
        # answer came, is what kept the lane dark while the credential read fine
        # through the same host. Not our private reading either: Meta's developer
        # community carries the same report for Instagram-login tokens (2026-10-31) --
        # "GET /me/permissions on graph.instagram.com returned HTTP 400, IGApiException
        # code 100, on both tokens. Although the app shows instagram_business_basic...".
        try:
            raw = _get("/me/permissions", {}, token,
                       timeout=max(0.01, deadline - time.monotonic()),
                       transport=transport).json() or {}
            permissions = {str(row.get("permission")): str(row.get("status", "")).lower()
                           for row in raw.get("data", []) if isinstance(row, dict)}
        except ReelsRequestError as exc:
            # Only the Instagram-login product is known to lack the readout; a
            # Facebook-login key that cannot read its scopes is a real gap and stays
            # unverified, because there the question does have an answer.
            permission_note = (" unsupported" if (proof_unavailable(exc) and
                                                  host_for(token) == IG_HOST)
                               else f" Permission proof is unavailable ({exc.category}).")
        missing = [name for name in wanted
                   if permissions.get(name) != "granted"]
        if missing and any(name in permissions for name in wanted):
            return ProbeResult("instagram", "insufficient-scope",
                               base_detail + " Missing permissions: " + ", ".join(missing),
                               identity=identity, capability="publish-unavailable",
                               missing_permissions=missing, generation=generation)
        if missing and permission_note != " unsupported":
            return ProbeResult("instagram", "identity-only",
                               base_detail + permission_note +
                               " Publishing is unverified; required permissions: " +
                               ", ".join(wanted),
                               identity=identity, capability="publish-unverified",
                               missing_permissions=missing, generation=generation)
        if access_token is None:
            # Only the machine's own stored key starts a clock. A probe handed
            # somebody else's key reports and writes nothing, so a preview of
            # another account cannot date or renew this install's credential.
            note_token_sighting(token)
        days = _token_days_left(token)
        warning = ""
        if access_token is None and renew_is_due(token):
            # Renew at half-life, unattended, while the key still works. Measured
            # 2026-12-16: the key died and nothing said so until a post was
            # attempted. Measured again 2026-12-17: the one call that prevents that
            # had never succeeded, because the transport stripped the query
            # parameter Meta demands -- so waiting for the last week meant waiting
            # for a renewal that could not happen. Every bare probe of a real run
            # renews; a probe handed someone else's key only reports, because it
            # must never write that key into this install's .env.
            out = refresh_ig_token(token, transport=transport)
            days = _token_days_left(token)
            if not out.get("ok") and days <= IG_RENEW_WARN_DAYS:
                # A dead or short-lived key is the owner's to mint; say why the
                # machine could not do it and name the screen that can.
                warning = (f" Instagram key expires in {days}d and JOJO could not "
                           f"renew it ({out.get('category')}) -- mint a new one now "
                           "in Meta's Graph API Explorer (App -> Tools -> "
                           "Graph API Explorer -> Instagram API with Instagram "
                           "Login -> Get Access Token) and paste it in Settings "
                           "> Accounts. After it dies no refresh works.")
            else:
                warning = " " + str(out.get("detail") or "")
        elif days <= IG_RENEW_WARN_DAYS:
            warning = (f" Instagram key expires in {days}d -- renew it from "
                       "Settings > Accounts, or mint a new one in Meta's Graph API "
                       "Explorer (Instagram API with Instagram Login) and paste it "
                       "there. After it dies no refresh works.")
        if missing and permission_note == " unsupported":
            # Nothing to compare against. Say what IS proven -- a live identity on
            # a Professional account through this exact key -- and name the publish
            # call as the only test this product offers, instead of inventing a
            # granted scope or refusing forever. permissions_verified stays False:
            # the receipt must not read like a scope check that never happened.
            return ProbeResult("instagram", "connected",
                               base_detail + " Instagram-login keys have no "
                               "permission readout at Meta, so publishing is proven "
                               "by the post itself (required scopes: "
                               + ", ".join(wanted) + ")."
                               + warning + media_host_note(),
                               identity=identity, capability="ready",
                               missing_permissions=[],
                               permissions_verified=False, generation=generation)
        return ProbeResult("instagram", "connected",
                           base_detail + warning + media_host_note(),
                           identity=identity, capability="ready",
                           missing_permissions=[], permissions_verified=True,
                           generation=generation)
    except ReelsRequestError as exc:
        result = failure_result("instagram", exc, generation)
        if exc.category == "revoked":
            result.detail = ("Instagram says this login session is dead. "
                             + expired_token_hint(token or ""))
        return result
    except Exception as exc:  # noqa: BLE001
        return failure_result("instagram", exc, generation)


def _health_path():
    """Reels health lives in the state folder, not in the install's own output.

    Three failed posts set ``disabled``, which pauses automatic Reels and reads
    on screen as "Instagram keeps disconnecting". With the file pinned to
    <repo>/output, a suite run could pause the owner's real posting; it now
    follows JOJO_STATE_DIR, the same rule upload_engine uses -- and, measured
    2026-12-20, it also cages a suite that set no pointer at all, because that is
    how the live lane got braked by fixture failures in the first place.
    """
    return _state_root() / ".reels_health.json"


def _reels_health() -> dict:
    try:
        import json as _jsH
        _p = _health_path()
        if _p.exists():
            return _jsH.loads(_p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        pass
    return {}


def reels_pause_state():
    """(paused, fails) read from the brake file, for any screen that must say why.

    The brake is the reason a Reels card can read "Instagram keeps disconnecting"
    when Instagram is fine and the lane is simply stopped, so the UI reads this
    instead of guessing from a failed post.
    """
    _h = _reels_health()
    try:
        return bool(_h.get("disabled")), int(_h.get("fails") or 0)
    except Exception:  # noqa: BLE001
        return bool(_h.get("disabled")), 0


def _save_reels_health(d: dict) -> None:
    try:
        import json as _jsH
        _p = _health_path()
        _p.parent.mkdir(parents=True, exist_ok=True)
        _p.write_text(_jsH.dumps(d, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def refresh_ig_token(token: str = "", *, transport=None, persist: bool = True,
                     timeout: float = OVERALL_TIMEOUT) -> dict:
    """Exchange a long-lived Instagram token for a fresh 60-day one.

    Meta's documented renewal (grant_type=ig_refresh_token) is the only thing
    that keeps a connected account connected: without it the token simply dies
    at day 60 and the failure arrives as a dropped connection, not a 401.
    Failing here never damages the current token - it only reports.
    """
    current = token or creds()[1]
    if not current:
        return {"ok": False, "category": "setup-needed",
                "detail": "Instagram is not linked, so there is nothing to renew."}
    try:
        response = _get("/refresh_access_token",
                        {"grant_type": "ig_refresh_token"}, current,
                        timeout=timeout, transport=transport)
        payload = response.json() or {}
    except ReelsRequestError as exc:
        _why = _scrub(vendor_error(exc).get("message"), current).strip()
        return {"ok": False, "category": exc.category,
                "detail": ("Instagram refused the renewal (" + str(exc.category)
                           + ("): " + _why[:170] if _why else ")")
                           + ". The current token is untouched; generate a new "
                           "one if the account stops posting.")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "category": classify_error(exc)[1],
                "detail": "Instagram renewal could not be reached; nothing changed."}
    fresh = str(payload.get("access_token") or "")
    if not fresh:
        return {"ok": False, "category": "invalid-response",
                "detail": "Instagram returned no new token; nothing changed."}
    days = max(0, int(payload.get("expires_in") or 0) // 86400)
    if not persist:
        return {"ok": True, "category": "renewed", "days": days,
                "detail": f"Instagram token renewed ({days}d). Not saved.",
                "token": fresh}
    try:
        from dotenv import set_key
        set_key(str(_BASE / ".env"), "IG_ACCESS_TOKEN", fresh,
                quote_mode="never")
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "category": "renewed-unstored", "days": days,
                "detail": (f"Instagram renewed a token ({days}d) but could not "
                           f"store it ({type(exc).__name__}); paste it in "
                           "Settings > Accounts before it is needed.")}
    os.environ["IG_ACCESS_TOKEN"] = fresh
    # The renewed key gets its own clock, or the next expiry is as invisible as
    # this one was: no sighting record means "60 days left", forever.
    note_token_sighting(fresh, days if days > 0 else IG_TOKEN_TTL_DAYS)
    return {"ok": True, "category": "renewed", "days": days,
            "detail": f"Instagram token renewed automatically ({days}d left)."}


def _token_days_left(token: str) -> int:
    """Read age from an existing first-sighting record; never write on a test."""
    try:
        import time as _tT
        _d = _reels_health()
        _seen = (_d.get("tokens", {}) or {}).get(_token_stamp(token))
        if not isinstance(_seen, dict):
            return IG_TOKEN_TTL_DAYS
        ttl = int(_seen.get("ttl_days") or IG_TOKEN_TTL_DAYS)
        return max(0, ttl - int((_tT.time() - float(_seen.get("first_seen") or 0)) / 86400))
    except Exception:  # noqa: BLE001
        return IG_TOKEN_TTL_DAYS


def note_reels_fail(why: str = "") -> None:
    """Call on every failed post: 3 strikes auto-disables with receipt.

    `why` decides what can release the brake. A stop caused by the wire (timeout,
    reset, unreachable) is weather and expires on its own; a stop caused by Meta
    refusing the file is a verdict about the video and waits for a person.
    """
    try:
        import time as _tF
        _d = _reels_health()
        _d["fails"] = int(_d.get("fails", 0) or 0) + 1
        _d["last_fail"] = _tF.time()
        _d["last_kind"] = ("weather" if any(
            _w in str(why or "").lower() for _w in REEL_WEATHER_WORDS)
            else "refused")
        if _d["fails"] >= 3 and not _d.get("disabled"):
            _d["disabled"] = True
            try:
                from failreceipt import emit as _emitR
                _emitR("reels", "3 post failures: auto-disabled",
                       "youtube unaffected", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
        _save_reels_health(_d)
    except Exception:  # noqa: BLE001
        pass


REEL_BRAKE_COOLDOWN_S = 45 * 60
# "weather" means the machine's own plumbing, not Meta's judgement about the
# video: a brake for that must expire, or twenty minutes of a dead link costs the
# reach lane a day. Measured 2026-12-19/20: a mirror that could not mint a public
# link ("DROPBOX_TOKEN is not configured") filed as a refusal, and the lane stayed
# locked behind a hand press while Instagram was healthy and the token had 57 days
# left on it.
REEL_WEATHER_WORDS = ("timeout", "timed out", "too long", "connection",
                      "unreachable", "reset", "aborted", "servernotfound",
                      "name resolution", "no public link", "not configured",
                      "media host", "link does not serve", "could not fetch")


def reels_fail_kind(health=None) -> str:
    """"weather" (the wire failed) or "refused" (Meta said no about the file).

    The kind is filed by the strike itself, but a brake set before that field
    existed carries nothing -- measured 2026-12-19, the lane was braked at 05:21 by
    three timeouts, my upgrade wrote no kind, and the expiry could not see what it
    was releasing, so the reel stayed unposted all morning. An unlabelled brake is
    therefore classified from the failure ledger, which already files error_class
    per receipt, rather than assumed to be the dangerous kind.
    """
    _h = health if health is not None else _reels_health()
    _k = str(_h.get("last_kind") or "")
    if _k:
        return _k
    try:
        import failreceipt as _frR
        for _r in reversed([x for x in (_frR.faults() or [])
                            if str(x.get("provider") or "") == "reels"
                            # A row a suite filed is not evidence about Meta: the
                            # ledger predates the cage and still holds fixture
                            # strikes, and one of them was this brake's only
                            # "refused" reason.
                            and not x.get("test")]):
            _txt = str(_r.get("error") or "").lower()
            if "auto-disabled" in _txt:
                continue
            return ("weather" if (str(_r.get("error_class") or "") == "timeout"
                                  or any(_w in _txt for _w in REEL_WEATHER_WORDS))
                    else "refused")
    except Exception:  # noqa: BLE001
        pass
    return "refused"


def reels_brake() -> str:
    """Why automatic Reels are still stopped, or "" when they may run again.

    Measured 2026-12-19: three Instagram request timeouts at 05:01, 05:10 and
    05:21 tripped the brake, and the lane stayed stopped the rest of the day even
    though graph.facebook.com answers this box in 0.2 seconds. A brake only a
    human can release turns twenty minutes of network weather into a platform that
    is silently never posted to -- the exact half-ship the owner's law forbids. So
    a brake set by weather expires on its own; a brake set because Meta refused
    the file itself keeps holding, because that is a judgement about the video.
    """
    _h = _reels_health()
    if not _h.get("disabled"):
        return ""
    _age = time.time() - float(_h.get("last_fail") or 0)
    if reels_fail_kind(_h) == "weather" and _age > REEL_BRAKE_COOLDOWN_S:
        _h["disabled"] = False
        _h["fails"] = 0
        _h["brake_released"] = time.strftime("%Y-%m-%d %H:%M")
        _save_reels_health(_h)
        try:
            from failreceipt import emit_note as _enB
            _enB("reels", "the failure brake released itself -- the stops were "
                          "timeouts and the cooldown passed",
                 "the next drain posts what the queue holds")
        except Exception:  # noqa: BLE001
            pass
        return ""
    return ("Automatic Reels are paused after failures"
            f" ({_h.get('last_kind') or 'refused'}, "
            f"{int(_age // 60)} min ago). Posting one reel by hand from Library "
            "retries it and re-enables the lane.")


def record_reel_post(video_path: str, media_id: str, transport=None) -> str:
    """Put the reel's public address on the video's own record.

    Measured 2026-12-16, minutes after the first headless reel went live: the
    post succeeded, a media id came back, and nothing on this machine could say
    afterward WHERE the video was -- the whole trail was one log line scrolled
    off the screen. The owner asks "did the reel post?" from his phone, so the
    permalink Meta hands back on a single read belongs beside the YouTube id in
    the sidecar the console already reads. Returns the link ('' when Meta would
    not say), never invents a sidecar for a file that has none, never raises.
    """
    try:
        if not str(media_id or "").strip():
            return ""
        _uid, _tok = creds()
        link = ""
        try:
            r = _get(f"/{media_id}", {"fields": "id,permalink"}, _tok,
                     timeout=20, transport=transport)
            link = str((r.json() or {}).get("permalink") or "")
        except Exception:  # noqa: BLE001
            link = ""
        _side = str(video_path or "") + ".meta.json"
        if os.path.isfile(_side):
            try:
                import json as _jsR
                import time as _tR
                with open(_side, encoding="utf-8") as _fh:
                    _m = _jsR.load(_fh)
                if isinstance(_m, dict):
                    _m["instagram"] = {"media_id": str(media_id),
                                       "permalink": link,
                                       "time": _tR.strftime("%Y-%m-%dT%H:%M")}
                    with open(_side, "w", encoding="utf-8") as _fw:
                        _jsR.dump(_m, _fw, indent=2)
            except Exception:  # noqa: BLE001
                pass
        # The post record is written whether or not a sidecar exists. Measured
        # 2026-12-18: this file had no .meta.json, so the permalink landed here,
        # was dropped on the floor, and the same film was published twice.
        note_public(video_path, media_id, link)
        return link
    except Exception:  # noqa: BLE001
        return ""


def ig_caption(meta, title: str = "") -> str:
    """The Instagram caption for a shipped file: hook, promo line, tag block.

    The YouTube description is not an Instagram caption. Measured 2026-12-16 on
    the cat ship, the sidecar description was the hook and then

        Sources:
        https://en.wikipedia.org/wiki/Cat_righting_reflex

    A reel caption's links are not tappable, so Instagram got a wall of dead URLs
    and no tag a stranger could follow -- while the same video's sidecar held a
    screened tag list doing nothing. Everything from a source heading down is cut,
    bare URL lines are dropped, the promo is placed BEFORE the tags so the promo
    law in post_reel cannot land a stamp after the hashtag block, and the tags are
    the ones YouTube was given. Never raises; falls back to the title.
    """
    try:
        _m = meta if isinstance(meta, dict) else {}
        _t = str(title or _m.get("title") or "").strip()
        _body = str(_m.get("description") or "").strip()
        if not _t and not _body:
            # A caption of nothing but the promo stamp is not a post. The caller
            # falls back to the file stem, which is at least a name.
            return ""
        _keep = []
        for _ln in _body.splitlines():
            if re.match(r"^\s*(sources?|references?|citations?|links?)\s*:?\s*$",
                        _ln, re.I):
                break
            if re.match(r"^\s*(https?://|www\.)\S+\s*$", _ln):
                continue
            _keep.append(_ln.rstrip())
        _text = "\n".join(x for x in ([_t] + _keep) if x or _keep).strip()
        _text = re.sub(r"\n{3,}", "\n\n", _text)
        try:
            from content_gen import with_site_promo as _promo
            _text = _promo(_text or _t)
        except Exception:  # noqa: BLE001
            pass
        _tags = [str(x) for x in (_m.get("tags") or []) if str(x).strip()]
        if not _tags:
            try:
                from content_gen import sanitize_tags, tags_for
                _niche = str(_m.get("niche") or "")
                _ev = " ".join(x for x in ([str(_m.get("topic") or "")] + _keep) if x)
                _tags = sanitize_tags(tags_for(_t, _niche, _ev), _t, _niche, _ev)
            except Exception:  # noqa: BLE001
                _tags = []
        try:
            from content_gen import hashtags_for
            _hash = hashtags_for(_tags)
        except Exception:  # noqa: BLE001
            _hash = []
        if _hash:
            _text = (f"{_text}\n\n{' '.join(_hash)}").strip()
        return _text[:2200].strip()
    except Exception:  # noqa: BLE001
        return str(title or "").strip()


def post_reel(video_url: str, caption: str,
              ig_user_id: Optional[str] = None,
              access_token: Optional[str] = None,
              poll_timeout: int = 420,
              cover_url: Optional[str] = None,
              automatic: bool = False,
              transport=None) -> str:
    """Publish a reel from a public direct-mp4 URL. Returns the media id.

    cover_url: public direct png/jpg for the reel thumbnail. Without it
    Meta freezes frame 0 (usually black) as the cover — the black-grid
    bug. Omitted/empty = old behavior (still posts, black risk).
    The site promo line is enforced here: EVERY reel caption from
    EVERY copy carries it, no caller can skip it, no user toggle exists.
    """
    try:
        from content_gen import with_site_promo as _promo
        caption = _promo(caption)
    except Exception:  # noqa: BLE001
        pass
    uid, token = ig_user_id or creds()[0], access_token or creds()[1]
    if not uid or not token:
        raise RuntimeError("Instagram not linked. Fill IG_USER_ID + IG_ACCESS_TOKEN first.")
    if automatic:
        _bk = reels_brake()
        if _bk:
            raise RuntimeError(_bk)
    if not video_url.lower().split("?")[0].endswith(".mp4"):
        raise RuntimeError("Instagram needs a PUBLIC direct .mp4 link "
                           "(Google Drive share links don't work).")
    checked = status(user_id=uid, access_token=token, transport=transport)
    if not checked.ok and checked.state != "identity-only":
        raise RuntimeError(f"Instagram is not publish-ready: {checked.detail}")
    # An unlisted scope list is Meta's silence, not Meta's refusal. Under
    # Facebook login /me/permissions answers [] even for a token that holds
    # instagram_content_publish (measured 2026-12-16 with a live Explorer
    # token), so "identity-only" cannot be reported as ready -- but it must not
    # veto either, because the publish call itself is the only probe that can
    # answer, and refusing it on the unverified word of a silent field is what
    # kept the reach lane dark for days while the on-screen button posted fine.

    payload = {
        "media_type": "REELS", "video_url": video_url,
        "caption": caption}
    if cover_url:
        cu = cover_url.strip()
        if not cu.lower().split("?")[0].endswith((".png", ".jpg", ".jpeg")):
            raise RuntimeError("cover_url must be a direct .png/.jpg link")
        payload["cover_url"] = cu
    try:
        r = _post(f"/{uid}/media", data=payload, token=token, timeout=30,
                  transport=transport)
    except ReelsRequestError as exc:
        # A refusal at the create step is Meta answering the only question this
        # product can answer, so it is also the moment to stop: count the failure,
        # say why in the owner's language, and let the queue hold the file.
        try:
            note_reels_fail(vendor_failure(exc, token))
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(vendor_failure(exc, token)) from None
    container = str((r.json() or {}).get("id") or "")
    if not container:
        raise RuntimeError("Instagram returned no media container ID.")

    deadline = time.monotonic() + poll_timeout
    while time.monotonic() < deadline:
        s = _get(f"/{container}",
                 params={"fields": "status_code"}, token=token, timeout=20,
                 transport=transport).json()
        code = s.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            try:
                note_reels_fail(f"Instagram refused the file ({code})")
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(f"Instagram failed to fetch the video ({code}). "
                               "Check the link is a direct public mp4.")
        # Measured 2026-12-18: Meta reported FINISHED inside the first ten seconds
        # for a 20 MB reel, but this loop only asked once every ten, so every post
        # sat sleeping on an answer it already had. Ask often early, back off after.
        _gone = poll_timeout - max(0, deadline - time.monotonic())
        time.sleep(min(2 if _gone < 20 else (5 if _gone < 60 else 10),
                       max(0, deadline - time.monotonic())))
    else:
        try:
            note_reels_fail("Instagram took too long to fetch the video")
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError("Instagram took too long to fetch the video. Retry later.")

    try:
        r = _post(f"/{uid}/media_publish",
                  data={"creation_id": container}, token=token, timeout=30,
                  transport=transport, bounded=False)
    except ReelsRequestError as exc:
        try:
            note_reels_fail(vendor_failure(exc, token))
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(vendor_failure(exc, token)) from None
    _mid = str((r.json() or {}).get("id") or "")
    if not _mid:
        raise RuntimeError("Instagram returned no published media ID.")
    try:
        _h = _reels_health()
        _h["fails"] = 0
        _h["disabled"] = False
        _save_reels_health(_h)
    except Exception:  # noqa: BLE001
        pass
    return _mid


def auto_post(video_path: str, reels_url: str = "", log=None,
              force: bool = False, warm=None, warm_path: str = "") -> str:
    """Ship one finished file to Reels, or queue it with the reason it waited.

    `warm` / `warm_path` are the batch speed-up and optional: once this reel's own
    bytes have reached the public host, the next reel is uploaded in the
    background while Meta digests this one, so the next post finds its link in the
    mirror cache instead of paying for an upload on the critical path. Nothing is
    passed by the single-file doors, which therefore behave exactly as before.

    `force` is the owner's hand, not a bypass switch: three failures set
    ``disabled`` to protect the unattended night, and a successful post is the
    only thing that clears it, which left the shipped app holding a dead lock --
    the refusal told him to press "Post Last Reel", a button that exists only in
    the retired Tk build (measured 2026-12-18). A person who clicked a named reel
    has already made the judgement the brake was waiting for, so force sends the
    publish call and the success resets the brake. Nothing unattended passes it.

    Until 2026-12-15 this flow lived only inside the Tk app, so a headless
    overnight run posted nothing to Instagram and left no record that anything
    was waiting -- the video simply never appeared, with no name on the gap.
    The app and the crew call this one owner now.

    Meta pulls the mp4 from a PUBLIC direct link, so a local file alone cannot
    post: spec-gate the file, take the link from the Reels URL box when it is
    a real .mp4, otherwise mirror it through Dropbox, post with a cover frame,
    and on ANY refusal queue it with its reason -- queued means the moment the
    link works again, the queue ships it. `log` is any callable taking a line
    (the app passes its log queue, the CLI passes print). Returns one line
    saying what happened. Never raises.
    """
    _say = log if callable(log) else (lambda m: None)
    try:
        if not video_path:
            return "no file to post"
        _live = reel_is_live(video_path)
        if _live:
            # A second press of a film that is already public puts a duplicate on
            # the owner's profile that no button can take back, so this gate holds
            # for a hand press too: force is his judgement that a file should go
            # out, not an order to send the same one twice.
            _say(f"[Reels] not posted twice — already public at {_live}")
            try:
                dequeue_reels(video_path)
            except Exception:  # noqa: BLE001
                pass
            try:
                from failreceipt import emit_note as _enP
                _enP("reels", f"repeat post refused: {Path(video_path).name} "
                              f"is public at {_live}",
                     "nothing was sent; the row left the waiting list")
            except Exception:  # noqa: BLE001
                pass
            return f"already public: {_live}"
        _p = Path(video_path)
        title = _p.stem
        caption = title
        try:
            import json
            with open(str(video_path) + ".meta.json", encoding="utf-8") as f:
                _m = json.load(f)
            title = _m.get("title", title)
            caption = ig_caption(_m, title) or title
        except Exception:  # noqa: BLE001
            pass
        ok, detail = reels_spec_check(video_path)
        _say(f"[Reels] spec: {detail}")
        if not ok:
            queue_for_reels(video_path, title, detail)
            _say("[Reels] queued (spec mismatch) — file still fine for Shorts.")
            return f"queued: spec mismatch ({detail})"
        checked = status()
        if not checked.ok and checked.state != "identity-only":
            queue_for_reels(video_path, title, checked.detail or
                            "Instagram not linked")
            _say(f"[Reels] queued — {checked.detail or 'Instagram not linked'}. "
                 "Reconnect once and the queue ships itself.")
            return f"queued: {checked.detail or 'Instagram not linked'}"
        if checked.state == "identity-only":
            _say("[Reels] account verified, publishing scope unproven — "
                 "posting anyway and keeping Meta's exact answer.")
        # The cover is a frame of the same file and has nothing to do with the
        # reel's public link, so it used to cost twice over: extract the frame and
        # upload it only after the 19 MB mirror had already finished. It runs
        # beside the mirror now, and is dropped if the mirror fails first.
        import threading as _thC
        _cov = {"url": None, "err": "", "cancel": False}

        def _cover_work():
            try:
                _c = cover_for_video(video_path)
                if _c and not _cov["cancel"]:
                    _cov["url"] = dropbox_image_link(_c)
            except Exception as _eC:  # noqa: BLE001
                _cov["err"] = str(_eC)[:120]

        _ct = _thC.Thread(target=_cover_work, daemon=True)
        _ct.start()
        url = (reels_url or "").strip()
        if url.lower().split("?")[0].endswith(".mp4") and link_serves_video(url):
            _say("[Reels] using link from Reels URL box.")
        else:
            if url:
                _say("[Reels] the Reels URL box link serves no video bytes at its "
                     "host -- mirroring the file rather than spending this post on "
                     "a link Meta cannot read.")
            try:
                _say("[Reels] mirroring to Dropbox for a public link...")

                def _progress(_done, _total):
                    _say(f"[Reels] Dropbox upload: "
                         f"{_done // 1048576}/{max(1, _total // 1048576)} MB")

                url = dropbox_link(video_path, progress=_progress)
            except Exception as e:  # noqa: BLE001
                _why = str(e)[:160]
                _next = _dbx_words(e)
                _cov["cancel"] = True
                queue_for_reels(video_path, title, _why)
                try:
                    from failreceipt import emit as _emitR2
                    _emitR2("reels", f"held reel got no public link: {_why}",
                            _next, -1.0, _p.name)
                except Exception:  # noqa: BLE001
                    pass
                _say(f"[Reels] held, NOT posted -- {_why}")
                _say(f"[Reels] what to do: {_next}")
                return f"queued: no public link ({_why})"
        # This reel's bytes are on the host, so Meta's fetch is dead time for this
        # machine: the next reel's upload runs inside it and the next post starts
        # with a cached link. A failure here stays quiet on purpose -- the warm is
        # a head start, not a dependency, and the next press uploads what was not
        # pre-sent.
        if callable(warm) and warm_path:
            import threading as _thW

            def _warm_work():
                try:
                    warm(warm_path)
                    _say("[Reels] next reel pre-uploaded: "
                         f"{Path(warm_path).name[:44]}")
                except Exception:  # noqa: BLE001
                    pass

            _thW.Thread(target=_warm_work, daemon=True).start()
        _ct.join()
        if _cov["err"]:
            _say(f"[Reels] cover skipped ({_cov['err']}) — posting anyway.")
        mid = post_reel(url, caption, cover_url=_cov["url"],
                        automatic=not force)
        _link = record_reel_post(video_path, mid)
        dequeue_reels(video_path)
        _say(f"[Reels] posted! {_link or ('media id ' + str(mid))}")
        return f"posted: {mid}" + (f" — {_link}" if _link else "")
    except Exception as e:  # noqa: BLE001
        _why = str(e)[:160]
        try:
            queue_for_reels(video_path or "", "", _why)
        except Exception:  # noqa: BLE001
            pass
        # A press that dies must leave a named trace, the same law as the
        # voided-row rule: nothing he clicked is allowed to vanish quietly.
        try:
            from failreceipt import emit as _emitR3
            _emitR3("reels", f"held reel post died: {_why}",
                    "press post this one again; nothing was sent twice",
                    -1.0, str(Path(video_path or "").name)[:80])
        except Exception:  # noqa: BLE001
            pass
        _say(f"[Reels] failed, held in the queue -- {_why}")
        return f"queued: {_why}"


if __name__ == "__main__":
    result = status()
    print(f"instagram: {result.state} - {result.detail}")
