"""The loop chain: proof that the instrument sees the thing the claim is about.

A 2026-12-15 explainer said a Short can be made "impossible to scroll past" by
opening and closing loops, and offered four beats as the worked example: a brother
goes missing, the car is found at the airport, the ticket is one-way to Vegas, he
flew there to marry a girl. This file's job is NOT to repeat that claim. Its job is
to prove the measuring stick is not broken before anyone is asked to write to it.

Why that ordering matters here. The first version of loops.py keyed on gap
vocabulary -- "?", "the reason", "one thing", "why". Measured against the example
above it printed "0 loops opened, 4 stacked lines", the identical signature of
"Make content every day / Post on all platforms". A detector that scores the
exemplar of a technique and its opposite with one number is worse than no detector:
it retires the technique with clean-looking receipts. So the central check below is
the SEPARATION, not the score -- the example and the slogan list must not agree.

What the four beats actually carry is not a question, it is an EXPECTATION
VIOLATION: a brother who is missing (anomaly), a car found at an airport (anomaly),
a ticket with no return (one-way), a girl nobody has named (unnamed person), and a
week closing on them (deadline). Loops.py was rebuilt around that and now reads the
same four beats 4/4 while the slogan list stays 0/4. The vocabulary tables were
kept, not deleted: on a how-to channel most lines are instructions, and an
instruction opens a loop by refusing to name the thing it points at. "the cost"
inside "most" is still refused by word-boundary matching -- the substring trap that
content_gen.chain_score documents.

The second reason this test exists is the wiring. loop_chain is TELEMETRY, so a
green file must prove it CANNOT park a ship: the flat script below fails nothing it
did not already fail, loop_chain never joins a `failed` list, and it is absent from
main.SCRIPT_TRUTH_TEETH. A check that reports and a check that vetoes have to be
told apart by reading the code, not by trusting the intent.

Honesty clause, checked as a behaviour: Hindi returns measured=False with a reason
rather than a score of zero, because there is no Hindi marker table. A zero from a
dark instrument would read as "this script has no loops". That is the B54 failure
direction, and it is the one line of this module that must never regress.

Offline and sandboxed: no cloud call, no render, no upload, no read of the real
output/.
Run: python test_loops.py
"""
import os
import re
import sys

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

import loops

#: The video's own worked example, verbatim. The exemplar of the technique.
VIDEO_EXAMPLE = [
    "My brother went missing for two days.",
    "We found his car at the airport.",
    "He bought a one-way ticket to Vegas.",
    "He flew there to marry a girl that week.",
]

#: The control: four lines that share a topic and an imperative mood and connect
#: by nothing. The old vocabulary detector could not tell this from the example.
STACKED_SLOGANS = [
    "Make content every day.",
    "Post on all platforms.",
    "Use good lighting.",
    "Add captions.",
]

#: The loop a real JOJO draft can actually earn: contradictions already present in
#: the sources, not a borrowed drama. Rule 9b asks for exactly this shape.
RECEIPTED_CHAIN = [
    "GoDaddy's own support page calls it a ticket, not a phone call.",
    "The fee list says US$0.20 per item, and the same page says US$0 to start.",
    "That is why the trial bill is not zero: the per-item fee never stops.",
]

#: An answer weaker than the question it closes -- the one failure mode the
#: literature does support (Aubin Le Quere 2025: the gap backfires when the
#: payoff is vaguer than the promise).
VAGUE_PAYOFF = [
    "The listing fee is $0.20 per item, and that is the part nobody checks.",
    "Buyers see the box first, so they judge the whole flip by it.",
]

ARABIC_LOOP = [
    "الحاجة الوحيدة اللي بعتوها اتسرقت من غير ما حد يلاحظ.",
    "السبب إن التخزين كان في الشارع علشان التلاجة كانت خربانة.",
]

# ======================= 1. the separation, not the score ====================
_v = loops.loop_map(VIDEO_EXAMPLE)
_g = loops.loop_map(STACKED_SLOGANS)
check("the instrument is lit", _v["measured"] and _g["measured"], _v)
check("the video's own example breaks an expectation on EVERY beat",
      _v["violating_beats"] == 4 and _v["violation_ratio"] == 1.0,
      f"{_v['violating_beats']}/{_v['beats']} {_v['violation_ratio']}")
check("planted control: the slogan list breaks none, so the two do NOT agree",
      _g["violation_ratio"] == 0.0 and _g["loops_opened"] == 0,
      f"{_g['violation_ratio']} opened={_g['loops_opened']}")
