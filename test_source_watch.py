"""Did the machine watch the video it learned the topic from, and does it say so?

The owner's complaint about the old machine was exact: it shipped "justice
getting the title of something that the machine didn't even watch, didn't even
understand the context of and didn't know why it went viral". The watch lane was
built to answer that, and on 2026-12-17 it answered with a lie of its own
making. Two of them, from the same run:

02:34 -- the pick "Car Tricks and Clever Ideas for Easier Maintenance and
Repairs" watched "नुस्ख़े✅🚙Sunroof maintenance के🗿#cartricks", which is a
different film about the same subject. Honest, and it says so.

03:37 -- the pick "recycle Dana marking plastic ki small business ideas"
(5,440,356 views) watched "Notebook Making in Small Industries | Low-Cost
Business Idea": a silent film about notebooks. `shelf_for` had no word-bridging
row, so it returned the shelf's biggest rows anyway -- documented as making sure
"an exact-title miss still gets a watched source" -- and the shift printed
"source watched". The root cause is one key up the chain: `scout_diet.match_videos`
finds the viral video, keeps its view count, and throws away its id, so no pick
has ever carried the address of the thing that earned the views.

Offline, no network, no live state writes: JOJO_STATE_DIR points at a temp dir,
`watch` is stubbed, and `fetch_niche_views` is a fake shelf.

Run: python -X utf8 test_source_watch.py
"""
import json
import os
import shutil
import sys
import tempfile
import types

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

_TMP = tempfile.mkdtemp(prefix="jojo_watch_")
os.environ["JOJO_STATE_DIR"] = _TMP

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import source_watch as SW  # noqa: E402

# The six real pairs this machine has actually written dossiers for, copied from
# output/source_watch/*.json on 2026-12-17 so the law is pinned to their bytes on
# a machine that has no dossiers of its own.
_REAL = [
    ("How to Restore Dents and Dings in Your Car",
     "How to Restore Dents and Dings in Your Car | #autoglase", True),
    ("Car Tricks and Clever Ideas for Easier Maintenance and Repairs",
     "नुस्ख़े✅🚙Sunroof maintenance के🗿#sunroof #maintenance #tips #cartricks",
     True),
    ("Crazy Facts About Animals",
     "ये Animals दोबारा ज़िंदा हो सकतें हैं 😱 | Animals that Scientists can "
     "Revive #shorts", True),
    ("Crazy Facts About Animals",
     "Ladybugs Help Nature! Fun Animal Facts for Kids from National "
     "Geographic Kids", True),
    ("The difference between good and bad mechanics",
     "The difference between good and bad mechanics", True),
    # THE pair the lane got wrong: same shelf, same niche, nothing in common.
    ("recycle Dana marking plastic ki small business ideas",
     "Notebook Making in Small Industries  | Low-Cost Business Idea | #skills",
     False),
]

print("--- what counts as the same subject ---")
for _tp, _ti, _want in _REAL:
    _br = SW.subject_bridge(_tp, _ti, {"business", "idea"})
    check(("PLANTED: " if not _want else "")
          + f"'{_ti[:26]}…' is{' NOT' if not _want else ''} a film about "
            f"'{_tp[:26]}…'", bool(_br) == _want, _br)
check("the notebook pair shares only category furniture, which is not a subject",
      {"busines", "idea"} <= (SW.pair_tokens(_REAL[5][0])
                              & SW.pair_tokens(_REAL[5][1]))
      and not SW.subject_bridge(_REAL[5][0], _REAL[5][1]),
      sorted(SW.pair_tokens(_REAL[5][0]) & SW.pair_tokens(_REAL[5][1])))
check("a plural answers a singular ('ideas' names 'idea')",
      SW.pair_tokens("ideas") == SW.pair_tokens("idea"), SW.pair_tokens("ideas"))
check("PLANTED: a degree word is not a subject (the footage lane says the same)",
      not SW.subject_bridge("Fast ways to fix a squeaky door",
                            "Fast food franchise economics"),
      "an adverb paired two unrelated films")
import storyboard_review as SR  # noqa: E402
_extra = set(SW._PAIR_DEGREE) - set(SR._FLOAT_MODS)
check("the two lanes agree on what a degree word is -- one law, not two owners",
      _extra <= {"low", "high"}, sorted(_extra))

print("--- the shelf: an unrelated film is not a fallback ---")
_SHELF = [
    {"vid": "OWN01", "url": "https://x/watch?v=OWN01", "views": 400,
     "title": "recycle Dana marking plastic ki small business ideas"},
    {"vid": "NB02", "url": "https://x/watch?v=NB02", "views": 9_000_000,
     "title": "Notebook Making in Small Industries | Low-Cost Business Idea"},
    {"vid": "NB03", "url": "https://x/watch?v=NB03", "views": 8_000_000,
     "title": "Business ideas in Kalyug (Part 2)"},
    {"views": 7_000_000,
     "title": "recycle Dana marking plastic, a subject match with no address"},
]
_fake_nv = types.ModuleType("niche_views")
_nv_real = sys.modules.get("niche_views")
sys.modules["niche_views"] = _fake_nv


