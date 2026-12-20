"""A refusal that names a line is a work order (run: python test_review_repair.py).

Measured on the live shift 2026-12-16, three attempts in a row:

    PIPELINE PARKED at script: EVIDENCE REQUIRED: the machine review refused
    this draft. Reason: line 4 speaks ['1 minute'], its excerpt says none

The review was right. The draft said "paste it into a new blog post in 1
minute", no page the run read says a minute, and the receipt field proved it
(checked below, against the real plan). What was wrong is that a refusal which
names the line, the index and the token was treated as the end of the night:
the run raised, the shift re-picked, and 3 of 3 attempts bought nothing. A
number nobody sourced has to leave; the sentence around it does not.

So `storyboard_review.scrub_unsourced` cuts the named token (and the
preposition glued in front of it) from the plan and from the description the
metadata step copied it into, and main re-runs the review on the edited plan.
This file checks that the tooth still bites, that only the unsourced figure
leaves, that a line which cannot survive the cut is left alone, that the plan
stays validatable after the cut (a teaching stamp sealed against the removed
number is retired, not carried), and that the park still happens when the repair
does not clear the review.

FAILURES: none means an unbacked figure loses the figure, not the video.
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

fails = []


def check(name, cond, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f"  [{detail}]" if detail else ""))
        fails.append(name)


import research_engine as RE  # noqa: E402
import storyboard_review as SB  # noqa: E402

# ---- 1. the tooth is right: the parked line really was unbacked ----
_PARKED = os.path.join(BASE, "output", ".storyboards",
                       "side-hustles-that-can-earn-more-than-10-lakhs-a-month-"
                       "595441d3cd.json")
if not os.path.exists(_PARKED):
    check("the parked plan this law was written from is still on disk", False,
          f"missing {_PARKED}")
else:
    _plan = json.load(open(_PARKED, encoding="utf-8"))
    _row = None
    for _i, _l in enumerate(_plan.get("lines") or []):
        if "minute" in str(_l.get("text", "")).lower():
            _row = (_i, _l)
            break
    check("the refused draft is readable", _row is not None, "no timed line")
    if _row:
        _i, _l = _row
        _quotes = [str((r or {}).get("quote") or "")
                   for r in (_l.get("support") or [])]
        _off = SB.numbers_concord(_l.get("text"), _quotes)
        check("the review's refusal reproduces from the plan alone",
              bool(_off), f"numbers_concord said nothing to cut: {_off}")
        check("and it names the figure no excerpt carries",
              any("minute" in str(x).lower() for x in _off), str(_off)[:90])
        check("the claim was typed factual, so the tooth applied at all",
              _l.get("claim_type") == "factual", str(_l.get("claim_type")))

# ---- 2. the repair, on a copy of that exact plan ----
_tmp = tempfile.mkdtemp(prefix="scrub_")
_real_path = RE.storyboard_path
try:
    def _mk(plan, name="scrubcase"):
        d = os.path.join(_tmp, name)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "topic.json")
        json.dump(plan, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        RE.storyboard_path = lambda topic: pathlib.Path(p)
        return p

    # 2a -- the real refusal, repaired
    if os.path.exists(_PARKED):
        _plan2 = json.load(open(_PARKED, encoding="utf-8"))
        _bad = [{"i": _i, "numbers_off": SB.numbers_concord(
            _l.get("text"), [str((r or {}).get("quote") or "")
                             for r in (_l.get("support") or [])])}
            for _i, _l in enumerate(_plan2.get("lines") or [])
            if _l.get("claim_type") == "factual"]
        _bad = [b for b in _bad if b["numbers_off"]]
        _p = _mk(_plan2, "parked")
        _n, _changes = SB.scrub_unsourced("whatever", {"lines": _bad})
        check("the repair runs on the plan the review named", _n >= 1,
              f"changed {_n} of {len(_bad)} named line(s)")
        _after = json.load(open(_p, encoding="utf-8"))
        _still = [str(_l.get("text", "")) for _l in _after.get("lines") or []]
        check("the unbacked figure is gone from the spoken line",
              all("1 minute" not in _t for _t in _still),
              next((t[:80] for t in _still if "1 minute" in t), ""))
        check("and gone from the description the metadata step copied",
              "1 minute" not in str((_after.get("metadata") or {})
                                    .get("description", "")),
              str((_after.get("metadata") or {}).get("description", ""))[:90])
        check("the sentence survives the cut",
              all(len(str(c["now"]).split()) >= 3 for c in _changes),
              str([c["now"][:60] for c in _changes])[:120])
        check("the cut is reported in full, not swallowed",
              all(c.get("was") and c.get("now") and c.get("cut")
                  for c in _changes), str(_changes)[:120])

    # 2b -- a line whose figures ARE sourced is not touched
    _good = {"lines": [{"section": "step", "claim_type": "factual",
                        "text": "The rental page pays $0.30 per hour.",
                        "support": [{"quote": "pays $0.30 per hour"}]}],
             "metadata": {"title": "t", "description": "pays $0.30 per hour"}}
    _off2 = SB.numbers_concord("The rental page pays $0.30 per hour.",
                              ["pays $0.30 per hour"])
    check("a figure the excerpt does carry is not a refusal at all",
          _off2 == [], str(_off2))
    _p2 = _mk(_good, "good")
    _n2, _c2 = SB.scrub_unsourced("x", {"lines": [{"i": 0,
                                                  "numbers_off": _off2}]})
    check("a sourced figure is never scrubbed to stay quiet",
          _n2 == 0 and json.load(open(_p2, encoding="utf-8"))
          ["lines"][0]["text"].startswith("The rental page pays"),
          f"{_n2} changed: {_c2}")

    # 2c -- a line that would not survive the cut is left for the park
    _thin = {"lines": [{"section": "step", "claim_type": "factual",
                        "text": "Wait 1 minute.",
                        "support": [{"quote": "nothing about minutes"}]}],
             "metadata": {"title": "t", "description": "Wait 1 minute."}}
    _p3 = _mk(_thin, "thin")
    _n3, _c3 = SB.scrub_unsourced("x", {"lines": [{"i": 0,
                                                  "numbers_off": ["1 minute"]}]})
    check("a line that is only the false figure is not gutted",
          _n3 == 0, f"scrubbed to {_c3}")

    # 2d -- a preposition glued in front of the figure leaves with it
    _prep = {"lines": [{"section": "step", "claim_type": "factual",
                        "text": "Open the page and paste the code in 5 days.",
                        "support": [{"quote": "paste the code"}]}],
             "metadata": {"title": "t", "description": "paste the code in 5 days"}}
    _p4 = _mk(_prep, "prep")
    _n4, _c4 = SB.scrub_unsourced("x", {"lines": [{"i": 0,
                                                  "numbers_off": ["5 days"]}]})
    _now4 = (json.load(open(_p4, encoding="utf-8"))["lines"][0]["text"])
    check("the preposition in front of the figure leaves with it",
          _n4 == 1 and not _now4.rstrip().endswith("in")
          and " in ." not in _now4 and "5 days" not in _now4, _now4)

    # 2e -- a stamp sealed against words the cut removes
    # research_engine.validate_storyboard refuses a line whose `teach` no longer
    # digests to its own words, which is the whole point of the seal. Measured
    # 2026-12-17, ship attempt 1: the scrub cut an unsourced figure, left the
    # score sealed against the sentence that used to hold it, and the review died
    # with "line 1: teaching stamp does not match the words it scores" -- the
    # repair killed the draft it was sent to save.
    _body = {"section": "step", "claim_type": "factual",
             "text": "Open the page and paste the code in 5 days.",
             "support": [{"source_id": "s1", "quote": "paste the code"}],
             "support_note": "quote",
             "demonstration_required": {"starting_state": "a", "action": "b",
                                        "observable_result": "c"}}
    _body["teach"] = RE.teach_seal(_body, 4)
    check("a stamp that matches its own words is vouched for",
          _body["teach"] and RE.teach_of(_body) == 4, str(_body["teach"])[:70])
    _keep = {"section": "step", "claim_type": "editorial",
             "text": "The owner keeps the receipt either way.",
             "support": [], "support_note": "no figure here",
             "demonstration_required": {"starting_state": "a", "action": "b",
                                        "observable_result": "c"}}
    _keep["teach"] = RE.teach_seal(_keep, 3)
    _stamped = {"lines": [dict(_body), dict(_keep)],
                "metadata": {"title": "t",
                             "description": "paste the code in 5 days"}}
    _p5 = _mk(_stamped, "stamped")
    _n6, _c6 = SB.scrub_unsourced("x", {"lines": [{"i": 0,
                                                  "numbers_off": ["5 days"]}]})
    _rows6 = json.load(open(_p5, encoding="utf-8"))["lines"]
    check("PLANTED: cutting the figure retires the score that read it",
          _n6 == 1 and "teach" not in _rows6[0], str(_rows6[0].get("teach"))[:70])
    check("a line the cut never touched keeps its teaching stamp",
          RE.teach_of(_rows6[1]) == 3, str(_rows6[1].get("teach"))[:70])
    check("and the repair reports the retirement instead of hiding it",
          _c6 and _c6[0].get("teach_retired") is True, str(_c6)[:130])
    _stale = dict(_body)
    _stale["text"] = "Open the page and paste the code."
    _stale["teach"] = _body["teach"]
    check("leaving that stamp would be refused by the validator, not warned",
          _stale["teach"] is not None and RE.teach_of(_stale) == 0,
          str(RE.teach_of(_stale)))

    # 2f -- the repair is honest about what it cannot do
    _n5, _c5 = SB.scrub_unsourced("no such topic anywhere", {"lines": []})
    check("a plan that is not there reports zero repairs", _n5 == 0,
          f"{_n5} {_c5}")
finally:
    RE.storyboard_path = _real_path
    shutil.rmtree(_tmp, ignore_errors=True)

# ---- 3. the ship path asks for the repair before it parks ----
# Anchored on each call site rather than on the first `if not _ver.get("ok")`
# in the file: measured 2026-12-16, a mutant that deleted the draft-path repair
# whole stayed invisible to these checks because the segment they read belonged
# to the re-measure site two hundred lines earlier. A wiring check that reads
# the wrong site is a wiring check that always passes.
_main = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
_dseg = _main.split('_scrub_and_note(topic, _ver, "draft")')
check("the draft path tries the repair the refusal asked for",
      len(_dseg) == 2, "a named token still ends the night")
check("and it re-reviews the edited plan instead of trusting the scrub",
      len(_dseg) == 2 and "_ver = _review_draft(topic, niche=niche, "
      "budget_sec=240.0)" in _dseg[1][:160].replace("\n            ", " "),
      "scrubbed bytes never re-measured")
check("the park survives a repair that does not clear the review",
      len(_dseg) == 2 and
      'EVIDENCE REQUIRED: the machine review refused this draft' in
      _dseg[1][:900], "the repair became an override")
_rseg = _main.split('_scrub_and_note(topic, _ver, "re-measure")')
check("a saved draft gets the same second chance on re-measure",
      len(_rseg) == 2 and "_ver = _review_draft(topic, niche=niche, "
      "budget_sec=240.0)" in _rseg[1][:160].replace("\n            ", " "),
      "resumes still park on one figure")
check("the repair prints what it cut",
      "Unsourced figure cut from line" in _main, "silent editing of a script")

print("FAILURES:", ", ".join(fails) if fails else
      "none — an unbacked figure loses the figure, not the video")
sys.exit(1 if fails else 0)
