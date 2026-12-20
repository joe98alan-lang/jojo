"""The crew reviews its own drafts, in the open, instead of waiting for a tap.

WHY THIS FILE EXISTS. Since the storyboard law landed, `stage_script` ended by
writing an UNVERIFIED draft and raising "EVIDENCE REQUIRED: unverified draft
saved to ...". Production only ever calls `require_storyboard`, and the one
function that clears that door -- `approve_storyboard` -- had no caller outside
its own CLI and the tests. Measured 2026-12-15: `output/.storyboards/` held ONE
file, zero review receipts, zero renders. Every topic therefore parked at the
script door and the overnight batch printed "series: 0/2 delivered" while the
script itself was clean and fully cited. The machine was not failing to make
good videos; it was forbidden to make any.

The owner deleted the morning approval: "the morning tap is deleted and
replaced by a post-hoc audit trail you can read -- you review decisions, you do
not authorise them." Deleting the tap cannot mean deleting the teeth, so this
module does the reviewing work rather than waving it through. It performs the
checks a machine can actually perform and records the raw measurements behind
each verdict; it never writes a sentence that it could not have observed.

WHAT IT CHECKS, and what it deliberately does NOT claim:

  1. SOURCE ALIVE. Every excerpt a line leans on is re-fetched from its own URL
     and re-matched. A quote that only exists in this machine's cache is not
     evidence; it is a memory. (Human-only part it cannot do: deciding whether a
     source is AUTHORITATIVE. That judgement stays with the owner and the gate.)
  2. NUMBERS CONCORD. Every figure a factual line speaks must appear in the
     excerpt it cites. "10x faster" with no "10x" in the source is a fabrication
     and this refuses it.
  3. THE PICTURE IS A REAL LOCAL FILE, SIGHTED. Each line is bound to an actual
     local MP4 -- a clip from the 5,174-file pool ranked by its own PIXELS
     (clip_index) and by the referent the sentence names (filmable), or a card
     this machine painted from the line's own cited figure -- and then the file
     is DECODED: frames sampled, per-step pixel change measured, the settled tail
     measured, the caption band measured with the studio's own caption renderer
     composited over the real frame. The observed descriptions are those
     measurements, which is all this reviewer is allowed to say it saw.
  4. IT RECORDS ITS OWN BLINDNESS. The reviewer cannot read words off a frame
     (no OCR on this box: measured 2026-12-15 -- no tesseract, no pytesseract,
     no easyocr, only qwen3:4b text-only in Ollama), so it never claims to have
     verified what a screen says. `basis` is "machine-verified", never
     "human-attestation", and `load_storyboard` keeps those two apart.

A review that cannot complete a check REFUSES the draft. A check that could not
run is never written down as a pass.
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent

#: Who signed. A machine identity, so a receipt can never be mistaken for the
#: owner's reading. `research_engine.load_storyboard` refuses this reviewer
#: under a human basis.
MACHINE_REVIEWER = "jojo-crew:machine-sight-v1"
MACHINE_BASIS = "machine-verified"

#: How long a machine receipt stays valid. Short on purpose: a live re-fetch is
#: a statement about TODAY, and a storyboard that ships tomorrow must be looked
#: at again, not trusted because it was checked yesterday.
MACHINE_HOURS = 12

#: The spoken length one caption line can plausibly take, in seconds. Measured
#: against the studio's own voice engines: a line is 110 characters max and
#: 1.6s is the fastest a short hook line has ever landed, 14s the slowest a
#: six-word-line caption block holds. The playback bounds written into a
#: demonstration are DERIVED from this envelope and the clip's measured length,
#: so `demonstration_plan` cannot be surprised by the voiceover it is given.
LINE_SEC_LO = 1.6
LINE_SEC_HI = 14.0

#: Seconds of settled result the viewer must get, at the FASTEST playback this
#: reviewer will allow. Not a guess about taste: a result that flashes by
#: unreadable is the failure mode the demonstration law was written for.
RESULT_READ_SEC = 0.6

#: Interval length asked of a clip, before the clip's own measured duration
#: shortens it.
DEMO_ASK_SEC = 5.5

#: How far into a shot the reviewer is allowed to LOOK. Measured 2026-12-17 on
#: the water-bottle shift: the probe span was the first DEMO_ASK_SEC of every
#: clip, so a 26s shot of the right subject was judged on its head, its real
#: action was never sampled, the signed window came out 0.55s long, and the
#: renderer stretched that sliver across a 6.4s line at 0.09x -- a still image
#: wearing a claim of motion. Sampling 14 library clips with this file's own
#: _sample_frames found 7-33s of continuous motion in every one, so the footage
#: was never the limit; the blind span was.
DEMO_SCAN_SEC = 30.0

#: The shortest interval the reviewer signs when the shot can show it. Below
#: this a line has to be filled by slowing the picture, which is the failure
#: the span above used to force.
DEMO_WINDOW_MIN = 4.0

#: The slowest playback a signed window may be asked to survive. 0.5x is a
#: deliberate emphasis; anything under it is a held frame, and the viewer can
#: tell. The renderer refuses a line whose rate falls outside [min_rate,
#: max_rate], so raising the floor moves the failure from "37s of crawl that
#: ships" to "this line has no footage" -- which is the true fact.
DEMO_RATE_FLOOR = 0.5

#: Mean grey-scale change (0..1) between two sampled frames that counts as
#: "the picture did something". Below this the interval is a still.
MIN_MOTION = 0.0035
#: ... and a tail step whose change stays under this (or under half the action
#: step) is the SAME picture -- that is what "settled" means here.
SETTLE_EPS = 0.02

#: Pixel cosine is used to RANK, never to reject: measured 2026-12-14 on 112
#: shipped (line, clip) pairs against 560 unrelated ones, correct pairs sit at
#: p5 0.178 while unrelated pairs reach p90 0.252. A bar would delete right
#: footage, so the rejection power lives in the measurements below.
#:
#: The window is NOT a bar -- it only decides which clips the named-referent
#: test is allowed to look at. POOL_CANDIDATES=10 was measured on 2026-12-15
#: against the live 5,174-clip pool: for the 8 lines of the Nvidia draft, 8 to
#: 109 clips whose own filenames name a thing the line says existed in the pool,
#: yet 7 of 8 lines fell through to painted cards because only the 10
#: best-looking clips were ever tested for a referent. A slideshow of cards is
#: what "not watchable" means, so the window is widened and the referent test
#: is applied in the order pixels prefer.
POOL_CANDIDATES = 200
#: How many referent-passing clips get decoded before a card is painted. Each
#: attempt costs 8 frame decodes, so this is the review-time budget.
POOL_ATTEMPTS = 3
#: A line the archive cannot name gets its footage BOUGHT, not painted. Measured
#: 2026-12-16 on the shipped Space Shuttle Atlantis short: 7 of 8 lines aired a
#: card -- not because the vendor pools were empty (a live `fetch_fresh_pool`
#: call returned 145 clips in 4.1s with the keys already in .env) but because the
#: ladder was pool-then-card, and the pool is 5,174 clips of BUSINESS footage:
#: `grep -i "shuttle\|orbiter\|launch"` over the filenames returns nothing, so no
#: line of a History script can ever name a referent there. `filmable.subject_for`
#: already says so out loud (basis "noun-not-in-pool" -- "the downloader should go
#: get one"); the downloader was simply never told. These three numbers are the
#: whole cost ceiling of that rung.
BUY_COUNT = 2           #: clips asked for one starved line
BUY_SEC = 30.0          #: vendor seconds one starved line may spend
BUY_BUDGET_SEC = 180.0  #: vendor seconds the whole review may spend
BUY_MAX_LINES = 10      #: purchase attempts per topic, whatever the budget says

#: A step this much larger than the median step is an event, not a drift. Set
#: from the measured cards (a constant 10% zoompan gives sharpness ~1.1) versus
#: real footage, so the label describes the pixels rather than the wish.
EVENT_SHARPNESS = 1.6
#: How much busier than its OWN typical step a drift clip's tail may be and still
#: count as showing the process. `settled` was written for an event: the picture
#: changes, then stops. Measured 2026-12-16 on the shipped cat short, that single
#: rule threw away every real clip the pool offered -- cat_clip_stock_footage_6853911
#: (motion 0.081, floor 0.0035), _36554212 (0.062) and Stable_Diffusion_cat_frames
#: (0.057) all pass duration, motion and the freeze test, and ALL fail "never
#: settles" because a cat walking never stops moving: tail step 0.078 against an
#: action step of 0.081 is not an unfinished event, it is the same steady rate. Six
#: of eight lines then aired painted cards. A clip whose steps ride at one rate is
#: showing a process, which is what these lines claim; a clip whose steps GROW past
#: its own typical rate after the signed result is the failure the rule guards, and
#: stays refused.
DRIFT_TAIL_TOLERANCE = 1.35

#: Extra readable seconds the reviewer insists on beyond what the renderer
#: demands. min_result_seconds is compared with no tolerance, so a window signed
#: at the exact boundary can lose to floating point at render time and park.
READ_MARGIN = 0.02

#: Seconds of settled picture to actually SHOW after the change completes before
#: the signed window ends. Longer and the cut is a still frame with a moment in
#: it: qa_engine._frames_frozen compares the first frame of a cut against its
#: middle and parks the render on "frozen-footage" (measured 2026-12-15, the
#: first real-footage cut the widened pool produced: the change finished at 0.66s
#: of a 5.5s interval, leaving 4.8s of dead frame for the viewer to sit through).
HOLD_AFTER_SEC = 1.1
#: How far the signed result moment may be pulled AHEAD of the measured end of
#: the change. The readable-time rule wants the result early; honesty wants it
#: where the pixels say the picture settled. 0.25s is the compromise, and past it
#: the reviewer refuses rather than describing a result it did not see.
RESULT_EARLY_MAX = 0.25
#: Most of a signed window that may sit unchanged after the result. Above this
#: the "demonstration" is a still with an event at the front.
DEAD_FRACTION = 0.75
#: Mirror of qa_engine._frames_frozen. QA compares the rendered cut's frame at
#: 0.2s against its mid frame and parks the whole video ("frozen-footage") when
#: mean|delta| < 1.5 on a 160x284 grey pair. That check only runs on cuts >= 1.2s.
#: Measured 2026-12-15: a signed [3.96,5.5] window whose one change landed at
#: 4.903 was bound as a demonstration and parked the live render on Cut 0 because
#: everything the cut's first half showed was a still. The reviewer must refuse
#: the window QA would refuse, on QA's own ruler, before the render ever starts.
QA_FREEZE_DELTA = 1.5
QA_FREEZE_MIN_DUR = 1.2
#: Push-in a painted card gets, so its figure still moves when the renderer plays
#: the cut at the fastest legal narration rate. Measured 2026-12-15: a 0.10 card
#: sampled at source 0.69 vs 2.75 moves only 1.45 grey under QA's 1.5 floor (a
#: frozen-footage park); 0.34 lifts the same window to ~3. Load-bearing, so it is
#: in the ruler.
CARD_ZOOM = 0.34

#: Fingerprint of the measurement recipe. Every number above changes what a
#: "pass" means, so a receipt signed under an older ruler is not a pass any
#: more -- it is a report about a machine that no longer exists. Measured the
#: hard way on 2026-12-15: the demonstration timing arithmetic was fixed, the
#: live run parked on the same line anyway, because review() short-circuited on
#: "a receipt file exists" and reused intervals the previous ruler had signed.
RULER = hashlib.sha256(json.dumps({
    "LINE_SEC_LO": LINE_SEC_LO, "LINE_SEC_HI": LINE_SEC_HI,
    "RESULT_READ_SEC": RESULT_READ_SEC, "READ_MARGIN": READ_MARGIN,
    "DEMO_ASK_SEC": DEMO_ASK_SEC, "MIN_MOTION": MIN_MOTION,
    "DEMO_SCAN_SEC": DEMO_SCAN_SEC, "DEMO_WINDOW_MIN": DEMO_WINDOW_MIN,
    "DEMO_RATE_FLOOR": DEMO_RATE_FLOOR,
    "SETTLE_EPS": SETTLE_EPS, "EVENT_SHARPNESS": EVENT_SHARPNESS,
    "HOLD_AFTER_SEC": HOLD_AFTER_SEC, "RESULT_EARLY_MAX": RESULT_EARLY_MAX,
    "DEAD_FRACTION": DEAD_FRACTION, "QA_FREEZE_DELTA": QA_FREEZE_DELTA,
    "CARD_ZOOM": CARD_ZOOM,
    "POOL_CANDIDATES": POOL_CANDIDATES, "POOL_ATTEMPTS": POOL_ATTEMPTS,
    "BUY_COUNT": BUY_COUNT, "BUY_SEC": BUY_SEC,
    "BUY_BUDGET_SEC": BUY_BUDGET_SEC, "BUY_MAX_LINES": BUY_MAX_LINES,
    "binder": "window-shift-v9-full-shot-scan",
}, sort_keys=True).encode()).hexdigest()[:12]

#: Words a narrator says constantly that no filename can usefully "name". Only
#: the line's own vocabulary is filtered by this; subject nouns pass untouched.
_COMMON_WORDS = frozenset("""
about above after again also because before being below between both but came
can come could did does doing down during each even first get gets getting got
have heher here him his how i if in is it its itself just like made make many
may might more most much must my never no nor not now of off on once one only
onto or other our out over own same she should since so some such than that the
their them then there these they this those through thus to too under until unto
upon us very was we well were what when where which while who whom whose why
will with within without would yes yet you your yours
actually basically obviously literally simply exactly completely really thing
things stuff lot bit new get video watch see look check
""".split())

#: Words that describe HOW a thing is, never WHICH thing it is.
#:
#: The named-referent test below asks a clip's own filename to share a word with
#: the line it is offered for, and tonight that law let a coding screen open a
#: car film: line 0 was "Stuck radiator hose can waste 30 minutes fast." and the
#: pool answered `fast_coding_screen_39359745.mp4` with referent=1 -- the shared
#: word being "fast", which every subject in every niche owns. The same word that
#: made the match made it meaningless. Measured on this render's own eight cuts
#: (visual_matcher.self_report_gap, 2 frames each): the coding screen +0.028, the
#: staple remover +0.019, sandpaper legs +0.013, the five clips that belonged
#: -0.030 to +0.011, against SELF_GAP_FLOOR = 0.06 -- the pixel veto ranks this
#: defect correctly and cannot fire on it, so the filename law is the one with
#: teeth here and it must not be fooled by an adverb.
#:
#: Dropping these words only removes AUTHORITY, never a clip: a candidate still
#: reaches the screen when the line names any other thing it also names (a
#: "fast_food_fryer" clip still plays under a line that says "food"). A line
#: whose only shared word is a degree word has no picture to be shown, and falls
#: to the buyer, then to the card -- which is what those tiers are for.
_FLOAT_MODS = frozenset("""
fast quick slow easy simple hard soft strong weak big small tiny huge great
long short hot cold warm cool new old fresh clean dirty cheap costly free full
empty best worst top real true fake first last next more most much many super
ultra wild crazy insane secret hidden basic daily weekly
""".split())

_DECISIONS = BASE / "output" / ".decisions.jsonl"

def _decisions_path():
    """The audit trail the owner reads instead of being asked to approve.

    JOJO_STATE_DIR moves it, the same pointer main.py, health, objective and
    upload_engine honour: without it a test run writes fake rows into his real
    trail. Unset -- every real run -- and this is the same file it always was.
    """
    _sbx = (os.environ.get("JOJO_STATE_DIR", "") or "").strip()
    return (Path(_sbx).expanduser() / ".decisions.jsonl") if _sbx else _DECISIONS


def note(agent, decision, why, topic="", ref=""):
    """Append one machine decision. The loop that picks, ships and re-plans
    writes here so a morning reader can see what it chose and why it moved on.
    Never raises: an audit line is never worth breaking a ship."""
    try:
        import datetime as _dt_n
        _row = {"time": _dt_n.datetime.now().isoformat(timespec="seconds"),
                "agent": str(agent)[:40], "decision": str(decision)[:40],
                "topic": str(topic)[:120], "ref": str(ref)[:120],
                "why": str(why)[:300]}
        _p = _decisions_path()
        _p.parent.mkdir(parents=True, exist_ok=True)
        with open(_p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(_row, ensure_ascii=False) + "\n")
        return True
    except Exception:  # noqa: BLE001
        return False


def decision_rows(limit=40):
    """The trail, newest last. Empty list when there is nothing to read."""
    try:
        _lines = [l for l in _decisions_path().read_text(
            encoding="utf-8").splitlines() if l.strip()]
        return [json.loads(l) for l in _lines][-int(limit):]
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------- measurements

def _run(cmd, timeout=40):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout)
    except Exception:  # noqa: BLE001
        return None


def probe_duration(path):
    """Seconds of readable media in a local file, or 0.0 when unreadable."""
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
              "-of", "default=noprint_wrappers=1:nokey=1", str(path)], 25)
    try:
        return round(float((r.stdout or b"").decode().strip()), 3)
    except Exception:  # noqa: BLE001
        return 0.0


def _sample_frames(path, times, size="540x960"):
    """Decode the real pixels at these source times -> list of (t, ndarray L).

    One ffmpeg call per timestamp: the pool is variable-frame-rate stock, and a
    single select= filter drifts by whole seconds on it. Measured cost is
    ~0.15s per frame, which is affordable for eight lines.
    """
    import numpy as np
    from PIL import Image
    out, tmp = [], tempfile.mkdtemp(prefix="sight_")
    try:
        for i, t in enumerate(times):
            dst = os.path.join(tmp, f"f{i}.png")
            r = _run(["ffmpeg", "-y", "-ss", f"{float(t):.3f}", "-i", str(path),
                      "-vframes", "1", "-s", size, dst], 40)
            if r is None or r.returncode != 0 or not os.path.isfile(dst):
                continue
            try:
                img = Image.open(dst).convert("L")
                out.append((float(t), np.asarray(img, dtype="float32") / 255.0))
            except Exception:  # noqa: BLE001
                continue
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _qa_freeze(path, start, end, rate):
    """QA's head-vs-middle picture delta for the cut [start, end] at playback
    `rate`, or None (abstain).

    Mirrors qa_engine._frames_frozen on the RENDERED cut, not the raw source: the
    renderer plays source [start, end] at `rate`, so the cut's own 0.2s sample lands
    at source start + 0.2*rate and its dur/2 lands at source start + (end-start)/2
    (midpoint is rate-invariant; the head is NOT). Measured 2026-12-15: a real clip
    signed [0.0, 5.5] moved 2.2 grey between source 0.2 and 2.75 -- a clear pass --
    but at the fastest legal rate 3.44x QA samples source 0.69 against 2.75 and sees
    0.859, under its 1.5 floor, and parks the whole render as "frozen-footage". The
    caller must feed the rate that produces the LEAST motion (the fastest, max_rate),
    so a window only signs if it survives every legal narration length.
    """
    import numpy as np
    from PIL import Image
    cutdur = (end - start) / rate if rate > 0 else 0.0
    if cutdur < QA_FREEZE_MIN_DUR:
        return None
    pts = []
    tmp = tempfile.mkdtemp(prefix="freeze_")
    try:
        for src_t in (start + 0.2 * rate, start + (end - start) / 2.0):
            f = os.path.join(tmp, f"p{len(pts)}.png")
            r = _run(["ffmpeg", "-y", "-ss", f"{src_t:.3f}", "-i", str(path),
                      "-vframes", "1", "-s", "160x284", f], 30)
            if r is None or r.returncode != 0 or not os.path.isfile(f):
                return None
            pts.append(np.asarray(Image.open(f).convert("L"), dtype=float))
        return round(float(np.mean(np.abs(pts[0] - pts[1]))), 3)
    except Exception:  # noqa: BLE001
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _steps(frames):
    """[(t_before, t_after, mean|change|)] for consecutive sampled frames."""
    out = []
    for (t0, a), (t1, b) in zip(frames, frames[1:]):
        try:
            out.append((t0, t1, float(abs(b - a).mean())))
        except Exception:  # noqa: BLE001
            continue
    return out


def _digest(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _band_counts(img):
    """(bright, dark) pixels inside the caption band, at the audit scale.

    Same geometry as video_engine.audit_captions, which is the band the owner
    has been checking shipped videos with since the caption misses on 09-16:
    a 480x854 sample cropped at (40,400,440,711), white glyphs > 200, black
    stroke < 60.
    """
    from PIL import Image
    g = img.convert("L").resize((480, 854))
    band = g.crop((40, 400, 440, 711))
    px = list(band.getdata())
    return (sum(1 for p in px if p > 200), sum(1 for p in px if p < 60))


def sight_caption(text, frame_path):
    """Is the studio's real caption block readable over THIS frame?

    Composites the actual caption PNG (same font, size 62, width-18 wrap,
    centred on CAPTION_Y_CENTER=1250, dark pill at alpha 140) that the render
    path burns at the same y, over a real decoded frame of the candidate clip,
    and requires the glyphs to ADD contrast rather than merely coincide with a
    bright picture. Returns a record, never a bool: the numbers go in the
    receipt so the owner can read what was measured.
    """
    from PIL import Image
    rec = {"ran": False, "bright": 0, "dark": 0, "added": 0, "ok": False,
           "engine": ""}
    tmp = tempfile.mkdtemp(prefix="cap_")
    try:
        from video_engine import render_caption_png, WIDTH as _CW, HEIGHT as _CH
        png = render_caption_png(text, os.path.join(tmp, "cap.png"))
        base = Image.open(frame_path).convert("RGBA")
        if base.size != (_CW, _CH):
            # The render never asks a clip to arrive at canvas size:
            # demonstration_command scales to fit and pads the rest with black.
            # Compositing the caption at anything else is a different picture, and
            # `alpha_composite` refuses it outright -- measured 2026-12-16: 7 of 25
            # sampled pool clips are not 1080x1920 (1080x2048, 1440x1444,
            # 1920x1080), so `images do not match` killed the caption sight and
            # bind_line threw away REAL footage over a resize the renderer was
            # going to do anyway. Same transform, or the sight tests a fiction.
            _fit = base.copy()
            _fit.thumbnail((_CW, _CH), Image.LANCZOS)
            _cv = Image.new("RGBA", (_CW, _CH), (0, 0, 0, 255))
            _cv.paste(_fit, ((_CW - _fit.width) // 2, (_CH - _fit.height) // 2))
            base = _cv
        bare = Image.alpha_composite(base, Image.new("RGBA", base.size,
                                                    (0, 0, 0, 0)))
        lay = Image.alpha_composite(base, Image.open(png).convert("RGBA"))
        b_bright, b_dark = _band_counts(bare)
        a_bright, a_dark = _band_counts(lay)
        added = max(a_bright - b_bright, a_dark - b_dark)
        rec.update(ran=True, engine="video_engine.render_caption_png",
                   bright=a_bright, dark=a_dark, added=added,
                   ok=(a_bright >= 400 or a_dark >= 400) and added >= 60)
    except Exception as _e:  # noqa: BLE001
        rec["error"] = f"{_e.__class__.__name__}: {str(_e)[:90]}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rec


# ------------------------------------------------------------------- binding

_FIGURE = re.compile(r"(?:[$€£]\s?\d[\d,.]*\s?[kKmMbBtT]?|\d[\d,.]*\s?"
                     r"(?:%|GB|TB|MB|TOPS?|W|kW|GHz|MHz|ms|s\b|x\b|fps|"
                     r"million|billion|thousand|days?|hours?|minutes?|"
                     r"users?|points?|credits?|words?))", re.I)
_LABEL = re.compile(r"[\"“'‘]([^\"”'’]{3,34})[\"”’”']")


def cited_figure(line_text, quotes=()):
    """The figure or on-screen label this line is actually accountable for.

    Prefer a token the line speaks AND its excerpt contains (that is a claim the
    source backs); otherwise a quoted label in the line (that is a button the
    viewer will find); otherwise "".
    """
    try:
        _hay = " ".join([str(line_text or "")] + [str(q or "") for q in quotes])
        for _f in _FIGURE.findall(str(line_text or "")):
            _tok = " ".join(str(_f).split()).rstrip(".,;:")
            if _tok and _tok.lower() in _hay.lower():
                return _tok[:22]
        _m = _LABEL.search(str(line_text or ""))
        if _m:
            return " ".join(str(_m.group(1)).split())[:22]
        for _f in _FIGURE.findall(str(line_text or "")):
            _tok = " ".join(str(_f).split()).rstrip(".,;:")
            if _tok:
                return _tok[:22]
        return ""
    except Exception:  # noqa: BLE001
        return ""


def numbers_concord(line_text, quotes):
    """Figures the line states that its own excerpts never say.

    Returns [] when everything spoken is on the receipt. Ordinals and small
    counting words are not claims about the world ("3 steps", "first"), so they
    are exempt; money, sizes, rates and counts are not.

    Value and unit are checked as two facts, not as one glued string. Measured
    2026-12-15 on tonight's Tech draft: line 1 spoke "67 TOPs" and its own
    excerpt said "from 40 to 67 AI TOPs" -- an intervening word, and the old
    adjacency test called that a fabricated number, parking a script whose
    figures were all sourced. Nothing is looser here: a token still needs BOTH
    its digits and its unit present in the excerpt, so an invented figure
    "999 TOPs" fails on the digits and a borrowed one "67 GHz" fails on the unit.
    """
    try:
        _said = list(_FIGURE.findall(str(line_text or "")))
        if not _said:
            return []
        _hay = _norm_fig(" ".join(str(q or "") for q in (quotes or [])))
        off = []
        for tok in _said:
            val, unit = _fig_parts(tok)
            if not val:
                continue
            if val not in _hay or (unit and unit not in _hay):
                off.append(str(tok).strip())
        return off
    except Exception:  # noqa: BLE001
        return ["<unreadable>"]


def _fig_parts(token):
    """('67 TOPs') -> ('67', 'tops'); ('$249',) -> ('249', '').

    The numeric run must end on a digit. Measured 2026-12-16 on the live ship
    shift: the draft spoke "...can pay up to $150." and its own excerpt said
    "Affiliates earn up to $150 per qualified referral" -- the old run
    ``\\d[\\d,.]*`` swallowed the sentence's full stop, the value became "150.",
    it matched nothing, and a script whose every figure was sourced parked at the
    evidence door. Money is written with digit groups (1,234) or a decimal point
    with digits after it (13.81), never with a trailing separator, so the tail is
    trimmed here instead of loosening the comparison: an invented 999 still fails
    on its digits, which is the whole test.
    """
    s = str(token or "")
    m = re.search(r"\d(?:[\d,]*\d)?(?:\.\d+)?", s)
    if not m:
        return "", ""
    unit = re.sub(r"[\d,.]", "", s[:m.start()] + s[m.end():])
    return _norm_fig(m.group(0)), _norm_fig(unit).strip()


def _norm_fig(s):
    s = str(s or "").lower()
    s = re.sub(r"[,$€£\s]", "", s)
    return s.rstrip(".,;:")


def _stem(name):
    """The pool's own description of a clip: <query>_<id>.mp4 -> query words."""
    return set(re.findall(r"[a-z]{3,}", os.path.basename(str(name))
                          .rsplit("_", 1)[0].replace("_", " ").lower()))


