"""Ship-readiness paperwork: three core gates decide, the override is the
human's escape hatch and never a fourth lock on the door. Offline, sandboxed.
Run: python test_gates.py
"""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"

# The gate table is printed with ✅/❌ and a cp1252 console dies on it, so a
# test that quotes that table would crash before it could say anything.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import gates
import safe_state

TMP = Path(tempfile.mkdtemp(prefix="gates_"))
SCRATCH = TMP / "override.json"
_orig = (gates.OVERRIDE_FILE, gates.GATE_LOG,
         gates.gate_build, gates.gate_test, gates.gate_evidence,
         gates.OVERRIDE_MAX_AGE_H, gates.BASE_DIR)
_real_evidence = gates.gate_evidence
_runs = []


def _green(name):
    return lambda *a, **k: (_runs.append(name),
                            {"gate": name, "ok": True, "issues": []})[1]


def _red(name):
    return lambda *a, **k: (_runs.append(name),
                            {"gate": name, "ok": False,
                             "issues": [f"{name} broken"]})[1]


def _stamp(gate, who="Youssef", pain="Zero ships, zero views, zero money."):
    """A stamp written now — or backdated, so age is a variable under test."""
    gates.OVERRIDE_FILE.parent.mkdir(parents=True, exist_ok=True)
    gates.OVERRIDE_FILE.write_text(
        json.dumps({"gate": gate, "who": who, "pain": pain}),
        encoding="utf-8")
    return gates.OVERRIDE_FILE


def _backdate(path, days):
    _t = datetime.now().timestamp() - days * 86400
    os.utime(path, (_t, _t))


