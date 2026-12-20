"""JARVIS panel + STOP plumbing: signatures forward stop_event, server
stop registry works, panel state has every key the cockpit reads.
Offline, burns no quota. Run: python test_panel.py
"""
import inspect
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    # str() so a numeric detail (a count, a status code) reports the number
    # instead of killing the suite before it reaches the checks after it.
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:100])
    if not cond:
        fails.append(name)


import studio_agents
import company
import launcher

check("run_with_crew takes stop_event",
      "stop_event" in inspect.signature(studio_agents.run_with_crew).parameters)
check("start_workday takes stop_event",
      "stop_event" in inspect.signature(company.start_workday).parameters)

_ev = launcher._stop_event_for("job")
check("stop registry creates event", _ev is not None)
check("stop event starts clear", not _ev.is_set())
_ev.set()
check("stop event sets",
      launcher._STOPS.get("job") is not None
      and launcher._STOPS["job"].is_set())
launcher._stop_forget("job")
check("stop registry forgets", "job" not in launcher._STOPS)
_hit = launcher._stop_all()
check("stop-all empty when idle", _hit == [])

_st = launcher._panel_state()
for _k in ("tick", "status", "agents", "lock", "busy", "stoppable",
           "log", "talk"):
    check(f"panel state has {_k}", _k in _st)
# The two keys the cockpit reads every tick. `heartbeat_age_s` and `stale`
# join them whenever output/.run_lock.d exists -- which is the normal shape
# of a machine that is rendering, or of one that died mid-render -- so an
# exact key-set law here was a test that could only go green while the
# studio happened to be idle (measured 2026-11-03: red in the suite, green
# on the same code two minutes later with the lock dir reaped).
check("panel lock shape",
      {"held", "holder"} <= set(_st.get("lock", {}).keys()))
check("and the heartbeat keys only ever speak about a lock that is held",
      ("stale" not in _st.get("lock", {})) or _st["lock"]["held"] is True,
      str(_st.get("lock")))
check("panel page defines cockpit",
      "JARVIS Control" in launcher._JARVIS_PAGE
      and "/api/panel" in launcher._JARVIS_PAGE
      and "/stop" in launcher._JARVIS_PAGE)

# ok:null + age suite: pending renders WORKING (never FAILED), done
# carries started + age_s. Uses a scratch file, restores the real one.
import json as _jsP
import shutil as _shP
_pf = os.path.join(BASE, "output", ".phone_result.json")
_bak = _pf + ".testbak"
try:
    if os.path.exists(_pf):
        _shP.copy2(_pf, _bak)
    with open(_pf, "w", encoding="utf-8") as _f:
        _jsP.dump({"action": "suite-probe", "ok": None,
                   "detail": "running…",
                   "started": "2026-10-06T07:00:00",
                   "age_s": None, "time": "2026-10-06T07:00:00"}, _f)
    _h = launcher._last_result_html()
    check("pending renders working, not failed",
          "working" in _h.lower() and "FAILED" not in _h, _h[:80])
    check("pending wears amber, not green", "warn" in _h)
    with open(_pf, "w", encoding="utf-8") as _f:
        _jsP.dump({"action": "suite-probe", "ok": True, "detail": "done",
                   "started": "2026-10-06T07:00:00", "age_s": 61.5,
                   "time": "2026-10-06T07:01:02"}, _f)
    _h2 = launcher._last_result_html()
    check("done renders done", "done" in _h2.lower(), _h2[:80])
finally:
    try:
        if os.path.exists(_bak):
            _shP.move(_bak, _pf)
        elif os.path.exists(_pf):
            os.remove(_pf)
    except Exception:  # noqa: BLE001
        pass

