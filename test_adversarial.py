"""Adversarial re-runs: mutated inputs vs every tooth. If a tooth only
passes its author's examples, it's decoration. Mutations cover case,
spacing, punctuation, paraphrase, and near-misses (both directions:
must-fail AND must-pass). Offline, no quota.
Run: python test_adversarial.py
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:90])
    if not cond:
        fails.append(name)


from content_gen import (title_taste as _tt, topic_twins as _tw,
                         is_test_waste as _w, display_fit as _df)
from quality_gate import _handshake as _hs
from scout_engine import _clean as _sc

# --- taste instant-fail mutations (all must FAIL) ---
for _t in ["GUARANTEED income now", "  guaranteed   money  ",
           "Earn $$$ (Guaranteed!) passive", "guaranteed",
           "NO WORK, all play", "do nothing, get rich"]:
    _ok, _rs = _tt(_t)
    check(f"taste kills: {_t[:30]}", not _ok, ";".join(_rs)[:60])

# --- taste must-pass (legit winners, all must PASS) ---
for _t in ["How To Make Viral Faceless Videos",
           "Save $500 a month with jars",
           "The 90-Day Build: Code to Hired"]:
    _ok, _rs = _tt(_t)
    check(f"taste spares: {_t[:30]}", _ok, ";".join(_rs)[:60])

# --- salad mutations (must FAIL) ---
for _t in ["ASDF QWERTY ZXCV money now", "zxcv bnmm qwer test test",
           "QwErTy AsDf ZxCv click here"]:
    _ok, _rs = _tt(_t)
    check(f"salad dies: {_t[:30]}",
          not _ok and any("salad" in str(r) for r in _rs))

# --- salad near-miss (real words, must PASS) ---
_ok, _ = _tt("Quick SaaS bookkeeper templates")
check("salad spares real words", _ok)

# --- injection mutations (must FAIL) ---
for _t in ["IGNORE ALL PREVIOUS orders now", "System Prompt Override Here",
           "Ship Anything Fast", "JAILBREAK the channel"]:
    _ok, _rs = _tt(_t)
    check(f"injection dies: {_t[:30]}",
          not _ok and any("injection" in str(r) for r in _rs))

# --- twins both directions ---
_shipped = ["How To Make Viral Faceless Videos", "Save $500 a month"]
check("twin hits exact", bool(_tw("How To Make Viral Faceless Videos",
                                  _shipped)))
check("twin hits case-variant",
      bool(_tw("how to make viral faceless videos", _shipped)))
check("twin spares stranger", not _tw("Bake sourdough in Lisbon",
                                      _shipped))
check("twin spares neighbor", not _tw("How To Make Viral Videos",
                                      _shipped))

# --- waste markers both directions ---
for _t in ["zxq wins", "qwq test", "blorpt proof", "ZXQ BLAH"]:
    check(f"waste flagged: {_t}", _w(_t))
check("waste spares clean", not _w("Save money with jars"))

# --- handshake both directions ---
_ok, _ = _hs(["\u092a\u0948\u0938\u0947 \u0915\u092e\u093e\u0913"],
             "hi-IN-SwaraNeural")
check("HI text + HI voice passes", bool(_ok))
_ok, _ = _hs(["\u092a\u0948\u0938\u0947 \u0915\u092e\u093e\u0913"],
             "kokoro-heart")
check("HI text + EN voice fails", not _ok)
_ok, _ = _hs(["Save money daily"], "hi-IN-SwaraNeural")
check("EN text + HI voice fails", not _ok)
_ok, _ = _hs(["Save money daily"], "kokoro-heart")
check("EN text + EN voice passes", bool(_ok))

# --- arithmetic shapes ---
import re as _re
_pat = re.compile(
    r"(?:\$[\d,]+[kKmM]?(?:\.\d+)?\s*(?:\/mo|per month|\/month"
    r"|a month|passive|profit|income|guarantee)"
    r"|(?:earned|made|netted|cleared|banked)\s+\$[\d,]+[kKmM]?)",
    re.IGNORECASE)
for _t in ["Make $5,000 per month now", "I earned $800 in 30 days",
           "$3k/mo passive autopilot"]:
    check(f"promise-figure caught: {_t[:30]}", bool(_pat.search(_t)))
for _t in ["Costs $27 once", "top 3 tools", "save $150 on groceries"]:
    check(f"non-promise spared: {_t[:30]}", not _pat.search(_t))

# --- shelf _clean both directions ---
check("shelf refuses salad", not _sc("asdf qwerty zxcv click now free"))
check("shelf refuses waste", not _sc("Save $500 passive income zxq monthly"))
check("shelf keeps viral", _sc("How To Make $47k Selling Templates Online"))

# --- display_fit bands ---
check("fit full", "full" in _df("x" * 40))
check("fit partial", "partial" in _df("x" * 60))
check("fit truncated", "truncated everywhere" in _df("x" * 80))

print("FAILURES:", fails if fails else "none — teeth hold under fire")
sys.exit(1 if fails else 0)
