"""Offline regression tests for real Instagram/YouTube connection semantics.

Every vendor interaction is injected. A socket guard makes an accidental live
call fail the test; token/state files live only in TemporaryDirectory.
"""
import ast
import datetime
import json
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    import pytest
except ImportError:  # pragma: no cover - a buyer's machine, not this one
    # Everything below needs pytest's fixture and parametrize machinery. Say
    # plainly that none of it ran: exit 3 is the runner's SKIP-live code, and a
    # machine without pytest gets a named skip instead of a crash.
    print("SKIP-live: connection checks need pytest, which is not installed "
          "on this machine (pip install pytest) -- none of the checks in this "
          "file ran")
    sys.exit(3)
import requests

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SECRET = "DO_NOT_ECHO_THIS_SECRET"
# Meta sells Instagram publishing through two products and the token shape says
# which: the Instagram-login one issues IGAA..., the Facebook/Instagram-login one
# EAAP.... reels_engine reads the prefix to choose its Graph host and its scope
# names, so a fixture that means "an Instagram token" has to look like one. The
# leak sentinel rides inside both shapes, so the redaction checks still bite.
IG_SECRET = "IGAA" + SECRET
FB_SECRET = "EAAP" + SECRET


def _blocked(*args, **kwargs):
    raise AssertionError("live network is forbidden in connection tests")


# Guard module imports too, not only test function bodies.
with patch.object(socket, "create_connection", _blocked), \
        patch.object(socket.socket, "connect", _blocked), \
        patch.object(requests.sessions.Session, "request", _blocked):
    import connection_checks as cc
    import health
    import reels_engine as reels
    with patch.dict(os.environ, {"JOJO_CHANNEL": ""}):
        import upload_engine as youtube


@pytest.fixture(autouse=True)
def no_live_network(monkeypatch):
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(requests.sessions.Session, "request", _blocked)


class VendorError(Exception):
    def __init__(self, status, retry=None):
        super().__init__(f"vendor echoed {SECRET}")
        self.status_code = status
        self.headers = {"Retry-After": str(retry)} if retry is not None else {}


class Response:
    def __init__(self, data=None, status=200):
        self.data = data or {}
        self.status_code = status
        self.headers = {}

    def json(self):
        return self.data


class FakeService:
    def __init__(self, response=None, error=None):
        self.response = response or {"items": [{"id": "UC123", "snippet": {
            "title": "Verified Channel"}}]}
        self.error = error
        self.calls = []

    def channels(self):
        outer = self

        class Channels:
            def list(self, **kwargs):
                outer.calls.append(kwargs)

                class Request:
                    def execute(self):
                        if outer.error:
                            raise outer.error
                        return outer.response
                return Request()
        return Channels()


def creds(scopes=None, expired=False):
    return SimpleNamespace(valid=not expired, expired=expired,
                           refresh_token="refresh" if expired else None,
                           scopes=list(scopes or youtube.SCOPES))


@pytest.fixture
def yt_files(tmp_path, monkeypatch):
    secrets = tmp_path / "client_secrets.json"
    token = tmp_path / "token.json"
    secrets.write_text("{}", encoding="utf-8")
    token.write_text(json.dumps({"scopes": youtube.SCOPES}), encoding="utf-8")
    monkeypatch.setattr(youtube, "CLIENT_SECRETS_FILE", str(secrets))
    monkeypatch.setattr(youtube, "TOKEN_FILE", str(token))
    for name in ("YOUTUBE_CHANNEL_ID", "YT_EXPECTED_CHANNEL_ID",
                 "EXPECTED_YOUTUBE_CHANNEL_ID", "JOJO_CHANNEL_ID"):
        monkeypatch.delenv(name, raising=False)
    return token


def test_youtube_success_requires_vendor_response_and_exact_query(yt_files):
    service = FakeService()
    result = youtube.connection_status(service=service, credentials=creds(),
                                       generation=7)
    assert result.ok and result.state == "connected"
    assert result.identity["id"] == "UC123"
    assert result.generation == 7 and result.checked_at
    assert service.calls == [{"part": "id,snippet", "mine": True, "maxResults": 1}]


@pytest.mark.parametrize("status,state,category", [
    (401, "login-needed", "revoked"),
    (403, "insufficient-scope", "forbidden"),
    (429, "quota-exceeded", "quota"),
    (500, "unavailable", "server"),
    (503, "unavailable", "server"),
])
def test_youtube_http_failures_never_claim_success(yt_files, status, state, category):
    result = youtube.connection_status(service=FakeService(error=VendorError(status, 9)),
                                       credentials=creds())
    assert result.state == state and result.http_category == category
    assert result.http_status == status and not result.ok
    assert SECRET not in json.dumps(result.to_dict())
    if status == 429:
        assert result.retry_after == 9


@pytest.mark.parametrize("error,category", [
    (socket.gaierror("DNS echoed " + SECRET), "dns"),
    (requests.Timeout("timeout echoed " + SECRET), "timeout"),
    (requests.ConnectionError("connection echoed " + SECRET), "network"),
])
def test_youtube_network_categories_are_sanitized(yt_files, error, category):
    result = youtube.connection_status(service=FakeService(error=error), credentials=creds())
    assert result.http_category == category and result.state == "unavailable"
    assert SECRET not in json.dumps(result.to_dict())


def test_youtube_identity_mismatch_and_missing_upload_capability(yt_files, monkeypatch):
    monkeypatch.setenv("YOUTUBE_CHANNEL_ID", "UC_OTHER")
    mismatch = youtube.connection_status(service=FakeService(), credentials=creds())
    assert mismatch.state == "identity-mismatch" and not mismatch.ok
    monkeypatch.delenv("YOUTUBE_CHANNEL_ID")
    identity_only = youtube.connection_status(
        service=FakeService(), credentials=creds(["https://www.googleapis.com/auth/youtube.readonly"]))
    assert identity_only.state == "identity-only"
    assert identity_only.capability == "upload-unavailable"
    assert identity_only.missing_scopes


def test_youtube_refresh_failure_is_not_expired_and_success_is_probed(yt_files, monkeypatch):
    saved = creds(expired=True)
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        lambda *args: saved)
    monkeypatch.setattr(youtube, "_refresh_request", lambda deadline: (object(), 10))

    def fail(request):
        raise VendorError(401)
    saved.refresh = fail
    failed = youtube.connection_status()
    assert failed.state == "login-needed" and failed.http_category == "revoked"
    assert failed.http_status == 401 and SECRET not in json.dumps(failed.to_dict())

    def refresh_ok(request):
        saved.valid, saved.expired = True, False
    saved.refresh = refresh_ok
    service = FakeService()
    with patch.object(youtube, "_save_credentials") as save:
        refreshed = youtube.connection_status(service=service)
    assert refreshed.ok and refreshed.refreshed and service.calls
    save.assert_called_once()


def test_youtube_empty_insert_response_leaves_intent_not_shipped(tmp_path, monkeypatch):
    video = tmp_path / "empty-response.mp4"
    video.write_bytes(b"not a real upload")
    states = []

    class EmptyInsertService:
        def __init__(self):
            self.inserts = 0

        def videos(self):
            return self

        def insert(self, **kwargs):
            self.inserts += 1
            return SimpleNamespace(execute=lambda: {})

    service = EmptyInsertService()
    modules = {
        "content_gen": SimpleNamespace(
            title_taste=lambda title: (True, []),
            title_lint=lambda title: ("pass", []),
            with_site_promo=lambda text: text,
            with_disclaimer=lambda text, *a: text),
        "outbox": SimpleNamespace(
            refusal=lambda path: "",
            publish_key=lambda path: Path(path).stem,
            outbox_note=lambda key, state, **kw:
                states.append((key, state, kw)) or True),
        "failreceipt": SimpleNamespace(emit=lambda *a, **kw: None),
    }
    monkeypatch.setattr(youtube, "upload_captions", lambda *a: [])
    # The byte floor at the muzzle (upload_engine.MIN_UPLOAD_BYTES) is the
    # subject of test_stub_door.py; here it would stop the call before the
    # empty API response it exists to test. The file stays a stub on purpose.
    monkeypatch.setattr(youtube, "MIN_UPLOAD_BYTES", 1)
    with patch.dict(sys.modules, modules):
        with pytest.raises(RuntimeError, match="no video id"):
            youtube.upload_video(service, str(video), "A useful verified title",
                                 "description", [])
    assert service.inserts == 1
    assert [state for _key, state, _kw in states] == ["intent"]


def test_youtube_passive_probe_never_launches_oauth(yt_files):
    with patch.object(youtube.google_auth_oauthlib.flow.InstalledAppFlow,
                      "run_local_server", side_effect=AssertionError("OAuth launched")):
        result = youtube.connection_status(service=FakeService(), credentials=creds())
    assert result.ok


def test_youtube_missing_setup_is_passive_until_connect(yt_files):
    Path(youtube.CLIENT_SECRETS_FILE).unlink()
    with patch.object(youtube, "open_youtube_setup") as setup:
        result = youtube.connection_status()
    assert result.state == "misconfigured" and not result.ok
    setup.assert_not_called()


def test_youtube_connect_forces_fresh_consent_instead_of_reusing_saved_login(
        yt_files, monkeypatch):
    saved = creds()
    granted = creds()
    flow = Mock()
    flow.run_local_server.return_value = granted
    loader = Mock(return_value=saved)
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file", loader)
    with patch.object(youtube.google_auth_oauthlib.flow.InstalledAppFlow,
                      "from_client_secrets_file", return_value=flow) as factory, \
            patch.object(youtube, "_save_credentials", return_value=True) as save:
        assert youtube.get_credentials(force_browser=True, timeout=1) is granted
    loader.assert_not_called()
    factory.assert_called_once_with(youtube.CLIENT_SECRETS_FILE, youtube.SCOPES)
    flow.run_local_server.assert_called_once()
    assert flow.run_local_server.call_args.kwargs["port"] == 0
    save.assert_called_once_with(granted, expected_generation=youtube._token_generation())


def test_youtube_background_auth_still_reuses_valid_saved_login(yt_files, monkeypatch):
    saved = creds()
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        lambda *args: saved)
    monkeypatch.setattr(youtube, "_has_scopes", lambda *_args: True)
    with patch.object(youtube.google_auth_oauthlib.flow.InstalledAppFlow,
                      "run_local_server", side_effect=AssertionError("OAuth launched")):
        assert youtube.get_credentials(timeout=1) is saved


def test_youtube_connect_without_client_opens_official_setup(yt_files):
    Path(youtube.CLIENT_SECRETS_FILE).unlink()
    with patch.object(youtube, "open_youtube_setup",
                      return_value=youtube.YOUTUBE_SETUP_OPENED) as setup:
        with pytest.raises(youtube.YouTubeSetupRequired) as caught:
            youtube.get_credentials(force_browser=True, timeout=1)
    assert caught.value.detail == youtube.YOUTUBE_SETUP_OPENED
    setup.assert_called_once_with()


def test_youtube_setup_exception_never_echos_untrusted_detail():
    error = youtube.YouTubeSetupRequired(SECRET)
    assert error.detail == youtube.YOUTUBE_SETUP_MANUAL
    assert SECRET not in str(error)


def test_youtube_setup_fallback_names_only_the_official_console():
    with patch("webbrowser.open", return_value=False) as browser:
        detail = youtube.open_youtube_setup()
    browser.assert_called_once_with(youtube.YOUTUBE_SETUP_URL, new=2)
    assert youtube.YOUTUBE_SETUP_URL in detail and "OAuth Desktop client" in detail


def test_youtube_refresh_error_revocation_reason_is_categorized(yt_files, monkeypatch):
    from google.auth.exceptions import RefreshError
    saved = creds(expired=True)
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        lambda *args: saved)
    monkeypatch.setattr(youtube, "_refresh_request", lambda deadline: (object(), 10))

    def fail(request):
        raise RefreshError(f"invalid_grant: request echoed {SECRET}")
    saved.refresh = fail
    result = youtube.connection_status()
    assert result.state == "login-needed" and result.http_category == "revoked"
    assert SECRET not in json.dumps(result.to_dict())


@pytest.mark.parametrize("error,state,category,status", [
    (socket.gaierror("refresh DNS echoed " + SECRET), "unavailable", "dns", None),
    (requests.Timeout("refresh timeout echoed " + SECRET), "unavailable", "timeout", None),
    (VendorError(429, 12), "quota-exceeded", "quota", 429),
    (VendorError(503), "unavailable", "server", 503),
])
def test_youtube_refresh_failures_keep_distinct_categories(
        yt_files, monkeypatch, error, state, category, status):
    saved = creds(expired=True)
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        lambda *args: saved)
    monkeypatch.setattr(youtube, "_refresh_request", lambda deadline: (object(), 10))

    def fail(request):
        raise error
    saved.refresh = fail
    result = youtube.connection_status()
    assert result.state == state and result.http_category == category
    assert result.http_status == status and not result.ok
    assert SECRET not in json.dumps(result.to_dict())
    if status == 429:
        assert result.retry_after == 12


def test_youtube_oauth_has_overall_deadline_with_injected_flow(yt_files):
    yt_files.unlink()
    release = threading.Event()

    class HangingFlow:
        def run_local_server(self, **kwargs):
            assert kwargs["port"] == 0 and kwargs["timeout_seconds"] > 0
            release.wait(2)
            return creds()

    started = time.monotonic()
    try:
        with patch.object(youtube.google_auth_oauthlib.flow.InstalledAppFlow,
                          "from_client_secrets_file", return_value=HangingFlow()):
            with pytest.raises(RuntimeError, match="timeout"):
                youtube.get_credentials(timeout=0.03, allow_browser=True)
        assert time.monotonic() - started < 0.5
    finally:
        release.set()


def test_youtube_overall_deadline_reports_timeout(yt_files):
    release = threading.Event()

    class HangingService(FakeService):
        def channels(self):
            outer = self

            class Channels:
                def list(self, **kwargs):
                    class Request:
                        def execute(self):
                            release.wait(2)
                            return outer.response
                    return Request()
            return Channels()

    started = time.monotonic()
    try:
        result = youtube.connection_status(service=HangingService(), credentials=creds(),
                                           timeout=0.03)
        assert result.http_category == "timeout" and not result.ok
        assert time.monotonic() - started < 0.5
    finally:
        release.set()


class FakeTransport:
    def __init__(self, identity=None, permissions=None, errors=None, renewal=None,
                 pages=None, media=None):
        self.identity = identity or {"id": "123", "username": "verified",
                                     "account_type": "BUSINESS"}
        # What a read of one published media object answers (permalink, product
        # type). Empty by default so an id-shaped path keeps returning identity.
        self.media = media or {}
        self.permissions = permissions if permissions is not None else {
            "data": [{"permission": name, "status": "granted"}
                     for name in reels.REQUIRED_PERMISSIONS]}
        self.errors = errors or {}
        self.renewal = renewal if renewal is not None else {
            "access_token": "RENEWED_TOKEN", "expires_in": 5184000}
        # Pages as /me/accounts returns them; the Instagram business account,
        # when there is one, hangs off the Page.
        self.pages = pages if pages is not None else {"data": []}
        self.calls = []

    def _get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        path = url.split(f"/{reels.API_VERSION}", 1)[1]
        if path in self.errors:
            raise self.errors[path]
        if path == "/me/accounts":
            return Response(self.pages)
        if self.media and len(path) > 1 and path[1:].isdigit():
            return Response(self.media)
        if path == "/123" or (len(path) > 1 and path[1:].isdigit()):
            return Response(self.identity)
        if path == "/me/permissions":
            return Response(self.permissions)
        if path == "/refresh_access_token":
            return Response(self.renewal)
        if path == "/container":
            return Response({"status_code": "FINISHED"})
        raise AssertionError(f"unexpected path {path}")

    def get(self, url, **kwargs):
        return self._get(url, **kwargs)

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        if url.endswith("/media"):
            return Response({"id": "container"})
        if url.endswith("/media_publish"):
            return Response({"id": "published"})
        raise AssertionError(f"unexpected post {url}")


def assert_header_only(transport, token=SECRET):
    """Credential travels by header only, on the host that issues that shape.

    The host half is the point: an IGAA token must never be sent to
    graph.facebook.com and an EAAP token never to graph.instagram.com, because
    the wrong host answers a live session as code 190 "invalidated" -- which is
    the message that made a working credential look like a dead one.
    """
    assert transport.calls
    want_host = (reels.IG_HOST if str(token).upper().startswith("IGAA")
                 else reels.FB_HOST)
    for _method, url, kwargs in transport.calls:
        assert url.startswith(want_host), f"{url} sent to the wrong Graph host"
        assert SECRET not in url
        if url.split(f"/{reels.API_VERSION}", 1)[1] in reels._TOKEN_ENDPOINTS:
            # Measured 2026-12-17: Meta refuses header auth on its token-lifetime
            # endpoints -- "The parameter access_token is required." So the key
            # legitimately appears in that query string and nowhere else, and this
            # file's own law still bars it from every other URL and form body.
            assert SECRET in str(kwargs.get("params", {})), \
                f"{url} must carry the key as a parameter"
            continue
        assert SECRET not in str(kwargs.get("params", {}))
        assert SECRET not in str(kwargs.get("data", {}))
        assert kwargs["headers"] == {"Authorization": f"Bearer {token}"}
        assert isinstance(kwargs["timeout"], tuple) and len(kwargs["timeout"]) == 2


@pytest.fixture
def reels_state(tmp_path, monkeypatch):
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    # The post record follows the state folder, so a suite run that left
    # JOJO_STATE_DIR pointing at the shared sandbox would tell the next test that
    # its film was already public. One scratch folder per test, or nothing.
    monkeypatch.delenv("JOJO_STATE_DIR", raising=False)
    monkeypatch.setattr(reels, "_reels_health", lambda: {})
    monkeypatch.setattr(reels, "_save_reels_health", lambda data: None)
    monkeypatch.setattr(reels, "_token_days_left", lambda token: 60)


def test_instagram_success_identity_permissions_and_header_auth(reels_state):
    transport = FakeTransport()
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport,
                          generation=4)
    assert result.ok and result.permissions_verified
    assert result.identity["username"] == "verified" and result.generation == 4
    assert_header_only(transport, IG_SECRET)


def test_instagram_probe_never_writes_token_history(tmp_path, monkeypatch):
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    health_path = tmp_path / "output" / ".reels_health.json"
    health_path.parent.mkdir()
    health_path.write_text('{"tokens": {}}', encoding="utf-8")
    before = health_path.read_bytes()
    result = reels.status(user_id="123", access_token=IG_SECRET,
                          transport=FakeTransport())
    assert result.ok
    assert health_path.read_bytes() == before


@pytest.mark.parametrize("status,state,category", [
    (401, "login-needed", "revoked"),
    (403, "insufficient-scope", "forbidden"),
    (429, "quota-exceeded", "quota"),
    (500, "unavailable", "server"),
])
def test_instagram_http_failure_no_fallback_or_secret(reels_state, status, state, category):
    transport = FakeTransport(errors={"/123": VendorError(status, 12)})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.state == state and result.http_category == category
    assert len(transport.calls) == 1  # no fallback-host retry
    assert SECRET not in json.dumps(result.to_dict())
    if status == 429:
        assert result.retry_after == 12


@pytest.mark.parametrize("error,category", [
    (socket.gaierror(SECRET), "dns"),
    (requests.Timeout(SECRET), "timeout"),
])
def test_instagram_network_failure_no_retry(reels_state, error, category):
    transport = FakeTransport(errors={"/123": error})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.http_category == category and len(transport.calls) == 1
    assert SECRET not in json.dumps(result.to_dict())


def test_instagram_identity_mismatch(reels_state):
    transport = FakeTransport(identity={"id": "999", "username": "wrong",
                                        "account_type": "BUSINESS"})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.state == "identity-mismatch" and not result.ok
    assert len(transport.calls) == 1