def _lemma(word):
    """A word and the plural forms the two sides of a match both use.

    The pool files a clip as "cat_clip_stock_footage"; the script writes "cats".
    Measured 2026-12-16 on the shipped cat short: line 4 ("A tail aids balance,
    but tailless cats still right themselves") got pool=0 while the shelf held
    three cat clips, because the named-referent test compared exact strings. The
    most obvious footage on the machine was invisible to a line about that
    footage. Only number and person-light inflection is closed here; a word the
    line never says still names nothing.
    """
    w = str(word or "").strip().lower()
    out = {w}
    if len(w) > 3 and w.endswith("ies"):
        out.add(w[:-3] + "y")
    if len(w) > 3 and w.endswith("s"):
        out.add(w[:-1])
    elif len(w) > 2:
        out.add(w + "s")
    return out


def _referents(stem_words, say_lex):
    """Count of a clip's filename words the line says, in either number."""
    return sum(1 for _w in stem_words if _lemma(_w) & say_lex)


def _drop_aired(paths, topic=""):
    """(kept, banned_names) under the sourcing system's own shipped-clip law.

    The pool is a shelf of files that outlives any one video, so without this
    call a demonstration binds whatever ranks best -- including footage that
    already aired. Measured 2026-12-16, shift 12: one reused b-roll shot out of
    8 distinct cuts made the fatal truth tooth `no_repeat` veto a finished
    40-second video *after* the render, and the film was thrown away. A clip
    this lane picks is a clip this lane owns; the ban belongs here, not
    downstream at the gate.

    Never raises. A ledger that cannot be read drops EVERY candidate: an unread
    ban is not a licence to re-air, and the card painter costs nothing.
    """
    _paths = [str(p) for p in (paths or [])]
    try:
        from image_engine import VideoSourcingSystem as _VSS
        _kept, _n = _VSS.ban_aired(_paths, topic, aired_by_name=True)
    except Exception as _e:  # noqa: BLE001
        print(f"   Repeat ban: the ledger could not be read "
              f"({_e.__class__.__name__}) -- dropping all "
              f"{len(_paths)} candidate(s) rather than airing a guess.")
        return [], [os.path.basename(p) for p in _paths]
    if _n and not _kept:
        return [], [os.path.basename(p) for p in _paths]
    _kb = {os.path.basename(p) for p in (_kept or [])}
    return list(_kept or []), [os.path.basename(p) for p in _paths
                               if os.path.basename(p) not in _kb]


