"""A thumbnail is read at 2cm, on the plate its video actually is.

Why this file exists (measured 2026-12-16 on the shipped Atlantis Short): the
thumbnail engine was written when every job was a 1280x720 landscape video, and
every constant still assumed that canvas after the machine started cutting
9:16 Shorts.

  * grab_frame forced scale=1280:720 on a 1080x1920 frame, so the plate was the
    source squashed 3.2x into a landscape band;
  * the headline was centred on the canvas the code assumed rather than the one
    it got, and printed "TLANTIS LAUNCHES ORB" -- glyph ends cut off both sides;
  * a 26-character headline squeezed onto one line came out at 78px on a
    1920-tall plate, which is 4% of the frame, and the audit's own bright-mass
    rule calls that "type too small for feed";
  * the dark shade and the audit band were both fixed pixel heights
    (320 and 340), so on a portrait plate the second headline line was painted
    below the shade and measured outside the band the eye reads.

Seven laws, all checkable offline:

1. the plate follows the source geometry, never a constant;
2. a frame is cropped to fill, not squashed to fit;
3. type that cannot fit is wrapped, and a wrap may never delete a word;
4. shrunk-to-fit is the floor, so no glyph leaves the canvas;
5. the headline zone scales with the plate (a 720 plate keeps today's numbers);
6. the audit measures the zone the type lives in, so big type on a tall plate
   is not reported as tiny;
7. a money-style plate still carries the money line first.

Every check has a plant: the exact known-bad strings and the exact known-bad
geometry are fed to the same code, so deleting a rule cannot turn this green.
"""
import os
import pathlib
import shutil
import sys
import tempfile

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="jojo_thumb_"))
os.environ["JOJO_STATE_DIR"] = str(_TMP)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

