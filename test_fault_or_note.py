"""Guard: the failure ledger answers "disease or cold?", and a crew vote
cannot be filed as approval unless something read the draft.

Two diseases the whole-machine vivisection found on 2026-12-18, both measured
on the live files before a line of code moved:

DISEASE 1 -- the instrument filed notes as faults. Of the 2,000 rows in
output/.fail_receipts.jsonl, 1,262 were things that happened and were handled:
457 caption writes ("insert x2 (800 units)"), 302 crew-table stamps, 169
footage bans, 143 diet fallbacks, 146 ship-queue weather (quiet hours, burst
cap, offline). The four script-door parks the owner actually had to read were
0.2% of what the chart printed, and the cage law made it worse: any row whose
text merely said "quota" could bench a real vendor.

DISEASE 2 -- the crew vote never read anything. studio_agents.debate() made
zero model calls; 22 votes landed in one second and every planning table
(company.run_table, the working-day brainstorm) met with a topic STRING and
nothing else, yet its "unanimous SHIP" was filed as a ship approval 302 times.

The law this suite owns:
  * a row carries kind="fault" or kind="note"; notes are counted apart, never
    shown as failures, and can never cage a vendor;
  * a row filed before the split is READ by shape, so the ledger describes the
    past it actually holds -- and anything unrecognised stays a FAULT;
  * a vote is labelled with what it looked at; a meeting with no draft is a
    PLAN ruling and can be filed as neither a stamp nor a sign-off;
  * unanimity has to be EARNED by an eye on the draft, and a caller that says
    nothing about the read keeps the old law (no path weakens by accident).

Run: python test_fault_or_note.py
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:90])
    if not cond:
        fails.append(name)


def planted(msg):
    print("     ^ planted so this suite proves it can fail: " + msg)


def src(rel):
    return pathlib.Path(BASE, rel).read_text(encoding="utf-8",
                                             errors="replace")


# ---------------------------------------------------------------------------
# 1. the kinds law, in the owner module
# ---------------------------------------------------------------------------
import failreceipt as FR  # noqa: E402

check("a fault row says so", FR.kind_of({"provider": "gate",
                                         "error": "pre-render PARK"})
      == "fault", FR.kind_of({"provider": "gate", "error": "x"}))
check("an explicit note wins over any shape",
      FR.kind_of({"provider": "gate", "error": "pre-render PARK",
                  "kind": "note"}) == "note")
check("an unknown row is a FAULT, never a hidden note",
      FR.kind_of({"provider": "brand-new-thing",
                  "error": "something nobody classified yet"}) == "fault")

LEGACY_NOTE = [
    ("captions", "insert x2 (800 units)"),
    ("table", "unanimous SHIP with no dissent row"),
    ("footage", "pre-render ban x2"),
    ("scout-diet", "low-confidence fallback used"),
    ("scout-diet", "low-confidence fallback used (after re-cut)"),
    ("ship-queue", "quiet hours (00:xx): ships wait"),
    ("ship-queue", "burst cap: 6/24h shipped"),
    ("ship-queue", "offline: waiting, not burning"),
    ("build", "stale checkout: 8692e936af71 44d old"),
    ("kpi", "flat curve: top-3 spread 9pts (61/56/52)"),
    ("supervise", "How AI is Changing: lesson filed (x)"),
]
LEGACY_FAULT = [
    ("gate", "pre-render PARK (script door: abort): EVIDENCE REQUIRED: "
             "voice differs from the reviewed edition"),
    ("youtube", "quality-gate FAIL: ['hook_3s', 'no_repeat']"),
    ("gemini", "gemini-3.5-flash: 429 RESOURCE_EXHAUSTED"),
    ("ship-queue", "attempt 2 failed: HTTPSConnectionPool timed out"),
    ("pipeline", "double-render without WHY"),
    ("visual", "visual:weak lines [3, 4]"),
    ("hook-lab", "hold: no candidate passed"),
    ("ship-void", "voided-unfit: refused at the ship door: no gate receipt"),
]
check("every legacy note shape reads as a note",
      all(FR.kind_of({"provider": p, "error": e}) == "note" for p, e
          in LEGACY_NOTE),
      str([(p, e) for p, e in LEGACY_NOTE
           if FR.kind_of({"provider": p, "error": e}) != "note"]))
check("every real failure stays a fault",
      all(FR.kind_of({"provider": p, "error": e}) == "fault" for p, e
          in LEGACY_FAULT),
      str([(p, e) for p, e in LEGACY_FAULT
           if FR.kind_of({"provider": p, "error": e}) != "fault"]))

_mixed = [{"provider": "captions", "error": "insert x1 (400 units)"},
          {"provider": "gate", "error": "pre-render PARK"},
          {"provider": "table", "error": "unanimous SHIP with no dissent row"}]
check("faults() and notes() split a pile with no gaps and no overlap",
      len(FR.faults(_mixed)) + len(FR.notes(_mixed)) == len(_mixed)
      and not (set(id(r) for r in FR.faults(_mixed))
               & set(id(r) for r in FR.notes(_mixed))),
      f"{len(FR.faults(_mixed))}+{len(FR.notes(_mixed))}")
check("tally() reports the same two numbers",
      FR.tally(_mixed) == {"faults": 1, "notes": 2}, str(FR.tally(_mixed)))

# ---------------------------------------------------------------------------
# 2. a note can never bench a vendor (measured 2026-12-16: three text-matched
#    rows caged a brain that was answering in about a second)
# ---------------------------------------------------------------------------
_sbx = pathlib.Path(tempfile.mkdtemp(prefix="jojo_fon_cage_"))
(_sbx / "output").mkdir(parents=True, exist_ok=True)
_old_base, _old_rec = FR.BASE, FR.RECEIPTS
try:
    FR.BASE = str(_sbx)
    FR.RECEIPTS = str(_sbx / "output" / ".fail_receipts.jsonl")
    for _i in range(3):
        FR.emit_note("ship-queue", f"weather: 429 rate limit window passed "
                                  f"({_i})", "waited it out")
    _fz = _sbx / "output" / ".quota_freeze.json"
    _frozen_notes = False
    if _fz.exists():
        try:
            _d = json.loads(_fz.read_text(encoding="utf-8")) or {}
            _frozen_notes = bool((_d.get("frozen") or {}))
        except Exception:  # noqa: BLE001
            _frozen_notes = False
    check("three quota-shaped NOTES cage nothing", not _frozen_notes,
          _fz.read_text(encoding="utf-8")[:80] if _fz.exists() else "no file")
    for _i in range(3):
        FR.emit("groq", f"Error code: 429 - Rate limit reached ({_i})",
                "next rung")
    _frozen_faults = False
    try:
        _d = json.loads(_fz.read_text(encoding="utf-8")) or {}
        _frozen_faults = bool((_d.get("frozen") or {}).get("groq"))
    except Exception:  # noqa: BLE001
        _frozen_faults = False
    check("three quota FAULTS still cage, exactly as before", _frozen_faults)
    _rows = [json.loads(l) for l in
             pathlib.Path(FR.RECEIPTS).read_text(
                 encoding="utf-8").splitlines() if l.strip()]
    check("emit_note files kind=note and emit files kind=fault",
          sum(1 for r in _rows if r.get("kind") == "note") == 3
          and sum(1 for r in _rows if r.get("kind") == "fault") == 3,
          str([r.get("kind") for r in _rows]))
finally:
    FR.BASE, FR.RECEIPTS = _old_base, _old_rec
    shutil.rmtree(_sbx, ignore_errors=True)

# ---------------------------------------------------------------------------
# 3. the noise that was being filed as failure now files as a note
# ---------------------------------------------------------------------------
_producers = {
    "caption writes (457 rows)": ("upload_engine.py",
                                  'emit_note as _emitC2'),
    "footage bans (169 rows)": ("image_engine.py", 'emit_note as _emitB'),
    "diet fallbacks (143 rows)": ("director.py", 'emit_note as _emitD'),
    "quiet hours (132 rows)": ("main.py",
                               'emit_note as _emitC\n'
                               '                _emitC("ship-queue", '
                               'f"quiet hours'),
    "burst cap (10 rows)": ("main.py", 'emit_note as _emitB'),
    "offline wait (4 rows)": ("main.py", 'emit_note as _emitQ'),
    "supervise summary": ("main.py", 'emit_note as _emitS'),
    "stale checkout (38 rows)": ("app.py", 'emit_note as _emitS'),
    "flat reach curve": ("company.py", 'emit_note as _emitY'),
}
for _what, (_file, _pin) in _producers.items():
    check(f"{_what} files as a note", _pin in src(_file), _file)

check("a real park is still filed as a fault",
      'from failreceipt import emit as _emitG' in src("main.py")
      or 'failreceipt.emit("gate"' in src("main.py")
      or "emit(" in src("quality_gate.py"), "gate/park path")
_vsrc = src("main.py")
check("the void pile is still a fault, never a note",
      'from failreceipt import emit as _emitV' in _vsrc
      and 'import emit_note as _emitV' not in _vsrc
      and 'import emit_note as _emitA' not in _vsrc,
      "ship-void and abandoned must stay loud")
check("an upload attempt that died is still a fault",
      'from failreceipt import emit as _emitQ2' in src("main.py"),
      "attempt failed")

# ---------------------------------------------------------------------------
# 4. the readers show faults, and say what they set aside
# ---------------------------------------------------------------------------
_dash = src("launcher.py")
check("the dashboard alert slots read faults only",
      "from failreceipt import is_fault as _is_fault" in _dash
      and "if not _is_fault(_r):" in _dash
      and "_notes_24h += 1" in _dash)
check("the machine panel counts the two apart",
      "from failreceipt import tally as _tal" in _dash
      and "notes filed" in _dash, "launcher panel")
check("the brain's own lesson counter learns from faults",
      '>= _cut and _flt(_e)' in src("company.py"))
check("the training set cannot learn that a caption write is a failure",
      "if not _if_f(_r):" in src("forge_dataset.py"))
check("the generated audit table describes real fallbacks",
      "and _is_fault(r)]" in src("gen_audit.py"))

# ---------------------------------------------------------------------------
# 5. the door he can press without me
# ---------------------------------------------------------------------------
import main as M  # noqa: E402

_st = M.fault_stats(48.0)
check("--faults splits the live ledger into two numbers",
      isinstance(_st.get("faults"), int) and isinstance(_st.get("notes"), int)
      and _st["faults"] + _st["notes"] > 0, str(_st)[:90])
_rep = M.fault_report(48.0)
check("the report names the faults it found",
      "WHAT WENT WRONG" in _rep and "faults on file:" in _rep,
      _rep.splitlines()[1][:80] if _rep else "")
check("the report never puts a note in the fault list",
      all("insert x" not in v["error"] and "quiet hours" not in v["error"]
          and "no dissent row" not in v["error"] for v in _st.get("by") or [])
      if _st.get("by") else True,
      str([v["error"][:40] for v in (_st.get("by") or [])[:2]]))
check("the report counts the notes it set aside",
      "notes filed apart" in _rep or "nothing broke" in _rep,
      [l[:70] for l in _rep.splitlines() if "notes" in l][:1])
check("the door promises nothing it does",
      all(_w not in _rep for _w in ("upload_video", "try_claim_run")),
      "read-only")
_argv = src("main.py")
check("--faults is registered in the read-only chain",
      'parser.add_argument("--faults"' in _argv
      and "elif args.faults:" in _argv and "print(fault_report())" in _argv)

# ---------------------------------------------------------------------------
# 6. the crew vote: the ruling law
# ---------------------------------------------------------------------------
import company as CO  # noqa: E402
import studio_agents as SA  # noqa: E402

_all_ship = {n: {"ship": True, "reason": "no objection"} for n in
             ("scout", "script", "voice", "clips", "render", "sound",
              "merge", "upload", "foreman", "qa", "fixer")}


def _table_rows():
    """The table receipts filed so far, oldest first."""
    _p = pathlib.Path(FR.RECEIPTS)
    if not _p.exists():
        return []
    return [json.loads(l) for l in _p.read_text(
        encoding="utf-8", errors="replace").splitlines()
        if l.strip() and '"table"' in l]


def _filed_by(_before):
    """Only what the call just now filed -- a check that reads the whole
    scratch pile would be grading the previous case."""
    return _table_rows()[_before:]


_cage2 = pathlib.Path(tempfile.mkdtemp(prefix="jojo_fon_vote_"))
(_cage2 / "output").mkdir(parents=True, exist_ok=True)
FR.BASE = str(_cage2)
FR.RECEIPTS = str(_cage2 / "output" / ".fail_receipts.jsonl")
try:
    _n0 = len(_table_rows())
    _plan = {"read": False, "draft": "none",
             "why": "no draft in front of the table"}
    _r1 = CO.decide_qa_battle(dict(_all_ship), read=_plan)
    _rows1 = _filed_by(_n0)
    check("a plan table is ruled a PLAN, not a ship approval",
          _r1.get("rigor") == "plan" and "plan ruling" in _r1["ruling"]
          and "SHIP - every hand agreed, and that unanimity"
          not in _r1["ruling"], _r1.get("rigor", ""))
    check("the ship flag still says produce (it cost a video on 2026-12-16)",
          _r1.get("ship") is True, str(_r1.get("ship")))
    check("a plan table files a NOTE and no fault",
          _rows1 and _rows1[-1]["kind"] == "note"
          and not [r for r in _rows1 if r.get("kind") == "fault"],
          str([(r.get("kind"), r.get("error")[:40]) for r in _rows1]))

    _dark = {"read": False, "draft": "script", "lines": 8,
             "why": "the critic lanes are dark"}
    _n1 = len(_table_rows())
    _r2 = CO.decide_qa_battle(dict(_all_ship), read=_dark)
    _rows2 = _filed_by(_n1)
    check("a table that had ink and did not look is the named disease",
          _r2.get("rigor") == "rubber-stamp"
          and _rows2[-1]["error"] == "ship signed with no eye on the draft",
          str(_rows2[-1].get("error"))[:60])
    check("and it is filed as a FAULT, so the chart still sees it",
          _rows2[-1]["kind"] == "fault", str(_rows2[-1].get("kind")))

    _seen = {"read": True, "draft": "script", "lane": "groq/x",
             "why": "groq/x scored 8/8 lines at 4.1/5"}
    _n2 = len(_table_rows())
    _r3 = CO.decide_qa_battle(dict(_all_ship), read=_seen)
    _rows3 = _filed_by(_n2)
    check("unanimity earned by an eye on the draft is signed, not stamped",
          _r3.get("rigor") == "signed" and "no stamp" in _r3["ruling"],
          _r3.get("rigor", ""))
    check("a signed table files no fault at all",
          not [r for r in _rows3 if r.get("kind") == "fault"],
          str([(r.get("kind"), r.get("error")[:40]) for r in _rows3]))

    _n3 = len(_table_rows())
    _r4 = CO.decide_qa_battle(dict(_all_ship))
    _rows4 = _filed_by(_n3)
    check("a caller that says nothing about the read keeps the OLD law",
          _r4.get("rigor") == "rubber-stamp"
          and _rows4[-1]["kind"] == "fault"
          and _rows4[-1]["error"] == "unanimous SHIP with no dissent row",
          str(_r4.get("rigor")))

    check("a veto still beats the read (no branch ships on prose)",
          CO.decide_qa_battle(
              {**_all_ship, "qa": {"ship": False, "reason": "unsafe"}},
              read=_seen).get("winner") != "unanimous")
finally:
    FR.BASE, FR.RECEIPTS = _old_base, _old_rec
    shutil.rmtree(_cage2, ignore_errors=True)

# ---------------------------------------------------------------------------
# 7. the crew vote: the read itself
# ---------------------------------------------------------------------------
_AUDIT_CALLS = []


def _install(monkey, ret, rows=None, boom=False, answers=None):
    """Patch the two script_ai doors table_read uses, and count the asks.
    `answers` is what the ledger gains when THIS ask is answered, because a
    lane that answered an hour ago is not evidence about a call just made."""
    import script_ai
    _ledger = list(rows or [])

    def _audit(script, topic, niche="", *a, **k):
        _AUDIT_CALLS.append(len(script or []))
        if boom:
            raise RuntimeError("lane exploded")
        if answers:
            _ledger.append(dict(answers))
        return ret

    monkey["script_ai.audit_script"] = getattr(script_ai, "audit_script")
    monkey["script_ai.call_rows"] = getattr(script_ai, "call_rows")
    script_ai.audit_script = _audit
    script_ai.call_rows = lambda run="", day="": list(_ledger)


_monkey = {}
try:
    # (a) a plan meeting must never wake a brain.
    _AUDIT_CALLS.clear()
    _install(_monkey, {"scores": [4, 4]})
    _r = SA.table_read({"topic": "plan only", "plan_only": True}, "plan")
    check("a meeting with no draft asks no brain at all",
          not _AUDIT_CALLS and _r["read"] is False
          and "plan meeting" in _r["why"], str(_r.get("why"))[:70])

    # (b) a real read is credited to the lane that answered THIS ask.
    _AUDIT_CALLS.clear()
    _install(_monkey, {"scores": [5, 4, 4, 2]},
             rows=[{"purpose": "critic", "ok": True, "brain": "gemini/old"}],
             answers={"purpose": "critic", "ok": True,
                      "brain": "groq/openai/gpt-oss-120b"})
    _r = SA.table_read({"topic": "Save 500 in 90 days",
                        "script": [{"text": "a"}, {"text": "b"},
                                   {"text": "c"}, {"text": "d"}]}, "draft")
    check("a draft the critic scored counts as READ",
          _r["read"] is True and _r["scored"] == 4 and _AUDIT_CALLS == [4],
          str(_r)[:90])
    check("the read names the lane and the weak lines it found",
          _r["lane"] == "groq/openai/gpt-oss-120b" and _r["weak"] == [3]
          and _r["verdict"] == "FIX", str(_r)[:110])
    check("one meeting pays for one read (the answer is cached)",
          SA.table_read({"topic": "Save 500 in 90 days",
                         "script": [{"text": "a"}] * 4,
                         "table_read": _r}, "again")["scored"] == 4
          and _AUDIT_CALLS == [4], str(_AUDIT_CALLS))

    # (c) a dark lane is reported as dark -- never as a vote.
    _AUDIT_CALLS.clear()
    _install(_monkey, {})
    _r = SA.table_read({"topic": "dark lanes",
                        "script": [{"text": "a"}, {"text": "b"}]}, "dark")
    check("no brain answering says so instead of voting anyway",
          _r["read"] is False and _r["lane"] == "none"
          and "lanes are dark" in _r["why"], str(_r)[:110])

    # (d) a broken critic cannot fake a read.
    _AUDIT_CALLS.clear()
    _install(_monkey, {}, boom=True)
    _r = SA.table_read({"topic": "exploding lane",
                        "script": [{"text": "a"}]}, "boom")
    check("a critic that throws leaves the table honest, not crashed",
          _r["read"] is False and _AUDIT_CALLS == [1], str(_r)[:90])

    # (e) a finished film is read through its own gate receipt.
    _AUDIT_CALLS.clear()
    _install(_monkey, {})
    _tmp = pathlib.Path(tempfile.mkdtemp(prefix="jojo_fon_gate_"))
    _final = _tmp / "film_final.mp4"
    _final.write_text("x", encoding="utf-8")
    (_tmp / "film_final.gate.json").write_text(json.dumps({
        "verdict": "FAIL",
        "checks": {"hook_3s": {"ok": True},
                   "voice_promise": {"ok": False}}}), encoding="utf-8")
    try:
        _r = SA.table_read({"topic": "cut film", "final_path": str(_final)},
                           "film")
        check("a cut film is read through the gate receipt on the file",
              _r["read"] is True and _r["lane"] == "gate receipt"
              and _r["verdict"] == "FIX" and "voice_promise" in _r["why"]
              and not _AUDIT_CALLS, str(_r)[:120])
    finally:
        shutil.rmtree(_tmp, ignore_errors=True)
finally:
    import script_ai
    for _k, _v in _monkey.items():
        setattr(sys.modules[_k.split(".")[0]], _k.split(".")[1], _v)

# ---------------------------------------------------------------------------
# 8. the vote out loud carries its evidence
# ---------------------------------------------------------------------------
_crew, _bus = SA.build_crew(run_exams=False)
_d = SA.debate(_crew, {"topic": "Can 20 small business ideas beat a salary zxq",
                       "niche": "Finance", "plan_only": True},
              topic="evidence probe")
check("every hand says what it looked at",
      all("evidence" in v and "read" in v for v in _d["votes"].values()),
      str(list(_d["votes"].get("qa", {}))[:6]))
check("a vote that read nothing is labelled as reading nothing",
      all(v["read"] is False for v in _d["votes"].values())
      and _d.get("mode") == "plan", str(_d.get("mode")))
_talk = " | ".join(str(t.get("body", "")) for t in _bus.transcript()
                   if t.get("to") == "table")
check("the bus transcript cannot be read as a ship approval",
      "Nothing was read" in _talk and "plan meeting" in _talk,
      _talk[:90])
check("the ruling names the meeting for what it was",
      "PLAN" in str(_d.get("ruling", ""))[:120],
      str(_d.get("ruling", ""))[:90])
check("it still produces -- the ship flag is not how this blocks",
      _d["ship"] is True, str(_d["ship"]))

_deb = src("studio_agents.py")
check("debate hands the read to the ruling",
      "_battle(_votes, read=_read)" in _deb
      and "_read = table_read(context, _about)" in _deb)
check("the table's ruling is passed the read by run_table too",
      "read=_d.get(\"read\")" in src("company.py"))
check("a unanimous shout can no longer be printed without the read state",
      'print("   Verdict: SHIP — unanimous.")' not in _deb
      and "NOTHING on this table was read" in _deb)
check("the vote law still blocks on the absolutes only",
      "_win in (\"park\", \"qa-safety\")" in src("company.py"))

# ---------------------------------------------------------------------------
# 9. planted deaths, each one must turn a check red
# ---------------------------------------------------------------------------
def _plant_kind_default_note():
    """Make every unclassified row a note -- the way a disease gets a holiday."""
    _f = pathlib.Path(BASE, "failreceipt.py")
    _orig = _f.read_text(encoding="utf-8")
    _f.write_text(_orig.replace("        return KIND_FAULT\n    except "
                                "Exception:  # noqa: BLE001\n        return "
                                "KIND_FAULT", "        return KIND_NOTE\n"
                                "    except Exception:  # noqa: BLE001\n"
                                "        return KIND_NOTE", 1),
                  encoding="utf-8")


def _plant_cage_ignores_kind():
    """Take the kind guard out of the cage law -- weather benches a brain."""
    _f = pathlib.Path(BASE, "failreceipt.py")
    _orig = _f.read_text(encoding="utf-8")
    _head = 'if row.get("error_class") == "quota-429" and not _divert '
    _needle = _head + chr(92) + chr(10) + _INDENT +         'and row.get("kind") != KIND_NOTE:'
    assert _needle in _orig, "the cage guard moved; this plant is stale"
    _f.write_text(_orig.replace(_needle, _head + ":", 1), encoding="utf-8")


_INDENT = " " * 16


for _nm, _fn, _what in (
        ("unclassified rows read as notes", _plant_kind_default_note,
         "a parked film disappears from the fault view"),
        ("a note can cage a vendor again", _plant_cage_ignores_kind,
         "three weather rows bench a live brain"),
):
    _f = pathlib.Path(BASE, "failreceipt.py")
    _orig = _f.read_text(encoding="utf-8")
    try:
        _fn()
        import importlib as _ilP
        FR2 = _ilP.reload(FR)
        _broke = FR2.kind_of({"provider": "gate",
                              "error": "pre-render PARK"}) == "note"
        _sb = pathlib.Path(tempfile.mkdtemp(prefix="jojo_fon_plant_"))
        (_sb / "output").mkdir(parents=True, exist_ok=True)
        FR2.BASE, FR2.RECEIPTS = str(_sb), str(_sb / "output" / "r.jsonl")
        for _i in range(3):
            FR2.emit_note("groq", f"429 rate limit weather {_i}", "waited")
        _caged = False
        try:
            _caged = bool((json.loads((_sb / "output" / ".quota_freeze.json")
                                      .read_text(encoding="utf-8"))
                           or {}).get("frozen"))
        except Exception:  # noqa: BLE001
            _caged = False
        _broke = _broke or _caged
        shutil.rmtree(_sb, ignore_errors=True)
        check(f"planted: {_nm} is caught", _broke, _what)
    except Exception as _e:  # noqa: BLE001
        check(f"planted: {_nm} is caught", False, f"{type(_e).__name__}: {_e}")
    finally:
        _f.write_text(_orig, encoding="utf-8")
        import importlib as _ilQ
        _ilQ.reload(FR)
        import failreceipt as FR  # noqa: F811,E402

print()
if fails:
    print(f"FAILED {len(fails)}: " + ", ".join(fails[:8]))
    sys.exit(1)
print("OK  fault-or-note: the ledger separates disease from weather, and "
      "a vote that read nothing can no longer be filed as approval")
