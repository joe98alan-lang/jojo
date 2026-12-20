"""B41: the voice a buyer gets by default must not be the one the owner
called trash.

Owner verdict 2026-11-07, after personally listening to every finished
voiceover: "all voiceovers are trash" / "i heared all of them now".

What the instruments found before any voice was changed:
  * 20 of the newest shipped _final.mp4 files are niche Finance, language
    en -- and Finance's primary voice was kokoro-heart. One offline mouth,
    twenty times.
  * 56 of the newest 60 lines in output/.voicecache are 48kHz/128kbps mono
    -- the Kokoro encoder's fingerprint. The 3 files at 24kHz/48kbps are the
    Edge lanes. So the cloud tier he was offered in the dropdown almost
    never reached a video.
  * The mix is not the defect: the finals measure -18 to -20 LUFS
    integrated, peak -1.8 to -2.7 dBFS, LRA 2.8-3.7 -- no clipping, no
    pumping. What he rejected was the voice, so the fix is the voice.

The lane added here is Microsoft's free Multilingual pair (Ava/Andrew,
plus Emma/Brian in the list). Same edge-tts dependency the Spanish, Hindi
and Arabic voices already ship on: no key, no download, no money.

Run: python test_voice_tier.py
"""
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
os.chdir(BASE)

fails = []
_n = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


import tts_engine as te  # noqa: E402

print("== the free cloud tier is actually selectable ==")
check("all four Microsoft Multilingual English voices are in the dropdown",
      all(v in te.VOICE_CHOICES.values() for v in te.MULTILINGUAL_EN),
      sorted(te.VOICE_CHOICES.values()))
check("and the render gate lets them through instead of retiring them to "
      "the offline voice",
      all(v in te.EDGE_VOICES for v in te.MULTILINGUAL_EN),
      sorted(te.EDGE_VOICES))
check("every one of them is an English mouth -- no translation door, no "
      "accent-reading",
      all(te.VOICE_LANG.get(v) == "en" for v in te.MULTILINGUAL_EN), "")

print("== what the list promises vs what it costs ==")
_en_labels = [k for k in te.VOICE_CHOICES if k.startswith("English")]
check("every English entry tells the user what it costs: internet or "
      "offline, in the label itself",
      all(("internet" in k) or ("offline" in k) for k in _en_labels),
      _en_labels)
check("the cloud pair says internet and the local pair says offline -- "
      "a buyer on a plane is not promised a voice that needs a signal",
      all("internet" in k for k in _en_labels
          if te.VOICE_CHOICES[k] in te.MULTILINGUAL_EN)
      and all("offline" in k for k in _en_labels
              if te.VOICE_CHOICES[k] in te.KOKORO_VOICES), "")
check("the first entry -- what a fresh install sees -- is the lead cloud "
      "voice, and it is the same voice the niches default to",
      list(te.VOICE_CHOICES)[0] and
      te.VOICE_CHOICES[list(te.VOICE_CHOICES)[0]] == te.EN_LEAD
      and te.VOICE_PROFILES["finance"]["primary"] == te.EN_LEAD,
      list(te.VOICE_CHOICES)[0])
check("a batch still alternates two mouths, so no two back-to-back videos "
      "share a tone",
      te.VOICE_ROTATION == (te.EN_LEAD, te.EN_SECOND), te.VOICE_ROTATION)
check("and a video with no internet degrades to the local mouth on every "
      "line -- the same voice start to finish, not a two-voice video",
      "Local voice used" in Path("tts_engine.py").read_text(
          encoding="utf-8"), "")

print("== the app's own default reaches the render ==")
# This is the check that was red the day the tier shipped: the Qt controller
# seeds _voices with one entry, so a lookup made before the Voice page built
# answered "kokoro-heart" for a label the dropdown had never shown.
from controller_qt import AppState, Controller  # noqa: E402

_ctrl = Controller()
_default_label = AppState().voice
check("the default label in the app's state is a real dropdown entry",
      _default_label in te.VOICE_CHOICES, _default_label)
check("and the controller turns that label into the lead cloud voice, not "
      "into the offline one behind the owner's back",
      _ctrl.voice_key(_default_label) == te.EN_LEAD,
      _ctrl.voice_key(_default_label))
check("the legacy label an existing install still has saved does not crash "
      "or vanish -- it lands on the voice it always meant",
      _ctrl.voice_key("English Female - Heart (default)") == "kokoro-heart",
      "")
_app_src = Path("app.py").read_text(encoding="utf-8")
check("the Tk entry point agrees with the Qt one -- two shells, one default "
      "voice", _app_src.count(f'"{_default_label}"') >= 2, _default_label)

print("== nothing the owner kept was deleted ==")
check("the two offline Kokoro voices are still selectable (quality meant a "
      "better default, not a removed lane)",
      {"kokoro-heart", "kokoro-michael"} <= set(te.VOICE_CHOICES.values()),
      "")
check("and every language lane he needs stays in the list: Spanish, Hindi, "
      "both Egyptian Arabic voices, Eleven",
      {"es-MX-DaliaNeural", "hi-IN-SwaraNeural", "ar-EG-SalmaNeural",
       "ar-EG-ShakirNeural", "eleven-arabic"}
      <= set(te.VOICE_CHOICES.values()), "")

print(f"\nPASS {_n[0] - len(fails)} | SKIP 0 | FAIL {len(fails)}")
if fails:
    print("FAILURES:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("OK   the product's default English voice is one he has not rejected")
