"""B19: one draft against eight vetoes is a lottery; several drafts and a
ranking is a machine.

Measured 2026-11-06 across the whole pile, not one night: 114 scripts
written, 60 (53%) died at the script teeth before voice, clips or render
cost anything, and of the 54 that reached a render 23 were rejected AFTER
the render was paid for. The individual judges are not the problem -- each
one bites about one draft in ten (hook_30s 9%, credibility 8%, twist 8%,
story_chain 10%) -- the problem is EIGHT of them wired in series, each
holding a solo veto, against ONE draft: 0.9^8, the run lives about one time
in two, whoever writes it. Three clicks on the same topic at 00:46, 01:23
and 02:03 died on three different pairs of teeth. A park was a dice roll,
not a verdict -- and it is why a click produced an error instead of a video.

The change: the draft stage writes up to SCRIPT_CANDIDATES drafts, each in a
different shape, the SAME teeth read all of them, and the best honest one is
kept. Truth rules keep their veto -- no competition wins the right to lie;
taste rules became a ranking at the draft stage and a report at the park
point, because a hand-written judge that has never met a view does not get
to delete a click.

Run: python test_drafts_compete.py
"""
import inspect
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"

import main  # noqa: E402
import quality_gate as qg  # noqa: E402
import script_ai  # noqa: E402

fails = []
total = 0


def check(name, cond, detail=""):
    global total
    total += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


TOPIC = "From Plastic Waste To Multicrore Brand"
NICHE = "Business"


def mk(hook, meth, hot_step, proof=None):
    """An 8-line draft in the standard shape, with the three slots that
    decide the ranking varied."""
    return [
        {"section": "hook", "text": hook},
        {"section": "method", "text": meth},
        {"section": "step", "text": "Pick up 10 empty bottles from your "
                                    "home trash today."},
        {"section": "step", "text": "Shred them into 5 mm flakes with a "
                                    "kitchen blender."},
        {"section": "step", "text": hot_step},
        {"section": "step", "text": "Cut the sheet into uppers and stitch "
                                    "them with recycled thread."},
        {"section": "proof", "text": proof or "We checked Ashay Bhave in "
                                              "Mumbai, the page names 11 "
                                              "shoes per kg."},
        {"section": "cta", "text": "Save this for payday and start "
                                   "sourcing plastic today."},
    ]


CLEAN = mk("How can you turn 10 bottles into a sneaker brand?",
           "Turn 20 bottles into one upper in 30 minutes.",
           "Heat the flakes on a stove for 8 minutes until they fuse.")
CLEAN2 = mk("What if 10 bottles became a sneaker brand in 2 hours?",
            "Cut one upper from 20 bottles in 30 minutes with scissors.",
            "Warm the flakes for 5 minutes until they string together.")
# The 02:03 shape: a promise that pays off nothing AND a count no page read.
LIAR = mk("How can you turn bottles into a brand?",
          "Ashay Bhave built the first brand using just 1 recycled "
          "material stream.",
          "Melt the flakes at 250C for 8 minutes to form polymer pellets.")
# Honest, but the promise line carries no result: one taste tooth, no lie.
TASTE_ONLY = mk("How can you turn bottles into a brand?",
                "Ashay Bhave built the first brand using just 1 recycled "
                "material stream.",
                "Heat the flakes on a stove for 8 minutes until they fuse.")

print("== the split that makes this safe ==")
_tr, _ta, _f = main._draft_teeth(LIAR, TOPIC, NICHE)
check("an invented figure is a TRUTH failure, and it is counted as one",
      _tr >= 1 and "arithmetic" in _f, _f)
check("while a flat promise is only a taste failure",
      main._draft_teeth(TASTE_ONLY, TOPIC, NICHE) ==
      (0, main._draft_teeth(TASTE_ONLY, TOPIC, NICHE)[1],
       main._draft_teeth(TASTE_ONLY, TOPIC, NICHE)[2])
      and "arithmetic" not in main._draft_teeth(TASTE_ONLY, TOPIC, NICHE)[2],
      main._draft_teeth(TASTE_ONLY, TOPIC, NICHE))
check("and a clean draft has nothing biting at all",
      main._draft_teeth(CLEAN, TOPIC, NICHE)[2] == [],
      main._draft_teeth(CLEAN, TOPIC, NICHE))

print("== the ranking ==")
check("a lying draft never beats an honest one that is already clean",
      main.pick_draft([LIAR, CLEAN], TOPIC, NICHE) == 1, "")
check("and honesty outranks a clean draft's own comfort: liar first in "
      "the list, still not picked",
      main.pick_draft([LIAR, TASTE_ONLY], TOPIC, NICHE) == 1, "")
