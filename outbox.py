"""B55: the publish outbox -- intent before the irreversible act, proof after.

The one mistake an audience actually sees is the same Short appearing twice.
Measured 2026-11-10: the queue path checked the ledger before it uploaded
("ATTIC idempotent ship") and the DIRECT path -- the one a single click takes,
which is most of them -- did not. It uploaded, then wrote the ledger inside an
`except Exception: pass`. A crash, a power cut or a killed laptop in the second
between those two lines was a double publish with no evidence at all, and the
next click could not know.

The fix is the oldest pattern for this exact shape: record the intent, do the
irreversible thing, record the answer -- and reconcile anything that ended up
in between. `python main.py --outbox` is that reconciliation, and it is the
only honest place to answer "did last night's video actually go out?".

This module owns the pattern for the WHOLE product, not one caller: six doors
upload (the CLI direct ship, the queue, the crew, the Tk app, the Qt
controller, the late-upload button) and all six call upload_engine.upload_video,
so the refusal lives there and reads this file. No import of main, no import of
upload_engine -- that is what lets the chokepoint use it without a cycle.

States: "" never intended, "intent" we meant to publish and cannot prove we
did, "shipped" an id came back. An unconfirmed intent REFUSES a re-publish:
the safe answer to "did it go out?" is never "try again and find out".
"""
import datetime as _dt
import json as _json
import os as _os
from pathlib import Path

from safe_state import append_jsonl, read_json

BASE = Path(__file__).resolve().parent
OUTPUT_DIR = BASE / "output"
BOUND = 6000


def _rows_path() -> Path:
    return OUTPUT_DIR / ".forge" / "outbox.jsonl"


def publish_key(file: str) -> str:
    """The identity a publish is deduped on: the finished file's stem.

    Deliberately the same string _record_upload writes into its own ledger as
    "run", so the outbox and the upload ledger agree without a second table.
    A re-render under a new name is a new key by design: a repaired video is
    allowed to ship, a duplicate is not. Never raises."""
    try:
        _s = _os.path.splitext(_os.path.basename(str(file or "")))[0]
        if _s.endswith("_final"):
            _s = _s[:-len("_final")]
        return _s[:120]
    except Exception:  # noqa: BLE001
        return ""


def _shipped_ids() -> dict:
    """key -> video id, from the ledger every upload door already writes.

    The field is "run_id": measured 2026-11-11 on the live ledger, 19 of 68
    rows carry it and 0 carry "run", so reading "run" guarded nothing at all.
    23 rows carry only "file", so the key is derived from the file name when
    the run tag is missing. Never raises."""
    try:
        _data = read_json(str(OUTPUT_DIR / ".uploads.json"), [])
        _out = {}
        for _e in (_data if isinstance(_data, list) else []):
            if not isinstance(_e, dict):
                continue
            _k = str(_e.get("run_id") or "").strip()
            if not _k:
                _k = publish_key(str(_e.get("file") or ""))
            _i = str(_e.get("id") or _e.get("video_id") or "").strip()
            if _k and _i:
                _out[_k[:120]] = _i
        return _out
    except Exception:  # noqa: BLE001
        return {}


def _last_row(key: str) -> dict:
    """The newest outbox row for this key, or {}. Never raises."""
    _last = {}
    try:
        with open(_rows_path(), encoding="utf-8", errors="replace") as _fh:
            for _ln in _fh:
                try:
                    _r = _json.loads(_ln)
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(_r, dict) and str(_r.get("key") or "") == key:
                    _last = _r
    except Exception:  # noqa: BLE001
        return {}
    return _last


def outbox_state(key: str) -> str:
    """What the outbox last said about this key. Reads the shipped ledger too,
    because a row written before this file existed proves the publish just as
    well. Never raises."""
    try:
        if not key:
            return ""
        if key in _shipped_ids():
            return "shipped"
        return str(_last_row(key).get("state") or "")
    except Exception:  # noqa: BLE001
        return ""