try:
    gates.OVERRIDE_FILE = SCRATCH
    gates.GATE_LOG = TMP / ".gate_log.jsonl"
    gates.gate_build = _green("BUILD")

    # 1. core green + no stamp at all ships. Before this, the missing
    #    override was a 4th red gate and every ship needed a signature.
    gates.gate_test = _green("TEST")
    gates.gate_evidence = _green("EVIDENCE")
    SCRATCH.unlink(missing_ok=True)
    g = gates.all_gates()
    check("core green ships with no override",
          g["all_ok"] and g["core_ok"] and g["red"] == []
          and g["covered_by"] == "",
          {k: g[k] for k in ("all_ok", "red", "covered_by")})
    _ovr = next(r for r in g["results"] if r["gate"] == "OVERRIDE")
    check("no stamp is red on its own but does not block a ship",
          (not _ovr["ok"]) and g["all_ok"], _ovr["issues"])

    # 2. one red core gate blocks until the human says so.
    gates.gate_test = _red("TEST")
    g = gates.all_gates()
    check("red gate blocks with no stamp",
          (not g["all_ok"]) and g["red"] == ["TEST"]
          and g["covered_by"] == "",
          {k: g[k] for k in ("all_ok", "red", "covered_by")})

    # 3. a fresh stamp that names the red gate covers it.
    _stamp("TEST")
    g = gates.all_gates()
    check("fresh stamp naming the red gate covers",
          g["all_ok"] and g["covered_by"].startswith("Youssef"),
          g["covered_by"])

    # 4. a stamp older than the consent window is history, not cover.
    #    (This is the state the repo shipped in: one 10-day-old blanket
    #    signature held TEST green forever.)
    _backdate(SCRATCH, 10)
    g = gates.all_gates()
    check("10-day-old stamp does not cover", (not g["all_ok"])
          and any("consent window" in str(i) for i in
                  next(r for r in g["results"]
                       if r["gate"] == "OVERRIDE")["issues"]),
          next(r for r in g["results"] if r["gate"] == "OVERRIDE")["issues"])

    # 5. naming the wrong gate is not cover, and says so back.
    _stamp("BUILD")
    g = gates.all_gates()
    check("stamp for the wrong gate does not cover",
          (not g["all_ok"]) and g["covered_by"] == ""
          and any("not the red" in str(i) for i in
                  next(r for r in g["results"]
                       if r["gate"] == "OVERRIDE")["issues"]),
          next(r for r in g["results"] if r["gate"] == "OVERRIDE")["issues"])

    # 6. partial cover on two red gates is no cover; full cover is.
    gates.gate_evidence = _red("EVIDENCE")
    _stamp("TEST")
    g = gates.all_gates()
    check("cover for 1 of 2 red gates does not ship",
          (not g["all_ok"]) and set(g["red"]) == {"TEST", "EVIDENCE"},
          g["red"])
    _stamp("TEST,EVIDENCE")
    g = gates.all_gates()
    check("stamp naming both red gates covers",
          g["all_ok"] and g["covered_by"].startswith("Youssef"), g["covered_by"])
    _stamp("ALL")
    g = gates.all_gates()
    check('"ALL" stamp covers every red gate', g["all_ok"], g["covered_by"])

    # 7. a stamp without a WHO or a PAIN is not a decision.
    gates.gate_test = _red("TEST")
    gates.gate_evidence = _green("EVIDENCE")
    SCRATCH.write_text('{"gate": "TEST", "who": "", "pain": ""}',
                       encoding="utf-8")
    g = gates.all_gates()
    check("anonymous stamp does not cover",
          (not g["all_ok"]) and g["covered_by"] == "", g["covered_by"])

    # 8. the summary renders results it is handed. It used to call
    #    all_gates() itself, so every ship paid for the build and the test
    #    file twice (the spine printed its own table, then printed a
    #    summary that re-ran the spine).
    _runs.clear()
    gates.gate_test = _green("TEST")
    g = gates.all_gates()
    check("spine runs each core gate exactly once",
          _runs.count("BUILD") == 1 and _runs.count("TEST") == 1
          and _runs.count("EVIDENCE") == 1, _runs)
    _runs.clear()
    _txt = gates.gate_summary(g["results"])
    check("summary does not re-run the spine", _runs == [], _runs)
    _named = [ln.split()[1] for ln in _txt.splitlines() if ln.strip()]
    check("summary lists all four gates",
          _named == list(gates.CORE_GATES) + ["OVERRIDE"], _named)

    # 9. demand_override writes a stamp the very next read accepts.
    gates.gate_test = _red("TEST")
    gates.demand_override("TEST", "Youssef", "Nothing shipped this week.")
    g = gates.all_gates()
    check("demand_override produces usable cover",
          g["all_ok"] and g["covered_by"].startswith("Youssef"),
          g["covered_by"])
    gates.clear_override()
    check("clear_override spends the stamp",
          not gates.OVERRIDE_FILE.exists()
          and not gates.all_gates()["all_ok"],
          gates.OVERRIDE_FILE.exists())

    # 10. evidence teeth stay doctrine until calibrated, but a damaged
    #     calibration must fail closed rather than disable enforcement.
    gates.BASE_DIR = TMP / "evidence"
    _cal = gates.BASE_DIR / "output" / ".forge" / "evidence_calibration.json"
    _cal.parent.mkdir(parents=True)
    _e = _real_evidence()
    check("missing calibration is telemetry only", _e["ok"]
          and _e.get("calibrated") is False, _e.get("issues"))
    _cal.write_text(json.dumps({"v": 1, "metric": "render_success_rate",
                                "calibrated": False}), encoding="utf-8")
    _e = _real_evidence()
    check("explicitly uncalibrated state is telemetry only", _e["ok"]
          and _e.get("calibrated") is False, _e.get("issues"))
    _cal.write_text(json.dumps({"v": 1, "metric": "render_success_rate"}),
                    encoding="utf-8")
    _e = _real_evidence()
    check("truncated calibration cannot disable enforcement",
          not _e["ok"] and "incomplete" in str(_e["issues"]), _e)
    _cal.write_text("{broken", encoding="utf-8")
    _e = _real_evidence()
    check("PLANTED: corrupt calibration cannot switch the gate off",
          not _e["ok"] and "unreadable" in str(_e["issues"]), _e)
    _cal.write_text(json.dumps({"v": 999, "metric": "render_success_rate",
                                "calibrated": True}), encoding="utf-8")
    check("future calibration is refused", not _real_evidence()["ok"])
    _cal.write_text(json.dumps({"v": True, "metric": "render_success_rate",
                                "calibrated": False}), encoding="utf-8")
    check("a boolean is not a valid schema version", not _real_evidence()["ok"])
    _cal.write_text(json.dumps({"v": 1, "metric": "render_success_rate",
                                "calibrated": True, "threshold": 0.9}),
                    encoding="utf-8")
    _metrics = gates.BASE_DIR / "output" / ".metrics.json"
    _metrics.write_text(json.dumps({"render_success_rate": 0.95}), encoding="utf-8")
    _e = _real_evidence()
    check("calibrated JSON metric is read and enforced", _e["ok"]
          and _e.get("value") == 0.95 and _e.get("threshold") == 0.9, _e)
    _metrics.write_text(json.dumps({"render_success_rate": 0.8}), encoding="utf-8")
    _e = _real_evidence()
    check("calibrated metric below its own threshold blocks", not _e["ok"], _e)
    _metrics.write_text('{"render_success_rate": NaN}', encoding="utf-8")
    _e = _real_evidence()
    check("PLANTED: NaN evidence cannot pass the threshold", not _e["ok"], _e)
    _metrics.unlink()
    _e = _real_evidence()
    check("calibrated gate without evidence fails", not _e["ok"]
          and _e.get("calibrated") is True, _e)

    # 11. Newest evidence wins; a broken newer file never falls back to an
    #     older passing row.
    _eval = gates.BASE_DIR / "output" / ".eval.jsonl"
    _eval.write_text(json.dumps({"render_success_rate": 0.99}) + "\n",
                     encoding="utf-8")
    _metrics.write_text(json.dumps({"render_success_rate": 0.8}),
                        encoding="utf-8")
    _now = datetime.now().timestamp()
    os.utime(_eval, (_now - 60, _now - 60))
    os.utime(_metrics, (_now, _now))
    _e = _real_evidence()
    check("newest lower metric blocks instead of accepting older evidence",
          not _e["ok"] and _e.get("value") == 0.8
          and _e.get("evidence_file") == ".metrics.json", _e)
    _metrics.write_text("{broken", encoding="utf-8")
    os.utime(_metrics, (_now, _now))
    _e = _real_evidence()
    check("PLANTED: corrupt newest evidence cannot fall back to old green",
          not _e["ok"] and "Newest evidence unreadable" in str(_e["issues"]),
          _e)
    _metrics.unlink()
    _eval.write_text(json.dumps({"render_success_rate": 0.99}) + "\n{broken",
                     encoding="utf-8")
    check("malformed newest JSONL row fails closed", not _real_evidence()["ok"])
    _eval.write_text(json.dumps({"render_success_rate": 0.99}) + "\n" +
                     json.dumps({"other_metric": 0.99}),
                     encoding="utf-8")
    _e = _real_evidence()
    check("newest row without the metric cannot revive an older row",
          not _e["ok"] and "no matching metric" in str(_e["issues"]), _e)
    _eval.write_text(json.dumps({"render_success_rate": 0.95}) + "\n",
                     encoding="utf-8")
    check("a clean newest row is accepted", _real_evidence()["ok"])

    # 12. Calibration writers share the atomic versioned state primitive.
    _versioned = TMP / "versioned.json"
    check("versioned writer stamps and saves atomically",
          safe_state.write_versioned_json(str(_versioned), {"state": "new"}, 2)
          and json.loads(_versioned.read_text(encoding="utf-8"))["v"] == 2)
    check("PLANTED: an older writer cannot downgrade state",
          not safe_state.write_versioned_json(str(_versioned), {"state": "old"}, 1)
          and json.loads(_versioned.read_text(encoding="utf-8"))["v"] == 2)
    _versioned.write_text("{broken", encoding="utf-8")
    check("PLANTED: corrupt state is not overwritten as if healthy",
          not safe_state.write_versioned_json(str(_versioned), {"state": "new"}, 2)
          and _versioned.read_text(encoding="utf-8") == "{broken")
    _written_cal = TMP / "written-evidence.json"
    check("evidence calibration writer produces a readable version",
          gates.write_evidence_calibration(str(_written_cal), threshold=0.9)
          and gates.read_evidence_calibration(str(_written_cal))["threshold"] == 0.9)
    check("evidence writer refuses an invalid threshold",
          not gates.write_evidence_calibration(str(_written_cal), threshold=2))

    # 13. P2 activation requires version, named teeth and joined evidence.
    _p2 = TMP / "p2.json"
    check("missing P2 calibration stays telemetry",
          gates.read_p2_calibration(str(_p2)) is None)
    check("P2 writer saves all three teeth with evidence",
          gates.write_p2_calibration(
              str(_p2), evidence={"rows": 12, "source": "offline join proof"})
          and gates.read_p2_calibration(str(_p2))["calibrated"] is True)
    check("P2 writer refuses malformed tooth entries instead of raising",
          not gates.write_p2_calibration(
              str(_p2), teeth=[{}, "cadence", "graphics"],
              evidence={"rows": 12, "source": "offline join proof"}))
    check("P2 writer needs a real source record",
          not gates.write_p2_calibration(
              str(_p2), evidence={"rows": 12, "source": 123}))
    _p2.write_text(json.dumps({"v": 1, "calibrated": True,
                               "teeth": [{}, "cadence", "graphics"],
                               "evidence": {"rows": 12, "source": "proof"}}),
                   encoding="utf-8")
    try:
        gates.read_p2_calibration(str(_p2))
        _p2_malformed = False
    except gates.CalibrationError:
        _p2_malformed = True
    check("PLANTED: malformed P2 teeth fail as calibration errors", _p2_malformed)
    _p2.write_text(json.dumps({"v": 1, "calibrated": True,
                               "teeth": list(gates.P2_TEETH)}),
                   encoding="utf-8")
    try:
        gates.read_p2_calibration(str(_p2))
        _p2_bad = False
    except gates.CalibrationError:
        _p2_bad = True
    check("PLANTED: existence-only P2 calibration is refused", _p2_bad)
    _p2.write_text(json.dumps({"v": 999, "calibrated": True,
                               "teeth": list(gates.P2_TEETH),
                               "evidence": {"rows": 12, "source": "proof"}}),
                   encoding="utf-8")
    try:
        gates.read_p2_calibration(str(_p2))
        _p2_future = False
    except gates.CalibrationError:
        _p2_future = True
    check("future P2 calibration is refused", _p2_future)
    _qsrc = (Path(BASE) / "quality_gate.py").read_text(encoding="utf-8")
    _msrc = (Path(BASE) / "main.py").read_text(encoding="utf-8")
    check("both P2 gates validate state instead of testing file existence",
          "read_p2_calibration(_cal)" in _qsrc
          and "read_p2_calibration(_cal2)" in _msrc
          and "path.exists(_cal)" not in _qsrc
          and "path.exists(_cal2)" not in _msrc)
