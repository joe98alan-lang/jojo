"""Durable, byte-bound publication orders for verified clip exports.

This module never contacts YouTube.  An order binds explicit owner consent to
one channel ID, one source SHA256, and one export SHA256.  A claim is an atomic,
leased intent: only the claim holder may complete it, an expired claim becomes
``uncertain``, and uncertain work is never retried without explicit
reconciliation evidence.

State is a single versioned JSON file per channel, replaced atomically after
fsync.  Corrupt state, lock failures, oversized orders, and durability failures
all refuse closed.  Terminal shipped rows are retained until the byte bound is
reached; they are never silently pruned, because pruning proof would permit a
duplicate publish.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import uuid

from safe_state import _lock_for, _lock_release, _lock_try

VERSION = 1
STATES = frozenset({"intent", "shipped", "uncertain"})
MAX_ORDER_BYTES = 16 * 1024
MAX_STATE_BYTES = 256 * 1024
MAX_ORDERS = 1000
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_LEASE_SECONDS = 300
_BASE = Path(__file__).resolve().parent
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_CHANNEL = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")


class PublicationError(RuntimeError):
    """The publication state cannot safely be used."""


class PublicationRefused(PublicationError):
    """A known order state forbids this operation."""

    def __init__(self, message: str, reason: str = "", order: dict | None = None):
        super().__init__(message)
        self.reason = reason
        self.order = dict(order or {})


def _now(value=None) -> dt.datetime:
    if value is None:
        return dt.datetime.now().astimezone()
    if isinstance(value, dt.datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise PublicationError("Publication time must be ISO-8601") from exc
    else:
        raise PublicationError("Publication time must be ISO-8601")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.datetime.now().astimezone().tzinfo)
    return parsed.astimezone()


def _iso(value: dt.datetime) -> str:
    # Keep sub-second precision: truncating a one-second lease at creation can
    # otherwise make a valid immediate completion look expired.
    return value.astimezone().isoformat(timespec="microseconds")


def _text(value, name: str, limit: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise PublicationError(f"{name} must be text")
    value = value.strip()
    if required and not value:
        raise PublicationError(f"{name} is required")
    if len(value.encode("utf-8")) > limit:
        raise PublicationError(f"{name} exceeds {limit} bytes")
    return value


def _channel_id(value) -> str:
    channel = _text(value, "channel_id", 128, True)
    if not _CHANNEL.fullmatch(channel):
        raise PublicationError("channel_id contains unsupported characters")
    return channel


def _digest(value, name: str) -> str:
    digest = _text(value, name, 64, True).lower()
    if not _DIGEST.fullmatch(digest):
        raise PublicationError(f"{name} must be a SHA256 hex digest")
    return digest


def _integer(value, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise PublicationError(f"{name} must be an integer from {low} to {high}")
    return value


def publication_id(channel_id: str, source_sha256: str, export_sha256: str) -> str:
    """Stable identity; JSON framing prevents delimiter ambiguity."""
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    framed = json.dumps([channel, source, export], ensure_ascii=False,
                        separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(framed).hexdigest()


# A short alias is useful to callers that store the identity in an export row.
identity = publication_id


def state_root() -> Path:
    base = Path(os.environ.get("JOJO_STATE_DIR") or (_BASE / "output")).expanduser()
    return base.resolve() / "clips" / "publication"


def state_path(channel_id: str) -> Path:
    channel = _channel_id(channel_id)
    filename = hashlib.sha256(channel.encode("utf-8")).hexdigest()[:32] + ".json"
    return state_root() / filename


def file_sha256(path) -> str:
    """Hash local bytes and refuse a file that changes while being read."""
    path = Path(path).expanduser()
    try:
        before = path.stat()
        if not path.is_file() or before.st_size == 0:
            raise PublicationError("Publication file must be a nonempty regular file")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                digest.update(block)
        after = path.stat()
    except PublicationError:
        raise
    except OSError as exc:
        raise PublicationError(f"Cannot hash publication file: {type(exc).__name__}") from exc
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise PublicationError("Publication file changed while being hashed")
    return digest.hexdigest()


@contextlib.contextmanager
def _exclusive(path: Path):
    """Thread + OS lock; unlike the general ledger helper, failure is fatal."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = Path(str(path) + ".lock")
    with _lock_for(str(path)):
        try:
            handle = lock_path.open("a+b")
        except OSError as exc:
            raise PublicationError("Cannot open publication lock") from exc
        held = False
        try:
            deadline = time.monotonic() + 5.0
            while True:
                try:
                    _lock_try(handle)
                    held = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise PublicationError("Publication state is locked by another process")
                    time.sleep(0.02)
                except Exception as exc:
                    raise PublicationError("Publication locking is unavailable") from exc
            yield
        finally:
            if held:
                _lock_release(handle)
            handle.close()


