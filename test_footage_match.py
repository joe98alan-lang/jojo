"""B62: the picture must answer the words, and the score must survive.

The owner's complaint: "clips sources are poor, unmatching most of the times
also by the machine." Measured 2026-11-11 in this repo: CLIP is installed and
alive (torch + a 3.4 GB cached model), every candidate IS scored -- and then
the top half was shuffled inside _rank_visually and drawn from at random
again in download_videos. Two dice over one measurement. With 14 ranked
candidates and 2 picks, the best clip aired about 2 times in 7.

The second half of the complaint was unanswerable: 90 gate files and 8 cut
plans carry no score at all. The number was printed and thrown away.

Offline and sandboxed: no vendor call, no download, no real ledger. The
posters are painted here, the scores are planted, and the proof is that the
ranking is now the choice -- the same pool returns the same order every time.
S8 (2026-12-17) adds the subject-gap law with the numbers measured off a
shipped render's own clips; the render half lives in test_storyboard_pipeline.

Run: python test_footage_match.py
"""
import json
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


_TMP = Path(tempfile.mkdtemp(prefix="jojo_footage_"))
os.environ["JOJO_STATE_DIR"] = str(_TMP)

import safe_state  # noqa: E402
import image_engine  # noqa: E402
import visual_matcher  # noqa: E402
from image_engine import (_clean_query, clip_match_of,  # noqa: E402
                          note_clip_matches, print_clip_matches)

_real_ledger = safe_state._GUARD_LEDGER
_real_avail = visual_matcher.available
_real_score = visual_matcher.score_images
safe_state._GUARD_LEDGER = _TMP / "guards.jsonl"


def rows(name=None):
    try:
        with open(safe_state._GUARD_LEDGER, encoding="utf-8") as f:
            _r = [json.loads(ln) for ln in f if ln.strip()]
    except FileNotFoundError:
        return []
    return [r for r in _r if name is None or r.get("name") == name]


print("\n[S1] the query salad the vendor was being asked")
check("a repeated word is asked once",
      _clean_query("washing car phone washing cars your")
      == "washing car phone cars",
      _clean_query("washing car phone washing cars your"))
check("function words go, the picture words stay",
      _clean_query("the man is washing a car in the street")
      == "man washing car street",
      _clean_query("the man is washing a car in the street"))
check("'for sale' survives: it is half a real stock phrase",
      _clean_query("used sofa for sale") == "used sofa for sale",
      _clean_query("used sofa for sale"))
check("a long query is capped, not left to dilute itself",
      len(_clean_query("one two three four five six seven eight").split()) == 6)
check("an empty query stays empty, never raises", _clean_query("") == "")
check("a good query is left alone",
      _clean_query("used sofa frame upholstery")
      == "used sofa frame upholstery")
try:
    _qm = json.load(open(os.path.join(BASE, "output", ".query_memory.json"),
                         encoding="utf-8"))
    _qs = list(_qm.keys()) if isinstance(_qm, dict) else []
    _dirty = [q for q in _qs if _clean_query(q) != q.lower().strip()]
    print(f"   (live query memory: {len(_qs)} queries, "
          f"{len(_dirty)} would be cleaned)")
except Exception as _e:  # noqa: BLE001
    print(f"   (query memory not readable: {_e})")

print("\n[S2] the ranking IS the choice (planted scores, painted posters)")
_ASSETS = _TMP / "assets"
_POSTERS = _ASSETS / ".posters"
_POSTERS.mkdir(parents=True, exist_ok=True)
_SCORES = {1: 0.31, 2: 0.28, 3: 0.19, 4: 0.25, 5: 0.17, 6: 0.22}
_PATH_OF = {}
try:
    from PIL import Image
    import numpy as np
    for _i in _SCORES:
        _p = _POSTERS / f"{_i}.jpg"
        _arr = np.random.randint(180, 256, (256, 256, 3), dtype=np.uint8)
        Image.fromarray(_arr).save(_p, quality=92)
        _PATH_OF[str(_p)] = _SCORES[_i]
    _painted = True
except Exception as _e:  # noqa: BLE001
    _painted = False
    print(f"   (could not paint posters: {_e})")

if _painted:
    _pool = [({"id": _i, "image": f"http://x/{_i}.jpg", "duration": 10},
              "used sofa") for _i in (3, 1, 5, 2, 6, 4)]

    def _fake_score(text, paths):
        if "superhero" in str(text):
            return {p: 0.01 for p in paths}
        return {p: _PATH_OF.get(str(p), 0.0) for p in paths}

    visual_matcher.available = lambda: True
    visual_matcher.score_images = _fake_score
    _sys = image_engine.VideoSourcingSystem(assets_folder=str(_ASSETS))
    _orders = []
    for _ in range(10):
        _ranked, _best = _sys._rank_visually(list(_pool), "used sofa frame",
                                             floor=0.15)
        _orders.append([v["id"] for v, _q in _ranked])
    check("the best-scoring clip comes back FIRST, not in a draw",
          _orders[0][0] == 1, _orders[0])
    check("the whole pool comes back in score order",
          _orders[0] == [1, 2, 4, 6, 3, 5], _orders[0])
    check("PLANTED PROOF: ten runs, one order -- the dice are gone",
          all(o == _orders[0] for o in _orders),
          f"{len(set(tuple(o) for o in _orders))} distinct orders")
    check("the best score is reported honestly", abs(_best - 0.31) < 1e-6,
          _best)
    check("every clip carries its own score",
          all(abs(v.get("match", 0) - _SCORES[v["id"]]) < 1e-6
              for v, _q in _ranked),
          [(v["id"], v.get("match")) for v, _q in _ranked])
    _weak = [({"id": 9, "image": "http://x/9.jpg", "duration": 10}, "q")]
    _PATH_OF[str(_POSTERS / "9.jpg")] = 0.05
    Image.fromarray(np.random.randint(180, 256, (256, 256, 3),
                                      dtype=np.uint8)).save(
        _POSTERS / "9.jpg", quality=92)
    _r9, _b9 = _sys._rank_visually(_weak + list(_pool), "used sofa frame",
                                   floor=0.15)
    check("a sub-floor clip never reaches the front of the line",
          9 not in [v["id"] for v, _q in _r9], [v["id"] for v, _q in _r9])

    print("\n[S3] a dark footage judge is recorded, not called clean")
    visual_matcher.available = lambda: False
    image_engine._RANK_DARK_SEEN.clear()
    _p1, _p2 = str(_TMP / "a.mp4"), str(_TMP / "b.mp4")
    _back = _sys._rerank_downloaded([_p1, _p2], "peel the veneer")
    check("an unavailable judge hands the clips back unchanged",
          _back == [_p1, _p2], _back)
    check("and files ONE record row, not one per line",
          len(rows("sourcing.footage_judge")) == 1
          and rows("sourcing.footage_judge")[0]["mode"] == "record",
          rows("sourcing.footage_judge"))
    _sys._rerank_downloaded([_p1, _p2], "wipe the dust")
    _sys._rerank_downloaded([_p1, _p2], "sell it for forty")
    check("eight lines a video cannot flood the bounded ledger",
          len(rows("sourcing.footage_judge")) == 1,
          len(rows("sourcing.footage_judge")))
    visual_matcher.available = _real_avail
    visual_matcher.score_images = _real_score

print("\n[S4] the score survives the render (the complaint becomes a number)")
_A = str(_TMP / "sofa_1.mp4")
_B = str(_TMP / "sofa_2.mp4")
note_clip_matches([(_A, 0.31), (_B, 0.0)], "peel the loose veneer", "hook")
check("a judged clip's score is readable by file name",
      abs(clip_match_of(_A) - 0.31) < 1e-6, clip_match_of(_A))
check("an unjudged clip reads 0.0 = unmeasured", clip_match_of(_B) == 0.0)
check("a clip that was never judged also reads 0.0, not a crash",
      clip_match_of(str(_TMP / "never.mp4")) == 0.0)
_rep = print_clip_matches(14)
check("the report separates measured from unmeasured",
      "1 unmeasured" in _rep, _rep[:120])
check("and gives the mean of the MEASURED ones only",
      "mean 0.310" in _rep, _rep)
check("the worst line is named, so he can go look at it",
      "peel the loose veneer" in _rep, _rep[-160:])
os.remove(image_engine._match_ledger())
image_engine._MATCH_CACHE.update(stamp=None, map={})
check("with no rows at all the report says the instrument is dark",
      "no footage scores yet" in print_clip_matches(14),
      print_clip_matches(14)[:90])

print("\n[S5] the two dice are out of the code, not just out of the test")
_isrc = open(os.path.join(BASE, "image_engine.py"), encoding="utf-8").read()
check("the pick path takes the best, not a sample",
      "take = _cand[:need]" in _isrc
      and "random.sample(_cand" not in _isrc)
check("the ranker no longer shuffles its own top half",
      "random.shuffle(top)" not in _isrc)
check("every vendor query is cleaned at the one door they all pass",
      "_clean_query(_q)" in _isrc)
_vsrc = open(os.path.join(BASE, "video_engine.py"), encoding="utf-8").read()
check("demonstrations carry source intervals, not an invented CLIP pass",
      '"source_start": start' in _vsrc and '"source_end": end' in _vsrc
      and '"source_sha256": demo["sha256"]' in _vsrc
      and 'pass(>=0.20)' not in _vsrc)
_msrc = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
check("and the owner can read it: python main.py --footage",
      '"--footage"' in _msrc and "print_clip_matches" in _msrc)

print("\n[S6] cosine ranks, it does not judge (measured 2026-12-14)")
# 112 shipped (line, clip) pairs whose cut sheets were verified against their own
# mp4s score median 0.220 against their own sentence; 560 unrelated pairs score
# median 0.204. The distributions sit on top of each other, so any absolute bar
# high enough to matter deletes mostly good footage: 0.25 kills 75% of correct
# clips. These checks fail if anyone re-arms that gun.
_isrc = open(os.path.join(BASE, "image_engine.py"), encoding="utf-8").read()
check("the pre-download floor is the void bar, not a taste bar",
      "_floor = CLIP_VOID_BAR" in _isrc
      and "_floor = (CLIP_STRONG_BAR" not in _isrc
      and "_floor = CLIP_AIR_BAR" not in _isrc,
      "a hard floor above ~0.16 removes correct footage 7x faster than wrong")
check("the rerank keeps by void bar, so 0.22 footage survives",
      "keep = [p for p, s in judged if s >= CLIP_VOID_BAR]" in _isrc
      and "if s >= CLIP_AIR_BAR]" not in _isrc)
check("the measured overlap is recorded where a reader will hit it",
      "CLIP_CORRECT_MEDIAN = 0.220" in _isrc
      and "CLIP_UNRELATED_P90 = 0.252" in _isrc)
