import asyncio
from contextlib import contextmanager
import edge_tts
import math
import os
import random
import re
from proc import run as _run
from pathlib import Path
from typing import Optional, List

_BASE = Path(__file__).resolve().parent


def _A(*parts: str) -> str:
    """Project-anchored absolute path (immune to working directory)."""
    return str(_BASE.joinpath(*parts))

# The two English leads, 2026-11-07. Microsoft's free Multilingual neural
# pair — same Edge lane the Spanish/Hindi/Arabic voices already ship on,
# so no key, no download, no money. They lead because the owner listened
# to every finished voiceover and said "all voiceovers are trash", and the
# voice in all of them was the offline Kokoro pair below.
EN_LEAD = "en-US-AvaMultilingualNeural"
EN_SECOND = "en-US-AndrewMultilingualNeural"

# The English voices a batch may alternate between. Language voices are
# need-based and never enter rotation.
ROTATABLE_EN = (EN_LEAD, EN_SECOND, "kokoro-heart", "kokoro-michael")

# Voices: Kokoro local neural (human-grade, offline, free) plus the free
# Edge neural lanes, which ARE selectable now (see EN_LEAD). Edge-TTS also
# remains as the last-resort synth inside synth_with_retry.
VOICE_PROFILES = {
    "finance": {"primary": EN_LEAD},
    "business": {"primary": EN_LEAD},
    "tech": {"primary": EN_SECOND},
    "fitness": {"primary": EN_SECOND},
    "motivation": {"primary": EN_LEAD},
    "food": {"primary": EN_LEAD},
    "movies": {"primary": EN_SECOND},
    "stories": {"primary": EN_SECOND},
    # The wide lanes. A missing entry is not a crash (the caller falls back to
    # finance's lead), it is a football story read in the voice of a pitch
    # deck. Narration lanes ride EN_SECOND, instruction lanes ride EN_LEAD.
    "auto": {"primary": EN_LEAD},
    "travel": {"primary": EN_LEAD},
    "psychology": {"primary": EN_SECOND},
    "history": {"primary": EN_SECOND},
    "sports": {"primary": EN_SECOND},
    "people": {"primary": EN_SECOND},
    "animals": {"primary": EN_SECOND},
    "facts": {"primary": EN_LEAD},
    "culture": {"primary": EN_SECOND},
}
# F-3: style adjectives deleted, not costumed. "warm-confident" and
# "cinematic-storyteller" were labels on voices with no style input --
# adjectives ship as fact only with 10/07 proof. Until then the voice
# IS heart or michael, nothing else claimed.

# F-3 frozen top-2: only these Kokoro voices may render. Anything else
# Kokoro-family falls back to the niche default + receipt (language
# voices -- eleven/es/hi/xtts -- are need-based and untouched).
FROZEN_TOP2 = ("kokoro-heart", "kokoro-michael")

# Batch rotation: Ava leads, Andrew spells her — no two back-to-back
# videos share a tone. Single videos keep niche default.
VOICE_ROTATION = (EN_LEAD, EN_SECOND)


def rotate_voice(niche: str, index: int, selected: Optional[str] = None) -> str:
    """Voice for video #index in a batch. Index 0 keeps the niche/selected
    voice (brand continuity); later videos rotate. Foreign-language picks
    (Eleven Arabic, Edge Spanish/Hindi) NEVER rotate — a language switch
    mid-batch is a defect, not variety. Never raises."""
    try:
        if index <= 0:
            return selected or VOICE_PROFILES.get(
                (niche or "finance").lower(),
                VOICE_PROFILES["finance"])["primary"]
        _sel = (selected or VOICE_PROFILES.get((niche or "finance").lower(),
                                               VOICE_PROFILES["finance"])["primary"])
        if _sel not in VOICE_ROTATION:
            return _sel
        pool = [v for v in VOICE_ROTATION if v != _sel]
        return pool[(index - 1) % len(pool)]
    except Exception:  # noqa: BLE001
        return selected or EN_LEAD


def alternate_voice() -> str:
    """Cross-render alternation: consecutive renders without an explicit
    voice pick alternate the English leads (no two renders share a tone,
    even across days and niches — Tech-heavy weeks sounded cloned).
    Explicit picks bypass (caller passes non-None). A machine that has been
    running Kokoro keeps alternating Kokoro, so an offline install never
    wakes up on a cloud voice. Language voices are need-based and never
    enter rotation. State in .last_voice.json. Never raises."""
    try:
        import json as _jsV
        import os as _oV
        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "output", ".last_voice.json")
        _last = ""
        try:
            _last = str((_jsV.loads(open(_p, encoding="utf-8").read())
                         or {}).get("voice", ""))
        except Exception:  # noqa: BLE001
            pass
        if _last in ("kokoro-heart", "kokoro-michael"):
            _nxt = ("kokoro-michael" if _last == "kokoro-heart"
                    else "kokoro-heart")
        else:
            _nxt = EN_SECOND if _last == EN_LEAD else EN_LEAD
        try:
            with open(_p, "w", encoding="utf-8") as _f:
                _f.write(_jsV.dumps({"voice": _nxt}))
        except Exception:  # noqa: BLE001
            pass
        return _nxt
    except Exception:  # noqa: BLE001
        return EN_LEAD

# Owner verdict 2026-11-01: the Arabic and Hindi voiceovers SOUND BAD. That
# is a quality job, not a deletion job — he needs those markets, so the
# voices stay selectable and the fix is aimed at what comes out of them.
# Only Edge Arabic (Zariyah) stays retired: it accent-reads English lines.
#
# B44, 2026-11-07: "there has to be a free way... to get better results than
# this trash". There is, and it is measured on his own key with one HTTP call
# per language — no install, no download, no money. The lane answered every
# request and the offline ear (faster-whisper `base`, the same instrument B42
# ships) heard what the clip actually says:
#   en 0.999 / es 1.000 / ar 0.999  -> the mouth speaks the tongue it is fed
# The ceiling is NOT a rumour either: Google's own 429 body states it, per
# model, and every number below was read out of a refusal this session --
#   gemini-2.5-pro-preview-tts    limit: 0   (free tier cannot use it at all)
#   gemini-2.5-flash-preview-tts  limit: 3 per minute, limit: 10 per day
#   gemini-3.8-flash-tts          answered (4.2s a line)
#   gemini-3.8-flash-lite-tts     limit: 3 per minute, answered (1.9s)
# So the free lane is three minutes-worth of sentences a day per model, and
# the pool is what makes that usable: the lane spends each model's day in turn
# instead of parking the click on the first refusal. When the whole pool is
# spent the rest of the video is spoken by the SAME TONGUE on Edge (B42's
# law), never by English under a Spanish label.
GEMINI_TTS_POOL = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts",
                   "gemini-2.5-flash-preview-tts")
GEMINI_TTS_MODEL = (os.environ.get("GEMINI_TTS_MODEL")
                    or GEMINI_TTS_POOL[0]).strip()
GEMINI_TTS_GAP = 21.0     # 60s / the measured 3-per-minute, plus slack
GEMINI_TTS_DAY = 10       # the measured per-model day, until a 429 says less
GEMINI_TTS_VOICE = "Kore"  # one narrator, every market (voices are multilingual)
GEMINI_IDS = ("gemini-en", "gemini-es", "gemini-hi", "gemini-ar")
# Three minute-waits (21s each) + the request itself, rounded up. A ceiling
# below this kills a render that is only doing what the free tier asks of it --
# the same cold-start mistake that ate two clicks on the Kokoro lane.
GEMINI_SENTENCE_CEILING_SEC = 300.0

# id -> (tongue, the voice that speaks it when the pool's day budget is gone)
GEMINI_VOICES = {
    "gemini-en": ("en", EN_LEAD),
    "gemini-es": ("es", "es-MX-DaliaNeural"),
    "gemini-hi": ("hi", "hi-IN-SwaraNeural"),
    "gemini-ar": ("ar", "ar-EG-SalmaNeural"),
}

# B46 -- which machine actually owns which tongue. The request body carries
# no language hint (text + a prebuilt voice name, nothing else), so a model
# that has never learned a script will read it in the one it knows: measured
# on this key the same correct Devanagari sentence came back as ENGLISH from
# gemini-3.8-flash-lite-tts (en 0.999, heard saying "Facebook Marketplace are
# first flip in two weekends") and as true Hindi from
# gemini-2.5-flash-preview-tts (hi 0.997). That is B42's lie one model down,
# and a budget-only rotation is what let it through the door.
# True  = this machine's ear heard this model speak this tongue.
# False = the ear heard a different tongue from these words.
# Absent = never asked; the lane asks once and the ear signs the pair off
#          before the second sentence (see _tongue_heard).
GEMINI_TTS_TONGUES = {
    "gemini-3.8-flash-tts": {"en": True, "es": True, "ar": True},
    "gemini-3.8-flash-lite-tts": {"hi": False},
    "gemini-2.5-flash-preview-tts": {"hi": True},
}

VOICE_CHOICES = {
    "English Female - Ava (default, internet)": EN_LEAD,
    "English Male - Andrew (internet)": EN_SECOND,
    "English Female - Emma (internet)": "en-US-EmmaMultilingualNeural",
    "English Male - Brian (internet)": "en-US-BrianMultilingualNeural",
    "English Female - Heart (offline)": "kokoro-heart",
    "English Male - Michael (offline)": "kokoro-michael",
    "Spanish Female - Dalia": "es-MX-DaliaNeural",
    "Hindi Female - Swara": "hi-IN-SwaraNeural",
    "Arabic Female - Salma (Egyptian, free)": "ar-EG-SalmaNeural",
    "Arabic Male - Shakir (Egyptian, free)": "ar-EG-ShakirNeural",
    "Arabic Female - Eleven (free key)": "eleven-arabic",
    # B44, last on purpose: item 0 is what a fresh install and a dropped
    # setting land on, and the free cloud lane is the slowest voice in the
    # app (3 sentences a minute, 10 a day per model). It earns the top of the
    # list with his ears, not with its existence. "internet" is in every label
    # because the list must say what a voice costs (test_voice_tier law).
    "English Female - Kore (free cloud, internet)": "gemini-en",
    "Spanish Female - Kore (free cloud, internet)": "gemini-es",
    "Hindi Female - Kore (free cloud, internet)": "gemini-hi",
    "Arabic Female - Kore (free cloud, internet)": "gemini-ar",
}


def _who(label: str) -> str:
    """The person's name inside a dropdown label: "English Male - Michael
    (offline)" -> "michael". Never raises."""
    return str(label or "").split(" - ")[-1].split("(")[0].strip().lower()


def voice_from_label(label, table=None):
    """The dropdown's words -> (label to show, engine to speak, note).

    Measured 2026-11-07 on the owner's machine: app_settings.json still names
    "English Male - Michael", a label that stopped existing when "(offline)"
    was appended, and each door answered the ghost its own way -- the resolver
    returned kokoro-heart (a different person than the one he chose, which is
    how 56 of the newest 60 spoken lines came out of one offline mouth) while
    the Qt list dropped the setting and showed item 0 instead. So a label gets
    resolved, never defaulted in silence: exact match, then a match on the
    person's name, then the stated default -- and any substitution comes back
    as words the caller must put on screen."""
    table = table or VOICE_CHOICES
    _l = str(label or "")
    if _l in table:
        return _l, table[_l], ""
    if _l in table.values():
        # Already an engine id, not a label: nothing to translate, nothing to
        # apologize for.
        return _l, _l, ""
    _hits = [k for k in table if _who(_l) and _who(k) == _who(_l)]
    _def = next((k for k, v in table.items() if v == EN_LEAD),
                 next(iter(table)))
    if len(_hits) == 1:
        return _hits[0], table[_hits[0]], (
            "Your saved voice is named %r, which the list no longer offers; "
            "this is %s." % (_l, _hits[0]))
    return _def, table[_def], (
        "Your saved voice is named %r, which no voice answers; this is %s."
        % (_l, _def))


# 2026-11-07, after the owner said "all voiceovers are trash" and "i heared
# all of them now": measured in the output cache, 56 of the newest 60 spoken
# lines were the Kokoro path (48kHz/128k mono) and the 20 shipped finals are
# all English + the finance profile = one offline mouth on repeat. He had
# never heard Microsoft's Multilingual tier -- same free Edge lane the
# Spanish/Hindi/Arabic voices already ship on, so no key, no install, no
# money. "(internet)" is the one thing they cost; "(offline)" is the pair
# that costs nothing.
MULTILINGUAL_EN = (EN_LEAD, EN_SECOND,
                   "en-US-EmmaMultilingualNeural",
                   "en-US-BrianMultilingualNeural")

RETIRED_VOICES = frozenset({
    "ar-SA-ZariyahNeural",  # Edge Arabic — accent-reading, replaced by ElevenLabs
})

# Local XTTS pilot voice (personal-use only — model license is
# non-commercial). Appended to the dropdown only on machines where
# jojo_voice.available() is true. Never shipped as a default.
XTTS_AR_VOICE_ID = "xtts-arabic"
XTTS_SEED = 7

# Proven Edge IDs allowed through generate_audio (everything else retires
# to the niche default — this is what kills underwater/legacy/clone voices
# globally).
# Edge Arabic (Zariyah, ar-SA) is RETIRED: owner-verdict TRASH on native
# script, research agrees (prev-gen + undiacritized MSA). Arabic ran
# ElevenLabs because Edge had nothing else to offer.
# 2026-11-03: it does. `edge-tts --list-voices` on this machine lists the
# Egyptian pair below (ar-EG is Microsoft's Egypt region — a real Egyptian
# mouth, not a Gulf voice reading MSA), and edge-tts is already a shipped
# dependency, so they cost no key, no quota and no download. Register is
# matched in script_ai._arabic_register so the words and the accent agree.
# NOT yet owner-verified: ElevenLabs stays selectable above. Nothing about
# this table proves the Arabic sounds good — only a rendered _final.mp4 and
# his ears do, which is task #27 and is why the lane is now open.
EDGE_VOICES = frozenset({"es-MX-DaliaNeural", "hi-IN-SwaraNeural",
                         "ar-EG-SalmaNeural", "ar-EG-ShakirNeural",
                         *MULTILINGUAL_EN})

# ElevenLabs Arabic engine: Multilingual-v2, best-in-class Arabic, free
# 10,000 chars/month key (no card) ≈ 15-20 Shorts. Default premade female
# voice Sarah (free-tier API allows premade voices — shared-library IDs
# 402 on free accounts, proven live). Override anytime in .env via
# ELEVEN_AR_VOICE_ID (paste any premade ID to A/B voices with your ears).
# Quota ledger stops exactly at the free cap with a plain message —
# never a surprise bill.
ELEVEN_AR_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"

# Arabic Voice Pool for A/B Testing (ElevenLabs Multilingual-v2 premade voices).
# Last-resort rotation pool, used only when the account cannot be queried
# (offline, struck key). Every entry here is a shared-library voice, and a
# free key is refused them: measured 2026-11-03, 4 of these 7 died mid-render
# -- 402 paid_plan_required for Rachel/Domi/Arnold, 404 voice_not_found for
# Antoni -- while Sarah and Josh answered. Real Arabic renders now run on
# _eleven_pool(), the voices the owner's own key actually owns.
ELEVEN_AR_VOICES = [
    "EXAVITQu4vr4xnSDxMaL",  # Sarah (default, warm female)
    "21m00Tcm4TlvDq8ikWAM",  # Rachel (clear, professional female)
    "AZnzlk1XvdvUeBnXmlld",  # Domi (strong, authoritative female)
    "EXAVITQu4vr4xnSDxMaL",  # Bella (soft, conversational female)
    "VR6AExVi4tXZx9L9jE6a",  # Antoni (deep, confident male)
    "ErXwobaYiN019PkySvjV",  # Josh (warm, trustworthy male)
    "MF3mGyEYCl7XYWbV9V6O",  # Arnold (crisp, energetic male)
]


def _eleven_pool() -> list:
    """Voice IDs this key can actually synthesize, in rotation order.

    The account list is the only honest source: an ID copied from a blog is
    a library voice the free API refuses with 402 mid-video, which is how
    the Arabic edition died at line 1 of 8 (proven 2026-11-03). Own voices
    first (they always work), then the account's premade voices, then the
    static pool as a last resort. Never raises, cached for the process.

    The labels each voice carries are remembered in _ELEVEN_LABELS on the
    way past, because the ID alone cannot answer the only question that
    matters for Arabic: can this mouth speak it."""
    try:
        if getattr(_eleven_pool, "_cache", None):
            return _eleven_pool._cache
    except Exception:  # noqa: BLE001
        pass
    out = []
    try:
        key = _eleven_key()
        if key:
            import requests as _rqV
            r = _rqV.get("https://api.elevenlabs.io/v1/voices",
                         headers={"xi-api-key": key}, timeout=30)
            if r.status_code == 200:
                for v in ((r.json() or {}).get("voices") or []):
                    try:
                        _vid = str(v.get("voice_id") or "").strip()
                        _cat = str(v.get("category") or "").lower()
                        if _vid and _cat in ("premade", "professional"):
                            out.append(_vid)
                            _ELEVEN_LABELS[_vid] = _label_text(v)
                    except Exception:  # noqa: BLE001
                        continue
    except Exception:  # noqa: BLE001
        pass
    out = list(dict.fromkeys(out))
    if not out:
        out = list(dict.fromkeys(ELEVEN_AR_VOICES))
    try:
        _eleven_pool._cache = out
    except Exception:  # noqa: BLE001
        pass
    return out


_ELEVEN_LABELS = {}
"""voice_id -> the account's own words about it ("arabic", "multilingual",
"english;german"...). Filled by _eleven_pool from GET /v1/voices."""


def _label_text(v: dict) -> str:
    """Flatten everything an ElevenLabs voice says about its language into
    one lowercase string worth searching. Never raises."""
    parts = []
    try:
        _lab = v.get("labels") or {}
        if isinstance(_lab, dict):
            for _k in ("language", "language_base", "language_accent",
                       "accent", "description"):
                if _lab.get(_k):
                    parts.append(str(_lab.get(_k)))
        for _k in ("supported_language_iso639_1_codes", "languages",
                   "description"):
            _x = v.get(_k)
            if isinstance(_x, (list, tuple)):
                parts.append(";".join(str(i) for i in _x))
            elif _x:
                parts.append(str(_x))
    except Exception:  # noqa: BLE001
        return ""
    return " ".join(parts).lower()


