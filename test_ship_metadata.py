"""Ship language: a translated edition tells YouTube the tongue it actually
speaks (audio language, caption track, localized title) instead of shipping
an Arabic video labelled English. Offline, sandboxed.
Run: python test_ship_metadata.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import upload_engine as ue
import content_gen as cg
import script_ai
import outbox
from pathlib import Path

_orig_tr = script_ai.translate_fast
_OUTBOX_DIR = outbox.OUTPUT_DIR

STEM = "ZZ_shipmeta_test"
AUDIO = os.path.join(BASE, "assets", "audio")
os.makedirs(AUDIO, exist_ok=True)
TMP = tempfile.mkdtemp(prefix="shipmeta_")
# B55: upload_video now writes the publish outbox. Keep it in the sandbox so
# a metadata test can never leave a row in the live ledger.
outbox.OUTPUT_DIR = Path(TMP)
SCRATCH_SIDECAR = os.path.join(AUDIO, STEM + "_raw.mp3.timings.json")


def _sidecar(voice):
    """Stamp the render's voice truth for the scratch stem."""
    with open(SCRATCH_SIDECAR, "w", encoding="utf-8") as f:
        f.write(json.dumps({"voice_requested": voice}))


def _final_in_tmp():
    """A finished-video path inside the sandbox: the fake mp4 plus the
    cuts file captions and localizations are built from."""
    p = os.path.join(TMP, STEM + "_final.mp4")
    with open(p, "wb") as f:
        f.write(b"\x00" * 64)
        # Sparse, so the door is satisfied without the suite carrying weight:
        # upload_video refuses anything under upload_engine.MIN_UPLOAD_BYTES,
        # because a mux that died mid-write must never reach the channel. This
        # file stands in for a FINISHED video, so it is sized like one.
        f.truncate(2 * 1024 * 1024)
    _lines = [{"dur": 4.0} for _ in range(8)]
    _cuts = [{"line": i, "text": f"عربي سطر {i} spoken line"}
             for i in range(8)]
    with open(os.path.join(TMP, STEM + "_cuts.json"), "w",
              encoding="utf-8") as f:
        json.dump({"cuts": _cuts, "lines": _lines}, f)
    with open(p.replace(".mp4", ".gate.json"), "w", encoding="utf-8") as f:
        json.dump({"verdict": "PASS", "score": 97}, f)
    return p


try:
    # 1. the voice stamp is the language truth (BCP-47 name included, so a
    #    voice nobody added to VOICE_LANG still reports its own tongue).
    for _v, _want in (("ar-EG-SalmaNeural", "ar"),
                      ("hi-IN-SwaraNeural", "hi"),
                      ("kokoro-heart", "en"),
                      ("fr-FR-DeniseNeural", "fr")):
        _sidecar(_v)
        _got = ue.spoken_language(os.path.join(AUDIO, STEM + "_final.mp4"))
        check(f"spoken_language {_v}", _got == _want, f"got {_got}")
    os.remove(SCRATCH_SIDECAR)
    check("no sidecar falls back to English",
          ue.spoken_language(os.path.join(AUDIO, "ZZ_absent_final.mp4"))
          == "en")

    class _Call:
        def __init__(self, rec, part, body):
            self._rec, self._part, self._body = rec, part, body

        def execute(self):
            self._rec.append({"part": self._part, "body": self._body})
            return {"id": "TESTVIDEOID"}

    class _Resource:
        def __init__(self, rec):
            self._rec = rec

        def insert(self, part=None, body=None, media_body=None):
            return _Call(self._rec, part, body)

    class _FakeYT:
        def __init__(self):
            self.calls = []

        def videos(self):
            return _Resource(self.calls)

        def captions(self):
            return _Resource(self.calls)

# 2. the caption track is labelled in the tongue the voice spoke, and an
#    Arabic edition spends no AI race dubbing itself into Hindi.
    _sidecar("ar-EG-SalmaNeural")
    _fp = _final_in_tmp()
    _yt = _FakeYT()
    _langs = ue.upload_captions(_yt, "TESTVIDEOID", _fp)
    _cap = [c for c in _yt.calls if c["part"] == "snippet"]
    check("arabic edition captions", _langs == ["ar"], _langs)
    check("caption labelled Arabic",
          bool(_cap) and _cap[0]["body"]["snippet"]["language"] == "ar"
          and _cap[0]["body"]["snippet"]["name"] == "Arabic",
          _cap[0]["body"]["snippet"] if _cap else "no caption insert")
    check("no Hindi dub over an Arabic track", len(_cap) == 1,
          f"{len(_cap)} caption inserts")

    # 3. upload_video: audio language from the voice, and the localized
    #    title only reaches YouTube when the insert asks for that part.
    _yt2 = _FakeYT()
    _vid = ue.upload_video(
        _yt2, _fp, "Start 24 7 online business with $0 and 2 hours a night.",
        "desc", ["business"], category="22", thumbnail_path=None,
        publish_at=None, localizations={"ar": {"title": "شُوف إِزَّاي",
                                               "description": ""}},
        niche=None)
    _ins = [c for c in _yt2.calls if c["part"] and "snippet,status" in
            str(c["part"])]
    check("upload returned the id", _vid == "TESTVIDEOID", _vid)
    check("audio language is Arabic",
          bool(_ins) and _ins[0]["body"]["snippet"]["defaultAudioLanguage"]
          == "ar", _ins[0]["body"]["snippet"] if _ins else "no insert")
    check("title stays the shipped English pair",
          bool(_ins) and _ins[0]["body"]["snippet"]["defaultLanguage"] == "en")
    check("localizations part requested",
          bool(_ins) and "localizations" in str(_ins[0]["part"]),
          _ins[0]["part"] if _ins else "no insert")
    check("arabic localized title attached",
          bool(_ins) and "localizations" in _ins[0]["body"]
          and _ins[0]["body"]["localizations"]["ar"]["title"] == "شُوف إِزَّاي",
          _ins[0]["body"].get("localizations") if _ins else "")

    # 4. the reverse case must not rot: an English edition still says "en",
    #    asks for no localizations part it has nothing to put in, and its
    #    Hindi reach-track finds the cuts file under the pre-final name.
    #    translate_fast is stubbed: no test spends vendor quota.
    os.remove(SCRATCH_SIDECAR)
    script_ai.translate_fast = (
        lambda texts, lang, budget=0:
        [f"हिन्दी {i}" for i in range(len(texts))])
    # The outbox refuses a second publish of the same file -- correct in
    # production, and this test uploads one scratch file twice to compare two
    # editions. Clear the sandbox rows between the cases; the dedup itself is
    # proven in test_guard_law.py.
    for _op in (Path(TMP) / ".forge" / "outbox.jsonl",
                Path(TMP) / ".uploads.json"):
        try:
            os.remove(_op)
        except Exception:  # noqa: BLE001
            pass
    _yt3 = _FakeYT()
    ue.upload_video(_yt3, _fp, "Start 24 7 online business with $0 and 2 "
                    "hours a night.", "desc", ["business"], category="22",
                    thumbnail_path=None, publish_at=None, localizations={},
                    niche=None)
    script_ai.translate_fast = _orig_tr
    _ins3 = [c for c in _yt3.calls if c["part"] and "snippet,status" in
             str(c["part"])]
    check("english edition audio stays en",
          bool(_ins3) and _ins3[0]["body"]["snippet"]["defaultAudioLanguage"]
          == "en", _ins3[0]["body"]["snippet"] if _ins3 else "no insert")
    check("no empty localizations part",
          bool(_ins3) and "localizations" not in str(_ins3[0]["part"]),
          _ins3[0]["part"] if _ins3 else "no insert")
    _caps3 = [c["body"]["snippet"]["language"] for c in _yt3.calls
              if c["part"] == "snippet"]
    check("english edition ships en + hi captions", _caps3 == ["en", "hi"],
          _caps3)

    # 5. the sidecar the render actually writes is the one the ship reads
    #    (it read "<..._final>.meta.json" while the writer made
    #    "<..._final.mp4>.meta.json", so localized titles died on disk).
    _sc = _fp + ".meta.json"
    with open(_sc, "w", encoding="utf-8") as f:
        json.dump({"localizations": {"ar": {"title": "شُوف",
                                             "description": ""}}}, f)
    check("ship reads the render's sidecar",
          ue.load_localizations(_fp).get("ar", {}).get("title") == "شُوف",
          ue.load_localizations(_fp))