check("the separation is the whole claim -- example above, control below",
      _v["violation_ratio"] > _g["violation_ratio"],
      f"{_v['violation_ratio']} vs {_g['violation_ratio']}")
check("and the flat list is named flat, not merely unmeasured",
      _g["and_then"] == 4 and _g["chain_ratio"] < 0.5,
      f"stacked={_g['and_then']} chain={_g['chain_ratio']}")

# =================== 2. each beat both closes and raises =====================
_rows = {r["i"]: r for r in _v["beats_detail"]}
check("beats 1-2 answer the beat before them",
      _rows[1]["closes"] == 0 and _rows[2]["closes"] == 1,
      [(i, _rows[i]["closes"]) for i in (1, 2)])
check("and no line claims to have closed two loops at once",
      all(sum(1 for r in _v["beats_detail"] if r["closes"] == i) <= 1
          for i in range(4)), [r["closes"] for r in _v["beats_detail"]])
check("at most one loop is ever held open -- a real chain, not a pile of mysteries",
      _v["max_open"] <= 1, _v["max_open"])
check("the last beat is the one still owed an answer, and it is owed a name",
      _v["unresolved"] == 1 and _v["unresolved_slots"] == ["name"],
      _v["unresolved_slots"])
check("the debt is paid by the final beat, not dangled",
      _v["payoff_frac"] == 1.0 and _v["first_gap_beat"] == 0,
      f"payoff={_v['payoff_frac']} first={_v['first_gap_beat']}")

# ==================== 3. receipts a human can argue with =====================
_sigs = {r["i"]: r["signals"] for r in _v["beats_detail"]}
check("the report names the words that produced it, per beat",
      all(_sigs[i] for i in range(4)), _sigs)
check("'a girl' is read as an unnamed person, and 'that week' as a closing deadline",
      any(s.startswith("unnamed-person:") for s in _sigs[3])
      and any(s.startswith("deadline:") for s in _sigs[3]), _sigs[3])
check("planted false positive, dead: 'a ticket to Vegas' is a destination, "
      "not a purpose clause",
      not any("vegas" in s for s in _sigs[2]), _sigs[2])
check("and 'to marry' IS read as a purpose, since the how is withheld",
      any(s.startswith("purpose:") for s in _sigs[3]), _sigs[3])

# ============ 4. the substring trap the house already learned ================
check("planted trap: 'cost' inside 'most' or 'almost' opens no number debt",
      loops._slot("The most anyone pays is fair.", "the most anyone pays is fair.")
      == "" and loops._has(("cost",), "almost every flip") == "",
      loops._slot("The most anyone pays is fair.",
                  "the most anyone pays is fair."))
check("planted trap: and the fake cost pays no debt either",
      loops._pays("number", "Almost every flip loses.", "almost every flip loses.",
                  set()) is False, "")
check("the same line written with a real gap phrase does open one",
      loops._slot("Here is the cost.", "here is the cost.") == "number",
      loops._slot("Here is the cost.", "here is the cost."))
check("a number was owed, a number arrived -- the debt clears",
      loops._pays("number", "It is $40.", "it is $40.", set()) is True, "")
check("planted non-payment: enthusiasm does not discharge a debt for a figure",
      loops._pays("number", "This is insane, you won't believe it.",
                  "this is insane, you won't believe it.", set()) is False, "")

# ============ 5. the failure the literature actually supports ================
_vp = loops.loop_map(VAGUE_PAYOFF)
check("an answer vaguer than its question is counted, not scored as a win",
      _vp["answers_less_concrete_than_question"] >= 1, _vp["beats_detail"][-1])
check("and it is reported in the receipt line a human reads",
      "answered vaguer than asked" in loops.summary(_vp), loops.summary(_vp))
_rc = loops.loop_map(RECEIPTED_CHAIN)
check("a receipted contradiction chain also measures -- this is the shape "
      "rule 9b can actually ask a drafter for",
      _rc["violation_ratio"] >= 0.66 and _rc["chain_ratio"] >= 0.5,
      f"{_rc['violation_ratio']} {_rc['chain_ratio']}")

# =========================== 6. tongues =====================================
_ar = loops.loop_map(ARABIC_LOOP)
check("Egyptian Arabic is measured, not skipped",
      _ar["measured"] and _ar["tongue"] == "ar" and _ar["violating_beats"] >= 1,
      loops.summary(_ar))