finally:
    (gates.OVERRIDE_FILE, gates.GATE_LOG, gates.gate_build, gates.gate_test,
     gates.gate_evidence, gates.OVERRIDE_MAX_AGE_H, gates.BASE_DIR) = _orig
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)

# ---- the post-render gate reads the render it was handed --------------
# Measured 2026-12-16 on the shipped swing short: its receipt said
# "0/30s off quota" for a 29.03s video cut into 12 pieces, because evaluate()
# filled tele["cadence"] twenty LINES AFTER the cadence tooth read it. Every
# receipt on disk carried that zero. Same pass, the hook rule was money-shaped
# and refused the story line -- so the gate that judges every video had two
# ways of being wrong about a file it had in front of it.
import quality_gate as _qgC

_secsC = ["hook", "method", "step", "step", "proof", "proof", "cta"]
_txtC = ["Why was the kid still swinging when the party started?",
         "He had 40 minutes on the chain and 200 people behind him.",
         "The caretaker counted nine swings before anyone moved.",
         "Nobody at the house knew the park closed that morning.",
         "The chain was still warm when they found him at dawn.",
         "His brother says he never spoke about it again.",
         "Follow for the next one."]
_scriptC = [{"section": _s, "text": _x} for _s, _x in zip(_secsC, _txtC)]
_topicC = "the kid who kept swinging"