# 6. REACH (owner order 2026-12-16: "we still didn't get a single view up till
#    this moment"). Measured on the night's public upload EEXoGVmq94I: the API
#    returned tags:null, embeddable:False, publicStatsViewable:False. Three
#    fields the ship controls for free, all three pointing away from being
#    found. A finished film that cannot be embedded, counted or searched is
#    shipped into a locked room.
    from content_gen import tags_for as _tfM
    _HL = "Side Hustle Ideas For Nurses With Flexible Hours"
    # Stubs live in pairs. Every upload_video call runs the reach-caption
    # leg; leaving translate_fast restored would spend vendor quota on a
    # metadata test, and this file promises "Offline, sandboxed".
    script_ai.translate_fast = (
        lambda texts, lang, budget=0:
        [f"हिन्दी {i}" for i in range(len(texts))])
    def _clr():
        for _op in (Path(TMP) / ".forge" / "outbox.jsonl",
                    Path(TMP) / ".uploads.json"):
            try:
                os.remove(_op)
            except OSError:  # noqa: BLE001
                pass
    _clr()
    _yt4 = _FakeYT()
    ue.upload_video(_yt4, _fp, _HL, "desc", None, category="22",
                    thumbnail_path=None, publish_at=None,
                    localizations={}, niche="Finance")
    _ins4 = [c for c in _yt4.calls if c["part"] and "snippet,status" in
             str(c["part"])]
    _sn4 = _ins4[0]["body"]["snippet"] if _ins4 else {}
    _st4 = _ins4[0]["body"].get("status", {}) if _ins4 else {}
    check("a tag-less ship still carries search terms",
          isinstance(_sn4.get("tags"), list) and len(_sn4.get("tags") or []) >= 3,
          _sn4.get("tags"))
    check("the fallback names the video's own subject",
          "nurses" in [str(t).lower() for t in _sn4.get("tags") or []],
          _sn4.get("tags"))
    # The ship builds evidence from what it actually sent: the final title and
    # the promoted/disclaimed description, not the caller's inputs.
    _ev4 = ue._tag_evidence(_fp, _sn4.get("title", _HL),
                            _sn4.get("description", ""))
    _exp4 = cg.sanitize_tags(cg.tags_for(_HL, "Finance", _ev4),
                             _HL, "Finance", _ev4)
    check("the tags have ONE owner: the ship asks content_gen, it does not "
          "keep a second dictionary",
          _sn4.get("tags") == _exp4, (_sn4.get("tags"), _exp4))
    check("an embeddable-off video is unreachable from every site that "
          "embeds", _st4.get("embeddable") is True, _st4)
    check("own stats stay viewable, or the machine flies blind",
          _st4.get("publicStatsViewable") is True, _st4)
    check("PLANTED: a lane that tagged nothing is not a reason to ship nothing",
          bool(_ins4) and len(_sn4.get("tags") or []) >= 3,
          "an empty tags list reached the API")
    # The fallback is a fallback: research-written tags are never overwritten
    # by a guess, however tidy the guess looks.
    _clr()
    _yt5 = _FakeYT()
    ue.upload_video(_yt5, _fp, _HL, "desc", ["night shift nurse income"],
                    category="22", thumbnail_path=None, publish_at=None,
                    localizations={}, niche="Finance")
    _sn5 = [c for c in _yt5.calls if c["part"] and "snippet,status" in
            str(c["part"])][0]["body"]["snippet"]
    check("written tags are never replaced by the fallback",
          "night shift nurse income" in _sn5.get("tags"), _sn5.get("tags"))
    check("and the ship leads with the subject this title actually names",
          _sn5.get("tags")[0] in cg.subject_tags(_HL),
          (_sn5.get("tags")[:2], cg.subject_tags(_HL)))
    # The tag list the machine actually published, read back off the channel
    # 2026-12-16: the brain's answer reached YouTube unscreened.
    _G1 = ["Garrett", "Name", "Reisman", "Stories", "horror stories",
           "mystery stories", "myths and legends", "scary stories", "seafloor",
           "storytime", "subject"]
    _G2 = ["Finance", "earn", "entrepreneurship", "from", "home",
           "make money online", "million", "money", "money blueprint", "online",
           "passive income", "people", "side hustle"]
    _G3 = ["ai", "ai tools", "aitools", "artificialintelligence", "automation",
           "future tech", "futuretech", "make money with ai", "shorts",
           "side hustle", "software", "tech"]
    _s1 = cg.sanitize_tags(_G1, "The eyeball Reisman met under the seafloor",
                           "stories")
    _s2 = cg.sanitize_tags(_G2, "How do 33 million people earn money online "
                                "from home", "finance")
    check("planted: the prompt's own headings never ship as search terms",
          not ({"name", "subject", "topic", "keyword", "shorts"} &
               {str(t).lower() for t in _s1 + _s2}), _s1 + _s2)
    check("planted: a bare preposition or a bare count word is not a tag",
          not ({"from", "with", "for", "people", "million", "online", "earn",
                "home", "ai", "free", "stories"} &
               {str(t).lower() for t in _s1 + _s2}), _s1 + _s2)
    check("the ship keeps the tag budget YouTube allows and stays inside it",
          all(len(t) <= 30 for t in _s1 + _s2)
          and len(_s1) <= 15 and len(_s2) <= 15
          and sum(len(t) + 1 for t in _s1 + _s2) > 20,
          (len(_s1), len(_s2)))
    _s3 = cg.sanitize_tags(_G3, "The Wrapper Method: 3 Free Tools, One Page",
                           "tech")
    _s4 = cg.sanitize_tags(_G3, "An idle RTX 5090 pays nothing: rent it at "
                                "$0.50 an hour", "tech")
    check("planted: two videos in one lane no longer ship one tag list",
          _s3 != _s4 and _s3[0] == "Wrapper Method", (_s3[:3], _s4[:3]))
    check("the screen never raises on the shapes a brain answers with",
          isinstance(cg.sanitize_tags(None, None, None), list)
          and isinstance(cg.sanitize_tags({"tags": "x"}, "", ""), list)
          and isinstance(cg.sanitize_tags("atlantis, space shuttle, Name",
                                          "Space Shuttle Atlantis Comes Home",
                                          "history"), list)
          and cg.sanitize_tags(["Name", "subject", "tags"], "", "") == [],
          cg.sanitize_tags(["Name", "subject", "tags"], "", ""))

    # Tags must never become a crash on the one lane that cannot afford one:
    # a title that is None, a niche that is a number, a list nobody expected.
    check("a broken title cannot break the tag leg",
          isinstance(ue._fallback_tags(None, None), list)
          and isinstance(ue._fallback_tags(17, {"a": 1}), list),
          ue._fallback_tags(None, None))
    # defaultLanguage is the WRITTEN tongue, not a constant. An Arabic pair
    # labelled "en" is YouTube ranking a foreign video for the wrong audience.
    _AR = "كيف تربح المال من الإنترنت بدون وجه"
    check("an arabic-written pair is labelled arabic",
          ue._written_language(_AR, "وصف عربي كامل عن الربح من الإنترنت")
          == "ar", ue._written_language(_AR, "وصف عربي كامل عن الربح من الإنترنت"))
    check("an english pair is still labelled english",
          ue._written_language("How to earn with three free tools", "desc")
          == "en", ue._written_language("How to earn with three free tools",
                                        "desc"))
    check("the written tongue and the spoken tongue are different questions",
          ue._written_language(_AR, _AR) == "ar"
          and ue.spoken_language(os.path.join(AUDIO,
                                              "ZZ_absent_final.mp4")) == "en")
    check("an undecidable pair defaults to English, never to a crash or blank",
          ue._written_language(None, None) == "en"
          and ue._written_language("12345", None) == "en",
          repr(ue._written_language("12345", None)))
    # The wiring is the rule: a helper nobody calls is a comment.
    _ue_src = open(os.path.join(BASE, "upload_engine.py"),
                   encoding="utf-8").read()
    _body = _ue_src[_ue_src.index("def upload_video"):]
    check("the request body itself asks both helpers",
          "_ship_tags(tags, title, niche," in _body
          and "_tag_evidence(file_path, title, description)" in _body
          and '"defaultLanguage": _written_language(title, description)'
          in _body, "the fields are set beside each other in the body")
    check("no language field is pinned to a constant on the ship leg",
          '"defaultLanguage": "en"' not in _body, "a hardcoded 'en' returns")
    check("the tag owner lives in content_gen, not in the ship",
          "from content_gen import tags_for" in _ue_src
          and "MID_TAGS" not in _ue_src,
          "upload_engine must not grow its own tag vocabulary")