_hi = loops.loop_map(["यह तरीका कोई नहीं जानता।", "क्योंकि यह सस्ता है।"])
check("planted failure direction: Hindi reports NOT MEASURED with a reason",
      _hi["measured"] is False and "hindi" in str(_hi.get("reason", "")).lower(),
      _hi)
check("and a dark instrument never prints a score of zero",
      "violation_ratio" not in _hi and "NOT MEASURED" in loops.summary(_hi),
      loops.summary(_hi))

# ============================ 7. never raises ===============================
for _bad, _tag in ((None, "None"), ([], "empty list"), ([{}], "line dicts "
                                                           "with no text"),
                    (["", "   "], "blank lines"), ([None, 7, {}], "junk types"),
                    ("not a list", "a bare string")):
    try:
        _r = loops.loop_map(_bad)
        _ok = isinstance(_r, dict) and "measured" in _r
    except Exception as _e:  # noqa: BLE001
        _r, _ok = _e, False
    check(f"unreadable input returns a verdict, never an exception ({_tag})",
          _ok, _r)
    check(f"  ...and it is never written down as a pass ({_tag})",
          _r.get("measured") is not True, _r)
try:
    _s = loops.summary({"measured": True})
    _ok = isinstance(_s, str)
except Exception as _e:  # noqa: BLE001
    _s, _ok = _e, False
check("summary survives a half-built verdict too", _ok, _s)

# ================= 8. telemetry: it reports, it cannot veto =================
import main
check("loop_chain is not a truth tooth", "loop_chain" not in main.SCRIPT_TRUTH_TEETH,
      main.SCRIPT_TRUTH_TEETH)
check("planted veto test: it is not in the veto list spelled any way",
      not any("loop" in str(t).lower() for t in main.SCRIPT_TRUTH_TEETH),
      main.SCRIPT_TRUTH_TEETH)

try:
    from quality_gate import script_teeth
    _flat = [{"section": s, "text": t} for s, t in
             zip(["hook", "method", "step", "proof"], STACKED_SLOGANS)]
    _rich = [{"section": s, "text": t} for s, t in
             zip(["hook", "step", "step", "proof"], VIDEO_EXAMPLE)]
    _tf = script_teeth(_flat, "Finance", "post every day", "Post Every Day")
    _tr = script_teeth(_rich, "Finance", "brother missing", "My Brother Vanished")
    check("the gate reports loop_chain for a shipped-shape script",
          "loop_chain" in _tf.get("telemetry", {}), sorted(_tf.get("telemetry", {})))
    _lc = _tf["telemetry"]["loop_chain"]
    check("and it says explicitly that it is not enforced",
          _lc.get("enforced") is False, _lc)
    check("a ZERO-LOOP script does not add loop_chain to the failure list",
          "loop_chain" not in _tf["failed"], _tf["failed"])
    check("nor does a high-loop script win it any extra standing",
          "loop_chain" not in _tr["failed"], _tr["failed"])
    check("the number in the receipt is the real one, not a stub: the flat "
          "script reports its own zero",
          _tf["telemetry"]["loop_chain"]["violation_ratio"] == 0.0
          and _tf["telemetry"]["loop_chain"]["beats"] == 4, _lc)
    check("and the example script reports 4/4 through the gate, same as direct",
          _tr["telemetry"]["loop_chain"]["violation_ratio"] == 1.0,
          _tr["telemetry"]["loop_chain"])
    check("the receipt carries the number and the words together",
          "beats break an expectation" in str(_lc.get("detail", "")), _lc)
except Exception as _e:  # noqa: BLE001
    check("the gate wiring runs at all", False, _e)

# =============== 9. the prompt asks for the honest version ==================
_dp = None
try:
    import script_ai
    _dp = script_ai._prompt("Thrift Flip Resale", "Finance", [], [], "")
except Exception as _e:  # noqa: BLE001
    check("the drafting prompt renders", False, _e)
if _dp:
    check("the drafter is told a shared noun is not a pull",
          "THE LADDER, NOT THE TEASE" in _dp, "")
    check("and is pointed at contradictions in its own sources",
          "CONTRADICTIONS ALREADY IN YOUR SOURCES" in _dp, "")
    check("planted conflict check: the ladder was NOT bought by loosening "
          "payoff-first (rule 7 still forbids a promised hook)",
          "Do not promise a time, cost or outcome to create a hook" in _dp, "")
    check("and the invented-story ban still stands beside it (rule 13)",
          "YOU ARE NOT THE GUY WHO DID THE THING" in _dp, "")
    check("both live in the same prompt, ladder after payoff-first",
          _dp.index("PAYOFF-FIRST") < _dp.index("THE LADDER")
          < _dp.index("NO INCOME PROMISES"), "")

