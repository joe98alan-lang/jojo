"""Compile every shipped Python module; any syntax error is a failing test."""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from sync_portable import ICON_FILES, SYNC_FILES, TESLA_FILES

paths = sorted({BASE / str(path) for path in
                list(SYNC_FILES) + list(TESLA_FILES) + list(ICON_FILES)
                if str(path).lower().endswith(".py")})
failures = []
for path in paths:
    try:
        source = path.read_text(encoding="utf-8-sig")
        compile(source, str(path), "exec")
    except (OSError, SyntaxError, UnicodeError) as exc:
        failures.append((path.name, str(exc)))

for name, error in failures:
    print(f"FAIL {name}: {error}")
print(f"COMPILE: {len(paths) - len(failures)}/{len(paths)} shipped Python files OK")
sys.exit(1 if failures or not paths else 0)