check("the pixel index is a fallback, not the picker",
      _isrc.index("paths = self.download_videos(")
      < _isrc.index("paths = self._pool_pixel_clips("),
      "measured: pixel picks scored higher 20/20 and looked better 3/10")
check("and it refuses flat frames before anything else",
      "self._drop_blank_clips(paths, line_text)" in _isrc)
_vsrc2 = open(os.path.join(BASE, "video_engine.py"), encoding="utf-8").read()
check("the cut sheet records a line-scoped score with its provenance",
      "clip_match_for(" in _vsrc2 and '"score_basis"' in _vsrc2
      and '"not-measured")' not in _vsrc2)

# behaviour: a number borrowed from another sentence must not be reported as this
# cut's measurement.
_orig_ledger_fn = image_engine._match_ledger
_led = os.path.join(str(_TMP), "scoped.jsonl")
image_engine._match_ledger = lambda: _led
with open(_led, "w", encoding="utf-8") as _fh:
    _fh.write(json.dumps({"file": "clip_a.mp4", "match": 0.31,
                          "line": "the sentence it was judged against",
                          "judged": True}) + "\n")
check("the same clip, the same sentence: measured",
      image_engine.clip_match_for("x/clip_a.mp4",
                                  "the sentence it was judged against")
      == ("0.31", "measured"),
      str(image_engine.clip_match_for(
          "x/clip_a.mp4", "the sentence it was judged against")))
check("the same clip, a different sentence: other-line, never passed off",
      image_engine.clip_match_for("x/clip_a.mp4",
                                  "something else entirely")[1] == "other-line")
check("a clip the judge never saw: unjudged",
      image_engine.clip_match_for("x/clip_z.mp4", "anything")
      == ("not-measured", "unjudged"))
image_engine._match_ledger = _orig_ledger_fn

print("\n[S7] the demonstration lane asks the ledger too "
      "(measured 2026-12-16, shift 12)")
# A render holds 8 lines, and every one of them binds a clip in
# storyboard_review.bind_line. That lane read the clip index and the pixels and
# never once asked what had already aired -- so the shipped-clip law lived only
# on the stock-download side, and a film of reviewed demonstrations could bind
# an aired shot freely. It did: one reused b-roll clip out of 8 distinct cuts
# made the fatal truth tooth `no_repeat` veto a finished 40-second video AFTER
# the render, and the file was thrown away. Measured against the live ledger,
# 3,810 of 5,174 pool files have aired -- so the ban costs footage that is
# genuinely gone, and keeps 1,364 real choices per line group.
import storyboard_review as SR  # noqa: E402

_LED = os.path.join(str(_TMP), ".clip_history.json")
_VID = str(_TMP / "vid")
os.makedirs(_VID, exist_ok=True)
_CA = os.path.join(_VID, "clip_a.mp4")
_CB = os.path.join(_VID, "clip_b.mp4")
for _f in (_CA, _CB):
    open(_f, "wb").write(b"\x00" * 8)


def _ledger(rows_):
    with open(_LED, "w", encoding="utf-8") as _fh:
        json.dump(rows_, _fh)


_ledger({_CA: {"shipped": True, "topic": "Old Video", "hash": 1},
         _CB: {"shipped": False, "topic": "Old Video", "hash": 2}})
_k, _b = SR._drop_aired([_CA, _CB], "A Brand New Topic")
check("a clip that aired is not offered as a demonstration",
      _k == [_CB] and _b == ["clip_a.mp4"], f"{_k} {_b}")
check("the ban names the clip it refused, for the audit row",
      _b == ["clip_a.mp4"], str(_b))
check("footage that never aired stays a candidate",
      _CB in _k, str(_k))
_ledger({_CA: {"shipped": False, "topic": "Same Topic", "hash": 1}})
_k2, _b2 = SR._drop_aired([_CA], "Same Topic")
check("an unfinished run of the SAME topic keeps its own clips",
      _k2 == [_CA] and not _b2, f"{_k2} {_b2}")
_k3, _b3 = SR._drop_aired([_CA], "Another Topic")
check("footage someone else downloaded but never aired stays available",
      _k3 == [_CA] and not _b3, f"{_k3} {_b3}")
_ledger({_CA: {"shipped": True, "topic": "Same Topic", "hash": 1}})
_k5b, _b5b = SR._drop_aired([_CA], "Same Topic")
check("a clip THIS topic already shipped is refused on a rerun too",
      _k5b == [] and _b5b == ["clip_a.mp4"], f"{_k5b} {_b5b}")

if os.path.exists(_LED):
    os.remove(_LED)
_k4, _b4 = SR._drop_aired([_CA, _CB], "First Video Ever")
check("no ledger at all bans nothing: the first run is clean by fact",
      len(_k4) == 2 and not _b4, f"{_k4} {_b4}")
with open(_LED, "w", encoding="utf-8") as _fh:
    _fh.write("{ broken mid-")
_k5, _b5 = SR._drop_aired([_CA, _CB], "Torn Ledger")
check("a ledger that cannot be read bans everything, never nothing",
      _k5 == [] and len(_b5) == 2, f"{_k5} {_b5}")
# read_json rotates a torn file to .corrupt.1 as its own self-heal, so the
# original path is expected to be gone here.
for _x in (_LED, _LED + ".corrupt.1"):
    if os.path.exists(_x):
        os.remove(_x)

# Wiring: the law runs where the cost is, not where the verdict is printed.
_sr = open(os.path.join(BASE, "storyboard_review.py"), encoding="utf-8").read()
_choose = _sr[_sr.index("def choose_visual("):_sr.index("def card_clip(")]
check("the ban is asked before a single candidate is decoded",
      _choose.index("_aired = _drop_aired(") < _choose.index("stats_for(name)"),
      "pixels are the expensive half of the loop")
check("the pool loop drops an aired clip by name, not by rank",
      "if name in used or name in _ban:" in _choose, _choose[-260:])
check("the refusal is recorded on the bound shot, not only the console",
      'rec["aired_dropped"] = list(_aired)[:6]' in _sr[_sr.index("def bind_line("):],
      "a painted card must not look like an empty pool")
# The refusal reason survives a failed bind; the record does not. Driven with
# the two chooser seams stubbed, because the question here is what the owner
# READS when a line comes back a card, not what ffmpeg costs.
_cz, _ck = SR.choose_visual, SR.card_clip
try:
    SR.choose_visual = lambda *_a, **_k: ([], {}, ["aired_once.mp4"])
    SR.card_clip = lambda *_a, **_k: (None, "card: stub painted nothing")
    _e1 = SR.bind_line({"text": "the line", "claim_type": "opinion"},
                       "Some Topic", "Finance", {"sources": []}, set())[2]
finally:
    SR.choose_visual, SR.card_clip = _cz, _ck
check("the refusal names the aired clips the line could not use",
      bool(_e1) and "aired_once.mp4" in _e1 and "already aired" in _e1, _e1)
SR.choose_visual = lambda *_a, **_k: (
    [("/x/clip_fresh.mp4", "pool:clip_fresh", {"query": "q"})], {},
    ["aired_once.mp4"])
SR.card_clip = lambda *_a, **_k: (None, "card: stub painted nothing")
try:
    _e2 = SR.bind_line({"text": "the line", "claim_type": "opinion"},
                       "Some Topic", "Finance", {"sources": []}, set())[2]
finally:
    SR.choose_visual, SR.card_clip = _cz, _ck
check("available footage is not reported as if it had aired",
      _e2 and "already aired" not in _e2, _e2)

_card = _sr[_sr.index("def card_clip("):_sr.index("def bind_line(")]
check("the painted-card lane is under the same law",
      "_drop_aired([clip, jpg]" in _card,
      "cards are named by their text, so the same line paints the same file")
check("a card that already aired is refused with its reason",
      "already aired in an earlier video" in _card)
check("the shipped-clip law still has ONE owner",
      "VideoSourcingSystem" in _sr[_sr.index("def _drop_aired("):
                                   _sr.index("def choose_visual(")]
      and "clip_history" not in _sr,
      "storyboard_review must not keep a second copy of the ledger")

# A figure a script states twice is ONE fact, not ONE shot -- and it is not a
# reason to refuse a draft. Measured live 2026-12-16 03:34: line 1 said
# "Freelancers earn about $28 an hour", line 3 said "Enter $28 as your hourly
# rate on Upwork", both asked for the card "$28", the second one hit the file the
# first had already bound, and the whole review came back refused with nothing
# rendered. The card lane has to sign the SECOND shot with the line's own words.
import ai_visuals as AV  # noqa: E402
import research_engine as R  # noqa: E402
_lc_real, _st_real, _pages_real = AV.local_card, AV.still_to_clip, SR._live_pages
_bind_real, _file_real, _sbpath_real = SR.bind_line, SR._file, R.storyboard_path


def _paint(text, keyword, niche, out_dir):
    raw = f"{niche}|{text}|{keyword}".lower()
    slug = "".join(c if c.isalnum() else "_" for c in raw)[:48]
    p = os.path.join(_TMP, f"fakecard_{slug}.jpg")
    open(p, "w", encoding="utf-8").write(str(text))
    return p


def _motion(jpg, sec, zoom=1.0):
    c = jpg[:-4] + ".mp4"
    open(c, "w", encoding="utf-8").write("x")
    return c


_Q = [{"quote": "the average freelancer rate is $28 per hour"}]
_L1 = {"text": "Freelancers earn about $28 an hour", "keyword": "Upwork",
       "claim_type": "factual", "support": _Q}
_L3 = {"text": "Enter $28 as your hourly rate on Upwork", "keyword": "Upwork",
       "claim_type": "factual", "support": _Q}
try:
    AV.local_card, AV.still_to_clip = _paint, _motion
    _c1, _w1 = SR.card_clip(_L1, {}, "Money Online", "Finance", set())
    _used = {os.path.basename(_c1)} if _c1 else set()
    _c3, _w3 = SR.card_clip(_L3, {}, "Money Online", "Finance", _used)
    # The painter cannot distinguish signatures: whatever the line asks for, one
    # file comes back, so the guard against a repeated shot has to stay alive
    # under the retry instead of being papered over by it.
    AV.local_card = lambda *a, **k: _paint("same", "same", "Finance", _TMP)
    _cp, _wp = SR.card_clip(_L1, {}, "Money Online", "Finance", set())
    _cd, _wd = SR.card_clip(_L3, {}, "Money Online", "Finance",
                            {os.path.basename(_cp)})
finally:
    AV.local_card, AV.still_to_clip = _lc_real, _st_real
check("a line's own card is the figure it is accountable for",
      _w1 == "card:$28", _w1)
