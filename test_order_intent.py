"""Order-intent law: bare long text renders as written, short chatter
stays a wake check. Offline. Run: python test_order_intent.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:100])
    if not cond:
        fails.append(name)


from launcher import _human_order

_d = _human_order("gumball machines side hustle")
check("bare topic renders", _d.get("ACTION") == "render"
      and _d.get("TOPIC") == "gumball machines side hustle", str(_d))
_d = _human_order("hello?")
check("short chatter stays wake", _d.get("ACTION") == "wake", str(_d))
_d = _human_order("render the gumball video fast")
check("render verb still works", _d.get("ACTION") == "render"
      and "gumball" in _d.get("TOPIC", ""), str(_d))
_d = _human_order("wake up and check all voices")
check("wake intent kept", _d.get("ACTION") == "wake", str(_d))
_d = _human_order("call the table to meet")
check("table intent kept", _d.get("ACTION") == "table", str(_d))

print("FAILURES:", fails if fails else "none — order intent holds")
sys.exit(1 if fails else 0)