def test_instagram_identity_only_without_permission_proof(reels_state):
    transport = FakeTransport(errors={"/me/permissions": VendorError(403)})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.state == "identity-only" and not result.ok
    assert not result.permissions_verified
    assert result.capability == "publish-unverified"
    assert set(result.missing_permissions) == set(reels.REQUIRED_PERMISSIONS)


def test_instagram_declined_publish_permission_is_explicit(reels_state):
    transport = FakeTransport(permissions={"data": [
        {"permission": "instagram_business_basic", "status": "granted"},
        {"permission": "instagram_business_content_publish", "status": "declined"}]})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.state == "insufficient-scope"
    assert result.missing_permissions == ["instagram_business_content_publish"]


def _meta_error(code, message, subcode=None, status=400):
    """A Graph answer that carries Meta's own error block, and can be raised.

    This is the shape the engine used to discard: ReelsRequestError keeps only status
    and category, so "this key lacks a permission" and "this product has no such
    field" both arrived as the same bare HTTP 400. Real responses are objects with a
    status and a readable body, so the plant is too.
    """
    class MetaBody(Exception):
        status_code = status
        headers = {}

        def __bool__(self):
            # requests.Response answers __bool__ with `.ok`, so a failed response is
            # FALSY. Every `resp or something` shortcut in the reader dies on this.
            return False

        def json(self):
            return {"error": {"code": code, "error_subcode": subcode,
                              "message": message}}
    return MetaBody()


def test_a_permission_readout_the_vendor_does_not_offer_is_not_a_dead_key(reels_state):
    """PLANTED: Instagram-login keys have no /me/permissions, and the lane must
    stop reading that silence as a reason not to post.

    Measured 2026-12-17 against graph.instagram.com with the owner's own key:
    GET /me -> 200 @jojo1money1tips (MEDIA_CREATOR), GET /{uid} -> 200,
    GET /{uid}/media -> 200 with ten items and a live reel permalink, while
    GET /me/permissions AND GET /{uid}/media_publishes both answer 400 code 100
    "Tried accessing nonexisting field (permissions)". A deliberately bogus key at
    the same path answers 401 code 190, so the 400 is the product saying "no such
    question", not the credential being refused. Six reels sat in the queue on the
    strength of a check this API cannot perform -- and drain_queue refuses at
    `if not checked.ok` before a single request leaves the box, which is the same
    dark lane the on-screen button kept escaping.
    """
    transport = FakeTransport(errors={"/me/permissions": _meta_error(
        100, "Tried accessing nonexisting field (permissions).")})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.ok, result.detail
    assert result.state == "connected" and result.capability == "ready"
    # The receipt must not pretend a scope check happened.
    assert not result.permissions_verified and not result.missing_permissions
    assert "no permission readout" in result.detail
    assert SECRET not in json.dumps(result.to_dict())
    assert [c[1].split(reels.API_VERSION)[1] for c in transport.calls] == [
        "/123", "/me/permissions"]


def test_that_excuse_is_one_product_only(reels_state):
    """PLANTED: graph.facebook.com DOES answer /me/permissions, so the same code
    100 from it is an unexplained gap and may not buy a ready verdict."""
    transport = FakeTransport(errors={"/me/permissions": _meta_error(
        100, "Tried accessing nonexisting field (permissions).")})
    result = reels.status(user_id="123", access_token=FB_SECRET, transport=transport)
    assert result.state == "identity-only" and not result.ok
    assert result.capability == "publish-unverified"


def test_a_network_error_is_not_concluded_as_no_readout(reels_state):
    """PLANTED: Meta being unreachable is not Meta being silent about a field."""
    transport = FakeTransport(errors={"/me/permissions": requests.Timeout(SECRET)})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.state == "identity-only" and not result.ok
    assert "Permission proof is unavailable" in result.detail


def test_the_drain_door_opens_on_the_real_probe(reels_state, tmp_path, monkeypatch):
    """PLANTED: the door that actually held the reels, opened by the untouched probe.

    drain_queue answers "N reels still waiting: <detail>" without sending a single
    request whenever status() is not ok, so this runs the real status() against a
    vendor that has no permission readout and the real drain; only creds and the
    network reader are replaced, to keep the live API out of the test.
    """
    monkeypatch.setattr(reels, "creds", lambda: ("123", IG_SECRET))

    def _vendor(path, params, token="", timeout=0, transport=None):
        if path == "/me/permissions":
            raise reels.ReelsRequestError(_meta_error(
                100, "Tried accessing nonexisting field (permissions)."))
        return Response({"id": "123", "username": "jojo1money1tips",
                         "account_type": "MEDIA_CREATOR"})
    monkeypatch.setattr(reels, "_get", _vendor)
    (tmp_path / "output").mkdir(exist_ok=True)
    (tmp_path / "a.mp4").write_bytes(b"x")
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A",
                             "reason": "Permission proof is unavailable (request)"}])
    seen = []
    monkeypatch.setattr(reels, "auto_post",
                        lambda v, reels_url="", log=None: seen.append(v) or "posted: M")
    out = reels.drain_queue()
    assert out == "1 posted, 0 still waiting", out
    assert seen == [str(tmp_path / "a.mp4")]


def test_a_publish_refusal_says_what_meta_said(reels_state, monkeypatch):
    """PLANTED: a real permission refusal is named, counted, and never leaks the key.

    The publish call is the only permission test this product offers, so the answer
    it gives has to reach the queue row in words the owner can act on. Before this,
    five September reels carried reasons like "400 Client Error: Bad Request for
    url: https://graph.facebook.com/v25.0/18104717774087833?fields=status_code...".
    """
    counted = []
    monkeypatch.setattr(reels, "status",
                        lambda **kw: SimpleNamespace(ok=True, state="connected",
                                                     detail="linked"))
    # The strike carries its reason, because the reason decides whether the
    # brake can expire on its own or has to wait for the owner.
    monkeypatch.setattr(reels, "note_reels_fail",
                        lambda why="": counted.append(why))
    transport = FakeTransport()
    transport.post = lambda url, **kw: (_ for _ in ()).throw(
        reels.ReelsRequestError(_meta_error(
            10, "(#200) The user hasn't granted the application permission to the "
                "instagram_content_publish permission", subcode=484)))
    with pytest.raises(RuntimeError) as got:
        reels.post_reel("https://x/a.mp4", "cap", ig_user_id="123",
                        access_token=IG_SECRET, transport=transport)
    reason = str(got.value)
    assert "for want of permission" in reason and "484" not in reason
    assert "instagram_content_publish" in reason, reason
    assert counted and "refused" in counted[0], (
        f"a refused publish must count toward pausing the lane: {counted}")
    assert SECRET not in reason


def test_a_dead_login_at_publish_time_names_the_screen_to_click(reels_state,
                                                                monkeypatch):
    """PLANTED: code 190 during a post is the mint-a-new-key sentence, not a
    generic failure, because nothing on the machine can fix it."""
    monkeypatch.setattr(reels, "status",
                        lambda **kw: SimpleNamespace(ok=True, state="connected",
                                                     detail="linked"))
    transport = FakeTransport()
    transport.post = lambda url, **kw: (_ for _ in ()).throw(
        reels.ReelsRequestError(_meta_error(190, "Error validating access token")))
    with pytest.raises(RuntimeError) as got:
        reels.post_reel("https://x/a.mp4", "cap", ig_user_id="123",
                        access_token=IG_SECRET, transport=transport)
    assert "login is dead" in str(got.value)
    assert SECRET not in str(got.value)


def test_the_ship_shift_has_an_instagram_leg():
    """PLANTED: the overnight producer ships on both platforms or it ships half.

    Measured 2026-12-17: `grep -n "auto_post\\|reels" launcher.py` returned nothing at
    all. The batch lanes post behind a per-task flag and the app posts from its own
    button, but `launcher --ship-one` -- the unattended shift every "paste the YouTube
    and IG links" order runs through -- had no Instagram leg in its path, so every
    video it ever shipped was YouTube-only by construction. Read through the AST, not a
    character window: a comment pushed the tooth out of the slice in test_wide_lanes
    the same day while the code was still there.
    """
    src = (Path(reels.__file__).parent / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef)
               and n.name == "_reel_leg"), None)
    assert fn is not None, "main.py lost its reel leg helper"
    callees = {getattr(c.func, "id", "") or getattr(c.func, "attr", "")
               for c in ast.walk(fn) if isinstance(c, ast.Call)}
    imported = {(n.module, a.name) for n in ast.walk(fn)
                if isinstance(n, ast.ImportFrom) for a in n.names}
    assert ("reels_engine", "auto_post") in imported, imported
    assert any("autoReel" in c or "auto_post" in c for c in callees), sorted(callees)
    assert any(isinstance(h, ast.ExceptHandler) for h in ast.walk(fn)), \
        "a night must never die because Instagram said no"
    ship = next(n for n in tree.body if isinstance(n, (ast.FunctionDef,
                                                       ast.AsyncFunctionDef))
                and n.name == "stage_merge")
    # Not a line count. A count was the old guard and it broke the honest way:
    # the queued path grew a third leg -- volume holds post Instagram, a premiere
    # the OWNER set does not -- and `== 2` read that correct code as a fault.
    # What actually matters is per exit: a receipt that says "shipped" must
    # carry the Instagram read-back on it, or the shift claims both platforms
    # while only one was touched.
    shipped = {}    # local name -> line its "shipped" receipt was built on
    ret_line = {}   # local name -> line that returned it
    reels_of = {}   # local name -> line its "reels" key was filled from a leg
    for st in ast.walk(ship):
        if isinstance(st, ast.Return) and isinstance(st.value, ast.Name):
            ret_line[st.value.id] = st.lineno
            continue
        if not isinstance(st, ast.Assign) or not st.targets:
            continue
        if isinstance(st.value, ast.Call):
            fn = getattr(st.value.func, "id", "")
            named = [t.id for t in st.targets if isinstance(t, ast.Name)]
            if fn == "_render_outcome" and len(st.value.args) > 1 \
                    and getattr(st.value.args[1], "value", None) == "shipped":
                for nm in named:
                    shipped[nm] = st.lineno
            elif fn == "_reel_leg":
                for nm in named:
                    reels_of.setdefault(nm, st.lineno)
        tgt = st.targets[0]
        if isinstance(tgt, ast.Subscript) \
                and getattr(tgt.value, "id", "") \
                and getattr(tgt.slice, "value", None) == "reels" \
                and any(isinstance(c, ast.Call)
                        and getattr(c.func, "id", "") == "_reel_leg"
                        for c in ast.walk(st.value)):
            reels_of[tgt.value.id] = st.lineno
    direct = [r.lineno for r in ast.walk(ship) if isinstance(r, ast.Return)
              and isinstance(r.value, ast.Call)
              and getattr(r.value.func, "id", "") == "_render_outcome"
              and len(r.value.args) > 1
              and getattr(r.value.args[1], "value", None) == "shipped"]
    assert shipped, "stage_merge no longer has a shipped exit to guard"
    for nm, built in sorted(shipped.items()):
        wrote = reels_of.get(nm, -1)
        left = ret_line.get(nm, 10 ** 9)
        assert built <= wrote < left, (
            f"a shipped exit returns with no Instagram read-back: {nm} built "
            f"{built}, returned {left}, reels key filled from a leg at {wrote}")
    assert direct == [], (
        f"a shipped return is built inline, so no reels key can reach it: {direct}")


def test_a_facebook_login_token_publishes_against_facebooks_host(reels_state):
    """PLANTED: the other Meta product can publish, and must not be refused.

    Measured 2026-12-16: the Explorer token the owner could mint was an EAAP one
    carrying instagram_content_publish, and the engine sent it to
    graph.instagram.com, which answers that shape with code 190 "session
    invalidated". The panel said reconnect; the credential was alive. Deleting
    the prefix routing brings that lie back, so this test names the host and the
    scope strings.
    """
    transport = FakeTransport(
        permissions={"data": [{"permission": "instagram_basic", "status": "granted"},
                              {"permission": "instagram_content_publish",
                               "status": "granted"}]})
    result = reels.status(user_id="123", access_token=FB_SECRET,
                          transport=transport)
    assert result.ok and result.permissions_verified, result.detail
    assert_header_only(transport, FB_SECRET)
    # An EAAP token that IS publish-ready must not be told it lacks the
    # Instagram-login scope names, which it will never carry.
    assert "instagram_business_content_publish" not in result.detail


def test_an_instagram_login_token_never_sweeps_facebook_pages(reels_state):
    """PLANTED: the account-ID sweep belongs to the product that needs it.

    Under Instagram login the owner pastes the number Meta printed beside the
    token; sending that credential to /me/accounts both leaks it to the other
    product's graph and buys nothing.
    """
    transport = FakeTransport()
    reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert not [c for c in transport.calls if "/me/accounts" in c[1]], transport.calls


def test_a_business_token_uses_the_account_we_were_given(reels_state):
    """PLANTED: a handle is resolved to the Instagram account on the Page.

    Measured 2026-12-16: the owner types @jojo1money1tips because that is what
    Instagram shows him, and Meta's business-login graph needs the numeric
    business-account ID that only the Page field reveals.
    """
    transport = FakeTransport(
        identity={"id": "777", "username": "verified", "account_type": "BUSINESS"},
        pages={"data": [{"id": "500", "name": "JOJO",
                         "instagram_business_account": {"id": "777",
                                                        "username": "jojo1money1tips"}}]},
        permissions={"data": [{"permission": "instagram_basic", "status": "granted"},
                              {"permission": "instagram_content_publish",
                               "status": "granted"}]})
    result = reels.status(user_id="@jojo1money1tips", access_token=FB_SECRET,
                          transport=transport)
    assert result.ok, result.detail
    looked = [c[1] for c in transport.calls if "/me/accounts" not in c[1]]
    assert any("/777" in u for u in looked), looked
    assert not any("@jojo" in u for u in looked), looked


def test_a_business_token_without_the_account_says_so(reels_state):
    """PLANTED: no Page carries the account, so the answer is not "token dead".

    Measured 2026-12-16: /me/accounts returned an empty list for a live Explorer
    token, and a probe that then GETs "@jojo1money1tips" reports an HTTP error
    against the credential. The owner has a Page problem, not a token problem.
    """
    transport = FakeTransport(pages={"data": []})
    result = reels.status(user_id="@jojo1money1tips", access_token=FB_SECRET,
                          transport=transport)
    assert result.state == "setup-needed", result.to_dict()
    assert "do not reach" in result.detail
    assert not any("@jojo" in c[1] for c in transport.calls), transport.calls


def test_an_unreported_scope_list_allows_the_post_that_has_to_ask(reels_state):
    """PLANTED: Meta's silence is not Meta's refusal, in either lane.

    Measured 2026-12-16: a live Facebook-login Explorer token that does hold
    instagram_content_publish answers /me/permissions with {"data": []}, so the
    probe can only say "identity-only" -- and a gate that treats unproven as
    forbidden blocks the one action that can settle it. The button allowed the
    attempt while the unattended lane refused it, which is how a working token
    posted nothing for days: the crew queued, and the queue waited on proof no
    read-only endpoint can give. The publish call returns the precise permission
    error when the scope really is missing, and that refusal is kept below.
    """
    perms = {"data": []}
    auto = FakeTransport(permissions=perms)
    assert reels.post_reel("https://example.com/video.mp4", "caption",
                           ig_user_id="123", access_token=FB_SECRET,
                           automatic=True, transport=auto) == "published"
    assert any("/media_publish" in c[1] for c in auto.calls), auto.calls
    manual = FakeTransport(permissions=perms)
    assert reels.post_reel("https://example.com/video.mp4", "caption",
                           ig_user_id="123", access_token=FB_SECRET,
                           transport=manual) == "published"
    assert any("/media_publish" in c[1] for c in manual.calls), manual.calls


def test_a_scope_meta_answered_as_missing_still_refuses_an_automatic_post(
        reels_state):
    """PLANTED: the attempt is for silence, not for a refusal already on record.

    When /me/permissions answers and names the gap, Meta has spoken: an
    unattended run must queue with that sentence instead of burning publish
    calls all night.
    """
    transport = FakeTransport(permissions={"data": [
        {"permission": "instagram_business_basic", "status": "granted"}]})
    with pytest.raises(RuntimeError, match="not publish-ready"):
        reels.post_reel("https://example.com/video.mp4", "caption",
                        ig_user_id="123", access_token=IG_SECRET,
                        automatic=True, transport=transport)
    assert not any("/media_publish" in c[1] for c in transport.calls)


def test_a_dead_session_names_the_product_that_died(reels_state):
    """PLANTED: 190 is an expiry, and the panel has to say which token expired.

    Measured 2026-12-16 against Meta with the credential in .env: every endpoint
    answers HTTP 400 / OAuthException 190 "The session has been invalidated because
    the user changed their password or Facebook has changed the session for security
    reasons", and Meta's own renewal (grant_type=ig_refresh_token) refuses it, so
    nothing on this machine can revive it. The old text -- "authorization was
    rejected; reconnect explicitly" -- is the sentence for a refused consent screen,
    and it sent the owner back through a login that could not work. The fix names
    the expiry, its length, and the scope the new token must carry, per flavour.
    """
    ig = reels.status(user_id="123", access_token=IG_SECRET,
                      transport=FakeTransport(errors={"/123": VendorError(401)}))
    fb = reels.status(user_id="123", access_token=FB_SECRET,
                      transport=FakeTransport(errors={"/123": VendorError(401)}))
    assert ig.state == "login-needed" and ig.http_category == "revoked"
    assert "60 days" in ig.detail and "instagram_business_content_publish" in ig.detail
    assert "instagram_content_publish" in fb.detail and "Page" in fb.detail
    assert "rejected" not in ig.detail and "rejected" not in fb.detail
    assert SECRET not in json.dumps(ig.to_dict()) + json.dumps(fb.to_dict())


def test_instagram_nonprofessional_account_is_not_publish_ready(reels_state):
    transport = FakeTransport(identity={"id": "123", "username": "personal",
                                        "account_type": "PERSONAL"})
    result = reels.status(user_id="123", access_token=IG_SECRET, transport=transport)
    assert result.state == "account-ineligible" and not result.ok


def test_manual_reel_retry_reconciles_auto_disable(reels_state, monkeypatch):
    monkeypatch.setattr(reels, "_reels_health", lambda: {"disabled": True, "fails": 3})
    transport = FakeTransport()
    with pytest.raises(RuntimeError, match="Automatic Reels are paused"):
        reels.post_reel("https://example.com/video.mp4", "caption", ig_user_id="123",
                        access_token=IG_SECRET, automatic=True, transport=transport)
    assert not transport.calls
    media_id = reels.post_reel("https://example.com/video.mp4", "caption",
                               ig_user_id="123", access_token=IG_SECRET,
                               transport=transport)
    assert media_id == "published"
    assert_header_only(transport, IG_SECRET)


def test_save_credentials_honors_blanks_and_process_state(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("IG_USER_ID=old\nIG_ACCESS_TOKEN=old\n", encoding="utf-8")
    monkeypatch.setenv("IG_USER_ID", "old")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "old")
    saved = reels.save_credentials("", "", str(env_file))
    assert saved == {"saved": True, "configured": False}
    assert os.environ["IG_USER_ID"] == os.environ["IG_ACCESS_TOKEN"] == ""
    from dotenv import dotenv_values
    assert dotenv_values(env_file)["IG_USER_ID"] == ""
    assert dotenv_values(env_file)["IG_ACCESS_TOKEN"] == ""


def test_save_credentials_failure_is_truthful_and_sanitized(tmp_path, monkeypatch):
    monkeypatch.setenv("IG_USER_ID", "old")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "old")
    with patch.object(reels, "_atomic_env_update", side_effect=ValueError(SECRET)):
        with pytest.raises(RuntimeError) as caught:
            reels.save_credentials("new", SECRET, str(tmp_path / ".env"))
    assert SECRET not in str(caught.value)
    assert os.environ["IG_USER_ID"] == os.environ["IG_ACCESS_TOKEN"] == "old"


