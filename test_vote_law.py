"""Vote law: abstentions count for nobody, thin crews reconvene, the
battle ruling names the winner -- and a ruling that approves every hand is
never allowed to starve the machine. Offline. Run: python test_vote_law.py

Written 2026-12-16, the night the working day shipped zero videos off a
table that voted SHIP ten-nil. R-1 ("a unanimous SHIP with zero dissent is
a rubber stamp") is a real law about a real failure mode: quorum without
dissent is theater with minutes. But it was enforced by returning
winner="hold", and both consumers read that as *do not produce*:

  * studio_agents.debate() set ship=False for anything outside
    ("collective", "unanimous", "majority") -- so run_video() stamped a
    public video "verdict: fix", skipped mark_delivered(), and left the
    topic un-served inside its variety window;
  * company's working day `continue`d past the slot with
    "held (no dissent)" -- cameras never rolled;
  * and debate() had already printed "Verdict: SHIP -- unanimous" to the
    owner's screen one line above the HOLD.

The law's teeth belong on the table, not on the channel. So: a unanimous
table SHIPS and files the stamp (rigor="rubber-stamp", the failreceipt
still costs the crew -1.0), and only the table's ABSOLUTES -- a unanimous
veto (park) or QA's harm-class veto (qa-safety) -- are allowed to stop a
camera. Before this change those two absolutes rolled straight through and
produced anyway, which is the same bug wearing the other face.

Every law here is checked against a planted failure too: a check that
cannot go red is not measuring anything.
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:100])
    if not cond:
        fails.append(name)


def planted(name, raiser):
    """Run a detector against a deliberately broken fixture.

    The check must report the plant. If it does not, the check is decoration.
    """
    try:
        got = raiser()
    except Exception as e:  # noqa: BLE001
        check(name, False, f"the plant crashed the detector: {e}")
        return
    check(name, bool(got), "" if got else
          "the detector missed a failure it was written for")


from company import decide_qa_battle, text_sim

HANDS = ("scout", "script", "voice", "clips", "render", "sound",
         "merge", "upload", "foreman", "qa")

_full = {n: {"ship": True} for n in HANDS[:-1]}
_full["qa"] = {"ship": False, "reason": "hook whispers"}

r = decide_qa_battle(dict(_full))
check("9v9 overrules QA", r["winner"] == "collective", r["ruling"][:60])

_abs = dict(_full)
_abs["script"] = {"ship": None, "reason": "studying"}
_abs["voice"] = {"ship": None, "reason": "studying"}
r2 = decide_qa_battle(_abs)
check("abstentions excluded, still collective", r2["winner"] == "collective",
      r2["ruling"][:60])

r3 = decide_qa_battle({"qa": {"ship": False},
                       "script": {"ship": True}})
check("thin crew reconvenes", r3["winner"] == "none", r3["ruling"][:60])

# ---- 1. a unanimous table ships, and the stamp is on the record ----------
_ok = {n: {"ship": True} for n in HANDS}
r4 = decide_qa_battle(_ok)
check("unanimous SHIP is not held hostage by its own unanimity",
      r4.get("ship") is True and r4["winner"] == "unanimous",
      f"winner {r4['winner']!r} ship {r4.get('ship')!r}")
check("and R-1 still names the rubber stamp out loud",
      r4.get("rigor") == "rubber-stamp" and "rubber stamp" in r4["ruling"],
      r4.get("rigor", "") + " | " + r4["ruling"][:60])
check("the stamp costs the crew an actionable, not the channel a video",
      any("risk" in str(a).lower() for a in r4.get("actionables", [])),
      str(r4.get("actionables"))[:70])

_mix = dict(_ok)
_mix["clips"] = {"ship": None, "reason": "absent"}
r5 = decide_qa_battle(_mix)
check("abstention named, not unanimous", r5["winner"] == "majority",
      r5["ruling"][:60])
check("and an abstained hand clears the stamp",
      r5.get("rigor", "") != "rubber-stamp", str(r5.get("rigor")))

_dissent = dict(_ok)
_dissent["clips"] = {"ship": False, "reason": "the b-roll is flat"}
r6 = decide_qa_battle(_dissent)
check("real dissent is majority, not unanimity", r6["winner"] == "majority",
      r6["ruling"][:60])
check("and it carries no stamp", r6.get("rigor", "") != "rubber-stamp",
      str(r6.get("rigor")))


def _plant_hold_return():
    """The bug as shipped: unanimity that produced nothing."""
    bad = {"winner": "hold", "ruling": "HOLD — rubber-stamp rule"}
    ships = bool(bad.get("ship", bad.get("winner") in
                         ("collective", "unanimous", "majority")))
    return None if ships else "a unanimous table would have produced no video"


planted("the ship flag catches a ruling that approves everything and ships "
        "nothing", _plant_hold_return)

# ---- 2. the consumer honors the ruling, not a word list ------------------
import studio_agents as SA


class _FakeBattle:
    def __init__(self, out):
        self.out = out

    def __call__(self, votes):
        return dict(self.out)


def _ship_of(battle_out):
    """Run debate's decision block against a fabricated table ruling."""
    import company
    real = company.decide_qa_battle
    company.decide_qa_battle = lambda votes, read=None: dict(battle_out)
    try:
        crew, _ = SA.build_crew(run_exams=False)
        return SA.debate(crew, {"topic": "test", "niche": "Finance",
                                "plan_only": True}, topic="law probe")
    finally:
        company.decide_qa_battle = real


