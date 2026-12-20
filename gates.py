"""Hard Gates — BUILD → TEST:file → EVIDENCE:metric, with OVERRIDE as the
human's escape hatch (never a fourth thing a ship has to satisfy).

BUILD/TEST/EVIDENCE green ships with no override. A red gate ships only on a
fresh named override that covers exactly the gates it excuses.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent
GATE_LOG = BASE_DIR / "output" / ".gate_log.jsonl"
OVERRIDE_FILE = BASE_DIR / "output" / ".forge" / "override.json"

# The ship gate runs a check that can finish inside its own budget and
# touches no vendor. test_video.py is an integration render: it needs
# network, downloads B-roll and assembles a real video, so it never landed
# in the 120 s the gate allowed and TEST was red by construction.
CORE_GATES = ("BUILD", "TEST", "EVIDENCE")
SHIP_TEST_FILE = "test_ship_metadata.py"
TEST_BUDGET_SEC = 300
EVIDENCE_CALIBRATION_VERSION = 1
P2_CALIBRATION_VERSION = 1
P2_TEETH = ("cadence", "graphics", "commodity")
# An override is a decision, not a licence: after this long it is history
# and the human has to say it again.
OVERRIDE_MAX_AGE_H = 72.0


class CalibrationError(ValueError):
    """A present calibration file is damaged or unsupported."""


def _read_calibration(path, version, metric=None):
    path = Path(path)
    if not path.exists():
        return None
    try:
        cal = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise CalibrationError(f"unreadable: {str(exc)[:160]}") from None
    if not isinstance(cal, dict):
        raise CalibrationError("calibration is not an object")
    if type(cal.get("v")) is not int or cal["v"] != version:
        raise CalibrationError("unsupported calibration version")
    if type(cal.get("calibrated")) is not bool:
        raise CalibrationError("calibration is incomplete")
    if metric is not None and cal.get("metric") != metric:
        raise CalibrationError("calibration is for another metric")
    return cal


def read_evidence_calibration(path=None, metric="render_success_rate"):
    path = path or (BASE_DIR / "output" / ".forge" /
                    "evidence_calibration.json")
    return _read_calibration(path, EVIDENCE_CALIBRATION_VERSION, metric)


def write_evidence_calibration(path, metric="render_success_rate",
                               calibrated=True, threshold=0.99) -> bool:
    import math
    if not str(metric or "").strip() or type(calibrated) is not bool:
        return False
    payload = {"metric": metric, "calibrated": calibrated}
    if calibrated:
        try:
            threshold = float(threshold)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
            return False
        payload["threshold"] = threshold
    from safe_state import write_versioned_json
    return write_versioned_json(str(path), payload,
                                EVIDENCE_CALIBRATION_VERSION)


def read_p2_calibration(path=None):
    path = path or (BASE_DIR / "output" / ".forge" / "p2_calibration.json")
    cal = _read_calibration(path, P2_CALIBRATION_VERSION)
    if cal is None or cal.get("calibrated") is False:
        return cal
    teeth = cal.get("teeth")
    if not isinstance(teeth, list) or not all(isinstance(t, str) for t in teeth) \
            or set(teeth) != set(P2_TEETH) or len(teeth) != len(P2_TEETH):
        raise CalibrationError("P2 calibration must name all three teeth")
    evidence = cal.get("evidence")
    if not isinstance(evidence, dict):
        raise CalibrationError("P2 calibration has no evidence record")
    rows = evidence.get("rows")
    if type(rows) is not int or rows < 1:
        raise CalibrationError("P2 calibration evidence needs joined rows")
    source = evidence.get("source")
    if not isinstance(source, str) or not source.strip():
        raise CalibrationError("P2 calibration evidence needs a source")
    return cal


def write_p2_calibration(path, teeth=P2_TEETH, evidence=None) -> bool:
    if not isinstance(teeth, (list, tuple)) \
            or not all(isinstance(t, str) for t in teeth) \
            or set(teeth) != set(P2_TEETH) or len(teeth) != len(P2_TEETH):
        return False
    evidence = evidence if isinstance(evidence, dict) else {}
    rows = evidence.get("rows")
    source = evidence.get("source")
    if type(rows) is not int or rows < 1 \
            or not isinstance(source, str) or not source.strip():
        return False
    payload = {"calibrated": True, "teeth": list(P2_TEETH),
               "evidence": dict(evidence)}
    from safe_state import write_versioned_json
    return write_versioned_json(str(path), payload, P2_CALIBRATION_VERSION)


GATES = [
    ("BUILD", "Code compiles, syntax clean, no stale processes"),
    ("TEST", "Ship-path test passes under the house law: python <file>"),
    ("EVIDENCE", "Versioned calibration plus its newest evidence row meets the threshold"),
    ("OVERRIDE", "Named human + what they lose if wrong (file: .forge/override.json)"),
]

def gate_build() -> dict:
    """BUILD gate: syntax check + no stale workers."""
    issues = []
    try:
        import subprocess as sp
        # Syntax check on all .py files
        r = sp.run(["python", "-m", "py_compile"] + [
            str(p) for p in BASE_DIR.glob("*.py")
        ], capture_output=True, timeout=30)
        if r.returncode != 0:
            issues.append(f"Syntax errors: {r.stderr.decode()[:200]}")
    except Exception as e:
        issues.append(f"Build check failed: {e}")
    return {"gate": "BUILD", "ok": not issues, "issues": issues}

def gate_test(test_file: str = SHIP_TEST_FILE,
              budget: int = TEST_BUDGET_SEC) -> dict:
    """TEST gate: one file, house law (python <file>): exit 0 green,
    exit 1 red, exit 3 SKIP-live counts as pass.

    Not pytest: these files are scripts with module-level asserts, so
    pytest collects no test functions and answers 5 = "no tests ran", which
    reads as red. The budget is the file's own, not 120 s of hope."""
    issues = []
    tp = BASE_DIR / test_file
    if not tp.exists():
        issues.append(f"Test file missing: {test_file}")
        return {"gate": "TEST", "ok": False, "issues": issues}
    try:
        import subprocess as sp
        r = sp.run([sys.executable, str(tp)],
                   capture_output=True, timeout=budget,
                   env=dict(os.environ, JOJO_TEST="1",
                            PYTHONIOENCODING="utf-8"))
        if r.returncode not in (0, 3):
            _out = ((r.stdout or b"") + (r.stderr or b"")).decode(
                "utf-8", "replace")
            _tail = [ln for ln in _out.splitlines() if ln.strip()][-3:]
            issues.append(f"Test failed (exit {r.returncode}): "
                          f"{' | '.join(_tail)}"[:300])
    except Exception as e:
        issues.append(f"Test run failed: {e}")
    return {"gate": "TEST", "ok": not issues, "issues": issues,
            "file": test_file}

