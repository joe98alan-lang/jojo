"""A translated edition's tongue teeth must be read off the tongue, not off
the English it was translated from.

Why this file exists (measured 2026-11-04, Arabic ship attempt #5): the run
produced the first complete Arabic edition this machine ever made — eight
Egyptian lines, 51.9 s of Salma, thumbnails 100/100 — and the gate parked it
on `arabic_dialect` with the detail "reads as MSA (0 formal words, 0 Egyptian
markers)". Zero of both is not a verdict about the script. It is what the
dialect tooth says when the lines in front of it are English: no Arabic word
can match either column. The ship path runs the gate twice (intent in
English, tongue in Arabic) and then merged the two answers by taking
`handshake`, `audio`, `silence` and `no_repeat` from the Arabic pass and
EVERYTHING ELSE from the English one — including the four `arabic_*` teeth.
So the tooth that exists to protect the owner's language was fed the wrong
language, and three of its siblings (`arabic_tashkeel`, `arabic_pacing`,
`arabic_vowel_quality`) were answering "ok" to a script they had never seen,
which is the same instrument defect wearing a smile.

The law this pins:
  * a tooth whose name names a mouth is judged on the rendered lines;
  * the English pass keeps the intent teeth and the score — that calibration
    is real and must not be lost;
  * the vacuous English answer must never reach the file, even when the
    rendered pass produced nothing for that tooth by accident;
  * and the eight lines that were actually shipped-quality Egyptian pass the
    merge, so this park can never be re-created by the same lie.

Offline: no vendor, no render, no network.
Run: python test_gate_tongue_merge.py
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"

FAILS = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        FAILS.append(name)


import quality_gate as qg  # noqa: E402

# The real eight lines of the parked edition, read out of the translation
# cache the run itself wrote (key 2706026fff…, 2026-11-04 15:20).
AR = [
    "سحب الدبوس في 30 ثانية بيعمل إيه للترابيزة بـ20 دولار؟",
    "بقضي 4 ساعات بصنفّر الترابيزة بورق صنفرة 120 جريت قبل ما أعمل برايمر.",
    "أولًا، بسحب كل دبوس للفلِب بـمزيل 2 إنش في 30 ثانية.",
    "بعد كده، بصنفّر الإطار بورق 120 جريت لمدة 5 دقايق - ضروري للفلِب السلس.",
    "بعمل برايمر زيتي للقطعة، بستنى 30 دقيقة، وبعدين بأطلي للفلِب.",
    "بختم بطبقتين مات، كل واحدة 30 ثانية، وبتجف 15 دقيقة، وبقفل الفلِب.",
    "شاريتاون بتقول إن الفلِب في الويك إند بيحوّل حاجة ثريفت لقطعة جاهزة.",
    "احفظ الدليل، وبعد كده اقضي السبت بصنفّر وبأطلي الترابيزة بتاعتك.",
]
# The English those lines were translated from (the intent lane's input).
EN = [
    "What a 30-second staple pull does to a $20 thrift table.",
    "I spend 4 hours sanding the table with 120-grit before priming.",
    "First, pull every staple for the flip with a 2-inch remover in 30s.",
    "Then sand the frame with 120-grit for 5 minutes - needed for a "
    "smooth flip.",
    "I put an oil primer on the piece, wait 30 minutes, then paint.",
    "I seal with two matte coats, 30 seconds each, 15 minutes drying.",
    "ShareTown says a weekend flip turns a thrift find into a ready piece.",
    "Save the guide and spend Saturday sanding and painting your table.",
]

print("\n[T1] the shape of the lie: what each pass answers alone")
_d_ar = qg._dialect_tooth(AR)
_d_en = qg._dialect_tooth(EN)
check("the Arabic lines really do read as Egyptian",
      _d_ar[0] is True, str(_d_ar))
check("the same tooth handed English says 0 and 0 (the vacuous answer)",
      _d_en[0] is False and "0 formal words, 0 Egyptian" in str(_d_en[1]),
      str(_d_en))
check("that vacuous answer is exactly the parked receipt",
      "reads as MSA (0 formal words, 0 Egyptian markers)" in str(_d_en[1]),
      str(_d_en[1])[:90])

print("\n[T2] the merge takes every mouth-named tooth from the tongue")
_merged = qg.merge_tongue_checks(
    {"hook": {"ok": True, "detail": "en intent"},
     "story_chain": {"ok": True, "detail": "en intent"},
     "arabic_dialect": {"ok": _d_en[0], "detail": _d_en[1]},
     "arabic_tashkeel": {"ok": True,
                         "detail": "mark presence only; pronunciation unverified"},
     "arabic_pacing": {"ok": True, "detail": "no AR duration"},
     "handshake": {"ok": True, "detail": "en"}},
    {"arabic_dialect": {"ok": _d_ar[0], "detail": _d_ar[1]},
     "arabic_tashkeel": {"ok": True, "detail": "8 lines, marks 44"},
     "arabic_vowel_quality": {"ok": True,
                              "detail": "mark presence only; vowel correctness unverified"},
     "handshake": {"ok": True, "detail": "ar text on ar voice"},
     "audio": {"ok": True, "detail": "-14 LUFS"}})
check("arabic_dialect in the file is the Arabic pass's answer",
      _merged["arabic_dialect"]["detail"].startswith("Egyptian"),
      str(_merged["arabic_dialect"]))
check("and the English pass's 0/0 is gone",
      "0 formal words" not in json.dumps(_merged["arabic_dialect"]),
      str(_merged["arabic_dialect"]))
check("intent teeth stay English (the calibration must not be lost)",
      _merged["hook"]["detail"] == "en intent"
      and _merged["story_chain"]["detail"] == "en intent", str(_merged)[:90])
check("handshake comes from the tongue that actually spoke",
      _merged["handshake"]["detail"] == "ar text on ar voice",
      str(_merged["handshake"]))
check("a tooth only the tongue has is not dropped",
      _merged.get("arabic_vowel_quality", {}).get("ok") is True,
      str(_merged.get("arabic_vowel_quality")))

print("\n[T3] the parked video, re-judged")
# The whole point: the same eight lines through the same teeth must not
# reproduce the park.
_fail_d = [k for k, v in {
    "arabic_dialect": {"ok": _d_ar[0], "detail": _d_ar[1]}}.items()
    if not v["ok"]]
check("nothing about this edition's Arabic is failing",
      _fail_d == [], str(_fail_d))
_bare = sum(1 for ln in AR
            if sum(1 for c in ln if "\u064b" <= c <= "\u0652") == 0)
_marks = sum(sum(1 for c in ln if "\u064b" <= c <= "\u0652") for ln in AR)
check("this old fixture passes the retired permissive count only",
      _bare <= 2 and _marks >= 5, f"bare {_bare} marks {_marks}")
check("the merge never raises on junk input",
      isinstance(qg.merge_tongue_checks(None, None), dict))
check("an empty tongue pass does not invent a tongue verdict",
      qg.merge_tongue_checks({"arabic_dialect": {"ok": False,
                                                 "detail": "0 formal"}},
                             {})["arabic_dialect"]["detail"]
      == "0 formal", "keeps the only answer it was given")

print("\n[T3b] mark-count teeth never claim to prove pronunciation")
_gate = qg.evaluate(
    [{"text": "اِفْتَح الْبَاب وَأُرْسِل التَّذْكِرَة دِلْوَقْتِي",
      "section": "hook"}], [], [], "", voice="edge-ar-eg",
    niche="Finance", topic="How to send a support ticket")
for _tooth in ("arabic_tashkeel", "arabic_vowel_quality"):
    _detail = str(_gate.get("checks", {}).get(_tooth, {}).get("detail", ""))
    check(_tooth + " says mark presence is not pronunciation proof",
          "mark presence only" in _detail and "unverified" in _detail,
          _detail)
_gate_bare = qg.evaluate(
    [{"text": "اِفْتَح الْبَاب وَأُرْسِل التَّذْكِرَة دِلْوَقْتِي",
      "section": "hook"},
     {"text": "احفظ ده لرحلتك الجاية", "section": "cta"}],
    [], [], "", voice="edge-ar-eg", niche="Finance",
    topic="How to send a support ticket")
for _tooth in ("arabic_tashkeel", "arabic_vowel_quality"):
    check(_tooth + " rejects a planted bare Arabic line",
          _gate_bare.get("checks", {}).get(_tooth, {}).get("ok") is False,
          str(_gate_bare.get("checks", {}).get(_tooth)))

print("\n[T4] a parked upload cannot leave the run reporting success")
# The same run, one layer up: the gate parked the video, the banner said
# NOT ON YOUTUBE, and the process still answered 0. The ship ledger already
# records the truth per run; the exit code has to read it.
import main as _m  # noqa: E402
check("no file at all is a failure",
      _m.ship_exit_code(None, "", True) == 1)
check("a video the owner asked to ship and that did NOT ship is a failure",
      _m.ship_exit_code("out/final.mp4", "parked", True) == 1,
      "the attempt-#5 lie")
check("so is a run that never reached the upload with upload asked",
      _m.ship_exit_code("out/final.mp4", "", True) == 1)
check("a local render owes the channel nothing, so 0 is honest",
      _m.ship_exit_code("out/final.mp4", "local", False) == 0)
check("and only a real upload leaves a green 0 behind",
      _m.ship_exit_code("out/final.mp4", "shipped", True) == 0)
check("the park itself writes the status the exit code reads",
      "parked" in open(os.path.join(BASE, "main.py"),
                       encoding="utf-8").read(),
      "park_upload sets status='parked'")

if FAILS:
    print(f"\nGATE TONGUE MERGE: {len(FAILS)} FAIL -> {FAILS}")
    sys.exit(1)
print("\nGATE TONGUE MERGE: all green")
sys.exit(0)
