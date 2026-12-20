"""B25: a voiceover that starts must finish, and a fallback must be a voice.

Measured 2026-11-06 on two clicks in a row, both after a full script had
already passed every gate:

    Kokoro failed () -- falling back to another voice.
    WARNING: backup voice (en) used for: ... (Invalid voice 'kokoro-heart'.)
    PIPELINE FAILED: TTS failed after 3 tries + backup ... Failed to connect.

Three separate defects were living in those three lines.

1. Cold start. The first two sentences took 233 s each because both lanes
   loaded the ONNX model at the same time; every later sentence took 34-48 s.
   The per-line ceiling was 180 s, so a cold start was a guaranteed death --
   and `asyncio.gather` without `return_exceptions` meant one slow sentence
   cancelled its seven siblings, then the whole video was thrown away.
2. The fallback was not a voice. `kokoro-heart` is a local-engine label;
   handed to edge_tts it answered Invalid voice on all 3 tries of every
   line, so the "backup" burned ~90 s per line on a refusal that could only
   fail, and only then asked gTTS -- which needs the internet the click had.
3. An empty reason. A timeout and a MemoryError raise with no message, so
   `str(e)` was blank and "Kokoro failed ()" told nobody what to fix.

4. 2026-11-07, after the owner called every voiceover trash: an English
   line that loses the internet used to lose its human voice too -- the
   backup was gTTS, a flat robot with no prosody. The backup order is now
   cloud voice -> local Kokoro (English only, no key, no connection) ->
   gTTS. Foreign lines keep going straight to gTTS in their own language,
   because Kokoro has no Egyptian or Hindi mouth and accent-reading a
   foreign line is the pets-video lie.

No network, no model, no ffmpeg here: the lane's own rules are stubbed and
the arithmetic is read off the source the machine actually runs.

Run: python test_voice_coldstart.py
"""
import asyncio
import os
import re
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
os.chdir(BASE)

TMP = Path(tempfile.mkdtemp(prefix="jojo_coldstart_"))
fails = []
_n = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


class _FakeCommunicate:
    """Stands in for edge_tts.Communicate. Records every ask it gets."""

    def __init__(self, text, voice, rate=None, pitch=None, volume=None):
        _asks.append(voice)
        self._voice = voice

    async def save(self, path):
        if _edge_ok:
            Path(path).write_bytes(b"x" * 2000)


def _fake_gtts(text, path, lang="en"):
    _gtts_calls.append((lang, text[:20]))
    if _gtts_writes:
        Path(path).write_bytes(b"y" * 2000)


def _fake_kokoro(text, path, voice="af_heart"):
    """The local mouth: no key, no internet, real prosody. Stubbed because
    loading the model here would be a 20 s test, and the lane's rule is
    about WHO is asked, not about audio bytes."""
    _kokoro_calls.append((voice, text[:20]))
    if _kokoro_writes:
        Path(path).write_bytes(b"z" * 2000)


def _fake_cache_get(key, path, ext=".mp3"):
    return False


def _fake_cache_put(key, path, ext=".mp3"):
    return None


_asks = []
_gtts_calls = []
_kokoro_calls = []
_edge_ok = True
_gtts_writes = True
_kokoro_writes = True