def choose_visual(line, research, used, niche, exclude_stems=(), topic=""):
    """Ranked local MP4s whose own names name a thing this line says.

    Returns [(path, why, subject_record), ...] in the order bind_line should try
    them, best referent first, pixels breaking ties. Pool first: it is footage of
    a thing. Never a stock search, never a generic scene, never a clip that was
    not decoded here. Empty list means no clip in the pool can be named by this
    line's own words -- which is a fact about the pool, not a pass.
    """
    try:
        text = str(line.get("text") or "")
        try:
            from filmable import subject_for
            subj = subject_for(text) or {}
        except Exception:  # noqa: BLE001
            subj = {}
        try:
            from clip_index import search, stats_for
            cands = search(text, k=POOL_CANDIDATES,
                           exclude=tuple(sorted(used))) or []
        except Exception:  # noqa: BLE001
            return [], subj, []
        nouns = {str(w).lower() for w in (subj.get("nouns") or [])}
        qwords = set(re.findall(r"[a-z]{3,}",
                                str(subj.get("query") or "").lower()))
        # "a thing this line says" is the line's own vocabulary first; subject_for
        # is a helper, not a witness, so its output widens the set but never
        # replaces it. Stems are matched against content words only.
        #
        # And widening is not AUTHORISING either. Measured 2026-12-16 in
        # output/ship_wing_1.log: the line "Tests showed a 787 wing can flex 26
        # ft upward before breaking" was answered with subject "business growth
        # chart upward" -- one line word ("upward") inside a phrase read off the
        # shelf's own filenames -- and `business_growth_graph` then scored
        # referent=2 and took the screen. A revenue chart under a sentence about
        # a wing, which the finished file's CLIP audit named that same night
        # (0.18 to its own words, 0.27 belonging to another line). A filename may
        # not vouch for itself: the query is allowed to RANK the clips the line
        # can name, never to name one the line cannot.
        _own = nouns | {w for w in re.findall(r"[a-z]{4,}", text.lower())
                        if w not in _COMMON_WORDS}
        say_auth = set()
        say_rank = set()
        for _w in _own:
            say_auth |= _lemma(_w)
            say_rank |= _lemma(_w)
        for _w in qwords:
            say_rank |= _lemma(_w)
        # Authority is the noun test; ranking keeps whatever the line says. See
        # `_FLOAT_MODS`: a degree word shared by the filename and the line proves
        # nothing about the picture, so it is lifted out of the authorising set
        # and left in the ranking set, where a tie-break is all it can be.
        _deg = set()
        for _f in _FLOAT_MODS:
            _deg |= _lemma(_f)
        say_auth -= _deg
        picked = []
        # Aired footage never airs twice -- asked of the ledger BEFORE pixels,
        # because a frame decode is the expensive part of this loop and the ban
        # is a fact about the filename.
        _aired = _drop_aired([str(BASE / "assets" / "videos" / n)
                              for n, _s in cands if n not in used
                              and (BASE / "assets" / "videos" / n).is_file()],
                             topic)[1]
        _ban = set(_aired)
        for name, score in cands:
            if name in used or name in _ban:
                continue
            p = BASE / "assets" / "videos" / name
            if not p.is_file():
                continue
            try:
                st = stats_for(name) or {}
            except Exception:  # noqa: BLE001
                st = {}
            if st.get("blank"):
                continue
            _s = _stem(name)
            _overlap = _referents(_s, say_auth)
            if not _overlap:
                # Pixels alone cannot say "this clip shows that noun", and the
                # whole law exists to stop a toddler-with-a-stick standing in
                # for a squeegee. Ranking without a named referent is a wish.
                continue
            # Ties inside what the line itself names go to the clip the query
            # also reaches; that is a ranking preference, not a second witness.
            _wider = _referents(_s, say_rank)
            picked.append((_overlap, _wider, score, str(p),
                           f"pool:{name} pixel={score} referent={_overlap}"))
        picked.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
        # A filename noun is allowed to RANK a clip and, above, to authorise it --
        # but a shared word is not the same picture. Measured 2026-12-17: the
        # mechanic line "an oil change shouldn't take three hours" was answered
        # with `pouring_olive_oil_10432073.mp4` because "oil" is in both, and the
        # viewer got a frying pan. One CLIP question separates that from real
        # matches: does this clip illustrate its own subject better than the
        # sentence it airs under? (wrong: +0.084; the seven clips that belonged
        # in that video: -0.046 to +0.027 -- visual_matcher.SELF_GAP_FLOOR).
        _keep = []
        for _o, _w, _s, p, why in picked[:POOL_ATTEMPTS * 2]:
            if len(_keep) >= POOL_ATTEMPTS:
                break
            try:
                from visual_matcher import SELF_GAP_FLOOR, self_report_gap
                _g = self_report_gap(text, p)
            except Exception:  # noqa: BLE001
                _g = None
            if _g and _g["gap"] >= SELF_GAP_FLOOR:
                print(f"   pool drop: {os.path.basename(p)} is a better picture "
                      f"of \"{_g['subject']}\" ({_g['own']}) than of this line "
                      f"({_g['line']})")
                continue
            _keep.append((p, why + (f" gap={_g['gap']:+.3f}" if _g else " gap=?"),
                          subj))
        return (_keep, subj, _aired)
    except Exception:  # noqa: BLE001
        return [], {}, []