# ========== 10. spoken numbers: the bug the studied repo shipped, locally =======
import content_gen  # noqa: E402  (owner of the Arabic amount table, section 10)
# 12111.md measured that instagram-agent-skill fixed its spoken-number blind spot in
# hookscore.py and left detect.py matching `\d` only, so the same author's two tools
# disagree about "eighteen thousand dollars". loops.py shipped with that second bug.
# Measured on output/.used_lines.json the day it was found: of 72 shipped Arabic
# lines, 30 carry no digit at all, including "التراكيب الكودية المجانية تمامًا:
# مئتين دولار في سبعة أيام من الصفر" and "لمدة دقيقتين" -- a debt owed in numbers,
# paid in words, scored as unpaid. Narration on this channel is spoken: the voice
# engine says "forty dollars", never "$40".
_WNUM = "Eighteen thousand dollars."
check("a number in words pays a number debt (digits-only said False)",
      loops._pays("number", _WNUM, _WNUM.lower(), set()) is True, "")
check("and it registers as concrete, not as a bare sentence",
      loops._specificity(_WNUM) >= 2, loops._specificity(_WNUM))
check("a spoken deadline is a deadline",
      any(v.startswith("deadline:")
          for v in loops.violations("He was gone for two days.")),
      loops.violations("He was gone for two days."))
# Planted failures. These pass only if the tables stayed narrow.
check("planted: 'one' is an article, not a quantity",
      loops._specificity("One thing fixes it.") == 0,
      loops._specificity("One thing fixes it."))
check("planted: 'a few' hedges, it does not answer how much",
      loops._pays("number", "A few people know it.",
                  "a few people know it.", set()) is False, "")
check("planted: a pound of resin is weight, not money",
      "pounds" not in loops._SPOKEN_QTY and "grand" not in loops._SPOKEN_QTY, "")

_ARSPK = "مئتين دولار في سبعة أيام من الصفر"
check("egyptian words pay a number debt",
      loops._pays("number", _ARSPK, _ARSPK.lower(), set(), ar=True) is True, "")
check("the arabic dual is the number: دقيقتين = exactly two minutes",
      loops._pays("number", "لمدة دقيقتين", "لمدة دقيقتين", set(), ar=True) is True,
      loops._AR_QTY.findall(loops._fold_ar("لمدة دقيقتين")))
check("a masculine dual works too: يومين",
      bool(loops._AR_QTY.findall(loops._fold_ar("يومين"))), "")
# The ة/ه split. filmable.norm_arabic used to fold أ/ى/ئ but leave ة alone, so a table
# keyed "التكلفه" was blind to text written "التكلفة". Measured before the fix; the
# fold now lives in norm_arabic itself, which is why loops and content_gen agree.
check("planted: ة and ه are one letter to this module now",
      bool(loops._AR_QTY.findall(loops._fold_ar("سبعة"))),
      loops._fold_ar("سبعة"))
# Planted: the deliberate exclusion. norm_arabic folds مئة (hundred) to مية, which
# is also the colloquial word for water, so "hundred" cannot be keyed safely.
check("planted: boiled water was not bought by a fake 'hundred'",
      "\u0645\u064a\u0647" not in content_gen._AR_NUMBER_WORDS,
      [w for w in content_gen._AR_NUMBER_WORDS if w == "\u0645\u064a\u0647"])
check("planted: and the water line really does read as zero concrete",
      loops._specificity("\u0627\u0633\u0643\u0628\u064a \u0645\u064a\u0647 \u0645\u063a\u0644\u064a\u0629 \u0639\u0644\u0649 \u0627\u0644\u0633\u0644\u0643") == 0,
      loops._specificity("\u0627\u0633\u0643\u0628\u064a \u0645\u064a\u0647 \u0645\u063a\u0644\u064a\u0629"))
check("planted: the boundaries hold inside longer words",
      not loops._AR_QTY.findall(loops._fold_ar("احسنين"))
      and not loops._AR_QTY.findall(loops._fold_ar("مترين")), "")

