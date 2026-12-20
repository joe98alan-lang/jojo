"""The Preview button must make a sound, inside the app.

Proven 2026-11-07: he clicked Preview on "Arabic Female - Eleven (free
key)" and got nothing but a sentence on screen saying "listen for a sample
shortly". The reason was in the code, not in his machine: app_qt.py called
tts_engine.preview_voice(key) -- one argument, on a function that takes two
and is a coroutine -- so it raised TypeError straight into the log panel
while the hint line promised sound. The Tk interface called it correctly and
then handed the mp3 to open_file(), which opens the OS media player over the
user's own window. Both halves of his complaint: it does not work, and when
it "works" it leaves the product.

These checks are offline and write only into a temporary directory. No audio
is played here: at 3am on his laptop a test that makes a sound is a defect.
"""
import inspect
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append((name, detail))
        print(f"  FAIL {name} :: {detail}")
    else:
        print(f"  ok   {name}")


HERE = os.path.dirname(os.path.abspath(__file__))


def src(name):
    try:
        return open(os.path.join(HERE, name), encoding="utf-8").read()
    except Exception:
        return ""


import voice_player as VP  # noqa: E402

# [1] the arity bug itself. preview_voice takes (voice, out_path); a call
# site that passes one argument is not a preview, it is a TypeError.
from tts_engine import preview_voice as _pv  # noqa: E402

_params = list(inspect.signature(_pv).parameters)
check("preview_voice takes the voice AND a place to write it",
      _params[:2] == ["voice", "out_path"], str(_params))
check("and it is a coroutine, so a caller must run it",
      inspect.iscoroutinefunction(_pv), type(_pv).__name__)

_qt = src("app_qt.py")
# The door is two methods: the click that makes the sample, and the answer it
# puts back on the queue. The old window was a fixed 2600 characters, so it
# measured its own length: when the free cloud lane added a budget line to
# the click, the answer slid out of the window and three true laws went red
# against code that had not broken. Bounded by the methods themselves now --
# and if either is renamed the block comes back empty, which fails loudly
# instead of quietly reading the wrong part of the file.
_m = _qt.find("def _preview_voice")
_n = _qt.find("def _on_preview", _m)
_e = _qt.find("\n    def ", _n + 5) if _n != -1 else -1
_block = _qt[_m:_e] if (_m != -1 and _e > _m) else ""
check("the Qt button passes both arguments",
      "preview_voice(key, out)" in _block, "still the one-argument call")
check("the Qt button runs the coroutine",
      "asyncio.run(preview_voice" in _block, "a coroutine never awaited is silence")
check("the Qt button says where the sound went",
      "preview_q.put" in _block and "No sound:" in _block,
      "a failure that only lands in the log panel is invisible to him")

# [2] no interface may hand the sample to the operating system.
_tk = src("app.py")
_tk_block = _tk[_tk.find("def _preview_work"):][:1600]
check("the Tk preview plays in process too",
      "VP.play(out)" in _tk_block and "open_file(out)" not in _tk_block,
      "open_file opens Groove Music over his window")
check("the player module never calls the OS shell",
      not any(w in src("voice_player.py")
              for w in ("startfile", "open_file", "open_path", "xdg-open")),
      "any one of those leaves the product")

# [3] the contract a UI thread can rely on: it answers, it never raises.
ok, why = VP.play("")
check("a missing sample is a reason, not a crash",
      ok is False and "never created" in why, f"{ok} {why}")
with tempfile.TemporaryDirectory() as _td:
    _tiny = os.path.join(_td, "tiny.mp3")
    open(_tiny, "wb").write(b"x" * 40)
    ok, why = VP.play(_tiny)
    check("an empty sample is refused before it reaches a speaker",
          ok is False and "empty" in why, f"{ok} {why}")
    try:
        VP.stop()
        _stop_err = ""
    except Exception as e:  # noqa: BLE001
        _stop_err = str(e)
    check("stopping when nothing plays is safe", _stop_err == "", _stop_err)
    check("and nothing claims to be playing", VP.is_playing() is False, "")

# [4] the Windows lane really turns mp3 into something winsound can play.
_ff = shutil.which("ffmpeg")
if not _ff:
    print("  note no ffmpeg on this machine; the conversion lane was not run")