def gate_evidence(metric: str = "render_success_rate", threshold: float = 0.99) -> dict:
    """EVIDENCE gate: valid calibration plus the newest evidence decides.

    Missing or explicitly uncalibrated state is telemetry only. Damaged
    calibration, malformed newest evidence, or a newest row without this
    metric fails closed; an older passing row is never a fallback."""
    issues = []
    try:
        cal = read_evidence_calibration(metric=metric)
    except CalibrationError as exc:
        return {"gate": "EVIDENCE", "ok": False,
                "issues": [f"Evidence calibration unreadable: {exc}"],
                "metric": metric, "calibrated": False}
    if cal is None or cal.get("calibrated") is False:
        return {"gate": "EVIDENCE", "ok": True,
                "issues": ["uncalibrated - telemetry only"],
                "metric": metric, "calibrated": False}
    try:
        threshold = float(cal["threshold"])
        import math as _math_evidence
        if not _math_evidence.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be a finite number between 0 and 1")
    except Exception as exc:
        return {"gate": "EVIDENCE", "ok": False,
                "issues": [f"Evidence calibration incomplete: {str(exc)[:160]}"],
                "metric": metric, "calibrated": True}

    candidates = [
        BASE_DIR / "output" / ".eval.jsonl",
        BASE_DIR / "output" / ".metrics.json",
        BASE_DIR / "output" / "eval.jsonl",
    ]
    existing = [path for path in candidates if path.exists()]
    if not existing:
        return {"gate": "EVIDENCE", "ok": False,
                "issues": [f"No evidence file found for metric '{metric}'"],
                "metric": metric, "calibrated": True}
    try:
        newest = max(existing, key=lambda path: path.stat().st_mtime_ns)
        raw = newest.read_text(encoding="utf-8").strip()
        if newest.suffix == ".json":
            row = json.loads(raw)
        else:
            lines = raw.splitlines()
            if not lines:
                raise ValueError("newest evidence file is empty")
            row = json.loads(lines[-1])
        if not isinstance(row, dict) or row.get(metric) is None:
            raise ValueError("newest evidence row has no matching metric")
        val = row[metric]
    except Exception as exc:
        return {"gate": "EVIDENCE", "ok": False,
                "issues": [f"Newest evidence unreadable: {str(exc)[:160]}"],
                "metric": metric, "calibrated": True,
                "evidence_file": newest.name}
    try:
        import math as _math_evidence
        v = float(val)
        if not _math_evidence.isfinite(v):
            raise ValueError("metric must be finite")
        if v < threshold:
            issues.append(f"Metric {metric}={v:.3f} below threshold {threshold}")
    except Exception:
        issues.append(f"Metric {metric} value '{val}' not a finite number")
    return {"gate": "EVIDENCE", "ok": not issues, "issues": issues,
            "metric": metric, "value": val, "threshold": threshold,
            "calibrated": True, "evidence_file": newest.name}

