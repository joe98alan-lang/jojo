"""Assemble reviewed local demonstrations with measured narration timings."""
import os
import random
import re
import shutil
import json
import sys
import textwrap
from typing import List, Dict

from content_gen import BRAND_HANDLE, brand_stamp

from proc import run as _run, SPAWN_CRASH

from moviepy import AudioFileClip

WIDTH, HEIGHT = 1080, 1920
CAPTION_Y_CENTER = 1250  # vertical center of caption block
_bundled = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts", "Anton-Regular.ttf")
if os.path.exists(_bundled):
    FONT_PATH = _bundled
elif sys.platform == "darwin":
    FONT_PATH = "/System/Library/Fonts/Helvetica.ttc"
else:
    FONT_PATH = "C:/Windows/Fonts/impact.ttf"

POWER_WORDS = {
    "money", "profit", "income", "revenue", "scale", "secret", "blueprint",
    "system", "framework", "leads", "clients", "retainer", "growth", "wealth",
    "passive", "automation", "ai", "agency", "business", "million", "k/mo",
    "guaranteed", "proven", "exact", "step", "formula", "strategy", "leverage",
    "customers", "cash", "rich", "free", "10k", "$10k", "$5k", "47k", "$47k",
}

SECTION_PACING = {
    "hook": {"duration_mult": 0.85, "cut_len": 1.2, "zoom": "in"},
    "method": {"duration_mult": 0.95, "cut_len": 2.0, "zoom": "in"},
    "step": {"duration_mult": 1.0, "cut_len": 2.5, "zoom": "either"},
    "body": {"duration_mult": 1.0, "cut_len": 2.5, "zoom": "either"},
    "proof": {"duration_mult": 1.1, "cut_len": 2.5, "zoom": "out"},
    "cta": {"duration_mult": 0.9, "cut_len": 1.5, "zoom": "in"},
    "default": {"duration_mult": 1.0, "cut_len": 2.5, "zoom": "either"},
}


def get_section_type(line_index, total_lines):
    if line_index == 0:
        return "hook"
    elif line_index == total_lines - 1:
        return "cta"
    return "body"


def is_power_word(word: str) -> bool:
    clean = word.lower().strip(".,:;!?()[]{}\"'").replace("$", "")
    return clean in POWER_WORDS or word.strip(".,:;!?()[]{}\"'").upper() in {
        w.upper() for w in POWER_WORDS
    }


def compute_line_timings(audio_duration: float, script: List[Dict]) -> List[float]:
    """Word-count weighted durations, normalized to audio length. Shared with sound_engine.
    MEASURE-4 dice verdict: the cited `calculate_line_duration 0.9-1.1`
    never existed by that name — but this jitter (0.95-1.05) was the
    same animal. Killed: weights are normalized anyway, so the dice
    only shuffled caption splits. Deterministic now."""
    weights = []
    for i, line in enumerate(script):
        section = line.get("section", get_section_type(i, len(script)))
        mult = SECTION_PACING.get(section, SECTION_PACING["default"])["duration_mult"]
        words = max(1, len(line["text"].split()))
        weights.append(words * mult)
    total = sum(weights)
    scale = audio_duration / total if total > 0 else 1.0
    return [w * scale for w in weights]


def _cut_cache_dir() -> str:
    """Per-cut render cache: identical (clip + window + motion) reuses the
    file instead of re-encoding. Typo fix = 1 fresh cut, not 22."""
    from pathlib import Path as _P
    d = str(_P(__file__).resolve().parent / "output" / ".cutcache")
    os.makedirs(d, exist_ok=True)
    return d


def _cut_key(vid_path: str, offset: float, dur: float, motion: str) -> str:
    """Content key: same pixels + same window + same motion = same cut.
    mtime+size bound (edited source = new key). Never raises."""
    import hashlib as _hl
    try:
        st = os.stat(vid_path)
        sig = f"{os.path.abspath(vid_path)}|{st.st_size}|{int(st.st_mtime)}"
    except Exception:  # noqa: BLE001
        sig = os.path.abspath(vid_path)
    raw = f"{sig}|{offset:.2f}|{dur:.3f}|{motion}|v1".encode()
    return _hl.sha1(raw).hexdigest()[:16]


def _cut_cached(key: str, dur: float):
    """Validated hit path or None. Duration-probed: corrupt entries miss."""
    try:
        p = os.path.join(_cut_cache_dir(), f"{key}.mp4")
        if not os.path.exists(p) or os.path.getsize(p) < 50000:
            return None
        if abs(probe_duration(p) - dur) > 0.3:
            return None
        return p
    except Exception:  # noqa: BLE001
        return None


def _cut_store(key: str, cut_path: str) -> None:
    """File (+ prune to 500 newest, ~oldest first). Never raises."""
    try:
        import shutil as _sh
        import glob as _glob
        dst = os.path.join(_cut_cache_dir(), f"{key}.mp4")
        if not os.path.exists(dst):
            _sh.copy2(cut_path, dst)
        files = sorted(_glob.glob(os.path.join(_cut_cache_dir(), "*.mp4")),
                       key=os.path.getmtime)
        for old in files[:-300]:
            try:
                os.remove(old)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def cut_match_row(script, line_idx, vid_path, score=None):
    """Record the source and any actual score, without inferring a semantic pass.

    The score used to be a literal "not-measured" written by the only call site,
    while the number the judge produced was thrown away -- which is why the
    complaint "the clips don't match the words" could not be answered from the
    archive. clip_match_of() reads the B62 ledger that _rerank_downloaded writes
    at selection time, so the sheet now carries the measurement that decided it.
    0.0 means UNMEASURED, not "scored zero", so it stays "not-measured"."""
    try:
        _mq = ""
        try:
            _sl = script[line_idx] if isinstance(
                line_idx, int) and 0 <= line_idx < len(script or []) else {}
            _mq = str((_sl or {}).get("keyword", ""))
        except Exception:  # noqa: BLE001
            pass
        if score is None:
            # Line-scoped: the same clip can air against two sentences, and a
            # number from the wrong one is a fabrication, not a measurement.
            try:
                from image_engine import clip_match_for
                _txt = str((script[line_idx] or {}).get("text") or "") \
                    if isinstance(line_idx, int) and 0 <= line_idx < len(script or []) else ""
                score, _basis = clip_match_for(vid_path, _txt)
                _row_basis = _basis
            except Exception:  # noqa: BLE001
                score, _row_basis = "not-measured", "unavailable"
        else:
            _row_basis = "explicit"
        return {"line": line_idx, "clip": os.path.basename(vid_path),
                "query": _mq, "clip_score": str(score),
                "score_basis": _row_basis}
    except Exception:  # noqa: BLE001
        return None


def snap_timings_to_onsets(audio_path: str, line_durations: List[float]) -> List[float]:
    """Nudge line boundaries to nearest speech onset (librosa). Falls back silently."""
    try:
        import librosa
    except Exception:
        return line_durations
    try:
        y, sr = librosa.load(audio_path, sr=16000, mono=True)
        onsets = librosa.onset.onset_detect(y=y, sr=sr, units="time", backtrack=True)
        if len(onsets) == 0:
            return line_durations
        boundaries = []
        t = 0.0
        for d in line_durations:
            t += d
            boundaries.append(t)
        total = sum(line_durations)
        snapped = []
        prev = 0.0
        for b in boundaries:
            if b >= total - 0.3:
                snapped.append(b)
                continue
            cands = onsets[(onsets >= b - 0.45) & (onsets <= b + 0.45)]
            if len(cands):
                best = min(cands, key=lambda o: abs(o - b))
                snapped.append(float(best))
            else:
                snapped.append(b)
        # convert boundaries back to durations, guard against tiny/negative
        durs, prev = [], 0.0
        for b in snapped:
            d = max(0.6, b - prev)
            durs.append(d)
            prev = b
        # renormalize to original total
        s = sum(durs)
        return [d * total / s for d in durs]
    except Exception as e:
        print(f"  Beat-snap skipped ({e}), using proportional timing.")
        return line_durations


