"""A short must not be a product page read aloud.

At 03:37 on 2026-12-17 the ship shift drafted "recycle Dana marking plastic ki
small business ideas" and aired, verbatim, the sentences a DANA marking-machine
vendor wrote to sell its printer:

    Mark those plastic parts using a DANA D9900 printer with 108.3 mm print
    height.  /  Control that DANA printer with a 13.3-inch industrial touch
    computer.  /  That DANA printer system exposes real-time interfaces for line
    integration.

Every existing door LOVED them. Topic coverage was 8/8 because the topic string
echoed itself, `unverified_entities` stayed quiet because the name came from a
page that really exists, specificity scored the millimetres as a concrete number,
and the evidence seal passed because the URL was real. The only thing wrong with
those lines is the genre: they are an advertisement, and nobody subscribed to an
advertisement.

So the law lives in three places and this test checks all three: the detector
(`content_gen.ad_copy`), the excerpt ranking that let the paragraph into the pack
(`research_engine._web_score`), and the door that refuses to voice it
(`main.py`, next to the twin alarm).

Measured against this machine's own 302 persisted narration lines the law refuses
4 -- all four from the DANA page -- so the teeth are narrow on purpose: one
signal is a coincidence, two is a catalogue.

Run: python -X utf8 test_ad_copy.py
"""
import glob
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import content_gen as CG  # noqa: E402
import research_engine as RE  # noqa: E402

_AIR = [
    "Mark those plastic parts using a DANA D9900 printer with 108.3 mm print "
    "height.",
    "Control that DANA printer with a 13.3-inch industrial touch computer.",
    "That DANA printer system exposes real-time interfaces for line integration.",
    "DANA D9900 UV Inkjet Printer \u2014 dual Seiko RC1536 printheads and a "
    "108.3 mm print height for large-format marking.",
]

print("--- the lines that actually aired ---")
for _t in _AIR:
    _bad, _why = CG.ad_copy(_t)
    check("PLANTED: refused as vendor copy: " + _t[:44] + "\u2026", _bad, _why)
check("every refusal names the signal a human would point at",
      all(("spec measurement" in CG.ad_copy(t)[1] or "register" in CG.ad_copy(t)[1]
           or "model number" in CG.ad_copy(t)[1]) for t in _AIR),
      [CG.ad_copy(t)[1] for t in _AIR])

print("--- what it must leave alone ---")
_KEEP = [
    "The Bugatti Chiron uses an 8.0-litre W16 engine making 1,479 horsepower.",
    "He started with a 5,000 rupee loan and a plastic shredder.",
    "This Honda Civic gets 30 miles per gallon on the highway.",
    "The pilot rated the turbulence before the Boeing 777 turned back.",
    "A 200-watt panel charges it in four hours, which is the whole trick.",
    "The F-150 has been in service since 1976.",
    "This NASA report from 1969 still surprises engineers.",
    "The shop was for sale, and he had eight thousand rupees.",
    "NVIDIA's latest software update lifts the Jetson Orin Nano from 40 to 67 "
    "AI TOPs and widens its memory to 102 GB.",
    "Nine of ten buyers return the drill within a month, and the video never "
    "says why.",
    "She sells 400 kg of shredded waste a day at 18 rupees a kilo.",
]
for _t in _KEEP:
    check(f"still narration: {_t[:44]}\u2026", not CG.ad_copy(_t)[0],
          CG.ad_copy(_t)[1])
check("a plain sentence is never refused for nothing",
      CG.ad_copy("") == (False, "") and CG.ad_copy(None) == (False, ""))

print("--- the cost on this machine's own bytes ---")
_lines = []
for _p in (glob.glob(os.path.join(BASE, "output", "*_cuts.json"))
           + glob.glob(os.path.join(BASE, "output", "storyboards", "*.json"))
           + glob.glob(os.path.join(BASE, "output", "*_final.gate.json"))):
    import json
    try:
        _d = json.load(open(_p, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        continue

    def _walk(_o):
        if isinstance(_o, dict):
            for _k, _v in _o.items():
                if _k in ("text", "line", "voiceover", "quote") and \
                        isinstance(_v, str):
                    _lines.append(_v)
                else:
                    _walk(_v)
        elif isinstance(_o, list):
            for _v in _o:
                _walk(_v)

    _walk(_d)
_uniq = list(dict.fromkeys(_lines))
_ref = [t for t in _uniq if CG.ad_copy(t)[0]]
check(f"the law refuses {len(_ref)} of {len(_uniq)} persisted lines, and they "
      "are all the DANA page", len(_ref) <= max(2, len(_uniq) // 50)
      and all("DANA" in t or "RC1536" in t for t in _ref),
      [t[:60] for t in _ref if "DANA" not in t and "RC1536" not in t])

print("--- the pack: a vendor page still teaches, it just does not speak ---")
_TUTORIAL = ("Shredded plastic sells to recyclers for 18 to 24 rupees a kilo, "
             "and one machine clears 400 kg a day.")
_SALES = _AIR[0]
_real_ad = CG.ad_copy
CG.ad_copy = lambda t: (False, "")
_off = RE._web_score(_SALES)
CG.ad_copy = _real_ad
check("PLANTED: the pack's own ranking puts the usable sentence over the "
      "catalogue line", RE._web_score(_TUTORIAL) > RE._web_score(_SALES),
      (RE._web_score(_TUTORIAL), RE._web_score(_SALES)))
check("and the demotion is the ad-copy law itself, not a side effect of the "
      "sentence", _off - RE._web_score(_SALES) == 6, _off)

print("--- the door: it refuses before a single word is voiced ---")
_md = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
_i_door = _md.find("from content_gen import ad_copy_lines as _adlines")
check("PLANTED: the script door raises on vendor copy",
      _i_door > 0 and "raise RuntimeError" in _md[_i_door:_i_door + 900],
      _md[_i_door:_i_door + 90].replace("\n", " "))
check("the alarm is measured, not decorative: it names the line and the reason",
      "read as a vendor's product page" in _md and "_t[:60]" in _md)
check("it sits between coverage and voiceover, where the twin alarm sits",
      _md.find("Topic coverage:") < _i_door < _md.find("[2/6] Generating Voiceover"),
      f"coverage@{_md.find('Topic coverage:')} door@{_i_door} "
      f"vo@{_md.find('[2/6] Generating Voiceover')}")
check("a dark run of the alarm is filed as unknown, never as a pass",
      '_note_dark("script.ad_copy"' in _md)
check("the helper is the same one the detector exports",
      CG.ad_copy_lines([{"text": _SALES}, {"text": _TUTORIAL}])[0][0] == 0
      and len(CG.ad_copy_lines([{"text": _TUTORIAL}])) == 0,
      CG.ad_copy_lines([{"text": _SALES}, {"text": _TUTORIAL}]))

print("\n" + ("AD COPY GREEN" if not fails
              else f"AD COPY RED: {len(fails)} -> {fails[:6]}"))
sys.exit(1 if fails else 0)