check("a second line on the same figure gets its own card, not a refusal",
      bool(_c3) and _c3 != _c1, f"{_w1} / {_w3}")
check("and the new card says the line's own words, not only the number",
      str(_w3).startswith("card:$28") and len(str(_w3)) > len(str(_w1)), _w3)
check("planted: a card that cannot differ from a bound shot is still refused",
      _cd is None and "repeats a shot already bound" in str(_wd), str(_wd))

# The refusal has to survive its own bookkeeping. Measured the same night: a line
# that bound nothing put a SENTENCE into row["visual"], the footage summary called
# .get() on it, the reviewer raised AttributeError, and the verdict came back
# "machine review could not finish" -- the real, named reason was destroyed and
# the park record said nothing a person could act on.
_SB = os.path.join(_TMP, ".storyboards")
os.makedirs(_SB, exist_ok=True)
open(os.path.join(_SB, "planted-card-film.json"), "w", encoding="utf-8").write(
    json.dumps({"schema": 1, "topic": "Planted Card Film", "niche": "Finance",
                "sources": [{"id": "s1", "url": "https://e.test/a",
                             "text": "x"}],
                "lines": [{"text": "First line", "section": "body",
                           "claim_type": "opinion", "support": []},
                          {"text": "Second line", "section": "body",
                           "claim_type": "opinion", "support": []}]}))


def _stub_bind(line, topic, niche, research, used):
    if str(line.get("text")).startswith("Second"):
        return None, {}, "this line has no footage: every named clip aired"
    return ({"path": os.path.join(_TMP, "clip_real.mp4"), "source": "pool"},
            {"source": "pool"}, None)


try:
    R.storyboard_path = lambda t: Path(_SB) / "planted-card-film.json"
    SR._live_pages, SR._file, SR.bind_line = (lambda *a, **k: {},
                                              lambda *a, **k: None,
                                              _stub_bind)
    _v = SR.review("Planted Card Film", niche="Finance", dry=True,
                   budget_sec=5.0)
finally:
    SR.bind_line, SR._file, SR._live_pages = _bind_real, _file_real, _pages_real
    R.storyboard_path = _sbpath_real
_vrows = (_v.get("checks") or {}).get("lines") or []
check("a line that binds nothing yields a NAMED refusal, never a crash",
      _v.get("ok") is False and "could not finish" not in str(_v.get("why"))
      and "every named clip aired" in str(_v.get("why")), str(_v)[:140])
check("the visual record stays a record and the reason gets its own key",
      len(_vrows) == 2 and all(isinstance(r.get("visual"), dict)
                              for r in _vrows)
      and any("no footage" in str(r.get("visual_error")) for r in _vrows),
      str(_vrows)[:170])
check("the footage summary is still filed for the audit",
      isinstance((_v.get("checks") or {}).get("footage"), dict)
      and _v["checks"]["footage"]["lines"] == 2
      and _v["checks"]["footage"]["real_clips"] == 1,
      str(_v.get("checks", {}).get("footage")))
check("and the summary reads that field defensively, whatever lands in it",
      'isinstance(_v := r.get("visual"), dict)' in _sr,
      "a str in visual must not take the reviewer down again")

# And the backstop that Convicted tonight's film must not be able to fail open.
_qg = open(os.path.join(BASE, "quality_gate.py"), encoding="utf-8").read()
_body = _qg[_qg.index("def _repeat_scan("):_qg.index("def _silence_scan(")]
check("the repeat backstop never returns a verdict it could not measure",
      'return True, [f"' not in _body and "return True, hits" not in _body
      and _body.count("return True, []") == 1,
      "one clean return only: the missing-ledger fact")
_sc = _qg[_qg.index("def _repeat_scan("):_qg.index("def _silence_scan(")]
check("an unreadable ledger reaches the gate as NOT MEASURED, not as a pass",
      "raise RuntimeError" in _sc and "return True, [" not in _sc.replace(
          "return True, []", ""), _sc[-300:])
check("a missing ledger is still honestly clean at the gate",
      "return True, []" in _sc)
with open(_LED, "w", encoding="utf-8") as _fh:
    _fh.write("{ torn under render contention ")
import quality_gate as QG  # noqa: E402
_did_raise = False
try:
    QG._repeat_scan([{"src": _CA}])
except Exception as _eScan:
    _did_raise = "unreadable" in str(_eScan)
check("planted: a torn ledger really does raise, the caller cannot score it",
      _did_raise, "the gate turns a raise into ok=False + NOT MEASURED")
for _x in (_LED, _LED + ".corrupt.1"):
    if os.path.exists(_x):
        os.remove(_x)
check("and the caller files a dark scan as fatal, never as clean",
      'checks["no_repeat"] = {"ok": False' in _qg
      and '_gate_dark("gate.no_repeat"' in _qg,
      "ok=False is what makes no_repeat a MERGE_TRUTH_TOOTH veto")
for _x in (_LED, _LED + ".corrupt.1"):
    if os.path.exists(_x):
        os.remove(_x)

# ------------------------------------------------------------- 2026-12-16 ----
# The shipped cat short (output/ship_cat_1.log) aired SIX painted cards out of
# eight lines, and the footage was sitting on the shelf the whole time. Two rules
# threw it away. (1) The named-referent test compared exact strings: the line says
# "cats", the file is named "cat_clip_stock_footage_6853911.mp4", and pool=0 -- the
# most obvious clip on the machine was invisible to a line about a cat. (2) The
# settle test demanded that a moving picture STOP: a cat walking has a tail step as
# large as its action step (0.078 against 0.081), so every real clip failed
# "picture never settles" and fell through to a card, while a painted card -- which
# never settles either -- is exempt from the rule by name. A rule that only stops
# footage from being used is a rule that paints slideshows.
import subprocess  # noqa: E402
import types  # noqa: E402

_drift = _TMP / "steady_walk.mp4"
_late = _TMP / "still_in_flight.mp4"


def _film(dst, inputs, vf):
    """A real mp4 whose pixels are measured by the reviewer's own sampler.

    Returns (path, why_not) -- the reason travels, so a machine without ffmpeg
    reads as a skip and a broken filter reads as a failure, never as each other.
    """
    if not shutil.which("ffmpeg"):
        return None, "ffmpeg is not on this machine"
    _switch = "-filter_complex" if vf.startswith("[0]") else "-vf"
    _tail = ["-map", "0:v"] if vf.startswith("[0]") else []
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
                       + inputs + [_switch, vf] + _tail
                       + ["-r", "30", "-pix_fmt", "yuv420p", str(dst)],
                       capture_output=True, timeout=300)
    if r.returncode != 0:
        return None, ("ffmpeg exit " + str(r.returncode) + " "
                      + (r.stderr or b"")[-140:].decode("utf-8", "replace"))
    if not dst.is_file() or dst.stat().st_size < 8000:
        return None, "fixture came back at %d bytes" % (
            dst.stat().st_size if dst.is_file() else -1)
    return str(dst), ""


try:
    # Measured here: steps 0.0501 0.0513 0.0467 0.0438 0.0395 0.038 0.0199 --
    # sharpness 1.17 (a drift, not an event), tail 1.07x the median step, and the
    # strict settle test FAILS it. This is what a cat walking looks like.
    _drift_p, _why_a = _film(
        _drift, ["-f", "lavfi", "-i", "smptebars=s=1000x1000:d=5.5"],
        "scale=1400:1400,crop=720:1280,rotate=a=0.12*t:c=black")
    # Same size of change, wrong shape: a picture that only starts jumping at
    # 2.6s and is still jumping at the end. The result it would sign never arrives
    # as a result, so this one must stay refused.
    _late_p, _why_b = _film(
        _late, ["-f", "lavfi", "-i", "color=c=0x303030:s=720x1280:d=5.5",
                "-f", "lavfi", "-i", "color=c=white:s=220x220:d=5.5"],
        "[0][1]overlay=x=60:y=420:enable="
        "'gte(t,2.6)*between(mod(t-2.6,1.0),0,0.5)':shortest=1")
except Exception as _eFilm:  # noqa: BLE001
    _drift_p = _late_p = None
    _why_a = _why_b = repr(_eFilm)

if not _drift_p or not _late_p:
    _no_ffmpeg = not shutil.which("ffmpeg")
    print(("SKIP " if _no_ffmpeg else "FAIL ")
          + f"motion fixtures: {_why_a or _why_b}")
    if not _no_ffmpeg:
        fails.append("the settle-law fixtures could not be rendered")
