"""A voice may not read a language it does not own — checked AFTER the
translating, in every lane, not just Arabic's.

Measured 2026-11-07, one file deep in the product's own output folder:

    output/.preview_text_es.txt
        "Stop trying to make money with generic AI prompts. The real
           money is in systems that close deals while you sleep."

That is the English sample, word for word, filed under "es". Arabic and
Hindi in the same folder were correctly translated. So when the owner
pressed Preview on "Spanish Female - Dalia" the machine handed Dalia
English and she read it — which is his sentence "spanish runs in english,
voices are not tru to what they are supposed to say", and the reason is not
one bad translation but a lane that only ever asked the question twice:

1. `_clean_tr` checked shape (line count, length, digits) and, for Arabic
   only, meaning and script. `lang != ar` fell straight through to
   "accepted" — so a brain that echoed the English was validated, printed
   "accepted", and BANKED in the translation cache for 30 days.
2. Nothing downstream ever looked at the answer. `generate_audio` asked
   "is the script English?" BEFORE translating and never "did what came
   back stop being English?"; `preview_voice` spoke whatever it got and
   cached the audio by voice name, so a lie becomes instant-on forever.
3. The gate could not have helped either. `_script_lang` answered "en" for
   any Latin text, because Spanish shares the alphabet — so it could not
   tell a translated edition from an untranslated one. Its one rule that
   fired ("EN text on es voice") therefore parked the WRONG videos: any
   genuine Spanish render was read as English-on-Spanish and refused. That
   is why not one finished video on this machine mentions es-MX at all:
   Spanish has never been able to ship, while the Preview button — which is
   behind no gate — has been lying since the day it was built.

Fix is one instrument (`script_ai.lang_of` / `still_english`, closed-class
words + the letters English never writes), used by the validator, the two
mouths, the preview cache and the gate. No network, no model, no brain
calls: the echo is planted here and the machine must refuse it.

A fourth lie, found while checking the fix and the same law one door earlier:
the LABEL was trusted as the voice. `app_settings.json` on this machine says
"English Male - Michael" — a label that stopped existing when "(offline)" was
appended — and `voice_key` answered a label it did not know with
`kokoro-heart`. So he chose Michael and the video spoke Heart, silently. (The
B41 measurement — one offline mouth on 56 of the newest 60 spoken lines — had
its own cause too, the finance profile; this is the second door into the same
room, not a re-reading of that one.) The Qt
Create page dropped the same setting on the floor and showed list item 0. Both
doors now resolve the name through one function and say the substitution out
loud: `tts_engine.voice_from_label`.

Run: python test_voice_language_truth.py
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
os.chdir(BASE)

TMP = Path(tempfile.mkdtemp(prefix="jojo_tongue_"))
fails = []
_n = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


# What the machine actually produced, lifted from the two files above.
EN_SAMPLE = ("Stop trying to make money with generic AI prompts. "
             "The real money is in systems that close deals while "
             "you sleep.")
ES_TRUE = ("Deja de intentar ganar dinero con prompts de IA. El dinero real "
           "esta en sistemas que cierran tratos mientras duermes.")
ES_TRUE_ACC = ES_TRUE.replace("esta", "está")
AR_TRUE = ("بطل تحاول تكسب من برومبتات AI العامة. الفلوس الحقيقية "
           "بالأنظمة اللي تبيع وإنت نايم")
HI_TRUE = ("बेसिक AI प्रॉम्प्ट्स छोड़ो, असली पैसा सोते-सोते डील्स क्लोज़ "
           "करने वाले सिस्टम में है।")

try:
    import script_ai as sa
    import quality_gate as qg
    import tts_engine as te

    print("== the instrument knows the difference between English and Spanish ==")
    check("an English line is English", sa.lang_of(EN_SAMPLE) == "en",
          sa.lang_of(EN_SAMPLE))
    check("a Spanish line with no accents at all still reads Spanish -- "
          "accents are hygiene, not the only evidence",
          sa.lang_of(ES_TRUE) == "es", sa.lang_of(ES_TRUE))
    check("and with accents even more so", sa.lang_of(ES_TRUE_ACC) == "es",
          sa.lang_of(ES_TRUE_ACC))
    check("Arabic and Hindi answer from their own letters",
          sa.lang_of(AR_TRUE) == "ar" and sa.lang_of(HI_TRUE) == "hi",
          f"{sa.lang_of(AR_TRUE)}/{sa.lang_of(HI_TRUE)}")
    check("a bare brand and a number is not a language claim (a real "
          "translated line must not be blamed for what it borrows)",
          sa.still_english("Abre GoDaddy y revisa DNS hoy") is False, "")
    check("the file that started this is caught by name",
          sa.still_english(EN_SAMPLE, EN_SAMPLE) is True
          and sa.still_english(ES_TRUE, EN_SAMPLE) is False, "")

    print("\n== the validator refuses an echo in EVERY foreign lane ==")
    for _lg, _bad, _good in (("es", EN_SAMPLE, ES_TRUE),
                             ("hi", EN_SAMPLE, HI_TRUE),
                             ("ar", EN_SAMPLE, None)):
        _r = sa._clean_tr(_bad, 1, _lg, src=[EN_SAMPLE])
        check(f"a { _lg } request answered in English is refused, not "
              "banked", _r is None, _r)
        if _good:
            check(f"and a real {_lg} answer is still accepted (the "
                  "always-fail trap of 2026-11-06)",
                  sa._clean_tr(_good, 1, _lg, src=[EN_SAMPLE]) is not None,
                  "")
    check("short content-only Spanish still passes (Hola amigos carries no "
          "function word and is still Spanish)",
          sa._clean_tr("hola amigos\nadios amigos", 2, "es") is not None, "")
    check("and an answer of several lines that is plain English does not",
          sa._clean_tr("Close the deal today.\nMake money while you sleep.",
                       2, "es", src=["Close the deal today.",
                                     "Make money while you sleep."]) is None,
          "")

    print("\n== a cache may not carry the lie for thirty days ==")
    import time as _timeT
    _cache_f = TMP / "translate_cache.json"
    _real_path = sa._tr_cache_path
    sa._tr_cache_path = lambda: str(_cache_f)
    try:
        _key = sa._tr_cache_key([EN_SAMPLE], "es")
        _cache_f.write_text(json.dumps(
            {_key: {"at": _timeT.time(), "lang": "es",
                    "out": [EN_SAMPLE]}}), encoding="utf-8")
        check("the poisoned entry the machine actually wrote is refused on "
              "read (the file, not just the code)",
              sa.tr_cache_get([EN_SAMPLE], "es") is None, "")
        _key2 = sa._tr_cache_key([EN_SAMPLE], "es")
        _cache_f.write_text(json.dumps(
            {_key2: {"at": _timeT.time(), "lang": "es",
                     "out": [ES_TRUE]}}), encoding="utf-8")
        check("a good cached translation is still served with zero brains",
              sa.tr_cache_get([EN_SAMPLE], "es") == [ES_TRUE],
              sa.tr_cache_get([EN_SAMPLE], "es"))
    finally:
        sa._tr_cache_path = _real_path

    print("\n== the mouth checks what it was handed, before opening ==")
    check("an English voice is handed English and says nothing (nothing to "
          "check)", te.lines_in_tongue([EN_SAMPLE], "en", [EN_SAMPLE]) == "",
          "")
    check("a Spanish voice handed English gets that line back as evidence",
          te.lines_in_tongue([EN_SAMPLE], "es", [EN_SAMPLE]) == EN_SAMPLE[:70],
          te.lines_in_tongue([EN_SAMPLE], "es", [EN_SAMPLE])[:40])
    check("a Spanish voice handed Spanish is silent",
          te.lines_in_tongue([ES_TRUE], "es", [EN_SAMPLE]) == "", "")
    check("generate_audio runs the check BEFORE it overwrites the script "
          "lines (a right shape is not a right language)",
          "lines_in_tongue(_got or [], _vlang"
          in Path("tts_engine.py").read_text(encoding="utf-8"), "")

    print("\n== Preview cannot bake a lying sample ==")
    _asked = []

    async def _fake_synth(text, voice, rate, pitch, volume, path, **kw):
        _asked.append((voice, text[:24], kw.get("lang")))
        Path(path).write_bytes(b"x" * 2000)

    _real_synth = te.synth_with_retry
    te.synth_with_retry = _fake_synth
    _real_trf = sa.translate_fast
    try:
        # (a) brains answer English for a Spanish voice
        sa.translate_fast = lambda texts, lang, budget=25: list(texts)
        out = str(TMP / "a.mp3")
        _err = ""
        try:
            asyncio.run(te.preview_voice("es-MX-DaliaNeural", out))
            _err = "returned a file"
        except RuntimeError as e:
            _err = str(e)
        check("an echo is refused out loud, in plain words, and no audio is "
              "made", "English" in _err and not os.path.exists(out), _err[:90])

        # (b) the stale text cache on disk is not trusted because of its name
        (TMP / ".preview_text_es.txt").write_text(EN_SAMPLE, encoding="utf-8")
        sa.translate_fast = lambda texts, lang, budget=25: None
        _err2 = ""
        out2 = str(TMP / "b.mp3")
        try:
            asyncio.run(te.preview_voice("es-MX-DaliaNeural", out2))
            _err2 = "returned a file"
        except RuntimeError as e:
            _err2 = str(e)
        check("an existing .preview_text_es.txt holding English is NOT "
              "spoken (this is the exact file from his output folder)",
              "English" in _err2 and not os.path.exists(out2), _err2[:90])
        check("and the file that lied is deleted by the lane that found it, "
              "so the next ask starts clean instead of re-reading a lie for "
              "thirty days",
              not (TMP / ".preview_text_es.txt").exists(), "")

        # (c) a real Spanish answer is baked, and remembers what it said
        sa.translate_fast = lambda texts, lang, budget=25: [ES_TRUE]
        (TMP / ".preview_text_es.txt").unlink(missing_ok=True)
        _asked.clear()
        out3 = str(TMP / "c.mp3")
        asyncio.run(te.preview_voice("es-MX-DaliaNeural", out3))
        check("a real Spanish sample does reach the Spanish voice",
              _asked and _asked[0][1] == ES_TRUE[:24], _asked)
        _side = TMP / ".voice_preview_es_MX_DaliaNeural_v3.txt"
        check("the audio cache keeps the words it speaks next to it, so a "
              "cache can never be an anonymous lie",
              _side.exists() and _side.read_text(encoding="utf-8") == ES_TRUE,
              "")

        # (d) an audio file with no honest sidecar is not served
        _asked.clear()
        (TMP / ".voice_preview_es_MX_DaliaNeural_v3.txt").write_text(
            EN_SAMPLE, encoding="utf-8")
        out4 = str(TMP / "d.mp3")
        sa.translate_fast = lambda texts, lang, budget=25: [ES_TRUE]
        asyncio.run(te.preview_voice("es-MX-DaliaNeural", out4))
        check("and an older cached preview whose words are English is "
              "rebaked instead of played", _asked and len(_asked) == 1,
              _asked)

        # (e) English voices keep their one-click instant preview
        _asked.clear()
        (TMP / ".voice_preview_en_US_AvaMultilingualNeural_v3.mp3").write_bytes(
            b"z" * 3000)
        (TMP / ".voice_preview_en_US_AvaMultilingualNeural_v3.txt").write_text(
            EN_SAMPLE, encoding="utf-8")
        out5 = str(TMP / "e.mp3")
        asyncio.run(te.preview_voice("en-US-AvaMultilingualNeural", out5))
        check("an English voice previews from the cache with no brain asked "
              "(instant is a feature, not an accident)",
              _asked == [] and os.path.exists(out5), _asked)
    finally:
        sa.translate_fast = _real_trf
        te.synth_with_retry = _real_synth

    print("\n== the gate reads Spanish as Spanish, both directions ==")
    _table = (
        ("English lines to the Spanish voice (the defect he heard)",
         [EN_SAMPLE], "es-MX-DaliaNeural", False, "wrong tongue"),
        ("English lines to an Arabic voice",
         [EN_SAMPLE], "ar-EG-SalmaNeural", False, "EN text on ar voice"),
        ("English lines to an English voice",
         [EN_SAMPLE], "en-US-AvaMultilingualNeural", True, "tongues match"),
        ("Spanish lines to the Spanish voice (a good edition must ship)",
         [ES_TRUE], "es-MX-DaliaNeural", True, "tongues match"),
        ("Spanish lines to an English voice",
         [ES_TRUE], "en-US-AvaMultilingualNeural", False, "ES text on en"),
        ("Arabic lines to the Egyptian voice",
         [AR_TRUE], "ar-EG-SalmaNeural", True, "tongues match"),
        ("Hindi lines to the Hindi voice",
         [HI_TRUE], "hi-IN-SwaraNeural", True, "tongues match"),
    )
    for _name, _tx, _vc, _want, _frag in _table:
        _ok, _det = qg._handshake(_tx, _vc)
        check(f"{_name} -> {'accepted' if _want else 'refused'}",
              _ok is _want and _frag in _det, _det[:80])
    check("a video whose voice was never stated is not blamed for it "
          "(unknown is not English)",
          qg._handshake([ES_TRUE], "")[0] is True, qg._handshake([ES_TRUE], ""))
    check("_script_lang no longer calls every Latin line English -- the "
          "reason a good Spanish render could never ship",
          qg._script_lang([ES_TRUE]) == "es", qg._script_lang([ES_TRUE]))

    print("\n== the voice he chose is the voice that speaks ==")
    # Same law, one door earlier: a LABEL is not a voice. app_settings.json on
    # this machine says "English Male - Michael", which stopped existing when
    # "(offline)" was appended to the dropdown, and the old answer was
    # `.get(label, "kokoro-heart")` -- a different person than the one he
    # chose, chosen for him in silence. Measured live, not inferred:
    _ghost = "English Male - Michael"
    check("his real saved label answers the person it names, not Heart",
          te.voice_from_label(_ghost)[1] == "kokoro-michael",
          te.voice_from_label(_ghost))
    check("and says out loud that the list renamed it",
          "no longer offers" in te.voice_from_label(_ghost)[2],
          te.voice_from_label(_ghost)[2])
    check("a label that still exists is served with no note at all",
          te.voice_from_label("English Female - Ava (default, internet)")
          == ("English Female - Ava (default, internet)", te.EN_LEAD, ""),
          te.voice_from_label("English Female - Ava (default, internet)"))
    check("an engine id passed straight through stays itself "
          "(alternate_voice hands ids, not labels)",
          te.voice_from_label("kokoro-heart")
          == ("kokoro-heart", "kokoro-heart", ""),
          te.voice_from_label("kokoro-heart"))
    check("a label no voice answers goes to the stated default and SAYS so "
          "(silent Heart was the original lie)",
          te.voice_from_label("Arabic Male - Zariyah")[1] == te.EN_LEAD
          and "no voice answers" in te.voice_from_label("Arabic Male - "
                                                       "Zariyah")[2],
          te.voice_from_label("Arabic Male - Zariyah"))
    check("renaming a dropdown entry may not change who a saved setting "
          "speaks (every current label still resolves to itself)",
          all(te.voice_from_label(_l)[1] == _k
              for _l, _k in te.VOICE_CHOICES.items()),
          [(_l, te.voice_from_label(_l)) for _l in te.VOICE_CHOICES
           if te.voice_from_label(_l)[1] != te.VOICE_CHOICES[_l]])
    _srcC = (BASE / "controller_qt.py").read_text(encoding="utf-8")
    _srcT = (BASE / "app.py").read_text(encoding="utf-8")
    _srcQ = (BASE / "app_qt.py").read_text(encoding="utf-8")
    check("both doors resolve through the one instrument instead of "
          ".get(label, \"kokoro-heart\")",
          'self._voices.get(label, "kokoro-heart")' not in _srcC
          and 'self.voice_label.get(), "kokoro-heart"' not in _srcT
          and "voice_from_label" in _srcC and "voice_from_label" in _srcT,
          "a silent default is back in one of the two")
    check("and the Qt screen shows the label that will actually render "
          "(apply_defaults resolves a ghost instead of dropping it)",
          "self.ctrl.voice_pair(str(s.get(\"voice\")))" in _srcQ,
          "apply_defaults no longer heals the saved voice name")

    print("\n== the free cloud lane keeps the same promise ==")
    # B44, 2026-11-07. The owner asked for a better FREE voice and the answer
    # is his own Gemini key speaking text-to-speech: measured on this machine,
    # a Spanish voiceover rendered through generate_audio and the offline ear
    # heard es 0.998. A new lane is a new door, so the same laws have to hold
    # at it -- the dropdown must name the tongue, the gate must read the
    # tongue from the same table, and the lane must never answer in a language
    # it does not own when its day budget runs out.
    check("every cloud voice is registered in the SAME tongue table the "
          "validator and the render mouth read",
          all(v in te.VOICE_LANG for v in te.GEMINI_IDS),
          sorted(v for v in te.GEMINI_IDS if v not in te.VOICE_LANG))
    check("and the gate agrees with that table line by line -- "
          "quality_gate._voice_lang used to guess English from the leading "
          "letters, which would have silenced the tongue tooth on every "
          "gemini-* edition",
          all(qg._voice_lang(v) == te.VOICE_LANG[v] for v in te.GEMINI_IDS),
          {v: qg._voice_lang(v) for v in te.GEMINI_IDS})
    check("a cloud label says out loud what it costs (needs a signal)",
          all("internet" in _l for _l, _k in te.VOICE_CHOICES.items()
              if _k in te.GEMINI_IDS),
          [_l for _l, _k in te.VOICE_CHOICES.items()
           if _k in te.GEMINI_IDS and "internet" not in _l])
    check("and the dropdown is still ordered so a fresh install lands on the "
          "lead cloud voice, not on the 3-sentences-a-minute lane",
          te.VOICE_CHOICES[list(te.VOICE_CHOICES)[0]] == te.EN_LEAD,
          list(te.VOICE_CHOICES)[0])
    # The lane's own arithmetic: 10 sentences a day per model was read out of
    # Google's 429 body, so the code carries the measured number, and the
    # minute gap carries the measured 3-a-minute.
    check("the lane knows its measured day budget and its measured minute "
          "gap (10 a day per model, 3 a minute)",
          te.GEMINI_TTS_DAY == 10 and 20.0 <= te.GEMINI_TTS_GAP <= 25.0,
          f"day={te.GEMINI_TTS_DAY} gap={te.GEMINI_TTS_GAP}")
    check("every language the app ships has a keyless mouth to finish on "
          "when the cloud day is spent -- never English",
          all(te.VOICE_LANG.get(te.GEMINI_VOICES[v][1]) ==
              te.GEMINI_VOICES[v][0] for v in te.GEMINI_IDS),
          {v: te.GEMINI_VOICES[v][1] for v in te.GEMINI_IDS})

    # What the lane does when the day is spent is the whole difference between
    # a better voice and a broken pipeline. Banked lines cost nothing; a spent
    # day costs one request, not one per sentence.
    #
    # Hermetic on purpose: the key getter is replaced, never emptied through
    # os.environ (the real getter re-reads .env, so a popped variable comes
    # straight back and this file would spend the owner's 10 daily sentences
    # -- and the ledger is pointed at a temp file for the same reason. The
    # live output/.gemini_tts_quota.json is his paper, not mine to read in a
    # law about an empty day).
    _srcTE = (BASE / "tts_engine.py").read_text(encoding="utf-8")
    _cache_dir = TMP / "voicecache"
    _cache_dir.mkdir()
    os.environ["JOJO_VOICE_CACHE"] = str(_cache_dir)
    _real_key = te._gemini_key
    _real_ledger = te._gemini_ledger
    _lane_ledger = TMP / "lane_quota.json"
    te._gemini_key = lambda: "test-key-never-sent-anywhere"
    te._gemini_ledger = lambda: str(_lane_ledger)
    try:
        _lane_line = TMP / "lane.mp3"
        _lane_line.write_bytes(b"ID3" + b"\x11" * 4000)
        _ck_lane = te._voice_cache_key(
            "gemini", f"{te.GEMINI_TTS_POOL[0]}:{te.GEMINI_TTS_VOICE}", "mp3",
            "norm-16|tongue=es", ES_TRUE)
        import shutil as _sh44
        _sh44.copyfile(str(_lane_line), str(_cache_dir / (_ck_lane + ".mp3")))
        _out_lane = str(TMP / "from_cache.mp3")
        te.synth_gemini_line(ES_TRUE, _out_lane, "gemini-es", 0)
        check("a cloud sentence already on disk comes back without a request "
              "(a repair round must not re-spend the day)",
              os.path.isfile(_out_lane)
              and os.path.getsize(_out_lane) > 1000
              and not _lane_ledger.exists(), _out_lane)

        # No key in the environment: this is the ONLY state in which the lane
        # may speak without asking. Anything else would be a network call.
        te._gemini_key = lambda: ""
        _no_key = ""
        try:
            te.synth_gemini_line(ES_TRUE, str(TMP / "never.mp3"), "gemini-es", 1)
        except Exception as _ek:  # noqa: BLE001
            _no_key = str(_ek)
        check("a machine with no key is told so in plain English, in words "
              "that name the fix and the alternative",
              "GEMINI_API_KEY" in _no_key and ".env" in _no_key, _no_key[:80])
        check("and the key is looked for in .env like every other lane's, "
              "so a voice-only re-render cannot claim there is none",
              "load_dotenv" in _srcTE.split("def _gemini_key")[1]
              .split("def gemini_ready")[0],
              "_gemini_key stopped reading .env")

        # The ledger is per-day paper. Yesterday's exhaustion must not spend
        # today, and today's spend must shrink today's pool.
        import datetime as _dt44
        import json as _js44
        _yesterday = (_dt44.date.today()
                      - _dt44.timedelta(days=1)).isoformat()
        _lane_ledger.write_text(_js44.dumps(
            {_yesterday: {m: te.GEMINI_TTS_DAY for m in te.GEMINI_TTS_POOL}}),
            encoding="utf-8")
        check("the ledger is the day's own paper: a stale file from another "
              "date cannot spend today",
              te._gemini_rows() == {} and te.gemini_budget_left()
              == te.GEMINI_TTS_DAY * len(te.GEMINI_TTS_POOL),
              f"rows={te._gemini_rows()} left={te.gemini_budget_left()}")
        te._gemini_spend(te.GEMINI_TTS_POOL[0], te.GEMINI_TTS_DAY)
        check("and one model that spent its day leaves the pool instead of "
              "being asked for every remaining sentence",
              te.GEMINI_TTS_POOL[0] not in te._gemini_pool()
              and te.gemini_budget_left()
              == te.GEMINI_TTS_DAY * (len(te.GEMINI_TTS_POOL) - 1),
              f"pool={te._gemini_pool()} left={te.gemini_budget_left()}")

        # ---- B46: the hand-off may not change the tongue ----
        # Measured on this key 2026-11-07: gemini-3.8-flash-lite-tts was
        # handed correct Devanagari and returned ENGLISH (ear: en 0.999,
        # "Facebook Marketplace are first flip in two weekends"), while
        # gemini-2.5-flash-preview-tts spoke the same words in true Hindi
        # (hi 0.997). The rotation chose the next model on budget alone, so
        # the owner heard an English lie in a file labelled Hindi -- B42's
        # defect, one model down, on the new lane.
        #
        # The lie is planted here rather than asked of the cloud: a fake
        # reply carries real, decodable PCM and the ear is told what it
        # heard. So the law below can only go green if the lane listens to
        # its own first sentence, retires the liar for that tongue, and lets
        # the next model speak -- with no network and no quota spent.
        _46_L, _46_H = te.GEMINI_TTS_POOL[1], te.GEMINI_TTS_POOL[2]
        check("the receipts that opened this law are in the product, not "
              "only in a comment: the liar is marked False and the honest "
              "model True for Hindi",
              te.GEMINI_TTS_TONGUES[_46_L]["hi"] is False
              and te.GEMINI_TTS_TONGUES[_46_H]["hi"] is True
              and te.GEMINI_TTS_TONGUES[te.GEMINI_TTS_POOL[0]]["es"] is True,
              str(te.GEMINI_TTS_TONGUES))
        check("a model the ear caught in the wrong tongue is out of that "
              "tongue's pool while its day is still unspent",
              _46_L not in te._gemini_pool("hi")
              and _46_L in te._gemini_pool("en"),
              f"hi={te._gemini_pool('hi')} en={te._gemini_pool('en')}")

        import array as _ar46
        import base64 as _b6446
        import math as _mt46
        _pcm46 = _ar46.array("h", [int(9000 * _mt46.sin(2 * 3.14159265
                                 * 220 * i / 24000))
                                    for i in range(2400)]).tobytes()
        _b46 = _b6446.b64encode(_pcm46).decode()

        class _Resp46:
            def __init__(self, status, body=None, text=""):
                self.status_code = status
                self._body = body
                self.text = text

            def json(self):
                return {"candidates": [{"content": {"parts": [{
                    "inlineData": {"data": self._body,
                                   "mimeType": "audio/L16;rate=24000"}}]}}]}

        _real_post46 = te._gemini_post
        _real_ear46 = te._tongue_heard
        _real_t46 = te._gemini_tongue_ledger
        _tongue_ledger46 = TMP / "tongues.json"
        te._gemini_tongue_ledger = lambda: str(_tongue_ledger46)
        te._gemini_key = lambda: "test-key-never-sent-anywhere"
        _asked46 = []
        _heard46 = {}
        try:
            te._gemini_post = (lambda m, n, t, k, i:
                               (_asked46.append(m),
                                _Resp46(200, _b46))[-1])
            te._tongue_heard = lambda p: _heard46[_asked46[-1]]
            _lane_ledger.write_text("{}", encoding="utf-8")
            te._gemini_spend(te.GEMINI_TTS_POOL[0], te.GEMINI_TTS_DAY)
            _heard46[_46_L] = ("en", 0.99)   # the liar, as measured
            _heard46[_46_H] = ("es", 0.98)   # the honest one
            _out46 = str(TMP / "b46.mp3")
            te.synth_gemini_line(ES_TRUE, _out46, "gemini-es", 0)
            check("the first Spanish sentence on an unproven model gets "
                  "listened to, and a model that answered in English is "
                  "never the file that ships",
                  _asked46 == [_46_L, _46_H]
                  and os.path.isfile(_out46)
                  and os.path.getsize(_out46) > 1000,
                  f"asked={_asked46}")
            _tab46 = te._gemini_tongue_table()
            check("and the catch is banked as a verdict, so the next "
                  "sentence does not pay for the same lie again",
                  _tab46[_46_L]["es"] is False and _tab46[_46_H]["es"] is True,
                  str(_tab46))
            check("a refused sentence still costs the day it cost Google "
                  "(the ledger counts the ask, not the keep)",
                  te._gemini_rows().get(_46_L, 0) >= 1,
                  str(te._gemini_rows()))
            _bad_ck = te._voice_cache_key(
                "gemini", f"{_46_L}:{te.GEMINI_TTS_VOICE}", "mp3",
                "norm-16|tongue=es", ES_TRUE)
            _good_ck = te._voice_cache_key(
                "gemini", f"{_46_H}:{te.GEMINI_TTS_VOICE}", "mp3",
                "norm-16|tongue=es", ES_TRUE)
            check("the wrong-tongue bytes are not left in the cache to "
                  "answer for Spanish for the next 30 days",
                  not (_cache_dir / (_bad_ck + ".mp3")).exists()
                  and (_cache_dir / (_good_ck + ".mp3")).exists(),
                  str(_cache_dir))
            _asked46.clear()
            te.synth_gemini_line(ES_TRUE + " Second sentence.", _out46,
                                 "gemini-es", 1)
            check("a busted model is not asked again that day, even with a "
                  "fresh sentence and all its budget left",
                  _asked46 and _46_L not in _asked46, f"asked={_asked46}")

            # When every model is a liar, the honest answer is the offline
            # voice -- and the error must say the tongue, or the owner reads
            # a quality wall as an empty quota.
            import json as _js46
            _tongue_ledger46.write_text(_js46.dumps(
                {m: {t: False for t in ("en", "es", "ar", "hi")}
                 for m in te.GEMINI_TTS_POOL}), encoding="utf-8")
            _asked46.clear()
            _msg46 = ""
            try:
                te.synth_gemini_line(ES_TRUE, str(TMP / "never46.mp3"),
                                     "gemini-es", 2)
            except Exception as _e46:  # noqa: BLE001
                _msg46 = str(_e46)
            check("a cloud lane with no honest model for the tongue raises "
                  "and names the tongue -- and asks nothing, so the video "
                  "hands to the keyless voice that owns it",
                  "allowed to speak es" in _msg46
                  and "spent for today" not in _msg46
                  and not _asked46, _msg46[:90])

            # ---- B46b: the ear is allowed to say nothing ----
            # This is the defect the live measurement caught, one round after
            # B46 was green: six cloud sentences shipped with verdict=None
            # while the ledger looked healthy. The listen raised inside the
            # lane's own bare except, the code read "no answer" as "no
            # opinion needed", and unchecked machinery went out the door. A
            # silent ear may cost a sentence; it may never bank a verdict or
            # a file.
            _tongue_ledger46.write_text("{}", encoding="utf-8")
            _real_ready46 = te._tongue_heard_ready
            te._tongue_heard_ready = lambda: True
            try:
                te._tongue_heard = lambda p: ("", 0.0)   # a deaf ear
                _asked46.clear()
                _rows_before46 = dict(te._gemini_rows())
                _out46b = str(TMP / "b46b.mp3")
                Path(_out46b).write_bytes(b"stale bytes that must not ship")
                _msg46b = ""
                try:
                    te.synth_gemini_line(ES_TRUE + " Third sentence.",
                                         _out46b, "gemini-es", 3)
                except Exception as _e46b:  # noqa: BLE001
                    _msg46b = str(_e46b)
                check("a model the ear cannot judge gets its turn and is "
                      "refused: both unproven mouths are asked, neither "
                      "ships, and the file the lane was handed is gone",
                      _asked46 == [_46_L, _46_H] and not os.path.exists(_out46b),
                      f"asked={_asked46} exists={os.path.exists(_out46b)}")
                check("and nothing is banked from an ear that heard nothing "
                      "-- no True, no False: the pair stays unproven, so a "
                      "later sentence pays for the listen again",
                      json.loads(_tongue_ledger46.read_text(
                          encoding="utf-8")) == {},
                      _tongue_ledger46.read_text(encoding="utf-8")[:80])
                check("a sentence the ear could not prove still costs the "
                      "day it cost Google (Google saw every ask)",
                      all(te._gemini_rows().get(m, 0)
                          >= _rows_before46.get(m, 0) + 1
                          for m in (_46_L, _46_H)),
                      f"before={_rows_before46} after={te._gemini_rows()}")
                _ck46b = {m: te._voice_cache_key(
                    "gemini", f"{m}:{te.GEMINI_TTS_VOICE}", "mp3",
                    "norm-16|tongue=es", ES_TRUE + " Third sentence.")
                    for m in (_46_L, _46_H)}
                check("neither unproven mouth is cached, so a repair round "
                      "cannot mistake a deaf day for a proven voice",
                      not any((_cache_dir / (_ck46b[m] + ".mp3")).exists()
                              for m in _ck46b), str(_cache_dir))
                check("and the video is told the real reason the lane "
                      "stopped: the ear could not check, not that the day is "
                      "spent -- the caller falls back to the same tongue",
                      "could not check" in _msg46b
                      and "spent for today" not in _msg46b
                      and "allowed to speak" not in _msg46b, _msg46b[:90])
            finally:
                te._tongue_heard_ready = _real_ready46
        finally:
            te._gemini_post = _real_post46
            te._tongue_heard = _real_ear46
            te._gemini_tongue_ledger = _real_t46
        _fn46 = _srcTE.split("def synth_gemini_line")[1] \
                        .split("# Fast retention pacing")[0]
        check("the listen happens inside the model loop (an encode after it "
              "can only ever sign off the model that already shipped)",
              "_gemini_pool(_tongue)" in _fn46
              and "_tongue_heard(path)" in _fn46
              and _fn46.index("for _model in _pool")
              < _fn46.index("_tongue_heard(path)"),
              "the encode left the loop again")
    finally:
        te._gemini_key = _real_key
        te._gemini_ledger = _real_ledger
    check("the number he is shown before he commits a render is the number "
          "the lane keeps (the Preview hint reads the same helper)",
          "gemini_budget_left" in _srcQ and "GEMINI_IDS" in _srcQ,
          "the Voice page stopped quoting the budget")
    check("and a spent cloud day hands the video to the same tongue in "
          "words, at the render door and at the preview door",
          "same language, different person" in _srcTE
          and "GEMINI_IDS" in _srcTE,
          "generate_audio/preview_voice no longer says what it fell back to")

    print("\n== what the owner's own folder says right now ==")
    _live = BASE / "output" / ".preview_text_es.txt"
    if _live.exists():
        _t = _live.read_text(encoding="utf-8").strip()
        # A measurement, not a law: this file is the defect itself. It is
        # not asserted on, because the day the app heals it the honest
        # answer takes its place — and (b) above already proves the lane
        # refuses and deletes whatever this one is.
        print("  note the Spanish preview text on this machine reads as",
              sa.lang_of(_t), "| the Preview lane will",
              ("speak it" if sa.lang_of(_t) == "es" else
               "discard it and re-ask"))
    else:
        print("  note no .preview_text_es.txt in this copy's output folder")
    _live_cache = BASE / "output" / ".voice_preview_es_MX_DaliaNeural_v2.mp3"
    if _live_cache.exists():
        print("  note the old v2 Spanish preview audio is still on disk; the "
              "lane reads v3 with its words sidecar, so it is dead weight, "
              "not a voice")
finally:
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\nPASS {_n[0] - len(fails)} | SKIP 0 | FAIL {len(fails)}")
if fails:
    print("FAILURES:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("OK   a voice is only ever handed a language it speaks")