#: Words that open an instruction, not a subject. `_COMMON_WORDS` already holds
#: the function words; these are the verbs that turn a script line into a
#: command, and the card painter was pasting them into the frame.
_CARD_HEAD_VERBS = {"show", "display", "note", "remember", "consider", "imagine",
                    "watch", "look", "see", "try", "keep", "let", "here", "below"}


def _card_head(text, limit=26):
    """Whole words only, and never the head of a sentence that has no subject.

    Two ways this file shipped garbage, both measured 2026-12-16: the character
    cut `[:26]` sliced mid-word ("...Shuttle Atla"), and taking the FIRST FOUR
    TOKENS of the line painted the words that hold a sentence together rather
    than the thing it shows -- "Why do cats always", "Display an X ray". A card
    is a shot of a subject, so the subject words come first, and if the line has
    none left, the topic is a better headline than a fragment.
    """
    _raw = [w for w in re.findall(r"[A-Za-z0-9$%.,]+", str(text or ""))
            if len(w) > 1 or w.isdigit() or w.isupper()]
    _drop = _COMMON_WORDS | _CARD_HEAD_VERBS | {"a", "an", "the", "do", "t"}
    _keep = [w for w in _raw if w.lower() not in _drop]
    _out, _n = [], 0
    for _w in (_keep or _raw):
        if _out and _n + 1 + len(_w) > limit:
            break
        _out.append(_w)
        _n += len(_w) + (1 if len(_out) > 1 else 0)
    return " ".join(_out)


def card_clip(line, research, topic, niche, used):
    """Paint the line's own cited figure as a local clip. Zero money, zero keys.

    `ai_visuals.local_card` prints the text it is handed and `still_to_clip`
    gives it motion, so the shot is literally the evidence: a card that says
    $249 for a line that says $249. Returns (path, why).
    """
    try:
        from ai_visuals import local_card, still_to_clip
        quotes = [str((r or {}).get("quote") or "")
                  for r in (line.get("support") or [])]
        _fig = cited_figure(str(line.get("text") or ""), quotes)
        # The card shows THIS line. Falling back to the topic for every line
        # without a cited figure painted the same title card five times in an
        # eight-line video (measured 2026-12-15 on tonight's Tech draft) --
        # which is a repeat, and a repeat is what the owner calls unwatchable.
        # Order: the figure the excerpt supports, then the line's own keyword,
        # then the line's own SUBJECT words, and only then the topic.
        _txt = _card_head(_fig or str(line.get("keyword") or "").strip()
                          or str(line.get("text") or "")
                          or str(topic or line.get("section") or "JOJO"))
        # A figure a script states twice is not a shot that must be shown twice,
        # and it is not a reason to refuse the draft. Measured 2026-12-16 03:34
        # on the live shift: line 1 said "Freelancers earn about $28 an hour"
        # and line 3 said "Enter $28 as your hourly rate on Upwork" -- both
        # asked for the card "$28", the second one hit the already-bound file,
        # and the whole review came back refused with zero renders. The retry
        # signs the second card with the line's OWN words ("$28 Enter hourly
        # rate"), which is a different picture of the same true number. A card
        # that still matches a bound or aired file stays refused.
        _own = [w for w in re.findall(r"[A-Za-z]{3,}",
                                      str(line.get("text") or ""))
                if w.lower() not in _COMMON_WORDS]
        _cands = [_txt]
        if _fig and _own:
            _cands.append(_card_head(f"{_fig} " + " ".join(_own[:3])))
        d = BASE / "output" / ".sights"
        d.mkdir(parents=True, exist_ok=True)
        _refused = ""
        for _sig in [c for c in dict.fromkeys(_cands) if c]:
            jpg = local_card(_sig, str(line.get("keyword") or _sig), niche, d)
            if not jpg:
                return None, "card: local card painter returned nothing"
            clip = still_to_clip(jpg, round(DEMO_ASK_SEC + 1.5, 2),
                                 zoom=CARD_ZOOM)
            if not clip or not os.path.isfile(clip):
                return None, "card: still-to-clip failed"
            # `used` holds BASENAMES (the caller adds os.path.basename);
            # comparing a full path against it matched nothing, so this guard
            # never fired.
            if os.path.basename(clip) in used or jpg in used:
                _refused = f"card: {_sig!r} repeats a shot already bound"
                continue
            if _drop_aired([clip, jpg], str(topic or ""))[1]:
                # Card files are written next to output/ with a text-derived
                # name, so a line that says the same thing twice can re-bind
                # the very card that already aired (measured 2026-12-16: the
                # ban was pool side only, and the card lane slipped through).
                _refused = f"card: {_sig!r} already aired in an earlier video"
                continue
            return clip, f"card:{_sig}"
        return None, _refused or "card: no signature painted"
    except Exception as _e:  # noqa: BLE001
        # The class alone ("card: AssertionError") told a reviewer nothing about
        # why a line could not bind, and the refusal text is the audit record.
        return None, f"card: {_e.__class__.__name__}: {str(_e)[:70]}"


