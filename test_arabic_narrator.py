"""Guard: an Arabic video is never narrated by a mouth that cannot speak it.

Measured 2026-11-03: the ElevenLabs key on this laptop owned 22 voices and
not one was labelled Arabic. The dropdown said "Arabic Female - Eleven (free
key)", the code believed it, and every Arabic render went out through Sarah --
an American premade reading Arabic script. The API returned 200 OK every
time, so nothing printed. That is the sound the owner called trash, and it is
the reason this file exists: the account's own voice list is now the only
thing the lane trusts, and the dialect the product sells (Egyptian) is part
of the question.

Every check below runs against a SIMULATED account, so the rule is proven
whether or not the key in .env happens to own an Arabic voice today.

Run: python test_arabic_narrator.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

import tts_engine as t  # noqa: E402

fails = []


def check(name, cond, detail=""):
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)


# The three accounts this lane has to tell apart, in the shape the real
# GET /v1/voices returns them (Hassan B. is this key's actual answer today).
ENGLISH_ONLY = {
    "EXAVITQu4vr4xnSDxMaL": "en american young adult woman with a confident "
                            "and warm, mature quality",
    "CwhRBWXzGAHq8TQ4Fs17": "en american easy going and perfect for casual "
                            "conversations",
}
MSA_ONLY = dict(ENGLISH_ONLY, **{
    "fdAuK2EvQlttApnrJPMx": "ar modern standard a male arabic-speaking "
                            "voice, approximately 40 years old",
})
EGYPTIAN = dict(MSA_ONLY, **{
    "zzEgyptVoice0001": "ar egyptian a warm cairo female voice",
})


def _simulate(labels: dict):
    """Point the pool and its labels at a made-up account."""
    _pool = list(labels)
    orig_pool, orig_lab = t._eleven_pool, dict(t._ELEVEN_LABELS)
    t._eleven_pool = lambda: _pool
    t._ELEVEN_LABELS.clear()
    t._ELEVEN_LABELS.update(labels)
    return orig_pool, orig_lab


def _restore(orig_pool, orig_lab):
    t._eleven_pool = orig_pool
    t._ELEVEN_LABELS.clear()
    t._ELEVEN_LABELS.update(orig_lab)


print("== what the account actually says about its voices ==")
check("an English premade is not mistaken for Arabic",
      not t._label_is_arabic(t._label_text(
          {"labels": {"language": "en", "accent": "american"},
           "description": "young adult woman"})))
check("the real Hassan B. record IS recognised as Arabic",
      t._label_is_arabic(t._label_text(
          {"labels": {"language": "ar", "accent": "modern standard",
                      "gender": "male"},
           "description": "a male arabic-speaking voice"})))
check("and a two-letter code is matched whole, not inside another word",
      not t._label_is_arabic("en chinese; armenian talk"))

print("== the dialect question ==")
op, ol = _simulate(ENGLISH_ONLY)
vid, why = t.eleven_has_arabic("egyptian")
check("an English-only account narrates nothing", vid == "", why[:60])
_t = t.arabic_voice_decision("eleven-arabic", "egyptian")
check("so the Egyptian edition goes to the free Egyptian mouth",
      _t[0] == "ar-EG-SalmaNeural" and bool(_t[1]), str(_t)[:80])
check("and that mouth really speaks Arabic (it cannot return an English "
      "voice)",
      _t[0] in t.EDGE_VOICES and t.VOICE_LANG.get(_t[0]) == "ar", _t[0])
_restore(op, ol)

op, ol = _simulate(MSA_ONLY)
vid, why = t.eleven_has_arabic("")
check("this key today does own one Arabic voice",
      vid == "fdAuK2EvQlttApnrJPMx", f"{vid} | {why[:50]}")
vid2, why2 = t.eleven_has_arabic("egyptian")
check("but none of them speaks the Egyptian dialect the product sells",
      vid2 == "", why2[:70])
_t = t.arabic_voice_decision("eleven-arabic", "egyptian")
check("so an Egyptian render still uses ar-EG, with the reason printed",
      _t[0] == "ar-EG-SalmaNeural" and "none speaks egyptian" in _t[1],
      _t[1][:80])
_t = t.arabic_voice_decision("eleven-arabic", "")
check("while an MSA edition uses Hassan B., because it is allowed to",
      _t[0] == "eleven-arabic" and "matching voice" in _t[1], _t[1][:70])
_restore(op, ol)

op, ol = _simulate(EGYPTIAN)
_t = t.arabic_voice_decision("eleven-arabic", "egyptian")
check("add an Egyptian voice to the account and the lane switches to it "
      "by itself", _t[0] == "eleven-arabic", _t[1][:70])
vid, _ = t.eleven_has_arabic("egyptian")
check("and it picks the Egyptian one, not the first Arabic one it saw",
      vid == "zzEgyptVoice0001", vid)
_restore(op, ol)

print("== the gate reads the tongue, not just the letters ==")
# Picking an Egyptian mouth is half the job: an Egyptian voice reading a
# newspaper sentence is still a newspaper. Measured 2026-11-03 on the first
# Arabic edition -- the gate computed arabic_dialect, wrote "MSA", marked it
# ok=True and the video shipped in a tongue nobody asked for, because the
# check's MSA column was هل/هذا plus على/في/من: three prepositions that stand
# in nearly every Arabic sentence, Egyptian included, so the tooth could only
# ever call a real Egyptian script "mixed dialects" and bless a flat MSA one.
import quality_gate as qg
os.environ["AR_DIALECT"] = "egyptian"
_EG = ["ازاي الخدمات دي بتشتغل فعلا؟ عايز أقولك، مش صعب.",
       "التذكرة دي بكام؟ هويدفع سنتين بس، أوي رخيص.",
       "اول حاجة، افتح الحساب ده ودوس Support، اللي هو المساعدة.",
       "بعد كده اختار نوع المشكلة، هيقولك ارفع صورة، ارفعها دلوقتي.",
       "الساعة دي بقت عندك، وهتلاقي الرد، كده تمام.",
       "لو مش فاهم، ابعت تاني، مش هياخد وقت.",
       "ده اللي بيحصل فعلا، الناس اللي بتشتغل كده بيوصلوا أسرع.",
       "احفظ الفيديو ده، وهنشغل حاجة تانية أوي."]
_MSA = ["هل تعلم ان هذه الخدمة تعمل يوميا؟ يجب الانتظار.",
        "كم تكلفة التذكرة؟ انها تدفع الرسوم الشهرية.",
        "اولا، افتح هذا الحساب ثم اضغط على زر المساعدة.",
        "بعد ذلك، اختر نوع المشكلة وارفع الصورة المطلوبة.",
        "هذا هو الوقت الذي تحتاج اليه النتيجة.",
        "ان لم تفهم، ارسل طلبا اخر ولن يستغرق طويلا.",
        "هذا ما يحدث فعلا، الاشخاص الذين يعملون هكذا ينجحون.",
        "احفظ هذا الفيديو، سننشر شيئا اخرا."]
_okEG, _detEG = qg._dialect_tooth(_EG)
check("a genuinely Egyptian script passes and says which tongue it saw",
      _okEG and _detEG.startswith("Egyptian"), f"{_okEG} | {_detEG[:60]}")
_okMSA, _detMSA = qg._dialect_tooth(_MSA)
check("the MSA script that actually shipped this week is refused",
      not _okMSA and "MSA" in _detMSA, f"{_okMSA} | {_detMSA[:70]}")
os.environ["AR_DIALECT"] = "msa"
_okBack, _detBack = qg._dialect_tooth(_MSA)
check("and when the owner really asks for MSA, MSA is what passes",
      _okBack, _detBack[:60])
os.environ["AR_DIALECT"] = "egyptian"
check("an Egyptian script is never mistaken for a Levantine one",
      not qg._dialect_tooth(["بدك تشتري هيك؟ عنجد شو رأيك؟ بكرا هلق"])[0])

# The other half of the bug: the four Arabic results were written to
# globals()["teeth"] while evaluate() reads a LOCAL `teeth`, so no Arabic
# check could ever appear in `failed`. This is the only test that proves the
# wire, by running the full gate on an MSA script and asking for the verdict.
_script = [{"section": s, "text": t} for s, t in zip(
    ["hook", "method", "step", "step", "step", "step", "proof", "cta"], _MSA)]
_rep = qg.evaluate(_script, [], [], "output/__dialect_test__.mp4",
                   voice="ar-EG-SalmaNeural", niche="Business",
                   topic="24:7 Online Business Support With GoDaddy")
check("the gate puts the Arabic tongue in its fail list",
      "arabic_dialect" in (_rep.get("failed") or []),
      f"verdict={_rep.get('verdict')} failed={_rep.get('failed')}")

print("== one length measure, letters not marks ==")
# The translator learned on 2026-11-03 that tashkeel is not spoken: a 81-letter
# Arabic line arrives as 139 codepoints and the old char count refused the best
# Arabic the lane ever made. The Voice agent never learned it -- it still
# measured len(text) > 110 -- so the same line passed the validator and was
# then reported "lines [3] too long", which the run logged, blamed itself for
# ("accepted unspeakable lines") and shipped anyway. Both halves now read one
# function, so they cannot disagree about what the mouth can say.
_voweled = ("\u0627\u0644\u0652\u062e\u064e\u062f\u064e\u0645\u064e\u0627\u062a\u064f "
            "\u0627\u0644\u0651\u064e\u062a\u0650\u064a\u0652 \u062a\u064e\u0633\u0652"
            "\u062a\u064e\u062e\u0652\u0631\u0650\u062c\u064f\u0647\u064e\u0627 "
            "\u0627\u0644\u0641\u0650\u0631\u0650\u064a\u0642\u064f \u0643\u064f\u0644\u0650"
            "\u0651\u064e \u064a\u064e\u0648\u0652\u0645\u064d\u060c \u0648\u064e\u0647\u0650"
            "\u064a\u064e \u0631\u064f\u062f\u064f\u0648\u062f\u064f \u0633\u064e\u0631\u0650"
            "\u064a\u064e\u0639\u064d\u060c \u0648\u064e\u0644\u064e\u064a\u0652\u0633\u064e"
            "\u062a\u064f \u0647\u064f\u0643\u064e\u0630\u064e\u0627.")
check("tashkeel marks do not count as spoken length",
      qg.spoken_len(_voweled) < len(_voweled),
      f"{qg.spoken_len(_voweled)} letters vs {len(_voweled)} codepoints")
check("a fully vocalized line inside the budget is speakable",
      qg.overlong_lines([{"text": _voweled}]) == [],
      f"{qg.spoken_len(_voweled)} letters, budget {qg.CAPTION_BUDGET}")
_drone = _voweled * 3
check("and a real drone is still caught",
      qg.overlong_lines([{"text": _drone}]) == [0])
check("the voice crew reads the same measure the translator does",
      qg.CAPTION_BUDGET == 120,
      "the validator's bar and the Voice agent's bar must be one number")
import studio_agents as _sa_
_src = open(os.path.join(BASE, "studio_agents.py"), encoding="utf-8").read()
check("no copy of the old codepoint bar survived",
      "> 110]" not in _src, "a len()>110 bar is still in studio_agents.py")

print("== the translation is asked for the spoken grammar ==")
import script_ai as sa
_p = sa._tr_prompt(["What does this really include?"], "arabic")
check("the Egyptian ask names words only Cairo uses, not just a label",
      all(w in _p for w in ("عايز", "اللي", "مش", "دلوقتي")), _p[:80])
check("and it stops asking for the newspaper's full vowelization",
      "tashkeel on every word" not in _p)
os.environ["AR_DIALECT"] = "msa"
_p2 = sa._tr_prompt(["What does this really include?"], "arabic")
check("an MSA request is not smuggled into Egyptian",
      "MSA" in _p2 and "عايز" not in _p2, _p2[:80])
os.environ["AR_DIALECT"] = "egyptian"

print("== the rule only ever touches the Arabic lane ==")
for _v in ("kokoro-heart", "es-MX-DaliaNeural", "hi-IN-SwaraNeural",
           "ar-EG-ShakirNeural"):
    _got, _note = t.arabic_voice_decision(_v, "egyptian")
    check(f"{_v} is left exactly as chosen", _got == _v and _note == "")

print("== this copy's own default narrator ==")
import json
try:
    _s = json.load(open(os.path.join(BASE, "app_settings.json"),
                        encoding="utf-8"))
except FileNotFoundError:
    # app_settings.json is written the first time someone saves a screen in
    # the app, so a copy that has never been opened has no saved narrator to
    # audit. Proving the law needs a choice; there is none, and inventing one
    # to make the line read green would test the test. Say so and move on.
    _s = None
    print("  SKIP this copy has no app_settings.json yet -- nothing saved "
          "to audit. The dropdown and the fallback rule below still run.")
_label = str((_s or {}).get("voice") or "")
if _s is not None:
    _id = t.VOICE_CHOICES.get(_label, _label)
    # This line used to read "the saved default IS ar-EG-SalmaNeural", which
    # measured the owner's dial instead of the machine. He moved the dial: at
    # 00:46 on 2026-11-06 he set the app to "English Male - Michael" for the
    # English video he was rendering, and the suite went red over a setting
    # that had never carried the law. The law is that an Arabic edition never
    # gets a mouth that cannot speak Egyptian -- and the render decides that,
    # whatever the dial says. So ask the render.
    _hk_ok, _hk_det = qg._handshake(["هل يدعم فريق الدعم الفني الحساب؟"], _id)
    if qg._voice_lang(_id) == "ar":
        check("an Arabic default is taken for an Arabic edition",
              _hk_ok is True and "tongues match" in _hk_det, _hk_det)
    else:
        check("a Latin default is refused an Arabic edition, in words the "
              "log can show",
              _hk_ok is False and "needs AR voice" in _hk_det, _hk_det)
check("and every Arabic choice in the dropdown names the engine it needs",
      all("free" in k.lower() or "eleven" in k.lower()
          for k in t.VOICE_CHOICES if "Arabic" in k),
      str(list(k for k in t.VOICE_CHOICES if 'Arabic' in k)))
check("ElevenLabs is still selectable (fixing the sound never removed the "
      "option)", "eleven-arabic" in list(t.VOICE_CHOICES.values()))

print()
if fails:
    print(f"RESULT: FAIL -- {len(fails)} broken: " + ", ".join(fails[:4]))
    sys.exit(1)
print("RESULT: PASS -- Arabic videos are narrated by something that speaks "
      "Arabic.")
sys.exit(0)
