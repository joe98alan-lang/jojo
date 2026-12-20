"""The channel's own numbers now feed the machine -- and this proves it.

Measured 2026-12-20 on 714 Shorts views of his own channel, three defects showed
up in the data rather than in the code:

  * two films shipped the SAME title tail ("...the $0 start I would use, step by
    step") a day apart, and the second drew 23 views against the first's 77. The
    dedup door only refused an exact repeat, so a reused shape walked past it;
  * the shelf scorer paid for "how / tips / guide" and paid nothing for a
    question, while the two question films on the channel held 27.5% of viewers,
    took 6 of 7 likes and the only subscriber;
  * the gate had refused 21 films and passed 118, and nothing anywhere joined a
    verdict to the views that followed it. The machine was grading a test with no
    answer key.

Each rule carries its planted opposite, because a scan that quietly stopped
matching would otherwise pass. Offline: no network, no platform call, a temp
folder for every file this suite reads or writes.
Run: python -X utf8 -u test_answer_key.py
"""
import io
import json
import os
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.chdir(str(BASE))
os.environ["QT_QPA_PLATFORM"] = "offscreen"

fails = []
_ran = [0]


def check(name, cond, detail=""):
    _ran[0] += 1
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import content_gen as CG  # noqa: E402
import scout_engine as SE  # noqa: E402
import numbers_engine as NE  # noqa: E402

# --------------------------------------------------------------------------
# 1. A REUSED TITLE SHAPE IS A REPEAT
# --------------------------------------------------------------------------
_TAKEN = ["Paid free ai tools: the $0 start I would use, step by step"]
check("the tail of a title is the part that repeats",
      CG.title_tail(_TAKEN[0]) == "would use step by step"
      and CG.title_tail("Two words") == "", CG.title_tail(_TAKEN[0]))
check("a new film wearing an old tail is refused",
      CG.used_already("Paper plate making business: the $0 start I would "
                      "use, step by step", _TAKEN), "")
check("an exact repeat is still refused",
      CG.used_already(_TAKEN[0], _TAKEN), "")
check("a different shape is kept, not scared off by any overlap",
      CG.used_already("Why airplane wings bend when turbulence hits",
                      _TAKEN) is False, "")
check("a two-word tail is not treated as a repeat of everything",
      CG.used_already("Best deals today", ["Best deals now"]) is False, "")
check("an empty candidate never ships as fresh",
      CG.used_already("", _TAKEN) and CG.used_already("", []), "")

_body = io.open("content_gen.py", encoding="utf-8").read().split(
    "def ship_title(")[1].split("\ndef ")[0]
check("the ship door itself asks the tail question, not a copy of it",
      _body.count("used_already(") >= 3 and "in {str(u).strip().lower()"
      not in _body, _body.count("used_already("))

# --------------------------------------------------------------------------
# 2. A QUESTION BUYS WHAT AN INSTRUCTION BUYS
# --------------------------------------------------------------------------
_ask = SE._demand_score("Why do airplane wings bend when turbulence hits?",
                        3, 2, {}, "youtube", None)
_cmd = SE._demand_score("Paper plate making business: step by step",
                        3, 2, {}, "youtube", None)
check("the curiosity question outranks the how-to shape",
      _ask[0] > _cmd[0], f"question {_ask[0]} vs instruction {_cmd[0]}")
check("and it says why on the shelf row",
      "curiosity question" in _ask[1], _ask[1])
_plain = SE._demand_score("My weekend vlog in ohio", 3, 2, {}, "youtube", None)
check("a statement with no question earns no curiosity credit",
      "curiosity question" not in _plain[1] and _plain[0] < _ask[0], _plain)

# --------------------------------------------------------------------------
# 3. THE ANSWER KEY -- gate verdict beside real views
# --------------------------------------------------------------------------
_TMP = Path(tempfile.mkdtemp(prefix="jojo_key_"))
_out = _TMP / "output"
_out.mkdir()
(_out / ".served.jsonl").write_text(json.dumps(
    {"topic": "Why Airplane Wings Bend", "date": "2026-12-18",
     "delivered": True, "video": "VIDWING"}) + "\n" + json.dumps(
    {"topic": "Paper Plate Business", "date": "2026-12-19",
     "delivered": False, "video": None}) + "\n", encoding="utf-8")
(_out / "Why_Airplane_Wings_Bend_20261218_010101_final.gate.json").write_text(
    json.dumps({"verdict": "PASS", "score": 81, "bar": 70, "hook_score": 74,
                "failed": []}), encoding="utf-8")
(_out / "Why_Airplane_Wings_Bend_20261211_010101_final.gate.json").write_text(
    json.dumps({"verdict": "FAIL", "score": 40, "bar": 70, "hook_score": 30,
                "failed": ["hook_30s"]}), encoding="utf-8")

_old_base = NE.BASE
NE.BASE = _TMP
NE._GATE_CACHE.clear()
try:
    _g = NE.gate_for("VIDWING")
    check("the newest run's receipt is the one joined, not an older attempt",
          _g.get("verdict") == "PASS" and _g.get("score") == 81, _g)
    check("the receipt names itself so a claim can be checked on disk",
          _g.get("receipt", "").endswith("20261218_010101_final.gate.json"),
          _g.get("receipt"))
    check("a video the machine never served invents no verdict",
          NE.gate_for("VIDOTHER") == {}, NE.gate_for("VIDOTHER"))
    check("an empty id cannot drag a verdict onto a film",
          NE.gate_for("") == {}, NE.gate_for(""))
    check("reading the same film twice costs one folder walk",
          NE.gate_for("VIDWING") == _g and len(NE._GATE_CACHE) == 2,
          len(NE._GATE_CACHE))
finally:
    NE.BASE = _old_base
    NE._GATE_CACHE.clear()

# The join has to run from the lanes themselves, not from a test that calls it.
_src = io.open("numbers_engine.py", encoding="utf-8").read().split(
    "def youtube(")[1].split("\ndef ")[0]
check("the numbers lane carries the receipt on every row it reads",
      '"gate": gate_for(vid)' in _src, "")
_j = io.open("analytics_engine.py", encoding="utf-8").read().split(
    "def join_outcomes(")[1].split("\ndef ")[0]
check("the outcomes ledger files the verdict beside the views",
      "gate_for(_vid)" in _j and '"gate_verdict"' in _j
      and '"gate_score"' in _j, "")
check("once per row, in the row -- not in a side file the next agent misses",
      _j.count('"gate_verdict"') == 1, _j.count('"gate_verdict"'))
check("no second answer key was invented beside the one that already exists",
      not hasattr(NE, "OUTCOME")
      and not (Path("output") / ".outcome.jsonl").exists(), "")

print(("\ntest_answer_key: %d checks, %d failed" % (_ran[0], len(fails))
       if not fails else "\ntest_answer_key FAILURES: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
