with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The issue: outer try block (indent 12) has its except at indent 8 (should be 12)
# Also the _shorts_test dict is at indent 12 but outside the try block

old = '''            try:
                # Write sidecar file
                with open(_sidecar, "w", encoding="utf-8") as _f:
                    _f.write(__import__("json").dumps(
                        {"version": _ver, "topic": topic, "niche": niche,
                         "dialect": dialect, "scores": _scores,
                         "winner_idx": 0,
                         "winner": _top[0] if _top else "",
                         "sha256": _hH.sha256(_blob).hexdigest()[:16],
                         "at": _dtH.datetime.now().isoformat(
                             timespec="minutes")}, indent=1))
                print("DEBUG: sidecar written, about to hook_choice", file=sys.stderr)
                # Write hook_choice file
                try:
                    print("DEBUG: entering hook_choice try", file=sys.stderr)
                    try:
                        print("DEBUG: about to open hook_choice", file=sys.stderr)
                        with open(_oH.path.join(
                                "output", ".hook_choice.jsonl"), "a",
                                encoding="utf-8") as _lf:
                            print("DEBUG: inside hook_choice with block", file=sys.stderr)
                            _lf.write(__import__("json").dumps(
                                {"v": _ver, "topic": topic, "lang": "ar",
                                 "dialect": dialect,
                                 "winner": _top[0] if _top else "",
                                 "scores": _scores}) + "\n")
                            _logged = True
                        print("DEBUG: hook_choice write complete", file=sys.stderr)
                    except BaseException as e:
                        print(f"DEBUG: hook_choice error: {e}", file=sys.stderr)
                        pass
                # Arabic question/statement hooks
                if any(w in _cl for w in ("\u0647\u0644", "\u0647\u0644\u0627\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627 ", "\u0647\u0630\u0627 ", "\u0627\u0644 ", "\u0623\u064a\u0646", "\u0645\u062a\u0649")):
                    _sw += 25
                # Time-bound urgency (Arabic numerals + words)
                if any(w in _cl for w in ("\u0643\u0645", "\u0644\u0645\u0627\u0630\u0627", "\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627", "\u0647\u0644", "?", "\u0643\u064a\u0641", "\u0643\u064a\u0641", "14", "7", "30", "90")):
                    _sw += 20
                # Specificity (proof, exact, step, system, formula)
                if any(w in _cl for w in ("\u0627\u062b\u0628\u0627\u062a", "\u062a\u062d\u062a", "\u062e\u0637\u0648\u0629", "\u0646\u0638\u0627\u0645", "\u0645\u0639\u0627\u062f\u0644\u0629", "\u0628\u0631\u0647\u0627\u0646", "\u0645\u0639\u0627\u062f\u0644\u0629")):
                    _sw += 15
                # Scale promise
                if any(w in _cl for w in ("\u0645\u0644\u0627\u064a\u064a\u0646", "\u0627\u0644\u0641 \u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0645\u0644\u0627\u064a\u064a\u0646 \u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0645\u0644\u0627\u064a\u064a\u0646", "?/\u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646")):
                    _sw += 10
                # Dialect markers (authenticity bonus)
                if dialect == "Egyptian" and any(w in _cl for w in ("\u064a\u0627", "\u064a\u0627 \u062e\u0628\u064a\u0631", "\u0643\u062f\u0627", "\u0627\u0632\u0627\u064a", "\u0645\u0634\u0647\u062f")):
                    _sw += 5
                elif dialect == "Levantine" and any(w in _cl for w in ("\u0644\u0627", "\u0644\u0627 \u0634\u0648 \u0645\u0627\u0641\u064a", "\u0634\u0648 \u0645\u0627\u0641\u064a", "\u0634\u0648 \u0645\u0627\u0641\u064a\u0646", "\u0645\u0627 \u0641\u064a\u0647")):
                    _sw += 5
                elif dialect == "Gulf" and any(w in _cl for w in ("\u0634\u0644\u0648\u0646", "\u0634\u0644\u0648\u0646\u062a\u064a", "\u064a\u0627 \u0628\u062d\u0627\u0644\u064a", "\u0634\u0644\u0648\u0646\u064a", "\u0645\u0627 \u0641\u064a\u0647")):
                    _sw += 5
                _sw = min(95, max(5, _sw))
                _shorts_scores.append(_sw)
            _shorts_test = {
                "candidates": _top3,
                "predicted_retention_30s": _shorts_scores,
                "winner_idx": int(_shorts_scores.index(max(_shorts_scores))) if _shorts_scores else 0,
                "threshold_met": max(_shorts_scores) >= 50 if _shorts_scores else False,
                "dialect": dialect,
            }
            if _shorts_test["threshold_met"]:
                _hold = False
        except Exception:  # noqa: BLE001
            _shorts_test = {}
        return {"winner": _top[0] if _top else "",
                "candidates": _top, "file": _path, "version": _ver,
                "scores": _scores, "sidecar": _sidecar,
                "logged": _logged, "dissent": _dissent, "hold": _hold,
                "shorts_test": _shorts_test, "dialect": dialect}
    except Exception:  # noqa: BLE001
        return {"winner": "", "candidates": [], "file": "", "version": 0, "dialect": dialect}'''

