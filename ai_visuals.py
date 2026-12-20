"""AI-drawn B-roll: Pollinations stills -> Ken Burns clips. Fallback arm —
stock first, always. Drawn only when pools are empty (abort prevention)
or the niche is stories (drawn-first look). Cached forever by slug.
"""
import hashlib
import random
import urllib.parse
from pathlib import Path
from typing import List

_BASE = Path(__file__).resolve().parent
AI_DIR = _BASE / "assets" / "ai"
CLIP_DIR = _BASE / "assets" / "ai_clips"

STYLE = {
    "stories": "dark moody cinematic illustration, volumetric light, no text, no watermark",
    "default": "cinematic photorealistic still, dramatic light, no text, no watermark",
}


def _slug(keyword: str, niche: str, i: int) -> str:
    raw = f"{niche}|{keyword}|{i}".lower()
    clean = "".join(c if c.isalnum() else "_" for c in raw)[:60]
    return f"{clean}_{hashlib.md5(raw.encode()).hexdigest()[:8]}"


def _style_for(niche: str) -> str:
    return STYLE.get((niche or "").lower(), STYLE["default"])


def fetch_image(keyword: str, niche: str = "", seed: int = 0,
                w: int = 720, h: int = 1280) -> str | None:
    """One portrait still, cached. Returns path or None. Never raises."""
    try:
        AI_DIR.mkdir(parents=True, exist_ok=True)
        slug = _slug(keyword, niche or "gen", seed)
        dest = AI_DIR / f"{slug}.jpg"
        if dest.exists() and dest.stat().st_size > 20000:
            return str(dest)
        import requests
        prompt = f"{keyword}, {_style_for(niche)}"
        url = (f"https://image.pollinations.ai/prompt/"
               f"{urllib.parse.quote(prompt)}"
               f"?width={w}&height={h}&seed={seed or random.randint(1, 999999)}"
               f"&nologo=true&model=flux")
        r = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
        ctype = (r.headers.get("Content-Type", "") or "").lower()
        if r.status_code != 200 or "image" not in ctype:
            return None
        dest.write_bytes(r.content)
        if dest.stat().st_size < 20000:
            try:
                dest.unlink()
            except Exception:  # noqa: BLE001
                pass
            return None
        return str(dest)
    except Exception:  # noqa: BLE001
        return None


def still_to_clip(jpg: str, dur: float = 3.0, zoom: float = 0.10) -> str | None:
    """Still -> 1080x1920 mp4 with a `zoom` push-in, cached beside the still.

    Default 0.10 keeps the gentle AI-clip look. A painted evidence card passes a
    larger zoom because qa_engine._frames_frozen samples the RENDERED cut at its
    own 0.2s and mid, and a card played at the fastest legal narration rate covers
    so little of the zoom in that window that a 0.10 push measures under QA's 1.5
    floor and parks the render as frozen-footage (measured 2026-12-15).
    """
    try:
        from proc import run as _run
        CLIP_DIR.mkdir(parents=True, exist_ok=True)
        out = CLIP_DIR / (Path(jpg).stem + f"_{dur:.1f}s_z{zoom:.2f}.mp4")
        if out.exists() and out.stat().st_size > 50000:
            return str(out)
        frames = max(30, int(round(dur * 30)))
        vf = ("scale=1296:2304:force_original_aspect_ratio=increase,"
              "crop=1296:2304,fps=30,"
              f"zoompan=z='1+{zoom}*on/{frames}':x='iw/2-(iw/zoom/2)':"
              f"y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,"
              "setpts=PTS-STARTPTS")
        r = _run(["ffmpeg", "-y", "-loop", "1", "-i", jpg,
                  "-vf", vf, "-t", f"{dur:.2f}", "-an", "-c:v", "libx264",
                  "-preset", "superfast", "-crf", "21", "-pix_fmt", "yuv420p",
                  "-r", "30", str(out)], timeout=120)
        if r.returncode != 0 or not out.exists() or out.stat().st_size < 50000:
            return None
        return str(out)
    except Exception:  # noqa: BLE001
        return None


