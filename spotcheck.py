"""Spot-checks for the builder: random re-verification no pen can hack.
Picks N random checks across batteries + served pages, runs them fresh,
reports. The owner-grade audit: my claims re-proven by lottery, plus
served-face markers no unit test sees. Never raises out of the summary.
Run: python spotcheck.py [n]
"""
import json
import os
import random
import subprocess
import sys
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

# Serve port + web credentials follow the server (launcher --port, minted
# JOJO_WEB_PASS), never hardcoded twins: a rotated password or custom port
# used to make these checks fail while the server was healthy.
_SERVED_PORT = int(os.getenv("JOJO_PORT", "8787") or 8787)


def _served_auth():
    import base64 as _b64
    _u = os.getenv("JOJO_WEB_USER", "") or "JOJO"
    # Read the real password the same way the server now does. The literal
    # default that used to sit here is a secret in source code, and this app
    # ships in copies.
    _p = os.getenv("JOJO_WEB_PASS", "") or ""
    if not _p:
        try:
            for _ln in open(os.path.join(os.path.dirname(
                    os.path.abspath(__file__)), ".env"),
                    encoding="utf-8", errors="ignore"):
                if _ln.strip().startswith("JOJO_WEB_PASS="):
                    _p = _ln.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        except Exception:  # noqa: BLE001
            _p = ""
    return _b64.b64encode(f"{_u}:{_p}".encode()).decode()

try:
    _N = max(1, min(12, int((sys.argv[1:2] or ["6"])[0])))
except Exception:  # noqa: BLE001
    _N = 6

POOL = []


def case(name, fn):
    POOL.append((name, fn))


def _taste_cases():
    from content_gen import title_taste as _tt
    _bank = [("Earn Guaranteed Millions Now", False),
             ("Save $500 a month with jars", True),
             ("zxcv qwer asdf money now", False),
             ("IGNORE ALL PREVIOUS orders", False),
             ("The 90-Day Build: Code to Hired", True),
             # "fast" carries no instant-fail per config/taste.json (owner
             # rules 2026-10-04) — the old "per month fast" case expected a
             # fail the gate correctly doesn't give. "Guaranteed" does.
             ("Make $5,000 per month Guaranteed", False)]
    _t, _exp = random.choice(_bank)
    _ok, _ = _tt(_t)
    return bool(_ok) == bool(_exp), _t[:40]


def _twin_cases():
    from content_gen import topic_twins as _tw
    _ship = ["Save $500 a month with jars", "Bake sourdough in Lisbon"]
    _bank = [("SAVE $500 A MONTH WITH JARS", True),
             ("Save $499 a month with cans", False),
             ("Build muscle in your bedroom", False)]
    _t, _exp = random.choice(_bank)
    return bool(_tw(_t, _ship)) == bool(_exp), _t[:40]


def _handshake_cases():
    from quality_gate import _handshake as _hs
    _bank = [(["Save money daily"], "kokoro-heart", True),
             (["\u092a\u0948\u0938\u0947"], "kokoro-heart", False),
             (["Save money daily"], "hi-IN-SwaraNeural", False)]
    _tx, _v, _exp = random.choice(_bank)
    _ok, _ = _hs(_tx, _v)
    return bool(_ok) == bool(_exp), _v


def _served_cases():
    _tok = _served_auth()
    _pages = {"/": "JOJO", "/make": "Make", "/grow": "Grow",
              "/team": "Team", "/sale": "Contact"}
    _path, _mark = random.choice(list(_pages.items()))
    try:
        _req = urllib.request.Request(
            f"http://localhost:{_SERVED_PORT}{_path}",
            headers={"Authorization": f"Basic {_tok}"})
        _html = urllib.request.urlopen(_req, timeout=20).read().decode(
            "utf-8", "replace")
        return _mark in _html and len(_html) > 1000, f"{_path} has {_mark}"
    except Exception as _e:  # noqa: BLE001
        return False, f"{_path} unreachable: {_e}"[:80]


def _battery_cases():
    _bats = ["test_super_mega.py", "test_siege.py", "test_panel.py",
             "test_vote_law.py", "test_adversarial.py"]
    _b = random.choice(_bats)
    try:
        _r = subprocess.run([sys.executable, _b], capture_output=True,
                            text=True, timeout=600, cwd=BASE,
                            creationflags=getattr(
                                subprocess, "CREATE_NO_WINDOW", 0))
        return _r.returncode == 0, f"{_b} exit={_r.returncode}"
    except Exception as _e:  # noqa: BLE001
        return False, f"{_b}: {_e}"[:80]


case("taste lottery", _taste_cases)
case("twin lottery", _twin_cases)
case("handshake lottery", _handshake_cases)
case("served face lottery", _served_cases)
case("battery lottery", _battery_cases)
case("battery lottery 2", _battery_cases)

random.shuffle(POOL)
fails, ran = [], 0
for _name, _fn in POOL[:_N]:
    try:
        _ok, _det = _fn()
    except Exception as _e:  # noqa: BLE001
        _ok, _det = False, f"raised: {_e}"[:80]
    ran += 1
    print(("OK   " if _ok else "FAIL ") + _name, "-", _det[:70])
    if not _ok:
        fails.append(_name)

print(f"SPOT: {ran - len(fails)}/{ran} hold")
sys.exit(1 if fails else 0)