def _evC(cuts, niche="Stories"):
    import contextlib
    import io
    with contextlib.redirect_stderr(io.StringIO()), \
            contextlib.redirect_stdout(io.StringIO()):
        return _qgC.evaluate(_scriptC, cuts, [2.5] * 7, "", voice="",
                             niche=niche, topic=_topicC)


_fastC = [{"dur": 2.5} for _ in range(12)]
_gC = _evC(_fastC)
_cadC = (_gC.get("checks", {}) or {}).get("cadence", {})
check("the cadence tooth counts the cut list it was handed",
      _cadC.get("ok") and "12.0/30s" in str(_cadC.get("detail", "")), _cadC)
check("and no receipt calls a cut video slow when its own count says else",
      "off quota" not in str(_cadC.get("detail", ""))
      and str(_cadC.get("detail", "")).startswith("12.0/30s"), _cadC)
_tcC = (_gC.get("telemetry", {}) or {}).get("cadence", {})
check("the telemetry stops claiming motion the machine cannot build",
      "zooms_per_30s" not in _tcC and _tcC.get("cuts") == 12, _tcC)
_slowC = _evC([{"dur": 15.0}, {"dur": 15.0}])
_scC = (_slowC.get("checks", {}) or {}).get("cadence", {})
check("planted: two cuts in 30s still fails the tooth",
      not _scC.get("ok") and "2.0/30s off quota" in str(_scC), _scC)
