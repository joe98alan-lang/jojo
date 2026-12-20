with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Current structure problem:
# Line 1986 (idx 1985): try: (outer, indent 12)
# Line 1999 (idx 1998): try: (inner sidecar, indent 16)
# Line 2001 (idx 2000): try: (inner hook_choice, indent 20)
# Line 2014 (idx 2013): except BaseException as e: (closes hook_choice, indent 20)
# Line 2017-2037 (idx 2016-2036): Arabic Shorts loop at indent 16 (INSIDE sidecar try)
# Line 2038-2044 (idx 2037-2043): _shorts_test = {} at indent 12 (OUTSIDE outer try!)
# Line 2047 (idx 2046): except Exception: at indent 8 (OUTER TRY'S EXCEPT - WRONG INDENT!)
# Line 2049 (idx 2048): return at indent 8
# Line 2054 (idx 2053): except Exception: at indent 4 (function-level)

# Fix: 
# 1. Close the inner sidecar try block BEFORE the Arabic Shorts loop
# 2. Move Arabic Shorts loop inside outer try (indent 16)
# 3. Move _shorts_test inside outer try (indent 16)
# 4. Add except for outer try at indent 12

# Let me rebuild the section from line 1986 to 2055

# First, let's find the exact indices
outer_try_idx = 1985  # line 1986
sidecar_try_idx = 1998  # line 1999
hook_choice_try_idx = 2000  # line 2001
hook_choice_except_idx = 2013  # line 2014
arabic_loop_start = 2016  # line 2017
arabic_loop_end = 2036  # line 2037
shorts_test_start = 2037  # line 2038
shorts_test_end = 2043  # line 2044
hold_if_start = 2044  # line 2045
hold_if_end = 2045  # line 2046
outer_except_idx = 2046  # line 2047
return_idx = 2048  # line 2049
func_except_idx = 2053  # line 2054

# The structure should be:
# try: (outer, indent 12, line 1986)
#     try: (sidecar, indent 16, line 1999)
#         # sidecar write
#         try: (hook_choice, indent 20, line 2001)
#             # hook_choice write
#         except BaseException: (indent 20, line 2014)
#             ...
#     except BaseException: (indent 16)  <- MISSING! Need to add this
#         ...
#     
#     # Arabic Shorts validation (inside outer try, indent 16)
#     _shorts_test = {}
#     _top3 = _top[:3]
#     _shorts_scores = []
#     try: (indent 16)
#         for _c in _top3: (indent 20)
#             ...
#     except Exception: (indent 16)
#         _shorts_test = {}
#     if _shorts_test["threshold_met"]:
#         _hold = False
# except Exception: (indent 12 - SAME AS OUTER TRY)
#     return {"winner": "", ...}
# return {"winner": _top[0]..., "shorts_test": _shorts_test, ...}