# ---------------------------------------------------------------------------
# THE PANEL NEVER SPEAKS THE INTERPRETER'S VOCABULARY
# "_godseye" is the sentence-length status the phone shows when nothing else is
# open. Measured 2026-12-16: a directive file that exists but carries no topic --
# which is what an older copy leaves behind -- rendered "Job: [None] None
# (None)". That is not an empty field, it is Python's word for a missing value
# printed on the face of a product a buyer reads. A product says "no topic named
# yet". Sandboxed to a temp BASE; no real state file is touched.
# ---------------------------------------------------------------------------
import json as _jsG
import pathlib as _plG
import tempfile as _tpG

_real_base = launcher.BASE
_tmpG = _plG.Path(_tpG.mkdtemp(prefix="godseye_"))


def _god(directive=..., talk=..., rooms=...):
    launcher.BASE = _tmpG
    (_tmpG / "output").mkdir(exist_ok=True)
    _df = _tmpG / "output" / ".directive.json"
    if directive is ...:
        if _df.exists():
            _df.unlink()
    else:
        _df.write_text(__import__("json").dumps(directive), encoding="utf-8")
    # The two logs the panel quotes on every refresh. A record missing a field is
    # the normal shape of a machine that was interrupted, and the panel is what
    # he reads on his phone when it was.
    for _name, _val in ((".crew_talk.jsonl", talk), (".rooms.jsonl", rooms)):
        _fp = _tmpG / "output" / _name
        if _val is ...:
            if _fp.exists():
                _fp.unlink()
        else:
            _fp.write_text("\n".join(__import__("json").dumps(_r)
                                     for _r in _val) + "\n", encoding="utf-8")
    return launcher._godseye()


try:
    _pEmpty = _god({})
    check("an empty directive is not a job full of None",
          "None" not in _pEmpty, _pEmpty[:130])
    check("and the gap is said in human words",
          "no topic named yet" in _pEmpty, _pEmpty[:130])
    _pReal = _god({"niche": "Stories", "topic": "The Swing",
                   "date": "2026-12-16"})
    check("a real directive is read back whole",
          "The Swing" in _pReal and "[Stories]" in _pReal, _pReal[:130])
    _pNone = _god()
    check("no directive file at all says none issued",
          "Orders: none issued yet." in _pNone, _pNone[:130])
    check("and that line carries no None either", "None" not in _pNone,
          _pNone[:130])
    # PLANTED: the three other readers on the panel, each with the field the
    # code interpolates missing. Every one of these shipped a "None" on the
    # phone before this block existed.
    _pTalk = _god({"topic": "The Swing"},
                  talk=[{"body": "the hook landed"},
                        {"body": "two pages read"}],
                  rooms=[{"event": "one-pager filed"}, {"room": "clubhouse"}])
    check("PLANTED: a crew line with no speaker is called crew, not None",
          "None" not in _pTalk, _pTalk[:200])
    check("the unheard speaker still gets a name the reader knows",
          "Heard: crew: the hook landed" in _pTalk, _pTalk[:200])
    check("the pulse line names the last speaker the same way",
          "(crew: two pages read)" in _pTalk, _pTalk[:200])
    check("a room with no name says unnamed room",
          "unnamed room" in _pTalk, _pTalk[-220:][:130])
finally:
    launcher.BASE = _real_base
    _shP.rmtree(_tmpG, ignore_errors=True)

# ---------------------------------------------------------------------------
# THE PHONE OFFERS EVERY TYPE THE MACHINE CAN MAKE
# Measured 2026-12-16: `_JARVIS_PAGE` hand-typed eight <option>s while
# director.NICHES held seventeen. Nine lanes -- History, Sports, People,
# Animals, Facts, Culture, Auto, Travel, Psychology -- existed in the machine
# and could not be asked for from the app he sells. A menu copied from a list
# drifts; a menu read from it cannot.
# ---------------------------------------------------------------------------
import director as _dir
import types as _tyL

_real_dir = sys.modules.get("director")
_filled = launcher._fill(launcher._JARVIS_PAGE)
check("the phone's type menu names every lane the machine has",
      all(f"<option>{_n}</option>" in _filled for _n in _dir.NICHES),
      str([_n for _n in _dir.NICHES if f"<option>{_n}</option>" not in _filled]))
