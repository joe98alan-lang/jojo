"""Guard: the test suite cannot teach the brain about its own scratch runs.

The lesson ledger (output/.agent_lessons.json) is not a log any more --
script_ai._recent_lessons() reads its newest entries aloud into every script
prompt, so it IS the machine's memory. On 2026-11-01 it filled with
"pipeline failed on 't13'" and "rejected 't6'" -- topic names only a test
would use -- filed by the crew paths a suite run drove, and those newest
lines were what every later script was written against.

Both escape hatches are proven here from the outside, in real child processes,
because both are decided at import time:
  * JOJO_STATE_DIR moves every ledger into a scratch folder;
  * JOJO_TEST=1 makes teach()/journal()/Talk write nothing at all.
The whole file is measured one way: the owner's real ledger must be
byte-identical when this test finishes. It never writes to it -- a guard that
pollutes the thing it guards is the bug it was written to catch.

Run: python test_lesson_ledger_sandbox.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

REAL_LEDGER = os.path.join(BASE, "output", ".agent_lessons.json")
MARK = "SANDBOX-GUARD-SENTINEL-do-not-teach"

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:90])
    if not cond:
        fails.append(name)


def _sha(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _py(code, env_extra=None):
    """Run a snippet in a fresh interpreter with an exact environment:
    neither JOJO knob is inherited, so each check decides its own state."""
    env = dict(os.environ)
    env.pop("JOJO_STATE_DIR", None)
    env.pop("JOJO_TEST", None)
    env["PYTHONIOENCODING"] = "utf-8"
    for k, v in (env_extra or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       env=env, cwd=BASE, timeout=180,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW",
                                             0))
    out = ((r.stdout or b"") + (r.stderr or b"")).decode("utf-8", "replace")
    return r.returncode, out


TEACH = f"""
import sys
sys.path.insert(0, {BASE!r})
import studio_agents as sa
print("LESSONS=" + str(sa.LESSONS_FILE))
sa.teach("QA", {MARK!r})
try:
    _rows = __import__("json").loads(open(str(sa.LESSONS_FILE),
                                          encoding="utf-8").read())
    print("HIT=" + str(any({MARK!r} in str(x.get("lesson", ""))
                           for x in _rows)))
except Exception:
    print("HIT=none")