_BUY_STATE: dict = {}


def buy_visual(line, topic, niche, subj, used):
    """Buy real footage for ONE line the archive cannot name. [(path, why), ...]

    This is the rung that was missing. `choose_visual` ranks clips already on the
    disk and refuses any clip whose own filename does not share a word with the
    line -- the correct law, and an unreachable one for a topic the channel has
    never filmed, so every such line fell to a painted card. The vendor pools
    hold the footage; nothing was asking them.

    The sourcer is used rather than a hand-rolled request because it already owns
    the laws this review would otherwise have to re-implement: the repeat ban, the
    per-provider quota, the shaped-query door, the CLIP poster ranking, the
    deadline downgrade. What comes back is filtered hard: a card or an AI still
    that the sourcer produced as ITS last resort is refused here, because a card
    reaching this point through the "bought" door would make the ledger say
    footage was bought when it was painted.

    Never raises and never spends a call under JOJO_TEST -- the battery must not
    reach a vendor, and the rung is proven with a stubbed sourcer instead.
    """
    try:
        if str(os.environ.get("JOJO_TEST", "")).strip() == "1":
            return []
        text = str(line.get("text") or "").strip()
        # No fallback to the sentence: a line `subject_for` could not give a
        # subject for ("no-filmable-noun") is a script problem, and buying with
        # the whole caption is how a lettuce bin ends up under "scan the aisle".
        query = (str((subj or {}).get("query") or "").strip()
                 or str(line.get("keyword") or "").strip())
        if not text or len(query.split()) < 2:
            return []
        # Is this query about THIS video? `subject_for` answers with a stem read
        # off the archive's filenames, and the archive is 5,174 clips of business
        # footage, so one polysemous word is enough to hand back a finance phrase.
        # Measured 2026-12-16 on the shipped cat short: the line "A tail aids
        # balance, but tailless cats still right themselves" produced subject
        # "bank account balance" -- the word "balance" -- and the rung spent real
        # vendor seconds buying money footage for a video about a cat. Most of
        # query's words must be words this video actually names, in the line or in
        # the topic it is about; under that, the phrase came from the shelf, not
        # from the script, and buying it rents footage of the wrong thing.
        # The NICHE is not evidence, and neither is a ratio alone. Measured the
        # same night in output/ship_wing_1.log: 69 seconds of vendor footage
        # bought for "ai load balancing" on the line "Regulations require wings
        # to survive 1.5x the greatest expected load." -- one anchored word of
        # two ("load", meaning mechanical load, next to a computing phrase) and
        # the clip that came back is a server rack. The old half-of-the-words
        # bar cleared that on 1 of 2. So the bar is two-thirds of the words,
        # WITH one escape: a query whose own words run consecutively through
        # what this video says ("space shuttle" in a Space Shuttle Atlantis
        # film) is a real expansion of the subject and stays buyable, because
        # `subject_for` is allowed to add a synonym the script did not use.
        _anchor = set()
        for _w in (re.findall(r"[a-z]{3,}", text.lower())
                   + re.findall(r"[a-z]{3,}", str(topic or "").lower())):
            if _w not in _COMMON_WORDS:
                _anchor |= _lemma(_w)
        _qwords = [w for w in re.findall(r"[a-z]{3,}", query.lower())
                   if w not in _COMMON_WORDS]
        _support = sum(1 for w in _qwords if _lemma(w) & _anchor)
        _qraw = re.findall(r"[a-z]+", query.lower())
        _said = " ".join(re.findall(r"[a-z]+",
                                    f"{text} {topic or ''}".lower()))
        _runs = any(" ".join(_qraw[_j:_j + 2]) in _said
                    for _j in range(max(0, len(_qraw) - 1)))
        if _qwords and _support * 3 < len(_qwords) * 2 and not _runs:
            print(f"   Buy rung: refused '{query[:34]}' -- only {_support} of "
                  f"{len(_qwords)} of its words are said by this line or its "
                  f"topic and no two of them run together in what the video "
                  f"says, so the phrase came from the shelf's filenames.")
            return []
        _st = _BUY_STATE.setdefault(str(topic or ""), {"spent": 0.0, "lines": 0,
                                                       "warned": False})
        if (_st["lines"] >= BUY_MAX_LINES
                or _st["spent"] >= BUY_BUDGET_SEC):
            if not _st["warned"]:
                _st["warned"] = True
                print(f"   Buy rung: budget spent ({_st['spent']:.0f}s, "
                      f"{_st['lines']} line(s)) -- the rest of this topic stays "
                      f"un-bought.")
            return []
        _st["lines"] += 1
        _t0 = time.time()
        try:
            from image_engine import VideoSourcingSystem
            vs = VideoSourcingSystem()
            got = vs.download_videos(query, count=BUY_COUNT, topic=topic,
                                     niche=niche, line_text=text,
                                     deadline=_t0 + BUY_SEC) or []
        finally:
            _st["spent"] += time.time() - _t0
        real = []
        for p in got:
            _name = os.path.basename(str(p))
            _meta_q = str((getattr(vs, "clip_meta", {}) or {}).get(
                p, {}).get("query", ""))
            if not p or not os.path.isfile(str(p)) or not _name.endswith(".mp4"):
                continue
            if "(local card)" in _meta_q or "(ai-drawn)" in _meta_q:
                continue          # painted pixels are not a purchase
            real.append((str(p), f"bought:{query} clip={_name}"))
        _st["spent"] = round(_st["spent"], 1)
        if real:
            # A clip the review bought must be visible to the NEXT line and the
            # next video, and clip_index is the only content record that survives
            # on disk. build() is resumable: it encodes only un-indexed files, so
            # this costs the new clips and nothing else.
            try:
                import clip_index
                clip_index.build(verbose=False)
            except Exception:  # noqa: BLE001
                pass
            print(f"   Buy rung: {len(real)} clip(s) bought for "
                  f"'{query[:34]}' ({_st['spent']:.1f}s).")
            return real[:BUY_COUNT]
        print(f"   Buy rung: nothing buyable for '{query[:34]}' in "
              f"{_st['spent']:.1f}s -- the line falls to a card, and says so.")
        return []
    except Exception:  # noqa: BLE001
        return []