check("PLANTED: a lane the old page never carried is on the phone now",
      all(_n in _filled for _n in ("Animals", "History", "Culture")),
      "the eight-lane page failed this")
check("and the page carries a token, not a copied list",
      "%%LANE_OPTIONS%%" in launcher._JARVIS_PAGE
      and "<option>Finance</option><option>Business</option>"
      not in launcher._JARVIS_PAGE)
check("no raw token ever reaches the browser",
      "%%LANE_OPTIONS%%" not in _filled)
# The menu is built from NICHES, so a lane added to the machine appears here
# with no edit to the page.
sys.modules["director"] = _tyL.SimpleNamespace(NICHES=("Widget", "Gizmo"))
try:
    _pL = launcher._lane_options_html()
    check("PLANTED: the menu follows the lane source, not the page",
          _pL == "<option>Widget</option><option>Gizmo</option>", _pL[:80])
    sys.modules["director"] = _tyL.SimpleNamespace(
        NICHES=("Widget", "widget", "", "  ", "Gizmo"))
    _pD = launcher._lane_options_html()
    check("a lane typed twice or blank is not offered twice",
          _pD == "<option>Widget</option><option>Gizmo</option>", _pD[:80])
    sys.modules["director"] = None
    check("PLANTED: a dead lane source still fills the menu",
          len(launcher._lane_options_html().split("<option>")) - 1
          == len(_dir.NICHES), "the fallback mirror lost a lane")
    check("and the fallback keeps the wide lanes, not just the money eight",
          all(f"<option>{_n}</option>" in launcher._lane_options_html()
              for _n in ("Animals", "History", "Culture")))
    _pEsc = launcher._fill("<select>%%LANE_OPTIONS%%</select>")
    check("the token resolves through _fill too",
          "%%" not in _pEsc and "<option>Finance</option>" in _pEsc,
          _pEsc[:70])
finally:
    sys.modules["director"] = _real_dir

# ---------------------------------------------------------------------------
# A COCKPIT TAP ANSWERS ON THE COCKPIT, AND TYPED TEXT STAYS TEXT
# Measured 2026-12-16, two defects on the screen he uses most:
#  1. Every form on /jarvis posted to a handler that answered with the LEGACY
#     `_PAGE`. One tap, two designs -- the app changed clothes mid-task.
#  2. `%%STATUS%%`, `%%LOG%%` and the workday detail line were injected raw.
#     The status string carries what he typed ("Got it -- starting: <topic>"),
#     and the log carries it too, so typed markup ran inside a signed-in page
#     that holds the session cookie. On a product a buyer logs into, that is
#     not a cosmetic bug.
# No socket, no window: the handler object is built bare and the wire is a
# bytes buffer.
# ---------------------------------------------------------------------------
class _Wire:
    def __init__(self):
        self.body = b""

    def write(self, b):
        self.body += (b if isinstance(b, bytes) else str(b).encode("utf-8"))


def _H(referer="", path="/", log_text=None):
    h = object.__new__(launcher._Handler)
    h.headers = {"Referer": referer} if referer else {}
    h.path = path
    h.server = _tyL.SimpleNamespace(server_port=8787)
    h.wfile = _Wire()
    h.status = None
    h.hdrs = []
    h.send_response = lambda code, *a, **k: setattr(h, "status", code)
    h.send_header = lambda k, v: h.hdrs.append((k, str(v)))
    h.end_headers = lambda: None
    if log_text is not None:
        (_tmpP / "output").mkdir(parents=True, exist_ok=True)
        (_tmpP / "output" / ".app_launcher.log").write_text(
            log_text, encoding="utf-8")
    return h


