"""Held-lane law (B3, owner order 2026-11-05): the machine stops offering the
seller-to-business lane, prints why, and can be told to serve it again by
editing one config word. Nothing is deleted, and the owner's own typed title
is never held.

Offline: no scout call, no network. Run: python test_lane_hold.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:110])
    if not cond:
        fails.append(name)


def planted(name, raiser):
    """Run a detector against a deliberately broken fixture.

    The check must report the plant; a detector that cannot go red on the bug
    it was written for is decoration, and its passing check proves nothing.
    """
    try:
        got = raiser()
    except Exception as e:  # noqa: BLE001
        check(name, False, f"the plant crashed the detector: {e}")
        return
    check(name, bool(got), "" if got else
          "the detector missed a failure it was written for")


import scout_engine
from scout_engine import lane_hold

# The five videos that never got a single viewer on their shipping day.
DEAD = ["AI Agency in 2026: $0 to $10k/Month Blueprint",
        "Ai Agency Blueprint",
        "Closing $5k Deals: The Gap Framework Part 2",
        "The Untold Side Of Closing $5k Deals: The Gap Framework",
        "Automation Solution For Machine Design"]
# The lanes the numbers say stay open: business (8 of 12 cleared the cliff),
# saas (3 of 4), and a shopper's "deals" — held by the word "closing", not by
# the word "deals", on purpose.
ALIVE = ["Small Business Ideas 2026 In India",
         "Build a Micro-SaaS in 14 Days",
         "Best Deals On Amazon Today",
         "Is Washing Windows A Good Side Hustle?",
         "How To Make Monetizable Faceless Youtube Videos",
         "The One-Product Store: $0 to 40 Orders A Day"]

for _t in DEAD:
    check("held: " + _t[:44], bool(lane_hold(_t)), lane_hold(_t)[:60])
for _t in ALIVE:
    check("still served: " + _t[:40], not lane_hold(_t), lane_hold(_t)[:60])

check("the reason carries the receipts",
      "shipping day" in lane_hold(DEAD[0]), lane_hold(DEAD[0])[:80])

# Reversible: the owner flips "hold" and the lane is back, no code change.
_orig = scout_engine._held_lanes
try:
    scout_engine._held_lanes = lambda: {"seller-to-business": {
        "hold": False, "words": ["agency"], "reason": "off"}}
    check("hold:false serves the lane again", not lane_hold(DEAD[0]))
    scout_engine._held_lanes = lambda: {}
    check("no config at all means no holds", not lane_hold(DEAD[0]))
    scout_engine._held_lanes = lambda: {"b": "not a dict"}
    check("broken config never holds a topic", not lane_hold(DEAD[0]))
    scout_engine._held_lanes = lambda: {"b": {"words": None}}
    check("a lane with no words holds nothing", not lane_hold("anything"))
finally:
    scout_engine._held_lanes = _orig

# Case: the shelf is matched case-insensitively, so AGENT-STYLE titles in any
# casing are seen.
check("case does not dodge the hold",
      bool(lane_hold("AI AGENCY BLUEPRINT 2026")))

# Wiring: a guard nobody calls is a comment. Both topic sources must reach it.
_se = open(os.path.join(BASE, "scout_engine.py"), encoding="utf-8").read()
_dir = open(os.path.join(BASE, "director.py"), encoding="utf-8").read()
_diet = open(os.path.join(BASE, "scout_diet.py"), encoding="utf-8").read()
check("the scout refuses held topics in its own shelf loop",
      "lane_hold(topic)" in _se)
check("the diet shelf is held at its source", "lane_hold" in _diet)
check("the director holds every shelf it reads",
      _dir.count("lane_hold") >= 3, f"{_dir.count('lane_hold')} call sites")
check("the lane is reversible by editing config, not code",
      "agency" in open(os.path.join(BASE, "config", "scout.json"),
                       encoding="utf-8").read())

# The owner's typed title is his: the muzzle lives on the shelves, and the
# one-typed-title law must not gain a topic veto.
#
# Measured 2026-12-16: this went red because the Ideas board's stocked-row
# counter started calling lane_hold() to report how many shelf rows survive
# the muzzle. That is the interface telling the truth about the picker, which
# is what the owner asked for; it is not a veto of anything he typed. A
# file-wide ban cannot tell those apart, so the law is aimed where it belongs:
# at the functions a typed title actually travels through.
import ast

UI_REPORT_ONLY = {"_pickable", "shelf_board", "today_plan", "machine_counts"}
UI_SHIP_PATH = {"generate", "_work", "_company_pre", "_company_post",
                "run_shift", "_ship", "_ship_pick", "_crew_work"}


def ui_holders(path):
    """The names of every function in a UI file that binds the muzzle.

    An alias counts: `from scout_engine import lane_hold as _held` hands the
    veto to that function even though the word never appears at the call, so
    the import is followed instead of the text.
    """
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for sub in ast.walk(node):
            hit = ((isinstance(sub, ast.alias) and sub.name == "lane_hold")
                   or (isinstance(sub, ast.Name) and sub.id == "lane_hold")
                   or (isinstance(sub, ast.Attribute)
                       and sub.attr == "lane_hold"))
            if hit:
                out.add(node.name)
    return out


_holders = set()
for _f in ("app_qt.py", "controller_qt.py"):
    _holders |= ui_holders(os.path.join(BASE, _f))

check("a typed title never reaches the muzzle",
      not (_holders & UI_SHIP_PATH),
      f"lane_hold inside {sorted(_holders & UI_SHIP_PATH)}")
check("and the interface only names it where it reports the shelf",
      not (_holders - UI_REPORT_ONLY),
      f"unexpected holders: {sorted(_holders - UI_REPORT_ONLY)}")

_VETOED_SAMPLE = "\n".join((
    "def generate(self, ui):",
    "    from scout_engine import lane_hold",
    "    if lane_hold(self.topic):",
    "        return False",
))


def _plant_typed_veto():
    import tempfile
    with tempfile.TemporaryDirectory() as _td:
        _fp = os.path.join(_td, "fake_ui.py")
        open(_fp, "w", encoding="utf-8").write(_VETOED_SAMPLE)
        return sorted(set(ui_holders(_fp)) & UI_SHIP_PATH)


planted("the typed-title lint sees a picker veto inside the ship path",
        _plant_typed_veto)

# ---------------------------------------------------------------------------
# THE SHELF MEMORY LAW (owner order 2026-12-16: "fix every part of the machine
# itself... it has to actually work and produce as intended").
#
# A guard that never expires is not a guard, it is a grave. Measured on the
# live machine the night this was written: the failure board had 33 lessons and
# buried 30 topic cores FOREVER (the expiry date was computed and never
# compared), and the served log buried 9 more for a week each — every one of
# them a directive that produced no video, five of them HOLDs. Against a diet
# shelf of ten rows, the machine had dug its own shelf empty and then printed
# "every pick held". These checks are the fence around that hole.
# ---------------------------------------------------------------------------
import tempfile

import director
from content_gen import topic_core
from director import failure_cores

import datetime as _dtT

_TD = _dtT.date.today()


def _lesson(topic, days_ago, cause=None):
    _txt = f"pipeline failed on '{topic}'"
    if cause is not None:
        _txt += f" :: {cause}"
    return {"lesson": _txt,
            "time": (_TD - _dtT.timedelta(days=days_ago)).isoformat()}


# 1. A machine failure costs the topic the day it failed, not the week.
_fresh = failure_cores([_lesson("Is Gold Prospecting a Good Side Hustle?", 0,
                                "script-door::teeth")])
check("a failure the machine caused buries its topic today",
      topic_core("Is Gold Prospecting a Good Side Hustle?") in _fresh,
      str(sorted(_fresh))[:70])
check("planted: the same machine failure has expired tomorrow",
      topic_core("Is Gold Prospecting a Good Side Hustle?")
      not in failure_cores([_lesson("Is Gold Prospecting a Good Side Hustle?",
                                    2, "script-door::teeth")]),
      "a two-day-old crash must not out-veto the shelf")

# 2. A subject the research cannot evidence is the subject's fault, and it
# stays out for the full week.
check("planted: a subject with nothing to cite stays buried a week",
      topic_core("Make Money With AI")
      in failure_cores([_lesson("Make Money With AI", 6,
                                "evidence-drought")]),
      "6 days of drought must still be a ban")
check("a drought that old is over: the subject gets its turn again",
      topic_core("Make Money With AI")
      not in failure_cores([_lesson("Make Money With AI", 8,
                                    "evidence-drought")]))

# 3. The lessons the OLD code filed carried no cause at all. An unexplained
# failure is the machine's, never the subject's.
check("a cause-less lesson from the old code is not evidence about a subject",
      topic_core("Abandoned Storage Units Auctions")
      not in failure_cores([_lesson("Abandoned Storage Units Auctions", 3)]),
      "legacy shape, 3 days old -> free")

# 4. Garbage on the board must not ban the world, and must not raise.
check("a malformed lesson bans nothing",
      failure_cores([{"lesson": "pipeline failed on"}, {"lesson": None},
                     {}, {"time": "not-a-date",
                          "lesson": "pipeline failed on 'X' :: teeth"}])
      == set())

# 5. The served log knows the difference between being pointed at a topic and
# actually delivering it. Run against a temp log, never the production one.
_tmp = tempfile.mkdtemp(prefix="jojolane")
os.makedirs(os.path.join(_tmp, "output"))
_real_file = director.__file__
_real_state = os.environ.get("JOJO_STATE_DIR")
director.__file__ = os.path.join(_tmp, "director.py")
# The rows are planted where the clock says it lives -- `director._served_path()`
# -- and not at a path this file guesses. Measured 2026-12-16: this block pinned
# `output/.served.jsonl` beside the patched `__file__`, passed standalone, and
# went red under the battery, because run_tests.py hands every suite its own
# JOJO_STATE_DIR and the pointer now wins. A test that hardcodes one of two
# resolution orders is a test of the resolution order it lost.
os.environ["JOJO_STATE_DIR"] = _tmp
try:
    def _clock():
        _p = director._served_path()
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        return _p

    def _write_served(_rows):
        with open(_clock(), "w", encoding="utf-8") as _f:
            for _r in _rows:
                _f.write(__import__("json").dumps(_r) + "\n")

    _T = "Lawn Mowing Business Ideas"
    _C = topic_core(_T)

    def _d(_days_ago, _delivered=None):
        _r = {"core": _C, "topic": _T,
              "date": (_TD - _dtT.timedelta(days=_days_ago)).isoformat()}
        if _delivered is not None:
            _r["delivered"] = _delivered
        return _r

    _write_served([dict(_d(0), run="an-earlier-shift")])
    check("PLANTED: another shift's dead directive does not bury the subject",
          not director.served_recently(_T, 7),
          "shift 14 starved on exactly this rule: 9 rows, 9 same-day issues")
    _write_served([dict(_d(0), run=director.RUN_ID)])
    check("a topic this run already pointed at is not pointed at twice",
          director.served_recently(_T, 7),
          "the anti-spin the clock was written for still holds, per run")
    _write_served([dict(_d(0), run="shift-a"), dict(_d(0), run="shift-b")])
    check("the day may try a subject twice, never a third time",
          director.served_recently(_T, 7),
          "retry without a bound is the same topic three dates running")
    _write_served([_d(1)])
    check("planted: an issue that produced no video is not a week of exile",
          not director.served_recently(_T, 7),
          "yesterday's dead directive must free the subject today")
    _write_served([_d(3, True)])
    check("a video that actually shipped holds the variety window",
          director.served_recently(_T, 7))
    _write_served([_d(30, True)])
    check("thirty days ago is not a repeat",
          not director.served_recently(_T, 7))
    # The writers themselves: what goes into the log decides everything above.
    _write_served([])
    director.mark_served(_T)
    director.mark_delivered("Lawn Mowing Business Ideas Extra")
    _rows = [__import__("json").loads(l) for l in
             open(_clock(), encoding="utf-8") if l.strip()]
    check("a directive is filed as issued, not delivered",
          _rows and _rows[0].get("delivered") is False, str(_rows[:1])[:70])
    check("only the delivery lane can open the week-long window",
          len(_rows) == 2 and _rows[1].get("delivered") is True,
          str(_rows[1:])[:70])
    check("and every row carries the run that filed it",
          _rows[0].get("run") == director.RUN_ID
          and _rows[1].get("run") == director.RUN_ID,
          str([r.get("run") for r in _rows])[:70])

    # 5c. A pick the DOOR refused is spent on this shift and on nothing else.
    # Measured 2026-12-16 11:14: SHIP_ATTEMPTS is three, and the shift held
    # three times on one topic, because "a HOLD is not a service" (the law that
    # stops a dead directive burying a subject for a week) also meant a HOLD
    # wrote nothing at all -- so the chooser handed back the identical row on
    # every attempt and the log reported three refusals of a shelf that had been
    # asked once. The hold row is the fix: invisible to the day's retry budget,
    # fatal to the run that wrote it.
    _write_served([])
    director.mark_served(_T, hold=True)
    _sh11 = director.served_state(_T, 7)
    check("planted: a pick this shift held is not offered to it again",
          _sh11.get("holds_this_run") == 1
          and director.served_recently(_T, 7), str(_sh11)[:90])
    check("and a hold that made no video costs the DAY nothing",
          _sh11.get("issues_today", 0) == 0,
          "the shelf-eating bug the retry cap exists to stop: " + str(_sh11)[:90])
    _hrows = [__import__("json").loads(l) for l in
              open(_clock(), encoding="utf-8") if l.strip()]
    check("a hold is filed as neither a service nor a delivery",
          len(_hrows) == 1 and _hrows[0].get("hold") is True
          and _hrows[0].get("delivered") is False, str(_hrows)[:90])
    _write_served([dict(_d(0), run="an-earlier-shift", hold=True)])
    check("the shift that held a topic does not bury it for the next one",
          not director.served_recently(_T, 7),
          "tomorrow's shelf needs this row back")

    # 5d. THE PICKER PICKS WHAT CAN LEAVE THE SHELF. Measured on the live
    # stories shelf the same hour: the row in front was "Garrett Reisman's
    # scary story about seafloor" (one gnews article, no verified video), and
    # behind it sat "Most horrifying TRUE story" with six articles and a
    # verified 287,601-view upload. First-fit handed the shift the first row,
    # the door refused it, and the shift spent itself re-asking. The two fixtures
    # below are those two rows, with the same evidence shapes, in the same order.
    _P_STRONG = {"topic": "Planted Beta Subject", "score": 22, "supply": 8000,
                 "demand": {"source": "mixed", "views_top": 400000,
                            "fresh": True, "cohort": "demand-led",
                            "renderable": True, "why": "planted: 400,000 views",
                            "saturation": {"distinct_authors": 2,
                                           "verified_big": 1,
                                           "views_top": 400000},
                            "rss": {"reddit": 0, "gnews": 4}}}
    _P_THIN = {"topic": "Planted Alpha Subject", "score": 25, "supply": 8000,
               "demand": {"source": "rss", "views_top": 0, "fresh": False,
                          "cohort": "demand-led", "renderable": True,
                          "why": "planted: no video overlap; rss r:0/g:1",
                          "saturation": {"distinct_authors": 0,
                                         "verified_big": 0, "views_top": 0},
                          "rss": {"reddit": 0, "gnews": 1}}}
    _shelf_real = director.diet_shelf
    _rows11 = [_P_THIN, _P_STRONG]
    director.diet_shelf = lambda _n, force=False: list(_rows11)
    import contextlib as _ctx11
    import io as _io11
    try:
        _write_served([])
        with _ctx11.redirect_stdout(_io11.StringIO()):
            _pk11 = director.diet_pick("stories")[0]
        check("planted: the row that can clear the door is picked first",
              _pk11 == "Planted Beta Subject", repr(_pk11)[:90])
        director.mark_served("Planted Beta Subject", hold=True)
        with _ctx11.redirect_stdout(_io11.StringIO()):
            _pk12 = director.diet_pick("stories")[0]
        check("and after a hold the shift's next attempt is a DIFFERENT topic",
              _pk12 == "Planted Alpha Subject", repr(_pk12)[:90])
        _rows11 = [dict(_P_THIN)]
        director.mark_served("Planted Alpha Subject", hold=True)
        with _ctx11.redirect_stdout(_io11.StringIO()):
            _pk13 = director.diet_pick("stories")
        check("a shelf with nothing left says so instead of naming a row",
              _pk13[0] in ("", None), repr(_pk13[:1])[:90])
        check("the door constant and the picker read ONE number",
              director.QUORUM_SOURCES == 3
              and ">= QUORUM_SOURCES" in _dir
              and "int(_e.get(\"depth\", 0) or 0) >= QUORUM_SOURCES" in _dir,
              "two copies of 3 is how a door drifts")
    finally:
        director.diet_shelf = _shelf_real


    # Measured 2026-12-16: output/.served.jsonl carried 79 rows for one invented
    # fixture core, every one delivered:true, filed by suites that IMPORT
    # director instead of copying it. served_recently then buried a real topic
    # for a week on the strength of fiction, and the shelf came up exhausted.
    _sbx = tempfile.mkdtemp(prefix="jojostate")
    _env0 = os.environ.get("JOJO_STATE_DIR")
    os.environ["JOJO_STATE_DIR"] = _sbx
    try:
        director.mark_served("Kitchen Flipping Business Ideas")
        _at = director._served_path()
        check("the variety clock lives where JOJO_STATE_DIR points",
              _at == os.path.join(_sbx, ".served.jsonl")
              and os.path.isfile(_at), _at)
        _fb = os.path.join(_tmp, "output", ".served.jsonl")
        _fbtxt = open(_fb, encoding="utf-8").read() if os.path.exists(_fb) \
            else ""
        check("and a sandboxed write files nothing beside the module",
              "Kitchen Flipping" not in _fbtxt,
              "no fallback log written at all" if not _fbtxt else _fb)
        check("the read side asks the same directory it writes",
              director.served_recently("Kitchen Flipping Business Ideas", 7),
              "a clock that reads one folder and writes another is no clock")
        os.environ.pop("JOJO_STATE_DIR", None)
        check("with no pointer at all the clock falls back to output/",
              director._served_path() == os.path.join(
                  _tmp, "output", ".served.jsonl"), director._served_path())
    finally:
        if _env0 is None:
            os.environ.pop("JOJO_STATE_DIR", None)
        else:
            os.environ["JOJO_STATE_DIR"] = _env0
        import shutil as _shS
        _shS.rmtree(_sbx, ignore_errors=True)
finally:
    director.__file__ = _real_file
    if _real_state is None:
        os.environ.pop("JOJO_STATE_DIR", None)
    else:
        os.environ["JOJO_STATE_DIR"] = _real_state

# 6. The diet shelf is evidence, and the quorum reads it as evidence. Measured
# the night this was written: the fallback lane set no evidence dict at all, so
# fresh_quorum answered "sources" for a shelf that had measured 14 authors on
# the topic, and the night ended with three HOLDs and no media.
from scout_diet import demand_depth

_STALE_OCT = {"topic": "Is Gold Prospecting a Good Side Hustle?",
              "supply": 7840,
              "demand": {"source": "rss", "views_top": 0, "fresh": False,
                         "saturation": {"distinct_authors": 0,
                                        "verified_big": 0, "views_top": 0},
                         "rss": {"reddit": 1, "gnews": 0},
                         "cohort": "demand-led", "renderable": True}}
_LIVE = {"topic": "DO THIS To Make Money Online", "supply": 5100,
         "demand": {"source": "invidious", "views_top": 3_360_000,
                    "fresh": True,
                    "saturation": {"distinct_authors": 14, "verified_big": 3,
                                   "views_top": 3_360_000},
                    "rss": {"reddit": 2, "gnews": 1},
                    "cohort": "demand-led", "renderable": True}}
check("planted: a live shelf row clears the three-source quorum",
      demand_depth(_LIVE) >= 3, f"depth {demand_depth(_LIVE)}")
check("a row measured while the sources were dark cannot clear it",
      demand_depth(_STALE_OCT) < 3, f"depth {demand_depth(_STALE_OCT)}")
check("an empty row is zero, never a crash", demand_depth({}) == 0)

# 6b. THE COUNT WAS THE LOCK, NOT THE DOOR. Measured 2026-12-16 on the live
# stories shelf: "Most horrifying TRUE story" came back depth 2 and the shift
# HELD on `sources`, and the row itself reads `rss r:0/g:6` -- six gnews
# articles about the claim plus a verified 287,601-view upload. "Any hit is one
# point" collapsed six corroborations into one, while a topic merely CROWDED
# with three authors and no article at all scored 3 and walked through. The door
# asks whether demand is corroborated, so the count now counts sources. The
# three rows below are the real shelf rows, field for field.
_STORY6 = {"topic": "Most horrifying TRUE story", "supply": 8000,
           "demand": {"source": "mixed", "views_top": 287601, "fresh": True,
                      "saturation": {"distinct_authors": 1, "verified_big": 1,
                                     "views_top": 287601},
                      "rss": {"reddit": 0, "gnews": 6},
                      "cohort": "demand-led", "renderable": True}}
_REISMAN = {"topic": "Garrett Reisman's scary story about seafloor",
            "supply": 8000,
            "demand": {"source": "rss", "views_top": 0, "fresh": False,
                       "saturation": {"distinct_authors": 0, "verified_big": 0,
                                      "views_top": 0},
                       "rss": {"reddit": 0, "gnews": 1},
                       "cohort": "demand-led", "renderable": True}}
_CROWDED = {"topic": "Somebody Else's Crowded Headline", "supply": 8000,
            "demand": {"source": "rss", "views_top": 0, "fresh": False,
                       "saturation": {"distinct_authors": 3, "verified_big": 0,
                                      "views_top": 0},
                       "rss": {"reddit": 0, "gnews": 0},
                       "cohort": "demand-led", "renderable": True}}
check("PLANTED: the shelf row that held the whole night clears the door now",
      demand_depth(_STORY6) >= 3, f"depth {demand_depth(_STORY6)}")
check("a crowded topic with no demand evidence no longer buys its way in",
      demand_depth(_CROWDED) < 3,
      f"depth {demand_depth(_CROWDED)} -- three authors, nothing reported")
check("one article with no proof behind it is still not a quorum",
      demand_depth(_REISMAN) == 1, f"depth {demand_depth(_REISMAN)}")
check("and a firehose cannot buy the door: hits cap at three per feed",
      demand_depth({"demand": {"views_top": 0,
                               "saturation": {"distinct_authors": 0,
                                              "verified_big": 0,
                                              "views_top": 0},
                               "rss": {"reddit": 9, "gnews": 9}}}) == 6,
      "eighteen raw hits would be nineteen points uncapped: that is a spam feed")
check("the door itself is unchanged at three",
      director.QUORUM_SOURCES == 3, str(director.QUORUM_SOURCES))

# 7. Wiring: the shelf is re-cut, and its numbers reach the quorum. A rule that
# lives in a helper nobody calls is a comment (see the lane law above).
check("the director re-cuts a stale diet shelf",
      "diet_shelf(" in _dir, f"{_dir.count('diet_shelf(')} site(s)")
check("planted: a diet pick carries its measured depth to the quorum",
      '_ev = {"depth": _dd(_row)' in _dir and _dir.count("_qev)") >= 2
      and "        _qev = {}\n" in _dir,
      "the pick lane must set evidence and hand it to fresh_quorum")
check("the pick lane does not guess whether it has evidence",
      '"_qev" in dir()' not in _dir,
      "a name-lookup guard hides the one bug it was written for")
check("the pick lane reads the failure board through the expiring rule",
      "_failed = failure_cores(" in _dir,
      "decide() must consult failure_cores, not its own window")

_sa = open(os.path.join(BASE, "studio_agents.py"), encoding="utf-8").read()
check("a HOLD is not filed as a served topic",
      '!= "HOLD"' in _dir.split("def issue")[1][:1400], "issue() gate")
check("delivery is recorded only where the ledger can name the video",
      "mark_delivered as _mkD" in _sa and "_mkD(topic, _vidD)" in _sa
      and "if _vidD:" in _sa and "is not in the upload ledger" in _sa,
      "importing the helper is not calling it, and a vote is not airtime")
check("the failure lesson records its cause",
      "_failure_cause()" in _sa and ":: {_cause}" in _sa)

# 8b. A cause that is on disk has to reach the table. Measured 2026-12-17, ship
# attempt 2: the render died on a dark cut, the park paper wrote the whole reason,
# and the crew still logged "Render failed (no cause recorded)" -- nothing put the
# record's path into the ship state a stage death leaves behind, and the cause
# reader had no branch for a death parked under a script-park status.
import json as _jC  # noqa: E402
import tempfile as _tfC  # noqa: E402
import main as _mC  # noqa: E402
import studio_agents as _saC  # noqa: E402

_dirC = _tfC.mkdtemp(prefix="cause_")
_ppC = os.path.join(_dirC, "park.json")
with open(_ppC, "w", encoding="utf-8") as _fC:
    _jC.dump({"pre_render": True, "failed": ["render_death"],
              "error": "pre-render PARK (stage death: render): Cut 0: technical "
                       "QA refused the reviewed take: {'issues': ['too-dark']}"},
             _fC)
_prevC = dict(_mC.LAST_SHIP)
_mC.LAST_SHIP.update({"status": "parked_script", "park": _ppC, "video_id": ""})
try:
    _cz = _saC._failure_cause()
finally:
    _mC.LAST_SHIP.clear()
    _mC.LAST_SHIP.update(_prevC)
    import shutil as _shC
    _shC.rmtree(_dirC, ignore_errors=True)
check("PLANTED: a stage death names the stage that died",
      "stage-death::render" in _cz, _cz[:130])
check("and repeats the words the record holds", "too-dark" in _cz, _cz[:130])
check("a render death is never filed as a script door",
      "script-door" not in _cz, _cz[:130])
_mainC = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
check("the death path hands its park paper to the ship state",
      "status=_park_status(True), park=_pp" in _mainC,
      "a record nobody can find is not a record")

# 9. THE PICK THAT ONLY SHOUTS. Measured 2026-12-16 01:40 on the live shift:
# three picks, three HOLDs, no media -- and the only failed quorum check was
# "muzzle", on 'The EASIEST WAY to make MONEY on YouTube!'. The claim was
# researchable and the diet shelf was fresh; three capital letters killed the
# night. Lower-casing them answers the tooth instead of arguing with it, so the
# pick lane is allowed to do exactly that, once, and only past the same gate.
from content_gen import deshout as _desh9, title_taste as _tt9  # noqa: E402

_SHOUT9 = "The EASIEST WAY to make MONEY on YouTube!"
check("planted: the pick that held the night really is refused for shouting",
      not _tt9(_SHOUT9)[0] and "shouting" in " ".join(_tt9(_SHOUT9)[1]),
      str(_tt9(_SHOUT9)))
check("turning the volume down keeps every word of the claim",
      " ".join(_desh9(_SHOUT9).lower().split())
      == " ".join(_SHOUT9.lower().split()), _desh9(_SHOUT9))
check("and the repaired pick passes the same tooth that refused it",
      director.deshouted_pick(_SHOUT9) != _SHOUT9
      and _tt9(director.deshouted_pick(_SHOUT9))[0],
      repr(director.deshouted_pick(_SHOUT9)))
check("brands and acronyms keep their spelling when the shouting stops",
      _desh9("Make MONEY with SEO and AI on YOUTUBE")
      == "Make money with SEO and AI on YouTube",
      _desh9("Make MONEY with SEO and AI on YOUTUBE"))
_INSTANT9 = "Guaranteed No Work Method To Earn"
check("PLANTED: a refusal that re-casing cannot fix is still a refusal",
      director.deshouted_pick(_INSTANT9) == _INSTANT9,
      repr(director.deshouted_pick(_INSTANT9)) + " " + str(_tt9(_INSTANT9)[1]))
# The half-repair this law must refuse: a title that shouts AND makes an
# unbacked claim. Lower-casing "MONEY" does not pay for "guaranteed", so the
# pick comes back exactly as it arrived -- a repair that only hides one defect
# while claiming the gate passed is how a machine learns to rewrite evidence.
_BOTH9 = "Guaranteed MONEY Methods To Earn"
check("PLANTED: a repair that does not clear the gate is not adopted",
      _tt9(_BOTH9)[0] is False and _desh9(_BOTH9) != _BOTH9
      and director.deshouted_pick(_BOTH9) == _BOTH9,
      f"deshot={_desh9(_BOTH9)!r} taste={_tt9(_BOTH9)[1]}")
check("a pick that already passes the tooth is not touched",
      director.deshouted_pick("How to earn with three free tools")
      == "How to earn with three free tools", "")
check("the director repairs a shape-only quorum and asks the same tooth again",
      "deshouted_pick(_topic)" in _dir
      and 'set(_missing) <= {"muzzle", "quoromed"}' in _dir
      and "fresh_quorum(_topic, _niche, _study" in _dir,
      "the repair must run in the pick lane, not beside it")

# ---------------------------------------------------------------------------
# 10. THE SHELF MUST GO RESEARCH WHEN IT IS OUT OF ROWS.
#
# Measured 2026-12-16 03:06, shift 13: three attempts, three "HOLD — shelf
# exhausted: ... needs fresh research, not a rerun", and one line the owner
# cannot read: `DIRECTIVE ISSUED: [Finance]` with NO topic. The diet snapshot on
# disk was 5.5h old (inside DIET_MAX_AGE_H, so nothing re-cut it) and shift 12
# had already issued eight of its nine rows that same day, so the variety clock
# held every row the machine could see. The machine named the cure -- fresh
# research -- and then did none. These checks are that loop: spent rows must
# trigger ONE forced re-cut, and an empty pick must never be announced as an
# issued directive.
# ---------------------------------------------------------------------------
import io
import contextlib

_row = lambda _t, _co="demand-led": {"topic": _t, "supply": 4200,  # noqa: E731
                                     "demand": {"cohort": _co,
                                                "why": "2 fresh authors",
                                                "fresh": True}}
_OLD_SHELF = director.diet_shelf
_CALLS10 = []
_ST10 = tempfile.mkdtemp(prefix="jojoshelf10")
_ENV10 = os.environ.get("JOJO_STATE_DIR")
_d10 = director.DIRECTIVE_JSON
_t10 = director.DIRECTIVE_TXT
_l10 = director.DIRECTOR_LOG
director.DIRECTIVE_JSON = __import__("pathlib").Path(
    _ST10, ".directive.json")
director.DIRECTIVE_TXT = __import__("pathlib").Path(_ST10, ".directive.txt")
director.DIRECTOR_LOG = __import__("pathlib").Path(_ST10, ".director.log")
_SPENT = [_row("Chicken Coop Income Per Month"),
          _row("Gutter Cleaning Route Pricing")]
_RECUT = [_row("Vending Machine Route Math"),
          _row("Pressure Washing Van Budget", "contrarian")]
try:
    os.environ["JOJO_STATE_DIR"] = _ST10

    def _shelf10(_niche, force=False):
        _CALLS10.append(bool(force))
        return _RECUT if force else _SPENT

    # Plant the clock so the first shelf is genuinely spent: both rows were
    # issued today. Nothing else on the row list is held.
    with open(os.path.join(_ST10, ".served.jsonl"), "w", encoding="utf-8") as _f:
        for _r in _SPENT:
            _f.write(__import__("json").dumps(
                {"core": topic_core(_r["topic"]), "topic": _r["topic"],
                 "date": _TD.isoformat(), "run": director.RUN_ID,
                 "delivered": False}) + "\n")
    director.diet_shelf = _shelf10
    _pick10 = director.diet_pick("finance")
    check("planted: a spent shelf re-cuts itself instead of holding the night",
          _pick10[0] == "Vending Machine Route Math", str(_pick10)[:90])
    check("and the re-cut is FORCED, not left to the age test",
          _CALLS10 == [False, True], str(_CALLS10))
    check("the pick carries the row's own evidence to the quorum",
          isinstance(_pick10[2], dict) and "depth" in _pick10[2],
          str(_pick10[2])[:70])
    check("a spent shelf still reports how many rows it read",
          _pick10[3] == 2, str(_pick10[3]))

    # The re-cut is asked for ONCE: if it returns the same spent rows the
    # answer is a loud HOLD, not a loop that burns the shift.
    _CALLS10.clear()
    director.diet_shelf = lambda _n, force=False: (_CALLS10.append(bool(force))
                                                   or _SPENT)
    _again = director.diet_pick("finance")
    check("exhaustion asks for fresh rows once, never forever",
          _again[0] == "" and _CALLS10 == [False, True], str(_CALLS10))

    # A fresh row is picked WITHOUT a re-cut: the forced pass is for exhaustion
    # only, and a shelf that has an answer must not spend 16 seconds of research
    # (or the network) to rediscover it.
    _CALLS10.clear()
    director.diet_shelf = lambda _n, force=False: (_CALLS10.append(bool(force))
                                                   or [_row("Beehive Rental Yields"),
                                                       _row("Landscape Timber Margins")])
    _free = director.diet_pick("finance")
    check("a shelf with a free row never triggers a re-cut",
          _free[0] == "Beehive Rental Yields" and _CALLS10 == [False],
          f"{_free[0]!r} calls={_CALLS10}")

    # A row no demand cohort vouches for is not a directive: `cohort` is the
    # demand ledger's own verdict on the row, and an unvouched row is a guess.
    _buf15 = io.StringIO()
    director.diet_shelf = lambda _n, force=False: [
        _row("Podcast Sponsorship Rates Per Episode", "evergreen")]
    with contextlib.redirect_stdout(_buf15):
        _coh = director.diet_pick("finance")
    check("PLANTED: a row no demand cohort vouches for is refused",
          _coh[0] == "" and "not in this pass" in _buf15.getvalue(),
          repr(_coh[0]))
    # And the tagged last resort still works, or the cohort gate would simply
    # be a shelf-emptying bug that reports a HOLD instead of a weak pick.
    director.diet_shelf = lambda _n, force=False: [
        _row("Food Truck Fuel Margins", "low-confidence")]
    _lc = director.diet_pick("finance")
    check("the tagged last resort serves a row when nothing better exists",
          _lc[0] == "Food Truck Fuel Margins", str(_lc)[:70])

    # The clock is per RUN, so the NEXT shift the same night can pick a subject
    # an earlier shift pointed at and never delivered. Measured 2026-12-16
    # 03:25: shift 14 re-cut the shelf, got the same nine topics back, and lost
    # all nine to same-day issues that had produced nothing.
    with open(os.path.join(_ST10, ".served.jsonl"), "w",
              encoding="utf-8") as _f:
        _f.write(__import__("json").dumps(
            {"core": topic_core("Chicken Coop Income Per Month"),
             "topic": "Chicken Coop Income Per Month",
             "date": _TD.isoformat(), "run": "an-earlier-shift",
             "delivered": False}) + "\n")
    director.diet_shelf = lambda _n, force=False: [
        _row("Chicken Coop Income Per Month"), _RECUT[0]]
    _buf16 = io.StringIO()
    with contextlib.redirect_stdout(_buf16):
        _retry = director.diet_pick("finance")
    check("a subject an earlier shift issued but never delivered is offered "
          "again", _retry[0] == "Chicken Coop Income Per Month",
          str(_retry)[:80])
    check("and the log says this is a retry, not a repeat",
          "RETRY" in _buf16.getvalue()
          and "never delivered" in _buf16.getvalue(),
          _buf16.getvalue().strip()[-90:] or "no retry line printed")
    # The bound: two issues today from two other shifts is spun, so a third
    # shift does not spend the night on the same dead subject.
    with open(os.path.join(_ST10, ".served.jsonl"), "w",
              encoding="utf-8") as _f:
        for _run in ("shift-a", "shift-b"):
            _f.write(__import__("json").dumps(
                {"core": topic_core("Chicken Coop Income Per Month"),
                 "topic": "Chicken Coop Income Per Month",
                 "date": _TD.isoformat(), "run": _run,
                 "delivered": False}) + "\n")
    director.diet_shelf = lambda _n, force=False: [
        _row("Chicken Coop Income Per Month"), _RECUT[0]]
    _bound = director.diet_pick("finance")
    check("PLANTED: two dead tries today are spun, not tried a third time",
          _bound[0] == "Vending Machine Route Math", str(_bound)[:80])

    # The muzzle survives the refactor: a held lane is refused in the re-cut
    # rows too, and the refusal is PRINTED, not a bare continue. The held row
    # is FIRST so a loop that lost the muzzle would pick it and go green anyway.
    _CALLS10.clear()
    _SPENT10 = [_row("Chicken Coop Income Per Month")]
    _HELD10 = _row("AI Agency in 2026: $0 to $10k Blueprint")
    director.diet_shelf = lambda _n, force=False: (
        _CALLS10.append(bool(force))
        or (_SPENT10 if not force else [_HELD10, _RECUT[0]]))
    _buf10 = io.StringIO()
    with contextlib.redirect_stdout(_buf10):
        _held = director.diet_pick("finance")
    check("PLANTED: a held lane in fresh rows is still refused",
          _held[0] == "Vending Machine Route Math", str(_held)[:80])
    check("and the refusal names the lane it was held from",
          "held lane" in _buf10.getvalue(),
          _buf10.getvalue().strip()[-90:] or "no veto line printed")
    director.diet_shelf = lambda _n, force=False: (
        _SPENT10 if not force else [_HELD10])
    _buf11 = io.StringIO()
    with contextlib.redirect_stdout(_buf11):
        _allheld = director.diet_pick("finance")
    check("every row held means no topic, not a fake one",
          _allheld[0] == "", repr(_allheld[0]))
    check("and the refusal says which row and why, in the log",
          "VETO" in _buf11.getvalue()
          and "tried twice today" in _buf11.getvalue(),
          _buf11.getvalue().strip().splitlines()[-1][:90]
          if _buf11.getvalue().strip() else "no veto line printed")

    # An empty pick is not an issued directive. Six modules read
    # output/.directive.json; the console must not call a HOLD a shipment.
    _buf12 = io.StringIO()
    with contextlib.redirect_stdout(_buf12):
        director.issue({"topic": "", "niche": "Finance", "verdict": "HOLD",
                        "why": "shelf exhausted", "winners": [], "losers": [],
                        "demand_why": "shelf exhausted"})
    _said = _buf12.getvalue()
    check("PLANTED: a topic-less directive is never announced as issued",
          "DIRECTIVE ISSUED" not in _said and "NO TOPIC ISSUED" in _said,
          _said.strip()[:90])
    check("and it is still filed, so the night is auditable",
          director.DIRECTOR_LOG.exists()
          and "shelf exhausted" in director.DIRECTOR_LOG.read_text(
              encoding="utf-8"), str(director.DIRECTOR_LOG))
    # A HOLD produced nothing, so it must not cost the shelf a subject.
    _buf13 = io.StringIO()
    with contextlib.redirect_stdout(_buf13):
        director.issue({"topic": "Beehive Rental Yields", "niche": "Finance",
                        "verdict": "HOLD", "winners": [], "losers": [],
                        "demand_why": "2 fresh authors"})
    check("PLANTED: a held verdict never buries its own subject",
          "DIRECTIVE ISSUED" in _buf13.getvalue()
          and not director.served_recently("Beehive Rental Yields", 7),
          _buf13.getvalue().strip()[:80])
    _buf14 = io.StringIO()
    with contextlib.redirect_stdout(_buf14):
        director.issue({"topic": "Landscape Timber Margins",
                        "niche": "Finance", "verdict": "SHIP",
                        "winners": [], "losers": [],
                        "demand_why": "2 fresh authors"})
    check("a real pick is still announced as issued",
          "DIRECTIVE ISSUED: [Finance] Landscape Timber Margins"
          in _buf14.getvalue(), _buf14.getvalue().strip()[:80])
    check("and a pick that went on the conveyor costs the shelf that subject",
          director.served_recently("Landscape Timber Margins", 7),
          "mark_served must still fire for a real issue")

    # Wiring: decide() must actually ask the new owner, or the whole helper is
    # a function nobody calls (the lane law's own lesson).
    _dir10 = open(os.path.join(BASE, "director.py"), encoding="utf-8").read()
    _body10 = _dir10[_dir10.index("def decide"):_dir10.index("def issue")]
    check("the pick lane asks diet_pick, not an inline loop",
          "diet_pick(_niche)" in _body10, "decide() must route through it")
    check("the forced re-cut reaches the shelf loader",
          "def diet_shelf(niche: str, force: bool = False)" in _dir10
          and "and not force and _age_h(_out) <= DIET_MAX_AGE_H" in _dir10,
          "force must skip the age test, not be ignored")
finally:
    director.diet_shelf = _OLD_SHELF
    director.DIRECTIVE_JSON = _d10
    director.DIRECTIVE_TXT = _t10
    director.DIRECTOR_LOG = _l10
    if _ENV10 is None:
        os.environ.pop("JOJO_STATE_DIR", None)
    else:
        os.environ["JOJO_STATE_DIR"] = _ENV10
    import shutil as _sh10
    _sh10.rmtree(_ST10, ignore_errors=True)

# ---------------------------------------------------------------------------
# 11: THE ONE UPLOAD DOOR STAMPS THE VARIETY CLOCK. Measured 2026-12-16, shift
#     16: GkS8I6yBRIA went public, .last_ship.json said "shipped", and the served
#     log still read "delivered": false -- the stamp sat on two call sites the
#     crew path never reaches, so a finished video was indistinguishable from a
#     promise and the shelf could hand the same subject back tomorrow.
# ---------------------------------------------------------------------------
import json as _j11
import shutil as _sh11
import tempfile as _tf11
from pathlib import Path as _P11

_ST11 = _tf11.mkdtemp(prefix="jojobell11_")
_ENV11 = os.environ.get("JOJO_STATE_DIR")
os.environ["JOJO_STATE_DIR"] = _ST11
(_P11(_ST11) / ".forge").mkdir(parents=True, exist_ok=True)
import main as _M11  # noqa: E402
import upload_engine as _U11  # noqa: E402

_out_real, _gas_real = _M11.OUTPUT_DIR, _U11.get_authenticated_service
_seq = [0]


def _door(_file_arg, _title):
    """One ship through the only door every path passes, captured."""
    _seq[0] += 1
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _M11._record_upload(f"SANDBOX{_seq[0]}", _title, _file_arg)
    return _buf.getvalue()


try:
    _M11.OUTPUT_DIR = _P11(_ST11)

    def _boom11(*_a, **_k):
        raise RuntimeError("no credentials in the sandbox")

    _U11.get_authenticated_service = _boom11
    _p11 = _door("", "Lawn Mowing Business Ideas Extra")
    _st11 = director.served_state("Lawn Mowing Business Ideas Extra")
    check("the one upload door opens the variety window for what shipped",
          bool(_st11.get("delivered")), str(_st11))
    check("and it says DELIVERED where the owner reads the run log",
          "is DELIVERED" in _p11, _p11.strip()[:130])

    # A delivery claim must name the video it is about. The clock is audited by
    # output/_served_quarantine.py, which moves "delivered rows with no upload
    # behind them" out of the machine's memory -- and the ledger's title is the
    # YouTube sentence, not the director's topic, so the fuzzy core bridge alone
    # cannot tell a real ship from an invented one. Measured 2026-12-16: with
    # only that bridge, the quarantine was about to move the channel's ONE
    # public video and keep two fixture rows beside it.
    _rows11 = [_j11.loads(l) for l in
               open(os.path.join(_ST11, ".served.jsonl"), encoding="utf-8")
               if l.strip()]
    _del11 = [r for r in _rows11 if r.get("delivered")]
    check("every delivery stamp carries the video id it is accountable for",
          _del11 and all(r.get("video") for r in _del11),
          str([sorted(r) for r in _del11[:2]])[:120])
    check("and the id on the clock is the id that was uploaded",
          [r.get("video") for r in _del11]
          == [j["id"] for j in _j11.loads(
              open(os.path.join(_ST11, ".uploads.json"),
                   encoding="utf-8").read())
              if str(j.get("id", "")).startswith("SANDBOX")],
          "the ledger and the clock must agree, row for row")

    # The video's TITLE is a different sentence from the topic the shelf offered.
    _side = _P11(_ST11) / "final_run.mp4"
    _side.write_bytes(b"x")
    (_P11(_ST11) / "final_run.mp4.meta.json").write_text(
        _j11.dumps({"topic": "Chicken Coop Income Per Month",
                    "title": "How do 33 million people do it?"}),
        encoding="utf-8")
    _door(str(_side), "How do 33 million people do it?")
    check("the stamp follows the TOPIC, not the clickbait title",
          (director.served_state("Chicken Coop Income Per Month") or {}).get(
              "delivered"), "the diet row is keyed by the topic's core")
    check("PLANTED: a title no diet row can match does not fake a delivery",
          not (director.served_state("How do 33 million people do it?")
               or {}).get("delivered"), str(_ST11))

    # A stamp that could not be written must never be announced as written.
    _md_real = director.mark_delivered
    try:
        director.mark_delivered = lambda _t, _v="": None
        _p11b = _door("", "Gutter Cleaning Route Pricing")
    finally:
        director.mark_delivered = _md_real
    check("planted: a clock it could not write is reported dark, not delivered",
          "is DELIVERED" not in _p11b
          and "refused the delivery stamp" in _p11b, _p11b.strip()[:150])
finally:
    _M11.OUTPUT_DIR = _out_real
    _U11.get_authenticated_service = _gas_real
    if _ENV11 is None:
        os.environ.pop("JOJO_STATE_DIR", None)
    else:
        os.environ["JOJO_STATE_DIR"] = _ENV11
    _sh11.rmtree(_ST11, ignore_errors=True)

# ---------------------------------------------------------------------------
# 12. THE AUDITOR OF THE CLOCK. output/_served_quarantine.py is the thing that
# decides which delivered rows are fact and which are fiction, and on
# 2026-12-16 its dry run listed the channel's ONE public video for quarantine
# (its topic is not the ledger's title) while keeping two invented fixtures.
# An auditor with no test is an auditor that deletes the wrong rows, so the
# rule is run here for real -- against a sandbox clock, never the live one.
_ST12 = _tf11.mkdtemp(prefix="jojoaudit12_")
_LIVEP12 = director._served_path()
import subprocess as _sp12  # noqa: E402


def _livetext12():
    return open(_LIVEP12, encoding="utf-8").read() \
        if os.path.isfile(_LIVEP12) else ""


_live_txt0 = _livetext12()
_ENV12 = os.environ.get("JOJO_STATE_DIR")
os.environ["JOJO_STATE_DIR"] = _ST12
try:
    _json12 = __import__("json")
    _rowsA = [
        {"core": "proven delivery core", "topic": "Proven Delivery Topic",
         "date": _TD.isoformat(), "run": "r", "delivered": True,
         "video": "REALID1"},
        {"core": "claimed delivery core", "topic": "Claimed Delivery Topic",
         "date": _TD.isoformat(), "run": "r", "delivered": True,
         "video": "FAKEID9"},
        {"core": "zyxw invented fixture core", "topic": "Legacy No Id Topic",
         "date": _TD.isoformat(), "run": "r", "delivered": True},
        {"core": "issued only core", "topic": "Issued Only Topic",
         "date": _TD.isoformat(), "run": "r", "delivered": False},
    ]
    with open(os.path.join(_ST12, ".served.jsonl"), "w",
              encoding="utf-8") as _fA:
        for _rA in _rowsA:
            _fA.write(_json12.dumps(_rA) + "\n")
    with open(os.path.join(_ST12, ".uploads.json"), "w",
              encoding="utf-8") as _fA:
        _json12.dump([{"id": "REALID1",
                       "title": "A sentence nobody would guess",
                       "run_id": "Unrelated_Video___20261216_010101",
                       "file": "Unrelated_Video___20261216_010101_final.mp4",
                       "privacy": "public"}], _fA)
    _envA = dict(os.environ)
    _envA["PYTHONIOENCODING"] = "utf-8"
    _runA = _sp12.run([sys.executable,
                            os.path.join("output", "_served_quarantine.py"),
                            "--apply"], cwd=BASE, env=_envA,
                           capture_output=True, text=True, timeout=120,
                           encoding="utf-8", errors="replace")
    _afterA = [_json12.loads(l) for l in
               open(os.path.join(_ST12, ".served.jsonl"),
                    encoding="utf-8") if l.strip()]
    _keptA = {r.get("core") for r in _afterA}
    _qA = [_json12.loads(l) for l in
           open(os.path.join(_ST12, ".served.quarantine.jsonl"),
                encoding="utf-8") if l.strip()] if os.path.isfile(
        os.path.join(_ST12, ".served.quarantine.jsonl")) else []
    check("the auditor runs for real in a sandbox and says what it moved",
          _runA.returncode == 0 and "APPLIED" in (_runA.stdout or ""),
          f"rc={_runA.returncode} "
          + (_runA.stdout or _runA.stderr or "").strip()[-90:])
    check("a delivery the ledger can name is KEPT, not quarantined",
          "proven delivery core" in _keptA, sorted(_keptA))
    check("PLANTED: a stamp naming a video the ledger has never heard of goes",
          "claimed delivery core" not in _keptA
          and any(r.get("core") == "claimed delivery core" for r in _qA),
          sorted(_keptA))
    check("PLANTED: an unprovable legacy delivered row goes too",
          "zyxw invented fixture core" not in _keptA, sorted(_keptA))
    check("and an issued row is never mistaken for a claim of airtime",
          "issued only core" in _keptA, sorted(_keptA))
    check("every quarantined row keeps a reason a human can read",
          bool(_qA) and all(r.get("why") and r.get("quarantined") for r in _qA),
          str([sorted(r) for r in _qA[:1]])[:110])
    check("the auditor's own path obeys the sandbox pointer",
          _live_txt0 == _livetext12(),
          "the live clock was not touched by auditing a fake one")
finally:
    if _ENV12 is None:
        os.environ.pop("JOJO_STATE_DIR", None)
    else:
        os.environ["JOJO_STATE_DIR"] = _ENV12
    _sh11.rmtree(_ST12, ignore_errors=True)

# --- a HOLD must name the switch it is missing, not blame the network -------
# Measured 2026-12-17: the new Personal-mode grant could list the channel, yet
# every pick HOLDed on the `fresh` leg, because the OAuth project had YouTube Data
# API v3 enabled and NOT YouTube Analytics API. The note read "channel unreachable
# (<HttpError 403 when requesting https://youtubeanalytics.googleapis.com/v2/
# reports?ids=channel%3D%3DM)" -- a sentence that points at the network, on a
# machine with a working network, because str(HttpError) is only the request URL
# and the reason Google returned ("accessNotConfigured") was truncated away.
import director as _dir14
from googleapiclient.errors import HttpError as _HE14


class _Resp14:
    def __init__(self, status):
        self.status = status
        self.reason = "Forbidden"


def _google_err14(status, reason, message=""):
    import json as _j14
    body = _j14.dumps({"error": {
        "code": status, "message": message or reason,
        "errors": [{"reason": reason, "message": message or reason}]}}).encode()
    return _HE14(_Resp14(status), body,
                 uri="https://youtubeanalytics.googleapis.com/v2/reports"
                     "?ids=channel%3D%3DM&startDate=2026-12-01")


_note14 = lambda e: _dir14._unreachable_why(_dir14._api_error_text(e))

check("an API that was never enabled is named as a switch to flip",
      "YouTube Analytics API" in _note14(_google_err14(403, "accessNotConfigured"))
      and "nable" in _note14(_google_err14(403, "accessNotConfigured")),
      _note14(_google_err14(403, "accessNotConfigured")))
check("PLANTED: the old text could not have said that",
      "Analytics" not in str(_google_err14(403, "accessNotConfigured"))[:100],
      "if the raw error already carried the reason, this test is decoration")
check("a dead grant is answered with the panel that fixes it",
      "reconnect" in _note14(_google_err14(401, "invalid_grant")),
      _note14(_google_err14(401, "invalid_grant")))
check("a refused grant is not reported as a missing switch",
      "reconnect" in _note14(_google_err14(403, "permissionDenied")),
      _note14(_google_err14(403, "permissionDenied")))
check("PLANTED: an offline machine keeps its own story",
      "name or service not known" in _note14(
          OSError("name or service not known")),
      _note14(OSError("name or service not known")))
check("the note never invents an API switch for a socket that simply died",
      "YouTube Analytics API" not in _note14(OSError("timed out")),
      _note14(OSError("timed out")))

# --------------------------------------------------- both doors, one clock
# Measured 2026-12-18: a film ordered at 00:10:58 was public on Instagram at
# 00:11 while the YouTube door sat closed on its own quiet hours, and the promise
# scan voided it at 03:30. "Both platforms, always" cannot mean "whichever door
# happens to be unwatched", so the reel leg now reads the same clock and the same
# queue verdict as the ship door.
import datetime as _dtW
import reels_engine as _reW
import ship_guard as _sgW
from unittest.mock import patch as _paW

check("the silence window is one pair of numbers in one file",
      (_sgW.QUIET_FROM, _sgW.QUIET_TO) == (0, 5)
      and _sgW.ship_window(now=_dtW.datetime(2026, 12, 18, 3, 5), env={}) != ""
      and _sgW.ship_window(now=_dtW.datetime(2026, 12, 18, 5, 0), env={}) == ""
      and _sgW.ship_window(now=_dtW.datetime(2026, 12, 18, 9, 0), env={}) == "",
      "00:00 to 05:00 held, 05:00 onward open")
check("the owner's override opens it and no code of ours sets it",
      _sgW.ship_window(now=_dtW.datetime(2026, 12, 18, 1, 0),
                       env={"JOJO_SHIP_OVERRIDE": "1"}) == ""
      and "JOJO_SHIP_OVERRIDE" not in open(os.path.join(BASE, "launcher.py"),
                                           encoding="utf-8").read(),
      "override is his switch, not the machine's")
check("and a battery is never at the mercy of the hour it ran",
      _sgW.ship_window(now=_dtW.datetime(2026, 12, 18, 1, 0),
                       env={"JOJO_TEST": "1"}) == "",
      "JOJO_TEST=1 lifts the window so a test cannot flake with the clock")

import main as _mW

_FAKE = os.path.join(BASE, "output", "_planted_both_doors.mp4")
_parked, _posted = [], []


def _post_recorder(*a, **k):
    _posted.append(a)
    return "posted:PLANTED"


def _park_recorder(video, title, reason):
    _parked.append(reason)


def _rows(status):
    return lambda: [{"file": _FAKE, "status": status, "title": "the one"}]


with _paW.object(_reW, "auto_post", _post_recorder), \
        _paW.object(_reW, "queue_for_reels", _park_recorder), \
        _paW.object(_sgW, "ship_window",
                    lambda *a, **k: "quiet hours (00:11, the window is 00:00 "
                                    "to 05:00)"):
    _outW = _mW._reel_leg(_FAKE)
check("the reel door holds inside the silence window",
      _outW.startswith("held:") and not _posted and _parked,
      "%s, %d posts tried" % (_outW[:52], len(_posted)))

_posted.clear(), _parked.clear()
with _paW.object(_reW, "auto_post", _post_recorder), \
        _paW.object(_reW, "queue_for_reels", _park_recorder), \
        _paW.object(_sgW, "ship_window", lambda *a, **k: ""), \
        _paW.object(_mW, "_ship_queue_read", _rows("voided-promise")):
    _outV = _mW._reel_leg(_FAKE)
check("a film the queue voided reaches no platform",
      _outV.startswith("held:") and "voided-promise" in _outV and not _posted,
      "%s, %d posts tried" % (_outV[:52], len(_posted)))

_posted.clear(), _parked.clear()
with _paW.object(_reW, "auto_post", _post_recorder), \
        _paW.object(_reW, "queue_for_reels", _park_recorder), \
        _paW.object(_sgW, "ship_window", lambda *a, **k: ""), \
        _paW.object(_mW, "_ship_queue_read", _rows("queued")):
    _outO = _mW._reel_leg(_FAKE)
check("an open window still posts, so the gate is not a blanket no",
      _outO.startswith("posted:") and len(_posted) == 1,
      "%s, %d posts tried" % (_outO[:52], len(_posted)))

_posted.clear(), _parked.clear()
with _paW.object(_reW, "auto_post", _post_recorder), \
        _paW.object(_sgW, "ship_window",
                    lambda *a, **k: "quiet hours (03:05, the window is 00:00 "
                                    "to 05:00)"):
    _drW = _reW.drain_queue(log=lambda m: None)
check("and the drain refuses the same hours instead of posting at 03:05",
      not _posted and "nothing tried" in _drW, "%s" % _drW[:60])


print("FAILURES:", fails if fails else "none — the lane is held, not deleted")
sys.exit(1 if fails else 0)