def eleven_has_arabic(dialect: str = "") -> tuple:
    """(voice_id or "", detail): which voice on this account can narrate
    Arabic -- and, when the edition names a dialect, whether any of them
    actually speaks THAT.

    THE reason every Arabic video so far sounded wrong. Measured 2026-11-03
    the key owned 22 voices and none was labelled Arabic, so "eleven-arabic"
    quietly routed to Sarah -- an English premade reading Arabic script
    through Multilingual-v2. That is the accent-reading narrator the owner
    hears as trash, and nothing printed about it because the call succeeded.
    The account now answers an Arabic voice ("Hassan B.", labels
    language=ar, accent="modern standard"), which is real Arabic but is NOT
    Egyptian, and Egyptian dialect is the product. So the dialect is part of
    the question: ask for "" and any Arabic voice counts; ask for "egyptian"
    and only an Egyptian-labelled one does. When nothing matches, the Arabic
    edition is spoken by Microsoft's Egyptian voices -- free, no key, no
    quota -- and the reason is printed. Add an Egyptian voice to the account
    and this answer changes by itself; the Eleven option in the dropdown
    never goes away.
    """
    try:
        _pool = _eleven_pool()
    except Exception:  # noqa: BLE001
        return "", "the voice list would not load"
    if not _pool:
        return "", "this key owns no synthesizable voices"
    _want = str(dialect or "").strip().lower()
    _egypt_only = _want.startswith("egypt")
    _hits = []
    for _v in _pool:
        _l = _ELEVEN_LABELS.get(_v, "")
        if not _label_is_arabic(_l):
            continue
        if _egypt_only and not any(_w in _l for _w in _EGYPT_WORDS):
            continue
        _hits.append(_v)
    if _hits:
        return _hits[0], (f"{len(_hits)} matching voice(s), "
                          f"{_ELEVEN_LABELS.get(_hits[0], '')[:40]}")
    _seen = sorted({(_ELEVEN_LABELS.get(v) or "no labels")[:48]
                    for v in _pool})
    return "", (f"the {len(_pool)} voice(s) this key owns answer "
                f"{', '.join(_seen[:3])}"
                + (f" -- none speaks {_want}" if _want else ""))


def arabic_voice_decision(primary_voice: str, dialect: str = "") -> tuple:
    """(voice to speak, what to print about it) for an Arabic edition.

    Split out so the rule -- ElevenLabs only when the account owns a voice
    for the dialect this product sells, Egyptian Edge otherwise -- can be
    tested against a simulated account instead of only against whatever key
    happens to be in .env today. See test_arabic_narrator.py.
    """
    if primary_voice != "eleven-arabic":
        return primary_voice, ""
    _d = str(dialect or "").strip()
    try:
        _vid, _why = eleven_has_arabic(_d)
    except Exception as e:  # noqa: BLE001
        _vid, _why = "", f"the voice list would not answer ({e})"
    if _vid:
        return primary_voice, (f"ElevenLabs Arabic: this account speaks "
                               f"{_why}.")
    return "ar-EG-SalmaNeural", (
        f"ElevenLabs cannot narrate this dialect on this account: {_why}. "
        "Speaking the edition with ar-EG-SalmaNeural instead -- Egyptian, "
        "free, no key.")


_EGYPT_WORDS = ("egypt", "masri", "ar-eg", "cairo")


def _label_is_arabic(_l: str) -> bool:
    """language=ar alone is a two-letter word inside longer text, so it is
    matched on its own, not as a substring of some other language code."""
    try:
        return " ar " in f" {_l} " or "arabic" in _l
    except Exception:  # noqa: BLE001
        return False


def _eleven_voice_id(index: int = 0) -> str:
    """Arabic voice for A/B rotation: one arm per VIDEO (the caller picks the
    arm once and every line of that render uses it). Chosen from _eleven_pool
    so a rotation arm can never be a voice the key is not allowed to speak."""
    try:
        import os as _osV
        _env = (_osV.getenv("ELEVEN_AR_VOICE_ID", "") or "").strip().strip("\"'")
        if _env:
            return _env
        _pool = _eleven_pool()
        return _pool[index % max(1, len(_pool))]
    except Exception:  # noqa: BLE001
        return ELEVEN_AR_VOICES[0]


# The voice one Arabic render actually spoke on, remembered across the lines
# of that render (see synth_eleven_line). Reset per render by generate_audio.
_ELEVEN_VOICE_STICKY = {"vid": ""}


def _eleven_sticky_reset() -> None:
    _ELEVEN_VOICE_STICKY["vid"] = ""


ELEVEN_MODEL = "eleven_multilingual_v2"
ELEVEN_FREE_MONTHLY = 10000
# 128 kbps, not the API's silent default. Measured on the owner's key
# 2026-11-03: asking for no output_format returns 96 kbps, mp3_44100_128 is
# allowed on the free plan, and mp3_44100_192 comes back 403
# subscription_required. The voice sits under a music bed, so the extra
# detail is free and the refusal costs no characters.
ELEVEN_FORMAT = "mp3_44100_128"

# Voice mother tongues. A voice speaks ONLY its language: English lines
# through Zariyah come out as accent-reading robots (proven: pets video,
# 8 lines in 5s flat). Non-English voices trigger script translation;
# untranslatable runs HALT by default (VOICE_FALLBACK=allow renders English
# explicitly). A wrong-language video is worse than no video.
VOICE_LANG = {"kokoro-heart": "en", "kokoro-michael": "en",
              **{v: "en" for v in MULTILINGUAL_EN},
              **{v: GEMINI_VOICES[v][0] for v in GEMINI_IDS},
              "es-MX-DaliaNeural": "es", "hi-IN-SwaraNeural": "hi",
              "ar-EG-SalmaNeural": "ar", "ar-EG-ShakirNeural": "ar",
              "eleven-arabic": "ar", "xtts-arabic": "ar"}


def lines_in_tongue(lines, vlang: str, src=None) -> str:
    """The first line a voice would read in a language it does not own,
    or "" when every line is speakable. Returns "" for an English voice —
    English is what the machine writes, so nothing to check.

    The promise this enforces is printed on the door ("a voice speaks ONLY
    its language"), and until 2026-11-07 it was only ever checked BEFORE
    translating ("is the script English? yes → translate it"), never AFTER
    ("did what came back stop being English?"). Measured the day the promise
    was found broken: the Spanish preview text and the cached Spanish
    translation were the English sample word for word, so the voice the app
    calls "Spanish Female - Dalia" read English to its owner. Translation is
    a stranger's answer; a mouth is a promise. Check the answer."""
    try:
        _bad = ""
        from script_ai import still_english as _se
        if (vlang or "en") == "en":
            return ""
        _srcs = list(src or [])
        for _i, _ln in enumerate(lines or []):
            if _se(_ln, _srcs[_i] if _i < len(_srcs) else None):
                _bad = str(_ln)[:70]
                break
        return _bad
    except Exception:  # noqa: BLE001
        return ""


def _eleven_key() -> str:
    try:
        try:
            from dotenv import load_dotenv as _ld
            _ld(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             ".env"))
        except Exception:  # noqa: BLE001
            pass
        return os.getenv("ELEVENLABS_API_KEY", "").strip().strip("\"'")
    except Exception:  # noqa: BLE001
        return ""


# One sentence, two doors. The render raises it mid-line and the Preview
# button raises it on the first millisecond; a keyless voice used to spend
# the whole translation budget (~25s of his free quota) before the API got
# around to saying "no key".
ELEVEN_NO_KEY = (
    "Arabic voice needs a free ElevenLabs key: elevenlabs.io -> Sign up "
    "(free, 10k chars/month) -> Profile -> API key -> paste as "
    "ELEVENLABS_API_KEY in .env. No key, no Arabic (Edge Arabic was "
    "retired for sounding robotic).")


def eleven_arabic_ready() -> bool:
    """False when the Arabic cloud voice cannot answer, with no network."""
    return bool(_eleven_key())


def _eleven_usage_file() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "output", ".elevenlabs_usage.json")


# ------------------------------------------------------------------
# Per-line audio cache. A line's audio is a pure function of
# engine+voice+model+format+knobs+text, so re-synthesising it spends
# wall time and vendor quota for nothing. That was the whole 83 s of the
# Arabic voiceover (ElevenLabs' free tier allows one lane at a time,
# proven 2026-11-03: a 3-lane pool came back 429 concurrent_limit_exceeded)
# and it is why two fixes to one script cost two more voiceovers. A hit
# also skips the billed char, so replaying a script costs no quota.
# ------------------------------------------------------------------

# The dir is env-overridable so a test can point it at a temp folder
# instead of writing into the machine's real cache.
VOICE_CACHE_DIRNAME = ".voicecache"

# A buyer's laptop is not a warehouse. Lines are ~25 KB, so this holds
# roughly 800 videos' worth of audio before the oldest go.
VOICE_CACHE_MAX_BYTES = 200 * 1024 * 1024


def _voice_cache_prune(keep_dir: str) -> None:
    try:
        rows = []
        total = 0
        for _f in os.listdir(keep_dir):
            _p = os.path.join(keep_dir, _f)
            try:
                # Atomic banking uses hidden .tmp siblings. Never prune an
                # in-flight copy out from under another render.
                if _f.startswith("."):
                    continue
                if os.path.isfile(_p):
                    _st = os.stat(_p)
                    total += _st.st_size
                    rows.append((_st.st_atime, _p))
            except Exception:  # noqa: BLE001
                continue
        if total <= VOICE_CACHE_MAX_BYTES:
            return
        rows.sort()
        for _at, _p in rows:
            if total <= VOICE_CACHE_MAX_BYTES:
                break
            try:
                total -= os.path.getsize(_p)
                os.remove(_p)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        return


def _voice_cache_dir() -> str:
    import tempfile as _tfC
    d = (os.getenv("JOJO_VOICE_CACHE")
         or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "output", VOICE_CACHE_DIRNAME))
    os.makedirs(d, exist_ok=True)
    return d


def _voice_cache_key(engine: str, voice: str, fmt: str, knobs: str,
                     text: str = "", *extra: str) -> str:
    """A filename-safe digest of everything that decides the bytes."""
    import hashlib as _hc
    parts = [engine, voice, fmt, knobs] + [str(x) for x in extra if x]
    parts.append(str(text or ""))
    return _hc.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()


def _voice_cache_get(key: str, path: str, ext: str = ".mp3") -> bool:
    """Copy a cached line into `path`. False (and no file left behind) on
    any miss or damaged entry, which is dropped so it cannot poison later
    renders. A tiny file is treated as damaged: every real synth line this
    engine ships is over 1000 bytes, and the callers check for exactly
    that."""
    import shutil as _scC
    src = os.path.join(_voice_cache_dir(), key + ext)
    try:
        if not (os.path.isfile(src) and os.path.getsize(src) > 1000):
            if os.path.isfile(src):
                os.remove(src)
            return False
        _scC.copyfile(src, path)
        return True
    except Exception:  # noqa: BLE001
        return False


def _voice_cache_put(key: str, path: str, ext: str = ".mp3") -> None:
    """Atomically bank one complete, validated audio file.

    The copy lands on a unique hidden sibling first. Only a full-size copy is
    fsynced and published with os.replace(), so an interrupted copy cannot
    truncate a previous good entry. Never raises: a missing cache costs time
    on the next run, never this render.
    """
    import shutil as _scP
    import tempfile as _tfP
    tmp = ""
    try:
        if not (os.path.isfile(path) and os.path.getsize(path) > 1000):
            return
        _d = _voice_cache_dir()
        _fd, tmp = _tfP.mkstemp(prefix=f".{key}.", suffix=".tmp", dir=_d)
        os.close(_fd)
        _scP.copyfile(path, tmp)
        # Validate the completed copy, not merely the source. A short copy is
        # never allowed to replace a known-good cache entry.
        if os.path.getsize(tmp) <= 1000 or os.path.getsize(tmp) != os.path.getsize(path):
            return
        with open(tmp, "rb+") as _f:
            os.fsync(_f.fileno())
        os.replace(tmp, os.path.join(_d, key + ext))
        tmp = ""
        _voice_cache_prune(_d)
    except Exception:  # noqa: BLE001
        return
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except Exception:  # noqa: BLE001
                pass