"""

_before = _sha(REAL_LEDGER)

print("== where the ledgers live by default ==")
rc, out = _py(f"""
import sys
sys.path.insert(0, {BASE!r})
import studio_agents as sa
print("LESSONS=" + str(sa.LESSONS_FILE))
print("TASKS=" + str(sa.TASKS_FILE))
print("HISTORY=" + str(sa.HISTORY_FILE))
""")
check("with no knob set the crew still writes to this copy's own output/",
      os.path.join("output", ".agent_lessons.json") in out
      and "Traceback" not in out, out.strip()[-120:])

print("== JOJO_STATE_DIR moves the whole memory set ==")
_tmp = tempfile.mkdtemp(prefix="jojo_ledger_sandbox_")
rc, out = _py(TEACH, {"JOJO_STATE_DIR": _tmp})
check("JOJO_STATE_DIR moves the lesson ledger out of the real folder",
      "HIT=True" in out and _tmp in out, out.strip()[-160:])
_moved = os.path.join(_tmp, ".agent_lessons.json")
check("and what it writes is a real ledger, graded like the original",
      os.path.exists(_moved)
      and "filed" in open(_moved, encoding="utf-8").read())
check("the owner's ledger was never even opened", _sha(REAL_LEDGER) ==
      _before, "bytes unchanged")

print("== JOJO_TEST=1 is the harder hat ==")
rc, out = _py(TEACH, {"JOJO_TEST": "1",
                      "JOJO_STATE_DIR": os.path.join(_tmp, "under_test")})
check("under JOJO_TEST=1 teach() files the lesson nowhere",
      "HIT=none" in out or "HIT=False" in out, out.strip()[-120:])
check("and it does not create the scratch ledger it was told to skip",
      not os.path.exists(os.path.join(_tmp, "under_test",
                                      ".agent_lessons.json")))
rc, out = _py(f"""
import os, sys
sys.path.insert(0, {BASE!r})
import studio_agents as sa
_n = len(sa.load_lessons())
sa.journal("QA", "sandbox probe", True)
print("TALKED=" + str(os.path.exists(str(sa.TASKS_FILE))))
print("SAME=" + str(len(sa.load_lessons()) == _n))
""", {"JOJO_TEST": "1", "JOJO_STATE_DIR": os.path.join(_tmp, "journal")})
check("journal() stands down under the same flag, so a suite run adds "
      "no wins and no fails", "TALKED=False" in out and "SAME=True" in out,
      out.strip()[-140:])

print("== the brain reads the pointer, not a hardcoded path ==")
_rd = os.path.join(_tmp, "reader")
os.makedirs(_rd, exist_ok=True)
json.dump([{"agent": "QA", "lesson": MARK, "time": "2026-11-03"}],
          open(os.path.join(_rd, ".agent_lessons.json"), "w",
               encoding="utf-8"), ensure_ascii=False)
rc, out = _py(f"""
import sys
sys.path.insert(0, {BASE!r})
import studio_agents, script_ai
print("READ=" + str({MARK!r} in script_ai._recent_lessons()))
""", {"JOJO_STATE_DIR": _rd})
check("the script brain reads the ledger JOJO_STATE_DIR names",
      "READ=True" in out, out.strip()[-160:])
check("and it is not reading the owner's file while doing it",
      _sha(REAL_LEDGER) == _before)

print("== the runner really sets it ==")
_rt = open(os.path.join(BASE, "run_tests.py"), encoding="utf-8").read()
check("run_tests.py hands every test child JOJO_TEST=1",
      "JOJO_TEST" in _rt and "child_env" in _rt)

print("== the failure ledger is not a test log ==")
# The audit table and the error budget are GENERATED from
# output/.fail_receipts.jsonl, and the vendor cage is armed from the row's
# error_class. Measured 2026-11-04: every green suite run wrote receipts
# there, so the budget read test noise as production sickness, and one check
# that simulates a vendor 429 was enough to cage a real brain for a day.
_FR = os.path.join(BASE, "output", ".fail_receipts.jsonl")
_FZ = os.path.join(BASE, "output", ".quota_freeze.json")
_QL = os.path.join(BASE, "output", ".quota_log.jsonl")
_TFR = os.path.join(BASE, "output", ".fail_receipts.test.jsonl")
_fr0, _fz0, _ql0 = _sha(_FR), _sha(_FZ), _sha(_QL)
rc, out = _py(f"""
import os, sys
sys.path.insert(0, {BASE!r})
import failreceipt as fr
for _i in range(3):
    fr.emit("groq", "429 rate limit reached for groq/gpt-oss. "
                    "Please try again in 6m49.551s.")
print("LIVE=" + str(os.path.abspath(fr.RECEIPTS)))
print("TESTED=" + str(fr._in_test()) + "|" + str(fr._aimed_at_live()))
""", {"JOJO_TEST": "1"})
check("a suite run's receipt never enters the audited ledger",
      _sha(_FR) == _fr0, f"{str(_fr0)[:10]} -> {str(_sha(_FR))[:10]}")
check("and it does not arm the vendor cage the ship decision reads",
      _sha(_FZ) == _fz0 and _sha(_QL) == _ql0,
      f"freeze {str(_fz0)[:8]} -> {str(_sha(_FZ))[:8]}")
check("the row is still written down, in a file that says it is a test",
      os.path.exists(_TFR)
      and '"test": true' in open(_TFR, encoding="utf-8").read()[-2000:],
      out.strip()[-100:])
check("the guard fires on the live path and only there",
      "TESTED=True|True" in out, out.strip()[-120:])

print("== the verdict this guard exists for ==")
check("the owner's real lesson ledger is byte-for-byte what it was before "
      "this test ran", _sha(REAL_LEDGER) == _before,
      f"{str(_before)[:12]} -> {str(_sha(REAL_LEDGER))[:12]}")
check("and it still carries no sentinel from this run",
      MARK not in (open(REAL_LEDGER, encoding="utf-8",
                        errors="replace").read()
                   if os.path.exists(REAL_LEDGER) else ""))
check("and the owner's failure ledger is byte-for-byte what it was, so the "
      "wallet and the budget still describe the shop, not the suite",
      _sha(_FR) == _fr0, f"{str(_fr0)[:10]} -> {str(_sha(_FR))[:10]}")

shutil.rmtree(_tmp, ignore_errors=True)

print()
if fails:
    print(f"RESULT: FAIL -- {len(fails)} guard(s) broken: "
          + ", ".join(fails[:4]))
    sys.exit(1)
print("RESULT: PASS -- a test run cannot teach the script brain anything.")
sys.exit(0)
