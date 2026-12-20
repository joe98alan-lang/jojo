"""A machine with no stock key still makes a video (2026-11-03, #36).

Why this file exists: sourcing arms are, in order, Pexels (needs a key),
NASA and Mixkit (need a connection), Pollinations (needs a connection).
When all of them came back empty the line stayed empty, and video_engine
answered with "No .mp4 B-Roll found" or "No UNAIRED clips for line N" --
so a buyer's copy, which ships NO stock key at all, could not finish a
video, and a struck free tier produced the same dead end here.

The arm that fixes it costs nothing: Pillow paints a graded card with the
video's subject on it, ffmpeg pushes it with Ken Burns. No key, no quota,
no network. These checks prove the card is real, unique per line, and
actually reached by both the sourcer and the render.

Run: python test_keyless_card.py
"""
import inspect
import os
import sys
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

FAILS = []
_SKIPPED = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name +
          (f" -- {str(detail)[:110]}" if detail else ""))
    if not cond:
        FAILS.append(name)


def skip_live(name, detail=""):
    print(f"  skip-live {name} -- {detail}")
    _SKIPPED.append(name)


def _ffmpeg_ok():
    import shutil
    return bool(shutil.which("ffmpeg"))


SCRATCH = Path(BASE) / "scratch" / "_keyless_state"
ASSETS = Path(BASE) / "scratch" / "_keyless_assets" / "videos"


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    os.environ["JOJO_STATE_DIR"] = str(SCRATCH)

    import ai_visuals as A
    # Every artifact this test paints belongs to the test: cards, stills and
    # clips all land under scratch/, so a green run leaves the real
    # assets/ and output/ folders exactly as it found them.
    A.CLIP_DIR = SCRATCH / "ai_clips"
    A.AI_DIR = SCRATCH / "ai"
    A.CARD_DIR = SCRATCH / "cards"

    print("[1] the card paints itself, from nothing")
    check("the card code touches no network at all",
          "requests" not in inspect.getsource(A.local_card),
          "no import of requests inside local_card")
    _card = A.local_card("24:7 Online Business Support With GoDaddy",
                         "help desk ticket", "business", out_dir=SCRATCH)
    check("a card is produced", bool(_card) and os.path.exists(_card or ""),
          str(_card)[:60])
    if _card and os.path.exists(_card):
        from PIL import Image
        with Image.open(_card) as _im:
            check("it is portrait 1080x1920, what the timeline expects",
                  _im.size == (1080, 1920), str(_im.size))
        check("and it is not an empty file",
              os.path.getsize(_card) > 8000, os.path.getsize(_card))
    _again = A.local_card("24:7 Online Business Support With GoDaddy",
                          "help desk ticket", "business", out_dir=SCRATCH)
    check("same words, same card (cached, never repainted)", _again == _card)
    _other = A.local_card("Flip a Sofa For Cash", "sanded wood legs",
                          "business", out_dir=SCRATCH)
    check("a different line gets a different card", _other != _card,
          f"{os.path.basename(str(_card))} vs {os.path.basename(str(_other))}")
    _plain = A.local_card("Vending Machine Placement", "aisle restock",
                          "", out_dir=SCRATCH)
    check("an unknown niche still paints a card",
          bool(_plain) and os.path.exists(_plain or ""))
    _bare = None
    try:
        _bare = A.local_card("", "", "", out_dir=SCRATCH)
        _raised = ""
    except Exception as _e:  # noqa: BLE001
        _raised = f"{type(_e).__name__}: {_e}"
    check("a card with no words is a card, not a crash",
          not _raised and bool(_bare) and os.path.exists(_bare or ""),
          _raised)

    print("[2] the card becomes footage")
    if not _ffmpeg_ok():
        skip_live("card to clip", "ffmpeg not on PATH")
        skip_live("starved line still gets clips", "ffmpeg not on PATH")
    else:
        _clips = A.get_local_clips("sanded wood legs",
                                   line_text="Sand each leg before you paint.",
                                   topic="Flip a Sofa For Cash", niche="business",
                                   count=2, dur=4.0, out_dir=SCRATCH)
        check("two clips come out of two cards",
              len(_clips) == 2 and all(os.path.exists(p) for p in _clips),
              str([os.path.basename(p) for p in _clips]))
        check("each clip is real video, not a stub",
              all(os.path.getsize(p) > 50000 for p in _clips),
              str([os.path.getsize(p) for p in _clips]))

    print("[3] the sourcer reaches the card when every pool is empty")
    import image_engine as IE
    _src = inspect.getsource(IE.VideoSourcingSystem.download_videos)
    check("the card arm is wired into sourcing", "get_local_clips" in _src)
    check("and only after the drawn stills fail",
          _src.find("get_ai_clips") < _src.find("get_local_clips"))
    check("the sourcing ledgers honour the sandbox pointer",
          str(SCRATCH) in IE.VideoSourcingSystem()._history_file(),
          IE.VideoSourcingSystem()._history_file())
    if _ffmpeg_ok():
        vs = IE.VideoSourcingSystem(assets_folder=str(ASSETS))
        vs._recent_queries = lambda: set()
        vs.fetch_fresh_pool = lambda *a, **k: []
        A.fetch_image = lambda *a, **k: None  # Pollinations unreachable
        _got = vs.download_videos("sanded wood legs", count=1, topic="Sofa Flip",
                                 niche="business", line_text="Sand each leg.",
                                 visual=False)
        check("a starved line returns footage instead of nothing",
              bool(_got) and os.path.exists(_got[0]), str(_got)[:80])
        check("and the ledger knows it was a card, not stock",
              bool(_got) and all(
                  str(vs.clip_meta.get(p, {}).get("query", "")).endswith(
                      "(local card)") for p in _got),
              [vs.clip_meta.get(p, {}) for p in _got])
    else:
        skip_live("starved line returns clips", "ffmpeg not on PATH")

    print("[4] the render refuses an unbacked line instead of hiding it")
    # Rewritten 2026-12-15. These checks used to grep video_engine.create_video
    # for `_card_rescue`, `if not matches:` and `if not vids:` -- the shape of the
    # renderer before the storyboard became the contract. The feature did NOT
    # disappear, it MOVED: the card is painted by the sourcing ladder above
    # (image_engine.download_videos -> ai_visuals.get_local_clips), the only place
    # footage is chosen now, and the render's own job got stricter -- a line whose
    # asset is not the reviewed asset stops the run instead of substituting
    # something. Same laws, new owners, so the checks name the owners; deleting
    # them would have deleted the guarantee.
    import video_engine as VE
    import image_engine as IE2
    _vs = inspect.getsource(VE.create_video)
    check("the empty B-Roll folder is no longer a full stop",
          'No .mp4 B-Roll found in' not in _vs,
          "the old raise must be gone")
    check("the render still refuses to run on unreviewed pixels",
          "EVIDENCE REQUIRED" in _vs and "raise RuntimeError" in _vs,
          "a missing scene asset must stop the run, not be papered over")
    _ds = inspect.getsource(IE2.VideoSourcingSystem.download_videos)
    check("the card arm is the LAST resort, after every network pool",
          -1 < _ds.find("get_ai_clips") < _ds.find("get_local_clips"),
          "drawn stills must fail before local pixels are spent")
    check("and a carded line is named as one, in the log and the metadata",
          "Local card fallback" in _ds and 'f"card_' in _ds, _ds[:80])
    check("a line nothing can feed comes back empty, not silent",
          "return []" in _ds[_ds.find("get_local_clips"):],
          "the caller must see the hole")

    print("[5] the words on the card fit the card")
    # The wrap used to count characters (22 at 112px ~= 1,360px on a 1,080-wide
    # canvas), so every painted card printed a headline with its ends cut off.
    # Measured 2026-12-16 on the shipped Atlantis Short: 7 of 8 beats.
    _long = ("During STS 27 in 1988 a booster shed insulation ripping 700 tiles")
    _lc = A.local_card(_long, "space shuttle", "history", out_dir=SCRATCH)
    check("a long headline still paints a card", bool(_lc) and os.path.exists(_lc or ""),
          str(_lc)[:60])
    if _lc and os.path.exists(_lc):
        from PIL import Image
        import video_engine as VE
        with Image.open(_lc) as _im:
            _px = _im.convert("L").load()
            _W, _H = _im.size
            # Band follows the painter: the title block moved to the upper
            # quarter so it cannot land in the caption, see below.
            _right = [x for y in range(int(_H * 0.16), int(_H * 0.52))
                      for x in range(_W - 60, _W) if _px[x, y] > 230]
            check("PLANTED: no glyph is cut off by the right edge",
                  not _right, f"{len(_right)} bright px in the last 60 columns")
            _all = [x for y in range(int(_H * 0.16), int(_H * 0.52))
                    for x in range(0, _W, 3) if _px[x, y] > 230]
            check("and the headline is actually there to read", bool(_all),
                  "no bright text pixels found")
            # Measured 2026-12-18 on the Short that went to Instagram at 00:11:
            # the card title ran down to y=1245 while video_engine centres its
            # caption on y=1250, so the spoken line was printed straight through
            # its own headline. The card now keeps out of the caption band.
            _cap_top = VE.CAPTION_Y_CENTER - (82 * 5) // 2
            _band = [x for y in range(_cap_top, int(_H * 0.86))
                     for x in range(0, _W, 2) if _px[x, y] > 230]
            check("and the card never enters the caption band", not _band,
                  f"{len(_band)} bright px below y={_cap_top}")
            check("and the caption band is a real band, not a guess",
                  900 < _cap_top < 1200, f"caption top {_cap_top}")
    _short_line = "Sofa Flip"
    from PIL import Image as _Im, ImageDraw as _Id
    _dr = _Id.Draw(_Im.new("RGB", (1080, 1920)))
    _f, _lines = A._card_fit(_dr, _short_line, 1080 - 192)
    check("a short topic stays one big line at the top of the ladder",
          _lines == [_short_line] and int(getattr(_f, "size", 0) or 0) == 112,
          (_lines, getattr(_f, "size", None)))
    _f2, _lines2 = A._card_fit(_dr, _long, 1080 - 192)
    check("PLANTED: the wrap keeps every word, because it measures pixels",
          " ".join(_lines2).split() == _long.split(), _lines2)
    check("and no kept line is wider than the canvas it was fitted to",
          all((_dr.textbbox((0, 0), ln, font=_f2)[2]
               - _dr.textbbox((0, 0), ln, font=_f2)[0]) <= 1080 - 192
              for ln in _lines2), _lines2)

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    if _SKIPPED:
        print(f"RESULT: PASS with {len(_SKIPPED)} skip-live "
              f"({_SKIPPED}) -- ffmpeg absent, card checks proven anyway.")
        return 3
    print("keyless render path holds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