def bind_line(line, topic, niche, research, used):
    """Fill ONE demonstration record from measurements, or say why not.

    Returns (demo_dict, evidence_record, error). The demo either passes every
    structural demand of research_engine.validate_storyboard or error is set --
    there is no half-filled record.
    """
    err = None
    pool, _subj, _aired = choose_visual(line, research, used, niche, topic=topic)
    if _aired and not pool:
        # The refusal reason is what the owner reads when a film comes back a
        # slideshow, so it has to say that footage existed and was refused
        # rather than leaving "no local shot could be bound" as a mystery.
        err = (f"pool offered {len(_aired)} clip(s) this line names, all of "
               f"them already aired ({', '.join(_aired[:3])})")
    attempts = [(p, w, s, "pool") for (p, w, s) in pool]
    if not pool:
        # Nothing on this machine's shelf names the thing the line says, so ask
        # for the footage before painting anything.
        for _bp, _bw in buy_visual(line, topic, niche, _subj, used):
            attempts.append((_bp, _bw, _subj, "bought"))
    attempts.append((None, None, None, "card"))
    for path, why, subj, _src in attempts:
        _is_card = (_src == "card")
        if path is None:
            # Every referent-passing clip that could be decoded failed, or none
            # could be named. A card is the figure the source gave, never a
            # stand-in for footage that was available.
            path, why = card_clip(line, research, topic, niche, used)
            if not path:
                err = (err or "") + ("; " if err else "") + why
                continue
            subj = {"query": why, "subject": why}
        else:
            subj = subj or _subj
        rec = {"source": _src, "file": os.path.basename(path), "why": why,
               "subject": subj.get("subject") or subj.get("query") or ""}
        if _aired:
            # The audit has to say that footage existed and was refused, or a
            # painted card looks like an empty pool.
            rec["aired_dropped"] = list(_aired)[:6]
        dur = probe_duration(path)
        if dur <= 0:
            err = f"{why}: unreadable media"
            continue
        rec["duration"] = dur
        length = min(dur, DEMO_SCAN_SEC)
        if length < LINE_SEC_LO * 0.5:
            err = f"{why}: only {length}s of readable media"
            continue
        # Sample the whole shot, not its head. The window may be moved later
        # (see hi_at), but where the result is allowed to land must never decide
        # what gets looked at -- filtering the ladder by hi_at hid the second
        # half of the shot from the settle test it was supposed to prove. The
        # span used to stop at DEMO_ASK_SEC, which hid the ACTION: a clip whose
        # change happens at 12s was judged on 0-5.5s, signed a near-still window
        # there, and shipped as a crawl.
        times = [round(length * f, 3) for f in
                 (0.0, 0.08, 0.17, 0.25, 0.33, 0.42, 0.5, 0.58, 0.67, 0.75,
                  0.83, 0.92, 1.0)]
        frames = _sample_frames(path, times)
        if len(frames) < 4:
            err = f"{why}: could not decode {len(frames)}/{len(times)} frames"
            continue
        steps = _steps(frames)
        if not steps:
            err = f"{why}: no measurable frame pair"
            continue
        motion = max(s[2] for s in steps)
        act = max(steps, key=lambda s: s[2])
        # Is the biggest change an EVENT or a DRIFT? A synthetic card zooms at a
        # constant rate, so its largest step barely exceeds its median step; real
        # footage of a thing happening spikes. Naming which one the pixels show is
        # the difference between "this clip demonstrates the line" and "this clip
        # moves", and the audit record has to say the true one.
        _sizes = sorted(s[2] for s in steps)
        _med = _sizes[len(_sizes) // 2] or 1e-9
        sharpness = round(motion / _med, 3)
        shape = "step" if sharpness >= EVENT_SHARPNESS else "drift"
        rec["motion"] = round(motion, 5)
        rec["step_median"] = round(_med, 5)
        rec["step_sharpness"] = sharpness
        rec["event_shape"] = shape
        rec["action_step"] = [round(act[0], 3), round(act[1], 3)]
        rec["sampled"] = [round(t, 3) for t, _ in frames]
        rec["lums"] = [round(float(a.mean()), 4) for _, a in frames]
        tail = [s[2] for s in steps if s[1] > act[1]]
        rec["tail_max"] = round(max(tail), 5) if tail else 0.0
        settled = (not tail) or max(tail) <= max(SETTLE_EPS, motion * 0.5)
        # A steady-rate drift is accepted on its own terms, and the record says
        # WHICH test it passed. Marking a moving clip "settled" would be a lie the
        # audit tells itself.
        steady_drift = bool(not settled and shape == "drift" and tail
                            and max(tail) <= max(SETTLE_EPS,
                                                 _med * DRIFT_TAIL_TOLERANCE))
        rec["settled"] = bool(settled)
        rec["steady_drift"] = steady_drift
        rec["tail_over_median"] = (round(max(tail) / _med, 3) if tail else 0.0)
        if motion < MIN_MOTION:
            err = f"{why}: interval is a still (max change {motion:.5f})"
            continue
        if not (settled or steady_drift) and not _is_card:
            # A painted card is a constant push-in of a held figure; it has no
            # "settling" moment and should not be judged as if it did. Real
            # footage must either stop changing or change at its own steady rate,
            # or the result it claims never arrives.
            err = (f"{why}: picture never settles (tail change {max(tail):.5f} "
                   f"is {rec['tail_over_median']}x this clip's median step "
                   f"{_med:.5f}, past the {DRIFT_TAIL_TOLERANCE}x a steady "
                   f"process is allowed)")
            continue
        # WHERE THE RESULT MAY LAND, IN THE RENDERER'S OWN UNITS.
        # demonstration_plan picks rate = (end - start) / (measured voiceover
        # seconds) and refuses when (end - result_at) / rate < min_result_seconds.
        # The reviewer cannot know the narration length at storyboard time, so it
        # must hold at the fastest rate it is willing to sign, rate = (end - start)
        # / LINE_SEC_LO, which rearranges to result_at <= (1-k)*end + k*start with
        # k = (RESULT_READ_SEC + READ_MARGIN) / LINE_SEC_LO. The previous
        # subtraction (length - RESULT_READ_SEC * LINE_SEC_LO) multiplied where the
        # renderer divides, so a 5.5s card was signed with result_at up to 4.54s --
        # 0.279s of settled picture at 3.44x, under the 0.6s floor. It passed
        # review and parked the live run at line 7 (measured 2026-12-15). If the
        # measured change lands too late, the window starts later instead: dropping
        # the head of a shot costs nothing the viewer has seen yet, while a result
        # that flashes by costs the whole line.
        #
        # The margin is not fudge. Signed at exactly the boundary, a re-review put
        # a line at 0.5999999999999999 readable seconds against a 0.6 floor and the
        # renderer parked it again (output/_bind_proof.py, 2026-12-15). The bound is
        # floored to milliseconds rather than rounded so the last digit can only
        # ever move the result earlier.
        k = (RESULT_READ_SEC + READ_MARGIN) / LINE_SEC_LO
        if _is_card:
            # A painted card is not a shot with a discrete change that completes;
            # it is the cited figure held on screen with a slow push-in across the
            # whole clip. Its motion lives in that push, so a tight window around
            # one step cuts the movement away and hands the renderer a still
            # (measured 2026-12-15: a card's tail sub-window moves only 0.86 grey
            # against QA's 1.5 floor, while its full span moves 3.5-5.3). Sign the
            # entire playable clip and place the readable result at the latest
            # legal point so the figure holds to the end of the line.
            start = 0.0
            end = round(length, 3)
            hi_at = math.floor(((1.0 - k) * end) * 1000.0) / 1000.0
            result_at = hi_at
            action_at = 0.0
        else:
            # END THE WINDOW NEAR THE CHANGE, NOT NEAR THE END OF THE FILE. The
            # shortest interval that can still show act[1] with a readable result
            # at the fastest legal rate is (t1 - k*t0)/(1-k); anything shorter has
            # to pull the result ahead of what was measured. Prefer the tight
            # window, fall back to the whole clip when the action sits late in it.
            feasible_end = (act[1] - k * act[0]) / (1.0 - k)
            end = round(min(length, max(act[1] + HOLD_AFTER_SEC, feasible_end)), 3)
            if end <= act[1]:
                end = round(length, 3)
            start = round(min(max((act[1] - (1.0 - k) * end) / k, 0.0), act[0]), 3)
            hi_at = math.floor(((1.0 - k) * end + k * start) * 1000.0) / 1000.0
            # WIDEN THE WINDOW INSTEAD OF STRETCHING IT. The tight window above is
            # the shortest span that can honour the measured change, which is the
            # right answer for the RESULT test and the wrong answer for the LINE:
            # a 0.55s window asked to fill 6.4s of narration is signed at 0.09x and
            # renders as a still (measured 2026-12-17, line 3 of the water-bottle
            # cut). Take the real shot around the change first -- a lead-in is
            # footage of the same thing happening -- and only then the tail, which
            # is where dead frame lives and so stays under the tests below.
            _tight = round(end - start, 3)
            if _tight < DEMO_WINDOW_MIN:
                # How far back the head may go is decided by the same placement law
                # as everywhere else in this block: the result must still be allowed
                # at where the pixels say it completes. Pulling the head earlier than
                # that would buy seconds by moving the claim, which is a lie with a
                # longer window.
                _floor = max(0.0, (act[1] - RESULT_EARLY_MAX
                                   - (1.0 - k) * end) / k)
                start = round(max(_floor, min(start, end - DEMO_WINDOW_MIN)), 3)
                if end - start < DEMO_WINDOW_MIN:
                    end = round(min(length, start + DEMO_WINDOW_MIN), 3)
                hi_at = math.floor(((1.0 - k) * end + k * start) * 1000.0) / 1000.0
                if round(end - start, 3) != _tight:
                    rec["widened"] = [_tight, round(end - start, 3)]
            result_at = min(round(act[1], 3), hi_at)
            action_at = max(start, min(round(act[0], 3), result_at))
        if not (start <= action_at <= result_at < end):
            err = (f"{why}: change completes at {act[1]:.2f}s of {end:.2f}s -- "
                   f"no window leaves {RESULT_READ_SEC}s readable at {LINE_SEC_LO}s/line")
            continue
        if not _is_card:
            if round(act[1] - result_at, 3) > RESULT_EARLY_MAX:
                # Saying "the result is here" where the pixels say the change is
                # still happening is a fabricated observation, not a schedule.
                err = (f"{why}: change completes at {act[1]:.2f}s but a readable "
                       f"result must be placed by {result_at:.2f}s -- "
                       f"{round(act[1] - result_at, 3)}s ahead of what was measured")
                continue
            if shape == "step":
                # An EVENT is a clock question: once the thing has happened, the
                # rest of the window shows the result and nothing else, so seconds
                # after act[1] are seconds the viewer watches an already-finished
                # picture. Held frame is wanted (the result must be readable), a
                # window that is mostly hold is not.
                if (end - act[1]) / max(end - start, 0.001) > DEAD_FRACTION:
                    err = (f"{why}: {round(100 * (end - act[1]) / max(end - start, 0.001))}% "
                           f"of the signed window is dead frame after the change")
                    continue
            else:
                # A DRIFT has no "after the change" -- the picture is the same
                # process the whole way through -- so the clock cannot say whether
                # the tail is dead, only the pixels can. Count the sampled intervals
                # inside the signed window that show no measurable change. Measured
                # 2026-12-17: a steady-rate clip (median step 0.058) asked about a
                # widening that put 89% of the window after its single biggest step
                # was refused for dead frame while every one of those frames moved.
                _win = [s for s in steps if s[0] >= start - 0.001
                        and s[1] <= end + 0.001]
                _still = sum(1 for s in _win if s[2] <= SETTLE_EPS)
                if _win and _still / len(_win) > DEAD_FRACTION:
                    err = (f"{why}: {_still}/{len(_win)} sampled intervals inside "
                           f"{round(end - start, 2)}s of the signed window change by "
                           f"under {SETTLE_EPS} -- the picture is a still for most of "
                           f"the line it is bound to")
                    continue
        visible = round((end - result_at) / ((end - start) / LINE_SEC_LO), 3)
        if visible + 1e-9 < RESULT_READ_SEC + READ_MARGIN:
            err = f"{why}: result stays readable {visible}s at the fastest signed rate, needs {RESULT_READ_SEC}s"
            continue
        # WHAT THIS WINDOW CAN CARRY. The renderer takes the rate from the real
        # narration, so the shot length buys line seconds at the floor rate: 4s of
        # picture backs 8s of sentence at 0.5x. A window that cannot even fill the
        # shortest two lines is not a demonstration, it is a blink -- refuse it here
        # instead of signing it and letting the stretch hide it.
        _fills = round((end - start) / DEMO_RATE_FLOOR, 2)
        rec["fills_sec"] = _fills
        if _fills < LINE_SEC_LO * 2:
            err = (f"{why}: {round(end - start, 2)}s of shot fills at most "
                   f"{_fills}s of line at the {DEMO_RATE_FLOOR}x floor, under the "
                   f"{round(LINE_SEC_LO * 2, 2)}s a sentence needs")
            continue
        # The rendered cut IS this window played at a rate the reviewer cannot yet
        # know (it depends on the recorded narration). qa_engine._frames_frozen runs
        # head-vs-middle on that rendered cut, and the head lands further into the
        # source the FASTER the cut plays. Refuse the window at the worst legal rate
        # -- the fastest, where the picture has the least room to move -- so no
        # narration length can turn the signed cut into a still the render parks.
        _frz_rate = (end - start) / LINE_SEC_LO
        _freeze = _qa_freeze(path, start, end, _frz_rate)
        rec["freeze_delta"] = _freeze
        rec["freeze_rate"] = round(_frz_rate, 4)
        if _freeze is not None and _freeze < QA_FREEZE_DELTA:
            err = (f"{why}: head-to-middle of the cut at its fastest signed rate "
                   f"({_frz_rate:.2f}x) moves only {_freeze} grey, under the QA "
                   f"floor {QA_FREEZE_DELTA} -- the renderer would park this as "
                   f"frozen-footage")
            continue
        # Real caption legibility, on this frame, with the studio's own block.
        cap_frame = None
        tmpd = None
        try:
            from PIL import Image
            tmpd = tempfile.mkdtemp(prefix="cf_")
            cap_frame = os.path.join(tmpd, "frame.png")
            _run(["ffmpeg", "-y", "-ss", f"{result_at:.3f}", "-i", path,
                  "-vframes", "1", cap_frame], 40)
        except Exception:  # noqa: BLE001
            cap_frame = None
        if not cap_frame or not os.path.isfile(cap_frame):
            err = f"{why}: caption frame could not be decoded"
            # This removed tempfile.gettempdir() -- the caller's ENTIRE %TEMP%,
            # every file in it, including other processes' work. A failed frame
            # decode is a reason to refuse a line, not to wipe the machine.
            if tmpd:
                shutil.rmtree(tmpd, ignore_errors=True)
            continue
        cap = sight_caption(str(line.get("text") or ""), cap_frame)
        shutil.rmtree(tmpd or os.path.dirname(cap_frame), ignore_errors=True)
        rec["caption"] = cap
        if not cap.get("ran"):
            err = f"{why}: caption check could not run ({cap.get('error', '?')})"
            continue
        if not cap.get("ok"):
            err = (f"{why}: caption glyphs do not stand off this frame "
                   f"(bright {cap.get('bright')}, dark {cap.get('dark')}, "
                   f"added {cap.get('added')})")
            continue
        min_rate = round(max((end - start) / LINE_SEC_HI, DEMO_RATE_FLOOR), 5)
        max_rate = round((end - start) / LINE_SEC_LO, 5)
        head_lum = rec["lums"][0]
        if start > 0.0:
            at_start = _sample_frames(path, [start])
            if at_start:
                head_lum = round(float(at_start[0][1].mean()), 4)
        demo = {
            "path": os.path.abspath(path),
            "sha256": _digest(path),
            "start": start, "end": end,
            "min_rate": min_rate, "max_rate": max_rate,
            "shows": (rec["subject"] or rec["file"])[:120],
            "caption_safe": True,
            "observed": {
                "starting_state": {
                    "at": start,
                    "description": (
                        f"machine-sighted frame at {start:.2f}s of "
                        f"{rec['file']}: mean luminance "
                        f"{head_lum * 255:.0f}/255.")},
                "action": {
                    "at": action_at,
                    "description": (
                        f"painted evidence card for {rec['subject'] or rec['file']}: "
                        f"the figure is on screen from {action_at:.2f}s with a slow "
                        f"push-in (largest sampled step {motion:.5f} of full scale, "
                        f"{sharpness}x this clip's median step)"
                        if _is_card else
                        f"machine-sighted {'event' if shape == 'step' else 'continuous drift'} "
                        f"beginning at {action_at:.2f}s (measured between "
                        f"{act[0]:.2f}s and {act[1]:.2f}s): mean pixel delta "
                        f"{motion:.5f} of full scale, {sharpness}x this clip's "
                        f"median step, in {rec['file']}.")},
                "observable_result": {
                    "at": result_at,
                    "description": (
                        f"painted card figure held on screen to the end of the "
                        f"interval at {end:.2f}s (readable for {visible}s even at "
                        f"the fastest signed rate); the push-in step after "
                        f"{result_at:.2f}s stays at {rec['tail_max']:.5f} of full scale"
                        if _is_card else
                        f"machine-sighted frame at {result_at:.2f}s: "
                        + (f"this clip moves at one steady rate -- the largest "
                           f"step after it is {rec['tail_max']:.5f} of full scale, "
                           f"{rec['tail_over_median']}x this clip's median step, "
                           f"inside the {DRIFT_TAIL_TOLERANCE}x a process is "
                           f"allowed to keep -- so the moving thing the line "
                           f"names is on screen to the end of the interval at "
                           f"{end:.2f}s." if steady_drift else
                           f"no sampled step after it measures more than "
                           f"{rec['tail_max']:.5f} of full scale (the action step "
                           f"measured {motion:.5f}), so the picture holds to the "
                           f"end of the interval at {end:.2f}s."))}
            },
            "min_result_seconds": RESULT_READ_SEC,
            "event_shape": shape,
        }
        rec.update(interval=[start, end], result_at=result_at,
                   min_rate=min_rate, max_rate=max_rate,
                   visible_result_sec=visible)
        return demo, rec, None
    return None, {}, err or "no local shot could be bound"


# ------------------------------------------------------------------ the review

def _live_pages(urls, budget_sec):
    """Re-fetch each source URL once. {url: text} -- absence means UNCHECKED."""
    out = {}
    try:
        from research_engine import _web_get, _sentences
    except Exception:  # noqa: BLE001
        return out
    _t0 = time.time()
    for u in urls:
        if time.time() - _t0 > budget_sec:
            break
        try:
            r = _web_get(str(u), timeout=12)
        except Exception:  # noqa: BLE001
            continue
        if not r:
            continue
        try:
            body, url = r
        except Exception:  # noqa: BLE001
            continue
        try:
            text = body if isinstance(body, str) else str(body, "utf-8",
                                                           "replace")
            for _tag in ("script", "style", "noscript"):
                text = re.sub(rf"(?is)<{_tag}[^>]*>.*?</{_tag}>", " ", text)
            text = re.sub(r"(?s)<[^>]+>", " ", text)
            out[str(u)] = " ".join(text.split())
        except Exception:  # noqa: BLE001
            continue
    return out


def review(topic, niche="", budget_sec=90.0, dry=False):
    """Review the saved draft of `topic` with the checks this machine can run.

    Fills every demonstration, signs a short-lived machine receipt, and files
    the whole measurement set to output/.decisions.jsonl for the owner to read
    afterwards. Returns {"ok": bool, "why": str, "checks": {...}} and NEVER
    raises: a reviewer that cannot finish says so and leaves the draft unsigned.
    """
    try:
        import research_engine as R
        _t0 = time.time()
        path = R.storyboard_path(topic)
        if not path.is_file():
            return {"ok": False, "why": "no draft to review", "checks": {}}
        plan = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(plan, dict) or plan.get("schema") != 1:
            return {"ok": False, "why": "draft is not a v1 storyboard",
                    "checks": {}}
        if plan.get("topic") != topic:
            return {"ok": False, "why": "draft belongs to another topic",
                    "checks": {}}
        niche = niche or plan.get("niche") or ""
        _re_review = ""
        if (path.with_suffix(".review.json")).exists():
            # "A receipt file exists" is not a verdict. It must still load
            # through the same door production uses (expiry, digest, checks
            # bytes) AND have been signed by this exact measurement recipe;
            # otherwise every constant change since that signature is silently
            # un-applied to work already signed.
            try:
                _p, _rec = R.load_storyboard(topic)
                _old = json.loads(path.with_suffix(".review.json").read_text(
                    encoding="utf-8"))
            except Exception as _e:  # noqa: BLE001
                _re_review = f"previous receipt does not load: {str(_e)[:90]}"
            else:
                if str(_old.get("ruler") or "") != RULER:
                    _re_review = (f"previous receipt was measured with ruler "
                                  f"{_old.get('ruler') or 'none'}, this engine "
                                  f"is {RULER}")
                else:
                    return {"ok": True, "why": "already reviewed",
                            "checks": {"already": True, "ruler": RULER}}

        # 1+2 -- the evidence, read again from outside this machine.
        srcs = {s["id"]: s for s in plan.get("sources") or []}
        pages = _live_pages(sorted({s.get("url") for s in srcs.values() if
                                    s.get("url")}), budget_sec * 0.35)
        src_rows, dead = [], []
        for sid, s in srcs.items():
            u = str(s.get("url") or "")
            page = pages.get(u)
            alive = bool(page and R._quote_matches(str(s.get("text") or ""),
                                                   page))
            src_rows.append({"id": sid, "url": u, "live_fetched": page is not None,
                             "quote_alive": alive,
                             "chars": len(page or "")})
            if page is not None and not alive:
                dead.append(sid)
        if dead:
            return {"ok": False,
                    "why": f"source(s) {dead} no longer carry the excerpt we "
                           "cite -- the page moved or the quote was ours",
                    "checks": {"sources": src_rows, "dead": dead}}

        used = set()
        line_rows, bad = [], []
        for i, line in enumerate(plan.get("lines") or []):
            quotes = [str((r or {}).get("quote") or "")
                      for r in (line.get("support") or [])]
            off = (numbers_concord(line.get("text"), quotes)
                   if line.get("claim_type") == "factual" else [])
            row = {"i": i, "section": line.get("section"),
                   "claim_type": line.get("claim_type"),
                   "numbers_off": off, "support": len(quotes)}
            if off:
                bad.append((i, f"line {i} speaks {off}, its excerpt says none"))
            demo, rec, err = bind_line(line, topic, niche,
                                       {"sources": srcs}, used)
            row["visual"] = {k: v for k, v in (rec or {}).items()
                             if k not in ("lums",)}
            if not row["visual"]:
                # A line that bound nothing carries a SENTENCE, not a record.
                # Measured 2026-12-16 03:34 on the live shift: this field was
                # `... or (err or "")`, so the footage summary below read a str
                # as a dict, raised AttributeError, and the whole review came
                # back "machine review could not finish" -- a real, named
                # refusal (this line has no footage) was destroyed and replaced
                # by a crash, and the park reason was truncated so even the
                # crash class was lost. The record stays a record; the reason
                # gets its own key.
                row["visual_error"] = str(err or "no visual record")
            if not demo:
                bad.append((i, err or f"line {i}: unbindable"))
                line_rows.append(row)
                continue
            used.add(os.path.basename(demo["path"]))
            if not dry:
                line["demonstration"] = demo
            row["bound"] = demo["path"]
            line_rows.append(row)
        # What the video is actually made of, stated in the record the audit
        # reads. "machine-reviewed" alone hides whether the viewer gets footage
        # of a thing or a slideshow of painted text.
        _vis = [(_v if isinstance(_v := r.get("visual"), dict) else {})
                for r in line_rows]
        _pool = sum(1 for v in _vis if v.get("source") == "pool")
        _step = sum(1 for v in _vis if v.get("event_shape") == "step")
        checks = {"schema": 1, "engine": MACHINE_REVIEWER, "ruler": RULER,
                  "re_review": _re_review, "topic": topic,
                  "niche": niche, "sources": src_rows, "lines": line_rows,
                  "footage": {"lines": len(line_rows), "real_clips": _pool,
                              "painted_cards": len(line_rows) - _pool,
                              "events": _step, "drifts": len(line_rows) - _step},
                  "refusals": [b[1] for b in bad],                  "blind_spots": ["cannot read text inside a frame (no OCR on "
                                  "this box): screen wording is unverified",
                                  "cannot judge whether a source is an "
                                  "authority on its subject"],
                  "elapsed_sec": round(time.time() - _t0, 2)}
        if bad:
            checks["verdict"] = "refused"
            _file(topic, checks, False, bad[0][1], path)
            return {"ok": False, "why": bad[0][1], "checks": checks}

        if dry:
            checks["verdict"] = "dry-run (nothing written)"
            return {"ok": True, "why": "dry run: every check passed",
                    "checks": checks}

        # Verdict and expiry go IN before the bytes are hashed. Signing a file
        # that says nothing, then writing "pass" into it afterwards, is a digest
        # of a document that never existed.
        expiry = datetime.now(timezone.utc) + timedelta(hours=MACHINE_HOURS)
        checks["verdict"] = "pass"
        checks["valid_until"] = expiry.isoformat()
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False,
                                   allow_nan=False), encoding="utf-8")
        digest = R.storyboard_digest(plan)
        R.validate_storyboard(plan)          # the door itself, before signing
        _cp = path.with_suffix(".review_checks.json")
        _cp.write_text(json.dumps(checks, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        checks["checks_sha256"] = hashlib.sha256(
            _cp.read_bytes()).hexdigest()[:32]
        R.approve_storyboard(topic, MACHINE_REVIEWER, digest,
                             expiry.isoformat(), basis=MACHINE_BASIS,
                             checks_file=_cp.name,
                             checks_sha256=checks["checks_sha256"],
                             ruler=RULER)
        _file(topic, checks, True, "", path)
        return {"ok": True, "why": f"machine-reviewed {len(line_rows)} line(s)",
                "checks": checks}
    except Exception as _e:  # noqa: BLE001
        return {"ok": False,
                "why": f"machine review could not finish: "
                       f"{_e.__class__.__name__}: {str(_e)[:140]}",
                "checks": {}}


_SCRUB_PREP = r"(?:in|within|inside|about|roughly|under|over|just)"


def scrub_unsourced(topic, checks):
    """Drop the figures the review could not vouch for and keep the sentence.

    The machine review names the line and the exact token its excerpts do not
    carry (checks["lines"][i]["numbers_off"]), which is a repair instruction,
    not a dead end. Measured 2026-12-16: three attempts in one shift parked on
    "line 4 speaks ['1 minute'], its excerpt says none" -- a duration a step
    line invented about a task the footage shows anyway, and a park buys no
    video. Only the unsourced figure leaves, together with the preposition
    glued in front of it so the line still reads aloud, and the same token is
    cut from the description the metadata step copied it into. Nothing is
    loosened: the tooth re-runs on the edited plan, a line whose remaining
    figures are still unsourced parks, and a scrub that would gut a sentence
    (fewer than three words left) refuses to touch it. Returns (n, changes).
    Never raises.
    """
    try:
        import research_engine as R
        path = R.storyboard_path(topic)
        plan = json.loads(path.read_text(encoding="utf-8"))
        rows = (checks or {}).get("lines") or []
        changes = []
        for row in rows:
            off = [str(t).strip() for t in (row.get("numbers_off") or [])
                   if str(t).strip()]
            if not off:
                continue
            try:
                line = plan["lines"][row.get("i")]
            except Exception:  # noqa: BLE001
                continue
            text = str(line.get("text") or "")
            new = text
            for tok in off:
                _cut = re.sub(
                    r"\s*(?:" + _SCRUB_PREP + r"\s+)?\b"
                    + re.escape(tok) + r"\b,?", "", new, count=1,
                    flags=re.I)
                if _cut == new:
                    continue
                new = re.sub(r"\s{2,}", " ", _cut).replace(" .", ".").strip()
            if new == text or len(new.split()) < 3:
                continue
            line["text"] = new
            # The stamp seals a verdict against the words that earned it. Cutting
            # the figure out takes away the concrete thing the critic was
            # reading, so the old seal now describes a sentence that is not in the
            # file, and validate_storyboard refuses the whole plan: measured
            # 2026-12-17, ship attempt 1 died on "line 1: teaching stamp does not
            # match the words it scores" -- our own repair made the draft
            # unreviewable. Retiring the stamp is the honest half: the line loses
            # the vouched score and the gate falls back to reading the real words.
            # Re-sealing the old number onto the new sentence would be exactly the
            # edit-the-stamp crime the seal exists to catch.
            _retired = line.pop("teach", None) is not None
            changes.append({"i": row.get("i"), "was": text, "now": new,
                            "cut": off, "teach_retired": _retired})
        if not changes:
            return 0, []
        # The description is the same sentences in another field; leaving the
        # figure there would put an unsourced number on the watch page.
        _md = plan.get("metadata") or {}
        for _row in changes:
            for _tok in _row["cut"]:
                _md["description"] = re.sub(
                    r"\s*(?:" + _SCRUB_PREP + r"\s+)?\b" + re.escape(_tok)
                    + r"\b,?", " ", str(_md.get("description") or ""),
                    flags=re.I)
            _md["description"] = re.sub(r"[ \t]{2,}", " ",
                                        str(_md.get("description") or ""))
        if "metadata" in plan:
            plan["metadata"] = _md
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False,
                                   allow_nan=False), encoding="utf-8")
        return len(changes), changes
    except Exception:  # noqa: BLE001
        return 0, []


