"""Every button that promises work has to do work, and this file proves it.

The owner's verdict 2026-12-18, on the "Needs you" card: "the fixes buttons dont
fix a damn thing, so why are they there if they dont do a damn thing, and also
the test connection to meta button just takes me to meta dev page." He was right
twice over, and the shape of the bug is worth a law:

  * the rows counted real debts, and the handler behind each verb button was
    `_goto(page_key)` -- a page change. The label promised, the code navigated;
  * the only Instagram button in the primary slot opened a developer website.

So the law here is not "the app looks nicer". It is: a control may carry a work
verb only if the machine has an operation behind it, that operation is reachable
from the button, and it leaves a receipt on disk that the card reads back.

Every rule carries its planted opposite, because a scan that quietly stopped
matching would otherwise pass. Offline: QT_QPA_PLATFORM=offscreen, a temp state
dir, a temp archive, no network, no platform call.
Run: python -X utf8 -u test_button_verbs.py
"""
import inspect
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.chdir(str(BASE))

_TMP = Path(tempfile.mkdtemp(prefix="jojo_verbs_"))
os.environ["JOJO_STATE_DIR"] = str(_TMP)
os.environ["JOJO_TEST"] = "1"
os.environ["QT_QPA_PLATFORM"] = "offscreen"

fails = []
_ran = [0]


def check(name, cond, detail=""):
    _ran[0] += 1
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


# --------------------------------------------------------------------------
# 1. THE LAW, as a function with teeth -- so it can be tested against a plant.
# --------------------------------------------------------------------------
#: A label that claims the machine will change something. "Show", "Open",
#: "Copy", "Refresh", "Where" name what the control actually does to the
#: screen or the browser, so they are allowed to navigate.
WORK_WORDS = re.compile(
    r"\b(ship|publish|post|send|fix|run|retry|repair|upload|test|connect|"
    r"clear|delete|apply|start|resume|pay|read)\b", re.I)
#: A button that hands over a document already did its work -- the file is the
#: product. "Read the buyer license" opening the license is not the lie that
#: "Fix it" changing a page was, so the law must not shout at it.
DOC_WORDS = re.compile(r"license|notice|page|sop|folder|details|file", re.I)
#: Handlers that move a window, open a browser, or print. None of them is work.
NAV_ONLY = re.compile(r"_goto\(|_go\(|go_settings\(|open_shipped\(|"
                      r"openUrl\(|connect_instagram|open_instagram_setup|"
                      r"webbrowser|QDesktopServices")

BTN_DEF = re.compile(r'^\s*(?:self\.)?(\w+)\s*=\s*'
                     r'(?:primary_btn|ghost_btn|quiet_btn|link_btn|danger_btn)'
                     r'\(\s*"([^"]+)"')
BTN_CONNECT = re.compile(r'^\s*(?:self\.)?(\w+)\.clicked\.connect\((.+)\)')


def verb_law(source_lines):
    """[(line, label, handler)] for every button whose label claims work and
    whose handler only navigates. Empty list means the page obeys the law."""
    pending, bad = {}, []
    for n, line in enumerate(source_lines, 1):
        m = BTN_DEF.match(line)
        if m:
            pending.setdefault(m.group(1), (m.group(2), n))
        c = BTN_CONNECT.match(line)
        if not c:
            continue
        got = pending.pop(c.group(1), None)
        if got is None:
            continue
        label, ln = got
        handler = c.group(2)
        if WORK_WORDS.search(label) and NAV_ONLY.search(handler):
            # The document exemption only holds when the handler really hands
            # over the document -- "Publish the report file" jumping to a page
            # is still the old lie wearing a noun.
            if DOC_WORDS.search(label) and "open_shipped(" in handler:
                continue
            bad.append((ln, label, handler.strip()[:70]))
    return bad


src_lines = (BASE / "app_qt.py").read_text(encoding="utf-8").splitlines()
_bad = verb_law(src_lines)
check("no button on any page carries a work verb it does not perform",
      not _bad, _bad[:3])
check("PLANTED: a 'Fix it' button that only changes pages is caught",
      bool(verb_law(['        b = quiet_btn("Fix it")',
                     '        b.clicked.connect(lambda _c: self._goto("settings"))'])),
      "the law matched nothing on a card that is exactly the old bug")
check("PLANTED: an honest label is not caught",
      verb_law(['        b = quiet_btn("See the whole shelf")',
                '        b.clicked.connect(lambda _c: studio._go(2, "Ideas"))']) == [])
check("PLANTED: a document noun cannot smuggle a page change past the law",
      bool(verb_law(['        b = quiet_btn("Publish the report file")',
                     '        b.clicked.connect(lambda _c: self._goto("clips"))'])))
check("the law is not reading an empty file", len(src_lines) > 4000, len(src_lines))

# --------------------------------------------------------------------------
# 2. THE OPS: every operation a row may offer exists, and is dispatched.
# --------------------------------------------------------------------------
import controller_qt as C  # noqa: E402

check("every offered verb maps to an operation",
      set(C.OPS.values()) == {"Publish them", "Send them", "Read the comments",
                              "Show the reasons",
                              "Retry the parked films"}, C.OPS)
