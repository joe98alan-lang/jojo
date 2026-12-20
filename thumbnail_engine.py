"""Click-magnet thumbnails: sharpest-frame grab + bold money-style typography.

The plate follows the source: a portrait Short gets a portrait plate, a
landscape video a 1280x720 one, and the type is fitted to the plate it lands on.
"""
import os
import re
from proc import run as _run
from pathlib import Path
from typing import List, Optional

_BASE = Path(__file__).resolve().parent
_bundled = _BASE / "assets" / "fonts" / "Anton-Regular.ttf"
FONT_PATH = str(_bundled) if _bundled.exists() else "C:/Windows/Fonts/Anton-Regular.ttf"

FILLER = {"the", "a", "an", "to", "in", "for", "of", "on", "how", "with",
          "2026", "2025", "my", "your", "this", "that", "from"}


def punchy_title(title: str, max_words: int = 3) -> List[str]:
    """Compress 'The AI Agency Blueprint 2026: $0-$10k/Mo' -> ['$0-$10K/MO', 'AI AGENCY'].

    Viewers read digits first: money/number leads, core follows. Max 3+1
    words — tiny feed thumbnails can't carry sentences.
    """
    money = re.findall(r"\$[\d.,]+[kKmM]?(?:\s*-\s*\$?[\d.,]+[kKmM]?)?(?:/mo)?",
                       title, flags=re.IGNORECASE)
    words = re.findall(r"[A-Za-z$][\w$/-]*", title)
    keep = [w for w in words if w.lower() not in FILLER and not w.startswith("$")]
    core = " ".join(keep[:max_words]).upper() or title.upper()[:24]
    lines = []
    if money:
        lines.append(money[0].upper())
    lines.append(core)
    return lines[:2]


def plate_size(video_path: str) -> tuple:
    """The plate follows the source. A 9:16 Short gets a portrait plate.

    Measured 2026-12-16 on the shipped Atlantis Short: grab_frame forced
    scale=1280:720 on every video whatever it was, so a 1080x1920 frame was
    squashed 3.2x into a landscape band, and the headline -- centered on the
    canvas the code assumed rather than the one it got -- ran off both edges
    and printed "TLANTIS LAUNCHES ORB". Never raises; unknown geometry falls
    back to the old landscape plate.
    """
    try:
        r = _run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height",
             "-of", "default=noprint_wrappers=1:nokey=1", video_path],
            timeout=20)
        _n = [int(x) for x in re.findall(r"\d+", (r.stdout or "").strip())][:2]
        if len(_n) == 2 and all(_n):
            return (1080, 1920) if _n[1] > _n[0] else (1280, 720)
    except Exception:  # noqa: BLE001
        pass
    return (1280, 720)


def _fit_headline(draw, line: str, max_w: int, sizes, max_lines: int,
                  stroke: int = 6):
    """(font, lines) for one headline: wrap first, shrink only if that fails.

    Measured 2026-12-16 on a portrait plate: "ATLANTIS LAUNCHES TO ORBIT" is 26
    characters, and the shrink-to-fit ladder cut it to 78px on a 1080x1920 canvas
    -- 4% of the frame -- which the audit itself calls "type too small for feed".
    A portrait plate has room for three short lines and no room for one long one,
    so the ladder tries the biggest type that wraps inside the plate. Returns the
    narrowest ladder rung even if it still overflows; _fit_width is the floor.
    Never raises.
    """
    try:
        from PIL import ImageFont
        words_all = str(line).split()
        fallback = (None, [str(line)])
        for _size in sizes:
            try:
                font = ImageFont.truetype(FONT_PATH, int(_size))
            except Exception:  # noqa: BLE001
                return fallback
            words, lines, cur = list(words_all), [], ""
            for _w in words:
                _try = (cur + " " + _w).strip()
                _bb = draw.textbbox((0, 0), _try, font=font,
                                    stroke_width=stroke)
                if cur and (_bb[2] - _bb[0]) > max_w:
                    lines.append(cur)
                    cur = _w
                else:
                    cur = _try
            if cur:
                lines.append(cur)
            # A wrap that eats words is not a wrap, it is a rewrite of the
            # headline: "ATLANTIS LAUNCHES TO ORBIT" came back as "ATLANTIS".
            # Say "no" and let the caller shrink the whole line instead.
            if len(" ".join(lines).split()) < len(words_all):
                return fallback
            lines = lines[:max_lines]
            if lines and all(
                    (draw.textbbox((0, 0), _l, font=font,
                                   stroke_width=stroke)[2]
                     - draw.textbbox((0, 0), _l, font=font,
                                     stroke_width=stroke)[0]) <= max_w
                    for _l in lines):
                return font, lines
        return fallback
    except Exception:  # noqa: BLE001
        return None, [str(line)]