def synth_eleven_line(text: str, path: str, line_index: int = 0,
                      voice_index: int = 0) -> None:
    """One Arabic line via ElevenLabs Multilingual-v2. Quota-guarded at
    the free 10k/month cap with plain-English errors (missing key,
    quota spent, API down). Raises, never silently degrades.

    `line_index` labels the line inside the error text — a mid-render
    failure used to name no line, and the Q-2 receipt could not say how
    far the voiceover got. `voice_index` picks the A/B voice, and the
    CALLER fixes it for the whole video: rotating per line reads as three
    narrators taking turns inside one sentence-break (the pool is
    documented for video-level rotation, and the Arabic voiceover complaint
    is about how it sounds, not how many voices it has)."""
    import datetime as _dt
    import json as _jj
    import requests as _rq4
    key = _eleven_key()
    if not key:
        raise RuntimeError(ELEVEN_NO_KEY)
    # Voice resolution: the chosen arm first, then the rest of the pool.
    # A 402/404 is a VOICE problem, not a render problem — the free API
    # refuses library voices and IDs go stale (both measured 2026-11-03),
    # so the render moves to a voice this key owns instead of parking.
    # The switch is sticky for the whole video: two narrators in one
    # voiceover is the exact thing the Arabic quality complaint is about.
    _want = _eleven_voice_id(voice_index)
    _cands = ([_ELEVEN_VOICE_STICKY["vid"]]
              if _ELEVEN_VOICE_STICKY["vid"] else [])
    for _v in [_want] + _eleven_pool():
        if _v not in _cands:
            _cands.append(_v)
        if len(_cands) >= 4:
            break
    # The cache is keyed on the ARM, not on the voice id the arm happens to
    # resolve to: the id depends on what this key owns (a library voice the
    # key cannot speak is swapped for one it can), the swap is remembered
    # only for the current render, and a miss costs the 83 s this cache
    # exists to remove. Every line of one video shares one arm, so the
    # one-narrator-per-video rule holds either way. If a different
    # ElevenLabs key is added to .env, delete output/.voicecache and the
    # lines re-speak under the voices that key owns.
    _ck = _voice_cache_key("eleven", ELEVEN_MODEL, ELEVEN_FORMAT,
                           "st0.5-sb0.75", f"arm{voice_index}", text)
    if _voice_cache_get(_ck, path):
        return
    month = _dt.date.today().strftime("%Y-%m")
    used = 0
    try:
        uf = _eleven_usage_file()
        if os.path.exists(uf):
            used = int(((_jj.load(open(uf, encoding="utf-8")) or {})
                        .get(month, 0)) or 0)
    except Exception:  # noqa: BLE001
        used = 0
    if used + len(text or "") > ELEVEN_FREE_MONTHLY:
        raise RuntimeError(
            f"ElevenLabs free quota spent ({used}/{ELEVEN_FREE_MONTHLY} "
            f"chars this month). Renders continue in English Kokoro — "
            f"quota resets next month, or add $5 Starter for 30k.")
    r = None
    _refused = "?"
    for _vid in _cands:
        try:
            r = _rq4.post(
                "https://api.elevenlabs.io/v1/text-to-speech/"
                f"{_vid}?output_format={ELEVEN_FORMAT}",
                headers={"xi-api-key": key, "Content-Type": "application/json",
                         "Accept": "audio/mpeg"},
                json={"text": text, "model_id": ELEVEN_MODEL,
                      "voice_settings": {"stability": 0.5,
                                         "similarity_boost": 0.75}},
                timeout=60)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(
                f"ElevenLabs unreachable on line {line_index + 1} ({e}). "
                "Check internet.")
        if r.status_code == 200 and len(r.content or b"") >= 1000:
            if not _ELEVEN_VOICE_STICKY["vid"]:
                if _vid != _want:
                    print(f"   ElevenLabs: arm {voice_index} ({_want}) is "
                          f"not speakable by this key ({_refused}); "
                          f"this render narrates on {_vid}.")
                _ELEVEN_VOICE_STICKY["vid"] = _vid
            break
        if r.status_code == 401:
            raise RuntimeError("ElevenLabs key rejected (401). Check "
                               "ELEVENLABS_API_KEY in .env.")
        if r.status_code not in (402, 404):
            break  # quota, rate limit, server: not a voice to swap past
        _refused = r.status_code
        r = None
    if r is None or r.status_code != 200 or len(r.content or b"") < 1000:
        _why = (f"({r.status_code}): {(r.text or '')[:120]}" if r is not None
                else "every candidate voice on this key was rejected "
                     "(402/404) — the account owns no speakable voice.")
        raise RuntimeError(
            f"ElevenLabs refused line {line_index + 1} {_why}")
    with open(path, "wb") as f:
        f.write(r.content)
    _voice_cache_put(_ck, path)
    try:
        uf = _eleven_usage_file()
        data = {}
        if os.path.exists(uf):
            try:
                data = _jj.load(open(uf, encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                data = {}
        data[month] = int(data.get(month, 0) or 0) + len(text or "")
        os.makedirs(os.path.dirname(uf), exist_ok=True)
        _jj.dump(data, open(uf, "w", encoding="utf-8"))
    except Exception as _e:  # noqa: BLE001
        # Lost cap accounting lets the free 10k guard overrun — loud so the
        # ledger gets repaired before the next billable char.
        print(f"   WARNING: ElevenLabs usage ledger unwritten ({_e}) — "
              f"quota guard is blind this run.")

# Kokoro local neural voices: human-grade, offline, free. Model files
# (~115MB) live in assets/voices/kokoro and auto-download on first use
# (buyers/portables included) — never shipped in packages, never synced.
KOKORO_DIR = _A("assets", "voices", "kokoro")
KOKORO_FILES = (
    ("kokoro-v1.0.int8.onnx",
     "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
     "model-files-v1.0/kokoro-v1.0.int8.onnx"),
    ("voices-v1.0.bin",
     "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
     "model-files-v1.0/voices-v1.0.bin"),
)
KOKORO_VOICES = {"kokoro-heart": "af_heart", "kokoro-michael": "am_michael"}
_KOKORO_MODEL = None


def _kokoro_paths():
    """Local model files, downloading them once when missing. Raises
    plain-English errors (no internet / blocked). Never raises otherwise."""
    import shutil as _shD
    import urllib.request as _ul
    os.makedirs(KOKORO_DIR, exist_ok=True)
    out = []
    for name, url in KOKORO_FILES:
        p = os.path.join(KOKORO_DIR, name)
        if not (os.path.exists(p) and os.path.getsize(p) > 1000000):
            print(f"   Kokoro model missing — downloading {name} (~one time)...")
            try:
                # urlopen with timeout: urlretrieve has no timeout knob and
                # can stall a render forever on a dead connection.
                with _ul.urlopen(url, timeout=60) as _r, \
                        open(p, "wb") as _f:
                    _shD.copyfileobj(_r, _f, 65536)
            except Exception as e:  # noqa: BLE001
                try:
                    # A partial chunk must never pose as a model (the size
                    # check above would bless anything over 1MB).
                    if os.path.exists(p):
                        os.remove(p)
                except Exception:  # noqa: BLE001
                    pass
                raise RuntimeError(f"Kokoro download failed ({e}). "
                                   f"Check internet, retry later.")
        out.append(p)
    return out[0], out[1]


def _kokoro_model():
    """Kokoro, loaded once per process. Never raises anything but
    plain-English RuntimeError."""
    global _KOKORO_MODEL
    if _KOKORO_MODEL is not None:
        return _KOKORO_MODEL
    try:
        from kokoro_onnx import Kokoro as _Kok
    except Exception:
        raise RuntimeError("kokoro-onnx package missing (pip install kokoro-onnx)")
    model_path, voices_path = _kokoro_paths()
    _KOKORO_MODEL = _Kok(model_path, voices_path)
    # Pin record: which bytes actually loaded (drift shows loudly).
    try:
        import hashlib as _hhK
        import json as _jsK
        import os as _oK
        _h = _hhK.sha256()
        for _p in (model_path, voices_path):
            try:
                with open(_p, "rb") as _f:
                    for _b in iter(lambda: _f.read(65536), b""):
                        _h.update(_b)
            except Exception:  # noqa: BLE001
                continue
        _fp = _oK.path.join(_oK.path.dirname(_oK.path.abspath(__file__)),
                            "output", ".forge", "voice_pin.json")
        _oK.makedirs(_oK.path.dirname(_fp), exist_ok=True)
        with open(_fp, "w", encoding="utf-8") as _f:
            _f.write(_jsK.dumps({"model_sha": _h.hexdigest()[:16],
                                 "voices": sorted(KOKORO_VOICES.values()),
                                 "frozen": list(FROZEN_TOP2)}, indent=1))
    except Exception:  # noqa: BLE001
        pass
    return _KOKORO_MODEL


def prewarm_voice() -> bool:
    """Load Kokoro now (with progress) so the first render doesn't pay
    cold-start mid-budget. Verifies the pin: a changed model hash files
    a drift receipt (detection enforced; rendering continues -- failing
    closed here would brick the company on any upstream update).
    Called from serve/app boot threads. Never raises (False = will
    load lazily at render)."""
    try:
        print("   Voice prewarm: loading Kokoro (one time, ~115MB)...")
        import json as _jsV
        import os as _oV
        _pf = _oV.path.join(_oV.path.dirname(_oV.path.abspath(__file__)),
                            "output", ".forge", "voice_pin.json")
        _old = ""
        try:
            _old = (_jsV.loads(open(_pf, encoding="utf-8").read())
                    or {}).get("model_sha", "")
        except Exception:  # noqa: BLE001
            pass
        _kokoro_model()
        print("   Voice prewarm: ready.")
        try:
            _new = (_jsV.loads(open(_pf, encoding="utf-8").read())
                    or {}).get("model_sha", "")
            if _old and _new and _old != _new:
                from failreceipt import emit as _emitV
                _emitV("voice", f"model drift {_old}->{_new}",
                       "pin updated, rendering continues", -1.0, "")
                print(f"   Voice pin DRIFT: {_old}->{_new} (receipted).")
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception as e:  # noqa: BLE001
        print(f"   Voice prewarm skipped ({e}).")
        return False


def audit_vo_with_whisper(vo_path: str, expected_total: float,
                            line_count: int = 8) -> dict:
    """Independent VO audit: tiny Whisper (CPU int8, ~6s per minute of
    audio) measures what's actually spoken and compares against the
    probed file duration. Catches caption-drift the sidecar can't see
    (truncated renders, mixed-in silence, wrong-speed encodes).
    AUDIT, not gate: returns {"ok", detail, whisper_total, drift} and
    lets the caller decide. Warn threshold 8s. Model downloads once
    (~75MB) then caches. Never raises (audit must not kill renders)."""
    _out = {"ok": True, "detail": "audit skipped", "whisper_total": 0.0,
            "drift": 0.0}
    try:
        import av as _avW
        _orig_open = _avW.open

        def _open_compat(_file, *a, **k):
            # faster-whisper 1.2.1 passes metadata_errors, removed in
            # av 19. Drop it (decode faults surface as exceptions into
            # our fallback below, never silent).
            k.pop("metadata_errors", None)
            return _orig_open(_file, *a, **k)

        _avW.open = _open_compat
        try:
            from faster_whisper import WhisperModel as _WM
            _model = _WM("tiny", device="cpu", compute_type="int8")
            _segs, _info = _model.transcribe(str(vo_path or ""),
                                             beam_size=5)
            _ends = [float(s.end) for s in _segs]
        finally:
            try:
                _avW.open = _orig_open
            except Exception:  # noqa: BLE001
                pass
        if not _ends:
            return {"ok": False, "detail": "whisper heard nothing",
                    "whisper_total": 0.0,
                    "drift": round(float(expected_total or 0), 1)}
        _wt = round(max(_ends), 1)
        _drift = round(_wt - float(expected_total or 0), 1)
        _out = {"ok": abs(_drift) <= 8.0,
                "detail": (f"whisper {len(_ends)} segs, {_wt}s vs file "
                           f"{expected_total}s (drift {_drift:+.1f}s)"),
                "whisper_total": _wt, "drift": _drift,
                "lang": str(getattr(_info, "language", "") or "")}
        return _out
    except Exception as e:  # noqa: BLE001
        return {"ok": True, "detail": f"audit unavailable ({e})",
                "whisper_total": 0.0, "drift": 0.0}


def synth_kokoro_line(text: str, path: str, voice: str = "af_heart") -> None:
    """One full script line in a Kokoro voice (~6s on CPU). Timings stay
    exact downstream (probed like every other part). Raises on failure.

    Banked in the per-line cache like the Eleven and Edge lanes: Kokoro is
    the local engine, so a repeat costs CPU rather than API money — and on
    this laptop that is ~6s a line, every line, every repair round (the
    cache reached eleven + edge first and left the two lanes a 4GB machine
    actually falls back to)."""
    import soundfile as _sf
    _ck = _voice_cache_key("kokoro", voice, "mp3", "speed=1.0|lang=en-us",
                           text)
    if _voice_cache_get(_ck, path):
        return
    model = _kokoro_model()
    audio, sr = model.create(text, voice=voice, speed=1.0, lang="en-us")
    tmp = path + ".kokoro.wav"
    _sf.write(tmp, audio, sr)
    r = _run(["ffmpeg", "-y", "-i", tmp, "-af",
              "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "libmp3lame", "-b:a",
              "128k", path], timeout=120)
    try:
        os.remove(tmp)
    except Exception:  # noqa: BLE001
        pass
    if r.returncode != 0 or not (
            os.path.exists(path) and os.path.getsize(path) > 1000):
        raise RuntimeError(f"kokoro encode failed for: {text[:40]!r}")
    _voice_cache_put(_ck, path)


def _xtts_speaker_identity(voice_module) -> str:
    """Stable identity for the reference WAV that actually supplies the
    XTTS speaker. Path alone is not enough: replacing the file in place must
    invalidate old audio. Hashing reads only the small reference asset, never
    loads the model."""
    import hashlib as _hsX
    raw = str(getattr(voice_module, "REF_AR", "") or "")
    if not raw:
        return ""
    ref = os.path.abspath(raw)
    try:
        digest = _hsX.sha256()
        size = 0
        with open(ref, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                digest.update(chunk)
                size += len(chunk)
        return f"{ref}|{size}|{digest.hexdigest()}"
    except Exception:  # noqa: BLE001
        # Synthesis will raise below. An unreadable reference cannot support
        # a defensible cache identity, so reuse fails closed.
        return ""


def _xtts_cache_key(text: str, lang: str, voice: str = XTTS_AR_VOICE_ID,
                    voice_module=None) -> str:
    """Everything that decides XTTS bytes, or "" when identity is unproven.

    The public voice id and reference-speaker fingerprint are separate. The
    model contribution is a content identity of the actual checkpoint,
    config, tokenizer and optional speaker file — never a static version
    label. Missing/changed artifacts fail closed by disabling cache reuse.
    """
    if voice_module is None:
        import jojo_voice as voice_module
    default_model = "tts_models/multilingual/multi-dataset/xtts_v2"
    model = str(getattr(voice_module, "MODEL_NAME", default_model)
                or default_model)
    try:
        identity = str(getattr(voice_module, "model_identity")() or "")
    except Exception:  # noqa: BLE001
        identity = ""
    speaker = _xtts_speaker_identity(voice_module)
    if not identity or not speaker:
        return ""
    return _voice_cache_key(
        "xtts", str(voice or ""), "mp3",
        f"lang={lang or ''}|seed={XTTS_SEED}", text,
        f"model={model}|artifact={identity}",
        f"speaker={speaker}")


@contextmanager
def _xtts_deterministic_rng(seed: int):
    """Pin torch CPU/CUDA randomness for one miss, then restore callers.

    Real torch state is saved and restored; minimal fake interfaces still
    receive the fixed seed. CUDA is never initialized merely to save state on
    a CPU-only machine.
    """
    try:
        import torch as _tx
    except Exception:  # noqa: BLE001
        yield
        return
    cpu_state = None
    cuda_states = None
    cpu_ready = False
    cuda_ready = False
    cpu_restore = False
    cuda_restore = False
    try:
        cpu_ready = callable(getattr(_tx, "manual_seed", None))
        cpu_restore = all(callable(getattr(_tx, name, None)) for name in (
            "get_rng_state", "set_rng_state"))
        if cpu_restore:
            cpu_state = _tx.get_rng_state()
    except Exception:  # noqa: BLE001
        cpu_restore = False
    try:
        cuda = getattr(_tx, "cuda", None)
        available = getattr(cuda, "is_available", None)
        cuda_ready = callable(getattr(cuda, "manual_seed_all", None))
        if cuda_ready and callable(available):
            cuda_ready = bool(available())
        cuda_restore = all(callable(getattr(cuda, name, None)) for name in (
            "get_rng_state_all", "set_rng_state_all"))
        if cuda_ready and cuda_restore:
            cuda_states = cuda.get_rng_state_all()
    except Exception:  # noqa: BLE001
        cuda_restore = False
    try:
        if cpu_ready:
            _tx.manual_seed(seed)
        if cuda_ready:
            cuda.manual_seed_all(seed)
        yield
    finally:
        if cuda_ready and cuda_restore:
            try:
                cuda.set_rng_state_all(cuda_states)
            except Exception:  # noqa: BLE001
                pass
        if cpu_restore:
            try:
                _tx.set_rng_state(cpu_state)
            except Exception:  # noqa: BLE001
                pass


def synth_xtts_line(text: str, path: str, lang: str = "ar",
                    voice: str = XTTS_AR_VOICE_ID) -> None:
    """One cached XTTS line through JOJO's reference speaker.

    Cache hits return before importing torch or loading the model. Misses use
    fixed seeding without leaving the caller's RNG perturbed. Only validated
    audio with a still-proven artifact identity is banked.
    """
    try:
        import jojo_voice as _jvX
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"JOJO local voice unavailable ({e}).")
    ck = _xtts_cache_key(text, lang, voice, _jvX)
    if ck and _voice_cache_get(ck, path):
        return
    with _xtts_deterministic_rng(XTTS_SEED):
        _jvX.synth_xtts_line(text, path, lang)
    if not (os.path.exists(path) and os.path.getsize(path) > 1000):
        raise RuntimeError("XTTS wrote an empty file.")
    # Files may have changed while the model loaded or synthesized. Never
    # bank bytes under the pre-miss identity unless it is still the same.
    if ck and _xtts_cache_key(text, lang, voice, _jvX) == ck:
        _voice_cache_put(ck, path)


# Each model in the pool has its own 3-a-minute clock, so the gate is a dict
# of next-allowed times behind one lock -- a queue, not a hope.
_GEMINI_GATE: dict = {"lock": None, "next_ok": {}}


def _gemini_key() -> str:
    """The key the app already uses for its brain, unquoted the same way
    script_ai reads it (.env holds it in single quotes — measured: the quoted
    string is refused with 400 "API key not valid"). Never printed, ever.

    The .env read is not decoration: this module imports no script_ai, so a
    process that reaches the voice lane without going through the brain (a
    repair round, a voice-only re-render) had nothing in os.environ and the
    lane said "no key" about a key that was sitting in the file the whole
    time. Same door _eleven_key already holds open.
    """
    try:
        from dotenv import load_dotenv as _ld
        _ld(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except Exception:  # noqa: BLE001
        pass
    return (os.environ.get("GEMINI_API_KEY", "")
            or os.environ.get("GOOGLE_API_KEY", "")).strip().strip("\"'")


def gemini_ready() -> bool:
    return bool(_gemini_key())


def _gemini_ledger() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "output", ".gemini_tts_quota.json")


def _gemini_rows() -> dict:
    import datetime as _dtG
    import json as _jsG
    try:
        rows = _jsG.load(open(_gemini_ledger(), encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(rows, dict):
        return {}
    _day = _dtG.date.today().isoformat()
    _me = rows.get(_day)
    return {str(k): int(v or 0) for k, v in (_me or {}).items()
            if str(k).startswith("gem")}


def _gemini_spend(model: str, used: int) -> None:
    """Write today's count for one model. Yesterday's paper is dropped: a
    per-day budget answered by a per-day file is the only honest pairing."""
    import datetime as _dtG
    import json as _jsG
    _me = _gemini_rows()
    _me[model] = int(used)
    try:
        os.makedirs(os.path.dirname(_gemini_ledger()), exist_ok=True)
        with open(_gemini_ledger(), "w", encoding="utf-8") as _f:
            _jsG.dump({_dtG.date.today().isoformat(): _me}, _f)
    except Exception:  # noqa: BLE001
        pass


def _gemini_tongue_ledger() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "output", ".gemini_tts_tongues.json")


def _gemini_tongue_table() -> dict:
    """Model -> tongue -> True/False: the shipped receipts, plus every verdict
    this machine's ear has since reached. A fresh install starts with the
    measured table, so it is never asked to trust a vendor page."""
    import json as _jsT
    _out = {m: dict(t) for m, t in GEMINI_TTS_TONGUES.items()}
    try:
        _rows = _jsT.load(open(_gemini_tongue_ledger(), encoding="utf-8"))
        for _m, _t in (_rows or {}).items():
            if isinstance(_t, dict):
                _out.setdefault(str(_m), {}).update(
                    {str(k): bool(v) for k, v in _t.items()})
    except Exception:  # noqa: BLE001
        pass
    return _out


def _gemini_tongue_note(model: str, tongue: str, owns: bool) -> None:
    """Bank one ear verdict. Never raises: a verdict that cannot be written
    costs a re-listen tomorrow, it must never cost this render."""
    import json as _jsT
    _all = _gemini_tongue_table()
    _all.setdefault(model, {})[tongue] = bool(owns)
    try:
        os.makedirs(os.path.dirname(_gemini_tongue_ledger()), exist_ok=True)
        with open(_gemini_tongue_ledger(), "w", encoding="utf-8") as _f:
            _jsT.dump(_all, _f)
    except Exception:  # noqa: BLE001
        pass


_TONGUE_EAR = None
_TONGUE_EAR_WARNED = False


def _tongue_heard(path: str):
    """(tongue, confidence) the finished clip is really spoken in, by the
    offline ear the product already runs (whisper tiny, CPU int8 --
    audit_vo_with_whisper has loaded this model since before B44, so nothing
    new is downloaded here).

    A tongue detector, not a transcript: the pair is used as one yes/no
    against the words handed to the cloud, and ("", 0.0) means the ear could
    not answer, which vetoes nobody and blesses nobody. Measured before it
    was wired: tiny and the heavier base ear agreed on 11 of 11 clips whose
    tongue was already known, including both wrong-tongue lies.

    The av shim has to cover the DECODE, not just the load: faster-whisper
    1.2.1 calls av.open(metadata_errors=...) and av 19 removed that argument.
    Living here is the measurement that found it -- with the shim around the
    load only, every listen raised inside this function, the raise was
    swallowed, and the lane shipped six cloud sentences with verdict=None
    while the ledger looked healthy. A guard that fails quietly is the defect
    this whole file exists to stop, so the first silence says so out loud."""
    global _TONGUE_EAR, _TONGUE_EAR_WARNED
    _loaded = _TONGUE_EAR is not None and _TONGUE_EAR is not False
    try:
        import av as _avT
        _orig_open = _avT.open

        def _open_compat(_file, *a, **k):
            k.pop("metadata_errors", None)
            return _orig_open(_file, *a, **k)

        _avT.open = _open_compat
        try:
            if _TONGUE_EAR is False:
                return ("", 0.0)
            if _TONGUE_EAR is None:
                from faster_whisper import WhisperModel as _WM
                _TONGUE_EAR = _WM("tiny", device="cpu", compute_type="int8")
            _segs, _info = _TONGUE_EAR.transcribe(str(path or ""),
                                                  language=None,
                                                  beam_size=1)
            list(_segs)  # a generator: drain it or _info is not settled yet
        finally:
            try:
                _avT.open = _orig_open
            except Exception:  # noqa: BLE001
                pass
        return (str(getattr(_info, "language", "") or ""),
                round(float(getattr(_info, "language_probability", 0.0)
                            or 0.0), 3))
    except Exception as _eT:  # noqa: BLE001
        if not _loaded:
            # No ear at all on this machine (import or model load): permanent,
            # and the lane stops offering unproven models for it.
            _TONGUE_EAR = False
        if not _TONGUE_EAR_WARNED:
            _TONGUE_EAR_WARNED = True
            print(f"   The offline ear could not listen ({type(_eT).__name__}"
                  f": {str(_eT)[:70]}). An unproven cloud model will not be "
                  "shipped while it cannot be checked.")
        return ("", 0.0)


def _gemini_askable(model: str, tongue: str, table: dict) -> bool:
    """May this model be handed these words at all?

    Three answers, and the third is the load-bearing one. A pair the ear has
    blessed is asked. A pair the ear has busted is never asked again -- that
    is the whole fix: the rotation used to change the machinery mid-sentence
    because the only thing it checked was budget. A pair nobody has measured
    is asked once, and only when this machine has a working ear to judge the
    answer; with no ear the unknown stays unknown and the lane hands the line
    to the offline voice that owns the tongue."""
    _owns = (table or {}).get(model, {})
    if _owns.get(tongue) is False:
        return False
    if _owns.get(tongue) is True:
        return True
    return bool(_tongue_heard_ready())


_TONGUE_EAR_OK = None


def _tongue_heard_ready() -> bool:
    """Is the ear even installable on this machine? Answers before loading a
    model, because it is asked per candidate model, not per line."""
    global _TONGUE_EAR_OK
    if _TONGUE_EAR_OK is None:
        try:
            import faster_whisper  # noqa: F401
            _TONGUE_EAR_OK = True
        except Exception:  # noqa: BLE001
            _TONGUE_EAR_OK = False
    return _TONGUE_EAR_OK


def _gemini_pool(tongue: str = "") -> list:
    """Models still worth asking today, best voice first, and -- since B46 --
    only those allowed to speak this tongue. Budget alone used to decide the
    hand-off, which is how a Hindi line ended up in an English mouth."""
    _me = _gemini_rows()
    _table = _gemini_tongue_table()
    return [m for m in GEMINI_TTS_POOL
            if _me.get(m, 0) < GEMINI_TTS_DAY
            and (not tongue or _gemini_askable(m, tongue, _table))]


def gemini_budget_left() -> int:
    """Sentences this machine can still speak on the free lane today. The
    number the owner plans a day around, so it reads the ledger instead of
    repeating the marketing page -- which never mentioned 10."""
    _me = _gemini_rows()
    return sum(max(0, GEMINI_TTS_DAY - _me.get(m, 0))
               for m in GEMINI_TTS_POOL)


def _gemini_take_turn(model: str) -> None:
    """Block until this process may ask this model for one more sentence."""
    import threading as _thG
    import time as _tG
    if _GEMINI_GATE["lock"] is None:
        _GEMINI_GATE["lock"] = _thG.Lock()
    with _GEMINI_GATE["lock"]:
        _wait = _GEMINI_GATE["next_ok"].get(model, 0.0) - _tG.monotonic()
        if _wait > 0:
            _tG.sleep(_wait)
        _GEMINI_GATE["next_ok"][model] = _tG.monotonic() + GEMINI_TTS_GAP


def _error_why(resp) -> str:
    """Plain English out of a Google error body: the sentence, minus the two
    links it always repeats. A key can never appear in it."""
    try:
        _m = ((resp.json() or {}).get("error") or {}).get("message") or ""
    except Exception:  # noqa: BLE001
        _m = str(getattr(resp, "text", "") or "")
    _m = _m.replace(" please check your plan and billing details", "")
    for _cut in (" For more information", " To monitor"):
        if _cut in _m:
            _m = _m.split(_cut)[0]
    return _m.strip()[:220]


def _day_limit_of(body: str) -> int:
    """The number Google itself writes next to "per day" (measured 10 on this
    key; a key with a different tier gets its own budget, not ours)."""
    for _chunk in str(body or "").split("* "):
        if "per day" in _chunk:
            _m = re.search(r"limit:\s*(\d+)", _chunk)
            if _m:
                return int(_m.group(1))
    return 0


def _gemini_post(model: str, name: str, text: str, key: str,
                 line_index: int):
    """One sentence, asked the way the free tier asks for it. Raises only
    when the machine itself is unreachable; a refusal comes back as the
    response so the caller can decide which model speaks next."""
    import time as _tW
    import requests as _rqG
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {
                "voiceName": name}}},
        },
    }
    r = None
    for _try in range(3):
        _gemini_take_turn(model)
        try:
            r = _rqG.post(
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent",
                json=body, timeout=180,
                headers={"x-goog-api-key": key,
                         "Content-Type": "application/json"})
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(
                f"Free cloud voice unreachable on line {line_index + 1} "
                f"({type(e).__name__}). Check internet.")
        if r.status_code == 200 or r.status_code != 429:
            return r
        _txt = (r.text or "")[:1400]
        if "per minute" not in _txt:
            return r  # the day is spent: the caller moves to the next model
        # "requests per minute limit exceeded" arrives in 0.3s with its own
        # clock. The lane waits it out instead of parking the click: a render
        # that ignores it fails on line 4 of 22 and loses the video.
        _s = 22.0
        try:
            _s = min(70.0, float(_txt.split("retry in ")[1].split("s")[0])
                     + 1.5)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Free cloud voice: 3 sentences a minute is the free "
              f"ceiling — waiting {_s:.0f}s before line {line_index + 1}.")
        _tW.sleep(_s)
    return r


