"""Channel art for the channel as it is now: profile picture + banner.

The name is read from content_gen.BRAND_CHANNEL, not typed here, because the
day the channel widened (2026-12-16) the art was still selling "MONEY TIPS" --
a banner nobody can fix from the code path that renames everything else.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
FONT = str(BASE / "assets" / "fonts" / "Anton-Regular.ttf")
BG = (11, 14, 20)
NEON = (0, 255, 127)
GOLD = (255, 213, 0)
# The strapline under the name. "wide" is the promise the picker actually keeps
# now that seventeen lanes reach the shelf, so the art says that and not money.
BRAND_LINE = "STORIES, FACTS, PEOPLE  •  NEW SHORTS DAILY"


def brand_name():
    """The channel's own name, or the fallback it has always had."""
    try:
        from content_gen import BRAND_CHANNEL
        return str(BRAND_CHANNEL or "").strip() or "JOJO"
    except Exception:  # noqa: BLE001
        return "JOJO"



def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def bg_gradient(w, h):
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(0, w + h, 26):
        d.line([(i, 0), (i - h, h)], fill=(255, 255, 255, 6), width=1)
    return img


def centered_text(d, y, text, f, fill, stroke=0):
    bb = d.textbbox((0, 0), text, font=f, stroke_width=stroke)
    x = (d.im.size[0] - (bb[2] - bb[0])) // 2
    d.text((x, y), text, font=f, fill=fill, stroke_width=stroke, stroke_fill="black")
    return y + (bb[3] - bb[1])


def monogram():
    """The mark that goes in the circle: the channel's own initial.

    This was a "$" -- a gold dollar sign inside a neon ring -- which is a
    promise the channel stopped making the day it widened to seventeen lanes.
    The mark now follows BRAND_CHANNEL, so renaming the channel changes the
    art instead of leaving a money sign on a stories channel forever.
    """
    name = brand_name()
    word = name.split()[0] if name.split() else "JOJO"
    return word[:1].upper()


def profile(out):
    S = 800
    img = Image.new("RGB", (S, S), BG)
    d = ImageDraw.Draw(img)
    d.ellipse([40, 40, S - 40, S - 40], outline=NEON, width=14)
    d.ellipse([70, 70, S - 70, S - 70], outline=(255, 255, 255, 40), width=3)
    t = monogram()
    size = 430 if len(t) == 1 else 250
    f = font(size)
    bb = d.textbbox((0, 0), t, font=f)
    d.text(((S - (bb[2] - bb[0])) // 2, 150), t, font=f, fill=GOLD)
    img.save(out)
    return out


def banner(out):
    W, H = 2560, 1440
    img = bg_gradient(W, H)
    d = ImageDraw.Draw(img)
    # All key content lives inside the 423px center band (y 508-931) so it
    # survives desktop/tablet/mobile cropping; TV shows the full canvas.
    # Mobile safe width is 1546px: title sized to fit with margins.
    y = centered_text(d, 545, brand_name().upper(), font(185), "white",
                      stroke=4)
    y = centered_text(d, y + 24, BRAND_LINE, font(78), NEON) + 34
    d.rectangle([W // 2 - 280, y, W // 2 + 280, y + 13], fill=GOLD)
    img.save(out, quality=92)
    return out


if __name__ == "__main__":
    outdir = BASE / "output"
    print(profile(str(outdir / "channel_profile.png")))
    print(banner(str(outdir / "channel_banner.png")))


def finalize_jojo(pic_src: str, banner_src: str, outdir: str, suffix: str = ""):
    """Turn Leonardo exports into upload-ready channel art.

    Profile: square-downscale (face stays centered for the circle crop).
    Banner: 16:9 cover-crop + upscale to 2560x1440 with the channel name
    stamped inside the all-devices safe zone.
    """
    from PIL import Image, ImageDraw, ImageEnhance

    prof = Image.open(pic_src).convert("RGB")
    prof_out = str(Path(outdir) / f"jojo_profile_final{suffix}.png")
    prof.resize((800, 800), Image.LANCZOS).save(prof_out)

    ban = Image.open(banner_src).convert("RGB")
    # Side layout: art lives left (ends x=1180), brand block lives right in
    # clear space (x 1250-2050) so text NEVER touches the face, and the full
    # block survives the mobile center-crop (x 507-2053) and desktop band.
    canvas = Image.new("RGB", (2560, 1440), (11, 14, 20))
    bw, bh = ban.size
    strip_w = int(bh * (1150 / 1440))
    x0 = max(0, (bw - strip_w) // 2)
    strip = ban.crop((x0, 0, x0 + strip_w, bh)).resize((1150, 1440), Image.LANCZOS)
    canvas.paste(strip, (30, 0))
    ban = canvas
    ban = ImageEnhance.Color(ban).enhance(1.08)

    d = ImageDraw.Draw(ban, "RGBA")
    # kill the dead void: faint diagonal texture + a giant ghost monogram
    for i in range(1180, 2560, 34):
        d.line([(i, 0), (i - 500, 1440)], fill=(255, 255, 255, 7), width=1)
    try:
        _ghost = font(300)
    except Exception:
        _ghost = font(100)
    _g = monogram()
    _bb = d.textbbox((0, 0), _g, font=_ghost)
    # centered directly behind the headline: a backdrop, not a floater
    d.text((1720 - (_bb[2] - _bb[0]) // 2, 430), _g, font=_ghost,
           fill=(255, 213, 0, 12))
    cx = 1720
    #d.rectangle([1080, 380, 2520, 1060], fill=(0, 0, 0, 110))

    def _fit(text, start, max_w):
        size = start
        while size > 40:
            f = font(size)
            bb = d.textbbox((0, 0), text, font=f, stroke_width=3)
            if bb[2] - bb[0] <= max_w:
                return f, bb
            size -= 8
        f = font(40)
        return f, d.textbbox((0, 0), text, font=f, stroke_width=3)

    # The name in its own words, wrapped over two lines instead of typed twice:
    # "JOJO MONEY TIPS" was one string and a rename could not reach it.
    _words = [w for w in brand_name().upper().split() if w]
    _l1 = " ".join(_words[:1]) or "JOJO"
    _l2 = " ".join(_words[1:])
    f1, bb1 = _fit(_l1, 210, 760)
    d.text((cx - (bb1[2] - bb1[0]) // 2, 500), _l1, font=f1, fill="white",
           stroke_width=4, stroke_fill="black")
    _y2 = 500 + (bb1[3] - bb1[1]) + 8
    if _l2:
        f2, bb2 = _fit(_l2, 128, 760)
        d.text((cx - (bb2[2] - bb2[0]) // 2, _y2), _l2, font=f2, fill="white",
               stroke_width=4, stroke_fill="black")
        _strap_y = _y2 + (bb2[3] - bb2[1]) + 24
    else:
        _strap_y = _y2
    f3, bb3 = _fit(BRAND_LINE, 62, 760)
    d.text((cx - (bb3[2] - bb3[0]) // 2, _strap_y), BRAND_LINE,
           font=f3, fill=(0, 255, 127))
    d.rectangle([cx - 260, _strap_y + (bb3[3] - bb3[1]) + 22,
                 cx + 260, _strap_y + (bb3[3] - bb3[1]) + 35],
                fill=(255, 213, 0))
    ban_out = str(Path(outdir) / f"jojo_banner_final{suffix}.png")
    ban.save(ban_out, quality=92)
    return prof_out, ban_out
