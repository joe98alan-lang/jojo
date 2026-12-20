"""The channel is wide, and every lane is wired end to end (run: python test_wide_lanes.py).

Written 2026-12-16 after the owner said, twice: "we are not about money or a
specific niche only" and then "wide meant new different niches, not just what
the app already has". Both were true of the writer and false of the machine:
content_gen already carried script copy, tags, descriptions and categories for
fitness, food, movies and stories, while niche_views._FETCH_QUERIES named four
money lanes, scout_engine._NICHE_FIT named four, and quality_gate hard-coded
{"finance","business","tech","motivation"} as a PARK order. A lane the picker
cannot name is a lane that does not exist, so this file checks the lane list in
ONE direction only: from director.NICHES outwards.

It also holds the honesty rule that widening makes dangerous. Talking about
footballers, actors and dynasties moves the worst failure from "a weak video"
to "a false statement about a person", so the named-subject tooth must fire on
an entity no read page names, and the story lanes must not inherit the money
grammar of the universal hook pool ("How to start player released tonight with
$0" -- measured on a Sports draft the same afternoon).

And it holds the one rule that keeps "wide" from meaning "anything clickable":
a headline whose hook is a real person being the joke is dropped where the row
is built and again where it is picked, because the wide re-cut put "Man Visits
Scary Inbred Family!" on the shelf of the lane the day was leading.

FAILURES: none means every lane the director can rotate can also be researched,
fit-gated, written, tagged, coloured, voiced and shipped.
"""
import ast
import os
import pathlib
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

fails = []


def check(name, cond, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f"  [{detail}]" if detail else ""))
        fails.append(name)


import director  # noqa: E402
import content_gen as CG  # noqa: E402
import image_engine as IE  # noqa: E402
import niche_views as NV  # noqa: E402
import quality_gate as QG  # noqa: E402
import scout_diet as SD  # noqa: E402
import scout_engine as SE  # noqa: E402
import tts_engine as TE  # noqa: E402

LANES = [str(n).strip().lower() for n in director.NICHES if n]

# ---- 1. the lane list is wide, and it is the same list everywhere ----
check("the director rotates more than the four money lanes",
      len(LANES) >= 12, f"{len(LANES)} lanes: {LANES}")
for _want in ("fitness", "food", "movies", "stories", "sports", "people",
              "animals", "facts", "culture", "history", "auto", "travel"):
    check(f"'{_want}' is a lane the machine can pick", _want in LANES,
          "missing from director.NICHES")

_TABLES = {
    "niche_views._FETCH_QUERIES": lambda n: n in NV._FETCH_QUERIES,
    "scout_engine._NICHE_FIT": lambda n: n in SE._NICHE_FIT,
    "scout_diet.NICHE_QUERIES": lambda n: n in SD.NICHE_QUERIES,
    "content_gen.SCRIPT_TEMPLATES": lambda n: n in CG.SCRIPT_TEMPLATES,
    "content_gen.NICHE_KEYWORDS": lambda n: n in CG.NICHE_KEYWORDS,
    "content_gen.MID_TAGS": lambda n: n in CG.MID_TAGS,
    "tts_engine.VOICE_PROFILES": lambda n: n in TE.VOICE_PROFILES,
    "image_engine.NICHE_ANCHOR":
        lambda n: n in IE.VideoSourcingSystem.NICHE_ANCHOR,
}
for _tbl, _has in _TABLES.items():
    _gone = [n for n in LANES if not _has(n)]
    check(f"{_tbl} covers every lane", not _gone, f"missing {_gone}")

# Finance/business deliberately have no fallback ideas: their step copy is the
# money blueprint library, and the gate that uses this map skips both lanes.
_gone = [n for n in LANES if n not in CG.NICHE_FALLBACK_IDEAS
         and n not in ("finance", "business")]
check("every non-money lane has filmable fallback ideas", not _gone,
      f"missing {_gone}")