def probe_duration(path: str) -> float:
    import math
    try:
        result = _run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_type:format=duration", "-of", "json", path],
            timeout=15,
        )
        data = json.loads(result.stdout)
        duration = float(data["format"]["duration"])
        if (result.returncode != 0 or not math.isfinite(duration) or duration <= 0
                or not any(s.get("codec_type") == "video" for s in data.get("streams", []))):
            raise ValueError("missing video stream or readable duration")
        return duration
    except Exception as exc:
        raise RuntimeError(f"Cannot measure demonstration media: {path}: {exc}") from exc


def cut_shorts(final_path: str, count: int = 5) -> dict:
    """P-3 native shorts: 1 long video -> N vertical segments with
    provenance manifest. Bar per short: parent gate PASS + segment
    >= 8s + title tasty. No re-shot hooks here (honest limit: new VO
    per short is a render job, not a cut job) -- segments carry the
    parent's hook region first. Manifest <stem>.shorts.json. Segments
    are LOCAL files for manual review/upload, never auto-shipped.
    Returns manifest dict. Never raises."""
    import json as _jsS
    _man = {"source": str(final_path or ""), "segments": [],
            "bar": "hold", "note": ""}
    try:
        if not final_path or not os.path.exists(str(final_path)):
            _man["note"] = "file missing"
            return _man
        _stem = os.path.splitext(str(final_path))[0]
        _gate_ok = False
        try:
            _g = _jsS.loads(open(_stem + ".gate.json",
                                 encoding="utf-8").read())
            _gate_ok = str(_g.get("verdict", "")) == "PASS"
        except Exception:  # noqa: BLE001
            pass
        if not _gate_ok:
            _man["note"] = "parent gate not PASS -- no shorts from fails"
            return _man
        _dur = probe_duration(str(final_path))
        _n = max(1, min(int(count or 5), 5))
        while _n > 1 and _dur / _n < 8.0:
            _n -= 1
        _seg = _dur / _n
        for _i in range(_n):
            _out = f"{_stem}_short{_i + 1}.mp4"
            try:
                _r = _run(
                    ["ffmpeg", "-y", "-v", "error", "-ss",
                     f"{_i * _seg:.2f}", "-t", f"{_seg:.2f}",
                     "-i", str(final_path), "-c", "copy", _out],
                    timeout=300)
                if getattr(_r, "returncode", 1) != 0 or \
                        not os.path.exists(_out):
                    continue
                _man["segments"].append(
                    {"file": _out, "start": round(_i * _seg, 1),
                     "dur": round(probe_duration(_out), 1),
                     "title": f"Part {_i + 1}/{_n}"})
            except Exception:  # noqa: BLE001
                continue
        _ok = [s for s in _man["segments"] if s.get("dur", 0) >= 8.0]
        _man["bar"] = "pass" if _ok and len(_ok) == len(
            _man["segments"]) and _man["segments"] else "hold"
        _man["note"] = (f"{len(_ok)}/{len(_man['segments'])} shorts "
                        f"meet the 70 bar (gate-passed parent, >=8s); "
                        f"manual review/upload, never auto-shipped")
        try:
            with open(_stem + ".shorts.json", "w",
                      encoding="utf-8") as _f:
                _f.write(_jsS.dumps(_man, indent=1))
        except Exception:  # noqa: BLE001
            pass
        return _man
    except Exception:  # noqa: BLE001
        return _man


def audit_captions(video_path: str, line_durations: List[float],
                   threshold: int = 150) -> List[bool]:
    """Sample each caption window's midpoint; verify white text pixels exist
    in the caption band. Returns per-line pass/fail. Never raises."""
    from PIL import Image
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    mids = []
    t = 0.0
    for dur in line_durations:
        mids.append(t + dur / 2)
        t += dur

    def _probe(mid: float, dur: float) -> bool:
        # Two probes per line (mid ± 0.3s): fast 1.1s hook cuts + transitions
        # fooled single-midpoint sampling ([0,4] false-misses on Tech proof).
        # Pass if EITHER shows text — still fails truly missing captions.
        for off in (0.0, min(0.3, dur / 4)):
            tmp = tempfile.mktemp(suffix=".png")
            try:
                # small probe frame for speed; band maps 1080x1920 -> 480x854
                _run(["ffmpeg", "-y", "-ss", f"{mid + off:.2f}", "-i",
                      video_path, "-vframes", "1", "-s", "480x854", tmp],
                     timeout=30)
                img = Image.open(tmp).convert("L")
                band = img.crop((40, 400, 440, 711))
                px = list(band.getdata())
                bright = sum(1 for p in px if p > 200)
                if bright >= 100:
                    return True
                # Bright-scene tolerance: white text vanishes on white
                # footage, but its black stroke survives as dark pixels.
                dark = sum(1 for p in px if p < 60)
                if bright >= 40 and dark >= 40:
                    return True
            except Exception:  # noqa: BLE001
                continue
            finally:
                try:
                    os.remove(tmp)
                except Exception:  # noqa: BLE001
                    pass
        return False

    with ThreadPoolExecutor(max_workers=4) as ex:
        return list(ex.map(_probe, mids, line_durations))


# ---------------- Caption PNGs (Pillow) ----------------