def outbox_note(key: str, state: str, run_id: str = "", file: str = "",
                title: str = "", video_id: str = "", channel_id: str = "") -> bool:
    """Write one durable line of the publish story. Intent BEFORE the call,
    shipped AFTER it. Returns False when the row cannot be fsynced; callers at
    an irreversible door must refuse rather than treating bookkeeping as
    optional. The channel scope is recorded without changing legacy keys."""
    try:
        if not key:
            return False
        return bool(append_jsonl(str(_rows_path()), {
            "time": _dt.datetime.now().isoformat(timespec="seconds"),
            "key": key, "state": state, "run_id": str(run_id)[:80],
            "file": str(file)[:200], "title": str(title)[:120],
            "video_id": str(video_id)[:40],
            "channel_id": str(channel_id)[:128]}, bound=BOUND))
    except Exception:  # noqa: BLE001
        return False


def refusal(file: str) -> str:
    """Why this file may NOT be published, or "" when it may.

    "shipped": an id is on the ledger -- a second upload is a duplicate the
    audience sees. "intent": an earlier attempt wrote its intent and no id
    came back, so the video may already be live; the owner reconciles with
    --outbox, the machine does not guess. Never raises: a reader that cannot
    read returns "" and the caller's own guard law decides what that costs."""
    try:
        _k = publish_key(file)
        if not _k:
            return ""
        _st = outbox_state(_k)
        if _st == "shipped":
            _id = (_shipped_ids().get(_k)
                   or str(_last_row(_k).get("video_id") or "")
                   or "in the outbox")
            return (f"'{_k}' is already on the channel (id {_id}). "
                    "Nothing uploaded.")
        if _st == "intent":
            return (f"'{_k}' has a publish intent with no video id: an earlier "
                    "attempt may already have put it on the channel. Check it "
                    "with `python main.py --outbox` before publishing again.")
        return ""
    except Exception:  # noqa: BLE001
        return ""


def print_outbox(days: int = 14) -> str:
    """The reconciliation door: what we meant to publish, and what we can
    prove went out. Never raises."""
    try:
        _cut = _dt.datetime.now() - _dt.timedelta(days=max(1, int(days)))
        _rows = []
        try:
            with open(_rows_path(), encoding="utf-8", errors="replace") as _fh:
                for _ln in _fh:
                    try:
                        _r = _json.loads(_ln)
                    except Exception:  # noqa: BLE001
                        continue
                    if isinstance(_r, dict):
                        _rows.append(_r)
        except FileNotFoundError:
            return ("no outbox rows yet: this build has not attempted a "
                    "direct publish since B55 landed.")
        _ids = _shipped_ids()
        _by = {}
        for _r in _rows:
            _k = str(_r.get("key") or "?")
            try:
                _d = _dt.datetime.fromisoformat(str(_r.get("time") or ""))
            except Exception:  # noqa: BLE001
                continue
            if _d < _cut:
                continue
            _by[_k] = (str(_r.get("state") or ""), _d,
                       str(_r.get("video_id") or ""))
        # The ledger outranks the outbox: a shipped row written by a door that
        # never wrote an intent still proves the publish.
        for _k, _i in _ids.items():
            if _k in _by and _by[_k][0] != "shipped":
                _by[_k] = ("shipped", _by[_k][1], _i)
        _un = [k for k, v in _by.items() if v[0] != "shipped"]
        _out = [f"Outbox, last {days} day(s): {len(_by)} publish(es) "
                f"attempted, {len(_by) - len(_un)} provably shipped."]
        if _un:
            _out.append("  UNCONFIRMED -- the intent is written and no id "
                        "came back. Check these on the channel BEFORE "
                        "re-running the topic; a re-run can double-publish:")
            for _k in sorted(_un):
                _v = _by[_k]
                _out.append(f"   {_k:<52} intent "
                            f"{_v[1].isoformat(timespec='seconds')}")
        return "\n".join(_out)
    except Exception as _eP:  # noqa: BLE001
        return f"outbox unreadable: {_eP}"