def _shelf(rows):
    _fake_nv.fetch_niche_views = lambda niche="": list(rows)
    _rep = {}
    return SW.shelf_for("recycle Dana marking plastic ki small business ideas",
                        "business", limit=6, report=_rep), _rep


try:
    _hit, _rep = _shelf(_SHELF)
    check("PLANTED: the pick's own viral film is found on the shelf",
          [r["vid"] for r in _hit] == ["OWN01"], _hit)
    check("and a row with no address is never offered as something to watch",
          "NB04" not in [r.get("vid") for r in _hit]
          and _rep.get("rows_seen") == 4 and _rep.get("rows_read") == 3, _rep)
    _fake_nv.fetch_niche_views = lambda niche="": [_SHELF[0]]
    _one = {}
    check("PLANTED: a one-row shelf cannot call its own words the lane's "
          "vocabulary (the cached 'facts' shelf is this shape)",
          [r["vid"] for r in SW.shelf_for(
              "recycle Dana marking plastic ki small business ideas",
              "business", limit=6, report=_one)] == ["OWN01"]
          and _one.get("frames") == [], _one)
    _hit2, _rep2 = _shelf(_SHELF[1:])
    check("PLANTED: the biggest numbers on the shelf are not a source for this "
          "topic (the 03:37 lie)", _hit2 == [], _rep2)
    check("...and the empty answer says the shelf WAS readable, so the shift "
          "changes the pick instead of stopping",
          _rep2.get("rows_seen") == 3 and _rep2.get("rows_read") == 2
          and _rep2.get("bridged") == 0, _rep2)
    _hit3, _rep3 = _shelf([{k: v for k, v in r.items()
                            if k not in ("url", "vid")} for r in _SHELF[1:]])
    check("a shelf with no addresses at all is still a dark lane, not a bad pick",
          _hit3 == [] and _rep3.get("rows_read") == 0, _rep3)

    print("--- the watch: which film got opened, and what the record says ---")
    _seen = []
    _refuse = set()

    def _fake_watch(url, *, topic="", niche="", model="small", emit=None,
                    timeout=0, source_meta=None):
        _seen.append(url)
        vid = SW.vid_of(url)
        if vid in _refuse:
            return {"vid": vid, "url": url, "status": "unwatched",
                    "topic": topic, "niche": niche,
                    "reason": "YouTube blocks automated access on this video"}
        return {"vid": vid, "url": url, "status": "watched", "topic": topic,
                "niche": niche, "duration": 60.0,
                "speech": vid != "NB02", "words": 0 if vid == "NB02" else 120,
                "views": int((source_meta or {}).get("views") or 0),
                "source_title": str((source_meta or {}).get("title") or ""),
                "pace": {"measured": True, "cuts_per_minute": 31.2,
                         "longest_take_s": 2.1},
                "structure": {"rules": [], "unknown": []},
                "transcript": [{"text": "Sorted plastic fragments go in at "
                                        "five minutes."}]}

    _watch_real = SW.watch
    SW.watch = _fake_watch
    try:
        _d1 = SW.watch_for_pick(
            "recycle Dana marking plastic ki small business ideas", "business",
            sources=[{"vid": "OWN01", "url": "https://x/watch?v=OWN01",
                      "views": 400,
                      "title": "recycle Dana marking plastic ki small business "
                               "ideas"},
                     {"vid": "NB02", "url": "https://x/watch?v=NB02",
                      "views": 9_000_000,
                      "title": "Notebook Making in Small Industries"}],
            tries=3)
        check("PLANTED: the pick's own film leads the queue even at 1/22,000 the "
              "views", _seen and "OWN01" in _seen[0], _seen)
        check("and the dossier records that this WAS the topic's own source",
              _d1.get("pairing") == "own", _d1.get("pairing"))
        check("the pairing survives the write to the dossier file",
              SW.load_dossier("OWN01").get("pairing") == "own",
              os.listdir(os.path.join(_TMP, "source_watch")))
        _seen.clear()
        _refuse.add("OWN01")
        _d2 = SW.watch_for_pick(
            "recycle Dana marking plastic ki small business ideas", "business",
            sources=[{"vid": "OWN01", "url": "https://x/watch?v=OWN01",
                      "views": 400,
                      "title": "recycle Dana marking plastic ki small business "
                               "ideas"},
                     {"vid": "NB02", "url": "https://x/watch?v=NB02",
                      "views": 9_000_000,
                      "title": "Notebook Making in Small Industries"}],
            tries=3)
        _refuse.clear()
        check("a refused fetch falls through to the next row, and the file says "
              "what was tried", [v["vid"] for v in (_d2.get("tried") or [])]
              == ["OWN01", "NB02"], _d2.get("tried"))
        _sl = SW.summary_line("NB02")
        _bf = SW.brief_for_script("NB02")
        _ex = SW.as_excerpt(SW.load_dossier("NB02"))
        check("PLANTED: a same-niche stranger is labelled a substitute, never "
              "just 'watched'", _d2.get("pairing") == "neighbour"
              and "SUBSTITUTE" in _sl, _sl[:90])
        check("the writer is told before it drafts, not after",
              "NOT A FILM ABOUT THE TOPIC" in _bf, _bf.splitlines()[:2])
        check("and the excerpt the evidence seal quotes says the same",
              "shares no subject word" in _ex, _ex[:80])
        # The shape shift 8 actually shipped with: the row the director put at
        # index 0 IS an address, but the subject test calls it a different film.
        _seen.clear()
        _d7 = SW.watch_for_pick(
            "I just made the BIGGEST MISTAKE with my small business", "business",
            sources=[{"vid": "MW07", "url": "https://x/watch?v=MW07",
                      "views": 5_440_372,
                      "title": "Top 20 Best Small Business Ideas for Beginners "
                               "in 2026"}],
            tries=1)
        _x7 = SW.as_excerpt(SW.load_dossier("MW07"))
        check("PLANTED: an address alone never buys the words 'the pick's own "
              "film'", _d7.get("pairing") == "neighbour"
              and "SUBSTITUTE" in SW.summary_line("MW07"),
              (_d7.get("pairing"), SW.summary_line("MW07")[:80]))
        check("and that film is kept as pacing evidence, never as the subject",
              "shares no subject word" in _x7 and "SPOKEN WORDS" in _x7,
              _x7[:80])
        _seen.clear()
        # A shelf of addressed films, none of them about bread: the 03:37 shape.
        _fake_nv.fetch_niche_views = lambda niche="": [
            dict(r) for r in _SHELF[1:3]]
        _d3 = SW.watch_for_pick("why bread dough collapses in the oven",
                                "business", sources=None, tries=3)
        check("a no-bridge shelf stops the watch but NOT the shift "
              "(candidates stay non-zero)",
              _d3.get("status") == "unwatched"
              and int(_d3.get("candidates") or 0) > 0
              and _d3.get("pairing") == "none", _d3)
        check("...and it names the shelf's own vocabulary as the reason",
              "name this subject" in str(_d3.get("reason")),
              _d3.get("reason"))
        _fake_nv.fetch_niche_views = lambda niche="": []
        _d5 = SW.watch_for_pick("why bread dough collapses in the oven",
                                "foodnothing", sources=None, tries=3)
        check("a shelf with no addresses is still reported as a dark lane",
              _d5.get("status") == "unwatched"
              and "video address" in str(_d5.get("reason")), _d5.get("reason"))
        # No `sources` here on purpose: a same-subject film reaches this lane from
        # the shelf, which is the only place the real chain finds one.
        _fake_nv.fetch_niche_views = lambda niche="": [
            {"vid": "SE6U", "url": "https://x/watch?v=SE6U", "views": 78_800_000,
             "title": "नुस्ख़े✅🚙Sunroof maintenance के🗿#cartricks"}]
        _seen.clear()
        _d6 = SW.watch_for_pick(
            "Car Tricks and Clever Ideas for Easier Maintenance and Repairs",
            "auto", sources=None, tries=1)
        check("a different film about the same subject is accepted as itself",
              _d6.get("pairing") == "subject" and "same-subject" in
              SW.summary_line("SE6U"), SW.summary_line("SE6U")[:90])
        _g = SW.graft_into_research({"facts": []},
                                    "Car Tricks and Clever Ideas for Easier "
                                    "Maintenance and Repairs", "SE6U")
        check("the graft carries the pairing into the provenance the file keeps",
              (_g.get("source_watch") or {}).get("pairing") == "subject",
              (_g.get("source_watch") or {}))
    finally:
        SW.watch = _watch_real
