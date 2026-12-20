"""JOJO Studio -- Qt controller / state layer.

This is the seam between the Qt shell (app_qt.py) and the product's Tk-free
backend (main, content_gen, tts_engine, director, company, studio_agents,
upload_engine, scout_engine, ...). It is a faithful port of the worker half of
app.py's Studio class -- the pipeline orchestration, the config snapshot, the
settings persistence -- with the Tk calls swapped for the one mechanism Qt
gives a background thread: push onto a queue the GUI thread drains on a timer.

Why queues and not direct Qt signals from the worker: the contract that made
the Tk app safe is "read widgets only on the GUI thread, work on a worker
thread, marshal results back through an event queue". app.py used
``self.after(0, ...)`` + ``self.log_q`` for that. A QThread callback fired
straight from a python ``threading.Thread`` is not safe; a queue drained by a
GUI QTimer is. So ``log_q`` / ``status_q`` here are the exact analogue of
``log_q`` / ``after(0, status.set)`` there -- the backend worker bodies below
are otherwise unchanged.

Nothing here renders. Nothing in app.py's backend is edited. The design tokens
come from theme.py, the same as the shell.
"""
import asyncio
import io
import json
import os
import queue
import re
import signal
import sys
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PySide6 import QtCore  # noqa: E402

from content_gen import BRAND_HANDLE  # noqa: E402
from connection_checks import ProbeRunner  # noqa: E402
from safe_state import plural  # noqa: E402

OUTPUT_DIR = BASE_DIR / "output"
SETTINGS_FILE = BASE_DIR / "app_settings.json"
DRAFT_FILE = BASE_DIR / "draft.json"

NICHES = ["Auto", "Finance", "Business", "Tech", "Motivation"]
# Same rule as app.py: the menu lists the lanes the director can actually pick,
# read from one place so the Qt shell and the Tk shell cannot disagree with the
# machine about what this channel is about.
try:
    from director import NICHES as _DIRECTOR_NICHES
    NICHES = [str(n) for n in _DIRECTOR_NICHES if n]
except Exception:  # noqa: BLE001
    pass
STAGES = ["Script", "Voice", "Clips", "Render", "Sound", "Merge", "Uploaded"]
LOG_MAX_LINES = 4000


# ----------------------------------------------------------------- state
class AppState:
    """Unified config for JOJO Studio. Pure data, no toolkit -- copied from
    app.py so the Qt app never has to import the Tk module to reuse it."""

    def __init__(self):
        self.niche = "Auto"
        self.voice = "English Female - Ava (default, internet)"
        self.watermark = True
        self.visual = True
        self.clips = 2
        self.thumb_style = "auto"
        self.stagger = False
        self.fast = False
        self.reels_upload = False
        self.review = False
        self.upload = False
        self.brand_handle = ""
        self.voice_fallback = False
        self.topic = ""
        self.video_title = ""
        self.reels_url = ""

    def update(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)

    def to_dict(self):
        return self.__dict__.copy()

    def from_dict(self, data):
        self.update(**data)


class LogWriter(io.TextIOBase):
    """Tee the pipeline's stdout/stderr into the log queue + a disk log.

    Copied from app.py -- the render engine prints, and this is how those
    prints reach the on-screen log without the engine knowing about any UI.
    """

    def __init__(self, q, disk_path=None):
        self.q = q
        self.disk = disk_path
        self._buf = ""

    def writable(self):
        return True

    def write(self, s):
        try:
            self._buf += s
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                if line.strip():
                    self.q.put(line + "\n")
                else:
                    self.q.put("\n")
        except Exception:  # noqa: BLE001
            pass
        if self.disk:
            try:
                with open(self.disk, "a", encoding="utf-8", errors="replace") as fh:
                    fh.write(s)
            except Exception:  # noqa: BLE001
                pass
        return len(s)

    def flush(self):
        pass


def _uploads_ledger():
    try:
        rows = json.loads((OUTPUT_DIR / ".uploads.json").read_text(
            encoding="utf-8"))
        return rows if isinstance(rows, list) else []
    except Exception:  # noqa: BLE001
        return []


def _jsonl_count(name):
    try:
        p = OUTPUT_DIR / name
        if not p.exists():
            return 0
        return sum(1 for ln in p.read_text(encoding="utf-8", errors="replace")
                   .splitlines() if ln.strip())
    except Exception:  # noqa: BLE001
        return 0


def _shipped_stems():
    out = set()
    for r in _uploads_ledger():
        if not isinstance(r, dict):
            continue
        for k in ("file", "run_id"):
            v = str(r.get(k) or "").strip()
            if v:
                out.add(v)
    return out


# A "*_final.mp4" that holds no picture is not a finished video. Measured
# 2026-12-16: every shelf surface counted whatever bytes were on disk, so an
# ffmpeg run killed mid-mux left a 0-byte stub that the scoreboard called
# "rendered", the Clips page listed as watchable, and last_ship() named as the
# owner's newest work. The ship path refuses to upload a stub; a screen that
# celebrates one is the same lie wearing a number. The smallest real short on
# this shelf is 3.1 MB, so 1 MiB is a floor that cannot mislabel finished work.
MIN_VIDEO_BYTES = 1024 * 1024


def watchable(path) -> bool:
    """True only for an mp4 with enough bytes to have picture in it."""
    try:
        return int(Path(str(path or "")).stat().st_size) >= MIN_VIDEO_BYTES
    except (OSError, ValueError):
        return False