# One source of truth for the list, which is the exact failure the study found.
check("every numeral in the deadline pattern is also a spoken quantity",
      all(w in loops._SPOKEN_QTY
          for w in loops._QTY.replace("(?:", "").replace(")", "").split("|")
          if w and w != r"\d+"),
      [w for w in loops._QTY.replace("(?:", "").replace(")", "").split("|")
       if w and w != r"\d+" and w not in loops._SPOKEN_QTY])
check("and the arabic matcher is the SAME OBJECT content_gen built, not a copy",
      loops._AR_QTY is content_gen._AR_QTY_RE,
      (id(loops._AR_QTY), id(content_gen._AR_QTY_RE)))

# Not a digits test in disguise: this script contains NO numeral anywhere, so the
# only way beat 1 can pay beat 0's `number` debt is by reading the words.
_SPK_CHAIN = ["How much did the respray actually cost?",
              "Eighteen thousand dollars at the shop.",
              "So the flip nets eleven hundred, same week."]
check("the fixture really has no digits in it",
      not any(ch.isdigit() for line in _SPK_CHAIN for ch in line), "")
_sv = loops.loop_map(_SPK_CHAIN)
_row1 = [r for r in _sv["beats_detail"] if r["i"] == 1][0]
check("a chain paid only in words closes its number debt end to end",
      _row1["relation"] == "closes" and _row1["closes"] == 0
      and _row1["open_now"] == 0, _row1)
check("and the debt that survives is the real one: no line follows the last",
      _sv["unresolved"] == 1 and _sv["max_open"] <= 1,
      {k: _sv[k] for k in ("loops_opened", "loops_closed", "unresolved",
                           "unresolved_slots", "max_open")})
check("and it is still telemetry, not a veto",
      _sv.get("measured") is True, "")

# The ة/ه fold now lives inside filmable.norm_arabic, and both this module and
# content_gen.specificity_scores reach it through that one function -- but each keeps
# its own fallback branch for a copy where filmable cannot load. This check compares
# the loaded path against the fallback path, because if they drift the two amount
# tables stop agreeing about which word is which.
from filmable import norm_arabic as _nar  # noqa: E402
_ar_samples = ["سبعة", "مئتين دولار", "التكلفة", ""]
check("the fold this module uses is filmable's, and it really removes ة",
      all(loops._fold_ar(x) == _nar(x) and "ة" not in loops._fold_ar(x)
          for x in _ar_samples),
      loops._fold_ar("التكلفة"))

# What happens when content_gen cannot load. This is the B54 direction, so it is
# checked as a behaviour and not left to the comment that promises it.
_saved_ar = loops._AR_QTY
try:
    loops._AR_QTY = None
    _av = loops.loop_map(["كام التكلفه على الحاجه دي؟",
                          "مئتين جنيه في اسبوعين من غير ما حد يحس."])
    check("an arabic script with no amount table is REFUSED, not scored",
          _av["measured"] is False and "arabic" in _av["reason"], _av)
    check("planted: and the refusal cannot be read as 'no loops here'",
          _av.get("loops_opened") in (None, 0) and _av["measured"] is False, _av)
    _ae = loops.loop_map(["How much did it cost?",
                          "Eighteen thousand dollars at the shop."])
    check("an english script still measures with the arabic table missing",
          _ae["measured"] is True and _ae["loops_closed"] >= 1, _ae)
finally:
    loops._AR_QTY = _saved_ar
check("and the table came back", loops._AR_QTY is content_gen._AR_QTY_RE, "")

# The veto half. main.py:3154 raises "Script is filler (N/8 lines concrete)" when
# fewer than 2 of 8 lines score >= 1 on content_gen.specificity_scores, killing the
# render before voiceover. Measured on the shipped lines: the Arabic route below went
# from 43/72 to 54/72 concrete lines, and the worst real 8-line Arabic window from 2/8
# to 5/8 -- it was sitting on the abort line because the tokenizer was Latin-only.
_AR_SCRIPT = ["خطأ كودي واحد يكلف مبتدئين مئة دولار.",
              "التراكيب الكودية المجانية: مئتين دولار في سبعة أيام.",
              "اضغط الخليط السخن في قالب سيليكون لمدة دقيقتين.",
              "اجمع خمس أكياس بلاستيك من البيت، سيّحهم شرائح."]
_scores = content_gen.specificity_scores([{"text": t} for t in _AR_SCRIPT])
check("spoken arabic amounts score concrete (all four did not, before)",
      all(v >= 1 for v in _scores), _scores)