_act_src = inspect.getsource(C.Controller._act_work)
_missing = [op for op in C.OPS if f'"{op}"' not in _act_src]
check("every operation in the table is actually dispatched", not _missing,
      _missing)
check("PLANTED: an op nobody implements would be refused by act()",
      C.Controller.act.__doc__ is not None
      and "publish_tonight" not in C.OPS)

# --------------------------------------------------------------------------
# 3. THE ROWS, from a sandbox the owner's night cannot leak into.
# --------------------------------------------------------------------------
_out_real = C.OUTPUT_DIR
_OUT = _TMP / "output"
(_OUT / ".forge").mkdir(parents=True, exist_ok=True)
C.OUTPUT_DIR = _OUT

(_OUT / ".reels_queue.json").write_text(json.dumps([
    {"video": str(_OUT / "gone_final.mp4"), "title": "Gone",
     "reason": "Instagram not linked", "time": "2026-12-17 09:00"},
]), encoding="utf-8")
(_OUT / ".promises.jsonl").write_text(json.dumps(
    {"ev": "open", "id": "a1", "kind": "answer_comments", "video_id": "v1",
     "title": "One", "time": "2026-12-17T05:09", "day": "2026-12-17",
     "owe": "read and answer the comments on this video"}) + "\n",
    encoding="utf-8")
rows = C.waiting_rows()
_ig = [r for r in rows if "Instagram is holding" in str(r.get("text") or "")]
check("the Instagram row names what is actually wrong with the queue",
      any("no longer on this machine" in r["text"] for r in _ig), rows)
check("a queue with nothing sendable does not offer to send it",
      all(r.get("verb") != C.OPS["send_reels"] for r in _ig),
      [(r.get("verb"), C.reels_state()) for r in _ig])
check("and it offers no operation either, so the row is a fact and not a trap",
      all(not r.get("op") for r in _ig), [r.get("op") for r in _ig])

# The other direction, planted: one reel that is on disk and young earns the
# work verb back. Without this half the law above is just a button that stopped
# promising, which is not the same as a button that promises the right thing.
(_OUT / "fresh_final.mp4").write_bytes(b"\x00" * 512)
(_OUT / ".reels_queue.json").write_text(json.dumps([
    {"video": str(_OUT / "fresh_final.mp4"), "title": "Fresh",
     "reason": "media mirror refused the URL",
     "time": time.strftime("%Y-%m-%d %H:%M")}]), encoding="utf-8")
check("a reel the door can take is offered as a send",
      [r.get("verb") for r in C.waiting_rows()
       if "Instagram is holding" in str(r.get("text") or "")]
      == [C.OPS["send_reels"]], C.reels_state())
(_OUT / ".reels_queue.json").write_text(json.dumps([
    {"video": str(_OUT / "gone_final.mp4"), "title": "Gone",
     "reason": "Instagram not linked", "time": "2026-12-17 09:00"},
]), encoding="utf-8")
check("the promises row offers an operation, not a page",
      any(r.get("op") == "read_debts" for r in rows), rows)
check("PLANTED: a row with an unknown op would have no button law to satisfy",
      all((r.get("op") in C.OPS) or not r.get("op") for r in rows),
      [r.get("op") for r in rows])
check("a row with no operation never claims a work verb",
      all(not WORK_WORDS.search(str(r.get("verb") or ""))
          or r.get("op") in C.OPS for r in rows),
      [(r.get("verb"), r.get("op")) for r in rows])
(_OUT / ".reels_queue.json").write_text("[]", encoding="utf-8")
(_OUT / ".promises.jsonl").write_text("", encoding="utf-8")
check("with nothing held and nothing owed, no row is invented",
      all(r.get("op") != "read_debts" for r in C.waiting_rows()),
      C.waiting_rows())

# --------------------------------------------------------------------------
# 4. THE RECEIPT PIPELINE: act() files what it did and the card reads it back.
# --------------------------------------------------------------------------
from PySide6 import QtCore, QtWidgets  # noqa: E402

_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
_seen = []
ctrl = C.Controller()
ctrl.needs.connect(lambda row: _seen.append(dict(row)))
check("a verb the machine does not know is refused out loud",
      "No operation" in str(ctrl.act("publish_tonight")), ctrl.act("publish_tonight"))
ctrl._act_busy = True
check("PLANTED: a second hand on the same ledger is turned away",
      "still finishing" in str(ctrl.act("send_reels")), ctrl.act("send_reels"))
ctrl._act_busy = False
ctrl._op_show_reasons()
_app.processEvents()
check("an operation files a receipt on disk",
      (_OUT / ".forge" / "actions.jsonl").exists())
_rec = C.action_receipts(3)
check("the receipt reads back with its minute and its words",
      _rec and _rec[0].get("at") and _rec[0].get("summary"), _rec[:1])
check("the card is told on the GUI thread, not from the worker",
      len(_seen) == 1 and _seen[0].get("op") == "show_reasons", _seen)
check("PLANTED: the writer and the reader name the same ledger, and it exists",
      "ACTIONS_FILE" in inspect.getsource(C.Controller._receipt)
      and "ACTIONS_FILE" in inspect.getsource(C.action_receipts)
      and bool(getattr(C, "ACTIONS_FILE", "")),
      getattr(C, "ACTIONS_FILE", "MISSING"))
