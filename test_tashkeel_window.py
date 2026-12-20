"""The Arabic tier must SLEEP the window the vendor named, not a guess.

Why this file exists (measured 2026-11-04, Arabic ship attempt #3): Groq
vocalized the first three lines, then said, in its own words, "answers again
in 3m15s" and "7m31s". The tier slept at most 60 seconds, retried into the
same closed door, dropped the tier and the render aborted with "translation is
down". Three nights of Arabic failures, all dying on that one 60s cap — while
the script was ONE WAIT from shipping.

The law this pins:
  * a rate limit is waited out for the window the VENDOR named (its prose
    clock, not a guess), and the sleep is counted as waiting rather than
    working — it does not spend the tier's API budget;
  * a window this run cannot afford (longer than its sleep budget) stops the
    tier LOUDLY and leaves the next brain a fresh clock;
  * a brain that is already spent is not knocked on, because every knock on
    a rate-limited model writes a fresh hour into the cage — the run re-arms
    its own freeze;
  * and a tier that abstains says why out loud. Silence is what made
    "translation is down" unreadable.

Offline: the vendor is faked and no real second is ever slept.
Run: python test_tashkeel_window.py
"""
import io
import os
import re
import sys
import time
import types

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"

FAILS = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        FAILS.append(name)


import script_ai as sa  # noqa: E402

EN = ["Why a $20 dresser can become a $250 piece.",
      "The guide shows the flip after a weekend.",
      "Pull every loose staple in 30 seconds.",
      "Sand the frame with 120-grit paper.",
      "Prime it and wait 30 minutes.",
      "Paint two matte coats.",
      "Four hours total, ready to sell.",
      "Save this for your next run."]
# The Arabic keeps the money and the counts as DIGITS (Arabic-Indic), the
# way the real run did. Written as word-phrases instead, the validator's
# number guard — correctly — refuses the draft for a figure the fake never
# stated, and this file would be measuring its own fixtures instead of the
# wait law it exists to pin.
BARE = ["ليهرف ٢٠ دُولَرَةً تَصير ٢٥٠ دُولَر.",
        "الدليل يوري الصفقة بعد أسبوع.",
        "شيل كل دبوس في ٣٠ ثانية.",
        "سنفر الإطار بورقة ١٢٠.",
        "ادهنه بالأساس واستنى ٣٠ دقيقة.",
        "الدهان مرتين.",
        "أربع ساعات ومجهز للبيع.",
        "احفظ دي لرحلتك الجاية."]
# Dense tashkeel, what the vocalizer is paid for.
VOC = ["لِيهَرَفَ ٢٠ دُولَرَةً تَصِيرُ ٢٥٠ دُولَر.",
       "الْدَلِيلُ يُورِي الصَّفْقَةْ بَعْدَ أُسْبُوع.",
       "شِيلْ كُلْ دَبُّوسْ فِي ٣٠ ثَانِيَةْ.",
       "سِنْفِرْ الإطَارْ بِوَرَقَةْ ١٢٠.",
       "ادْهَنْهْ بِالأَسَاسْ وَاسْتِنَّى ٣٠ دَقِيقَةْ.",
       "الدِهَانْ مَرَّتَيْنِ.",
       "أَرْبَعْ سَاعَاتْ وَمُجَهَّزْ لِلْبِيعْ.",
       "احْفِظْ دِي لِرِحْلَتْكْ الْجَايَة"]


class RateLimitError(Exception):
    """Named like the SDK's own class: the tier reads the class name."""


class _FakeCompletions:
    def __init__(self, st):
        self._st = st

    def create(self, model=None, messages=None, temperature=None,
               max_tokens=None, timeout=None):
        self._st["asks"].append(messages[0]["content"])
        self._st["models"].append(model)
        n = len(self._st["asks"])
        for _rule in self._st["rules"]:
            if _rule["at"] == n:
                if _rule.get("raise"):
                    raise _rule["raise"]
                return types.SimpleNamespace(
                    choices=[types.SimpleNamespace(
                        message=types.SimpleNamespace(
                            content=_rule["text"]))])
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(
                content=self._st["default"]))])


