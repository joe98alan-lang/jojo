"""B50 (law A6): a line with no honest number says WHAT CHANGES, and the
machine measures that as teaching instead of parking it.

Measured on this machine's own park pile before the law went in: 64 script
parks, 29 of them once labelled action_floor -- and 0 of the parks made since
the taste-rank change (2026-11-06) name action_floor at all. What still
parks is the truth side: of the last 10, arithmetic 2 and credibility 1.
Those two are the direct cost of the opposite habit: a writer told "numbers
win" who has no number reaches for one, and a figure the pages never read
is the lie the arithmetic tooth parks on. So the law is not a style rule,
it is the legal move that replaces the invented digit:

    if you cannot say a number, say what changes it.

This test proves four things, in that order: the words are in the prompts
the models actually answer (drafter, critic, critic rubric, in both receipt
states); the repair lane ACCEPTS a rewrite written that way while still
refusing the flat prose trade it has refused since 2026-11-01; and the gate
itself stops calling the line a lie. The last is the planted failure --
the same draft with an invented figure parks on arithmetic, and with the
change instead it does not.

Building it found the block behind the law: _repair_better decided whether
a rewrite still named the subject by comparing words of FOUR letters and up,
so on a topic whose object is three letters -- fan, bag, box, rod, gym, tax,
all of them this channel's bread and butter -- it asked for the change and
then refused to keep it. That filter is now three letters with the short
function words held out of the match, and the drift control below (an
on-topic-sounding rewrite about garage boxes) is the receipt that the guard
still bites.

Offline and sandboxed: no cloud call, no render, no upload, no real lesson
ledger, no read of the real output/.
Run: python test_number_or_change.py
"""
import contextlib
import copy
import io
import os
import re
import shutil
import sys
import tempfile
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

import main
import research_engine
import script_ai

TMP = Path(tempfile.mkdtemp(prefix="numchange_"))
STATE = TMP / "state"
STATE.mkdir()
_back = {}

TOPIC = "Cool a Room Without a Fan"
NICHE = "Home"

#: The draft the law is asked to improve: one vague step, two steps whose
#: teaching is a SETTING and a DIRECTION rather than a figure, and a proof
#: that names the pages instead of a number. Its truth teeth measured 0
#: before this test was written, so a green below is a signal, not a guess.
CLEAN_SCRIPT = [
    ("hook", "One fan, 20 minutes, and the bedroom sleeps cold."),
    ("method", "Result: the room cooled in 20 minutes with one fan."),
    ("step", "Angle the fan at the hot wall, not the cold floor."),
    ("step", "Point the second fan OUT of the window, not at your face."),
    ("proof", "Check your own meter: the fan's wattage is on the sticker."),
    ("step", "Close the curtains all afternoon so the room never heats up."),
    ("proof", "The pages we read list no test that says 10 degrees."),
    ("cta", "Comment FAN and I will send the night-time layout."),
]

#: The same draft with the two numbers a writer reaches for when the rule
#: says numbers win and the pages gave none. This is the failure mode the
#: law exists to stop.
INVENTED = list(CLEAN_SCRIPT)
INVENTED[2] = ("step", "This fan covers over 200 rooms in one hour.")
INVENTED[4] = ("proof", "It cuts your bill by 40 dollars every month.")

_vague = "Run the fan and let the room cool down."
_vague_fix = "Angle the fan at the hot wall, not the cold floor."
_honest = "Wait 20 minutes before you flip the filter."
_honest_flattened = "Give it a little time and then flip the filter."
#: An off-topic rewrite, for the control below: it teaches, it names a
#: count, and it has nothing to do with a fan.
_drift_fix = "Sort the boxes into three labelled crates this weekend."


def _lines(pairs):
    return [{"section": a, "text": b} for a, b in pairs]


def _prompt_audit(**kw):
    return script_ai._audit_prompt(_lines(CLEAN_SCRIPT), TOPIC, **kw)