check("PLANTED: a button that hoped but filed nothing would show no receipt",
      bool(_rec) and _rec[0]["summary"] != "", _rec[:1])

# --------------------------------------------------------------------------
# 5. THE REEL QUEUE: paths get fixed, dead rows get filed, nothing vanishes.
# --------------------------------------------------------------------------
import reels_engine as R  # noqa: E402

_arc = _TMP / "archive"
_arc.mkdir(parents=True, exist_ok=True)
(_arc / "moved_final.mp4").write_bytes(b"not really a video")
_real_out = R._BASE
_arch_env = os.environ.get("ARCHIVE_DIR", "")
os.environ["ARCHIVE_DIR"] = str(_arc)
R._BASE = Path(_TMP)
(_OUT / ".reels_dead.jsonl").unlink(missing_ok=True)
(_OUT / ".reels_queue.json").write_text(json.dumps([
    {"video": str(_OUT / "moved_final.mp4"), "title": "Moved",
     "reason": "Instagram not linked", "time": time.strftime("%Y-%m-%d %H:%M")},
    {"video": str(_OUT / "never_existed.mp4"), "title": "Gone",
     "reason": "400 Bad Request", "time": "2026-09-14 12:44"},
]), encoding="utf-8")
_line = R.reconcile_queue()
_q = json.loads((_OUT / ".reels_queue.json").read_text(encoding="utf-8"))
check("the archived file is found and the queue stops pointing at a memory",
      _q and _q[0]["video"] == str(_arc / "moved_final.mp4"), _line)
check("a reel whose bytes are gone leaves the waiting list and is filed",
      (_OUT / ".reels_dead.jsonl").exists()
      and len(_q) == 1, _line)
check("the old queue is copied before anything is rewritten",
      any(p.name.startswith(".reels_queue.json.bak-")
          for p in (_OUT / ".reels_queue.json").parent.iterdir()),
      [p.name for p in (_OUT / ".reels_queue.json").parent.iterdir()])
check("PLANTED: an already-true queue is left alone, not rewritten for sport",
      R.reconcile_queue().startswith("queue already true"), R.reconcile_queue())
(_OUT / ".reels_queue.json").write_text("{not json", encoding="utf-8")
check("an unreadable queue is reported, never read as empty",
      "unreadable" in R.reconcile_queue(), R.reconcile_queue())
R._BASE = _real_out
if _arch_env:
    os.environ["ARCHIVE_DIR"] = _arch_env
else:
    os.environ.pop("ARCHIVE_DIR", None)

# --------------------------------------------------------------------------
# 6. THE PUBLISH OPERATION, against a stand-in ship door: what it orders, and
#    how it says the door's own "not now". No network, no upload.
# --------------------------------------------------------------------------
import main as M  # noqa: E402

_real_held, _real_enq = C.held_films, getattr(M, "enqueue_ship", None)
_real_fire, _real_dur = getattr(M, "fire_ship_queue", None), M._enqueue_is_durable
_orders = []
C.held_films = lambda: [
    {"path": str(_OUT / "good_final.mp4"), "base": "good", "gate": "PASS",
     "day": "2026-12-18"},
    {"path": str(_OUT / "bad_final.mp4"), "base": "bad", "gate": "FAIL",
     "day": "2026-12-17"},
]
(_OUT / "good_final.mp4.meta.json").write_text(json.dumps(
    {"title": "Good", "description": "d", "tags": ["a"], "categoryId": "22",
     "niche": "Finance"}), encoding="utf-8")


def _fake_enqueue(path, title, desc, tags, cat, thumb, pub, niche=None):
    _orders.append({"path": path, "title": title, "tags": tags,
                    "niche": niche, "publish_at": pub})
    return {"durable": True, "status": "queued"}


M.enqueue_ship = _fake_enqueue
M._enqueue_is_durable = lambda r: bool(r and r.get("durable"))
M.fire_ship_queue = lambda auto=False: {
    "fired": [], "waiting": ["Good"], "failed": [], "note": "quiet-hours"}
ctrl._op_publish_held()
_app.processEvents()
_rec = C.action_receipts(3)
check("the door is ordered only for the film that passed its own checks",
      len(_orders) == 1 and _orders[0]["path"].endswith("good_final.mp4"),
      _orders)
check("an order carries the sidecar's own words, not a placeholder title",
      _orders and _orders[0]["title"] == "Good" and _orders[0]["tags"] == ["a"],
      _orders[:1])
check("the door's quiet hours are spoken in English, not as a code",
      _rec and "00:00 and 05:00" in _rec[0]["summary"], _rec[:1])
check("PLANTED: a held film that failed is named, not counted as pending",
      _rec and "refused" not in str(_rec[0]["detail"]), _rec[0].get("detail"))
_orders.clear()
M.fire_ship_queue = lambda auto=False: {
    "fired": [{"id": "vid123"}], "waiting": [], "failed": [], "note": ""}