# Reverse drift: copy that exists for no lane is dead weight, and it is how a
# niche gets mistaken for support that the picker does not have.
_extra = [n for n in CG.SCRIPT_TEMPLATES if n not in LANES]
check("no script template belongs to a lane the director cannot pick",
      not _extra, f"orphan lanes {_extra}")

# ---- 2. the quality gate obeys the picker instead of guarding a past ----
_qg = open(os.path.join(BASE, "quality_gate.py"), encoding="utf-8").read()
check("the ship gate reads its lane list from the director",
      "from director import NICHES as _LANES" in _qg,
      "H-3 still hard-codes lanes")
check("and the four-lane literal survives only as a fail-closed fallback",
      "off money-channel" not in _qg and
      _qg.index("from director import NICHES as _LANES") <
      _qg.index('_allowed = {"finance", "business", "tech", "motivation"}'),
      "a hard-coded allowlist still decides first")
check("a wide lane is on-channel at the gate",
      all(n in LANES for n in ("sports", "animals", "culture")),
      "the list the gate now follows is not wide")

# ---- 3. one shelf file holds every lane (the merge law) ----
import json  # noqa: E402
import tempfile  # noqa: E402

_tmp = tempfile.mkdtemp(prefix="wide_shelf_")
_path = os.path.join(_tmp, "diet_top10.json")
json.dump({"rows": {"finance": [{"topic": "keep me"}],
                    "sports": [{"topic": "old sports rows"}]},
           "meta": {"finance": {"at": "2026-12-16T03:00:00"}}},
          open(_path, "w", encoding="utf-8"))
_TOP = SD.TOP10_FILE
_FORGE = SD.FORGE
_SD_join = SD.join_topics
try:
    SD.TOP10_FILE = _path
    SD.FORGE = _tmp
    SD.join_topics = lambda n, limit=10: ([{"topic": f"fresh {n}"}],
                                          {"at": "2026-12-16T04:00:00"})
    SD.main(("tech",))
    _after = json.load(open(_path, encoding="utf-8"))
    check("a single-lane re-cut does not erase the other lanes' shelves",
          bool((_after.get("rows") or {}).get("finance")) and
          bool((_after.get("rows") or {}).get("sports")),
          f"rows now: {sorted((_after.get('rows') or {}).keys())}")
    check("and the lane it was asked for is the lane that got refreshed",
          (_after.get("rows") or {}).get("tech") == [{"topic": "fresh tech"}],
          str((_after.get("rows") or {}).get("tech")))
    check("the diet scout defaults to every lane, not to finance",
          set(SD._all_lanes()) == set(LANES),
          f"{sorted(SD._all_lanes())[:4]}...")
finally:
    SD.TOP10_FILE = _TOP
    SD.FORGE = _FORGE
    SD.join_topics = _SD_join

# ---- 4. the named-subject tooth ----
_topic = "Easiest Trick to Make Money"
# Same hermeticity law as test_title_maker: this tooth reads the research
# cache, and a battery child runs in a fresh JOJO_STATE_DIR where the topic was
# never read. Depending on the live shelf made a passing machine report a
# missing tooth. The snapshot is planted through the real writer, so the real
# reader is walked too, and removed afterwards.
import research_engine as RE  # noqa: E402

_had_snap = bool(QG._research_snapshot_text(_topic))
if not _had_snap:
    RE.save(_topic, [
        {"text": "KashKick pays players per game hour, and the payout page "
                 "lists the cash-out threshold in dollars.",
         "url": "https://example.com/kashkick-pay"},
        {"text": "Uber Eats delivers for the same hours a warehouse shift "
                 "works, according to the company's own earnings page.",
         "url": "https://example.com/uber-eats-hours"},
        {"text": "A reseller flips a two dollar lamp for forty on eBay after "
                 "one sanding pass and a coat of white paint.",
         "url": "https://example.com/flip-lamp"},
    ], "Side hustles that pay a person weekly, with the payout pages read.",
        "planted-by-test")