else:
    _cz2, _cc2 = SR.choose_visual, SR.card_clip
    _LINE = {"text": "A cat walks along the ledge with its tail up.",
             "keyword": "cat ledge", "claim_type": "factual", "support": []}
    try:
        SR.choose_visual = lambda *_a, **_k: (
            [(str(_drift), "pool:steady_walk", {"query": "cat ledge",
                                               "nouns": ["cat", "ledge"]})],
            {"query": "cat ledge"}, [])
        SR.card_clip = lambda *_a, **_k: (None, "card: stub painted nothing")
        _d1, _r1, _e1 = SR.bind_line(_LINE, "Why cats land", "Animals",
                                     {"sources": []}, set())
        SR.choose_visual = lambda *_a, **_k: (
            [(str(_late), "pool:still_in_flight",
              {"query": "cat ledge", "nouns": ["cat", "ledge"]})],
            {"query": "cat ledge"}, [])
        _d2, _r2, _e2 = SR.bind_line(_LINE, "Why cats land", "Animals",
                                     {"sources": []}, set())
    finally:
        SR.choose_visual, SR.card_clip = _cz2, _cc2
    check("a clip that keeps moving at its own rate is bound as footage",
          _d1 is not None and _r1.get("steady_drift") is True
          and _r1.get("settled") is False, (_e1, _r1.get("settled"),
                                            _r1.get("steady_drift")))
    check("and the audit says WHAT it passed, never that the picture stopped",
          "steady rate" in ((_d1 or {}).get("observed", {})
                            .get("observable_result", {}).get("description") or "")
          and "holds to the end" not in ((_d1 or {}).get("observed", {})
                                         .get("observable_result", {})
                                         .get("description") or ""),
          str((_d1 or {}).get("observed", {}))[:120])
    check("the record carries the ratio the verdict was made of",
          _r1.get("event_shape") == "drift"
          and 1.0 <= float(_r1.get("tail_over_median") or 0)
          <= SR.DRIFT_TAIL_TOLERANCE,
          (_r1.get("event_shape"), _r1.get("tail_over_median")))
    check("PLANTED: a change still in full flight at the result is refused",
          _d2 is None and "never settles" in str(_e2), (_e2, _r2.get("settled"),
                                                        _r2.get("tail_over_median")))
    check("PLANTED: a card is not exempted into the same lane by the new rule",
          _d2 is None and "card:" in str(_e2), _e2)

    # ---- 2026-12-17: the reviewer looks at the WHOLE shot, and a window too
    # short to carry a sentence is widened out of real footage or refused. The
    # water-bottle final that drained off the ship queue at 05:06 bound line 3 to
    # 0.55s of picture under a 6.41s sentence -- 0.09x playback, a still image with
    # narration -- because the probe decoded only the first DEMO_ASK_SEC seconds of
    # the clip and then signed whatever window that head gave it.
    _act11 = _TMP / "action_at_11.mp4"
    _short = _TMP / "shot_shorter_than_a_sentence.mp4"
    _creep = _TMP / "moves_below_the_stillness_threshold.mp4"
    _act11_p, _why_l = _film(
        _act11, ["-f", "lavfi", "-i", "color=c=0x202020:s=720x1280:d=14",
                 "-f", "lavfi", "-i", "color=c=white:s=260x260:d=14",
                 "-x264-params", "keyint=1"],
        "[0][1]overlay=x=80:y=500:enable='gte(t,11)':shortest=1")
    _short_p, _why_t = _film(
        _short, ["-f", "lavfi", "-i", "color=c=0x202020:s=720x1280:d=1.4",
                 "-f", "lavfi", "-i", "color=c=white:s=260x260:d=1.4",
                 "-x264-params", "keyint=1"],
        "[0][1]overlay=x=80:y=500:enable='gte(t,0.7)':shortest=1")
    _creep_p, _why_c = _film(
        _creep, ["-f", "lavfi", "-i", "color=c=0x202020:s=720x1280:d=6"],
        "geq=lum='clip(p(X,Y)+5*T,0,255)':cb=128:cr=128")
    if not _act11_p or not _short_p or not _creep_p:
        print(f"FAIL widen-law fixtures: {_why_l or _why_t or _why_c}")
        fails.append("the widen-law fixtures could not be rendered")
    else:
        _cz9, _cc9 = SR.choose_visual, SR.card_clip
        try:
            SR.card_clip = lambda *_a, **_k: (None, "card: stub painted nothing")
            SR.choose_visual = lambda *_a, **_k: (
                [(str(_act11_p), "pool:action_at_11",
                  {"query": "cat ledge", "nouns": ["cat", "ledge"]})],
                {"query": "cat ledge"}, [])
            _d9, _r9, _e9 = SR.bind_line(_LINE, "Why cats land", "Animals",
                                         {"sources": []}, set())
            SR.choose_visual = lambda *_a, **_k: (
                [(str(_short_p), "pool:short_shot",
                  {"query": "cat ledge", "nouns": ["cat", "ledge"]})],
                {"query": "cat ledge"}, [])
            _d8, _r8, _e8 = SR.bind_line(_LINE, "Why cats land", "Animals",
                                         {"sources": []}, set())
            SR.choose_visual = lambda *_a, **_k: (
                [(str(_creep_p), "pool:creep",
                  {"query": "cat ledge", "nouns": ["cat", "ledge"]})],
                {"query": "cat ledge"}, [])
            _d7, _r7, _e7 = SR.bind_line(_LINE, "Why cats land", "Animals",
                                         {"sources": []}, set())
        finally:
            SR.choose_visual, SR.card_clip = _cz9, _cc9
        _w9 = None if _d9 is None else round(_d9["end"] - _d9["start"], 3)
        _res9 = -1.0
        if _d9 is not None:
            _res9 = float(_d9.get("observed", {}).get(
                "observable_result", {}).get("at", -1.0))
        check("an action at 11s of a 14s shot is measured at all, not reported "
              "as a dead clip", _d9 is not None and _d9["end"] > 6.0,
              (_e9, _d9 and (_d9["start"], _d9["end"])))
        check("PLANTED: the window is widened with real footage to the floor the "
              "line needs, and the audit says it happened",
              _w9 is not None and _w9 >= SR.DEMO_WINDOW_MIN - 0.001
              and isinstance(_r9.get("widened"), list), (_w9, _r9.get("widened")))
        check("PLANTED: footage that cannot fill a sentence is refused, not signed "
              "to crawl under it", _d8 is None and "fills at most" in str(_e8),
              str(_e8)[:150])
        check("no signed window may be played slower than the rate floor",
              _d9 is not None and float(_d9["min_rate"]) >= SR.DEMO_RATE_FLOOR,
              _d9 and _d9["min_rate"])
        check("the audit says how many seconds of sentence the shot buys",
              float(_r9.get("fills_sec") or 0) >= SR.LINE_SEC_LO * 2,
              _r9.get("fills_sec"))
        check("widening takes seconds from the footage, never from where the "
              "result is claimed to land",
              _res9 >= _r9["action_step"][1] - SR.RESULT_EARLY_MAX,
              (_res9, _r9["action_step"]))
        check("PLANTED: a widened window is judged by the pixels inside it, not by "
              "the clock -- sub-threshold creep is refused as a still",
              _d7 is None and "sampled intervals" in str(_e7)
              and "a still for most of the line" in str(_e7), str(_e7)[:160])
        _m7 = str(_e7)
        _tok7 = (_m7[:_m7.find(" sampled")].rsplit(" ", 1)[-1]
                 if " sampled" in _m7 else "")
        check("the refusal names the intervals it actually measured",
              "/" in _tok7 and _tok7.split("/")[1].isdigit()
              and int(_tok7.split("/")[1]) >= 4, _tok7)
        check("while the clip that genuinely keeps moving is widened and bound",
              _d1 is not None
              and round(_d1["end"] - _d1["start"], 2) >= SR.DEMO_WINDOW_MIN - 0.01,
              _d1 and (_d1["start"], _d1["end"]))
        _srs = Path(SR.__file__).read_text(encoding="utf-8")
        check("the scan span is the whole playable clip, up to the scan ceiling",
              "length = min(dur, DEMO_SCAN_SEC)" in _srs, "")
        check("the three new numbers are inside the ruler, so a receipt signed "
              "before them is not read as a pass",
              all(f'"{_k}"' in _srs.split("RULER = hashlib")[1].split("}[")[0]
                  for _k in ("DEMO_SCAN_SEC", "DEMO_WINDOW_MIN",
                             "DEMO_RATE_FLOOR"))
              and '"binder": "window-shift-v9' in _srs, "")

    # (1) the plural law, at the door where it is decided.
    def _lex(*words):
        _out = set()
        for _w in words:
            _out |= SR._lemma(_w)
        return _out

    _named = SR._referents(SR._stem("cat_clip_stock_footage_6853911.mp4"),
                           _lex("cats", "tails"))
    check("a clip named in one number answers a line spoken in the other",
          _named == 1, f"{_named} referents, expected the cat and nothing else")
    check("PLANTED: both numbers of both words count, so a plural line can name "
          "a plural file",
          SR._referents(SR._stem("cat_clips_stock_footage_2.mp4"),
                        _lex("cat", "clips")) == 2,
          SR._referents(SR._stem("cat_clips_stock_footage_2.mp4"),
                        _lex("cat", "clips")))
    check("and the inflection closes both ways: studies names a study",
          SR._referents(SR._stem("study_notes_laptop_7.mp4"), _lex("studies")) == 1,
          SR._referents(SR._stem("study_notes_laptop_7.mp4"), _lex("studies")))
    check("PLANTED: a word the line never says still names nothing",
          SR._referents(SR._stem("email_newsletter_laptop_1.mp4"),
                        _lex("cats", "tails")) == 0,
          SR._referents(SR._stem("email_newsletter_laptop_1.mp4"),
                        _lex("cats", "tails")))
    _shelf = _TMP / "shelf"
    (_shelf / "assets" / "videos").mkdir(parents=True, exist_ok=True)
    (_shelf / "assets" / "videos" / "cat_clip_stock_footage_9.mp4").write_bytes(b"")
    _fake_ci = types.ModuleType("clip_index")
    _fake_ci.search = lambda *a, **k: [("cat_clip_stock_footage_9.mp4", 0.4)]
    _fake_ci.stats_for = lambda *a, **k: {}
    _saved_ci = sys.modules.get("clip_index")
    _base_real = SR.BASE
    sys.modules["clip_index"] = _fake_ci
    SR.BASE = _shelf
    try:
        _pl = SR.choose_visual(
            {"text": "Tailless cats still right themselves in the air."},
            {"sources": []}, set(), "Animals",
            topic="Why a cat always lands on its feet")[0]
        SR.choose_visual = _cz2
        _pl_none = SR.choose_visual(
            {"text": "The balance improves after one slow quarter."},
            {"sources": []}, set(), "Animals",
            topic="Why a cat always lands on its feet")[0]
    finally:
        SR.BASE = _base_real
        SR.choose_visual = _cz2
        if _saved_ci is None:
            sys.modules.pop("clip_index", None)
        else:
            sys.modules["clip_index"] = _saved_ci
    check("PLANTED: the pool sees a cat clip for a line that says only 'cats'",
          len(_pl) == 1 and "cat_clip_stock" in _pl[0][0], _pl)
    check("and an unrelated line gets no footage from the cat shelf",
          _pl_none == [], _pl_none)

# --------- 2026-12-16 c: a filename may not vouch for itself ------------------
# Measured live the same night in output/ship_wing_1.log, on the film that
# shipped: the line "Tests showed a 787 wing can flex 26 ft upward before
# breaking" was bound to `business_growth_graph_34648117.mp4` with
# "referent=2". The two referents were "business" and "growth" -- words the line
# never says, which `subject_for` had put in its query because the ARCHIVE's
# filenames say them. The chooser was asking a shelf label whether a shelf clip
# belonged, and the finished file's own CLIP audit answered no (0.18 to its own
# words, 0.27 belonging to another line). Authorization now comes from the line;
# the query only ranks.
_WING_LINE = {"text": "Tests showed a 787 wing can flex 26 ft upward before "
                      "breaking.", "claim_type": "factual", "support": []}
_WING_TOPIC = "Why airplane wings bend in turbulence"


