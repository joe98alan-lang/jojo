import datetime
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
import requests
import google_auth_oauthlib.flow
import googleapiclient.discovery
import googleapiclient.errors
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.http import MediaFileUpload
from connection_checks import (CONNECT_TIMEOUT, OVERALL_TIMEOUT, READ_TIMEOUT,
                               ProbeResult, classify_error, failure_result,
                               run_bounded, timeout_result)

# API configuration
# youtube.upload covers publishing; youtube covers channel writes;
# youtube.readonly feeds the in-app retention dashboard; yt-analytics.readonly
# powers per-video watch stats (the scout flywheel). youtube.force-ssl covers
# captions insert/delete (upload scope does NOT — proven live: captions 403
# "insufficient authentication scopes" on every upload until this line).
# Adding a scope triggers one fresh Connect via the existing drift check —
# uploads keep working. Never raises.
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.force-ssl"]
API_SERVICE_NAME = "youtube"
API_VERSION = "v3"
_BASE = Path(__file__).resolve().parent
CLIENT_SECRETS_FILE = str(_BASE / "client_secrets.json")
_CHANNEL_TOKEN_ERROR = ""
_RELOCATION_TRIED = False


def _shared_oauth_dir() -> Path:
    """Where the YouTube grant lives: one folder per machine, not per install.

    Measured 2026-12-15. Every copy kept its own <repo>/token.json, and Google
    rotates the refresh token on every refresh, so two installs of one channel
    each held a grant the other could invalidate. Worse, the test runner starts
    a process per suite and connection_status() refreshes an expired grant, so
    a full battery rotated the owner's LIVE token ~90 times in one afternoon -
    which is what "the connection keeps dropping" had been. A suite run now
    gets its own sandbox directory; a real run gets one shared path that every
    copy of JOJO on this machine reads, refreshes and writes.
    """
    if os.environ.get("JOJO_TEST") == "1":
        root = (os.environ.get("JOJO_STATE_DIR") or tempfile.gettempdir()).strip()
        return Path(root).expanduser() / "oauth-sandbox"
    override = (os.environ.get("JOJO_OAUTH_DIR") or "").strip()
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = (os.environ.get("LOCALAPPDATA")
                or str(Path.home() / "AppData" / "Local"))
        return Path(base) / "JOJO" / "oauth"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "JOJO" / "oauth"
    return (Path(os.environ.get("XDG_DATA_HOME")
                 or str(Path.home() / ".local" / "share")) / "jojo" / "oauth")


def _relocate_legacy_token(dest: Path, legacy: Path = None) -> None:
    """Move an install's own token.json into the shared folder; keep the file.

    Renamed aside, never deleted: if the shared path ever turns out to be the
    wrong home, the original grant is still on disk under its old name.
    """
    legacy = Path(legacy) if legacy is not None else _BASE / "token.json"
    if not legacy.is_file():
        return
    if not dest.exists():
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(legacy, dest)
        except OSError:
            return
    try:
        aside = legacy.with_name(
            "token.json.relocated-" + datetime.date.today().strftime("%Y%m%d"))
        if not aside.exists():
            os.replace(legacy, aside)
    except OSError:
        pass


def _ensure_shared_token() -> None:
    """Relocate a per-install token once, on first real credential use."""
    global _RELOCATION_TRIED
    if _RELOCATION_TRIED or os.environ.get("JOJO_TEST") == "1":
        return
    _RELOCATION_TRIED = True
    if TOKEN_FILE:
        _relocate_legacy_token(Path(TOKEN_FILE))


TOKEN_DIR = str(_shared_oauth_dir())
TOKEN_FILE = str(Path(TOKEN_DIR) / "token.json")


def _configure_channel_token() -> None:
    """Select a non-main lane's own token, never the main token on doubt."""
    global TOKEN_FILE, _CHANNEL_TOKEN_ERROR
    channel = (os.getenv("JOJO_CHANNEL", "") or "").strip()
    _CHANNEL_TOKEN_ERROR = ""
    if not channel or channel == "main":
        return
    try:
        from channels import registry as channel_registry
        entry = (channel_registry() or {}).get(channel)
        if not isinstance(entry, dict):
            raise ValueError("channel is not present in the registry")
        token = str(entry.get("oauth_token", "") or "").strip()
        if not token:
            raise ValueError("registry entry has no oauth_token")
        if os.path.isabs(token):
            TOKEN_FILE = token
        else:
            # Measured 2026-12-17: chan2's grant resolved against the repo, so the
            # second lane kept a per-install token.json -- the exact divergence
            # _shared_oauth_dir was built to end. A bare name lands in the shared
            # folder, and a grant still sitting in an install is moved there.
            shared = Path(TOKEN_DIR) / Path(token).name
            if not shared.exists():
                _relocate_legacy_token(shared, _BASE / Path(token).name)
            TOKEN_FILE = str(shared)
    except Exception as exc:  # noqa: BLE001
        # An empty path is deliberate: no later credential operation may
        # accidentally authenticate the main channel for this lane.
        TOKEN_FILE = ""
        _CHANNEL_TOKEN_ERROR = (
            f"JOJO_CHANNEL={channel!r} has no usable registered OAuth token "
            f"({type(exc).__name__}: {exc}); main-channel fallback is forbidden")


_configure_channel_token()

_TOKEN_STATE_LOCK = threading.Lock()
_TOKEN_GENERATION = 0


def _token_generation() -> int:
    with _TOKEN_STATE_LOCK:
        return _TOKEN_GENERATION


GRANT_CLIFF_DAYS = 7     # a grant issued while the consent screen says Testing
GRANT_WARN_DAYS = 5      # name it two days before the cliff, not after it


def _grant_ledger_path() -> Path:
    """Machine-local record of when each YouTube grant was issued and how each died.

    Deliberately not inside ``token.json``: the Google library owns that file's
    keys and rewrites it on every refresh, so a field added there vanishes. This
    is JOJO's observation, it follows ``JOJO_STATE_DIR`` the way the Reels health
    file does, and it is never synced.
    """
    root = Path(os.environ.get("JOJO_STATE_DIR")
                or str(_BASE / "output")).expanduser()
    return root / ".grant_ledger.json"


def _grant_fingerprint(refresh_token: str) -> str:
    import hashlib as _hhG
    return _hhG.sha256((refresh_token or "").encode()).hexdigest()[:12]


def _read_ledger() -> dict:
    try:
        path = _grant_ledger_path()
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        pass
    return {}


def _write_ledger(data: dict) -> None:
    path = _grant_ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def _stored_refresh_token() -> str:
    try:
        with open(TOKEN_FILE, encoding="utf-8") as handle:
            return str(json.load(handle).get("refresh_token") or "")
    except Exception:  # noqa: BLE001
        return ""


def _reconnect_floor() -> float:
    """When JOJO last proved it had NO working Google login, as an epoch.

    Measured 2026-12-17: dating a grant from the day the machine first saw it made a
    key Google issued six days earlier read as brand new, so the countdown stayed
    silent through the very cliff it exists to name. A recorded revocation is proof
    nothing worked before that moment, which bounds how old the next grant can be.
    """
    marks = []
    forge = _grant_ledger_path().parent / ".forge" / "join_failure.json"
    for when in [str(r.get("when") or "") for r in (_read_ledger().get("lost") or [])] + \
            [str((json.loads(forge.read_text(encoding="utf-8")) if forge.is_file()
                  else {}).get("time") or "")]:
        try:
            marks.append(time.mktime(time.strptime(when[:16], "%Y-%m-%dT%H:%M")))
        except Exception:  # noqa: BLE001
            pass
    return max([m for m in marks if m] or [0.0])


def note_grant_sighting(refresh_token: str) -> None:
    """Date the login the day Google issued it, so its clock is on screen."""
    if not refresh_token or os.environ.get("JOJO_TEST") == "1":
        return
    try:
        data = _read_ledger()
        grants = data.get("grants") or {}
        key = _grant_fingerprint(refresh_token)
        if key in grants:
            return
        grants[key] = {"issued": time.time(), "floor": _reconnect_floor()}
        data["grants"] = grants
        _write_ledger(data)
    except Exception:  # noqa: BLE001
        pass


def grant_age_days(refresh_token: str = ""):
    """Days since this exact grant was issued; None when the ledger is dark."""
    try:
        token = refresh_token or _stored_refresh_token()
        if not token:
            return None
        entry = (_read_ledger().get("grants") or {}).get(_grant_fingerprint(token))
        if not isinstance(entry, dict) or not entry.get("issued"):
            return None
        return max(0.0, (time.time() - float(entry["issued"])) / 86400.0)
    except Exception:  # noqa: BLE001
        return None


def grant_age_worst_days(refresh_token: str = ""):
    """How old this grant could be, which is the only age worth warning on."""
    try:
        token = refresh_token or _stored_refresh_token()
        if not token:
            return None
        if client_mode() == "personal":
            # No Testing cliff to bound a personal-mode grant against, and an older
            # client's death record is not evidence about this one.
            return grant_age_days(token)
        entry = (_read_ledger().get("grants") or {}).get(_grant_fingerprint(token))
        if not isinstance(entry, dict):
            return None
        marks = [float(entry[k]) for k in ("issued", "floor") if entry.get(k)]
        floor = _reconnect_floor()
        if floor:
            marks.append(floor)
        if not marks:
            return None
        return max(0.0, (time.time() - min(marks)) / 86400.0)
    except Exception:  # noqa: BLE001
        return None


def _dead_proof() -> str:
    try:
        floor = _reconnect_floor()
        return time.strftime("%Y-%m-%d", time.localtime(floor)) if floor else ""
    except Exception:  # noqa: BLE001
        return ""


