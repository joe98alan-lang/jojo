"""Arabic captions must be joined, ordered, wrapped, and visibly timed.

The legacy libass probe still has string-level coverage for old callers.
Production Arabic is proved with real one-frame ffmpeg pixels through drawtext;
no video is rendered and every frame lives in a temporary directory.
"""
import atexit
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

import video_engine as ve  # noqa: E402
import imageio_ffmpeg  # noqa: E402
from PIL import Image  # noqa: E402

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

FAILS = []
TMP_DIR = tempfile.TemporaryDirectory(prefix="rtlcap_")
TMP = TMP_DIR.name
atexit.register(TMP_DIR.cleanup)


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        FAILS.append(name)


_capability = subprocess.run([FFMPEG, "-hide_banner", "-h", "filter=drawtext"],
                             capture_output=True, text=True, timeout=60)
check("the production ffmpeg can shape Arabic text",
      _capability.returncode == 0
      and "text_shaping" in (_capability.stdout + _capability.stderr))

AR = [{"text": "خدمة دعم GoDaddy على مدار الساعة", "keyword": "x",
       "section": "hook", "keywords": []}]
EN = [{"text": "Stop trying to make money with generic prompts",
       "keyword": "x", "section": "hook", "keywords": ["money"]}]


def _dialogues(script, probe, watermark=None):
    ve._BIDI_CACHE.clear()
    ve._rtl_paints_logical = lambda: probe
    p = os.path.join(TMP, f"probe_{probe}.ass")
    ve.render_captions_ass(script, [3.0], p, watermark=watermark)
    with open(p, encoding="utf-8-sig") as f:
        return f.read()


def _caption_text(raw):
    out = []
    for ln in raw.splitlines():
        if not ln.startswith("Dialogue:"):
            continue
        fields = ln.split(",", 9)
        if len(fields) < 10 or fields[3] != "JOJO":
            continue
        if "\\an9\\pos(985,150)" in fields[9]:
            continue
        out.append(fields[9])
    return out


def _words(text):
    import re
    return re.sub(r"\{[^}]*\}", "", text).split()


def _burn_filter(filter_text, name, at=0.8, size=(1080, 300)):
    path = os.path.join(TMP, name + ".png")
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i",
           f"color=c=0x222222:s={size[0]}x{size[1]}:r=30",
           "-vf", filter_text, "-ss", f"{at:.3f}", "-frames:v", "1", path]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode or not os.path.isfile(path):
        raise RuntimeError((result.stderr or result.stdout or "no frame")[-500:])
    return path