class _FakeGroq:
    def __init__(self, *a, **k):
        self.chat = types.SimpleNamespace(
            completions=_FakeCompletions(_FakeGroq.ST))


def _run_tier(rules, default="", spent=(), sleeps=None):
    """Drive translate_groq_twopass with a faked vendor and no real sleeping.

    `spent` is either a collection of brain names or a callable, so a test
    can make the vendor become spent MID-tier (the storm landing between
    asks) rather than only before it starts.
    """
    st = {"asks": [], "models": [], "rules": rules, "default": default}
    _FakeGroq.ST = st
    _spent = spent if callable(spent) else (lambda b, _s=spent: b in _s)
    _saved = {}
    _real_time_sleep = time.sleep
    # The tier refuses to run on a machine with no Groq key -- the correct
    # behaviour for a render, and the reason every W block here read "0 asks"
    # inside the sale copy while passing in the factory (measured 2026-11-04):
    # the check was reading the folder's .env, not the code. The vendor class
    # is faked below, so this key is a password to an empty room -- nothing
    # can leave this machine.
    _had_key = os.environ.get("GROQ_API_KEY")
    os.environ["GROQ_API_KEY"] = "offline-fake-key-for-a-faked-vendor"
    try:
        for name in ("brain_spent", "note_call", "note_quota",
                     "tr_cache_get", "tr_cache_put"):
            _saved[name] = getattr(sa, name)
        sa.brain_spent = _spent
        sa.note_call = lambda *a, **k: None
        sa.note_quota = lambda *a, **k: None
        sa.tr_cache_get = lambda t, l: None
        sa.tr_cache_put = lambda t, l, o: None
        sa.BRAIN_WAIT_S = 0.0
        import groq as _g
        _saved["Groq"] = _g.Groq
        _g.Groq = _FakeGroq

        def _fake_sleep(secs):
            (sleeps if sleeps is not None else []).append(float(secs))

        time.sleep = _fake_sleep
        out = sa.translate_groq_twopass(EN, "ar")
        return out, st, float(sa.BRAIN_WAIT_S)
    finally:
        time.sleep = _real_time_sleep
        if _had_key is None:
            os.environ.pop("GROQ_API_KEY", None)
        else:
            os.environ["GROQ_API_KEY"] = _had_key
        try:
            import groq as _g
            if "Groq" in _saved:
                _g.Groq = _saved["Groq"]
        except Exception:  # noqa: BLE001
            pass
        sa.BRAIN_WAIT_S = 0.0
        for _k, _v in _saved.items():
            if _k != "Groq":
                setattr(sa, _k, _v)


def _ask(n, text=None, err=None):
    _r = {"at": n}
    if err is not None:
        _r["raise"] = err
    else:
        _r["text"] = text
    return _r


_num = re.compile(r"^(\d+)\.")


def _plain_lines():
    return "\n".join(f"{i + 1}. {t}" for i, t in enumerate(BARE))


print("\n[W1] the vendor's own clock is the sleep, not a guess")
# ask 1 = plain pass, ask 2 = first tashkeel chunk (429 for 3m15s),
# ask 3 = the same chunk answered after the wait.
_slept = []
_out, _st, _wait = _run_tier([
    _ask(1, _plain_lines()),
    _ask(2, err=RateLimitError(
        "Error code: 429 - Rate limit reached for model "
        "`openai/gpt-oss-120b`. Please try again in 3m15.4s")),
    _ask(3, "\n".join(VOC[:3])),
    _ask(4, "\n".join(VOC[3:6])),
    _ask(5, "\n".join(VOC[6:])),
], default="\n".join(VOC[:3]), sleeps=_slept)
check("a 3m15s window sleeps 3m15s, not 60s",
      _slept and _slept[0] >= 195, str(_slept))