def render_watermark_png(handle: str, out_path: str) -> str:
    """Small semi-transparent @handle bug for the top-right corner."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = WIDTH, HEIGHT
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(FONT_PATH, 40)
    except Exception:
        font = ImageFont.load_default()
    text = handle if handle.startswith("@") else "@" + handle
    bb = d.textbbox((0, 0), text, font=font, stroke_width=2)
    tw = bb[2] - bb[0]
    # translucent dark pill + white text
    pad = 22
    x0, y0 = W - tw - pad * 2 - 50, 120
    d.rounded_rectangle([x0, y0, W - 50, y0 + 78], radius=20, fill=(0, 0, 0, 110))
    d.text((x0 + pad, y0 + 12), text, font=font, fill=(255, 255, 255, 200),
           stroke_width=2, stroke_fill=(0, 0, 0, 200))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path)
    return out_path

def _png_is_blank(path: str) -> bool:
    """True if a caption PNG has no visible pixels (would be a missing caption)."""
    try:
        from PIL import Image
        img = Image.open(path).convert("RGBA")
        alpha = img.getchannel("A")
        return alpha.getextrema()[1] < 32
    except Exception:  # noqa: BLE001
        return True


def _ass_escape(text: str) -> str:
    """ASS Dialogue text field tolerates commas but not braces/newlines."""
    return (text or "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _ass_font_decision(os_name, has_fontconfig, anton_present):
    """The caption face, decided from facts instead of from hope. Pure -- no
    subprocess, no filesystem -- so a Mac's answer can be proven from inside
    a Windows test.

    Windows keeps "Impact" whatever the tools say: it is a Windows system
    font, every caption this studio has ever burned used it, and the owner's
    videos must not change appearance because a helper program is missing.

    A Mac has no Impact at all. The old code asked fontconfig and, when
    fontconfig was not installed (a fresh Mac, no Homebrew fontconfig), kept
    the name "Impact" anyway and let libass choose an arbitrary substitute --
    so the same script could be burned in one face on one Mac and another
    face on the next, with nothing printed about it. Now every branch names a
    face that exists on that machine, and the face the copy itself ships
    (Anton, which Setup installs into ~/Library/Fonts) comes first.
    """
    if os_name == "win32":
        return "Impact"
    if anton_present:
        return "Anton"
    if os_name == "darwin":
        return "Helvetica Neue"
    return "DejaVu Sans"


def _ass_font() -> str:
    """Caption font NAME for ASS styles. Cached, never raises.

    The rule is in _ass_font_decision; this function only gathers the three
    facts it needs (which platform, is fontconfig around to ask, is Anton
    present) and, when fontconfig IS around, honours a real installed Impact
    over the fallback.
    """
    try:
        if getattr(_ass_font, "_cache", None):
            return _ass_font._cache
    except Exception:  # noqa: BLE001
        pass
    name = "Impact"
    try:
        import sys as _sys
        import subprocess as _sp
        from pathlib import Path as _PA
        here = os.path.dirname(os.path.abspath(__file__))
        anton = any(_PA(c).exists() for c in (
            os.path.join(here, "assets", "fonts", "Anton-Regular.ttf"),
            os.path.expanduser("~/Library/Fonts/Anton-Regular.ttf"),
            "/Library/Fonts/Anton-Regular.ttf"))
        have_fc = bool(shutil.which("fc-match"))
        name = _ass_font_decision(_sys.platform, have_fc, anton)
        if have_fc and _sys.platform != "win32" and name != "Impact":
            # A Mac that genuinely has Impact (a font pack, or the owner
            # installed it) should use it: that is the face the Windows
            # videos were built with. Ask, do not assume.
            r = _sp.run(["fc-match", "Impact", "--format=%{family}"],
                        capture_output=True, text=True, timeout=15)
            if "impact" in (r.stdout or "").strip().lower():
                name = "Impact"
    except Exception:  # noqa: BLE001
        pass
    try:
        _ass_font._cache = name
    except Exception:  # noqa: BLE001
        pass
    return name


def _arabic_font():
    candidates = []
    if sys.platform == "win32":
        candidates = ["C:/Windows/Fonts/arial.ttf",
                      "C:/Windows/Fonts/segoeui.ttf"]
    elif sys.platform == "darwin":
        candidates = ["/System/Library/Fonts/GeezaPro.ttc",
                      "/System/Library/Fonts/Supplemental/Geeza Pro.ttc",
                      "/System/Library/Fonts/Supplemental/Arial.ttf"]
    else:
        candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for path in candidates:
        if os.path.isfile(path):
            return path, "Arial" if sys.platform == "win32" else "Geeza Pro"
    return "", "DejaVu Sans"


def _caption_width(font, text: str) -> float:
    try:
        return float(font.getlength(text))
    except Exception:  # noqa: BLE001
        box = font.getbbox(text)
        return float(box[2] - box[0])


def _wrap_arabic_caption(text: str, font_path: str, font_name: str,
                         font_size: int = 64, max_width: int = 900):
    from PIL import ImageFont

    def _font(size):
        return ImageFont.truetype(font_path, size) if font_path else ImageFont.truetype(
            font_name, size)

    def _split_token(token, face):
        chunks, current = [], ""
        for char in token:
            if current and _caption_width(face, current + char) > max_width:
                chunks.append(current)
                current = char
            else:
                current += char
        if current:
            chunks.append(current)
        return chunks

    for size in range(font_size, 43, -2):
        face = _font(size)
        lines, current = [], ""
        for word in (text or "").split():
            pieces = _split_token(word, face) if _caption_width(face, word) > max_width else [word]
            for piece in pieces:
                candidate = f"{current} {piece}".strip()
                if current and _caption_width(face, candidate) > max_width:
                    lines.append(current)
                    current = piece
                else:
                    current = candidate
        if current:
            lines.append(current)
        if len(lines) <= 6:
            return lines, size
    raise ValueError("Arabic caption needs more than six readable lines; shorten the script line")


def build_arabic_caption_plan(script: List[Dict], line_durations: List[float],
                              ass_path: str):
    font_path, font_name = _arabic_font()
    plan = []
    cursor = 0.0
    for i, line in enumerate(script):
        dur = float(line_durations[i])
        text = (line.get("text") or "").strip().upper()
        if _RTL_CHARS.search(text):
            wrapped, size = _wrap_arabic_caption(text, font_path, font_name)
            y = CAPTION_Y_CENTER - (82 * len(wrapped)) // 2
            for j, wline in enumerate(wrapped):
                textfile = f"{ass_path}.ar{i:03d}_{j}.txt"
                with open(textfile, "w", encoding="utf-8") as f:
                    f.write(wline)
                plan.append({"line_index": i, "wrap_index": j, "text": wline,
                             "textfile": textfile, "start": cursor,
                             "end": cursor + dur, "y": y, "font_size": size,
                             "font_path": font_path, "font_name": font_name})
                y += 82
        cursor += dur
    return plan


def _arabic_drawtext_filter(item) -> str:
    font = (f"fontfile='{_ass_filter_path(item['font_path'])}'"
            if item.get("font_path") else f"font='{item['font_name']}'")
    start, end, y = item["start"], item["end"], item["y"]
    rise = (f"{y:.1f}-14*(1-min(max((t-{start:.3f})/0.14\\,0)\\,1))")
    alpha = (f"if(lt(t\\,{start + .22:.3f})\\,min(max((t-{start:.3f})/0.07\\,0)\\,1)\\,"
             f"if(gt(t\\,{end - .10:.3f})\\,max(({end:.3f}-t)/0.10\\,0)\\,1))")
    return (f"drawtext={font}:textfile='{_ass_filter_path(item['textfile'])}'"
            ":expansion=none:text_shaping=1"
            f":fontsize={item['font_size']}:fontcolor=white"
            ":box=1:boxcolor=black@0.52:boxborderw=14"
            ":borderw=3:bordercolor=black@0.9"
            ":x=(w-text_w)/2"
            f":y='{rise}':alpha='{alpha}'"
            f":enable='between(t\\,{start:.3f}\\,{end:.3f})'")


_RTL_CHARS = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
_BIDI_CACHE: dict = {}

_PROBE_HDR = (
    "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\n"
    "ScaledBorderAndShadow: yes\nPlayResX: 1080\nPlayResY: 1920\n\n"
    "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour,"
    " SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline,"
    " StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline,"
    " Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
    "Style: P,Arial,110,&H00FFFFFF,&H000019FF,&H00000000,&H00000000,"
    "0,0,0,0,100,100,1.5,0,1,4,1,8,20,20,20,1\n\n"
    "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR,"
    " MarginV, Effect, Text\n")


def _bidi_say(why: str, detail: str = "") -> None:
    """Say out loud that the Arabic direction probe could not answer.

    The probe's honest answer used to be `None`, which the caller read as
    "leave the word order alone". That is the safe choice, but it was also
    invisible: a Mac whose ffmpeg was not on PATH (launched from Finder, so
    Homebrew's folder is missing from the environment), or a libass built
    without the subtitle filter, produced a full Arabic edition with
    backwards captions and not one line of complaint in the Log. Same words,
    same risk, one difference: now the owner is told before he uploads.

    Printed once per run (the probe is cached) and written to the error log
    the Settings page badges. Never raises.
    """
    if _BIDI_CACHE.get("said"):
        return
    _BIDI_CACHE["said"] = True
    line = (f"[Arabic captions] I could not check how this machine's ffmpeg "
            f"orders Arabic words ({why}). I left the order as written, which "
            f"is the old behaviour - watch one Arabic caption before you "
            f"upload. If the words read right-to-left wrongly, tell JOJO "
            f"this line.")
    print(line)
    try:
        from safe_state import append_jsonl
        append_jsonl(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "output", ".errors.jsonl"),
                     {"where": "bidi_probe", "why": why, "detail": detail[:300]})
    except Exception:  # noqa: BLE001
        pass


def _ffmpeg_sig() -> str:
    """Hash of the ffmpeg version line -- the probe cache key. A different
    ffmpeg build can have different bidi behavior, so it must re-probe."""
    import hashlib
    import subprocess
    r = subprocess.run(["ffmpeg", "-hide_banner", "-version"],
                       capture_output=True, text=True, timeout=30)
    first = ((r.stdout or "").splitlines() or [""])[0]
    return hashlib.sha1(first.encode("utf-8")).hexdigest()[:16]


def _rtl_probe_groups(ass_text: str, stem: str):
    """Burn one frame of `ass_text` and return its ink groups.

    Group = (left_x, width) of a run of painted columns, with gaps of up to
    16 px merged so one word stays one group. PIL only (numpy is not a
    guaranteed dependency of the shipped copies).
    """
    import subprocess

    from PIL import Image

    path = stem + ".ass"
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(_PROBE_HDR + f"Dialogue: 0,0:00:00.00,0:00:01.00,P,,0,0,0,,"
                                f"{{\\an8\\pos(540,900)}}{ass_text}\n")
    png = stem + ".png"
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=0x222222:s=1080x1920:r=30",
             "-ss", "0.5",
             "-vf", f"subtitles=filename='{_ass_filter_path(path)}'",
             "-frames:v", "1", png],
            capture_output=True, text=True, timeout=120)
        if not os.path.exists(png):
            # Whatever ffmpeg objected to is the answer the owner needs: on a
            # Mac this is usually "No such file or directory: 'ffmpeg'" (not
            # on the Finder-launched PATH) or "Unknown input format: 'lavfi'"
            # / "subtitles not found" (a build without libass).
            _BIDI_CACHE["err"] = ((r.stderr or r.stdout or "").strip()[:300]
                                  or "ffmpeg answered nothing")
            return []
    except Exception as e:  # noqa: BLE001
        _BIDI_CACHE["err"] = str(e)[:300]
        return []
    if not os.path.exists(png):
        return []
    px = Image.open(png).convert("L").load()
    cols = [sum(1 for y in range(820, 1020, 2) if px[x, y] > 128) > 2
            for x in range(1080)]
    runs, i = [], 0
    while i < len(cols):
        if cols[i]:
            j = i
            while j < len(cols) and cols[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    merged = []
    for _s, _e in runs:
        if merged and _s - merged[-1][1] <= 16:
            merged[-1] = (merged[-1][0], _e)
        else:
            merged.append((_s, _e))
    try:
        os.remove(png)
    except Exception:  # noqa: BLE001
        pass
    return [(s, e - s) for s, e in merged]


def _rtl_paints_logical() -> bool | None:
    """True when this machine's libass lays an Arabic line out LEFT-to-RIGHT.

    Measured 2026-11-03 on the owner's ffmpeg 9.0.1 (gyan build, compiled
    with --enable-libfribidi): the line "أ ب ج" lands as
    alef, beh, jim left-to-right -- the logical order -- and a leading
    RLM (U+200F) or \\an9 changes nothing. Bidi is therefore NOT applied,
    which means every Arabic caption this machine burns reads word by word
    BACKWARDS for an Arabic speaker: خدمة دعم GoDaddy appears with خدمة at
    the left, so the viewer meets the last word first and the brand name
    jumps to the wrong end. This probe describes WORD ORDER only; it cannot
    prove glyph joining. Production Arabic therefore uses ffmpeg drawtext
    shaping, and this legacy probe remains only for old callers.

    A buyer's ffmpeg might apply bidi properly, and reversing then would
    double-reverse. So this is PROBED per machine, once, and cached in
    output/.bidi_probe.json under the ffmpeg version-line signature: swap
    the bundled ffmpeg and it re-probes. Returns None when the probe cannot
    run (no ffmpeg / no PIL / timeout), and the caller then ships the text
    untouched -- the behaviour of every build before this one. What is new is
    that a "cannot run" is announced (_bidi_say), not swallowed: the answer
    stays the same, the owner's knowledge of it does not. Never raises.
    """
    try:
        if "v" in _BIDI_CACHE:
            return _BIDI_CACHE["v"]
        base = os.path.dirname(os.path.abspath(__file__))
        cf = os.path.join(base, "output", ".bidi_probe.json")
        # Checked before anything else because it is the common Mac answer:
        # the app launched from Finder gets a minimal PATH, Homebrew's
        # ffmpeg sits in /opt/homebrew/bin, and every later call would fail
        # with an error message about a missing file instead of this one.
        if not shutil.which("ffmpeg"):
            _bidi_say("this machine has no ffmpeg on its PATH",
                      os.environ.get("PATH", "")[:300])
            return None
        try:
            sig = _ffmpeg_sig()
        except Exception as e:  # noqa: BLE001
            _bidi_say("ffmpeg would not tell me its version", str(e))
            return None
        try:
            _c = json.load(open(cf, encoding="utf-8"))
            if _c.get("sig") == sig and isinstance(_c.get("logical"), bool):
                _BIDI_CACHE["v"] = _c["logical"]
                return _c["logical"]
        except Exception:  # noqa: BLE001
            pass
        work = os.path.join(base, "output", ".bidi_probe")
        os.makedirs(work, exist_ok=True)
        widths = {}
        for _n, _ch in (("alef", "أ"), ("beh", "ب"), ("jim", "ج")):
            _g = _rtl_probe_groups(_ch, os.path.join(work, _n))
            widths[_n] = max((w for _, w in _g), default=0)
        mixed = _rtl_probe_groups("أ ب ج", os.path.join(work, "mixed"))
        try:
            os.rmdir(work)
        except Exception:  # noqa: BLE001
            pass
        if not mixed or not all(widths.values()):
            _bidi_say("burning one Arabic test frame gave me nothing to "
                      "measure", _BIDI_CACHE.get("err", ""))
            return None
        order = [min(widths, key=lambda k: abs(widths[k] - _w))
                 for _, _w in mixed]
        logical = order[0] == "alef"
        try:
            with open(cf, "w", encoding="utf-8") as f:
                json.dump({"sig": sig, "logical": bool(logical),
                           "order": order}, f)
        except Exception:  # noqa: BLE001
            pass
        _BIDI_CACHE["v"] = logical
        return logical
    except Exception as e:  # noqa: BLE001
        # Reaching here means the probe itself broke (no PIL to read the
        # frame, an output folder that cannot be written). Same safe answer,
        # and the same obligation to say it.
        _bidi_say("the check could not be run here", str(e))
        return None


_CAP_WIDTHS = (18, 20, 22, 24, 26, 28, 30)
_CAP_FS = 64
_CAP_LH = 82
_CAP_BAND = 6 * _CAP_LH  # the room captions already occupied, and kept


def _latin_caption_layout(text_value):
    """(lines, font size, line pitch) that shows every word inside the band.

    Widening buys back lines before shrinking does; shrinking stops at 40 px,
    the size the JOJOSMALL style already uses, so a caption never falls below
    a level a phone renders. Words are never cut to fit: a dropped word is a
    caption contradicting the voiceover the viewer is hearing.
    """
    for width in _CAP_WIDTHS:
        lines = textwrap.wrap(text_value, width=width)
        if not lines:
            return [], _CAP_FS, _CAP_LH
        if len(lines) <= 6:
            return lines, _CAP_FS, _CAP_LH
    lines = textwrap.wrap(text_value, width=_CAP_WIDTHS[-1])
    if not lines:
        return [], _CAP_FS, _CAP_LH
    fs = max(40, int(_CAP_BAND / len(lines) * (_CAP_FS / _CAP_LH)))
    return lines, fs, max(50, int(fs * (_CAP_LH / _CAP_FS)))


def render_captions_ass(script: List[Dict], line_durations: List[float],
                        out_path: str, watermark: str | None = None,
                        arabic_drawtext=None) -> str:
    """Write timed ASS captions and, when supplied, shaped Arabic drawtext plans.

    Arabic needs ffmpeg's HarfBuzz shaping path; libass word reversal cannot
    join its glyphs. English keeps per-word highlights and gets a short pop.
    """

    def _ts(sec: float) -> str:
        sec = max(0.0, sec)
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = sec % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    header = ("[Script Info]\nTitle: JOJO captions\nScriptType: v4.00+\n"
              "WrapStyle: 0\nScaledBorderAndShadow: yes\nYCbCr Matrix: TV.709\n"
              "PlayResX: 1080\nPlayResY: 1920\n\n"
              "[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour,"
              " OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut,"
              " ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow,"
              " Alignment, MarginL, MarginR, MarginV, Encoding\n"
              f"Style: JOJO,{_ass_font()},64,&H00FFFFFF,&H000019FF,&H00000000,&H00000000,"
              "0,0,0,0,100,100,1.5,0,1,4,1,8,20,20,20,1\n"
               f"Style: JOJOSMALL,{_ass_font()},40,&H00FFFFFF,&H000019FF,&H00000000,"
               "&H00000000,0,0,0,0,100,100,1.0,0,1,3,1,9,20,20,20,1\n"
               f"Style: JOJOBRAND,{_ass_font()},30,&H40FFFFFF,&H000019FF,&H00000000,"
               "&H00000000,0,0,0,0,100,100,1.0,0,1,3,1,2,20,20,80,1\n\n"
              "[Events]\n"
              "Format: Layer, Start, End, Style, Name, MarginL, MarginR,"
              " MarginV, Effect, Text\n")
    events = []
    shaped = arabic_drawtext is not None
    _rtl = False if shaped else _rtl_paints_logical() is True
    t_cursor = 0.0
    for i, line in enumerate(script):
        dur = line_durations[i]
        text_value = (line["text"] or "").upper()
        if shaped and _RTL_CHARS.search(text_value):
            line_plan = [p for p in (arabic_drawtext or [])
                         if p["line_index"] == i]
            if not line_plan:
                raise RuntimeError("Arabic caption has no shaped drawtext plan")
            t_cursor += dur
            continue
        # Every spoken word is drawn. Measured 2026-12-15 on this, the live
        # caption path: a 30-word line lost 4 words outright because the old
        # code wrapped at 18 then took `wrap(text, 22)[:6]`. Widening buys back
        # the lines before shrinking does -- at fs 64 the widest line drawn was
        # 22 chars over 556 px, so 1040 px of usable width holds ~40 chars and
        # a 30-char line is nowhere near the edge.
        wrapped, cap_fs, cap_lh = _latin_caption_layout(text_value)
        if not wrapped:
            wrapped = ["..."]
        line_h = cap_lh
        y = CAPTION_Y_CENTER - (line_h * len(wrapped)) // 2
        for wline in wrapped:
            parts = []
            for w in wline.split():
                w = _ass_escape(w)
                if is_power_word(w):
                    # Brand green #00FF7F = ASS BGR &H7FFF00& (not RGB order).
                    parts.append("{\\c&H7FFF00&}" + w + "{\\c&HFFFFFF&}")
                else:
                    parts.append(w)
            if _rtl and _RTL_CHARS.search(wline):
                # Legacy fallback only: production Arabic uses shaped drawtext.
                parts.reverse()
            text = " ".join(parts)
            if cap_fs != 64:
                text = "{\\fs%d}" % cap_fs + text
            pop = (f"{{\\an8\\move(540,{y + 14},540,{y},0,140)"
                   "\\fad(60,60)\\t(0,120,\\fscx104\\fscy104)"
                   "\\t(120,200,\\fscx100\\fscy100)}")
            events.append(
                f"Dialogue: 0,{_ts(t_cursor)},{_ts(t_cursor + dur)},JOJO,,0,0,0,,"
                f"{pop}{text}")
            y += line_h
        t_cursor += dur
    # Watermark arrives from saved settings, which older builds filled with
    # the checkbox (True) instead of the handle. A bool has no .startswith
    # and took down all 15 videos of a batch at this line (2026-11-01), so
    # anything that is not a handle string means "no watermark", never a
    # crash. True is the old "on" value: fall back to the brand handle.
    if watermark is True:
        watermark = BRAND_HANDLE
    elif watermark is not None and not isinstance(watermark, str):
        watermark = None
    if watermark:
        handle = watermark if watermark.startswith("@") else "@" + watermark
        total = sum(line_durations)
        events.append(
            f"Dialogue: 0,{_ts(0)},{_ts(total)},JOJO,,0,0,0,,"
            f"{{\\an9\\pos(985,150)}}{_ass_escape(handle)}")
    # Permanent brand stamp, bottom-center, full duration. Burned into pixels
    # via the subtitles filter — no flag, no toggle, no removal without
    # re-encoding. That irreversibility is why the copy comes from
    # brand_stamp(): a frame cannot be corrected the way a description can.
    try:
        _total = sum(line_durations)
        _stamp = brand_stamp()
        events.append(
            f"Dialogue: 0,{_ts(0)},{_ts(_total)},JOJOBRAND,,0,0,0,,"
            f"{_ass_escape(_stamp)}")
    except Exception:  # noqa: BLE001
        pass
    body = header + "\n".join(events) + "\n"
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8-sig") as f:
        f.write(body)
    if not events:
        raise RuntimeError("ASS render produced zero events.")
    return out_path


def _ass_filter_path(path: str) -> str:
    """Escape a Windows path for subtitles= (colons/quotes break the graph)."""
    p = os.path.abspath(path).replace("\\", "/")
    return p.replace(":", "\\:").replace("'", "\\'")


def render_caption_png(text: str, out_path: str) -> str:
    from PIL import Image, ImageDraw, ImageFont

    W, H = WIDTH, HEIGHT
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(FONT_PATH, 62)
    except Exception:
        font = ImageFont.load_default()

    # The whole sentence is shown, always. The old code wrapped at 18
    # characters and then took [:6] lines, so a long line lost its tail: the
    # voiceover said "the $0 start I would use, step by step, starting with"
    # and the caption stopped mid-thought. Measured 2026-12-15: ink covered
    # 19.6% of frame height at 52 chars and 23.9% at 66 chars, so the block
    # was already near the room it has -- the fix is to widen and shrink, not
    # to cut words the viewer is hearing.
    _txt = text.upper()
    _widths = (18, 20, 22, 24, 26, 28, 30)
    wrapped = textwrap.wrap(_txt, width=18) or [_txt]
    if len(wrapped) > 6:
        _fits = [textwrap.wrap(_txt, width=w) for w in _widths]
        _fits = [f for f in _fits if f]
        _short = min(_fits, key=len)
        wrapped = next((f for f in _fits if len(f) <= 6), _short)

    # measure block height, shrinking the type until it fits the band
    size, line_h = 62, 82
    while len(wrapped) * line_h > 640 and size > 34:
        size -= 4
        line_h = int(line_h * 0.93)
        try:
            font = ImageFont.truetype(FONT_PATH, size)
        except Exception:  # noqa: BLE001
            break
    block_h = line_h * len(wrapped)
    y = CAPTION_Y_CENTER - block_h // 2

    # Global bright-scene fix: semi-transparent dark pill behind the whole
    # block + stroke 4. White text vanished on white footage (2/8 misses
    # proven 09-16, again [6,7] on passive-2026 despite pill v1); opacity
    # 110->140 guarantees contrast on EVERY video, every scene.
    try:
        draw.rounded_rectangle([70, y - 24, W - 70, y + block_h + 24],
                               radius=26, fill=(0, 0, 0, 140))
    except Exception:  # noqa: BLE001
        pass

    for line in wrapped:
        words = line.split()
        # total width for centering
        widths = []
        for w in words:
            bbox = draw.textbbox((0, 0), w, font=font, stroke_width=4)
            widths.append(bbox[2] - bbox[0])
        space_bbox = draw.textbbox((0, 0), " ", font=font)
        space_w = space_bbox[2] - space_bbox[0]
        total_w = sum(widths) + space_w * (len(words) - 1) if words else 0
        x = (W - total_w) // 2
        for w, ww in zip(words, widths):
            color = "#00FF7F" if is_power_word(w) else "white"
            draw.text((x, y), w, font=font, fill=color,
                      stroke_width=4, stroke_fill="black")
            x += ww + space_w
        y += line_h

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path)
    return out_path


# ---------------- Main assembly ----------------

def validate_demonstrations(script, duration_probe=None):
    import math
    duration_probe = duration_probe or probe_duration
    source_durations = {}
    for i, line in enumerate(script):
        demo = line["demonstration"]
        path = demo["path"]
        if path not in source_durations:
            source_durations[path] = duration_probe(path)
        duration = source_durations[path]
        if (type(duration) not in (int, float) or not math.isfinite(duration)
                or duration <= 0 or demo["end"] > duration):
            raise RuntimeError(f"Line {i}: demonstration interval exceeds readable media")


def demonstration_plan(script, line_durations, duration_probe=None):
    import math
    if len(script) != len(line_durations):
        raise RuntimeError("Demonstrations require one measured duration per spoken line")
    if any(type(d) not in (int, float) or not math.isfinite(d) or d <= 0 for d in line_durations):
        raise RuntimeError("Invalid narration duration")
    validate_demonstrations(script, duration_probe)
    cuts, plan = [], []
    t = 0.0
    for i, (line, dur) in enumerate(zip(script, line_durations)):
        demo = line["demonstration"]
        path, start, end = demo["path"], demo["start"], demo["end"]
        rate = (end - start) / dur
        if not demo["min_rate"] <= rate <= demo["max_rate"]:
            raise RuntimeError(f"Line {i}: full demonstration needs {rate:.3f}x playback, "
                               "outside its reviewed range; revise narration or interval")
        result_at = demo["observed"]["observable_result"]["at"]
        result_seconds = (end - result_at) / rate
        if result_seconds < demo["min_result_seconds"]:
            raise RuntimeError(f"Line {i}: result would be visible for only {result_seconds:.3f}s; "
                               "shorter than the reviewed reading time")
        events = {key: {"source_time": cue["at"],
                        "output_time": t + (cue["at"] - start) / rate,
                        "description": cue["description"]}
                  for key, cue in demo["observed"].items()}
        cuts.append((path, start, dur, "demonstration", line["text"], i, end - start))
        plan.append({"t": round(t, 3), "dur": dur, "src": os.path.basename(path),
                     "source_path": path, "source_sha256": demo["sha256"],
                     "source_start": start, "source_end": end, "playback_rate": rate,
                     "observed_events": events, "result_visible_seconds": result_seconds,
                     "line": i, "text": line["text"], "motion": "demonstration",
                     "review": line["_storyboard"], "match": None})
        t += dur
    return cuts, plan


def demonstration_command(path, start, source_duration, duration, output,
                          lift=None):
    factor = duration / source_duration
    # The grade rides first, on the source pixels, so the letterbox padding
    # stays the pure black the design asks for instead of lifted grey.
    eq = (f"eq=gamma={lift[0]:.2f}:brightness={lift[1]:.3f}," if lift else "")
    vf = (f"setpts=(PTS-STARTPTS)*{factor:.12f},{eq}"
          f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
          f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps=30")
    return ["ffmpeg", "-y", "-ss", f"{start:.6f}", "-t", f"{source_duration:.6f}",
            "-i", path, "-vf", vf, "-an", "-c:v", "libx264", "-preset", "superfast",
            "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30", "-t", f"{duration:.6f}", output]


def create_video(audio_path, videos_folder=None, output_path=None, script=None,
                 niche="finance", line_durations=None,
                 watermark=BRAND_HANDLE, scene_videos=None, **kwargs):
    # backward compat: test_video.py used images_folder=
    if videos_folder is None:
        videos_folder = kwargs.get("images_folder") or kwargs.get("videos_dir")
    if videos_folder is None or output_path is None:
        raise ValueError("videos_folder (or images_folder) and output_path are required")
    if not script:
        raise Exception("Script required")

    from research_engine import require_storyboard
    storyboard, review = require_storyboard(script, topic=kwargs.get("topic"))
    expected_scenes = {line["text"]: [line["demonstration"]["path"]] for line in script}
    if scene_videos is not None and scene_videos != expected_scenes:
        raise RuntimeError("EVIDENCE REQUIRED: scene assets differ from the reviewed storyboard")
    if line_durations is None or len(line_durations) != len(script):
        raise RuntimeError("Measured per-line voice timings are required for demonstrations")
    cuts, cut_plan = demonstration_plan(script, line_durations)
    audio = AudioFileClip(audio_path)
    audio_duration = audio.duration
    audio.close()
    import math
    if (not math.isfinite(audio_duration) or audio_duration <= 0
            or abs(sum(line_durations) - audio_duration) > 0.1):
        raise RuntimeError("Voice timings disagree with the audio; no estimated demonstration sync")

    # Captions as one ASS subtitle file (NOT per-line PNG overlays: their
    # single-frame EOF behavior dropped random lines on this ffmpeg build —
    # proven across 5 videos with rotating misses). One subtitles input,
    # event-timed, zero image streams, zero enable() windows.
    cap_dir = os.path.join(os.path.dirname(os.path.abspath(output_path)), ".captions")
    os.makedirs(cap_dir, exist_ok=True)
    ass_path = os.path.join(
        cap_dir, os.path.splitext(os.path.basename(output_path))[0] + ".ass")
    arabic_captions = build_arabic_caption_plan(script, line_durations, ass_path)
    render_captions_ass(script, line_durations, ass_path, watermark,
                        arabic_drawtext=arabic_captions)

    from concurrent.futures import ThreadPoolExecutor, as_completed

    stem = os.path.splitext(os.path.basename(output_path))[0]
    work_dir = os.path.join(os.path.dirname(os.path.abspath(output_path)), f".cuts_{stem}")
    os.makedirs(work_dir, exist_ok=True)

    # ---- pass 1: render each cut in isolation (low RAM, easy to parallelize) ----
    def _try_cmd(cmd, timeout=300):
        """Run ffmpeg (bounded time), retrying transient spawn crashes."""
        last = None
        for _ in range(2):
            try:
                last = _run(cmd, timeout=timeout)
                if last.returncode not in (SPAWN_CRASH,):
                    return last
            except Exception as e:  # noqa: BLE001
                last = e
                continue
        return last

    _match_rows: list = []

    def render_cut(idx, vid_path, offset, dur, motion, line_text, line_idx, source_duration):
        from qa_engine import inspect_cut
        # Two steps, measured 2026-12-17 on the bytes that killed the Car Repair
        # shift: that take read 15.7/255 mean luma and gamma 1.8 put it at 66.
        # Held under 2.5 because a lift that big is no longer a grade, it is a
        # different picture than the one the crew watched.
        ladder = ((1.7, 0.04), (2.2, 0.08))
        luminance = {"too-dark", "black-frames"}
        out = os.path.join(work_dir, f"cut_{idx:03d}.mp4")
        cmd = demonstration_command(vid_path, offset, source_duration, dur, out)
        result = _try_cmd(cmd, timeout=max(180, int(dur * 20)))
        if getattr(result, "returncode", 1) != 0:
            raise RuntimeError(f"Cut {idx} failed: {str(getattr(result, 'stderr', result))[-800:]}")
        audit = inspect_cut(out, dur, line_text)
        graded = []
        # Only an exposure defect may be repaired here, and only by lifting the
        # same attested interval: frozen footage or a semantic mismatch is a
        # wrong claim, and no grade makes a wrong claim watchable. A missing
        # measurement is refused too -- nothing was learned about the take.
        while (audit["issues"] and not audit["unmeasured"]
               and set(audit["issues"]) <= luminance and len(graded) < len(ladder)):
            lift = ladder[len(graded)]
            again = _try_cmd(demonstration_command(vid_path, offset, source_duration,
                                                 dur, out, lift=lift),
                            timeout=max(180, int(dur * 20)))
            if getattr(again, "returncode", 1) != 0:
                break
            graded.append({"gamma": lift[0], "brightness": lift[1]})
            audit = inspect_cut(out, dur, line_text)
        if audit["issues"] or audit["unmeasured"]:
            raise RuntimeError(
                f"Cut {idx}: technical QA refused the reviewed take: {audit}"
                + (f" -- {len(graded)} exposure repair(s) {graded} did not clear it"
                   if graded else ""))
        # The absolute floors cannot see a wrong-but-related picture (a frying
        # pan under "an oil change shouldn't take three hours" cleared every
        # number the render had). Ask the clip which sentence it illustrates
        # better: its own subject or the line it is about to wear.
        try:
            from visual_matcher import SELF_GAP_FLOOR, self_report_gap
            _gap = self_report_gap(line_text, vid_path)
        except Exception:  # noqa: BLE001
            _gap = None
        if _gap and _gap["gap"] >= SELF_GAP_FLOOR:
            raise RuntimeError(
                f"Cut {idx}: the picture belongs to another subject -- "
                f"{os.path.basename(vid_path)} scores {_gap['own']} on "
                f"\"{_gap['subject']}\" and only {_gap['line']} on the spoken "
                f"line (gap {_gap['gap']} >= {SELF_GAP_FLOOR}). Refused before concat.")
        row = cut_match_row(script, line_idx, vid_path)
        row.update(cut=idx, technical=audit, semantic_basis="human-storyboard-review",
                   storyboard=script[line_idx]["_storyboard"])
        row["visual_gap"] = _gap if _gap else "not-measured"
        # An abstention from the selection ledger is not allowed to be the last
        # word. Measured 2026-12-17 across the 22 cut sheets on disk: 176 aired
        # rows, 24 of them carrying any CLIP number at all, and the water-bottle
        # film that the owner rejected for a gift bag said score_basis "unjudged"
        # on all 8. The judge exists on this machine -- torch and transformers
        # import, visual_matcher.available() True -- and it was pointed at the
        # candidates, not at what aired. So score what aired: three frames of
        # THIS segment against THIS sentence. The gate stays out of it, because a
        # gate that wakes a model is a gate nobody can run twice a minute.
        if row.get("score_basis") != "measured":
            _air = 0.0
            try:
                from visual_matcher import score_video as _svA
                _air = float(_svA(line_text, out) or 0.0)
            except Exception:  # noqa: BLE001
                _air = 0.0
            if _air:
                row["clip_score"] = str(round(_air, 3))
                row["score_basis"] = "measured-air"
            elif _gap and float(_gap.get("line") or 0.0):
                # The self-report ran (its own frames, its own batch): the number
                # is real for this clip and this line even though its gap side
                # abstained. Write it down rather than report nothing.
                row["clip_score"] = str(round(float(_gap["line"]), 3))
                row["score_basis"] = "measured-self-report"
        if graded:
            row["exposure_grade"] = graded
            print(f"   Cut {idx}: exposure repaired with {graded} "
                  f"on the same attested interval")
        _match_rows.append(row)
        return out

    print(f"Rendering {len(cuts)} cuts over {audio_duration:.1f}s ...")
    cut_files = [None] * len(cuts)
    workers = min(4, (os.cpu_count() or 4) // 2 + 1)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(render_cut, i, *c): i for i, c in enumerate(cuts)}
        for fut in as_completed(futs):
            cut_files[futs[fut]] = fut.result()
    print(f"  {len(cut_files)} cuts done. Concat + captions ...")

    concat_list = os.path.join(work_dir, "concat.txt")
    with open(concat_list, "w") as f:
        for cf in cut_files:
            # Absolute forward-slash paths: backslashes are escapes in concat
            # scripts and relative entries resolve against the list file's dir.
            f.write(f"file '{os.path.abspath(cf).replace(chr(92), '/')}'\n")

    # ---- pass 2: concat + burned ASS captions + audio ----
    # Single subtitles input over the concat timeline. No image streams, no
    # overlay chain, no enable() windows — the failure class that ate random
    # captions (single-frame EOF lottery + concat timestamp drift, proven
    # across 6 videos with rotating misses) is architecturally gone.
    # Watermark and English captions ride in ASS; Arabic uses drawtext so
    # HarfBuzz joins the letters. Both caption routes carry short timed pops.
    filters = [
        f"[0:v]subtitles=filename='{_ass_filter_path(ass_path)}'",
    ]
    filters.extend(_arabic_drawtext_filter(p) for p in arabic_captions)
    filter_complex = ",".join(filters) + "[final]"
    cmd_inputs = ["-f", "concat", "-safe", "0", "-i", concat_list]
    audio_stream_idx = 1
    cmd_inputs.extend(["-i", audio_path])

    # sidecar cut plan for sound_engine SFX sync + viewer edit map:
    # hook/loop/proof timestamps so retention surgery knows where the
    # load-bearing seconds are. loop = final-line start (replay point).
    try:
        _starts = [round(sum(line_durations[:i]), 3)
                   for i in range(len(line_durations))]
        _secs = [str(script[i].get("section", "")) for i in
                 range(len(script))]
        _hook_t = next((_t for _t, _s in zip(_starts, _secs)
                        if _s == "hook"), (_starts[0] if _starts else 0.0))
        _proof_t = next((_t for _t, _s in zip(_starts, _secs)
                         if _s == "proof"),
                        (_starts[-1] if _starts else 0.0))
        _loop_t = _starts[-1] if _starts else 0.0
        # MEASURE-1 gap events + re-hook map: every breath/gap between
        # lines is logged (position, duration, kind) with the re-hook
        # timestamp where attention must be re-won (gap end). The gate
        # hears gaps, not totals. Trim input: gaps feed the cutter.
        _gaps, _rehooks = [], []
        try:
            _secs2 = [str(script[i].get("section", "")) for i in
                      range(len(script))]
            for _gi in range(len(_starts) - 1):
                _kind = ("beat" if _secs2[_gi] == "hook" else "breath")
                _gaps.append({"t": round(_starts[_gi + 1], 3),
                              "kind": _kind,
                              "dur": "in-dur (gap assets ride line audio)",
                              "after_section": _secs2[_gi]})
                _rehooks.append(round(_starts[_gi + 1], 3))
        except Exception:  # noqa: BLE001
            pass
        _match = sorted(_match_rows, key=lambda row: row["cut"])
        _mo = [str(_c.get("motion", "")) for _c in cut_plan]
        _counts = {"cuts": len(cut_plan),
                   "zoom": sum(1 for _m in _mo if _m in ("zin", "zout")),
                   "pan": sum(1 for _m in _mo if _m in ("panl", "panr"))}
        with open(os.path.splitext(output_path)[0] + "_cuts.json", "w") as f:
            json.dump({"cuts": cut_plan, "lines": [
                {"t": round(sum(line_durations[:i]), 3), "dur": round(d, 3),
                 "section": script[i].get("section", "")} for i, d in enumerate(line_durations)
            ],
                "edit_map": {"hook_t": _hook_t, "proof_t": _proof_t,
                             "loop_t": _loop_t},
                "gaps": _gaps, "rehook_ts": _rehooks,
                "match": _match,
                "visual": "human-reviewed-source-intervals",
                "storyboard": storyboard, "storyboard_review": review,
                "motion_counts": _counts}, f, indent=2)
    except Exception as exc:
        raise RuntimeError(f"Cannot save demonstration provenance: {exc}") from exc

    cmd = ["ffmpeg", "-y"]
    cmd.extend(cmd_inputs)
    # Single-frame overlays terminate on their own, so -t is a clean stop.
    # -shortest with chained overlays can leave the encoder waiting forever.
    import math as _math
    total_dur = sum(line_durations)
    total_frames = int(_math.ceil(total_dur * 30)) + 5
    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[final]",
        "-map", f"{audio_stream_idx}:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-t", f"{total_dur:.3f}",
        "-frames:v", str(total_frames),
        output_path,
    ])

    print("Assembling final (concat + captions) ...")
    result = _run(cmd, timeout=240)
    if result.returncode != 0:
        print(f"FFmpeg stderr (last 3000 chars): {result.stderr[-3000:]}")
        raise Exception(f"FFmpeg failed: {result.stderr[:500]}")
    # Post-render caption audit: NOTE, not a gate. A bright scene can hide a
    # caption the file really has, so a miss is reported loudly and the
    # render stands -- the owner's eyes are the appeal. A crash in the audit
    # is filed as unknown, because "skipped" and "clean" are not the same
    # answer (B54).
    try:
        audit = audit_captions(output_path, line_durations)
        missing = [i for i, ok in enumerate(audit) if not ok]
        if missing:
            print(f"  WARNING: captions not detected on line(s) {missing} "
                  f"({len(missing)}/{len(audit)}). Check bright scenes.")
        else:
            print(f"  Captions verified on all {len(audit)} lines.")
    except Exception as e:  # noqa: BLE001
        try:
            from safe_state import guard_unknown as _guC
            _guC("render.caption_audit", "note", str(e)[:160], default=True)
        except Exception:  # noqa: BLE001
            pass
        print(f"  Caption audit could not run ({e}) — filed as unknown, "
              "not as verified.")
    # Footage-vs-speech audit: NOTE too, despite the old word "gate" here.
    # It warns on weak lines and files a receipt; it has never refused a
    # ship, and the CLIP model behind it can abstain entirely. What it does
    # NOT do is judge the video: no human review happens in this function.
    try:
        from qa_engine import cross_match
        passes, scores = cross_match(output_path, script, line_durations)
        weak = [i for i, (ok, s) in enumerate(zip(passes, scores)) if s and not ok]
        from qa_engine import LAST_SEMANTIC_AUDIT as _LSA
        print(f"  Footage cross-match: {_LSA.get('detail')}")
        if not (scores and any(scores)):
            # cross_match returns all-True / all-0.0 when CLIP is missing or
            # no frame could be read. That is an abstain, and it used to
            # print "passed" -- the greenest possible lie about a check that
            # never ran. RECORD: nobody is blocked, the blind spot is filed.
            print("  Footage cross-match NOT MEASURED — the audit abstained "
                  f"({_LSA.get('detail') or 'no scores'}). Nothing here says "
                  "the footage matches the words.")
            try:
                from safe_state import guard_unknown as _guS
                _guS("render.footage_cross_match", "record",
                     str(_LSA.get("detail") or "no scores")[:160],
                     default=True)
            except Exception:  # noqa: BLE001
                pass
        elif weak:
            # The receipt has to name the picture. "warned, shipped anyway"
            # said that something was weak and left the reader with a number;
            # the file it was, and whether the same line's frame measured as
            # belonging to ANOTHER line's words, is the fact the next chooser
            # and the owner both need. Measured 2026-12-16 on the shipped wing
            # film: line 2 scored 0.18 to its own words and 0.27 to caption 7,
            # and the only record of that said "warned, shipped anyway".
            def _pics(_i):
                _o = []
                try:
                    for _c in cut_plan:
                        if int(_c.get("line", -1)) == _i:
                            _o.append(os.path.basename(str(_c.get("src") or "")))
                except Exception:  # noqa: BLE001
                    pass
                return _o or ["untracked"]
            _conf = [int(c) for c in (_LSA.get("confused") or [])]
            _bad = ", ".join(f"line {i}={'|'.join(_pics(i))}" for i in weak)
            print(f"  Semantic audit scores per line: {[f'{s:.2f}' for s in scores]}")
            print(f"  WARNING: lines {weak} score below 0.20 -- the picture is "
                  f"not the words: {_bad}"
                  + (f" (relative-score flags on {_conf})" if _conf else "")
                  + ". Not demonstration verification; the audit cannot name "
                     "what a clip shows.")
            try:
                from failreceipt import emit as _emitW
                _emitW("visual", f"visual:weak lines {weak} pics {_bad}",
                       f"warned, shipped anyway; confused={_conf}", -1.0,
                       f"scores={[f'{s:.2f}' for s in scores]}")
            except Exception:  # noqa: BLE001
                pass
        else:
            print(f"  Semantic audit scores per line: {[f'{s:.2f}' for s in scores]}")
            print("  CLIP telemetry found no relative-score flag; this does not verify a demonstration.")
    except Exception as e:  # noqa: BLE001
        try:
            from safe_state import guard_unknown as _guX
            _guX("render.footage_cross_match", "note", str(e)[:160],
                 default=True)
        except Exception:  # noqa: BLE001
            pass
        print(f"  Footage cross-match could not run ({e}) — filed as unknown.")
    # Native 9:16 assert: Shorts must be vertical HD. Warn + receipt on
    # mismatch (fail-open documented: a wrong-size file still ships
    # rather than burning the render; the assert names it loudly).
    try:
        _pr = _run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height",
                    "-of", "csv=p=0", output_path], timeout=30)
        _wh = (getattr(_pr, "stdout", "") or "").strip().split(",")
        _w, _h = int(_wh[0] or 0), int((_wh[1:2] or ["0"])[0])
        if (_w, _h) != (1080, 1920):
            print(f"  WARNING: not native 9:16 ({_w}x{_h}, want 1080x1920).")
            try:
                from failreceipt import emit as _emitV
                _emitV("render", f"non-9:16 output {_w}x{_h}",
                       "shipped with warning", -1.0,
                       str(output_path)[-60:])
            except Exception:  # noqa: BLE001
                pass
    except Exception as _eR:  # noqa: BLE001
        try:
            from safe_state import guard_unknown as _guR
            _guR("render.native_9x16", "record", str(_eR)[:160], default=True)
        except Exception:  # noqa: BLE001
            pass
    # Delete intermediates only after final assembly succeeds.
    shutil.rmtree(work_dir, ignore_errors=True)
    # HELPFULNESS-1 human spot-check: 3 frame grabs plus spoken lines
    # per video, until the join. Eyes hear with ears or leave.
    try:
        spotcheck_artifact(output_path, script, line_durations)
    except Exception:  # noqa: BLE001
        pass
    return output_path


def spotcheck_artifact(final_path: str, script: list = None,
                       line_durations: list = None) -> str:
    """Human spot-check per video: 3 frame grabs (hook, middle, proof)
    plus the spoken lines, into <stem>_spotcheck/. A human opens three
    pictures and reads eight lines: mismatch visible in seconds.
    Required until the retention join grades matching. Never raises
    (returns the dir or '')."""
    try:
        import json as _jsS
        _stem = os.path.splitext(str(final_path or ""))[0]
        _d = _stem + "_spotcheck"
        os.makedirs(_d, exist_ok=True)
        _starts, _t = [], 0.0
        for _dl in (line_durations or []):
            _starts.append(round(_t, 2))
            try:
                _t += float(_dl or 0)
            except Exception:  # noqa: BLE001
                pass
        _total = _t or 30.0
        _marks = [("hook", 1.0),
                  ("middle", round(_total / 2, 1)),
                  ("proof", round(max(1.0, _total - 5.0), 1))]
        _shots = []
        for _name, _ts in _marks:
            _fp = os.path.join(_d, f"{_name}_{_ts}s.png")
            try:
                _run(["ffmpeg", "-y", "-ss", f"{_ts:.1f}", "-i",
                      str(final_path), "-vframes", "1", "-s", "360x640",
                      _fp], timeout=30)
                _shots.append(os.path.basename(_fp))
            except Exception:  # noqa: BLE001
                continue
        _lines = []
        try:
            for _i, _l in enumerate(script or []):
                _lines.append(
                    f"[{_i}] ({(_l or {}).get('section', '')}) "
                    f"{str((_l or {}).get('text', ''))[:120]}")
        except Exception:  # noqa: BLE001
            pass
        with open(os.path.join(_d, "lines.txt"), "w",
                  encoding="utf-8") as _f:
            _f.write("\n".join(_lines) + "\n")
        with open(os.path.join(_d, "meta.json"), "w",
                  encoding="utf-8") as _f:
            _f.write(_jsS.dumps({"shots": _shots,
                                 "checked": False}, indent=1))
        return _d
    except Exception:  # noqa: BLE001
        return ""


if __name__ == "__main__":
    pass