# 7. THE STAMP, THE SHELF AND THE CUT (measured on the public ship
#    TVzZoRBNY9Q, "Why the Swing Stops Moving" -- a ghost story). Three pieces
#    of the ship wrote garbage about a good video: the honesty stamp was the
#    money clause ("Not financial advice. Results vary...") on a film with no
#    money in it; the category was the bare default 22 (People & Blogs) while
#    the lane table has always said stories -> 24; the tags fell back to the
#    title's bare verbs ("Stops", "Moving"); and the chapter rows were cut at
#    45 characters, mid-word, in public.
    import content_gen as _cgM
    _clr()
    _yt6 = _FakeYT()
    ue.upload_video(_yt6, _fp, "Why the Swing Stops Moving",
                    "Why was the kid still swinging when the party started?",
                    None, category="22", thumbnail_path=None, publish_at=None,
                    localizations={}, niche="stories")
    _ins6 = [c for c in _yt6.calls if c["part"] and "snippet,status" in
             str(c["part"])]
    _sn6 = _ins6[0]["body"]["snippet"] if _ins6 else {}
    check("a story lane ships no money clause",
          "Not financial advice" not in str(_sn6.get("description")),
          str(_sn6.get("description"))[-160:])
    check("and it still says the voice is not a person",
          "AI-narrated" in str(_sn6.get("description")),
          str(_sn6.get("description"))[-80:])
    check("a story is filed with stories, not with 'People & Blogs'",
          str(_sn6.get("categoryId")) == "24", _sn6.get("categoryId"))
    check("the fallback tags carry no bare verb",
          not ({"stops", "moving", "left", "gets"} &
               {str(t).lower() for t in _sn6.get("tags") or []}),
          _sn6.get("tags"))
    check("the fallback tags do carry the subject, as a phrase",
          any("swing" in str(t).lower() for t in _sn6.get("tags") or []),
          _sn6.get("tags"))
    # 2026-12-16, read back off the live API on the shipped cat short
    # (81qfxbT3Llo): tags came back ["Animals","cats land","during fall","feet
    # during","land feet","sea creatures"]. Three of six were invented word glue --
    # the pair loop joined title words that the title never says next to each other
    # ("land ON feet DURING fall") -- and the last was a claim the video never
    # makes, kept because "creatures" appeared and the 3-letter "sea" was too short
    # for the veto to require. A tag is a promise to the search index; these were
    # not promises about anything.
    _cev = ("Why cats land on feet during fall. Why a cat always lands on its feet. "
            "The righting reflex turns a falling cat upright in the air. A cat with a "
            "hurt leg still finds its righting reflex, and the righting reflex of every "
            "cat begins in the first weeks. Studies of falls from seven stories found "
            "fewer broken legs in a cat that had more room to finish the turn.")
    _ct = _cgM.tags_for("Why cats land on feet during fall", "Animals", _cev)
    check("PLANTED: two title words the video never says together are not a tag",
          "feet during" not in _ct and "land feet" not in _ct and "during fall"
          not in _ct, _ct)
    check("and the words this video repeats four times DO carry the list",
          "cat" in _ct and "righting reflex" in _ct, _ct)
    check("PLANTED: a lane tag is refused when its short modifier is unsupported",
          "sea creatures" not in _ct, _ct)
    check("the veto counts a three-letter word as a claim, not as noise",
          not _cgM._tag_supports("sea creatures", "the creatures ran fast"),
          _cgM._tag_supports("sea creatures", "the creatures ran fast"))
    check("PLANTED: and a word is matched as a word, not inside another word",
          not _cgM._tag_supports("note", "nothing happened at the seashore"),
          _cgM._tag_supports("note", "nothing happened"))
    check("inflection still answers: history is in the family of historical",
          _cgM._tag_supports("ancient history", "an ancient historical record"))
    # The record has to agree with the upload. Measured the same day: seven
    # consecutive sidecars wrote "tags": [] while the live snippet carried six to
    # eight screened tags, because the sidecar was written from the metadata lane's
    # first answer and the screen ran afterwards. Every later reader -- the archive,
    # the console, a re-upload -- believed the file.
    _side_p = _fp + ".meta.json"
    with open(_side_p, "w", encoding="utf-8") as _fhM:
        json.dump({"title": "Why cats land on feet during fall", "tags": [],
                   "topic": "Why a cat always lands on its feet"}, _fhM)
    _roked = ue._record_shipped_tags(_fp, ["Animals", "righting reflex", "cat"])
    with open(_side_p, encoding="utf-8") as _fhM:
        _side_back = json.load(_fhM)
    check("PLANTED: the sidecar ends up holding the tags that were SENT",
          _roked and _side_back.get("tags") == ["Animals", "righting reflex", "cat"]
          and _side_back.get("topic") == "Why a cat always lands on its feet",
          _side_back)
    check("and a video with no sidecar gets no invented one",
          ue._record_shipped_tags(_fp + "_nowhere.mp4", ["x"]) is False
          and not os.path.exists(_fp + "_nowhere.mp4.meta.json"))
    _clr()
    _yt7 = _FakeYT()
    ue.upload_video(_yt7, _fp, "5 side hustles for nurses",
                    "Charge $200 per invoice on weekends.", None,
                    category="22", thumbnail_path=None, publish_at=None,
                    localizations={}, niche="finance")
    _sn7 = [c for c in _yt7.calls if c["part"] and "snippet,status" in
            str(c["part"])][0]["body"]["snippet"]
    check("a lane that promises money still carries the money clause",
          "Not financial advice" in str(_sn7.get("description")),
          str(_sn7.get("description"))[-120:])
    # The clause follows the CLAIM, not the label: a Finance lane video that
    # never mentions money is not a financial claim.
    check("and the clause is not applied because a dropdown said so",
          "Not financial advice" not in _cgM.with_disclaimer(
              "A quiet lighthouse and the keeper who never left", "finance"),
          _cgM.with_disclaimer("A quiet lighthouse", "finance")[-90:])
    # An explicit category from the metadata lane is a decision; the fallback
    # must not quietly overrule it.
    _clr()
    _yt8 = _FakeYT()
    ue.upload_video(_yt8, _fp, "Why the Swing Stops Moving", "a swing story",
                    None, category="27", thumbnail_path=None, publish_at=None,
                    localizations={}, niche="stories")
    _sn8 = [c for c in _yt8.calls if c["part"] and "snippet,status" in
            str(c["part"])][0]["body"]["snippet"]
    check("a category the lane chose is never overwritten",
          str(_sn8.get("categoryId")) == "27", _sn8.get("categoryId"))
    _clr()

    import main as _mnM
    _LONG = "Check the child's outfit: note a hoodie and gloves even on a " \
            "warm summer night."
    _lbl = _mnM.chapter_label(_LONG)
    check("a chapter row ends on a whole word",
          _LONG.startswith(_lbl) and _lbl[-1] != "d"
          and " " in _lbl and len(_lbl) <= 44, _lbl)
    check("and it never ends on a connector either",
          not _lbl.lower().endswith((" and", " the", " of", " with", " to")),
          _lbl)
    check("a short line ships untouched",
          _mnM.chapter_label("The hook lands") == "The hook lands",
          _mnM.chapter_label("The hook lands"))
    check("one cut is enough: no row loses its only word",
          _mnM.chapter_label("Xxxxxxxxxxxx yyyyyyyyyyyy zzzzzzzzzzzz")
          .strip() != "", _mnM.chapter_label("Xxxxxxxxxxxx yyyyyyyyyyyy"))
    # Live audit of the three videos published 2026-12-16: every row was a raw
    # length cut -- "Outside that underwater habitat, pitch", "Reisman put on
    # his mask and switched", "Follow to explore more dark records from",
    # "time to first", "online stores generate". A row that stops on a word
    # needing a noun after it is a truncated sentence sitting on the seek bar.
    for _raw, _want in (
            ("Outside that underwater habitat, pitch darkness filled the frame",
             "Outside that underwater habitat"),
            ("Follow to explore more dark records from the same archive weekly",
             "Follow to explore more dark records"),
            ("Compare startup costs and time to first payout this month",
             "Compare startup costs and time"),
            ("Hostinger data shows online stores generate revenue in days",
             "Hostinger data shows online stores"),
            ("That flashlight beam revealed a huge eyeball staring back at him",
             # This row used to be pinned as "That flashlight beam revealed",
             # which is the truncation the owner saw on the public shelf: the
             # 44-character window happened to land on a verb that needs an
             # object. The hungry-verb law now trims it to a whole thought.
             "That flashlight beam"),
            ("Why was the kid still swinging when the party ended quietly",
             "Why was the kid still swinging"),
            ("At night, the swing started creaking even though nobody "
             "was near it at all", "At night, the swing started creaking")):
        check(f"PLANTED: the row ends on a clause, not a cut: {_want[:20]}",
              _mnM.chapter_label(_raw) == _want, _mnM.chapter_label(_raw))
    check("PLANTED: a seam is not trimmed a second time into a stub",
          _mnM.chapter_label(_LONG) == "Check the child's outfit",
          _mnM.chapter_label(_LONG))
    check("and the seam floor keeps a row long enough to name the section",
          len(_mnM.chapter_label("At x, the swing started creaking even "
                                 "though nobody was near it")) >= 19,
          _mnM.chapter_label("At x, the swing started creaking even though "
                             "nobody was near it"))
    check("the tail list carries the words this machine actually shipped",
          set(_mnM._CHAPTER_TAIL) >= {"from", "when", "huge", "generate",
                                      "first", "kept", "switched", "got",
                                      "per", "against", "plain"},
          "a word that ended a live row must be in the list")
    # The word list is one half; the shape of the sentence is the other. All
    # four rows below are the live shape of the oR_rXEYiD3M chapters rebuilt
    # the same morning (the edit map for that run is long gone, so the labels
    # were re-cut by hand and the cutter had to learn the same three lessons).
    check("PLANTED: a row cannot end on a bare count that lost its noun",
          _mnM.chapter_label("The first $0.50 soap business mistake costs "
                             "2 weekends. Skip it like this")
          == "The first $0.50 soap business mistake",
          _mnM.chapter_label("The first $0.50 soap business mistake costs "
                             "2 weekends. Skip it like this"))
    check("PLANTED: a row cannot end on a noun riding on its article",
          _mnM.chapter_label("Finally, ship with a single-layer padded "
                             "envelope, keeping the $15 price intact")
          == "Finally, ship with a single-layer",
          _mnM.chapter_label("Finally, ship with a single-layer padded "
                             "envelope, keeping the $15 price intact"))
    check("PLANTED: but a row that ends on a two-word article pair keeps it",
          _mnM.chapter_label("Bookmark this video if you'll start a soap "
                             "flip within the next 7 days today")
          == "Bookmark this video if you'll start a soap",
          _mnM.chapter_label("Bookmark this video if you'll start a soap "
                             "flip within the next 7 days today"))
    check("PLANTED: an adjective after a linking verb is a finished row",
          _mnM.chapter_label("The room went dark and the price stayed low "
                             "for years after that season")
          == "The room went dark and the price stayed low",
          _mnM.chapter_label("The room went dark and the price stayed low "
                             "for years after that season"))
    check("a starved trim returns the row, never nothing",
          _mnM.chapter_label("And the of") == "And the of"
          and _mnM.chapter_label("Xxxxxxxxxxxx yyyyyyyyyyyy and") is not None,
          repr(_mnM.chapter_label("Xxxxxxxxxxxx yyyyyyyyyyyy and")))
    check("no chapter row is ever built from a None label",
          "None" not in _mnM.chapters_for(""),
          repr(_mnM.chapters_for("")))
    check("the wiring is real: the ship hands the niche to the stamp",
          "_disc(description, niche or \"\")" in _body,
          "the disclaimer is being called without a lane again")