else:
    with tempfile.TemporaryDirectory() as _td:
        _mp3 = os.path.join(_td, "sine.mp3")
        subprocess.run([_ff, "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.2",
                        _mp3], check=True, capture_output=True)
        _w1 = VP._wav_for(_mp3)
        check("the sample becomes a wav the app can play",
              os.path.exists(_w1) and os.path.getsize(_w1) > 1000, _w1)
        check("and it is reused while the sample is unchanged",
              VP._wav_for(_mp3) == _w1, "re-converted every click")
        with open(_mp3, "ab") as _f:
            _f.write(b"\0")
        check("a rewritten sample gets a fresh wav, not the old audio",
              VP._wav_for(_mp3) != _w1, "cached by name only")

# [5] the worker thread may not touch a widget: the answer travels by queue.
_ctl = src("controller_qt.py")
check("the controller carries a preview signal",
      "preview = QtCore.Signal(bool, str)" in _ctl, "no way back to the GUI thread")
check("the pump drains it",
      "self.preview_q.get_nowait()" in _ctl and "self.preview.emit(ok, why)" in _ctl,
      "the queue would fill and the button would hang on 'Making it...'")
check("and the Create page listens",
      "self.ctrl.preview.connect(self._on_preview)" in _qt, "unwired signal")

# [6] a voice that cannot answer must answer NOW, not after 25 seconds of
# translation: the keyless Arabic door used to spend the whole budget on a
# sample it could never speak, then say "no key".
import asyncio
import time as _t
from tts_engine import ELEVEN_NO_KEY, eleven_arabic_ready  # noqa: E402

if eleven_arabic_ready():
    print("  note an ElevenLabs key is set here; the keyless door was not run")
else:
    with tempfile.TemporaryDirectory() as _td2:
        _t0 = _t.time()
        try:
            asyncio.run(_pv("eleven-arabic", os.path.join(_td2, "p.mp3")))
            _raised = ""
        except Exception as e:  # noqa: BLE001
            _raised = str(e)
        _spent = _t.time() - _t0
    check("a keyless Arabic voice refuses with the reason a human can act on",
          "ELEVENLABS_API_KEY" in _raised, _raised[:120])
    check("and it refuses without spending the translation budget",
          _spent < 2.0, f"{_spent:.1f}s")

# [7] XTTS preview must use the same deterministic, artifact-aware wrapper as
# a full render. The old direct jojo_voice call bypassed both fixed seeding and
# caching; a voice-id-only preview side cache could then replay stale audio.
import types as _types_preview
import tts_engine as _te_preview

with tempfile.TemporaryDirectory() as _td3:
    _arabic = "تجربة الصوت باللغة العربية"
    open(os.path.join(_td3, ".preview_text_ar.txt"), "w",
         encoding="utf-8").write(_arabic)
    _routed = []
    _direct = []

    def _wrapped(text, path, lang="ar", voice="xtts-arabic"):
        _routed.append((text, lang, voice))
        open(path, "wb").write(b"x" * 4000)

    def _bypassed(*args, **kwargs):
        _direct.append(args)
        raise RuntimeError("preview bypassed the repaired wrapper")

    _fake_jv = _types_preview.ModuleType("jojo_voice")
    _fake_jv.synth_xtts_line = _bypassed
    _real_jv = sys.modules.get("jojo_voice")
    _real_wrapped = _te_preview.synth_xtts_line
    _real_tongue = _te_preview.lines_in_tongue
    sys.modules["jojo_voice"] = _fake_jv
    _te_preview.synth_xtts_line = _wrapped
    _te_preview.lines_in_tongue = lambda lines, lang, src=None: ""
    try:
        _out = os.path.join(_td3, "xtts-preview.mp3")
        asyncio.run(_pv("xtts-arabic", _out))
        asyncio.run(_pv("xtts-arabic", _out))
        check("XTTS preview routes every miss through tts_engine",
              len(_routed) == 2 and not _direct
              and all(call[2] == "xtts-arabic" for call in _routed),
              str(_routed))
        check("XTTS preview has no voice-id-only side cache",
              not os.path.exists(os.path.join(
                  _td3, ".voice_preview_xtts_arabic_v3.mp3")))
    finally:
        _te_preview.synth_xtts_line = _real_wrapped
        _te_preview.lines_in_tongue = _real_tongue
        if _real_jv is None:
            sys.modules.pop("jojo_voice", None)
        else:
            sys.modules["jojo_voice"] = _real_jv

print()
if FAILS:
    print(f"{len(FAILS)} CHECK(S) FAILED")
    sys.exit(1)
print("ALL CHECKS PASS")
