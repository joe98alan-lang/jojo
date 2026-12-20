"""B52 + B53 (law B9/B10): a critic that is never told the topic, and the
one door allowed to act on what it says.

Every critic in this machine reads a draft with "TOPIC: ..." printed above
it. A judge holding that label understands "do it there" and calls it
teaching; a viewer who chose the video from a title does not. The owner saw
this in the two Arabic scripts he recorded: nineteen lines that each end by
themselves, joined by nothing but the judge's knowledge of the subject.

So the same prompt is run a second time with the subject withheld, and the
gap between the two answers -- warm 4+, cold 1-2 -- is the drift. This test
proves four things mechanically: the cold prompt really carries no subject,
the drift is filed as measurement and never becomes a tooth, the drift
lines are asked for a rewrite by number, and the ONLY door that pays for
the read is the park repair (a live click still buys nothing).

Offline and sandboxed: a temp output/, a stub critic that delegates prompt
building to the real _audit_prompt, no vendor call, no render, no upload.

Run: python test_cold_read.py
"""
import json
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

import content_gen
import main
import quality_gate
import script_ai

TMP = Path(tempfile.mkdtemp(prefix="coldread_"))
OUT = TMP / "output"
(OUT / ".forge").mkdir(parents=True)

TOPIC = "Winterise an Old House Before the Cold Months"
NICHE = "Home"

#: A draft the warm critic is happy with. Line 3 is the owner's complaint in
#: eight words: it names no tool, no object and no place, so it only parses
#: for a reader who already knows the subject.
DRAFT = [
    ("hook", "Seal 1 gap in a cold old house in 20 minutes."),
    ("proof", "A draughty floor can make a room feel 5C colder."),
    ("step", "Put a strip along the bottom of the door."),
    ("step", "Do it there every winter too."),
    ("step", "Roll a towel along the skirting to find the draft."),
    ("method", "Result: 1 fewer gap, a warmer room, no bill."),
    ("step", "Cut the tube tip at 45 degrees before you squeeze."),
    ("cta", "Comment DRAFT and I will send the 7-gap checklist."),
]

#: What the critic says WITH the topic in front of it.
WARM = [5, 4, 4, 5, 4, 5, 4, 5]
#: The same critic, same lines, no topic: the label-free verdict. Only the
#: lines that leaned on the label fall.
COLD = [5, 4, 4, 1, 4, 2, 4, 5]
#: warm>=4 and cold<=2 -> line 3 (the bare "do it there") and line 5.
EXPECT_DRIFT = [3, 5]

_calls = []
_scores = {"warm": list(WARM), "cold": list(COLD), "unreachable": False}
_ORIG = {}


def _fake_audit(script, topic, niche="Finance", force=(), weak=(),
               cold=False, drift=()):
    """Stand in for the second brain, but build its words with the REAL
    prompt function -- a paraphrase here would prove the stub, not the
    critic. Scores from the table above; offers a rewrite for any line the
    caller names by number."""
    _calls.append({"cold": bool(cold), "topic": str(topic),
                   "force": sorted({int(i) for i in (force or ())}),
                   "weak": sorted({int(i) for i in (weak or ())}),
                   "drift": sorted({int(i) for i in (drift or ())}),
                   "prompt": script_ai._audit_prompt(
                       script, topic, force, weak, cold=cold, drift=drift)})
    if _scores["unreachable"]:
        return {}
    return {"scores": list(_scores["cold" if cold else "warm"][:len(script)]),
            "fixes": {}}


def _drift_of(script):
    return [{"section": s, "text": t} for s, t in script]


def _quiet_force():
    """Empty every force list so the only line named for a rewrite is the
    one the cold read found. The force doors have their own tests
    (test_forced_lines_land); here they would only add noise."""
    quality_gate.promise_figures = lambda t: []
    quality_gate.unreceipted_figures = lambda s, t: []
    quality_gate.checks_first_person = lambda s: (True, "")
    quality_gate._method_line = lambda s, texts: ("", -1)
    content_gen.reasoning_leak = lambda t: False
    content_gen.ContentGenerator._hook_ok = lambda self, t, topic=None: True
    content_gen.ContentGenerator._payoff_ok = lambda self, t: True