def _gemini_reply_to_mp3(r, path: str, text: str, line_index: int) -> None:
    """Decode one 200 reply into the part file the mixer expects. Raises the
    same plain-English errors the lane has always raised; a refusal is not
    the same as a wrong tongue and is never turned into one."""
    import base64 as _b64R
    import wave as _wvR
    cand = ((r.json() or {}).get("candidates") or [{}])[0]
    parts = ((cand.get("content") or {}).get("parts")) or []
    ico = next((p.get("inlineData") for p in parts if p.get("inlineData")),
               None)
    if not ico or not ico.get("data"):
        raise RuntimeError(
            f"Free cloud voice answered line {line_index + 1} with no audio "
            f"(finishReason={cand.get('finishReason')!r}).")
    raw = _b64R.b64decode(ico["data"])
    rate = 24000
    try:
        rate = int(str(ico.get("mimeType", "")).rsplit(";", 1)[1]
                   .split("=")[1])
    except Exception:  # noqa: BLE001
        pass
    tmp = path + ".gemini.wav"
    with _wvR.open(tmp, "wb") as _f:
        _f.setnchannels(1)
        _f.setsampwidth(2)
        _f.setframerate(rate)
        _f.writeframes(raw)
    rr = _run(["ffmpeg", "-y", "-i", tmp, "-af",
               "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "libmp3lame",
               "-b:a", "128k", path], timeout=120)
    try:
        os.remove(tmp)
    except Exception:  # noqa: BLE001
        pass
    if rr.returncode != 0 or not (
            os.path.exists(path) and os.path.getsize(path) > 1000):
        raise RuntimeError(f"free cloud encode failed: {text[:40]!r}")


def synth_gemini_line(text: str, path: str, vid: str = "gemini-en",
                      line_index: int = 0) -> None:
    """One sentence of the free cloud lane. Raises when the lane cannot
    speak -- the caller decides what happens next, and it is always the same
    tongue.

    The bytes come back as raw 24kHz PCM, so the encode step is the loudnorm +
    mp3 the Kokoro lane already runs: every part file reaches the mixer at the
    same level in the same container, which is what keeps the B41 mix work
    true when the voice changes. The cache is keyed per model on purpose: two
    models in the pool are the same narrator's name spoken by different
    machinery, and bytes from one must never answer for the other.

    B46 is why the encode moved INSIDE the model loop. When it sat after the
    loop the rotation was finished before anyone listened, so a hand-off from
    a spent model to the next one could -- and did, on this key, 2026-11-07 --
    put correct Hindi into a mouth that reads Devanagari as English. Now each
    candidate is asked, encoded and heard before it is banked, and a model
    caught in the wrong tongue is retired for that tongue in the ledger, so
    the lie costs one sentence and never a second."""
    _name = GEMINI_TTS_VOICE
    _tongue = GEMINI_VOICES.get(vid, ("en", EN_LEAD))[0]
    key = _gemini_key()
    if not key:
        raise RuntimeError(
            "The free cloud voice needs a Gemini key and none is set. Add "
            "GEMINI_API_KEY in .env, or pick an (offline)/(internet) voice.")
    _table = _gemini_tongue_table()
    _pool = _gemini_pool(_tongue)
    if not _pool and _gemini_pool():
        # Budget said "ask", the ear said "this one does not speak your
        # language". Say which, or the hand-off reads as a spend-out.
        raise RuntimeError(
            f"None of the free cloud models is allowed to speak {_tongue} on "
            f"this machine (measured wrong-tongue, or unmeasured with no "
            f"offline ear to prove it).")
    r = None
    _spent = 0
    _lied = []
    _unproven = []
    for _model in _pool:
        _ck = _voice_cache_key("gemini", f"{_model}:{_name}", "mp3",
                               f"norm-16|tongue={_tongue}", text)
        if _voice_cache_get(_ck, path):
            return
        r = _gemini_post(_model, _name, text, key, line_index)
        if r.status_code == 200:
            _gemini_reply_to_mp3(r, path, text, line_index)
            _unmeasured = _table.get(_model, {}).get(_tongue) is None
            _heard, _conf = "", 0.0
            if _unmeasured:
                _heard, _conf = _tongue_heard(path)
                if not _heard or _conf < 0.4:
                    # Nothing was proven about this mouth, and an unproven
                    # mouth is what the owner is refusing. The bytes go, the
                    # sentence stays counted (Google saw it), and the line
                    # moves on to a model the ledger can vouch for.
                    _gemini_spend(_model, _gemini_rows().get(_model, 0) + 1)
                    try:
                        os.remove(path)
                    except Exception:  # noqa: BLE001
                        pass
                    _unproven.append(_model)
                    print(f"   Free cloud voice: the offline ear could not "
                          f"hear line {line_index + 1} from {_model}, so an "
                          "unproven voice is not being shipped; asking the "
                          "next model.")
                    r = None
                    continue
                if _heard != _tongue:
                    # Caught: these words, that machine, a different language.
                    _gemini_tongue_note(_model, _tongue, False)
                    _table = _gemini_tongue_table()
                    _lied.append(f"{_model} (heard {_heard})")
                    _gemini_spend(_model, _gemini_rows().get(_model, 0) + 1)
                    try:
                        os.remove(path)
                    except Exception:  # noqa: BLE001
                        pass
                    print(f"   Free cloud voice: {_model} read line "
                          f"{line_index + 1} as {_heard}, not {_tongue}. Not "
                          f"asked for this language again; trying the next "
                          f"model.")
                    r = None
                    continue
                _gemini_tongue_note(_model, _tongue, True)
                _table = _gemini_tongue_table()
            _voice_cache_put(_ck, path)
            # Counted on the way out, not on the way in: a sentence that never
            # reached a file cost nothing, and `gemini_budget_left` is the
            # number he plans the day around.
            _gemini_spend(_model, _gemini_rows().get(_model, 0) + 1)
            return
        if "per day" in (r.text or ""):
            # Google states its own budget in the refusal, so the ledger
            # learns the real number instead of assuming it.
            _lim = _day_limit_of(r.text) or GEMINI_TTS_DAY
            _gemini_spend(_model, max(_gemini_rows().get(_model, 0), _lim))
            _spent += 1
            print(f"   Free cloud voice: {_model} has spoken its "
                  f"{_lim} sentences for today; asking the next model.")
            continue
        break
    if _lied:
        raise RuntimeError(
            f"Every free cloud model left for {_tongue} spoke it in another "
            f"language ({', '.join(_lied)}).")
    if _unproven and r is None:
        # A silent ear and a lying mouth are different failures, and the
        # honest words matter: the caller hands the line to the keyless voice
        # that owns the tongue, and must not read this as "spent".
        raise RuntimeError(
            f"The offline ear could not check any free cloud model left for "
            f"{_tongue} ({', '.join(_unproven)}), so nothing was proven about "
            f"them and an unproven voice is not being shipped.")
    if r is None or _spent == len(_pool):
        raise RuntimeError(
            f"Free cloud voice is spent for today ({GEMINI_TTS_DAY} sentences "
            f"per model, every model in the pool).")
    if r.status_code != 200:
        raise RuntimeError(
            f"Free cloud voice refused line {line_index + 1} "
            f"({r.status_code}): {_error_why(r)}")


# Fast retention pacing: Shorts narration sits ~150-170 WPM. Energy comes
# from speed + pitch life, never chipmunk territory (stays under +20%).
# The arch tells the story: hook URGENT, steps driving, proof HEAVY and
# certain (slow + low = truth), CTA direct eye-contact (firm, not shouty).
SECTION_PROSODY = {
    # Retention pacing: hook urgent, steps driving, proof heavy-certain,
    # CTA direct. Bumped +2% vs v3 — slow voiceovers were losing viewers
    # at 0:06. Still under +20% (no chipmunk).
    "hook": {"rate": "+20%", "pitch": "+6Hz", "volume": "+8%"},
    "method": {"rate": "+14%", "pitch": "+3Hz", "volume": "+4%"},
    "step": {"rate": "+10%", "pitch": "+1Hz", "volume": "+0%"},
    "proof": {"rate": "+4%", "pitch": "-3Hz", "volume": "+2%"},
    "cta": {"rate": "+8%", "pitch": "+4Hz", "volume": "+6%"}
}

BACKGROUND_MUSIC = {
    "finance": _A("assets", "audio", "bg_corporate_upbeat.mp3"),
    "business": _A("assets", "audio", "bg_inspiring_modern.mp3"),
    "tech": _A("assets", "audio", "bg_futuristic_ambient.mp3"),
    "default": _A("assets", "audio", "bg_minimal_ambient.mp3")
}

SILENCE_MP3 = _A("assets", "audio", "silence_015s.mp3")
SILENCE_GAP_MP3 = _A("assets", "audio", "silence_025s.mp3")  # human breath between lines


def _shift_rate(rate: str, delta: int) -> str:
    base = int(rate.replace("%", "").replace("+", ""))
    delta = max(-8, min(8, delta))  # drift never chipmunks the base energy
    return f"{base + delta:+d}%"


def _shift_pitch(pitch: str, delta: int) -> str:
    base = int(pitch.replace("Hz", "").replace("+", ""))
    delta = max(-6, min(6, delta))
    return f"{base + delta:+d}Hz"


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p]


def _gtts_fallback(text: str, path: str, lang: str = "en") -> None:
    """Last-resort voice: Google gTTS (free, no key). Plain delivery, no
    prosody — but a flat line beats a dead video. Speaks the LINE's language,
    never English-over-foreign-text (mother-tongue law applies to fallbacks
    too). Raises on failure."""
    from gtts import gTTS as _gTTS
    _lang = (lang or "en").lower()
    if _lang not in ("en", "es", "hi", "ar"):
        raise RuntimeError(f"gTTS has no voice for language '{lang}'.")
    _gTTS(text=text, lang=_lang, slow=False).save(path)
    if not (os.path.exists(path) and os.path.getsize(path) > 1000):
        raise RuntimeError(f"gTTS empty output: {path}")


def _edge_cannot_speak(voice: str) -> bool:
    """True for a label Microsoft's engine has never heard of.

    Kokoro/Eleven/XTTS names are local-engine labels, not Edge voices.
    Measured 2026-11-06, an English click whose Kokoro lane fell over: the
    "backup voice" passed `kokoro-heart` to edge_tts, which answered
    Invalid voice on all 3 tries of every line -- ~90s of guaranteed
    failure per line before the real last resort was even reached, and the
    click died anyway.
    """
    _v = str(voice or "")
    return _v in KOKORO_VOICES or _v in ("eleven-arabic", "xtts-arabic")


async def synth_with_retry(text: str, voice: str, rate: str, pitch: str,
                           volume: str, path: str, tries: int = 3,
                           lang: str = "en") -> None:
    """Edge-TTS with retries (survives transient Bing endpoint timeouts),
    then the local Kokoro mouth for English, then gTTS in the line's own
    language (never silent, never English-over-foreign). Per-line: one flat
    line never kills a video; the log says exactly which line fell back.

    2026-11-07, after the owner called every voiceover trash: gTTS is a
    flat robot with no prosody, so an English line that loses the internet
    used to lose its human voice too. Kokoro speaks English on this laptop
    with no key and no connection, so it is now the first English backup
    and gTTS is the last resort it always claimed to be."""
    _ck = _voice_cache_key("edge", voice, "mp3", f"{rate}|{pitch}|{volume}",
                           text)
    if _voice_cache_get(_ck, path):
        return
    if _edge_cannot_speak(voice):
        tries = 0
    last_err: Exception | None = None
    for attempt in range(tries):
        try:
            await asyncio.wait_for(
                edge_tts.Communicate(text, voice, rate=rate,
                                     pitch=pitch, volume=volume).save(path),
                timeout=30,
            )
            if os.path.exists(path) and os.path.getsize(path) > 1000:
                _voice_cache_put(_ck, path)
                return
            last_err = RuntimeError(f"empty audio file: {path}")
        except Exception as e:  # noqa: BLE001
            last_err = e
            await asyncio.sleep(2 * (attempt + 1))
    if last_err is None:
        last_err = RuntimeError(f"no Edge mouth for voice '{voice}'")
    # Backup 1 (English only): the local mouth. No key, no internet, real
    # prosody. Skipped for Spanish/Hindi/Arabic — Kokoro has no Egyptian
    # tongue, and an English voice reading Arabic is the pets-video trap.
    if (lang or "en").lower() == "en":
        try:
            await asyncio.wait_for(
                asyncio.to_thread(synth_kokoro_line, speak_words(text),
                                  path, "af_heart"), timeout=120)
            if os.path.exists(path) and os.path.getsize(path) > 1000:
                print(f"   Local voice used (no internet for {voice!r}) "
                      f"for: {text[:50]!r}")
                return
        except Exception as _ke:  # noqa: BLE001
            last_err = _ke
    # Backup 2: gTTS, in the line's own language.
    try:
        await asyncio.wait_for(
            asyncio.to_thread(_gtts_fallback, text, path, lang), timeout=60)
        if not (os.path.exists(path) and os.path.getsize(path) > 1000):
            # A backup that reports success and leaves no file is the worst
            # kind of failure: the line count says 8/8, the video ships
            # silence, and nothing downstream can tell. Found by a test stub
            # on 2026-11-06 that returned without writing anything and was
            # believed.
            raise RuntimeError(f"last-resort voice wrote no audio at {path}")
        print(f"   WARNING: backup voice ({lang}) used for: {text[:50]!r} ({last_err})")
        return
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(
            f"TTS failed after {tries} tries + backup for {text[:40]!r}: "
            f"{last_err} / {e}")