finally:
    try:
        script_ai.translate_fast = _orig_tr
    except Exception:  # noqa: BLE001
        pass
    outbox.OUTPUT_DIR = _OUTBOX_DIR
    for _p in (SCRATCH_SIDECAR,):
        try:
            os.remove(_p)
        except Exception:  # noqa: BLE001
            pass
    shutil.rmtree(TMP, ignore_errors=True)

# ---- the lane decides the shelf the video lands on ---------------------
# Measured 2026-12-16 on TVzZoRBNY9Q: a ghost story shipped under "People &
# Blogs", which is the id for "no idea where to put this". The table existed
# all along; nothing asked it.
from content_gen import CATEGORY_BY_LANE as _CBL  # noqa: E402
from content_gen import category_for as _catS  # noqa: E402
import controller_qt as _cqS  # noqa: E402

_YT_IDS = {"1": "Film & Animation", "2": "Autos & Vehicles", "10": "Comedy",
           "15": "Pets & Animals", "17": "Sports", "19": "Travel & Events",
           "20": "Gaming", "22": "People & Blogs", "24": "Entertainment",
           "25": "News & Politics", "26": "Howto & Style", "27": "Education",
           "28": "Science & Technology", "29": "Nonprofits & Activism"}
_unknown = [n for n in _cqS.NICHES if not _catS(n)]
check("every lane the app can run has a shelf to land on",
      not _unknown, "no category for: " + ", ".join(_unknown))