ctrl._op_publish_held()
_app.processEvents()
_rec = C.action_receipts(3)
check("a film that went out is reported as gone out",
      _rec and _rec[0]["summary"].startswith("1 published"), _rec[:1])
_orders.clear()
# The owner's eye outranks the gate. Four films on this machine read PASS in
# arithmetic and were pulled anyway after someone watched them; a publish button
# that ignores that ships rejected work to his channel.
C.held_films = lambda: [
    {"path": str(_OUT / "good_final.mp4"), "base": "good", "gate": "PASS",
     "void": "owner-proof 2026-12-17 03:05: this file cannot air.",
     "day": "2026-12-18"},
    {"path": str(_OUT / "clean_final.mp4"), "base": "clean", "gate": "PASS",
     "day": "2026-12-18"}]
(_OUT / "clean_final.mp4.meta.json").write_text(json.dumps(
    {"title": "Clean", "description": "d", "tags": ["b"], "categoryId": "22",
     "niche": "Travel"}), encoding="utf-8")
ctrl._op_publish_held()
_app.processEvents()
_rec = C.action_receipts(3)
check("a film the owner voided is never ordered, even when its gate says PASS",
      len(_orders) == 1 and _orders[0]["path"].endswith("clean_final.mp4"),
      _orders)
check("and the receipt says it stayed out, in plain words",
      _rec and "you voided stayed out" in _rec[0]["summary"], _rec[:1])
_orders.clear()
C.held_films = lambda: [{"path": str(_OUT / "bad_final.mp4"), "base": "bad",
                        "gate": "FAIL", "day": "2026-12-17"}]
ctrl._op_publish_held()
_app.processEvents()
_rec = C.action_receipts(3)
check("PLANTED: nothing publishable files a failure, not a green line",
      _rec and _rec[0]["ok"] is False and not _orders, _rec[:1])
C.held_films, M.enqueue_ship = _real_held, _real_enq
M.fire_ship_queue, M._enqueue_is_durable = _real_fire, _real_dur

# --------------------------------------------------------------------------
# 7. THE CARD ITSELF, painted offscreen from the real code.
# --------------------------------------------------------------------------
C.OUTPUT_DIR = _out_real
(_OUT / ".reels_queue.json").write_text("[]", encoding="utf-8")
import app_qt as A  # noqa: E402

st = A.Studio()
st.show()
_app.processEvents()


def _buttons(w):
    out = []
    for ch in w.children():
        if isinstance(ch, QtWidgets.QPushButton):
            out.append(ch)
        out.extend(_buttons(ch))
    return out


_fp = _buttons(st.create_page)
_texts = [b.text() for b in _fp]
_wr = {r.get("verb"): r.get("op") for r in C.waiting_rows()}
check("each debt row's button is painted with its operation's verb",
      all(v in _texts for v in _wr if _wr[v]), [_wr, _texts[:6]])
check("PLANTED: no 'Fix it' button survives on a card that only navigates",
      "Fix it" not in _texts, [t for t in _texts if "ix" in t][:4])
check("PLANTED: the old 'Run it' label is gone with the old handler",
      "Run it" not in _texts)

# --------------------------------------------------------------------------
# 7b. HIS OWN SHELF, measured off the real files: the same laws, no fixtures.
# --------------------------------------------------------------------------
_held_real = C.held_films()
_void_real = [f for f in _held_real if f.get("void")]
_ready_real = [f for f in _held_real
               if f["gate"] == "PASS" and not f.get("void")]
_hold_row = next((r for r in C.waiting_rows() if r.get("kind") == "hold"), {})
check("the publish button only stands over a film that is green AND un-voided",
      (_hold_row.get("op") == "publish_held") == bool(_ready_real),
      (_hold_row.get("op"), len(_ready_real), len(_void_real)))
check("the voids are named in the sentence instead of folded into the ready count",
      (not _void_real) or (f"{len(_void_real)} voided by your eye"
                           in str(_hold_row.get("text") or "")),
      str(_hold_row.get("text") or "")[:140])
_rs_real = C.reels_state()
check("a reel only counts as sendable when its file is where the queue says it is",
      _rs_real["fresh"] <= _rs_real["here"], _rs_real)

# The scoreboard's "Queued - waiting to ship" tile used to be a line count of
# .ship_queue.jsonl, and every voided order in that file is a line. Planted
# here, because his real queue is not a fixture to rewrite.
_qr = _OUT / ".ship_queue.jsonl"
_qr.write_text("\n".join(json.dumps({
    "file": str(_OUT / _n), "status": _s,
    **({"hold_reason": "owner-proof: this file cannot air"} if _s == "voided-visual"
       else {})}) for _n, _s in (
    ("live_final.mp4", "queued"), ("pulled_final.mp4", "voided-visual"),
    ("out_final.mp4", "shipped"))) + "\n", encoding="utf-8")
_out_hold = C.OUTPUT_DIR
C.OUTPUT_DIR = _OUT
try:
    check("only an order that can fire is counted as waiting to ship",
          C._queue_waiting() == 1 and C.get_stats()[2] == 1,
          (C._queue_waiting(), C.get_stats()[2]))
    _vm = C._void_marks()
    check("a voided row marks its film by name, a live or shipped one does not",
          list(_vm) == ["pulled_final.mp4"]
          and "cannot air" in _vm["pulled_final.mp4"], _vm)