_MONEY_WORDS = ("dollars", "bucks")


def _money_coin(sent: str) -> int:
    """The line's own hash, as a number. Not random, not a counter: a line
    that shipped saying "bucks" says "bucks" every time it is re-rendered,
    on any machine, in any copy. Never raises."""
    import hashlib
    try:
        return int(hashlib.sha1(str(sent or "").strip().lower()
                                .encode("utf-8")).hexdigest()[:8], 16)
    except Exception:  # noqa: BLE001
        return 0


def speak_words(sent: str) -> str:
    """Spoken-form normalization: symbols become words so the voice never
    says 'slash', 'ampersand', or 'at-sign' like a robot reading code.
    Pure text (no tags) — safe for every synth path.
    Captions ALWAYS keep the original symbols (eyes like them, ears don't).
    Never raises."""
    import re as _rw
    try:
        t = sent or ""
        # Money first ($200 = "200 dollars", never "dollar 200"): ears get
        # words, eyes keep symbols via captions. Combined forms first
        # ($3M = "3 million dollars", NOT "3 dollars million").
        #
        # The word itself is a coin the LINE flips, not a habit the voice
        # repeats (owner order 2026-11-05, "shuffle and try our luck").
        # Measured with the free offline ear (scratch/money_asr.json, 4 of 4
        # samples): every one of the 539 "$" signs in our 258 shipped script
        # lines left the mouth as "dollars", while the good-Shorts band mixes
        # it — 43% of those videos say "bucks", 50% say "dollars", 18 vs 42
        # mentions. Views cannot see the difference (money words moved the
        # opening cliff at p=0.25 and the return at p=0.77), so this is an
        # ear-and-trust fix that buys nothing on the scoreboard, and it will
        # be reported as exactly that.
        #
        # Deterministic on purpose: the coin is the line's own hash. The same
        # line always sounds the same, so the per-line audio cache cannot
        # serve a take that disagrees with a fresh render, and a re-run of an
        # old script re-makes the video it made before.
        _coin = _money_coin(sent)
        _midx = [0]

        def _mw() -> str:
            """The money word for this mention in this line: "" = say the
            number bare. Only mentions AFTER the first may go bare, because
            that is how people talk — the line names the currency once and
            then stops repeating it ("$500 a month, some charge $1,000")."""
            _i = _midx[0]
            _midx[0] += 1
            if _i and ((_coin + _i) % 3 == 0):
                return ""
            return " " + _MONEY_WORDS[(_coin + _i) % 2]

        # The number must END on a digit: "$200," used to be read as the
        # figure "200," (the comma is a thousands separator too), and the
        # money word landed after the sentence's own comma — "went up two
        # hundred, bucks the raise was...". Proven by test_money_voice.py.
        _NUM = r"((?:\d[\d,]*)?\d(?:\.\d+)?)"
        t = _rw.sub(r"\$\s*" + _NUM + r"\s*[Kk]\b",
                    lambda m: m.group(1) + " thousand" + _mw(), t)
        t = _rw.sub(r"\$\s*" + _NUM + r"\s*[Mm]\b",
                    lambda m: m.group(1) + " million" + _mw(), t)
        t = _rw.sub(r"(\d[\d,]*)\s*[Kk]\b", r"\1 thousand", t)
        t = _rw.sub(r"(\d[\d,]*)\s*[Mm]\b(?!\s*(?:in\b|onth))", r"\1 million", t)
        t = _rw.sub(r"\$\s*" + _NUM,
                    lambda m: m.group(1) + _mw(), t)
        t = _rw.sub(r"€\s*" + _NUM, r"\1 euros", t)
        t = _rw.sub(r"£\s*" + _NUM, r"\1 pounds", t)
        t = _rw.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", t)
        t = _rw.sub(r"\b/mo\b", " per month", t)
        t = _rw.sub(r"\b/hr\b", " per hour", t)
        # slash between things = "per" ("$50/hour", "50 dollars / 5 hours").
        t = _rw.sub(r"\s*/\s*", " per ", t)
        t = _rw.sub(r"&", " and ", t)
        t = _rw.sub(r"\+", " plus ", t)
        # 3x / 10x = "times" (digit + x). Bare x stays a letter.
        t = _rw.sub(r"(\d)\s*[xX](?=\s|$|[.,!?])", r"\1 times", t)
        t = _rw.sub(r"@", " at ", t)
        t = _rw.sub(r"\b(vs\.?|VS\.?)\b", " versus ", t)
        t = _rw.sub(r"\be\.g\.", "for example", t)
        t = _rw.sub(r"\bi\.e\.", "that is", t)
        # 9-5 = "nine to five", never "nine five".
        t = _rw.sub(r"\b(\d+)\s*-\s*(\d+)\b", r"\1 to \2", t)
        # ordinals spelled out (1st/2nd/3rd/4th...), Edge mumbles some.
        _ORD = {"1st": "first", "2nd": "second", "3rd": "third"}
        t = _rw.sub(r"\b(\d+)(st|nd|rd|th)\b",
                    lambda m: _ORD.get(m.group(0), m.group(1) + "th"), t)
        # ALL-CAPS acronyms get spelled WITH COMMAS (ROI -> R, O, I,):
        # commas force real pauses between letters. Plain spaces mush
        # ("a tm") — proven live. ONE exception, measured: raw "AI"
        # glides on Kokoro with zero internal pause, while "A, I,"
        # gapes 0.17s and "A.I." gapes twice — so AI passes through raw.
        t = _rw.sub(r"\b([A-Z]{2,4})\b",
                    lambda m: m.group(1) if m.group(1) == "AI"
                    else ", ".join(m.group(1)) + ",", t)
        t = _rw.sub(r"[ \t]{2,}", " ", t).strip()
        # Q-2 Tooth 2: digit groups become spoken words (12,000 ->
        # twelve thousand). Runs on the symbol-cleaned text so "$3.5M"
        # arrives here as "3.5 million dollars" and leaves fully spoken.
        # Captions are built elsewhere and keep symbols.
        try:
            t = expand_numbers_en(t)
        except Exception:  # noqa: BLE001
            pass
        # Emoji speak as silence or glitches in neural voices (proven: pet
        # topic carried its emoji into 8 lines). Eyes keep them via
        # captions (built from line text elsewhere) — ears never get them.
        try:
            t = _rw.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF"
                        "\u2B00-\u2BFF\uFE0F\u200D]", "", t)
            t = _rw.sub(r"[ \t]{2,}", " ", t).strip()
        except Exception:  # noqa: BLE001
            pass
        return t or sent
    except Exception:  # noqa: BLE001
        return sent


_EN_ONES = ("zero one two three four five six seven eight nine ten eleven "
            "twelve thirteen fourteen fifteen sixteen seventeen eighteen "
            "nineteen").split()
_EN_TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty",
            7: "seventy", 8: "eighty", 9: "ninety"}


def _en_under_100(n: int) -> str:
    if n < 20:
        return _EN_ONES[n]
    t, o = divmod(n, 10)
    return _EN_TENS[t] + ("" if not o else "-" + _EN_ONES[o])


def _en_under_1000(n: int) -> str:
    h, r = divmod(n, 100)
    if not h:
        return _en_under_100(r)
    return _EN_ONES[h] + " hundred" + ("" if not r else " " +
                                       _en_under_100(r))


def expand_numbers_en(text: str) -> str:
    """Q-2 Tooth 2: digit groups become spoken English. 12,000 -> twelve
    thousand; 1,500,000 -> one million five hundred thousand; 3.5 ->
    three point five; years 2026 -> twenty twenty-six. Stated rule, not
    accident. Captions keep symbols (this never touches captions).
    Never raises."""
    import re as _re
    try:
        t = text or ""
        # Ordinals first (1st -> first), so the glue-detach below never
        # sees them ("1 st" would mis-speak).
        def _ordw(m):
            try:
                _v = int(m.group(1))
                _base = _en_under_1000(_v) if _v < 1000 else str(_v)
            except Exception:  # noqa: BLE001
                return m.group(0)
            if not (11 <= (_v % 100) <= 13):
                for _a, _b in (("-one", "-first"), ("-two", "-second"),
                               ("-three", "-third"), ("one", "first"),
                               ("two", "second"), ("three", "third")):
                    if _base.endswith(_a) and (
                            len(_base) == len(_a) or
                            _base[-len(_a) - 1] in (" ", "-")):
                        return _base[:-len(_a)] + _b
            _th = _base + "th"
            # twelve -> twelfth, five -> fifth (drop "ve", add "fth").
            if _base.endswith("ve"):
                _th = _base[:-2] + "fth"
            # eight -> eighth, twenty -> twentieth (consonant+y -> ieth).
            elif _base.endswith("eight"):
                _th = _base[:-1] + "h"
            elif len(_base) > 1 and _base.endswith("y") and _base[-2] not in (
                    "aeiou"):
                _th = _base[:-1] + "ieth"
            return {"1st": "first", "2nd": "second",
                    "3rd": "third"}.get(m.group(0), _th)

        t = _re.sub(r"\b(\d+)(st|nd|rd|th)\b", _ordw, t)
        # Detach digit-letter glue ("5M" -> "5 M", "48h" -> "48 h"):
        # word-boundary rules can't see inside alphanumeric runs, and
        # the battery proved "3.2M" survived half-spoken otherwise.
        t = _re.sub(r"(\d)([A-Za-z])", r"\1 \2", t)

        def _card(m):
            try:
                n = int(m.group(0))
            except Exception:  # noqa: BLE001
                return m.group(0)
            if n >= 1000000000:
                return m.group(0)
            out = []
            b, n = divmod(n, 1000000)
            if b:
                out.append(_en_under_1000(b) + " million")
            th, n = divmod(n, 1000)
            if th:
                out.append(_en_under_1000(th) + " thousand")
            if n or not out:
                out.append(_en_under_1000(n))
            return " ".join(out)

        # Years first (4-digit 1900-2099 -> pair-wise), so 2026 never
        # becomes "two thousand twenty-six" mid-sentence.
        t = _re.sub(r"\b(19|20)(\d{2})\b", _en_year, t)
        # Decimals: 3.5 -> three point five.
        t = _re.sub(r"\b(\d+)\.(\d+)\b",
                    lambda m: _card(_re.match(r"\d+", m.group(1))) +
                    " point " + " ".join(_EN_ONES[int(d)]
                                         for d in m.group(2)), t)
        # Comma groups stripped, then cardinals expanded.
        t = _re.sub(r"(?<=\d),(?=\d)", "", t)
        t = _re.sub(r"\b\d[\d]*\b", _card, t)
        return _re.sub(r"[ \t]{2,}", " ", t).strip() or text
    except Exception:  # noqa: BLE001
        return text


def _en_year(m) -> str:
    try:
        a, b = int(m.group(1)), m.group(2)
        _tens = {"00": "hundred", "01": "oh one", "02": "oh two",
                 "03": "oh three", "04": "oh four", "05": "oh five",
                 "06": "oh six", "07": "oh seven", "08": "oh eight",
                 "09": "oh nine"}
        if b in _tens and _tens[b] == "hundred":
            return _en_under_100(a) + " hundred"
        if b in _tens:
            return _en_under_100(a) + " " + _tens[b]
        return _en_under_100(a) + " " + _en_under_100(int(b))
    except Exception:  # noqa: BLE001
        return m.group(0)


def _strip_emoji(t: str) -> str:
    """Ears never get emoji (neural voices go silent or glitch); eyes
    keep them via captions. Never raises."""
    import re as _re3
    try:
        t = _re3.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF"
                     "\u2B00-\u2BFF\uFE0F\u200D]", "", t or "")
        return _re3.sub(r"[ \t]{2,}", " ", t).strip()
    except Exception:  # noqa: BLE001
        return t or ""


_ES_ONES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez "
            "once doce trece catorce quince dieciséis diecisiete dieciocho "
            "diecinueve veinte veintiuno veintidós veintitrés veinticuatro "
            "veinticinco veintiséis veintisiete veintiocho "
            "veintinueve").split()
_ES_TENS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta",
            7: "setenta", 8: "ochenta", 9: "noventa"}
_ES_HUND = {1: "cien", 2: "doscientos", 3: "trescientos",
            4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
            7: "setecientos", 8: "ochocientos", 9: "novecientos"}


def _es_under_100(n: int) -> str:
    if n < 30:
        return _ES_ONES[n]
    t, o = divmod(n, 10)
    return _ES_TENS[t] + ("" if not o else " y " + _ES_ONES[o])


def _es_under_1000(n: int) -> str:
    h, r = divmod(n, 100)
    if not h:
        return _es_under_100(r)
    if h == 1 and not r:
        return "cien"
    if h == 1:
        return "ciento " + _es_under_100(r)
    return _ES_HUND[h] + ("" if not r else " " + _es_under_100(r))


def expand_numbers_es(text: str) -> str:
    """Q-2 Tooth 3 (ES): magnitudes with grammar (1 millón / N
    millones, 1 mil reads "mil"). Years 2026 -> dos mil veintiséis.
    Never raises."""
    import re as _re
    try:
        t = text or ""

        def _card(m):
            try:
                n = int(m.group(0))
            except Exception:  # noqa: BLE001
                return m.group(0)
            if n >= 1000000000:
                return m.group(0)
            out = []
            b, n = divmod(n, 1000000)
            if b:
                out.append("un millón" if b == 1 else
                           _es_under_1000(b) + " millones")
            th, n = divmod(n, 1000)
            if th:
                out.append("mil" if th == 1 else
                           _es_under_1000(th) + " mil")
            if n or not out:
                out.append(_es_under_1000(n))
            return " ".join(out)

        def _es_year(m):
            try:
                _c, _n = m.group(1), int(m.group(2))
                if _c == "19":
                    return "mil " + _es_under_1000(900 + _n)
                if _n == 0:
                    return "dos mil"
                if _n < 10:
                    return "dos mil " + _es_under_100(_n)
                return "dos mil " + _es_under_1000(_n)
            except Exception:  # noqa: BLE001
                return m.group(0)

        t = _re.sub(r"\b(19|20)(\d{2})\b", _es_year, t)
        t = _re.sub(r"\b(\d+)\.(\d+)\b",
                    lambda m: _card(_re.match(r"\d+", m.group(1))) +
                    " punto " + " ".join(
                        _ES_ONES[int(d)] for d in m.group(2)
                        if int(d) < len(_ES_ONES)), t)
        t = _re.sub(r"(\d)([A-Za-z])", r"\1 \2", t)
        t = _re.sub(r"(?<=\d),(?=\d)", "", t)
        t = _re.sub(r"\b\d[\d]*\b", _card, t)
        return _re.sub(r"[ \t]{2,}", " ", t).strip() or text
    except Exception:  # noqa: BLE001
        return text


def speak_es(t: str) -> str:
    """Spanish spoken form: $200 = '200 dólares', never 'dollar 200'.
    Grammar-aware (1 millón / N millones). Never raises."""
    import re as _re
    try:
        s = _strip_emoji(t)
        s = _re.sub(r"\$\s*([\d,]+(?:\.\d+)?)\s*[Kk]\b",
                    r"\1 mil dólares", s)
        s = _re.sub(r"\$\s*([\d,]+(?:\.\d+)?)\s*[Mm]\b",
                    lambda m: ("1 millón de dólares"
                               if m.group(1).replace(",", "") == "1"
                               else f"{m.group(1)} millones de dólares"), s)
        s = _re.sub(r"(\d[\d,]*)\s*[Kk]\b", r"\1 mil", s)
        s = _re.sub(r"(\d[\d,]*)\s*[Mm]\b",
                    lambda m: ("1 millón"
                               if m.group(1).replace(",", "") == "1"
                               else f"{m.group(1)} millones"), s)
        s = _re.sub(r"\$\s*([\d,]+(?:\.\d+)?)", r"\1 dólares", s)
        s = _re.sub(r"€\s*([\d,]+(?:\.\d+)?)", r"\1 euros", s)
        s = _re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 por ciento", s)
        s = _re.sub(r"\s*/\s*", " por ", s)
        s = _re.sub(r"&", " y ", s)
        try:
            s = expand_numbers_es(s)
        except Exception:  # noqa: BLE001
            pass
        return _re.sub(r"[ \t]{2,}", " ", s).strip() or t
    except Exception:  # noqa: BLE001
        return t


_HI_ONES = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह "
            "तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस "
            "तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस "
            "बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस "
            "चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस "
            "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन "
            "पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ "
            "चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर "
            "बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर "
            "उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी "
            "सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे "
            "चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
_HI_TENS = {10: "सौ"}


def _hi_under_100(n: int) -> str:
    return _HI_ONES[n] if 0 <= n < 100 else str(n)


def expand_numbers_hi(text: str) -> str:
    """Q-2 Tooth 3 (HI): Indian grouping with lakh/crore for Indian-
    audience content (1,00,000 -> एक लाख; Western 1,500,000 -> पंद्रह
    लाख). Values identical, grouping Indian. Decimals digit-wise.
    Never raises."""
    import re as _re
    try:
        t = text or ""

        def _card(m):
            try:
                n = int(m.group(0))
            except Exception:  # noqa: BLE001
                return m.group(0)
            if n >= 1000000000:
                return m.group(0)
            out = []
            cr, n = divmod(n, 10000000)
            if cr:
                out.append((_hi_under_100(cr) if cr < 100 else str(cr)) +
                           " करोड़")
            lk, n = divmod(n, 100000)
            if lk:
                out.append((_hi_under_100(lk) if lk < 100 else str(lk)) +
                           " लाख")
            th, n = divmod(n, 1000)
            if th:
                out.append((_hi_under_100(th) if th < 100 else str(th)) +
                           " हज़ार")
            if n or not out:
                out.append(_hi_under_100(n))
            return " ".join(out)

        t = _re.sub(r"(\d)([A-Za-z\u0900-\u097F])", r"\1 \2", t)
        t = _re.sub(r"(?<=\d),(?=\d)", "", t)
        t = _re.sub(r"\b(\d+)\.(\d+)\b",
                    lambda m: _card(_re.match(r"\d+", m.group(1))) +
                    " दशमलव " + " ".join(
                        _HI_ONES[int(d)] for d in m.group(2)), t)
        t = _re.sub(r"\b\d[\d]*\b", _card, t)
        return _re.sub(r"[ \t]{2,}", " ", t).strip() or text
    except Exception:  # noqa: BLE001
        return text


