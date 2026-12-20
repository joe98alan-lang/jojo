"""Run-lock law: atomic claim, ownership release, honest busy signal.
Offline, no render touched (claims+releases in milliseconds).
Exit codes (house skip-severity law): 0 pass, 1 fail, 3 SKIP-live
(lock held by a real render -- counts as skip, never green).
TEST_FORCE_FAIL=1 forces one red (proves red blocks produce).
Run: python test_run_lock.py
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:100])
    if not cond:
        fails.append(name)


from proc import try_claim_run, release_run, locked, hold_awake
from proc import busy_elsewhere, _write_lock_info, _lock_dir

# The box has to stay awake for the night, and that claim is cheap enough to
# test even while a render holds the lock, so it runs before the skip below.
# Measured 2026-12-15: no file in the machine mentioned SetThreadExecutionState,
# so an unattended run was at the mercy of whatever idle timer Windows had.
_word = hold_awake()
check("a run can ask the box to stay awake",
      _word in ("held", "refused", "unavailable", "not-windows"), _word)
check("the awake hold is said out loud, not assumed",
      _word != "" and isinstance(_word, str))
import ctypes as _ctR
_real = getattr(_ctR, "windll", None)


class _Boom:
    def __getattr__(self, _n):
        raise OSError("planted: no kernel32 here")


class _SpyK32:
    def __init__(self):
        self.flags = None

    def SetThreadExecutionState(self, flags):
        self.flags = flags
        return 1


class _Spy:
    def __init__(self):
        self.kernel32 = _SpyK32()


# The word alone is not proof: a hold that asked for ES_CONTINUOUS only reads
# "held" while the box sleeps on schedule. So the flags are inspected.
_spy = _Spy()
try:
    _ctR.windll = _spy
    _w2 = hold_awake()
    check("the hold asks for the flag that actually stops sleep",
          (_w2 == "held" and (_spy.kernel32.flags or 0) & 0x80000001
          == 0x80000001) if sys.platform == "win32"
          else _w2 == "not-windows",
          f"{_w2} flags={_spy.kernel32.flags!r}")
finally:
    if _real is not None:
        _ctR.windll = _real

try:
    _ctR.windll = _Boom()
    check("a box without the Windows call reports unavailable, not a crash",
          hold_awake() in ("unavailable", "not-windows"))
except Exception as e:  # noqa: BLE001
    check("a box without the Windows call reports unavailable, not a crash",
          False, f"escaped as {type(e).__name__}")
finally:
    if _real is not None:
        _ctR.windll = _real
if _real is not None:
    _ms = _ctR.windll.kernel32.SetThreadExecutionState(0x80000000)
    check("the hold is reversible and leaves the plan alone", bool(_ms),
          hex(_ms or 0))
else:
    check("the hold is reversible and leaves the plan alone", True,
          "not-windows")
_src = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
_h = _src.find("from proc import hold_awake")
_alias = re.search(r"import hold_awake as (\w+)", _src[_h:_h + 90]) if _h > 0 else None
check("the door imports the hand it actually calls",
      bool(_alias) and f"{_alias.group(1)}()" in _src[_h:_h + 400],
      (_src[_h:_h + 70].strip() if _h > 0 else "no import"))
check("the run doors hold the box awake",
      _h > 0 and "_holdAwake()" in _src[_h:_h + 400],
      "main.py must call it for series/batch/supervise doors")
_g0 = _src.rfind("if any((", 0, _h)
_gate = _src[_g0:_h] if _g0 > 0 else ""
check("a read-only door does not claim the night away",
      _g0 > 0 and "args.audit" not in _gate and "drain_reels" not in _gate,
      _gate[:70])

held, _ = locked()
if held:
    print("SKIP-live: a live render holds the lock (re-run when idle)")
    sys.exit(3)

import time as _tF
if os.getenv("TEST_FORCE_FAIL", "") == "1":
    check("forced red (proves red blocks produce)", False, "TEST_FORCE_FAIL")
    print("FAILURES:", fails if fails else "none — lock law holds")
    sys.exit(1 if fails else 0)

ok, _ = try_claim_run("lock-test")
check("claim succeeds", ok is True)
h, src = locked()
check("locked() sees owner", h is True and src == "lock-test", src)
ok2, holder = try_claim_run("lock-test-rival")
check("same process re-enters", ok2 is True)
release_run()
h2, _ = locked()
check("release frees", h2 is False)

# busy_elsewhere is the free peek a press asks before it pays for anything. The
# three answers have to differ, and each one is a malfunction he already lived:
# his own lock must read free (the pipeline re-enters itself), a foreign live
# holder must read busy (one render at a time), and a dead holder must read free
# (a crash must not block the machine for the rest of the session).
import subprocess as _spB
import sys as _sysB
import time as _tB
check("peek: no lock at all reads free", busy_elsewhere() == (False, ""),
      str(busy_elsewhere()))
_okB, _ = try_claim_run("peek-test")
check("peek: my own holder reads free", bool(_okB) and busy_elsewhere() == (False, ""),
      str(busy_elsewhere()))
_kid = _spB.Popen([_sysB.executable, "-c", "import time; time.sleep(30)"])
try:
    _write_lock_info(_kid.pid, _tB.time(), "pipeline:foreign holder")
    _bB, _wB = busy_elsewhere()
    check("peek: a live foreign process reads busy",
          _bB is True and _wB == "pipeline:foreign holder", f"{_bB} {_wB}")
    check("peek: locked() still agrees about the rival", locked()[0] is True)
finally:
    _kid.kill()
    _kid.wait(timeout=10)
_tB.sleep(0.4)
_dead = 999_999
_write_lock_info(_dead, _tB.time(), "pipeline:crashed holder")
_bD, _wD = busy_elsewhere()
check("peek: a dead holder reads free", _bD is False, f"{_bD} {_wD}")
_write_lock_info(0, 0, "")
check("peek: an unreadable holder reads busy, not free", busy_elsewhere()[0] is True,
      str(busy_elsewhere()))
# The lock dir is ours to clean: it was created by this suite's own claim.
import shutil as _shB
_shB.rmtree(str(_lock_dir()), ignore_errors=True)
check("peek: no lock debris after the suite", not _lock_dir().exists())

# PLANTED 2026-12-18 19:36: a press ran two crew debates and a ten-candidate hook
# lab, then hit the claim and printed "joined, not doubled" while returning None.
# The order is law now, and the lie is not allowed back into the file.
import pathlib as _plB
_rootB = _plB.Path(BASE)
_mB = (_rootB / "main.py").read_text(encoding="utf-8", errors="replace")
# The order is measured inside the pipeline body only: the hook lab also runs
# inside stage_script, which is legitimately after the claim.
_sB = _mB.find("async def run_automation_pipeline(")
_nB = _mB.find("\nasync def ", _sB + 10)
_body = _mB[_sB:_nB if _nB > 0 else len(_mB)]
_i_peek = _body.find("busy_elsewhere as _busy0")
_i_lab = _body.find("hook_factory as _hfP")
_i_claim = _body.find("try_claim_run as _claim")
check("the lock is asked before the hook lab is paid for",
      -1 < _i_peek < _i_lab, f"peek={_i_peek} lab={_i_lab}")
check("the ownership claim still follows the peek",
      -1 < _i_peek < _i_claim, f"peek={_i_peek} claim={_i_claim}")
check("no press claims it joined a render it only refused",
      "joined, not doubled" not in _mB, "the sentence is back in main.py")
check("the ship button knows a foreign render before the click",
      "busy_elsewhere as _busy_x" in (_rootB / "app_qt.py").read_text(
          encoding="utf-8", errors="replace"), "app_qt.py never asks the peek")
# Idle asserts: no lock dir debris, heartbeat fresh-or-absent, reclaim
# path exists for stale owners (suite asserts when idle, per F-1).
try:
    import time as _tI
    import pathlib as _pl
    _ld = _pl.Path(BASE) / "output" / ".run_lock.d"
    if _ld.is_dir():
        _info = _ld / "info.json"
        if _info.exists():
            import json as _jsI
            _age = _tI.time() - float((_jsI.loads(
                _info.read_text(encoding="utf-8")) or {}).get("t", 0) or 0)
            check("heartbeat fresh-or-releasable", _age < 900, f"{_age:.0f}s")
        else:
            check("no lock debris", True, "dir without info")
    else:
        check("no lock debris", True, "no lock dir")
except Exception as e:  # noqa: BLE001
    check("idle asserts ran", False, str(e)[:80])

print("FAILURES:", fails if fails else "none — lock law holds")
sys.exit(1 if fails else 0)