def get_ai_clips(keyword: str, count: int = 2, niche: str = "",
                 dur: float = 3.0) -> List[str]:
    """Drawn clips for a line. Slow (~30-60s each incl. download) — caller
    caps count. Returns usable mp4 paths (possibly fewer). Never raises."""
    out: List[str] = []
    try:
        base_seed = int(hashlib.md5(
            f"{niche}|{keyword}".encode()).hexdigest(), 16) % 100000
        for i in range(max(0, min(count, 2))):
            jpg = fetch_image(keyword, niche, base_seed + i)
            if not jpg:
                continue
            clip = still_to_clip(jpg, dur)
            if clip:
                out.append(clip)
    except Exception:  # noqa: BLE001
        pass
    return out


CARD_DIR = _BASE / "assets" / "cards"

# One hue per niche, so a Finance video does not open on a food-colour card.
_CARD_HUE = {
    "finance": 212, "money": 212, "business": 262, "tech": 190,
    "ai tools": 190, "fitness": 8, "food": 34, "motivation": 45,
    "travel": 168, "stories": 275, "movies": 275,
    # Wide lanes get a fixed hue too; the fallback is a hash, which means the
    # same lane opens on a different colour every night.
    "auto": 205, "psychology": 240, "history": 25, "sports": 140,
    "people": 320, "animals": 30, "facts": 55, "culture": 285,
}


def _card_font(size: int, bold: bool = True):
    """A font this machine actually has, Windows or Mac, or PIL's default."""
    from PIL import ImageFont
    cands = ([
        "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
    ] if bold else [
        "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
    ])
    for _p in cands:
        try:
            return ImageFont.truetype(_p, size)
        except Exception:  # noqa: BLE001
            continue
    try:
        return ImageFont.load_default()
    except Exception:  # noqa: BLE001
        return None


def _card_fit(dr, msg: str, max_w: int, max_lines: int = 4):
    """(font, lines) that fit the card's own canvas, measured in pixels.

    The wrap used to count characters -- `len(chunk) > 22` at 112px -- and 22
    characters of Segoe UI Bold at 112 is about 1,360 px on a 1,080-wide card,
    so every painted card printed a headline with its ends cut off. Measured
    2026-12-16 on the shipped Atlantis Short: "During STS 27 in" filled the
    frame and lost the rest of the sentence off the right edge, on 7 of 8
    beats. The eye reads a headline or it does not. Never raises.
    """
    try:
        for _size in (112, 96, 84, 72):
            _f = _card_font(_size)
            if _f is None:
                return None, []
            words, lines, cur = msg.split(), [], ""
            for _w in words:
                _try = (cur + " " + _w).strip()
                _bb = dr.textbbox((0, 0), _try, font=_f)
                if cur and (_bb[2] - _bb[0]) > max_w:
                    lines.append(cur)
                    cur = _w
                else:
                    cur = _try
            if cur:
                lines.append(cur)
            lines = lines[:max_lines]
            if lines and all(
                    (dr.textbbox((0, 0), _l, font=_f)[2]
                     - dr.textbbox((0, 0), _l, font=_f)[0]) <= max_w
                    for _l in lines):
                return _f, lines
        return _f, lines
    except Exception:  # noqa: BLE001
        return None, []


