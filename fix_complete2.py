with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the try/except structure completely
# The issue is that the main file write try/except ends with raise,
# then sidecar/hook_choice code is outside any try block

# Find and replace the entire problematic section
old = '''            try:
                with open(_path, "w", encoding="utf-8") as _f:
                    _f.write(f"# hooks v{_ver} AR ({niche}/{dialect}): {topic}\\n\\n")
                    _f.write(f"winner: #{1} "
                             f"(score {_scores[0] if _scores else 0})\\n\\n")
                    for _i, (_c, _s) in enumerate(zip(_top, _scores), 1):
                        _f.write(f"{_i}. [{_s}] {_c}\\n")
                print("DEBUG: main file written", file=sys.stderr)
                raise
            print("DEBUG: main file written", file=sys.stderr)

            # Write sidecar and hook_choice files
            _blob = "\\n".join(_top).encode("utf-8", "replace")
            _sidecar = _oH.path.join(
                "output", ".forge", f"hooks_v{_ver}_ar.sidecar.json")
            try:'''

new = '''            try:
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
            try:'''

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed main file write section completely')