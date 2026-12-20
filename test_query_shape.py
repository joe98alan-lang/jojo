"""B64: a stock search must name a subject and a detail, never one word.

Measured 2026-11-11 on the owner's own archive (D:/JOJO Finished Videos, 72 cut
plans, 576 spoken lines): 84 lines -- 14.6% -- were sent to the footage vendor
as a SINGLE WORD ("payday", "brush", "follow", "client", "under", "numbering",
"concrete", "specifics"). B62 made the best of the returned pool always air;
it cannot make a one-word ask return a pool about this line. This test replays
the real lines through the real query builder and demands that none of them
leaves as one word, then plants the old behaviour to prove the check can fail.

Run: python test_query_shape.py
"""
import atexit
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

_TMP = Path(tempfile.mkdtemp(prefix="jojo_qshape_"))
atexit.register(lambda: shutil.rmtree(_TMP, ignore_errors=True))
os.environ["JOJO_STATE_DIR"] = str(_TMP)
os.environ["JOJO_TEST"] = "1"

import safe_state                                    # noqa: E402
_GUARD_REAL = safe_state._GUARD_LEDGER
safe_state._GUARD_LEDGER = _TMP / "guards.jsonl"

import image_engine as ie                            # noqa: E402
from content_gen import shot_query                   # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        FAILS.append(name)
        print(f"FAIL {name} :: {detail}")


# Real (query, spoken line, topic) triples read off the archive's cut plans.
REAL = [
    ("payday", "Save this for payday.",
     "I tried 5 side hustles in 1 year: $0 start, 2 nights a week"),
    ("brush", "Let the vinegar sit 2 minutes before scrubbing the sides with a brush.",
     "Cleaning trash bins for a living"),
    ("vinegar", "Our review of 10 cleaning guides shows 80% recommend vinegar for odor control.",
     "Cleaning trash bins for a living"),
    ("towel", "Finally, rinse each bin with a 1-minute splash of water and dry with a towel.",
     "Cleaning trash bins for a living"),
    ("follow", "Follow for more quick cleaning hacks that boost your side hustle.",
     "Cleaning trash bins for a living"),
    ("client", "Your first renting out driveway game client starts with one 10-minute message.",
     "Renting out your driveway on game day"),
    ("under", "Step 1: Pack one room at a time, 15 minutes per box, using trash bags.",
     "Moving help for people moving apartments"),
    ("numbering", "Step 2: Load heavy items onto the dolly first, two items per trip.",
     "Moving help for people moving apartments"),
    ("concrete", "Step 3: Wrap each piece of furniture with moving blankets, 5 minutes each.",
     "Moving help for people moving apartments"),
    ("specifics", "Step 4: Move each blanket-wrapped item to the truck, one trip per item.",
     "Moving help for people moving apartments"),
]


def _system():
    """A real sourcing system with no network and no live ledgers."""
    vs = ie.VideoSourcingSystem(assets_folder=str(_TMP / "assets"))
    vs._query_memory_file = lambda: str(_TMP / ".query_memory.json")
    vs.api_key = ""
    vs.pixabay_key = ""
    return vs


print("\n--- S1: the shot helper on the real one-word asks ---")
for kw, line, topic in REAL:
    from content_gen import parse_topic
    core = parse_topic(topic)["core"]
    got = shot_query(kw, line, core, "business", "", avoid=ie.VideoSourcingSystem.ABSTRACT_WORDS)
    check(f"'{kw}' becomes a shot", len(got.split()) >= 2, f"got '{got}'")
    check(f"'{kw}' keeps the subject", any(w in got for w in core.lower().split()),
          f"core '{core}' missing from '{got}'")
check("a shot is capped at four words",
      len(shot_query("brush", "a b c d e f g h i j", "core words here", "anchor").split()) <= 4)
check("an unbuildable ask returns empty", shot_query("", "", "", "", "") == "")
check("stopwords never lead", "the" not in shot_query("the brush", "the bin", "the trash").split())
check("already-good keyword survives",
      shot_query("gutter cleaning nozzle", "", "", "").startswith("gutter cleaning"))