def test_probe_runner_single_flight_and_latest_generation_only():
    runner = cc.ProbeRunner(timeout=2)
    release = threading.Event()
    entered = threading.Event()
    results = []
    calls = []

    def slow(generation):
        calls.append(generation)
        entered.set()
        release.wait(1)
        return cc.ProbeResult("ig", "connected", "old", generation=generation)

    first = runner.start("ig", "same", slow, results.append)
    assert entered.wait(1)
    assert runner.start("ig", "same", slow, results.append) == first
    assert calls == [first]
    second = runner.start("ig", "new", lambda generation: cc.ProbeResult(
        "ig", "connected", "new", generation=generation), results.append)
    deadline = time.monotonic() + 1
    while len(results) < 1 and time.monotonic() < deadline:
        time.sleep(0.005)
    release.set()
    time.sleep(0.05)
    assert [row.detail for row in results] == ["new"]
    assert results[0].generation == second


def test_probe_runner_timeout_returns_structured_failure():
    runner = cc.ProbeRunner(timeout=0.03)
    results = []
    runner.start("yt", "saved", lambda generation: time.sleep(0.2) or cc.ProbeResult("yt"),
                 results.append)
    deadline = time.monotonic() + 1
    while not results and time.monotonic() < deadline:
        time.sleep(0.005)
    assert results and results[0].http_category == "timeout"
    assert not results[0].ok


@pytest.mark.parametrize("yt,ig,expected", [
    (cc.ProbeResult("youtube", "connected", capability="ready"),
     cc.ProbeResult("instagram", "connected", capability="ready"), (True, True)),
    (cc.ProbeResult("youtube", "login-needed"),
     cc.ProbeResult("instagram", "identity-only"), (False, False)),
    (cc.ProbeResult("youtube", "quota-exceeded"),
     cc.ProbeResult("instagram", "disabled"), (False, False)),
])
def test_health_does_not_mask_capability_failures(yt, ig, expected):
    with patch.object(youtube, "connection_status", return_value=yt), \
            patch.object(reels, "status", return_value=ig):
        yt_check, ig_check = health.check_youtube_auth(), health.check_instagram()
    assert (yt_check[1], ig_check[1]) == expected


def test_health_status_degrades_on_auth_capability_failure():
    checks = [("ffmpeg", True, "ok"),
              ("youtube upload", False, "authorization rejected"),
              ("instagram reels", False, "publish permission unverified")]
    with patch.object(health, "run_all", return_value=checks), \
            patch.object(health.shutil, "disk_usage",
                         return_value=SimpleNamespace(free=20 * 1e9)), \
            patch.object(health.os.path, "exists", return_value=False):
        result = health.status()
    assert result["state"] == "DEGRADED"
    assert "youtube upload" in result["reasons"]
    assert "instagram reels" in result["reasons"]


def test_qt_instagram_test_uses_typed_snapshot_not_saved_or_youtube():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    seen = []

    def fake_status(**kwargs):
        seen.append(kwargs)
        return cc.ProbeResult("instagram", "connected", capability="ready",
                              generation=kwargs["generation"])

    with patch.object(controller, "load_reels_creds", return_value=("saved", "saved-token")), \
            patch.object(reels, "status", side_effect=fake_status), \
            patch.object(youtube, "connection_status",
                         side_effect=AssertionError("Instagram Test probed YouTube")):
        controller.probe_instagram("typed", SECRET)
        deadline = time.monotonic() + 1
        while controller.account_q.empty() and time.monotonic() < deadline:
            time.sleep(0.005)
        row = controller.account_q.get_nowait()
    assert row[0] == "ig" and row[1]
    assert seen[0]["user_id"] == "typed" and seen[0]["access_token"] == SECRET
    controller._timer.stop()
    del app


def test_instagram_setup_fallback_names_only_official_meta_dashboard():
    with patch("webbrowser.open", return_value=False) as browser:
        detail = reels.open_instagram_setup()
    browser.assert_called_once_with(reels.INSTAGRAM_SETUP_URL, new=2)
    assert reels.INSTAGRAM_SETUP_URL in detail and "content publishing" in detail


def test_qt_instagram_connect_opens_setup_without_probing():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    with patch.object(reels, "open_instagram_setup", return_value="Meta setup opened"), \
            patch.object(controller, "probe_instagram") as probe:
        assert controller.connect_instagram() == (True, "Meta setup opened")
    probe.assert_not_called()
    controller._timer.stop()
    del app


def test_qt_instagram_connect_button_is_not_the_passive_test():
    from app_qt import SettingsPage
    ctrl = SimpleNamespace(connect_instagram=Mock(return_value=(True, "Meta setup opened")),
                           probe_instagram=Mock())
    fake = SimpleNamespace(ctrl=ctrl, studio=SimpleNamespace(set_status_text=Mock()),
                           ig_badge=Mock(), ig_detail=Mock())
    SettingsPage._connect_ig(fake)
    ctrl.connect_instagram.assert_called_once_with()
    ctrl.probe_instagram.assert_not_called()
    fake.studio.set_status_text.assert_called_once_with("Meta setup opened")
    fake.ig_badge.set.assert_called_once_with("live", "Meta setup opened")


def test_tk_instagram_connect_button_is_not_the_passive_test():
    import app
    fake = SimpleNamespace(status=Mock(), ig_badge=Mock(), ig_detail=Mock(),
                           _toast=Mock())
    with patch.object(reels, "open_instagram_setup", return_value="Meta setup opened"), \
            patch.object(app.threading, "Thread") as thread:
        app.Studio.connect_instagram(fake)
    fake.status.set.assert_called_once_with("Instagram setup opened in the browser.")
    fake.ig_detail.configure.assert_called_once_with(text="Meta setup opened")
    thread.assert_not_called()


def test_qt_save_failure_is_returned_not_swallowed():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    with patch.object(reels, "save_credentials", side_effect=RuntimeError("save failed")):
        assert controller.save_reels_creds("", SECRET)[0] is False
    controller._timer.stop()
    del app


def test_tk_instagram_test_uses_typed_snapshot():
    import app
    fake = SimpleNamespace(
        ig_user=SimpleNamespace(get=lambda: " typed "),
        ig_token=SimpleNamespace(get=lambda: " " + SECRET + " "),
        ig_badge=Mock(), _toast=Mock(), _start_account_probe=Mock())
    app.Studio.test_ig_connection(fake)
    fake._start_account_probe.assert_called_once_with(("ig",), ("typed", SECRET),
                                                      notify=True)


def test_tk_connect_captures_generation_before_background_oauth():
    import app
    import queue
    runner = cc.ProbeRunner()
    fake = SimpleNamespace(worker=None, _account_runner=lambda: runner,
                           _connect_generation=None, _acct_generation=0,
                           status=Mock())
    fake._connect_work = lambda generation: app.Studio._connect_work(fake, generation)
    with patch.object(app.threading, "Thread") as thread:
        app.Studio.connect_youtube(fake)
    generation = fake._connect_generation
    assert generation == 1
    assert thread.call_args.kwargs["args"] == (generation,)
    runner.invalidate("yt")
    seen = []
    fake.log_q = queue.Queue()
    fake.after = lambda _delay, callback: callback()
    fake._apply_account_result = lambda kind, result: seen.append((kind, result))
    with patch.object(youtube, "get_authenticated_service") as authenticate, \
            patch.object(youtube, "connection_status",
                         side_effect=lambda **kwargs: cc.ProbeResult(
                             "youtube", "connected", capability="ready",
                             generation=kwargs["generation"])):
        app.Studio._connect_work(fake, generation)
    authenticate.assert_called_once_with(timeout=120, force_browser=True)
    assert seen == [] and fake.log_q.empty()
    assert runner.generation("yt") != generation  # stale OAuth cannot repaint the UI.


def test_qt_connect_captures_generation_before_background_oauth():
    from controller_qt import Controller
    from PySide6 import QtCore
    qt_app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    controller.worker = Mock(is_alive=Mock(return_value=False))
    with patch("controller_qt.threading.Thread") as thread:
        assert controller.connect_youtube() is None
    generation = controller._probe_runner.generation("yt")
    assert generation == 1 and thread.call_args.kwargs["args"] == (generation,)
    controller._probe_runner.invalidate("yt")
    with patch.object(youtube, "get_authenticated_service") as authenticate, \
            patch.object(youtube, "connection_status",
                         side_effect=lambda **kwargs: cc.ProbeResult(
                             "youtube", "connected", capability="ready",
                             generation=kwargs["generation"])):
        controller._connect_work(generation)
    authenticate.assert_called_once_with(timeout=120, force_browser=True)
    assert controller.account_q.empty()
    assert controller._probe_runner.generation("yt") != generation
    controller._timer.stop()
    del qt_app


def test_disconnect_during_refresh_cannot_recreate_token(yt_files, monkeypatch):
    saved = creds(expired=True)
    service = FakeService()
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        lambda *args: saved)

    def refresh(_request):
        saved.valid, saved.expired = True, False
        youtube.disconnect()

    saved.refresh = refresh
    monkeypatch.setattr(youtube, "_refresh_request", lambda deadline: (object(), 10))
    result = youtube.connection_status(service=service)
    assert not result.ok
    assert not yt_files.exists()
    assert service.calls == []


def test_disconnect_during_oauth_cannot_recreate_token(yt_files, monkeypatch):
    completed = SimpleNamespace(to_json=lambda: '{"token":"saved"}')
    flow = SimpleNamespace(run_local_server=lambda **kwargs: (
        youtube.disconnect() or completed))
    monkeypatch.setattr(
        youtube.google_auth_oauthlib.flow.InstalledAppFlow,
        "from_client_secrets_file", lambda *args: flow)
    with pytest.raises(RuntimeError, match="connect failed"):
        youtube.get_credentials(timeout=1, allow_browser=True)
    assert not yt_files.exists()


def test_qt_passive_page_refresh_does_not_supersede_open_oauth():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    controller.worker = Mock(is_alive=Mock(return_value=False))
    with patch("controller_qt.threading.Thread"):
        controller.connect_youtube()
    generation = controller._probe_runner.generation("yt")
    with patch.object(youtube, "connection_status") as probe, \
            patch.object(controller, "_probe_instagram"):
        controller.probe_accounts()
    probe.assert_not_called()
    assert controller._probe_runner.generation("yt") == generation
    with patch.object(youtube, "get_authenticated_service"), \
            patch.object(youtube, "connection_status", return_value=cc.ProbeResult(
                "youtube", "connected", capability="ready", generation=generation)):
        controller._connect_work(generation)
    row = controller.account_q.get_nowait()
    assert row[0] == "yt" and row[1] and row[3] == generation
    assert controller._youtube_connecting is False
    controller._timer.stop()
    del app


def test_qt_connect_setup_instructions_reach_account_state():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    controller.worker = Mock(is_alive=Mock(return_value=False))
    with patch("controller_qt.threading.Thread"):
        controller.connect_youtube()
    generation = controller._probe_runner.generation("yt")
    with patch.object(youtube, "get_authenticated_service",
                      side_effect=youtube.YouTubeSetupRequired(
                          youtube.YOUTUBE_SETUP_OPENED)):
        controller._connect_work(generation)
    row = controller.account_q.get_nowait()
    assert row[0] == "yt" and not row[1] and row[3] == generation
    assert row[2] == youtube.YOUTUBE_SETUP_OPENED and row[4] == "misconfigured"
    assert controller._youtube_connecting is False
    controller._timer.stop()
    del app


def test_qt_connect_exception_updates_account_state():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    controller.worker = Mock(is_alive=Mock(return_value=False))
    with patch("controller_qt.threading.Thread"):
        controller.connect_youtube()
    generation = controller._probe_runner.generation("yt")
    with patch.object(youtube, "get_authenticated_service",
                      side_effect=RuntimeError(SECRET)):
        controller._connect_work(generation)
    row = controller.account_q.get_nowait()
    assert row[0] == "yt" and not row[1] and row[3] == generation
    assert SECRET not in row[2]
    assert controller._youtube_connecting is False
    controller._timer.stop()
    del app


def test_tk_passive_page_refresh_does_not_supersede_open_oauth():
    import app
    runner = cc.ProbeRunner()
    fake = SimpleNamespace(
        _account_runner=lambda: runner, _youtube_connecting=True,
        _acct_generation=0, _acct_notify=False, _acct_deadline=0,
        ig_user=SimpleNamespace(get=lambda: ""),
        ig_token=SimpleNamespace(get=lambda: ""),
        _load_reels_creds=lambda: ("", ""), _drain_account_probe=Mock())
    with patch.object(runner, "start") as start:
        app.Studio._start_account_probe(fake, ("yt", "ig"))
    assert [call.args[0] for call in start.call_args_list] == ["ig"]
    assert fake._acct_expected == {"ig"}


def test_tk_connect_setup_instructions_reach_account_state():
    import app
    import queue
    runner = cc.ProbeRunner()
    fake = SimpleNamespace(worker=None, _account_runner=lambda: runner,
                           _connect_generation=None, _acct_generation=0,
                           status=Mock(), _youtube_connecting=False,
                           _connect_work=lambda generation: None)
    with patch.object(app.threading, "Thread"):
        app.Studio.connect_youtube(fake)
    generation = fake._connect_generation
    fake.log_q = queue.Queue()
    fake.after = lambda _delay, callback: callback()
    seen = []
    fake._apply_account_result = lambda kind, result: seen.append((kind, result))
    with patch.object(youtube, "get_authenticated_service",
                      side_effect=youtube.YouTubeSetupRequired(
                          youtube.YOUTUBE_SETUP_OPENED)):
        app.Studio._connect_work(fake, generation)
    assert seen and seen[0][0] == "yt" and not seen[0][1].ok
    assert seen[0][1].state == "misconfigured"
    assert seen[0][1].detail == youtube.YOUTUBE_SETUP_OPENED
    assert fake._youtube_connecting is False


def test_tk_connect_exception_updates_account_state():
    import app
    import queue
    runner = cc.ProbeRunner()
    fake = SimpleNamespace(worker=None, _account_runner=lambda: runner,
                           _connect_generation=None, _acct_generation=0,
                           status=Mock(), _youtube_connecting=False,
                           _connect_work=lambda generation: None)
    with patch.object(app.threading, "Thread"):
        app.Studio.connect_youtube(fake)
    generation = fake._connect_generation
    fake.log_q = queue.Queue()
    fake.after = lambda _delay, callback: callback()
    seen = []
    fake._apply_account_result = lambda kind, result: seen.append((kind, result))
    with patch.object(youtube, "get_authenticated_service",
                      side_effect=RuntimeError(SECRET)):
        app.Studio._connect_work(fake, generation)
    assert seen and seen[0][0] == "yt" and not seen[0][1].ok
    assert SECRET not in seen[0][1].detail
    assert fake._youtube_connecting is False


def test_importing_oauth_client_invalidates_old_youtube_probe():
    from controller_qt import Controller
    from PySide6 import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    controller = Controller()
    controller.worker = Mock(is_alive=Mock(return_value=False))
    with patch("controller_qt.threading.Thread"):
        controller.connect_youtube()
    old_generation = controller._probe_runner.generation("yt")
    with patch.object(youtube, "import_secrets", return_value="new-client"):
        controller.import_secrets("new.json")
    assert controller._probe_runner.generation("yt") > old_generation
    assert controller._youtube_connecting is False
    controller._timer.stop()
    del app


def test_slow_instagram_publish_is_not_abandoned_by_caller_deadline(
        reels_state, monkeypatch):
    publishing = False

    class SlowTransport(FakeTransport):
        def post(self, url, **kwargs):
            nonlocal publishing
            if url.endswith("/media_publish"):
                publishing = True
                time.sleep(0.05)
            return super().post(url, **kwargs)

    real_bounded = cc.run_bounded

    def impatient(fn, timeout):
        if publishing:
            return real_bounded(fn, 0.001)
        return fn()

    monkeypatch.setattr(reels, "run_bounded", impatient)
    media_id = reels.post_reel("https://example.com/video.mp4", "caption",
                               ig_user_id="123", access_token=IG_SECRET,
                               transport=SlowTransport())
    assert media_id == "published"


def test_instagram_credential_pair_is_one_atomic_update(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    original = b"# keep\nOTHER=value\nIG_USER_ID=old\nIG_ACCESS_TOKEN=old\n"
    env_file.write_bytes(original)
    monkeypatch.setenv("IG_USER_ID", "old")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "old")
    with patch.object(reels.os, "replace", side_effect=OSError(SECRET)):
        with pytest.raises(RuntimeError) as caught:
            reels.save_credentials("new", SECRET, str(env_file))
    assert env_file.read_bytes() == original
    assert os.environ["IG_USER_ID"] == os.environ["IG_ACCESS_TOKEN"] == "old"
    assert SECRET not in str(caught.value)
    assert list(tmp_path.glob(".env.*.tmp")) == []


def test_qt_instagram_detail_clears_when_fields_or_saved_state_change():
    from app_qt import SettingsPage
    fake = SimpleNamespace(
        ctrl=SimpleNamespace(invalidate_instagram=Mock(),
                             save_reels_creds=Mock(return_value=(True, "Saved only"))),
        studio=SimpleNamespace(set_status_text=Mock()), ig_badge=Mock(),
        ig_user=SimpleNamespace(text=lambda: "123"),
        ig_token=SimpleNamespace(text=lambda: SECRET), ig_detail=Mock())
    SettingsPage._save_ig(fake)
    fake.ig_detail.setText.assert_called_with("Saved only")
    SettingsPage._ig_edited(fake)
    fake.ig_detail.setText.assert_called_with("Not tested")


def test_qt_passive_checks_show_pending_without_overwriting_browser_login():
    from app_qt import SettingsPage
    ctrl = SimpleNamespace(load_reels_creds=Mock(return_value=("123", SECRET)),
                           probe_accounts=Mock(return_value=(False, True)))
    fake = SimpleNamespace(
        ctrl=ctrl, yt_badge=Mock(), yt_channel=Mock(), ig_badge=Mock(),
        ig_detail=Mock(), ig_user=SimpleNamespace(text=lambda: "123"),
        ig_token=SimpleNamespace(text=lambda: SECRET))
    SettingsPage._probe_accounts(fake)
    ctrl.probe_accounts.assert_called_once_with(include_instagram=True)
    fake.yt_badge.set.assert_not_called()
    fake.ig_badge.set.assert_called_once_with("neutral", "Checking…")
    fake.ig_detail.setText.assert_called_once_with("Checking saved credentials...")


def test_qt_unsaved_instagram_fields_are_not_probed_as_saved_credentials():
    from app_qt import SettingsPage
    ctrl = SimpleNamespace(load_reels_creds=Mock(return_value=("123", SECRET)),
                           probe_accounts=Mock(return_value=(True, False)))
    fake = SimpleNamespace(
        ctrl=ctrl, yt_badge=Mock(), yt_channel=Mock(), ig_badge=Mock(),
        ig_detail=Mock(), ig_user=SimpleNamespace(text=lambda: "999"),
        ig_token=SimpleNamespace(text=lambda: SECRET))
    SettingsPage._probe_accounts(fake)
    ctrl.probe_accounts.assert_called_once_with(include_instagram=False)
    fake.yt_badge.set.assert_called_once_with("neutral", "Checking…")
    fake.ig_badge.set.assert_called_once_with("neutral", "Not tested")
    fake.ig_detail.setText.assert_called_once_with(
        "Unsaved changes. Save or test these fields.")


def test_qt_failed_instagram_probe_says_not_connected_not_not_linked():
    from app_qt import SettingsPage
    fake = SimpleNamespace(ig_badge=Mock(), ig_detail=Mock())
    SettingsPage._on_accounts(fake, "ig", False, "No usable token", "missing")
    fake.ig_badge.set.assert_called_once_with("bad", "Not connected")