def _queue_waiting():
    """How many ship orders are actually waiting to fire, not how many lines
    the file holds. Measured 2026-12-18: the "Queued - waiting to ship" tile
    counted every row in `.ship_queue.jsonl`, including the five the owner and
    the door had voided, so it promised him five videos on their way when none
    were. Only `status == "queued"` can reach the network. Never raises.
    """
    n = 0
    try:
        for ln in (OUTPUT_DIR / ".ship_queue.jsonl").read_text(
                encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(r, dict) and str(r.get("status") or "") == "queued":
                n += 1
    except Exception:  # noqa: BLE001
        return 0
    return n


def get_stats():
    """(ready, uploaded, queued, failed) -- ported from app.get_stats so the
    Qt app never imports the Tk module for its scoreboard."""
    shipped = _shipped_stems()
    ready = 0
    try:
        for p in OUTPUT_DIR.glob("*_final.mp4"):
            if not watchable(p):
                continue
            stem = p.stem
            base = stem[:-6] if stem.endswith("_final") else stem
            if p.name in shipped or stem in shipped or base in shipped:
                continue
            ready += 1
    except Exception:  # noqa: BLE001
        ready = 0
    return (ready, len(_uploads_ledger()),
            _queue_waiting(),
            _jsonl_count(".failed_runs.jsonl"))


DIET_SHELF = OUTPUT_DIR / ".forge" / "diet_top10.json"
DIRECTIVE = OUTPUT_DIR / ".directive.json"


def _shelf_doc():
    """The diet shelf as it sits on disk. Read-only by construction: the
    picker's own `director.diet_shelf()` re-cuts a stale lane, which means
    network, writes and a minute of CPU -- a page refresh is not allowed to
    start a scout, so the screen reads the file the last scout left."""
    try:
        d = json.loads(DIET_SHELF.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _pickable(topic, mocked, held):
    """The two doors that cost a pick and are safe to read here. Everything
    else the real picker applies (cooldown ledgers, headline subjects, score
    floors) writes or waits, so the card says "from today's shelf" rather than
    promising the exact row the director will land on."""
    try:
        if mocked(str(topic or "")):
            return False
    except Exception:  # noqa: BLE001
        pass
    try:
        if held(str(topic or "")):
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def shelf_board():
    """[(lane, rows, hours_old)] for every lane the director can rotate,
    newest shelf first. Never raises; an unreadable shelf reads as empty."""
    doc = _shelf_doc()
    rows_by_lane = doc.get("rows") or {}
    meta = doc.get("meta") or {}
    try:
        import director as D
        lanes = [str(n) for n in D.NICHES if n]
    except Exception:  # noqa: BLE001
        lanes = [str(k).capitalize() for k in rows_by_lane]
    try:
        from content_gen import mocks_subject as _mock
    except Exception:  # noqa: BLE001
        _mock = lambda _t: False  # noqa: E731
    try:
        from scout_engine import lane_hold as _held
    except Exception:  # noqa: BLE001
        _held = lambda _t: ""  # noqa: E731
    import datetime as _dt
    out = []
    for lane in lanes:
        raw = rows_by_lane.get(lane.lower()) or []
        keep = [r for r in raw if isinstance(r, dict)
                and _pickable(r.get("topic"), _mock, _held)]
        at = str(((meta.get(lane.lower()) or {}).get("at")) or "")
        age = None
        try:
            age = round((_dt.datetime.now() - _dt.datetime.fromisoformat(at)
                         ).total_seconds() / 3600.0, 1)
        except Exception:  # noqa: BLE001
            pass
        out.append((lane, keep, age))
    return out


def today_plan(lane=""):
    """What this machine would ship if he pressed one button, plus the honest
    label for how it was found.

    "order"  -- director.issue() already ran today; this is the real order.
    "shelf"  -- no order yet; this is the top of the shelf the picker reads.
    "empty"  -- nothing on disk; the button will scout before it writes.

    `lane` is the Create page's lane box. When it names a lane the run will
    actually use, the plan is cut for that lane; an order for a different lane
    is not this run's order, and showing it as one is how a screen ends up
    promising Stories while the job card says Tech.
    """
    plan = {"kind": "empty", "lane": "", "topic": "", "why": "",
            "verdict": "", "alternates": [], "asof": "", "voice": "",
            "lanes": 0, "rows": 0, "held": 0, "manual_lane": False}
    board = shelf_board()
    plan["lanes"] = sum(1 for _l, r, _a in board if r)
    plan["rows"] = sum(len(r) for _l, r, _a in board)
    want = str(lane or "").strip()
    manual = bool(want) and not want.lower().startswith("auto")
    plan["manual_lane"] = manual
    try:
        import director as D
        plan["lane"] = str(D._lead_niche())
    except Exception:  # noqa: BLE001
        plan["lane"] = board[0][0] if board else ""
    if manual:
        plan["lane"] = want
    order = None
    try:
        d = json.loads(DIRECTIVE.read_text(encoding="utf-8"))
        if str(d.get("date") or "") == str(__import__("datetime")
                                           .date.today().isoformat()):
            order = d
    except Exception:  # noqa: BLE001
        order = None
    if order is not None and (not manual or str(order.get("niche") or "")
                               .strip().lower() == want.lower()):
        plan["kind"] = "order"
        plan["lane"] = str(order.get("niche") or plan["lane"])
        plan["topic"] = str(order.get("topic") or "").strip()
        plan["why"] = str(order.get("demand_why")
                          or order.get("why") or "").strip()
        plan["verdict"] = str(order.get("verdict") or "").strip()
        plan["voice"] = str(order.get("voice") or "").strip()
    rows = [r for _l, r, _a in board
            if _l.lower() == str(plan["lane"]).lower()]
    rows = rows[0] if rows else []
    if plan["kind"] != "order":
        if rows:
            plan["kind"] = "shelf"
            plan["topic"] = str(rows[0].get("topic") or "").strip()
            plan["why"] = str(rows[0].get("internal_why")
                              or (rows[0].get("demand") or {}).get("why")
                              or "").strip()
    for r in rows:
        t = str(r.get("topic") or "").strip()
        if not t or t.lower() == str(plan["topic"]).lower():
            continue
        _d = r.get("demand") or {}
        plan["alternates"].append({
            "topic": t,
            "score": r.get("score"),
            "cohort": str(_d.get("cohort") or "").strip(),
            "why": str(r.get("internal_why") or _d.get("why") or "").strip()})
        if len(plan["alternates"]) >= 3:
            break
    for _l, r, a in board:
        if _l.lower() == str(plan["lane"]).lower():
            plan["asof"] = "" if a is None else f"{a:g}h ago"
    return plan


def rotation_board(days=14):
    """What this channel has actually been feeding, lane by lane.

    Built from the two records the machine writes for itself -- the director
    log (one row per order: date, lane, topic) and the uploads ledger (one row
    per publish: time, title, privacy). Nothing here asks YouTube: the Growth
    page opens instantly and shows a number that is true on this disk, which is
    the honest version of a page that used to be half empty until a scout ran.

    Returns {"window": days, "shipped": n, "streak": n, "orders": n,
    "lanes": [{lane, orders, shipped, last}], "per_day": [{date, shipped,
    orders}], "titles": [{title, date, id}]}. Never raises.
    """
    import datetime as _dt
    today = _dt.date.today()
    window = [(today - _dt.timedelta(days=i)).isoformat()
              for i in range(days)]
    seen = set(window)
    lanes, per_day, titles = {}, {d: {"shipped": 0, "orders": 0} for d in window}, []
    orders = 0
    try:
        for ln in (OUTPUT_DIR / ".director_log.jsonl").read_text(
                encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            d = str(rec.get("date") or "")[:10]
            lane = str(rec.get("niche") or "").strip() or "unlabeled"
            if d in seen:
                per_day[d]["orders"] += 1
                orders += 1
            e = lanes.setdefault(lane, {"lane": lane, "orders": 0,
                                        "shipped": 0, "last": ""})
            if d in seen:
                e["orders"] += 1
            if d >= e["last"]:
                e["last"] = d
    except Exception:  # noqa: BLE001
        pass
    shipped = 0
    shipped_days = set()
    try:
        for rec in _uploads_ledger():
            if not isinstance(rec, dict):
                continue
            d = str(rec.get("time") or "")[:10]
            t = str(rec.get("title") or "").strip()
            vid = str(rec.get("video_id") or rec.get("id") or "").strip()
            if d in seen:
                per_day[d]["shipped"] += 1
                shipped += 1
                shipped_days.add(d)
            if t:
                titles.append({"title": t, "date": d, "id": vid})
            lane = str(rec.get("niche") or "").strip()
            if lane and d:
                e = lanes.setdefault(lane, {"lane": lane, "orders": 0,
                                            "shipped": 0, "last": ""})
                if d in seen:
                    e["shipped"] += 1
                if d >= e["last"]:
                    e["last"] = d
    except Exception:  # noqa: BLE001
        pass
    streak = 0
    for i in range(days):
        d = (today - _dt.timedelta(days=i)).isoformat()
        if per_day[d]["shipped"]:
            streak += 1
        elif i == 0:
            continue          # today may simply not be finished yet
        else:
            break
    board = sorted(lanes.values(),
                   key=lambda e: (-e["orders"], e["lane"].lower()))
    for e in board:
        if e["last"]:
            try:
                age = (today - _dt.date.fromisoformat(e["last"])).days
                e["age"] = age
            except ValueError:
                e["age"] = None
        else:
            e["age"] = None
    titles.sort(key=lambda t: t["date"], reverse=True)
    return {"window": days, "shipped": shipped, "streak": streak,
            "orders": orders, "lanes": board,
            "per_day": [{"date": d, **per_day[d]} for d in reversed(window)],
            "titles": titles[:8]}


def platform_numbers():
    """The last numbers snapshot, read off disk. Never asks a platform.

    The Grow page opens on this call, so it has to be a file read: a page that
    waits four seconds on Google before it paints is a page that looks broken.
    The network half lives in `Controller.fetch_numbers`, off the GUI thread.
    """
    try:
        import numbers_engine as NE
        snap = NE.read()
        return {"snapshot": snap, "age": NE.age_seconds(snap),
                "lines": NE.table_lines(snap) if snap else []}
    except Exception:  # noqa: BLE001
        return {"snapshot": {}, "age": -1.0, "lines": []}


def machine_counts():
    """(rendered, uploaded, queued, on_disk) for the scoreboard tiles."""
    ready, uploaded, queued, _failed = get_stats()
    try:
        on_disk = sum(1 for _p in OUTPUT_DIR.glob("*_final.mp4")
                      if watchable(_p))
    except Exception:  # noqa: BLE001
        on_disk = 0
    return ready, uploaded, queued, on_disk


def last_ship():
    """The newest finished video this machine made -- session or not.

    (path, title, video_id), or ("", "", "") when nothing exists. The Make
    page's "Last video" card used to fill only from the run that finished in
    this window, so a window opened the next morning said "Nothing rendered
    yet" while the same screen's machine card counted 11 rendered files and 76
    uploads. The ledger is the record; read it.
    """
    try:
        _rows = json.loads((OUTPUT_DIR / ".uploads.json").read_text(
            encoding="utf-8"))
        rows = list(reversed(_rows if isinstance(_rows, list) else []))
    except Exception:  # noqa: BLE001
        rows = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        _f = str(r.get("file") or "")
        _p = _f if os.path.isabs(_f) else str(OUTPUT_DIR / _f)
        if _f and watchable(_p):
            # Not os.path.exists: this path is what the Make page offers to
            # play, and a mux that died mid-run leaves a file that exists and
            # plays nothing. The ledger row stays the record of the upload;
            # the card only names something the owner can actually watch.
            return _p, str(r.get("title") or ""), str(r.get("id") or "")
    try:
        _cands = sorted((p for p in OUTPUT_DIR.glob("*_final.mp4")
                         if watchable(p)),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    except Exception:  # noqa: BLE001
        _cands = []
    if _cands:
        return str(_cands[0]), "", ""
    return "", "", ""


def _s(n):
    """The plural 's', so a count read out loud is English and not a form
    field. Zero takes the plural: "0 runs" is what he says, not "0 run".

    Every path in this section is joined from OUTPUT_DIR when it is used, never
    held in a module constant: OUTPUT_DIR moves (a relocated state folder, a
    test that patches it to an empty temp dir), and a path frozen at import
    time keeps reading the real ledger from inside a sandbox.
    """
    try:
        return "" if int(n or 0) == 1 else "s"
    except (TypeError, ValueError):
        return "s"


# Names only. Joined against OUTPUT_DIR at read time, for the reason in _s().
PROMISES_FILE = ".promises.jsonl"
REELS_QUEUE = ".reels_queue.json"
REELS_HEALTH = ".reels_health.json"
PULSE_FILE = ".views_pulse.json"
#: What a Needs-you button actually did, newest at the tail. The card reads this
#: back, so a button cannot report a fix nobody filed.
ACTIONS_FILE = "actions.jsonl"


def _age_words(when, now=None):
    """"22:55" or "2026-12-16T22:55" -> "41 min ago". Never a bare number:
    a timestamp the owner has to decode is a fact he cannot use."""
    import datetime as _dt
    try:
        s = str(when or "").strip().replace(" ", "T")
        if len(s) == 5:
            _n = now or _dt.datetime.now()
            s = _n.date().isoformat() + "T" + s
        t = _dt.datetime.fromisoformat(s[:16])
    except Exception:  # noqa: BLE001
        return ""
    _n = now or _dt.datetime.now()
    _m = (_n - t).total_seconds() / 60.0
    if _m < 0 or _m != _m:
        return "clock says the future"
    if _m < 60:
        return f"{int(_m)} min ago"
    if _m < 48 * 60:
        return f"{int(_m // 60)} h ago"
    _d = int(_m // (24 * 60))
    return "yesterday" if _d == 1 else f"{_d} days ago"


def _sidecar(video_file):
    """The meta.json a render leaves beside its mp4, or {} when it has none."""
    _f = str(video_file or "").strip()
    if not _f:
        return {}
    _p = Path(_f)
    if not _p.is_absolute():
        _p = OUTPUT_DIR / _f
    _s = Path(str(_p) + ".meta.json")
    try:
        if _s.is_file():
            _d = json.loads(_s.read_text(encoding="utf-8"))
            return _d if isinstance(_d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}
    return {}


def shipped_rows(limit=4):
    """The newest videos this machine actually put on the internet.

    The ledger is the only record of a ship, and a row is listed here only
    while the file behind it still plays: an upload that has since lost its
    source cannot be re-cut, so the card would be promising something the
    machine no longer holds. The Instagram address is read out of the sidecar
    `reels_engine.record_reel_post` writes, because Measured 2026-12-16 the
    first headless reel went live and no screen on this machine could say
    where it was.
    """
    out = []
    for r in reversed(_uploads_ledger()):
        if not isinstance(r, dict):
            continue
        _f = str(r.get("file") or "")
        _p = _f if os.path.isabs(_f) else str(OUTPUT_DIR / _f)
        if not _f or not watchable(_p):
            continue
        _id = str(r.get("id") or "")
        _sc = _sidecar(_f)
        _ig = str((_sc.get("instagram") or {}).get("permalink") or "")
        out.append({
            "title": str(r.get("title") or _sc.get("title") or ""),
            "file": _f, "vid": _id,
            "yt": f"https://youtu.be/{_id}" if _id else "",
            "ig": _ig,
            "when": str(r.get("time") or ""),
            "age": _age_words(r.get("time")),
            "privacy": str(r.get("privacy") or ""),
        })
        if len(out) >= max(1, int(limit or 1)):
            break
    return out


def ship_row_for(path):
    """The ledger row behind one finished file, wherever it sits in the ledger.

    A run hands the screen a path, and a path is the least informative fact the
    machine owns: the ledger holds the title and the id it went public under,
    the sidecar holds the reel address. Painting a finished card from the path
    alone offered "Upload" over a video that had gone live minutes earlier --
    the same lie the front page was rebuilt to remove, one signal later.
    """
    _want = os.path.basename(str(path or "")).lower()
    if not _want:
        return None
    for r in reversed(_uploads_ledger()):
        if not isinstance(r, dict):
            continue
        _f = str(r.get("file") or "")
        if os.path.basename(_f).lower() != _want:
            continue
        _id = str(r.get("id") or "")
        _sc = _sidecar(_f)
        return {"title": str(r.get("title") or _sc.get("title") or ""),
                "file": _f if os.path.isabs(_f) else str(OUTPUT_DIR / _f),
                "vid": _id,
                "yt": f"https://youtu.be/{_id}" if _id else "",
                "ig": str((_sc.get("instagram") or {}).get("permalink") or ""),
                "when": str(r.get("time") or ""),
                "privacy": str(r.get("privacy") or "")}
    return None


def reels_health_text():
    """One honest phrase for the Instagram lane, from the files it writes.

    Never a number invented here: an unreadable health file means the lane was
    never probed, and that is what the row says. Measured 2026-12-18: this row
    read "posting clean" on the same screen where the card two lines above it
    said Instagram was holding 6 posts it could not send, oldest from
    2026-09-14. `fails` counts the last probe; the backlog is a queue fact, and
    a lane with nothing sendable in it is not clean whatever the probe said.
    The queue now outranks the probe.
    """
    _st = reels_state()
    _held = int(_st.get("held") or 0)
    _fresh = int(_st.get("fresh") or 0)
    if _held and not _fresh:
        return (f"{_held} held, none can go"
                f" (oldest {_st.get('oldest') or 'undated'})")
    if _held:
        return f"{_fresh} of {_held} could go now"
    try:
        _rh = json.loads((OUTPUT_DIR / REELS_HEALTH).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return "not probed yet"
    if not isinstance(_rh, dict) or not _rh:
        return "not probed yet"
    if _rh.get("disabled"):
        return "turned off for this account"
    if int(_rh.get("fails") or 0):
        return f"{_rh.get('fails')} posts it refused"
    return "nothing waiting, posting clean"


def channel_pulse():
    """What the channel is doing, as the last pulse measured it -- no network.

    The app's page refresh stays a disk read. The pulse is written by the
    shift's own analytics pass, so the front page shows the number the machine
    last proved, stamped with when, and says "lag" when YouTube was still
    holding views back at that moment. An absent or unreadable pulse is None
    views with the reason, never 0: the owner's whole quarrel with this
    machine started at "not a single view", and a 0 that is really "unknown"
    is the lie that started it.
    """
    try:
        d = json.loads((OUTPUT_DIR / PULSE_FILE).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"views": None, "window": "", "at": "", "lag": False}
    if not isinstance(d, dict):
        return {"views": None, "window": "", "at": "", "lag": False}
    _v = d.get("views")
    try:
        _v = int(_v) if _v is not None else None
    except (TypeError, ValueError):
        _v = None
    return {"views": _v, "window": str(d.get("window") or ""),
            "at": str(d.get("at") or ""), "lag": bool(d.get("lag")),
            **_live_counters()}


def _live_counters():
    """The other clock, read off the numbers snapshot. Still no network.

    `views` above is a report window that lands 24-48h late; this is the sum of
    the counters sitting on the films themselves, which is the only number on
    this machine that moves in the same hour Studio's does. Measured
    2026-12-17 23:5x: pulse said 42, the counters said 447. It is a lifetime sum
    over the films the snapshot read, so it is labelled with its film count and
    never called a window.
    """
    try:
        import numbers_engine as NE
        snap = NE.read()
        rows = (snap.get("youtube") or {}).get("rows") or []
        if not rows:
            return {}
        return {"live": sum(int((r.get("live") or {}).get("views") or 0)
                            for r in rows),
                "live_films": len(rows),
                "live_at": str(snap.get("as_of") or "")}
    except Exception:  # noqa: BLE001
        return {}


def _void_marks():
    """basename -> why this film was pulled off the ship lane, by the queue.

    A gate verdict is arithmetic about pixels; the owner's eye is a different
    authority, and it writes itself into `.ship_queue.jsonl` as a `voided-*`
    status with a `hold_reason`. Measured 2026-12-18: four films he had voided
    by frame review still read gate PASS, so the front page counted them among
    "5 cleared the checks" and "Publish them" would have aired rejected work.
    Read-only, never raises.
    """
    marks = {}
    try:
        for ln in (OUTPUT_DIR / ".ship_queue.jsonl").read_text(
                encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(r, dict):
                continue
            _st = str(r.get("status") or "")
            # "voided" is the vocabulary; a bare hold_reason on a row that is
            # still waiting to fire is a queue note, not the owner pulling a
            # film, so it must not quietly make the button blind to it forever.
            _held_back = _st not in ("queued", "shipped", "published",
                                     "waiting", "intent", "retry")
            if _st.startswith("voided") or (_held_back and r.get("hold_reason")):
                _bn = os.path.basename(str(r.get("file") or ""))
                if _bn:
                    marks[_bn] = (str(r.get("hold_reason") or "").strip()
                                  or _st)
    except Exception:  # noqa: BLE001
        return {}
    return marks


def void_pile():
    """Every film off the YouTube lane, named, with who decided it.

    `_void_marks()` exists so a button cannot count a rejected film as ready;
    this exists so the pile itself is a thing he can see without pressing
    publish. Owner law chosen 2026-12-18: "ship IG, never void YT quietly" -- so
    the voids get a standing surface, a named author (his call versus the ship
    door, which the machine re-earns on its own), and the reason the queue
    holds. Newest first. Read-only, never raises.
    """
    out = []
    try:
        from main import _void_kind
    except Exception:  # noqa: BLE001
        return out
    try:
        for ln in (OUTPUT_DIR / ".ship_queue.jsonl").read_text(
                encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(r, dict):
                continue
            _st = str(r.get("status") or "")
            if not (_st.startswith("voided") or _st == "abandoned"):
                continue
            out.append({"title": str(r.get("title") or "")[:70],
                        "file": os.path.basename(str(r.get("file") or "")),
                        "status": _st,
                        "kind": _void_kind(r),
                        # An abandoned film is not "the machine is working it":
                        # the re-reads ran out. Naming it re-earnable would tell
                        # him a retry is coming when only a re-cut can help.
                        "re_earnable": _st.startswith("voided")
                        and _void_kind(r) != "owner",
                        "reason": str(r.get("hold_reason")
                                      or r.get("void_last_reason") or "")[:240],
                        "tries": int(r.get("void_tries") or 0),
                        "since": str(r.get("voided_at")
                                     or r.get("void_last_checked")
                                     or r.get("ordered_at") or "")})
        out.sort(key=lambda d: d["since"], reverse=True)
    except Exception:  # noqa: BLE001
        return out
    return out


def void_pile_line(pile=None):
    """One honest sentence about the pile, for a tile note or a receipt.

    Counts and the author split, never a bare number: "3 off the lane" is a
    fact he can act on only if he knows whether the machine is working them or
    waiting on him.
    """
    try:
        _p = pile if pile is not None else void_pile()
        if not _p:
            return ""
        _mine = sum(1 for d in _p if d.get("kind") == "owner")
        _closed = sum(1 for d in _p if str(d.get("status") or "")
                      == "abandoned")
        _work = len(_p) - _mine - _closed
        _who = []
        if _mine:
            _who.append(f"{_mine} waiting on you")
        if _work:
            _who.append(f"{_work} the machine re-earns")
        if _closed:
            _who.append(f"{_closed} out of re-reads, need a re-cut")
        _names = ", ".join(str(d.get("title") or d.get("file") or "?")[:26]
                           for d in _p[:2])
        return (f"off the YouTube lane: {len(_p)} ({'; '.join(_who)}) -- "
                f"{_names}")
    except Exception:  # noqa: BLE001
        return ""


def fault_stats(hours=24.0):
    """The failure ledger split into what broke and what merely happened.

    The owner's question is one word -- disease or cold? -- and until
    2026-12-18 the file could not answer it: 1,262 of its 2,000 rows were
    notes (caption writes, quiet hours, footage bans, crew-table stamps) and
    the four script-door parks he had to read were 0.2% of what it printed.
    `main.fault_stats` owns the rule; this is the app's window onto it. A file
    read, never a network call. Never raises.
    """
    try:
        from main import fault_stats as _fs
        return _fs(hours) or {}
    except Exception:  # noqa: BLE001
        return {"faults": 0, "notes": 0, "in_window": 0, "window_h": hours,
                "by": [], "note_shapes": []}


def fault_line(hours=24.0):
    """One sentence: how many faults, of what shape, since when.

    Empty string when the window holds nothing -- a tile that reads "0 faults"
    every day is noise wearing an instrument's clothes, and the tile's own
    default note says more.
    """
    try:
        _s = fault_stats(hours)
        _by = _s.get("by") or []
        if not _by:
            return ""
        _top = ", ".join(f"{v['n']}x {v['provider']}" for v in _by[:3])
        _newest = _by[0].get("newest") or ""
        return (f"what broke in {int(_s.get('window_h') or hours)}h: "
                f"{_s.get('in_window', 0)} ({_top}) -- latest {_newest}; "
                f"{_s.get('notes', 0)} notes filed apart")
    except Exception:  # noqa: BLE001
        return ""


def parked_pile(limit=8):
    """What the machine quarantined, and what a press can actually do about it.

    Until 2026-12-19 the only door on this pile was a command line: a parked run
    printed `retry: python main.py --retry-parked` into the console, and the app
    showed nothing at all -- no count, no title, no reason, no button. The owner's
    words on the same subject: "the fix buttons don't fix a damn thing, so why are
    they there." So this reads the park records and sorts them by what the real
    door (main.retry_parked) will do with each one, because a button that promises
    nine and ships two is the same lie with a nicer label.

    Read-only: one glob, one json per record, one gate receipt per film.
    """
    out = []
    try:
        files = sorted((OUTPUT_DIR / ".parked").glob("*.json"),
                       key=lambda q: q.stat().st_mtime, reverse=True)
    except Exception:  # noqa: BLE001
        return out
    for f in files[:max(1, int(limit or 8))]:
        try:
            r = json.loads(f.read_text(encoding="utf-8") or "{}")
        except Exception:  # noqa: BLE001
            out.append({"name": f.stem, "title": "", "why": "record unreadable",
                        "move": "read"})
            continue
        _pre = bool(r.get("pre_render"))
        _fp = str(r.get("file") or "")
        _gv = ""
        try:
            for cand in (_fp and Path(_fp).with_suffix(".gate.json"),
                         OUTPUT_DIR / (Path(_fp).name[:-4] + ".gate.json")):
                if cand and Path(cand).is_file():
                    _gv = str(json.loads(Path(cand).read_text(
                        encoding="utf-8") or "{}").get("verdict", "")).upper()
                    break
        except Exception:  # noqa: BLE001
            _gv = ""
        if _pre:
            _move = "script only — needs the heal, not an upload"
        elif not _fp or not os.path.isfile(_fp):
            _move = "file gone — nothing to ship"
        elif _gv == "PASS":
            _move = "ships on a press"
        elif _gv == "FAIL":
            _move = "gate still says no — a press re-reads it, never overrules it"
        else:
            _move = "no gate receipt on file — a press will not ship it"
        out.append({"name": f.stem, "title": str(r.get("title") or "")[:70],
                    "why": str(r.get("reason") or r.get("error") or "")[:140],
                    "verdict": _gv or "none", "move": _move,
                    "day": time.strftime("%Y-%m-%d %H:%M", time.localtime(
                        f.stat().st_mtime))})
    return out


def held_films():
    """Finished files that never went public, each with its gate's own verdict.

    `get_stats()` counts them; this names them. A button that promises to
    publish nine has to know that the door will only take the ones whose
    .gate.json says PASS -- the rest are named, not quietly skipped. And PASS
    is not permission: a film the owner voided by eye carries `void`, and the
    publish lane leaves it out however green its gate reads.
    Read-only: one glob and one sidecar per film. Never raises.
    """
    out = []
    try:
        shipped = _shipped_stems()
    except Exception:  # noqa: BLE001
        shipped = set()
    _void = _void_marks()
    try:
        files = sorted(OUTPUT_DIR.glob("*_final.mp4"),
                       key=lambda q: q.stat().st_mtime)
    except Exception:  # noqa: BLE001
        return out
    for p in files:
        try:
            if not watchable(str(p)):
                continue
            stem = p.stem
            base = stem[:-6] if stem.endswith("_final") else stem
            if p.name in shipped or stem in shipped or base in shipped:
                continue
            gate = "no gate file"
            gf = str(p)[:-4] + ".gate.json"
            if os.path.isfile(gf):
                try:
                    gate = str(json.loads(open(gf, encoding="utf-8")
                                          .read() or "{}").get("verdict")
                               or "unreadable").upper()
                except Exception:  # noqa: BLE001
                    gate = "unreadable"
            out.append({"path": str(p), "base": base, "gate": gate,
                        "void": _void.get(p.name, ""),
                        "day": time.strftime("%Y-%m-%d",
                                             time.localtime(p.stat().st_mtime))})
        except Exception:  # noqa: BLE001
            continue
    return out


def plan_hold_note(plan):
    """Why the order on the rail is not going out, when the queue already knows.

    Measured 2026-12-18: the sidebar read "Next up: Travel · 10 AMAZING Travel
    Finds" on the same screen where Needs you said "0 ready to air", because the
    film that topic already produced is voided in the ship queue and the plan
    never looks there. A rail that promises the next thing to air has to know the
    one it already made is off the lane. "" when nothing holds it.
    """
    _topic = "".join(c if c.isalnum() else " " for c in
                     str((plan or {}).get("topic") or "")).lower().strip()
    if not _topic:
        return ""
    try:
        _films = held_films()
    except Exception:  # noqa: BLE001
        return ""
    for f in _films:
        if not str(f.get("void") or ""):
            continue
        _base = "".join(c if c.isalnum() else " "
                        for c in str(f.get("base") or "")).lower()
        if _base.startswith(_topic[:28]):
            return "held by you"
    return ""


def reels_state():
    """The Instagram queue split into what could still send and what cannot.

    Every number here came from a stat() call, not from the row's own claim --
    which is the only reason the card can say "6 reels from September, the files
    were archived and the queue lost the path" instead of the older, unfalsifiable
    "Instagram is holding 6 posts". Read-only, never raises.
    """
    st = {"held": 0, "here": 0, "moved": 0, "gone": 0, "stale": 0,
          "fresh": 0, "oldest": ""}
    try:
        raw = json.loads((OUTPUT_DIR / REELS_QUEUE).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return st
    if not isinstance(raw, list):
        return st
    rows = [e for e in raw if isinstance(e, dict) and e.get("video")]
    st["held"] = len(rows)
    if not rows:
        return st
    st["oldest"] = str(sorted(str(r.get("time") or "") for r in rows)[0])[:10]
    try:
        from reels_engine import REEL_FRESH_DAYS, find_moved, reel_age_days
    except Exception:  # noqa: BLE001
        return st
    for r in rows:
        _v = str(r.get("video") or "")
        _here = os.path.isfile(_v)
        if _here:
            st["here"] += 1
        elif find_moved(_v):
            st["moved"] += 1
        else:
            st["gone"] += 1
        _age = reel_age_days(r)
        if _age is None or _age > REEL_FRESH_DAYS:
            st["stale"] += 1
        elif _here:
            # Only a file that is where the queue says it is, and young enough
            # for the door to accept, can actually be sent. Measured 2026-12-18:
            # every one of the six held reels failed both tests, yet the card
            # still read "Send them" -- and the owner, pressing it, was told
            # "0 posted, 6 reels too old to post unjudged". That is the button
            # that "doesn't do a damn thing", and the honest count is `fresh`.
            st["fresh"] += 1
    return st


def promise_rows():
    """The viewer debts still open, newest first, as the ledger wrote them."""
    try:
        _p = OUTPUT_DIR / PROMISES_FILE
        rows = []
        for ln in _p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(r, dict) and str(r.get("ev") or "") == "open":
                rows.append(r)
        rows.sort(key=lambda r: str(r.get("time") or ""))
        return rows
    except Exception:  # noqa: BLE001
        return []


def failed_run_rows(limit=3):
    """The last few runs the machine's own checks stopped, with their reasons.

    `.failed_runs.jsonl` is a paper trail, not a retry queue -- nothing in this
    repo re-runs a row from it. So the card reads it for the reasons and says
    what happened, instead of promising a retry the code does not have.

    The two hands that write this file disagree on the field names: app.py files
    "ts"/"why", the Qt run files "t"/"detail". Measured 2026-12-18, every reader
    asked for "time"/"reason", got nothing, and printed "no reason filed" beside a
    row that said "EVIDENCE REQUIRED: voice differs from the reviewed edition".
    The names are settled here, once, so no reader has to know who wrote the row.
    """
    try:
        _p = OUTPUT_DIR / ".failed_runs.jsonl"
        rows = []
        for ln in _p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
                if isinstance(r, dict):
                    rows.append(dict(
                        r,
                        time=str(r.get("ts") or r.get("time") or r.get("t") or ""),
                        reason=str(r.get("why") or r.get("reason")
                                   or r.get("detail") or r.get("note") or "")))
            except Exception:  # noqa: BLE001
                continue
        return rows[-limit:][::-1]
    except Exception:  # noqa: BLE001
        return []


def action_receipts(limit=3):
    """What the Needs-you buttons actually did last, newest first.

    A button that works leaves a mark or it is a decoration. The rows are read
    back off disk, so the receipt survives a restart and the card cannot claim
    a fix nobody filed.
    """
    try:
        _p = OUTPUT_DIR / ".forge" / ACTIONS_FILE
        rows = []
        for ln in _p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
                if isinstance(r, dict):
                    rows.append(r)
            except Exception:  # noqa: BLE001
                continue
        return rows[-limit:][::-1]
    except Exception:  # noqa: BLE001
        return []


#: The operations the front page is allowed to offer, and the words each one
#: earns. A row with no entry here gets a "Show them" link and nothing else --
#: the list exists so a label can never promise work the dispatch table lacks.
OPS = {
    "publish_held": "Publish them",
    "send_reels": "Send them",
    "read_debts": "Read the comments",
    "show_reasons": "Show the reasons",
    "retry_parked": "Retry the parked films",
}


def waiting_rows():
    """What the machine is holding back, and what it still owes, in words.

    Every row here is a fact the owner can act on, and every row names the
    operation its button performs (`op`), drawn from what the files actually
    contain right now. Measured 2026-12-18, in the owner's words: "the fixes
    buttons don't fix a damn thing, so why are they there". They were there
    because `action` held a page name, not an operation -- so the card could
    count a debt and jump to a screen about it. Nothing in this list comes from
    a guess, and nothing on it is labelled with a verb the machine will not do.
    """
    rows = []
    _held = held_films()
    _voided = [f for f in _held if f.get("void")]
    _passable = [f for f in _held if f["gate"] == "PASS" and not f.get("void")]
    if _held:
        _gfail = len(_held) - len(_passable) - len(_voided)
        _bits = [f"{len(_passable)} ready to air"]
        if _gfail:
            _bits.append(f"{_gfail} refused by their own checks")
        if _voided:
            _bits.append(f"{len(_voided)} voided by your eye")
        rows.append({
            # "5 cleared the checks, 4 refused by them" was a lie by omission:
            # four of the five had been pulled by the owner after watching them,
            # and a button that publishes a film its owner rejected is the worst
            # thing this card can do. So the voids are counted in the open, and
            # they are not in the number the button acts on.
            "text": f"{len(_held)} finished video{_s(len(_held))} kept here for "
                    f"you, nothing published — {'; '.join(_bits)}",
            "op": "publish_held" if _passable else "",
            "verb": OPS["publish_held"] if _passable else "Show them",
            "action": "clips", "kind": "hold"})
    _fr = _jsonl_count(".failed_runs.jsonl")
    if _fr:
        _last = (failed_run_rows(1) or [{}])[0]
        rows.append({
            "text": f"{_fr} run{_s(_fr)} stopped by the machine's own checks"
                    + (f" — last: {str(_last.get('reason') or 'no reason filed')[:70]}"
                       if _last.get("reason") else ""),
            "op": "show_reasons", "verb": OPS["show_reasons"],
            "action": "crew", "kind": "hold"})
    _pk = parked_pile(limit=200)
    if _pk:
        # The pile gets its own row because it is a different disease from the
        # failed-run list above: those runs never produced a film, these produced
        # one and quarantined it. The counts say what a press can honestly do --
        # films the door will ship now, films the gate still refuses, and scripts
        # that never reached a render -- so the label never promises more than the
        # owner has.
        _film = sum(1 for r in _pk if not r["move"].startswith("script"))
        _air = sum(1 for r in _pk if r["move"].startswith("ships"))
        _rej = sum(1 for r in _pk if "gate still" in r["move"])
        _scr = sum(1 for r in _pk if r["move"].startswith("script"))
        _bits = ([f"{_air} will ship on a press"] if _air else [])
        if _rej:
            _bits.append(f"{_rej} the gate still refuses")
        if _scr:
            _bits.append(f"{_scr} never got past the script")
        rows.append({
            "text": f"{len(_pk)} run{_s(len(_pk))} parked before upload — "
                    f"{_film} with a finished film; "
                    f"{'; '.join(_bits) or 'reasons on the pile'}",
            "op": "retry_parked", "verb": OPS["retry_parked"],
            "action": "crew", "kind": "hold"})
    _rs = reels_state()
    if _rs["held"]:
        _why = []
        if _rs["moved"]:
            _why.append(f"{_rs['moved']} file{_s(_rs['moved'])} archived and the "
                        "queue lost the path")
        if _rs["gone"]:
            _why.append(f"{_rs['gone']} file{_s(_rs['gone'])} no longer on this "
                        "machine")
        if _rs["stale"]:
            _why.append(f"{_rs['stale']} never judged for today's feed")
        # The verb follows the count, not the other way round. With nothing
        # fresh the button cannot send, so it does not say "Send them": if the
        # files merely lost their paths the press still repairs them, and the
        # label says that instead.
        # Every version of this row lands on Library, because that is the page
        # with one working post button per held reel. It used to send him to
        # Settings, where the only door is the drain that refuses them all.
        if _rs.get("fresh"):
            _rv, _rop = OPS["send_reels"], "send_reels"
        elif _rs["moved"]:
            _rv, _rop = "Reconnect the files", "send_reels"
        else:
            _rv, _rop = "Show them", ""
        rows.append({
            "text": f"Instagram is holding {_rs['held']} post{_s(_rs['held'])} "
                    "it could not send"
                    + (f", oldest from {_rs['oldest']}" if _rs["oldest"] else "")
                    + (f" — {'; '.join(_why)}" if _why else "")
                    + ("" if _rs.get("fresh") else
                       (", and each reel still on this laptop has a post button "
                        "on the Library page" if _rs["here"] else
                        f" ({_rs['fresh']} of them could go out as they stand)")),
            "op": _rop, "verb": _rv,
            "action": "library", "kind": "block"})
    _pr = promise_rows()
    if _pr:
        rows.append({
            # The old sentence read "18 comment replies the machine promised and
            # has not made", which the card's own receipt contradicted: the read
            # that ran two minutes later returned "0 questions still
            # unanswered". What these rows actually record is a question JOJO
            # asked viewers whose replies were never read -- so that is what the
            # row says, and the number of real replies waits for the read.
            "text": f"{len(_pr)} video{_s(len(_pr))} where JOJO asked viewers "
                    "something and the replies have not been read since",
            "op": "read_debts", "verb": OPS["read_debts"],
            "action": "crew", "kind": "debt"})
    try:
        from error_budget import budget_status as _bs
        _st = _bs()
        if _st.get("freeze"):
            rows.append({"text": "JOJO stopped its own requests: "
                                 + str(_st.get("freeze_reason") or "reason not filed"),
                         "op": "show_reasons", "verb": "Show the freeze",
                         "action": "settings", "kind": "block"})
    except Exception:  # noqa: BLE001
        pass
    return rows[:4]



def front_board(limit=4):
    """Everything the front page needs, in one disk read.

    The page used to open on the machine's internals -- a stage list titled
    "What happens when you press it" and a console. The owner's question is
    never what happens when he presses it; it is whether anything went out
    today, where it lives, and how it is doing. Those three answers already
    existed on this disk (the upload ledger, the sidecar permalinks, the view
    pulse) and no screen read them.
    """
    try:
        _n = len(_uploads_ledger())
    except Exception:  # noqa: BLE001
        _n = None
    return {"shipped": shipped_rows(limit), "pulse": channel_pulse(),
            "waiting": waiting_rows(), "ledger": _n}


def measured_shift_seconds():
    """(median_seconds, n) for the runs this machine actually finished.

    Every ledger row carries the run id -- "<topic>_YYYYMMDD_HHMMSS", the minute
    the pipeline claimed the lock -- and the moment the upload landed. The
    difference IS the shift length, measured on this hardware, no estimate. The
    Make page printed "not measured on this machine yet" beside a ledger of 76
    finished runs because it only looked at the runs that happened inside the
    open window. A run that took more than six hours is a stalled job, not a
    shift, so it is dropped rather than averaged in.
    """
    import datetime as _dt
    import re as _re
    try:
        _rows = json.loads((OUTPUT_DIR / ".uploads.json").read_text(
            encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return 0.0, 0
    _spans = []
    for _r in _rows if isinstance(_rows, list) else []:
        try:
            _m = _re.search(r"_(\d{8})_(\d{6})$", str(_r.get("run_id") or ""))
            _st = _dt.datetime.strptime(_m.group(1) + _m.group(2),
                                         "%Y%m%d%H%M%S")
            _en = _dt.datetime.fromisoformat(str(_r.get("time") or ""))
            _d = (_en - _st).total_seconds()
            if 30 < _d < 6 * 3600:
                _spans.append(_d)
        except Exception:  # noqa: BLE001
            continue
    if not _spans:
        return 0.0, 0
    _spans.sort()
    return _spans[len(_spans) // 2], len(_spans)


SHIFT_LOG = OUTPUT_DIR / ".studio_shift.log"
SHIFT_PID = OUTPUT_DIR / ".studio_shift.pid"


def _shift_pid():
    try:
        return int(SHIFT_PID.read_text(encoding="utf-8").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0


def _pid_alive(pid):
    """Is that pid still a process? Never signal 0 on Windows: os.kill there
    terminates the target for any value, which would stop a live shift."""
    try:
        pid = int(pid or 0)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import subprocess
        try:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                 capture_output=True, text=True,
                                 timeout=6).stdout or ""
            return str(pid) in out
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


SHIP_LOG_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T[\d:]+) (\{.*\})\s*$")


def gate_report(final_name):
    """(score, bar, teeth that failed) for one finished file, off its gate.

    The gate writes `<stem>.gate.json` beside the video -- named after the file
    without its extension -- and the uploads ledger carries no score, so a
    publish that went out below the machine's own bar was invisible in the app.
    This is the read that makes it visible. Never raises: a run with no gate
    file reads as unknown, not as zero.
    """
    base = re.sub(r"\.(mp4|mov|m4v)$", "", str(final_name or ""), flags=re.I)
    d = None
    for cand in (f"{base}.gate.json", f"{final_name}.gate.json"):
        try:
            d = json.loads((OUTPUT_DIR / cand).read_text(encoding="utf-8"))
            break
        except Exception:  # noqa: BLE001
            continue
    if not isinstance(d, dict):
        return None, None, []
    score = d.get("score")
    bar = d.get("bar")
    teeth = [str(x).split(":", 1)[0] for x in (d.get("failed") or [])]
    try:
        score = float(score)
    except (TypeError, ValueError):
        score = None
    try:
        bar = float(bar)
    except (TypeError, ValueError):
        bar = None
    return score, bar, teeth


def shift_history(limit=12):
    """The last autopilot shifts, newest first, read from the dated ship logs.

    `launcher.ship_one()` already mirrors every run into
    output/.ship_<date>.log because "scheduled-task runs have no console".
    That file is the only honest record of what the unattended path did while
    nobody was watching, so the Crew page reads it instead of asking the owner
    to remember. Never raises: a missing or half-written log reads as fewer
    rows, not as an error page.
    """
    import ast
    lines = []
    try:
        for p in sorted(OUTPUT_DIR.glob(".ship_*.log")):
            try:
                lines.extend(p.read_text(encoding="utf-8",
                                          errors="replace").splitlines())
            except OSError:
                continue
    except Exception:  # noqa: BLE001
        lines = []
    out = []
    for ln in reversed(lines):
        m = SHIP_LOG_RE.match(ln.strip())
        if not m:
            continue
        try:
            rec = ast.literal_eval(m.group(2))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(rec, dict):
            continue
        out.append({"at": m.group(1),
                    "verdict": str(rec.get("verdict") or ""),
                    "attempts": rec.get("attempts"),
                    "topic": str(rec.get("topic") or "").strip(),
                    "video_id": str(rec.get("video_id") or "").strip(),
                    "public": bool(rec.get("shipped")),
                    "file": str(rec.get("output") or "").strip()})
        if len(out) >= limit:
            break
    return out


def shift_lock_age():
    """Seconds since the run lock appeared, or None when nothing holds it.

    The Crew page must not offer a ship that the picker will refuse, and it
    must not pretend a shift is idle while a render owns the machine.
    """
    try:
        p = OUTPUT_DIR / ".run_lock.d"
        if not p.exists():
            return None
        return max(0.0, time.time() - p.stat().st_mtime)
    except Exception:  # noqa: BLE001
        return None


def notify(title, message):
    """Branded OS notification, per platform. Returns True when a bell
    actually rang; never raises.

    This used to be one plyer call inside a try/except-pass. Two ways that
    failed a Mac owner: plyer's macOS backend needs pyobjus (or
    terminal-notifier) and raises without it, and there was no second lane
    -- so "videos ready" never rang and nothing recorded that it did not.
    app.py has always carried an osascript lane for macOS; this is the same
    answer, without importing Tk to get it.
    """
    import subprocess
    import sys as _S
    _plat = _S.platform
    if _plat == "darwin":
        try:
            _t = str(title or "").replace('"', "")
            _m = str(message or "").replace('"', "")
            _r = subprocess.run(
                ["osascript", "-e",
                 f'display notification "{_m}" with title "{_t}"'],
                capture_output=True, timeout=15)
            if _r.returncode == 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    elif _plat == "win32":
        try:
            from plyer import notification as _n
            _n.notify(title=title, message=message, timeout=6,
                      app_name="JOJO Studio")
            return True
        except Exception:  # noqa: BLE001
            pass
        try:
            safe_t = str(title or "").replace('"', "").replace("'", "")
            safe_m = str(message or "").replace('"', "").replace("'", "")
            ps = (
                "try { Add-Type -AssemblyName System.Runtime.WindowsRuntime } catch {}; "
                "$xml = \"<toast><visual><binding template='ToastGeneric'>"
                "<text>" + safe_t + "</text><text>" + safe_m + "</text>"
                "</binding></visual></toast>\"; "
                "$doc = New-Object Windows.Data.Xml.Dom.XmlDocument; "
                "$doc.LoadXml($xml); "
                "$toast = New-Object Windows.UI.Notifications.ToastNotification $doc; "
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
                "'JOJO Studio').Show($toast)"
            )
            _r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if _r.returncode == 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    else:
        try:
            _r = subprocess.run(["notify-send", "JOJO Studio",
                                 f"{title}: {message}"],
                                capture_output=True, timeout=15)
            if _r.returncode == 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    # Nowhere rang. Record it the same way app.py does, so the audits that
    # count unrung bells see this path too.
    try:
        from safe_state import append_jsonl
        append_jsonl(str(Path(__file__).resolve().parent / "output" /
                         ".errors.jsonl"),
                     {"at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                      "where": "notify", "bell": "unrung",
                      "msg": str(title)[:60]})
    except Exception:  # noqa: BLE001
        pass
    return False


# ----------------------------------------------------------------- controller
class Controller(QtCore.QObject):
    """Owns config + the render worker. The shell connects to its signals.

    Signals (all emitted on the GUI thread, from the QTimer pump):
      log(str)        -- one line for the on-screen log
      status(str)     -- footer / status-bar text
      busy(bool)      -- a run is in progress (drives Generate/Stop buttons)
      stage(int,bool) -- pipeline stage index + failed flag
      done(str)       -- a run finished; last output path or ''
    """

    log = QtCore.Signal(str)
    status = QtCore.Signal(str)
    busy = QtCore.Signal(bool)
    stage = QtCore.Signal(int, bool)
    done = QtCore.Signal(str)
    scouted = QtCore.Signal(list)
    crew = QtCore.Signal(str)
    accounts = QtCore.Signal(str, bool, str, str)
    # B40: a voice preview finishes on a worker thread and must not touch a
    # widget from there. (ok, plain-English reason) -> the Create page.
    preview = QtCore.Signal(bool, str)
    # The platform numbers arrive off the GUI thread (Google and Meta both take
    # seconds), and the Grow page redraws its tables from the snapshot they
    # just wrote. A worker that poked a QTableWidget directly is the crash the
    # module header warns about.
    numbers = QtCore.Signal(dict)
    # A front-page button that does work has to say what happened, on the GUI
    # thread, in the card that offered it. (op, ok, summary, detail, at)
    needs = QtCore.Signal(dict)
    # How many topics a stopped batch is holding for a resume. The Resume
    # button used to be switched off at creation and never switched on, so the
    # machine could hold 4 finished-in-waiting videos and offer no door: the log
    # said "hit RESUME" above a control that could not be hit. N -> enable.
    resumable = QtCore.Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.app_state = AppState()
        self.log_q: queue.Queue = queue.Queue()
        self.status_q: queue.Queue = queue.Queue()
        self.stage_q: queue.Queue = queue.Queue()
        self.preview_q: queue.Queue = queue.Queue()
        self.account_q: queue.Queue = queue.Queue()
        # `crew` feeds a widget too, and this module's contract is that every
        # worker-thread output is marshalled through a queue the GUI pump
        # drains -- not emitted straight at a widget from a python thread. The
        # shift reader streams hundreds of lines, so it follows the same rule
        # as the log instead of being the one place that quietly skipped it.
        self.crew_q: queue.Queue = queue.Queue()
        self._shift_proc = None
        self._shift_off = 0
        self._probe_runner = ProbeRunner()
        self._youtube_connecting = False
        self.worker: threading.Thread | None = None
        self.clips_busy = False
        self.stop_event = threading.Event()
        self.resume_state = None
        self.run_start = 0.0
        self.run_times = []             # seconds, measured here, newest last
        self.session_start = time.time()
        self.last_output = ""
        self._in_break = False
        self.stage_idx = -1
        self._run_failed_recorded = False
        self._voices = {"English Female - Heart (offline)": "kokoro-heart"}
        self._batch_lines = []          # Ideas-page job list, read by generate
        self.reels_url = ""             # Channel-page value, snapshotted here
        # The pump: drains the worker's queues on the GUI thread, exactly the
        # way app.py's after(500, _poll_log) did. Started once, runs forever.
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        # The other half of the quiet-hours gate. Measured 2026-12-19 04:27: the
        # 03:41 shift rendered a reel, YouTube took it, and the Reels leg wrote
        # "quiet hours (03:xx, the window is 00:00 to 05:00)" into the queue and
        # stopped -- and nothing on this machine was ever going to come back for
        # it. No scheduled task exists, so the hold became a void unless a person
        # remembered to press the button after 05:00.
        self._reels_release_at = 0.0
        self._reels_release_busy = False
        self._reels_timer = QtCore.QTimer(self)
        self._reels_timer.setInterval(60_000)
        self._reels_timer.timeout.connect(self._release_held_reels)
        self._reels_timer.start()

    # ---- voices -------------------------------------------------------
    def load_voices(self):
        try:
            from tts_engine import VOICE_CHOICES
            choices = dict(VOICE_CHOICES)
            try:
                from jojo_voice import available as _xv
                if _xv():
                    choices["Arabic Local XTTS (personal)"] = "xtts-arabic"
            except Exception:  # noqa: BLE001
                pass
            self._voices = choices
        except Exception:  # noqa: BLE001
            self._voices = {"English Female - Heart (offline)": "kokoro-heart"}
        return list(self._voices.keys())

    @staticmethod
    def _apply_voice_fallback(fallback):
        """Keep voice_key's process-wide API, but let run configs reapply it."""
        try:
            if fallback:
                os.environ["VOICE_FALLBACK"] = "allow"
            else:
                os.environ.pop("VOICE_FALLBACK", None)
        except Exception:  # noqa: BLE001
            pass

    def voice_key(self, label, fallback=False):
        self._apply_voice_fallback(fallback)
        if label not in self._voices:
            # The seed map is one entry deep. Measured 2026-11-07: a lookup
            # made before the Voice page had built asked a controller that
            # only knew the old Heart label, so the owner's default voice
            # answered "kokoro-heart" behind his back and the new lead voice
            # never reached a render. Load the real list, then decide.
            self.load_voices()
        return self.voice_pair(label)[0]

    def voice_pair(self, label):
        """(engine id, the words the screen must show). Kept apart from
        voice_key because a substitution is only honest if somebody sees
        it: app_settings.json can name a label the relabelled list no
        longer offers, and ".get(label, 'kokoro-heart')" answered that
        ghost with a different person than the owner chose."""
        from tts_engine import voice_from_label
        if not self._voices:
            self.load_voices()
        _lab, _key, _note = voice_from_label(label, self._voices)
        if _note and _note != getattr(self, "_voice_note", None):
            self._voice_note = _note
            print(f"   Voice: {_note}")
        return _key, _note

    # ---- settings -----------------------------------------------------
    def save_settings(self, ui):
        """Persist defaults atomically; False means the screen must not claim a save."""
        previous = self.app_state.to_dict()
        try:
            self.app_state.update(
                niche=ui["niche"],
                voice=ui["voice_label"],
                clips=ui["clips"],
                upload=bool(ui["upload"] and ui["review"]),
                reels_upload=ui["reels_upload"],
                topic=ui["topic"],
                video_title=ui["video_title"],
                reels_url=self.reels_url,
                watermark=(ui.get("brand_handle") or "").strip() or BRAND_HANDLE
                          if ui.get("watermark_on") else None,
                stagger=ui["stagger"],
                review=ui["review"],
                visual=ui["visual"],
                fast=ui["fast"],
                brand_handle=ui["brand_handle"],
                thumb_style=ui["thumb_style"],
                voice_fallback=bool(ui.get("voice_fallback", False)),
            )
            from safe_state import write_json
            if write_json(str(SETTINGS_FILE), {
                    **self.app_state.to_dict(), "settings_v": 7,
            }):
                return True
        except Exception:  # noqa: BLE001
            pass
        self.app_state.from_dict(previous)
        return False

    def restore_settings(self):
        try:
            if not SETTINGS_FILE.exists():
                return {}
            s = json.loads(SETTINGS_FILE.read_text())
            self.app_state.from_dict(s)
            return s
        except Exception:  # noqa: BLE001
            return {}

    # ---- generate -----------------------------------------------------
    def topics(self, single_topic):
        batch = [ln.strip() for ln in self._batch_lines
                 if ln.strip() and not ln.strip().startswith("#")]
        if batch:
            return batch
        t = (single_topic or "").strip()
        return [t] if t else []

    def generate(self, ui):
        """Port of run_pipeline(). ui = dict of Create-page values. Returns a
        short reason string if it could not start, else None."""
        if self.worker and self.worker.is_alive():
            return "A run is already in progress. Minimize and keep working."
        if self.clips_busy:
            return "A clipping job is running. Wait for it or cancel it in Clips."
        topics = self.topics(ui["topic"])
        if not topics:
            try:
                from director import issue as _issue
                d = _issue() or {}
                t = str(d.get("topic") or "").strip()
                if t:
                    topics = [t]
                    ui["niche"] = str(d.get("niche") or ui.get("niche") or "Finance")
                    self.log_q.put(f"\nDirector chose: [{ui['niche']}] {t}\n")
            except Exception as e:  # noqa: BLE001
                self.log_q.put(f"\nDirector auto-choose failed ({e})\n")
        if not topics:
            return "No topic — type one, or pick an example."

        cfg = dict(ui)
        cfg["voice"] = self.voice_key(ui["voice_label"],
                                      ui.get("voice_fallback", False))
        # The watermark toggle resolves to a handle string or None -- never a
        # bool. A bool reached the caption step and killed every video of a
        # batch ('bool' object has no attribute 'startswith').
        if ui.get("watermark_on"):
            cfg["watermark"] = (ui.get("brand_handle") or "").strip() or BRAND_HANDLE
        else:
            cfg["watermark"] = None
        self.save_settings(ui)
        self.stop_event.clear()
        if self.resume_state:
            _lost = len(self.resume_state[0])
            self.resume_state = None
            self.resumable.emit(0)
            self.log_q.put(f"\nA new run replaces the {plural(_lost, 'topic')} "
                           f"the stopped batch was holding, so Resume is off.\n")
        self.run_start = time.time()
        self.stage_idx = -1
        self.busy.emit(True)
        self.worker = threading.Thread(target=self._work,
                                       args=(topics, cfg), daemon=True)
        self.worker.start()
        return None

    def request_stop(self):
        if not (self.worker and self.worker.is_alive()):
            return
        if self.stop_event.is_set():
            return
        self.stop_event.set()
        self.log_q.put("\n■ STOP requested — halting at next safe checkpoint...\n")
        self.status_q.put("Stopping...")

    def resume_batch(self):
        """Pick up the topics a stopped batch held. Every way out answers in
        words: this method is a button, and a button that returns silence while
        doing nothing is the thing the owner called out on 2026-12-18."""
        if self.worker and self.worker.is_alive():
            return "A run is already going. The machine does one batch at a time."
        if self.clips_busy:
            return ("A clipping job is running. Wait for it or cancel it in "
                    "Clips, then resume.")
        state = self.resume_state
        if not state:
            return ("Nothing is held. Resume lights up only after a batch is "
                    "stopped with topics left; stopping and restarting Studio "
                    "clears it.")
        topics, cfg = state
        if not topics:
            self.resume_state = None
            self.resumable.emit(0)
            return "The held batch had no topics left, so there is nothing to resume."
        self._apply_voice_fallback(cfg.get("voice_fallback", False))
        self.resume_state = None
        self.resumable.emit(0)
        self.stop_event.clear()
        self.busy.emit(True)
        self.run_start = time.time()
        self.log_q.put(f"\n>>> Resuming {plural(topics, 'video')} "
                       f"[{cfg['niche']}] <<<\n")
        self.worker = threading.Thread(target=self._work,
                                       args=(topics, cfg), daemon=True)
        self.worker.start()

    # ---- scout (Topics page) ------------------------------------------
    def scout(self, niche, platform="youtube"):
        if self.worker and self.worker.is_alive():
            return "A run is already in progress."
        self.status_q.put("Scouting trending topics...")
        threading.Thread(target=self._scout_work, args=(niche, platform),
                         daemon=True).start()
        return None

    def _scout_work(self, niche, platform="youtube"):
        try:
            from scout_engine import scout_with_evidence
            items = scout_with_evidence(niche, 15, platform)
            topics = [t for t, _ in items]
            tag = "IG" if platform == "instagram" else "YT"
            if not topics:
                self.log_q.put(f"\nScout ({tag}) found nothing (network?). Try again.\n")
            else:
                lines = [f"- {t}  [demand {e['score']} | {e['why']}]"
                         for t, e in items]
                self.log_q.put(f"\n--- SCOUTED {tag} TOPICS (demand-proven) ---\n"
                               + "\n".join(lines) + "\n")
                self.scouted.emit(topics)
            self.status_q.put("Ready.")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nScout failed: {e}\n")
            self.status_q.put("Scout failed - see log.")

    def today_plan(self, lane=""):
        """What the machine would ship next, read off disk. Never scouts, never
        issues a directive -- see module-level today_plan()."""
        return today_plan(lane)

    def shelf_board(self):
        return shelf_board()

    def shift_history(self, limit=12):
        """The last autopilot shifts, newest first -- see shift_history()."""
        return shift_history(limit)

    def gate_report(self, final_name):
        return gate_report(final_name)

    def shift_lock_age(self):
        return shift_lock_age()

    def rotation_board(self, days=14):
        return rotation_board(days)

    def platform_numbers(self):
        return platform_numbers()

    def fetch_numbers(self, days=7):
        """Ask YouTube and Instagram for their own numbers, off the GUI thread.

        Kept separate from the page's `refresh` because the page must paint
        instantly from the snapshot on disk: this call is what costs seconds.

        One reader at a time. Two passes in flight would each pay the platform,
        and whichever finished last would win the snapshot file for reasons
        nobody chose, so a second call while one runs simply returns.
        """
        if getattr(self, "_numbers_busy", False):
            return "already reading"
        self._numbers_busy = True
        threading.Thread(target=self._numbers_work, args=(int(days),),
                         daemon=True).start()
        return None

    def _numbers_work(self, days):
        try:
            import numbers_engine as NE
            self.log_q.put("\n[numbers] reading YouTube and Instagram...\n")
            snap = NE.refresh(days=days, log=self.log_q.put)
            y = (snap.get("youtube") or {}).get("rows") or []
            g = (snap.get("instagram") or {}).get("rows") or []
            self.numbers.emit(snap)
            self.log_q.put(f"[numbers] stored: {len(y)} YouTube videos, "
                           f"{len(g)} Instagram reels.\n")
            self.status_q.put("Numbers refreshed.")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nNumbers fetch failed: {e}\n")
            self.status_q.put("Numbers fetch failed - see log.")
        finally:
            self._numbers_busy = False

    # ---- the debts the front page names -------------------------------
    def act(self, op):
        """Do the thing a Needs-you row promises, off the GUI thread.

        Returns None when the work started, or the plain-English reason it did
        not. One at a time: these operations cost a platform call each, and two
        hands on the same ledger file is how a queue gets written twice.
        """
        if str(op or "") not in OPS:
            return f"No operation named '{op}' exists on this machine."
        if getattr(self, "_act_busy", False):
            return "The machine is still finishing the last one. Its line is in the log."
        self._act_busy = True
        self.status_q.put(f"Working: {op}...")
        threading.Thread(target=self._act_work, args=(str(op),),
                         daemon=True).start()
        return None

    def _receipt(self, op, ok, summary, detail=None):
        """File what a button did, then show it. The card reads this back off
        disk, so a restart cannot leave it claiming a fix nobody proved."""
        row = {"op": op, "ok": bool(ok),
               "at": time.strftime("%Y-%m-%dT%H:%M"),
               "summary": str(summary or "")[:400],
               "detail": [str(d)[:300] for d in (detail or [])][:8]}
        try:
            from safe_state import append_jsonl
            append_jsonl(str(OUTPUT_DIR / ".forge" / ACTIONS_FILE), row,
                         bound=200)
        except Exception:  # noqa: BLE001
            pass
        self.log_q.put(f"\n[{op}] {row['summary']}\n")
        for _d in row["detail"]:
            self.log_q.put(f"    {_d}\n")
        self.needs.emit(row)
        self.status_q.put(f"{op}: done." if ok else f"{op}: did not go through.")
        return row

    def _act_work(self, op):
        try:
            if op == "publish_held":
                self._op_publish_held()
            elif op == "send_reels":
                self._op_send_reels()
            elif op == "read_debts":
                self._op_read_debts()
            elif op == "show_reasons":
                self._op_show_reasons()
            elif op == "retry_parked":
                self._op_retry_parked()
            else:
                # A verb with no body is the bug this whole lane exists to
                # prevent, so it is filed as a failure rather than run quietly.
                self._receipt(op, False, f"nothing on this machine does '{op}'")
        except Exception as e:  # noqa: BLE001
            self._receipt(op, False, f"could not run: {type(e).__name__}: {e}")
        finally:
            self._act_busy = False

    def _op_publish_held(self):
        """Order the gate-PASS finals through the real ship door and fire it.

        Not a shortcut around the gates: a film whose .gate.json says FAIL is
        named in the receipt rather than uploaded, and the door keeps its own
        quiet hours and burst cap, because those are the owner's numbers, not
        this button's.
        """
        from main import _enqueue_is_durable, enqueue_ship, fire_ship_queue
        _all = held_films()
        _v = [f for f in _all if f.get("void")]
        films = [f for f in _all if f["gate"] == "PASS" and not f.get("void")]
        if not films:
            return self._receipt(
                "publish_held", False,
                "Nothing to publish: every held film failed its own checks "
                "or was voided by you.",
                [f"{f['day']} {os.path.basename(f['path'])[:50]}: "
                 + (f"voided — {str(f.get('void'))[:70]}" if f.get("void")
                    else f"gate {f['gate']}") for f in _all])
        ordered, refused = [], []
        for f in films:
            meta = {}
            try:
                meta = json.loads(open(f["path"] + ".meta.json",
                                       encoding="utf-8").read() or "{}")
            except Exception:  # noqa: BLE001
                pass
            _tags = meta.get("tags")
            if isinstance(_tags, str):
                try:
                    _tags = json.loads(_tags.replace("'", '"'))
                except Exception:  # noqa: BLE001
                    _tags = []
            _thumb = str(meta.get("thumbnail") or "")
            row = enqueue_ship(f["path"], str(meta.get("title") or f["base"]),
                               str(meta.get("description") or ""),
                               list(_tags or []),
                               str(meta.get("categoryId") or "22"),
                               _thumb if os.path.isfile(_thumb) else None,
                               "", niche=str(meta.get("niche") or "") or None)
            (ordered if _enqueue_is_durable(row)
             else refused).append(
                (os.path.basename(f["path"])[:50],
                 str((row or {}).get("error") or (row or {}).get("status") or "")))
        res = fire_ship_queue(auto=True) or {}
        _fired = [str(x.get("id") if isinstance(x, dict) else x)[:14]
                  for x in (res.get("fired") or [])]
        _notes = {"quiet-hours": "it is between 00:00 and 05:00, so the door "
                                 "holds the film rather than airing it at night",
                  "burst-cap": "today's ship cap is spent — the orders wait "
                               "for the next window",
                  "quota-freeze": "Google quota is frozen; orders wait"}
        _why = _notes.get(str(res.get("note") or ""), str(res.get("note") or ""))
        _sum = (f"{len(_fired)} published, {len(ordered)} ordered, "
                f"{len(res.get('waiting') or [])} waiting"
                + (f" — {_why}" if _why else "")
                + (f", {len(refused)} refused the order" if refused else "")
                + (f", {len(_v)} you voided stayed out" if _v else ""))
        return self._receipt(
            "publish_held", bool(_fired or ordered), _sum,
            [f"{n}: {r}" for n, r in refused]
            + [f"waiting: {str(w)[:40]}" for w in (res.get("waiting") or [])[:4]])

    def _release_held_reels(self):
        """Ship what the silence window held, the moment the window is open.

        The decision runs on the GUI thread and costs two file reads; the
        shipping runs in a worker thread because an upload is minutes of blocking
        network. Bounded three ways so this cannot become a machine that knocks:
        it stays quiet inside the window, it waits ten minutes between attempts,
        and it never runs while a shift or a render owns the same files.
        """
        if self._reels_release_busy or time.time() - self._reels_release_at < 600:
            return
        if self.shift_running() or (self.worker is not None
                                    and self.worker.is_alive()) or self.clips_busy:
            return
        try:
            from reels_engine import _reel_window_closed, read_queue
            if _reel_window_closed():
                return
            if not (read_queue() or []):
                return
        except Exception:  # noqa: BLE001
            return
        self._reels_release_at = time.time()
        self._reels_release_busy = True

        def _go():
            try:
                from reels_engine import drain_queue, dropbox_link
                self.log_q.put("[Reels] the quiet window is open, draining "
                               "what it held.")
                out = drain_queue(limit=10, log=self.log_q.put,
                                  mirror=dropbox_link)
                self.log_q.put(f"[Reels] window drain: {out}")
            except Exception as e:  # noqa: BLE001
                self.log_q.put(f"[Reels] window drain died: {str(e)[:140]}")
            finally:
                self._reels_release_busy = False

        threading.Thread(target=_go, daemon=True).start()

    def _op_send_reels(self):
        """Re-point the queue at the files, then send what the door accepts.

        Reconcile first: measured 2026-12-18, all six reels Instagram was
        "holding" since September were sitting in the archive with a stale path,
        and a sender that reads a path cannot post a memory.
        """
        from reels_engine import (drain_queue, dropbox_link, read_queue,
                                  reconcile_queue)
        try:
            _before = len(read_queue() or [])
        except Exception:  # noqa: BLE001
            _before = None
        a = reconcile_queue(log=self.log_q.put)
        # `mirror` is the head start: the next held reel is uploaded to Dropbox
        # while Meta digests the one being posted, so a queue of four costs one
        # upload on the critical path instead of four.
        b = drain_queue(limit=10, log=self.log_q.put, mirror=dropbox_link)
        _head = str(b).split(" ", 1)[0]
        _sent = _head.isdigit() and _head != "0" and str(b).startswith(
            f"{_head} posted")
        # The age law holding a row is the machine working correctly, not the
        # machine failing -- but the owner cannot act on "too old to post
        # unjudged". The judgement it waits for is his, and the Library page has
        # one button per held reel, so the receipt names that door instead of
        # ending in a verdict with no handle.
        try:
            _left = len(read_queue() or [])
        except Exception:  # noqa: BLE001
            _left = None
        _note = ("nothing was posted, and every reel that waits has a post "
                 "button under Library" if not _sent and b != "reels queue empty"
                 else "")
        # Measured 2026-12-18 this read "6 reels waiting, nothing touched. 1 posted,
        # 5 still waiting": the walk counted the queue before the drain changed it and
        # both numbers were printed as if they were the same moment. A receipt that
        # contradicts itself in one sentence cannot be trusted in any sentence, so the
        # stale count is dropped whenever the drain moved the queue.
        if _before is not None and _left is not None and _left != _before:
            a = str(a).split(" — ")[0]
        _tail = ""
        if _left is not None:
            _tail = plural(_left, "reel") + " still in the queue"
            if _before is not None:
                _tail = f"{plural(_before, 'reel')} were waiting → {_tail}"
        return self._receipt("send_reels", _sent or b == "reels queue empty",
                             f"{a}. {b}" + (f" — {_note}" if _note else ""),
                             [_tail] if _tail else [])

    def _op_read_debts(self):
        """Read the comments the machine promised to read. Read-only on purpose.

        Answering a viewer in this owner's name is his call, not a button's --
        so this pays the half of the debt that needs no permission (the reading)
        and files what was asked, instead of sending a reply nobody approved.
        """
        from analytics_engine import harvest_comments
        from main import promises_scan
        _scan = promises_scan()
        try:
            from proc import build_google
            from upload_engine import get_credentials
            creds = get_credentials(allow_browser=False)
        except Exception as e:  # noqa: BLE001
            return self._receipt(
                "read_debts", False,
                f"the channel is not reachable without a browser login: "
                f"{str(e)[:120]}", [str(_scan)[:200]])
        out = harvest_comments(youtube=build_google("youtube", "v3", creds),
                               limit_videos=18) or {}
        _q = out.get("questions") or []
        _breach = [x for x in _q if str(x.get("sla")) == "BREACHED"]
        return self._receipt(
            "read_debts", bool(out.get("videos")),
            f"{plural(out.get('videos', 0), 'video')} read, "
            f"{plural(out.get('comments', 0), 'comment')}, "
            f"{plural(len(_q), 'question')} still unanswered"
            + (f" ({len(_breach)} past the 24h)" if _breach else "")
            + " — answers wait for your OK, so none were sent",
            [f"{str(x.get('q'))[:90]} ({x.get('video')}, {x.get('age_h')}h)"
             for x in _q[:6]]
            + ([str(_scan)[:200]] if _scan else []))

    def _op_show_reasons(self):
        """Bring the actual failure reasons onto the card instead of a page.

        Measured 2026-12-18 three presses of "Show them" filed three receipts
        reading "0 reasons read off the machine's own paper" while the reasons sat
        in the file one line away. Two bugs made that sentence: the count was
        handed a list where plural() wants a number, and the lines it had just
        assembled were never passed to the receipt -- so the button read the paper,
        printed a number, and threw the reasons away. It reports what it shows now.
        """
        rows = failed_run_rows(8)
        _det = [f"{str(r.get('time') or '')[:16]} stage "
                f"{r.get('stage')}: {str(r.get('reason') or 'no reason filed')[:140]}"
                for r in rows]
        _paused = ""
        try:
            from error_budget import budget_status as _bsf
            _st = _bsf()
            if _st.get("freeze"):
                _paused = str(_st.get("freeze_reason") or "")[:160]
                _det.insert(0, f"lanes paused: {_paused}")
        except Exception:  # noqa: BLE001
            pass
        _why = f"{plural(len(rows), 'reason')} read off the machine's own paper"
        if not rows:
            _why = ("no run is parked with a reason on file"
                    + (f" — lanes paused: {_paused}" if _paused else ""))
        return self._receipt("show_reasons", bool(_det), _why, _det)

    def _op_retry_parked(self):
        """Run the real parked door and report what it did, row by row.

        This is main.retry_parked -- the same owner the command line calls, not a
        second implementation of it. It ships the parks the door now allows and
        leaves the rest parked with the receipt's own reason; this method turns
        that into the countable card line, then re-reads the pile so the number it
        reports is the pile as it stands, not as it was when the press started.
        """
        _was = parked_pile(limit=200)
        if not _was:
            return self._receipt("retry_parked", True,
                                 "nothing is parked — the pile is empty", [])
        self.status_q.put("retrying the parked films...")
        _oc = {}
        try:
            from main import retry_parked
            _out = str(retry_parked(outcome=_oc) or "")
        except Exception as e:  # noqa: BLE001
            return self._receipt("retry_parked", False,
                                 f"the parked door died: {str(e)[:150]}",
                                 ["nothing was uploaded twice; the pile is "
                                  "exactly as it was"])
        _now = parked_pile(limit=200)
        _det = [f"{r['day']} {r['title'] or r['name'][:44]} — "
                f"{r['verdict']}: {r['move']}" for r in _now[:8]]
        if _out:
            _det.insert(0, " ".join(str(_out).split())[:220])
        _why = (f"{len(_was) - len(_now)} parked film(s) shipped, "
                f"{len(_now)} still waiting")
        if not _now:
            _why = f"{len(_was)} parked, all cleared off the pile"
        elif len(_was) == len(_now):
            _why = (f"nothing left the pile — {len(_now)} still parked "
                    "(the door re-read each receipt and refused, it did not fail)")
        return self._receipt("retry_parked", bool(_oc.get("delivered")) or not _now,
                             _why, _det)

    # ---- library / stats / connect / health ---------------------------
    def stats(self):
        """(ready, uploaded, queued, clips_on_disk) -- reuses app.get_stats."""
        try:
            ready, uploaded, queued, _failed = get_stats()
            try:
                clips = sum(1 for _ in OUTPUT_DIR.glob("*.mp4"))
            except Exception:  # noqa: BLE001
                clips = 0
            return (ready, uploaded, queued, clips)
        except Exception:  # noqa: BLE001
            return (0, 0, 0, 0)

    def finished_videos(self, limit=30):
        try:
            return sorted((p for p in OUTPUT_DIR.glob("*_final.mp4")
                           if watchable(p)),
                          key=lambda p: p.stat().st_mtime,
                          reverse=True)[:limit]
        except Exception:  # noqa: BLE001
            return []

    def connect_youtube(self):
        if self.worker and self.worker.is_alive():
            return "A run is already in progress."
        if self._youtube_connecting:
            return "YouTube browser login is already open."
        generation = self._probe_runner.invalidate("yt")
        self._youtube_connecting = True
        self.status_q.put("Waiting for YouTube login in browser...")
        threading.Thread(target=self._connect_work, args=(generation,),
                         daemon=True).start()
        return None

    def probe_accounts(self, instagram_credentials=None, include_instagram=True):
        """Probe saved credentials, or an explicit Instagram field snapshot.

        Work and socket waits happen off the GUI thread. ProbeRunner coalesces
        identical in-flight snapshots and suppresses superseded generations;
        _poll is the only code that emits account signals to widgets. The
        return value says which badges may truthfully show a pending check.
        """
        def say(kind, result):
            self.account_q.put((kind, result.ok, result.detail, result.generation,
                                result.state))

        def yt_probe(generation):
            from upload_engine import connection_status
            return connection_status(generation=generation)

        check_youtube = not self._youtube_connecting
        if check_youtube:
            self._probe_runner.start("yt", "saved", yt_probe,
                                     lambda result: say("yt", result))
        if include_instagram:
            self._probe_instagram(instagram_credentials if instagram_credentials is not None
                                  else self.load_reels_creds())
        return check_youtube, bool(include_instagram)

    def _probe_instagram(self, creds):
        user, token = str(creds[0] or "").strip(), str(creds[1] or "").strip()

        def ig_probe(generation):
            from reels_engine import status
            return status(user_id=user, access_token=token, generation=generation)

        self._probe_runner.start(
            "ig", f"{user}\0{token}", ig_probe,
            lambda result: self.account_q.put(("ig", result.ok, result.detail,
                                               result.generation, result.state)))

    def probe_instagram(self, user, token):
        self._probe_instagram((user, token))

    def connect_instagram(self):
        from reels_engine import open_instagram_setup
        try:
            detail = open_instagram_setup()
        except Exception:  # noqa: BLE001
            return False, "Could not open Meta setup. Use 'Where do I get these?'."
        self.log_q.put(f"\nInstagram setup: {detail}\n")
        return True, detail

    def invalidate_instagram(self):
        self._probe_runner.invalidate("ig")

    def upload_last(self, niche="Finance"):
        """One-click late upload of the newest finished video. Port of
        app.upload_last / _upload_last_work."""
        if getattr(self, "_late_busy", False):
            return "An upload is already in flight."
        self._late_busy = True
        self.status_q.put("Uploading latest video...")
        threading.Thread(target=self._upload_last_work, args=(niche,),
                         daemon=True).start()
        return None

    def _meta_for_video(self, video, meta, niche="Finance"):
        if meta.get("title"):
            return meta
        from pathlib import Path as _P
        from content_gen import ContentGenerator
        stem = _P(video).stem
        if stem.endswith("_final"):
            stem = stem[:-len("_final")]
        topic = "_".join(stem.split("_")[:-2]) or stem
        topic = topic.replace("_", " ")
        auto = ContentGenerator(niche).generate_metadata(topic)
        self.log_q.put("\nNo saved metadata; rebuilt title: "
                       f"{auto['title']}\n")
        return {"title": auto["title"], "description": auto["description"],
                "tags": auto["tags"], "categoryId": auto.get("categoryId",
                                                             "22"),
                "thumbnail": None}

    def _upload_last_work(self, niche="Finance"):
        try:
            from upload_engine import (find_latest_video,
                                       get_authenticated_service,
                                       upload_video)
            video, meta = find_latest_video(str(OUTPUT_DIR))
            if not video:
                self.log_q.put("\nNo finished video found.\n")
                self.status_q.put("Nothing to upload.")
                return
            meta = self._meta_for_video(video, meta or {}, niche)
            self.log_q.put(f"\nUploading: {meta['title']}\n")
            youtube = get_authenticated_service()
            try:
                from upload_engine import load_localizations as _ll
                loc = _ll(str(video))
            except Exception:  # noqa: BLE001
                loc = {}
            video_id = upload_video(
                youtube, video, meta["title"], meta["description"],
                meta.get("tags"), category=meta.get("categoryId", "22"),
                thumbnail_path=meta.get("thumbnail"), localizations=loc)
            self.log_q.put(f"Upload successful! https://youtu.be/{video_id}\n")
            try:
                from main import _record_upload
                _record_upload(video_id, meta["title"], video)
            except Exception:  # noqa: BLE001
                pass
            self.status_q.put("Upload complete.")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nLate upload failed: {e}\n")
            self.status_q.put("Upload failed - see the Activity log.")
        finally:
            self._late_busy = False

    def _connect_work(self, generation):
        try:
            from upload_engine import (YouTubeSetupRequired,
                                       get_authenticated_service, connection_status)
            from connection_checks import ProbeResult
            get_authenticated_service(timeout=120, force_browser=True)
            result = connection_status(generation=generation)
        except YouTubeSetupRequired as exc:
            result = ProbeResult("youtube", "misconfigured", exc.detail,
                                 generation=generation)
        except Exception as exc:  # noqa: BLE001 - OAuth errors can echo secrets
            from connection_checks import failure_result
            result = failure_result("youtube", exc, generation)
        if self._probe_runner.generation("yt") != generation:
            return
        self._youtube_connecting = False
        self.log_q.put(f"\nYouTube: {result.state} - {result.detail}\n")
        self.status_q.put(f"YouTube: {result.detail}")
        self.account_q.put(("yt", result.ok, result.detail, result.generation,
                            result.state))

    def import_secrets(self, src):
        self._youtube_connecting = False
        self._probe_runner.invalidate("yt")
        try:
            from upload_engine import import_secrets
            hint = import_secrets(src)
            self.log_q.put(f"\nNew YouTube credentials installed ({hint}). "
                           f"Now click Connect channel.\n")
            self.status_q.put("Credentials installed. Click Connect channel.")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nImport failed: {e}\n")
            self.status_q.put("YouTube credential import failed - see log.")

    def health_check(self):
        def work():
            self.log_q.put("\n--- HEALTH CHECK ---\n")
            try:
                from health import run_all
                ok_all = True
                for name, ok, detail in run_all():
                    self.log_q.put(f"[{'OK' if ok else 'FAIL'}] {name}: {detail}\n")
                    ok_all = ok_all and ok
                self.status_q.put("Health: all systems go." if ok_all
                                  else "Health: issues found - see log.")
            except Exception:  # noqa: BLE001
                self.log_q.put("Health check crashed; see the account probes.\n")
        threading.Thread(target=work, daemon=True).start()

    def open_folder(self):
        try:
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            from proc import open_path
            ok, why = open_path(str(OUTPUT_DIR))
            if not ok:
                self.log_q.put(f"[Folder] could not open {OUTPUT_DIR} "
                               f"({why})\n")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"[Folder] could not open ({e})\n")

    def _ring(self, title, message):
        """Notify, and say out loud in the log when no bell could ring.
        A silent failure to notify is how an owner starts assuming a video
        is ready when none is."""
        try:
            if not notify(title, message):
                self.log_q.put(f"[Bell] no system notification available — "
                               f"{title}\n")
        except Exception:  # noqa: BLE001
            pass

    # ---- AI key / reels creds (Settings) ------------------------------
    def load_ai_key(self):
        """The writer key, read by the lane that spends it.

        Same fault as load_reels_creds one method away: a relative ".env" open.
        A Studio launched from the Desktop shortcut found no file, showed an
        empty key box, and called the writer keyless on a machine where
        script_ai had loaded the anchored file and answered with a key.
        """
        try:
            from script_ai import api_key
            return api_key() or os.environ.get("GEMINI_API_KEY", "").strip()
        except Exception:  # noqa: BLE001
            return os.environ.get("GEMINI_API_KEY", "").strip()

    def save_ai_key(self, key):
        try:
            from dotenv import set_key
            # Anchored, and that is not decoration: a relative ".env" here wrote
            # the owner's live key into whatever folder the app happened to
            # start in -- the home folder from a Desktop shortcut -- outside the
            # repo, where none of the three sale-copy gates could see it.
            set_key(str(BASE_DIR / ".env"), "GEMINI_API_KEY", key)
            os.environ["GEMINI_API_KEY"] = key
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"[AI] save failed ({e})\n")

    def test_ai_key(self):
        try:
            from script_ai import available
            ok = bool(available())
            self.status_q.put("AI writer: live." if ok else "AI writer: not reachable.")
            return ok
        except Exception as e:  # noqa: BLE001
            self.status_q.put(f"AI test failed ({e})")
            return False

    def load_reels_creds(self):
        """The Instagram pair, read by the one owner that has always owned it.

        Measured 2026-12-18: this opened ".env" by relative path. A Studio
        started from the Desktop shortcut runs with the owner's home folder as
        its working directory, so it read two empty strings, asked for creds it
        already had, and painted "Not linked" on a machine where reels_engine
        was verifying @jojo1money1tips minutes earlier. The engine anchors the
        same read to its own file; the interface must not keep a second,
        weaker copy of it.
        """
        try:
            from reels_engine import creds as _creds
            u, t = _creds()
            return (str(u or ""), str(t or ""))
        except Exception:  # noqa: BLE001
            return ("", "")

    def save_reels_creds(self, user, token):
        from reels_engine import save_credentials
        try:
            saved = save_credentials(user, token)
        except RuntimeError as exc:
            self.log_q.put(f"[Reels] save failed ({exc}).\n")
            return False, str(exc)
        detail = ("Instagram credentials saved." if saved["configured"]
                  else "Instagram credentials cleared from .env and this process.")
        self._probe_runner.invalidate("ig")
        self.log_q.put(f"[Reels] {detail}\n")
        return True, detail

    # ---- crew / autopilot ---------------------------------------------
    def _say(self, line):
        self.crew_q.put(str(line))

    def crew_action(self, kind):
        threading.Thread(target=self._crew_work, args=(kind,), daemon=True).start()

    def shift_running(self):
        p = self._shift_proc
        if p is not None:
            return p.poll() is None
        return _pid_alive(_shift_pid())

    def run_shift(self):
        """Run the real unattended shift: `python launcher.py --ship-one`.

        This is the command Task Scheduler and the phone console already run,
        streamed live into the Crew page. Two reasons it is a subprocess and
        not an import: the ship path is tens of minutes of blocking network and
        ffmpeg work that must never sit inside the GUI process, and running the
        identical entry point means the button cannot drift from the scheduler.

        Its output goes to a file, not a pipe. A pipe dies with the window: if
        he closes Studio mid-shift the child would hit a closed stdout on its
        next print and take the shift down with it. A file means the shift
        survives the app being closed, and the page can pick the tail back up
        the next time it opens.

        Refuses out loud. A shift that starts while a render holds
        output/.run_lock.d does not fail cleanly -- it fights the same file --
        so the lock is checked here rather than discovered by the picker.
        """
        if self.shift_running():
            self._say("A shift is already running. Its lines are on this page "
                      "from the moment it started.")
            return False
        if (self.worker is not None and self.worker.is_alive()) or self.clips_busy:
            self._say("This app is busy rendering or cutting clips. Wait for "
                      "the Make page to go idle, then run the shift.")
            return False
        age = shift_lock_age()
        if age is not None:
            self._say(f"Refused: output/.run_lock.d exists ({int(age)}s old). "
                      f"Another JOJO run owns this machine. Close it or wait "
                      f"for it, then press again.")
            return False

        def _go():
            import subprocess
            SHIFT_LOG.parent.mkdir(parents=True, exist_ok=True)
            cmd = [sys.executable, str(BASE_DIR / "launcher.py"), "--ship-one"]
            try:
                flags = 0
                if os.name == "nt":
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                with open(SHIFT_LOG, "ab") as fh:
                    fh.write(f"\n=== studio shift start "
                             f"{time.strftime('%Y-%m-%dT%H:%M:%S')} ===\n"
                             .encode("utf-8", "replace"))
                    fh.flush()
                    self._shift_off = fh.tell()
                    self._shift_proc = subprocess.Popen(
                        cmd, cwd=str(BASE_DIR), stdin=subprocess.DEVNULL,
                        stdout=fh, stderr=subprocess.STDOUT,
                        creationflags=flags)
                try:
                    SHIFT_PID.write_text(str(self._shift_proc.pid),
                                         encoding="utf-8")
                except OSError:
                    pass
            except Exception as e:  # noqa: BLE001
                self._say(f"[Shift] could not start: {e}")
                self._shift_proc = None
                return
            self._say(f"[Shift] started (pid {self._shift_proc.pid}): "
                      f"launcher.py --ship-one")
            self._follow_shift()
            code = self._shift_proc.wait()
            self._say(f"[Shift] ended with code {code}.")
            for rec in shift_history(1):
                if rec["public"] and rec["video_id"]:
                    self._say(f"[Shift] shipped: https://youtu.be/"
                              f"{rec['video_id']}")
                elif rec["verdict"]:
                    self._say(f"[Shift] verdict: {rec['verdict']} "
                              f"({rec['attempts']} attempts)")
            self._shift_proc = None
            self.status_q.put("Shift finished.")

        threading.Thread(target=_go, daemon=True).start()
        return True

    def _follow_shift(self):
        """Stream whatever the running shift wrote, until its process is gone.

        Block reads with a carry buffer, because a chunk can split a line --
        and a torn line in a log the owner reads out loud is a lie about what
        the machine said.
        """
        carry = ""
        while True:
            alive = (self._shift_proc is not None
                     and self._shift_proc.poll() is None)
            chunk = b""
            try:
                with open(SHIFT_LOG, "rb") as fh:
                    fh.seek(self._shift_off)
                    chunk = fh.read()
                    self._shift_off += len(chunk)
            except OSError:
                chunk = b""
            if chunk:
                text = carry + chunk.decode("utf-8", "replace")
                parts = text.split("\n")
                carry = parts.pop()
                for ln in parts:
                    if ln.strip():
                        self._say(ln.strip())
            if not alive:
                if carry.strip():
                    self._say(carry.strip())
                return
            time.sleep(0.6)

    def shift_tail(self, lines=60):
        """The last lines of the shift file, for a page that opens mid-shift."""
        try:
            raw = SHIFT_LOG.read_bytes()
        except OSError:
            return []
        if self._shift_proc is None and _pid_alive(_shift_pid()):
            # Re-attaching to a shift an earlier window started: read from the
            # end, not from a stale offset that would replay an hour of lines.
            self._shift_off = len(raw)
        return [l for l in raw.decode("utf-8", "replace").splitlines()
                if l.strip()][-lines:]

    def stop_shift(self):
        if not self.shift_running():
            self._say("No shift is running.")
            return False
        try:
            if self._shift_proc is not None:
                self._shift_proc.terminate()
            else:
                os.kill(_shift_pid(), signal.SIGTERM)
            self._say("[Shift] asked to stop. Anything already uploaded stays "
                      "uploaded.")
            return True
        except Exception as e:  # noqa: BLE001
            self._say(f"[Shift] could not stop it: {e}")
            return False

    def _crew_work(self, kind):
        try:
            if kind == "workday":
                from company import start_workday
                self._say("Workday starting...")
                start_workday()
                self._say("Workday dispatched.")
            elif kind == "table":
                from company import run_table
                r = run_table("", "desktop crew")
                self._say(f"Table ruling: {str(r.get('ruling', ''))[:200]}")
            elif kind == "kpi":
                from company import score_day
                self._say(str(score_day())[:400])
            else:
                self._say(f"[Crew] nothing is wired to '{kind}'.")
        except Exception as e:  # noqa: BLE001
            self._say(f"[Crew] {kind} failed ({e})")

    # ---- growth -------------------------------------------------------
    def growth_rising(self, niche):
        self.scout(niche, "youtube")

    # ---- worker (runs off the GUI thread) -----------------------------
    def _work(self, topics, cfg):
        # A preview or another voice_key may have changed the process-wide
        # flag since this config was saved. The run snapshot is authoritative.
        self._apply_voice_fallback(cfg.get("voice_fallback", False))
        old_out, old_err = sys.stdout, sys.stderr
        import datetime as _dt
        _logname = f".app_{_dt.date.today().isoformat()}.log"
        sys.stdout = sys.stderr = LogWriter(self.log_q, str(OUTPUT_DIR / _logname))
        try:
            from main import run_automation_pipeline
            results = asyncio.run(self._run_all(run_automation_pipeline, topics, cfg))
            ok = [r for r in results if r]
            stopped = self.stop_event.is_set()
            remaining = topics[len(results):]
            if stopped and remaining:
                self.resume_state = (remaining, cfg)
                self.resumable.emit(len(remaining))
                self.log_q.put(f"\n■ Stopped: {len(ok)}/{len(topics)} done, "
                               f"{len(remaining)} remaining — press \"Resume "
                               "batch\" to continue.\n")
                self._ring("JOJO Studio: batch stopped",
                       f"{len(ok)}/{len(topics)} done, {len(remaining)} waiting.")
                self.status_q.put(f"Stopped: {len(ok)}/{len(topics)} done, "
                                  f"{len(remaining)} waiting.")
                if ok:
                    self.last_output = ok[-1]
            elif ok:
                self.last_output = ok[-1]
                self.log_q.put(f"\nDONE. Latest: {self.last_output}\n")
                self.status_q.put(f"Complete: {len(ok)} of {len(topics)} "
                                  "videos out.")
                self._ring("JOJO Studio: videos ready",
                           f"{len(ok)} of {len(topics)} finished.")
            else:
                self._ring("JOJO Studio: run failed",
                       "No videos finished. Open the log.")
                self.status_q.put("Run failed - see log.")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nERROR: {e}\n")
            self._ring("JOJO Studio: run crashed",
                   "The render stopped with an error. Open the log.")
            self.status_q.put("Run failed - see log.")
        finally:
            sys.stdout, sys.stderr = old_out, old_err
            # The Create page's "Est. time" line only ever prints what this
            # machine actually measured. A guess dressed as a number is how the
            # old card said "~6 min" on a night every run parked at 40.
            try:
                if self.run_start:
                    self.run_times.append(max(1.0, time.time() - self.run_start))
                    del self.run_times[:-12]
            except Exception:  # noqa: BLE001
                pass
            self.status_q.put("__IDLE__")
            self.done.emit(self.last_output or "")

    async def _run_all(self, run_fn, topics, cfg):
        out = []
        taken, taken_lines = [], []
        slots = [None] * len(topics)
        if cfg.get("stagger") and cfg.get("upload") and len(topics) > 1:
            from main import next_slots
            slots = next_slots(len(topics))
            self.log_q.put("Staggered release: " + ", ".join(slots) + "\n")
        hook = None
        multi = len(topics) > 1
        _fails = 0
        for idx, (t, slot) in enumerate(zip(topics, slots)):
            if self.stop_event.is_set():
                break
            self.status_q.put(f"Making video {idx + 1}/{len(topics)}: {t[:60]}")
            self.log_q.put(f"\n Video {idx + 1}/{len(topics)}: {t}\n")
            _voice = cfg["voice"]
            if multi:
                try:
                    from tts_engine import rotate_voice
                    _voice = rotate_voice(cfg["niche"], idx, cfg["voice"])
                    if _voice != cfg["voice"]:
                        self.log_q.put(f"Voice rotated for video {idx + 1}: {_voice}\n")
                except Exception:  # noqa: BLE001
                    pass
            try:
                _fast = bool(cfg.get("fast", False)) or int(cfg.get("clips", 2) or 2) <= 1
                try:
                    self._company_pre(t, cfg["niche"], _voice)
                except Exception:  # noqa: BLE001
                    pass
                out.append(await run_fn(cfg["niche"], t, cfg["upload"],
                                        cfg["clips"], _voice,
                                        cfg["video_title"] if len(topics) == 1 else None,
                                        taken, cfg["watermark"], slot, taken_lines,
                                        hook, cfg.get("visual", True),
                                        self.stop_event, _fast))
                try:
                    self._company_post(t, out[-1] if out else None)
                except Exception:  # noqa: BLE001
                    pass
            except RuntimeError as e:
                if "STOPPED_BY_USER" in str(e):
                    self.log_q.put("■ Run halted by STOP - no partial output kept.\n")
                    break
                raise
            if out and out[-1]:
                _fails = 0
                self.log_q.put(f"Done: {t[:60]} → {out[-1]}\n")
                self.status_q.put(f"Done: {t[:60]}")
            else:
                _fails += 1
                if _fails >= 3 and multi and not self.stop_event.is_set():
                    self.log_q.put(
                        f"\n■ {_fails} videos in a row produced nothing — "
                        f"halting the batch instead of burning the rest.\n")
                    self.stop_event.set()
                    break
            if out and out[-1] and cfg.get("reels_upload"):
                self._auto_reel(out[-1], cfg)
            if idx < len(topics) - 1:
                if self.stop_event.is_set():
                    break
                self.log_q.put("\n--- 10s break before next video ---\n")
                self._in_break = True
                stopped = False
                for remaining in range(10, 0, -1):
                    self.status_q.put(f"Next video in {remaining}s — STOP to halt batch.")
                    await asyncio.sleep(1)
                    if self.stop_event.is_set():
                        stopped = True
                        break
                if stopped:
                    self.log_q.put("■ Batch stopped by user during break.\n")
                    self.status_q.put("Batch stopped.")
                    self._in_break = False
                    break
                self._in_break = False
        return out

    def _auto_reel(self, video_path, cfg):
        """The Qt app's voice on the one Reels owner (reels_engine.auto_post).

        Measured 2026-12-15 while wiring the headless crew: this body used to
        read `queue_for_reels(video_path, cfg)` — two arguments where that
        function takes three — so every tick of "Post to Reels too" raised
        inside its own except clause and logged a shrug. Nothing posted,
        nothing queued, nothing remembered. The queue write below is now
        argument-correct and only covers an import failure.
        """
        try:
            from reels_engine import auto_post
            return auto_post(video_path,
                             reels_url=str((cfg or {}).get("reels_url") or ""),
                             log=lambda m: self.log_q.put(m + "\n"))
        except Exception as e:  # noqa: BLE001
            try:
                from reels_engine import queue_for_reels, scrub_secrets
                # str(e) is the sentence, and the sentence can carry the URL, and
                # the URL carries the key. It goes into a file and onto the log
                # the owner reads on screen, so it is scrubbed once, here.
                _why = scrub_secrets(str(e))[:120]
                queue_for_reels(video_path or "", "", _why)
            except Exception:  # noqa: BLE001
                _why = str(e)[:120]
            self.log_q.put(f"[Reels] failed, queued: {_why}\n")

    def _company_pre(self, topic, niche, voice=None):
        try:
            from studio_agents import build_crew, debate
            from company import run_table, log_room, _phase as _jphase
            try:
                _jphase("produce", "working",
                        f"desktop cameras warming — {str(topic)[:80]}")
            except Exception:  # noqa: BLE001
                pass
            self.status_q.put(f"Company orders: {str(topic)[:60]} — table convenes")
            try:
                log_room("table", f"desktop JOJO ordered: {topic}"[:120])
            except Exception:  # noqa: BLE001
                pass
            _crew, _bus = build_crew(run_exams=False)
            _directive = (f"produce '{topic}' [{niche}] — desktop JOJO obeys company")
            try:
                _fm = _crew.get("foreman")
                if _fm is not None:
                    _fm.say("all", "directive", _directive[:200])
            except Exception:  # noqa: BLE001
                pass
            try:
                _pre = debate(_crew, {"topic": topic, "voice": voice or niche,
                                      "script": [], "coverage": 8,
                                      "plan_only": True}, topic=f"plan: {topic}")
                if not _pre.get("ship", True):
                    _vetoes = "; ".join(f"{n}: {w}"
                                        for n, w in _pre.get("vetoes", []))[:150]
                    self.log_q.put(f"[Company] pre-debate FIX — {_vetoes}\n")
            except Exception as e:  # noqa: BLE001
                self.log_q.put(f"[Company] pre-debate skipped ({e})\n")
            try:
                _t = run_table(topic, "desktop JOJO table")
                self.log_q.put(
                    f"[Company] Table: {str(_t.get('ruling', ''))[:150]}\n")
            except Exception as e:  # noqa: BLE001
                self.log_q.put(f"[Company] table skipped ({e})\n")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"[Company] pre skipped ({e})\n")

    def _company_post(self, topic, output):
        try:
            from studio_agents import (build_crew, debate, journal, teach,
                                       record_history)
            if not output:
                try:
                    teach("crew", f"pipeline failed on '{str(topic)[:60]}'")
                    record_history("fail",
                                   f"pipeline failed on '{str(topic)[:60]}'")
                except Exception:  # noqa: BLE001
                    pass
                self.log_q.put("[Company] logged fail lesson\n")
                return
            try:
                _crew, _bus = build_crew(run_exams=False)
            except Exception:  # noqa: BLE001
                return
            try:
                _qa = _crew.get("qa")
                _insp = _qa.inspect_final(str(output)) if _qa else {"ok": True, "notes": []}
            except Exception:  # noqa: BLE001
                _insp = {"ok": True, "notes": ["QA abstained"]}
            for _n in (_insp.get("notes", []) or []):
                self.log_q.put(f"[QA] {str(_n)[:200]}\n")
            if not _insp.get("ok"):
                self.log_q.put("[Company] verdict: fix (QA rejected)\n")
                return
            try:
                _ctx = {"final_path": str(output),
                        "title": Path(str(output)).stem, "topic": topic,
                        "coverage": 8}
                _post = debate(_crew, _ctx,
                               topic=f"shipped: {Path(str(output)).name}")
            except Exception:  # noqa: BLE001
                _post = {"ship": True, "vetoes": [], "votes": {}}
            try:
                _qa2 = _crew.get("qa")
                if _qa2 is not None:
                    _rev = _qa2.review_final(str(output), str(topic))
                    self.log_q.put(
                        f"[QA] viewer score {_rev.get('score')}/100, "
                        f"{'watch' if _rev.get('watch') else 'scroll'}\n")
                    _qa2.learn_deep(str(topic), _rev)
                    if not _rev.get("watch"):
                        _post = {"ship": False,
                                 "vetoes": [("qa", "viewer in me scrolls")],
                                 "votes": _post.get("votes", {})}
            except Exception:  # noqa: BLE001
                pass
            if _post.get("ship", True):
                teach("crew", f"shipped '{str(topic)[:60]}' clean")
                record_history("ship", f"shipped '{str(topic)[:60]}'")
                try:
                    journal("crew", f"produce '{topic}'", True, str(output)[:120])
                except Exception:  # noqa: BLE001
                    pass
                self.log_q.put("[Company] verdict: ship\n")
            else:
                self.log_q.put("[Company] verdict: fix\n")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"[Company] post skipped ({e})\n")

    # ---- GUI-thread pump (the after(500,_poll_log) analogue) ----------
    def _poll(self):
        try:
            while True:
                self.log.emit(self.log_q.get_nowait())
        except queue.Empty:
            pass
        try:
            while True:
                s = self.status_q.get_nowait()
                if s == "__IDLE__":
                    self.busy.emit(False)
                else:
                    self.status.emit(s)
        except queue.Empty:
            pass
        try:
            while True:
                idx, failed = self.stage_q.get_nowait()
                self.stage.emit(idx, failed)
        except queue.Empty:
            pass
        try:
            while True:
                ok, why = self.preview_q.get_nowait()
                self.preview.emit(ok, why)
        except queue.Empty:
            pass
        try:
            while True:
                kind, ok, detail, generation, state = self.account_q.get_nowait()
                if generation == self._probe_runner.generation(kind):
                    self.accounts.emit(kind, ok, detail, state)
        except queue.Empty:
            pass
        try:
            while True:
                self.crew.emit(self.crew_q.get_nowait())
        except queue.Empty:
            pass

    def scan_stage(self, text):
        """Feed pipeline markers from a log line into the stage signal."""
        for n in ("1", "2", "3", "4", "5", "6"):
            if f"--- [{n}/6]" in text:
                if n == "1":
                    self._run_failed_recorded = False
                self.stage_idx = int(n) - 1
                self.stage.emit(self.stage_idx, False)
                return
        if "--- [7/7]" in text:
            self.stage_idx = 6
            self.stage.emit(6, False)
            return
        if "Upload successful!" in text:
            self.stage_idx = len(STAGES)
            self.stage.emit(len(STAGES), False)
        elif "PIPELINE COMPLETE" in text:
            if self.stage_idx < 6:
                self.stage_idx = 6
                self.stage.emit(6, False)
        elif "PIPELINE FAILED" in text or "Budget exceeded" in text:
            self.stage.emit(max(0, self.stage_idx), True)
            if not self._run_failed_recorded:
                self._run_failed_recorded = True
                try:
                    from safe_state import append_jsonl
                    append_jsonl(OUTPUT_DIR / ".failed_runs.jsonl", {
                        "t": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "stage": max(0, self.stage_idx),
                        "detail": text.strip()[:400]})
                except Exception:  # noqa: BLE001
                    pass