check("ties go to the earlier draft, so the same drafts always make the "
      "same video",
      main.pick_draft([CLEAN, CLEAN2], TOPIC, NICHE) == 0, "")
check("when every draft lies, the least dishonest is picked -- never a "
      "random one",
      main.pick_draft([LIAR, LIAR], TOPIC, NICHE) == 0, "")
check("an empty pile is answered, not raised",
      main.pick_draft([], TOPIC, NICHE) == 0, "")

print("== the shape of the new stage ==")
_src = inspect.getsource(main.stage_script)
check("the draft stage loops over candidates instead of taking one shot",
      "for _ci in range(max(1, SCRIPT_CANDIDATES))" in _src, "")
check("it stops paying for drafts as soon as one is unarguable",
      "if not _tr and not _ta:" in _src, "")
check("each extra draft gets its own shape, not the same shape four times",
      "begin_draft as _bdC" in _src, "")
check("the critic still reads ONE draft -- the kept one -- so repair costs "
      "do not multiply with the pile",
      _src.count("critic_pass(script, topic, niche)") == 3,
      _src.count("critic_pass(script, topic, niche)"))
check("the pre-render park is still there: ranking drafts did not delete "
      "the teeth",
      "pre-render PARK (script teeth)" in
      inspect.getsource(main.run_automation_pipeline), "")
check("truth teeth are named as vetoes, not folded into the ranking",
      set(main.SCRIPT_TRUTH_TEETH) == {"arithmetic", "lived_claim",
                                       "credibility", "reasoning_leak",
                                       # B59 (measured 2026-11-10): a title
                                       # that stops on "from:" is not a
                                       # matter of opinion, and 19 of the 31
                                       # titles on this channel's own files
                                       # do exactly that.
                                       "title_lint"},
      main.SCRIPT_TRUTH_TEETH)
check("and the stage that now competes is the one a click actually runs",
      "stage_script(" in inspect.getsource(main.run_automation_pipeline), "")

print("== who still holds a veto ==")
_tr, _ta = main.teeth_split(["twist", "action_floor"])
check("a taste complaint on its own stops nothing",
      _tr == [] and _ta == ["twist", "action_floor"], (_tr, _ta))
_tr2, _ta2 = main.teeth_split(["arithmetic", "twist"])
check("a number the pages never read still stops the click",
      _tr2 == ["arithmetic"] and _ta2 == ["twist"], (_tr2, _ta2))
_names = set(((qg.script_teeth(LIAR, NICHE, TOPIC, "") or {})
              .get("checks") or {}))
# B36 (2026-11-06) added the fourth veto. 12 of the 552 lines spoken by that
# day's videos were the local brain's own deliberation, and no taste repair
# makes "Maybe it's a typo?" into a step -- so it joins the names that stop
# the click rather than the five that only get to complain.
# B59 (2026-11-10) added the fifth: the shape of a title is decidable, and
# the shipped pile was 19 broken titles out of 31.
check("all ten judges are sorted: five keep the veto, five only speak "
      "-- and nothing is left unclassified",
      _names == set(main.SCRIPT_TRUTH_TEETH) | {"hook_30s", "title_taste",
                                                "story_chain", "twist",
                                                "action_floor"},
      sorted(_names))
check("the park point asks the truth names, not the whole complaint list",
      "if _truth or _fatal_title:" in inspect.getsource(main.run_automation_pipeline)
      and 'if not _pre.get("ok"):' not in
      inspect.getsource(main.run_automation_pipeline), "")

print("== four drafts have to be four shapes ==")
_TMP = Path(tempfile.mkdtemp(prefix="jojo_skel_"))
_base = script_ai._BASE
script_ai._BASE = _TMP  # no .last_skeleton.json: the ledger starts clean
try:
    check("with an empty pile the first draft takes the first shape",
          script_ai.pick_skeleton([]) == "standard", "")
    check("a pile that already holds that shape gets a different one -- "
          "tonight all four drafts came back 'standard'",
          script_ai.pick_skeleton(["standard"]) == "proof-first", "")
    check("and the third draft takes the third shape, not a repeat",
          script_ai.pick_skeleton(["standard", "proof-first"])
          == "fail-first", "")
    check("a pile of four is still answered with a real shape, never "
          "nothing",
          script_ai.pick_skeleton(["standard", "proof-first", "fail-first"])
          in script_ai.SKELETONS, "")
    check("the draft stage hands the pile over, so the rotation knows "
          "what is taken",
          "_bdC(_skels)" in _src, "")
finally:
    script_ai._BASE = _base
    shutil.rmtree(_TMP, ignore_errors=True)