FAILS = []
SKIPPED = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + (f"  :: {str(detail)[:120]}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def skip_live(name, why):
    print(f"  skip-live {name} -- {why}")
    SKIPPED.append(name)


def _video(name, w, h, secs=6):
    """A real mp4 at the geometry under test, or None without ffmpeg."""
    if not shutil.which("ffmpeg"):
        return None
    out = _TMP / name
    cmd = ["ffmpeg", "-y", "-f", "lavfi",
           "-i", f"testsrc2=size={w}x{h}:rate=30:duration={secs}",
           "-c:v", "libx264", "-preset", "superfast", "-pix_fmt", "yuv420p",
           str(out)]
    r = subprocess_run(cmd)
    return str(out) if r and out.exists() else None


def subprocess_run(cmd):
    import subprocess
    try:
        return subprocess.run(cmd, capture_output=True, timeout=180).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def main():
    import thumbnail_engine as T

    print("[1] the plate follows the video it was cut from")
    _port = _video("port.mp4", 1080, 1920)
    _land = _video("land.mp4", 1280, 720)
    if not _port or not _land:
        skip_live("plate_size from real files", "ffmpeg not on PATH")
        check("an unreadable video still gets the safe landscape plate",
              T.plate_size(str(_TMP / "nope.mp4")) == (1280, 720))
    else:
        check("PLANTED: a 9:16 Short gets a portrait plate, not a squashed band",
              T.plate_size(_port) == (1080, 1920), T.plate_size(_port))
        check("a landscape video keeps the 1280x720 plate",
              T.plate_size(_land) == (1280, 720), T.plate_size(_land))
        check("a broken path is answered, not raised",
              T.plate_size(str(_TMP / "nope.mp4")) == (1280, 720))

    print("[2] a frame is cropped to fill, never stretched")
    if not _port:
        skip_live("grab_frame fills the plate", "ffmpeg not on PATH")
    else:
        _png = str(_TMP / "grab.png")
        T.grab_frame(_port, _png, at_ratio=0.3)
        from PIL import Image
        with Image.open(_png) as _im:
            check("PLANTED: the grabbed plate is the portrait geometry",
                  _im.size == (1080, 1920), _im.size)
        _src = pathlib.Path(T.__file__).read_text(encoding="utf-8")
        check("and the grab fills by scaling up then cropping, not by squashing",
              "force_original_aspect_ratio=increase" in _src
              and "crop=" in _src, "no cover-crop in grab_frame")

    print("[3] a long headline wraps; it never loses a word")
    from PIL import Image, ImageDraw
    _d = ImageDraw.Draw(Image.new("RGB", (1080, 1920)))
    _maxw = 1080 - 2 * int(1080 * 0.06)
    _long = "ATLANTIS LAUNCHES TO ORBIT"
    _f, _lines = T._fit_headline(_d, _long, _maxw, (170, 150, 132, 116), 3)
    check("PLANTED: every word survives the wrap",
          " ".join(_lines).split() == _long.split(), _lines)
    check("and the wrapped type stays big on a tall plate",
          int(getattr(_f, "size", 0) or 0) >= 132, getattr(_f, "size", None))
    check("no wrapped line leaves the canvas",
          all((_d.textbbox((0, 0), l, font=_f, stroke_width=6)[2]
               - _d.textbbox((0, 0), l, font=_f, stroke_width=6)[0]) <= _maxw
              for l in _lines), _lines)
    _old = T._fit_width(_d, _long,
                        _font(T.FONT_PATH, 150), _maxw)
    check("PLANTED: the shrink ladder alone gave 4%-of-frame type",
          int(getattr(_old, "size", 999) or 999) <= 90,
          f"shrink floor size {getattr(_old, 'size', None)}")

    print("[4] the headline zone scales with the plate")
    check("PLANTED: a 720 plate still gets the old 320/340 zone",
          abs(T._shade_band(720) - 320) <= 8 and abs(T._read_band(720) - 340) <= 8,
          (T._shade_band(720), T._read_band(720)))
    check("and a 1920 plate shades and reads where its type actually sits",
          T._shade_band(1920) >= 800 and T._read_band(1920) >= 800,
          (T._shade_band(1920), T._read_band(1920)))
    check("the band never runs past the plate", T._read_band(240) <= 240
          and T._shade_band(240) <= 240)

    print("[5] the audit measures the type that is there")
    from PIL import Image as _I
    _plate = _I.new("RGB", (1080, 1920), (12, 14, 20))
    _dd = ImageDraw.Draw(_plate)
    _big = _font(T.FONT_PATH, 170)
    # Two lines of real type, the second one entirely below the old 340 strip.
    _dd.text((120, 90), "$10K", font=_big, fill=(255, 213, 0),
             stroke_width=6, stroke_fill="black")
    _dd.text((120, 520), "MO", font=_big, fill=(255, 255, 255),
             stroke_width=6, stroke_fill="black")
    _p = str(_TMP / "band.png")
    _plate.save(_p)
    _score, _issues = T.thumbnail_audit(_p, "How to make $10K a month", "finance")
    check("PLANTED: type below 340px is still counted, not called tiny",
          not any("too small" in i or "tiny" in i for i in _issues), _issues)
    check("and a bright headline on a dark ground scores its contrast",
          _score >= 55, f"{_score} {_issues}")

    print("[6] the render keeps the money line first and inside")
    if not _port:
        skip_live("render_thumbnail on a portrait Short", "ffmpeg not on PATH")
    else:
        _out = str(_TMP / "thumb.png")
        T.render_thumbnail(_port, "The AI Agency Blueprint 2026: $0-$10k/Mo",
                           _out, "money")
        with _I.open(_out) as _im:
            check("PLANTED: a 9:16 Short ships a portrait thumbnail",
                  _im.size == (1080, 1920), _im.size)
            _g = _im.convert("L")
            _px = _g.load()
            _xs = [x for y in range(0, T._read_band(1920), 3)
                   for x in range(_im.size[0]) if _px[x, y] > 235]
            check("no glyph touches either edge of the plate",
                  bool(_xs) and min(_xs) >= 20 and max(_xs) <= _im.size[0] - 20,
                  (min(_xs) if _xs else None, max(_xs) if _xs else None))
        check("the money line leads the plate, as the style promises",
              T.punchy_title("The AI Agency Blueprint 2026: $0-$10k/Mo")[0]
              .startswith("$"), T.punchy_title(
                  "The AI Agency Blueprint 2026: $0-$10k/Mo"))
        _seed = pathlib.Path(_out + ".seed.json")
        check("the seed the plate was cut at is written beside it",
              _seed.exists() and "seed_frame" in _seed.read_text(encoding="utf-8"))

    print("[7] the shipped bad strings stay refused")
    check("PLANTED: 'Atlantis launches to orbit' is not painted as one clipped line",
          len(" ".join(T._fit_headline(
              _d, "ATLANTIS LAUNCHES TO ORBIT", _maxw,
              (170, 150, 132, 116), 3)[1]).split()) == 4)
    check("punchy_title still caps the plate at 3+1 words",
          sum(len(l.split()) for l in T.punchy_title(
              "The Ultimate Step By Step Guide To Lisbon In Three Days")) <= 4,
          T.punchy_title("The Ultimate Step By Step Guide To Lisbon In Three Days"))

    print("[8] the landscape tooth still bites (normalisation cut nothing)")
    _thin = _I.new("RGB", (1280, 720), (12, 14, 20))
    _td = ImageDraw.Draw(_thin)
    _tiny = _font(T.FONT_PATH, 26)
    _td.text((30, 20), "Small", font=_tiny, fill=(255, 255, 255),
             stroke_width=2, stroke_fill="black")
    _tp = str(_TMP / "thin.png")
    _thin.save(_tp)
    _ts, _ti = T.thumbnail_audit(_tp, "Small", "finance")
    check("PLANTED: tiny type on the plate it was calibrated on still fails",
          any("small" in i or "tiny" in i for i in _ti), (_ts, _ti))
    check("and it scores below the ship line, not above it", _ts < 55, _ts)

    shutil.rmtree(_TMP, ignore_errors=True)
    if FAILS:
        print(f"\nTHUMB PLATE LAW: {len(FAILS)} FAIL -> {FAILS}")
        return 1
    if SKIPPED:
        print(f"\nRESULT: PASS with {len(SKIPPED)} skip-live ({SKIPPED}).")
        return 0
    print("\nthumbnail plate: the plate, the crop and the type all follow the video.")
    return 0


def _font(path, size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(path, size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


if __name__ == "__main__":
    sys.exit(main())