_snap = QG._research_snapshot_text(_topic)
try:
    if not _snap:
        check("the naming tooth has a research snapshot to judge against",
              False, f"the cache round-trip lost '{_topic}': "
                     f"the tooth was never exercised")
    else:
        check("a snapshot exists for the fixture topic", len(_snap) > 400,
              f"{len(_snap)} chars")
        _fake = [{"section": "hook",
                  "text": "He signed for Newcastle at fifteen."},
                 {"section": "proof", "text": "The fee was eight million."}]
        _ok, _det = QG.named_subject_grounding(_fake, _topic, "Sports")
        check("an entity no read page names is refused", not _ok, _det[:90])
        check("and the refusal names the entity", "Newcastle" in _det,
              _det[:90])
        _true = [{"section": "hook",
                  "text": "KashKick pays you to play games on your phone."},
                 {"section": "proof",
                  "text": "Uber Eats delivers for the same hours."}]
        _ok2, _det2 = QG.named_subject_grounding(_true, _topic, "People")
        check("a subject the pages do name is not punished", _ok2, _det2[:90])
        _cta = [{"section": "cta",
                 "text": "Follow for tomorrow, only on YouTube."}]
        check("a line that claims nothing about anybody is not policed",
              QG.named_subject_grounding(_cta, _topic, "People")[0],
              QG.named_subject_grounding(_cta, _topic, "People")[1][:80])
        check("a lane with nothing read for it reports unmeasured, not passed",
              QG.named_subject_grounding(_fake, "zzz never researched topic",
                                         "Sports")[1].startswith("unmeasured"),
              QG.named_subject_grounding(_fake, "zzz never researched topic",
                                         "Sports")[1][:80])
finally:
    if not _had_snap:
        try:
            _sp = RE._cache_path(_topic)
            if _sp.exists():
                _sp.unlink()
        except Exception:  # noqa: BLE001
            pass
check("a money how-to lane is exempt from the naming tooth",
      QG.named_subject_grounding([{"text": "He signed for Newcastle."}],
                                 _topic, "Finance")[0] is True,
      "the tooth is running on a lane it was not written for")
_main = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
# The tuple is read from the syntax tree, not from a character window. Measured
# 2026-12-17: a 2000-char window after "SCRIPT_TRUTH_TEETH" was asked whether
# "named_subject" holds a veto, and a comment written above an earlier tooth
# pushed the name out of the window -- the tooth was in the tuple, the reading
# was not. A door is checked by what it lists, not by how much of the file
# happens to fit.
_tt = next(n for n in ast.walk(ast.parse(_main))
           if isinstance(n, ast.Assign) and any(
               getattr(t, "id", "") == "SCRIPT_TRUTH_TEETH" for t in n.targets))
_teeth = {e.value for e in _tt.value.elts if isinstance(e, ast.Constant)}
check("an ungrounded name holds the ship, not just the log",
      "named_subject" in _teeth,
      f"not in SCRIPT_TRUTH_TEETH ({len(_teeth)} teeth read: {sorted(_teeth)})")
check("the gate computes it before the render",
      'checks["named_subject"]' in _qg.split("def script_teeth")[1],
      "only the post-render gate knows about it")

# ---- 5. story lanes do not speak money ----
for _lane, _topic2 in (("Sports", "The player they released at fifteen"),
                       ("Animals", "The bird that finds north in the dark"),
                       ("History", "The road you drive on is two thousand years old")):
    _scr = CG.ContentGenerator(_lane).generate_script(_topic2)
    _txt = " ".join(str(l.get("text", "")) for l in _scr)
    check(f"{_lane} script carries no start-tonight money grammar",
          "$" not in _txt and "tonight with" not in _txt.lower(),
          _txt[:110])
    check(f"{_lane} script is told, not instructed",
          "Step 1:" not in _txt,
          next((str(l.get("text", ""))[:70] for l in _scr
                if "Step 1:" in str(l.get("text", ""))), ""))
    check(f"{_lane} hook names its subject in the topic's own words",
          _topic2.split()[1].lower() in str(_scr[0].get("text", "")).lower(),
          str(_scr[0].get("text", ""))[:90])
    check(f"{_lane} lines make no invented factual claim",
          not any(w in _txt.lower() for w in
                  ("witnesses wrote", "the record for it still exists",
                   "ninety million", "nine figures")),
          _txt[:110])