finally:
    if _nv_real is None:
        sys.modules.pop("niche_views", None)
    else:
        sys.modules["niche_views"] = _nv_real

print("--- the pick door: an English lane cannot speak a transliterated headline ---")
import content_gen as CG  # noqa: E402
ok, why = CG.headline_language(
    "recycle Dana marking plastic ki small business ideas")
check("PLANTED: tonight's 5.4M-view row is refused at the shelf, naming the word",
      not ok and "ki" in why, why)
for _good in ("skiing tips for beginners", "aurora borealis explained",
              "How to Make Money in India", "Business ideas in Kalyug (Part 2)",
              "5 ways to sear a steak", "What I learned in 30 days"):
    check(f"a real English headline still passes: {_good[:30]}",
          CG.headline_language(_good)[0], CG.headline_language(_good)[1])
check("PLANTED: whole tokens only -- 'skiing' does not contain a postposition",
      CG.headline_language("the best skiing trips")[0])
check("empty and unparsable text abstains rather than refusing",
      CG.headline_language("")[0] and CG.headline_language("🚗💨")[0])

print("--- the chain that carries an address, checked at each link ---")
_sd = open(os.path.join(BASE, "scout_diet.py"), encoding="utf-8").read()
_di = open(os.path.join(BASE, "director.py"), encoding="utf-8").read()
_la = open(os.path.join(BASE, "launcher.py"), encoding="utf-8").read()
_st = open(os.path.join(BASE, "studio_agents.py"), encoding="utf-8").read()
check("the diet row keeps the video it was cut from",
      '"src": {"vid": _vid,' in _sd and _sd.count('"src": {}') == 2,
      _sd.count('"src"'))
