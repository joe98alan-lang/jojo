"""Guard: a run that waits honestly for a free brain is not a hung run.

The stage budget exists to kill HANGS. On 2026-11-03 run 15 produced an
accepted draft (re-scored [2,3,5,5,5,5,4,3], teeth passed) and then died at
"Budget exceeded at script (1189s > 240s)" -- because the critic had spent
952 of those 1189 seconds asleep, waiting out two Groq 429 windows. The law
was deleting finished work for the crime of the calendar.

stage_clock() is the arithmetic that replaced it. It is pure for exactly the
same reason the Mac guards are pure: no test on this laptop can reproduce a
vendor's rate window, but every test can reproduce the numbers of the run
that died.

Run: python test_budget_law.py
"""
import inspect
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

import main  # noqa: E402

fails = []


def check(name, cond, detail=""):
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:100])
    if not cond:
        fails.append(name)


print("== run 15: the numbers that murdered an accepted script ==")
# 1189s elapsed, 952s of it asleep on Groq windows (495 + 452), budget 240s.
c = main.stage_clock(1189, 952, budget=240)
check("the wait is credited back to the brain, not charged to the stage",
      c["worked"] < 240, f"worked {c['worked']:.0f}s of a 240s budget")
check("so the script the teeth already accepted ships", not c["over"],
      str(c))

print("== a real hang still dies ==")
c = main.stage_clock(1189, 0, budget=240)
check("a stage that did 1189s of WORK is still aborted", c["over"],
      f"worked {c['worked']:.0f}s")
c = main.stage_clock(400, 0, budget=240)
check("and it does not need a whole hour to prove it", c["over"],
      f"worked {c['worked']:.0f}s")

print("== patience is a cap, not a blank cheque ==")
c = main.stage_clock(6000, 5400, budget=240)
check("waiting past the patience cap is charged again", c["over"],
      f"{c['uncounted']:.0f}s of sleep went uncounted and {c['worked']:.0f}s "
      "was charged")
check("exactly BRAIN_PATIENCE_SEC of sleep is ever forgiven",
      c["patient"] == main.BRAIN_PATIENCE_SEC, f"{c['patient']:.0f}s")

print("== the two clocks agree with each other ==")
try:
    from script_ai import BRAIN_WAIT_CAP_SEC as _sleep_cap
except Exception as e:  # noqa: BLE001
    _sleep_cap = None
    check("script_ai publishes its per-sleep cap so the budget can be "
          "checked against it", False, str(e))
if _sleep_cap is not None:
    check("one legal sleep never exceeds the patience the budget forgives",
          float(_sleep_cap) <= main.BRAIN_PATIENCE_SEC,
          f"sleep cap {float(_sleep_cap):.0f}s <= credit "
          f"{main.BRAIN_PATIENCE_SEC:.0f}s")
    check("and the cap is short enough that a wedged sleep still surfaces",
          float(_sleep_cap) < 1000, f"{float(_sleep_cap):.0f}s")

print("== nonsense in, nonsense out (it must never crash a render) ==")
for _args in ((100, None), (100, -5), (-3, 0), (0, 0)):
    try:
        _r = main.stage_clock(*_args)
        ok = _r["worked"] <= _args[0] and _r["patient"] >= 0
    except Exception as e:  # noqa: BLE001
        ok = False
        _r = str(e)
    check(f"stage_clock{_args} answers without raising", ok, str(_r)[:60])

print("== the pipeline really consults it ==")
_src = inspect.getsource(main.run_automation_pipeline)
check("the stage clock charges stage_clock()'s worked time, not raw "
      "elapsed", "stage_clock(elapsed, _waited" in _src
                  and 'if _clock["over"]' in _src)
check("and the abort message says which part was waiting",
      "waited uncounted" in _src and "was waiting for a free brain" in _src)
check("a soft stage warns instead of throwing away finished work",
      "continuing with finished" in _src)
# Measured 2026-11-03: every checkpoint fires AFTER its stage returned, so a
# hard abort could only ever delete a script that was already written. The
# anti-hang law keeps a ceiling (three budgets deep) instead of a tripwire at
# the budget line.
check("a finished hard stage survives its budget and dies only past a "
      "hang ceiling", "if soft or _worked <= _hard" in _src
      and "_hard = BUDGET_SEC * 3" in _src)

print()
if fails:
    print(f"RESULT: FAIL -- {len(fails)} broken: " + ", ".join(fails[:4]))
    sys.exit(1)
print("RESULT: PASS -- patience is budgeted, hangs are not.")
sys.exit(0)
