"""B49 (law A8): a script park repairs its OWN draft, and the heal films it.

The claim this proves is narrow and mechanical: a parked script is read by
the repair lane, the result is filed in the park record, the truth teeth are
re-read by the REAL gate, and the next heal renders that draft instead of
drawing a new one. Nothing here calls a vendor: the critic is a stub that hands back whole
evidence-bound lines, and every one of them is put through the REAL
validator (`script_ai._audit_result` + `validate_draft_evidence`) against
the topic's saved source snapshot. A repair that cannot cite that snapshot
is not a repair, so the pile's other half -- the refusal -- is tested too.

Offline and sandboxed: a temp output/, no render, no upload, no cloud call,
no write to the crew's real lesson ledger.

Run: python test_park_repair.py
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

import failreceipt
import main
import proc
import script_ai
import studio_agents

TMP = Path(tempfile.mkdtemp(prefix="parkrepair_"))
OUT = TMP / "output"
OUT.mkdir()
# PARKED is bound below, from main._park_dir(), once JOJO_STATE_DIR is set: the
# retry pile follows the sandbox pointer now, and a fixture that hardcodes
# OUT/.parked repairs records the production code cannot see.
STATE = TMP / "state"
STATE.mkdir()
_back = {}
_OLD = time.time() - 6 * 86400

TOPIC = "Organise a Garage in a Weekend"
NICHE = "Home"

#: The draft a click left in the pile: honest, vague, and short of the
#: teaching floor (proof carries no number, most lines score 2).
PARKED_LINES = [
    ("hook", "Is a weekend in the garage really worth the effort?"),
    ("proof", "A tidy garage makes finding things easier."),
    ("step", "Sort the boxes into keep, sell and toss."),
    ("step", "Wipe the shelves once the boxes are gone."),
    ("step", "Stack the keep pile where you can reach it."),
    ("method", "Result: a garage you can park a car in again."),
    ("step", "Bag the toss pile and take it out at the kerb."),
    ("cta", "Comment PLAN and I will send the 3-bag list."),
]

#: What the stub critic hands back when a line is asked for by number: the
#: same moves, each carrying something a viewer could copy or check.
REPAIRED_LINES = [
    "Box the garage into 3 piles before you lift anything: keep, sell, toss.",
    "A tidy garage keeps 40 tools findable in one reach.",
    "Sort the boxes into keep, sell and toss in 3 labelled crates.",
    "Wipe the shelves with a damp cloth once the boxes are off them.",
    "Stack the keep pile below shoulder height so nothing falls on you.",
    "Result: one car parked inside on Sunday, 3 hours of work, no hauling.",
    "Bag the toss pile and put it out at the kerb before Monday.",
    "Comment PLAN and I will send the 3-bag list.",
]

#: The same draft with a claim about a life this channel never lived. It
#: teaches, it scores, and it is still a lie -- the door must say so.
LIE_LINES = [
    ("hook", "Is a weekend in the garage really worth the effort?"),
    ("proof", "I cleared 3 garages last month and made 400 cash."),
    ("step", "Sort the boxes into keep, sell and toss."),
    ("step", "Wipe the shelves once the boxes are gone."),
    ("step", "Stack the keep pile where you can reach it."),
    ("method", "Result: one car parked inside on Sunday, 3 hours of work."),
    ("step", "Bag the toss pile and take it out at the kerb."),
    ("cta", "Comment PLAN and I will send the 3-bag list."),
]
LIE_REPAIR = list(REPAIRED_LINES)
# Landed on purpose as a line every mechanical door ACCEPTS: its quotation is
# rebound, it names its shot, it carries no money figure and it clears the
# flattening guard. The only thing wrong with it is that it claims a life this
# channel never lived -- a semantic claim no offline check can see, which is
# exactly why the draft still cannot be filmed. (The earlier fixture kept
# "made 400 cash" and `_apply_audit_fixes`' guard refused it before it could
# land, so this door was never reached. `promise_figures` also reads
# "cleared my own garage in one weekend" as an earnings-with-timeframe claim,
# which is why the wording below is flat.)
LIE_REPAIR[1] = "I did this myself in one weekend with three crates and a bin bag."

#: The snapshot the parked draft was written against. The repair must cite
#: THIS, not a newer or older copy of the topic's research.
import research_engine  # noqa: E402

SOURCE_URL = "https://example.org/garage-reset"
SOURCE_TEXT = ("A weekend garage reset takes about 3 hours and 3 labelled "
               "crates, and sorting before lifting keeps 40 tools findable "
               "in one reach.")
RESEARCH = {"topic": TOPIC, "engine": "web",
            "facts": [{"text": SOURCE_TEXT, "url": SOURCE_URL}]}
_EMPTY = {"topic": TOPIC, "engine": "web", "facts": []}
_QUOTE = "3 hours and 3 labelled crates"
_SOURCE_ID = research_engine.evidence_sources(RESEARCH)[0]["id"]

_calls = []
_cold_calls = []
_audit_sees = []
#: the line indexes production named to the critic as carrying a figure no
#: page read (`force`) -- recorded so the force law is checked, not assumed.
_force_seen = []
#: indices the stub critic offers to rewrite, and whether its quotes cite.
_NAMED = list(range(7))
_HONEST_FIX = [True]


def _draft(section, text, quote=_QUOTE, source_id=None):
    """A parked draft line exactly as the drafting stage writes one: words,
    their source, and the shot they claim to demonstrate."""
    return research_engine.draft_line({
        "section": section, "text": text, "keyword": "garage",
        "claim_type": "factual",
        "support": [{"source_id": source_id or _SOURCE_ID, "quote": quote}],
        "support_note": "Figures come from the retrieved page; nobody on "
                        "this channel claims having lived the weekend.",
        "demonstration_required": {
            "starting_state": "Garage floor buried under unsorted boxes",
            "action": "Label 3 crates and sort every box into them",
            "observable_result": "3 closed crates lined up and the floor clear"},
    })


def _parked_draft(lines):
    return [_draft(s, t) for s, t in lines]


#: one line whose "fix" cites a sentence the page never said
def _bad_draft(section, text):
    return _draft(section, text, quote="a claim the retrieved page never made")


def _mk_park(run_id, lines, failed, pre_render=True, tries=None,
             mtime=_OLD):
    """The park a dead script stage actually leaves, written by the REAL
    writer (`main.park_script`) instead of assembled here. That difference is
    the point: the writer used to flatten every line to {section, text}, so a
    hand-written fixture proved a repair on a record no run could ever hand
    the repair. A finished-video park is still written by hand, because
    `park_script` only exists for script deaths.
    """
    if pre_render:
        p = main.park_script(run_id, TOPIC, NICHE, _parked_draft(lines),
                             f"{TOPIC} (test)", list(failed),
                             f"pre-render PARK (script teeth): {list(failed)}")
        if not p:
            raise AssertionError(f"park_script wrote nothing for {run_id}")
    else:
        p = str(PARKED / f"{run_id}.json")
        json.dump({"v": 1, "run_id": run_id, "pre_render": False,
                   "file": str(OUT / f"{run_id}.mp4"),
                   "title": f"{TOPIC} (test)", "topic": TOPIC,
                   "niche": NICHE, "failed": list(failed), "checks": {},
                   "error": "quality-gate FAIL: ['hook_30s']",
                   "time": "2026-11-09T00:00"},
                  open(p, "w", encoding="utf-8"), indent=1)
    if tries is not None:
        _rec = _read(p)
        _rec["tries"] = tries
        json.dump(_rec, open(p, "w", encoding="utf-8"), indent=1)
    os.utime(p, (mtime, mtime))
    return p


def _fake_audit(script, topic, niche="Finance", research=None, force=(),
                weak=(), hook_target=""):
    """Stand in for the second brain on the evidence lane: it offers WHOLE
    replacement lines (words + source + shot) for the drafts it wants
    changed, then hands them to the REAL validator, `script_ai._audit_result`.
    A fix that loses its quotation is therefore rejected by production code,
    not by this file's opinion -- which is the whole point of the repair:
    the pile used to be healed by a judge that could rewrite a sentence and
    keep whatever citation the sentence previously carried."""
    _calls.append(sorted(int(i) for i in _NAMED))
    _audit_sees.append(research)
    _force_seen.append(sorted(int(i) for i in force))
    good = LIE_REPAIR if _LIE_MODE[0] else REPAIRED_LINES
    build = _draft if _HONEST_FIX[0] else _bad_draft
    fixes = {i: build(script[i]["section"], good[i]) for i in _NAMED
             if i < len(script)}
    # The score describes the line the critic hands back (the audit contract),
    # so a rewritten line carries its own teaching judgement into
    # quality_gate.teach_floor instead of silently falling back to word counts.
    final_texts = [good[i] if i in _NAMED else str(l.get("text", ""))
                   for i, l in enumerate(script)]
    scores = [5 if t == good[i] else 2 for i, t in enumerate(final_texts)]
    return script_ai._audit_result({"scores": scores, "fixes": fixes},
                                   script, research)


_LIE_MODE = [False]


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


try:
    _back["main_out"] = main.OUTPUT_DIR
    main.OUTPUT_DIR = OUT
    _back["emit"] = failreceipt.emit
    failreceipt.emit = lambda *a, **k: None
    _back["locked"] = proc.locked
    proc.locked = lambda *a, **k: (False, "")
    _back["teach"] = studio_agents.teach
    studio_agents.teach = lambda *a, **k: None
    _back["audit"] = script_ai.audit_script
    script_ai.audit_script = _fake_audit
    _back["load_cached"] = research_engine.load_cached
    _snap = [RESEARCH]
    research_engine.load_cached = lambda topic, *a, **k: _snap[0]
    os.environ["JOJO_STATE_DIR"] = str(STATE)
    PARKED = main._park_dir()
    PARKED.mkdir(parents=True, exist_ok=True)

    # ============ 1. the door repairs the parked draft and files it =======
    _p1 = _mk_park("ZZ_heal_1", PARKED_LINES, ["action_floor", "credibility"])
    _calls.clear()
    _cold_calls.clear()
    _force_seen.clear()
    _out1 = main.park_repair(str(_p1))
    _r1 = _read(_p1)
    check("park_repair names the repair in its receipt",
          "line(s) rewritten" in _out1 and "teeth" in _out1, _out1)
    check("the repair read the parked draft against the saved snapshot",
          len(_calls) == 1 and _audit_sees[0] is RESEARCH,
          [_calls[:1], [bool(x) for x in _audit_sees]])
    # The force law survived into the evidence lane: a line is named to the
    # critic by number only when it carries a figure the pages never read --
    # the same measure the arithmetic tooth uses. An honest draft gets no
    # accusation at all (empty list, not a guess), and the next block proves
    # the named line IS the invented money figure.
    check("a draft with nothing unreceipted is accused of nothing",
          _force_seen == [[]], _force_seen)
    check("the repaired script landed in the park record",
          [l["text"] for l in _r1.get("repaired_script") or []]
          == REPAIRED_LINES,
          [l.get("text", "")[:40] for l in _r1.get("repaired_script") or []])
    check("the ORIGINAL parked draft is still on file as evidence",
          [l["text"] for l in _r1.get("script") or []]
          == [t for _, t in PARKED_LINES], _r1.get("script"))
    # The park is the only copy of what the click claimed and where it read
    # it from. A writer that flattened lines to {section, text} left the
    # repair with a sentence and no quote, which is the hole this check now
    # closes from the production side: the record here is `park_script`'s own
    # output, not a fixture's opinion of it.
    check("the park record keeps every line's quote, shot and binding",
          all({"support", "demonstration_required",
               "_draft_binding"} <= set(l) for l in _r1.get("script") or [])
          and all(l["support"][0]["quote"] in SOURCE_TEXT
                  for l in _r1.get("script") or []),
          _r1.get("script", [{}])[1])
    _rep1 = _r1.get("repair") or {}
    check("the repair clears every truth tooth except the review door",
          set(_rep1.get("teeth_after") or []) == {"evidence"}
          and _rep1.get("healed") is True, _rep1)
    check("and the receipt promises a review, never a render",
          "nothing left but the review" in _out1
          and "does not render it" in _out1, _out1)
    _fixed = _r1.get("repaired_script") or []
    check("the critic's teaching read is stamped on the repaired lines",
          all(int(l.get("teach") or 0) >= 4 for l in _fixed),
          [l.get("teach") for l in _fixed])
    check("every repaired line still cites the page and names its shot",
          all(l.get("support") and l.get("demonstration_required")
              and l["support"][0]["quote"] in SOURCE_TEXT
              for l in _fixed),
          [l.get("support") for l in _fixed[:2]])
    check("a replacement re-bound its evidence instead of inheriting the old one",
          all(_fixed[i]["_draft_binding"] != _r1["script"][i]["_draft_binding"]
              for i in _NAMED),
          [(_fixed[i]["_draft_binding"][:8], _r1["script"][i]["_draft_binding"][:8])
           for i in _NAMED[:2]])
    # The numeric lane used to buy a topic-free re-read here. The evidence
    # critic returns before that machinery, so the park repair must spend
    # exactly one critic read -- an assertion that fails if the old path
    # ever becomes reachable again for a draft that HAS a snapshot.
    check("the evidence repair spends no numeric cold read",
          _cold_calls == [] and len(_calls) == 1, [_cold_calls, _calls])

    # ===== 1b. a fix that cannot cite the page is rejected, not applied ====
    _pb = _mk_park("ZZ_lostquote_1b", PARKED_LINES, ["action_floor"],
                   mtime=_OLD + 40)
    _bytes_b = Path(_pb).read_bytes()
    _HONEST_FIX[0] = False
    _calls.clear()
    _outb = main.park_repair(str(_pb))
    _rb = _read(_pb)
    _repb = _rb.get("repair") or {}
    check("an unciteable rewrite changes no line",
          _repb.get("lines_changed") == 0
          and [l["text"] for l in _rb.get("repaired_script") or []]
          == [t for _, t in PARKED_LINES], _repb)
    check("and the park stays a park",
          "still a park" in _outb and _repb.get("healed") is False, _outb)
    _HONEST_FIX[0] = True

    # ===== 1c. no snapshot, no repair: the door says so and writes nothing =
    _pc = _mk_park("ZZ_nosnapshot_1c", PARKED_LINES, ["action_floor"],
                   mtime=_OLD + 41)
    _bytes_c = Path(_pc).read_bytes()
    _calls.clear()
    _snap[0] = _EMPTY
    _outc = main.park_repair(str(_pc))
    check("a park with no source snapshot is not rewritten",
          "no source snapshot" in _outc and _calls == [], [_outc, _calls])
    check("and its record is untouched byte for byte",
          Path(_pc).read_bytes() == _bytes_c)
    # a snapshot whose words no longer contain the cited quote
    _pd = _mk_park("ZZ_stalequote_1d", PARKED_LINES, ["action_floor"],
                   mtime=_OLD + 42)
    _bytes_d = Path(_pd).read_bytes()
    _snap[0] = {"topic": TOPIC, "engine": "web", "facts": [
        {"text": "Garages vary; nothing here matches the parked quotation.",
         "url": SOURCE_URL}]}
    _outd = main.park_repair(str(_pd))
    check("a parked claim the re-fetched page no longer supports is refused",
          "no longer match the saved source" in _outd
          and Path(_pd).read_bytes() == _bytes_d, _outd)
    _snap[0] = RESEARCH

    # ===== 2. planted failure: a repair that teaches and still lies =======
    _p2 = _mk_park("ZZ_lie_2", LIE_LINES, ["action_floor", "lived_claim"])
    _LIE_MODE[0] = True
    _calls.clear()
    _out2 = main.park_repair(str(_p2))
    _r2 = _read(_p2)
    _rep2 = _r2.get("repair") or {}
    check("the lying line WAS rewritten (so the fail below is not vacuous)",
          (_r2.get("repaired_script") or [{}])[1].get("text", "")
          == LIE_REPAIR[1], _rep2)
    check("and the line with the invented figure was the one named for it",
          _force_seen[-1] == [1], _force_seen[-3:])
    check("a repair that keeps a lived claim is NOT called filmable",
          _rep2.get("healed") is False and _rep2.get("truth_after", 0) >= 1,
          _rep2)
    check("and the receipt says the park stands",
          "still a park" in _out2, _out2)
    check("the gate itself names a TRUTH tooth after the repair",
          set(_rep2.get("teeth_after") or []) & set(main.SCRIPT_TRUTH_TEETH),
          _rep2.get("teeth_after"))
    check("the lived claim is what still blocks it -- the money tooth went "
          "when the rewrite landed, so this is the tooth no repair can clear",
          "lived_claim" in (_rep2.get("teeth_after") or [])
          and "arithmetic" not in (_rep2.get("teeth_after") or []),
          _rep2.get("teeth_after"))
    check("and the door re-read the draft, it did not copy the park label",
          "lived_claim" in (_rep2.get("teeth_before") or [])
          and "arithmetic" in (_rep2.get("teeth_before") or []),
          _rep2.get("teeth_before"))
    _LIE_MODE[0] = False

    # The flattening guard hangs on the EVIDENCE lane too, at the seam. A
    # replacement can cite a real page, name a real shot, and still be worse
    # for the viewer -- the quote proves the words are supportable, not that
    # they teach. This refusal used to live in the numeric rounds that were
    # deleted on 2026-12-08; hung here, no lane can lose it.
    _money_line = [_draft("proof", LIE_LINES[1][1])]
    _landed = main._apply_audit_fixes(
        _money_line, {"replacements": {0: _draft(
            "proof", "I cleared 3 garages last month and made 400 cash.")}},
        TOPIC, NICHE)
    check("a bound replacement that still promises money does not land",
          _landed == set() and _money_line[0]["text"] == LIE_LINES[1][1],
          _money_line[0]["text"])

    # The other half of that door, measured 2026-12-17 on run 12: its proof line
    # carried no number, the credibility tooth demands one, the critic supplied
    # the figure the research had actually read -- and this door threw the
    # rewrite out for naming money, so the film parked for having none. Two
    # guards, no line that satisfies both. The door now refuses a money promise
    # the pages never receipted and accepts one they did, which is the rule the
    # SAME function already applied two checks later through line_figures_bare.
    _OLD_PROOF = "A tidy garage makes finding things easier."
    _keep_rf9 = research_engine.read_figures
    try:
        research_engine.read_figures = lambda topic="": {
            "$45 billion": SOURCE_URL}
        _g, _w = main._repair_better(
            _OLD_PROOF, "The $45 billion garage market says this pays off "
                        "in 3 hours.", "proof", TOPIC, NICHE)
        check("a rewrite quoting the figure the research read is the fix, not a lie",
              _g is True, f"{_g} {_w}")
        check("planted: the same sentence with a number no page said is refused",
              main._repair_better(
                  _OLD_PROOF, "The $900 garage market says this pays off "
                              "in 3 hours.", "proof", TOPIC, NICHE)[0] is False)
        research_engine.read_figures = lambda topic="": {}
        check("planted: with an empty shelf the money promise is refused again",
              main._repair_better(
                  _OLD_PROOF, "The $45 billion garage market says this pays off "
                              "in 3 hours.", "proof", TOPIC, NICHE)[0] is False)
    finally:
        research_engine.read_figures = _keep_rf9

    # ===== 3. planted failure: the door never touches a video park =======
    _p3 = _mk_park("ZZ_video_3", PARKED_LINES, ["hook_30s"],
                   pre_render=False)
    _bytes3 = Path(_p3).read_bytes()
    _out3 = main.park_repair(str(_p3))
    check("a finished-video park is refused, not repaired",
          "not a script park" in _out3, _out3)
    check("and its record is untouched byte for byte",
          Path(_p3).read_bytes() == _bytes3)

    # ==== 4. planted failure: a door park left no script, no guessing ====
    _p4 = _mk_park("ZZ_noscript_4", [], ["off_subject"])
    _b4 = Path(_p4).read_bytes()
    _out4 = main.park_repair(str(_p4))
    check("a park with no script says so instead of inventing one",
          "no script to repair" in _out4, _out4)
    check("and writes nothing into it", Path(_p4).read_bytes() == _b4)

    # =========== 5. the pile is worked in bounded steps, not all at once ==
    for _i in range(4):
        _mk_park(f"ZZ_bound_{_i}", PARKED_LINES, ["action_floor"],
                 mtime=_OLD + _i)
    _calls.clear()
    _out5 = main.repair_parked(only="", limit=2)
    _done5 = sorted(f.name for f in PARKED.glob("ZZ_bound*.json")
                    if _read(f).get("repaired_script"))
    check("--repair-parked without a name repairs the bound, not the pile",
          len(_out5.strip().splitlines()) == 2 and len(_done5) == 2,
          f"{len(_out5.strip().splitlines())} receipts, {len(_done5)} records")
    # ZZ_heal_1 and ZZ_lie_2 are OLDER than these and are script parks too.
    # They are not in this list because they already hold a repaired draft:
    # the pile spends its critic calls on parks nobody has read yet.
    check("the pile takes the oldest UNREPAIRED parks, and skips the "
          "repaired ones even though they are older",
          _done5 == ["ZZ_bound_0.json", "ZZ_bound_1.json"], _done5)
    _out6 = main.repair_parked(only="ZZ_bound_0", limit=3)
    check("naming a park repairs it again -- the owner's word beats the skip",
          len(_out6.strip().splitlines()) == 1
          and _read(PARKED / "ZZ_bound_0.json").get("repair_attempts") == 2,
          _out6.replace("\n", " | ")[:120])
    _out7 = main.repair_parked(only="ZZ_nosuch_run", limit=3)
    check("a name that matches no script park says so",
          "no parked SCRIPT" in _out7, _out7)

    # ====== 8. the heal seeds the repaired draft, under real conditions ==
    _rec = dict(_r1)
    _rec["tries"] = {"ship": 0, "render": 0, "rewrite": 0}
    check("a healed park with its rewrite left seeds its own draft",
          main.heal_seed_for(_rec, ["ship", "render", "rewrite"])
          and [l["text"] for l in main.heal_seed_for(_rec, ["rewrite"])]
          == REPAIRED_LINES, "")
    check("a spent rewrite buys no seed (the bound is the bound)",
          main.heal_seed_for(dict(_rec, tries={"ship": 0, "render": 2,
                                               "rewrite": 1}),
                             ["ship"]) == [], "")
    check("a still-lying repaired draft is never seeded",
          main.heal_seed_for(dict(_r2), ["ship", "render", "rewrite"]) == [],
          _r2.get("repair"))
    check("a finished-video park has no seed at all",
          main.heal_seed_for({"file": "x.mp4"}, ["ship", "render"]) == [])

    # ====== 9. what the owner is told, in the words the pile shows =======
    # retry_parked PRINTS its per-record lines and returns a summary, so
    # the words under test are captured the way the terminal shows them.
    _buf9 = io.StringIO()
    with contextlib.redirect_stdout(_buf9):
        main.retry_parked(only="ZZ_heal_1")
    _out9 = _buf9.getvalue()
    check("--retry-parked on a script park no longer says re-render",
          "re-render the topic to retry" not in _out9
          and "repaired draft on file" in _out9, _out9[:200])
    _buf9b = io.StringIO()
    with contextlib.redirect_stdout(_buf9b):
        main.retry_parked(only="ZZ_lie_2")
    _out9b = _buf9b.getvalue()
    check("and it never offers a lying draft for review",
          "only the human review left" not in _out9b, _out9b[:200])
    check("the plan line for a script park promises the repair, not a lesson",
          "repair the parked draft + render"
          == main.supervise_move(["ship", "render", "rewrite"],
                                 ["action_floor"], True),
          main.supervise_move(["ship", "render", "rewrite"],
                              ["action_floor"], True))
    check("a video park still reads as lesson + re-render",
          main.supervise_move(["ship", "render", "rewrite"],
                              ["hook_30s"], False) == "lesson + re-render")

    # ===== 10. the doors are actually wired (source, not a docstring) ====
    _src = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("--repair-parked is a real flag with a real dispatch",
          'add_argument("--repair-parked"' in _src
          and 'print(repair_parked(only=str(args.repair_parked or ""), outcome=_outcome))'
          in _src and 'night_exit_code(label="repair-parked", **_outcome)' in _src, "")
    check("the heal hands the seed to the render, not to a print",
          re.search(r"seed_script=_seed\)", _src) is not None, "")
    check("stage_script takes the seed and validates it as evidence",
          "seed_script=None" in _src
          and "Seeded {len(script)} evidence-linked lines for review." in _src
          and "validate_draft_evidence(script, _research)" in _src, "")
    _srcB = open(os.path.join(BASE, "script_ai.py"), encoding="utf-8").read()
    check("a second park in one process gets its own critic budget",
          "def reset_critic_calls" in _srcB
          and "reset_critic_calls" in _src, "")
finally:
    for _k, _v in _back.items():
        with __import__("contextlib").suppress(Exception):
            _tgt = {"main_out": (main, "OUTPUT_DIR"),
                    "emit": (failreceipt, "emit"),
                    "locked": (proc, "locked"),
                    "teach": (studio_agents, "teach"),
                    "audit": (script_ai, "audit_script"),
                    "load_cached": (research_engine, "load_cached")}.get(_k)
            if _tgt:
                setattr(_tgt[0], _tgt[1], _v)
    with __import__("contextlib").suppress(Exception):
        shutil.rmtree(TMP, ignore_errors=True)

print()
print("PASS" if not fails else f"FAIL ({len(fails)}): {fails}")
sys.exit(0 if not fails else 1)