_wrong = [f"{k}={v}" for k, v in _CBL.items() if str(v) not in _YT_IDS]
check("and every shelf is a category YouTube actually accepts",
      not _wrong, ", ".join(_wrong))
check("the placeholder is the only thing the mapping is allowed to replace",
      _catS("stories") == "24" and _catS("sports") == "17"
      and _catS("animals") == "15",
      f"stories={_catS('stories')} sports={_catS('sports')} "
      f"animals={_catS('animals')}")
check("an unknown lane gets no guess, so the caller keeps its own answer",
      _catS("underwater basket weaving") == "" and _catS("") == ""
      and _catS(None) == "", repr(_catS("underwater basket weaving")))
check("the wiring is real: the ship asks the lane before it files",
      "_mapped and str(category or \"22\") == \"22\"" in
      pathlib.Path(__file__).with_name("upload_engine.py").read_text(
          encoding="utf-8"),
      "upload_engine no longer replaces only the placeholder")

# ---------------------------------------------------------------------------
# RETITLING A LIVE VIDEO
# `set_title` existed for hours before a real retitle ran, and that run found
# the bug: the write landed on YouTube, the single read-back issued a breath
# later still returned the OLD title, and the job was journaled
# "confirmed: false" for a change that was live (measured 2026-12-16 on
# Sn_C7yvSUTU). A proof that can lose a race is not a proof. Nothing here
# touches the channel: the service and the read are fakes, the journal goes
# to the sandbox.
# ---------------------------------------------------------------------------
_live_title = ["Underwater habitat terror: Reisman's story"]
_law_title = "The eyeball Reisman met under the seafloor"
_sent = []
_sleeps = []
_SNIP = {"title": _live_title[0],
         "description": "the live description",
         "tags": ["scary stories", "storytime"],
         "categoryId": "24", "defaultLanguage": "en",
         "defaultAudioLanguage": "en"}