_ship_unanimous = _ship_of({"winner": "unanimous", "ship": True,
                            "rigor": "rubber-stamp", "ruling": "SHIP"})
check("debate() ships what the ruling ships",
      _ship_unanimous["ship"] is True, str(_ship_unanimous["ship"]))
check("and it carries the rigor through so the shift can show it",
      _ship_unanimous.get("rigor") == "rubber-stamp",
      str(_ship_unanimous.get("rigor")))

_ship_veto = _ship_of({"winner": "park", "pct": 0, "ruling": "PARK",
                       "actionables": []})
check("a park still refuses, flag or no flag",
      _ship_veto["ship"] is False, str(_ship_veto["ship"]))

_ship_safety = _ship_of({"winner": "qa-safety", "pct": 100,
                         "ruling": "SAFETY", "actionables": []})
check("and QA's harm-class veto outranks a hundred percent",
      _ship_safety["ship"] is False, str(_ship_safety["ship"]))


_refused = _ship_of({"winner": "majority", "ship": False, "ruling": "FIX"})
check("debate() obeys the ruling's own ship flag",
      _refused["ship"] is False, str(_refused["ship"]))

# ... and the derivation, not just the outcome: a word list that never reads
# the flag is what stranded tonight's shift.
_sa = open(os.path.join(BASE, "studio_agents.py"), encoding="utf-8").read()
_i = _sa.find("_ship = bool(_ruling)")
_ship_block = _sa[_i:_sa.find("return {", _i)]


def derivation_ignores_flag(block):
    """True when the ship decision never reads ruling["ship"]."""
    code = "\n".join(l for l in block.splitlines()
                     if l.strip() and not l.strip().startswith("#"))
    return '"ship"' not in code


check("the ship derivation reads the flag, not the winner word",
      not derivation_ignores_flag(_ship_block), _ship_block[:90])


def _plant_word_list():
    return derivation_ignores_flag(
        '_ship = bool(_ruling) and (_ruling.get("winner") in\n'
        '                               ("collective", "unanimous", "majority"))')


planted("the derivation lint catches the word-list build", _plant_word_list)

# ---- 3. the real plan debate matches its own votes -----------------------
_crew, _ = SA.build_crew(run_exams=False)
d = SA.debate(_crew, {"topic": "Save $500 passive income zxq qwq monthly",
                      "niche": "Finance", "plan_only": True},
             topic="plan test")
check("debate returns a ruling", bool(d.get("ruling")), d.get("ruling")[:60])
_counted = [v for v in d["votes"].values() if v.get("ship") is not None]
_unanimous = bool(_counted) and len(_counted) == len(d["votes"]) and all(
    v.get("ship") is True for v in _counted)
if _unanimous:
    # Changed 2026-12-18: a plan table has no draft, so its unanimity is no
    # longer filed as a ship approval -- neither a stamp (nothing was signed)
    # nor a sign-off (nothing was read). The ship flag still produces.
    check("a dissent-free plan debate ships and is ruled a plan",
          d["ship"] is True and d.get("rigor") == "plan"
          and d.get("mode") == "plan",
          f"ship {d['ship']} rigor {d.get('rigor')!r} mode {d.get('mode')!r}")
