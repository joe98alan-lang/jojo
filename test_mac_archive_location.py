"""Mac guard: finished videos must land in a real folder on a Mac.

Why this file exists: three modules each carried their own hardcoded
"D:/JOJO Finished Videos". On Windows that is a second drive; on macOS it is
a RELATIVE path, so every render of a Mac made quietly created a folder
literally named "D:" inside the app and archived the finals there -- a
phantom drive eating the disk, and the analytics join then looked for the
scripts in the same impossible place.

Two kinds of check:
  1. the decision function, fed a Mac's inputs (it can be proven here,
     because the decision is a pure function of strings -- pathlib refuses
     to pretend to be PosixPath on Windows);
  2. an anti-rot sweep: no shipped .py may name that Windows drive again,
     so the fix cannot be undone by the next hardcoded default.

Runs in any copy (factory, portable, buyer folder) and needs no D: drive,
no keys and no network.
"""
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

FAILS = []


def check(name, cond, got=""):
    if cond:
        print(f"  [ok] {name}")
    else:
        print(f"  FAIL {name}" + (f" -> {got}" if got else ""))
        FAILS.append(name)


def main():
    import safe_state as ss

    print("--- the decision, on a Mac (no D: drive exists there at all) ---")
    mac = ss._archive_path_string("posix", False, "", "/Users/momo")
    check("a Mac gets a folder inside the home directory",
          mac == "/Users/momo/JOJO Finished Videos", mac)
    check("a Mac never gets a D: path", "D:" not in mac.upper(), mac)
    check("what a Mac gets is ABSOLUTE (a relative archive is the bug)",
          mac.startswith("/"), mac)

    print("--- the decision, on Windows ---")
    win = ss._archive_path_string("nt", True, "", "C:/Users/momo")
    check("Windows with a D: drive keeps the old archive, unchanged",
          win == "D:/JOJO Finished Videos", win)
    laptop = ss._archive_path_string("nt", False, "", r"C:\Users\momo")
    check("a Windows laptop with no D: archives to home instead of failing",
          laptop == r"C:\Users\momo\JOJO Finished Videos", laptop)

    print("--- ARCHIVE_DIR always wins, on every platform ---")
    check("an absolute override is taken as given",
          ss._archive_path_string("posix", False, "/Volumes/Movies/jojo",
                                  "/Users/momo")
          == "/Volumes/Movies/jojo")
    check("~ in the override is expanded, not shipped literally",
          (lambda r: not r.startswith("~") and r.endswith("JOJO out"))(
              ss._archive_path_string("posix", False, "~/JOJO out",
                                      "/Users/momo")),
          ss._archive_path_string("posix", False, "~/JOJO out", "/Users/momo"))
    check("a blank override falls back rather than returning ''",
          ss._archive_path_string("posix", False, "   ", "/Users/momo")
          == "/Users/momo/JOJO Finished Videos")

    print("--- this machine, through the real entry point ---")
    ad = ss.archive_dir()
    check("the archive path is absolute on the machine that ships this code",
          ad.is_absolute(), str(ad))
    if __import__("os").name == "nt":
        check("Windows still points at the drive you know",
              str(ad).upper().startswith(("D:", "C:")), str(ad))
    else:
        check("this machine's archive is not a Windows drive path",
              "D:" not in str(ad).upper(), str(ad))

    print("--- the three readers agree (one answer, not three) ---")
    src = {
        "main.py": (BASE / "main.py").read_text(encoding="utf-8",
                                                errors="replace"),
        "health.py": (BASE / "health.py").read_text(encoding="utf-8",
                                                    errors="replace"),
        "analytics_engine.py": (BASE / "analytics_engine.py").read_text(
            encoding="utf-8", errors="replace"),
        "app.py": (BASE / "app.py").read_text(encoding="utf-8",
                                              errors="replace"),
    }
    for fname, txt in src.items():
        check(f"{fname} asks safe_state instead of guessing",
              "archive_dir" in txt, "no archive_dir() call in " + fname)

    print("--- anti-rot: one file may name that drive, and it is the resolver ---")
    # Read the code, not the prose. Docstrings and comments are allowed to
    # say "D:/JOJO Finished Videos" -- that is how the next reader learns why
    # the rule exists. A STRING USED BY THE PROGRAM is not, outside
    # safe_state.py, because a second live copy of that default is exactly
    # what broke every Mac render.
    import ast

    def _docstrings(tree):
        out = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef,
                                 ast.FunctionDef, ast.AsyncFunctionDef)):
                body = getattr(node, "body", None)
                if body and isinstance(body[0], ast.Expr) and \
                        isinstance(body[0].value, ast.Constant) and \
                        isinstance(body[0].value.value, str):
                    out.add(id(body[0].value))
        return out

    hits = []
    for p in sorted(BASE.glob("*.py")):
        if p.name == "safe_state.py" or p.name == Path(__file__).name:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            hits.append(f"{p.name} does not parse")
            continue
        docs = _docstrings(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or id(node) in docs:
                continue
            v = node.value
            if isinstance(v, str) and "JOJO Finished Videos" in v \
                    and v.upper().lstrip().startswith("D:"):
                hits.append(f"{p.name}:{node.lineno}")
    check("no other program text carries the Windows archive default",
          not hits, "; ".join(hits[:4]))

    print()
    if FAILS:
        print(f"RESULT: {len(FAILS)} FAILING -> {FAILS}")
        sys.exit(1)
    print("RESULT: PASS -- finished videos have one home, and a Mac can "
          "reach it.")


if __name__ == "__main__":
    main()
