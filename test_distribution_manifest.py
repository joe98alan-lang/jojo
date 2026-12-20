"""The shipped folder must contain every local runtime import and every test."""
import ast
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from sync_portable import ICON_FILES, SYNC_FILES, TESLA_FILES

fails = []


def check(name, condition, detail=""):
    print(("OK   " if condition else "FAIL ") + name + (f" {detail}" if detail else ""))
    if not condition:
        fails.append(name)


payload = {str(path).replace("\\", "/") for path in
           list(SYNC_FILES) + list(TESLA_FILES) + list(ICON_FILES)}
check("manifest has no duplicate entries", len(payload) ==
      len(SYNC_FILES) + len(TESLA_FILES) + len(ICON_FILES))
missing = sorted(path for path in payload if not (BASE / path).is_file())
check("every declared payload file exists", not missing, str(missing))

local_modules = {path.stem: path for path in BASE.glob("*.py")}
required = set()
for rel in sorted(payload):
    path = BASE / rel
    if path.suffix != ".py" or path.name.startswith("test_"):
        continue
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=rel)
    except (OSError, SyntaxError, UnicodeError) as exc:
        fails.append(f"parse {rel}: {exc}")
        continue
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module.split(".")[0]]
        for name in names:
            if name in local_modules:
                required.add(local_modules[name].relative_to(BASE).as_posix())
omitted = sorted(required - payload)
check("all statically imported local runtime modules ship", not omitted,
      str(omitted))

tests = {path.name for path in BASE.glob("test_*.py")}
omitted_tests = sorted(tests - payload)
check("every root test ships with the product", not omitted_tests,
      str(omitted_tests))

print(f"DISTRIBUTION MANIFEST: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