else:
    _obj = [n for n, v in d["votes"].items() if v.get("ship") is not True]
    check("a debated plan ships on the ruling, not on the veto count",
          isinstance(d["ship"], bool), f"objectors: {_obj}")

# ---- 4. only the absolutes are allowed to stop a camera ------------------
_comp = open(os.path.join(BASE, "company.py"), encoding="utf-8").read()
_wd = _comp[_comp.find("_tr = run_table(_vtopic"):_comp.find(
    "_tr = run_table(_vtopic") + 2400]


def gate_stops(text):
    """The winners the working day refuses to produce, taken from the gate
    that actually burns the slot (its branch files a verdict and continues)."""
    out = []
    rows = text.splitlines()
    for n, ln in enumerate(rows):
        m = re.search(r"if _win in \(([^)]*)\):", ln)
        if not m:
            continue
        tail = "".join(rows[n + 1:n + 11])
        if "_vids.append" in tail and "continue" in tail:
            out += [w.strip().strip("'").strip('"')
                    for w in m.group(1).split(",")
                    if w.strip()]
    return sorted(set(out))


_wd_code = "\n".join(l for l in _wd.splitlines()
                     if l.strip() and not l.strip().startswith("#"))

check("the working day no longer gates on R-1's hold",
      '== "hold"' not in _wd_code, "winner == 'hold' still skips the slot")
check("and it drops exactly the absolutes",
      gate_stops(_wd_code) == ["park", "qa-safety"], str(gate_stops(_wd_code)))
check("a unanimous SHIP is not held hostage by the working day either",
      "held (no dissent)" not in _wd_code,
      "the old verdict string is still there")

_PLANTED_GATE = ('if _win in ("park", "qa-safety", "hold"):\n'
                 '    _vids.append({"n": 1, "verdict": "held"})\n'
                 '    continue\n')

planted("the gate lint sees a hold crawl back in",
        lambda: [w for w in gate_stops(_PLANTED_GATE)
                 if w not in ("park", "qa-safety")])

# ---- 5. veto + embedding law, unchanged ----------------------------------
_allno = {n: {"ship": False, "reason": "broken"} for n in HANDS}
check("unanimous veto parks", decide_qa_battle(_allno)["winner"] == "park")

_safe = {n: {"ship": True} for n in HANDS[:-1]}
_safe["qa"] = {"ship": False, "reason": "scam, guaranteed income"}
check("safety veto beats 100%", decide_qa_battle(_safe)["winner"] == "qa-safety")

check("embedding identical", text_sim("hook whispers", "hook whispers") == 1.0)
check("embedding distinct", text_sim("hook whispers", "render broke") < 0.5)
check("65% law intact", decide_qa_battle(_full)["winner"] == "collective")

# ---- 6. approval and production never disagree ---------------------------
_FIXTURES = (("all-ship", _ok), ("qa-hold", _full), ("abstention", _mix),
             ("dissent", _dissent), ("unanimous-veto", _allno),
             ("safety", _safe))


def starvation(votes, ruling):
    """A table where every counted hand signed that still refuses to produce."""
    _counted = [v for v in votes.values() if v.get("ship") is not None]
    _all_yes = (bool(_counted) and len(_counted) == len(votes)
                and all(v.get("ship") is True for v in _counted))
    _ships = bool(ruling.get("ship", ruling.get("winner") in
                             ("collective", "unanimous", "majority")))
    return _all_yes and not _ships


_mixed = []
for _name, _votes in _FIXTURES:
    _out = decide_qa_battle(_votes)
    if starvation(_votes, _out):
        _mixed.append(f"{_name}: every hand signed, the table refused")
    _head = str(_out.get("ruling", "")).lstrip().upper()
    if _out.get("ship", _out.get("winner") in ("collective", "unanimous",
                                               "majority")) \
            and _head.startswith(("HOLD", "PARK", "NO QUORUM")):
        _mixed.append(f"{_name}: rules {_head.split()[0].title()} while "
                      "shipping")
check("approval and production never disagree", not _mixed,
      " | ".join(_mixed))

planted("the starvation lint catches a table that approves and stalls",
        lambda: starvation(_ok, {"winner": "hold",
                                 "ruling": "HOLD — reconvene"}))

check("no path in the table still returns the strangling hold",
      decide_qa_battle(_ok)["winner"] != "hold", "winner 'hold' is back")

print("FAILURES:", fails if fails else "none — vote law holds")
sys.exit(1 if fails else 0)
