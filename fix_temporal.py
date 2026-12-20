with open('quality_gate.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add temporal relevance check after the promise check (around line 797-799)
# Find the spot right before "# Kids heuristic:"
old_kids = '''    except Exception as e:  # noqa: BLE001
        checks["promise"] = {"ok": False, "detail": str(e)[:120]}
    # Kids heuristic: animation/cat/kid signals trigger human-review'''

new_kids = '''    except Exception as e:  # noqa: BLE001
        checks["promise"] = {"ok": False, "detail": str(e)[:120]}
    # Temporal relevance gate: reject stale years (e.g., "2024" in 2026).
    # Viewers trust drops when content feels recycled/outdated.
    try:
        import re as _reTR
        import datetime as _dtTR
        _current_year = _dtTR.date.today().year
        _stale_threshold = _current_year - 1  # anything <= last year is stale
        _all_text = " ".join(str(t or "") for t in (texts or []) + [final_title or ""])
        _years = _reTR.findall(r"\\b(20\\d{2})\\b", _all_text)
        _stale = [int(y) for y in _years if int(y) <= _stale_threshold]
        if _stale:
            _worst = min(_stale)
            checks["temporal_relevance"] = {
                "ok": False,
                "detail": f"stale year {_worst} (current {_current_year}) -- update or park"}
            teeth = teeth + ["temporal_relevance"]
        else:
            checks["temporal_relevance"] = {"ok": True, "detail": "years current"}
    except Exception as e:  # noqa: BLE001
        checks["temporal_relevance"] = {"ok": False, "detail": str(e)[:120]}
        teeth = teeth + ["temporal_relevance"]
    # Kids heuristic: animation/cat/kid signals trigger human-review'''

content = content.replace(old_kids, new_kids)

with open('quality_gate.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added temporal relevance gate')