def _shelf_with(names, subj, line=None, topic=None):
    """A pool that owns exactly `names`, and a `subject_for` that answers with
    the shelf's own phrase. Returns the chooser's pool list."""
    _sh = _TMP / "shelf_wing"
    (_sh / "assets" / "videos").mkdir(parents=True, exist_ok=True)
    for _n in names:
        (_sh / "assets" / "videos" / _n).write_bytes(b"")
    _ci = types.ModuleType("clip_index")
    _ci.search = lambda *a, **k: [(n, 0.25) for n in names]
    _ci.stats_for = lambda *a, **k: {}
    _old_ci, _old_base = sys.modules.get("clip_index"), SR.BASE
    import filmable as _film_mod
    _old_subj = getattr(_film_mod, "subject_for", None)
    sys.modules["clip_index"] = _ci
    SR.BASE = _sh
    try:
        _film_mod.subject_for = lambda t: dict(subj)
        return SR.choose_visual(line or _WING_LINE, {"sources": []}, set(),
                                "Facts",
                                topic=topic or _WING_TOPIC)[0]
    finally:
        SR.BASE = _old_base
        if _old_ci is None:
            sys.modules.pop("clip_index", None)
        else:
            sys.modules["clip_index"] = _old_ci
        if _old_subj is not None:
            _film_mod.subject_for = _old_subj


_SHELF_SUBJ = {"subject": "business growth chart upward",
               "query": "business growth chart upward",
               "nouns": ["tests", "wing", "flex", "upward"]}
_pool_chart = _shelf_with(["business_growth_graph_34648117.mp4"], _SHELF_SUBJ)
check("PLANTED: a revenue chart is not bound under a sentence about a wing",
      _pool_chart == [], _pool_chart)
_pool_wing = _shelf_with(["wing_flex_test_rig_1.mp4"], _SHELF_SUBJ)
check("while a clip the line itself names is still bound",
      len(_pool_wing) == 1 and "wing_flex_test_rig" in _pool_wing[0][0],
      _pool_wing)
_pool_both = _shelf_with(["business_growth_graph_34648117.mp4",
                          "wing_flex_test_rig_2.mp4"], _SHELF_SUBJ)
check("and the chart is dropped from the ladder rather than ranked under it",
      len(_pool_both) == 1 and "wing_flex_test_rig_2" in _pool_both[0][0],
      _pool_both)
_cz3 = open(os.path.join(BASE, "storyboard_review.py"),
            encoding="utf-8").read()
_pick = _cz3[_cz3.index("def choose_visual("):_cz3.index("def card_clip(")]
check("PLANTED: the witness set and the ranking set are different objects",
      "_referents(_s, say_auth)" in _pick and "_referents(_s, say_rank)" in _pick,
      "one set means the query authorises again")
check("and the query words never enter the authorising set",
      "say_rank |= _lemma(_w)" in _pick
      and "say_auth |= _lemma(_w)" in _pick
      and _pick.index("for _w in qwords") > _pick.index("say_auth = set()"),
      "qwords must rank, not authorise")

# The other half of the same night: what the finished film said about its own
# weak line. The render's CLIP audit measured 0.18 for line 2 and printed the
# picture as belonging to caption 7 -- and the only thing that reached the
# record was the string "warned, shipped anyway". A receipt that cannot name the
# file it is warning about is a note to self, not evidence.
_ve = open(os.path.join(BASE, "video_engine.py"), encoding="utf-8").read()
_a0 = _ve.index("Footage cross-match")
_weak = _ve[_ve.index("elif weak:", _a0):_ve.index('print(f"  Semantic audit',
                                                  _ve.index("else:", _a0))]
check("PLANTED: the weak-line warning names the clip it is warning about",
      "cut_plan" in _weak and "src" in _weak and "line {" in _weak, _weak[:160])
check("and the receipt carries the relative-score flags, not just the numbers",
      "confused=" in _weak and "_LSA.get(\"confused\")" in _weak, _weak[-260:])
check("it still refuses to claim what the audit cannot say",
      "not demonstration verification" in _weak.lower()
      and "report_clips" not in _weak, "an instruction nobody runs is not a fix")
check("and an abstain is still filed as unmeasured, never as clean",
      'render.footage_cross_match' in _ve
      and 'NOT MEASURED' in _ve and "filed as unknown" in _ve,
      str(_ve.count('NOT MEASURED')))

# --------- 2026-12-17: a degree word is not a thing the line showed -----------
# The bytes are output/_ship_run4.log. The film was the car source watched at
# 02:34; its opening line was "Stuck radiator hose can waste 30 minutes fast."
# and the pool answered `fast_coding_screen_39359745.mp4` with referent=1. One
# referent, and it was the word "fast" -- an adverb about HOW LONG something
# takes, which every clip in the library is some degree of. The viewer got a
# programmer for two seconds at the head of a car-maintenance short, which is
# the same class of lie the 2026-12-16 section above retired, arriving through
# the one door that section left open: a shared word that names no object.
#
# The pixel veto could not do this job. Measured on this render's own eight
# cuts, `fast_coding_screen` scored +0.028 and the staple-remover card +0.019,
# against SELF_GAP_FLOOR = 0.06 -- it ranks the defect correctly and cannot
# fire on it, so the lexical door is the one with teeth.
_CAR_LINE = {"text": "Stuck radiator hose can waste 30 minutes fast.",
             "claim_type": "factual", "support": []}
_CAR_TOPIC = "Car Tricks and Clever Ideas for Easier Maintenance and Repairs"
#: `subject_for`'s answer for that shelf, from the same shelf-label behaviour the
#: 2026-12-16 section pinned: the query names the file, so it ranks it first.
_CAR_SUBJ = {"subject": "fast coding screen typing programmer",
             "query": "fast coding screen typing",
             "nouns": ["radiator", "hose", "minutes", "filter"]}


def _lset(*words):
    """Every lemma of every word, the way the chooser folds them."""
    _o = set()
    for _w in words:
        _o |= SR._lemma(_w)
    return _o


_pool_screen = _shelf_with(["fast_coding_screen_39359745.mp4"], _CAR_SUBJ,
                           line=_CAR_LINE, topic=_CAR_TOPIC)
check("PLANTED: a shared adverb no longer buys a clip for the opening frame",
      _pool_screen == [], _pool_screen)
_pool_pair = _shelf_with(["fast_coding_screen_39359745.mp4",
                          "radiator_hose_clamp_release_4.mp4"], _CAR_SUBJ,
                         line=_CAR_LINE, topic=_CAR_TOPIC)
check("and the hose clip takes the whole slot instead of sharing it",
      len(_pool_pair) == 1 and "radiator_hose_clamp_release_4" in _pool_pair[0][0],
      _pool_pair)
_pool_fryer = _shelf_with(["fast_food_fryer_pour_1.mp4"],
                          {"subject": "commercial kitchen fryer oil",
                           "query": "commercial kitchen fryer",
                           "nouns": ["oil", "fryer", "food"]},
                          line={"text": "Cold oil in a fast food fryer needs "
                                        "12 minutes to reach temperature.",
                                "claim_type": "factual", "support": []},
                          topic="Restaurant tricks that save a shift")
check("a degree word that is not the only bridge still leaves the clip standing",
      len(_pool_fryer) == 1 and "fast_food_fryer" in _pool_fryer[0][0],
      _pool_fryer)
check("PLANTED: the clip was never removed from the library, only its claim to "
      "this line",
      SR._referents(SR._stem("fast_coding_screen_39359745.mp4"),
                    _lset("fast", "hose", "radiator")) == 1
      and "fast" in SR._FLOAT_MODS,
      "authority was deleted by making the bridge invisible, not by refusing it")
#: A noun in the float list would blind the lane for that noun, so the list is
#: held to adjectives and adverbs of degree by naming what must never appear.
_nouns_in_float = [_w for _w in ("oil", "car", "hose", "wing", "cat", "filter",
                                 "chart", "money", "tire", "fryer", "engine")
                   if _w in SR._FLOAT_MODS]
check("PLANTED: no object is ever excused as a degree word",
      not _nouns_in_float, _nouns_in_float)
_pick2 = _cz3[_cz3.index("def choose_visual("):_cz3.index("def card_clip(")]
check("PLANTED: ranking keeps the degree word, so the pool still sorts",
      "say_auth -= _deg" in _pick2 and "say_rank -= " not in _pick2,
      _pick2[_pick2.index("_deg"):][:80] if "_deg" in _pick2 else "no _deg")
check("and authority is emptied before any candidate is read",
      0 < _pick2.index("say_auth -= _deg") < _pick2.index(
          "_overlap = _referents(_s, say_auth)"),
      "the float words were subtracted after the test, which tests nothing")

# --------- 2026-12-16 b: a card paints a SUBJECT, never a sentence fragment ----
# Measured on the shipped Space Shuttle Atlantis short and the cat short: the
# painted cards read "Why do cats always" and "Display an X ray". Both come from
# `card_clip` taking the FIRST FOUR TOKENS of the script line and then cutting the
# result at 26 characters -- so the card printed the words that hold a question
# together, and sliced a word in half, on a frame the viewer stares at for 5
# seconds. Captions already print the sentence; a card repeats a fragment of it.
import re as _re4

_card_sig = []


def _fake_local_card(text="", keyword="", niche="", out_dir=None):
    _card_sig.append(str(text or ""))
    p = _TMP / f"card_{len(_card_sig)}.jpg"
    p.write_bytes(b"\xff\xd8" + b"c" * 9000)
    return str(p)


def _fake_still(jpg, dur=7.0, zoom=1.0):
    p = _TMP / (Path(jpg).stem + ".mp4")
    p.write_bytes(b"y" * 9000)
    return str(p)

import ai_visuals as _AV
_lc_real, _st_real = _AV.local_card, _AV.still_to_clip
_AV.local_card, _AV.still_to_clip = _fake_local_card, _fake_still
try:
    _head = SR._card_head("Why do cats always land on their feet?")
    check("PLANTED: a question line paints no question word",
          "why" not in _head.lower() and "do" not in _head.lower(), _head)
    check("and it paints the cat, which is the thing on screen",
          "cats" in _head.lower(), _head)
    _instr = SR._card_head("Display an X ray of the cat skeleton")
    check("PLANTED: an instruction line paints no instruction verb",
          "display" not in _instr.lower(), _instr)
    check("and a one-letter subject letter survives", _instr.startswith("X ray"),
          _instr)
    _long = SR._card_head("Space Shuttle Atlantis launched on STS 27 in 1988")
    check("PLANTED: the 26-character budget is spent on whole words",
          all(_w in _re4.findall(r"[A-Za-z0-9$%.,]+",
                                 "Space Shuttle Atlantis launched on STS 27 in 1988")
              for _w in _long.split()), _long)
    check("so no card ever ends inside a word",
          not _long.endswith("Atla") and len(_long) <= 26, _long)
    check("PLANTED: a figure card keeps its figure",
          SR._card_head("$28") == "$28", SR._card_head("$28"))

    _card_sig.clear()
    _cp, _cw = SR.card_clip(
        {"text": "Why do cats always land on their feet?", "keyword": None,
         "section": "hook"}, [], "Why a cat always lands on its feet",
        "Animals", set())
    check("the starved line still gets a card", bool(_cp), str(_cw)[:90])
    check("PLANTED: what the painter was handed names no question word",
          _card_sig and not set("why do on their".split())
          & {w.lower() for w in _card_sig[0].split()}, _card_sig[:1])
    check("PLANTED: and the card is signed as a subject, not a head-cut",
          _card_sig and "cats" in _card_sig[0].lower(), _card_sig[:1])
    _card_sig.clear()
    SR.card_clip({"text": "Freelancers earn about $28 an hour.",
                  "keyword": None,
                  "support": [{"quote": "Freelancers earn about $28 an hour"}]},
                 [], "Freelance cash flow", "Money Online", set())
    check("a cited figure still beats the words around it",
          _card_sig and _card_sig[0].startswith("$28"), _card_sig[:1])