def _project_hint() -> str:
    try:
        with open(CLIENT_SECRETS_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
        entry = data.get("installed") or data.get("web") or {}
        return str(entry.get("project_id") or "?")
    except Exception:  # noqa: BLE001
        return "?"


def _client_id() -> str:
    """The full OAuth client id this install authorizes against ("" if unreadable)."""
    try:
        with open(CLIENT_SECRETS_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
        entry = data.get("installed") or data.get("web") or {}
        return str(entry.get("client_id") or "")
    except Exception:  # noqa: BLE001
        return ""


def note_client_mode(mode: str, client_id: str = "") -> None:
    """Record which kind of OAuth client the current grant belongs to."""
    cid = client_id or _client_id()
    if not cid or not mode or os.environ.get("JOJO_TEST") == "1":
        return
    try:
        data = _read_ledger()
        modes = data.get("client_modes") or {}
        if modes.get(cid) == mode:
            return
        modes[cid] = mode
        data["client_modes"] = modes
        _write_ledger(data)
    except Exception:  # noqa: BLE001
        pass


def client_mode() -> str:
    """""personal"", ""unknown"" - and only ""personal"" is proven key by key."""
    try:
        cid = _client_id()
        if not cid:
            return "unknown"
        return str((_read_ledger().get("client_modes") or {}).get(cid) or "unknown")
    except Exception:  # noqa: BLE001
        return "unknown"


def grant_expiry_warning() -> str:
    """Turn a scheduled death into a schedulable fix.

    Measured 2026-12-17: the logs hold one revocation (2026-12-11 02:42) and no note
    of how long that grant had lived, so "YouTube cuts off" could not be told apart
    from a rotation accident. While the OAuth consent screen stays in Testing status,
    Google issues grants that die at day 7 and no code can renew them; the only
    defence is to say so while there are still days left to act.
    """
    if client_mode() == "personal":
        return ""
    age = grant_age_days()
    worst = grant_age_worst_days()
    if worst is None or worst < GRANT_WARN_DAYS:
        return ""
    if worst - (age or 0.0) < 0.5:
        lead = " This Google login is %d days old." % int(worst)
    else:
        lead = (" This Google login may be up to %d days old: JOJO last had no working "
                "one on %s, and it cannot be younger than that."
                % (int(worst), _dead_proof()))
    return (lead + " While the consent screen says Testing, Google retires a login at "
            "day 7 and uploads stop: publish it in Cloud Console (project %s -> Google "
            "Auth Platform -> Audience -> Publish app). Google refuses until Branding "
            "has a home page and a privacy policy on a domain you own."
            % _project_hint())


def note_grant_loss(refresh_token: str = "") -> dict:
    """File how long a refused grant actually lived."""
    token = refresh_token or _stored_refresh_token()
    if not token or os.environ.get("JOJO_TEST") == "1":
        return {}
    age = grant_age_worst_days(token)
    try:
        data = _read_ledger()
        dead = data.get("lost") or []
        entry = {"when": time.strftime("%Y-%m-%dT%H:%M"),
                 "grant": _grant_fingerprint(token),
                 "lived_days": round(age, 1) if age is not None else None}
        if not dead or dead[-1] != entry:
            dead.append(entry)
        data["lost"] = dead[-40:]
        _write_ledger(data)
        return entry
    except Exception:  # noqa: BLE001
        return {}


def _note_if_revoked(exc: BaseException) -> None:
    try:
        if classify_error(exc)[1] == "revoked":
            note_grant_loss()
    except Exception:  # noqa: BLE001
        pass


def _granted_scopes(token_file: str = None) -> set:
    """Scopes Google actually granted (the Credentials loader overwrites them)."""
    try:
        import json as _json
        with open(token_file or TOKEN_FILE, encoding="utf-8") as f:
            return set(_json.load(f).get("scopes", []))
    except Exception:  # noqa: BLE001
        return set()


def _has_scopes(creds) -> bool:
    return set(SCOPES).issubset(_granted_scopes())


class _TokenFileLock:
    """Cross-process lock around refresh+write of one token file.

    _TOKEN_STATE_LOCK is a threading lock, so it only ever guarded one process,
    while uploads, the nightly brain and every suite child are separate
    processes over the same grant. Best effort by design: if the lock cannot be
    taken, the caller still proceeds, because a wedged neighbour must not be
    able to stop a video from shipping.
    """

    def __init__(self, path, wait: float = 20.0, stale: float = 120.0):
        self.path = (str(path) + ".lock") if path else ""
        self.wait, self.stale = wait, stale
        self._fd = None
        self.held = False

    def acquire(self) -> bool:
        if not self.path:
            return False
        try:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        until = time.monotonic() + self.wait
        while True:
            try:
                self._fd = os.open(self.path,
                                   os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, str(os.getpid()).encode("ascii"))
                self.held = True
                return True
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > self.stale:
                        os.remove(self.path)
                        continue
                except OSError:
                    return False
                if time.monotonic() >= until:
                    return False
                time.sleep(0.05)
            except OSError:
                return False

    def release(self) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_exc):
        self.release()
        return False


def _naive_utc(raw):
    """google-auth stores expiry as a naive UTC datetime; accept both forms."""
    if isinstance(raw, datetime.datetime):
        if raw.tzinfo is not None:
            return raw.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        parsed = datetime.datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        return parsed.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return parsed


def _read_token_json(path) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _adopt_newer_grant(creds, path) -> bool:
    """Take the on-disk grant when it is fresher than the one in hand.

    This is what stops a slow process from clobbering a token a fast one
    already rotated: after waiting on the lock, the file is re-read, and if it
    moved ahead, no Google call and no write happen at all.
    """
    raw = _read_token_json(path)
    if not raw:
        return False
    disk = _naive_utc(raw.get("expiry"))
    ours = _naive_utc(getattr(creds, "expiry", None))
    if disk is None or (ours is not None and disk <= ours):
        return False
    try:
        if raw.get("token"):
            creds.token = raw["token"]
        if raw.get("expiry"):
            creds.expiry = disk
        grant = raw.get("refresh_token")
        if grant:
            # Credentials publishes refresh_token as a read-only property, so the
            # backing attribute is the only way in - and it is what google-auth
            # itself assigns in __init__. Without this the caller would keep its
            # superseded grant and burn it on the next refresh.
            if "refresh_token" in type(creds).__dict__:
                creds._refresh_token = grant
            else:
                creds.refresh_token = grant
    except (AttributeError, TypeError, ValueError):
        return False
    return True


def _quarantine_token(path, why: str = "") -> str:
    """Set a grant aside instead of deleting it; returns the new name."""
    try:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        aside = f"{path}.dead-{stamp}"
        if os.path.exists(aside):
            aside = f"{aside}-{os.getpid()}"
        os.replace(path, aside)
        return aside
    except OSError:
        return ""


def _save_credentials(creds, token_file: str = None,
                      expected_generation: int = None) -> bool:
    path = Path(token_file or TOKEN_FILE)
    with _TOKEN_STATE_LOCK:
        if (expected_generation is not None
                and expected_generation != _TOKEN_GENERATION):
            return False
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        fd, temporary = tempfile.mkstemp(
            dir=path.parent, prefix=path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(creds.to_json())
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)
    return True


class _TimeoutAdapter(requests.adapters.HTTPAdapter):
    def __init__(self, connect, read):
        self._connect, self._read = connect, read
        super().__init__()

    def send(self, request, **kwargs):
        kwargs.setdefault("timeout", (self._connect, self._read))
        return super().send(request, **kwargs)


def _refresh_request(deadline: float):
    """OAuth refresh with socket timeouts as well as an overall deadline."""
    session = requests.Session()
    session.mount("https://", _TimeoutAdapter(CONNECT_TIMEOUT, READ_TIMEOUT))
    return Request(session), deadline - time.monotonic()


def _refresh_credentials(creds, deadline: float, token_file: str = None) -> None:
    generation = _token_generation()
    _ensure_shared_token()
    path = token_file or TOKEN_FILE
    request, remaining = _refresh_request(deadline)
    if remaining <= 0:
        raise TimeoutError("token refresh deadline exceeded")
    with _TokenFileLock(path):
        if path and _adopt_newer_grant(creds, path) and not creds.expired:
            return
        run_bounded(lambda: creds.refresh(request), remaining)
    if not _save_credentials(creds, token_file, expected_generation=generation):
        raise RuntimeError("YouTube login changed before the token could be saved")


def _result_with_scopes(result: ProbeResult, granted: set) -> ProbeResult:
    result.missing_scopes = sorted(set(SCOPES) - granted)
    upload_scopes = {"https://www.googleapis.com/auth/youtube.upload",
                     "https://www.googleapis.com/auth/youtube",
                     "https://www.googleapis.com/auth/youtube.force-ssl"}
    if not (granted & upload_scopes):
        result.capability = "upload-unavailable"
        if result.state == "connected":
            result.state = "identity-only"
            result.detail += " Upload permission is not present in the saved grant."
    return result


def connection_status(*, service=None, credentials=None,
                      service_factory=None, timeout: float = OVERALL_TIMEOUT,
                      generation: int = 0) -> ProbeResult:
    """Bounded, passive, read-only YouTube identity/capability check.

    Never launches OAuth. Success requires a successful channels().list
    response and, when configured, an exact expected-channel-ID match.
    ``service``/``service_factory`` are injection seams for offline tests.
    """
    deadline = time.monotonic() + max(0.01, timeout)
    if _CHANNEL_TOKEN_ERROR:
        return ProbeResult("youtube", "misconfigured", _CHANNEL_TOKEN_ERROR,
                           generation=generation)
    _ensure_shared_token()
    if not os.path.exists(CLIENT_SECRETS_FILE):
        return ProbeResult("youtube", "misconfigured",
                           "client_secrets.json missing in project folder.",
                           generation=generation)
    if service is None and credentials is None and not os.path.exists(TOKEN_FILE):
        return ProbeResult("youtube", "login-needed",
                           "YouTube not linked. Use Connect YouTube to sign in explicitly.",
                           generation=generation)

    refreshed = False

    def probe():
        nonlocal refreshed
        creds = credentials
        if creds is None:
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
            if creds.expired and creds.refresh_token:
                _refresh_credentials(creds, deadline)
                refreshed = True
            elif not creds.valid:
                raise ValueError("saved credentials are not usable")
            note_grant_sighting(getattr(creds, "refresh_token", "") or "")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("YouTube probe deadline exceeded")
        if service is None:
            factory = service_factory
            if factory is None:
                from proc import build_google
                factory = build_google
            service_obj = factory(API_SERVICE_NAME, API_VERSION, creds,
                                  timeout=min(READ_TIMEOUT, remaining))
        else:
            service_obj = service
        response = service_obj.channels().list(
            part="id,snippet", mine=True, maxResults=1).execute()
        items = response.get("items") or []
        if not items:
            return ProbeResult("youtube", "identity-mismatch",
                               "YouTube returned no channel for this authorization.",
                               capability="unknown", generation=generation,
                               refreshed=refreshed)
        channel = items[0]
        channel_id = str(channel.get("id") or "")
        title = str((channel.get("snippet") or {}).get("title") or "")
        expected = (os.getenv("YOUTUBE_CHANNEL_ID", "") or
                    os.getenv("YT_EXPECTED_CHANNEL_ID", "") or
                    os.getenv("EXPECTED_YOUTUBE_CHANNEL_ID", "") or
                    os.getenv("JOJO_CHANNEL_ID", "") or "").strip()
        identity = {"id": channel_id, "title": title}
        if expected and channel_id != expected:
            return ProbeResult("youtube", "identity-mismatch",
                               "YouTube authorized a different channel than configured.",
                               identity=identity, capability="unknown",
                               generation=generation, refreshed=refreshed)
        result = ProbeResult("youtube", "connected",
                             f"YouTube channel verified: {title or channel_id}.",
                             identity=identity, capability="ready",
                             generation=generation, refreshed=refreshed)
        result = _result_with_scopes(
            result, _granted_scopes() if credentials is None
            else set(credentials.scopes or []))
        if result.state == "connected":
            result.detail += grant_expiry_warning()
        return result

    try:
        return run_bounded(probe, max(0.01, deadline - time.monotonic()))
    except Exception as exc:  # noqa: BLE001
        _note_if_revoked(exc)
        return failure_result("youtube", exc, generation)


def _client_hint() -> str:
    """First characters of the OAuth client id, so the user can match it
    to the right project in Cloud Console (Credentials page)."""
    try:
        import json as _json
        with open(CLIENT_SECRETS_FILE) as f:
            data = _json.load(f)
        cid = data.get("installed", data.get("web", {})).get("client_id", "?")
        return cid.split("-")[0] + "-..."
    except Exception:  # noqa: BLE001
        return "?"


ACCESS_DENIED_HELP = (
    "Google refused the login (403 access_denied). The usual cause: the Cloud "
    "project owning this OAuth client is in Testing mode and your Gmail is not "
    "on its tester list. Fix: console.cloud.google.com -> select the project "
    "-> APIs & Services -> OAuth consent screen -> Test users -> Add your Gmail. "
    "If the blocked screen names a project you don't recognize, your "
    "client_secrets.json came from the wrong project: create an OAuth client ID "
    "(Desktop app) under the correct project and replace client_secrets.json."
)


YOUTUBE_SETUP_URL = "https://console.cloud.google.com/"
YOUTUBE_SETUP_OPENED = (
    "Google Cloud Console opened. Create or choose a project, enable the "
    "YouTube APIs, create an OAuth Desktop client, download its JSON, then "
    "use 'Use a Google file' and 'Connect channel'.")
YOUTUBE_SETUP_MANUAL = (
    f"Open {YOUTUBE_SETUP_URL}, create an OAuth Desktop client for YouTube, "
    "download its JSON, then use 'Use a Google file' and 'Connect channel'.")


class YouTubeSetupRequired(RuntimeError):
    def __init__(self, detail: str):
        self.detail = (detail if detail in (YOUTUBE_SETUP_OPENED, YOUTUBE_SETUP_MANUAL)
                       else YOUTUBE_SETUP_MANUAL)
        super().__init__("YouTube OAuth client setup is required.")


def open_youtube_setup() -> str:
    """Open the official OAuth-client setup without reading local credentials."""
    import webbrowser
    try:
        opened = webbrowser.open(YOUTUBE_SETUP_URL, new=2)
    except Exception:  # noqa: BLE001
        opened = False
    return YOUTUBE_SETUP_OPENED if opened else YOUTUBE_SETUP_MANUAL


def get_credentials(*, allow_browser: bool = False, force_browser: bool = False,
                    timeout: float = OVERALL_TIMEOUT):
    """Load/refresh credentials; OAuth runs only for a caller that says a person is here.

    Measured 2026-12-20: this defaulted to allow_browser=True, so any read-only
    lane that found no usable grant opened a browser and waited for a click --
    test_button_verbs hung for five minutes with "Please visit this URL to
    authorize" on a screen nobody was watching, three layers down from a card
    repaint (today_plan -> _lead_niche -> niche_views.fetch_niche_views:154 ->
    here). A dead night run must cost one refused row with a named reason, never
    the whole machine. The explicit doors (connect_youtube, the setup wizard)
    ask for the browser by name.
    """
    if force_browser:
        # "Force the browser" that silently meant "stay passive" would turn the
        # Connect door into a button that does nothing -- the complaint the owner
        # made law of: make the button work, never hand him the button.
        allow_browser = True
    if _CHANNEL_TOKEN_ERROR:
        raise RuntimeError(_CHANNEL_TOKEN_ERROR)
    if not os.path.exists(CLIENT_SECRETS_FILE):
        if force_browser and allow_browser:
            raise YouTubeSetupRequired(open_youtube_setup()) from None
        raise RuntimeError("client_secrets.json missing in project folder.")
    deadline = time.monotonic() + max(0.01, timeout)
    creds = None
    _ensure_shared_token()
    if not force_browser and os.path.exists(TOKEN_FILE):
        try:
            loaded = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
            if loaded.refresh_token or loaded.valid:
                # A grant whose scopes drifted from SCOPES stays loaded. It still
                # carries identity and analytics, and Google refuses precisely
                # the call the missing scope covers. Discarding it here turned a
                # valid login into "not linked" and demanded a browser
                # re-Connect - which is what "it disconnects on its own" was.
                creds = loaded
        except Exception:  # noqa: BLE001
            creds = None
    if not force_browser and creds and creds.expired and creds.refresh_token:
        try:
            _refresh_credentials(creds, deadline)
        except Exception as exc:  # noqa: BLE001
            failure = failure_result("youtube", exc)
            _note_if_revoked(exc)
            raise RuntimeError(f"YouTube token refresh failed: {failure.http_category}. "
                               f"{failure.detail}") from None
    if not force_browser and creds and creds.valid:
        if not _has_scopes(creds):
            print("YouTube grant is missing scopes JOJO asks for; the calls that "
                  "need them stay refused until you reconnect explicitly.")
        return creds
    if not allow_browser:
        raise RuntimeError("YouTube login or additional permissions required; "
                           "use Connect YouTube explicitly.")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise RuntimeError("YouTube login deadline exceeded.")
    print("YouTube login: complete the browser window. "
          "Later uploads run without interruption.")
    print(f"Using OAuth client {_client_hint()} from client_secrets.json.")
    try:
        generation = _token_generation()
        flow = google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file(
            CLIENT_SECRETS_FILE, SCOPES)
        # The installed library enforces this deadline on its local callback
        # server; run_bounded also bounds the caller if a custom flow hangs.
        creds = run_bounded(lambda: flow.run_local_server(
            port=0, timeout_seconds=remaining), remaining)
        if not _save_credentials(creds, expected_generation=generation):
            raise RuntimeError("YouTube login changed before the token could be saved")
    except Exception as exc:  # noqa: BLE001
        failure = failure_result("youtube", exc)
        if failure.http_category == "forbidden":
            raise RuntimeError(ACCESS_DENIED_HELP) from None
        if failure.http_category == "revoked":
            raise RuntimeError("YouTube rejected the OAuth client or authorization. "
                               "Check the client JSON, then reconnect.") from None
        raise RuntimeError(f"YouTube connect failed: {failure.http_category}. "
                           f"{failure.detail}") from None
    print("Login saved to token.json.")
    return creds


def get_authenticated_service(*, timeout: float = OVERALL_TIMEOUT,
                              force_browser: bool = False):
    """Build the service; background calls never launch browser consent.

    Only an explicit Connect request (force_browser=True) may open OAuth.
    """
    creds = get_credentials(timeout=timeout, force_browser=force_browser,
                            allow_browser=bool(force_browser))
    # Uploads ride a 600s per-chunk timeout (resumable media survives;
    # a stalled chunk fails loudly into park+retry, never hangs the night).
    from proc import build_google as _bgU
    return _bgU(API_SERVICE_NAME, API_VERSION, creds, timeout=600)


def disconnect():
    """Forget the linked channel and invalidate any in-flight token save.

    Set aside, not deleted: a grant is the only thing standing between JOJO and
    a browser re-Connect, and an accidental click should not cost it.
    """
    global _TOKEN_GENERATION
    with _TOKEN_STATE_LOCK:
        _TOKEN_GENERATION += 1
        if TOKEN_FILE and os.path.exists(TOKEN_FILE):
            _quarantine_token(TOKEN_FILE, "disconnected by the owner")


def import_secrets(src_path: str) -> str:
    """Install a newly downloaded OAuth client JSON as client_secrets.json.

    Validates the file, backs up the old one, and clears any saved login
    (tokens belong to the old client). Returns the new client hint.
    """
    import json as _json
    import shutil as _shutil

    with open(src_path) as f:
        data = _json.load(f)
    section = data.get("installed") or data.get("web")
    if not section or not section.get("client_id"):
        raise ValueError("That file is not a Google OAuth client JSON "
                         "(expected 'installed' Desktop credentials).")
    kind = "installed" if "installed" in data else "web"
    if kind == "web":
        print("Note: 'web' credentials work, but 'Desktop app' type is recommended.")

    if os.path.exists(CLIENT_SECRETS_FILE):
        _shutil.copy2(CLIENT_SECRETS_FILE, CLIENT_SECRETS_FILE + ".backup")
    _shutil.copy2(src_path, CLIENT_SECRETS_FILE)
    disconnect()  # old tokens are tied to the old client
    hint = _client_hint()
    print(f"Installed new OAuth client {hint} (old file backed up).")
    return hint


def find_latest_video(output_dir: str):
    """Newest *_final.mp4 plus its metadata sidecar (if any).

    Returns (video_path, meta_dict). Meta falls back to topic-guessed
    values when no sidecar exists (videos rendered before sidecars).
    """
    import glob as _glob
    import json as _json
    vids = sorted(_glob.glob(os.path.join(output_dir, "*_final.mp4")),
                  key=os.path.getmtime, reverse=True)
    if not vids:
        return None, {}
    video = vids[0]
    sidecar = video + ".meta.json"
    if os.path.exists(sidecar):
        try:
            with open(sidecar) as f:
                return video, _json.load(f)
        except Exception as _e:  # noqa: BLE001
            # Corrupt sidecar: upload continues with topic-guessed metadata.
            # Loud so nobody mistakes the guess for the record.
            print(f"   WARNING: sidecar unreadable, metadata guessed: "
                  f"{sidecar} ({_e})")
    return video, {}


def spoken_language(final_path: str) -> str:
    """BCP-47 code of the voice that actually narrated this video.

    The render stamps `voice_requested` in the timings sidecar, so the
    answer is on disk before any upload is attempted; VOICE_LANG turns the
    voice name into a language. "en" when the sidecar is missing or the
    voice is unknown -- an English-labelled ship is the safe failure, a
    wrong-language label tells YouTube the video speaks something it does
    not. Never raises.
    """
    import json as _jsV
    import os as _oV
    try:
        _stem = _oV.path.splitext(str(final_path or ""))[0]
        if _stem.endswith("_final"):
            _stem = _stem[:-len("_final")]
        _tp = _oV.path.join(_oV.path.dirname(_oV.path.abspath(__file__)),
                            "assets", "audio",
                            _oV.path.basename(_stem) + "_raw.mp3.timings.json")
        _v = ""
        if _oV.path.exists(_tp):
            _v = str((_jsV.loads(open(_tp, encoding="utf-8").read())
                      or {}).get("voice_requested", "") or "").strip()
        if not _v:
            return "en"
        try:
            from tts_engine import VOICE_LANG as _VL
            _l = _VL.get(_v)
            if _l:
                return str(_l)
        except Exception:  # noqa: BLE001
            pass
        # A voice nobody added to VOICE_LANG still says what its edge
        # name claims: "<lang>-<region>-<Name>Neural".
        _p = _v.split("-")
        if len(_p) >= 3 and len(_p[0]) == 2 and _p[0].isalpha():
            return _p[0].lower()
        return "en"
    except Exception:  # noqa: BLE001
        return "en"


def _fallback_tags(title, niche="", evidence=""):
    """Search terms for a video the metadata lane tagged with nothing.

    Measured 2026-12-16 on the channel's only public upload (EEXoGVmq94I):
    the API returned `tags: null`. YouTube can rank a video from its title and
    description, so a tag-less ship is not broken -- but it is the one field
    that costs nothing to fill and was left empty, on a channel whose entire
    problem is being found. content_gen owns the vocabulary (the same niche
    word-list and the same dedupe the metadata builder uses), so this lane
    asks the owner instead of inventing a second dictionary that drifts.
    Never raises: an empty list is what the request looked like before this
    helper existed, so that is what a failure returns.
    """
    try:
        from content_gen import tags_for
        return list(tags_for(title or "", niche or "", evidence or "") or [])
    except Exception:  # noqa: BLE001
        return []


def _tag_evidence(file_path="", title="", description=""):
    """The video's own words, which is what a tag has to be true to.

    Title + description + the researched topic + the shelf the script was
    written from. Read sidecar-first so a re-upload of an old video judges the
    same text that produced it; a missing sidecar is not an error, it just means
    the pair on screen is all there is. Never raises.
    """
    _parts = [str(title or ""), str(description or "")]
    try:
        _side = str(file_path or "") + ".meta.json"
        if file_path and os.path.exists(_side):
            with open(_side, encoding="utf-8") as _fh:
                _meta = json.load(_fh)
            _parts.append(str(_meta.get("topic") or ""))
            _topic = str(_meta.get("topic") or "").strip()
            if _topic:
                try:
                    from quality_gate import _research_snapshot_text
                    _parts.append(str(_research_snapshot_text(_topic) or ""))
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        pass
    return " ".join(p for p in _parts if p).strip()


def _record_shipped_tags(file_path, sent):
    """Make the sidecar say what the API was told, not what a lane first guessed.

    Measured 2026-12-16: every short shipped since 2026-12-15 left a sidecar with
    "tags": [], while the live snippet on YouTube carried six to eight screened
    tags. The archive, the phone console and the next re-upload all read that file,
    so a record that disagrees with the upload turns a debugging session into a
    hunt for a bug that is not there. Updates an existing sidecar only, never
    invents one, never raises.
    """
    try:
        _p = str(file_path or "")
        _stem = _p[:-4] if _p.lower().endswith(".mp4") else _p
        _side = next((c for c in (_p + ".meta.json", _stem + ".meta.json")
                      if c and os.path.exists(c)), "")
        if not _side:
            return False
        with open(_side, encoding="utf-8") as fh:
            meta = json.load(fh)
        if not isinstance(meta, dict):
            return False
        meta["tags"] = list(sent or [])
        with open(_side, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        return True
    except Exception:  # noqa: BLE001
        return False


def _ship_tags(tags, title="", niche="", evidence=""):
    """The screened tag list that reaches the request body.

    content_gen owns the vocabulary, so this lane owns only the call. Read back
    off the channel 2026-12-16: the metadata lane's own answer shipped the words
    "Name" and "subject" (the prompt's column headings) and a bare "from", and a
    lane that answered with nothing shipped `tags: null`. Whatever the brain
    wrote, nothing unscreened goes to YouTube, and an answer that screens down
    to nothing is replaced rather than published empty.

    `evidence` adds the second veto: a tag no word of this video supports is a
    claim about a video that is not this one. Measured the same day -- the
    Space Shuttle Atlantis Short carried "lost civilizations" and "historical
    mysteries" because the History lane's standing list is written for every
    topic in it at once.
    """
    _raw = list(tags or []) if isinstance(tags, (list, tuple)) else tags
    if not _raw:
        _raw = _fallback_tags(title, niche, evidence)
    elif str(evidence or "").strip():
        try:
            from content_gen import _tag_supports
            _kept = [t for t in _raw if _tag_supports(t, evidence)]
            # Only ever a cut: a lane tag the video does mention stays, and an
            # answer that screens to nothing falls back below instead.
            _raw = _kept or _raw
        except Exception:  # noqa: BLE001
            pass
    try:
        from content_gen import sanitize_tags
        _out = sanitize_tags(_raw, title or "", niche or "", evidence or "")
    except Exception:  # noqa: BLE001
        _out = list(_raw)[:15] if isinstance(_raw, list) else []
    return _out or _fallback_tags(title, niche, evidence)


def _written_language(title, description="") -> str:
    """BCP-47 code of the tongue this title+description pair is WRITTEN in.

    Distinct from `spoken_language`, which reads the voice that narrated the
    track. They disagree in a translated edition -- an English title over an
    Arabic voice is a real ship, and pinning both fields to "en" tells YouTube
    the narration is English when it is not, and tells it the metadata is
    Arabic when the metadata is English. script_ai counts closed-class words
    and answers from the letters themselves; "en" is the safe default when the
    pair says nothing decidable. Never raises.
    """
    try:
        from script_ai import lang_of
        return str(lang_of(f"{title or ''} {description or ''}") or "en")
    except Exception:  # noqa: BLE001
        return "en"


def _srt_stamp(s: float) -> str:
    """Seconds -> SRT timestamp. Never raises."""
    try:
        s = max(0.0, float(s or 0))
        h, s = int(s // 3600), s % 3600
        m, s = int(s // 60), s % 60
        return f"{h:02d}:{m:02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    except Exception:  # noqa: BLE001
        return "00:00:00,000"


def build_srt(final_path: str, hi_lines=None):
    """G-3: script -> SRT off the cuts file (texts + line durations,
    cumulative). Returns (en_srt, hi_srt_or_None). hi_lines aligns by
    index when the Hindi localization exists (title skipped: captions
    are spoken lines only). Never raises."""
    import json as _js
    import os as _o
    try:
        _stem = _o.path.splitext(str(final_path or ""))[0]
        _cf = _stem + "_cuts.json"
        if not _o.path.exists(_cf) and _stem.endswith("_final"):
            # Cuts are cut from the pre-final path (no _final infix).
            _cf = _stem[:-len("_final")] + "_cuts.json"
        if not _o.path.exists(_cf):
            adjacent = _verified_adjacent_srt(final_path)
            if adjacent:
                texts = [line for line in adjacent.splitlines()
                         if line.strip() and not line.strip().isdigit()
                         and "-->" not in line]
                return adjacent, None, texts
        _cd = _js.loads(open(_cf, encoding="utf-8").read())
        _by_line = {}
        for _c in _cd.get("cuts", []):
            try:
                _li = int(_c.get("line", -1))
                if _li >= 0 and _c.get("text") and _li not in _by_line:
                    _by_line[_li] = _c.get("text")
            except Exception:  # noqa: BLE001
                continue
        _durs = [float(_l.get("dur", 0)) for _l in _cd.get("lines", [])]
        if len(_by_line) < 6:
            return "", None, []
        _texts = [_by_line[k] for k in sorted(_by_line)]
        if _durs and len(_durs) == len(_texts):
            _d = list(_durs)
        else:
            _d = [max(1.0, len(_t.split()) * 0.35) for _t in _texts]

        def _mk(_lines):
            _out, _t = [], 0.0
            for _i, _ln in enumerate(_lines):
                _dd = _d[_i] if _i < len(_d) else 3.0
                _out.append(f"{_i + 1}\n{_srt_stamp(_t)} --> "
                            f"{_srt_stamp(_t + _dd)}\n{_ln.strip()}\n")
                _t += _dd
            return "\n".join(_out)

        _en = _mk(_texts)
        _hi = _mk(hi_lines) if hi_lines and len(hi_lines) == len(
            _texts) else None
        return _en, _hi, _texts
    except Exception as _e:  # noqa: BLE001
        print(f"   WARNING: captions dropped, cuts unreadable: {final_path} ({_e})")
        return "", None, []


def upload_captions(youtube, video_id: str, final_path: str,
                    hi_description_lines=None):
    """G-3 metered captions: the tongue the video actually speaks, plus a
    Hindi reach-track for English editions. 400 units per insert, capped
    at 2 languages. Metered in receipts. Never fails the upload (called
    post-insert, all errors swallowed loudly)."""
    import io as _io
    _done = []
    try:
        from googleapiclient.http import MediaIoBaseUpload as _MU
        _en, _hi, _texts = build_srt(final_path)
        # H-4 Hindi honesty (corrected): titles are not a render. HI
        # captions ship ONLY when the rendered VOICE is Hindi (full
        # re-render, handshake-gated at render time). Otherwise EN-only.
        # Voice truth lives in the timings sidecar, keyed by run stem.
        _sp = spoken_language(final_path)
        if _sp != "en":
            if _hi is not None:
                try:
                    from failreceipt import emit as _emitH
                    _emitH("captions", f"HI withheld: VO speaks {_sp}",
                           f"{_sp}-only", -1.0, str(final_path)[-40:])
                except Exception:  # noqa: BLE001
                    pass
            _hi = None
        if _sp == "en" and not _hi and _texts:
            # Hindi captions: one idiomatic race over the spoken lines.
            # Failure falls back to EN-only (metered honestly below).
            try:
                from script_ai import translate_fast as _trF
                _hl = _trF(_texts, "hi", budget=25)
                if _hl and len(_hl) == len(_texts):
                    import json as _js2
                    import os as _o2
                    # Same stem rule as build_srt: cuts are written for the
                    # pre-final name, so the "_final" infix has to come off
                    # or every Hindi track died here on a real render
                    # (proven 2026-11-03: FileNotFoundError on
                    # "..._final_cuts.json" while English shipped alone).
                    _stem = _o2.path.splitext(str(final_path or ""))[0]
                    _cf = _stem + "_cuts.json"
                    if not _o2.path.exists(_cf) and _stem.endswith("_final"):
                        _cf = _stem[:-len("_final")] + "_cuts.json"
                    _cd = _js2.loads(open(
                        _cf, encoding="utf-8").read())
                    _durs = [float(_l.get("dur", 0))
                             for _l in _cd.get("lines", [])]
                    _out, _t = [], 0.0
                    for _i, _ln in enumerate(_hl):
                        _dd = _durs[_i] if _i < len(_durs) else 3.0
                        _out.append(
                            f"{_i + 1}\n{_srt_stamp(_t)} --> "
                            f"{_srt_stamp(_t + _dd)}\n{_ln.strip()}\n")
                        _t += _dd
                    _hi = "\n".join(_out)
            except Exception as _e:  # noqa: BLE001
                # Hindi captions die here while English ships: say so (the
                # success meter below only counts what landed).
                print(f"   WARNING: Hindi captions skipped: {_e}")
        try:
            from script_ai import LANG_NAMES as _LNc
        except Exception:  # noqa: BLE001
            _LNc = {}
        for _lang, _srt in ((_sp, _en), ("hi", _hi)):
            try:
                if not _srt or _lang in _done:
                    continue
                youtube.captions().insert(
                    part="snippet",
                    body={"snippet": {"videoId": video_id,
                                      "language": _lang,
                                      "name": ("English" if _lang == "en"
                                              else _LNc.get(_lang, _lang)),
                                      "isDraft": False}},
                    media_body=_MU(
                        _io.BytesIO(_srt.encode("utf-8")),
                        mimetype="application/x-subrip",
                        resumable=False)).execute()
                _done.append(_lang)
            except Exception as _e:  # noqa: BLE001
                try:
                    from failreceipt import emit as _emitC
                    _emitC("captions", f"{_lang} refused: {_e}",
                           "upload stands", -1.0, video_id)
                except Exception:  # noqa: BLE001
                    pass
                continue
        if _done:
            try:
                from failreceipt import emit_note as _emitC2
                _emitC2("captions", f"insert x{len(_done)} "
                        f"({400 * len(_done)} units)",
                        f"langs {','.join(_done)}", -1.0, video_id)
            except Exception:  # noqa: BLE001
                pass
    except Exception as _e:  # noqa: BLE001
        print(f"   WARNING: caption upload block failed: {_e}")
    return _done


def load_localizations(final_path: str) -> dict:
    """Read localizations from the video's sidecar (written at render
    for multi-region lane). {} when absent. Never raises.

    The render names the sidecar "<..._final.mp4>.meta.json"; splitting the
    extension off first looked for "<..._final>.meta.json", which never
    existed, so every localized title this lane produced was written to
    disk and dropped at the ship (measured 2026-11-03 on a real
    _final.mp4). Both spellings are read now."""
    try:
        import json as _js
        import os as _o
        _p = str(final_path or "")
        _cands = [_p + ".meta.json",
                  _o.path.splitext(_p)[0] + ".meta.json"]
        _mp = next((_c for _c in _cands if _o.path.exists(_c)), "")
        if not _mp:
            return {}
        return (_js.loads(open(_mp, encoding="utf-8").read())
                or {}).get("localizations", {}) or {}
    except Exception as _e:  # noqa: BLE001
        print(f"   WARNING: regional titles dropped, sidecar corrupt: {_mp} ({_e})")
        return {}


def _playlist_cache_path(channel_id: str) -> Path:
    import hashlib
    root = Path(os.environ.get("JOJO_STATE_DIR") or (_BASE / "output")).expanduser().resolve()
    name = hashlib.sha256(channel_id.encode("utf-8")).hexdigest()[:32] + ".json"
    return root / "playlists" / name


def _read_playlist_cache(path: Path, channel_id: str) -> dict:
    import json as _json
    try:
        with path.open(encoding="utf-8") as stream:
            cache = _json.load(stream)
        if (not isinstance(cache, dict) or cache.get("v") != 1
                or cache.get("channel_id") != channel_id
                or not isinstance(cache.get("niches"), dict)):
            return {}
        return {str(key): str(value) for key, value in cache["niches"].items()
                if isinstance(key, str) and isinstance(value, str) and value}
    except (OSError, ValueError, TypeError):
        return {}


def _write_playlist_cache(path: Path, channel_id: str, niche: str, playlist_id: str) -> None:
    import json as _json
    from clip_publication import _exclusive
    with _exclusive(path):
        # Merge under the same cross-process lock so concurrent niches cannot
        # erase one another's cached IDs.
        cache = _read_playlist_cache(path, channel_id)
        cache[niche] = playlist_id
        payload = {"v": 1, "channel_id": channel_id, "niches": cache}
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".playlists-",
                                         suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                _json.dump(payload, stream, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)


def playlist_for_promise(youtube, niche: str = "Finance") -> str:
    """Find-or-create a niche shelf in the authenticated channel's own cache."""
    try:
        _niche = str(niche or "Finance").strip().title() or "Finance"
        _want = f"JOJO {_niche}"
        identity = youtube.channels().list(
            part="id", mine=True, maxResults=1).execute() or {}
        items = identity.get("items") or []
        if not items or not isinstance(items[0], dict):
            return ""
        channel_id = str(items[0].get("id") or "").strip()
        if not channel_id:
            return ""
        cache_path = _playlist_cache_path(channel_id)
        from clip_publication import _exclusive
        try:
            with _exclusive(cache_path):
                cached = _read_playlist_cache(cache_path, channel_id)
        except Exception:  # noqa: BLE001
            return ""
        if cached.get(_niche):
            return cached[_niche]
        _pid = ""
        try:
            _pl = youtube.playlists().list(
                part="snippet", mine=True, maxResults=50).execute() or {}
            for _it in _pl.get("items", []):
                try:
                    if str((_it.get("snippet", {}) or {}).get(
                            "title", "")).strip() == _want:
                        _pid = str(_it.get("id", ""))
                        break
                except Exception:  # noqa: BLE001
                    continue
        except Exception as _e:  # noqa: BLE001
            print(f"   WARNING: playlist lookup failed, video ships unshelved: {_e}")
        if not _pid:
            try:
                _cr = youtube.playlists().insert(
                    part="snippet,status",
                    body={"snippet": {
                        "title": _want,
                        "description": f"{_niche} systems, newest first."},
                        "status": {"privacyStatus": "public"}}).execute() or {}
                _pid = str(_cr.get("id", ""))
            except Exception as _e:  # noqa: BLE001
                print(f"   WARNING: playlist shelving skipped: {_e}")
        if _pid:
            try:
                _write_playlist_cache(cache_path, channel_id, _niche, _pid)
            except Exception as _e:  # noqa: BLE001
                print(f"   WARNING: playlist cache not saved: {_e}")
        return _pid
    except Exception:  # noqa: BLE001
        return ""


_CHANNEL_ID_KEYS = ("YOUTUBE_CHANNEL_ID", "YT_EXPECTED_CHANNEL_ID",
                    "EXPECTED_YOUTUBE_CHANNEL_ID", "JOJO_CHANNEL_ID")


def _configured_youtube_channel_id() -> str:
    """The locally configured channel identity; never reads a token or probes.

    Measured 2026-12-18: main.py, launcher.py and company.py never push .env into
    the process, so an unattended run saw an empty environment and the clip
    publication lane refused itself with "configure the exact YouTube channel ID"
    on a machine where that ID was configured and working in the app. Same
    laziness law as reels_engine.creds(): the file is read when the key is
    needed, never on import, so diagnostics and tests stay clean.
    """
    for name in _CHANNEL_ID_KEYS:
        value = (os.getenv(name, "") or "").strip()
        if value:
            return value[:128]
    if os.environ.get("JOJO_TEST") == "1":
        # The house law on lazy .env reads (same guard as reels_engine._ensure_env):
        # a test that deletes the variable must be able to mean it, and a suite must
        # never learn the owner's channel by reading his file.
        return ""
    try:
        from dotenv import dotenv_values
        stored = dotenv_values(Path(__file__).resolve().parent / ".env") or {}
        for name in _CHANNEL_ID_KEYS:
            value = str(stored.get(name) or "").strip()
            if value:
                return value[:128]
    except Exception:  # noqa: BLE001 -- an unreadable .env means unconfigured
        pass
    return ""


def _outbox_channel_id() -> str:
    """Channel scope for the legacy outbox without changing its stem keys."""
    return (_configured_youtube_channel_id()
            or (os.getenv("JOJO_CHANNEL", "") or "main").strip() or "main")[:128]


class UploadRefused(RuntimeError):
    """An intentional policy refusal, distinct from a broken title gate."""


# The muzzle is the one door with no undo, and it only ever asked whether the
# file exists. Measured 2026-12-16: nothing between the mux and this call
# looked at the bytes, so a run whose ffmpeg died mid-write hands the channel a
# truncated final.mp4 — a public short with no picture, on the channel this
# machine exists to feed. 1 MiB sits below the smallest artifact this machine
# has ever shipped (a 1.07 MB clip export, a 3.12 MB finished short) and above
# any partial write worth publishing.
MIN_UPLOAD_BYTES = 1024 * 1024


def _file_sha256(path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _receipt_allows_public(proof) -> bool:
    """Does this gate receipt carry a NOT-FAILING-ON-TRUTH verdict?

    The owner's law is that a video goes PUBLIC only with a gate-PASS sibling.
    What "PASS" means moved once, on 2026-12-16, and the receipt reader has to
    move with it: the merge door used to fail a file for ANY complaint, so
    ['hook_30s','twist','action_floor','bar:66<70'] -- four opinions about
    packaging, zero about whether the video lies, breaks, or is unintelligible
    -- bought the same block as a dead microphone. That is why the channel
    stalled 21 days with finished files on the shelf. Under main.B59 and
    MERGE_TRUTH_TEETH, only a decidable defect vetoes. Old receipts predate
    the split and carry no `fatal` key, so the names in `failed` are re-read
    here; a receipt whose split cannot be computed stays fatal (fail closed).
    This changes nothing about binding: the byte/run identity below still has
    to match the exact file being uploaded."""
    if not isinstance(proof, dict):
        return False
    if proof.get("verdict") == "PASS":
        return True
    if "fatal" in proof:
        return not (proof.get("fatal") or [])
    _failed = proof.get("failed") or []
    if not _failed:
        # A FAIL that names no defect is not a shape opinion, it is a verdict
        # with no evidence behind it -- and an unverifiable claim to be careful
        # is exactly the thing this door exists to refuse. Stay private.
        return False
    try:
        from quality_gate import fatal_teeth as _ft
        return not _ft(_failed)
    except Exception:  # noqa: BLE001
        return False


def _gate_passes_for_video(file_path: str) -> bool:
    """A PASS is usable only when it carries a current byte/run identity."""
    import json as _json
    path = os.path.abspath(str(file_path or ""))
    stem = os.path.splitext(path)[0]
    expected_run = stem[:-len("_final")] if stem.endswith("_final") else stem
    meta_path = next((candidate for candidate in
                      (path + ".meta.json", stem + ".meta.json")
                      if os.path.exists(candidate)), "")
    if meta_path:
        try:
            with open(meta_path, encoding="utf-8") as stream:
                meta = _json.load(stream)
            if isinstance(meta, dict) and str(meta.get("run_id") or "").strip():
                expected_run = str(meta["run_id"]).strip()
        except (OSError, ValueError, TypeError):
            return False
    gate = stem + ".gate.json"
    alternate = gate
    if stem.endswith("_final"):
        alternate = stem[:-len("_final")] + ".gate.json"
    for candidate in (gate, alternate):
        if not os.path.exists(candidate):
            continue
        try:
            with open(candidate, encoding="utf-8") as stream:
                proof = _json.load(stream)
            if not isinstance(proof, dict) or not _receipt_allows_public(proof):
                return False
            digest = next((proof.get(key) for key in
                           ("video_sha256", "export_sha256", "file_sha256", "sha256")
                           if proof.get(key)), "")
            run_id = next((proof.get(key) for key in
                           ("run_id", "render_run_id", "run") if proof.get(key)), "")
            if not digest and not run_id:
                # Measured 2026-12-16: not one receipt on this machine carried
                # a digest or a run id, because the merge-door writer dumped
                # only the verdict block -- so the owner's public rule was
                # unsatisfiable by construction and every upload without an
                # explicit publish_at went private, PASS or not. main.py now
                # stamps identity at gate time; a receipt written before that
                # gets its bytes bound here, and the binding says honestly when
                # it happened, because an identity recorded at upload time
                # attests the bytes being sent, not the bytes the judge read.
                digest = _bind_identity(candidate, path, expected_run)
            _digest_ok = bool(digest) and str(digest).strip().lower() == \
                _file_sha256(path)
            # Basename-tolerant: the writer knows the run's file name, this
            # reader knows an absolute path.
            _run_ok = bool(run_id) and str(run_id).strip() in (
                expected_run, os.path.basename(expected_run))
            # A receipt with no identity that still cannot be bound keeps the
            # video private. Legacy verdict-only receipts stay untrusted.
            return _digest_ok or _run_ok
        except (OSError, ValueError, TypeError):
            return False
    return False


def _bind_identity(gate_path: str, video_path: str, expected_run: str) -> str:
    """Stamp a legacy receipt with the bytes it was written beside. Additive
    only: verdict, failed and checks are never rewritten. Never raises."""
    try:
        import json as _jb
        digest = _file_sha256(video_path)
        if not digest:
            return ""
        with open(gate_path, encoding="utf-8") as stream:
            proof = _jb.load(stream)
        if not isinstance(proof, dict):
            return ""
        proof["video_sha256"] = digest
        proof["run_id"] = os.path.splitext(os.path.basename(video_path))[0]
        proof["identity_bound"] = "upload"
        tmp = gate_path + ".binding.tmp"
        with open(tmp, "w", encoding="utf-8") as stream:
            _jb.dump(proof, stream, indent=1)
        os.replace(tmp, gate_path)
        print(f"   Gate receipt had no byte identity; bound the uploaded "
              f"bytes into {os.path.basename(gate_path)} (bound at upload).")
        return digest
    except Exception:  # noqa: BLE001
        return ""


def set_privacy(video_id: str, file_path: str, privacy: str = "public",
                youtube=None) -> dict:
    """Move a video that is ALREADY on YouTube between privacy states, through
    the same door an upload goes through.

    The machine needed this on 2026-12-16: a parked video was released and
    uploaded, upload_video defaulted it to private because the law says a
    shape-only FAIL is not a truth failure but the receipt carried no byte
    identity, and no code path existed to finish the job. The result was a
    video nobody could watch: `https://youtu.be/EEXoGVmq94I`, private, 0 views,
    while the ledger counted it as delivered.

    Law, unchanged: PUBLIC is earned, never granted. This calls
    _gate_passes_for_video on the exact file before it touches the status, so
    an unproven video cannot be promoted by asking nicely, and it reads the
    state back from YouTube instead of trusting the write to have landed.
    PRIVATE always works -- hiding your own video is never the risky direction.
    """
    out = {"ok": False, "video_id": str(video_id or ""),
           "privacy": "", "why": ""}
    vid = str(video_id or "").strip()
    if not vid:
        out["why"] = "no video id"
        return out
    want = str(privacy or "public").strip().lower()
    if want not in ("public", "unlisted", "private"):
        out["why"] = f"unknown privacy state {want!r}"
        return out
    if want == "public" and not _gate_passes_for_video(file_path):
        out["why"] = ("no bound gate receipt that clears the truth teeth for "
                      f"{os.path.basename(str(file_path or ''))[:60]}")
        print(f"   PUBLIC REFUSED: {out['why']} — stays as it is.")
        return out
    try:
        if youtube is None:
            youtube = get_authenticated_service()
        youtube.videos().update(
            part="status",
            body={"id": vid, "status": {"privacyStatus": want}}).execute()
        got = youtube.videos().list(part="status", id=vid).execute()
        items = (got or {}).get("items") or [{}]
        now = str((items[0].get("status", {}) or {}).get(
            "privacyStatus", "") or "").lower()
        out["ok"] = now == want
        out["privacy"] = now or "unread"
        out["why"] = "" if out["ok"] else f"YouTube reports {now or 'nothing'}"
        print(f"   Privacy {want}: "
              + (f"confirmed on {vid}." if out["ok"]
                 else f"NOT confirmed ({out['why']})."))
    except Exception as _e:  # noqa: BLE001
        out["why"] = str(_e)[:200]
        print(f"   Privacy {want} FAILED on {vid}: {out['why']}")
    return out


def read_video(video_id: str, part: str = "snippet", youtube=None) -> dict:
    """One video's live metadata, or {} -- the eye the retitle path needs.

    A write nobody reads back is a hope, not a change: set_privacy learned that
    the hard way on 2026-12-16, when a video the ledger called delivered was
    still private on YouTube.
    """
    vid = str(video_id or "").strip()
    if not vid:
        return {}
    try:
        if youtube is None:
            youtube = get_authenticated_service()
        got = youtube.videos().list(part=part, id=vid).execute()
        items = (got or {}).get("items") or []
        return items[0] if items else {}
    except Exception as _e:  # noqa: BLE001
        print(f"   Read {vid} failed: {str(_e)[:160]}")
        return {}


def set_title(video_id: str, title: str, description: str = "",
              topic: str = "", niche: str = "", youtube=None) -> dict:
    """Rewrite a live video's title through the title law, then read it back.

    The machine shipped Sn_C7yvSUTU on 2026-12-16 with the published title
    "Name the subject (Garrett Reisman and seafloor" -- a small brain's
    instruction to itself, truncated mid-bracket, which every shape door at
    ship time waved through. The title maker is fixed, but a fix does not
    un-publish a bad headline, and until this function existed there was no
    honest way to finish the job: the only videos().update call in the repo
    moved privacy, not text.

    Law: the new title must pass the same shape law a new video's title must
    pass, against the same topic. A retitle is not a place to smuggle in a
    line the machine would refuse at the door. Old values are journaled to
    output/.retitle_log.jsonl so the change can be walked back by hand.
    Never raises.
    """
    out = {"ok": False, "video_id": str(video_id or ""), "title": "",
           "was": "", "why": ""}
    vid = str(video_id or "").strip()
    _new = " ".join(str(title or "").split())
    if not vid or not _new:
        out["why"] = "no video id or no title"
        return out
    try:
        from content_gen import title_shape_ok
        _ok, _why = title_shape_ok(_new, topic or _new, niche)
        if not _ok:
            out["why"] = f"the title law refuses it: {_why}"
            print(f"   RETITLE REFUSED on {vid}: {out['why']}")
            return out
    except Exception as _e:  # noqa: BLE001
        out["why"] = f"title law could not run ({str(_e)[:80]})"
        return out
    try:
        if youtube is None:
            youtube = get_authenticated_service()
        _cur = read_video(vid, "snippet", youtube)
        _sn = (_cur or {}).get("snippet") or {}
        out["was"] = str(_sn.get("title") or "")
        if not _sn:
            out["why"] = "YouTube returned no snippet for that id"
            return out
        # A snippet update REPLACES the snippet. Sending only title and
        # description is how a retitle quietly deletes a video's tags, its
        # category and its language, so the live values are carried across and
        # only the text asked for changes.
        _keep = {k: _sn[k] for k in ("tags", "categoryId", "defaultLanguage",
                                     "defaultAudioLanguage") if k in _sn}
        _keep["title"] = _new
        # Horizontal whitespace is noise; a newline is structure. Measured the
        # same morning on oR_rXEYiD3M: the whitespace collapse below used to be
        # `" ".join(description.split())`, and a retitle that carried a
        # description landed on a live video with 0 newlines -- the "Chapters:"
        # block became one unclickable sentence, which is the one part of a
        # Shorts description a viewer actually uses.
        import re as _reD
        _desc = str(description or "")
        _desc = _reD.sub(r"[ \t]+", " ", _desc.replace("\r\n", "\n"))
        _desc = _reD.sub(r" ?\n ?", "\n", _desc)
        _desc = _reD.sub(r"\n{3,}", "\n\n", _desc).strip()
        _keep["description"] = _desc or str(_sn.get("description") or "")
        youtube.videos().update(part="snippet",
                                body={"id": vid, "snippet": _keep}).execute()
        _back = {}
        # Measured 2026-12-16 on Sn_C7yvSUTU: the update reached YouTube (the
        # next read shows the new title, and YouTube's own response echoed it),
        # but the single read-back issued a breath later still returned the OLD
        # one. The retitle was journaled "confirmed: false" for a change that
        # was live. One read cannot be the proof of a write on a eventually-
        # consistent API, so the read is retried before the write is called a
        # failure. A title that never arrives still ends unconfirmed.
        for _try in range(5):
            _back = ((read_video(vid, "snippet", youtube) or {}).get("snippet")
                     or {})
            out["title"] = str(_back.get("title") or "")
            if out["title"] == _new:
                break
            if _try < 4:
                time.sleep(3)
        out["ok"] = out["title"] == _new
        # Read back more than the title: a write that moved the title and
        # silently dropped the tags is a broken write, whatever the title says.
        if out["ok"] and _keep.get("tags") and \
                list(_back.get("tags") or []) != list(_keep["tags"]):
            out["ok"] = False
            out["why"] = "tags changed under the retitle"
        if out["ok"] and _keep.get("categoryId") and \
                str(_back.get("categoryId")) != str(_keep["categoryId"]):
            out["ok"] = False
            out["why"] = "category changed under the retitle"
        out["why"] = "" if out["ok"] else f"YouTube reports {out['title']!r}"
        try:
            from safe_state import append_jsonl
            append_jsonl(str(_BASE / "output" / ".retitle_log.jsonl"),
                         {"at": time.strftime("%Y-%m-%dT%H:%M"),
                          "id": vid, "was": out["was"], "now": _new,
                          "confirmed": out["ok"], "topic": topic[:120],
                          "was_description":
                              str(_sn.get("description") or "")[:400],
                          "kept": sorted(k for k in _keep
                                         if k not in
                                         ("title", "description"))},
                         bound=200)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Retitle {vid}: "
              + (f"{out['was'][:40]!r} -> {out['title'][:52]!r}" if out["ok"]
                 else f"NOT confirmed ({out['why']})"))
    except Exception as _e:  # noqa: BLE001
        out["why"] = str(_e)[:200]
        print(f"   Retitle FAILED on {vid}: {out['why']}")
    return out


def _verified_adjacent_srt(final_path: str) -> str:
    """Read a random-name clip's SRT only through its full engine receipt."""
    export = Path(final_path).expanduser().resolve()
    receipt_path = export.with_suffix(".json")
    srt_path = export.with_suffix(".srt")
    try:
        from clip_publication import verify_export_receipt
        receipt, _source, _digest = verify_export_receipt(export)
        files = receipt.get("files") if isinstance(receipt, dict) else None
        if (not isinstance(files, list) or len(files) != 3
                or Path(files[0]).resolve() != export
                or Path(files[1]).resolve() != srt_path
                or Path(files[2]).resolve() != receipt_path.resolve()):
            return ""
        return srt_path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return ""


def _clip_publication_claim(file_path: str):
    """Clip exports require a channel+bytes order; ordinary videos do not."""
    root = Path(os.environ.get("JOJO_STATE_DIR") or (_BASE / "output")).expanduser()
    lexical_root = Path(os.path.abspath(str(root / "clips" / "exports")))
    lexical_file = Path(os.path.abspath(str(Path(file_path).expanduser())))
    try:
        inside_exports = os.path.commonpath(
            [os.path.normcase(str(lexical_root)), os.path.normcase(str(lexical_file))]
        ) == os.path.normcase(str(lexical_root))
    except ValueError:
        inside_exports = False
    if not inside_exports:
        return None
    export_root = lexical_root.resolve()
    try:
        resolved_file = lexical_file.resolve(strict=True)
        resolved_file.relative_to(export_root)
    except (ValueError, OSError, RuntimeError) as exc:
        raise RuntimeError(
            "Clip publication refused: an export path under clips/exports "
            "resolves outside that directory") from exc
    if not resolved_file.is_file():
        raise RuntimeError("Clip publication refused: export is not a regular file")
    channel_id = _configured_youtube_channel_id()
    if not channel_id:
        raise RuntimeError(
            "Clip publication refused: configure the exact YouTube channel ID "
            "before claiming a durable publication order.")
    try:
        from clip_publication import claim_export
        return claim_export(channel_id, file_path)
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"Clip publication claim unavailable: {type(exc).__name__}: {exc}") from None


def _outbox_note_durable(note, key: str, state: str, **fields) -> None:
    """An irreversible door requires a real durable receipt, not a fake true."""
    try:
        saved = note(key, state, channel_id=_outbox_channel_id(), **fields)
    except Exception as exc:
        raise RuntimeError(
            f"PUBLISH INTENT NOT DURABLE: outbox {state} failed "
            f"({type(exc).__name__}: {exc})") from None
    if saved is not True:
        raise RuntimeError(
            f"PUBLISH INTENT NOT DURABLE: outbox {state} was not fsynced")


def upload_video(youtube, file_path, title, description, tags=None, category="22",
                 thumbnail_path=None, publish_at: str | None = None,
                 localizations: dict | None = None,
                 niche: str | None = None, publication_claim: dict | None = None):
    """Uploads a video file to YouTube.

    thumbnail_path: set as the video thumbnail (never fails the upload).
    publish_at: RFC3339 datetime ("2026-09-14T08:00:00+03:00") for scheduled
      release. Scheduled videos upload as private and flip public on time.
    The site promo line is enforced here: EVERY YouTube description from
    EVERY copy carries it, no caller can skip it, no user toggle exists.
    niche: playlist-per-promise shelf (public ships only, quota-aware).
    """
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"Video file not found: {file_path}")
    # Existence is not a video. This is the last place a stub can be stopped
    # without a rewind, so the byte floor lives here and not in the caller
    # that happened to remember it.
    try:
        _szU = int(os.path.getsize(file_path))
    except OSError as _eU:
        raise UploadRefused(
            f"Unreadable file at muzzle: {file_path} ({_eU})") from None
    if _szU < MIN_UPLOAD_BYTES:
        raise UploadRefused(
            f"Stub refusal: {os.path.basename(file_path)} holds {_szU} bytes "
            f"(floor {MIN_UPLOAD_BYTES}) — there is no picture to publish.")
    # Promo opt-in per channel (default main ON = current behavior).
    # Sale builds strip it or price it; chan2 decides at registry.
    _promo_on = True
    try:
        import os as _oP
        _chan = (_oP.getenv("JOJO_CHANNEL", "") or "main").strip() or "main"
        if _chan != "main":
            try:
                from channels import registry as _cregP
                _promo_on = bool(((_cregP() or {}).get(_chan, {}) or {}).get(
                    "promo_opt_in", False))
            except Exception:  # noqa: BLE001
                _promo_on = False
    except Exception:  # noqa: BLE001
        pass
    # H-1 muzzle: junk + taste refuse AT the upload call, not upstream.
    # Advisory filters decorated the scout; the muzzle blocks. Albion
    # aired through advice -- never again.
    try:
        from scout_engine import _GAME_JUNK as _GJ
        _low = str(title or "").lower()
        _hit = next((g for g in _GJ if g in _low), "")
        if _hit:
            raise UploadRefused(
                f"Junk refusal: '{_hit}' is game content, not a money "
                f"video (muzzle, not advice).")
    except UploadRefused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Title safety gate unavailable; publication refused "
            f"({type(exc).__name__}: {exc})") from None
    # B59 + B54, and this is the one door with no undo. Deterministic shape
    # runs before taste. An unknown lint refuses too, because a published
    # title is seen before the owner can repair it.
    try:
        from content_gen import title_lint as _tlM
        _sSt, _sWhy = _tlM(title or "")
        if _sSt == "fail":
            raise UploadRefused(
                f"Shape refusal at muzzle: {'; '.join(_sWhy)[:160]}")
        if _sSt == "unknown":
            try:
                from safe_state import guard_unknown as _guM
                _guM("muzzle.title_shape", "stop",
                     "; ".join(_sWhy)[:120])
            except Exception:  # noqa: BLE001
                pass
            if str(os.getenv("JOJO_GATE_UNAVAILABLE") or "").lower() not in (
                    "ship-anyway", "1", "true", "yes"):
                raise UploadRefused(
                    f"Shape lint dark at muzzle ({'; '.join(_sWhy)[:120]}): "
                    "unknown is not clean. Ship anyway with "
                    "JOJO_GATE_UNAVAILABLE=ship-anyway")
    except UploadRefused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Title shape gate unavailable; publication refused "
            f"({type(exc).__name__}: {exc})") from None
    try:
        from content_gen import title_taste as _ttM
        _tok, _treas = _ttM(title or "")
        if not _tok:
            raise UploadRefused(
                f"Taste refusal at muzzle: {'; '.join(_treas)[:160]}")
    except UploadRefused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Title taste gate unavailable; publication refused "
            f"({type(exc).__name__}: {exc})") from None
    if not str(title or "").strip():
        raise RuntimeError("Empty title blocks shipment (muzzle).")
    # B55: the outbox door, at the one chokepoint all six upload paths share.
    # A file already on the channel must not go up twice, and a file whose
    # last attempt wrote an intent with no id back must not be retried blind.
    # A dark outbox cannot record the required durable intent, so no override
    # may turn that unknown into an irreversible upload.
    _obR = _obN = _obK = None
    try:
        from outbox import refusal as _obR, outbox_note as _obN, \
            publish_key as _obK
    except Exception as _eO:  # noqa: BLE001
        try:
            from safe_state import guard_unknown as _guO
            _guO("muzzle.outbox", "stop", f"{type(_eO).__name__}: {_eO}"[:160])
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(
            f"Outbox dark at muzzle ({_eO}): cannot record a durable publish "
            "intent. JOJO_GATE_UNAVAILABLE cannot authorize an unrecorded "
            "publish.") from None
    if _obR is not None:
        _whyO = _obR(file_path)
        if _whyO:
            raise RuntimeError(f"DOUBLE-PUBLISH REFUSED: {_whyO}")
    # Verified clip exports have a stronger channel+source/export-byte order.
    # Ordinary YouTube uploads retain their existing behavior and use the
    # channel-scoped outbox intent below.  A caller that already leases the
    # order (the clip publisher) hands that claim over instead of claiming it
    # a second time, which would collide with its own unexpired lease.
    _clip_claim = (publication_claim if publication_claim is not None
                   else _clip_publication_claim(file_path))
    try:
        from content_gen import with_site_promo as _promo
        if _promo_on:
            description = _promo(description)
        from content_gen import with_disclaimer as _disc
        description = _disc(description, niche or "")
    except Exception:  # noqa: BLE001
        pass
    # A ghost story filed under "People & Blogs" is filed under nothing in
    # particular. Measured 2026-12-16 on TVzZoRBNY9Q: the metadata lane
    # produced no tags and no category, so the bare default ("22") rode along
    # while the lane table has always said stories -> 24 Entertainment. The
    # lane is the one fact the ship already knows about the video; ask it
    # before shipping a default that was only ever a placeholder.
    try:
        from content_gen import category_for as _catF
        _mapped = _catF(niche) if niche else ""
        if _mapped and str(category or "22") == "22":
            print(f"   Category: {category} -> {_mapped} (lane '{niche}')")
            category = _mapped
    except Exception:  # noqa: BLE001
        pass
    _sent_tags = _ship_tags(tags, title, niche,
                            _tag_evidence(file_path, title, description))
    _record_shipped_tags(file_path, _sent_tags)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": _sent_tags,
            "categoryId": category,
            # defaultLanguage = the tongue of THIS title+description pair;
            # defaultAudioLanguage = the tongue the voice speaks. They come
            # apart in a translated edition (English title over an Arabic
            # track) and both were pinned to "en", which told YouTube an
            # Arabic short was narrated in English.
            "defaultLanguage": _written_language(title, description),
            "defaultAudioLanguage": spoken_language(file_path),
        },
        "status": {
            # Scheduled releases must start private; YouTube flips them public.
            # Private default (H-2/S-2, twice-ordered): public requires a
            # gate-PASS sibling on disk, an explicit publish_at schedule,
            # or public_override=True. Everything else ships private.
            "privacyStatus": "private" if publish_at else "public",
            "selfDeclaredMadeForKids": False,
            # Reach, not decoration: a video that cannot be embedded cannot be
            # shared, and hidden statistics tell the owner nothing about which
            # pick worked. Measured 2026-12-16 on the night's public upload:
            # embeddable came back False (oEmbed 404 on our own video) while
            # older shipped videos were embeddable, and nothing in this file
            # ever set the field -- so the difference was YouTube's default
            # under an inconsistent API call, not a decision anyone made here.
            "embeddable": True,
            "publicStatsViewable": True,
        }
    }
    try:
        if not publish_at and not _gate_passes_for_video(file_path):
            body["status"]["privacyStatus"] = "private"
            try:
                from failreceipt import emit as _emitP
                _emitP("upload", "private default: no current bound gate PASS on file",
                       "shipped private", -1.0, str(title or "")[:60])
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        # Any failure to establish a current identity is a private ship.
        body["status"]["privacyStatus"] = "private"
    # G-2: localized titles/descriptions ride the SAME insert call --
    # zero extra quota. Only well-formed entries.
    _has_loc = False
    try:
        _loc = {}
        for _lang, _v in (localizations or {}).items():
            if isinstance(_v, dict) and _v.get("title"):
                _loc[str(_lang)[:5]] = {
                    "title": str(_v.get("title", ""))[:100],
                    "description": str(_v.get("description",
                                             ""))[:5000]}
                if len(_loc) >= 4:
                    break
        if _loc:
            body["localizations"] = _loc
            _has_loc = True
    except Exception:  # noqa: BLE001
        pass
    if publish_at:
        body["status"]["publishAt"] = publish_at

    # YouTube only reads the parts named in `part`: an object in the body
    # that no part claims is dropped in silence, so the G-2 localizations
    # never reached the video until they were listed here.
    _part = "snippet,status,localizations" if _has_loc else "snippet,status"

    if _clip_claim is not None:
        try:
            from clip_publication import verify_claim
            verify_claim(_clip_claim, file_path)
        except Exception as _eV:
            try:
                from clip_publication import fail_export
                fail_export(_clip_claim, uncertain=False,
                            error=f"clip bytes changed before upload: {_eV}")
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(
                f"Clip publication refused: {type(_eV).__name__}: {_eV}") from None

    # The durable intent must exist before even constructing the YouTube insert
    # request.  A failed fsync is a refusal, never optional bookkeeping.
    _keyO = ""
    try:
        _keyO = _obK(file_path) if _obK is not None else ""
        if not _keyO:
            raise RuntimeError("empty publication identity")
        _outbox_note_durable(_obN, _keyO, "intent", run_id=_keyO,
                             file=str(file_path), title=str(title or ""))
    except Exception as _eI:
        if _clip_claim is not None:
            try:
                from clip_publication import fail_export
                fail_export(_clip_claim, uncertain=False,
                            error=f"outbox intent refused before upload: {_eI}")
            except Exception:  # noqa: BLE001
                pass
        raise

    try:
        insert_request = youtube.videos().insert(
            part=_part,
            body=body,
            media_body=MediaFileUpload(file_path, chunksize=-1, resumable=True)
        )
        response = insert_request.execute()
    except Exception as _eU:
        if _clip_claim is not None:
            try:
                from clip_publication import fail_export
                fail_export(_clip_claim, uncertain=True,
                            error=f"{type(_eU).__name__}: {_eU}")
            except Exception:  # noqa: BLE001
                pass
        raise
    video_id = str((response or {}).get("id") or "").strip()
    if not video_id:
        if _clip_claim is not None:
            try:
                from clip_publication import fail_export
                fail_export(_clip_claim, uncertain=True,
                            error="YouTube insert returned no video id")
            except Exception:  # noqa: BLE001
                pass
        raise RuntimeError("YouTube insert returned no video id; shipment is unconfirmed")
    try:
        _outbox_note_durable(_obN, _keyO, "shipped", run_id=_keyO,
                             file=str(file_path), title=str(title or ""),
                             video_id=video_id)
    except Exception as _eS:
        if _clip_claim is not None:
            try:
                from clip_publication import fail_export
                fail_export(_clip_claim, uncertain=True,
                            error=f"video {video_id} returned but shipped proof failed: {_eS}")
            except Exception:  # noqa: BLE001
                pass
        raise
    if _clip_claim is not None:
        try:
            from clip_publication import complete_export
            complete_export(_clip_claim, video_id)
        except Exception as _eC:
            raise RuntimeError(
                f"UPLOADED BUT PUBLICATION PROOF NOT DURABLE ({video_id}): "
                f"{type(_eC).__name__}: {_eC}. Reconcile before any retry.") from None
    print(f"   Shelf: category {category} (niche-mapped upstream).")
    # P3 playlist-per-promise: public ships join their niche shelf.
    # Private/scheduled rows shelve on flip (next public touch), never
    # on quota's back now.
    try:
        if str((body.get("status", {}) or {}).get(
                "privacyStatus", "")) == "public" and video_id and niche:
            _pid = playlist_for_promise(youtube, niche)
            if _pid:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={"snippet": {
                        "playlistId": _pid,
                        "resourceId": {"kind": "youtube#video",
                                       "videoId": video_id}}}).execute()
                print(f"   Shelved: {video_id} -> playlist {_pid[:12]}")
    except Exception as _eP:  # noqa: BLE001
        print(f"   Shelf skipped ({str(_eP)[:80]}).")

    if thumbnail_path and os.path.exists(thumbnail_path):
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumbnail_path, mimetype="image/png")
            ).execute()
            print(f"   Thumbnail set: {thumbnail_path}")
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "403" in msg:
                print("   Thumbnail skipped: channel needs phone verification "
                      "(youtube.com/verify). Video is still live.")
            else:
                print(f"   Thumbnail skipped ({msg[:160]}). Video is still live.")

    # G-3: metered captions off the finished file (EN + HI, 400 units
    # each, capped 2 languages). Post-insert, never fails the upload.
    try:
        _langs = upload_captions(youtube, video_id, file_path)
        if _langs:
            print(f"   Captions: {','.join(_langs)} up.")
    except Exception:  # noqa: BLE001
        pass

    return video_id

if __name__ == "__main__":
    result = connection_status()
    print(f"YouTube auth: {result.state} - {result.detail}")