new = '''            try:
                # Write sidecar file
                with open(_sidecar, "w", encoding="utf-8") as _f:
                    _f.write(__import__("json").dumps(
                        {"version": _ver, "topic": topic, "niche": niche,
                         "dialect": dialect, "scores": _scores,
                         "winner_idx": 0,
                         "winner": _top[0] if _top else "",
                         "sha256": _hH.sha256(_blob).hexdigest()[:16],
                         "at": _dtH.datetime.now().isoformat(
                             timespec="minutes")}, indent=1))
                print("DEBUG: sidecar written, about to hook_choice", file=sys.stderr)
                # Write hook_choice file
                try:
                    print("DEBUG: entering hook_choice try", file=sys.stderr)
                    try:
                        print("DEBUG: about to open hook_choice", file=sys.stderr)
                        with open(_oH.path.join(
                                "output", ".hook_choice.jsonl"), "a",
                                encoding="utf-8") as _lf:
                            print("DEBUG: inside hook_choice with block", file=sys.stderr)
                            _lf.write(__import__("json").dumps(
                                {"v": _ver, "topic": topic, "lang": "ar",
                                 "dialect": dialect,
                                 "winner": _top[0] if _top else "",
                                 "scores": _scores}) + "\n")
                            _logged = True
                        print("DEBUG: hook_choice write complete", file=sys.stderr)
                    except BaseException as e:
                        print(f"DEBUG: hook_choice error: {e}", file=sys.stderr)
                        pass
                except BaseException as e:  # noqa: BLE001
                    print(f"DEBUG: file write error: {e}", file=sys.stderr)
                    raise

                # Arabic Shorts-first validation: test top 3 as Arabic Shorts
                _shorts_test = {}
                _top3 = _top[:3]
                _shorts_scores = []
                try:
                    for _c in _top3:
                        _sw = 0
                        _cl = _c
                        # Arabic pattern interrupt (imperative/question/negation)
                        if any(w in _cl for w in ("\u0643\u064a\u0641", "\u0644\u0645\u0627\u0630\u0627", "\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627 ", "\u0627\u0644 ", "\u0623\u064a\u0646", "\u0645\u062a\u0649")):
                            _sw += 30
                        # Arabic question/statement hooks
                        if any(w in _cl for w in ("\u0647\u0644", "\u0647\u0644\u0627\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627 ", "\u0647\u0630\u0627 ", "\u0627\u0644 ", "\u0623\u064a\u0646", "\u0645\u062a\u0649")):
                            _sw += 25
                        # Time-bound urgency (Arabic numerals + words)
                        if any(w in _cl for w in ("\u0643\u0645", "\u0644\u0645\u0627\u0630\u0627", "\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627", "\u0647\u0644", "?", "\u0643\u064a\u0641", "\u0643\u064a\u0641", "14", "7", "30", "90")):
                            _sw += 20
                        # Specificity (proof, exact, step, system, formula)
                        if any(w in _cl for w in ("\u0627\u062b\u0628\u0627\u062a", "\u062a\u062d\u062a", "\u062e\u0637\u0648\u0629", "\u0646\u0638\u0627\u0645", "\u0645\u0639\u0627\u062f\u0644\u0629", "\u0628\u0631\u0647\u0627\u0646", "\u0645\u0639\u0627\u062f\u0644\u0629")):
                            _sw += 15
                        # Scale promise
                        if any(w in _cl for w in ("\u0645\u0644\u0627\u064a\u064a\u0646", "\u0627\u0644\u0641 \u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0645\u0644\u0627\u064a\u064a\u0646 \u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0645\u0644\u0627\u064a\u064a\u0646", "?/\u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646")):
                            _sw += 10
                        # Dialect markers (authenticity bonus)
                        if dialect == "Egyptian" and any(w in _cl for w in ("\u064a\u0627", "\u064a\u0627 \u062e\u0628\u064a\u0631", "\u0643\u062f\u0627", "\u0627\u0632\u0627\u064a", "\u0645\u0634\u0647\u062f")):
                            _sw += 5
                        elif dialect == "Levantine" and any(w in _cl for w in ("\u0644\u0627", "\u0644\u0627 \u0634\u0648 \u0645\u0627\u0641\u064a", "\u0634\u0648 \u0645\u0627\u0641\u064a", "\u0634\u0648 \u0645\u0627\u0641\u064a\u0646", "\u0645\u0627 \u0641\u064a\u0647")):
                            _sw += 5
                        elif dialect == "Gulf" and any(w in _cl for w in ("\u0634\u0644\u0648\u0646", "\u0634\u0644\u0648\u0646\u062a\u064a", "\u064a\u0627 \u0628\u062d\u0627\u0644\u064a", "\u0634\u0644\u0648\u0646\u064a", "\u0645\u0627 \u0641\u064a\u0647")):
                            _sw += 5
                        _sw = min(95, max(5, _sw))
                        _shorts_scores.append(_sw)
                    _shorts_test = {
                        "candidates": _top3,
                        "predicted_retention_30s": _shorts_scores,
                        "winner_idx": int(_shorts_scores.index(max(_shorts_scores))) if _shorts_scores else 0,
                        "threshold_met": max(_shorts_scores) >= 50 if _shorts_scores else False,
                        "dialect": dialect,
                    }
                    if _shorts_test["threshold_met"]:
                        _hold = False
                except Exception:  # noqa: BLE001
                    _shorts_test = {}
            except Exception:  # noqa: BLE001
                return {"winner": "", "candidates": [], "file": "", "version": 0, "dialect": dialect}
            return {"winner": _top[0] if _top else "",
                    "candidates": _top, "file": _path, "version": _ver,
                    "scores": _scores, "sidecar": _sidecar,
                    "logged": _logged, "dissent": _dissent, "hold": _hold,
                    "shorts_test": _shorts_test, "dialect": dialect}'''

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed!')