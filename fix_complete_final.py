with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The issue is that the outer try block (starting around line 1983) doesn't have
# a matching except/finally before the for loop at line 2017.
# The structure should be:
# try: (outer file write try)
#   sidecar write
#   hook_choice write
#   Arabic Shorts validation loop
# except BaseException as e:
#   ...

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
                except BaseException as e:  # noqa: BLE001
                    print(f"DEBUG: file write error: {e}", file=sys.stderr)
                    raise
            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        _top3 = _top[:3]
        _shorts_scores = []
        for _c in _top3:'''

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
            for _c in _top3:
                _sw = 0
                _cl = _c
                # Arabic pattern interrupt (imperative/question/negation)
                if any(w in _cl for w in ("\u062a\u0648\u0642\u0641", "\u0627\u0646\u062a\u0638\u0631", "\u0644\u0627", "\u0645\u0627", "\u0633\u0631", "\u062e\u0637\u0627", "\u0627\u0644\u0647")):
                    _sw += 30
                # Arabic question/statement hooks
                if any(w in _cl for w in ("\u0643\u064a\u0641", "\u0644\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627", "\u0647\u0627\u0627", "\u0647\u0627", "\u0627\u0644\u0647", "\u0627\u0644\u0647\u0647\u0647")):
                    _sw += 25
                # Time-bound urgency (Arabic numerals + words)
                if any(w in _cl for w in ("\u064a\u0648\u0645", "\u0627\u0633\u0628\u0639\u0639", "\u0627\u0644\u0628\u0639\u0639", "\u0645\u0627\u0639\u0639", "\u0627\u0644\u062e\u0627\u0645", "\u0648\u0627\u062d\u062f", "\u0627\u0644\u0643\u0627\u0645", "\u0627\u0644\u0643\u0627\u0645\u0645", "\u0627\u0644\u0643\u0627\u0645\u0645", "14", "7", "30", "90")):
                    _sw += 20
                # Specificity (proof, exact, step, system, formula)
                if any(w in _cl for w in ("\u062f\u064a\u0644", "\u062b\u0627\u0628", "\u062e\u0637\u0637", "\u0646\u0638\u0627\u0645", "\u0645\u062e\u062f", "\u0645\u0633\u062a\u062d", "\u0645\u0642\u062f\u0633", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u0646\u0638\u0645", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u0646\u0638\u0645", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u062a\u0633\u0627\u064a", "14", "7", "30", "90")):
                    _sw += 20
                # Specificity (proof, exact, step, system, formula)
                if any(w in _cl for w in ("\u062f\u064a\u0644", "\u062b\u0627\u0628", "\u062e\u0637\u0637", "\u0646\u0638\u0627\u0645", "\u0645\u062e\u062f", "\u0645\u0633\u062a\u062d", "\u0645\u0642\u062f\u0633", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u0646\u0638\u0645", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u0646\u0638\u0645", "\u0645\u062a\u0633\u0627\u064a", "\u0645\u062a\u0633\u0627\u064a")):
                    _sw += 15
                # Scale promise
                if any(w in _cl for w in ("\u0645\u0644\u064a\u0648\u0646", "\u0627\u0644\u0641\u0644", "\u062a\u062e\u0645", "\u0645\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a", "\u0643\u0644\u064a")):
                    _sw += 10
                # Dialect markers (authenticity bonus)
                if any(w in _cl for w in ("\u0627\u0644\u062d\u0627\u0642\u064a", "\u0627\u0644\u0642\u0631\u062f\u064a", "\u0627\u0644\u062a\u0641\u0633", "\u0627\u0644\u0643\u0644\u0627", "\u0627\u0644\u0643\u0644\u0627", "\u0627\u0644\u0639\u0627\u0645\u064a\u0627", "\u0627\u0644\u0643\u0627\u0644", "\u0627\u0644\u0643\u0627\u0644", "\u0627\u0644\u0643\u0627\u0644", "\u0627\u0644\u0643\u0627\u0644")):
                    _sw += 5
                _shorts_scores.append(_sw)
            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise'''

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed completely')