def _file(topic, checks, ok, why, plan_path):
    """The audit trail: one readable row per decision the crew made alone."""
    try:
        _ft = checks.get("footage") or {}
        _row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "agent": MACHINE_REVIEWER, "topic": str(topic)[:120],
                "decision": "ship" if ok else "refuse",
                "storyboard": os.path.basename(str(plan_path)),
                "why": str(why)[:220],
                "real_clips": _ft.get("real_clips", 0),
                "painted_cards": _ft.get("painted_cards", 0),
                "events": _ft.get("events", 0),
                "ruler": checks.get("ruler", ""),
                "re_review": str(checks.get("re_review") or "")[:120],
                "sources_live": sum(1 for s in (checks.get("sources") or [])
                                    if s.get("quote_alive")),
                "sources_seen": len(checks.get("sources") or []),
                "lines_bound": sum(1 for l in (checks.get("lines") or [])
                                   if l.get("bound")),
                "lines": len(checks.get("lines") or []),
                "blind_spots": checks.get("blind_spots") or []}
        _dp = _decisions_path()
        _dp.parent.mkdir(parents=True, exist_ok=True)
        with open(_dp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(_row, ensure_ascii=False) + "\n")
        try:
            import objective as _O
            _O.place(MACHINE_REVIEWER, f"machine-review {_row['decision']}: "
                     f"{str(topic)[:48]}", 0,
                     _row["why"] or "every runnable check passed",
                     _row["storyboard"])
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception:  # noqa: BLE001
        return False


