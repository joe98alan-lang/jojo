"""IDLE-MEANS-IDLE proof: a loaded box defers, a quiet box trains.
Spins a short synthetic CPU fire (~25s, all cores) and asserts the
gate refuses; then asserts it accepts at rest. Burns nothing but
25 seconds of fans. Run: python test_idle_gate.py
"""
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:100])
    if not cond:
        fails.append(name)


# The fire is a separate interpreter, not a multiprocessing child. Measured
# 2026-11-03: on Windows, spawn re-imports this whole file inside the child,
# the child re-runs the fire section, and multiprocessing refuses with the
# freeze_support() error -- so ZERO load ran, psutil reported 7.8% busy, and
# the gate correctly called an idle box idle. A test that fails because the
# machine was honest is a broken test. `python -c` needs no guard, no
# pickling and no frozen-binary support, and it puts the same load on every
# OS this suite ships to.
_BURN_SRC = (
    "import time\n"
    "_e = time.time() + 25\n"
    "_x = 0.0\n"
    "while time.time() < _e:\n"
    "    for _i in range(20000):\n"
    "        _x += (_i ** 0.5)\n"
)

# The gate files every check into output/.idle_gate.jsonl. A test that
# proves the filing works must not add to the file the trainer reads, so the
# row lands in scratch/ instead (train_loop._gate_log honours the pointer).
_GATE = os.path.join(BASE, "scratch", "_idle_gate_test.jsonl")
os.environ["JOJO_GATE_LOG"] = _GATE
try:
    os.remove(_GATE)
except OSError:
    pass


def _real_rows():
    """How many rows the genuine gate log holds right now."""
    try:
        return len(open(os.path.join(BASE, "output", ".idle_gate.jsonl"),
                        encoding="utf-8").read().strip().splitlines())
    except Exception:  # noqa: BLE001
        return 0


_real_before = _real_rows()

from train_loop import box_idle, box_readings

_r0 = box_readings()
check("meters read", _r0.get("cpu_pct") is not None,
      f"cpu={_r0.get('cpu_pct')} gpu={_r0.get('gpu_util')}")
_g0 = box_idle("idle-test-rest")
print(f"   at rest: idle={_g0.get('idle')} {_g0.get('reasons')}")