try:
    _ORIG["out"] = main.OUTPUT_DIR
    main.OUTPUT_DIR = OUT
    _ORIG["audit"] = script_ai.audit_script
    script_ai.audit_script = _fake_audit

    # ===== 1. the cold prompt really has no subject ======================
    _w = script_ai._audit_prompt(_drift_of(DRAFT), TOPIC)
    _c = script_ai._audit_prompt(_drift_of(DRAFT), TOPIC, cold=True)
    check("the warm critic IS told the topic (so the comparison is real)",
          TOPIC in _w, _w[:60])
    check("the cold critic is not: no word of the subject reaches it",
          TOPIC not in _c and "Winterise" not in _c
          and "Old House" not in _c, _c[:60])
    check("the cold prompt says the subject is being withheld",
          "TOPIC: NOT GIVEN" in _c and "COLD RULE" in _c, "")
    check("a cold line that needs the label cannot be a 4",
          "need the topic to make sense of a line" in _c
          and "is a 1" in _c, "")
    check("the cold ask keeps the same JSON contract, same line count",
          f'"scores": [{len(DRAFT)} integers 1-5]' in _c, "")
    check("the warm prompt is unchanged by the new parameter",
          "TOPIC: " + TOPIC in _w and "COLD RULE" not in _w, "")
    _cw = script_ai._audit_prompt(_drift_of(DRAFT), TOPIC, drift=[3])
    check("naming a drift line tells the critic the TRUE reason",
          "ONLY BECAUSE THE READER WAS TOLD" in _cw and "[3]" in _cw, "")
    check("that ask is not dressed up as a 1-2 score",
          "THESE OTHER LINES SCORED 1-2" not in _cw, "")
    _cc = script_ai._audit_prompt(_drift_of(DRAFT), TOPIC, cold=True,
                                 drift=[3])
    check("a cold read never asks for fixes by drift number",
          "ONLY BECAUSE THE READER WAS TOLD" not in _cc, "")

    # ===== 2. cold_read measures, files, and touches nothing =============
    _ledger = OUT / ".forge" / "cold_reads.jsonl"
    _script = _drift_of(DRAFT)
    _before = json.dumps(_script, sort_keys=True)
    _calls.clear()
    _rep = main.cold_read(_script, TOPIC, NICHE, warm=WARM,
                          source="test")
    check("the cold call really went out with no topic argument",
          len(_calls) == 1 and _calls[0]["cold"] is True
          and _calls[0]["topic"] == "", _calls[:1])
    check("the cold read returns the drift it measured",
          _rep.get("drift") == EXPECT_DRIFT, _rep)
    check("cold scores are returned verbatim for the ledger",
          _rep.get("cold") == COLD, _rep.get("cold"))
    _rows = [json.loads(x) for x in
             _ledger.read_text(encoding="utf-8").splitlines() if x.strip()]
    check("the measurement is filed in output/.forge/cold_reads.jsonl",
          len(_rows) == 1 and _rows[0]["source"] == "test", _rows[:1])
    check("the row carries both verdicts and the gap between them",
          _rows[0]["warm"] == WARM and _rows[0]["cold"] == COLD
          and _rows[0]["drift"] == EXPECT_DRIFT, _rows[0])
    check("a cold read leaves the draft it read alone (no stamp, no edit)",
          json.dumps(_script, sort_keys=True) == _before, "")

    # ===== 3. an unreachable critic is not a zero-drift result ===========
    _scores["unreachable"] = True
    _n0 = len(_ledger.read_text(encoding="utf-8").splitlines())
    _rep2 = main.cold_read(_drift_of(DRAFT), TOPIC, NICHE, warm=WARM)
    check("no critic means no cold read, and it says so",
          _rep2 == {}, _rep2)
    check("an unmeasured run is not filed as a measured one",
          len(_ledger.read_text(encoding="utf-8").splitlines()) == _n0,
          f"{_n0} rows")
    _scores["unreachable"] = False

    # ===== 4. the drift feeds the repair, and only there =================
    _quiet_force()
    _cold_lines = _drift_of(DRAFT)
    _calls.clear()
    _out = main.critic_pass(_cold_lines, TOPIC, NICHE, cold=True)
    _asks = [c for c in _calls if not c["cold"] and c["drift"]]
    check("exactly one cold read is paid for per repair",
          sum(1 for c in _calls if c["cold"]) == 1,
          sum(1 for c in _calls if c["cold"]))
    check("the drift lines are asked for by number",
          bool(_asks) and _asks[0]["drift"] == EXPECT_DRIFT,
          _asks[:1] and _asks[0]["drift"])
    check("they ride in the weak list, so the fixer treats them as work",
          bool(_asks) and all(i in _asks[0]["weak"] for i in EXPECT_DRIFT),
          _asks[:1] and _asks[0]["weak"])
    check("the ask carries the honest drift clause, not a score lie",
          bool(_asks) and "ONLY BECAUSE THE READER WAS TOLD"
          in _asks[0]["prompt"], "")
    check("the drift ask is WARM: it names the topic to the fixer",
          bool(_asks) and TOPIC in _asks[0]["prompt"], "")

    # ===== 5. measurement only: the cold scores never become a tooth =====
    _stamps = [int(l.get("teach") or 0) for l in _out]
    check("every stamp on a line is a WARM verdict",
          _stamps == WARM, _stamps)
    check("no cold 1-2 ever reached the teach stamp",
          not any(int(l.get("teach") or 0) == COLD[i] and COLD[i] <= 2
                  and WARM[i] >= 4 for i, l in enumerate(_out)), _stamps)

    # ===== 6. planted failure: a live click must not pay for this ========
    _live = _drift_of(DRAFT)
    _calls.clear()
    main.critic_pass(_live, TOPIC, NICHE)
    check("a click with the cold door shut asks no cold read at all",
          not any(c["cold"] for c in _calls), len(_calls))
    check("...so it cannot name a drift line either",
          not any(c["drift"] for c in _calls), "")

    # ===== 7. and the second planted failure: nothing to find ============
    _scores["cold"] = list(WARM)
    _clean = _drift_of(DRAFT)
    _calls.clear()
    main.critic_pass(_clean, TOPIC, NICHE, cold=True)
    check("a draft that reads cold as well as warm drifts on no line",
          main.cold_read(_clean, TOPIC, NICHE, warm=WARM).get("drift") == [],
          "")
    check("...and no repair round is invented for it",
          not any(c["drift"] for c in _calls), _calls[:2])
    _scores["cold"] = list(COLD)

    # ===== 8. the door is really wired ===================================
    _src = Path(os.path.join(BASE, "main.py")).read_text(
        encoding="utf-8", errors="replace")
    _repair_src = _src.split("def park_repair")[1].split(
        "def repair_parked")[0]
    check("the park repair runs the evidence critic, not the cold read",
          "research=_research" in _repair_src
          and "cold=True" not in _repair_src, "")
    _numeric_calls = re.findall(r"critic_pass\((script|_fb), topic, niche\)",
                                _src)
    _numeric_calls += re.findall(r"critic_pass\(script, _topic, _niche, "
                                 r"cold=True\)", _src)
    check("no production caller reaches the numeric repair rounds",
          not _numeric_calls, _numeric_calls)
    check("the cold read is called from exactly one place in the pipeline",
          _src.count("= cold_read(") == 1, _src.count("= cold_read("))
    _qg = Path(os.path.join(BASE, "quality_gate.py")).read_text(
        encoding="utf-8", errors="replace")
    check("no tooth and no gate is allowed to read a cold score",
          "cold_read" not in _qg and "cold_reads" not in _qg, "")
    check("the ledger reader exists for the owner to ask the question",
          hasattr(main, "cold_reads"), "")

    # ===== 9. cold_reads() reads only the paper ==========================
    _n_before = len(_calls)
    _rows3 = main.cold_reads()
    check("cold_reads() prints the drift count and the worst drafts",
          "Cold reads:" in _rows3 and TOPIC[:20] in _rows3
          and "per draft" in _rows3, _rows3[:90])
    check("...and asks no brain anything", len(_calls) == _n_before, "")
    check("the owner has a door to ask it: --cold-reads",
          'parser.add_argument("--cold-reads"' in _src
          and "print(cold_reads())" in _src, "")
except Exception as _e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append(f"CRASH: {_e}")
finally:
    for _k, _v in _ORIG.items():
        try:
            if _k == "out":
                main.OUTPUT_DIR = _v
            else:
                script_ai.audit_script = _v
        except Exception:  # noqa: BLE001
            pass
    shutil.rmtree(TMP, ignore_errors=True)

print("\n" + ("ALL PASS" if not fails else "FAILURES: " + str(fails)))
sys.exit(1 if fails else 0)