check("the waited seconds are counted as waiting, not working",
      _wait >= 195, str(_wait))
check("and the tier survives the wait to vocalize the rest",
      _out is not None and len(_out) == len(EN), str(_out)[:80])
check("every line it returns carries vowels",
      all(any("\u064b" <= c <= "\u0652" for c in ln) for ln in (_out or [])),
      str(_out)[:80])
check("the vendor was asked 5 times (1 plain + 3 chunks + 1 retry)",
      len(_st["asks"]) == 5, str(len(_st["asks"])))

print("\n[W1b] selective marking never licenses a rewritten line")
_prompts = _st["asks"][1]
check("the vocalizer is not ordered to mark every word",
      "do not fully vowelise" in _prompts.lower()
      and "keep every word" in _prompts.lower(), _prompts[:110])
_changed = list(VOC)
_changed[0] = _changed[0].replace("دُولَرَةً", "دُولَر")
_bad, _bst, _bw = _run_tier([
    _ask(1, _plain_lines()),
    _ask(2, "\n".join(_changed[:3])),
    _ask(3, "\n".join(VOC[3:6])),
    _ask(4, "\n".join(VOC[6:])),
])
check("a changed Egyptian word fails the whole tier", _bad is None, str(_bad)[:80])
check("the changed chunk was not hidden by its mark count",
      len(_bst["asks"]) >= 2, str(len(_bst["asks"])))

print("\n[W2] a window this run cannot afford stops the tier — loudly")
_buf = io.StringIO()
_old = sys.stdout
_slept2 = []
try:
    sys.stdout = _buf
    # 4h53m is a daily window: no sleep budget on earth covers it.
    _out2, _st2, _w2 = _run_tier([
        _ask(1, _plain_lines()),
        _ask(2, err=RateLimitError(
            "Error code: 429 - Please try again in 4h53m3.5s")),
    ], default="", sleeps=_slept2)
finally:
    sys.stdout = _old
_txt = _buf.getvalue()
check("it does not sleep four hours", _slept2 == [], str(_slept2))
check("it says the window and that the next brain gets it",
      "next brain" in _txt, _txt[-160:])
check("it returns nothing rather than a flat script", _out2 is None)

print("\n[W3] a spent brain is not knocked on (the self-rearming cage)")
_buf2 = io.StringIO()
_old2 = sys.stdout
_looks = [0]


def _spent_after_two_looks(_b):
    # The vendor looks healthy for the plain pass and the first chunk, then
    # the storm lands and the cage closes mid-tier.
    _looks[0] += 1
    return _looks[0] > 2


try:
    sys.stdout = _buf2
    _out3, _st3, _w3 = _run_tier([
        _ask(1, _plain_lines()),
        _ask(2, "\n".join(VOC[:3])),
    ], default="\n".join(VOC[:3]), spent=_spent_after_two_looks)
finally:
    sys.stdout = _old2
_txt3 = _buf2.getvalue()
check("the tier stopped asking once the vendor was spent",
      len(_st3["asks"]) == 2, str(len(_st3["asks"])))
check("and it printed the stop instead of failing in silence",
      "is spent" in _txt3, _txt3[-200:])
check("nothing flat leaves the tier", _out3 is None, str(_out3)[:80])

print("\n[W4] an abstaining tier always says why")
_saved = {}
_buf3 = io.StringIO()
try:
    for k in ("available", "api_key", "brain_spent", "note_call",
              "note_quota", "tr_cache_get", "MODELS"):
        _saved[k] = getattr(sa, k)
    sa.available = lambda: False
    sa.brain_spent = lambda b: True
    sa.note_call = lambda *a, **k: None
    sa.note_quota = lambda *a, **k: None
    sa.tr_cache_get = lambda t, l: None
    sa.MODELS = ["gemini-x", "gemini-y"]
    sys.stdout = _buf3
    _r5 = sa.translate_gemini_twopass(EN, "ar")