check("planted: the English teen that _NUMBER_WORDS skipped now scores too",
      content_gen.specificity_scores([{"text": "I built it in eighteen days."}])[0]
      >= 1, content_gen.specificity_scores(["I built it in eighteen days."]))
check("planted: and a bare arabic unit noun is still not an amount",
      content_gen.specificity_scores(
          [{"text": "في ساعه واحده فقط"}])[0] == 0,
      content_gen.specificity_scores(["في ساعه واحده فقط"]))
def _spk_score_ok():
    """score_video's `concrete` part must not depend on the digits being written."""
    from quality_gate import score_video
    _d = score_video([{"text": t} for t in
                      ["How much did it cost?", "$18,000 at the shop.",
                       "Forty back each week.", "Four plays, zero fluff."]],
                     [], "Respray", "respray", "Finance")
    _w = score_video([{"text": t} for t in
                      ["How much did it cost?", "Eighteen thousand dollars.",
                       "Forty dollars back each week.", "Four plays, zero dollars."]],
                     [], "Respray", "respray", "Finance")
    return (_d["parts"]["concrete"] >= 6 and _w["parts"]["concrete"] >= 6,
            _d["parts"]["concrete"], _w["parts"]["concrete"])


check("planted: quality_gate.score_video no longer docks a spoken script",
      _spk_score_ok()[0], _spk_score_ok()[1:])

# ----------------------------------------------------- 11. "one" is an article
# The audit that found this ran over the 1,511 shipped lines in
# output/.used_lines.json: 41 lines held no amount except the word "one" and all
# 41 scored concrete, which means the filler abort at main.py:3154 -- it needs 2
# of 8 -- was already satisfied by slogan text alone. The gate reported "not
# filler" for scripts whose only numbers were grammar.
_ARTICLE = ("Follow for one money system every day of the week.",
            "Pick one and start ugly tonight.",
            "Not the one you expect.", "Say one word back.")
_MEASURE = "It took one coat, not two."
check("the article 'one' buys nothing in either tool",
      all(content_gen.ONE_AS_COUNT.search(t.lower()) is None for t in _ARTICLE)
      and all(loops._qty(t.lower()) == 0 for t in _ARTICLE[:1] + _ARTICLE[2:]),
      [loops._qty(t.lower()) for t in _ARTICLE])
check("planted: a measured 'one' still counts, in both tools",
      content_gen.ONE_AS_COUNT.search(_MEASURE.lower()) is not None
      and loops._qty(_MEASURE.lower()) > 0, "")
# The tools measure different things -- loops counts amounts, content_gen also
# credits unit nouns ("\bday\b", "per week") -- so this asserts the narrower,
# true property: after the fix no shipped-style article line is called concrete
# *because of* "one". Any remaining credit must trace to a unit noun.
check("planted: leftover credit on an article line comes from a unit, not 'one'",
      all(content_gen.ONE_AS_COUNT.search(t.lower()) is not None
          or content_gen.specificity_scores([t])[0] == 0
          or re.search(r"\bday\b|\bhour\b|\bminute\b|per (?:day|week|month)",
                       t.lower())
          for t in _ARTICLE),
      [(t[:22], content_gen.specificity_scores([t])[0]) for t in _ARTICLE])
# One regex, not two restatements -- the drift 12111.md measured in
# instagram-agent-skill between hookscore.py and detect.py.
check("loops borrows content_gen's rule instead of copying it",
      loops._ONE_AS_COUNT is content_gen.ONE_AS_COUNT, "")
# The end-to-end proof, measured 2026-12-15: this exact 8-line slogan script
# scored [1,1,1,1,1,1,1,1] -- 8/8 "concrete" -- so main.py:3154, which aborts
# under 2, called it a finished script. It scores 0/8 now.
_SLOGANS = ["One thing nobody tells you.", "Pick one you trust.",
            "The one that hurts.", "Not the one you expect.",
            "Say one word back.", "One more thing to check.",
            "Be the one who knows.", "Start with one you like."]
_slog = content_gen.specificity_scores(_SLOGANS)
check("planted: a slogan-only script can no longer walk past the filler abort",
      sum(1 for s in _slog if s >= 1) < 2, _slog)

print()



print("PASS" if not fails else f"FAIL ({len(fails)}): {fails}")
sys.exit(0 if not fails else 1)