def gate_override() -> dict:
    """OVERRIDE gate: the human's named escape hatch, read off disk.

    Not a fourth thing a ship has to satisfy — all_gates() only asks for it
    when a core gate is red, and then only for the gates it names. A stamp
    older than OVERRIDE_MAX_AGE_H is history, not consent."""
    issues = []
    if not OVERRIDE_FILE.exists():
        issues.append("No override file (.forge/override.json)")
        return {"gate": "OVERRIDE", "ok": False, "issues": issues,
                "covers": []}
    try:
        d = json.loads(OVERRIDE_FILE.read_text(encoding="utf-8"))
        who = d.get("who", "").strip()
        pain = d.get("pain", "").strip()
        gate = d.get("gate", "").strip()
        if not who:
            issues.append("Override missing 'who' (named human)")
        if not pain:
            issues.append("Override missing 'pain' (what they lose if wrong)")
        if not gate:
            issues.append("Override missing 'gate' (which gate is overridden)")
        try:
            _age_h = (datetime.now().timestamp()
                      - OVERRIDE_FILE.stat().st_mtime) / 3600
        except Exception:  # noqa: BLE001
            _age_h = 0.0
        if _age_h > OVERRIDE_MAX_AGE_H:
            issues.append(f"Override stamp is {_age_h:.0f}h old, past the "
                          f"{OVERRIDE_MAX_AGE_H:.0f}h consent window "
                          f"(who has to say it again)")
        _covers = [g.strip().upper() for g in
                   str(gate or "").replace("+", ",").split(",")
                   if g.strip()]
        if issues:
            return {"gate": "OVERRIDE", "ok": False, "issues": issues,
                    "covers": _covers}
        return {"gate": "OVERRIDE", "ok": True, "who": who, "pain": pain,
                "gate_name": gate, "covers": _covers,
                "age_h": round(_age_h, 1)}
    except Exception as e:
        issues.append(f"Override parse failed: {e}")
        return {"gate": "OVERRIDE", "ok": False, "issues": issues,
                "covers": []}

def all_gates(test_file: str = SHIP_TEST_FILE,
              metric: str = "render_success_rate",
              threshold: float = 0.99) -> dict:
    """BUILD + TEST + EVIDENCE decide. A red core gate ships only under a
    fresh override that names it. Returns {all_ok, results, core_ok,
    red, covered_by}."""
    results = [
        gate_build(),
        gate_test(test_file),
        gate_evidence(metric, threshold),
        gate_override(),
    ]
    _red = [r["gate"] for r in results
            if r["gate"] in CORE_GATES and not r["ok"]]
    _ovr = next(r for r in results if r["gate"] == "OVERRIDE")
    _covered_by = ""
    if _red:
        _covers = [str(c).upper() for c in (_ovr.get("covers") or [])]
        if not _ovr["ok"]:
            _covered_by = ""
            _ovr.setdefault("issues", []).append(
                f"would need cover for {','.join(_red)}")
        elif "ALL" not in _covers and not set(_red) <= set(_covers):
            _covered_by = ""
            _ovr.setdefault("issues", []).append(
                f"names {','.join(_covers) or 'nothing'}, not the red "
                f"gates {','.join(_red)}")
        else:
            _covered_by = f"{_ovr.get('who', '?')} ({_ovr.get('age_h', '?')}h)"
    all_ok = (not _red) or bool(_covered_by)
    _log(results, all_ok)
    return {"all_ok": all_ok, "core_ok": not _red, "red": _red,
            "covered_by": _covered_by, "results": results}

def _log(results: list, all_ok: bool) -> None:
    """Append gate run to log."""
    try:
        GATE_LOG.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "all_ok": all_ok,
            "gates": [{"gate": r["gate"], "ok": r["ok"], "issues": r.get("issues", [])}
                      for r in results],
        }
        with GATE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass

def demand_override(gate: str, who: str, pain: str) -> None:
    """Create override file for a specific gate. Caller must be the human."""
    OVERRIDE_FILE.parent.mkdir(parents=True, exist_ok=True)
    OVERRIDE_FILE.write_text(json.dumps({
        "gate": gate,
        "who": who,
        "pain": pain,
        "time": datetime.now().isoformat(timespec="minutes"),
    }, indent=1), encoding="utf-8")

def clear_override() -> None:
    """Clear override after ship."""
    try:
        OVERRIDE_FILE.unlink()
    except Exception:
        pass

def gate_summary(results: Optional[list] = None) -> str:
    """Human-readable gate status. Pass the results you already have:
    calling all_gates() to render a summary runs the whole spine a second
    time (the ship path printed it twice, so every ship paid the test file
    twice)."""
    try:
        if results is None:
            results = all_gates()["results"]
        lines = []
        for r in results:
            status = "PASS" if r["ok"] else "FAIL"
            issues = f" — {r['issues']}" if r.get("issues") else ""
            lines.append(f"  {status} {r['gate']}{issues}")
        return "\n".join(lines)
    except Exception as e:
        return f"Gate summary failed: {e}"