print("== the ranking has to prefer a filmable draft ==")
# Measured 03:20 on this laptop's own click: two honest drafts, the pile kept
# the one with FEWER taste complaints, and that draft said something checkable
# in 1 of 8 lines -- the filler door then killed the run. Taste is a
# preference; a script nobody can film is not.
_VAGUE = [{"section": "hook", "text": "Can ordinary people build brands?"}] + [
    {"section": s, "text": t} for s, t in (
        ("method", "The founder used recycled material to make shoes."),
        ("step", "Think about what waste could become."),
        ("step", "Imagine a product people would buy."),
        ("step", "Talk about why it matters."),
        ("step", "Consider how the brand feels."),
        ("proof", "The brand became well known across the country."),
        ("cta", "Follow for more stories like this."))]
_FILMABLE = mk("How can you turn bottles into a sneaker?",
               "Turn 20 plastic bottles into one sneaker upper in "
               "30 minutes.",
               "Warm the flakes in a home oven for 5 minutes until they "
               "string together.")
check("the door's own measure is what the ranking reads: 1 line here, "
      f"{main._draft_concrete(_FILMABLE)} there",
      main._draft_concrete(_VAGUE) < 2 <= main._draft_concrete(_FILMABLE),
      (main._draft_concrete(_VAGUE), main._draft_concrete(_FILMABLE)))
check("and the filmable draft wins whichever seat it is dealt",
      main.pick_draft([_VAGUE, _FILMABLE], TOPIC, NICHE) == 1
      and main.pick_draft([_FILMABLE, _VAGUE], TOPIC, NICHE) == 0, "")
# The isolation, because real teeth cannot be aimed that precisely: same
# honesty, the vague draft is NICER to the taste judges, and it still comes
# second. Under the key that ran at 03:20 it won, and that is what cost the
# click.
_t, _c = main._draft_teeth, main._draft_concrete
try:
    main._draft_teeth = (lambda s, tp, nc: (0, 0, []) if s is _VAGUE
                         else (0, 2, []))
    main._draft_concrete = lambda s: 1 if s is _VAGUE else 6
    check("taste comfort alone cannot buy a draft its place: fewer "
          "complaints, still second",
          main.pick_draft([_VAGUE, _FILMABLE], TOPIC, NICHE) == 1, "")
    main._draft_concrete = lambda s: 4
    check("and when both drafts are equally filmable the judges' comfort "
          "is back in charge",
          main.pick_draft([_VAGUE, _FILMABLE], TOPIC, NICHE) == 0, "")
finally:
    main._draft_teeth, main._draft_concrete = _t, _c

print("== a death that leaves no paper never happened ==")
import failreceipt  # noqa: E402
_real_emit = failreceipt.emit
failreceipt.emit = lambda *a, **k: None  # no live ledger in a test
_out = main.OUTPUT_DIR
_tmp_out = Path(tempfile.mkdtemp(prefix="jojo_park_"))
main.OUTPUT_DIR = _tmp_out
try:
    check("the filler door is named, not quoted",
          main.script_door(RuntimeError("Script is filler (1/8 lines "
                                        "concrete). Aborting")) == "filler",
          "")
    check("so is the off-subject door, and an unknown abort stays honest "
          "as abort",
          main.script_door(RuntimeError("Script never names its subject "
                                         "(0/8 lines)")) == "off_subject"
          and main.script_door(RuntimeError("something new")) == "abort", "")
    _p = main.park_script("RUN_PROBE_1", TOPIC, NICHE, None, "",
                          ["filler"], "pre-render PARK (script door: filler)")
    _rec = json.loads((Path(_p)).read_text(encoding="utf-8"))
    check("a door death writes the same kind of record the teeth write, so "
          "the count sees it and the healer can find it",
          bool(_p) and _rec["pre_render"] is True
          and _rec["failed"] == ["filler"] and _rec["run_id"] ==
          "RUN_PROBE_1", _rec.get("error"))
    check("and the door park does not pretend a script exists",
          _rec["script"] == [] and _rec["file"] == "", _rec["file"])
finally:
    main.OUTPUT_DIR = _out
    failreceipt.emit = _real_emit
    shutil.rmtree(_tmp_out, ignore_errors=True)

print("== the arithmetic of the change ==")
_p1 = 54.0 / 114  # measured: one draft reaches a render
_p4 = 1 - (1 - _p1) ** 4
check("one draft in four is the measured law: 47% for a single draft, "
      f"{_p4 * 100:.0f}% for four",
      3 <= main.SCRIPT_CANDIDATES <= 5 and _p4 > 0.85,
      f"p1={_p1:.2f} p4={_p4:.2f}")
check("and the cap is real, so a click cannot spend the day's quota",
      main.SCRIPT_CANDIDATES == 4, main.SCRIPT_CANDIDATES)

print()
if fails:
    print(f"FAIL {len(fails)}: {fails}")
    sys.exit(1)
print(f"PASS {total} | SKIP 0 | FAIL 0")