_tmpP = _plG.Path(_tpG.mkdtemp(prefix="cockpit_"))
_real_base_p = launcher.BASE
launcher.BASE = _tmpP
try:
    _CK = "http://127.0.0.1:8787/jarvis"
    _h1 = _H(referer=_CK, path="/run")
    _h1._page("Run started in background.")
    _loc = dict(_h1.hdrs).get("Location", "")
    check("PLANTED: a tap made on the cockpit returns to the cockpit",
          _h1.status == 302 and _loc.startswith("/jarvis?note="),
          f"{_h1.status} {_loc}")
    check("and it carries the answer with it",
          "Run+started" in _loc or "Run%20started" in _loc, _loc)
    check("and it sends no second page down the wire", _h1.wfile.body == b"",
          str(len(_h1.wfile.body)))
    _h2 = _H(referer="", path="/")
    _h2._page("Ready.")
    check("a visit from anywhere else still gets the page it asked for",
          _h2.status == 200 and len(_h2.wfile.body) > 200, str(_h2.status))
    # 2. typed markup stays text
    _h3 = _H(referer="", path="/",
             log_text="11:00 order: <img src=x onerror=alert(document.cookie)>\n")
    _h3._page('Got it — starting: <script>steal()</script> — going.')
    _body = _h3.wfile.body.decode("utf-8", "replace")
    check("PLANTED: typed markup in the answer cannot become markup",
          "<script>steal()" not in _body and "&lt;script&gt;" in _body,
          _body[:80])
    check("PLANTED: typed markup in the log cannot become markup either",
          "onerror=alert" in _body and "<img src=x" not in _body,
          "the log path is unescaped")
    _h4 = _H(referer=_CK, path="/eye")
    _h4._eye("Watching: <b>bold</b>")
    check("the live view answers a cockpit tap on the cockpit too",
          _h4.status == 302 and "/jarvis?note=" in dict(_h4.hdrs).get(
              "Location", ""), str(_h4.status))
    _h5 = _H(referer="", path="/eye")
    _h5._eye("Watching: <b>bold</b>")
    check("and an opened page escapes what it shows",
          "<b>bold</b>" not in _h5.wfile.body.decode("utf-8", "replace"),
          "raw <b> reached the live view")
    # 3. the note on the cockpit itself
    _h6 = _H(referer="", path="/jarvis?note=Stopping.")
    launcher._serve_jarvis_page(_h6)
    _p6 = _h6.wfile.body.decode("utf-8", "replace")
    check("the cockpit shows the answer to the last tap",
          "Stopping." in _p6 and "actionnote" in _p6, _p6[-120:])
    _h7 = _H(referer="", path="/jarvis?note=%3Cimg%20src%3Dx%20onerror%3Dpwn%3E")
    launcher._serve_jarvis_page(_h7)
    _p7 = _h7.wfile.body.decode("utf-8", "replace")
    check("PLANTED: a note pushed through the URL is still text",
          "<img src=x onerror=pwn>" not in _p7
          and "&lt;img" in _p7, _p7[-120:])
    _h8 = _H(referer="", path="/jarvis")
    launcher._serve_jarvis_page(_h8)
    _p8 = _h8.wfile.body.decode("utf-8", "replace")
    check("with no tap there is no empty banner, and no token leaks",
          "actionnote" not in _p8 and "%%" not in _p8,
          [k for k in ("actionnote", "%%") if k in _p8])
    # 4. the wiring, so a later edit cannot quietly reopen the hole
    _src = (open(os.path.join(BASE, "launcher.py"), encoding="utf-8")
            .read())
    check("no page injects a status or a log unescaped",
          'replace("%%STATUS%%", status)' not in _src
          and 'replace("%%LOG%%", _log)' not in _src,
          "an unescaped injection came back")
finally:
    launcher.BASE = _real_base_p
    _shP.rmtree(_tmpP, ignore_errors=True)

# ---------------------------------------------------------------------------
# ONE ICON LANGUAGE, NO EMOJI ON THE SCREEN HE SELLS
# Measured 2026-12-16: the cockpit ran on ~20 emoji. The same "Vote" button
# rendered as a different picture on iOS than on Android, took whatever tint
# the OS liked, and made a paid product look like a spreadsheet with stickers.
# The repo already holds this law for the shelf he reads (test_front_door:
# "the shelf the owner reads has no emoji in it"); the phone now obeys it too,
# with the same line-icon system the rest of the product uses.
# ---------------------------------------------------------------------------
import re as _reI
import xml.etree.ElementTree as _etI