def test_tk_passive_checks_paint_neutral_pending_before_results():
    import app
    runner = SimpleNamespace(start=Mock())
    fake = SimpleNamespace(
        _account_runner=lambda: runner, _youtube_connecting=False,
        yt_badge=Mock(), yt_channel_label=Mock(), ig_badge=Mock(),
        ig_detail=Mock(), _drain_account_probe=Mock())
    app.Studio._start_account_probe(fake, ("yt", "ig"), ("123", SECRET))
    for badge in (fake.yt_badge, fake.ig_badge):
        assert any(call.kwargs.get("text") == "Checking…"
                   for call in badge.configure.call_args_list)
    fake.yt_channel_label.configure.assert_called_once_with(
        text="Checking saved credentials...")


def test_tk_instagram_disconnect_clears_old_identity_detail():
    import app
    runner = cc.ProbeRunner()
    fake = SimpleNamespace(
        _account_runner=lambda: runner, ig_user=Mock(), ig_token=Mock(),
        ig_badge=Mock(), ig_detail=Mock(), _toast=Mock())
    with patch.object(reels, "save_credentials", return_value={"configured": False}):
        app.Studio._disconnect_ig(fake)
    fake.ig_detail.configure.assert_called_once_with(
        text="Instagram credentials cleared.")


def test_existing_entry_points_no_longer_compare_ready_or_unpack_results():
    root = Path(__file__).resolve().parent
    tk_source = (root / "app.py").read_text(encoding="utf-8")
    qt_source = (root / "app_qt.py").read_text(encoding="utf-8")
    controller = (root / "controller_qt.py").read_text(encoding="utf-8")
    assert 'state == "ready"' not in tk_source
    assert "self.ctrl.probe_accounts()" not in qt_source.split("def _test_ig(self):", 1)[1].split("def _test_ai", 1)[0]
    assert 'name == "youtube upload"' not in tk_source
    assert 'name == "youtube upload"' not in controller


# ---------------------------------------------------------------------------
# One credential per machine, and only an owner's own click may destroy it.
#
# Measured 2026-12-15, not theorised: every JOJO install kept its own
# <repo>/token.json, and this runner starts a fresh process per suite whose
# probe refreshes an expired grant. The owner's master token.json was rewritten
# at 05:05 today, during a battery run, while a second install sitting under
# OneDrive still held a different refresh token last touched on Nov 3. Google
# rotates the grant on every refresh, so whichever side kept the older value was
# the one that "disconnected on its own". A scope-drifted grant was also thrown
# away on load, which turned a perfectly valid login into "not linked".
# ---------------------------------------------------------------------------


def test_a_suite_run_cannot_touch_the_owner_credential(tmp_path, monkeypatch):
    monkeypatch.setenv("JOJO_TEST", "1")
    monkeypatch.setenv("JOJO_STATE_DIR", str(tmp_path))
    assert youtube._shared_oauth_dir() == tmp_path / "oauth-sandbox"
    # Planted: even with no state dir handed down, a suite run stays out of the
    # install folder -- landing there is the entire leak.
    monkeypatch.delenv("JOJO_STATE_DIR")
    sandbox = youtube._shared_oauth_dir()
    assert not sandbox.is_relative_to(youtube._BASE)


def test_real_runs_on_one_machine_share_one_token_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("JOJO_TEST", raising=False)
    monkeypatch.delenv("JOJO_OAUTH_DIR", raising=False)
    # Each branch is asserted on the machine that actually takes it; pretending
    # to be another OS breaks pathlib, and a lie is not a check.
    if os.name == "nt":
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        assert youtube._shared_oauth_dir() == tmp_path / "JOJO" / "oauth"
    elif sys.platform == "darwin":
        monkeypatch.setenv("HOME", str(tmp_path))
        assert (youtube._shared_oauth_dir()
                == tmp_path / "Library" / "Application Support" / "JOJO" / "oauth")
    else:
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
        assert youtube._shared_oauth_dir() == tmp_path / "jojo" / "oauth"
    # An explicit override wins over every branch, so a portable on a stick can
    # still keep its own grant.
    monkeypatch.setenv("JOJO_OAUTH_DIR", str(tmp_path / "elsewhere"))
    assert youtube._shared_oauth_dir() == tmp_path / "elsewhere"
    # Planted: whichever branch runs, the shared folder is never the install
    # folder -- that is the difference between one credential and N.
    monkeypatch.delenv("JOJO_OAUTH_DIR")
    assert not youtube._shared_oauth_dir().is_relative_to(youtube._BASE)


def test_a_legacy_token_moves_without_being_lost(tmp_path, monkeypatch):
    install = tmp_path / "install"
    install.mkdir()
    (install / "token.json").write_text(json.dumps({"refresh_token": "GRANT"}),
                                        encoding="utf-8")
    monkeypatch.setattr(youtube, "_BASE", install)
    dest = tmp_path / "shared" / "token.json"
    youtube._relocate_legacy_token(dest)
    assert json.loads(dest.read_text(encoding="utf-8"))["refresh_token"] == "GRANT"
    aside = list(install.glob("token.json.relocated-*"))
    assert aside, "the original grant vanished instead of being set aside"
    assert json.loads(aside[0].read_text(encoding="utf-8"))["refresh_token"] == "GRANT"

    # Planted: when the shared folder cannot be written, the login stays exactly
    # where it was. A failed migration must never cost the only credential.
    second = tmp_path / "install2"
    second.mkdir()
    (second / "token.json").write_text(json.dumps({"refresh_token": "KEEP"}),
                                       encoding="utf-8")
    monkeypatch.setattr(youtube, "_BASE", second)

    def _refuse(*args, **kwargs):
        raise OSError("volume is read-only")

    monkeypatch.setattr(youtube.shutil, "copyfile", _refuse)
    youtube._relocate_legacy_token(tmp_path / "nowhere" / "token.json")
    assert (second / "token.json").is_file()
    assert not list(second.glob("token.json.relocated-*"))


def test_a_fresher_grant_on_disk_is_adopted_not_refreshed_away(tmp_path):
    held = youtube.Credentials(token="old", refresh_token="old-refresh",
                               expiry=datetime.datetime.utcnow()
                               - datetime.timedelta(hours=1),
                               token_uri="https://example.invalid/o",
                               client_id="c", client_secret="s")
    path = tmp_path / "token.json"
    assert not youtube._adopt_newer_grant(held, str(path))  # nothing on disk yet
    path.write_text(json.dumps({"token": "new", "refresh_token": "new-refresh",
                                "expiry": (datetime.datetime.utcnow()
                                           + datetime.timedelta(hours=1))
                                           .isoformat()}), encoding="utf-8")
    assert youtube._adopt_newer_grant(held, str(path))
    assert held.token == "new" and held.refresh_token == "new-refresh"
    assert not held.expired

    # Planted: an older file must never overwrite a live credential in hand.
    live = youtube.Credentials(token="live", refresh_token="live-refresh",
                               expiry=datetime.datetime.utcnow()
                               + datetime.timedelta(hours=1),
                               token_uri="https://example.invalid/o",
                               client_id="c", client_secret="s")
    path.write_text(json.dumps({"token": "older", "refresh_token": "older-refresh",
                                "expiry": (datetime.datetime.utcnow()
                                           - datetime.timedelta(hours=1))
                                           .isoformat()}), encoding="utf-8")
    assert not youtube._adopt_newer_grant(live, str(path))
    assert live.token == "live"
    path.write_text("{not json", encoding="utf-8")
    assert not youtube._adopt_newer_grant(live, str(path))


def test_queuing_behind_the_lock_buys_a_refresh_instead_of_burning_one(tmp_path,
                                                                       monkeypatch):
    monkeypatch.setattr(youtube, "_ensure_shared_token", lambda: None)
    past = datetime.datetime.utcnow() - datetime.timedelta(minutes=1)
    later = datetime.datetime.utcnow() + datetime.timedelta(hours=1)
    path = tmp_path / "token.json"
    path.write_text(json.dumps({"token": "sibling", "refresh_token": "sibling-refresh",
                                "expiry": later.isoformat()}), encoding="utf-8")
    held = youtube.Credentials(token="mine", refresh_token="mine-refresh",
                               expiry=past, token_uri="https://example.invalid/o",
                               client_id="c", client_secret="s")

    def _never(*args, **kwargs):
        raise AssertionError("asked Google again although the file held a live grant")

    monkeypatch.setattr(youtube, "run_bounded", _never)
    youtube._refresh_credentials(held, time.monotonic() + 5, token_file=str(path))
    assert held.token == "sibling"
    assert not Path(str(path) + ".lock").exists(), "the lock was left behind"

    # Planted: with nothing newer on disk, Google IS asked -- exactly once -- and
    # the rotated grant is saved. A guard that never fires is not a guard.
    asked = []
    stale = tmp_path / "stale.json"
    stale.write_text(json.dumps({"token": "mine", "refresh_token": "mine-refresh",
                                "expiry": past.isoformat()}), encoding="utf-8")
    held.expiry = past

    def _rotate(request, *args, **kwargs):
        asked.append(request)
        held.token = "rotated"
        held.expiry = datetime.datetime.utcnow() + datetime.timedelta(hours=1)

    saved = []
    monkeypatch.setattr(youtube, "run_bounded", lambda fn, t: fn())
    monkeypatch.setattr(held, "refresh", _rotate)
    monkeypatch.setattr(youtube, "_save_credentials",
                        lambda creds, token_file=None, expected_generation=None:
                        saved.append(creds.token) or True)
    youtube._refresh_credentials(held, time.monotonic() + 5, token_file=str(stale))
    assert len(asked) == 1 and saved == ["rotated"]


def test_the_token_lock_is_cross_process_and_recovers_a_wedged_holder(tmp_path):
    token = tmp_path / "token.json"
    token.write_text("{}", encoding="utf-8")
    first = youtube._TokenFileLock(str(token))
    assert first.acquire()
    second = youtube._TokenFileLock(str(token), wait=0.2)
    assert not second.acquire(), "two processes could hold one credential at once"
    first.release()
    assert second.acquire()
    second.release()
    assert not Path(str(token) + ".lock").exists()

    # Planted: a holder that died must not freeze every later upload forever.
    stuck = Path(str(token) + ".lock")
    stuck.write_text("999999", encoding="utf-8")
    os.utime(stuck, (time.time() - 600, time.time() - 600))
    third = youtube._TokenFileLock(str(token), wait=0.5, stale=60)
    assert third.acquire(), "a crashed holder still blocks the credential"
    third.release()


def test_disconnecting_sets_the_grant_aside_rather_than_erasing_it(tmp_path,
                                                                   monkeypatch):
    token = tmp_path / "token.json"
    token.write_text(json.dumps({"refresh_token": "GRANT"}), encoding="utf-8")
    monkeypatch.setattr(youtube, "TOKEN_FILE", str(token))
    youtube.disconnect()
    assert not token.exists()
    kept = list(tmp_path.glob("token.json.dead-*"))
    assert kept, "the grant was deleted, so a wrong click is unrecoverable"
    assert json.loads(kept[0].read_text(encoding="utf-8"))["refresh_token"] == "GRANT"


def test_a_scope_drifted_grant_stays_signed_in(yt_files, monkeypatch):
    drifted = SimpleNamespace(valid=True, expired=False, refresh_token="r",
                              scopes=[youtube.SCOPES[0]])
    monkeypatch.setattr(youtube, "_ensure_shared_token", lambda: None)
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        classmethod(lambda cls, *a, **k: drifted))
    monkeypatch.setattr(youtube, "_has_scopes", lambda *_a: False)
    with patch.object(youtube.google_auth_oauthlib.flow.InstalledAppFlow,
                      "run_local_server", side_effect=AssertionError("browser opened")):
        assert youtube.get_credentials(timeout=1, allow_browser=False) is drifted

    # Planted: a credential that can neither be used nor renewed still fails
    # loudly instead of being handed back as if it worked.
    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file",
                        classmethod(lambda cls, *a, **k: SimpleNamespace(
                            valid=False, expired=True, refresh_token="", scopes=[])))
    with pytest.raises(RuntimeError):
        youtube.get_credentials(timeout=1, allow_browser=False)


def test_a_suite_run_cannot_pause_the_owners_automatic_reels(tmp_path, monkeypatch):
    install = tmp_path / "install"
    (install / "output").mkdir(parents=True)
    real = install / "output" / ".reels_health.json"
    real.write_text('{"fails": 0}', encoding="utf-8")
    monkeypatch.setattr(reels, "_BASE", install)
    monkeypatch.setenv("JOJO_STATE_DIR", str(tmp_path / "sandbox"))
    monkeypatch.setitem(sys.modules, "failreceipt",
                        SimpleNamespace(emit=lambda *a, **k: None))
    for _ in range(3):
        reels.note_reels_fail()
    sandboxed = json.loads((tmp_path / "sandbox" / ".reels_health.json")
                           .read_text(encoding="utf-8"))
    assert sandboxed.get("disabled"), "three failures did not trip the law"
    assert real.read_text(encoding="utf-8") == '{"fails": 0}', \
        "a suite run paused the owner's real Reels"
    # Planted: the file belongs to the install only when the machine itself is
    # driving. Measured 2026-12-20: `pytest test_x.py` run by hand set no
    # JOJO_STATE_DIR, and its three fixture failures braked the owner's real
    # Instagram lane -- so a suite is caged by being a suite, not by a flag
    # somebody remembered to pass.
    monkeypatch.delenv("JOJO_STATE_DIR")
    import safe_state as _SS
    monkeypatch.setattr(_SS, "test_process", lambda: False)
    assert reels._health_path() == real
    monkeypatch.setattr(_SS, "test_process", lambda: True)
    assert reels._health_path() == (install / "output" / ".suite_state"
                                   / ".reels_health.json")


def test_an_aging_instagram_token_is_renewed_rather_than_nagged(reels_state, monkeypatch):
    # Renewal writes .env, so it is forbidden under JOJO_TEST. This is the
    # owner's own machine running the real account, not a suite child.
    monkeypatch.delenv("JOJO_TEST", raising=False)
    monkeypatch.setenv("IG_USER_ID", "123")
    monkeypatch.setenv("IG_ACCESS_TOKEN", IG_SECRET)
    monkeypatch.setattr(reels, "_token_days_left", lambda token: 3)
    stored = []
    monkeypatch.setitem(sys.modules, "dotenv", SimpleNamespace(
        set_key=lambda *a, **k: stored.append(a),
        load_dotenv=lambda *a, **k: None, dotenv_values=lambda *a, **k: {}))
    transport = FakeTransport()
    result = reels.status(transport=transport)
    assert result.ok
    assert "renewed" in result.detail
    assert [call[1:] for call in stored] == [("IG_ACCESS_TOKEN", "RENEWED_TOKEN")], stored
    assert ("GET", f"{reels.HOST}/refresh_access_token") in [
        (c[0], c[1]) for c in transport.calls]
    renewals = [c for c in transport.calls if c[1].endswith("/refresh_access_token")]
    assert len(renewals) == 1, transport.calls
    assert renewals[0][2]["headers"] == {"Authorization": f"Bearer {IG_SECRET}"}
    # The law was inverted here until 2026-12-17. This line is why Instagram kept
    # dropping: the transport deleted the query parameter Meta requires on this
    # one endpoint ("The parameter access_token is required", code 100), so every
    # renewal failed and the key expired on schedule with the test suite nodding.
    assert (renewals[0][2].get("params") or {}).get("access_token") == IG_SECRET
    assert (renewals[0][2].get("params") or {}).get("grant_type") == "ig_refresh_token"
    # Planted: a probe carrying someone else's token must never store anything.
    stored.clear()
    reels.status(user_id="123", access_token="IGAAOVERRIDE",
                 transport=FakeTransport())
    assert stored == []


def test_a_suite_run_never_renews_or_stores_an_instagram_token(reels_state, monkeypatch):
    monkeypatch.setenv("JOJO_TEST", "1")
    monkeypatch.setenv("IG_USER_ID", "123")
    monkeypatch.setenv("IG_ACCESS_TOKEN", IG_SECRET)
    monkeypatch.setattr(reels, "_token_days_left", lambda token: 2)
    stored = []
    monkeypatch.setitem(sys.modules, "dotenv", SimpleNamespace(
        set_key=lambda *a, **k: stored.append(a)))
    result = reels.status(transport=FakeTransport())
    assert result.ok
    assert "mint a new one" in result.detail
    assert stored == [], "a suite run wrote the owner's .env"


def test_a_dying_instagram_token_nags_three_weeks_early(reels_state, monkeypatch):
    # Measured 2026-12-16: the key reached its 60-day end with nothing said, and
    # the reach lane was dark until someone tried to post. A dead token cannot be
    # revived by code, so the warning has to arrive while a human can still act.
    monkeypatch.setenv("JOJO_TEST", "1")
    monkeypatch.setenv("IG_USER_ID", "123")
    monkeypatch.setenv("IG_ACCESS_TOKEN", IG_SECRET)
    monkeypatch.setattr(reels, "_token_days_left", lambda token: 20)
    assert "expires in 20d" in reels.status(transport=FakeTransport()).detail
    # Planted: a key with runway stays out of the owner's way.
    monkeypatch.setattr(reels, "_token_days_left", lambda token: 40)
    _quiet = reels.status(transport=FakeTransport()).detail
    assert "expires in" not in _quiet, _quiet


def test_a_refused_renewal_leaves_the_working_token_alone(reels_state, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "GOOD_TOKEN")
    transport = FakeTransport(
        errors={"/refresh_access_token": VendorError(400, None)})
    outcome = reels.refresh_ig_token("GOOD_TOKEN", transport=transport)
    assert not outcome["ok"] and outcome["category"] == "request"
    assert "untouched" in outcome["detail"]
    assert os.environ["IG_ACCESS_TOKEN"] == "GOOD_TOKEN"


def test_a_renewal_only_asked_for_looks_is_never_stored(reels_state, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "OLD")
    stored = []
    monkeypatch.setitem(sys.modules, "dotenv", SimpleNamespace(
        set_key=lambda *a, **k: stored.append(a)))
    outcome = reels.refresh_ig_token("OLD", transport=FakeTransport(), persist=False)
    assert outcome["ok"] and outcome["token"] == "RENEWED_TOKEN"
    assert stored == []
    assert os.environ["IG_ACCESS_TOKEN"] == "OLD"
    # Planted: with no token to renew, not one request leaves the process.
    monkeypatch.setattr(reels, "creds", lambda: ("", ""))
    assert reels.refresh_ig_token("")[ "category"] == "setup-needed"