try:
    os.environ["JOJO_STATE_DIR"] = str(STATE)
    _back["audit"] = script_ai.audit_script
    _back["receipt"] = script_ai._receipt_block
    _back["readf"] = research_engine.read_figures

    # ============ 1. the drafter is given the move, in its own prompt =====
    _dp = script_ai._prompt(TOPIC, NICHE, [], [])
    check("the drafting prompt carries law A6",
          "A NUMBER ONLY IF YOU HAVE ONE" in _dp
          and "say WHAT CHANGES IT" in _dp, _dp[:0])
    # The law tightened since this check was written: a number the viewer
    # spends is no longer a free pass, it is a factual claim that needs the
    # same receipt. The check now polices THAT sentence.
    check("and it refuses the loophole -- a number the viewer spends is a "
          "claim, not an exemption",
          "the viewer spends are factual claims too, not" in _dp
          and "exemptions" in _dp, _dp[0:0])
    check("the invented-number ban still stands next to the law "
          "(rule 10 was not traded away)",
          "NO INCOME PROMISES" in _dp and _dp.index("NO INCOME PROMISES")
          > _dp.index("A NUMBER ONLY IF YOU HAVE ONE"), "")

    # ===== 2. the critic is given the move, in both receipt states =======
    for _rb, _figs, _tag in (("", {}, "no receipts"),
                             ("\nWHAT WE ACTUALLY READ:\n   - 40 watts\n",
                              {"40": "http://x"}, "receipts on file")):
        script_ai._receipt_block = lambda _t, _r=None, _v=_rb: _v
        research_engine.read_figures = lambda _t, _f=_figs: dict(_f)
        _p = _prompt_audit(weak=[2, 3])
        check(f"the weak-line repair asks for the change ({_tag})",
              "SAY WHAT CHANGES IT" in _p, _p[-200:])
        check(f"and still forbids inventing a figure to fill the slot "
              f"({_tag})",
              "DO NOT MAKE A NUMBER UP" in _p or "do not invent one" in _p,
              _p[-200:])
    check("a plain re-score (nobody named a line) is not padded with the "
          "law -- prompt real estate stays where the work is",
          "SAY WHAT CHANGES" not in _prompt_audit(), "")

    # ===== 3. the rubric scores the change, so the law is not a loop =====
    _base = _prompt_audit()
    check("the scoring rubric itself calls a tool-plus-change line a 4, "
          "not a 2",
          "that is a teachable move and it is a 4" in _base, _base[:0])
    check("and a slogan with a number in it is still a 1",
          "even WITH" in _base and "'zero fluff, just reps' is a 1" in _base)

    # ==== 4. the force branch still demands the receipted figure =========
    script_ai._receipt_block = lambda _t, _r=None: ("\nWHAT WE ACTUALLY READ:\n"
                                                    "   - the page says 40 watts\n")
    research_engine.read_figures = lambda _t: {"40": "http://x"}
    _pf = _prompt_audit(force=[2], weak=[5])
    # The force ask no longer orders the critic to drop a figure into the
    # slot: measured 2026-11-04, that instruction is what produced "wait up
    # to 5 minutes" -- an unrelated number forced into a slot to look
    # concrete. What the live prompt demands is the shield instead.
    check("the force ask forbids both inventing a figure and forcing an "
          "unrelated one into the slot",
          "DO NOT MAKE A NUMBER UP" in _pf
          and "do not force an unrelated figure into the slot" in _pf,
          _pf[-260:])

    # = 5. the repair lane ACCEPTS a change-not-number rewrite ============
    # This lane is the EVIDENCE critic now, so the fixture has to be a draft
    # the drafting stage could actually have written: contract lines whose
    # every quote is a byte of one saved page and whose every claim names the
    # shot that proves it. A bare {section, text} draft cannot reach this code
    # any more -- critic_pass fails closed on it, which is the whole point of
    # the 2026-12-08 cut.
    _SRC_URL = "https://example.org/fan-cooling"
    _SRC_TEXT = ("A single box fan angled at the hot wall cooled a bedroom in "
                 "20 minutes, and pointing the second fan out of the window "
                 "exhausts the hot air; closing the curtains all afternoon "
                 "keeps the room from heating up. The sticker on the motor "
                 "lists its wattage, and no test we found reports a 10 degree "
                 "drop.")
    _SNAP = {"topic": TOPIC, "engine": "web",
             "facts": [{"text": _SRC_TEXT, "url": _SRC_URL}]}
    _SID = research_engine.evidence_sources(_SNAP)[0]["id"]
    _NOTE = ("Figures come from the retrieved page; nobody on this channel "
             "claims having tested this layout at home.")

    def _eline(section, text, quote, action, claim="factual", start=None,
               result=None):
        """One line exactly as research_engine.draft_line writes it, so the
        repair is tested on the shape production produces: the words, the byte
        of page under them, and the shot that would show them."""
        return research_engine.draft_line({
            "section": section, "text": text, "keyword": "fan",
            "claim_type": claim,
            "support": [] if claim == "editorial" else
            [{"source_id": _SID, "quote": quote}],
            "support_note": _NOTE,
            "demonstration_required": {
                "starting_state": start or
                "Bedroom warm, curtains open, fan on the floor",
                "action": action,
                "observable_result": result or
                "Room reads cooler than at the start"}})

    _draft = [
        _eline("hook", CLEAN_SCRIPT[0][1], "cooled a bedroom in 20 minutes",
               "Set one box fan running and start a timer",
               start="Warm bedroom at bedtime",
               result="Timer at 20 minutes, thermometer below the first reading"),
        _eline("method", CLEAN_SCRIPT[1][1], "cooled a bedroom in 20 minutes",
               "Read the thermometer 20 minutes after the fan starts",
               result="The 20-minute reading written beside the first one"),
        _eline("step", _vague, "A single box fan angled at the hot wall",
               "Run the fan and wait"),
        _eline("step", CLEAN_SCRIPT[3][1],
               "pointing the second fan out of the window exhausts the hot air",
               "Aim the second fan at the open window"),
        _eline("proof", CLEAN_SCRIPT[4][1],
               "The sticker on the motor lists its wattage",
               "Photograph the wattage sticker on the motor",
               result="The sticker's wattage legible on screen"),
        _eline("step", _honest, "20 minutes", "Wait, then flip the filter"),
        _eline("proof", CLEAN_SCRIPT[6][1],
               "no test we found reports a 10 degree drop",
               "Show the retrieved page beside the claim",
               result="The page on screen with no 10-degree figure in it"),
        _eline("cta", CLEAN_SCRIPT[7][1], "", "Hold the layout card to camera",
               claim="editorial"),
    ]
    #: The critic's two proposals, each a WHOLE line: new words, their own
    #: quote, their own shot.
    _fix_teach = _eline("step", _vague_fix,
                        "A single box fan angled at the hot wall",
                        "Angle the fan at the hot wall, not the cold floor",
                        result="Air throwing across the wall instead of the floor")
    _fix_flat = _eline("step", _honest_flattened, "20 minutes",
                       "Wait an unclear while, then flip the filter")
    _force_seen = []

    _asked = []

    def _fake_audit(script, topic, niche="Finance", force=(), weak=(),
                    research=None, hook_target=""):
        """Two moves at once, so one call proves both halves of the seam: the
        vague line gets the law's rewrite, and the honest-quantity line gets
        the flat prose the guard has refused since 2026-11-01. Fixes come back
        in the evidence shape -- {index: whole_line} -- because a rewrite with
        no quote and no shot is the retired lane, and _apply_audit_fixes
        raises on it. force is recorded, not ignored: it is the list of lines
        production accused of carrying a figure no page read."""
        _force_seen.append(sorted(int(i) for i in force))
        _asked.append({"force": sorted(int(i) for i in force),
                       "weak": [int(i) for i in weak],
                       "hook": str(hook_target or "")})
        _repl = {}
        _sc = []
        for _i, _l in enumerate(script):
            _t = str(_l.get("text", ""))
            if _t == _vague:
                _repl[_i] = copy.deepcopy(_fix_teach)
            elif _t == _honest:
                _repl[_i] = copy.deepcopy(_fix_flat)
            _sc.append(4 if _t in (_vague, _honest) else 5)
        return {"scores": _sc, "replacements": _repl, "rejected": {}}

    script_ai.audit_script = _fake_audit
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _out = main.critic_pass(copy.deepcopy(_draft), TOPIC, NICHE,
                                research=_SNAP)
    _log = _buf.getvalue()
    _texts = [l["text"] for l in _out]
    check("the vague line came back carrying a setting and a direction",
          _vague_fix in _texts, _texts)
    check("and the shot was changed with the words, so the repair films "
          "the new idea",
          "Angle the fan at the hot wall, not the cold floor"
          in str(_out[2]["visual"]), _out[2]["visual"])
    check("the law's rewrite survives the gate's own teaching measure",
          int(_out[2].get("teach") or 0) >= 4, _out[2].get("teach"))
    check("the rewrite brought its own quote and its own binding, not the "
          "old line's",
          _out[2]["support"][0]["quote"] in _SRC_TEXT
          and _out[2]["_draft_binding"]
          == research_engine.draft_line(_fix_teach)["_draft_binding"]
          and _out[2]["_draft_binding"] != _draft[2]["_draft_binding"],
          _out[2]["support"][0]["quote"])
    check("planted failure: the guard still refuses trading an honest "
          "quantity for prose",
          _honest in _texts and _honest_flattened not in _texts,
          _texts[5:6])
    check("and it says so in the open",
          "checkable quantity" in _log, _log[:0])
    check("the line it refused to rewrite kept its evidence untouched",
          _out[5]["_draft_binding"] == _draft[5]["_draft_binding"]
          and _out[5]["support"] == _draft[5]["support"], _out[5]["text"])
    check("and production accused the draft of no bare figure (every number "
          "it speaks is time the viewer spends, which the extractor does not "
          "count as a world claim)", _force_seen == [[]], _force_seen)

    # ---- the teeth report goes back to the judge that made it ----
    # quality_gate parks on action_floor after counting concreteness per line,
    # and hook_30s after reading the opener for a number and a stake. Measured
    # 2026-12-15 21:48 (output/.heal_topic.log): the run printed "Specificity:
    # [1, 2, 0, 0, 1, 0, 0, 0] (3/8 lines concrete)", parked on action_floor,
    # and never once sent those line numbers to the one call that can rewrite
    # them. Same offline measure, asked by number, on the critic call it paid
    # for anyway.
    from content_gen import specificity_scores as _specf  # noqa: E402
    _sp0 = _specf(_draft)
    _zeros = [i for i, _v in enumerate(_sp0) if not int(_v or 0)]
    _exp = [i for i in _zeros if i not in _asked[-1]["force"]]
    if 0 in _exp:
        _exp = [0] + [i for i in _exp if i != 0]
    _exp = _exp[:3]
    check("every line the gate counts as unteachable is named to the critic",
          bool(_zeros) and _asked[-1]["weak"] == _exp,
          f"zeros={_zeros} asked={_asked[-1]['weak']}")
    check("three at most, because a critic asked to rewrite six answers four",
          len(_asked[-1]["weak"]) <= 3, _asked[-1]["weak"])
    check("the opening breath is asked before the tail",
          not _zeros or 0 in _asked[-1]["weak"] or _zeros[0] != 0
          or bool(_asked[-1]["force"]), _asked[-1]["weak"])
    check("a run with no lab winner asks for none",
          _asked[-1]["hook"] == "", repr(_asked[-1]["hook"]))

    _hook = ("The first AI tool will assist mistake costs 2 weekends. "
             "Skip it like this.")
    _buf2 = io.StringIO()
    with contextlib.redirect_stdout(_buf2):
        main.critic_pass(copy.deepcopy(_draft), TOPIC, NICHE, research=_SNAP,
                         hook_target=_hook)
    check("the tested hook shape travels to the judge",
          _asked[-1]["hook"] == _hook, _asked[-1]["hook"][:60])

    _p0 = script_ai._audit_prompt(_draft, TOPIC, (), (), _SNAP)
    _p1 = script_ai._audit_prompt(_draft, TOPIC, (), (), _SNAP,
                                  hook_target=_hook)
    check("and the critic is told to copy the shape, never the figures",
          "TESTED HOOK" in _p1 and "Copy its STRUCTURE only" in _p1
          and "Do not air its figures" in _p1 and _hook in _p1, "")
    check("no hook target, no new clause: the prompt stays the bytes the "
          "three-brain race is scored on",
          _p1.startswith(_p0) and len(_p1) > len(_p0), len(_p1) - len(_p0))
    check("a runaway template line is clipped, not pasted whole",
          "TESTED HOOK" in script_ai._audit_prompt(
              _draft, TOPIC, (), (), _SNAP, hook_target="z" * 400)
          and "z" * 181 not in script_ai._audit_prompt(
              _draft, TOPIC, (), (), _SNAP, hook_target="z" * 400))
    check("empty or whitespace hook leaves the prompt alone",
          script_ai._audit_prompt(_draft, TOPIC, (), (), _SNAP,
                                  hook_target="   ") == _p0)

    # THE SAME SHAPE AT THE FIRST DRAFT, not only at the repair. The gate has
    # failed the opener three runs running ("hook names the topic but promises
    # no number, deadline or loss") while the lab had already ranked a shape
    # that holds; the critic could only be asked AFTER a weak line was written.
    _c0 = script_ai._hook_shape_clause("")
    _c1 = script_ai._hook_shape_clause(_hook)
    check("no tested shape, no clause: the draft prompt keeps its bytes",
          _c0 == "", repr(_c0)[:60])
    check("the draft is told to copy the shape and barred from its figures",
          "TESTED OPENING SHAPE" in _c1 and "SHAPE only" in _c1
          and "do not air its figures" in _c1 and "supplied excerpts" in _c1,
          _c1[:70])
    check("a runaway template line reaches the draft clipped",
          _hook[:120] in _c1 and "z" * 181 not in script_ai._hook_shape_clause(
              "z" * 400), len(_c1))
    _hints = []

    def _record_hint(*a, **kw):
        _hints.append(kw.get("hint") or (a[4] if len(a) > 4 else ""))
        return None

    _keep = (script_ai.api_key, script_ai._ollama_draft, script_ai._openai_draft)
    _gk = os.environ.pop("GROQ_API_KEY", None)
    script_ai.api_key = lambda: ""
    script_ai._ollama_draft = _record_hint
    script_ai._openai_draft = _record_hint
    _buf4 = io.StringIO()
    try:
        with contextlib.redirect_stdout(_buf4):
            script_ai.generate_ai_script(TOPIC, NICHE, [], [],
                                         hint="EXCERPTS", hook_target=_hook)
    finally:
        (script_ai.api_key, script_ai._ollama_draft,
         script_ai._openai_draft) = _keep
        if _gk is not None:
            os.environ["GROQ_API_KEY"] = _gk
    check("and the shape really travels to the brain that answers",
          _hints and all("TESTED OPENING SHAPE" in _h and
                         "EXCERPTS" in _h for _h in _hints), _hints[:1])

    # The seal-reuse law costs no call for a taste complaint: a draft whose
    # every line carries its own sealed teaching score is not re-judged because
    # a template hook is waiting. Breaking that is how the 2026-11-06 capped
    # brain killed a draft over two edited sentences.
    def _never_audited(*a, **kw):
        _asked.append({"force": [], "weak": [], "hook": "PAID"})
        return {"scores": [], "replacements": {}, "rejected": {}}

    from research_engine import teach_seal as _sealF  # noqa: E402
    _stamped = copy.deepcopy(_draft)
    for _l in _stamped:
        _st = _sealF(_l, 4)
        _l["teach"] = {"score": _st["score"], "seal": _st["seal"]}
    _asked_before = len(_asked)
    script_ai.audit_script = _never_audited
    _buf3 = io.StringIO()
    try:
        with contextlib.redirect_stdout(_buf3):
            _same = main.critic_pass(_stamped, TOPIC, NICHE, research=_SNAP,
                                     hook_target=_hook)
    finally:
        script_ai.audit_script = _fake_audit
    check("the tested hook never buys a second review past a sealed draft",
          len(_asked) == _asked_before and "reused" in _buf3.getvalue(),
          _buf3.getvalue().strip()[-90:])
    check("and the draft comes back whole", len(_same) == len(_draft),
          len(_same))

    # The cap and the order are rules, not wishes: production asks the critic
    # for at most three named lines, and asks for the opening breath before the
    # tail. Proved on the real lane by standing in for the concreteness measure,
    # so a widened cap or a reordered ask shows up red here rather than as a
    # five-fix answer that never arrives.
    import content_gen as _cgF  # noqa: E402
    _real_spec = _cgF.specificity_scores
    try:
        _cgF.specificity_scores = lambda sc: [0] * 8
        _buf4 = io.StringIO()
        with contextlib.redirect_stdout(_buf4):
            main.critic_pass(copy.deepcopy(_draft), TOPIC, NICHE,
                             research=_SNAP)
        check("six unteachable lines still asks for three, not the whole draft",
              _asked[-1]["weak"] == [0, 1, 2], _asked[-1]["weak"])
        _cgF.specificity_scores = lambda sc: [0, 1, 1, 1, 1, 1, 1, 0]
        _buf5 = io.StringIO()
        with contextlib.redirect_stdout(_buf5):
            main.critic_pass(copy.deepcopy(_draft), TOPIC, NICHE,
                             research=_SNAP)
        check("and the 0:00 breath is named before the closing line",
              _asked[-1]["weak"] == [0, 7], _asked[-1]["weak"])
        check("the ask says the tested shape is in hand when it is",
              "with the tested hook shape in hand" in
              (lambda: (_buf4.getvalue() + _buf5.getvalue()))()
              or "not available to this run" in _buf4.getvalue(),
              _buf4.getvalue().strip()[-80:])
    finally:
        _cgF.specificity_scores = _real_spec
    _still = True
    try:
        research_engine.validate_draft_evidence(_out, _SNAP)
    except Exception as _e:  # noqa: BLE001
        _still = str(_e)
    check("every line still stands on the snapshot after the repair",
          _still is True, _still)
    check("planted failure: a rewrite that stopped naming the subject is "
          "still refused (the 3-letter fix did not open the door)",
          main._repair_better(_vague, _drift_fix, "step", TOPIC, NICHE)[0]
          is False, main._repair_better(_vague, _drift_fix, "step",
                                        TOPIC, NICHE))
    check("and the reason it was refused is the naming rule, not luck",
          "naming" in main._repair_better(_vague, _drift_fix, "step",
                                          TOPIC, NICHE)[1], "")

    # ===== 6. the decisive measurement: the tooth the law moves ==========
    _t_lie = main._draft_teeth(_lines(INVENTED), TOPIC, NICHE)
    _t_law = main._draft_teeth(_lines(CLEAN_SCRIPT), TOPIC, NICHE)
    check("planted failure: a figure the pages never read parks the draft "
          "on a TRUTH tooth",
          _t_lie[0] >= 1 and "arithmetic" in _t_lie[2], _t_lie)
    check("the same draft with the change instead of the number has no "
          "arithmetic tooth left -- and the one truth tooth it does carry is "
          "the evidence door every unreviewed draft carries",
          "arithmetic" not in _t_law[2] and _t_law[0] == 1
          and "evidence" in _t_law[2], _t_law)
    check("and the difference is only the two lines the law rewrites",
          sum(1 for a, b in zip(INVENTED, CLEAN_SCRIPT) if a != b) == 2, "")

    # ==== 7. the limit, written down where the code can be read ==========
    # The offline fallback (a draft with no critic stamps at all) counts
    # digits and named specifics and does NOT see a change. That is the
    # honest edge of this law: it is carried by the critic's 1-5 stamp, and
    # since 2026-11-06 the teaching floor ranks drafts instead of vetoing
    # them, so a figureless line cannot park a video either way. If that
    # ever changes, this check goes red on purpose.
    from quality_gate import concrete_lines as _cl
    check("the offline concrete counter stays blind to a figureless "
          "change (recorded limit, not a bug to re-find)",
          _cl([_vague_fix], TOPIC) == 0 and _cl([_honest], TOPIC) >= 1,
          f"{_cl([_vague_fix], TOPIC)} vs {_cl([_honest], TOPIC)}")
finally:
    script_ai.audit_script = _back["audit"]
    script_ai._receipt_block = _back["receipt"]
    research_engine.read_figures = _back["readf"]
    with contextlib.suppress(Exception):
        shutil.rmtree(TMP, ignore_errors=True)

print()
print("PASS" if not fails else f"FAIL ({len(fails)}): {fails}")
sys.exit(0 if not fails else 1)
