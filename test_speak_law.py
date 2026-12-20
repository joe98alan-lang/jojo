"""Speak law: AI glides raw, every other acronym keeps its spelling.
Offline. Run: python test_speak_law.py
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


from tts_engine import speak_words

check("AI passes raw",
      speak_words("AI tools pay") == "AI tools pay",
      repr(speak_words("AI tools pay")))
check("ROI still spelled",
      speak_words("The ROI wins").strip() == "The R, O, I, wins")
check("money still expanded",
      speak_words("50 dollars / 5 hours").strip() ==
      "fifty dollars per five hours")  # Q-2 number expansion (a0bb4bd):
      # digits speak as words; the old digit-preserving expectation
      # predates the deliberate feature (Phase-1-era bank).

print("FAILURES:", fails if fails else "none — speak law holds")
sys.exit(1 if fails else 0)