def test_a_short_lived_media_host_says_so_out_loud(monkeypatch):
    # The note answers about the owner's file, so the lazy loader has to be
    # silenced or this test measures .env instead of the function. Measured
    # 2026-12-18: green inside the battery (JOJO_TEST=1 skips the loader), red
    # when run by hand on the owner box, because media_host_note() re-read the
    # real refresh token that the two lines below had just deleted.
    monkeypatch.setattr(reels, "_ensure_env", lambda *a: None)
    monkeypatch.delenv("DROPBOX_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("DROPBOX_TOKEN", raising=False)
    assert reels.media_host_note() == ""
    monkeypatch.setenv("DROPBOX_TOKEN", "a-hand-made-four-hour-token")
    assert "~4h" in reels.media_host_note()
    # Planted: a refresh token ends the problem, and the warning ends with it.
    monkeypatch.setenv("DROPBOX_REFRESH_TOKEN", "never-expires")
    assert reels.media_host_note() == ""


# ---- the one Reels owner: auto_post -------------------------------------
# Before 2026-12-15 the post-or-queue flow lived in the Tk app's body, so the
# headless crew had no Instagram half at all. It moved here, and everything an
# unattended night can hit is exercised: a working link, a revoked one, a
# missing Dropbox, a broken cover frame, a refusing Meta, a file that fails the
# spec gate. A refusal must leave a queue entry with its reason, because a
# silently missing reel is the bug this section exists to keep dead.

class ReelsRig:
    """Every collaborator auto_post touches, with call logs and a verdict."""

    def __init__(self, monkeypatch, base, *, spec=(True, "9:16 1080x1920 ok"),
                 probe=(True, "Instagram connected", "connected"),
                 mirror="https://db/v.mp4",
                 mirror_error=None, cover="C:\\x\\cover.jpg", cover_error=None,
                 image="https://db/cover.jpg", posted="MEDIAID1", link_ok=True):
        self.base = base
        self.calls = []
        self.posted = posted
        self.pending_raise = None
        self.queue_path = base / "output" / ".reels_queue.json"
        _state = probe[2] if len(probe) > 2 else "connected"
        monkeypatch.setattr(reels, "reels_spec_check",
                            lambda path: self._log("spec", path, spec))
        monkeypatch.setattr(reels, "status",
                            lambda **kw: self._log("probe", kw,
                                                   SimpleNamespace(
                                                       ok=probe[0],
                                                       state=_state,
                                                       detail=probe[1])))
        # `progress` is the real signature now: the mirror reports each 8 MB
        # chunk so a hand-pressed post shows work instead of looking dead.
        monkeypatch.setattr(reels, "dropbox_link",
                            lambda path, progress=None: (
                                setattr(self, "mirror_progress",
                                        callable(progress))
                                or self._fallible("mirror", path,
                                                  mirror_error, mirror)))
        # A hand-typed link is only worth a post if its host serves video bytes.
        # Stubbed here so the suite stays offline; the proof itself is tested on
        # the real function below.
        monkeypatch.setattr(reels, "link_serves_video",
                            lambda url: self._log("proof", url, link_ok))
        monkeypatch.setattr(reels, "cover_for_video",
                            lambda path: self._fallible("cover", path,
                                                        cover_error, cover))
        monkeypatch.setattr(reels, "dropbox_image_link",
                            lambda path: self._log("image", path, image))
        monkeypatch.setattr(reels, "post_reel",
                            lambda url, caption, **kw: self._fallible(
                                "post", (url, caption, kw), None, self.posted))
        # The address read is a live Meta call; the rig answers it so the suite
        # stays offline, and record_reel_post is proven on its own below.
        monkeypatch.setattr(reels, "record_reel_post",
                            lambda v, m: self._log(
                                "link", (v, m),
                                "https://www.instagram.com/reel/DhBguGshfUb/"))

    def _fallible(self, step, arg, error, value):
        self.calls.append((step, arg))
        if step == "post" and self.pending_raise:
            raise self.pending_raise
        if error:
            raise error
        return value

    def _log(self, step, arg, value):
        self.calls.append((step, arg))
        return value

    def names(self):
        return [c[0] for c in self.calls]

    def post_call(self):
        """The arguments of the post attempt.

        Read by position (`calls[-1]`) until the address lookup ran after the
        post, when every assertion started judging the permalink call instead.
        """
        return next(c[1] for c in reversed(self.calls) if c[0] == "post")

    def queue(self):
        if not self.queue_path.exists():
            return []
        return json.loads(self.queue_path.read_text(encoding="utf-8"))


@pytest.fixture
def rig(tmp_path, monkeypatch):
    (tmp_path / "output").mkdir()
    monkeypatch.setattr(reels, "_BASE", tmp_path)

    def build(**over):
        r = ReelsRig(monkeypatch, tmp_path, **over)
        r.pending_raise = None
        return r
    return build


def test_auto_post_happy_path_mirrors_covers_and_posts(rig):
    r = rig()
    out = reels.auto_post("C:\\v\\my-reel.mp4")
    # The address is part of the answer, not a bonus: measured 2026-12-18 the
    # console logged "[Reels] drained: <name>" with no link, so a post that worked
    # could not be opened, checked, or believed from the machine that made it.
    assert out.startswith("posted: MEDIAID1")
    assert "instagram.com/reel/" in out
    assert reels.post_link_of(out).startswith("https://www.instagram.com/reel/")
    # The cover frame and its upload now run beside the mirror instead of after
    # it, so their order against "mirror" is a race by design; what must never
    # move is that the spec gate comes first and nothing posts before the link.
    assert sorted(r.names()) == sorted(["spec", "probe", "mirror", "cover",
                                        "image", "post", "link"]), r.names()
    assert r.names()[0] == "spec"
    assert r.names().index("mirror") < r.names().index("post")
    url, caption, kw = r.post_call()
    assert url == "https://db/v.mp4" and caption == "my-reel"
    assert kw == {"cover_url": "https://db/cover.jpg", "automatic": True}
    assert r.queue() == []


def test_auto_post_uses_a_public_mp4_link_it_was_given(rig):
    r = rig()
    assert reels.auto_post("C:\\v\\x.mp4", reels_url="https://cdn/y.MP4?sig=1"
                           ).startswith("posted:")
    assert "mirror" not in r.names()
    assert r.post_call()[0] == "https://cdn/y.MP4?sig=1"


def test_auto_post_ignores_a_link_that_is_not_the_file(rig):
    r = rig()
    reels.auto_post("C:\\v\\x.mp4", reels_url="https://instagram.com/reel/abc")
    assert "mirror" in r.names(), "a page link is not a file Meta can pull"


def test_auto_post_refuses_a_box_link_that_serves_no_bytes(rig):
    """PLANTED: a Dropbox *preview* address ends in `.mp4` too.

    Measured 2026-12-19 08:58 and 2026-12-20 02:30: the reel lane died on
    `Media container creation failed: 9007` -- Meta's only words for "I could not
    read your link", naming neither the link nor its host -- and the file had been
    handed over from a link whose suffix was the one thing checked. The box is still
    honoured when its host really serves video; when it does not, the file is
    mirrored and the post is spent on a link that works.
    """
    r = rig(link_ok=False)
    out = reels.auto_post("C:\\v\\x.mp4",
                          reels_url="https://www.dropbox.com/s/abc/x.mp4?dl=0")
    assert out.startswith("posted:"), out
    assert "mirror" in r.names(), "an unreadable link must never reach Meta"
    assert r.post_call()[0] == "https://db/v.mp4"


def test_a_link_is_proven_by_bytes_not_by_its_suffix(monkeypatch):
    """The proof asks the host what it serves; a preview page answers html."""
    class _Resp:
        def __init__(self, status, ctype):
            self.status_code = status
            self.headers = {"Content-Type": ctype}

        def close(self):
            pass

    def fake_get(url, **kw):
        fake_get.seen = url
        return _Resp(200, getattr(fake_get, "ctype", "text/html"))

    fake_get.ctype = "text/html"
    monkeypatch.setattr(reels.requests, "get", fake_get)
    assert reels.link_serves_video("https://www.dropbox.com/s/abc/x.mp4?dl=0") is False
    fake_get.ctype = "video/mp4"
    assert reels.link_serves_video("https://cdn.example/x.mp4") is True
    # An address that does not even end in the container is refused without a call.
    monkeypatch.setattr(reels.requests, "get",
                        lambda *a, **k: pytest.fail("probed a non-mp4 link"))
    assert reels.link_serves_video("https://cdn.example/x.m4a") is False
    assert reels.link_serves_video("") is False


def test_a_dead_media_host_reads_as_plumbing_not_as_a_verdict(tmp_path, monkeypatch):
    """A link the host will not serve is weather; Meta refusing the file is not.

    Measured 2026-12-20: `DROPBOX_TOKEN is not configured` filed three strikes as
    "refused", so the lane waited for a hand press while Instagram was healthy and
    its token had 57 days left on it.
    """
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    for _ in range(2):
        reels.note_reels_fail("held reel got no public link: "
                              "DROPBOX_TOKEN is not configured")
    assert reels._reels_health()["last_kind"] == "weather"
    reels._save_reels_health({})
    reels.note_reels_fail("Media container creation failed: 9007")
    assert reels._reels_health()["last_kind"] == "refused"


def test_a_suite_cannot_brake_the_owners_reel_lane(tmp_path, monkeypatch):
    """Live state is off-limits to a suite however it was launched.

    run_tests.py points JOJO_STATE_DIR at a temp folder, but `pytest test_x.py` run
    by hand sets nothing, and that is how the reel brake got tripped by fixture
    failures this week.
    """
    import safe_state as SS
    monkeypatch.delenv("JOJO_STATE_DIR", raising=False)
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    live = tmp_path / "output" / ".reels_health.json"
    live.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(SS, "test_process", lambda: True)
    reels._save_reels_health({"fails": 3, "disabled": True})
    assert not live.exists(), "a fixture strike wrote the live brake"
    assert reels._health_path().parent == tmp_path / "output" / ".suite_state"
    monkeypatch.setattr(SS, "test_process", lambda: False)
    assert reels._health_path() == live, "the machine's own brake must stay readable"


def test_a_strike_a_suite_filed_is_not_metas_verdict(monkeypatch):
    """The ledger predates the cage and still holds fixture strikes."""
    import failreceipt as _fr
    monkeypatch.setattr(_fr, "faults", lambda *a, **k: [
        {"provider": "reels", "error": "3 post failures: auto-disabled"},
        {"provider": "reels", "error": "held reel post died: 9007",
         "error_class": "other", "test": True},
        {"provider": "reels", "error": "connection reset by peer",
         "error_class": "timeout"},
    ])
    assert reels.reels_fail_kind({"disabled": True,
                                  "last_fail": time.time()}) == "weather"


def test_a_background_lane_cannot_hijack_the_machine_into_a_login(
        yt_files, monkeypatch):
    """PLANTED: the hang that ate five minutes of a suite.

    Measured 2026-12-20: get_credentials defaulted to allow_browser=True, so a
    read-only lane with no usable grant (today_plan -> _lead_niche ->
    niche_views:154) opened an OAuth window and waited for a click nobody was
    watching. A night run must cost one refused row with a named reason.
    """
    yt_files.unlink()
    with patch.object(
            youtube.google_auth_oauthlib.flow.InstalledAppFlow,
            "from_client_secrets_file",
            side_effect=AssertionError("a login window opened on the owner")):
        with pytest.raises(RuntimeError, match="Connect YouTube"):
            youtube.get_credentials(timeout=1)


def test_the_connect_door_needs_only_its_own_flag(yt_files, monkeypatch):
    """force_browser means the browser, or Settings -> Connect YouTube is a lie."""
    granted = creds()
    flow = Mock()
    flow.run_local_server.return_value = granted
    with patch.object(youtube.google_auth_oauthlib.flow.InstalledAppFlow,
                      "from_client_secrets_file", return_value=flow), \
            patch.object(youtube, "_save_credentials", return_value=True):
        assert youtube.get_credentials(force_browser=True, timeout=1) is granted
    flow.run_local_server.assert_called_once()


def test_the_setup_wizard_doors_still_open_a_browser(monkeypatch):
    """The two doors with a person in front of them ask for consent by name."""
    import io as _io
    for fname in ("first_run.py", "wizard_qt.py"):
        src = _io.open(fname, encoding="utf-8").read()
        assert "force_browser=True" in src, fname


def test_auto_post_queues_a_file_that_fails_the_spec_gate(rig):
    r = rig(spec=(False, "aspect 16:9 is not 9:16"))
    out = reels.auto_post("C:\\v\\wide.mp4")
    assert out == "queued: spec mismatch (aspect 16:9 is not 9:16)"
    assert r.names() == ["spec"], "a file Meta would reject must not burn a probe"
    entry = r.queue()[0]
    assert entry["video"] == "C:\\v\\wide.mp4"
    assert entry["reason"] == "aspect 16:9 is not 9:16" and entry["time"]


def test_auto_post_queues_on_a_revoked_token_with_that_reason(rig):
    r = rig(probe=(False, "Instagram authorization was rejected; "
                          "reconnect explicitly."))
    out = reels.auto_post("C:\\v\\tonight.mp4")
    assert "reconnect explicitly" in out and out.startswith("queued:")
    assert r.names() == ["spec", "probe"]
    assert r.queue()[0]["reason"] == ("Instagram authorization was rejected; "
                                      "reconnect explicitly.")


def test_auto_post_posts_on_unproven_scope_instead_of_queuing_forever(rig):
    """PLANTED: the crew is the lane that never posted, so it posts now.

    Measured 2026-12-16 on the live account: identity verified as
    @jojo1money1tips, /me/permissions silent, a Shorts-ready 1080x1920 file and a
    working public link -- and the headless path answered "queued: Instagram not
    linked", because it refused on the same state the on-screen button accepts.
    A queue that only drains when a read-only endpoint changes its mind never
    drains. Meta's publish call is the probe that settles it.
    """
    r = rig(probe=(False, "Publishing is unverified; required permissions: "
                          "instagram_business_content_publish", "identity-only"))
    out = reels.auto_post("C:\\v\\wing.mp4")
    assert out.startswith("posted:"), out
    assert "post" in r.names() and r.queue() == []


def test_auto_post_still_queues_when_meta_named_the_missing_scope(rig):
    """PLANTED: an answered refusal is a reason, and the queue keeps it."""
    r = rig(probe=(False, "Missing permissions: "
                          "instagram_business_content_publish",
                   "insufficient-scope"))
    out = reels.auto_post("C:\\v\\wing.mp4")
    assert out.startswith("queued:") and "content_publish" in out
    assert "post" not in r.names() and r.queue()[0]["video"] == "C:\\v\\wing.mp4"


def test_auto_post_queues_when_no_public_link_exists(rig):
    r = rig(mirror_error=RuntimeError("DROPBOX_TOKEN is not configured"))
    out = reels.auto_post("C:\\v\\x.mp4")
    assert out == "queued: no public link (DROPBOX_TOKEN is not configured)"
    assert r.queue()[0]["reason"] == "DROPBOX_TOKEN is not configured"
    assert "post" not in r.names()


def test_auto_post_posts_anything_it_can_without_a_cover_frame(rig):
    r = rig(cover_error=RuntimeError("ffmpeg missing"))
    assert reels.auto_post("C:\\v\\x.mp4").startswith("posted:")
    assert r.post_call()[2]["cover_url"] is None


def test_auto_post_without_a_cover_file_skips_the_image_mirror(rig):
    r = rig(cover=None)
    assert reels.auto_post("C:\\v\\x.mp4").startswith("posted:")
    assert "image" not in r.names()


def test_auto_post_queues_a_refusal_from_meta_and_never_raises(rig):
    r = rig()
    r.pending_raise = RuntimeError("Media container creation failed: 9007")
    out = reels.auto_post("C:\\v\\x.mp4")
    assert out.startswith("queued:") and "9007" in out
    assert r.queue()[0]["reason"] == "Media container creation failed: 9007"


def test_a_reel_that_went_public_leaves_the_waiting_list(rig):
    """PLANTED: a posted row used to stay in the queue forever.

    Measured 2026-12-18: auto_post records the permalink and never touches the
    row, so every hand that posts directly — the Library "post this one" button,
    "Post now", the crew — left a live reel listed as waiting. The row has to go
    with the success, not with whichever caller happens to rewrite the file.
    """
    r = rig()
    r.queue_path.write_text(json.dumps(
        [{"video": "C:\\v\\x.mp4", "title": "x", "reason": "was linked",
          "time": "2026-12-17 09:00"},
         {"video": "C:\\v\\other.mp4", "title": "other", "reason": "still held",
          "time": "2026-12-17 09:01"}]), encoding="utf-8")
    assert reels.auto_post("C:\\v\\x.mp4").startswith("posted:")
    assert [e["video"] for e in r.queue()] == ["C:\\v\\other.mp4"]
    assert list((r.base / "output").glob(".reels_queue.json.bak-*")), \
        "a whole-file rewrite with no copy is how this owner lost history once"


def test_a_post_with_nothing_to_forget_leaves_the_queue_alone(rig):
    """The removal may not invent a file or rewrite an untouched one."""
    r = rig()
    assert reels.dequeue_reels("C:\\v\\x.mp4") == 0
    assert not r.queue_path.exists()
    r.queue_path.write_text(json.dumps(
        [{"video": "C:\\v\\other.mp4", "title": "o", "reason": "held",
          "time": "2026-12-17 09:00"}]), encoding="utf-8")
    before = r.queue_path.read_bytes()
    assert reels.dequeue_reels("C:\\v\\gone.mp4") == 0
    assert r.queue_path.read_bytes() == before


def test_an_owners_click_is_not_locked_out_by_the_failure_brake(rig, monkeypatch):
    """The brake stops the night, never the person holding the reel.

    Three refusals set ``disabled`` and only a successful post clears it, while
    every automatic post refuses itself first -- so on the shipped app, which has
    no "Post Last Reel" button anywhere, the lane could never restart. Measured
    2026-12-18: the refusal told him to press a control from the retired Tk build.
    """
    monkeypatch.setattr(reels, "_reels_health",
                        lambda: {"disabled": True, "fails": 3})
    r = rig()
    reels.auto_post("C:\\v\\night.mp4")
    assert r.post_call()[2]["automatic"] is True, \
        "an unattended call must still meet the brake"
    reels.auto_post("C:\\v\\hand.mp4", force=True)
    assert r.post_call()[2]["automatic"] is False, \
        "a click on a named reel is the judgement the brake waits for"


# ---- where did the reel land? -------------------------------------------
# Measured 2026-12-16, minutes after the first headless reel went public: the
# post worked, and the repo could not say where the video was. Not one file in
# this machine had ever read the word "permalink".


def test_a_posted_reel_leaves_its_address_on_the_file(reels_state, tmp_path,
                                                     monkeypatch):
    # Meta is asked, so Meta is answered here: the permalink comes from the
    # transport, never from whatever token this machine happens to hold.
    monkeypatch.setattr(reels, "creds", lambda: ("UID123", IG_SECRET))
    vid = tmp_path / "wing_final.mp4"
    vid.write_bytes(b"")
    side = tmp_path / "wing_final.mp4.meta.json"
    side.write_text(json.dumps({"title": "W", "upload": {"status": "shipped",
                                                        "video_id": "xiBT"}}),
                    encoding="utf-8")
    transport = FakeTransport(media={"id": "18460312525122176",
                                     "permalink": "https://www.instagram.com/"
                                                  "reel/DhBguGshfUb/"})
    link = reels.record_reel_post(str(vid), "18460312525122176",
                                 transport=transport)
    assert link == ("https://www.instagram.com/reel/DhBguGshfUb/"), link
    got = json.loads(side.read_text(encoding="utf-8"))
    assert got["instagram"]["permalink"] == link
    assert got["instagram"]["media_id"] == "18460312525122176"
    assert got["instagram"]["time"]
    assert got["upload"]["video_id"] == "xiBT", "the stamp adds, never rewrites"


def test_a_reel_of_a_file_with_no_sidecar_invents_no_record(reels_state,
                                                            tmp_path,
                                                            monkeypatch):
    monkeypatch.setattr(reels, "creds", lambda: ("UID123", IG_SECRET))
    vid = tmp_path / "loose.mp4"
    vid.write_bytes(b"")
    transport = FakeTransport(media={"id": "77", "permalink": "https://ig/77"})
    assert reels.record_reel_post(str(vid), "77", transport=transport) == "https://ig/77"
    assert not (tmp_path / "loose.mp4.meta.json").exists()
    # Still no sidecar -- but the post itself is not lost with it. Measured
    # 2026-12-18: exactly this file shape (a finished reel with no .meta.json) is
    # how one film ended up public twice.
    assert "https://ig/77" in reels.reel_is_live(str(vid))


def test_the_waiting_list_cannot_hold_a_film_that_is_already_public(reels_state,
                                                                    tmp_path,
                                                                    monkeypatch):
    """The hole that published one reel twice, closed at all three doors."""
    monkeypatch.setattr(reels, "_reel_window_closed", lambda: "")
    vid = tmp_path / "twice_final.mp4"
    vid.write_bytes(b"x")
    out = tmp_path / "output"
    out.mkdir(exist_ok=True)
    qf = out / ".reels_queue.json"
    qf.write_text(json.dumps([{"video": str(vid), "title": "twice",
                                "reason": "old", "time": "2026-12-18 22:00"}]),
                  encoding="utf-8")
    reels.note_public(str(vid), "M1", "https://www.instagram.com/reel/DUP/")
    assert "DUP" in reels.reel_is_live(str(vid))

    # Door 1: the hand press. Not a mirror, not an upload, not a post.
    r = ReelsRig(monkeypatch, tmp_path)
    r.pending_raise = None
    said = []
    got = reels.auto_post(str(vid), log=said.append, force=True)
    assert got.startswith("already public:") and "DUP" in got
    assert r.names() == [], f"a published film must not touch the network: {r.names()}"
    assert qf.exists() and json.loads(qf.read_text(encoding="utf-8")) == []
    assert any("already public" in s for s in said)

    # Door 2: the unattended drain says the address instead of a bare name.
    qf.write_text(json.dumps([{"video": str(vid), "title": "twice",
                                "reason": "old", "time": "2026-12-18 22:00"}]),
                  encoding="utf-8")
    lines = []
    assert "1 posted" not in reels.drain_queue(limit=3, log=lines.append)
    assert json.loads(qf.read_text(encoding="utf-8")) == []
    assert any("already public" in s for s in lines)

    # Door 3: the walk that counts the list finds nothing waiting.
    qf.write_text(json.dumps([{"video": str(vid), "title": "twice",
                                "reason": "old", "time": "2026-12-18 22:00"}]),
                  encoding="utf-8")
    assert "already public" in reels.reconcile_queue()
    assert json.loads(qf.read_text(encoding="utf-8")) == []


def test_a_september_film_queued_today_is_not_called_fresh(reels_state, tmp_path):
    """The age law reads the file's birthday, not the minute it was noticed.

    Measured 2026-12-18: a short rendered 2026-09-14 was queued at 21:50 and
    stamped 21:50, so REEL_FRESH_DAYS called a three-month-old film fresh and the
    unattended drain was cleared to publish something no one had judged.
    """
    import os as _os
    import time as _t
    vid = tmp_path / "old_final.mp4"
    vid.write_bytes(b"x")
    _back = _t.time() - 60 * 86400
    _os.utime(str(vid), (_back, _back))
    reels.queue_for_reels(str(vid), "old", "Instagram not linked")
    rows = reels.read_queue()
    assert len(rows) == 1
    age = reels.reel_age_days(rows[0])
    assert age is not None and age > reels.REEL_FRESH_DAYS, rows
    assert str(rows[0]["time"]).startswith("2026-"), rows
    # A file made this hour is still fresh, so the brake has no teeth on new work.
    new = tmp_path / "new_final.mp4"
    new.write_bytes(b"x")
    reels.queue_for_reels(str(new), "new", "Instagram not linked")
    fresh = [e for e in reels.read_queue() if e["video"] == str(new)]
    assert reels.reel_age_days(fresh[0]) < 1.0, fresh


def test_a_silent_meta_still_leaves_the_media_id_behind(reels_state, tmp_path):
    """An id is not nothing: it is what a later read can chase."""
    vid = tmp_path / "quiet_final.mp4"
    vid.write_bytes(b"")
    side = tmp_path / "quiet_final.mp4.meta.json"
    side.write_text(json.dumps({"title": "Q"}), encoding="utf-8")
    transport = FakeTransport(errors={"/77": VendorError(400)})
    assert reels.record_reel_post(str(vid), "77", transport=transport) == ""
    got = json.loads(side.read_text(encoding="utf-8"))
    assert got["instagram"] == {"media_id": "77", "permalink": "",
                               "time": got["instagram"]["time"]}


def test_an_empty_media_id_records_nothing_at_all(reels_state, tmp_path):
    vid = tmp_path / "none_final.mp4"
    vid.write_bytes(b"")
    side = tmp_path / "none_final.mp4.meta.json"
    side.write_text(json.dumps({"title": "N"}), encoding="utf-8")
    transport = FakeTransport()
    assert reels.record_reel_post(str(vid), "", transport=transport) == ""
    assert "instagram" not in json.loads(side.read_text(encoding="utf-8"))
    assert not transport.calls


def test_auto_post_without_a_file_says_so_and_asks_nothing(rig):
    r = rig()
    assert reels.auto_post("") == "no file to post"
    assert r.names() == [] and r.queue() == []


def test_auto_post_reads_the_title_it_shipped_with(rig, tmp_path):
    r = rig()
    video = tmp_path / "beat-ai.mp4"
    video.write_bytes(b"x")
    # The sidecar the pipeline actually writes: main.py:3584 names it
    # "<video>.meta.json", stem-and-extension included.
    (tmp_path / "beat-ai.mp4.meta.json").write_text(json.dumps(
        {"title": "5 Ways To Beat AI", "description": "Save this."}),
        encoding="utf-8")
    reels.auto_post(str(video))
    # The law is WHICH TITLE the caption speaks, not its exact text: 2026-12-16
    # moved the caption into reels_engine.ig_caption, because the raw YouTube
    # description is not an Instagram caption (it shipped a wall of unclickable
    # source links and no hashtag). So the shipped title must still LEAD the
    # caption -- a file stem would fail here -- and the description's own line
    # must still be inside it.
    _cap = r.post_call()[1]
    assert _cap.startswith("5 Ways To Beat AI"), _cap[:80]
    assert "Save this." in _cap, _cap[:80]


def test_auto_post_without_a_sidecar_still_speaks(rig, tmp_path):
    r = rig()
    video = tmp_path / "no-meta.mp4"
    video.write_bytes(b"x")
    assert reels.auto_post(str(video)).startswith("posted:")
    assert r.post_call()[1] == "no-meta", "the file name is the honest fallback"


def test_auto_post_carries_its_log_and_survives_a_missing_one(rig):
    rig()
    lines = []
    reels.auto_post("C:\\v\\x.mp4", log=lines.append)
    assert any("mirroring to Dropbox" in l for l in lines)
    # The line names the place the reel lives, not just a number to grep for.
    assert any("posted!" in l and "instagram.com/reel/" in l for l in lines), lines
    # The CLI passes no log at all: the flow must not need an audience.
    assert reels.auto_post("C:\\v\\x.mp4", log=None).startswith("posted:")


def test_a_post_without_an_address_still_names_what_it_created(rig,
                                                               monkeypatch):
    """PLANTED: Meta can hand back a media id and stay silent on the link.

    An empty permalink must not become an empty receipt -- the id is what a
    later read chases, so the log says it.
    """
    rig()
    monkeypatch.setattr(reels, "record_reel_post", lambda v, m: "")
    lines = []
    assert reels.auto_post("C:\\v\\x.mp4", log=lines.append) == "posted: MEDIAID1"
    assert any("posted! media id MEDIAID1" in l for l in lines), lines


def test_the_reels_leg_is_wired_once_and_reused(monkeypatch, tmp_path):
    """One owner, called by both halves of the machine. Measured 2026-12-15:
    the app had the flow, the CLI had none -- so a batch night posted nothing
    to Instagram and left no note that it had tried."""
    main_src = (Path(reels.__file__).parent / "main.py").read_text(encoding="utf-8")
    app_src = (Path(reels.__file__).parent / "app.py").read_text(encoding="utf-8")
    assert main_src.count("from reels_engine import auto_post") == 1, \
        "main.py reaches Instagram through _reel_leg and nowhere else"
    _tree = ast.parse(main_src)
    for _fn in ("stage_merge", "batch_run", "batch_file"):
        _node = next((n for n in _tree.body if isinstance(n, (ast.FunctionDef,
                                                              ast.AsyncFunctionDef))
                      and n.name == _fn), None)
        assert _node is not None, f"main.py lost {_fn}"
        assert any(getattr(c.func, "id", "") == "_reel_leg"
                   for c in ast.walk(_node) if isinstance(c, ast.Call)), \
            f"{_fn} no longer hands its finished file to Reels"
    assert "reels_upload: bool = False" in main_src
    assert 'reels_upload=bool(cfg.get("reels_upload", False))' in main_src
    assert "from reels_engine import auto_post" in app_src
    body = app_src.split("def _auto_reel", 1)[1].split("\n    def ", 1)[0]
    assert "post_reel(" not in body, "the app kept a private copy of the flow"


# ---- the Reels queue that nothing used to read ---------------------------
# Measured 2026-12-15 before drain_queue existed: `grep -rn .reels_queue
# app.py controller_qt.py app_qt.py reels_engine.py` showed one READER (a
# dashboard tile counting entries) and no shipper. Eight reels queued in
# September were still waiting in December. These checks are the drain.

def _write_queue(base, entries):
    (base / "output").mkdir(exist_ok=True)
    # queue_for_reels never writes an undated row, so the fixture stamps one unless
    # the test is specifically about a row that cannot say when it waited.
    stamped = [dict(e, time=time.strftime("%Y-%m-%d %H:%M"))
               if isinstance(e, dict) and "time" not in e else e for e in entries]
    (base / "output" / ".reels_queue.json").write_text(
        json.dumps(stamped), encoding="utf-8")


def _queue_file(base):
    p = base / "output" / ".reels_queue.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


@pytest.fixture
def drain(tmp_path, monkeypatch):
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    # The owner's silence window is real (00:00-05:00) and the drain honors it, so
    # every test in this section failed between midnight and five for the last week
    # -- measured 2026-12-19 at 00:05, seven red lines reading "quiet hours ...
    # still waiting" instead of the queue's own answer. The window is proven by its
    # own test below; the drain tests measure the drain.
    monkeypatch.setattr(reels, "_reel_window_closed", lambda: "")
    hits = []

    def build(probe=(True, "Instagram connected"), lines=None, files=None):
        monkeypatch.setattr(reels, "status", lambda **kw: SimpleNamespace(
            ok=probe[0], detail=probe[1]))

        def fake_post(video, reels_url="", log=None):
            hits.append(video)
            return (lines or {}).get(video, "posted: MEDIA")
        monkeypatch.setattr(reels, "auto_post", fake_post)
        for name in (files if files is not None else ["a.mp4", "b.mp4", "c.mp4"]):
            (tmp_path / name).write_bytes(b"x")
        return hits
    return build


def test_drain_of_an_empty_queue_claims_nothing(drain):
    assert reels.drain_queue() == "reels queue empty"


def test_the_silence_window_holds_the_reels_drain_and_says_so(drain, tmp_path,
                                                              monkeypatch):
    """The owner's 00:00-05:00 law applies to Instagram too, and it is not quiet.

    Measured 2026-12-18 the YouTube door honored the window while the Reels door
    published at 00:11. The gate itself had no test at all, which is how seven
    drain tests went red at midnight on 2026-12-19 without anyone noticing the
    law they were stepping on.
    """
    _write_queue(tmp_path, [{"video": str(tmp_path / n), "title": n,
                             "reason": "waiting",
                             "time": "2026-12-19 21:00"}
                            for n in ("a.mp4", "b.mp4", "c.mp4")])
    for n in ("a.mp4", "b.mp4", "c.mp4"):
        (tmp_path / n).write_bytes(b"x")
    monkeypatch.setattr(reels, "_reel_window_closed",
                        lambda: "quiet hours 00:00-05:00")
    out = reels.drain_queue(limit=5)
    assert "quiet hours 00:00-05:00" in out, out
    assert "nothing tried" in out, out
    rows = _queue_file(tmp_path)
    assert len(rows) == 3, f"the window must hold every row, not eat one: {rows}"


def test_drain_never_hammers_a_dead_link(drain, tmp_path):
    hits = drain(probe=(False, "Instagram authorization was rejected"))
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A",
                             "reason": "old"},
                            {"video": str(tmp_path / "b.mp4"), "title": "B",
                             "reason": "old"}])
    out = reels.drain_queue()
    assert out == "2 reels still waiting: Instagram authorization was rejected"
    assert hits == [], "requests left the box while Instagram was refusing"
    assert all(e["reason"] == "old" for e in _queue_file(tmp_path))