finally:
    sys.stdout = _old
    for k, v in _saved.items():
        setattr(sa, k, v)
check("no key is named out loud", "no Gemini key" in _buf3.getvalue(),
      _buf3.getvalue()[-160:])
check("and nothing ships from a tier that abstained", _r5 is None)

_saved2 = {}
_buf4 = io.StringIO()
try:
    for k in ("available", "api_key", "brain_spent", "note_call",
              "note_quota", "tr_cache_get", "tr_cache_put", "MODELS"):
        _saved2[k] = getattr(sa, k)
    sa.available = lambda: True
    sa.api_key = lambda: "fake"
    sa.brain_spent = lambda b: True
    sa.note_call = lambda *a, **k: None
    sa.note_quota = lambda *a, **k: None
    sa.tr_cache_get = lambda t, l: None
    sa.tr_cache_put = lambda t, l, o: None
    sa.MODELS = ["gemini-x", "gemini-y"]
    sys.stdout = _buf4
    _r6 = sa.translate_gemini_twopass(EN, "ar")
finally:
    sys.stdout = _old
    for k, v in _saved2.items():
        setattr(sa, k, v)
check("aliases banked for the day are named, with the knocks saved",
      "banked" in _buf4.getvalue() and "knocks saved" in _buf4.getvalue(),
      _buf4.getvalue()[-200:])

print("\n[W5] the clock reading that makes any of this possible")
check("Groq's 3m15.4s prose becomes 195 seconds",
      sa._retry_secs(RateLimitError("Please try again in 3m15.4s")) == 195,
      str(sa._retry_secs(RateLimitError("Please try again in 3m15.4s"))))
check("7m31s becomes 451",
      sa._retry_secs(RateLimitError("Please try again in 7m31s")) == 451)
check("and a leading number is never read as the whole window",
      sa._retry_secs(RateLimitError("try again in 6m49.551s")) == 409,
      str(sa._retry_secs(RateLimitError("try again in 6m49.551s"))))

print("\n[W6] a day with no tokens left is ONE MODEL'S day, not the key's")
# Measured 2026-11-04 04:47, live on the owner's key: gpt-oss-120b refused
# "on tokens per day (TPD): Limit 200000, Used 199521, Requested 1889" while
# openai/gpt-oss-20b answered the SAME Arabic in 1,060 tokens and allam-2-7b
# answered it in 334. The tier knew one name and called that "translation is
# down".
_day429 = ("Error code: 429 - {'error': {'message': 'Rate limit reached for "
           "model `openai/gpt-oss-120b` on tokens per day (TPD): Limit "
           "200000, Used 199521, Requested 1889. Please try again in "
           "10m9.12s'}}")
_slept6 = []
_buf6 = io.StringIO()
_old6 = sys.stdout
try:
    sys.stdout = _buf6
    _out6, _st6, _w6 = _run_tier([
        _ask(1, _plain_lines()),
        _ask(2, err=RateLimitError(_day429)),
        _ask(3, "\n".join(VOC[:3])),
        _ask(4, "\n".join(VOC[3:6])),
        _ask(5, "\n".join(VOC[6:])),
    ], default="\n".join(VOC[:3]), sleeps=_slept6)
finally:
    sys.stdout = _old6
_txt6 = _buf6.getvalue()
check("the day refusal moves to the next model",
      "moving to openai/gpt-oss-20b" in _txt6, _txt6[-200:])
check("and does not sit out the rolling wait it no longer needs",
      _slept6 == [], str(_slept6))
check("the asks after the move go to the new model",
      _st6["models"][2] == "openai/gpt-oss-20b", str(_st6["models"]))
check("the edition still comes home",
      _out6 is not None and len(_out6) == len(EN), str(_out6)[:80])