_fin = CG.ContentGenerator("Finance").generate_script(
    "Thrift store furniture flipping")
check("the money lanes keep their procedure shape",
      any("Step 1:" in str(l.get("text", "")) for l in _fin),
      " | ".join(str(l.get("text", ""))[:40] for l in _fin[:3]))

# ---- 6. the writer's own copy is complete for each lane ----
for _lane in LANES:
    _tpls = CG.SCRIPT_TEMPLATES.get(_lane) or {}
    _bad = []
    for _s, _d in _tpls.items():
        if set(_d) != {"hook", "method", "steps", "proof", "cta"}:
            _bad.append(f"{_s}:sections")
        elif len(_d["steps"]) != 4 or any(
                not isinstance(_x, (tuple, list)) or len(_x) != 2
                for _x in _d["steps"]):
            _bad.append(f"{_s}:steps")
        elif any(len(_d[_k]) != 3 for _k in ("hook", "method", "proof", "cta")):
            _bad.append(f"{_s}:count")
    check(f"{_lane} templates are complete (hook/method/4 steps/proof/cta)",
          not _bad, str(_bad))

# ---- 7. metadata a wide channel actually sends ----
for _lane, _cat in (("Sports", "17"), ("Animals", "15"), ("Auto", "2"),
                    ("Travel", "19"), ("History", "27"), ("People", "22")):
    _m = CG.ContentGenerator(_lane).generate_metadata("A topic for the lane")
    check(f"{_lane} ships its own YouTube category",
          str(_m.get("categoryId")) == _cat, str(_m.get("categoryId")))
    check(f"{_lane} description is not the money description",
          "profit" not in str(_m.get("description", "")).lower(),
          str(_m.get("description", ""))[:80])
    check(f"{_lane} tags name the lane first",
          str(_m.get("tags", [""])[0]).lower() == _lane.lower(),
          str(_m.get("tags"))[:60])

# ---- 8. the two shells offer the same channel ----
for _ui in ("app.py", "controller_qt.py"):
    _src = open(os.path.join(BASE, _ui), encoding="utf-8").read()
    check(f"{_ui} takes its lane list from the director",
          "from director import NICHES as _DIRECTOR_NICHES" in _src,
          "hand-maintained list")

# ---- 9. the brand line is wide ----
check("the channel is no longer named for money",
      "money" not in CG.BRAND_CHANNEL.lower(), CG.BRAND_CHANNEL)
check("and the wide lanes describe themselves with that name",
      CG.BRAND_CHANNEL in str(
          CG.ContentGenerator("Sports")
          .generate_metadata("x").get("description", "")),
      "description does not carry the brand")

# ---- 10. wide is not the same as anything ----
# The re-cut that put seventeen lanes on the shelf also put this row there:
# "Man Visits Scary Inbred Family!" (stories, score 25), in the lane the day's
# rotation led. A lane list is a decision about what the channel will talk
# about; a hook built on somebody being the joke is not a new subject, it is a
# cheap one, and the machine has no way to be respectful by accident.
check("the veto refuses the row the live shelf actually carried",
      CG.mocks_subject("Man Visits Scary Inbred Family!"),
      "the row stayed pickable")
for _w in ("Tranny prank gone wrong", "Deformed puppy sold as a joke",
           "Backyard breeder puppies for sale", "Why retard cards get used"):
    check(f"the veto refuses a {_w.split()[0].lower()} hook",
          CG.mocks_subject(_w), _w)
check("the veto is a slur filter, not a topic filter",
      not any(CG.mocks_subject(_t) for _t in (
          "Homeless man's wallet returned by a stranger",
          "How the city shelters people in a freeze",
          "What disability access looks like in Tokyo")),
      "a condition named with respect was refused")
