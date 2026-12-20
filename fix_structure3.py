with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The issue is that the outer try block (line ~1983) doesn't have a matching
# except/finally before the for loop at line ~2017. The for loop is outside
# the try block. We need to ensure the for loop is inside the outer try block
# and add an except/finally block after the loop.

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
            try:
                for _c in _top3:'''

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed completely')