finally:
    _AV.local_card, _AV.still_to_clip = _lc_real, _st_real

# --------- 2026-12-17 d: a shared word is not the same picture -----------------
# Measured on the shipped bytes of output/best_mechanic_seriously_20261217_000624.
# The line "an oil change shouldn't take three hours" was answered with
# `pouring_olive_oil_10432073.mp4` -- a frying pan -- because the word "oil" is
# in both the filename and the sentence, which is exactly what _referents
# authorises. Every absolute CLIP number in the machine passed it: cut QA never
# saw the sentence (inspect_cut dropped line_text, so check_semantic could not
# run), the finished-file cross_match scored all 8 lines 0.209-0.323 against a
# 0.20 floor, and the cut sheet printed clip_score "not-measured", score_basis
# "unjudged". What separates the pan from the clips that belonged is RELATIVE:
# score the same frames against the subject the file itself names.
#     pouring_olive_oil   own 0.342  line 0.258   gap +0.084   <-- the pan
#     small_business_shop own 0.239  line 0.285   gap -0.046
#     stopwatch_fast_time own 0.275  line 0.260   gap +0.015
#     the other five                    gap -0.046 .. +0.027
print("\n[S8] a clip that pictures its own name better than the line is refused")
_OIL_LINE = {"text": "Confirm the job's expected duration; an oil change "
                     "shouldn't take three hours.", "claim_type": "factual",
             "support": []}
_OIL_SUBJ = {"subject": "car repair garage", "query": "garage car repair",
             "nouns": ["oil", "change", "hours", "duration", "job"]}
_GAP_TABLE = {"pouring olive oil": {"own": 0.342, "line": 0.258},
              "oil change garage": {"own": 0.239, "line": 0.285}}
_real_load = visual_matcher._load
_real_frames = visual_matcher._extract_frames


def _gap_score_images(text, paths):
    """Planted CLIP: which caption a frame answers, keyed by the clip the frame
    was cut from, so the two sides of one clip can be set independently."""
    _txt = str(text).lower()
    _out = {}
    for _p in paths:
        _row = 0.20
        _seen = str(_p).lower().replace("_", " ")
        for _subject, _v in _GAP_TABLE.items():
            if _subject in _seen:
                _row = _v["own"] if _txt.startswith("a video of") else _v["line"]
        _out[_p] = _row
    return _out


visual_matcher.available = lambda: True
visual_matcher._load = lambda: True
visual_matcher._extract_frames = lambda path, n=3: [str(path) + ".f0.jpg"]
visual_matcher.score_images = _gap_score_images
try:
    _oil = _shelf_with(["pouring_olive_oil_10432073.mp4"], _OIL_SUBJ,
                       line=_OIL_LINE, topic="best mechanic seriously")
    check("PLANTED: the pan is not bound under a sentence about an oil change",
          _oil == [], _oil)
    _garage = _shelf_with(["oil_change_garage_204481.mp4"], _OIL_SUBJ,
                          line=_OIL_LINE, topic="best mechanic seriously")
    check("while the clip that answers the line is still bound",
          len(_garage) == 1 and "oil_change_garage" in _garage[0][0], _garage)
    check("and the bound clip carries its measured gap on the card",
          _garage and "gap=-0.046" in _garage[0][1], _garage and _garage[0][1])
    _both = _shelf_with(["pouring_olive_oil_10432073.mp4",
                         "oil_change_garage_204482.mp4"], _OIL_SUBJ,
                        line=_OIL_LINE, topic="best mechanic seriously")
    check("PLANTED: on a two-clip shelf the pan is dropped, not ranked second",
          len(_both) == 1 and "oil_change_garage_204482" in _both[0][0], _both)
    _gap_real = visual_matcher.self_report_gap(
        _OIL_LINE["text"], "x/pouring_olive_oil_10432073.mp4")
    check("the gap is the measured number, with both sides named",
          _gap_real == {"own": 0.342, "line": 0.258, "gap": 0.084,
                        "subject": "pouring olive oil"}, _gap_real)
    check("PLANTED: a file named in digits alone abstains instead of guessing",
          visual_matcher.self_report_gap(_OIL_LINE["text"], "x/3996894.mp4")
          is None)
    visual_matcher.available = lambda: False
    check("no model means no opinion, never a borrowed pass or a invented fail",
          visual_matcher.self_report_gap(_OIL_LINE["text"],
                                         "x/pouring_olive_oil_1.mp4") is None)
    # A picture the run named itself cannot be "a better picture of another
    # subject": the question compares a quote with itself. Measured 2026-12-17
    # on the live ship shift, where this veto -- gap 0.083 on a 0.06 floor --
    # killed a film that had cleared research, script, voice and seven cuts.
    _bed_line = ('A senior "person of good fortune" sets up the '
                 "couple's wedding bed")
    _bed_cut = ("output/.sights/card_fit1_culture_person_good_fortune_"
                "person_good_for_96028774_7.0s_z0.34.mp4")
    _bed_words = visual_matcher._stem_words(_bed_cut)
    check("the cut that killed the shift was named from its own line",
          visual_matcher._named_by_the_line(_bed_line, _bed_words), _bed_words)
    check("PLANTED: a clip somebody else named is still asked the question",
          not visual_matcher._named_by_the_line(
              _OIL_LINE["text"],
              visual_matcher._stem_words("x/pouring_olive_oil_10432073.mp4")),
          visual_matcher._stem_words("x/pouring_olive_oil_10432073.mp4"))
    check("PLANTED: the lane tag does not hide a card painted for another line",
          not visual_matcher._named_by_the_line(
              "the bride wears red on the morning",
              visual_matcher._stem_words(
                  "card_fit1_culture_wedding_couple_96028774.mp4")),
          visual_matcher._stem_words("card_fit1_culture_wedding_couple.mp4"))
    _vm_src = open(os.path.join(BASE, "visual_matcher.py"),
                   encoding="utf-8").read()
    check("and the abstention is asked before a frame is ever pulled",
          _vm_src.index("if _named_by_the_line(")
          < _vm_src.index("tmps = _extract_frames(video_path, n=frames)"),
          "ordering of the name question and the frame work")
    check("the floor was set by the measured gap, not by taste",
          abs(visual_matcher.SELF_GAP_FLOOR - 0.06) < 1e-9,
          visual_matcher.SELF_GAP_FLOOR)
    _sr_src = open(os.path.join(BASE, "storyboard_review.py"),
                   encoding="utf-8").read()
    _ve_src = open(os.path.join(BASE, "video_engine.py"),
                   encoding="utf-8").read()
    check("PLANTED: the veto lives at the binder AND at the render",
          "self_report_gap" in _sr_src[_sr_src.index("def choose_visual("):
           _sr_src.index("def card_clip(")]
          and "belongs to another subject" in _ve_src,
          "one call site can be deleted, two cannot")
    check("PLANTED: the cut audit is handed the sentence it judges",
          "check_cut(path, dur, line_text)"
          in open(os.path.join(BASE, "qa_engine.py"),
                  encoding="utf-8").read(), "inspect_cut swallowing line_text")

    # --------- 2026-12-17 e: an unjudged pairing is not a clean file ----------
    # Measured across the 22 cut sheets on disk: 176 aired rows, 24 carrying any
    # CLIP number at all. The water-bottle film the owner rejected for airing a
    # gift bag under a water-bottle line reported score_basis "unjudged" 8/8 and
    # a PASS receipt with fatal []. The judge is not missing here (torch +
    # transformers import, GPU, model cached), it simply never looked at what
    # aired. So the veto is on the abstention, never on the cosine: measured on
    # those same bytes, "Fill 20-liter jars with filtered water" scored 0.254 and
    # "A gift bag of branded mugs sits on a desk" scored 0.261 on the same clip.
    # A bar cannot see this defect; only looking can.
    print("\n[S9] a picture nobody compared with its sentence cannot ship")
    import quality_gate as _QG
    visual_matcher.available = lambda: True
    _row = lambda i, basis, score: {"line": i, "clip": f"c{i}.mp4",
                                    "query": "water bottle refill station",
                                    "clip_score": score, "score_basis": basis}
    _unjudged = [_row(i, "unjudged", "not-measured") for i in range(8)]
    _air = [_row(i, "measured-air", "0.243") for i in range(8)]
    _r = _QG.pairing_floor("", rows=_unjudged)
    check("the archived shape of the rejected film fails the door",
          _r["ok"] is False and _r["unjudged"] == 8, str(_r)[:120])
    check("every row judged against its own line passes it",
          _QG.pairing_floor("", rows=_air)["ok"] is True, "")
    check("PLANTED: a number borrowed from another line is not this pairing",
          _QG.pairing_floor("", rows=[_row(0, "other-line", "0.301")]
                           + _air[1:])["ok"] is False, "")
    check("PLANTED: a basis this gate has never heard of fails closed",
          _QG.pairing_floor("", rows=[_row(0, "human-eyeball", "0.44")]
                           + _air[1:])["ok"] is False, "")
    check("PLANTED: a flat frame is refused by the one bar that is earned",
          _QG.pairing_floor("", rows=[_row(0, "measured-air", "0.06")]
                           + _air[1:])["ok"] is False, "")
    _flat = _QG.pairing_floor("", rows=[_row(0, "measured-air", "0.06")]
                              + _air[1:])
    check("and it says which bar it fell under", "0.14" in _flat["detail"],
          _flat["detail"][:90])
    check("no cut sheet is not a pass",
          _QG.pairing_floor(os.path.join(BASE, "output",
                                         "definitely_not_a_run_final.mp4")
                            )["ok"] is False, "")
    visual_matcher.available = lambda: False
    _dark = _QG.pairing_floor("", rows=_unjudged)
    visual_matcher.available = lambda: True
    check("a dark instrument reports itself instead of parking the channel",
          _dark["ok"] is True and "unavailable" in _dark["detail"],
          _dark["detail"][:90])
    _drift = _QG.pairing_floor("", rows=_air, script=[
        {"text": "Pick a corner with a sink and a door."} for _ in range(8)])
    check("query drift is counted and recorded, never a surprise veto",
          _drift["ok"] is True and _drift["drift"] == 8, str(_drift)[:110])
    _main_src = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    _qg_src = open(os.path.join(BASE, "quality_gate.py"),
                   encoding="utf-8").read()
    check("the tooth can actually hold a ship back",
          '"pairing",' in _main_src[_main_src.index("MERGE_TRUTH_TEETH ="):
                                    _main_src.index("def merge_teeth_split")],
          "fatal list never updated")
    check("PLANTED: and the render measures the segment, not the poster",
          "score_video" in _ve_src[_ve_src.index('row["visual_gap"]'):
                                   _ve_src.index("if graded:")]
          and "measured-air" in _ve_src, "the sheet would still say unjudged")