print("\n[W6b] when the key's own shelf is empty, the vendor's clock wins")
# Three models, all owing a day: the last refusal has nobody left to hand
# the script to, so the tier sleeps the ten minutes Groq named — the door
# does roll open, it just rolls slowly.
_slept6b = []
_out6b, _st6b, _w6b = _run_tier([
    _ask(1, _plain_lines()),
    _ask(2, err=RateLimitError(_day429)),
    _ask(3, err=RateLimitError(_day429)),
    _ask(4, err=RateLimitError(_day429)),
    _ask(5, "\n".join(VOC[:3])),
    _ask(6, "\n".join(VOC[3:6])),
    _ask(7, "\n".join(VOC[6:])),
], default="\n".join(VOC[:3]), sleeps=_slept6b)
check("the last model is waited out, not dropped",
      _slept6b and _slept6b[-1] >= 609, str(_slept6b))
check("and the tier tried the whole shelf",
      len(_st6b["models"]) >= 4, str(_st6b["models"]))

print("\n[W6c] a per-minute window is still a wait, never a write-off")
# The shape the day check must NOT match: Groq's rpm/tpm refusal.
_slept6c = []
_out6c, _st6c, _w6c = _run_tier([
    _ask(1, _plain_lines()),
    _ask(2, err=RateLimitError(
        "Error code: 429 - Rate limit reached for model "
        "`openai/gpt-oss-120b` in organization `org_x` with limits: rpm "
        "`6`, tpm `8000`. Please try again in 41.2s")),
    _ask(3, "\n".join(VOC[:3])),
    _ask(4, "\n".join(VOC[3:6])),
    _ask(5, "\n".join(VOC[6:])),
], default="\n".join(VOC[:3]), sleeps=_slept6c)
check("a 41-second per-minute pause is slept, not rotated",
      _slept6c and 41 <= _slept6c[0] <= 60, str(_slept6c))
check("and no model was named dead",
      _st6c["models"][1] == _st6c["models"][2], str(_st6c["models"][:4]))

print("\n[W7] the bank never outlives the clock the vendor spelled out")
import pathlib as _plW7
import tempfile as _tfW7
_tmpdir = _tfW7.mkdtemp(prefix="jojo_quota_")
_saved_q = sa._quota_path
try:
    sa._quota_path = lambda: _plW7.Path(_tmpdir) / ".brain_quota.json"

    def _bank(_msg):
        import json as _jj
        _qp = _plW7.Path(_tmpdir) / ".brain_quota.json"
        if _qp.exists():
            _qp.unlink()
        sa.note_quota("groq", RateLimitError(_msg))
        try:
            return _jj.loads(_qp.read_text(encoding="utf-8")
                             or "{}").get("groq") or {}
        except Exception:  # noqa: BLE001
            return {}

    # (a) the ten-minute rolling window: bank the TEN MINUTES.
    _e = _bank("Error code: 429 - on tokens per day (TPD): Limit 200000, "
               "Used 199521, Requested 1889. Please try again in 10m9.12s")
    check("a named ten-minute wait banks ten minutes, not an hour",
          600 <= int(_e.get("secs") or 0) <= 700, str(_e.get("secs")))
    # (b) the 2026-11-03 sliver: 44 tokens free, a 3-minute instalment of a
    #     dead day — the hour bank must survive, or the run knocks every
    #     four minutes and re-arms the cage that locks the other brain.
    _e2 = _bank("Error code: 429 - on tokens per day (TPD): Limit 200000, "
                "Used 199956, Requested 511. Please try again in 3m21.744s")
    check("a sliver-shaped day still rests the hour (the loop guard)",
          int(_e2.get("secs") or 0) == sa.SPENT_DAY_REST_SEC,
          str(_e2.get("secs")))
    # (c) the receipt that made this readable: the vendor's own clock and a
    #     long enough WHY both survive on disk.
    check("the bank records the clock it was given",
          int(_e.get("clock") or 0) >= 609, str(_e.get("clock")))
    _e3 = _bank("429 RESOURCE_EXHAUSTED. You exceeded your current quota, "
                "please check your plan and billing details. " + "x" * 400)
    check("and keeps enough of the message to audit",
          len(str(_e3.get("why") or "")) > 200,
          str(len(str(_e3.get("why") or ""))))