check("the veto leaves the wide lanes alone",
      not any(CG.mocks_subject(_t) for _t in (
          "Craziest Facts About Ancient Egypt", "Zendaya puppy interview",
          "Jewish bread traditions for Rosh Hashanah",
          "The bird that finds north in the dark",
          "How to start a pressure washing side hustle",
          "Side hustles that pay on time")),
      "a real subject was refused")
check("and it does not mistake a word for a substring",
      not CG.mocks_subject("Among Us, mongol dynasty, among friends"),
      "word boundaries missing")

_rows = [{"topic": "Man Visits Scary Inbred Family!", "score": 99,
          "supply": 100, "demand": {"cohort": "demand-led", "why": "x"}},
         {"topic": "The lighthouse keeper who never left his post",
          "score": 5, "supply": 100,
          "demand": {"cohort": "demand-led", "why": "x"}}]
_real_ms, _real_shelf = CG.mocks_subject, director.diet_shelf
try:
    director.diet_shelf = lambda niche, force=False: list(_rows)
    _t1, _w1, _e1, _n1 = director.diet_pick("Stories")
    check("the picker never hands back a mocked person",
          _t1 != _rows[0]["topic"], f"picked {_t1!r}")
    # Positive control: the same shelf, same order, same cohorts, with the veto
    # neutered. If the mocked row does not win HERE, the row above was already
    # dead for some other reason and the veto was never measured.
    CG.mocks_subject = lambda t: False
    _t2, _w2, _e2, _n2 = director.diet_pick("Stories")
    check("and it is the veto that stops it, not a shelf that was empty anyway",
          _t2 == _rows[0]["topic"],
          f"with the veto off it picked {_t2!r} / {_w1[:70]}")
finally:
    CG.mocks_subject = _real_ms
    director.diet_shelf = _real_shelf

check("the veto runs where the row is born, not only where it is picked",
      "mocks_subject" in open(os.path.join(BASE, "scout_diet.py"),
                              encoding="utf-8").read(),
      "the diet shelf can still carry it into the next re-cut")

# The third door is the one that was missing. decide() takes its first pick
# from the live scout, not from the shelf, so a shelf-only veto leaves the
# fast lane open: measured 2026-12-16 07:52, "Man Visits Scary Inbred Family!"
# arrived as a directive with the diet veto in place. director.decide() cannot
# be called from a test -- it writes the live directive file the running shift
# is reading -- so these two laws are WIRING laws, not behavioural ones: they
# say the guard sits inside the loop that assigns the pick and ahead of the
# assignment, and that a missing guard reports itself instead of shrugging.
_dsrc = open(os.path.join(BASE, "director.py"), encoding="utf-8").read()
_dec = _dsrc.split("def decide() -> dict:", 1)[1].split("\ndef issue", 1)[0]
_loop = _dec.split("for _t, _e in scout_with_evidence", 1)
check("the scout loop in decide() carries the same veto the shelf does",
      len(_loop) == 2 and "mocks_subject" in _loop[1].split(
          "_topic, _why = _t, _e", 1)[0],
      "decide() picks straight from the scout with no harm door")
check("and the door fails loud: a veto that cannot load is announced",
      "UNFILTERED" in _dec,
      "an import failure would silently reopen the lane")
check("the two doors name the same reason, so the log reads as one rule",
      _dec.count("somebody being the joke") >= 1
      and "the click is" in _dec, _dec.count("somebody being the joke"))
# And born means built: the same two rows, the same stubbed poll, once with the
# veto and once without it. Otherwise the row may never have made it past some
# other gate and the birth door was never measured.
_real_swe, _real_poll = SE.scout_with_evidence, SD.poll_niche
try:
    SE.scout_with_evidence = lambda niche, limit=10: [
        ("Man Visits Scary Inbred Family!", {"score": 9, "supply": 1}),
        ("The lighthouse keeper who never left his post",
         {"score": 5, "supply": 1})]
    SD.poll_niche = lambda *a: ({}, {"reddit": [], "gnews": []}, (True, True))
    _built = [r["topic"] for r in SD.join_topics("stories", limit=3)[0]]
    check("the diet shelf refuses to build a mocked row",
          _rows[0]["topic"] not in _built, str(_built)[:90])
    CG.mocks_subject = lambda t: False
    _built2 = [r["topic"] for r in SD.join_topics("stories", limit=3)[0]]
    check("and the row was dropped by the veto, not by an empty shelf",
          _rows[0]["topic"] in _built2, str(_built2)[:90])