def _empty_state(channel: str) -> dict:
    return {"v": VERSION, "channel_id": channel, "orders": {}}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PublicationError("Duplicate JSON keys invalidate publication proof")
        result[key] = value
    return result


def _validate_orders(state: dict, channel: str) -> None:
    for key, order in state["orders"].items():
        if (not isinstance(order, dict) or order.get("v") != VERSION
                or order.get("id") != key or order.get("channel_id") != channel
                or order.get("state") not in STATES):
            raise PublicationError("Stored publication order has an invalid identity or state")
        source = _digest(order.get("source_sha256"), "source_sha256")
        export = _digest(order.get("export_sha256"), "export_sha256")
        if key != publication_id(channel, source, export):
            raise PublicationError("Stored publication key does not match its byte identity")
        limit = _integer(order.get("max_attempts"), "max_attempts", 1, 10)
        _integer(order.get("attempts"), "attempts", 0, limit)
        for name in ("created_at", "updated_at"):
            _now(_text(order.get(name), name, 100, True))
        _consent(order.get("consent"), channel, source, export, _now(order["created_at"]))
        token = _text(order.get("claim_token"), "claim_token", 64)
        lease = _text(order.get("lease_until"), "lease_until", 100)
        if bool(token) != bool(lease):
            raise PublicationError("Stored publication claim has an incomplete lease")
        for name in ("lease_until", "retry_at", "next_try"):
            value = _text(order.get(name), name, 100)
            if value:
                _now(value)
        if order["state"] == "shipped":
            _text(order.get("video_id"), "video_id", 128, True)
            if token:
                raise PublicationError("Shipped publication still carries an active claim")
        if _order_bytes(order) > MAX_ORDER_BYTES:
            raise PublicationError("Stored publication order exceeds its byte bound")


def _load(path: Path, channel: str) -> dict:
    try:
        # Read only one byte past the bound; a damaged huge file must not be
        # loaded without limit merely to discover that it is oversized.
        with path.open("rb") as stream:
            raw = stream.read(MAX_STATE_BYTES + 1)
    except FileNotFoundError:
        return _empty_state(channel)
    except OSError as exc:
        raise PublicationError("Cannot read publication state") from exc
    if len(raw) > MAX_STATE_BYTES:
        raise PublicationError("Publication state exceeds its byte bound")
    try:
        state = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, ValueError) as exc:
        raise PublicationError("Publication state is corrupt; refusing to overwrite it") from exc
    if (not isinstance(state, dict) or state.get("v") != VERSION
            or state.get("channel_id") != channel
            or not isinstance(state.get("orders"), dict)
            or len(state["orders"]) > MAX_ORDERS):
        raise PublicationError("Publication state has an unsupported or invalid schema")
    _validate_orders(state, channel)
    return state


def _fsync_directory(path: Path) -> None:
    # Directory fsync is not available on Windows.  The file itself has already
    # been fsynced before the atomic replace there.
    if os.name == "nt":
        return
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError as exc:
        raise PublicationError("Cannot open publication directory for fsync") from exc
    try:
        os.fsync(fd)
    except OSError as exc:
        raise PublicationError("Publication directory fsync failed") from exc
    finally:
        os.close(fd)