finally:
    sa._quota_path = _saved_q

print("\n[W8] a refusal that names one model is written about one model")
# The tier rotates because Groq keeps a daily ceiling PER MODEL (measured
# 2026-11-04: gpt-oss-120b at 199,521/200,000 while gpt-oss-20b and
# allam-2-7b answered the same Arabic call on the same key in the same
# minute). The rotation only earns anything if the ledger that follows the
# refusal leaves those doors open. It used not to: the tier banked under
# "groq/ar", `_vendor_of` turned that into the whole Groq account, and the
# next tier woke up to a key the vendor had never declared dead.
_tmpdir8 = _tfW7.mkdtemp(prefix="jojo_quota8_")
_saved_q8 = sa._quota_path
try:
    _qp8 = _plW7.Path(_tmpdir8) / ".brain_quota.json"
    sa._quota_path = lambda: _qp8
    # The live vendor cage is a separate instrument (the failure ledger's
    # 3-hits freeze); this section is about what the QUOTA ledger says.
    _saved_vf8 = sa._vendor_frozen
    sa._vendor_frozen = lambda b: False
    import json as _J8

    def _ledger(_msg, _brain):
        if _qp8.exists():
            _qp8.unlink()
        sa.note_quota(_brain, RateLimitError(_msg))
        try:
            return _J8.loads(_qp8.read_text(encoding="utf-8") or "{}")
        except Exception:  # noqa: BLE001
            return {}

    _DAY = ("Error code: 429 - Rate limit reached for model "
            "`openai/gpt-oss-120b` on tokens per day (TPD): Limit 200000, "
            "Used 199521, Requested 1889. Please try again in 10m9.12s")
    _l8 = _ledger(_DAY, "openai/gpt-oss-120b")
    check("the model that filled is banked",
          "openai/gpt-oss-120b" in _l8, str(list(_l8)))
    check("and the account it lives on is NOT written off",
          "openai" not in _l8 and "groq" not in _l8, str(list(_l8)))
    check("so the sibling on the same key is still callable",
          sa.brain_spent("openai/gpt-oss-20b") is False,
          str(_l8))
    check("while the filled model itself is honestly spent",
          sa.brain_spent("openai/gpt-oss-120b") is True)
    # The other shape, unchanged: a key-wide Google refusal names no model
    # and really does silence every alias under the key.
    _KEY = ("429 RESOURCE_EXHAUSTED. 'gemini-3.5-flash' — You exceeded your "
            "current quota, please check your plan and billing details.")
    _l8b = _ledger(_KEY, "gemini/gemini-3.5-flash")
    check("a key-wide refusal still banks the account",
          "gemini" in _l8b, str(list(_l8b)))
    check("and the alias that never answered is skipped too",
          sa.brain_spent("gemini/gemini-flash-latest") is True, str(_l8b))
    # The tier's own bookkeeping: the refusal is recorded against the model
    # it was asking, so a rotation cannot re-knock the dead one.
    _src8 = open("script_ai.py", encoding="utf-8").read()
    _lane = _src8.split("def translate_groq_twopass", 1)[-1].split(
        "def translate_gemini", 1)[0]
    check("the tashkeel tier banks the model it asked",
          "note_quota(_model, _eA)" in _lane
          and "note_quota(f" not in _lane, _lane.count("note_quota"))
finally:
    sa._quota_path = _saved_q8
    sa._vendor_frozen = _saved_vf8

if FAILS:
    print(f"\nTASHKEEL WINDOW: {len(FAILS)} FAIL -> {FAILS}")
    sys.exit(1)
print("\nTASHKEEL WINDOW: all green")
sys.exit(0)