finally:
    SE.scout_with_evidence = _real_swe
    SD.poll_niche = _real_poll
    CG.mocks_subject = _real_ms
import json as _jsD  # noqa: E402
try:
    _live = (_jsD.load(open(os.path.join(BASE, "output", ".forge",
                                         "diet_top10.json"), encoding="utf-8"))
             .get("rows") or {})
    _carried = [str(r.get("topic", "")) for rs in _live.values()
                for r in (rs or []) if CG.mocks_subject(str(r.get("topic", "")))]
    print(f"     live shelf: {len(_carried)} row(s) the veto will drop at the "
          f"next re-cut")
except Exception as _eD:  # noqa: BLE001
    print(f"     live shelf: not readable ({str(_eD)[:60]})")

# A shelf row has to be a SUBJECT. The diet re-cut of 2026-12-16 put "do we
# want more storytimes??" at the top of the Stories lane with score 27, and the
# machine spent a whole attempt on it before parking "Script is filler (0/8
# lines concrete)". Chatter is not demand, so it is refused where the row is
# born -- and the refusal must not bite the headlines that are merely loud.
_ASK = SE.is_audience_ask
_loud = ["Why the swing stops moving",
         "MINI LAMINE YAMAL LEARNS VIRAL FOOTBALL SKILLS!!",
         "How much does a nurse earn at 3am?",
         "Storytime: the door in my basement",
         "5 Facts about Sharks That Will Make Your JAWS Drop",
         "Top 5 goals from the weekend!!"]
_chatter = ["do we want more storytimes??",
            "What do you think about crypto??",
            "Zendaya: The Puppy Interview coming tomorrow at 12pm pt!",
            "Fun facts about Australia \ufffc",
            "Subscribe for more!"]
check("a loud headline is still a topic", all(not _ASK(x) for x in _loud),
      "; ".join(_ASK(x) for x in _loud if _ASK(x))[:90])
check("an audience poll is not a topic", all(_ASK(x) for x in _chatter),
      ", ".join(x[:24] for x in _chatter if not _ASK(x))[:90])
_srcSE = (pathlib.Path(BASE) / "scout_engine.py").read_text(encoding="utf-8")
_bodySE = _srcSE[_srcSE.index("def _clean("):_srcSE.index("def scout(")]
check("the veto runs where the candidate is born",
      "is_audience_ask(s)" in _bodySE, _bodySE[-120:].replace("\n", " "))
_srcSD = (pathlib.Path(BASE) / "scout_diet.py").read_text(encoding="utf-8")
check("the veto runs again at the door into the diet file",
      "is_audience_ask" in _srcSD[_srcSD.index("def join_topics"):
                                  _srcSD.index("def scan_keyed")], "")
check("the scout cache was bumped so the veto takes effect today",
      ":v7" in _srcSE and ":v6" not in _srcSE, "")
try:
    _live2 = _jsD.load(open(os.path.join(BASE, "output", ".forge",
                                         "diet_top10.json"), encoding="utf-8"))
    _carried2 = [str(r.get("topic", ""))
                 for rs in (_live2.get("rows") or {}).values()
                 for r in (rs or []) if _ASK(str(r.get("topic", "")))]
    check("the shelf the app reads today carries no chatter",
          not _carried2, ", ".join(_carried2)[:90])
except Exception as _e2:  # noqa: BLE001
    check("the shelf the app reads today carries no chatter", False,
          f"shelf unreadable: {str(_e2)[:70]}")