finally:
    visual_matcher.available = _real_avail
    visual_matcher._load = _real_load
    visual_matcher._extract_frames = _real_frames
    visual_matcher.score_images = _real_score

safe_state._GUARD_LEDGER = _real_ledger
visual_matcher.available = _real_avail
visual_matcher.score_images = _real_score
os.environ.pop("JOJO_STATE_DIR", None)

# --------- 2026-12-17 e: somebody looked at the frame itself ------------------
# CLIP ranks a yoga silk above correct footage (0.273 vs a 0.220 median), so no
# threshold on that axis can catch the wrong SUBJECT. The eyes lane asks the
# cached SmolVLM instead. These tests plant the answers: what is under trial is
# which question gets asked, and what an answer is allowed to do.
print("\n[S9] the frame was looked at, not embedded")
import quality_gate as _QG9  # noqa: E402

_REAL_EYES = {"avail": visual_matcher.eyes_available,
              "frame": visual_matcher._frame_at,
              "ask": visual_matcher.eyes_ask,
              "film": visual_matcher.filmable}
_TOPIC9 = "Why airplane wings bend in turbulence"
_CUTS9 = [
    {"t": 0.0, "dur": 3.5,
     "text": "Why do airplane wings bend when turbulence hits?",
     "src": "why_airplane_wings_bend_turbulence_4598965.mp4"},
    {"t": 15.4, "dur": 4.5,
     "text": "Today's wings are longer and thinner, giving them more flexibility.",
     "src": "today_wings_longer_thinner_giving_flex_12345678.mp4"},
    {"t": 19.9, "dur": 5.2,
     "text": "Both composite and aluminum wings flex within the same margin.",
     "src": "Revenue_growth_chart_34324862.mp4"},
    {"t": 31.5, "dur": 4.8,
     "text": "Thus the flex you see in turbulence stays far below the limit.",
     "src": "card_fit1_facts_flex_turbulence_stays_far.png"},
    {"t": 36.4, "dur": 2.0, "text": "Follow for more aviation facts.",
     "src": "follow_button_19018927.mp4"},
]
_FILM9 = os.path.join(str(_TMP), "planted_final.mp4")
open(_FILM9, "wb").write(b"planted bytes")
_ANSWERS = {}


def _stub_frame(_v, _t):
    _p = os.path.join(str(_TMP), "fr_%.2f.jpg" % _t)
    open(_p, "wb").write(b"planted frame")
    return _p


def _stub_ask(_fp, _q):
    _t = float(os.path.basename(_fp)[3:-4])
    _noun = _q.split(" in this picture")[0].split("Is there ")[-1]
    _noun = _noun[3:] if _noun.startswith("an ") else _noun
    _noun = _noun[2:] if _noun.startswith("a ") else _noun
    return _ANSWERS.get(_t, {}).get(_noun, "unclear")


visual_matcher.eyes_available = lambda: True
visual_matcher._frame_at = _stub_frame
visual_matcher.eyes_ask = _stub_ask
visual_matcher.filmable = lambda: {"airplane", "wing", "bend", "turbulence",
                                   "flexibility", "today", "longer", "thinner",
                                   "giving", "chart", "growth", "revenue",
                                   "load", "balancing", "follow", "button",
                                   "limit", "flex", "margin", "composite"}
try:
    _ANSWERS.clear()
    _ANSWERS.update({1.75: {"airplane wing": "yes"},
                     17.65: {"airplane wing": "no", "airplane": "no"},
                     22.50: {"airplane wing": "no", "airplane": "no"},
                     33.90: {},
                     37.40: {"follow": "no"}})
    _rv = visual_matcher.eyes_review(_FILM9, cuts=_CUTS9, topic=_TOPIC9)
    check("PLANTED: a yoga silk under a wing sentence is vetoed",
          1 in _rv["vetoes"], str(_rv["vetoes"]))
    check("PLANTED: a revenue chart under a wing sentence is vetoed",
          2 in _rv["vetoes"], str(_rv["rows"][2]["verdict"]))
    check("the frame that really shows the wing is left alone",
          0 not in _rv["vetoes"] and _rv["rows"][0]["verdict"] == "matches",
          str(_rv["rows"][0]))
    check("PLANTED: the question is the title's phrase, not the line's bare word",
          _rv["rows"][1]["asked"] == ["airplane wing", "airplane"],
          str(_rv["rows"][1]["asked"]))
    check("a text plate is never judged for missing footage",
          3 in _rv["recorded"] and 3 not in _rv["vetoes"],
          _rv["rows"][3]["verdict"])
    check("a line that never names the subject has no veto power",
          4 in _rv["recorded"] and 4 not in _rv["vetoes"],
          _rv["rows"][4]["verdict"])
    _ANSWERS[17.65] = {"airplane wing": "no", "airplane": "yes"}
    _one = visual_matcher.eyes_review(_FILM9, cuts=_CUTS9[:2], topic=_TOPIC9)
    check("one no is never enough to hold a ship back",
          not _one["vetoes"] and _one["rows"][1]["verdict"] == "matches",
          str(_one["rows"][1]["verdict"]))
    _ANSWERS[17.65] = {"wing": "no"}
    _solo = visual_matcher.eyes_review(_FILM9, cuts=[_CUTS9[1]], topic="Wings")
    check("PLANTED: a lone no with no second object to ask is recorded only",
          not _solo["vetoes"] and _solo["rows"][0]["verdict"]
          == "one no, no second noun", str(_solo["rows"][0]["verdict"]))
    _noans = visual_matcher.eyes_review(_FILM9, cuts=_CUTS9[:2], topic="")
    check("without a title to ask about, the eyes record and abstain",
          not _noans["vetoes"] and _noans["recorded"] == [0, 1],
          str(_noans["recorded"]))

    # ---- 2026-12-18: the two ways this tooth sank a correct film --------------
    # Measured on output/Cheapest_Business-class_flight_to_Japan_with_ZipAir_
    # 20261218_145859 line 5, a frame of a jet wing on an apron: the tooth asked
    # "Is there a busines in this picture?" -- `_stem`'s doing, not a word -- and
    # "Is there a flight in this picture?", an event no still frame can hold. Both
    # said no, the veto fired, the finished film was parked, and "flight" had
    # already answered YES on lines 0 and 1 of the same film.
    visual_matcher.filmable = lambda: _REAL_EYES["film"]() | {
        "busines", "flight", "seat", "reserve", "depart", "regular"}
    _TOPIC9B = "Cheapest business-class flight to Japan"
    _CUTS9B = [{"t": 28.0, "dur": 5.2,
                "text": "You can still reserve regular seats before that flight "
                        "departs.",
                "src": "reserve_regular_seats_flight_departs_14982807.mp4"}]
    _ANSWERS.clear()
    _ANSWERS.update({30.60: {"flight": "no", "business": "no"}})
    _ev = visual_matcher.eyes_review(_FILM9, cuts=_CUTS9B, topic=_TOPIC9B)
    check("PLANTED: the question is a word, never a stem",
          _ev["rows"][0]["asked"] == ["flight", "business"],
          str(_ev["rows"][0]["asked"]))
    check("a picture cannot be condemned by two events",
          not _ev["vetoes"] and _ev["rows"][0]["verdict"]
          == "no pointable noun to veto on", str(_ev["rows"][0]["verdict"]))
    _e_ev = _QG9.eyes_floor(_FILM9, script=[], review=_ev)
    check("the abstention is written into the receipt, not passed off as clean",
          _e_ev["ok"] is True and "recorded not vetoed" in _e_ev["detail"],
          _e_ev["detail"][:90])
    _TOPIC9C = "ZipAir flight with a business seat"
    _CUTS9C = [{"t": 4.0, "dur": 4.0,
                "text": "Book your seat before that flight departs.",
                "src": "reserve_regular_seats_flight_departs_19070285.mp4"}]
    _ANSWERS.clear()
    _ANSWERS.update({6.00: {"business seat": "no", "flight": "no"}})
    _mix = visual_matcher.eyes_review(_FILM9, cuts=_CUTS9C, topic=_TOPIC9C)
    check("PLANTED: an event noun cannot stand in as the second no",
          not _mix["vetoes"] and _mix["rows"][0]["verdict"]
          == "no pointable noun to veto on",
          f"{_mix['rows'][0]['asked']} -> {_mix['rows'][0]['verdict']}")
    check("a wing is pointable and a flight is not",
          visual_matcher.pointable("airplane wing")
          and visual_matcher.pointable("seat")
          and not visual_matcher.pointable("flight")
          and not visual_matcher.pointable("business")
          and not visual_matcher.pointable("business class")
          and not visual_matcher.pointable("hour")
          and visual_matcher.pointable("classes") is False,
          "the pointable rule drifted off its words")
    _ANSWERS.clear()
    _ANSWERS.update({30.60: {"flight": "yes", "business": "no"}})
    _yes = visual_matcher.eyes_review(_FILM9, cuts=_CUTS9B, topic=_TOPIC9B)
    check("a yes still clears a line whatever the noun was",
          _yes["rows"][0]["verdict"] == "matches" and not _yes["vetoes"],
          _yes["rows"][0]["verdict"])
    visual_matcher.filmable = _REAL_EYES["film"]
    _ANSWERS.clear()
    _ANSWERS.update({1.75: {"airplane wing": "yes"},
                     17.65: {"airplane wing": "no", "airplane": "no"},
                     22.50: {"airplane wing": "no", "airplane": "no"},
                     33.90: {},
                     37.40: {"follow": "no"}})

    _bad_rev = {"rows": [{"line": 1, "text": "Today's wings are longer",
                          "src": "today_wings_1.mp4", "verdict":
                          "frame contradicts its label"}],
                "judged": 2, "vetoes": [1], "recorded": []}
    _good_rev = {"rows": [{"line": 1, "text": "Today's wings are longer",
                           "src": "today_wings_1.mp4", "verdict": "matches"},
                          {"line": 3, "text": "Thus the flex stays far",
                           "src": "card_fit1_facts.png", "verdict":
                           "text plate"}],
                 "judged": 1, "vetoes": [], "recorded": [3]}
    _e_bad = _QG9.eyes_floor(_FILM9, script=[], review=_bad_rev)
    _e_good = _QG9.eyes_floor(_FILM9, script=[], review=_good_rev)
    check("the tooth can actually hold a ship back",
          _e_bad["ok"] is False and "wrong thing on 1/1" in _e_bad["detail"],
          _e_bad["detail"][:100])
    check("PLANTED: a recorded line is written down, not decided",
          _e_good["ok"] is True and "text plate" in _e_good["detail"],
          _e_good["detail"][:110])
    visual_matcher.eyes_available = lambda: False
    _e_dark = _QG9.eyes_floor(_FILM9, script=[])
    visual_matcher.eyes_available = lambda: True
    check("no eyes on the machine is an abstention, not a pass and not a verdict",
          _e_dark["ok"] is True and "RECORDED" in _e_dark["detail"],
          _e_dark["detail"][:90])

    _qg9 = open(os.path.join(BASE, "quality_gate.py"), encoding="utf-8").read()
    _mn9 = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("the tooth is wired into the ship decision",
          '"eyes",' in _mn9[_mn9.index("MERGE_TRUTH_TEETH ="):
                             _mn9.index("def merge_teeth_split")],
          "fatal list never updated")
    check("the eyes read the cut sheet, which is where the clip name lives",
          '_d.get("cuts")' in _qg9 and "topic=_topic" in _qg9,
          "the lines array has no text and no src")
    check("PLANTED: the eyes always write their key, even when they crash",
          'checks["eyes"] = {"ok": False' in _qg9,
          "a missing key counts as a failed tooth")
    check("the noun machinery keeps the sentence's own subject first",
          visual_matcher.ask_phrase("wing", _TOPIC9) == "airplane wing"
          and visual_matcher.ask_phrase("airplane", _TOPIC9) == "airplane wing",
          visual_matcher.ask_phrase("wing", _TOPIC9))
    _tp, _sh = visual_matcher.subjects_of(
        _CUTS9[1]["text"], _CUTS9[1]["src"], _TOPIC9)
    check("PLANTED: a word in the clip name is not a subject the film is about",
          _tp[:1] == ["wing"] and "today" not in _tp and "today" in _sh,
          f"{_tp} {_sh}")
    _real_fl = _REAL_EYES["film"]()
    check("the filmable list came from footage, not from a list I wrote",
          not os.path.isdir(os.path.join(BASE, "assets", "videos"))
          or (len(_real_fl) > 500 and "airplane" in _real_fl
              and "regulation" not in _real_fl),
          f"{len(_real_fl)} words read off clip names")