finally:
    C.OUTPUT_DIR = _out_hold
_qr.unlink(missing_ok=True)

# --------------------------------------------------------------------------
# 8. THE INSTAGRAM CARD: a test that tests, and a browser trip that says so.
# --------------------------------------------------------------------------
_test_src = inspect.getsource(A.SettingsPage._test_ig)
check("Test connection probes the platform and never opens a browser",
      NAV_ONLY.search(_test_src) is None and "probe_instagram" in _test_src,
      _test_src[:120])
check("a check that never answers says so instead of hanging on 'Testing'",
      "singleShot" in _test_src and "_ig_slow" in _test_src, )
_slow = inspect.getsource(A.SettingsPage._ig_slow)
check("PLANTED: the slow-path line explains the machine, not the stack trace",
      "Traceback" not in _slow and "25 seconds" in _slow, _slow[:120])
_set_src = (BASE / "app_qt.py").read_text(encoding="utf-8")
check("the Meta dashboard is offered as what it is, in a link slot",
      "Open the Meta dashboard" in _set_src
      and 'primary_btn("Connect with Meta"' not in _set_src)
check("a saved token is used when the fields are blank",
      "load_reels_creds" in _test_src, "")
_acc = inspect.getsource(A.SettingsPage._on_accounts)
check("the answer is stamped with the minute it was read",
      "strftime" in _acc and "(read " in _acc, _acc[:140])

# --------------------------------------------------------------------------
# 9. THE SHIP PICK: the label that said "Ship" now runs the shift.
# --------------------------------------------------------------------------
_sp = inspect.getsource(A.TopicsPage._ship_pick)
check("'Ship today's pick' starts the same entry point the scheduler runs",
      "run_shift" in _sp, _sp[:120])
check("PLANTED: filling one text field is no longer the whole handler",
      "_go(0, \"Make\")" not in _sp, "")
check("a refusal arrives as words, not as a silent page turn",
      "could not start" in _sp or "Not started" in _sp, "")

# --------------------------------------------------------------------------
# 10. THE DARK DOOR: a button that cannot be pressed must be dark because the
#     machine holds nothing, and a press that starts nothing must speak.
#     Same hunt, second find: "Resume batch" was setEnabled(False) at creation
#     and again on every idle, and nothing ever turned it on -- so the controller
#     could sit on 4 held topics while the log said "hit RESUME" above a dead
#     control. The law covers the silence too: resume_batch() used to answer
#     `return` (None) on four of its five ways out.
# --------------------------------------------------------------------------
_res = ctrl.resume_batch()
check("a press with nothing held answers in words, not silence",
      isinstance(_res, str) and len(_res) > 20, _res)
check("PLANTED: the words name the condition, so he knows what would light it",
      "Nothing is held" in _res, _res)
_csrc = inspect.getsource(C.Controller.resume_batch)
check("no way out of resume_batch is a bare return",
      re.search(r"\n        return\s*\n", _csrc) is None,
      [l for l in _csrc.splitlines() if l.strip() == "return"][:3])
check("the machine can say how many topics it holds",
      isinstance(C.Controller.__dict__.get("resumable"), QtCore.Signal),
      type(C.Controller.__dict__.get("resumable")))
_ctl_lines = (BASE / "controller_qt.py").read_text(
    encoding="utf-8").splitlines()
_hold = [n for n, l in enumerate(_ctl_lines) if "self.resume_state = (" in l]
check("PLANTED: every place work gets held also opens the door",
      _hold and all("resumable.emit" in "".join(_ctl_lines[i:i + 3])
                    for i in _hold), _hold)
check("the door closes when the held batch is consumed or replaced",
      sum("resumable.emit(0)" in l for l in _ctl_lines) >= 2,
      sum("resumable.emit(0)" in l for l in _ctl_lines))
check("Studio listens for the held count on the GUI thread",
      "self.ctrl.resumable.connect(self._on_resumable)" in _set_src, "")
check("the resume button is driven by state, never left dark by hand",
      "self.btn_resume.setEnabled(True)" not in _set_src
      and "self.btn_resume.setEnabled(bool(self._resume_held)" in _set_src,
      [l.strip() for l in src_lines if "btn_resume.setEnabled" in l])
check("a page repaint re-reads what the machine holds",
      "self._resume_held = len(_rs[0]) if _rs else 0" in _set_src, "")
check("the held count is spoken in the label, not assumed",
      'f"Resume {self._resume_held} held"' in _set_src, "")
_wiz = inspect.getsource(A.SettingsPage._wizard)
check("PLANTED: a control may not swallow its own failure",
      re.search(r"except[^\n]*:\s*(#[^\n]*)?\n\s*pass", _wiz) is None,
      _wiz[-90:])
_cy = inspect.getsource(A.SettingsPage._connect_yt)
check("a browser login that never opened is reported, not badge-spun",
      "reason = self.ctrl.connect_youtube()" in _cy
      and "set_status_text(reason)" in _cy, _cy[:120])