# The page is the fourth door. A row can be typed or clicked in without ever
# passing the scout or the diet file, so the same two vetoes are wired into the
# handlers, and a refused row loses its "Use" button instead of keeping it.
try:
    from app_qt import shelf_refusal as _refUI
    _refHeld = _refUI("Man Visits Scary Inbred Family!")
    _refChatter = _refUI("do we want more storytimes??")
    _refClean = _refUI("Why the swing stops moving")
    check("the page refuses a mocked row by name", bool(_refHeld),
          _refHeld[:80] or "no reason given")
    check("the page refuses chatter by name", bool(_refChatter),
          _refChatter[:80] or "no reason given")
    check("the page lets a clean row through", not _refClean, _refClean[:80])
    _srcAQ = (pathlib.Path(BASE) / "app_qt.py").read_text(encoding="utf-8")
    for _fn in ("def _pick(self, topic", "def _add_one(self, topic",
                "def _apply_chip(self, text"):
        _seg = _srcAQ[_srcAQ.index(_fn):][:420]
        check(f"the door is wired: {_fn.split()[1]}",
              "shelf_refusal" in _seg, _seg[:70].replace("\n", " "))
    _rowSeg = _srcAQ[_srcAQ.index("def _row_widget"):]
    _rowSeg = _rowSeg[:_rowSeg.index("def _fill_health")]
    check("a refused row loses its Use button",
          "won\'t build" in _rowSeg, "")
except ImportError as _eUI:  # noqa: BLE001
    check("the page can be imported to test its door", False, str(_eUI)[:80])

# ---- 12. a doomed row is labelled, and a doomed lane is LEFT ----
#
# Measured 2026-12-17 02:19-02:31, one shift, three attempts, no media. Attempt 1
# parked on a coverage blind spot; then the picker handed the door
# "why mechanics are leaving the business" (rss r:0/g:0, zero authors, depth 0)
# and "How to Restore Dents and Dings in Your Car" (depth 0) and both held at the
# quorum — while the SAME snapshot on disk carried depth-7 demand-led rows in
# culture, history, psychology, sports and animals. The cross-lane escape only
# fired for a lane that returned no topic at all, so a lane returning a topic that
# cannot possibly clear the door still spent the attempt. Nothing here lowers the
# bar: the crossing row has to clear it, and if no lane has such a row the HOLD
# stands with its reason.
_DOOMED = {"topic": "Why the church bell rings twice in the frost",
           "supply": 8000,
           "demand": {"cohort": "contrarian", "why": "internal score only",
                      "rss": {"reddit": 0, "gnews": 0},
                      "saturation": {"distinct_authors": 0}}}
_STRONG = {"topic": "The moth that navigates by a street lamp",
           "supply": 8000,
           "demand": {"cohort": "demand-led", "why": "three outlets",
                      "rss": {"reddit": 0, "gnews": 3},
                      "saturation": {"distinct_authors": 1}}}
from scout_diet import demand_depth as _depth  # noqa: E402
check("the fixture row that must fail, fails", _depth(_DOOMED) < 3,
      f"depth {_depth(_DOOMED)}")
check("the fixture row that must clear, clears", _depth(_STRONG) >= 3,
      f"depth {_depth(_STRONG)}")