finally:
    visual_matcher.eyes_available = _REAL_EYES["avail"]
    visual_matcher._frame_at = _REAL_EYES["frame"]
    visual_matcher.eyes_ask = _REAL_EYES["ask"]
    visual_matcher.filmable = _REAL_EYES["film"]

# --------- 2026-12-17 e: the words in the pixels are read too ------------------
# The eyes ask whether the picture matches the sentence. Only a reader can say
# whether the caption on screen IS that sentence, whole, and not printed over
# our own card. Measured 2026-12-17 on the airplane film, line 6: the reader
# returned 'StaySTHUSTHE FLEK YOU' because two of our layers share the pixels.
print("\n[S10] the words burned in the frame were read")
_REAL_TXT = {"ocr": visual_matcher.ocr_available,
             "frame": visual_matcher._frame_at,
             "read": visual_matcher.read_text}
_CAP = "Both composite and aluminum wings flex within the same certified limits."
_CUTS10 = [
    {"t": 0.0, "dur": 2.0, "text": _CAP, "src": "ok_1.mp4"},
    {"t": 2.0, "dur": 2.0, "text": _CAP, "src": "wrong_2.mp4"},
    {"t": 4.0, "dur": 2.0, "text": _CAP, "src": "collide_3.mp4"},
    {"t": 6.0, "dur": 2.0, "text": "سحب الدبوس في 30 ثانية بيعمل إيه للترابيزة",
     "src": "arabic_4.mp4"},
    {"t": 8.0, "dur": 2.0, "text": _CAP, "src": "blank_5.mp4"},
    {"t": 10.0, "dur": 2.0, "text": _CAP, "src": "signed_6.mp4"},
]
_BLOCKS = {}


def _stub_frame10(_v, _t, size="384x384"):
    _p = os.path.join(str(_TMP), "tx_%.2f.jpg" % _t)
    open(_p, "wb").write(b"planted frame")
    return _p


def _stub_read(_fp):
    _t = float(os.path.basename(_fp)[3:-4])
    return _BLOCKS.get(_t, [])


def _blk(text, x0, y0, x1, y1, conf=0.9):
    return {"text": text, "conf": conf, "x0": x0, "y0": y0, "x1": x1, "y1": y1}


visual_matcher.ocr_available = lambda: True
visual_matcher._frame_at = _stub_frame10
visual_matcher.read_text = _stub_read
try:
    _BLOCKS.clear()
    _BLOCKS.update({
        1.0: [_blk("@JoJoMoneyTips", 300, 60, 700, 120),
              _blk("BOTH COMPOSITEAND", 120, 400, 640, 470),
              _blk("ALUMINUM WINGS FLEX", 120, 480, 640, 550),
              _blk("WITHIN THE SAME", 120, 560, 640, 630),
              _blk("CERTIFIED LIMITS.", 120, 640, 640, 710),
              _blk("JOJO STUDIO", 300, 1180, 560, 1220)],
        3.0: [_blk("REVENUE GROWTH 2024", 100, 300, 700, 380),
              _blk("Q1 Q2 Q3", 100, 400, 500, 460)],
        5.0: [_blk("BOTH COMPOSITEAND ALUMINUM", 120, 400, 640, 470),
              _blk("ALUMINUM WINGS FLEX", 130, 410, 650, 480)],
        7.0: [_blk("20Je-j8", 100, 200, 300, 240),
              _blk("oe98alan.workers.dev", 100, 250, 600, 300)],
        9.0: [],
        11.0: [_blk("BOTH COMPOSITEAND", 120, 400, 640, 470),
               _blk("ALUMINUM WINGS FLEX", 120, 480, 640, 550),
               _blk("WITHIN THE SAME", 120, 560, 640, 630),
               _blk("CERTIFIED LIMITS.", 120, 640, 640, 710),
               _blk("KwikWrite", 200, 900, 420, 950, 0.72)],
    })
    _tv = visual_matcher.text_review(_FILM9, _CUTS10)
    _by = {r["line"]: r for r in _tv["rows"]}
    check("PLANTED: a frame whose words are not the spoken line is vetoed",
          1 in _tv["vetoes"], _by[1]["verdict"])
    check("PLANTED: our own text printed on itself is vetoed",
          2 in _tv["vetoes"], str(_by[2]["overlap"])[:70])
    check("the caption that matches the voice is left alone",
          0 not in _tv["vetoes"] and _by[0]["verdict"]
          == "caption matches the voice", _by[0]["verdict"])
    check("PLANTED: an Arabic line abstains instead of vetoing",
          3 not in _tv["vetoes"] and 3 in _tv["recorded"]
          and _by[3]["verdict"] == "the reader cannot read this script",
          _by[3]["verdict"])
    check("a frame with nothing readable on it is recorded, not judged",
          4 not in _tv["vetoes"] and _by[4]["verdict"]
          == "no readable text on this frame", _by[4]["verdict"])
    check("PLANTED: a brand mark inside the footage is not called a mismatch",
          5 not in _tv["vetoes"] and _by[5]["verdict"].startswith("caption "
                                                                  "matches"),
          _by[5]["verdict"])
    check("our own watermark is not reported as foreign words",
          not _by[0]["foreign"], str(_by[0]["foreign"]))
    check("a watermark the reader misreads is still our watermark",
          not _by[0]["foreign"] and visual_matcher._is_brand(
              "@loioMoneyTins", visual_matcher._brand_tokens()),
          "OCR noise turned the handle into a third party")
    _t_bad = _QG9.text_floor(_FILM9, review={"rows": [{"line": 2, "verdict":
                                   "our own text is printed on top of itself"}],
                                   "vetoes": [2], "recorded": []})
    _t_rec = _QG9.text_floor(_FILM9, review={"rows": [{"line": 3, "verdict":
                                     "the reader cannot read this script"}],
                                     "vetoes": [], "recorded": [3]})
    check("the text tooth can hold a ship back",
          _t_bad["ok"] is False and "1/1" in _t_bad["detail"],
          _t_bad["detail"][:90])
    check("PLANTED: what the reader could not judge is written down, not decided",
          _t_rec["ok"] is True and "recorded" in _t_rec["detail"],
          _t_rec["detail"][:110])
    visual_matcher.ocr_available = lambda: False
    _t_dark = _QG9.text_floor(_FILM9)
    visual_matcher.ocr_available = lambda: True
    check("no reader installed is an abstention, not a pass and not a verdict",
          _t_dark["ok"] is True and "RECORDED" in _t_dark["detail"],
          _t_dark["detail"][:90])
    _t_nosheet = _QG9.text_floor(os.path.join(str(_TMP), "nope_final.mp4"))
    check("PLANTED: a film with no cut sheet is not a clean read",
          _t_nosheet["ok"] is True and "no cut sheet" in _t_nosheet["detail"],
          _t_nosheet["detail"][:90])
    _mn10 = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("the text tooth is wired into the ship decision",
          '"text",' in _mn10[_mn10.index("MERGE_TRUTH_TEETH ="):
                              _mn10.index("def merge_teeth_split")],
          "fatal list never updated")
    check("PLANTED: the text tooth always writes its key, even when it crashes",
          'checks["text"] = {"ok": False' in _qg9,
          "a missing key counts as a failed tooth")
    check("the reader keeps the frame's real shape",
          visual_matcher.latin_share("Bisleri water bottle") == 1.0
          and visual_matcher.latin_share("سحب الدبوس") == 0.0,
          "latin_share misreads the script it is guarding")
finally:
    visual_matcher.ocr_available = _REAL_TXT["ocr"]
    visual_matcher._frame_at = _REAL_TXT["frame"]
    visual_matcher.read_text = _REAL_TXT["read"]

shutil.rmtree(_TMP, ignore_errors=True)
print("\n" + ("FOOTAGE MATCH GREEN" if not fails
              else f"FOOTAGE MATCH RED: {len(fails)} -> {fails[:6]}"))
sys.exit(1 if fails else 0)