_PAGE_OUT = launcher._fill(launcher._JARVIS_PAGE.replace(
    "%%ACTION_NOTE%%", ""))
_EMOJI_RX = _reI.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF]")
check("PLANTED: no emoji survives on the phone control room",
      not _EMOJI_RX.findall(_PAGE_OUT),
      "".join(sorted(set(_EMOJI_RX.findall(_PAGE_OUT))))[:60])
# The law covers every screen the phone opens, not just the one that was
# edited today -- otherwise the next page written goes back to stickers.
_PHONE_PAGES = ("_JARVIS_PAGE", "_PAGE", "_EYE_PAGE", "_WORKDAY_PAGE",
                "_MAP_PAGE")
check("PLANTED: and no emoji on any phone surface",
      {nm: "".join(sorted(set(_EMOJI_RX.findall(
          launcher._fill(getattr(launcher, nm, "")))))
       ) for nm in _PHONE_PAGES if _EMOJI_RX.findall(
          launcher._fill(getattr(launcher, nm, "")))} == {},
      [nm for nm in _PHONE_PAGES
       if _EMOJI_RX.findall(launcher._fill(getattr(launcher, nm, "")))])
check("every icon any page asks for has a glyph behind it",
      all(launcher._icon(_n)
          for _n in _reI.findall(r"%%ICON:([a-z_]+)",
                                 "".join(getattr(launcher, _nm, "")
                                         for _nm in _PHONE_PAGES))),
      str(sorted({_n for _nm in _PHONE_PAGES
                  for _n in _reI.findall(
                      r"%%ICON:([a-z_]+)", getattr(launcher, _nm, ""))
                  if not launcher._icon(_n)})))
check("no token of any kind is left in the page he receives",
      "%%" not in _PAGE_OUT,
      str(sorted(set(_reI.findall(r"%%[A-Z_:]+%%", _PAGE_OUT)))[:6]))
_SVGS = _reI.findall(r"<svg.*?</svg>", _PAGE_OUT, _reI.S)
check("and the marks are real drawings, not empty stubs", len(_SVGS) >= 20,
      len(_SVGS))


def _wellformed(_frag):
    # A browser is unforgiving about markup inside an innerHTML string: one
    # unclosed tag and the whole live-status block renders as nothing.
    try:
        _etI.fromstring("<svg xmlns='http://www.w3.org/2000/svg' "
                        "xmlns:xlink='http://www.w3.org/1999/xlink'>"
                        + _frag + "</svg>")
        return True
    except Exception:  # noqa: BLE001
        return False


check("PLANTED: every server-side glyph is well-formed enough to draw",
      all(_wellformed(_s) for _s in _SVGS),
      next((_s for _s in _SVGS if not _wellformed(_s)), "")[:70])
_JS = _reI.search(r"<script>(.*?)</script>", _PAGE_OUT, _reI.S)
check("the page's own icon helper exists", bool(_JS)
      and "function ic(" in _JS.group(1))
_IFRAGS = _reI.findall(r"var IC_[A-Z]+='(.*?)';", _JS.group(1) if _JS else "")
check("PLANTED: a script-side glyph is well-formed too",
      len(_IFRAGS) == 3 and all(_wellformed(_g) for _g in _IFRAGS),
      f"{len(_IFRAGS)} glyphs, "
      + next((_g for _g in _IFRAGS if not _wellformed(_g)), "all parse")[:50])
check("and the type menu says what it does in plain words",
      "Let the machine choose the type" in _PAGE_OUT
      and "(rougher)" not in _PAGE_OUT)

print("FAILURES:", fails if fails else "none — panel law holds")
sys.exit(1 if fails else 0)