class _FakeApi:
    def __init__(self, svc):
        self.svc = svc

    def videos(self):
        return self

    def update(self, part=None, body=None):
        _sent.append((part, body))
        _live_title[0] = body["snippet"]["title"]
        self.svc.armed = True  # the lag only exists AFTER a write
        return self

    def execute(self):
        return {"snippet": {"title": _live_title[0]}}


class _LagService:
    """A service that keeps answering with the OLD title for `lag` reads after
    a write -- which is what YouTube did to the first real retitle."""

    def __init__(self, lag=1):
        self.lag = lag
        self.armed = False

    def videos(self):
        return _FakeApi(self)


def _fake_read(video_id, part="snippet", youtube=None, **kw):
    _back = dict(_SNIP)
    _back["title"] = _live_title[0]
    if isinstance(youtube, _LagService) and youtube.armed and youtube.lag > 0:
        youtube.lag -= 1
        _back["title"] = _SNIP["title"]  # the stale answer that fooled the code
    return {"id": video_id, "snippet": _back}


_real_read = ue.read_video
_real_base = ue._BASE
_real_sleep = ue.time.sleep
ue.read_video = _fake_read
ue._BASE = pathlib.Path(TMP)
ue.time.sleep = lambda s: _sleeps.append(s)
try:
    _live_title[0] = _SNIP["title"]
    _sent.clear()
    _r = ue.set_title("VID1", _law_title, topic="Garrett Reisman seafloor",
                      niche="Stories", youtube=_LagService(lag=1))
    check("PLANTED: a read-back that lags one beat is still a confirmation",
          _r["ok"] is True, _r["why"])
    check("and it waited instead of declaring defeat", _sleeps, "no retry")
    check("the write carried the live tags, not an empty snippet",
          _sent and _sent[0][1]["snippet"]["tags"] == ["scary stories",
                                                       "storytime"],
          _sent[-1][1]["snippet"].get("tags") if _sent else "no write")
    check("and the shelf stayed where it was",
          _sent and str(_sent[0][1]["snippet"]["categoryId"]) == "24")
    _live_title[0] = _SNIP["title"]
    _sent.clear()
    _waited_a = len(_sleeps)

    def _never(video_id, part="snippet", youtube=None, **kw):
        return {"id": video_id, "snippet": dict(_SNIP)}

    ue.read_video = _never
    _r2 = ue.set_title("VID1", _law_title, topic="Garrett Reisman seafloor",
                       niche="Stories", youtube=_LagService(lag=0))
    check("a title that never arrives is NOT called done",
          _r2["ok"] is False and "YouTube reports" in _r2["why"],
          _r2["why"])
    check("and the wait is bounded, not endless",
          1 <= len(_sleeps) - _waited_a <= 4,
          f"{len(_sleeps) - _waited_a} waits")
    ue.read_video = _fake_read
    _sent.clear()
    _r3 = ue.set_title("VID1", "Underwater habitat terror: Reisman's story",
                       topic="Garrett Reisman seafloor", niche="Stories",
                       youtube=_LagService(lag=0))
    check("PLANTED: a retitle cannot smuggle in a line the door refuses",
          _r3["ok"] is False and "title law" in _r3["why"], _r3["why"])
    check("and it says no BEFORE touching the channel", not _sent,
          "a write went out under a refused title")
    check("an empty ask is refused without a call",
          ue.set_title("", _law_title)["ok"] is False
          and ue.set_title("VID1", "   ")["ok"] is False)
    # -----------------------------------------------------------------------
    # A DESCRIPTION IS NOT ONE LONG LINE
    # set_title cleaned the text with `" ".join(description.split())`, which is
    # right for a title and wrong for a description: every newline goes with it.
    # Measured 2026-12-16 on oR_rXEYiD3M, where a retitle that carried a
    # description landed with 0 newlines and a "Chapters:" block flattened into
    # one unclickable sentence -- the chapters are the part of a Short's
    # description a viewer actually uses.
    # -----------------------------------------------------------------------
    _live_title[0] = _SNIP["title"]
    _sent.clear()
    _multi = ("A $0.50 bar sells for $15\n\n   Stop the fluff.\nChapters:\n"
              "0:00 The first mistake costs 2\n0:05 Open eBay   and look\n\n\n\n"
              "0:11 Buy bulk")
    ue.set_title("VID1", _law_title, description=_multi,
                 topic="Garrett Reisman seafloor", niche="Stories",
                 youtube=_LagService(lag=0))
    _dS = _sent[-1][1]["snippet"]["description"] if _sent else ""
    check("PLANTED: a retitle keeps a description on its own lines",
          _dS.count("\n") == 7
          and any(_l.startswith("0:00 ") for _l in _dS.split("\n")),
          repr(_dS[:80]))
    check("and the horizontal noise still collapses",
          "Open eBay and look" in _dS and "  " not in _dS, repr(_dS[:90]))
    _sent.clear()
    ue.set_title("VID1", _law_title, topic="Garrett Reisman seafloor",
                 niche="Stories", youtube=_LagService(lag=0))
    check("an empty description sends the live text back untouched",
          _sent and _sent[-1][1]["snippet"]["description"]
          == _SNIP["description"],
          (_sent[-1][1]["snippet"]["description"][:40] if _sent else "no write"))

    _jl = pathlib.Path(TMP) / "output" / ".retitle_log.jsonl"
    _rows = ([json.loads(_x) for _x in _jl.read_text(encoding="utf-8").splitlines()
              if _x.strip()] if _jl.exists() else [])
    check("the journal recorded the confirmation, with the old title kept",
          any(_x.get("id") == "VID1" and _x.get("now") == _law_title
              and _x.get("confirmed") is True
              and _x.get("was") == _SNIP["title"] for _x in _rows),
          f"{len(_rows)} rows")
    check("and a write that never confirmed was journaled as unconfirmed",
          any(_x.get("confirmed") is False for _x in _rows), "no honest row")
finally:
    ue.read_video = _real_read
    ue._BASE = _real_base
    ue.time.sleep = _real_sleep

# ---- tags are a claim about THIS video (measured 2026-12-16) ----
# The shipped Atlantis Short carried "ancient history", "lost civilizations" and
# "historical mysteries" on a 1988 space-shuttle wing, because every lane tag is
# written for the whole lane at once and nothing compared the list to the words
# this video actually says.
_SHUTTLE = ("Atlantis launches to orbit. During STS-27 in 1988 a piece of "
            "insulation from the right solid rocket booster struck the orbiter "
            "and broke more than 700 tiles. Mission control called the damage "
            "lights and shadows and cleared the orbiter to land.")