def test_drain_posts_oldest_first_and_drops_them(drain, tmp_path):
    hits = drain()
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A"},
                            {"video": str(tmp_path / "b.mp4"), "title": "B"}])
    assert reels.drain_queue() == "2 posted, 0 still waiting"
    assert hits == [str(tmp_path / "a.mp4"), str(tmp_path / "b.mp4")]
    assert _queue_file(tmp_path) == []


def test_drain_stops_at_the_first_refusal_and_keeps_its_reason(drain, tmp_path):
    hits = drain(lines={str(tmp_path / "b.mp4"): "queued: no public link (no DROPBOX)"})
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A"},
                            {"video": str(tmp_path / "b.mp4"), "title": "B",
                             "reason": "stale"},
                            {"video": str(tmp_path / "c.mp4"), "title": "C"}])
    out = reels.drain_queue()
    assert out.startswith("1 posted, 2 still waiting")
    assert "no public link" in out
    assert hits == [str(tmp_path / "a.mp4"), str(tmp_path / "b.mp4")], \
        "a refusal must end the run, not continue into the same wall"
    kept = {e["video"]: e.get("reason", "") for e in _queue_file(tmp_path)}
    assert "no public link" in kept[str(tmp_path / "b.mp4")]
    assert str(tmp_path / "c.mp4") in kept, "an untried reel stays queued"


def test_drain_respects_its_limit(drain, tmp_path):
    hits = drain()
    _write_queue(tmp_path, [{"video": str(tmp_path / n), "title": n}
                            for n in ("a.mp4", "b.mp4", "c.mp4")])
    assert reels.drain_queue(limit=2).startswith("2 posted")
    assert hits == [str(tmp_path / "a.mp4"), str(tmp_path / "b.mp4")]
    assert [e["video"] for e in _queue_file(tmp_path)] == [str(tmp_path / "c.mp4")]


def test_drain_drops_a_reel_whose_file_is_gone_and_says_so(drain, tmp_path):
    hits = drain(files=["a.mp4"])
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A"},
                            {"video": str(tmp_path / "ghost.mp4"), "title": "G"}])
    out = reels.drain_queue()
    assert "1 posted" in out and "file gone" in out
    assert hits == [str(tmp_path / "a.mp4")]
    assert _queue_file(tmp_path) == []


def test_drain_refuses_a_damaged_queue_instead_of_calling_it_empty(tmp_path,
                                                                   monkeypatch):
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    monkeypatch.setattr(reels, "_reel_window_closed", lambda: "")
    _write_queue(tmp_path, "not a list")
    (tmp_path / "output" / ".reels_queue.json").write_text("{broken",
                                                           encoding="utf-8")
    assert reels.drain_queue() == ("reels queue unreadable — not draining, "
                                   "not forgiving")
    assert (tmp_path / "output" / ".reels_queue.json").read_text(
        encoding="utf-8") == "{broken"


def test_a_queue_of_rubbish_is_called_damaged_not_empty(tmp_path, monkeypatch):
    """An entry that names no file is a broken file, not a quiet night. Calling it
    "empty" lets the scheduled door exit green with every reel stranded, and the
    main.py gate trusts exactly that word."""
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    monkeypatch.setattr(reels, "_reel_window_closed", lambda: "")
    monkeypatch.setattr(reels, "status",
                        lambda **kw: pytest.fail("probed a queue it refused"))
    _write_queue(tmp_path, [{"title": "no file"}, 3, None])
    assert reels.drain_queue() == ("reels queue damaged — no entry names a file, "
                                   "not draining, not forgiving")
    assert (tmp_path / "output" / ".reels_queue.json").read_text(
        encoding="utf-8").startswith('[{"title"')
    # Valid JSON of the wrong shape (an object, a bare string) is the same
    # damage: nothing was queued, the writer was interrupted.
    (tmp_path / "output" / ".reels_queue.json").write_text('{"a": 1}',
                                                           encoding="utf-8")
    assert reels.drain_queue() == ("reels queue unreadable — not draining, "
                                   "not forgiving")
    (tmp_path / "output" / ".reels_queue.json").write_text('"nope"',
                                                           encoding="utf-8")
    assert reels.drain_queue() == ("reels queue unreadable — not draining, "
                                   "not forgiving")
    assert (tmp_path / "output" / ".reels_queue.json").read_text(
        encoding="utf-8") == '"nope"', "a refused queue is never rewritten"


def test_a_drain_that_emptied_the_queue_reads_as_success(drain, tmp_path):
    """The door's green signal is "<n> posted", so a queue cleaned of a file that
    no longer exists has to read the same way a shipment does."""
    hits = drain(files=["a.mp4"])
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A"},
                            {"video": str(tmp_path / "ghost.mp4"), "title": "G"}])
    out = reels.drain_queue()
    assert re.match(r"^(\d+) posted", out), out
    assert hits == [str(tmp_path / "a.mp4")]
    assert out.endswith("0 still waiting — file gone: " + str(tmp_path / "ghost.mp4"))
    assert _queue_file(tmp_path) == []


def test_a_stuck_queue_never_wears_the_green_line(drain, tmp_path):
    """PLANTED contract: if a refusal path started with "<n> posted", the scheduled
    door would exit 0 on a night that shipped nothing. Every way this drain can
    fail has to read as failure to main.py's gate."""
    hits = drain(probe=(False, "Instagram authorization was rejected"))
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A"}])
    dead = reels.drain_queue()
    _write_queue(tmp_path, [{"title": "no file at all"}])
    damaged = reels.drain_queue()
    (tmp_path / "output" / ".reels_queue.json").write_text("{broken", encoding="utf-8")
    unreadable = reels.drain_queue()
    for line in (dead, damaged, unreadable):
        assert not re.match(r"^(\d+) posted", line), line
    assert hits == [], "the queue was probed even though every path refused"


def test_read_queue_tolerates_rubbish(drain, tmp_path):
    assert reels.read_queue() == []
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4")}, "junk",
                            {"no_video": True}])
    assert len(reels.read_queue()) == 1
    (tmp_path / "output" / ".reels_queue.json").write_text("[", encoding="utf-8")
    assert reels.read_queue() == []


def test_a_failed_write_leaves_the_queue_exactly_as_it_was(drain, tmp_path,
                                                           monkeypatch):
    drain()
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A"}])
    before = (tmp_path / "output" / ".reels_queue.json").read_text(
        encoding="utf-8")

    real = Path.write_text

    def boom(self, *a, **k):
        if str(self).endswith(".reels_queue.json"):
            raise OSError("disk gone")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", boom)
    out = reels.drain_queue()
    assert "drain wrote nothing" in out and "queue intact" in out
    assert (tmp_path / "output" / ".reels_queue.json").read_text(
        encoding="utf-8") == before


def test_a_five_week_old_reel_is_not_posted_because_its_turn_came_up(drain, tmp_path):
    """PLANTED: the freshness law on the Reels queue, added the day the probe opened.

    Measured 2026-12-17: output/.reels_queue.json held six rows, five stamped
    September with "Instagram not linked" -- parked before the key existed and never
    judged since. Fixing the probe made every one of them publishable on the next
    scheduled drain, which is five old shorts landing on the owner's feed with no eye
    on any of them: the same class of failure as the 05:06 uploads he had to watch
    and rage about. Unjudged means it waits, and the wait is named.
    """
    old = (datetime.datetime.now() - datetime.timedelta(days=41)
           ).strftime("%Y-%m-%d %H:%M")
    hits = drain()
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A",
                             "time": old, "reason": "Instagram not linked"}])
    out = reels.drain_queue()
    assert out.startswith("0 posted, 1 reel too old to post unjudged"), out
    # main.py's gate: green only when "<n> posted" with n > 0.
    assert not int(re.match(r"^(\d+) posted", out).group(1)), out
    assert hits == [], "an unjudged row must not reach the network"
    assert [e["time"] for e in _queue_file(tmp_path)] == [old], "row stays in the file"


def test_a_fresh_reel_ships_while_the_old_ones_wait(drain, tmp_path):
    """PLANTED: the law parks the stale rows, it does not park the night."""
    old = (datetime.datetime.now() - datetime.timedelta(days=41)
           ).strftime("%Y-%m-%d %H:%M")
    hits = drain()
    _write_queue(tmp_path, [{"video": str(tmp_path / "old.mp4"), "title": "O",
                             "time": old},
                            {"video": str(tmp_path / "a.mp4"), "title": "A"}])
    out = reels.drain_queue()
    assert out.startswith("1 posted"), out
    assert hits == [str(tmp_path / "a.mp4")], hits
    kept = _queue_file(tmp_path)
    assert [str(e.get("video")).endswith("old.mp4") for e in kept] == [True], kept