_real_shelf2, _real_disk = director.diet_shelf, director._shelf_rows_on_disk
try:
    director.diet_shelf = lambda niche, force=False: [dict(_DOOMED)]
    director._shelf_rows_on_disk = lambda niche: [dict(_DOOMED)]
    _dt, _dw, _de, _dn = director.diet_pick("Auto")
    check("a lane with only a doomed row still hands it up", _dt ==
          _DOOMED["topic"], f"got {_dt!r}")
    check("...but labels it as one that cannot clear the door",
          _de.get("clearable") is False, f"evidence {str(_de)[:70]}")
    check("...and the label is not the depth: the row really is thin",
          int(_de.get("depth", 0)) == _depth(_DOOMED) < 3, str(_de)[:70])

    director.diet_shelf = lambda niche, force=False: [dict(_STRONG)]
    director._shelf_rows_on_disk = lambda niche: [dict(_STRONG)]
    _st, _sw, _se, _sn = director.diet_pick("Auto")
    check("a row that clears the door is not labelled doomed",
          _se.get("clearable", True) is not False and _st == _STRONG["topic"],
          f"got {_st!r} {str(_se)[:60]}")

    director.diet_shelf = lambda niche, force=False: (
        [dict(_DOOMED)] if str(niche).lower() == "auto" else [dict(_STRONG)])
    director._shelf_rows_on_disk = lambda niche: (
        [dict(_DOOMED)] if str(niche).lower() == "auto" else [dict(_STRONG)])
    _x = director.clearable_elsewhere("Auto")
    check("the shift leaves a lane that only offers a doomed row",
          bool(_x) and _x[0] == _STRONG["topic"], f"crossed to {_x!r}"[:80])
    check("...and names the lane it crossed to", bool(_x) and
          str(_x[3]).lower() != "auto", f"{_x[3] if _x else None}")
    check("...with the evidence the door needs, not an empty dict",
          bool(_x) and int((_x[2] or {}).get("depth", 0)) >= 3,
          str(_x[2])[:60] if _x else "no crossing")
    director.diet_shelf = lambda niche, force=False: [dict(_DOOMED)]
    director._shelf_rows_on_disk = lambda niche: [dict(_DOOMED)]
    check("when no lane can clear the door the HOLD stands, unhelped",
          director.clearable_elsewhere("Auto") is None, "crossed anyway")
    check("and a lane with rows but nothing strong on disk is never fetched",
          director.clearable_elsewhere("Auto", try_limit=4) is None,
          "asked a lane it could read")
finally:
    director.diet_shelf = _real_shelf2
    director._shelf_rows_on_disk = _real_disk

_srcDIR = (pathlib.Path(BASE) / "director.py").read_text(encoding="utf-8")
_segDIR = _srcDIR[_srcDIR.index("FRESH-MAP quorum"):]
_segDIR = _segDIR[:_segDIR.index("S-1 graduation")]
check("the crossing runs where the door refuses, not in a log line after it",
      "clearable_elsewhere(" in _segDIR and "clearable" in _segDIR,
      _segDIR[:80].replace("\n", " "))
check("...and the crossed pick goes back through the same door",
      _segDIR.count("fresh_quorum(") >= 3,
      f'{_segDIR.count("fresh_quorum(")} calls in the quorum block')
_bodyCE = _srcDIR[_srcDIR.index("def clearable_elsewhere"):]
_bodyCE = _bodyCE[:_bodyCE.index("\n\ndef ")] if "\n\ndef " in _bodyCE else _bodyCE
check("the crossing reads only rows already on disk",
      "_shelf_rows_on_disk" in _bodyCE and "diet_shelf(" not in _bodyCE,
      _bodyCE[-90:].replace("\n", " "))
_live = _jsD.load(open(os.path.join(BASE, "output", ".forge",
                                    "diet_top10.json"), encoding="utf-8")) \
    if os.path.exists(os.path.join(BASE, "output", ".forge",
                                   "diet_top10.json")) else {}
_real_disk2 = director._shelf_rows_on_disk
try:
    director._shelf_rows_on_disk = lambda niche: list(
        (_live.get("rows") or {}).get(str(niche).lower()) or [])
    _x2 = director.clearable_elsewhere("auto")
    # No assertion that tonight's shelf MUST have somewhere to go: a shift that
    # already spent the strong rows is a real state, and a check that goes red in
    # that state teaches the next run to fake the shelf. What must hold on real
    # bytes is the invariant -- a crossing is only ever a row that clears the door.
    check("a crossing on the live shelf never smuggles in a doomed row",
          _x2 is None or (int((_x2[2] or {}).get("depth", 0)) >= 3
                          and str(_x2[3]).lower() != "auto"),
          f"{_x2[3] if _x2 else ''} {str(_x2[2])[:60] if _x2 else ''}")
finally:
    director._shelf_rows_on_disk = _real_disk2

print("FAILURES:", ", ".join(fails) if fails else
      "none — the channel is wide and every lane is wired")
sys.exit(1 if fails else 0)