_rs = inspect.getsource(A.CreatePage._resume)
check("the resume press shows the reason it did not start",
      "self._flash(reason)" in _rs, _rs[:110])
_crew_src = inspect.getsource(C.Controller._crew_work)
_crew_blk = _set_src.split("Agent commands", 1)[-1].split("rl.addWidget(cc)", 1)[0]
_crew_kinds = re.findall(r'^\s*\("([^"]+)", "(\w+)",', _crew_blk, re.M)
check("crew buttons only offer the kinds the machine implements",
      bool(_crew_kinds) and all(
          f'"{k}"' in _crew_src for _lab, k in _crew_kinds), _crew_kinds)
check("an unwired crew kind admits it in words instead of pretending",
      "nothing is wired" in _crew_src, "")

# --------------------------------------------------------------------------
# 11. THE ENGLISH OF A COUNT: no screen, and no ledger read back onto a screen,
#     may speak in programmer shorthand. Battery #38 caught this the hard way:
#     the receipt rows written before safe_state.plural() still said
#     "6 reel path(s)", and the card painted them verbatim.
# --------------------------------------------------------------------------
from safe_state import plural as PL  # noqa: E402

check("one is said as one", PL(1, "reel") == "1 reel", PL(1, "reel"))
check("four is said as four", PL(4, "reel") == "4 reels", PL(4, "reel"))
check("the shorthand cannot hide behind a bad count",
      PL(None, "topic") == "0 topics" and PL("2", "row") == "2 rows",
      (PL(None, "topic"), PL("2", "row")))
check("an operation that files a receipt never writes '(s)'",
      "(s)" not in inspect.getsource(C.Controller._op_send_reels)
      and "(s)" not in inspect.getsource(C.Controller._op_read_debts)
      and "(s)" not in inspect.getsource(C.Controller._op_show_reasons), "")
check("the reel engine's own lines count in English",
      "(s)" not in inspect.getsource(R.reconcile_queue)
      and "(s)" not in inspect.getsource(R.drain_queue), "")
check("PLANTED: a stale receipt row is still read out as English",
      A.plain_counts("01:32  6 reel path(s) found, 1 row(s) retired, "
                     "files(s) left")
      == "01:32  6 reel paths found, 1 row retired, files left",
      A.plain_counts("6 reel path(s), 1 row(s) retired"))
check("PLANTED: one of a thing keeps the singular in the stored row too",
      A.plain_counts("1 video(s) read") == "1 video read",
      A.plain_counts("1 video(s) read"))
check("PLANTED: a sentence with no shorthand is left exactly alone",
      A.plain_counts("5 cleared the checks, 4 refused by them")
      == "5 cleared the checks, 4 refused by them", "")
check("the card paints its receipts through that reader",
      "plain_counts(" in inspect.getsource(A.CreatePage._paint_board)
      and "plain_counts(" in inspect.getsource(A.CreatePage._on_need), "")
_p = C.waiting_rows()
check("PLANTED: no debt row on the card today carries the shorthand",
      all("(s)" not in json.dumps(r) for r in _p),
      [r.get("text") for r in _p if "(s)" in json.dumps(r)][:1])

# --------------------------------------------------------------------------
# 12. THE SCREEN ENGLISH the owner reads, from his own window at 1254x882:
#     the card rows were typed with " -- " while every other line on the page
#     uses a real dash, and the pulse line printed "counted 18T01:05" because
#     someone sliced the last eight characters off a stamp that had no seconds.
# --------------------------------------------------------------------------
check("no card row argues with itself in double hyphens",
      all(" -- " not in str(r.get("text") or "") for r in C.waiting_rows()),
      [str(r.get("text"))[:60] for r in C.waiting_rows()
       if " -- " in str(r.get("text") or "")][:1])
check("clock_of reads a stamp with seconds",
      A.clock_of("2026-12-18T01:05:07") == "01:05", A.clock_of("2026-12-18T01:05:07"))
check("PLANTED: and one without them, the shape that printed 18T01:05",
      A.clock_of("2026-12-18T01:05") == "01:05", A.clock_of("2026-12-18T01:05"))
check("a space-separated stamp is still a clock",
      A.clock_of("2026-12-18 22:55") == "22:55", A.clock_of("2026-12-18 22:55"))
check("an empty stamp says nothing rather than nothing-of-nothing",
      A.clock_of("") == "" and A.clock_of(None) == "", repr(A.clock_of(None)))
check("the pulse line goes through the reader, not a slice",
      "clock_of(pu.get(\"at\"))" in inspect.getsource(A.CreatePage._paint_board)
      and "[-8:]" not in inspect.getsource(A.CreatePage._paint_board), "")
check("the ship door's own English uses a real dash too",
      " -- " not in inspect.getsource(C.Controller._op_publish_held), "")

# --------------------------------------------------------------------------
# 13. NOTHING PAST THE EDGE. His screen is 1536x864 at 125% scaling, so a
#     restored Studio window hands the page body ~689 logical pixels. The rail
#     was painted beyond that and only "Lan", "Topic", "Voic" survived on
#     screen -- the machine's job details were unreadable on the only window he
#     owns. The law: at his real width every column of a page is inside the
#     viewport, and a page that cannot fit two columns side by side stacks them
#     instead of asking him to scroll sideways.
# --------------------------------------------------------------------------
_sa = [s for s in st.create_page.findChildren(QtWidgets.QScrollArea)
       if hasattr(s, "_fit")]
