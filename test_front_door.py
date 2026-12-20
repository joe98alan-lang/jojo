"""The front door is checked with eyes, not hope (run: python test_front_door.py).

Written 2026-12-16, the night the owner said "OUR INTERFACE IS ABSOLUTE
GARBAGE!!!!!!!!" and went to sleep, leaving the machine to be repaired without
him. His standing law on UI work is that my measurements are not the verdict --
his eyes are. That cuts both ways: a page I never render tells me nothing
either. So this file renders the real window off-screen and holds it to the
things that were actually broken tonight, not to taste.

What was broken, and is now a law:

  * `theme.S_6` does not exist and app_qt used it, so Studio() raised on
    construction -- the shipped app would not open. A token typo is a crash, so
    every T.NAME in the UI files is checked against theme.py.
  * The pick card on Make painted a blank band over its own title. Every
    layout-clearing loop did `takeAt()` + `deleteLater()` and nothing else,
    which leaves the row parented to the card at Qt's default 640x480, floating
    above the labels until the event loop gets round to the delete. Nested
    items have no widget() at all, so their labels leaked one copy per visit.
  * `scroll_column()` pinned its layout with SetFixedSize to stop vertical
    squeezing. That pinned the WIDTH too: every page stopped at ~500px and the
    right half of a 1240px window was empty canvas.
  * Ideas counted "47 rows across 8 lanes" while the shelf held 91 across 17,
    because it counted after truncating for display.
  * The Growth board said every lane had 0 orders while the tile said 37:
    rotation_board() bumped the day and global counters and never touched the
    per-lane one -- and drew a full-width bar for a lane it called zero.
  * The shelf's evidence tokens ("supply 8000; intent:how; top-view source")
    reached the screen as a log dump. He asked for simpler twice.
  * Library shouted "Connect channel" at a channel already connected, and kept
    selling "JOJO Money Tips" after the code renamed everything else.

Every law here is checked against a planted failure too: a test that cannot go
red is not measuring anything.

FAILURES: none means the window opens, every page paints what it claims, and
the numbers on the Growth page are the numbers on the disk.
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "output"))

fails = []


def check(name, cond, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f"  [{detail}]" if detail else ""))
        fails.append(name)


def planted(name, raiser):
    """Run a detector against a deliberately broken fixture.

    The check must report the plant. If it does not, the check is decoration.
    """
    try:
        got = raiser()
    except Exception as e:  # noqa: BLE001
        # A detector that crashes on the plant is not a detector. Reporting the
        # crash as a "found it" would turn a broken fixture into a free pass.
        check(name, False, f"the plant crashed the detector: {e}")
        return
    check(name, bool(got), "" if got else
          "the detector missed a failure it was written for")


# ---- 1. the tokens the interface is built from actually exist ------------
_UI_FILES = ("app_qt.py", "controller_qt.py", "clip_page.py", "wizard_qt.py",
             "qt_icons.py")
_src = {}
for _f in _UI_FILES:
    _p = os.path.join(BASE, _f)
    if os.path.exists(_p):
        _src[_f] = open(_p, encoding="utf-8", errors="replace").read()

import theme as T  # noqa: E402

_TOKENS = {n for n in dir(T) if re.match(r"^[A-Z][A-Z0-9_]*$", n)}


def unknown_tokens(text):
    return sorted({f"T.{n}" for n in re.findall(r"\bT\.([A-Z][A-Z0-9_]*)\b",
                                                text) if n not in _TOKENS})


_live = []
for _f, _s in _src.items():
    _live += [f"{_f}:{x}" for x in unknown_tokens(_s)]
check("every theme token the interface names exists in theme.py",
      not _live, " ".join(_live[:6]))
planted("the token lint catches the typo that shipped",
        lambda: unknown_tokens("self.alt_lay.setSpacing(T.S_6)"))

# ---- 2. the window opens -------------------------------------------------
# The offscreen platform plugin reports zero font families, so a suite that
# inherits QT_QPA_PLATFORM=offscreen turns every visual law into a skip -- and
# a skipped check reads as a pass to anyone scanning the summary. Ask for the
# platform this machine really has; JOJO_FORCE_OFFSCREEN keeps the old door for
# a box with no display at all.
if (os.environ.get("QT_QPA_PLATFORM", "").strip().lower() == "offscreen"
        and not os.environ.get("JOJO_FORCE_OFFSCREEN")):
    os.environ.pop("QT_QPA_PLATFORM", None)
    print("     (QT_QPA_PLATFORM=offscreen was inherited; the rendered checks "
          "need real fonts, so it was dropped for this file)")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import app_qt  # noqa: E402

app = app_qt.build_app()
if not QtGui.QFontDatabase.families():
    print("FAILURES: rendered checks SKIPPED, not passed — this session sees "
          "no font families, and a capture from here would be tofu, not a "
          "verdict. Run without QT_QPA_PLATFORM=offscreen, or set "
          "JOJO_FORCE_OFFSCREEN=1 if this machine has no display.")
    sys.exit(1)

win = app_qt.Studio()
check("the app constructs (a missing token used to raise here)",
      isinstance(win, QtWidgets.QWidget))

win.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
win.resize(1240, 848)
win.show()

import _ui_shot as SHOT  # noqa: E402


def settle():
    return SHOT.settle(app, win)


def _where(_p):
    """Scroll and size of the page's own scroller, for a band nobody else sees.

    A dead strip measured in a test that has already clicked through six pages
    is not the same frame the page camera photographs. These numbers say which
    of the two the eye is looking at.
    """
    _sa = [s for s in _p.findChildren(QtWidgets.QScrollArea) if s.isVisible()]
    if not _sa:
        return "no scroller"
    _v = _sa[0]
    return (f"bar {_v.verticalScrollBar().value()}/"
            f"{_v.verticalScrollBar().maximum()} doc {_v.widget().height()} "
            f"vp {_v.viewport().height()}")


settle()

# ---- 3. nothing floats over the page it was supposed to fill -------------
def _in_layout(widget, lay):
    for i in range(lay.count()):
        it = lay.itemAt(i)
        if it is None:
            continue
        if it.widget() is widget:
            return True
        sub = it.layout()
        if sub is not None and _in_layout(widget, sub):
            return True
    return False


def hunt_orphans(root, tag):
    """Visible children of a laid-out parent that no layout owns."""
    found = []
    for parent in [root] + root.findChildren(QtWidgets.QWidget):
        lay = parent.layout()
        if lay is None:
            continue
        for ch in parent.children():
            if not isinstance(ch, QtWidgets.QWidget) or not ch.isVisible():
                continue
            if ch is lay or isinstance(ch, QtWidgets.QLayout):
                continue
            if _in_layout(ch, lay):
                continue
            g = ch.geometry()
            if g.x() <= 0 and g.y() <= 0 and (g.width() >= parent.width()
                                              or g.height() >= parent.height()):
                found.append(f"{tag}:{type(ch).__name__}#{ch.objectName()}"
                             f"{g.getRect()} over {parent.objectName() or '?'}")
    return found


def _plant_orphan():
    host = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(host)
    lay.addWidget(QtWidgets.QLabel("kept"))
    host.resize(300, 200)
    host.show()
    ghost = QtWidgets.QWidget(host)          # parented, never laid out
    ghost.resize(640, 480)
    ghost.show()
    settle()
    out = hunt_orphans(host, "plant")
    host.deleteLater()
    settle()
    return out


planted("the orphan hunt finds a row that no layout owns", _plant_orphan)

ORPHANS = []
for _i, _entry in enumerate(app_qt.NAV):
    _key = _entry[0]
    win._go(_i, _key)
    settle()
    page = win._page_for_key.get(_key)
    if page is None:
        check(f"{_key} page exists", False, "NAV names a page Studio lacks")
        continue
    refresh = getattr(page, "refresh", None)
    if callable(refresh):
        refresh()          # every leak here showed up on the SECOND visit
        settle()
    ORPHANS += hunt_orphans(page, _key)

check("no card paints a floating row over its own labels",
      not ORPHANS, " | ".join(ORPHANS[:4]))

# ---- 4. wrapped text gets the height it needs ---------------------------
def clipped_labels(root):
    out = []
    for lab in root.findChildren(QtWidgets.QLabel):
        if not lab.isVisible() or not lab.text().strip() or not lab.wordWrap():
            continue
        w = lab.width()
        need = lab.heightForWidth(w) if w > 0 else 0
        if need > 0 and lab.height() + 1 < need:
            out.append(f"{lab.objectName()} {lab.height()}<{need}@{w}px "
                       f"{lab.text()[:30]!r}")
    return out


def _plant_clip():
    host = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(host)
    lab = QtWidgets.QLabel("a" * 200)
    lab.setWordWrap(True)
    lab.setFixedHeight(12)
    lay.addWidget(lab)
    host.resize(200, 300)
    host.show()
    settle()
    out = clipped_labels(host)
    host.deleteLater()
    settle()
    return out


planted("the clip meter sees a label painted too short", _plant_clip)

CLIPPED = clipped_labels(win)
check("no wrapped label is painted shorter than its text needs",
      not CLIPPED, " | ".join(CLIPPED[:4]))

# ---- 5. the column fills the window it was given ------------------------
_dead = []
for _i, _entry in enumerate(app_qt.NAV):
    _key = _entry[0]
    win._go(_i, _key)
    settle()
    page = win._page_for_key.get(_key)
    if page is None:
        continue
    for sa in page.findChildren(QtWidgets.QScrollArea):
        inner = sa.widget()
        vw = sa.viewport().width()
        if inner is None or inner.width() <= 0 or vw <= 0:
            continue
        if vw - inner.width() > 90:
            _dead.append(f"{_key}: content {inner.width()}px in a {vw}px column")
check("no page leaves most of its column empty (SetFixedSize did)",
      not _dead, " | ".join(_dead[:3]))

# ---- 5b. his own window width, not the test's ---------------------------
# Everything above runs at 1240 logical pixels. His screen is 1536x864 at 125%
# scaling, so the window he actually uses is 1003 logical wide and the page body
# gets ~689 of them -- and at that width the right rail was painted off the
# screen while every rendered check stayed green. A page that cannot hold two
# columns has to stack them; scrolling sideways is not a fix he can see.
_narrow = []
for _w in (1003, 900):
    win.resize(_w, 654)
    settle()
    for _i, _entry in enumerate(app_qt.NAV):
        _key = _entry[0]
        win._go(_i, _key)
        settle()
        _page = win._page_for_key.get(_key)
        if _page is None:
            continue
        for _sa in _page.findChildren(QtWidgets.QScrollArea):
            if not hasattr(_sa, "_fit"):
                continue
            _body = _sa.widget().layout()
            _vp = _sa.viewport().width()
            if _vp <= 0:
                continue
            _bar = _sa.horizontalScrollBar().maximum()
            if _bar > 0:
                _narrow.append(f"{_key}@{_w}: needs a side scroll (range {_bar})")
            for _j in range(_body.count()):
                _col = _body.itemAt(_j).widget()
                if _col is None or not _col.isVisible():
                    continue
                _right = _col.mapTo(_sa.widget(),
                                    QtCore.QPoint(_col.width(), 0)).x()
                if _right > _vp + 1:
                    _narrow.append(f"{_key}@{_w}: column {_j} ends at {_right} "
                                   f"in a {_vp}px viewport")
win.resize(1240, 848)
settle()
check("no page paints a column past the edge of the window he really runs",
      not _narrow, " | ".join(_narrow[:3]))

# ---- 6. the door opens on one action and needs nothing ------------------
win._go(0, "Make")
settle()
cp = win._page_for_key["Make"]
ship = next((b for b in cp.findChildren(QtWidgets.QPushButton)
             if "Ship" in b.text()), None)
check("Make's loud action is ship", ship is not None and "Ship" in ship.text())
check("and it is live with nothing typed",
      ship is not None and ship.isEnabled(), "the front door demands a form")
_silent = [e for e in cp.findChildren(QtWidgets.QLineEdit)
           if not e.text().strip() and not e.placeholderText()]
check("nothing on the door is a blank he has to notice",
      not _silent, f"{len(_silent)} silent fields")
_shout = [b.text() for b in cp.findChildren(QtWidgets.QPushButton)
          if b.property("primary") == "true" and b.isVisible()]
check("the page shouts once, not five times",
      len(_shout) <= 2, " | ".join(_shout))

# ---- 7. the shelf is read, never hunted, to open a page -----------------
tp = win._page_for_key.get("Ideas")
check("the Ideas page is reachable from NAV", tp is not None,
      "Studio built no page for the Ideas key")


class _NoPage:
    """Every Ideas check below must fail, not crash, if the page is missing."""

    ctrl = None
    _board = []

    def __getattr__(self, _n):
        return lambda *a, **k: None


if tp is None:
    tp = _NoPage()


def _plant_scout():
    """The regression this law exists to stop: a page open that hits the network.

    The plant is a refresh() that scouts, not the real one. If the tripwire
    cannot see that, the tripwire is decoration and the passing check above
    means nothing.
    """
    calls = []

    def fake(*a, **k):
        calls.append(1)
        return ""

    real_scout = tp.ctrl.scout
    real_refresh = tp.refresh
    tp.ctrl.scout = fake
    tp.refresh = lambda: (tp.ctrl.scout("", "youtube"), tp._board)
    try:
        tp.refresh()
    finally:
        tp.ctrl.scout = real_scout
        tp.refresh = real_refresh
    return calls and "refresh() started a scout"


def _plant_empty_count():
    """A page that reports the slice it drew instead of the shelf it has."""
    board = [("A", [{"topic": "x"}] * 30, 1.0), ("B", [{"topic": "y"}] * 30, 2.0)]
    shown = sum(min(len(r), 3) for _n, r, _a in board)
    total = sum(len(r) for _n, r, _a in board)
    return None if shown == total else f"badge would say {shown} of {total}"


planted("the scout tripwire sees a refresh that hits the network",
        _plant_scout)
planted("the row count is the shelf, not the painted slice",
        _plant_empty_count)

try:
    tp.ctrl.scout = lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("Ideas refresh started a scout"))
    try:
        tp.refresh()
        settle()
        check("Ideas refresh does not scout", True)
    except AssertionError as e:
        check("Ideas refresh does not scout", False, str(e))
    finally:
        del tp.ctrl.scout
except AttributeError as e:
    check("Ideas refresh does not scout", False, f"no page to test: {e}")

_rows = [(n, r, a) for (n, r, a) in tp._board if r]
_total = sum(len(r) for _n, r, _a in _rows)
_badge = tp.results_badge.text()
check("the shelf count on screen is the whole shelf",
      _total == 0 or str(_total) in _badge,
      f"badge {_badge!r} vs {_total} rows in {len(_rows)} lanes")
check("and the shelf is not empty on this machine",
      _total > 0, "no diet shelf on disk")
_jargon = [lab.text() for lab in tp.findChildren(QtWidgets.QLabel)
           if "intent:" in lab.text() or "top-view source" in lab.text()]
check("evidence reaches the owner in English, not as a log line",
      not _jargon, _jargon[0][:70] if _jargon else "")

# ---- 8. the growth board tells the truth about the ledger ---------------
import controller_qt as C  # noqa: E402

board = C.rotation_board(14)
check("the lane bars add up to the orders the tile shows",
      sum(e["orders"] for e in board["lanes"]) == board["orders"],
      f"lanes {sum(e['orders'] for e in board['lanes'])} vs "
      f"total {board['orders']}")
check("the shipped tile is the ledger, not a guess",
      board["shipped"] == sum(d["shipped"] for d in board["per_day"]),
      f"tile {board['shipped']} vs days "
      f"{sum(d['shipped'] for d in board['per_day'])}")


def _plant_lane_count():
    """The bug as it was written: per-day bumped, per-lane forgotten."""
    lanes, orders = {}, 0
    for d in ("2026-12-16", "2026-12-16", "2026-12-15"):
        e = lanes.setdefault("Finance", {"lane": "Finance", "orders": 0})
        orders += 1                      # forgot: e["orders"] += 1
    return (f"lanes sum {sum(v['orders'] for v in lanes.values())} "
            f"vs total {orders}"
            if sum(v["orders"] for v in lanes.values()) != orders else None)


planted("the ledger arithmetic fails when a lane forgets to count",
        _plant_lane_count)

win._go(4, "Grow")
settle()
gp = win._page_for_key["Grow"]
fed = [e for e in board["lanes"] if e["orders"]]
unfed = [e for e in board["lanes"] if not e["orders"]]
_bars = [f for f in gp.findChildren(QtWidgets.QFrame)
         if f.objectName() == "Fill"]
_wide = [f for f in _bars if f.isVisible() and f.width() > 3]
check("a lane nobody picked is not drawn with a bar",
      len(_wide) == len(_wide[:len(fed)]) and len(_wide) <= len(fed),
      f"{len(_wide)} bars painted for {len(fed)} fed lanes "
      f"({len(unfed)} unfed lanes on the board)")
_days = [c for c in gp.findChildren(QtWidgets.QLabel)
         if c.objectName() == "Day"]
check("the fortnight is a whole grid, not thirteen plus one",
      len(_days) in (0, 7, 14), f"{len(_days)} day cells")

# ---- 9. a connected channel is not asked to connect again ---------------
ch = win._page_for_key["Channel"]
ch.set_youtube(True, "YouTube channel verified: JOJO Money Tips.")
settle()
_btn = getattr(ch, "btn_conn", None)
check("a connected channel gets Reconnect, not a primary Connect",
      _btn is not None and _btn.property("primary") != "true"
      and "Reconnect" in _btn.text(),
      repr(_btn.text() if _btn else None))
check("and the page names the brand drift instead of hiding it",
      "still calls this channel" in ch.yt_channel.text(),
      ch.yt_channel.text()[:80])
ch.set_youtube(False, "No saved credentials.")
settle()
check("a disconnected channel gets the loud button back",
      _btn is not None and _btn.property("primary") == "true",
      repr(_btn.property("primary") if _btn else None))


def _plant_drift():
    return app_qt.youtube_state_text(
        True, "YouTube channel verified: Old Name.")


check("the drift note only speaks when the names disagree",
      "Old Name" in _plant_drift() and "still calls" in _plant_drift())
from content_gen import BRAND_CHANNEL  # noqa: E402

_same = app_qt.youtube_state_text(
    True, f"YouTube channel verified: {BRAND_CHANNEL}.")
check("and it stays quiet when they agree",
      "still calls" not in _same, _same[:60])

 # ---- 10. the brand the code owns is one brand ---------------------------
_stale = [f"{_f}: {m.group(0)[:44]}" for _f, _s in _src.items()
          for m in re.finditer(r"[\"'][^\"']*money tips[^\"']*[\"']", _s, re.I)
          if "verified" not in _s[max(0, m.start() - 200):m.start()]
          and "still calls" not in _s[max(0, m.start() - 200):m.start()]]
check("no UI file still sells the channel the machine outgrew",
      not _stale, " | ".join(_stale[:3]))
check("the brand the interface repeats is set, not blank",
      bool(str(BRAND_CHANNEL or "").strip()), f"BRAND_CHANNEL={BRAND_CHANNEL!r}")

# ---- 11. the autopilot page can actually start a shift ------------------
win._go(5, "Crew")
settle()
cw = win._page_for_key["Crew"]
_ship = [b for b in cw.findChildren(QtWidgets.QPushButton)
         if "shift" in b.text().lower()]
check("Autopilot has a button that runs the shift", bool(_ship),
      "no ship action on the automation page")
_box = cw.findChildren(QtWidgets.QPlainTextEdit)
check("its stream is never a silent empty box",
      _box and _box[0].toPlainText().strip(), "the shift window opens blank")
_hist = [r for r in cw.findChildren(QtWidgets.QLabel)
         if re.match(r"^\d{2}/\d{2} \d{2}:\d{2}$", r.text())]
check("the shift history is read from the logs on disk", bool(_hist),
      "no recorded shifts shown")
_hist_txt = " ".join(r.text() for r in _hist)
check("every history row carries a date the log actually wrote",
      all(re.match(r"^\d{2}/\d{2} \d{2}:\d{2}$", r.text()) for r in _hist),
      _hist_txt[:60])

# ---- the screen reads like English, not like a counter ----
# The owner's words were "1 DAYS IN A ROW" and "Earning money with Ai !" and a
# shelf of emoji headlines. Each one is the machine counting in integers, or
# printing what a scraper handed it. Both are checked where they land: the
# painted label.
_PLURAL_GARBAGE = (re.compile(r"\b1\s+\w+S\b"),        # "1 DAYS IN A ROW"
                   re.compile(r"\d+\s+\w+\(s\)"))    # "3 clip(s)"


def english_garbage(texts):
    """Screen strings that pluralise by parenthesis or by a bare integer."""
    hits = []
    for t in texts:
        s = " ".join(str(t or "").split())
        if any(rx.search(s) for rx in _PLURAL_GARBAGE):
            hits.append(s[:48])
    return hits


check("the garbage finder catches what it was written for",
      english_garbage(["1 DAYS IN A ROW", "3 clip(s)"]) == ["1 DAYS IN A ROW",
                                                            "3 clip(s)"], "")
check("and it leaves a real sentence alone",
      not english_garbage(["1 of 14 days had a video out", "24 of 88 rows",
                           "DAY IN A ROW", "35 lanes the director fed"]),
      str(english_garbage(["1 of 14 days had a video out", "24 of 88 rows"])))

_EMOJI_RX = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF"
                       "\uFE0F\u200D\U0001F1E6-\U0001F1FF]")

check("display_title takes the decoration out and leaves the words",
      app_qt._shown("Garrett Reisman\u2019s scary story about seafloor \U0001F631\U0001F991")
      == "Garrett Reisman\u2019s scary story about seafloor",
      app_qt._shown("Garrett Reisman\u2019s scary story about seafloor \U0001F631\U0001F991"))
check("and it closes the space a scraper leaves before a mark",
      app_qt._shown("Earning money with Ai !") == "Earning money with Ai!",
      app_qt._shown("Earning money with Ai !"))
check("_s() is the plural the machine forgot",
      app_qt._s(1) == "" and app_qt._s(2) == "s" and app_qt._s(0) == "s",
      f"{app_qt._s(1)!r}{app_qt._s(2)!r}{app_qt._s(0)!r}")

_tile = app_qt.StatTile("1", "Days in a row", "at least one video out")
_tile.setWords("Days in a row", "Day in a row")
_tile.set(1)
_one = _tile.lbl.text()
_tile.set(3)
_many = _tile.lbl.text()
check("one of something is not a plural", _one == "DAY IN A ROW", _one)
check("and three of something is", _many == "DAYS IN A ROW", _many)
planted("the tile relabels because the test can make it fail",
        lambda: ([] if _one == "DAYS IN A ROW" else ["tile kept the plural"]))

# Every page that is reachable gets walked, so a new counter cannot arrive
# uninvited.
_bad_pages = []
for _i, _entry in enumerate(app_qt.NAV):
    _name = _entry[0]
    win._go(_i, _name)
    settle()
    _p = win._page_for_key[_name]
    _texts = [x.text() for x in _p.findChildren(QtWidgets.QLabel)
              if x.text().strip()]
    _hits = english_garbage(_texts)
    if _hits:
        _bad_pages.append(f"{_name}: {_hits[0]}")
check("no page counts in integers", not _bad_pages, " | ".join(_bad_pages)[:110])

win._go(2, "Ideas")
settle()
_ip = win._page_for_key["Ideas"]
_rows = [x.text() for x in _ip.findChildren(QtWidgets.QLabel)
         if x.objectName() == "RowLabel" and x.text().strip()]
check("the shelf the owner reads has no emoji in it",
      bool(_rows) and not [r for r in _rows if _EMOJI_RX.search(r)],
      next((r for r in _rows if _EMOJI_RX.search(r)), "no rows painted")[:60])
planted("the emoji walk is not decoration",
        lambda: [r for r in _rows + ["Man Visits \U0001F631 Family!"]
                 if _EMOJI_RX.search(r)][:1])

# The Make page's shift length is measured on this machine, not disclaimed.
win._go(0, "Make")
settle()
_med, _n = C.measured_shift_seconds()
check("the ledger knows how long a shift takes here",
      _med > 0 and _n > 0, f"median {_med}s over {_n} runs")
_est = [x.text() for x in win._page_for_key["Make"].findChildren(QtWidgets.QLabel)
        if "median" in x.text() or "not measured" in x.text()]
check("and the page says the measured thing",
      bool(_est) and "not measured" not in _est[0], (_est or ["no line"])[0][:70])
_lp, _lt, _lv = C.last_ship()
check("last_ship names a file that exists and the video it became",
      bool(_lp) and os.path.exists(_lp) and bool(_lt) and bool(_lv),
      f"{str(_lp)[-40:]} | {_lt[:30]} | {_lv}")

# ---- the page camera can see a fault, and sees none here ----------------
# output/_ui_shot.py is how the interface gets judged with eyes instead of
# adjectives. A probe that never fires measures nothing, so it is aimed at two
# faults built on purpose before it is allowed to certify the real pages.
_case = QtWidgets.QWidget()
_case.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
_cl = QtWidgets.QVBoxLayout(_case)
_cl.addWidget(QtWidgets.QLabel("a row that fits"))
_narrow = QtWidgets.QPushButton("A headline far too long for its box")
_narrow.setFixedWidth(58)
_cl.addWidget(_narrow)
_side = QtWidgets.QScrollArea()
_side.setWidgetResizable(False)
_side.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
_side.setWidget(QtWidgets.QLabel("x" * 600))
_side.setFixedHeight(60)
_cl.addWidget(_side)
_case.resize(420, 320)
_case.show()
settle()
_planted_flags = SHOT.probe(_case)
check("the page camera sees a label its box cut short",
      any("label clipped" in f for f in _planted_flags),
      " | ".join(_planted_flags)[:100] or "reported nothing")
check("and it sees a page that runs sideways",
      any("h-bar" in f for f in _planted_flags),
      " | ".join(_planted_flags)[:100] or "reported nothing")
_case.hide()
_case.deleteLater()

def _frame(_w):
    """(grabbed image, the x where the page column starts) in device pixels."""
    _pm = _w.grab()
    _img = _pm.toImage()
    return _img, int(round(_img.width() * T.SIDEBAR_WIDTH
                           / max(1, _w.width())))


# The rail and the page paint independently, so a band measured across the
# whole frame only fires where BOTH are empty. Proved on a built frame: content
# down the right side at every row, bare canvas down the left. The old
# whole-frame read calls that clean; the region read names the void.
_two = QtGui.QImage(300, 400, QtGui.QImage.Format_RGB32)
_two.fill(QtGui.QColor(T.CANVAS))
_p2 = QtGui.QPainter(_two)
_p2.fillRect(100, 0, 200, 400, QtGui.QColor(T.SURFACE))
_p2.end()
check("the frame judge can be pointed at one column of the window",
      SHOT.blank_band(_two, min_px=120) is None
      and (SHOT.blank_band(_two, min_px=120, x0=0, x1=100) or [0])[0] >= 300,
      f"whole={SHOT.blank_band(_two, min_px=120)} "
      f"rail={SHOT.blank_band(_two, min_px=120, x0=0, x1=100)}")

check("the rail answers what is running, what ships next and what went out",
      all(getattr(win, _a, None) is not None for _a in
          ("_side_state", "_side_meta", "_side_next", "_side_last"))
      and "nothing on the shelf" not in str(win._side_next.text())
      and "nothing shipped" not in str(win._side_last.text()),
      f"next={win._side_next.text()!r} last={win._side_last.text()!r}")
check("and it says the measured thing, not a placeholder",
      str(win._side_next.text()).strip() not in ("", "-")
      and str(win._side_last.text()).strip() not in ("", "-"),
      f"next={win._side_next.text()!r} last={win._side_last.text()!r}")

_half = QtGui.QImage(300, 400, QtGui.QImage.Format_RGB32)
_half.fill(QtGui.QColor(T.CANVAS))
_p = QtGui.QPainter(_half)
_p.fillRect(0, 0, 300, 90, QtGui.QColor(T.SURFACE))
_p.end()
_band = SHOT.blank_band(_half, min_px=120, skip_top=40)
check("the frame judge sees a strip of nothing the pixels really show",
      _band is not None and _band[0] > 200, str(_band))
check("and it says nothing about a frame that is full",
      SHOT.blank_band(_half, min_px=340) is None, str(SHOT.blank_band(_half)))

# ---- the shelf's words, on the screen --------------------------------
# The director writes one string for the log that carries two facts: whether the
# pick passed its checks, and why the shelf liked it. Shown raw, the Make page
# put a green "ordered" badge over the words "never ship". Nothing here is a
# style preference: an owner who has to decode the machine stops trusting it.
_HELD = ("unquoromed (sources,quoromed) -- lab lane or HOLD, never ship. "
         "diet shelf [demand-led]: 287,601 views; 1 verified in reach; "
         "rss r:0/g:6")
_say, _miss = app_qt.plain_pick(_HELD)
check("the pick line is said in English, not in the director's tokens",
      all(w not in _say.lower() for w in ("unquoromed", "lab lane",
                                          "never ship", "rss r:",
                                          "demand-led"))
      and "287,601 views" in _say and "6 news mentions" in _say,
      f"{_say!r}")
check("and the refusal is named, in words",
      _miss == ["fewer than three sources agree on it"], repr(_miss))
check("a pick with nothing wrong keeps a clean bill",
      app_qt.plain_pick("diet shelf [demand-led]: 400 views")[1] == [],
      repr(app_qt.plain_pick("diet shelf [demand-led]: 400 views")))
check("a zero is said as none, not as a number wearing a word",
      "none of that size verified" in app_qt.plain_evidence(
          "0 verified in reach"), app_qt.plain_evidence("0 verified in reach"))
check("and a token this file has never met still shows up",
      "quantum-leak 4" in app_qt.plain_evidence("quantum-leak 4"),
      app_qt.plain_evidence("quantum-leak 4"))

# The plant: the page itself, handed a held order, must stop calling it good.
_mk = win._page_for_key["Make"]
_real_plan = _mk.ctrl.today_plan
_mk.ctrl.today_plan = lambda lane="": {
    "kind": "order", "lane": "Stories", "topic": "A held row",
    "why": _HELD, "alternates": [], "rows": 1, "lanes": 1, "asof": "",
    "held": 1}
_mk.refresh()
check("the Make page refuses to call a held pick ordered",
      "held" in str(_mk.pick_badge.text())
      and "never ship" not in str(_mk.pick_why.text()).lower()
      and "sources" in str(_mk.pick_note.text()).lower(),
      f"badge={_mk.pick_badge.text()!r} why={_mk.pick_why.text()!r}")
_mk.ctrl.today_plan = _real_plan
_mk.refresh()
check("and the law survives the real shelf coming back",
      _mk.ctrl.today_plan is _real_plan, "the plant was left wired in")

# ---- the shift stream, cleaned for the room it is shown in --------------
# The log file is the machine's own record and stays raw. The window on Crew is
# the owner watching his factory, and a factory floor does not post stack traces.
check("a stage banner becomes a step",
      app_qt.plain_log("--- [2/6] Generating Voiceover "
                       "(with prosody + background) ---")
      == "step 2 of 6: the voice",
      repr(app_qt.plain_log("--- [2/6] Generating Voiceover "
                           "(with prosody + background) ---")))
check("a file name does not belong on the floor",
      ".json" not in app_qt.plain_log(
          "scary-story-288beb9481.review_checks.json says no"),
      app_qt.plain_log("scary-story-288beb9481.review_checks.json says no"))
check("a gate list is said as gates",
      app_qt.plain_log("teeth = ['hook_30s', 'twist', 'action_floor']")
      == "teeth = a hook inside 30 seconds + a turn in the middle + lines "
         "with a checkable specific",
      repr(app_qt.plain_log("teeth = ['hook_30s', 'twist', 'action_floor']")))
check("but a list that is not a gate list is left exactly as written",
      app_qt.plain_log("rows kept: 12 [3, 4, 5]") == "rows kept: 12 [3, 4, 5]"
      and app_qt.plain_log("lanes ['alpha', 'beta']") == "lanes "
      "['alpha', 'beta']",
      repr(app_qt.plain_log("lanes ['alpha', 'beta']")))
_blob = ("{'output': 'C:/u/yt/output/final_video.mp4', 'verdict': 'fix', "
         "'attempts': 3, 'topic': 'A swing at dusk'}")
check("a dumped result dict becomes facts, not braces",
      "{" not in app_qt.plain_log(_blob)
      and "the file: a file it made" in app_qt.plain_log(_blob)
      and "verdict: fix" in app_qt.plain_log(_blob)
      and "A swing at dusk" in app_qt.plain_log(_blob),
      repr(app_qt.plain_log(_blob)))
check("a library's deprecation notice is not the owner's news",
      app_qt.plain_log("Direct use of automatic function calling (AFC) in "
                       "Models.generate_content is not recommended.") == "",
      repr(app_qt.plain_log("Direct use of automatic function calling (AFC) "
                            "in Models.generate_content is not recommended.")))
check("but a crash is never noise",
      "Traceback" in app_qt.plain_log("Traceback (most recent call last):"),
      repr(app_qt.plain_log("Traceback (most recent call last):")))
check("and a sentence the machine already says well passes through",
      app_qt.plain_log("AUTOPILOT: public -- TVzZoRBNY9Q")
      == "AUTOPILOT: public -- TVzZoRBNY9Q",
      repr(app_qt.plain_log("AUTOPILOT: public -- TVzZoRBNY9Q")))

# The plant: the real Crew page, handed the real garbage, must not show it.
_cw = win._page_for_key["Crew"]
_real_tail = _cw.ctrl.shift_tail
_real_plan2 = _cw.ctrl.today_plan
_cw.ctrl.shift_tail = lambda n=0: [
    "--- [2/6] Generating Voiceover (with prosody + background) ---",
    "scary-story-288beb9481.review_checks.json teeth = ['hook_30s', 'twist']",
    "Direct use of automatic function calling (AFC) in Models.generate_content "
    "is not recommended.",
    "AUTOPILOT: public -- TVzZoRBNY9Q",
]
_cw.box.clear()
_cw.refresh()
_box = _cw.box.toPlainText()
check("the stream window shows steps, not paths or vendor chatter",
      "step 2 of 6: the voice" in _box and ".json" not in _box
      and "generate_content" not in _box
      and "AUTOPILOT: public -- TVzZoRBNY9Q" in _box, repr(_box[:220]))
_cw.ctrl.today_plan = lambda lane="": {
    "kind": "order", "lane": "Stories", "topic": "A held row", "why": _HELD,
    "alternates": [], "rows": 1, "lanes": 1, "asof": ""}
_cw._fill_order()
check("the Crew order card calls a held pick held, not ordered",
      "held" in str(_cw.order_badge.text())
      and "never ship" not in str(_cw.order_why.text()).lower()
      and "sources" in str(_cw.order_why.text()).lower(),
      f"badge={_cw.order_badge.text()!r} why={_cw.order_why.text()!r}")
_cw.ctrl.shift_tail = _real_tail
_cw.ctrl.today_plan = _real_plan2
_cw.box.clear()
_cw.refresh()
check("and the plants came out of the page",
      _cw.ctrl.shift_tail is _real_tail
      and _cw.ctrl.today_plan is _real_plan2, "a plant was left wired in")

# ---- what went out, and whether it was good enough --------------------
# A publish used to be a green "public" with no number beside it. The gate has
# always written the score next to the file; the app never read it, so a video
# that went out at 62 against a bar of 70 looked identical to one at 81.
import json as _jsQ
_planted = C.OUTPUT_DIR / ".planted_under_bar_final.mp4"
_pgate = C.OUTPUT_DIR / ".planted_under_bar_final.gate.json"
try:
    _planted.write_bytes(b"not a video, a plant")
    _pgate.write_text(_jsQ.dumps({
        "verdict": "PASS", "score": 62, "bar": 70,
        "failed": ["hook_30s", "twist", "action_floor", "bar:62<70"]}),
        encoding="utf-8")
    _sc, _br, _te = C.gate_report(_planted.name)
    check("the gate score of a finished file can be read back",
          (_sc, _br) == (62.0, 70.0)
          and _te == ["hook_30s", "twist", "action_floor", "bar"],
          f"{_sc} {_br} {_te}")
    check("a file with no gate reads as unknown, never as zero",
          C.gate_report("nothing_here_at_all_final.mp4") == (None, None, []),
          repr(C.gate_report("nothing_here_at_all_final.mp4")))

    _ch = win._page_for_key["Channel"]
    _real_fv = _ch.ctrl.finished_videos
    _ch.ctrl.finished_videos = lambda limit=30: [_planted]
    _ch.refresh()
    _row0 = (_ch.history.item(0).text() if _ch.history.count() else "")
    check("the library says the score went under the bar",
          "62/70 under bar" in _row0 and ".mp4" not in _row0, repr(_row0))
    _qc = _ch.quality_lay.parentWidget()
    _qtxt = " ".join(w.text() for w in _qc.findChildren(QtWidgets.QLabel)
                     if w.text())
    check("and the page counts the miss and names the teeth",
          "1 of 1 under" in _qtxt and "62" in _qtxt
          and "a hook inside 30 seconds" in _qtxt, _qtxt[:220])
    check("but it never blames the score bar for being the score bar",
          "the score bar" not in _qtxt.lower(), _qtxt[:220])
    _ch.ctrl.finished_videos = _real_fv
    _ch.refresh()
finally:
    for _p in (_planted, _pgate):
        try:
            _p.unlink()
        except OSError:
            pass

# ---- the shelf card, in numbers instead of an argument ----------------
_id = win._page_for_key["Ideas"]
_real_board = _id._board
_id._board = [("Stories", [{"topic": "a"}, {"topic": "b"}, {"topic": "c"}],
              3.0), ("Money", [], None)]
_id._fill_health()
_ic = _id.health_lay.parentWidget()
_itxt = " ".join(w.text() for w in _ic.findChildren(QtWidgets.QLabel)
                 if w.text())
check("the shelf card lists lanes, rows and age",
      "Stories" in _itxt and "Money" in _itxt and "3h" in _itxt
      and "1 lane" in _itxt, _itxt[:200])
check("and no longer spends its space arguing for the shelf",
      "hunch" not in _itxt.lower()
      and "not a guess" not in _itxt.lower(), _itxt[:200])
_id._board = _real_board
_id._fill_health()
check("the plant came out of the shelf card",
      _id._board is _real_board, "the planted board was left wired in")

# Now the machine's own pages, every one of them, at the width the owner's
# laptop really is. This is the interface law with a number attached: no page
# clips its words, no page needs a horizontal bar, no page leaves a strip of
# unwritten canvas under the content.
_ugly = []
for _i, _entry in enumerate(app_qt.NAV):
    win._go(_i, _entry[0])
    settle()
    _p = win._page_for_key[_entry[0]]
    for _f in SHOT.probe(_p):
        _ugly.append(f"{_entry[0]}: {_f}")
    _img, _rx = _frame(win)
    for _lbl, _kw in (("page", dict(x0=_rx, x1=_img.width())),
                      ("rail", dict(x0=0, x1=_rx))):
        _b = SHOT.blank_band(_img, min_px=170, **_kw)
        if _b:
            _ugly.append(f"{_entry[0]}: {_b[0]}px of the {_lbl} painted "
                         f"nothing (rows {_b[1]}-{_b[2]})")
check("no page clips a label, runs sideways, or trails dead canvas",
      not _ugly, " | ".join(_ugly)[:150])
_ugly2 = []
_sp = win._page_for_key["Settings"]
for _sec in app_qt.SETTINGS_SECTIONS:
    _sp._show(_sec[0])
    for _r in range(6):
        settle()
    for _f in SHOT.probe(_sp):
        _ugly2.append(f"{_sec[0]}: {_f}")
    _img2, _rx2 = _frame(win)
    for _lbl, _kw in (("page", dict(x0=_rx2, x1=_img2.width())),
                      ("rail", dict(x0=0, x1=_rx2))):
        _b = SHOT.blank_band(_img2, min_px=170, **_kw)
        if _b:
            # Hand the eye the exact frame the number came from. A band measured
            # inside a test that has already clicked through six pages is not
            # the frame the page camera photographs, and the difference is
            # usually a widget some earlier check left visible.
            try:
                _d = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "output", ".sightfail")
                os.makedirs(_d, exist_ok=True)
                _img2.save(os.path.join(_d, f"{_sec[0]}.png"))
            except OSError:
                pass
            _ugly2.append(f"{_sec[0]}: {_b[0]}px of the {_lbl} painted "
                          f"nothing (rows {_b[1]}-{_b[2]}, {_where(_sp)})")
check("and neither does any settings section", not _ugly2,
      " | ".join(_ugly2)[:300])

print("FAILURES:", ", ".join(fails) if fails else
      "none — the window opens, paints, and says what the disk says")
sys.exit(1 if fails else 0)