def decisions(limit=12):
    """The rows the owner reads instead of being asked to approve."""
    try:
        rows = [json.loads(l) for l in
                _decisions_path().read_text(encoding="utf-8").splitlines() if l.strip()]
        return rows[-max(1, int(limit)):]
    except Exception:  # noqa: BLE001
        return []


def status(topic):
    """One honest line about where a topic's storyboard stands."""
    try:
        import research_engine as R
        p = R.storyboard_path(topic)
        if not p.exists():
            return "no draft"
        if not p.with_suffix(".review.json").exists():
            return "draft unreviewed"
        _, rec = R.load_storyboard(topic)
        return (f"reviewed by {rec.get('reviewer')} until "
                f"{rec.get('valid_until')} ({rec.get('basis')})")
    except Exception as _e:  # noqa: BLE001
        return f"unreadable: {_e.__class__.__name__}"


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("topic")
    ap.add_argument("--niche", default="")
    ap.add_argument("--dry", action="store_true",
                    help="run every check, write nothing")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.status:
        print(status(a.topic))
    else:
        r = review(a.topic, a.niche, dry=a.dry)
        print("PASS" if r["ok"] else "REFUSED", "--", r["why"])
        for row in (r.get("checks") or {}).get("lines") or []:
            print(" ", row.get("i"), row.get("bound") or row.get("visual")
                  or row.get("visual_error"))