def _save(path: Path, state: dict) -> None:
    try:
        encoded = json.dumps(state, ensure_ascii=False, allow_nan=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise PublicationError("Publication state is not valid JSON") from exc
    if len(encoded) > MAX_STATE_BYTES:
        raise PublicationError("Publication state exceeds its byte bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".publication-",
                                     suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        _fsync_directory(path.parent)
    except PublicationError:
        raise
    except OSError as exc:
        raise PublicationError(f"Publication state durability failed: {type(exc).__name__}") from exc
    finally:
        try:
            if os.path.exists(temporary):
                os.remove(temporary)
        except OSError:
            pass


def _consent(consent, channel: str, source: str, export: str, now: dt.datetime) -> dict:
    """Consent must explicitly approve this exact channel and byte identity."""
    if not isinstance(consent, dict) or consent.get("approved") is not True:
        raise PublicationError("Explicit target consent is required (approved must be true)")
    target = consent.get("target")
    if target is None:
        target = consent
    if not isinstance(target, dict):
        raise PublicationError("Consent target must be an object")
    target_channel = _channel_id(target.get("channel_id"))
    target_source = _digest(target.get("source_sha256"), "consent source_sha256")
    target_export = _digest(target.get("export_sha256"), "consent export_sha256")
    if (target_channel, target_source, target_export) != (channel, source, export):
        raise PublicationError("Consent does not match the requested channel and byte identity")
    approved_at = consent.get("approved_at") or consent.get("time") or _iso(now)
    return {
        "approved": True,
        "channel_id": channel,
        "source_sha256": source,
        "export_sha256": export,
        "approved_at": _iso(_now(approved_at)),
        "actor": _text(consent.get("actor"), "consent actor", 120),
        "scope": _text(consent.get("scope"), "consent scope", 120) or "publish",
    }


def _order_bytes(order: dict) -> int:
    return len(json.dumps(order, ensure_ascii=False, allow_nan=False,
                          sort_keys=True, separators=(",", ":")).encode("utf-8"))


def create_order(channel_id: str, source_sha256: str, export_sha256: str, *,
                 consent: dict, export_path: str = "", title: str = "",
                 max_attempts: int = DEFAULT_MAX_ATTEMPTS,
                 retry_at=None, now=None) -> dict:
    """Create (or return) one durable order.  Existing proof is never reset."""
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    key = publication_id(channel, source, export)
    moment = _now(now)
    approved = _consent(consent, channel, source, export, moment)
    attempts_limit = _integer(max_attempts, "max_attempts", 1, 10)
    retry = _iso(_now(retry_at)) if retry_at else ""
    candidate = {
        "v": VERSION,
        "id": key,
        "channel_id": channel,
        "source_sha256": source,
        "export_sha256": export,
        "export_path": _text(export_path, "export_path", 4096),
        "title": _text(title, "title", 500),
        "consent": approved,
        "state": "intent",
        "attempts": 0,
        "max_attempts": attempts_limit,
        "retry_at": retry,
        "next_try": retry,
        "claim_token": "",
        "lease_until": "",
        "created_at": _iso(moment),
        "updated_at": _iso(moment),
    }
    if _order_bytes(candidate) > MAX_ORDER_BYTES:
        raise PublicationError("Publication order exceeds its byte bound")
    path = state_path(channel)
    with _exclusive(path):
        state = _load(path, channel)
        orders = state["orders"]
        if len(orders) >= MAX_ORDERS and key not in orders:
            raise PublicationError("Publication order count bound reached")
        existing = orders.get(key)
        if existing is not None:
            if not isinstance(existing, dict) or existing.get("id") != key:
                raise PublicationError("Publication state contains an invalid order")
            existing_consent = existing.get("consent")
            if (not isinstance(existing_consent, dict)
                    or existing_consent.get("approved") is not True
                    or existing_consent.get("channel_id") != channel
                    or existing_consent.get("source_sha256") != source
                    or existing_consent.get("export_sha256") != export):
                raise PublicationError("A different consent already owns this publication identity")
            # Order creation is idempotent.  A renewed approval cannot reset
            # attempts, revive uncertain work, or replace shipped proof.
            return dict(existing)
        orders[key] = candidate
        _save(path, state)
    return dict(candidate)


# Readable alternative for UI/CLI callers.
place_order = create_order


def get_order(channel_id: str, source_sha256: str, export_sha256: str) -> dict | None:
    channel = _channel_id(channel_id)
    key = publication_id(channel, source_sha256, export_sha256)
    path = state_path(channel)
    with _exclusive(path):
        order = _load(path, channel)["orders"].get(key)
    return dict(order) if isinstance(order, dict) else None


def _find_order(state: dict, channel: str, source: str, export: str) -> dict:
    key = publication_id(channel, source, export)
    order = state["orders"].get(key)
    if not isinstance(order, dict) or order.get("id") != key:
        raise PublicationRefused("No durable publication order exists for this channel and export",
                                 "no-order")
    if (order.get("channel_id") != channel or order.get("source_sha256") != source
            or order.get("export_sha256") != export or order.get("state") not in STATES):
        raise PublicationError("Stored publication order has an invalid identity or state")
    return order


def _refuse(order: dict, reason: str, message: str):
    raise PublicationRefused(message, reason, order)


def claim(channel_id: str, source_sha256: str, export_sha256: str, *,
          now=None, lease_seconds: int = DEFAULT_LEASE_SECONDS) -> dict:
    """Atomically lease the next attempt.  Only one holder can win."""
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    lease = _integer(lease_seconds, "lease_seconds", 1, 3600)
    moment = _now(now)
    path = state_path(channel)
    with _exclusive(path):
        state = _load(path, channel)
        order = _find_order(state, channel, source, export)
        status = order["state"]
        if status == "shipped":
            _refuse(order, "shipped", "This export already has a shipped publication proof")
        if status == "uncertain":
            _refuse(order, "uncertain", "Publication is uncertain; reconcile before any retry")
        attempts = order.get("attempts")
        limit = order.get("max_attempts")
        if type(attempts) is not int or attempts < 0 or type(limit) is not int or limit < 1:
            raise PublicationError("Stored publication attempt counters are invalid")
        if attempts >= limit:
            order["state"] = "uncertain"
            order["reason"] = "Attempt budget exhausted without shipped proof"
            order["claim_token"] = ""
            order["lease_until"] = ""
            order["updated_at"] = _iso(moment)
            _save(path, state)
            _refuse(order, "max-attempts", "Publication attempt budget is exhausted; reconcile")
        retry = order.get("next_try") or order.get("retry_at") or ""
        if retry and _now(retry) > moment:
            _refuse(order, "not-due", "Publication retry is not due yet")
        if order.get("claim_token") or order.get("lease_until"):
            lease_until = _now(order.get("lease_until"))
            if lease_until > moment:
                _refuse(order, "claimed", "Publication already has an unexpired atomic claim")
            order["state"] = "uncertain"
            order["reason"] = "Publication claim expired without completion; reconcile"
            order["claim_token"] = ""
            order["lease_until"] = ""
            order["updated_at"] = _iso(moment)
            _save(path, state)
            _refuse(order, "uncertain", "Publication claim expired; reconcile before any retry")
        token = uuid.uuid4().hex
        order["state"] = "intent"
        order["attempts"] = attempts + 1
        order["claim_token"] = token
        order["lease_until"] = _iso(moment + dt.timedelta(seconds=lease))
        order["last_attempt_at"] = _iso(moment)
        order["retry_at"] = ""
        order["next_try"] = ""
        order["updated_at"] = _iso(moment)
        order.pop("reason", None)
        _save(path, state)
        result = dict(order)
        result["claimed"] = True
        return result


def _identity(order: dict):
    return (_channel_id(order.get("channel_id")),
            _digest(order.get("source_sha256"), "source_sha256"),
            _digest(order.get("export_sha256"), "export_sha256"))


def complete(channel_id: str, source_sha256: str, export_sha256: str, *,
             claim_token: str, video_id: str, now=None) -> dict:
    """Record shipped proof; only the current unexpired claim holder may call."""
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    token = _text(claim_token, "claim_token", 64, True)
    video = _text(video_id, "video_id", 128, True)
    moment = _now(now)
    path = state_path(channel)
    with _exclusive(path):
        state = _load(path, channel)
        order = _find_order(state, channel, source, export)
        if order.get("claim_token") != token:
            raise PublicationRefused("Publication claim token does not own this attempt",
                                     "claim-mismatch", order)
        if _now(order.get("lease_until")) <= moment:
            order["state"] = "uncertain"
            order["reason"] = "Completion arrived after the claim lease expired"
            order["updated_at"] = _iso(moment)
            _save(path, state)
            raise PublicationRefused("Publication claim expired; use reconciliation with the video id",
                                     "uncertain", order)
        order["state"] = "shipped"
        order["video_id"] = video
        order["shipped_at"] = _iso(moment)
        order["claim_token"] = ""
        order["lease_until"] = ""
        order["retry_at"] = ""
        order["next_try"] = ""
        order["updated_at"] = _iso(moment)
        order.pop("reason", None)
        _save(path, state)
        return dict(order)


mark_shipped = complete


def fail(channel_id: str, source_sha256: str, export_sha256: str, *,
         claim_token: str, error: str = "", uncertain: bool = False,
         retry_at=None, now=None) -> dict:
    """Release a claim.  Unknown outcomes become uncertain and cannot retry."""
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    token = _text(claim_token, "claim_token", 64, True)
    if type(uncertain) is not bool:
        raise PublicationError("uncertain must be a boolean")
    moment = _now(now)
    path = state_path(channel)
    with _exclusive(path):
        state = _load(path, channel)
        order = _find_order(state, channel, source, export)
        if order.get("claim_token") != token:
            raise PublicationRefused("Publication claim token does not own this attempt",
                                     "claim-mismatch", order)
        expired = _now(order.get("lease_until")) <= moment
        attempts = order.get("attempts")
        limit = order.get("max_attempts")
        if type(attempts) is not int or type(limit) is not int:
            raise PublicationError("Stored publication attempt counters are invalid")
        detail = _text(error, "error", 1000)
        order["last_error"] = detail
        order["claim_token"] = ""
        order["lease_until"] = ""
        order["updated_at"] = _iso(moment)
        if uncertain or expired or attempts >= limit:
            order["state"] = "uncertain"
            order["reason"] = detail or ("Claim expired without completion" if expired
                                         else "Attempt budget exhausted without shipped proof")
            order["retry_at"] = ""
            order["next_try"] = ""
        else:
            delay = min(60 * (2 ** max(0, attempts - 1)), 3600)
            retry = _now(retry_at) if retry_at else moment + dt.timedelta(seconds=delay)
            order["state"] = "intent"
            order["retry_at"] = _iso(retry)
            order["next_try"] = _iso(retry)
            order.pop("reason", None)
        _save(path, state)
        return dict(order)


def mark_uncertain(channel_id: str, source_sha256: str, export_sha256: str, *,
                   reason: str, claim_token: str = "", now=None) -> dict:
    """Record an unknown outcome.  A supplied token must own the active claim."""
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    token = _text(claim_token, "claim_token", 64)
    detail = _text(reason, "reason", 1000, True)
    moment = _now(now)
    path = state_path(channel)
    with _exclusive(path):
        state = _load(path, channel)
        order = _find_order(state, channel, source, export)
        if order["state"] == "shipped":
            return dict(order)
        if token and order.get("claim_token") != token:
            raise PublicationRefused("Publication claim token does not own this attempt",
                                     "claim-mismatch", order)
        order["state"] = "uncertain"
        order["reason"] = detail
        order["claim_token"] = ""
        order["lease_until"] = ""
        order["retry_at"] = ""
        order["next_try"] = ""
        order["updated_at"] = _iso(moment)
        _save(path, state)
        return dict(order)


def reconcile(channel_id: str, source_sha256: str, export_sha256: str, *,
              video_id: str = "", confirmed_absent: bool = False,
              evidence: str = "", now=None) -> dict:
    """Apply explicit reconciliation evidence; never guess or query a channel.

    A nonempty video ID is an attested shipped proof.  ``confirmed_absent``
    may return uncertain work to intent only with nonempty evidence and only
    if attempts remain.  Missing/ambiguous evidence leaves the order uncertain.
    """
    channel = _channel_id(channel_id)
    source = _digest(source_sha256, "source_sha256")
    export = _digest(export_sha256, "export_sha256")
    video = _text(video_id, "video_id", 128)
    proof = _text(evidence, "evidence", 1000)
    if type(confirmed_absent) is not bool:
        raise PublicationError("confirmed_absent must be a boolean")
    if video and confirmed_absent:
        raise PublicationError("Reconciliation evidence contradicts itself")
    moment = _now(now)
    path = state_path(channel)
    with _exclusive(path):
        state = _load(path, channel)
        order = _find_order(state, channel, source, export)
        if order["state"] == "shipped":
            if video and order.get("video_id") != video:
                raise PublicationRefused("A different video ID already owns this publication",
                                         "shipped-mismatch", order)
            return dict(order)
        if order.get("claim_token") and _now(order.get("lease_until")) > moment:
            raise PublicationRefused("Cannot reconcile while a publication claim is active",
                                     "claimed", order)
        order["claim_token"] = ""
        order["lease_until"] = ""
        order["updated_at"] = _iso(moment)
        if video:
            order["state"] = "shipped"
            order["video_id"] = video
            order["shipped_at"] = _iso(moment)
            order["reconciliation_evidence"] = proof
            order["retry_at"] = ""
            order["next_try"] = ""
            order.pop("reason", None)
        elif confirmed_absent and proof:
            attempts = order.get("attempts")
            limit = order.get("max_attempts")
            if type(attempts) is not int or type(limit) is not int or attempts >= limit:
                order["state"] = "uncertain"
                order["reason"] = "Absence was attested but no attempts remain"
            else:
                order["state"] = "intent"
                order["retry_at"] = _iso(moment)
                order["next_try"] = _iso(moment)
                order["reconciliation_evidence"] = proof
                order.pop("reason", None)
        else:
            order["state"] = "uncertain"
            order["reason"] = proof or "No conclusive reconciliation evidence"
        _save(path, state)
        return dict(order)


def verify_export_receipt(export_path):
    import clip_engine as engine

    export_path = Path(export_path).expanduser().resolve()
    receipt_path = export_path.with_suffix(".json")
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"),
                             object_pairs_hook=_unique_object)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise PublicationError("Clip export receipt is missing or unreadable") from exc
    if (not isinstance(receipt, dict) or receipt.get("v") != VERSION
            or receipt.get("status") != "exported"):
        raise PublicationError("Clip export receipt is not a verified export")
    source_id = _digest(receipt.get("source_id"), "receipt source_id")
    files = receipt.get("files")
    expected_files = [export_path, export_path.with_suffix(".srt"), receipt_path]
    if (not isinstance(files, list) or len(files) != 3
            or any(not isinstance(item, str) or not Path(item).is_absolute() for item in files)
            or [Path(item).resolve() for item in files] != expected_files):
        raise PublicationError("Clip export receipt has an invalid file set")
    try:
        project = engine.load_project(engine.state_root() / "projects" / (source_id + ".json"))
        if receipt.get("source") != project["source"]:
            raise PublicationError("Clip export receipt names a different source")
        digests = receipt.get("output_sha256")
        if not isinstance(digests, dict):
            raise PublicationError("Clip export receipt has no output fingerprints")
        recorded_export = _digest(digests.get(files[0]), "receipt export_sha256")
        if file_sha256(export_path) != recorded_export:
            raise PublicationError("Clip export bytes changed after their verified receipt")
        if file_sha256(project["source"]) != source_id:
            raise PublicationError("Clip source bytes changed after their verified receipt")
        engine.verify_output_receipts(files, "export", project)
        if receipt not in project["exports"]:
            raise PublicationError("Clip export receipt is not registered in its source project")
    except (engine.ClipError, OSError, ValueError, TypeError, KeyError) as exc:
        raise PublicationError(f"Clip export verification failed: {exc}") from exc
    return receipt, source_id, recorded_export


def claim_export(channel_id: str, export_path) -> dict:
    """Verify a clip receipt and atomically claim its matching durable order."""
    channel = _channel_id(channel_id)
    export = Path(export_path).expanduser().resolve()
    _receipt, source, recorded_export = verify_export_receipt(export)
    return claim(channel, source, recorded_export)


def verify_claim(claim: dict, export_path) -> dict:
    """Recheck the consented source and export bytes immediately before upload."""
    if not isinstance(claim, dict) or not claim.get("claimed"):
        raise PublicationError("A claimed export publication is required")
    channel, source, export = _identity(claim)
    path = Path(export_path).expanduser().resolve()
    _receipt, actual_source, actual_export = verify_export_receipt(path)
    if (actual_source, actual_export) != (source, export):
        raise PublicationError("Clip source or export bytes changed after publication claim")
    token = _text(claim.get("claim_token"), "claim_token", 64, True)
    ledger = state_path(channel)
    with _exclusive(ledger):
        state = _load(ledger, channel)
        order = _find_order(state, channel, source, export)
        if order["state"] != "intent" or order.get("claim_token") != token:
            _refuse(order, "claim-mismatch", "Publication claim no longer owns this attempt")
        if _now(order["lease_until"]) <= _now():
            order["state"] = "uncertain"
            order["reason"] = "Publication claim expired before upload; reconcile"
            order["claim_token"] = ""
            order["lease_until"] = ""
            order["updated_at"] = _iso(_now())
            _save(ledger, state)
            _refuse(order, "uncertain", "Publication claim expired before upload; reconcile")
        return {**order, "claimed": True}


def complete_export(claim: dict, video_id: str, *, now=None) -> dict:
    """Complete a claim returned by :func:`claim_export`."""
    if not isinstance(claim, dict) or not claim.get("claimed"):
        raise PublicationError("A claimed export publication is required")
    channel, source, export = _identity(claim)
    return complete(channel, source, export, claim_token=claim.get("claim_token", ""),
                    video_id=video_id, now=now)


def fail_export(claim: dict, *, error: str = "", uncertain: bool = True,
                retry_at=None, now=None) -> dict:
    """Release an export claim; upload failures default to uncertain."""
    if not isinstance(claim, dict) or not claim.get("claimed"):
        raise PublicationError("A claimed export publication is required")
    channel, source, export = _identity(claim)
    return fail(channel, source, export, claim_token=claim.get("claim_token", ""),
                error=error, uncertain=uncertain, retry_at=retry_at, now=now)