# Let me create the new lines
new_section = [
    '            try:\n',  # outer try at indent 12
    '                # Write sidecar file\n',
    '                with open(_sidecar, "w", encoding="utf-8") as _f:\n',
    '                    _f.write(__import__("json").dumps(\n',
    '                        {"version": _ver, "topic": topic, "niche": niche,\n',
    '                         "dialect": dialect, "scores": _scores,\n',
    '                         "winner_idx": 0,\n',
    '                         "winner": _top[0] if _top else "",\n',
    '                         "sha256": _hH.sha256(_blob).hexdigest()[:16],\n',
    '                         "at": _dtH.datetime.now().isoformat(\n',
    '                             timespec="minutes")}, indent=1))\n',
    '                print("DEBUG: sidecar written, about to hook_choice", file=sys.stderr)\n',
    '                # Write hook_choice file\n',
    '                try:\n',
    '                    print("DEBUG: entering hook_choice try", file=sys.stderr)\n',
    '                    try:\n',
    '                        print("DEBUG: about to open hook_choice", file=sys.stderr)\n',
    '                        with open(_oH.path.join(\n',
    '                                "output", ".hook_choice.jsonl"), "a",\n',
    '                                encoding="utf-8") as _lf:\n',
    '                            print("DEBUG: inside hook_choice with block", file=sys.stderr)\n',
    '                            _lf.write(__import__("json").dumps(\n',
    '                                {"v": _ver, "topic": topic, "lang": "ar",\n',
    '                                 "dialect": dialect,\n',
    '                                 "winner": _top[0] if _top else "",\n',
    '                                 "scores": _scores}) + "\\n")\n',
    '                            _logged = True\n',
    '                        print("DEBUG: hook_choice write complete", file=sys.stderr)\n',
    '                    except BaseException as e:\n',
    '                        print(f"DEBUG: hook_choice error: {e}", file=sys.stderr)\n',
    '                        pass\n',
    '                except BaseException as e:  # noqa: BLE001\n',
    '                    print(f"DEBUG: file write error: {e}", file=sys.stderr)\n',
    '                    raise\n',
    '\n',
    '                # Arabic Shorts-first validation: test top 3 as Arabic Shorts\n',
    '                _shorts_test = {}\n',
    '                _top3 = _top[:3]\n',
    '                _shorts_scores = []\n',
    '                try:\n',
    '                    for _c in _top3:\n',
    '                        _sw = 0\n',
    '                        _cl = _c\n',
    '                        # Arabic pattern interrupt (imperative/question/negation)\n',
    '                        if any(w in _cl for w in ("\u0643\u064a\u0641", "\u0644\u0645\u0627\u0630\u0627", "\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627 ", "\u0627\u0644 ", "\u0623\u064a\u0646", "\u0645\u062a\u0649")):\n',
    '                            _sw += 30\n',
    '                        # Arabic question/statement hooks\n',
    '                        if any(w in _cl for w in ("\u0647\u0644", "\u0647\u0644\u0627\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627 ", "\u0647\u0630\u0627 ", "\u0627\u0644 ", "\u0623\u064a\u0646", "\u0645\u062a\u0649")):\n',
    '                            _sw += 25\n',
    '                        # Time-bound urgency (Arabic numerals + words)\n',
    '                        if any(w in _cl for w in ("\u0643\u0645", "\u0644\u0645\u0627\u0630\u0627", "\u0645\u0627\u0630\u0627", "\u0647\u0630\u0627", "\u0647\u0644", "?", "\u0643\u064a\u0641", "\u0643\u064a\u0641", "14", "7", "30", "90")):\n',
    '                            _sw += 20\n',
    '                        # Specificity (proof, exact, step, system, formula)\n',
    '                        if any(w in _cl for w in ("\u0627\u062b\u0628\u0627\u062a", "\u062a\u062d\u062a", "\u062e\u0637\u0648\u0629", "\u0646\u0638\u0627\u0645", "\u0645\u0639\u0627\u062f\u0644\u0629", "\u0628\u0631\u0647\u0627\u0646", "\u0645\u0639\u0627\u062f\u0644\u0629")):\n',
    '                            _sw += 15\n',
    '                        # Scale promise\n',
    '                        if any(w in _cl for w in ("\u0645\u0644\u0627\u064a\u064a\u0646", "\u0627\u0644\u0641 \u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0645\u0644\u0627\u064a\u064a\u0646 \u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0645\u0644\u0627\u064a\u064a\u0646", "?/\u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646", "\u0627\u0644\u0645\u0644\u0627\u064a\u064a\u0646")):\n',
    '                            _sw += 10\n',
    '                        # Dialect markers (authenticity bonus)\n',
    '                        if dialect == "Egyptian" and any(w in _cl for w in ("\u064a\u0627", "\u064a\u0627 \u062e\u0628\u064a\u0631", "\u0643\u062f\u0627", "\u0627\u0632\u0627\u064a", "\u0645\u0634\u0647\u062f")):\n',
    '                            _sw += 5\n',
    '                        elif dialect == "Levantine" and any(w in _cl for w in ("\u0644\u0627", "\u0644\u0627 \u0634\u0648 \u0645\u0627\u0641\u064a", "\u0634\u0648 \u0645\u0627\u0641\u064a", "\u0634\u0648 \u0645\u0627\u0641\u064a\u0646", "\u0645\u0627 \u0641\u064a\u0647")):\n',
    '                            _sw += 5\n',
    '                        elif dialect == "Gulf" and any(w in _cl for w in ("\u0634\u0644\u0648\u0646", "\u0634\u0644\u0648\u0646\u062a\u064a", "\u064a\u0627 \u0628\u062d\u0627\u0644\u064a", "\u0634\u0644\u0648\u0646\u064a", "\u0645\u0627 \u0641\u064a\u0647")):\n',
    '                            _sw += 5\n',
    '                        _sw = min(95, max(5, _sw))\n',
    '                        _shorts_scores.append(_sw)\n',
    '                    _shorts_test = {\n',
    '                        "candidates": _top3,\n',
    '                        "predicted_retention_30s": _shorts_scores,\n',
    '                        "winner_idx": int(_shorts_scores.index(max(_shorts_scores))) if _shorts_scores else 0,\n',
    '                        "threshold_met": max(_shorts_scores) >= 50 if _shorts_scores else False,\n',
    '                        "dialect": dialect,\n',
    '                    }\n',
    '                    if _shorts_test["threshold_met"]:\n',
    '                        _hold = False\n',
    '                except Exception:  # noqa: BLE001\n',
    '                    _shorts_test = {}\n',
    '            except Exception:  # noqa: BLE001\n',
    '                return {"winner": "", "candidates": [], "file": "", "version": 0, "dialect": dialect}\n',
    '            return {"winner": _top[0] if _top else "",\n',
    '                    "candidates": _top, "file": _path, "version": _ver,\n',
    '                    "scores": _scores, "sidecar": _sidecar,\n',
    '                    "logged": _logged, "dissent": _dissent, "hold": _hold,\n',
    '                    "shorts_test": _shorts_test, "dialect": dialect}\n',
]

# Replace lines 1986-2055 (indices 1985-2054)
new_lines = lines[:1985] + new_section + lines[2055:]

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed!')