def speak_hi(t: str) -> str:
    """Hindi spoken form: $200 = '200 डॉलर'. Indian grouping downstream
    (lakh/crore regroup identical values, never converts). Never raises."""
    import re as _re
    try:
        s = _strip_emoji(t)
        s = _re.sub(r"\$\s*([\d,]+(?:\.\d+)?)\s*[Kk]\b",
                    r"\1 हज़ार डॉलर", s)
        s = _re.sub(r"\$\s*([\d,]+(?:\.\d+)?)\s*[Mm]\b",
                    r"\1 मिलियन डॉलर", s)
        s = _re.sub(r"(\d[\d,]*)\s*[Kk]\b", r"\1 हज़ार", s)
        s = _re.sub(r"(\d[\d,]*)\s*[Mm]\b", r"\1 मिलियन", s)
        s = _re.sub(r"\$\s*([\d,]+(?:\.\d+)?)", r"\1 डॉलर", s)
        s = _re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 प्रतिशत", s)
        s = _re.sub(r"\s*/\s*", " प्रति ", s)
        s = _re.sub(r"&", " और ", s)
        try:
            s = expand_numbers_hi(s)
        except Exception:  # noqa: BLE001
            pass
        return _re.sub(r"[ \t]{2,}", " ", s).strip() or t
    except Exception:  # noqa: BLE001
        return t


_AR_ONES = ("صفر واحد اثنان ثلاثة أربعة خمسة ستة سبعة ثمانية تسعة "
            "عشرة أحد عشر اثنا عشر ثلاثة عشر أربعة عشر خمسة عشر ستة عشر "
            "سبعة عشر ثمانية عشر تسعة عشر").split()
_AR_TENS = {2: "عشرون", 3: "ثلاثون", 4: "أربعون", 5: "خمسون",
            6: "ستون", 7: "سبعون", 8: "ثمانون", 9: "تسعون"}
_AR_HUND = {1: "مئة", 2: "مئتان", 3: "ثلاثمئة", 4: "أربعمئة",
            5: "خمسمئة", 6: "ستمئة", 7: "سبعمئة", 8: "ثمانمئة",
            9: "تسعمئة"}


def _ar_under_100(n: int) -> str:
    if n < 20:
        return _AR_ONES[n]
    t, o = divmod(n, 10)
    return _AR_TENS[t] if not o else _AR_ONES[o] + " و" + _AR_TENS[t]


def _ar_under_1000(n: int) -> str:
    h, r = divmod(n, 100)
    if not h:
        return _ar_under_100(r)
    return _AR_HUND[h] if not r else _AR_HUND[h] + " و" + _ar_under_100(r)


def _ar_plain(n: int) -> str:
    """MSA cardinal, simple register (documented approximation: no
    case/gender inflection -- broadcast MSA, always intelligible)."""
    if n < 0 or n >= 1000000000:
        return str(n)
    out = []
    b, n = divmod(n, 1000000)
    if b:
        out.append("مليون" if b == 1 else
                   "مليونان" if b == 2 else
                   _ar_under_1000(b) + " ملايين" if b < 11 else
                   _ar_under_1000(b) + " مليون")
    th, n = divmod(n, 1000)
    if th:
        out.append("ألف" if th == 1 else
                   "ألفان" if th == 2 else
                   _ar_under_1000(th) + " آلاف" if th < 11 else
                   _ar_under_1000(th) + " ألف")
    if n or not out:
        out.append(_ar_under_1000(n))
    return " و".join(out)


def expand_numbers_ar(text: str) -> str:
    """Q-2 Tooth 3 (AR): MSA cardinals, decimals with فاصلة, years
    (2026 -> ألفان وستة وعشرون). Simple register, documented above.
    Never raises."""
    import re as _re
    try:
        t = text or ""

        def _card(m):
            try:
                return _ar_plain(int(m.group(0)))
            except Exception:  # noqa: BLE001
                return m.group(0)

        def _year(m):
            try:
                _c, _n = int(m.group(1)), int(m.group(2))
                _base = "ألفان" if _c == 20 else "ألف وتسعمئة"
                if _c == 20 and _n == 0:
                    return "ألفان"
                if _n == 0:
                    return _base
                return _base + " و" + _ar_under_1000(_n)
            except Exception:  # noqa: BLE001
                return m.group(0)

        t = _re.sub(r"\b(19|20)(\d{2})\b", _year, t)
        t = _re.sub(r"\b(\d+)\.(\d+)\b",
                    lambda m: _ar_plain(int(m.group(1))) + " فاصلة " +
                    " ".join(_AR_ONES[int(d)] for d in m.group(2)), t)
        t = _re.sub(r"(\d)([A-Za-z\u0600-\u06FF])", r"\1 \2", t)
        t = _re.sub(r"(?<=\d),(?=\d)", "", t)
        t = _re.sub(r"\b\d[\d]*\b", _card, t)
        return _re.sub(r"[ \t]{2,}", " ", t).strip() or text
    except Exception:  # noqa: BLE001
        return text


def speak_ar(t: str) -> str:
    """Arabic spoken form: $200 = '200 دولار'. Grammar-aware thousands
    (1 ألف / 2 ألفان / 3-10 آلاف / 11+ ألف). Never raises."""
    import re as _re
    try:
        s = _strip_emoji(t)

        def _k(m):
            try:
                _n = int(m.group(1).replace(",", ""))
            except Exception:  # noqa: BLE001
                return f"{m.group(1)} ألف"
            if _n == 1:
                return "ألف واحد"
            if _n == 2:
                return "ألفان"
            if 3 <= _n <= 10:
                return f"{m.group(1)} آلاف"
            return f"{m.group(1)} ألف"

        # Same digit-terminated number as the English path: a sentence comma
        # must stay where the writer put it ("…200، و…").
        _AN = r"((?:\d[\d,]*)?\d(?:\.\d+)?)"
        s = _re.sub(r"\$\s*" + _AN + r"\s*[Kk]\b",
                    lambda m: _k(m) + " دولار", s)
        s = _re.sub(r"\$\s*" + _AN + r"\s*[Mm]\b",
                    r"\1 مليون دولار", s)
        s = _re.sub(r"(\d[\d,]*)\s*[Kk]\b", _k, s)
        s = _re.sub(r"(\d[\d,]*)\s*[Mm]\b", r"\1 مليون", s)
        s = _re.sub(r"\$\s*" + _AN, r"\1 دولار", s)
        s = _re.sub(r"€\s*" + _AN, r"\1 يورو", s)
        s = _re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 بالمئة", s)
        s = _re.sub(r"\s*/\s*", " لكل ", s)
        s = _re.sub(r"&", " و ", s)
        try:
            s = expand_numbers_ar(s)
        except Exception:  # noqa: BLE001
            pass
        return _re.sub(r"[ \t]{2,}", " ", s).strip() or t
    except Exception:  # noqa: BLE001
        return t


def speak_local(t: str, lang: str) -> str:
    """Spoken form in the voice's own tongue. English keeps the full
    speak_words engine; other languages get their own expansions —
    English connector words ('per', 'and') must never leak into
    Spanish/Hindi/Arabic audio. Never raises."""
    try:
        if (lang or "en") == "es":
            return speak_es(t)
        if (lang or "en") == "hi":
            return speak_hi(t)
        if (lang or "en") == "ar":
            return speak_ar(t)
        return speak_words(t)
    except Exception:  # noqa: BLE001
        return t


def probe_audio_duration(path: str) -> float:
    """Exact duration of an audio file via ffprobe."""
    try:
        r = _run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            timeout=15,
        )
        return float(r.stdout.strip())
    except Exception:
        return 0.0


_EDGE_KEEP = 0.05   # silence left in front of the onset / behind the tail
_EDGE_CAP = 0.40    # a single edge never loses more than this to a detector


def _trim_part_silence(path: str) -> float:
    """Shave model padding off one synth part (leading/trailing digital
    silence the TTS leaves around speech). Measured 2026-10-04: real
    inter-line gaps ran 0.42-0.69s vs 0.25s constructed.

    Hard lessons baked in:
      * 2026-10-04: ffmpeg's stop_periods ate 55s of SPEECH on a 59s file.
      * 2026-11-01: silenceremove(-38dB/0.12s) ate ~0.5s off EVERY part of
        a shipped voiceover and deleted the first and last word of real
        lines — "Printer cartridge" became "Enter cartridge", "Use a three
        dollars" became "a $3", "loosen clogs" became "loose cloth". Whisper
        proved the words were intact before the trim and gone after it.
    Both accidents are the same mistake: asking a level detector to find the
    edge of speech. So this version never asks. silencedetect reports the
    silence RUNS, and a cut is only allowed inside a run that demonstrably
    touches that edge of the file — a part that starts with sound (every
    Kokoro part measured) keeps its first millisecond. The cut also stops
    50ms short of where sound resumes, so soft attacks keep their air.

    Replaces in place only when the trimmed file is valid and still holds
    most of the original; else keeps the original. Returns new duration
    (or 0.0 when nothing was trimmed). Never raises."""
    try:
        if not path or not os.path.exists(path):
            return 0.0
        _orig = probe_audio_duration(path)
        if _orig <= 0:
            return 0.0
        _r = _run(
            ["ffmpeg", "-v", "info", "-i", path, "-af",
             "silencedetect=noise=-45dB:d=0.05", "-f", "null", "-"],
            timeout=60,
        )
        _txt = f"{getattr(_r, 'stdout', '') or ''}\n" \
               f"{getattr(_r, 'stderr', '') or ''}"
        _starts = [float(x) for x in
                   re.findall(r"silence_start:\s*([0-9.eE+-]+)", _txt)]
        _ends = [float(x) for x in
                 re.findall(r"silence_end:\s*([0-9.eE+-]+)", _txt)]
        _runs = list(zip(_starts, _ends))
        # ffmpeg omits silence_end when silence runs to the last sample:
        # an unpaired start IS the trailing pad.
        _tail_open = len(_starts) > len(_ends)
        if _tail_open and _runs != []:
            _runs[-1] = (_runs[-1][0], _orig)
        head_cut = 0.0
        if _runs and _runs[0][0] <= 0.02:
            head_cut = min(max(0.0, _runs[0][1] - _EDGE_KEEP), _EDGE_CAP)
        tail_end = _orig
        if _runs and (_tail_open or _runs[-1][1] >= _orig - 0.02):
            tail_end = min(_orig, max(_runs[-1][0] + _EDGE_KEEP,
                                      _orig - _EDGE_CAP))
        if head_cut <= 0.001 and tail_end >= _orig - 0.001:
            return 0.0  # no verified padding on either edge: touch nothing
        _tmp = path + ".notrim.mp3"
        _r2 = _run(
            ["ffmpeg", "-y", "-v", "error", "-i", path, "-af",
             f"atrim=start={head_cut:.4f}:end={tail_end:.4f},"
             "asetpts=PTS-STARTPTS",
             "-c:a", "libmp3lame", "-b:a", "128k", _tmp],
            timeout=60,
        )
        _new = 0.0
        if getattr(_r2, "returncode", 1) == 0 and os.path.exists(_tmp) \
                and os.path.getsize(_tmp) > 1000:
            _new = probe_audio_duration(_tmp)
        # Sanity guard: trimmed speech must keep most of the original.
        # Anything below half means the detector lied about silence.
        if _new <= 0 or _new < 0.5 * _orig:
            try:
                if os.path.exists(_tmp):
                    os.remove(_tmp)
            except Exception:  # noqa: BLE001
                pass
            return 0.0
        try:
            os.replace(_tmp, path)
        except Exception:  # noqa: BLE001
            return 0.0
        return _new
    except Exception:  # noqa: BLE001
        return 0.0