def _fit_width(draw, line: str, font, max_w: int, floor: int = 64):
    """Shrink a thumbnail line until it fits the plate.

    Type that leaves the canvas is not bold, it is a typo: the O-3 big-type law
    assumed 150px keeps three words inside the plate, and "ATLANTIS LAUNCHES
    ORBIT" is 22 characters of Anton at 150px, which is wider than any plate the
    engine builds. The ladder keeps the type as big as the plate allows and
    never lets a glyph fall off the edge. Never raises.
    """
    try:
        from PIL import ImageFont
        _size = int(getattr(font, "size", 0) or 0)
        while _size > floor:
            _bb = draw.textbbox((0, 0), line, font=font, stroke_width=6)
            if (_bb[2] - _bb[0]) <= max_w:
                return font
            _size = int(_size * 0.88)
            try:
                font = ImageFont.truetype(FONT_PATH, _size)
            except Exception:  # noqa: BLE001
                return font
        return font
    except Exception:  # noqa: BLE001
        return font


def grab_frame(video_path: str, out_path: str, at_ratio: float = 0.3) -> str:
    dur = 10.0
    try:
        r = _run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", video_path],
            timeout=20)
        dur = float(r.stdout.strip())
    except Exception:  # noqa: BLE001
        pass
    t = max(1.0, dur * at_ratio)
    # pick the sharpest frame in a 3s window (blur detection)
    _W, _H = plate_size(video_path)
    cmd = ["ffmpeg", "-y", "-ss", f"{t:.1f}", "-t", "3", "-i", video_path,
           "-vf", f"select='not(mod(n\\,12))',"
                  f"scale={_W}:{_H}:force_original_aspect_ratio=increase,"
                  f"crop={_W}:{_H}", "-fps_mode", "passthrough",
           os.path.join(os.path.dirname(out_path), "_thumb_%02d.png")]
    _run(cmd, timeout=300)
    cands = sorted(Path(os.path.dirname(out_path)).glob("_thumb_*.png"))
    best, best_score = None, -1.0
    try:
        from PIL import Image, ImageFilter
        for c in cands:
            img = Image.open(c).convert("L").filter(ImageFilter.FIND_EDGES)
            import statistics
            px = list(img.getdata())[::97]
            score = statistics.pvariance(px) if len(px) > 1 else 0
            if score > best_score:
                best, best_score = c, score
    except Exception:  # noqa: BLE001
        pass
    chosen = str(best) if best else (str(cands[0]) if cands else None)
    if not chosen:
        raise RuntimeError("No frames extracted for thumbnail.")
    os.replace(chosen, out_path)
    for c in cands:
        try:
            if str(c) != out_path:
                os.remove(c)
        except Exception:  # noqa: BLE001
            pass
    return out_path


