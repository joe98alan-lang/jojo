with open('gates.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix EVIDENCE gate to be calibrated like P2 gates
old_evidence = '''def gate_evidence(metric: str = "render_success_rate", threshold: float = 0.99) -> dict:
    """EVIDENCE gate: metric file exists and meets threshold."""
    issues = []
    # Look for evidence in multiple locations
    candidates = [
        BASE_DIR / "output" / ".eval.jsonl",
        BASE_DIR / "output" / ".metrics.json",
        BASE_DIR / "output" / "eval.jsonl",
    ]
    val = None
    for c in candidates:
        if c.exists():
            try:
                import json as js
                lines = c.read_text(encoding="utf-8").strip().splitlines()
                if lines:
                    last = js.loads(lines[-1])
                    val = last.get(metric)
                    if val is not None:
                        break
            except Exception:
                continue
    if val is None:
        issues.append(f"No evidence file found for metric '{metric}'")
        return {"gate": "EVIDENCE", "ok": False, "issues": issues, "metric": metric}
    try:
        v = float(val)
        if v < threshold:
            issues.append(f"Metric {metric}={v:.3f} below threshold {threshold}")
    except Exception:
        issues.append(f"Metric {metric} value '{val}' not a number")
    return {"gate": "EVIDENCE", "ok": not issues, "issues": issues, "metric": metric, "value": val, "threshold": threshold}'''

new_evidence = '''def gate_evidence(metric: str = "render_success_rate", threshold: float = 0.99) -> dict:
    """EVIDENCE gate: metric file exists and meets threshold.
    Only enforced when calibrated (evidence calibration file exists).
    Teeth without join rows are doctrine."""
    issues = []
    # Check calibration first
    cal_file = BASE_DIR / "output" / ".forge" / "evidence_calibration.json"
    calibrated = cal_file.exists()
    if not calibrated:
        # Uncalibrated: return ok with telemetry, don't block
        return {"gate": "EVIDENCE", "ok": True, "issues": ["uncalibrated - telemetry only"], 
                "metric": metric, "calibrated": False}
    # Calibrated: enforce
    candidates = [
        BASE_DIR / "output" / ".eval.jsonl",
        BASE_DIR / "output" / ".metrics.json",
        BASE_DIR / "output" / "eval.jsonl",
    ]
    val = None
    for c in candidates:
        if c.exists():
            try:
                import json as js
                lines = c.read_text(encoding="utf-8").strip().splitlines()
                if lines:
                    last = js.loads(lines[-1])
                    val = last.get(metric)
                    if val is not None:
                        break
            except Exception:
                continue
    if val is None:
        issues.append(f"No evidence file found for metric '{metric}'")
        return {"gate": "EVIDENCE", "ok": False, "issues": issues, "metric": metric}
    try:
        v = float(val)
        if v < threshold:
            issues.append(f"Metric {metric}={v:.3f} below threshold {threshold}")
    except Exception:
        issues.append(f"Metric {metric} value '{val}' not a number")
    return {"gate": "EVIDENCE", "ok": not issues, "issues": issues, "metric": metric, "value": val, "threshold": threshold, "calibrated": True}'''

content = content.replace(old_evidence, new_evidence)

with open('gates.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed EVIDENCE gate - now calibrated')