_ANGKOR = ("Angkor Wat, the lost civilization. Ancient history of the Khmer "
           "empire: hydraulic cities, religious mysteries, and the record of "
           "how the capital was abandoned.")
_HISTORY_TAGS = ["History", "history facts", "ancient history",
                 "lost civilizations", "historical mysteries", "on this day"]

_sidecar_video = pathlib.Path(TMP) / "output" / "plant_atlantis.mp4"
_sidecar_video.parent.mkdir(parents=True, exist_ok=True)
_sidecar_video.write_bytes(b"\x00")
(_sidecar_video.parent / (_sidecar_video.name + ".meta.json")).write_text(
    json.dumps({"topic": "Space Shuttle Atlantis insulation strike",
                "title": "Atlantis launches to orbit", "niche": "History"}),
    encoding="utf-8")
try:
    import research_engine as _RE_tags
    _RE_tags.save("Space Shuttle Atlantis insulation strike",
                  [{"text": _SHUTTLE, "url": "https://example.org/atlantis",
                    "kind": "web"}], "STS-27 insulation strike", "tag-plant")
except Exception as _e_tags:  # noqa: BLE001
    print(f"  (shelf plant unavailable: {_e_tags})")

check("PLANTED: a lane tag this video never mentions cannot ship",
      not any(t in ue._ship_tags(list(_HISTORY_TAGS), "Atlantis launches to orbit",
                                 "History", _SHUTTLE)
              for t in ("ancient history", "lost civilizations",
                        "historical mysteries")),
      ue._ship_tags(list(_HISTORY_TAGS), "Atlantis launches to orbit",
                    "History", _SHUTTLE))
check("the same list survives on the video it describes",
      {"ancient history", "lost civilizations"} <= set(
          ue._ship_tags(list(_HISTORY_TAGS), "Angkor the lost city", "History",
                        _ANGKOR)),
      ue._ship_tags(list(_HISTORY_TAGS), "Angkor the lost city", "History",
                    _ANGKOR))
check("and with no text to judge against, nothing is vetoed on a guess",
      len(ue._ship_tags(list(_HISTORY_TAGS), "Atlantis launches to orbit",
                        "History", "")) >= 4)
check("PLANTED: the fallback cannot smuggle the refused tags back in",
      not any(t in ue._ship_tags([], "Atlantis launches to orbit", "History",
                                 _SHUTTLE)
              for t in ("ancient history", "lost civilizations")),
      ue._ship_tags([], "Atlantis launches to orbit", "History", _SHUTTLE))
check("the subject of the video still reaches the list, not only the lane",
      any("atlantis" in t for t in ue._ship_tags(
          [], "Atlantis launches to orbit", "History", _SHUTTLE)),
      ue._ship_tags([], "Atlantis launches to orbit", "History", _SHUTTLE))
_ev_side = ue._tag_evidence(str(_sidecar_video), "a title", "a description")
check("_tag_evidence pulls the sidecar's topic and the shelf written for it",
      "atlantis insulation strike" in _ev_side.lower()
      and "sts-27" in _ev_side.lower(), _ev_side[:90])

# ---- 2026-12-16 c: the Instagram half of a ship -------------------------------
# Measured on the live channel 2026-12-16: the YouTube side had a screened tag
# list, and the reel that carried the SAME video posted with no hashtag block at
# all -- its caption was the raw YouTube description, "Sources:" and four bare
# wikipedia URLs included, on the one surface where a link cannot be tapped. Two
# files own that now: content_gen.hashtags_for shapes the tags, and
# reels_engine.ig_caption writes the caption.
import re as _re5

_H_TAGS = ["Animals", "righting reflex", "cat righting", "cats land", "cat",
           "righting", "reflex", "legs"]
_ht = cg.hashtags_for(_H_TAGS)
check("PLANTED: a two-word tag is ONE camel-case tag, never two",
      "#RightingReflex" in _ht, _ht)
check("PLANTED: a phrase outranks a bare category word",
      _ht.index("#CatsLand") < _ht.index("#Animals"), _ht)
check("the block is bounded so the caption stays readable",
      0 < len(_ht) <= 6 and len(cg.hashtags_for(_H_TAGS, limit=2)) == 2, _ht)
check("PLANTED: #The and #A are not hashtags",
      cg.hashtags_for(["the", "a", "an", "cats land"]) == ["#CatsLand"],
      cg.hashtags_for(["the", "a", "an", "cats land"]))
check("punctuation dies before it reaches the frame",
      all(_re5.match(r"^#[A-Za-z0-9]+$", h) for h in
          cg.hashtags_for(["o'clock hour", "well-known rate", "STS-27 (1988)"])),
      cg.hashtags_for(["o'clock hour", "well-known rate", "STS-27 (1988)"]))
check("PLANTED: nothing at all in, nothing at all out -- and no raise",
      cg.hashtags_for([]) == [] and cg.hashtags_for(None) == []
      and cg.hashtags_for([None, "", "   ", "x"]) == [],
      cg.hashtags_for([None, "", "   ", "x"]))

import reels_engine as RE

_meta = {"title": "Why cats land on feet during fall", "niche": "Animals",
         "topic": "Why a cat always lands on its feet", "tags": _H_TAGS,
         "description": "Why do cats always land on their feet?\n\nSources:\n"
                        "https://en.wikipedia.org/wiki/Cat_righting_reflex\n"
                        "https://www.scientificamerican.com/article/x/\n"}
_cap = RE.ig_caption(_meta)
check("PLANTED: the source wall is cut out of the reel caption",
      "Sources:" not in _cap and "wikipedia.org" not in _cap, _cap[:130])
check("PLANTED: the reel caption carries the hashtag block",
      "#RightingReflex" in _cap, _cap[-90:])
check("the hook line survives the rewrite",
      "land on their feet" in _cap, _cap[:90])
# This check used to name the host: `_cap.count("jojo-tools") == 1`. That is how
# a dead link survived — the suite pinned the dead tunnel's PRESENCE in every
# caption, so removing it would have gone red while publishing it never did.
# The law is placement, and placement is planted, not inherited from a constant.
check("no site named means no promo line in a caption",
      "workers.dev" not in _cap and "Free creator tools" not in _cap,
      _cap[-110:])
_site_back = (cg.SITE_URL, cg.SITE_PROMO)
cg.SITE_URL = "https://tools.jojo.example"
cg.SITE_PROMO = "Free creator tools: https://tools.jojo.example"
try:
    _cap2 = RE.ig_caption(_meta)
    check("PLANTED: a named site rides once, and BEFORE the tags",
          _cap2.count("tools.jojo.example") == 1
          and "#" in _cap2
          and _cap2.index("tools.jojo.example") < _cap2.index("#"),
          _cap2[-110:])