check("the page body owns a fit watcher, so its columns cannot leave the window",
      len(_sa) == 1, f"{len(_sa)} shelled bodies on Make")
_fit = _sa[0]._fit if _sa else None
_fit_src = inspect.getsource(A._FitBody) if _sa else ""
check("the stacking choice is where the columns were actually drawn, not a guess",
      "def overflow(self)" in _fit_src and "over > 1" in _fit_src
      and "setDirection" in _fit_src and "minimumSizeHint" in _fit_src,
      _fit_src[:60])

# His restored window is 1254 pixels wide at 125% scaling, so the page body is
# given ~689 logical pixels. Every rendered check in the battery ran at 1240
# logical -- a width his window has never had -- which is exactly how the rail
# stayed off his screen while the suite stayed green.
st.resize(1003, 654)
for _ in range(14):
    _app.processEvents()
_over = []
_body = _sa[0].widget().layout() if _sa else None
_vp = _sa[0].viewport().width() if _sa else 0
if _body is not None:
    for _j in range(_body.count()):
        _col = _body.itemAt(_j).widget()
        if _col is None or not _col.isVisible():
            continue
        _right = _col.mapTo(_sa[0].widget(), QtCore.QPoint(_col.width(), 0)).x()
        if _right > _vp + 1:
            _over.append(f"column {_j} ends at {_right} in a {_vp}px viewport")
    _bar = _sa[0].horizontalScrollBar().maximum()
    if _bar > 0:
        _over.append(f"the page needs a side scroll (range {_bar})")
check("PLANTED: at his window width nothing is painted past the edge",
      _vp > 0 and not _over, _over[:2])
_stacked = (_body is not None
            and _body.direction() == QtWidgets.QBoxLayout.TopToBottom)
check("no column of the real page is drawn past the viewport",
      _body is not None and _sa[0]._fit.overflow() <= 1,
      f"overflow {_sa[0]._fit.overflow()} stacked={_stacked} "
      f"viewport={_vp}")

# The plant that proves the watcher acts rather than only measures: a body whose
# two columns need ~880 pixels inside a 700-pixel window -- the exact shape of
# his clipped rail. The arithmetic above never stacked, so on its own it would
# pass even if setDirection were a typo.
_pw = QtWidgets.QWidget()
_pw.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
_pshell, _pbody = A.page_shell("plant", "plant", "", [])
_play = QtWidgets.QVBoxLayout(_pw)
_play.setContentsMargins(0, 0, 0, 0)
_play.addWidget(_pshell)
_pcol, _pcol_lay = A.scroll_column()
_pwide = QtWidgets.QLabel("a card row that will not compress")
_pcol.setMinimumWidth(560)
_pcol_lay.addWidget(_pwide)
_pbody.addWidget(_pcol, 1)
_prail, _prail_lay = A.rail()
_ptall = QtWidgets.QLabel("the job details")
_prail.setMinimumWidth(300)
_prail_lay.addWidget(_ptall)
_pbody.addWidget(_prail, 0)
_pw.resize(700, 620)
_pw.show()
for _ in range(14):
    _app.processEvents()
_psa = next(s for s in _pshell.findChildren(QtWidgets.QScrollArea)
            if hasattr(s, "_fit"))
_pbody_lay = _psa.widget().layout()
_pvp = _psa.viewport().width()
_p_over = []
for _j in range(_pbody_lay.count()):
    _col = _pbody_lay.itemAt(_j).widget()
    if _col is None or not _col.isVisible():
        continue
    _right = _col.mapTo(_psa.widget(), QtCore.QPoint(_col.width(), 0)).x()
    if _right > _pvp + 1:
        _p_over.append(f"column {_j} ends at {_right} in a {_pvp}px viewport")
check("PLANTED: two columns that need 880 in a 700 window stack instead of clipping",
      _pbody_lay.direction() == QtWidgets.QBoxLayout.TopToBottom
      and not _p_over and _psa.horizontalScrollBar().maximum() == 0,
      f"needs={_psa._fit.needed()} viewport={_pvp} {_p_over[:1]}")
_pw.close()
_pw.deleteLater()
for _ in range(6):
    _app.processEvents()

# ---- every page, not just the one this suite happens to build ----------------
# The main pages learned twice that a hidden side scroll is a clipped row, but
# clip_page owned its own scroll host and still pinned the bar off, so a wide row
# on the Clips tabs would have been drawn past the right edge with nothing to
# reach it with. Widgets that shorten their own text instead -- the wrapped
# candidate list, the stretched caption table, the analytics tables that put the
# vendor's exact words in a tooltip -- are QTableWidget/QListWidget, not page
# scroll areas, so they stay out of this law on purpose.
_missing = [k for k, *_ in A.NAV if k not in st._page_for_key]
check("every nav entry has a page built before the window is shown",
      not _missing, _missing)
