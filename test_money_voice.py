"""Money-voice law (#117, owner order 2026-11-05 — "we need to shuffle and try
our luck at least"): the spoken money word is a coin the LINE flips, the
on-screen caption keeps its "$", and no other language inherits the slang.

Measured before writing it (scratch/money_asr.json, the free offline ear): our
own 258 script lines carry 539 "$" signs and every one of them left the mouth
as "dollars" (4 of 4 samples). The good-Shorts band mixes it. Views cannot see
the difference, so this is an ear fix and it is reported as one.

Offline, no synthesis, no network. Run: python test_money_voice.py
"""
import ast
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:110])
    if not cond:
        fails.append(name)


from tts_engine import speak_local, speak_words

MONEY_LINES = [
    "Find a $20 thrift dresser, finish it in 4 hours.",
    "I read the guide that shows this $20 dresser to a $250 flip.",
    "Charge $500 per client and keep the week light.",
    "The tool costs $19.90 a month, not $40.",
    "He makes $3k a month with 2 hours of work.",
    "She turned $0 into $10k in 90 days.",
    "Rent went up $200, the raise was $50.",
    "A $1,200 laptop and a $300 mic is the whole studio.",
    "Pay $4,500 for the course or $400 for the book.",
    "It earns $3M a year and nobody blinks.",
]

said_dollars = said_bucks = 0
for _l in MONEY_LINES:
    _s = speak_words(_l)
    check("no sign reaches the mouth: " + _l[:34], "$" not in _s, _s[:60])
    check("still a money sentence: " + _l[:34],
          ("dollar" in _s or "buck" in _s or re.search(r"\d| hundred", _s)),
          _s[:60])
    said_dollars += _s.count("dollars")
    said_bucks += _s.count("bucks")

check("the shuffle really mixes (both words appear)",
      said_dollars > 0 and said_bucks > 0,
      f"dollars={said_dollars} bucks={said_bucks}")
check("it is not a new habit in the other direction",
      min(said_dollars, said_bucks) >= 2,
      f"dollars={said_dollars} bucks={said_bucks}")

# Determinism: the coin is the line's own hash, so a cached take and a fresh
# render say the same thing forever. Same input -> same output, across two
# calls and across a copy of the text with different case.
_st = all(speak_words(_l) == speak_words(_l) for _l in MONEY_LINES)
check("the same line always sounds the same way", _st)
check("and re-running the whole batch cannot change the video",
      [speak_words(l) for l in MONEY_LINES]
      == [speak_words(l) for l in MONEY_LINES])

# The currency is never lost: the FIRST money mention of a line always names
# it, so a bare "$400" later in the same line can only be read one way.
_single = ["The tool costs $19.90 a month.", "He makes $3k a month.",
           "She earns $3M a year.", "Charge $500 today."]
check("a line's first money word is never dropped",
      all(("dollar" in speak_words(_l) or "buck" in speak_words(_l))
          for _l in _single), str([speak_words(l)[:40] for l in _single]))

# The sentence's own punctuation stays where the writer put it. (Proven
# defect: "$200," used to be read as the figure "200," and the money word
# landed after the comma — "went up two hundred, bucks the raise...".)
_rent = speak_words("Rent went up $200, the raise was nothing.")
check("a comma after a price is not eaten by the number",
      bool(re.search(r"hundred (?:dollars|bucks), the raise", _rent)),
      _rent[:80])
check("a decimal price still speaks",
      "nineteen point nine" in speak_words("The tool costs $19.90 a month."),
      speak_words("The tool costs $19.90 a month.")[:70])

# Nothing else in the sentence moves: percentages, other currencies, and the
# plain-text path (a script that already spells "dollars") are untouched.
check("euros and pounds keep their names",
      "euros" in speak_words("€200 and £300")
      and "pounds" in speak_words("€200 and £300")
      and "bucks" not in speak_words("€200 and £300"))
check("percent is still percent",
      "percent" in speak_words("15% of the class"))
check("a written-out line is not touched by the coin",
      speak_words("50 dollars / 5 hours").strip()
      == "fifty dollars per five hours")

# Other languages never inherit the slang: they have their own tongues.
check("arabic keeps its own money word",
      "bucks" not in speak_local("$200", "ar")
      and "dollars" not in speak_local("$200", "ar"),
      speak_local("$200", "ar")[:60])
for _lg, _txt in (("es", "$200"), ("hi", "$200")):
    check(f"{_lg} keeps its own money word",
          "bucks" not in speak_local(_txt, _lg),
          speak_local(_txt, _lg)[:60])

# The eye: captions are built from the script, not from this function, so the
# screen still shows "$200" while the mouth says something else.
_ve = open(os.path.join(BASE, "video_engine.py"), encoding="utf-8").read()
check("the caption builder never sees the coin",
      "speak_words" not in _ve and "speak_local" not in _ve)
check("the caption builder is fed the script lines",
      "def render_captions_ass(script" in _ve)

# Views promise: no teeth. The money word must not reach the gate that parks,
# and must not be scored anywhere. Prose is not a gate: the file documents its
# teeth by quoting the lines they refuse, and 2026-12-17's source_echo negative
# controls quote a sentence about what an editor charges. So the reading drops
# comments AND docstrings, and keeps every byte of executable code -- which is
# planted below, because a filter that swallows the code is how this check would
# go quietly green.
def _code_lines(src):
    """The lines of `src` that a Python program could execute."""
    _drop = set()
    try:
        _tree = ast.parse(src)
        for _n in ast.walk(_tree):
            if not isinstance(_n, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                   ast.AsyncFunctionDef)):
                continue
            _b = getattr(_n, "body", [])
            if (_b and isinstance(_b[0], ast.Expr)
                    and isinstance(_b[0].value, ast.Constant)
                    and isinstance(_b[0].value.value, str)):
                _drop.update(range(_b[0].lineno, _b[0].end_lineno + 1))
    except SyntaxError:
        return [l for l in src.splitlines() if not l.lstrip().startswith("#")]
    return [l for i, l in enumerate(src.splitlines(), 1)
            if i not in _drop and not l.lstrip().startswith("#")]


_qg_code = _code_lines(open(os.path.join(BASE, "quality_gate.py"),
                            encoding="utf-8").read())
check("the money word is not a gate (zero views case, unchanged)",
      not any(("bucks" in l or "dollars" in l) for l in _qg_code),
      next((l for l in _qg_code if "bucks" in l or "dollars" in l), ""))
check("PLANTED: prose is excluded, but money in the code still fails it",
      "dollars" not in "".join(_code_lines(
          'def f():\n    """the editor charges 40 dollars"""\n'
          '    return 1\n'))
      and any("bucks" in l for l in _code_lines('def g():\n    """doc"""\n'
                                                '    return "bucks"\n')),
      _code_lines('def f():\n    """dollars"""\n    return "bucks"\n'))
_tg = open(os.path.join(BASE, "tts_engine.py"), encoding="utf-8").read()
_coin_src = _tg.split("def _money_coin")[1].split("def speak_words")[0]
check("no dice are rolled: the coin imports no randomness",
      "import random" not in _coin_src and "random." not in _coin_src,
      _coin_src[:60])
from tts_engine import _money_coin
check("the coin is the words, not the clock or the counter",
      _money_coin("  $200 a month ") == _money_coin("$200 A MONTH"))

print("FAILURES:", fails if fails else "none — the mouth varies, the screen holds")
sys.exit(1 if fails else 0)