async def generate_audio(
    script: list,
    output_path: str,
    niche: str = "finance",
    voice_override: Optional[str] = None
):
    if not script:
        raise ValueError("generate_audio: script must not be empty")
    niche = (niche or "finance").lower()
    voice_profile = VOICE_PROFILES.get(niche, VOICE_PROFILES["finance"])
    primary_voice = voice_override or voice_profile["primary"]
    # Unknown/legacy voice IDs (old saved settings, old Edge names, the
    # retired clone — and retired Edge Arabic): map to the niche Kokoro
    # default instead of crashing. The eleven/xtts Arabic ids stay live:
    # the owner needs those markets, and his complaint is about how they
    # SOUND, not about whether the app may offer them.
    if (primary_voice not in KOKORO_VOICES
            and primary_voice not in EDGE_VOICES
            and primary_voice not in GEMINI_IDS
            and primary_voice not in ("eleven-arabic", "xtts-arabic")):
        if primary_voice != voice_profile["primary"]:
            _why = ("retired by owner verdict"
                    if primary_voice in RETIRED_VOICES else "retired")
            print(f"   Voice '{primary_voice}' {_why} — using "
                  f"{voice_profile['primary']} instead.")
        primary_voice = voice_profile["primary"]
    # F-3 frozen top-2: a Kokoro voice outside heart/michael falls back
    # to the niche default + receipt (new voices earn their place with
    # 10/07 proof, not adjectives). Language voices untouched.
    if primary_voice in KOKORO_VOICES and primary_voice not in FROZEN_TOP2:
        try:
            from failreceipt import emit as _emitF
            _emitF("voice", f"unfrozen {primary_voice} held",
                   f"fell back to {voice_profile['primary']}", -1.0, niche)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Voice '{primary_voice}' not in frozen top-2 — using "
              f"{voice_profile['primary']} instead.")
        primary_voice = voice_profile["primary"]
    # Language match: a non-English voice NEVER reads English lines aloud
    # (accent-reading robot). Translate the script to the voice's tongue
    # first (Gemini/Groq, free); if translation is down, say so and fall
    # back to English Kokoro. Captions follow the spoken lines, so they
    # stay in sync by construction.
    # ElevenLabs is only an Arabic narrator if the account actually owns an
    # Arabic voice. Measured 2026-11-03 it does not (22 voices, none labelled
    # Arabic), which is why every "Arabic" video so far came out of an English
    # premade reading Arabic script -- the accent the owner calls trash, and
    # nothing printed about it because the call succeeded. When the account
    # has no Arabic voice, the Egyptian Edge pair speaks the edition: free,
    # keyless, a real Egyptian mouth. Add Arabic voices to the account and
    # this check answers True by itself; the Eleven option in the dropdown
    # never goes away.
    if primary_voice == "eleven-arabic":
        _dial = (os.environ.get("AR_DIALECT", "") or "").strip()
        _next_voice, _note = arabic_voice_decision(primary_voice, _dial)
        if _note:
            print(f"   {_note}")
        if _next_voice != primary_voice:
            try:
                from failreceipt import emit as _emitA
                _emitA("elevenlabs",
                       f"no {(_dial or 'egyptian')} voice on this key",
                       "edge ar-EG-SalmaNeural narrated the edition", -1.0)
            except Exception:  # noqa: BLE001
                pass
            primary_voice = _next_voice
        else:
            try:
                os.environ["ELEVEN_AR_VOICE_ID"] = eleven_has_arabic(
                    _dial)[0]
            except Exception:  # noqa: BLE001
                pass
    _vlang = VOICE_LANG.get(primary_voice, "en")
    # The voice publishes itself before any translating happens, so the
    # Arabic words arrive in the same dialect as the mouth that reads them
    # (script_ai._arabic_register). A process-wide name, not an import: the
    # translate helpers are called from four places and none of them carry a
    # voice argument. Never a secret — a voice id is public.
    if _vlang != "en":
        try:
            os.environ["AR_VOICE"] = str(primary_voice or "")
        except Exception:  # noqa: BLE001
            pass
    try:
        from script_ai import translate_fast as _tr, looks_english as _en
        from script_ai import LANG_NAMES as _LN, _gemini_only as _GO
        if _vlang != "en" and _en(" ".join(
                l.get("text", "") for l in script)):
            if any(l.get("_storyboard") for l in script):
                raise RuntimeError("EVIDENCE REQUIRED: reviewed narration cannot be translated during synthesis")
            # Bounded race, never the patient sequential walk: all brains at
            # once, hard-capped. Budgets fit OLLAMA, the last brain
            # standing (proven 10/16: 8-line Egyptian AR needs ~90s;
            # 60s budgets timed it out while gemini 503'd and groq
            # emptied — every tier failed with a working brain idle).
            _got = _tr([l.get("text", "") for l in script], _vlang,
                       budget=150)
            if not (_got and len(_got) == len(script)) and len(script) > 2:
                # Chunked retry, same bounded law: halves race at 60s each.
                # Long batches merge (8 in, 3 out — the documented disease);
                # halves validate cleanly. Single level only: a failing half
                # falls through to the gate, never into recursion. Worst
                # added cost 2min; typical case already won above.
                _texts = [l.get("text", "") for l in script]
                _mid = len(_texts) // 2
                _a = _tr(_texts[:_mid], _vlang, budget=60)
                _b = _tr(_texts[_mid:], _vlang, budget=60)
                if _a and _b and len(_a) + len(_b) == len(script):
                    _got = _a + _b
                    print(f"   Translation chunked 2x{len(_a)}/{len(_b)} "
                          f"({_vlang}).")
            if not (_got and len(_got) == len(script)) and len(script) > 2:
                # Pair-wise last tier: size ladder proven live (1-2 lines
                # pass, 4+ merge/fail under storm). 2-line races at 30s
                # each — an 8-line script costs <=2min here. Winners BANK
                # across rounds (proven 10/16: one VALID pair discarded
                # because its sibling failed — all-or-nothing burned a
                # win). Up to 3 rounds over missing chunks only, then the
                # gate fires honestly; translation stays bounded overall.
                _texts = [l.get("text", "") for l in script]
                _bank: dict = {}
                for _round in range(3):
                    _missing = []
                    for _s in range(0, len(_texts), 2):
                        try:
                            if all(_k in _bank for _k in range(
                                    _s, min(_s + 2, len(_texts)))):
                                continue
                            _missing.append(_s)
                        except Exception:  # noqa: BLE001
                            continue
                    if not _missing:
                        break
                    for _s in _missing:
                        try:
                            _pr = _tr(_texts[_s:_s + 2], _vlang,
                                      budget=30)
                            if _pr and len(_pr) == len(
                                    _texts[_s:_s + 2]):
                                for _k, _v in zip(
                                        range(_s, _s + len(_pr)), _pr):
                                    _bank[_k] = _v
                        except Exception:  # noqa: BLE001
                            continue
                if len(_bank) == len(script):
                    _got = [_bank[_i] for _i in range(len(script))]
                    print(f"   Translation pair-wise banked "
                          f"{len(_got) // 2}x2 ({_vlang}).")
            if not (_got and len(_got) == len(script)):
                # Fourth tier: Groq two-pass (plain translate, then a
                # diacritics-only pass). Proven live end-to-end when the
                # race, chunks and pairs all fail the same storm. Two
                # capped calls, same validation, receipted win.
                try:
                    from script_ai import translate_groq_twopass as _tr2
                    _t2 = _tr2([l.get("text", "") for l in script],
                               _vlang)
                    if _t2 and len(_t2) == len(script):
                        _got = _t2
                        print(f"   Translation Groq two-pass ({_vlang}).")
                except Exception:  # noqa: BLE001
                    pass
            if not (_got and len(_got) == len(script)):
                # Fifth tier: the same two-pass shape on the OTHER vendor.
                # Measured 2026-11-04 (Arabic ship attempt #2) the ladder ran
                # out at tier four because only Groq could vocalize Arabic:
                # three Groq 429s in one minute dropped the edition and the
                # render aborted, while the plain half of earlier tiers had
                # already been thrown away for having no vowels. One vendor's
                # rate window must not be the whole foreign edition.
                try:
                    from script_ai import translate_gemini_twopass as _tr5
                    _t5 = _tr5([l.get("text", "") for l in script], _vlang)
                    if _t5 and len(_t5) == len(script):
                        _got = _t5
                        print(f"   Translation Gemini two-pass ({_vlang}).")
                except Exception:  # noqa: BLE001
                    pass
            _off_t = lines_in_tongue(_got or [], _vlang,
                                     [l.get("text", "") for l in script])
            if _got and len(_got) == len(script) and _off_t:
                # A brain that "translated" by repeating the English is not
                # a win — it is the accent-reading robot this whole lane
                # exists to refuse, and it arrives with the right line
                # count, so every shape check above waves it through. Drop
                # the answer and let the doors below decide: the retry
                # tiers already ran, the gate halts, or the owner's explicit
                # VOICE_FALLBACK speaks English on purpose.
                print(f"   Translation refused — {_vlang} voice was handed "
                      f"English back ({_off_t!r}).")
                _got = None
            if _got and len(_got) == len(script):
                for _l, _t in zip(script, _got):
                    # Stash the English original: the post-merge gate
                    # judges intent (hook/proof/chain) in English and
                    # tongue-match in the rendered language (proven
                    # 10/16: English-calibrated teeth failed an Arabic
                    # render on every tooth). Extra key is inert to
                    # captions/cuts consumers (all .get("text")).
                    try:
                        if "_en" not in _l:
                            _l["_en"] = str(_l.get("text", ""))
                    except Exception:  # noqa: BLE001
                        pass
                    _l["text"] = _t
                print(f"   Script translated to {_LN[_vlang]} for "
                      f"{primary_voice} (voice speaks only its language).")
                for _i, _t in enumerate(_got):
                    print(f"     [translated{_i}] {_t[:90]}")
            elif _GO():
                raise RuntimeError(
                    f"AR_GEMINI_ONLY is set and Gemini is storming — "
                    f"render aborted before a second burns. Nothing "
                    f"uploaded, no quota spent. Retry when the storm "
                    f"passes; local brains were deliberately not used.")
            else:
                import os as _osV
                if (_osV.getenv("VOICE_FALLBACK", "") or "").strip().lower() in (
                        "1", "true", "yes", "on", "allow"):
                    print(f"   WARNING: {primary_voice} needs an {_LN[_vlang]} "
                          f"script but translation is down — "
                          f"VOICE_FALLBACK=allow: rendering in "
                          f"{voice_profile['primary']} (English) by explicit "
                          f"override, not by default.")
                    primary_voice = voice_profile["primary"]
                else:
                    # Say WHICH brains are spent and when they reopen.
                    # "translation is down" is true but useless at 05:00;
                    # "Gemini's free key gives 20 requests a day, back at
                    # 09:52" is a plan (measured 2026-11-03).
                    _qn = ""
                    try:
                        from script_ai import quota_note as _qnf
                        _qn = _qnf()
                    except Exception:  # noqa: BLE001
                        _qn = ""
                    raise RuntimeError(
                        f"{primary_voice} needs an {_LN[_vlang]} script but "
                        f"translation is down — refusing the English "
                        f"substitution. A wrong-language video is worse than "
                        f"no video. "
                        + (f"Brains on duty: {_qn}. " if _qn else "")
                        + f"Retry when translation recovers, or set "
                        f"VOICE_FALLBACK=allow to render in "
                        f"{voice_profile['primary']} (English) explicitly. "
                        f"Nothing uploaded, no quota spent.")
    except RuntimeError:
        raise  # gate aborts above: must kill the render, never swallow
    except Exception as _e:  # noqa: BLE001
        # Translation subsystem itself faulted (bad import, helper crash).
        # English requests never enter the block above, so they are
        # unaffected; a requested non-English voice can no longer prove
        # language match, so it halts instead of risking a wrong-language
        # render in silence.
        print(f"   WARNING: translation subsystem fault ({_e}) — "
              f"proceeding without translation.")
        if _vlang != "en":
            raise RuntimeError(
                f"Translation subsystem fault ({_e}): cannot verify the "
                f"script matches {primary_voice}. Halting instead of "
                f"risking a wrong-language video.")

    out_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(out_dir, exist_ok=True)

    temp_files = []
    # Exact per-line durations -> timings sidecar keeps captions locked to VO.
    # Each line owns its speech plus intra-sentence breaths and trailing gap.
    line_durations: List[float] = []
    ensure_silence_asset()
    gap_dur = probe_audio_duration(SILENCE_GAP_MP3) if os.path.exists(SILENCE_GAP_MP3) else 0.25
    breath_dur = probe_audio_duration(SILENCE_MP3) if os.path.exists(SILENCE_MP3) else 0.15

    # ---- synthesize all sentences concurrently (edge-tts is network-bound) ----
    # MEGA-III: rate dice KILLED. Prosody table + deterministic swing/lean
    # only — fixed values until the voice-retention join writes the rules.
    # (The old random drift is gone; delivery character now comes from the
    # section prosody that the join can actually measure.)
    g_rate = 0
    g_pitch = 0
    jobs = []  # (line_idx, sent_idx, sentence, rate, pitch, volume, path)
    for i, line in enumerate(script):
        section = line.get("section", "step")
        prosody = SECTION_PROSODY.get(section, SECTION_PROSODY["step"])
        # Deterministic swing (even pushes, odd eases) + lean-in on
        # numbers/money. Same input = same voice, every render.
        for s_i, _raw in enumerate(split_sentences(line["text"]) or [line["text"]]):
            # Speak-smart: ears get words in the voice's own tongue
            # ("per"/"and"/"versus" stay English-only), eyes keep symbols
            # via captions (built from line text elsewhere).
            sent = speak_local(_raw, _vlang)
            # Lean-in emphasis: sentences carrying numbers/money slow down
            # and lift — the voice "points" at the payoff like a person would.
            lean = bool(re.search(r"[\d$€£%]", sent))
            swing = 2 if (s_i % 2 == 0) else -2
            jobs.append((
                i, s_i, sent,
                _shift_rate(prosody["rate"], g_rate
                            + swing + (-3 if lean else 0)),
                _shift_pitch(prosody["pitch"], g_pitch
                             + (2 if lean else 0)),
                prosody["volume"],
                f"{output_path}.part_{i}_{s_i}.mp3",
            ))

    # Kokoro local neural voice: one call per LINE, two lanes (onnxruntime
    # inference is thread-safe, but this box is one CPU away from thrash —
    # run-lock law: a second render already proved 7x-slow death. Two lanes
    # halve the ~60-110s sequential cost without inviting it back). Falls
    # back to Edge automatically when the model can't load (no internet for
    # first download, etc.) — a missing upgrade never kills a video.
    # Per-line wait_for: model.create has NO timeout of its own (ffmpeg
    # caps itself at 120s inside), so a hung inference can't eat the stage
    # budget in silence — it fails with the line number attached.
    _is_kokoro = primary_voice in KOKORO_VOICES
    _is_eleven = (primary_voice == "eleven-arabic")
    _is_gemini = primary_voice in GEMINI_IDS
    _is_xtts = (primary_voice == "xtts-arabic")
    _voice_fell_back = False
    # True once every file in `jobs` is already on disk -- the cloud gather
    # below must not re-speak audio the local engine already made.
    _jobs_done = False
    if _is_kokoro:
        print(f"   Kokoro voice: rendering {len(script)} lines locally "
              f"(2 lanes)...")
        # Sentence-level calls, like Edge: a mid-line period inside one
        # model call breathes ~0.5s (measured). Split sentences get a
        # controlled 0.15s breath asset instead — human, every time.
        _kjobs = []
        for i, line in enumerate(script):
            for s_i, _sent in enumerate(
                    split_sentences(line["text"]) or [line["text"]]):
                _kjobs.append((i, s_i, speak_words(_sent), "", "", "",
                               f"{output_path}.part_{i}_{s_i}.mp3"))
        # Measured on this laptop 2026-11-06, 04:12, nothing else running:
        # the FIRST TWO lines took 233s each because both lanes paid the
        # ONNX model load at once; every later line took 34-48s. The ceiling
        # was 180s, so a cold start killed the whole voiceover -- twice in a
        # row, on two different clicks, and the log said only "Kokoro failed".
        # So: load the model once, alone, before the lanes open; keep a
        # ceiling, but above the real worst case; and let one slow sentence
        # ask again by itself instead of cancelling its seven siblings.
        KOKORO_LINE_CEILING_SEC = 420.0
        _kvoice = KOKORO_VOICES[primary_voice]
        _k_warm_err = None
        try:
            await asyncio.wait_for(asyncio.to_thread(_kokoro_model),
                                   timeout=300)
        except Exception as _ew:  # noqa: BLE001
            _k_warm_err = _ew
        _k_failed = []
        if _k_warm_err is None:
            _ksem = asyncio.Semaphore(2)

            async def _kokoro_guarded(_i, _s_i, _sent, _path):
                async with _ksem:
                    print(f"   Kokoro line {_i + 1}/{len(script)} "
                          f"sent {_s_i + 1}...")
                    await asyncio.wait_for(
                        asyncio.to_thread(synth_kokoro_line, _sent, _path,
                                          _kvoice),
                        timeout=KOKORO_LINE_CEILING_SEC)
            _kres = await asyncio.gather(
                *(_kokoro_guarded(i, s_i, sent, path)
                  for i, s_i, sent, _r, _p, _v, path in _kjobs),
                return_exceptions=True)
            for _j, _r in zip(_kjobs, _kres):
                if isinstance(_r, BaseException):
                    _k_failed.append(_j)
            # Second pass, one lane at a time, no sibling stealing the CPU.
            for (_i, _s_i, _sent, _r0, _p0, _v0, _path) in list(_k_failed):
                try:
                    print(f"   Kokoro line {_i + 1}/{len(script)} sent "
                          f"{_s_i + 1} was refused the first time -- asking "
                          "it again alone.")
                    await asyncio.wait_for(
                        asyncio.to_thread(synth_kokoro_line, _sent, _path,
                                          _kvoice),
                        timeout=KOKORO_LINE_CEILING_SEC * 2)
                    _k_failed.remove((_i, _s_i, _sent, _r0, _p0, _v0, _path))
                except Exception as _e2:  # noqa: BLE001
                    print(f"   Kokoro line {_i + 1} sent {_s_i + 1} failed "
                          f"twice ({type(_e2).__name__}).")
        else:
            _k_failed = list(_kjobs)
        if not _k_failed:
            jobs = _kjobs
            _jobs_done = True
        else:
            # The reason goes out with the record: a bare `str(e)` is often
            # empty -- MemoryError and asyncio timeouts carry no message --
            # and an empty reason made "Kokoro failed ()" unfixable for one
            # whole click (2026-11-06).
            _kerr = _k_warm_err or RuntimeError(
                f"{len(_k_failed)} of {len(_kjobs)} sentences refused twice")
            print(f"   Kokoro failed "
                  f"({len(_k_failed)}/{len(_kjobs)} sentences, "
                  f"{type(_kerr).__name__}: {_kerr}) — falling back to "
                  "another voice.")
            _is_kokoro = False
            _voice_fell_back = True
            try:
                import traceback as _tbK
                (_BASE / "output" / ".kokoro_fail.txt").write_text(
                    "".join(_tbK.format_exception(type(_kerr), _kerr,
                                                  _kerr.__traceback__))[:4000],
                    encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass
            try:
                from failreceipt import emit as _emitR
                _emitR("kokoro",
                       f"{type(_kerr).__name__}: {str(_kerr)[:100]}"[:120],
                       "edge-voice", -1.0)
            except Exception:  # noqa: BLE001
                pass
            # Sentences that already rendered are sitting on disk as the
            # video's real voice. Losing one of them used to throw away all
            # of them and re-render the whole video through a cloud voice
            # the account may not even own (measured 2026-11-06: the "backup"
            # was the word kokoro-heart handed to Edge, which can only say
            # Invalid voice). So keep the audio that exists and ask the last
            # resort for the missing lines only.
            if _k_warm_err is None and len(_k_failed) < len(_kjobs):
                _still_missing = []
                for _job in _k_failed:
                    _path = _job[6]
                    try:
                        await asyncio.wait_for(
                            asyncio.to_thread(_gtts_fallback, _job[2], _path,
                                              _vlang), timeout=90)
                        print(f"   Kokoro line {_job[0] + 1} sent "
                              f"{_job[1] + 1} recovered on the flat "
                              "last-resort voice.")
                    except Exception as _ef:  # noqa: BLE001
                        print(f"   Last-resort voice also failed line "
                              f"{_job[0] + 1} sent {_job[1] + 1} "
                              f"({type(_ef).__name__}).")
                        _still_missing.append(_job)
                if not _still_missing:
                    jobs = _kjobs
                    _jobs_done = True
    if _is_gemini and not gemini_ready():
        # A voice the screen offers and the key cannot speak is the B43
        # mistake wearing a different hat: the owner picks a person and a
        # different person answers. So the whole video is handed to the same
        # tongue on the lane that needs no key, in words, before line 1.
        _fb0 = GEMINI_VOICES[primary_voice][1]
        print(f"   Free cloud voice is not available on this machine (no "
              f"GEMINI_API_KEY) — this whole video speaks on {_fb0}, the "
              "same language without a key.")
        primary_voice = _fb0
        _is_gemini = False
    if _is_gemini:
        # The free cloud lane, sentence by sentence, at the measured 3-a-
        # minute ceiling. A 22-sentence voiceover therefore costs ~7 minutes
        # of waiting: that is what "free" buys with wall clock instead of
        # with quality, and it is why the parts are cached like every other
        # lane (a repair round re-speaks nothing).
        # When the lane stops answering the video does NOT park and does NOT
        # change language: the remaining sentences go to the same tongue on
        # Edge (B42's law -- a claim and a sound must agree), and the swap is
        # printed and filed so nobody hears two narrators and wonders.
        _gt = GEMINI_VOICES[primary_voice][0]
        _gfb = GEMINI_VOICES[primary_voice][1]
        print(f"   Free cloud voice: {len(jobs)} sentences on "
              f"{GEMINI_TTS_MODEL} (~{GEMINI_TTS_GAP:.0f}s apart)...")
        _g_stop = None
        for _gi, _job in enumerate(jobs):
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(synth_gemini_line, _job[2], _job[6],
                                      primary_voice, _gi),
                    timeout=GEMINI_SENTENCE_CEILING_SEC)
                print(f"   Free cloud line {_gi + 1}/{len(jobs)}.")
            except Exception as _ge:  # noqa: BLE001
                _g_stop = _ge
                break
        if _g_stop is None:
            _jobs_done = True
        else:
            _why = str(_g_stop).replace("\n", " ")[:170]
            print(f"   Free cloud voice stopped with {len(jobs) - _gi} "
                  f"sentence(s) left: {_why}")
            print(f"   The rest of this video speaks {_gt} on {_gfb} "
                  "(same language, different person).")
            try:
                from failreceipt import emit as _emitG
                _emitG("gemini_tts", _why[:120],
                       f"{_gt} edition finished on {_gfb}", -1.0)
            except Exception:  # noqa: BLE001
                pass
            primary_voice = _gfb
            _is_gemini = False
    if _is_eleven:
        # ElevenLabs Arabic: line-level, SEQUENTIAL. 3 lanes were tried and
        # the free tier answered 429 concurrent_limit_exceeded mid-render —
        # proven live. Sequential costs ~83s for 8 lines (measured) and the
        # quota ledger still guards the monthly cap. Missing key / spent
        # quota / API down aborts LOUDLY — an Arabic video with English
        # audio is worse than no video.
        # A/B Voice Rotation: one arm of the voice pool per video, chosen
        # below from the output name (never per line).
        # A/B rotation is ONE voice per VIDEO — that is what the pool is
        # documented for. Passing the line index (the old call, which crashed
        # on an arity mismatch and never ran a note) would hand the viewer a
        # different narrator every sentence. crc32 of the output name keeps a
        # topic on the same arm and spreads a batch across the pool.
        import zlib as _zlE
        _eleven_sticky_reset()
        _e_vix = _zlE.crc32(str(output_path).encode("utf-8")) % \
            max(1, len(_eleven_pool()))
        print("   ElevenLabs Arabic: rendering "
              f"{len(script)} lines (Multilingual-v2, voice arm "
              f"{_e_vix})...")
        _ejobs = [(i, 0, speak_local(line["text"], _vlang), "", "", "",
                   f"{output_path}.part_{i}.mp3") for i, line in enumerate(script)]

        async def _eleven_one(_i, _sent, _path):
            print(f"   Eleven line {_i + 1}/{len(_ejobs)}...")
            await asyncio.to_thread(synth_eleven_line, _sent, _path, _i,
                                    _e_vix)

        _esem = asyncio.Semaphore(1)
        try:
            async def _eleven_guarded(_i, _sent, _path):
                async with _esem:
                    await _eleven_one(_i, _sent, _path)
            await asyncio.gather(*(_eleven_guarded(i, s, p)
                                   for i, _, s, _, _, _, p in _ejobs))
        except Exception:
            for _, _, _, _, _, _, _cp in _ejobs:
                try:
                    if os.path.exists(_cp):
                        os.remove(_cp)
                except Exception:  # noqa: BLE001
                    pass
            # Q-2 cap-hit alarm: quota dying mid-video files a loud
            # receipt (which line, how far) and the voiceover parks --
            # never a half-voiced video slipping through quietly.
            try:
                from failreceipt import emit as _emitE
                _emitE("elevenlabs", "cap-hit or outage mid-video",
                       "voiceover parked, no partial audio kept", -1.0)
            except Exception:  # noqa: BLE001
                pass
            raise
        jobs = _ejobs
    if _is_xtts:
        # JOJO local voice: line-level, sequential (model is heavy).
        # Personal use only (model license) — enforced by availability,
        # which is false on machines without the stack.
        print("   JOJO local voice: rendering "
              f"{len(script)} lines on this machine...")
        _xjobs = [(i, 0, speak_local(line["text"], _vlang), "", "", "",
                   f"{output_path}.part_{i}.mp3") for i, line in enumerate(script)]
        for i, _, sent, _r, _p, _v, path in _xjobs:
            print(f"   JOJO line {i + 1}/{len(_xjobs)}...")
            await asyncio.to_thread(synth_xtts_line, sent, path, _vlang,
                                    primary_voice)
        jobs = _xjobs

    sem = asyncio.Semaphore(6)
    _done = {"n": 0}
    _total_jobs = len(jobs)
    _marks = {"25": False, "50": False, "75": False}

    async def _one(sent, voice, rate, pitch, volume, path):
        async with sem:
            await synth_with_retry(sent, voice, rate, pitch, volume, path,
                                   lang=VOICE_LANG.get(voice, "en"))
        # Synth progress: milestones at 25/50/75/100. Cancel rides the
        # pipeline STOP between videos (a mid-sentence kill leaves orphans;
        # the orphan sweep above already cleans them).
        try:
            _done["n"] += 1
            if _total_jobs:
                _pc = int(100 * _done["n"] / _total_jobs)
                for _m, _th in (("25", 25), ("50", 50), ("75", 75)):
                    if _pc >= _th and not _marks[_m]:
                        _marks[_m] = True
                        print(f"   Synth {_pc}% "
                              f"({_done['n']}/{_total_jobs})...")
        except Exception:  # noqa: BLE001
            pass

    try:
        if not _jobs_done and not _is_kokoro and not _is_eleven \
                and not _is_xtts:
            await asyncio.gather(*(_one(s, primary_voice, r, p, v, path)
                                   for _, _, s, r, p, v, path in jobs))
    except Exception:
        # don't leave orphan part files behind on failure
        for _, _, _, _, _, _, path in jobs:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:  # noqa: BLE001
                pass
        raise
    # Trim model padding off every part BEFORE duration math: probed
    # durations below are then trimmed truth, captions stay locked, and
    # the concat check still binds. One pass, never fatal.
    try:
        _seen = set()
        for _, _, _, _, _, _, path in jobs:
            try:
                if path not in _seen and os.path.exists(path):
                    _seen.add(path)
                    _trim_part_silence(path)
            except Exception as _e:  # noqa: BLE001
                # One untrimmed part keeps ~0.5s padding: captions drift on
                # exactly this line. Named, not silent.
                print(f"   WARNING: trim skipped, captions may drift here: "
                      f"{path} ({_e})")
                continue
    except Exception as _e:  # noqa: BLE001
        print(f"   WARNING: trim pass aborted ({_e}) — padding stays in.")
    by_line: dict[int, list[str]] = {}
    for i, _, _, _, _, _, path in jobs:
        by_line.setdefault(i, []).append(path)
    # Kokoro/Eleven/XTTS lines are single parts: no phantom breaths in
    # the math, or captions drift from audio (durations must equal
    # sounding audio). Kokoro is sentence-split above, so it counts real
    # sentences like Edge.
    n_sent = ({i: 1 for i, _ in enumerate(script)}
              if (_is_eleven or _is_xtts) else
              {i: len(split_sentences(line["text"]) or [line["text"]])
               for i, line in enumerate(script)})

    _estimated_lines: list = []  # probe-failed lines riding estimates
    for i, line in enumerate(script):
        line_parts = by_line.get(i, [])
        seq: List[str] = []
        for k, p in enumerate(line_parts):
            seq.append(p)
            if k < len(line_parts) - 1 and os.path.exists(SILENCE_MP3):
                seq.append(SILENCE_MP3)  # breath between sentences
        temp_files.extend(seq)

        dur = sum(probe_audio_duration(p) for p in line_parts)
        if dur <= 0:  # probe failed: HOLD the line for review AND keep
            # captions advancing on estimate. The estimate is flagged in
            # the sidecar + receipted (review queue) — never silent.
            dur = max(1.0, len(line["text"].split()) * 0.35)
            try:
                _estimated_lines.append(i)
            except Exception:  # noqa: BLE001
                pass
        dur += breath_dur * max(0, n_sent.get(i, 1) - 1)
        # One dramatic beat after the hook; everywhere else keeps momentum.
        gap_n = 2 if line.get("section") == "hook" else 1
        if i < len(script) - 1 and os.path.exists(SILENCE_GAP_MP3):
            for _ in range(gap_n):
                temp_files.append(SILENCE_GAP_MP3)
            dur += gap_dur * gap_n
        line_durations.append(dur)

    _concat_mp3s_ffmpeg(temp_files, output_path)

    # Timings HOLD: estimated lines go to the review queue (receipt +
    # sidecar flag). The VO ships on estimate; the flag ships with it.
    if _estimated_lines:
        try:
            from failreceipt import emit as _emitT
            _emitT("tts-timings",
                   f"{len(_estimated_lines)} line(s) estimated, probe "
                   f"failed: {str(_estimated_lines)[:80]}",
                   "VO to review queue (failreceipts)", -1.0)
        except Exception:  # noqa: BLE001
            pass

    # Fail fast at the true culprit: concatenated length must match the parts.
    final_dur = probe_audio_duration(output_path)
    expected = sum(line_durations)
    if abs(final_dur - expected) > 3.0:
        raise RuntimeError(
            f"Concat truncated audio ({final_dur:.1f}s vs {expected:.1f}s of parts).")

    for tf in temp_files:
        if tf not in (SILENCE_MP3, SILENCE_GAP_MP3):  # shared beds must survive
            try:
                os.remove(tf)
            except OSError:
                pass

    # timings sidecar: exact caption windows, no guessing downstream.
    # D-10 provenance: which voice actually rendered (fallback label
    # rides with the audio so outcomes never misattribute retention).
    try:
        import json as _json
        with open(output_path + ".timings.json", "w") as f:
            _json.dump(
                {"lines": [
                    {"text": line["text"], "section": line.get("section", ""),
                     "duration": d} for line, d in zip(script, line_durations)
                ],
                 "voice_requested": str(primary_voice),
                 "voice_fell_back": bool(_voice_fell_back),
                 "timings_estimated": list(_estimated_lines),
                 "rate_pitch": ("pinned +0%/+0Hz (XTTS deterministic)"
                                if _is_xtts else
                                "fixed prosody (dice killed MEGA-III)")},
                f, indent=2,
            )
    except Exception as e:
        print(f"  Timings sidecar skipped ({e})")

    return output_path