finally:
    cg.SITE_URL, cg.SITE_PROMO = _site_back
check("a sidecar with no recorded tags still gets the tag lane's words",
      "#" in RE.ig_caption({"title": "Atlantis launches to orbit",
                            "niche": "History",
                            "description": "STS-27 flew in 1988.\n\nSources:\n"
                                           "https://en.wikipedia.org/wiki/X"}),
      "")
check("PLANTED: a caption with nothing in it returns nothing, not a bare stamp",
      RE.ig_caption(None, "") == ""
      and RE.ig_caption({}, "Bare Title").startswith("Bare Title"),
      (RE.ig_caption(None, ""), RE.ig_caption({}, "Bare Title")[:40]))
check("and the ship path uses it, not the raw description",
      "ig_caption(" in open(os.path.join(BASE, "reels_engine.py"),
                    encoding="utf-8").read(), "")

# ---- 2026-12-16 d: one handle, owned by one file ------------------------------
# "@JojoMoneyTips" was typed into four live files, so a second lane stamped main's
# brand on its own frames and the interface checkbox could not tell a saved handle
# from a default. The literal now lives exactly once: content_gen.BRAND_HANDLE.
_LIT = "@JojoMoneyTips"
_hits = []
for _f in ("series.py", "studio_agents.py", "smoke_test.py", "app.py", "main.py",
           "video_engine.py", "upload_engine.py", "reels_engine.py",
           "storyboard_review.py"):
    for _ln in open(os.path.join(BASE, _f), encoding="utf-8").read().splitlines():
        if _LIT in _ln and not _ln.strip().startswith("#"):
            _hits.append(f"{_f}: {_ln.strip()[:56]}")
check("PLANTED: no live file retypes the house handle", not _hits, _hits[:3])
check("PLANTED: a lane render asks the registry, not a literal",
      "channel_handle" in open(os.path.join(BASE, "studio_agents.py"),
                              encoding="utf-8").read(), "")
check("and a saved series row keeps whatever handle the owner chose",
      'or _brand_handle()' in open(os.path.join(BASE, "series.py"),
                                  encoding="utf-8").read(), "")
import series as _SE
check("the sentinel stays truthy so the interface checkbox still lights",
      bool(_SE._brand_handle()), _SE._brand_handle())
# Sandboxed: save_series writes output/.series.json, and a test row must never
# join the owner's real series list.
_SE_path_real = _SE._path
_SE._path = lambda: Path(TMP) / "zz_series.json"
try:
    _SE.save_series("ZZ handle blank", {"niche": "History", "watermark": ""})
    _SE.save_series("ZZ handle typed", {"niche": "History",
                                        "watermark": "@OtherLane"})
    _SE.save_series("ZZ handle absent", {"niche": "History"})
    _w1 = (_SE.load_all().get("ZZ handle blank") or {}).get("watermark")
    _w2 = (_SE.load_all().get("ZZ handle typed") or {}).get("watermark")
    _w3 = (_SE.load_all().get("ZZ handle absent") or {}).get("watermark")
    check("PLANTED: an empty field resolves to the sentinel, not a blank stamp",
          _w1 == _SE._brand_handle() and bool(_w1), _w1)
    check("PLANTED: an absent field resolves through the SAME owner, not a copy",
          _w3 == cg.BRAND_HANDLE == _SE._brand_handle(), (_w3, cg.BRAND_HANDLE))
    check("a handle the owner typed is kept verbatim", _w2 == "@OtherLane", _w2)
finally:
    _SE._path = _SE_path_real
    try:
        os.remove(str(Path(TMP) / "zz_series.json"))
    except OSError:
        pass

# ============ the link stamped under every film must exist ================
# Measured 2026-12-18: the description stamp carried
# "Free creator tools: https://jojo-tools.joe98alan.workers.dev" on every
# published video, and the worker answered HTTP 404 on every path, including
# /api/health. brand_stamp() had refused that host for burned-in pixels four
# days earlier, so the same dead tunnel reached the viewer one signal later —
# through a path nobody had tested. Nothing here goes on the network.
_cg_src = (Path(BASE) / "content_gen.py").read_text(encoding="utf-8")
_ch_src = (Path(BASE) / "channels.py").read_text(encoding="utf-8")
check("the dead tunnel is no longer a built-in fallback",
      "joe98alan" not in _cg_src.split("def brand_stamp")[0]
      and "joe98alan" not in _ch_src,
      "SITE_URL has one source: the owner's env")
check("no site means no promo line, and no dangling label",
      cg.SITE_URL == "" and cg.SITE_PROMO == ""
      and cg.with_site_promo("Title\n\nBody.") == "Title\n\nBody.",
      (repr(cg.SITE_URL), repr(cg.SITE_PROMO)))
check("the house registry no longer carries a dead host",
      "workers.dev" not in json.dumps(
          json.loads((Path(BASE) / "output" / ".channels.json")
                     .read_text(encoding="utf-8"))),
      "output/.channels.json promo")
_env = dict(os.environ)
_env["JOJO_SITE_URL"] = "https://anything.joe98alan.workers.dev"
_out = subprocess.run([sys.executable, "-X", "utf8", "-c",
                       "import content_gen as c;"
                       "print(c.SITE_URL);print(c.brand_stamp());"
                       "print(c.with_site_promo('Body'))"],
                      cwd=BASE, env=_env, capture_output=True, text=True,
                      timeout=180).stdout.splitlines()
check("PLANTED: a dev tunnel in the env still links nothing",
      len(_out) >= 3 and _out[0] == "" and "workers.dev" not in "".join(_out),
      _out[:3])
_env["JOJO_SITE_URL"] = "https://tools.jojo.example"
_out2 = subprocess.run([sys.executable, "-X", "utf8", "-c",
                        "import content_gen as c;"
                        "print(c.brand_stamp());print(c.with_site_promo('Body'))"],
                       cwd=BASE, env=_env, capture_output=True, text=True,
                       timeout=180).stdout.splitlines()
check("PLANTED: a real host the owner names is still honoured",
      len(_out2) >= 2 and "tools.jojo.example" in _out2[0]
      and "Free creator tools: https://tools.jojo.example" in "\n".join(_out2[1:]),
      _out2[:3])

print("FAILURES:", fails if fails else "none — ship language holds")
sys.exit(1 if fails else 0)