def test_a_row_that_cannot_say_when_it_waited_is_treated_as_old(drain, tmp_path):
    """PLANTED: no date is not "just now"."""
    hits = drain()
    _write_queue(tmp_path, [{"video": str(tmp_path / "a.mp4"), "title": "A",
                             "time": ""}])
    assert "too old to post unjudged" in reels.drain_queue()
    assert hits == []


def test_the_drain_is_called_by_the_machine_not_only_by_a_button(monkeypatch,
                                                                 tmp_path):
    """A queue nobody drains is a list of apologies. The overnight batch and
    the sweep doors both have to run it, or "reconnect and it ships itself"
    stays a sentence."""
    here = Path(reels.__file__).parent
    main_src = (here / "main.py").read_text(encoding="utf-8")
    assert main_src.count("drain_queue") >= 3, "batch leg + task file + CLI door"
    assert '"--drain-reels"' in main_src, "the owner can ask for it by name"
    _start = main_src.find("elif args.drain_reels:")
    assert _start > 0, "the scheduled door is missing"
    _sweep = main_src.find("elif args.sweep_ships:")
    assert _sweep > 0 and "drain_queue" in main_src[_sweep:_sweep + 900], \
        "a sweep day with no new render still ships the waiting reels"
    _door = main_src[_start:_start + 1200]
    assert r"^(\d+) posted" in _door, "the door parses the drain's green word"
    assert re.search(r"sys\.exit\(0 if _line\.startswith\(\"reels queue empty\"\)"
                     r" or _posted else 1\)", _door), \
        "a drain that shipped nothing while reels waited must not exit green"


def _backdate_sighting(token, days):
    """Push a first-sighting record into the past the way a month of nights does."""
    path = reels._health_path()
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    table = data.get("tokens") or {}
    table[reels._token_stamp(token)]["first_seen"] = time.time() - days * 86400.0
    data["tokens"] = table
    path.write_text(json.dumps(data), encoding="utf-8")


def test_the_renewal_puts_the_key_where_meta_reads_it(reels_state, monkeypatch):
    # The bug this plant now forbids: the transport stripped access_token from the
    # query string -- correct for every other Graph call -- so renewal answered
    # code 100 "The parameter access_token is required" forever and Instagram
    # expired on schedule while the battery called the key healthy.
    monkeypatch.delenv("JOJO_TEST", raising=False)
    stored = []
    monkeypatch.setitem(sys.modules, "dotenv", SimpleNamespace(
        set_key=lambda *a, **k: stored.append(a),
        load_dotenv=lambda *a, **k: None, dotenv_values=lambda *a, **k: {}))
    transport = FakeTransport()
    out = reels.refresh_ig_token(IG_SECRET, transport=transport)
    assert out["ok"] and out["days"] == 60, out
    renewals = [c for c in transport.calls if c[1].endswith("/refresh_access_token")]
    assert len(renewals) == 1, transport.calls
    assert renewals[0][2]["params"]["access_token"] == IG_SECRET
    assert renewals[0][2]["params"]["grant_type"] == "ig_refresh_token"
    assert renewals[0][2]["headers"] == {"Authorization": f"Bearer {IG_SECRET}"}
    assert [call[1] for call in stored] == ["IG_ACCESS_TOKEN"], stored
    # Planted: the exception is one endpoint wide. An ordinary call that leaks the
    # key into a URL or a form body still fails here.
    plain = [c for c in transport.calls
             if not c[1].endswith("/refresh_access_token")]
    assert all(IG_SECRET not in c[1] and IG_SECRET not in str(c[2].get("params"))
               and IG_SECRET not in str(c[2].get("data")) for c in plain), plain


def test_a_refused_renewal_quotes_meta_without_repeating_the_key(reels_state,
                                                                monkeypatch):
    # "Instagram refused the renewal (request)" was all the engine could say, which
    # is why three weeks of diagnosis went nowhere. Meta's own sentence now travels
    # into the receipt -- scrubbed of the key Meta may echo back in it.
    monkeypatch.delenv("JOJO_TEST", raising=False)
    transport = FakeTransport(errors={"/refresh_access_token": _meta_error(
        100, "The parameter access_token is required. " + IG_SECRET)})
    out = reels.refresh_ig_token(IG_SECRET, transport=transport)
    assert not out["ok"] and out["category"] == "request", out
    assert "access_token is required" in out["detail"], out
    assert SECRET not in json.dumps(out), "the key leaked into a receipt"


def test_the_expiry_clock_starts_when_a_key_is_sighted(tmp_path, monkeypatch):
    # Measured 2026-12-17: .reels_health.json held {"fails": 0, "disabled": false}
    # after three months of posting -- no `tokens` table, because no code wrote one.
    # So _token_days_left answered a full 60 days forever and the renewal gate could
    # not open. A dark clock now reads as dark instead of pretending to be full.
    monkeypatch.delenv("JOJO_TEST", raising=False)
    monkeypatch.setenv("JOJO_STATE_DIR", str(tmp_path))
    assert reels.token_age_days(IG_SECRET) is None
    assert reels.renew_is_due(IG_SECRET) is False
    reels.note_token_sighting(IG_SECRET, 60)
    assert 0.0 <= reels.token_age_days(IG_SECRET) < 1.0
    assert reels._token_days_left(IG_SECRET) == 60
    assert not reels.renew_is_due(IG_SECRET), "a one-day-old key was already renewed"
    _backdate_sighting(IG_SECRET, 12)
    assert not reels.renew_is_due(IG_SECRET), "renewal fired two weeks early"
    _backdate_sighting(IG_SECRET, 31)
    assert reels._token_days_left(IG_SECRET) == 29
    assert reels.renew_is_due(IG_SECRET), "a month-old key was never offered renewal"
    # Planted: a suite child never starts or reads a clock on the owner's key.
    monkeypatch.setenv("JOJO_TEST", "1")
    reels.note_token_sighting("ANOTHER_KEY", 60)
    assert reels.token_age_days("ANOTHER_KEY") is None
    assert not reels.renew_is_due(IG_SECRET), "a test run reached the renewal gate"


def test_a_short_lived_key_is_named_the_day_it_is_pasted(tmp_path, monkeypatch):
    # No IG app secret exists in .env (measured 2026-12-17), so JOJO cannot stretch
    # a 24-hour key into a 60-day one. The only honest move is to say so at the
    # moment of paste, instead of letting it read as "connected" until evening.
    monkeypatch.delenv("JOJO_TEST", raising=False)
    monkeypatch.setenv("JOJO_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(reels, "_BASE", tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("IG_USER_ID=old\nIG_ACCESS_TOKEN=old\n", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "dotenv", SimpleNamespace(
        set_key=lambda *a, **k: None, load_dotenv=lambda *a, **k: None,
        dotenv_values=lambda *a, **k: {}))
    short = FakeTransport(errors={"/refresh_access_token": _meta_error(
        100, "Only long-lived tokens can be renewed.")})
    life = reels.verify_key_lifetime(IG_SECRET, transport=short)
    assert life["label"] == "short-lived", life
    assert "long-lived" in life["detail"] and "Graph API Explorer" in life["detail"]
    assert SECRET not in json.dumps(life)
    saved = reels.save_credentials("123", IG_SECRET, str(env_file), transport=short)
    assert saved["saved"] and saved["lifetime"] == "short-lived", saved
    # The good news is said too, and the renewed key it hands back is thrown away:
    # a lifetime check must not change which credential is stored.
    good = reels.save_credentials("123", IG_SECRET, str(env_file),
                                  transport=FakeTransport())
    assert good["lifetime"] == "long-lived", good
    assert "RENEWED_TOKEN" not in json.dumps(good)
    assert "RENEWED_TOKEN" not in reels._health_path().read_text(encoding="utf-8")


def test_a_second_lane_reads_the_shared_grant_not_its_own_copy(tmp_path, monkeypatch):
    # The shared-folder law existed for the main channel only. chan2's registry
    # entry names a bare file, and a bare file used to resolve inside the install,
    # which is how two copies of one channel each held a grant that invalidated the
    # other -- the rotation storm behind "YouTube cuts off after a day".
    shared = tmp_path / "oauth"
    shared.mkdir()
    install = tmp_path / "install"
    (install / "output").mkdir(parents=True)
    monkeypatch.setattr(youtube, "TOKEN_DIR", str(shared))
    monkeypatch.setattr(youtube, "_BASE", install)
    # _configure_channel_token writes module globals, and patch.dict only restores
    # the environment. Without these two lines the test poisons every later probe
    # in the file with an empty token path -- measured when the Google countdown
    # test started reading "misconfigured" purely because this one ran first.
    monkeypatch.setattr(youtube, "TOKEN_FILE", "")
    monkeypatch.setattr(youtube, "_CHANNEL_TOKEN_ERROR", "")
    stale = install / "token.chan2.json"
    stale.write_text(json.dumps({"refresh_token": "RT", "token": "T"}),
                     encoding="utf-8")
    registry = {"chan2": {"oauth_token": "token.chan2.json"}}
    fake_channels = SimpleNamespace(registry=lambda: registry)
    with patch.dict(os.environ, {"JOJO_CHANNEL": "chan2"}, clear=False), \
            patch.dict(sys.modules, {"channels": fake_channels}):
        youtube._configure_channel_token()
    assert youtube.TOKEN_FILE == str(shared / "token.chan2.json"), youtube.TOKEN_FILE
    assert not youtube._CHANNEL_TOKEN_ERROR
    assert not stale.exists(), "the per-copy grant was left behind to diverge again"
    assert json.loads((shared / "token.chan2.json")
                      .read_text(encoding="utf-8"))["refresh_token"] == "RT", \
        "the owner's grant was renamed away instead of moved"
    # Planted: a lane the registry does not know still gets no main-channel fallback.
    with patch.dict(os.environ, {"JOJO_CHANNEL": "ghost"}, clear=False), \
            patch.dict(sys.modules, {"channels": fake_channels}):
        youtube._configure_channel_token()
    assert youtube.TOKEN_FILE == "" and "ghost" in youtube._CHANNEL_TOKEN_ERROR


def _seed_ledger_age(days, token="RT_LIVE"):
    """Backdate a grant the way a week of silent uploading does."""
    path = youtube._grant_ledger_path()
    path.write_text(json.dumps({"grants": {
        youtube._grant_fingerprint(token): {"issued": time.time() - days * 86400.0}}}),
        encoding="utf-8")
    return token


def _store_google_grant(yt_files, token="RT_LIVE"):
    yt_files.write_text(json.dumps({"refresh_token": token,
                                    "scopes": youtube.SCOPES}), encoding="utf-8")


def _seed_dead_proof(days):
    """File the moment JOJO last proved it had no working Google login."""
    forge = youtube._grant_ledger_path().parent / ".forge"
    forge.mkdir(parents=True, exist_ok=True)
    (forge / "join_failure.json").write_text(json.dumps(
        {"time": time.strftime("%Y-%m-%dT%H:%M",
                               time.localtime(time.time() - days * 86400.0)),
         "error": "YouTube token refresh failed: revoked."}), encoding="utf-8")


def test_a_five_day_old_google_login_warns_before_the_cliff(yt_files, monkeypatch):
    # Measured 2026-12-17: one revocation sits in the logs (2026-12-11 02:42) and
    # nothing about the grant's age, so a 7-day Testing-mode clock -- if that is what
    # this is -- was invisible until it fired. The countdown makes it visible early.
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    assert youtube.grant_expiry_warning() == "", "a dark clock nagged the owner"
    _seed_ledger_age(3)
    assert youtube.grant_expiry_warning() == "", "the alarm fired two days early"
    _seed_ledger_age(6)
    warn = youtube.grant_expiry_warning()
    assert "6 days old" in warn and "Publish app" in warn and "day 7" in warn, warn


