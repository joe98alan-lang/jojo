"""Every name a shipped module reads has to exist in that module.

Compiling is not enough. A call to a function that was never defined and never
imported compiles happily, raises NameError at runtime, and -- when the call
sits inside a `try` the way most of this repo's optional steps do -- is caught,
printed as one quiet line, and the step it belongs to never runs again.

Measured 2026-12-16: `main.py`'s gate-receipt stamp did
`_gate["video_sha256"] = _file_sha256(str(final_output))`, and `_file_sha256`
exists only in `upload_engine.py`. Every receipt this machine ever wrote
therefore carried a run id and no digest, and the byte-binding law in
upload_engine ran on its weaker half, with nothing but a print saying so. That
is the shape of bug this file exists to catch: not a crash, a rule that looked
enforced and never was.

Offline: no network, no state dir, no render. Reads the shipping manifest and
parses text.
"""
import ast
import builtins
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from sync_portable import SYNC_FILES, TESLA_FILES

# Names the interpreter binds for every module, which the AST cannot see.
_IMPLIED = set(dir(builtins)) | {
    "__file__", "__name__", "__doc__", "__package__", "__spec__",
    "__loader__", "__builtins__", "__debug__", "__class__", "__dict__",
}


def unresolved(source):
    """{name: first line read} for every Load name a module cannot resolve, or
    None when the module is unauditable (a star import can bind anything).
    Never raises."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {"<syntax>: %s" % exc.msg: getattr(exc, "lineno", 0)}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(
                a.name == "*" for a in node.names):
            return None
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.Name) and isinstance(
                node.ctx, (ast.Store, ast.Del)):
            bound.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                               ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound.update(node.names)
    missing = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) \
                and node.id not in bound and node.id not in _IMPLIED:
            missing.setdefault(node.id, node.lineno)
    return missing


# --- plants: the checker has to be able to fail, or it is decoration ---------
fails = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (" " + str(detail)
                                                 if detail and not ok else ""))
    if not ok:
        fails.append(name)


_dead = '''
def stage(path):
    try:
        return _hash_the_bytes(path)
    except Exception:
        return ""
'''
check("planted: a call to a name this module never binds is reported",
      unresolved(_dead) == {"_hash_the_bytes": 4}, unresolved(_dead))

_bound = '''
import os as _env
from hashlib import sha256 as _hash_the_bytes


def stage(path, flag, *rest, key="x", **more):
    global _counter
    _counter = 1
    try:
        open(path)
    except OSError as _err:
        print(_err, _env.sep, len(_hash_the_bytes(b"").hexdigest()),
              [(w for w in [key] if w in flag)], rest, sorted(more))
    import json as _j
    _named = 3
    if (_also := 2) > 1:
        print(_also)
    print(_named, _j, stage)
    class Local:
        attr = 2

    def inner():
        return Local.attr + _counter
    return inner()
'''
check("planted: imports, arguments, except-as, global, comprehensions and a "
      "walrus target all count as bound",
      unresolved(_bound) == {}, unresolved(_bound))

_star = '''
from tkinter import *
root = Tk()
'''
check("planted: a star import is unauditable and says so instead of guessing",
      unresolved(_star) is None, unresolved(_star))

_builtins = '''
def run(items):
    return sorted(set(map(len, [str(i) for i in items])), reverse=True)
'''
check("planted: the interpreter's own names are not defects",
      unresolved(_builtins) == {}, unresolved(_builtins))

# --- the sweep ---------------------------------------------------------------
paths = sorted({BASE / str(p) for p in list(SYNC_FILES) + list(TESLA_FILES)
                if str(p).lower().endswith(".py")})
def control_bytes(raw: bytes) -> dict:
    """{code: count} for bytes that can never appear in real source. Measured
    2026-12-16: 67 literal 0x08 bytes sat inside content_gen.py's regexes,
    written by shell patches where a backslash-b collapsed into a backspace.
    A class holding 0x08 matches nothing a headline can contain, so the
    classifier was half-dead while every suite stayed green -- the tests only
    checked what the templates happened to produce. Same shape as a dead name:
    a rule that looks enforced and never was."""
    return {c: raw.count(bytes([c])) for c in range(32)
            if c not in (9, 10, 13) and raw.count(bytes([c]))}


_planted = control_bytes(b"re.compile(r'x" + bytes([8]) + b"foo"
                         + bytes([1]) + b"y')")
check("planted: a backspace and a SOH inside source are both detected",
      _planted.get(8) == 1 and _planted.get(1) == 1, _planted)

broken, unauditable, dirty = [], [], []
for path in paths:
    try:
        _raw = path.read_bytes()
    except OSError as exc:
        broken.append((path.name, "unreadable: %s" % exc))
        continue
    _cb = control_bytes(_raw)
    if _cb:
        dirty.append((path.name, _cb))
    try:
        out = unresolved(_raw.decode("utf-8-sig", "replace"))
    except Exception as exc:  # noqa: BLE001
        broken.append((path.name, "unreadable: %s" % exc))
        continue
    if out is None:
        unauditable.append(path.name)
    elif out:
        broken.append((path.name, sorted(out.items())[:6]))

# The blind spot is pinned, not waved through: a module that imports * can bind
# any name, so it cannot be audited here. app.py is the one file that does it.
# A second one has to be a decision somebody wrote down, not a leak.
check("only the known star-import module escapes the audit",
      set(unauditable) == {"app.py"}, unauditable)
for name, detail in broken:
    print(f"FAIL {name}: {detail}")
check("no shipped module reads a name it cannot resolve",
      not broken, f"{len(broken)} file(s) above")
check("and the audit actually looked at the shipping set",
      len(paths) > 100, f"{len(paths)} python files in SYNC_FILES")
for name, detail in dirty:
    print(f"FAIL {name}: control bytes {detail}")
check("no shipped module carries a control byte in its source",
      not dirty, f"{len(dirty)} file(s) above")

print()
if fails:
    print(f"DEAD NAMES: {len(fails)} failing checks")
    sys.exit(1)
print(f"DEAD NAMES: clean -- {len(paths) - len(unauditable)} shipped modules "
      f"resolve every name they read, {len(unauditable)} exempt (star import)")
sys.exit(0)
