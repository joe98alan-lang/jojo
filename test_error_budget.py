"""Error-budget guard: the freeze must be proportionate and it must bite.

Two failures this test pins shut, both proven live in output/.forge on
2026-11-03:
  * the arithmetic froze on the FIRST failed render (a 99.9% SLO measured
    against 18 lifetime renders leaves a 0.1% budget, so one miss spent
    55,000% of it) — which is exactly why nobody wired enforcement;
  * nothing consulted the flag: main.py imported is_frozen to print a
    victory line AFTER a successful render, and feature_freeze_check was
    never called. The output said FROZEN for four days while every run
    sailed through.

Runs entirely inside a scratch JOJO_STATE_DIR. The real .forge folder must
come back byte-identical.
"""
import importlib
import json
import os
import pathlib
import sys
import tempfile

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    _root = pathlib.Path(__file__).resolve().parent
    _real_forge = _root / "output" / ".forge"
    _real_snap = {}
    for _p in (_real_forge.glob("error_budget.json"),
               _real_forge.glob("feature_freeze.json"),
               _real_forge.glob("sli_ledger.jsonl")):
        for _f in _p:
            _real_snap[str(_f)] = _f.read_bytes()

    _scratch = pathlib.Path(tempfile.mkdtemp(prefix="eb_guard_"))
    os.environ["JOJO_STATE_DIR"] = str(_scratch)
    os.environ.pop("JOJO_EB_FREEZE_FAILS", None)
    sys.path.insert(0, str(_root))
    import error_budget as eb  # noqa: E402
    importlib.reload(eb)

    print("\n[1] state folder follows JOJO_STATE_DIR")
    check("budget file lives in the scratch folder",
          str(eb._budget_file()).startswith(str(_scratch)),
          str(eb._budget_file()))
    check("freeze file lives in the scratch folder",
          str(eb._freeze_file()).startswith(str(_scratch)),
          str(eb._freeze_file()))

    print("\n[2] the freeze is proportionate (a count, not a hair trigger)")
    check("allowance is a whole number of failures",
          isinstance(eb._FREEZE_FAILS, int) and eb._FREEZE_FAILS >= 1,
          str(eb._FREEZE_FAILS))
    _n = eb._FREEZE_FAILS
    _st = None
    for _i in range(_n - 1):
        _st = eb.record_render(success=False, metadata={"probe": _i})
        check(f"failure {_i + 1}/{_n} does not freeze", not _st["freeze"],
              _st["freeze_reason"])
    _st = eb.record_render(success=False, metadata={"probe": "last"})
    check(f"failure {_n}/{_n} freezes", _st["freeze"], str(_st))
    check("budget reads 100% spent at the freeze, not 55,000%",
          99.0 <= _st["budget_spent_pct"] <= 100.0,
          str(_st["budget_spent_pct"]))
    check("the reason names the count (plain English, no ratio riddle)",
          str(_n) in _st["freeze_reason"], _st["freeze_reason"])
    check("feature_freeze_check refuses while frozen",
          eb.feature_freeze_check("bulk render") is False)
    check("freeze sidecar written where we can see it",
          eb._freeze_file().exists(), str(eb._freeze_file()))

    print("\n[3] successes cannot un-freeze inside the same period")
    eb.record_render(success=True, metadata={"probe": "green"})
    check("one good render does not clear a real freeze", eb.is_frozen())
    eb.unfreeze()
    check("unfreeze() clears the flag", not eb.is_frozen())
    check("unfreeze() removes the sidecar", not eb._freeze_file().exists())
    check("feature_freeze_check allows once thawed",
          eb.feature_freeze_check("bulk render") is True)

    print("\n[3b] an expired period lifts the freeze on READ")
    # The real ledger sat FROZEN since 10-31 while rollover only happened
    # inside record_render -- so a machine idle past period_end kept refusing
    # bulk runs with no failed render in the new period.
    _b = eb._load_budget()
    _b.update({"freeze": True, "freeze_reason": "expired probe",
               "requests_failed": _n, "requests_total": _n,
               "period_end": eb._now() - 60})
    eb._save_budget(_b)
    check("is_frozen says no once the period has passed", not eb.is_frozen())
    check("budget_status reports a clean period", not eb.budget_status()["freeze"])
    check("the expired counters are gone, not carried over",
          eb.budget_status()["requests_failed"] == 0,
          str(eb.budget_status()))

    print("\n[3c] B32: the internet going down is not the machine breaking")
    # Measured live 2026-11-06 while a click was sourcing footage: the line
    # was cut, and the two errors that came back were
    # "[WinError 10054] An existing connection was forcibly closed by the
    # remote host" and "getaddrinfo failed". Both are the machine asking and
    # the world not answering. Banked as ordinary render failures, three of
    # them close the bulk door for a week -- after the weather has long
    # gone. The budget is a count of OUR defects; it must say so.
    eb.unfreeze()
    _b = eb._fresh(eb._period_start(eb._now()))
    _b.update({"requests_failed": _n - 1, "requests_total": _n - 1})
    eb._save_budget(_b)
    _DNS = (" footage fetch failed: HTTPSConnectionPool(host='images.pexels"
            ".com', port=443): Max retries exceeded with url: /photo/1.mp4 "
            "(Caused by NameResolutionError(\"Failed to resolve "
            "'images.pexels.com' ([Errno 11001] getaddrinfo failed)\"))")
    _RESET = ("sourcing: ('Connection aborted.', ConnectionResetError(10054"
              ", 'An existing connection was forcibly closed by the remote "
              "host', None, 10054, None))")
    check("a name that will not resolve is the world, not the machine",
          eb.is_environment(_DNS) is True, _DNS[:60])
    check("so is a connection the remote host tore down",
          eb.is_environment(_RESET) is True, _RESET[:60])
    check("but an empty script is OURS: the budget keeps its teeth",
          eb.is_environment("Script is filler (1/8 lines concrete). Aborting "
                            "before voiceover") is False, "")
    check("and a vendor that answered 429 is a brain we lost, not a cable",
          eb.is_environment("quota-429: 429 rate limit from gemini") is False,
          "")
    check("so is a voice name we got wrong even when it arrives wearing a "
          "network costume (the 11-06 03:38 strike)",
          eb.is_environment("TTS failed after 3 tries + backup: Invalid "
                            "voice 'kokoro-heart'. / Failed to connect.")
          is False, "")
    check("and no error at all is never waved through",
          eb.is_environment("") is False and eb.is_environment(None) is False,
          "")
    # One strike short of the allowance, so the NEXT one decides the door.
    _st = eb.record_render(success=False, metadata={"error": _DNS})
    check("an outage at the last allowed strike does NOT freeze the budget",
          not _st["freeze"], _st["freeze_reason"])
    check("it does not spend the failure count either",
          _st["requests_failed"] == _n - 1, str(_st["requests_failed"]))
    check("but it is counted where a reader can see it",
          _st.get("requests_env") == 1, str(_st))
    _st = eb.record_render(success=False, metadata={"error": _RESET})
    check("two outages, still no freeze, both on the record",
          not _st["freeze"] and _st.get("requests_env") == 2, str(_st))
    _rows = [json.loads(l) for l in
             eb._ledger_file().read_text(encoding="utf-8").splitlines() if l]
    check("and the paper trail keeps the outage rows, flagged as such -- "
          "nothing is erased, only re-counted",
          sum(1 for r in _rows if r.get("environment")) >= 2,
          str([r.get("environment") for r in _rows][-4:]))
    _st = eb.record_render(success=False,
                           metadata={"error": "Script is filler (0/8)"})
    check("then the first real defect at the allowance freezes it, same as "
          "before", _st["freeze"] and
          _st["requests_failed"] == _n, str(_st))
    eb.unfreeze()
    _b = eb._fresh(eb._period_start(eb._now()))
    eb._save_budget(_b)
    print("\n[3d] a gate that refused the work is not a machine that broke")
    # Measured in the live ledger on 2026-12-15/16: ten failures were booked
    # this period and SIX of them were `quality-gate FAIL: ['hook_30s',
    # 'twist', ...]` -- the gate doing its job on a Tuesday. The allowance is
    # three, so the gate's own verdicts froze batch/series/supervise for the
    # rest of the period while nothing was broken. A refusal must leave paper
    # and must NOT spend the budget; a crash must still spend it.
    _Q = ("quality-gate FAIL: ['hook_30s', 'twist', 'action_floor', "
          "'bar:66<70']")
    _H = "hard gates FAIL: ['vo_coverage', 'subtitle_overflow']"
    _T = "pre-render PARK (script teeth): truth: 2 lines unsourced"
    _TI = "pre-render PARK (title shape/length)"
    _DOOR = "pre-render PARK (script door: twin): Script twins a shipped one"
    check("the quality gate's verdict is a refusal", eb.is_refusal(_Q) is True,
          _Q[:40])
    check("so is a hard gate's", eb.is_refusal(_H) is True, _H[:40])
    check("and a script-teeth or title-shape park",
          eb.is_refusal(_T) and eb.is_refusal(_TI), "")
    check("and a content door (the script was judged, not lost)",
          eb.is_refusal(_DOOR) is True, _DOOR[:40])
    # The other direction: everything that really is our breakdown.
    _CRASH = "quality gate could not run: KeyError: 'lines'"
    _DOORAB = "pre-render PARK (script door: abort): ZeroDivisionError"
    _DOORBR = ("pre-render PARK (script door: brain_off): no brain reachable")
    _QA = ("Cut 0: technical QA refused the reviewed take: {'issues': "
           "['frozen-footage'], 'unmeasured': []}")
    _TIME = ("Line 7: result would be visible for only 0.546s; shorter than "
             "the reviewed reading time")
    _GONE = "ship queue row disappeared without a shipped id: no row"
    _DEAD = "stage death in voiceover: [WinError 6] The handle is invalid"
    for _lbl, _txt in (("a gate that crashed", _CRASH),
                       ("an unnamed script abort", _DOORAB),
                       ("no brain reachable", _DOORBR),
                       ("frozen footage", _QA), ("unreadable timing", _TIME),
                       ("a lost queue row", _GONE), ("a stage death", _DEAD),
                       ("the plain writer abort", "Script is filler (1/8)"),
                       ("an empty error", ""), ("nothing at all", None)):
        check(f"and {_lbl} is still a real failure",
              eb.is_refusal(_txt) is False, str(_txt)[:50])
    check("a refusal of one wording does not excuse the crash inside it",
          eb.is_refusal(_Q + " -- hard gates could not run") is False, "")
    eb.unfreeze()
    _b = eb._fresh(eb._period_start(eb._now()))
    _b.update({"requests_failed": _n - 1, "requests_total": _n - 1})
    eb._save_budget(_b)
    _st = eb.record_render(success=False, metadata={"error": _Q})
    check("a gate verdict at the last strike does NOT freeze the budget",
          not _st["freeze"], _st["freeze_reason"])
    check("it does not spend the failure count either",
          _st["requests_failed"] == _n - 1, str(_st["requests_failed"]))
    check("but it is counted where a reader can see it",
          _st.get("requests_refused") == 1, str(_st))
    _st = eb.record_render(success=False, metadata={"error": _DOOR})
    check("two verdicts, still no freeze, both on the record",
          not _st["freeze"] and _st.get("requests_refused") == 2, str(_st))
    _rows = [json.loads(l) for l in
             eb._ledger_file().read_text(encoding="utf-8").splitlines() if l]
    check("and the paper keeps the refusal rows, flagged -- nothing erased, "
          "only re-counted",
          sum(1 for r in _rows if r.get("refusal")) >= 2,
          str([r.get("refusal") for r in _rows][-4:]))
    _st = eb.record_render(success=False, metadata={"error": _QA})
    check("then the first real defect at the allowance freezes it",
          _st["freeze"] and _st["requests_failed"] == _n, str(_st))
    check("and the freeze reason says verdicts were not counted",
          "verdicts" in _st["freeze_reason"], _st["freeze_reason"])

    print("\n[3e] one defect re-breaking is one defect")
    # Same ledger week, same evidence: one topic re-run four times in three
    # hours wrote four failure rows, so two broken things read as four and
    # closed the bulk door on the second retry. Repeats are counted, shown and
    # capped -- after _REPEAT_FREE hits the same wall pays again, because a
    # fifth hit means nobody is fixing it.
    eb.unfreeze()
    _b = eb._fresh(eb._period_start(eb._now()))
    eb._save_budget(_b)
    _k = "Line 7: result would be visible for only 0.546s; too short"
    _st = eb.record_render(success=False, metadata={"error": _k})
    check("the first hit spends one unit", _st["requests_failed"] == 1,
          str(_st))
    _st = eb.record_render(success=False, metadata={"error": _k.replace(
        "Line 7", "Line 9").replace("0.546", "1.20")})
    check("the same defect on another line/topic number is a repeat, not a "
          "second failure", _st["requests_failed"] == 1
          and _st.get("requests_repeat") == 1, str(_st))
    _st = eb.record_render(success=False, metadata={"error": _k})
    check("and it is counted where a reader can see it",
          _st.get("requests_repeat") == 2, str(_st))
    _st = eb.record_render(success=False, metadata={"error": _k})
    check("but past the free repeats the same wall starts spending again",
          _st["requests_failed"] == 2 and _st.get("requests_repeat") == 2,
          str(_st))
    _st = eb.record_render(success=False, metadata={"error": "brand new bug"})
    check("a different defect still spends on its first hit",
          _st["requests_failed"] == 3 and _st["freeze"], str(_st))
    _st = eb.record_render(success=False, metadata={"error": ""})
    check("an error we cannot name is never treated as a repeat",
          _st["requests_failed"] == 4, str(_st))

    print("\n[3f] a recount reads the paper, it does not grant amnesia")
    # The classifier changed; the live budget still described the old rules.
    # The repair must be arithmetic over the rows that exist, so it cannot
    # invent a green week -- an empty ledger can only ever reproduce an empty
    # budget, and a period that really broke stays frozen. Its own state
    # folder: every row counted here is a row this section wrote.
    _scr2 = pathlib.Path(tempfile.mkdtemp(prefix="eb_recount_"))
    os.environ["JOJO_STATE_DIR"] = str(_scr2)
    eb = importlib.reload(eb)
    for _e in (_Q, _H, _T, _QA, _QA, _DEAD):
        eb.record_render(success=False, metadata={"error": _e})
    _b = eb._load_budget()
    _b.update({"requests_failed": 10, "freeze": True,
               "freeze_reason": "9 failed renders this period",
               "requests_refused": 0, "requests_repeat": 0})
    eb._save_budget(_b)
    _st = eb.recount_from_ledger()
    check("the recount rebuilds the period from the rows that exist",
          _st["requests_failed"] == 2, str(_st))
    check("verdicts land on the verdict counter",
          _st["requests_refused"] == 3, str(_st))
    check("and a re-break on the repeat counter",
          _st["requests_repeat"] == 1, str(_st))
    check("so a freeze the rows never earned is lifted",
          _st["freeze"] is False and not eb._freeze_file().exists(),
          _st["freeze_reason"])
    _st2 = eb.recount_from_ledger()
    check("and it is idempotent -- a second pass changes nothing",
          (_st2["requests_failed"], _st2["requests_refused"],
           _st2["requests_repeat"]) == (_st["requests_failed"],
                                        _st["requests_refused"],
                                        _st["requests_repeat"]), str(_st2))
    check("it counts only the rows the period holds",
          _st["requests_total"] == 6, str(_st["requests_total"]))
    # An older row, written straight onto the paper: a recount of THIS period
    # must not pick it up, and must not lose it either.
    _old = {"success": False, "time": "2000-01-01T00:00:00",
            "metadata": {"error": "brand new defect one"}}
    with eb._ledger_file().open("a", encoding="utf-8") as _fh:
        _fh.write(json.dumps(_old) + "\n")
    _b = eb._load_budget()
    _b.update({"requests_failed": 10, "freeze": True})
    eb._save_budget(_b)
    check("a row from a past period is not resurrected into this one",
          eb.recount_from_ledger()["requests_failed"] == 2, "")
    check("and the old row is still on the paper",
          "2000-01-01" in eb._ledger_file().read_text(encoding="utf-8"), "")
    for _e in (_QA, _DEAD, "a third distinct defect"):
        eb.record_render(success=False, metadata={"error": _e})
    _b = eb._load_budget()
    _b.update({"requests_failed": 3, "freeze": True,
               "freeze_reason": "3 broken renders this period"})
    eb._save_budget(_b)
    _st3 = eb.recount_from_ledger()
    check("a period that genuinely broke stays frozen (no escape hatch)",
          _st3["freeze"] and _st3["requests_failed"] >= _n, str(_st3))
    # Now make the paper unreadable WHILE a freeze stands. Amnesia is the one
    # answer a recount must never give.
    _led = eb._ledger_file()
    _led_bak = _led.read_bytes()
    _led.write_text("{ half a row, cut off by", encoding="utf-8")
    _st4 = eb.recount_from_ledger()
    _led.write_bytes(_led_bak)
    check("a ledger the machine cannot read refuses the recount instead of "
          "granting a clean week", _st4["freeze"] is True
          and "not recounted" in _st4["freeze_reason"], str(_st4))
    _st5 = eb.recount_from_ledger()
    check("and the same recount works once the paper reads again",
          _st5["requests_failed"] >= _n and "not recounted"
          not in (_st5["freeze_reason"] or ""), str(_st5))
    # The two files must not disagree in EITHER direction. Measured live
    # 2026-12-16: the recount lifted the freeze inside error_budget.json and
    # left feature_freeze.json on disk still reading "9 failed renders this
    # period", because the lift branch only removed a file that the budget
    # object it was holding claimed was frozen. A reader who opens the wrong
    # file is told the bulk lanes are grounded, and nothing corrects him.
    # Its own folder and an empty ledger: a period that earned the freeze must
    # keep the paper, so this section needs one that did not.
    _scr3 = pathlib.Path(tempfile.mkdtemp(prefix="eb_orphan_"))
    os.environ["JOJO_STATE_DIR"] = str(_scr3)
    eb = importlib.reload(eb)
    for _how in ("render", "recount"):
        _b = eb._load_budget()
        _b.update({"requests_failed": 0, "freeze": False,
                   "freeze_reason": ""})
        eb._save_budget(_b)
        eb._freeze_file().write_text('{"reason": "orphan paper"}',
                                     encoding="utf-8")
        if _how == "render":
            eb.record_render(success=True, metadata={})
        else:
            eb.recount_from_ledger()
        check("a clear budget with freeze paper on disk removes the paper "
              "(%s)" % _how, not eb._freeze_file().exists(),
              "two files disagree about whether the machine is grounded")
    os.environ["JOJO_STATE_DIR"] = str(_scratch)
    eb = importlib.reload(eb)
    eb.unfreeze()
    _b = eb._fresh(eb._period_start(eb._now()))
    eb._save_budget(_b)

    print("\n[3g] the marks name the spellings main.py actually writes")
    # A classifier keyed on text dies quietly when the text is reworded. This
    # reads the live pipeline: every park prefix and gate-verdict spelling the
    # marks claim must still exist in main.py, or the check says so.
    _src3 = (_root / "main.py").read_text(encoding="utf-8")
    check("quality-gate verdict string still exists in the pipeline",
          'f"quality-gate FAIL: ' in _src3, "")
    check("hard-gate verdict string still exists",
          'f"hard gates FAIL: ' in _src3, "")
    check("script-teeth park prefix still exists",
          'pre-render PARK (script teeth)' in _src3, "")
    check("title-shape park prefix still exists",
          'pre-render PARK (title shape' in _src3, "")
    check("script-door park prefix still exists",
          'pre-render PARK (script door: ' in _src3, "")
    check("and the crash doors are excluded by name, not by hope",
          all(f"door: {_d}" in " ".join(eb.REFUSAL_NOT)
              for _d in ("brain_off", "encoding", "abort")),
          str(eb.REFUSAL_NOT))

    print("\n[4] the allowance is the owner's dial, not a code constant")

    os.environ["JOJO_EB_FREEZE_FAILS"] = "5"
    _eb5 = importlib.reload(eb)
    check("env override changes the count", _eb5._FREEZE_FAILS == 5,
          str(_eb5._FREEZE_FAILS))
    os.environ.pop("JOJO_EB_FREEZE_FAILS", None)
    eb = importlib.reload(eb)

    print("\n[5] the human report renders (sli_report was dead code)")
    _rep = eb.sli_report()
    check("report has the budget bar", "[" in _rep and "]" in _rep)
    check("report counts renders", "Total Renders:" in _rep, _rep[:200])

    print("\n[6] the bulk gate is wired in main.py")
    _main = (_root / "main.py").read_text(encoding="utf-8")
    # Read the expression, not one spelling of it: the line wraps, and a
    # check that breaks when someone adds a flag to the list is a check that
    # quietly stops listing the flags. It now FAILS if a new unattended path
    # is left OUT of the gate, which is the direction worth guarding.
    import re as _reEB
    _mB = _reEB.search(r"_bulk = bool\((.*?)\)\n", _main, _reEB.S)
    _bulkline = " ".join((_mB.group(1) or "").split()) if _mB else ""
    check("every unattended bulk path consults the budget before rendering",
          all(f in _bulkline for f in ("args.batch", "args.batch_file",
                                       "args.series", "args.supervise",
                                       "args.supervise_one")),
          _bulkline[:120])
    check("a frozen budget refuses a bulk run with an exit code",
          "raise SystemExit(3)" in _main)
    check("the owner gets an explicit override, not a silent pass",
          "JOJO_EB_OVERRIDE" in _main)
    check("a single --topic run is never blocked by the gate",
          "and not args.dry_run" in _main)
    check("and the frozen message tells the owner how much of the period was "
          "the line being down, not the machine",
          "Connection failures this period" in _main, "")
    check("--dry-run reports the budget (plan knows what it will hit)",
          "from error_budget import sli_report as _sliR" in _main)
    import py_compile
    _ok = True
    for _f in ("main.py", "error_budget.py"):
        try:
            py_compile.compile(str(_root / _f), doraise=True,
                               cfile=str(_scratch / (_f + "c")))
        except Exception as _e:  # noqa: BLE001
            _ok = False
            print(f"      compile problem in {_f}: {_e}")
    check("main.py and error_budget.py compile clean", _ok)

    print("\n[7] the real .forge folder came back untouched")
    _drift = [k for k, v in _real_snap.items()
              if not pathlib.Path(k).exists()
              or pathlib.Path(k).read_bytes() != v]
    check("no real budget/ledger/freeze file was modified", not _drift,
          str(_drift))

    if FAILS:
        print(f"\nERROR BUDGET GUARD: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\nerror budget: proportionate and enforced.")
    sys.exit(0)


if __name__ == "__main__":
    main()