def _vignette(img):
    from PIL import Image, ImageDraw
    w, h = img.size
    vig = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(vig)
    d.ellipse([-w // 3, -h // 3, w + w // 3, h + h // 3], fill=255)
    from PIL import ImageFilter
    vig = vig.filter(ImageFilter.GaussianBlur(120))
    black = Image.new("RGB", (w, h), (0, 0, 0))
    from PIL import Image as I
    return I.composite(img, black, vig)


def _read_band(h: int) -> int:
    """The slice of the plate the eye reads as "the headline".

    Type starts at 3.1% of the plate height and two lines of Anton at 150 add
    roughly a quarter of the frame, so the audit has to look at the same region
    the designer painted into -- never a fixed 340 rows, which on a 1920 portrait
    plate stops below the first line.
    """
    return min(h, max(240, int(round(h * 0.47))))


def _shade_band(h: int) -> int:
    """How tall the headline band is, as a share of the plate it lands on.

    320px was written when every plate was 720 tall: 44% of the frame. On a
    1920 portrait plate the same constant covered only the first line, so the
    second line -- which is where the money number usually is -- printed over
    whatever the footage was doing. Measured 2026-12-16 on the shipped Atlantis
    Short: bright type reached y=958 of 1920 while the shade stopped at 320.
    """
    return max(160, int(round(h * 0.44)))


def _top_shade(img):
    from PIL import Image, ImageDraw
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.rectangle([0, 0, img.size[0], _shade_band(img.size[1])],
                fill=(0, 0, 0, 150))
    base = img.convert("RGBA")
    return Image.alpha_composite(base, overlay).convert("RGB")


def render_thumbnail(video_path: str, title: str, out_path: str,
                     style: str = "money", seed_frame: Optional[float] = None) -> str:
    """Styles: 'money' (yellow punch) | 'clean' (white + red bar).
    W-3: seed_frame None used to mean random.uniform(0.25, 0.6) — every
    re-render rolled new dice. Now None means deterministic: the title
    hash picks the ratio, same title = same frame, every time. An
    explicit seed_frame still wins (retester/owner choice). Returns
    out_path; the ACTUAL ratio rides in the meta sidecar (thumb_seed),
    never hidden."""
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance

    if seed_frame is None:
        import hashlib as _hhS
        _h = int(_hhS.sha256(str(title or "").encode(
            "utf-8", "replace")).hexdigest()[:8], 16)
        seed_frame = 0.25 + (_h % 36) / 100.0
    frame = out_path + ".frame.png"
    grab_frame(video_path, frame, at_ratio=seed_frame)
    try:
        with open(out_path + ".seed.json", "w",
                  encoding="utf-8") as _sf:
            import json as _jsS
            _jsS.dump({"style": str(style), "seed_frame": round(
                float(seed_frame), 3)}, _sf)
    except Exception:  # noqa: BLE001
        pass
    img = Image.open(frame).convert("RGB")
    try:
        os.remove(frame)
    except Exception:  # noqa: BLE001
        pass
    img = ImageEnhance.Color(img).enhance(1.25)
    img = ImageEnhance.Contrast(img).enhance(1.08)
    img = _vignette(img)
    img = _top_shade(img)

    d = ImageDraw.Draw(img)
    headlines = punchy_title(title)
    _W, _H = img.size
    _pad = int(_W * 0.06)
    _portrait = _H > _W
    # O-3 big-type law (proven 10/13: single-line thumbs scored "too small for
    # feed" at 120/96 — bright mass under 0.10). A landscape plate keeps the
    # proven 150/112 single rung; a portrait plate is narrower but twice as
    # tall, so it spends the height on wrapped lines instead of paying for the
    # width in shrunken type.
    _sizes = ((170, 150, 132, 116) if _portrait else (150,))
    _max_lines = 3 if _portrait else 1
    y = int(_H * 0.031)
    _budget = 4
    for li, line in enumerate(headlines):
        font, drawn = _fit_headline(d, line, _W - 2 * _pad, _sizes, _max_lines)
        if font is None:
            try:
                font = ImageFont.truetype(FONT_PATH, _sizes[0])
            except Exception:  # noqa: BLE001
                font = ImageFont.load_default()
        if len(drawn) > max(1, _budget):
            # No room for the whole wrap: keep every word on one shrunk line
            # rather than painting half a headline.
            drawn = [line]
        _budget -= len(drawn)
        for sub in drawn:
            _f = _fit_width(d, sub, font, _W - 2 * _pad) or font
            is_money = "$" in sub
            if style == "money":
                color = "#FFD500" if (li == 0 or is_money) else "white"
            else:
                color = "white"
            bbox = d.textbbox((0, 0), sub, font=_f, stroke_width=6)
            x = (_W - (bbox[2] - bbox[0])) // 2
            d.text((x, y), sub, font=_f, fill=color,
                   stroke_width=6, stroke_fill="black")
            y += (bbox[3] - bbox[1]) + max(18, int(_H * 0.009))

    if style == "clean":
        _bw = int(_W * 0.39)
        d.rectangle([(_W - _bw) // 2, y + 6, (_W + _bw) // 2,
                     y + max(22, int(_H * 0.011))], fill="#E62117")

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, quality=92)
    return out_path


def thumbnail_audit(thumb_path: str, title: str = "", niche: str = ""):
    """Viewer-eyed audit: contrast + size + curiosity. Returns (score, issues).

    Tiny feed thumbnails live or die on: bright type on dark ground (0-40),
    type big enough to read at 120px wide (0-35), hook signal in the words
    ($/number/how/free/secret/stop — 0-25; stories use dread words since
    story hooks honestly carry no numbers). Below 55 gets re-rendered in
    the other style and the winner ships. Never raises.
    """
    try:
        from PIL import Image
        import re as _re
        img = Image.open(thumb_path).convert("RGB")
        w, h = img.size
        issues = []
        score = 0
        # contrast: top text band bright pixels vs dark ground. The band is the
        # plate's own headline zone (_shade_band), not a 720-pixel constant: a
        # portrait plate carries its second line far below 340, and measuring
        # only the strip above it called huge type "tiny".
        _band = _read_band(h)
        band = img.crop((0, 0, w, _band)).convert("L")
        px = list(band.getdata())
        # The bright-mass thresholds were tuned by eye on a 1280x340 headline
        # strip. A portrait plate carries the same honest headline in a strip
        # 2.2x the area, so an absolute fraction punished it for being tall:
        # measured 2026-12-16, wrapped 170px Anton on 1080x1920 scored "type too
        # small for feed" while the identical design on 1280x720 passed. Scale the
        # threshold by how much bigger the strip is than the one that was judged.
        _k = max(1.0, (w * _band) / float(1280 * 340))
        _hi, _mid, _lo = 0.06 / _k, 0.03 / _k, 0.10 / _k
        _smid = 0.05 / _k
        bright = sum(1 for p in px if p > 180) / max(1, len(px))
        dark = sum(1 for p in px if p < 90) / max(1, len(px))
        if bright > _hi and dark > 0.25:
            score += 40
        elif bright > _mid:
            score += 22
            issues.append("low text contrast")
        else:
            issues.append("text unreadable (dark/flat)")
        # size: bright mass must be substantial = big type
        if bright > _lo:
            score += 35
        elif bright > _smid:
            score += 20
            issues.append("type too small for feed")
        else:
            issues.append("type tiny at feed size")
        # curiosity: digits/$/hook verbs in the title
        low = (title or "").lower()
        _pat = r"\$|\d|how|free|secret|stop|without|mistake"
        if (niche or "").lower() == "stories":
            _pat += r"|scary|haunted|mystery|legend|warning|unsolved|dark|story|truth"
        hooks = len(_re.findall(_pat, low))
        if hooks >= 2:
            score += 25
        elif hooks == 1:
            score += 12
            issues.append("weak hook words")
        else:
            issues.append("no hook signal ($/number/how)")
        # O-2 2cm test: squint = downscale to 120px wide. Type that
        # survives the bus-stop squint keeps its bright mass; type that
        # dissolves was never legible. Scored inside size (no new
        # tooth — same eye, smaller glass).
        try:
            _small = img.resize((120, int(h * 120 / max(1, w))))
            _spx = list(_small.convert("L").getdata())
            _sbright = sum(1 for p in _spx if p > 180) / max(1, len(_spx))
            if _sbright < 0.03 / max(1.0, (w * h) / float(1280 * 720)):
                issues.append("dissolves at 2cm (squint test)")
                score = max(0, score - 10)
        except Exception:  # noqa: BLE001
            pass
        # O-2 3-word check: punchy_title caps 3+1 by design; verify the
        # render honored it (more words = sentences, not thumbs).
        try:
            _pw = punchy_title(title)
            _nwords = sum(len(str(_l or "").split()) for _l in _pw)
            if _nwords > 4:
                issues.append(f"{_nwords} words on thumb (3 max)")
        except Exception:  # noqa: BLE001
            pass
        # Arabic-specific thumbnail audit
        try:
            import re as _reAR
            _has_ar = bool(_reAR.search(r"[\u0600-\u06FF]", title or ""))
            if _has_ar:
                # Arabic hook patterns (RTL, different signal words)
                _ar_pat = r"\$|\d|كيف|لماذا|ماذا|سر|مخفي|توقف|بدون|خطأ|مجاني|دليل|ثابت|خطوة|نظام|صيغة|مليون|ألف|شهر|أسبوع|يوم"
                _ar_hooks = len(_reAR.findall(_ar_pat, title or ""))
                if _ar_hooks >= 2:
                    score += 20
                elif _ar_hooks == 1:
                    score += 10
                    issues.append("weak Arabic hook")
                else:
                    issues.append("no Arabic hook signal")
                    score = max(0, score - 15)
                # RTL layout check: bright mass should be on RIGHT side for RTL
                try:
                    _right = img.crop((w // 2, 0, w, _band)).convert("L")
                    _left = img.crop((0, 0, w // 2, _band)).convert("L")
                    _rpx = list(_right.getdata())
                    _lpx = list(_left.getdata())
                    _rbright = sum(1 for p in _rpx if p > 180) / max(1, len(_rpx))
                    _lbright = sum(1 for p in _lpx if p > 180) / max(1, len(_lpx))
                    if _rbright < _lbright * 0.8:
                        issues.append("Arabic text mass left-heavy (should be right for RTL)")
                        score = max(0, score - 10)
                except Exception:  # noqa: BLE001
                    pass
                # Arabic font rendering: check for disconnected letters (bad shaping)
                # Heuristic: disconnected glyphs have more edges than shaped text
                try:
                    from PIL import ImageFilter
                    _ar_band = img.crop((0, 0, w, max(100, int(_band * 0.3)))
                                        ).convert("L").filter(ImageFilter.FIND_EDGES)
                    _ar_px = list(_ar_band.getdata())
                    _aredges = sum(1 for p in _ar_px if p > 50) / max(1, len(_ar_px))
                    # Shaped Arabic = connected cursive = fewer edges than disjoint letters
                    # Threshold is heuristic; tweak with real samples
                    if _aredges > 0.35:
                        issues.append("Arabic glyphs may be disconnected (bad shaping)")
                        score = max(0, score - 10)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
        return min(score, 100), issues
    except Exception as e:  # noqa: BLE001
        return 0, [f"audit skipped ({e})"]


def first_frame_audit(video_path: str, cuts: list = None,
                      script: list = None, vo_timings: list = None) -> dict:
    """O-2 scroller first frame: face count (Haar, telemetry — B-roll
    faces vary, never a tooth), first-cut motion (motion beats static,
    always true by construction now), method-in-6s (proof early).
    Returns dict. Never raises."""
    _out = {"faces": -1, "motion": "", "method_6s": False, "note": ""}
    try:
        import cv2 as _cv
        from proc import run as _runF
        import tempfile as _tf
        _tmp = _tf.mktemp(suffix=".png")
        try:
            _runF(["ffmpeg", "-y", "-ss", "0.5", "-i", str(video_path),
                   "-vframes", "1", _tmp], timeout=30)
            _img = _cv.imread(_tmp)
            if _img is not None:
                _gray = _cv.cvtColor(_img, _cv.COLOR_BGR2GRAY)
                # Vendored cascade first (box cv2 ships no data files —
                # proven), cv2 data dir second. SHA pinned in recipe.
                _cas = ""
                try:
                    import os as _oC
                    _vend = str((_BASE / "assets" / "cv" /
                                 "haarcascade_frontalface_default.xml"))
                    if _oC.path.exists(_vend):
                        _cas = _vend
                    elif _oC.path.exists(
                            _cv.data.haarcascades +
                            "haarcascade_frontalface_default.xml"):
                        _cas = (_cv.data.haarcascades +
                                "haarcascade_frontalface_default.xml")
                except Exception:  # noqa: BLE001
                    pass
                if _cas:
                    _det = _cv.CascadeClassifier(_cas)
                    _faces = _det.detectMultiScale(_gray, 1.2, 4)
                    _out["faces"] = int(len(_faces))
                else:
                    _out["note"] = "no haar cascade on box"
            else:
                _out["note"] = "frame grab failed"
        finally:
            try:
                import os as _oF2
                _oF2.remove(_tmp)
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        _out["note"] = f"face check skipped ({e})"
    try:
        _cs = list(cuts or [])
        if _cs:
            _first = _cs[0] if isinstance(_cs[0], dict) else {}
            _out["motion"] = str(_first.get("motion", ""))
    except Exception:  # noqa: BLE001
        pass
    # Method-in-6s from script sections + VO timings (cuts carry no
    # sections; cumulative starts do the same math).
    try:
        _t = 0.0
        for _li, _line in enumerate(script or []):
            try:
                if str((_line or {}).get("section", "")) in (
                        "method", "step") and _t <= 6.0:
                    _out["method_6s"] = True
                    break
                _t += float((vo_timings or [_t + 1])[min(
                    _li, len(vo_timings or [1]) - 1)] or 0)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    return _out


if __name__ == "__main__":
    import glob
    vids = sorted(glob.glob(str(_BASE / "output" / "*_final.mp4")))
    if vids:
        render_thumbnail(vids[-1], "The AI Agency Blueprint 2026: $0-$10k/Mo",
                         str(_BASE / "output" / "sample_thumb_money.png"), "money")
        render_thumbnail(vids[-1], "The AI Agency Blueprint 2026: $0-$10k/Mo",
                         str(_BASE / "output" / "sample_thumb_clean.png"), "clean")
        print("samples written to output/")
    else:
        print("No finished videos yet.")