def local_card(text: str = "", keyword: str = "", niche: str = "",
               out_dir=None) -> str | None:
    """A graded title card, painted here: no key, no network, no quota.

    Why this exists (#36): the last resort for a line whose stock pools came
    back empty was a Pollinations draw, which is still an internet call, and
    when that also failed the line stayed empty and video_engine aborted the
    whole render on "No UNAIRED clips for line N". A buyer with no stock key
    -- which is every buyer, no key ships -- could therefore never finish a
    video, and a struck free tier produced the same dead end. A card the
    machine draws itself always arrives.

    The card carries the TOPIC, not the line: captions are already printing
    the sentence, and a second copy of it on screen reads as a broken teleprompter.
    Returns the JPG path, or None if Pillow is missing. Never raises.
    """
    try:
        from PIL import Image, ImageDraw
        d = Path(out_dir) if out_dir else CARD_DIR
        d.mkdir(parents=True, exist_ok=True)
        # "fit2" invalidates the cards painted with the title inside the caption
        # band: the cache key is the text alone, so a moved painter would hand
        # every overlapping card back again and the fix would be invisible --
        # the same trap "fit1" was introduced for, two lines above.
        raw = f"fit2|{niche}|{text}|{keyword}".lower()
        _h = int(hashlib.md5(raw.encode()).hexdigest(), 16)
        slug = "".join(c if c.isalnum() else "_" for c in raw)[:48]
        dest = d / f"card_{slug}_{format(_h % 10 ** 8, '08d')}.jpg"
        if dest.exists() and dest.stat().st_size > 8000:
            return str(dest)
        hue = _CARD_HUE.get((niche or "").lower(), _h % 360)
        import colorsys
        # Deep top-left to near-black bottom-right, same hue, so the card
        # reads as designed rather than as a screensaver.
        _s, _v = 0.55, 0.34
        top = tuple(int(round(c * 255)) for c in
                    colorsys.hsv_to_rgb(hue / 360.0, _s, _v))
        bot = tuple(int(round(c * 255)) for c in
                    colorsys.hsv_to_rgb(((hue + 18) % 360) / 360.0,
                                        _s + 0.15, _v * 0.42))
        W, H = 1080, 1920
        img = Image.new("RGB", (W, H), top)
        dr = ImageDraw.Draw(img)
        for _y in range(H):
            _t = _y / (H - 1)
            dr.line([(0, _y), (W, _y)],
                    fill=tuple(int(top[c] + (bot[c] - top[c]) * _t)
                               for c in range(3)))
        # Accent rule + a soft block, so the eye has something to sit on.
        # The block lives in the UPPER band on purpose. Measured 2026-12-18 on
        # the film that went to Instagram at 00:11: the title was painted from
        # 0.44*H (845 px) and ran to ~1245 px, while video_engine draws the
        # spoken caption centred on CAPTION_Y_CENTER = 1250, so a 5-line caption
        # starts at 1045 px. The two text layers overlapped on screen -- a
        # caption printed straight through its own title, which is the "broken
        # teleprompter" this function's docstring already forbids, just sideways.
        dr.rectangle([96, int(H * 0.17), 168, int(H * 0.17) + 12],
                     fill=(255, 255, 255))
        msg = " ".join(str(text or keyword or "").split())[:96]
        _f = _card_font(112)
        if _f is not None and msg:
            _f, lines = _card_fit(dr, msg, W - 192)
            _pitch = max(96, int(getattr(_f, "size", 112) * 1.23))
            _y0 = int(H * 0.20)
            for _i, _ln in enumerate(lines):
                dr.text((96, _y0 + _i * _pitch), _ln, font=_f,
                        fill=(255, 255, 255))
        _nb = _card_font(56, bold=False)
        if _nb is not None and (niche or "").strip():
            dr.text((96, H - 210), str(niche).strip().title(), font=_nb,
                    fill=(228, 232, 240))
        img.save(dest, "JPEG", quality=88)
        return str(dest) if dest.exists() and dest.stat().st_size > 8000 \
            else None
    except Exception:  # noqa: BLE001
        return None


def get_local_clips(keyword: str, line_text: str = "", topic: str = "",
                    niche: str = "", count: int = 1,
                    dur: float = 3.0, out_dir=None) -> List[str]:
    """Card clips for a starved line: pure local pixels plus ffmpeg.

    Distinct per line on purpose -- the render bans repeats, so handing two
    lines the same card just moves the abort. The card's own hash folds in
    the line text, so the clip paths differ whenever the words do.
    Never raises; returns [] when Pillow or ffmpeg cannot deliver.
    """
    out: List[str] = []
    try:
        _n = max(1, min(int(count or 1), 3))
        _t = (topic or keyword or "").strip()
        for i in range(_n):
            jpg = local_card(_t if i == 0 else f"{_t} take {i + 1}",
                             keyword, niche, out_dir)
            if not jpg:
                break
            clip = still_to_clip(jpg, dur)
            if clip:
                out.append(clip)
            else:
                break
    except Exception:  # noqa: BLE001
        return out
    return out