check("PLANTED: an empty id gets no fabricated address",
      'if _vid else "")' in _sd and "watch?v=\" + _vid" in _sd)
check("diet_pick carries it up to the evidence dict",
      '"src": dict(((_row.get("demand") or {})' in _di)
check("the shelf prefers a row it can actually open",
      "_strong.sort(key=lambda c: 0 if str(((c[2] or {}).get(\"src\")" in _di,
      "an addressless row must lose the tie")
check("PLANTED: a fresh but addressless snapshot is re-cut, not trusted",
      "_has_addr(_out)" in _di and "addressless" in _di)
check("the directive still hands the address to the crew",
      '"source": dict((_qev or {}).get("src") or {})' in _di
      or '"source": dict((_qev or {}).get("src") or {})' in _di.replace("\n", ""))
check("the scout hand and the ship shift both still pass it",
      '_ctx["source"] = dict(_d.get("source") or {})' in _st
      and "sources=[_d.get(\"source\") or {}]" in _la)

print("--- live bytes, when this machine has them ---")
_p = os.path.join(BASE, "output", ".forge", "diet_top10.json")
if os.path.exists(_p):
    try:
        _d = json.loads(open(_p, encoding="utf-8").read())
        _tops = [str(r.get("topic") or "")
                 for rs in (_d.get("rows") or {}).values() for r in (rs or [])]
        _tops = [t for t in _tops if t]
        _ref = [t for t in _tops if not CG.headline_language(t)[0]]
        check(f"the language law costs the real shelf at most 3 rows in "
              f"{len(_tops)}", len(_ref) <= 3, _ref)
        _add = sum(1 for rs in (_d.get("rows") or {}).values()
                   for r in (rs or []) if ((r.get("demand") or {}).get("src")
                                           or {}).get("vid"))
        print(f"  [info] rows on disk carrying a source address: {_add}"
              f"/{len(_tops)} (0 means every row predates the address law and "
              "the shelf must re-cut before a pick can watch its own film)")
    except Exception as _e:  # noqa: BLE001
        print("  [skip] diet snapshot unreadable:", _e)
else:
    print("  [skip] no diet snapshot on this machine")

_dossiers = os.path.join(BASE, "output", "source_watch")
if os.path.isdir(_dossiers):
    _unbr = []
    for _f in os.listdir(_dossiers):
        try:
            _dd = json.load(open(os.path.join(_dossiers, _f), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        _tp, _ti = str(_dd.get("topic") or ""), str(_dd.get("source_title") or "")
        if _tp and _ti and not SW.subject_bridge(_tp, _ti):
            _unbr.append((_f[:11], _ti[:34], str(_dd.get("pairing") or "")))
    check("no watched dossier claims the topic's own film, or a same-subject "
          "film, that the subject test cannot bridge (the 03:37 class)",
          [v for v in _unbr if v[2] in ("own", "subject")] == [], _unbr)
    check("PLANTED: and every unbridged film on the shelf says so in its own "
          "label -- nothing new may sit there unlabelled",
          sorted(v[0] for v in _unbr
                 if v[2] not in ("own", "subject", "neighbour", "none"))
          == ["4z7yaYQDIAk"],
          _unbr)
else:
    print("  [skip] no watched-source dossiers on this machine")

os.environ.pop("JOJO_STATE_DIR", None)
shutil.rmtree(_TMP, ignore_errors=True)
print("\n" + ("SOURCE WATCH GREEN" if not fails
              else f"SOURCE WATCH RED: {len(fails)} -> {fails[:6]}"))
sys.exit(1 if fails else 0)
