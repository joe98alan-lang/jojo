"""The Arabic edition must not die on ONE vendor's rate window.

Why this file exists (measured 2026-11-04, Arabic ship attempt #2): the run
reached the fourth translation tier and Groq answered the plain half — then
three 429s inside one minute killed the tashkeel chunks, the tier dropped, and
the render aborted with "translation is down". Gemini, which had been healthy
enough to translate the same lines, was never asked for the vowels, because
only Groq could vocalize Arabic. Every faster tier had already THROWN AWAY a
usable bare translation for having no vowel marks — the one thing a second
call adds.

The law this pins:
  * a bare Arabic line is legal only as INPUT to the vocalizer, never as an
    answer (the full vowel bar still judges anything that ships);
  * the rescue tier asks the other vendor, and if it cannot vocalize, it
    returns None rather than a flat script;
  * a tier that cannot run costs ZERO requests (a spent or missing brain is
    not knocked on);
  * and a run that dies answers with a non-zero exit code, so no waiter can
    read "PIPELINE FAILED" as success (that lie cost the night).

Offline: every brain is faked. Nothing here touches the network or the ledgers.
Run: python test_arabic_rescue_tier.py
"""
import os
import sys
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


SRC = ["Open the door and send the ticket now.",
       "Save this for your next trip."]
# Dense marking is a fixture, not a pronunciation claim.
VOC = ["اِفْتَح الْبَاب وَارْسِل التَّذْكِرَة دِلْوَقْتِي",
       "اِحْفَظ دَه لِرِحْلَتْك الْجَايَة"]
SELECTIVE = ["اِفْتَح الْبَاب وَارْسِل التذكرة دلوقتي",
             "اِحْفَظ ده لرحلتك الجاية"]
# Same words, no vowels: speakable Arabic that the gate refuses to air.
BARE = ["افتح الباب وارسل التذكرة دلوقتي",
        "احفظ ده لرحلتك الجاية"]

import script_ai as sa  # noqa: E402


def _j(*lines):
    return "\n".join(lines)


print("\n[T1] the vowel bar: loose on the way in, sharp on the way out")
check("flat Arabic is still refused as an answer",
      sa._clean_tr(_j(*BARE), 2, "ar", src=SRC) is None)
check("flat Arabic is accepted as vocalizer INPUT",
      sa._clean_tr(_j(*BARE), 2, "ar", src=SRC, need_vowels=False) is not None)
check("vocalized Arabic clears the input door too",
      sa._clean_tr(_j(*VOC), 2, "ar", src=SRC,
                   need_vowels=False) is not None)
# need_vowels=False may ONLY relax the two vowel bars — never meaning.
_inv_src = ["Open the door."]
_inv_out = ["افتح الباب 45 دلوقتي"]
check("an invented number is refused even through the loose door",
      sa._clean_tr(_inv_out[0], 1, "ar", src=_inv_src,
                   need_vowels=False) is None)
check("a wrong line count is refused even through the loose door",
      sa._clean_tr(_j(*BARE), 3, "ar", src=SRC, need_vowels=False) is None)
check("English smuggled into the Arabic edition is still refused",
      sa._clean_tr("Open the ticket form and hit submit now please", 1, "ar",
                   src=["open it"], need_vowels=False) is None)
check("selective marks preserve Egyptian wording at the sharp door",
      sa._clean_tr(_j(*SELECTIVE), 2, "ar", src=SRC,
                   require_line_marks=True) == SELECTIVE)
_mixed = SELECTIVE[0] + "\n" + BARE[1]
check("the old total-count bar would accept this planted bare line",
      sa._clean_tr(_mixed, 2, "ar", src=SRC,
                   require_line_marks=False) is not None)
check("one marked line cannot smuggle a bare line past the sharp door",
      sa._clean_tr(_mixed, 2, "ar", src=SRC,
                   require_line_marks=True) is None)
check("the vocalizer cannot rewrite Egyptian wording as MSA",
      not sa._arabic_words_unchanged(
          BARE, ["اِفْتَح الْبَاب وَأُرْسِلُ التَّذْكِرَةَ الْآنَ",
                 "اِحْفَظ هٰذَا لِرِحْلَتِكَ الْقَادِمَة"]))
check("mark-only changes are accepted without rewriting the words",
      sa._arabic_words_unchanged(BARE, SELECTIVE))