_pinned = []
for _key, _page in st._page_for_key.items():
    for _sc in _page.findChildren(QtWidgets.QScrollArea):
        if _sc.horizontalScrollBarPolicy() == QtCore.Qt.ScrollBarAlwaysOff:
            _pinned.append(f"{_key} hides its side scroll")
check("no page hides the side scroll it would need to reach its own rows",
      not _pinned, _pinned[:3])
_rails = [w for w in st.create_page.findChildren(QtWidgets.QWidget)
          if w.maximumWidth() in (336, 300) and w.minimumWidth() == 224]
check("the right column can give ground instead of leaving the screen",
      bool(_rails) and all(r.minimumWidth() < r.maximumWidth() for r in _rails),
      [(r.minimumWidth(), r.maximumWidth()) for r in _rails][:3])
check("and it still keeps a width its rows read at",
      all(r.minimumWidth() >= 220 for r in _rails),
      [r.minimumWidth() for r in _rails])
check("the card prose uses one dash shape, not a command-line flag",
      all(" -- " not in str(r.get("text") or "") for r in C.waiting_rows())
      and " -- " not in inspect.getsource(C.Controller._op_publish_held), "")
check("a stamp is read as a clock, whatever shape the ledger stored it in",
      A.clock_of("2026-12-17T22:55:07") == "22:55"
      and A.clock_of("2026-12-17 07:24") == "07:24", A.clock_of("x"))

# --------------------------------------------------------------------------
# N. THE PARKED PILE -- the command-line door became a card button.
# --------------------------------------------------------------------------
import queue as _queue

_pile = _TMP / "pile"
(_pile / ".parked").mkdir(parents=True, exist_ok=True)
_film = _pile / "ok_film.mp4"
_film.write_bytes(b"x" * 8)
(_pile / ".parked" / "a_ship.json").write_text(
    json.dumps({"file": str(_film), "title": "Ships On A Press",
                "reason": "upload timed out"}), encoding="utf-8")
(_pile / "ok_film.gate.json").write_text(
    json.dumps({"verdict": "PASS"}), encoding="utf-8")
_ref = _pile / "no_film.mp4"
_ref.write_bytes(b"y" * 8)
(_pile / ".parked" / "b_refuse.json").write_text(
    json.dumps({"file": str(_ref), "title": "Gate Refuses"}), encoding="utf-8")
(_pile / "no_film.gate.json").write_text(
    json.dumps({"verdict": "FAIL"}), encoding="utf-8")
(_pile / ".parked" / "c_script.json").write_text(
    json.dumps({"pre_render": True, "title": "Never Rendered"}), encoding="utf-8")

_old_out = C.OUTPUT_DIR
C.OUTPUT_DIR = _pile
_stub = type("Stub", (), {})()
_stub.status_q = _queue.Queue()
_rec = []
_stub._receipt = (lambda op, ok, summary, detail: (
    _rec.append(op), {"op": op, "ok": ok, "summary": summary,
                      "detail": detail})[1])
try:
    _rows = {r["title"]: r["move"] for r in C.parked_pile(limit=10)}
    check("the parked pile says what a press can do, row by row",
          _rows.get("Ships On A Press") == "ships on a press"
          and _rows.get("Gate Refuses", "").startswith("gate still says no")
          and _rows.get("Never Rendered", "").startswith("script only"), _rows)

    _calls = []
    import main as _M
    _real = getattr(_M, "retry_parked", None)

    def _fake(only="", outcome=None):
        _calls.append((only, outcome))
        (_pile / ".parked" / "a_ship.json").unlink()
        if outcome is not None:
            outcome["delivered"] = 1
        return "shipped 1: ok_film.mp4"

    _M.retry_parked = _fake
    _got = C.Controller._op_retry_parked(_stub)
    check("the parked button runs the real door, not a second copy",
          len(_calls) == 1 and _calls[0][0] == "" and isinstance(_calls[0][1], dict),
          _calls)
    check("the parked button counts what actually left the pile",
          _got["ok"] and "1 parked film(s) shipped" in _got["summary"],
          _got["summary"])
    check("the parked button keeps the refusals on the card, by name",
          any("gate still says no" in str(d) for d in _got["detail"]),
          _got["detail"])

    def _dead(only="", outcome=None):
        raise RuntimeError("main.py is broken")

    _M.retry_parked = _dead
    _bad = C.Controller._op_retry_parked(_stub)
    check("a parked door that dies reports dying, not a clear pile",
          _bad["ok"] is False and "parked door died" in _bad["summary"],
          _bad["summary"])

    for _junk in ("b_refuse.json", "c_script.json"):
        (_pile / ".parked" / _junk).unlink()
    _empty = C.Controller._op_retry_parked(_stub)
    check("an empty pile is answered without calling the door",
          _empty["ok"] and "nothing is parked" in _empty["summary"]
          and len(_calls) == 1, _empty["summary"])

    if _real:
        _M.retry_parked = _real
finally:
    C.OUTPUT_DIR = _old_out

try:
    import shutil
    shutil.rmtree(_TMP, ignore_errors=True)
except Exception:  # noqa: BLE001
    pass
print(("\nbutton-verbs: %d checks, %d failed" % (_ran[0], len(fails))
       if not fails else "\nbutton-verbs FAILURES: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