def _concat_mp3s_ffmpeg(input_paths: List[str], output_path: str):
    list_file = f"{output_path}.concat.txt"
    with open(list_file, 'w') as f:
        for p in input_paths:
            # Absolute forward-slash paths: backslashes act as escapes in
            # concat scripts and relative entries resolve against the list
            # file's dir. Either mistake silently truncates the output.
            abs_p = os.path.abspath(p).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{abs_p}'\n")

    # Re-encode (not -c copy): parts and silence beds have different MP3
    # parameters, and copy-concat yields broken durations/headers.
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", list_file, "-c:a", "libmp3lame", "-b:a", "128k", output_path
    ]
    result = _run(cmd, timeout=300)
    
    try:
        os.remove(list_file)
    except OSError:
        pass
    
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg concat failed: {result.stderr}")

async def generate_audio_with_background(
    script: list,
    output_path: str,
    niche: str = "finance",
    voice_override: Optional[str] = None,
    bg_volume: float = 0.12
):
    niche = (niche or "finance").lower()
    out_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(out_dir, exist_ok=True)

    temp_main = f"{output_path}.main.mp3"
    await generate_audio(script, temp_main, niche, voice_override)

    bg_path = BACKGROUND_MUSIC.get(niche, BACKGROUND_MUSIC["default"])
    if bg_volume <= 0 or not os.path.exists(bg_path):
        import shutil
        shutil.copy2(temp_main, output_path)
    else:
        db_reduction = 20 * math.log10(max(bg_volume, 0.01))
        cmd = [
            "ffmpeg", "-y",
            "-i", temp_main,
            "-stream_loop", "-1", "-i", bg_path,
            "-filter_complex", f"[1:a]volume={db_reduction}dB[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "[aout]", "-c:a", "libmp3lame", "-b:a", "192k",
            "-shortest", output_path
        ]
        result = _run(cmd, timeout=600)
        if result.returncode != 0:
            print(f"Background mix failed, using voice only: {result.stderr}")
            import shutil
            shutil.copy2(temp_main, output_path)
    
    try:
        os.remove(temp_main)
    except OSError:
        pass

    # propagate exact timings sidecar (mixing with -shortest keeps VO length)
    try:
        import shutil as _sh
        sidecar = temp_main + ".timings.json"
        if os.path.exists(sidecar):
            _sh.copy2(sidecar, output_path + ".timings.json")
            os.remove(sidecar)
    except Exception:
        pass

    return output_path

def ensure_silence_asset():
    os.makedirs(os.path.dirname(SILENCE_MP3), exist_ok=True)
    for path, dur in ((SILENCE_MP3, 0.15), (SILENCE_GAP_MP3, 0.25)):
        if not os.path.exists(path):
            cmd = [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-t", str(dur), "-c:a", "libmp3lame", "-b:a", "128k", path
            ]
            _run(cmd, timeout=30)


async def preview_voice(voice: str, out_path: str) -> str:
    """Render a short sample so the user can hear a voice before committing.

    Instant when cached (per-voice audio cache). Non-English voices
    preview a translated sample — hearing them read English proves
    nothing (the pets-video trap). Translation races all brains on a
    25s budget; when everything is down it RAISES plain-English
    instead of accent-reading (a lying preview is worse than none).
    """
    import shutil as _sh7
    out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_dir, exist_ok=True)
    _safe = "".join(c if c.isalnum() else "_" for c in (voice or "x"))
    # v3 cache: v2 files were baked by a lane that never checked what it was
    # about to speak, and the Spanish one on this machine holds English
    # (measured 2026-11-07). A preview cache is only honest next to the
    # exact words it speaks, so every cache now owns a text sidecar.
    _cache = os.path.join(out_dir, f".voice_preview_{_safe}_v3.mp3")
    _cache_txt = os.path.join(out_dir, f".voice_preview_{_safe}_v3.txt")
    # XTTS already has a content-addressed per-line cache keyed by its real
    # model artifacts and speaker. A second voice-id-only preview cache could
    # replay stale audio after either changes, so XTTS bypasses this side cache.
    _use_preview_cache = voice != XTTS_AR_VOICE_ID
    try:
        if (_use_preview_cache and os.path.exists(_cache)
                and os.path.getsize(_cache) > 1000):
            _spoken = ""
            try:
                if os.path.exists(_cache_txt):
                    _spoken = open(_cache_txt,
                                   encoding="utf-8").read().strip()
            except Exception:  # noqa: BLE001
                _spoken = ""
            _vlang0 = VOICE_LANG.get(voice, "en")
            if _spoken and not lines_in_tongue([_spoken], _vlang0):
                _sh7.copy2(_cache, out_path)
                return out_path
    except Exception:  # noqa: BLE001
        pass
    if voice == "eleven-arabic" and not eleven_arabic_ready():
        raise RuntimeError(ELEVEN_NO_KEY)
    # The words every voice is judged on. It used to be "Stop trying to make
    # money with generic AI prompts..." -- the owner's words: "it is really
    # stupid to start all our vids by 'stop trying to'". Measured, his videos
    # do not open that way (3 command openers in 77 renders: 2 real videos
    # and one test folder); the sentence
    # he kept hearing was this demo line, which the Preview button speaks and
    # the audition clips re-used. A demo has to show what a voice is for: a
    # number, a name inside the sentence, and one clean clause -- none of
    # which a foreign tongue can fake by echoing English.
    sample = ("A first flip on Facebook Marketplace takes two weekends "
              "and $40, not another course.")
    try:
        _vlang = VOICE_LANG.get(voice, "en")
        if _vlang != "en":
            _txt_cache = os.path.join(
                out_dir, f".preview_text_{_vlang}.txt")
            _got = None
            try:
                if (os.path.exists(_txt_cache)
                        and os.path.getsize(_txt_cache) > 10):
                    _t0 = open(_txt_cache, encoding="utf-8").read().strip()
                    # The file's name promises a language; its contents used
                    # to be trusted on faith. This machine's
                    # .preview_text_es.txt was the English sample, and the
                    # button that reads it is the one the owner pressed.
                    if not _t0:
                        _got = None
                    elif not lines_in_tongue([_t0], _vlang):
                        _got = [_t0]
                    else:
                        # Healed, not carried: the wrong-language text is
                        # deleted here so the next brain asks fresh and
                        # nothing on this disk speaks for a language it is
                        # not. The lie stays in the log, not in the cache.
                        print(f"   Preview text cache for {_vlang} was not "
                              f"{_vlang} ({_t0[:40]!r}) — discarded.")
                        os.remove(_txt_cache)
            except Exception:  # noqa: BLE001
                _got = None
            if not _got:
                from script_ai import translate_fast as _trf
                _got = _trf([sample], _vlang, budget=25)
                if _got and lines_in_tongue([_got[0]], _vlang, [sample]):
                    print(f"   Preview refused: the {_vlang} answer came "
                          f"back in English.")
                    _got = None
                if _got:
                    try:
                        open(_txt_cache, "w",
                             encoding="utf-8").write(_got[0])
                    except Exception:  # noqa: BLE001
                        pass
            if not _got:
                raise RuntimeError(
                    f"preview needs one {_vlang} translation and every "
                    "brain either is down or answered in English — which a "
                    "voice that claims another language must not speak. "
                    "Retry in a minute, or preview an English voice now.")
            sample = _got[0]
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"preview failed: {e}")
    if voice in KOKORO_VOICES:
        await asyncio.to_thread(synth_kokoro_line, speak_words(sample),
                                out_path, KOKORO_VOICES[voice])
    elif voice == "xtts-arabic":
        # JOJO local voice preview. Unavailable stack RAISES honestly
        # (needs Python < 3.12 + packages + reference).
        # The sample is already Arabic by the time this branch runs — the
        # block above translated it for the voice's own language, and this
        # used to translate it a second time, so the local mouth was handed
        # a translation of a translation (the register the owner hears as
        # "not true to what it is supposed to say").
        if lines_in_tongue([sample], "ar"):
            raise RuntimeError(
                "preview needs one Arabic translation and every brain "
                "either is down or answered in English. Retry in a minute, "
                "or preview an English voice now.")
        # Same deterministic, artifact-aware wrapper as full renders. Calling
        # jojo_voice directly bypassed fixed seeding and the per-line cache.
        await asyncio.to_thread(synth_xtts_line, sample, out_path, "ar", voice)
    elif voice == "eleven-arabic":
        # Eleven gate: missing key / spent quota / API down RAISES here.
        # Routing Arabic through the Edge path would accent-read (pets
        # trap) or gTTS-fallback in English — both lies. Never.
        await asyncio.to_thread(synth_eleven_line, sample, out_path)
    elif voice in GEMINI_IDS:
        # The Preview button is the one place the owner hears a voice before
        # a render spends ten minutes on it, and this lane is the slowest
        # voice the app can speak (3 sentences a minute). A cold preview is
        # therefore ONE sentence plus one wait, never a queue of ten.
        if not gemini_ready():
            raise RuntimeError(
                "The free cloud voice needs a Gemini key and this machine "
                "has none in .env. Pick an (offline) or (internet) voice, "
                "or add GEMINI_API_KEY.")
        _one_sent = (split_sentences(sample) or [sample])[0]
        print("   Free cloud preview: one sentence, up to a minute of "
              "waiting (the free tier allows 3 a minute).")
        await asyncio.to_thread(synth_gemini_line, _one_sent, out_path,
                                voice, 0)
    else:
        await synth_with_retry(sample, voice, "+4%", "+2Hz", "+4%", out_path,
                               lang=VOICE_LANG.get(voice, "en"))
    try:
        if _use_preview_cache:
            _sh7.copy2(out_path, _cache)
            with open(_cache_txt, "w", encoding="utf-8") as _sf:
                _sf.write(sample)
    except Exception:  # noqa: BLE001
        pass
    return out_path

if __name__ == "__main__":
    ensure_silence_asset()
    
    test_script = [
        {"text": "Stop trying to make money with generic AI prompts.", "section": "hook"},
        {"text": "The real money is in the AI Agency model.", "section": "hook"},
        {"text": "Here is the 3-step blueprint to start one today.", "section": "method"},
        {"text": "Step 1: Pick a boring business with a terrible website.", "section": "step"},
        {"text": "Step 2: Build them an AI lead system in 24 hours.", "section": "step"},
        {"text": "Step 3: Charge a monthly retainer for managing it.", "section": "step"},
        {"text": "One client went from 2 to 47 leads per month.", "section": "proof"},
        {"text": "Comment SYSTEM below for my exact tools.", "section": "cta"}
    ]
    
    asyncio.run(generate_audio_with_background(
        test_script,
        str(_BASE / "assets" / "audio" / "test_production.mp3"),
        niche="finance"
    ))
    print("Test audio generated with prosody and background music.")