# ---- faked brains -----------------------------------------------------------
class _FakeChat:
    def __init__(self, st, model):
        self._st = st
        self._model = model

    def send_message(self, prompt):
        self._st["calls"].append((self._model, prompt))
        _seq = self._st["per_model"].setdefault(self._model, 0)
        self._st["per_model"][self._model] = _seq + 1
        _replies = self._st["script"].get(self._model) or []
        if _seq >= len(_replies):
            raise AssertionError("asked a brain more times than the script")
        _r = _replies[_seq]
        if isinstance(_r, BaseException):
            raise _r
        return types.SimpleNamespace(text=_r)


class _FakeChats:
    def __init__(self, st):
        self._st = st

    def create(self, model=None, config=None):
        self._st["created"].append((model, config))
        return _FakeChat(self._st, model)


class _FakeClient:
    def __init__(self, api_key=None, **kw):
        self.chats = _FakeChips = _FakeChats(_FakeClient.ST)


def _run_tier(script, models=("gemini-a", "gemini-b"), spent=(),
              cached=None, has_key=True, lang="ar", texts=None):
    """Call the rescue tier with every brain faked; return (result, stats,
    banked)."""
    st = {"calls": [], "created": [], "per_model": {}, "script": script}
    _FakeClient.ST = st
    _saved = {}
    _mods = []
    try:
        for name in ("available", "api_key", "brain_spent", "note_call",
                     "note_quota", "tr_cache_get", "tr_cache_put", "MODELS"):
            _saved[name] = getattr(sa, name)
        _put = []
        sa.available = lambda: has_key
        sa.api_key = lambda: "fake-key"
        sa.brain_spent = lambda b: b in spent
        sa.note_call = lambda *a, **k: None
        sa.note_quota = lambda b, e: st.setdefault("quota", []).append(
            (b, str(e)[:40]))
        sa.tr_cache_get = lambda t, l: cached
        sa.tr_cache_put = lambda t, l, o: _put.append(o)
        sa.MODELS = list(models)
        # Fake the SDK only for the duration of the call.
        try:
            from google import genai as _real
            _saved["Client"] = _real.Client
            _real.Client = _FakeClient
            _mods.append(("attr", _real))
        except Exception:  # noqa: BLE001
            _pkg = types.ModuleType("google")
            _g = types.ModuleType("google.genai")
            _g.Client = _FakeClient
            _pkg.genai = _g
            _mods.append(("mod", _pkg, _g))
            sys.modules["google"] = _pkg
            sys.modules["google.genai"] = _g
        _out = sa.translate_gemini_twopass(texts if texts is not None
                                          else SRC, lang)
        return _out, st, _put
    finally:
        for _m in _mods:
            if _m[0] == "attr":
                _m[1].Client = _saved.pop("Client")
            else:
                sys.modules.pop("google", None)
                sys.modules.pop("google.genai", None)
        for _k, _v in _saved.items():
            if _k != "Client":
                setattr(sa, _k, _v)


print("\n[T2] the rescue tier wins where the Groq-only tier died")
_out, _st, _put = _run_tier({"gemini-a": [_j(*BARE), _j(*VOC)]})
check("a bare translation plus a vocalizer = an airable script",
      _out == VOC, str(_out))
check("exactly two requests were paid for it",
      len(_st["calls"]) == 2, str(len(_st["calls"])))
check("the second call is a selective diacritics ask, not a re-translation",
      "diacritics" in _st["calls"][1][1].lower()
      and "do not fully vowelise" in _st["calls"][1][1].lower(),
      _st["calls"][1][1][:100])
check("the ask forbids full vowelisation and formal case endings",
      "Do not fully vowelise" in _st["calls"][1][1]
      and "formal case endings" in _st["calls"][1][1],
      _st["calls"][1][1][:100])
check("and it is handed the bare lines it must vocalize",
      BARE[0] in _st["calls"][1][1], _st["calls"][1][1][:80])
check("the win is banked in the translation cache",
      len(_put) == 1 and _put[0] == VOC, str(_put))

print("\n[T3] a brain that refuses gets replaced, not retried")
_out2, _st2, _put2 = _run_tier({
    "gemini-a": [RuntimeError("429 RESOURCE_EXHAUSTED"), ""],
    "gemini-b": [_j(*BARE), _j(*VOC)]}, models=("gemini-a", "gemini-b"))
