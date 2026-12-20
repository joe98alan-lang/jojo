"""B18: a line the machine says it forced has to arrive changed.

Measured 2026-11-06, one hour after the two instrument fixes, on a fresh
render of the parked plastic-waste topic. The log printed both promises the
repair lane makes --

    1 line(s) carry figures the research never read [4] -- forcing the cut.
    Audit kept line 1: critic's rewrite traded a checkable quantity for prose

-- and the run parked on ['hook_30s', 'arithmetic'] anyway. Not because the
teeth were wrong this time: they named slot 2, quoted the right line, and
"250C" is a count no page ever read. The teeth told the truth about a script
the repair lane had been promised to fix and did not. Line 4 scored 5 for
teaching, so it never entered the 1-2 rounds or the teach-gap round, and the
critic was never asked about the one line the force list existed for. Line 1
went the other way: the flattening guard protected a promise the hook tooth
had already rejected, so the machine kept, over the critic's own fix, the
exact words that parked the video.

Every check runs against a SIMULATED critic, so the rule is proven whether or
not a brain is reachable today.

Run: python test_forced_lines_land.py
"""
import copy
import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
os.chdir(BASE)

TMP = Path(tempfile.mkdtemp(prefix="jojo_forced_"))
fails = []
_n = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


try:
    import quality_gate as qg
    import research_engine as re_mod
    import script_ai
    import main
    from content_gen import ContentGenerator as CG

    # A shelf of our own, and a numberless one: the pages read for this
    # topic never named a figure, which is the state that made tonight's
    # "250C" unreceipted.
    re_mod.CACHE_DIR = TMP / ".topicfacts"
    re_mod.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    re_mod.BASE = TMP

    TOPIC = "From Plastic Waste To Multicrore Brand"
    re_mod.save(TOPIC, [{"text": "The label turns discarded bottles into "
                                 "shoe uppers.",
                         "url": "https://example.com/a",
                         "site": "example.com", "kind": "web"}],
                "a brief that names no numbers at all",
                "wikipedia+vendor-pages")

    # Tonight's draft, copied out of the park record verbatim.
    DRAFT = [
        {"section": "hook", "text": "How can you turn one plastic bottle "
                                    "into a sneaker in under 2 hours?"},
        {"section": "method", "text": "Ashay Bhave built the first brand "
                                      "using just 1 recycled material "
                                      "stream."},
        {"section": "step", "text": "Pick up 10 empty bottles and 5 plastic "
                                    "bags from your home trash today."},
        {"section": "step", "text": "Shred the plastics into 5-mm flakes "
                                    "with a kitchen blender."},
        {"section": "step", "text": "Melt the flakes at 250C for 8 minutes "
                                    "to form polymer pellets."},
        {"section": "step", "text": "Press the polymer pellets in a shoe "
                                    "mold for 12 minutes to shape one pair "
                                    "of sneakers."},
        {"section": "proof", "text": "Now the sneakers travel across India, "
                                     "each pair saving enough plastic to "
                                     "fill a 2-liter bottle."},
        {"section": "cta", "text": "Save this guide and hit follow for a "
                                   "new up-cycle project every week."},
    ]

    # Nothing scores 1-2 and nothing scores 3, so every score-driven round
    # stays out of the way: the only thing that can force a second ask is
    # the force list itself.
    SCORES = [4, 4, 5, 5, 5, 5, 4, 1]

    METH_FIX = "Shred 20 bottles into one shoe upper in 30 minutes."
    # The same promise, phrased so it also names the subject -- the
    # flatness guard takes this one and refuses the one above.
    METH_FIX2 = ("Turn 20 plastic bottles into one sneaker upper in "
                 "30 minutes.")
    FIG_FIX = ("Warm the flakes in a home oven on its lowest setting for "
               "5 minutes until they string together.")

    def run_critic(fixes_by_call):
        """critic_pass against a critic whose replies are scripted, in
        order. Returns (script, calls, log)."""
        calls = []

        def fake_audit(script, topic, niche="Finance", force=(), weak=()):
            calls.append({"force": [int(i) for i in (force or [])],
                          "weak": [int(i) for i in (weak or [])]})
            _give = (fixes_by_call[len(calls) - 1]
                     if len(calls) <= len(fixes_by_call) else {})
            return {"scores": list(SCORES), "fixes": dict(_give),
                    "visuals": {}}

        _old = script_ai.audit_script
        script_ai.audit_script = fake_audit
        try:
            buf = io.StringIO()
            rows = copy.deepcopy(DRAFT)
            with redirect_stdout(buf):
                out = main.critic_pass(rows, TOPIC, "Business")
        finally:
            script_ai.audit_script = _old
        return out, calls, buf.getvalue()

    def teeth(script):
        return qg.script_teeth(script, "Business", TOPIC,
                               "From plastic waste to a multicrore brand")

    print("== what the tooth sees, and what the lane used to see ==")
    _meth, _mi = qg._method_line(DRAFT, [l["text"] for l in DRAFT])
    check("the promise line sits in slot 2, found by its label",
          _mi == 1 and "recycled material stream" in _meth, _meth)
    check("and it pays off nothing concrete -- the reason the run parked",
          CG("Business")._payoff_ok(_meth) is False, "")
    check("while the invented count is unreceipted, not unsearched",
          qg.unreceipted_figures(DRAFT, TOPIC) == [(4, "250")],
          str(qg.unreceipted_figures(DRAFT, TOPIC)))

    print("== the promise line is now a forced line ==")
    _s1, _c1, _l1 = run_critic([{1: METH_FIX}, {}, {}, {}, {}])
    check("the force list carries the promise line, not just the hook",
          1 in _c1[0]["force"], _c1[0]["force"])
    check("and it still carries the invented figure",
          4 in _c1[0]["force"], _c1[0]["force"])
    check("the guard still refuses the rewrite on its own rules "
          "(it drops the subject)",
          "replacing forced line 1 anyway" in _l1, _l1[:200])
    check("but a promise the gate rejected cannot be protected by a "
          "flatness guard: the line changes",
          _s1[1]["text"] == METH_FIX, _s1[1]["text"])
    check("and with the promise in place hook_30s lets the video go",
          teeth(_s1)["checks"]["hook_30s"]["ok"] is True,
          str(teeth(_s1)["checks"]["hook_30s"]))

    print("== a forced line nobody rewrote gets asked by number ==")
    _asked = [c for c in _c1[1:] if 4 in c["weak"]]
    check("the survivor is named to the critic in its own round",
          len(_asked) == 1, [c["weak"] for c in _c1])
    check("the log says what it is doing, in the run's words",
          "were forced and no rewrite landed" in _l1, "")

    print("== and the second ask is worth a call ==")
    _s2, _c2, _l2 = run_critic([{1: METH_FIX}, {}, {4: FIG_FIX}, {}, {}, {}])
    _t2 = teeth(_s2)
    check("the invented 250 leaves the script",
          "250" not in _s2[4]["text"], _s2[4]["text"])
    check("the viewer-side line the new instruction asks for clears "
          "arithmetic", _t2["checks"]["arithmetic"]["ok"] is True,
          str(_t2["checks"]["arithmetic"]))
    check("so both teeth that parked tonight pass on the same content",
          _t2["failed"] == [], _t2["failed"])

    print("== a refusal stays honest, it does not go quiet ==")
    _s3, _c3, _l3 = run_critic([{1: METH_FIX}, {}, {}, {}, {}, {}])
    check("the critic that answers nothing is reported by index",
          "Critic left [4] as written" in _l3, _l3[-260:])
    check("and the invented figure still parks the video -- no lie ships "
          "because a repair was requested",
          "250" in _s3[4]["text"]
          and teeth(_s3)["checks"]["arithmetic"]["ok"] is False,
          str(teeth(_s3)["checks"]["arithmetic"]))

    print("== no survivor, no extra call (the budget stays whole) ==")
    _s4, _c4, _l4 = run_critic([{1: METH_FIX, 4: FIG_FIX}, {}, {}, {}])
    check("when every forced line lands first time, nothing is asked "
          "again", not any(4 in c["weak"] for c in _c4),
          [c["weak"] for c in _c4])
    check("the force round is silent when there is nothing to force",
          "were forced and no rewrite landed" not in _l4, "")
    check("and the healed draft passes both teeth",
          teeth(_s4)["failed"] == [], teeth(_s4)["failed"])

    print("== a repair may not unpaid the promise ==")
    # The 02:19 shape: another line scored 2, the critic rewrote it, and the
    # method line it replaced carried no payoff -- hook_30s reads that slot,
    # not the hook, and parked a draft the teeth had been happy with.
    _okF, _whyF = main._repair_better(METH_FIX2, DRAFT[1]["text"], "method",
                                      TOPIC, "Business")
    check("a rewrite that strips the payoff out of the method line loses",
          _okF is False and "unpaid" in _whyF, _whyF)
    _okG, _whyG = main._repair_better(DRAFT[1]["text"], METH_FIX2, "method",
                                      TOPIC, "Business")
    check("the rewrite that puts a number and a result back is taken",
          _okG is True, _whyG)
    _okH, _whyH = main._repair_better(METH_FIX2, DRAFT[1]["text"], "step",
                                      TOPIC, "Business")
    check("and the rule judges only the slot the tooth actually reads",
          _okH is True, _whyH)

    print("== the old blind spot stays closed ==")
    _s5, _c5, _l5 = run_critic([{}, {}, {}, {}])
    check("a critic that offers nothing at all still gets the force list",
          1 in _c5[0]["force"] and 4 in _c5[0]["force"], _c5[0]["force"])
    check("and on a topic nobody searched the figure is not forced "
          "(the credibility tooth owns that run)",
          qg.unreceipted_figures(DRAFT, "Nobody searched this topic") == [])

except Exception as _e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append(f"crash: {_e}")

finally:
    try:
        shutil.rmtree(TMP, ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass

print()
if fails:
    print(f"FAIL {len(fails)}: {fails}")
    sys.exit(1)
print(f"PASS {_n[0]} | SKIP 0 | FAIL 0")