_bareC = _evC([])
_bcC = (_bareC.get("checks", {}) or {}).get("cadence", {})
check("an uncounted video says NOT MEASURED instead of inventing a defect",
      _bcC.get("measured") is False and _bcC.get("ok")
      and "NOT MEASURED" in str(_bcC.get("detail", ""))
      and "cadence" not in (_bareC.get("failed") or []), _bcC)

# The same file judged for two lanes: the story line is a hook on the story
# lane and is still refused where a number is the promise.
_h_st = _evC(_fastC, "Stories")["checks"]["hook_30s"]
_h_fi = _evC(_fastC, "Finance")["checks"]["hook_30s"]
check("the gate hands the lane to the hook rule",
      _h_st.get("ok") is True and _h_fi.get("ok") is False,
      f"stories={_h_st} finance={_h_fi}")
_s_st = _evC(_fastC, "Stories").get("score") or 0
_s_fi = _evC(_fastC, "Finance").get("score") or 0
check("and the lane is worth the points it was costing",
      _s_st - _s_fi >= 10 and _s_st >= 70, f"{_s_st} vs {_s_fi}")
check("nothing about the money lane got looser",
      any(str(x).startswith("bar:") for x in
          _evC(_fastC, "Finance").get("failed") or [])
      or _s_fi >= 70, _evC(_fastC, "Finance").get("failed"))

print("FAILURES:", fails if fails else "none — gates mean what they say")
sys.exit(1 if fails else 0)