def _textfile(text, name):
    path = os.path.join(TMP, name + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def _pixels(path):
    return Image.open(path).convert("RGB")


def _ink_columns(img, threshold=128, merge=12):
    px = img.load()
    columns = []
    for x in range(img.width):
        columns.append(any(max(px[x, y]) > threshold
                           for y in range(0, img.height, 2)))
    runs = []
    for x, ink in enumerate(columns):
        if not ink:
            continue
        if runs and x - runs[-1][1] <= merge:
            runs[-1] = (runs[-1][0], x + 1)
        else:
            runs.append((x, x + 1))
    return runs


def _ink_box(img):
    px = img.load()
    points = [(x, y) for y in range(img.height) for x in range(img.width)
              if max(px[x, y]) > 100]
    if not points:
        return None
    return (min(x for x, _ in points), min(y for _, y in points),
            max(x for x, _ in points), max(y for _, y in points))


def _brightness(img):
    px = img.load()
    return sum(max(px[x, y]) for y in range(img.height)
               for x in range(img.width)) / (img.width * img.height)


# Legacy fallback: word order only, never a claim that glyphs are joined.
_raw = _dialogues(AR, True)
_line = _caption_text(_raw)
check("legacy arabic line rendered", bool(_line), _line[:1])
_words1 = _words(_line[0])
check("brand name moved to the left end in legacy RTL order",
      _words1[0] == "GODADDY", _words1)
check("legacy reversal preserves word strings, not glyph shaping",
      _words1[-1] == "خدمة", _words1)
_w2 = _words(_caption_text(_dialogues(AR, False))[0])
check("a bidi-correct legacy renderer is left alone",
      _w2[0] == "خدمة" and "GODADDY" in _w2, _w2)
_w3 = _words(_caption_text(_dialogues(AR, None))[0])
check("a failed legacy probe changes nothing", _w3[0] == "خدمة", _w3)
for _probe in (True, False, None):
    _we = _words(_caption_text(_dialogues(EN, _probe))[0])
    check(f"english untouched with probe={_probe}", _we[0] == "STOP", _we)
_raw5 = _dialogues(EN, True)
check("english power word keeps its colour tag",
      "{\\c&H7FFF00&}MONEY{\\c&HFFFFFF&}" in _raw5.replace("  ", " "))
check("english captions carry fade and upward pop tags",
      "\\fad(60,60)" in _raw5 and "\\move(540," in _raw5
      and "\\fscx104" in _raw5)
_raw6 = _dialogues(AR, True, watermark="@jojo")
check("brand stamp not reversed", all(
    "JOJO STUDIO" in ln for ln in _raw6.splitlines()
    if ln.startswith("Dialogue:") and ",JOJOBRAND," in ln))
check("watermark handle not reversed", all(
    ln.rstrip().endswith("@jojo") for ln in _raw6.splitlines()
    if "\\an9\\pos(985,150)" in ln))

# Production path: no libass probe and no Arabic ASS dialogue events.
def _unexpected_probe():
    raise AssertionError("production Arabic must not use the legacy probe")


ve._rtl_paints_logical = _unexpected_probe
_ass = os.path.join(TMP, "production.ass")
_plan = ve.build_arabic_caption_plan(AR, [3.0], _ass)
ve.render_captions_ass(AR, [3.0], _ass, watermark="@jojo",
                       arabic_drawtext=_plan)
with open(_ass, encoding="utf-8-sig") as f:
    _prod_ass = f.read()
check("production Arabic is routed out of ASS into drawtext",
      len(_plan) == 2 and "خدمة" not in _prod_ass, _plan)
_filter = ve._arabic_drawtext_filter(_plan[0])
check("production Arabic enables HarfBuzz shaping",
      "text_shaping=1" in _filter and "expansion=none" in _filter)
check("production Arabic has timed fade, rise, and visibility",
      all(tag in _filter for tag in (":alpha=", ":y=", ":enable=")))

# Real pixels: one connected service word versus the same unshaped word.
_service = _textfile("خدمة", "service")
_base = (f"drawtext=fontfile='{ve._ass_filter_path(ve._arabic_font()[0])}'"
         ":textfile='%s':expansion=none:fontsize=90:fontcolor=white"
         ":x=(w-text_w)/2:y=90")
_shaped = _burn_filter(_base % ve._ass_filter_path(_service) + ":text_shaping=1",
                       "service_shaped", size=(540, 300))
_unshaped = _burn_filter(_base % ve._ass_filter_path(_service) + ":text_shaping=0",
                         "service_unshaped", size=(540, 300))
_shaped_groups = _ink_columns(_pixels(_shaped), merge=8)
_unshaped_groups = _ink_columns(_pixels(_unshaped), merge=8)
check("real drawtext pixels join Arabic letters",
      bool(_shaped_groups) and len(_shaped_groups) < len(_unshaped_groups),
      (len(_shaped_groups), len(_unshaped_groups)))

# Real pixels: three isolated Arabic letters must paint right-to-left.
_widths = {}
for _name, _char in (("alef", "أ"), ("beh", "ب"), ("jim", "ج")):
    _file = _textfile(_char, _name)
    _frame = _burn_filter(_base % ve._ass_filter_path(_file) + ":text_shaping=1",
                          _name, size=(540, 300))
    _groups = _ink_columns(_pixels(_frame), merge=8)
    _widths[_name] = max((end - start for start, end in _groups), default=0)
_mixed_file = _textfile("أ ب ج", "mixed")
_mixed_frame = _burn_filter(_base % ve._ass_filter_path(_mixed_file) + ":text_shaping=1",
                            "mixed", size=(540, 300))
_mixed_widths = [end - start for start, end in
                 _ink_columns(_pixels(_mixed_frame), merge=8)]
_order = [min(_widths, key=lambda key: abs(_widths[key] - width))
          for width in _mixed_widths]
check("real drawtext pixels preserve Arabic reading order",
      _order == ["jim", "beh", "alef"], (_order, _widths, _mixed_widths))

# Wrapping may shrink type but may not discard words or split diacritics away.
_long = "ممكن تكسب فلوس من أوضة فاضية وتنشرها على إير بي إن بي في عشر دقايق " * 3
_wrapped, _size = ve._wrap_arabic_caption(_long, *ve._arabic_font())
check("long Arabic wraps without dropping words",
      " ".join(_wrapped).split() == _long.split() and len(_wrapped) <= 6,
      (len(_wrapped), _size))
_token = "م" * 200
_token_lines, _ = ve._wrap_arabic_caption(_token, *ve._arabic_font())
check("an overlong Arabic token is split instead of clipped",
      "".join(_token_lines) == _token and len(_token_lines) > 1,
      len(_token_lines))
_marked = "قَطَعَ الطَّرِيقَ بِسُرْعَةٍ"
_marked_lines, _ = ve._wrap_arabic_caption(_marked, *ve._arabic_font())
check("Arabic wrapping preserves every tashkeel mark",
      "".join(_marked_lines).replace(" ", "") == _marked.replace(" ", ""))

# Real pixels: early caption is higher and dimmer than its settled frame.
_motion_plan = ve.build_arabic_caption_plan(
    [{"text": "خدمة دعم GoDaddy"}], [1.2], os.path.join(TMP, "motion.ass"))
_motion_plan[0]["y"] = 90
_motion_filter = ve._arabic_drawtext_filter(_motion_plan[0])
_early_img = _pixels(_burn_filter(_motion_filter, "motion_early", at=0.05,
                                  size=(1080, 300)))
_late_img = _pixels(_burn_filter(_motion_filter, "motion_late", at=0.8,
                                 size=(1080, 300)))
_early_box, _late_box = _ink_box(_early_img), _ink_box(_late_img)
check("real caption pixels rise and fade into place",
      _early_box and _late_box and _early_box[1] < _late_box[1]
      and _brightness(_early_img) < _brightness(_late_img),
      (_early_box, _late_box, _brightness(_early_img), _brightness(_late_img)))

print("FAILURES:", FAILS if FAILS else "none — Arabic is joined, ordered, wrapped, and timed")
sys.exit(1 if FAILS else 0)