try:
    import tts_engine as te

    _real = (te.edge_tts, te._gtts_fallback, te._voice_cache_get,
             te._voice_cache_put, te.synth_kokoro_line, asyncio.sleep)

    async def _no_wait(_t, *_a, **_k):
        return None

    te._gtts_fallback = _fake_gtts
    te.synth_kokoro_line = _fake_kokoro
    te._voice_cache_get = _fake_cache_get
    te._voice_cache_put = _fake_cache_put
    asyncio.sleep = _no_wait

    print("== a local label has no cloud mouth ==")
    check("the engine knows a Kokoro name is not something Edge can speak",
          te._edge_cannot_speak("kokoro-heart") is True
          and te._edge_cannot_speak("kokoro-michael") is True, "")
    check("and the same is true of the other local-only labels",
          te._edge_cannot_speak("eleven-arabic") is True
          and te._edge_cannot_speak("xtts-arabic") is True, "")
    check("a real Edge voice still passes, so the language lanes keep their "
          "retries",
          te._edge_cannot_speak("es-MX-DaliaNeural") is False
          and te._edge_cannot_speak("ar-EG-SalmaNeural") is False, "")
    check("so does an unknown name we never claimed to own -- better to ask "
          "the cloud once than to silence a line",
          te._edge_cannot_speak("en-US-GuyNeural") is False, "")

    _asks, _gtts_calls, _kokoro_calls = [], [], []
    te.edge_tts = type("m", (), {"Communicate": _FakeCommunicate})
    _edge_ok = False
    try:
        asyncio.run(te.synth_with_retry("Collect 24 bags.", "kokoro-heart",
                                        "+10%", "+1Hz", "+0%",
                                        str(TMP / "a.mp3")))
    except Exception as _e:
        fails.append(f"fallback raised: {_e}")
    check("a Kokoro label asked the cloud engine zero times -- the old code "
          "burned 3 tries on every line", len(_asks) == 0, _asks)
    check("and it went straight to the local mouth, which needs no "
          "connection, instead of a flat robot that does",
          len(_kokoro_calls) == 1 and len(_gtts_calls) == 0,
          (_kokoro_calls, _gtts_calls))

    _asks, _gtts_calls, _kokoro_calls = [], [], []
    _edge_ok = False
    try:
        asyncio.run(te.synth_with_retry("Collect 24 bags.", "es-MX-DaliaNeural",
                                        "+10%", "+1Hz", "+0%",
                                        str(TMP / "b.mp3"), tries=3,
                                        lang="es"))
    except Exception:
        pass
    check("a real Edge voice still gets its three tries before the last "
          "resort", len(_asks) == 3 and len(_gtts_calls) == 1, (_asks,
                                                                 _gtts_calls))
    check("and a Spanish line is backed up in Spanish -- the local mouth "
          "only speaks English, and English-over-foreign is the pets trap",
          _kokoro_calls == [] and _gtts_calls[0][0] == "es",
          (_kokoro_calls, _gtts_calls))
    _asks, _gtts_calls, _kokoro_calls = [], [], []
    _edge_ok = True
    asyncio.run(te.synth_with_retry("Collect 24 bags.", "es-MX-DaliaNeural",
                                    "+10%", "+1Hz", "+0%",
                                    str(TMP / "c.mp3"), tries=3, lang="es"))
    check("and a cloud voice that answers never reaches the flat backup",
          len(_asks) == 1 and len(_gtts_calls) == 0
          and len(_kokoro_calls) == 0, (_asks, _gtts_calls, _kokoro_calls))

    _asks, _gtts_calls, _kokoro_calls = [], [], []
    _edge_ok = False
    _kokoro_writes = False
    try:
        asyncio.run(te.synth_with_retry("Collect 24 bags.",
                                        "en-US-AvaMultilingualNeural",
                                        "+10%", "+1Hz", "+0%",
                                        str(TMP / "e.mp3"), tries=1))
    except Exception as _e:
        fails.append(f"english backup raised: {_e}")
    check("when the internet is gone AND the local mouth writes nothing, "
          "the English line still asks the robot rather than dying",
          len(_kokoro_calls) == 1 and len(_gtts_calls) == 1,
          (_kokoro_calls, _gtts_calls))
    _kokoro_writes = True

    _asks, _gtts_calls, _kokoro_calls = [], [], []
    _edge_ok = False
    _gtts_writes = False
    _lied = ""
    try:
        asyncio.run(te.synth_with_retry("Collect 24 bags.", "es-MX-DaliaNeural",
                                        "+10%", "+1Hz", "+0%",
                                        str(TMP / "d.mp3"), tries=1,
                                        lang="es"))
        _lied = "returned without an audio file"
    except Exception as _eG:
        _lied = f"{type(_eG).__name__}"
    _gtts_writes = True
    check("a last resort that produces no file is refused, not counted as a "
          "spoken line -- 8/8 lines and a silent video used to be the same "
          "result",
          "no audio" in _lied or "RuntimeError" in _lied, _lied)

    print("== the cold start is paid alone, once, before the lanes open ==")
    _src = Path("tts_engine.py").read_text(encoding="utf-8")
    _i = _src.index("if _is_kokoro:")
    _body = _src[_i:_i + 6500]
    check("the model is loaded on its own before any sentence is asked for",
          "asyncio.wait_for(asyncio.to_thread(_kokoro_model)" in _body, "")
    check("so the first two sentences do not both pay the load at once "
          "(measured: 233 s each against a 180 s ceiling)",
          _body.index("_kokoro_model") < _body.index("asyncio.Semaphore(2)"),
          "")
    _ceil = re.search(r"KOKORO_LINE_CEILING_SEC = ([\d.]+)", _src)
    check("the ceiling now sits above the real worst case, not under it",
          _ceil is not None and float(_ceil.group(1)) >= 233.0 * 1.5,
          _ceil.group(1) if _ceil else "missing")
    check("one slow sentence can no longer cancel its siblings",
          "return_exceptions=True" in _body, "")
    check("a sentence that was refused is asked again on a free machine, "
          "with room to think",
          "KOKORO_LINE_CEILING_SEC * 2" in _body, "")

    print("== what survives a partial failure ==")
    check("the reason names the kind of failure, because a timeout has no "
          "message of its own",
          "type(_kerr).__name__" in _body and "_k_warm_err or RuntimeError("
          in _body, "")
    check("the audio the local engine already made is kept: a missing line "
          "is filled by the last resort, not re-rendered from scratch",
          "_still_missing" in _body and "jobs = _kjobs" in _body, "")
    check("and when every line is already on disk the cloud gather is "
          "switched off -- otherwise a repaired video gets a second, "
          "different voice",
          "if not _jobs_done and not _is_kokoro" in _src, "")
    check("the empty-reason bug is closed at the source too: a failed brain "
          "call writes a reason even when the error carries no text",
          "(no message)" in Path("script_ai.py").read_text(encoding="utf-8"),
          "")
finally:
    (te.edge_tts, te._gtts_fallback, te._voice_cache_get,
     te._voice_cache_put, te.synth_kokoro_line,
     asyncio.sleep) = _real
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\nPASS {_n[0] - len(fails)} | SKIP 0 | FAIL {len(fails)}")
if fails:
    print("FAILURES:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("OK   a voiceover that starts finishes, and its backup is a real voice")