def test_the_connected_probe_carries_the_countdown(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(6)
    result = youtube.connection_status(service=FakeService(), credentials=creds())
    assert result.state == "connected" and result.ok
    assert "Publish app" in result.detail, result.detail
    # Planted: a young login is verified with no alarm bolted onto the sentence.
    _seed_ledger_age(1)
    fresh = youtube.connection_status(service=FakeService(), credentials=creds())
    assert "Publish app" not in fresh.detail, fresh.detail


def test_a_suite_run_never_dates_the_owners_google_grant(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.setenv("JOJO_TEST", "1")
    youtube.note_grant_sighting("RT_LIVE")
    youtube.note_grant_loss("RT_LIVE")
    assert not youtube._grant_ledger_path().exists(), \
        "a battery child wrote the owner's credential countdown"


def test_a_refused_google_grant_records_how_long_it_lived(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(7.2)
    youtube._note_if_revoked(VendorError(401, 5))
    lost = json.loads(youtube._grant_ledger_path().read_text(encoding="utf-8"))["lost"]
    assert len(lost) == 1 and lost[0]["lived_days"] == 7.2, lost
    assert "RT_LIVE" not in json.dumps(lost), "the refresh token was filed in the ledger"
    # Planted: a timeout is not a revocation. One is weather, the other is a death.
    youtube._note_if_revoked(socket.timeout("slow"))
    assert len(json.loads(youtube._grant_ledger_path()
                          .read_text(encoding="utf-8"))["lost"]) == 1


def test_a_rotated_grant_starts_its_own_clock(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _seed_ledger_age(9, "RT_OLD")
    assert youtube.grant_age_days("RT_OLD") == pytest.approx(9, abs=0.05)
    assert youtube.grant_age_days("RT_NEW") is None, \
        "a brand new login inherited the old one's age"


def test_a_grant_the_ledger_met_late_is_still_named(yt_files, monkeypatch):
    # Measured 2026-12-17: the ledger dated the owner's live grant from that same
    # afternoon, so a key Google had issued six days earlier read as one hour old and
    # the countdown promised silence until day 5 -- a day AFTER the day 7 cliff it
    # exists to name. A recorded death bounds the age, and the bound is what warns.
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(0.2)
    assert youtube.grant_expiry_warning() == "", "a one-hour login nagged the owner"
    _seed_dead_proof(6.7)
    warn = youtube.grant_expiry_warning()
    assert "may be up to 6 days old" in warn, warn
    assert "Publish app" in warn and "domain you own" in warn, warn
    # Planted: the bound is captured the day the key is sighted, not only at read time.
    youtube.note_grant_sighting("RT_FRESH")
    entry = (json.loads(youtube._grant_ledger_path().read_text(encoding="utf-8"))
             ["grants"][youtube._grant_fingerprint("RT_FRESH")])
    assert entry.get("floor"), entry


def test_a_young_grant_with_no_death_on_record_stays_quiet(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(1)
    assert youtube.grant_expiry_warning() == "", "an unseen death invented an age"


def _pin_oauth_client(yt_files, client_id):
    """Say which OAuth client this install authorizes against."""
    (yt_files.parent / "client_secrets.json").write_text(json.dumps(
        {"installed": {"client_id": client_id, "client_secret": "sekret",
                       "redirect_uris": ["http://localhost"]}}), encoding="utf-8")


def test_a_personal_mode_login_is_never_told_to_publish(yt_files, monkeypatch):
    # Measured 2026-12-17 on the owner's account: the Personal-mode onboarding page
    # created a Desktop client whose consent screen listed youtube.upload with NO
    # unverified-app warning, and Google's audience page states personal-mode apps
    # "are not subject to the OAuth user cap or 7-day test user token expiration" and
    # that publishing status "is not applicable to ... Personal projects". So the
    # sentence that used to end this outage -- go publish the app -- is now false, and
    # this login has no Publishing page to act on. A countdown with nothing to
    # countdown to is the same lie wearing a new costume.
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(6)
    assert "Publish app" in youtube.grant_expiry_warning(), "an unknown client went quiet"
    _pin_oauth_client(yt_files, "1-personal.apps.googleusercontent.com")
    youtube.note_client_mode("personal")
    assert youtube.client_mode() == "personal"
    assert youtube.grant_expiry_warning() == "", "a personal login was told to publish"
    # Planted: the record is keyed to the client id, so a second app on this machine
    # cannot borrow the first one's exemption and go silent on a real cliff.
    _pin_oauth_client(yt_files, "2-other.apps.googleusercontent.com")
    assert youtube.client_mode() == "unknown"
    assert "Publish app" in youtube.grant_expiry_warning(), "the exemption spread sideways"


def test_a_personal_mode_grant_does_not_inherit_an_older_clients_death(yt_files,
                                                                       monkeypatch):
    # The death bound exists because a Testing grant can predate the day the ledger met
    # it. A personal-mode grant has no expiry to be late for, and the revocation filed
    # against the previous client is not evidence about this one's age.
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(0.2)
    _seed_dead_proof(6.7)
    assert youtube.grant_age_worst_days() > 6, "the bound stopped applying at all"
    _pin_oauth_client(yt_files, "1-personal.apps.googleusercontent.com")
    youtube.note_client_mode("personal")
    assert youtube.grant_age_worst_days() == pytest.approx(0.2, abs=0.05), \
        "a minutes-old personal login was aged by another client's death"


def test_the_connected_probe_stops_nagging_a_personal_login(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.delenv("JOJO_TEST", raising=False)
    _store_google_grant(yt_files)
    _seed_ledger_age(6)
    _pin_oauth_client(yt_files, "1-personal.apps.googleusercontent.com")
    youtube.note_client_mode("personal")
    result = youtube.connection_status(service=FakeService(), credentials=creds())
    assert result.state == "connected" and result.ok
    assert "Publish app" not in result.detail, result.detail


def test_a_battery_never_records_an_oauth_client_mode(yt_files, monkeypatch):
    monkeypatch.setenv("JOJO_STATE_DIR", str(yt_files.parent))
    monkeypatch.setenv("JOJO_TEST", "1")
    _pin_oauth_client(yt_files, "1-personal.apps.googleusercontent.com")
    youtube.note_client_mode("personal")
    assert not youtube._grant_ledger_path().exists(), \
        "a battery child wrote the owner's OAuth client mode"


def test_the_mirror_sends_the_whole_reel_in_pieces(tmp_path):
    """19 MB posts in 8 MB requests, under a timeout that can finish them.

    Measured 2026-12-18 21:50, from the owner's own click: he pressed
    "post this one" on a held reel and nothing appeared to happen. It had
    happened -- `dropbox_link` called `files_upload` with the whole 18.8 MB
    body in one request inside the SDK's default 100 s wall, the write timed
    out, and the queue stored "The write operation timed out" as the reason
    while the log told him to "add DROPBOX_TOKEN once" that he already had.
    Instagram needs a public link, so a stalled mirror means no reel at all.
    """
    sent = []

    class _Rig:
        def files_upload(self, data, dest, mode=None):
            sent.append(("whole", len(data)))

        def files_upload_session_start(self, f, close=False, **kw):
            sent.append(("start", len(f)))

            class _S:
                session_id = "sid"
            return _S()

        def files_upload_session_append_v2(self, f, cursor, close=False, **kw):
            sent.append(("append", len(f), cursor.offset))

        def files_upload_session_finish(self, f, cursor, commit, **kw):
            sent.append(("finish", len(f), cursor.offset, commit.path))

    big = tmp_path / "reel.mp4"
    big.write_bytes(b"x" * (19 * 1024 * 1024))
    small = tmp_path / "short.mp4"
    small.write_bytes(b"y" * (3 * 1024 * 1024))

    seen = []
    reels._dbx_send(_Rig(), str(big), "/JOJO Reels/reel.mp4",
                    progress=lambda d, t: seen.append((d, t)))
    kinds = [s[0] for s in sent]
    assert kinds == ["start", "append", "finish"],         f"the mirror still sends the file in one body: {kinds}"
    assert max(s[1] for s in sent) <= reels.DBX_CHUNK,         "a request bigger than one chunk went out"
    assert sent[2][2] == 16 * 1024 * 1024, "finish claimed the wrong offset"
    assert sent[2][3] == "/JOJO Reels/reel.mp4"
    assert seen and seen[-1][0] == seen[-1][1],         "the progress line never reported the file complete"

    sent.clear()
    reels._dbx_send(_Rig(), str(small), "/JOJO Reels/short.mp4")
    assert [s[0] for s in sent] == ["whole"],         "a small file was put through the slower session path"

    # The wall itself: the SDK default is 100 s, which is what killed the press.
    assert reels.DBX_TIMEOUT_S > 100, "the Dropbox request kept the SDK's 100 s"

    # And the words: a stall must not be answered with a token instruction.
    stall = RuntimeError("Dropbox mirror failed (('Connection aborted.', "
                        "TimeoutError('The write operation timed out')))")
    said = reels._dbx_words(stall).lower()
    assert "press post this one again" in said, f"a stall said: {said}"
    assert "add dropbox_token" not in said, "a timeout still blamed the token"
    missing = RuntimeError("dropbox package missing (pip install dropbox)")
    assert "connect dropbox" in reels._dbx_words(missing).lower()


def test_bytes_already_mirrored_are_never_uploaded_twice(reels_state, tmp_path,
                                                         monkeypatch):
    """One press that stalls must not cost the whole reel twice.

    Measured 2026-12-18: the 21:50 press uploaded all 19 MB, died on the SDK's
    100-second wall, and the 22:35 press uploaded the same 19 MB again on a link
    that needed minutes for it. The mirror now remembers the working public URL
    for these exact bytes and spends one probe instead of one upload -- and the
    probe is the same byte check a fresh mirror runs, so a link that died upstream
    is re-mirrored rather than trusted. A re-render changes size or mtime, which is
    a different key: stale bytes must never be handed to Meta.
    """
    vid = tmp_path / "hold_final.mp4"
    vid.write_bytes(b"0" * 2048)
    sent = []
    probes = []

    class _FakeDbx:
        def users_get_current_account(self):
            return None

        def files_upload(self, *a, **k):
            sent.append("whole")

        def files_upload_session_start(self, *a, **k):
            sent.append("start")
            return SimpleNamespace(session_id="s")

        def files_upload_session_append_v2(self, *a, **k):
            sent.append("append")

        def files_upload_session_finish(self, *a, **k):
            sent.append("finish")

        def sharing_create_shared_link_with_settings(self, *a, **k):
            sent.append("link")
            return SimpleNamespace(
                url="https://www.dropbox.com/scl/fi/abc/hold_final.mp4?rlkey=k")

    monkeypatch.setattr(reels, "_dropbox_client", lambda: _FakeDbx())

    def _ok(url, ct, ends):
        probes.append(url)
        return bool(url)

    monkeypatch.setattr(reels, "_direct_ok", _ok)
    first = reels.dropbox_link(str(vid))
    assert sent == ["whole", "link"], f"small file goes whole: {sent}"
    assert first == probes[-1], "the URL returned is the URL that was proven"

    sent.clear()
    probes.clear()
    told = []
    again = reels.dropbox_link(str(vid), progress=lambda d, t: told.append((d, t)))
    assert again == first
    assert sent == [], f"a cached mirror must not upload: {sent}"
    assert probes == [first], f"one probe, not a blind trust: {probes}"
    assert told and told[-1][0] == told[-1][1], "progress says the bytes are done"

    # A re-render is a different file to this cache, even at the same path.
    vid.write_bytes(b"1" * 4096)
    sent.clear()
    probes.clear()
    reels.dropbox_link(str(vid))
    assert sent == ["whole", "link"], f"changed bytes re-mirror: {sent}"
    # The fake hands back the same path, so the URL string matches; what is being
    # proven is that these bytes went up again and the link was checked again,
    # instead of the cache short-circuiting a re-render.
    assert probes == [first], f"the new link was proven, not trusted: {probes}"


def test_the_mirror_reads_the_credential_the_owner_pasted(monkeypatch):
    """The Instagram leg died of a variable that was set.

    Measured 2026-12-17: `dropbox_link()` in a cold process raised "no
    DROPBOX_TOKEN (see setup in reels_engine docs)" while .env held
    DROPBOX_REFRESH_TOKEN the whole time. reels_engine loads .env lazily -- so a
    battery child cannot read the owner's secrets merely on import -- but the
    laziness was written for the Instagram pair inside creds(), and nothing else
    called it. Any process that reached the mirror before a status probe (which
    is exactly what the ship shift does: it posts, it does not diagnose) lost a
    credential that existed.
    """
    reads = []

    def _fake_load(path, *a, **kw):
        reads.append(str(path))
        monkeypatch.setenv("DROPBOX_REFRESH_TOKEN", "RT-in-the-dotenv")
        monkeypatch.setenv("DROPBOX_APP_KEY", "app-key")
        return True

    monkeypatch.delenv("JOJO_TEST", raising=False)
    for _k in ("DROPBOX_TOKEN", "DROPBOX_REFRESH_TOKEN", "DROPBOX_APP_KEY"):
        monkeypatch.delenv(_k, raising=False)
    monkeypatch.setattr(reels, "load_dotenv", _fake_load)
    made = {}

    class _DBX:
        def __init__(self, *a, **kw):
            made.update(kw or {"positional": a})

    monkeypatch.setitem(sys.modules, "dropbox", SimpleNamespace(Dropbox=_DBX))
    reels._dropbox_client()
    assert reads, "the mirror asked for Dropbox keys without ever loading .env"
    assert made.get("oauth2_refresh_token") == "RT-in-the-dotenv", made
    assert made.get("app_key") == "app-key", made


def test_a_never_expiring_credential_beats_the_one_that_dies(monkeypatch):
    # PLANTED: a hand-generated access token pasted back into .env after the
    # refresh token must not quietly win -- it dies in ~4 hours, and when it does
    # the upload failure looks like a lost connection, not an expired key.
    monkeypatch.delenv("JOJO_TEST", raising=False)
    monkeypatch.setenv("DROPBOX_REFRESH_TOKEN", "RT-long")
    monkeypatch.setenv("DROPBOX_TOKEN", "sl-short-lived")
    monkeypatch.setenv("DROPBOX_APP_KEY", "app-key")
    monkeypatch.setattr(reels, "load_dotenv", lambda *a, **k: False)
    made = {}

    class _DBX:
        def __init__(self, *a, **kw):
            made.update(kw or {"positional": a})

    monkeypatch.setitem(sys.modules, "dropbox", SimpleNamespace(Dropbox=_DBX))
    reels._dropbox_client()
    assert made.get("oauth2_refresh_token") == "RT-long", made
    assert "sl-short-lived" not in str(made), made


def test_a_battery_child_still_does_not_read_the_owners_env(monkeypatch):
    # The other half of the law: laziness was there to keep JOJO_TEST children
    # out of the owner's secrets, and the fix must not open that door.
    reads = []
    monkeypatch.setenv("JOJO_TEST", "1")
    for _k in ("DROPBOX_TOKEN", "DROPBOX_REFRESH_TOKEN", "DROPBOX_APP_KEY"):
        monkeypatch.delenv(_k, raising=False)
    monkeypatch.setattr(reels, "load_dotenv",
                        lambda *a, **k: reads.append(str(a[0])))
    monkeypatch.setitem(sys.modules, "dropbox",
                        SimpleNamespace(Dropbox=lambda *a, **k: None))
    try:
        reels._dropbox_client()
    except RuntimeError as e:
        assert "DROPBOX_TOKEN" in str(e), str(e)
    assert not reads, "a battery child read the owner's .env"


def _queue_rows():
    return json.loads((reels._BASE / "output" / ".reels_queue.json")
                      .read_text(encoding="utf-8"))


def test_a_vendor_url_cannot_carry_the_key_into_the_queue(reels_state):
    """The held queue is a file the app prints, and Meta quotes the URL it failed
    on, and the renewal URL carries the owner's key as a query parameter.

    Measured 2026-12-18: the September row reads "Bad Request for url:
    ...&access_toke" -- the 120-character cut landed three characters short of the
    credential. Nothing may stand between his key and his screen except the length
    of a vendor path, so the parameter name is stripped whether or not the writer
    of the row was holding the key.
    """
    url = ("https://graph.facebook.com/v25.0/17841400000000000/media_prod"
           f"?access_token={IG_SECRET}")
    exc = requests.HTTPError(f"400 Client Error: Bad Request for url: {url}")
    reels.queue_for_reels("x.mp4", "a title", str(exc)[:120])
    row = _queue_rows()[0]
    assert IG_SECRET not in json.dumps(row), row
    assert "access_token=<redacted>" in row["reason"], row["reason"]


def test_the_scrubber_needs_nobody_to_remember_the_key(reels_state):
    """_scrub used to remove only the exact string it was handed, so every call
    site that passed token="" wrote the credential through. The shape is now
    enough: no caller has to know the secret to keep it out of a receipt."""
    for name in ("access_token", "api_key", "client_secret", "sig"):
        line = f"POST graph/{name}={IG_SECRET}&next=1 failed"
        assert IG_SECRET not in reels._scrub(line), name
        assert f"{name}=<redacted>" in reels._scrub(line), name
    plain = "Instagram rate-limited this account (code 4) on 2026-12-18."
    assert reels._scrub(plain) == plain, "an ordinary sentence was rewritten"
    assert IG_SECRET not in reels.vendor_failure(requests.HTTPError(
        f"400 for url: https://graph/x?access_token={IG_SECRET}"))


def test_a_first_failure_on_a_clean_machine_is_not_forgotten(reels_state):
    """output/ is excluded from the buyer payload, so on a machine that has never
    rendered a video the queue write threw into an empty except and the held post
    disappeared. A blocked lane then reported as nothing waiting."""
    assert not (reels._BASE / "output").exists()
    reels.queue_for_reels("x.mp4", "the one", "Instagram not linked")
    assert _queue_rows()[0]["reason"] == "Instagram not linked"


def test_the_interface_asks_the_owner_for_creds_not_the_folder(tmp_path,
                                                               monkeypatch):
    """A Studio opened from the Desktop shortcut runs in the owner's home folder.

    Measured 2026-12-18, live: load_reels_creds opened ".env" by relative path,
    found nothing there, returned two empty strings, and the badge said "Not
    linked" on a machine where reels_engine — anchored to its own directory —
    had just verified @jojo1money1tips. An interface may not keep a second,
    weaker copy of a credential read; it asks the lane that spends the key.
    """
    from controller_qt import Controller
    (tmp_path / ".env").write_text(
        "IG_USER_ID=decoy-from-cwd\nIG_ACCESS_TOKEN=decoy-from-cwd\n"
        "GEMINI_API_KEY=decoy-from-cwd\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("reels_engine.creds",
                        lambda: ("the-owner-uid", "the-owner-token"))
    monkeypatch.setattr("script_ai.api_key", lambda: "the-owner-ai-key")
    assert Controller.load_reels_creds(None) == ("the-owner-uid",
                                                 "the-owner-token")
    assert Controller.load_ai_key(None) == "the-owner-ai-key"


def test_pasting_a_key_cannot_write_a_secret_outside_the_repo(tmp_path,
                                                              monkeypatch):
    """The paired write: set_key(".env", ...) would have created a live
    credential file in whatever folder the app started in — outside the repo,
    invisible to the three gates that keep .env out of every sale copy."""
    from controller_qt import BASE_DIR, Controller
    seen = []
    monkeypatch.setattr("dotenv.set_key",
                        lambda p, n, v: seen.append((str(p), n)) or True)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.chdir(tmp_path)
    Controller.save_ai_key(None, "a-key-that-must-stay-in-the-repo")
    assert seen, "the save wrote nothing at all"
    wrote = Path(seen[0][0])
    assert wrote.is_absolute() and wrote.name == ".env"
    assert wrote.parent == BASE_DIR, str(wrote)
    assert not (tmp_path / ".env").exists(), "a stray credential file appeared"


def test_no_relative_env_path_survives_in_the_interface():
    src = (Path(__file__).resolve().parent / "controller_qt.py").read_text(
        encoding="utf-8")
    for shape in ('dotenv_values(".env")', "dotenv_values('.env')",
                  'set_key(".env"', 'load_dotenv(".env")'):
        assert shape not in src, shape


def test_a_batch_upload_runs_while_meta_is_still_digesting(reels_state, tmp_path,
                                                           monkeypatch):
    """The pipelined drain: the next reel is pre-uploaded inside the current wait.

    Measured 2026-12-19: a held queue shipped one reel at a time, strictly in
    series -- upload, then wait for Meta, then upload the next. The waiting is
    dead time on this machine, so the drain now hands the next file to the
    uploader and keeps going. Without `mirror` nothing changes, which is what
    every existing caller and every other test depends on.
    """
    monkeypatch.setattr(reels, "_reel_window_closed", lambda: "")
    monkeypatch.setattr(reels, "reel_is_live", lambda v: "")
    monkeypatch.setattr(reels, "creds", lambda: ("UID123", IG_SECRET))
    monkeypatch.setattr(reels, "status", lambda **kw: SimpleNamespace(
        ok=True, detail="Instagram connected"))
    names = ("a.mp4", "b.mp4", "c.mp4")
    for n in names:
        (tmp_path / n).write_bytes(b"x")
    _write_queue(tmp_path, [{"video": str(tmp_path / n), "title": n,
                             "reason": "waiting", "time": "2026-12-19 06:00"}
                            for n in names])
    calls = []

    def _post(video, reels_url="", **kw):
        calls.append((Path(video).name, kw))
        return f"posted: M{len(calls)} — https://ig/{len(calls)}"

    monkeypatch.setattr(reels, "auto_post", _post)
    warmed = []
    out = reels.drain_queue(mirror=lambda p: warmed.append(Path(p).name) or "https://db/x")
    assert out.startswith("3 posted"), out
    # Reel a warms b, b warms c, and the last one has nothing left to warm.
    assert [c[0] for c in calls] == ["a.mp4", "b.mp4", "c.mp4"], calls
    assert calls[0][1]["warm_path"] == str(tmp_path / "b.mp4"), calls[0]
    assert calls[1][1]["warm_path"] == str(tmp_path / "c.mp4"), calls[1]
    assert "warm" not in calls[2][1], calls[2]
    # A file that is not on this machine is never warmed, and a row that Instagram
    # already holds is skipped rather than pre-uploaded for nothing.
    assert warmed == [], f"the warm is a head start, not an upload: {warmed}"
    plain = []
    calls.clear()
    _write_queue(tmp_path, [{"video": str(tmp_path / n), "title": n,
                             "reason": "waiting", "time": "2026-12-19 06:00"}
                            for n in ("a.mp4", "b.mp4")])
    monkeypatch.setattr(reels, "auto_post",
                        lambda video, reels_url="", **kw: plain.append(kw)
                        or "posted: M — https://ig/1")
    reels.drain_queue()
    assert plain == [{}, {}], f"the default drain changes nothing: {plain}"


def test_a_reel_held_by_quiet_hours_is_shipped_when_the_window_opens(reels_state,
                                                                     tmp_path,
                                                                     monkeypatch):
    """The gate that holds a reel must also be the gate that releases it.

    Measured 2026-12-19 04:27: the 03:41 shift wrote "quiet hours (03:xx, the
    window is 00:00 to 05:00)" into the queue and nothing on the machine was ever
    going to come back for it -- no scheduled task exists, so the delay was a
    silent void unless a person remembered to press the button after 05:00.
    """
    import controller_qt as C
    vid = tmp_path / "dreams_final.mp4"
    vid.write_bytes(b"x")
    _write_queue(tmp_path, [{"video": str(vid), "title": "Dreams",
                             "reason": "quiet hours (03:45, the window is "
                                       "00:00 to 05:00)",
                             "time": "2026-12-19 03:45"}])
    started = []

    class _Thread:
        def __init__(self, target=None, daemon=None):
            self._target = target

        def start(self):
            started.append(self._target)

    monkeypatch.setattr(C, "threading", type("T", (), {"Thread": _Thread})())
    drained = []
    monkeypatch.setattr(reels, "drain_queue",
                        lambda **kw: drained.append(kw) or "1 posted, 0 still waiting")
    busy = {"shift": False}
    fake = type("Self", (), {
        "_reels_release_busy": False, "_reels_release_at": 0.0,
        "shift_running": lambda s: busy["shift"], "worker": None,
        "clips_busy": False, "log_q": __import__("queue").Queue(),
        "_release_held_reels": C.Controller._release_held_reels,
    })()
    # Inside the window: the queue is left alone, and no line is printed about it.
    monkeypatch.setattr(reels, "_reel_window_closed",
                        lambda: "quiet hours 00:00-05:00")
    fake._release_held_reels()
    assert started == [], "the release must not knock during quiet hours"
    # Once it opens, the held reel is drained -- in a worker thread, never the GUI
    # thread, because an upload is minutes of blocking network.
    monkeypatch.setattr(reels, "_reel_window_closed", lambda: "")
    fake._release_held_reels()
    assert len(started) == 1, "an open window with a held reel must ship it"
    assert fake._reels_release_busy is True
    started[0]()
    assert drained and drained[0]["limit"] == 10, drained
    assert drained[0]["mirror"] is reels.dropbox_link, "the head start is wired too"
    assert fake._reels_release_busy is False
    # A second tick while the first is still running does nothing, and a machine
    # already mid-shift does not start a competing upload.
    started.clear()
    fake._reels_release_at = 0.0
    fake._reels_release_busy = True
    fake._release_held_reels()
    assert started == [], "one drain at a time"
    fake._reels_release_busy = False
    busy["shift"] = True
    fake._release_held_reels()
    assert started == [], "a running shift owns the same files"


def test_a_brake_set_by_network_weather_releases_itself(reels_state, monkeypatch):
    """Three timeouts must not stop the platform forever; three refusals must.

    Measured 2026-12-19: the release timer posted at 05:01, 05:10 and 05:21, every
    one of them a request timeout, and the brake it tripped left the reel unposted
    for the rest of the day while graph.facebook.com was answering in 0.2s. The
    brake was built for "Meta says no about this video", and it was being fired by
    "the wire was busy" -- two different diseases with one cure applied to both.
    """
    health = {}
    monkeypatch.setattr(reels, "_reels_health", lambda: health)
    monkeypatch.setattr(reels, "_save_reels_health", lambda d: health.update(d))
    for _ in range(3):
        reels.note_reels_fail("Instagram request failed (timeout). "
                              "The connection check timed out.")
    assert health["disabled"] is True and health["last_kind"] == "weather", health
    held = reels.reels_brake()
    assert "paused" in held, held
    # The cooldown passes: the lane is allowed to try again, and it says so.
    health["last_fail"] = time.time() - reels.REEL_BRAKE_COOLDOWN_S - 60
    assert reels.reels_brake() == "", "weather must expire, not wait for a hand"
    assert health["disabled"] is False and health["fails"] == 0, health
    # A refusal about the file itself keeps holding after the same cooldown.
    for _ in range(3):
        reels.note_reels_fail("Instagram refused the file (ERROR)")
    assert health["last_kind"] == "refused" and health["disabled"] is True
    health["last_fail"] = time.time() - reels.REEL_BRAKE_COOLDOWN_S - 60
    held = reels.reels_brake()
    assert "paused" in held and "refused" in held, held
    assert health["disabled"] is True, "a verdict about the video is his to lift"


if __name__ == "__main__":
    # Measured 2026-12-15 while rebuilding the installer: this file imports
    # pytest and decorates its fixtures with it, but had no entry point, so the
    # house runner's `python test_connection_checks.py` imported the module,
    # executed NONE of the 59 test functions below it -- they take fixture and
    # parametrize arguments and cannot be called plainly -- and exited 0. The
    # battery counted that as a PASS for every day since the file landed. Run
    # them here, through the same entry point the runner uses, so a green line
    # in the summary means the checks actually happened.
    sys.exit(pytest.main([str(Path(__file__).resolve()), "-q",
                          "-p", "no:cacheprovider"]))
