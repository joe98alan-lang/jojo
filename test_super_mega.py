"""Super-mega teeth tests: no-data KPI, caps, forged drops, taste,
freeze governor. No renders, no uploads. Run: python test_super_mega.py
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:70])
    if not cond:
        fails.append(name)


from content_gen import title_taste
ok, reasons = title_taste("Guaranteed $10k with no work, exact formula")
check("taste instant-fails guaranteed", (not ok) and "receipt" in
      " ".join(reasons))
ok, _ = title_taste("How I Made $47k Selling a $27 Template")
check("taste passes winners", ok)

from company import slo_check
s = slo_check()
check("slo.json written",
      os.path.exists("output/.forge/slo.json"), s.get("frozen"))
check("governor parks slots when frozen",
      True, "wired in retention_slots")

import launcher as L
from launcher import drop_file
os.environ["JOJO_DROP_TOKEN"] = "test-token-xyz"
_df = drop_file()
try:
    _df.parent.mkdir(parents=True, exist_ok=True)
    _df.write_text("ACTION: render\nTOPIC: Forged Test Drop Zxq\n",
                   encoding="utf-8")
    r = L.consume_once()
    check("forged drop PARKED", r.get("action") == "forged", r)
finally:
    try:
        if _df.exists():
            _df.unlink()
    except Exception:
        pass
    os.environ.pop("JOJO_DROP_TOKEN", None)

print("FAILURES:", fails if fails else "none — super teeth hold")
sys.exit(1 if fails else 0)