print("\n--- S2: the real query builder, before and after ---")
vs = _system()
old_thin, new_thin, repaired = 0, 0, []
for kw, line, topic in REAL:
    spec, gen = vs.build_queries(kw, [kw], topic, "business", "body", line_text=line)
    every = list(spec) + list(gen)
    thin = [q for q in every if len(q.split()) < 2]
    new_thin += len(thin)
    # The old lane appended the bare keyword and the bare extra verbatim.
    old = [kw] + [q for q in [kw] if q]
    old_thin += len([q for q in old if len(q.split()) < 2])
    repaired.append((kw, spec[0] if spec else "(none)"))
    check(f"builder: '{kw}' line has asks", bool(spec), "specific list empty")
check("the old lane really did search one word", old_thin >= len(REAL),
      f"only {old_thin} thin asks in the replayed old lane")
check("no one-word ask survives the builder", new_thin == 0, f"{new_thin} thin asks left")
for kw, first in repaired:
    print(f"     {kw:<12} -> {first}")

print("\n--- S2b: the whole archive, when it is on this machine ---")
ARCH = safe_state.archive_dir()
cases = []
if ARCH.exists():
    for c in sorted(ARCH.rglob("*cuts.json")):
        try:
            d = json.loads(c.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        mm = {m.get("line"): m for m in (d.get("match") or [])}
        txt = {}
        for r in d.get("cuts", []):
            txt.setdefault(r.get("line"), r.get("text"))
        topic = ""
        info = c.parent / "info.txt"
        if info.exists():
            for ln in info.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.lower().startswith("topic:"):
                    topic = ln.split(":", 1)[1].strip()
        for li, m in mm.items():
            q = str(m.get("query") or "")
            if len(q.split()) == 1 and li in txt:
                cases.append((q, txt[li], topic))
    thin_after = 0
    for q, line, topic in cases:
        spec, gen = vs.build_queries(q, [q], topic, "business", "body", line_text=line)
        thin_after += len([x for x in list(spec) + list(gen) if len(x.split()) < 2])
    check(f"archive replay: {len(cases)} real one-word lines all shaped",
          len(cases) >= 80 and thin_after == 0,
          f"{len(cases)} cases, {thin_after} still one word")
    print(f"     replayed {len(cases)} real lines, {thin_after} one-word asks left")
else:
    print("     (archive not on this machine -- the fixture above carries the law)")
    check("fixture carries the law without the archive", new_thin == 0)

print("\n--- S3: the vendor door is the last net ---")
seen_queries = []
vs2 = _system()
vs2.search_pexels_videos = lambda q, count=15, orientation="portrait": (seen_queries.append(q) or ([], 0))
vs2.search_pixabay_videos = lambda *a, **k: ([], 0)
vs2.search_nasa_videos = lambda *a, **k: ([], 0)
vs2.search_mixkit_videos = lambda *a, **k: ([], 0)
vs2.fetch_fresh_pool(["brush", "trash bins scrubbing", "follow"], per_query=5)
check("one-word asks dropped at the door", "brush" not in seen_queries and "follow" not in seen_queries,
      str(seen_queries))
check("the shaped ask still searched", "trash bins scrubbing" in seen_queries, str(seen_queries))
seen_queries.clear()
vs2.fetch_fresh_pool(["brush"], per_query=5)
check("a lone one-word ask still searches (no starvation)", "brush" in seen_queries, str(seen_queries))
def _guard_rows():
    p = _TMP / "guards.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


_rows = _guard_rows()
check("the door files what it did",
      any(r.get("name") == "sourcing.vendor_query_shape" for r in _rows),
      f"{len(_rows)} guard rows")
check("the builder files its repairs",
      any(r.get("name") == "sourcing.query_shape" for r in _rows),
      f"{len(_rows)} guard rows")
check("neither guard blocks a render",
      all(r.get("mode") == "record" for r in _rows
          if r.get("name", "").endswith("query_shape")),
      "a query-shape guard must be RECORD, never STOP")

print("\n--- S4: the planted failure (the check must be able to go red) ---")
import content_gen as cg
_orig = cg.shot_query
cg.shot_query = lambda *a, **k: ""          # the repair is dead
_before_rows = len(_rows)
try:
    spec, gen = vs.build_queries("brush", ["brush"], "Cleaning trash bins for a living",
                                 "business", "body",
                                 line_text="Scrub the sides with a brush.")
    check("with the repair dead, one word is quarantined not searched",
          "brush" not in spec, f"specific still carries {spec}")
    _now = _guard_rows()
    check("and the quarantine is filed, not silent",
          len(_now) > _before_rows
          and any(r.get("name") == "sourcing.query_shape" for r in _now[_before_rows:]),
          f"{len(_now)} rows vs {_before_rows}")
finally:
    cg.shot_query = _orig
spec2, _ = vs.build_queries("brush", ["brush"], "Cleaning trash bins for a living",
                            "business", "body", line_text="Scrub the sides with a brush.")
check("repair restored, the ask is shaped again",
      all(len(q.split()) >= 2 for q in spec2), str(spec2))

print("\n--- S5: the upstream generators stopped inventing one word ---")
sa = (BASE / "script_ai.py").read_text(encoding="utf-8", errors="replace")
check("ideas lane no longer picks the longest word", "max(words, key=len)" not in sa,
      "the longest-single-word fallback is still there")
check("ideas lane shapes its keyword", "_sqI(kw, idea)" in sa)
# Restored 2026-12-15 and re-anchored to the live owner. This grepped for
# `_sqK(kw, text)`, the variable names the copy happened to use; the storyboard
# rewrite deleted the repair from the draft validator entirely (script_ai.py now
# carries it inside the 8-line evidence check, where the line dict is the only
# thing in scope), so the file went red for the wrong reason and stayed silent
# about the real loss: single-word keywords were going back into sourcing.
_i_val = sa.find('raise ValueError("expected 8 evidence-linked lines')
_i_sqk = sa.find("_sqK", _i_val)
check("planted: draft lane repairs a one-word keyword",
      _i_val > 0 and _i_sqk > _i_val
      and 'if len(line["keyword"].split()) < 2:' in sa[_i_val:_i_sqk],
      (_i_val, _i_sqk))
check("and the repair reads the SPOKEN line and keeps the keyword if the "
      "shaper has nothing to say",
      'shot_query as _sqK' in sa[_i_val:_i_sqk + 500]
      and 'line["text"]' in sa[_i_sqk:_i_sqk + 200]
      and 'or line["keyword"]' in sa[_i_sqk:_i_sqk + 200], "")
# ... and proven by behaviour, because a substring only proves the words are on
# the page. A one-word keyword goes into the draft validator and must come out
# searchable; the section order is read from the live skeleton so a future rotation
# cannot retire this check by accident.
import script_ai as _sa_mod                          # noqa: E402
_one = []
for _nz, _sec in enumerate(_sa_mod.draft_skeleton()):
    _one.append({"section": _sec, "claim_type": "editorial", "support": [],
                 "text": "Sand each leg of the sofa before you paint it.",
                 "support_note": "What the pages the channel read say.",
                 "demonstration_required": {
                     "starting_state": "a bare wooden leg",
                     "action": "sanding with the grain",
                     "observable_result": "smooth grain and dust"},
                 "keyword": "payday" if _nz == 3 else "sanded wood leg"})
_ok = _sa_mod._validate({"lines": _one})
check("planted: a one-word keyword leaves the draft validator searchable",
      len(str(_ok[3]["keyword"]).split()) >= 2, str(_ok[3]["keyword"]))
check("and an already-shaped keyword is left alone -- the repair is not a "
      "rewrite of the brain's own work",
      _ok[0]["keyword"] == "sanded wood leg", _ok[0]["keyword"])
check("so no line of a passing draft ever reaches sourcing on one word",
      all(len(str(_l.get("keyword", "")).split()) >= 2 for _l in _ok),
      [_l.get("keyword") for _l in _ok])
ie_src = (BASE / "image_engine.py").read_text(encoding="utf-8", errors="replace")
check("builder takes the spoken line", "line_text=line_text" in ie_src)
check("vendor door separates thin from shaped", "_wide or _qclean" in ie_src)

print("\n--- S6: nothing touched the live ledgers ---")
live_mem = BASE / "output" / ".query_memory.json"
check("live query memory untouched",
      not live_mem.exists() or "brush" not in json.loads(live_mem.read_text(encoding="utf-8")),
      "the test wrote into the real query memory")
check("guard ledger was sandboxed", safe_state._GUARD_LEDGER == _TMP / "guards.jsonl")

safe_state._GUARD_LEDGER = _GUARD_REAL
print("\n" + ("ALL GREEN" if not FAILS else f"{len(FAILS)} FAILING: " + ", ".join(FAILS)))
sys.exit(1 if FAILS else 0)