check("the healthy alias still delivers the edition", _out2 == VOC, str(_out2))
check("the storm was receipted against the alias that made it",
      any(q[0] == "gemini-a" and "429" in q[1]
          for q in _st2.get("quota", [])), str(_st2.get("quota")))
check("the dead alias got one ask, not a retry ladder",
      sum(1 for m, _p in _st2["calls"] if m == "gemini-a") == 1,
      str(_st2["calls"]))

print("\n[T4] the rescue tier never ships flat Arabic")
_flat, _stf, _putf = _run_tier({"gemini-a": [_j(*BARE), _j(*BARE)]})
check("a vocalizer that adds nothing returns nothing", _flat is None,
      str(_flat))
check("and nothing is banked", _putf == [], str(_putf))
_short, _sts, _puts = _run_tier({"gemini-a": [_j(*BARE), VOC[0]]})
check("a truncated vocalize (1 line for 2) is refused", _short is None,
      str(_short))
_bareline, _st_bare, _p_bare = _run_tier({
    "gemini-a": [_j(*BARE), SELECTIVE[0] + "\n" + BARE[1]]})
check("a partially marked vocalize is refused", _bareline is None,
      str(_bareline))
check("and the partially marked draft is not banked", _p_bare == [])
_rewrite, _st_rw, _p_rw = _run_tier({
    "gemini-a": [_j(*BARE),
                 "اِفْتَح الْبَاب وَأُرْسِلُ التَّذْكِرَةَ الْآنَ\n"
                 + SELECTIVE[1]]})
check("a vocalizer that rewrites Egyptian words is refused", _rewrite is None,
      str(_rewrite))
check("and its rewritten wording is not banked", _p_rw == [])
_only1, _st1, _p1 = _run_tier({"gemini-a": [RuntimeError("boom")]})
check("a brain that answers nothing at all returns None", _only1 is None)
check("every alias was asked once, then the tier gave up",
      len(_st1["calls"]) == 2, str(len(_st1["calls"])))

print("\n[T5] a tier that cannot run costs ZERO requests")
_h, _st_h, _p_h = _run_tier({"gemini-a": [_j(*BARE), _j(*VOC)]})
check("Arabic does go through when a brain answers", _h == VOC, str(_h))
_hi, _st_hi, _p_hi = _run_tier({}, lang="hi", texts=["Save this"])
check("Hindi is refused without a single request",
      _hi is None and _st_hi["calls"] == [], str(_st_hi["calls"]))
_k, _st_k, _pk = _run_tier({"gemini-a": [_j(*BARE), _j(*VOC)]},
                           has_key=False)
check("no key, no call, no cost", _k is None and _st_k["calls"] == [],
      str(_st_k["calls"]))
_s, _st_s, _ps = _run_tier({"gemini-a": [_j(*BARE), _j(*VOC)]},
                           spent=("gemini-a", "gemini-b"))
check("a vendor banked for the day is not knocked on",
      _s is None and _st_s["calls"] == [], str(_st_s["calls"]))
_c, _st_c, _pc = _run_tier({}, cached=VOC)
check("a cached answer is served with zero brains",
      _st_c["calls"] == [] and _c == VOC, str(_c))


print("\n[T6] the ladder asks the second brain after Groq dies")
_tts = open(os.path.join(BASE, "tts_engine.py"), encoding="utf-8").read()
check("the fifth tier is wired into the translation ladder",
      "translate_gemini_twopass" in _tts)
check("and it only fires when the earlier tiers came back empty",
      _tts.index("if not (_got and len(_got) == len(script)):\n"
                 "                # Fifth tier") > 0)
check("Groq's two-pass is still the tier before it",
      _tts.index("translate_groq_twopass") <
      _tts.index("translate_gemini_twopass"))

print("\n[T7] a run that dies says so out loud")
_m = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
check("the single-run CLI keeps the pipeline's answer",
      "_sres = asyncio.run(run_automation_pipeline(" in _m)
check("no video means a non-zero exit code",
      "if ship_exit_code(_sres," in _m
      and "def ship_exit_code(" in _m
      and "if res is None:\n            return 1" in _m)
check("and so does a video that was never uploaded (2026-11-04: a parked "
      "run exited 0)",
      'if asked_upload and str(status or "") != "shipped":\n            '
      "return 1" in _m)

if FAILS:
    print(f"\nARABIC RESCUE TIER: {len(FAILS)} FAIL -> {FAILS}")
    sys.exit(1)
print("\nARABIC RESCUE TIER: all green")
sys.exit(0)