_procs = []
try:
    _n = max(2, os.cpu_count() or 4)
    for _ in range(_n):
        _procs.append(subprocess.Popen(
            [sys.executable, "-c", _BURN_SRC],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    time.sleep(8)
    _r1 = box_readings()
    print(f"   under fire: cpu={_r1.get('cpu_pct')} "
          f"gpu={_r1.get('gpu_util')} fires={len(_procs)}")
    _g1 = box_idle("idle-test-busy")
    check("loaded box refuses", not _g1.get("idle"),
          "; ".join(_g1.get("reasons", [])) or f"cpu={_r1.get('cpu_pct')}")
finally:
    for _p in _procs:
        try:
            _p.terminate()
        except Exception:  # noqa: BLE001
            pass
    for _p in _procs:
        try:
            _p.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                _p.kill()
            except Exception:  # noqa: BLE001
                pass

# Gate log carries both rows (checks plus defers with reasons).
try:
    _rows = open(_GATE, encoding="utf-8").read().strip().splitlines()
    _mine = [r for r in _rows if "idle-test" in r]
    check("gate log rows filed", len(_mine) >= 2, f"{len(_mine)} rows")
    check("the real gate log gained nothing from this run",
          _real_rows() == _real_before,
          f"before={_real_before} after={_real_rows()}")
except Exception as _e:  # noqa: BLE001
    check("gate log rows filed", False, _e)

# [conservative mode is a yield, never a kill switch]
# Measured 2026-11-03: proc.set_cpu_limit used to create a job object with
# JOB_OBJECT_LIMIT_JOB_TIME and a budget of pct*10000 100ns units -- 0.05s
# at the default 50. That flag TERMINATES a job that exhausts it; it is not
# a percentage cap. Here the call silently failed, so the "CPU<=50%" log
# line described nothing; on a buyer machine where it succeeds it kills the
# first ffmpeg of every render. The law now: real priority yield, no kill.
import ctypes as _ct
from ctypes import wintypes as _wt
import proc as _pr

_src = open(os.path.join(BASE, "proc.py"), encoding="utf-8").read()
_blk = _src.split("def set_cpu_limit")[1].split("def set_memory_limit")[0]
# Text after the docstring only -- the docstring NAMES the dead flag to
# explain why it is gone, and a grep over the whole block would fail on
# the explanation instead of the code.
_body = _blk.split('"""', 2)[2] if _blk.count('"""') >= 2 else _blk
check("no job-time kill switch in set_cpu_limit",
      "JOB_OBJECT_LIMIT_JOB_TIME" not in _body and "0x00000004" not in _body,
      "the terminating flag must stay out of the code")
check("the yield is a priority class", "0x00004000" in _body,
      "BELOW_NORMAL_PRIORITY_CLASS must be what runs")

_c = _pr.conservative_mode()
check("conservative_mode reports what it did",
      {"cpu_mode", "mem_mode", "batch_limit"} <= set(_c), _c)
if sys.platform == "win32":
    check("conservative mode still yields, or says why it did not",
          _c["cpu_mode"] in ("below_normal", "normal-idle", "unavailable"),
          _c["cpu_mode"])
    # Handle typing, not hope: the untyped pseudo-handle arrives truncated
    # on x64 and the call fails (measured), so a returned name is only half a
    # proof -- the OS has to agree every time.
    _k = _ct.WinDLL("kernel32", use_last_error=True)
    _k.GetCurrentProcess.restype = _wt.HANDLE
    _k.GetPriorityClass.argtypes = [_wt.HANDLE]
    _k.GetPriorityClass.restype = _wt.DWORD

    def _cls():
        return _k.GetPriorityClass(_k.GetCurrentProcess())

    # The rule, not the ambient keyboard: each branch is driven by a reading,
    # and the class is read back from Windows. Measured 2026-12-16 -- the old
    # code claimed "full speed when the laptop is idle" and had no idle read
    # at all, so an unattended 00:30 render sat BELOW_NORMAL behind nobody.
    _real_reader = _pr._idle_reader
    try:
        _pr._idle_reader = lambda: 5.0
        _m1 = _pr.set_cpu_limit()
        check("a hand on the keyboard keeps the yield",
              _m1 == "below_normal", _m1)
        check("the OS agrees the yield landed", _cls() == 0x00004000,
              hex(_cls()))
        _pr._idle_reader = lambda: 10 ** 6
        _m2 = _pr.set_cpu_limit()
        check("planted: a quiet machine is not left crawling",
              _m2 == "normal-idle", _m2)
        check("the OS agrees the render got its speed back",
              _cls() == 0x00000040, hex(_cls()))
        _pr._idle_reader = lambda: -1.0
        _m3 = _pr.set_cpu_limit()
        check("planted: no reading is not the same as an idle machine",
              _m3 == "below_normal", _m3)
        check("and the promise never got a cap it cannot keep",
              _cls() == 0x00004000, hex(_cls()))
        # The floor itself, driven low: an unreadable keyboard must never be
        # promoted to "idle" by an environment value, and a readable one must
        # be able to earn its speed back.
        _real_floor = _pr.IDLE_YIELD_S
        try:
            _pr.IDLE_YIELD_S = -1
            check("planted: -1 means 'no reading', never 'idle long enough'",
                  _pr.set_cpu_limit() == "below_normal", _pr.set_cpu_limit())
            _pr.IDLE_YIELD_S = 1
            _pr._idle_reader = lambda: 30.0
            check("and the owner's knob really moves the class",
                  _pr.set_cpu_limit() == "normal-idle", _pr.set_cpu_limit())
        finally:
            _pr.IDLE_YIELD_S = _real_floor
    finally:
        _pr._idle_reader = _real_reader
        _pr.set_cpu_limit()

    # The reading itself, not a stub. Measured 2026-12-16 in the battery: the
    # old two-readings check demanded "advanced by 1.5s in 2s, or reset", which
    # is only true while NOTHING touches the keyboard. A background input event
    # landed between the two reads on this laptop (0.188 -> 0.391), so the suite
    # accused a working instrument. Two claims do hold on a live box and still
    # break a fake: the value MOVES across the window, and it never moves
    # FASTER than the wall clock.
    _samples = []
    _t_start = time.time()
    while time.time() - _t_start < 3.0:
        _samples.append((time.time() - _t_start, _pr.system_idle_seconds()))
        time.sleep(0.5)
    _vals = [v for _w, v in _samples]
    _dark = bool(_vals) and _vals[0] == -1.0
    check("the idle reading is a number the rule can use",
          all(isinstance(v, float) and (v == -1.0 or v >= 0.0) for v in _vals),
          str(_vals[:3]))
    # "All samples identical" is only a stub when the identical value is NOT
    # zero. Measured 2026-12-16 in the battery: while the suites ran, an input
    # event landed inside every 0.5s window, so the OS legitimately answered
    # 0.000 six times and this plant accused a working instrument -- the same
    # false accusation the wall-clock comment above already documents, arriving
    # through the other door. A hard-coded constant (5.0, or the wall delta)
    # still fails: it is neither dark, nor moving, nor zero.
    check("planted: it is the OS talking, not a constant",
          _dark or len({round(v, 3) for v in _vals}) > 1 or max(_vals) < 0.05,
          str(_vals[:6]))
    check("and the clock never runs ahead of the wall clock",
          _dark or all(v - _vals[0] <= (w - _samples[0][0]) + 0.35
                       for w, v in _samples[1:]), str(_samples)[:150])
    # The bound above only bites while the machine stays untouched: measured on
    # this laptop, input lands every 0.2-0.7 s, so an inflated clock (a wrong
    # millisecond divisor) still fits inside it and walked free of the full shelf
    # run. The arithmetic itself is what has to be pinned, so the same two OS
    # calls are made here and compared, sample by sample.
    def _os_idle():
        import ctypes as _cT
        from ctypes import wintypes as _wT

        class _LII(_cT.Structure):
            _fields_ = [("cbSize", _wT.UINT), ("dwTime", _wT.DWORD)]

        _u = _cT.WinDLL("user32", use_last_error=True)
        _k = _cT.WinDLL("kernel32", use_last_error=True)
        _i = _LII()
        _i.cbSize = _cT.sizeof(_i)
        if not _u.GetLastInputInfo(_cT.byref(_i)):
            return None
        return max(0.0, (_k.GetTickCount() - _i.dwTime) / 1000.0)

    _pairs = []
    _tRef = time.time()
    while time.time() - _tRef < 2.0:
        _pairs.append((_os_idle(), _pr.system_idle_seconds()))
        time.sleep(0.3)
    _cmp = [(o, r) for o, r in _pairs if o is not None]
    check("the reading is the OS tick arithmetic, not a rescaled copy",
          _dark or not _cmp
          or all(abs(r - o) <= 0.05 for o, r in _cmp),
          str([(round(o, 3), round(r, 3)) for o, r in _cmp][:4]))
    check("a dark reading is reported as dark in every sample",
          not (_vals[0] == -1.0) or all(v == -1.0 for v in _vals),
          str(_vals[:6]))
check("memory cap reports honestly (never claims a cap it did not set)",
      _c["mem_mode"] in ("capped", "unavailable"), _c["mem_mode"])
_t = time.time()
while time.time() - _t < 3.0:
    pass
check("a 3s CPU burn survives entering conservative mode",
      time.time() - _t >= 2.9, "the old flag would have ended the job")

print("FAILURES:", fails if fails else "none — idle means idle")
sys.exit(1 if fails else 0)
