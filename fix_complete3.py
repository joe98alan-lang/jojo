with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The issue is the try/except structure is completely broken
# Let me do a surgical replacement of the entire problematic section

# Find the start of the problematic section
marker = '            try:\n                with open(_path, "w", encoding="utf-8") as _f:'
idx = content.find(marker)
if idx == -1:
    print("Marker not found")
    exit(1)

# Find the end of the problematic section - the Arabic Shorts validation section
end_marker = '        # Arabic Shorts-first validation: test top 3 as Arabic Shorts'
end_idx = content.find(end_marker)
if end_idx == -1:
    print("End marker not found")
    exit(1)

# Extract the problematic section
problematic = content[idx:end_idx]

print(f"Problematic section length: {len(problematic)}")
print("First 500 chars:")
print(problematic[:500])
print("---")
print("Last 500 chars:")
print(problematic[-500:])

# Now let's write a completely new version of this section
new_section = '''            try:
                with open(_path, "w", encoding="utf-8") as _f:
                    _f.write(f"# hooks v{_ver} AR ({niche}/{dialect}): {topic}\\n\\n")
                    _f.write(f"winner: #{1} "
                             f"(score {_scores[0] if _scores else 0})\\n\\n")
                    for _i, (_c, _s) in enumerate(zip(_top, _scores), 1):
                        _f.write(f"{_i}. [{_s}] {_c}\\n")
                print("DEBUG: main file written", file=sys.stderr)
            except Exception as e:
                print(f"DEBUG: main file write error: {e}", file=sys.stderr)
                raise

            # Write sidecar and hook_choice files within a single outer try block
            _blob = "\\n".join(_top).encode("utf-8", "replace")
            _sidecar = _oH.path.join(
                "output", ".forge", f"hooks_v{_ver}_ar.sidecar.json")
            try:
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
                                 "scores": _scores}) + "\\n")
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
                raise'''

# Replace the problematic section
content = content[:idx] + new_section + content[end_idx:]

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed completely')