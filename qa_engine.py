"""Technical media probes; inspect_cut distinguishes defects from missing measurements."""
import re
from contextvars import ContextVar
from proc import run as _run

_DARK_SEEN = set()
_CUT_UNMEASURED = ContextVar("cut_unmeasured", default=None)


def inspect_cut(path, dur, line_text=""):
    """Technical + (when the words are given) semantic audit of one rendered cut.

    `line_text` used to be accepted by check_cut and never sent by anyone: the
    render path called inspect_cut(cut, dur) and so the one instrument that can
    say "this take does not show this sentence" sat dead in the ship lane while
    the sidecar printed clip_score "not-measured" for 7 of 8 cuts. Measured
    2026-12-17 on the best_mechanic_seriously render.
    """
    missing = []
    token = _CUT_UNMEASURED.set(missing)
    try:
        return {"issues": check_cut(path, dur, line_text), "unmeasured": missing}
    finally:
        _CUT_UNMEASURED.reset(token)


def _probe_dark(name: str, why: str, once: bool = False):
    """File a probe that could not run (B54). RECORD: it blocks nothing, but
    a green night can no longer hide a missing instrument. `once` keeps a
    per-cut abstain -- CLIP not installed, eight cuts a video -- from
    flooding the bounded ledger with the same row and evicting the STOP
    rows that matter. Never raises."""
    missing = _CUT_UNMEASURED.get()
    if missing is not None:
        missing.append({"probe": str(name), "reason": str(why)})
    try:
        if once:
            if name in _DARK_SEEN:
                return
            _DARK_SEEN.add(name)
        from safe_state import guard_unknown as _gu
        _gu(str(name)[:60], "record", str(why)[:160], default=True)
    except Exception:  # noqa: BLE001
        pass


def _filter_hits(path: str, vf: str, pattern: str):
    try:
        r = _run(["ffmpeg", "-hide_banner", "-i", path, "-vf", vf,
                  "-an", "-f", "null", "-"], timeout=30)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg exited {r.returncode}: {(r.stderr or '')[-160:]}")
        return re.findall(pattern, r.stderr or "")
    except Exception as e:  # noqa: BLE001
        _probe_dark("qa.ffmpeg_probe", f"{vf.split('=')[0]}: {e}")
        return []


def check_cut(path: str, dur: float, line_text: str = ""):
    """Returns a list of issue strings. Empty means "no issue DETECTED",
    which is not the same as clean: a probe that crashed files a RECORD row
    and returns nothing. Never raises."""
    issues = []
    try:
        if _filter_hits(path, "blackdetect=d=0.4:pix_th=0.10", r"black_start:\S+"):
            issues.append("black-frames")
        if dur >= 1.2 and _frames_frozen(path, dur):
            issues.append("frozen-footage")
        if _frames_dark(path, dur):
            # Night-mud footage: technically not black, visually trash
            # (proven: a shipped video's last 20s at 75% black). The render is
            # allowed one exposure re-grade of this same attested interval
            # (video_engine.render_cut); this comment used to promise "a fresh
            # offset", which no code ever did -- measured 2026-12-17, when a
            # 15.7/255 take threw and parked the whole shift.
            issues.append("too-dark")
        if line_text:
            sem = check_semantic(path, line_text)
            if sem:
                issues.append(sem)
    except Exception as e:  # noqa: BLE001
        _probe_dark("qa.cut_probe", f"{type(e).__name__}: {e}")
    return issues


def _frames_dark(path: str, dur: float, thresh: float = 35.0) -> bool:
    """Middle frame mean brightness below thresh (0-255) = mud. Never raises."""
    import tempfile as _tf
    import os as _os
    from PIL import Image as _Image
    f1 = _tf.mktemp(suffix=".png")
    try:
        _run(["ffmpeg", "-y", "-ss", f"{dur / 2:.2f}", "-i", path,
              "-vframes", "1", "-s", "160x284", f1], timeout=30)
        img = _Image.open(f1).convert("L")
        px = list(img.getdata())
        return (sum(px) / max(1, len(px))) < thresh
    except Exception as e:  # noqa: BLE001
        _probe_dark("qa.brightness", f"{type(e).__name__}: {e}")
        return False
    finally:
        try:
            _os.remove(f1)
        except Exception:  # noqa: BLE001
            pass


def check_semantic(path: str, line_text: str, threshold: float = 0.15) -> str:
    """CLIP judges the rendered cut against its spoken line.

    Returns "" when clean/abstain, "semantic-mismatch(0.xx)" when the footage
    provably shows something else. Abstains (returns "") when the model is
    unavailable — never fails a clip it cannot judge, and files that abstain
    as a RECORD row so a clean cut list cannot hide a missing model.
    Threshold 0.15 (calibrated 2026-10-07: a full Tech video scored
    0.22-0.28 on EVERY cut, so 0.20 PARKed noise. Only clear outliers
    PARK now; the finished-file audit is cross_match, which scores each
    frame against every line instead of trusting one absolute number).
    """
    try:
        from visual_matcher import available, score_video
        if not available():
            _probe_dark("qa.clip_cut", "CLIP unavailable", once=True)
            return ""
        # Speed without trash: 1 frame judges ~3x faster than 3 and still
        # catches wrong-scene cuts (max-frame proves the clip).
        score = score_video(line_text, path, frames=1)
        if not score:  # extraction/model hiccup -> abstain
            _probe_dark("qa.clip_cut_score", "no score for this cut", once=True)
            return ""
        if score < threshold:
            return f"semantic-mismatch({score:.2f})"
        return ""
    except Exception as e:  # noqa: BLE001
        _probe_dark("qa.clip_cut", f"{type(e).__name__}: {e}")
        return ""


def _frames_frozen(path: str, dur: float) -> bool:
    """First vs middle frame identical (up to compression dust) = dead clip."""
    import tempfile as _tf
    import os as _os
    from PIL import Image as _Image
    import numpy as _np
    f1 = _tf.mktemp(suffix=".png")
    f2 = _tf.mktemp(suffix=".png")
    try:
        _run(["ffmpeg", "-y", "-ss", "0.2", "-i", path, "-vframes", "1",
              "-s", "160x284", f1], timeout=30)
        _run(["ffmpeg", "-y", "-ss", f"{dur / 2:.2f}", "-i", path,
              "-vframes", "1", "-s", "160x284", f2], timeout=30)
        a = _np.asarray(_Image.open(f1).convert("L"), dtype=float)
        b = _np.asarray(_Image.open(f2).convert("L"), dtype=float)
        return float(_np.mean(_np.abs(a - b))) < 1.5
    except Exception as e:  # noqa: BLE001
        _probe_dark("qa.frozen_frame", f"{type(e).__name__}: {e}")
        return False
    finally:
        for f in (f1, f2):
            try:
                _os.remove(f)
            except Exception:  # noqa: BLE001
                pass


def check_final_audio(path: str):
    """Listen to the file that ships. Returns (ok, detail).

    Three outcomes, and the third one used to wear the first one's clothes:
    measured-clean (True), measured-silent (False), and NOT MEASURED -- which
    is now False with that prefix and a STOP row on the guard ledger. An
    unreadable loudness is not a clean voiceover; it is a missing instrument
    at the one door a file cannot walk back through. Measured 2026-11-10 on
    all 62 rendered files in output/: 62 readable, 0 unreadable, so this
    costs the channel nothing it was already shipping.

    WHAT IT DID NOT MEASURE, until 2026-12-15: whether the audio is loud
    ENOUGH. The guard only refused dead sound (< -45 dB), so a file mixing at
    -23 LUFS walked through the same door as one at -16. Measured on the
    owner's own rendered files that day: -21.5 and -23.4 LUFS integrated,
    mono 24 kHz, against sound_engine's stated -16 LUFS voice recipe -- which
    is the difference between "I can hear this on a phone outside" and a
    swipe. The owner's verdict on the back catalogue was "they are not
    watchable at all, I'm a human and I'm telling you that"; this is the one
    part of that which the machine could already have caught by itself.

    Thresholds, and why they are this wide:
      integrated < -20.0 LUFS  -> too quiet to hear over room noise. Only the
          quiet side is a veto, because that is the defect we measured. A
          loud test tone must still pass.
      true peak > 0.0 dBTP     -> digital clipping, unambiguous.
    Channels and sample rate are RECORDED, never vetoed: the free cloud voice
    is 24 kHz mono at the source, and a tooth here would be satisfied by
    resampling the container, which adds no audio content. That is proxy
    hacking, and the honest form of it is a provider limit we state.
    """
    def _dark(why):
        try:
            from safe_state import guard_unknown as _guA
            _guA("qa.final_audio", "stop", str(why)[:160])
        except Exception:  # noqa: BLE001
            pass
        return False, f"NOT MEASURED: {str(why)[:120]}"

    try:
        # One decode, both instruments: volumedetect for the dead-air floor,
        # loudnorm's summary for broadcast loudness and true peak.
        r = _run(["ffmpeg", "-hide_banner", "-i", path, "-af",
                  "volumedetect,loudnorm=print_format=summary",
                  "-f", "null", "-"], timeout=60)
        err = r.stderr or ""
        m = re.search(r"mean_volume:\s*(-?[\d.]+|-\s*inf)", err)
        if not m:
            return _dark("volumedetect printed no mean_volume")
        val = m.group(1).replace(" ", "")
        if val == "-inf":
            return False, "audio is completely silent"
        if float(val) < -45:
            return False, f"audio near-silent ({val} dB)"

        mi = re.search(r"Input Integrated:\s*(-?[\d.]+|-\s*inf)", err)
        mp = re.search(r"Input True Peak:\s*(-?[\d.]+|-\s*inf)", err)
        if not mi or not mp:
            return _dark("loudnorm printed no integrated/true-peak reading")
        try:
            lufs = float(mi.group(1).replace(" ", ""))
            peak = float(mp.group(1).replace(" ", ""))
        except ValueError:
            return _dark(f"loudnorm printed unreadable numbers "
                         f"({mi.group(1)!r}/{mp.group(1)!r})")

        # Telemetry only: an unparseable probe must never sink a good file.
        shape = "?"
        try:
            p = _run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                      "-show_entries", "stream=channels,sample_rate",
                      "-of", "default=noprint_wrappers=1", path], timeout=30)
            kv = dict(re.findall(r"^(channels|sample_rate)=(\d+)$",
                                 p.stdout or "", re.M))
            if "channels" in kv and "sample_rate" in kv:
                shape = (f"{kv['channels']}ch/"
                         f"{int(kv['sample_rate']) // 1000}kHz")
        except Exception:  # noqa: BLE001
            pass

        if lufs < -20.0:
            return False, (f"too quiet to hear: {lufs:.1f} LUFS integrated "
                           f"(target -16, floor -20), peak {peak:.1f} dBTP, "
                           f"{shape}")
        if peak > 0.0:
            return False, (f"clipping: true peak {peak:.1f} dBTP "
                           f"({lufs:.1f} LUFS, {shape})")
        return True, (f"mean volume {val} dB, {lufs:.1f} LUFS integrated, "
                      f"peak {peak:.1f} dBTP, {shape}")
    except Exception as e:  # noqa: BLE001
        return _dark(f"{type(e).__name__}: {e}")


def audit_final_semantics(video_path: str, script, line_durations,
                          threshold: float = 0.20):
    """Absolute-floor footage audit. NOT WIRED: the render stage calls
    cross_match below, which scores each frame against every line because
    one absolute number cannot separate a wrong clip from a right one (both
    sit at 0.17-0.23 on this channel's footage). Kept as the reference the
    calibration was measured on.

    Samples each line's midpoint frame from the FINISHED video and CLIP-scores
    it against that line's text. Returns (pass_list, scores).
    Never raises — model-unavailable means abstain (all pass, scores 0.0),
    and the abstain is filed as a RECORD row, not dressed up as a pass.
    """
    try:
        from visual_matcher import available, score_images
        if not available():
            _probe_dark("qa.clip_final", "CLIP unavailable", once=True)
            return [True] * len(script), [0.0] * len(script)
        import tempfile
        import os as _os
        mids = []
        t = 0.0
        for dur in line_durations:
            mids.append(t + dur / 2)
            t += dur
        tmps = []
        for mid in mids:
            tmp = tempfile.mktemp(suffix=".jpg")
            try:
                _run(["ffmpeg", "-y", "-ss", f"{mid:.2f}", "-i", video_path,
                      "-vframes", "1", "-s", "384x384", tmp], timeout=30)
                if _os.path.exists(tmp) and _os.path.getsize(tmp) > 2000:
                    tmps.append(tmp)
                else:
                    tmps.append("")
            except Exception:  # noqa: BLE001
                tmps.append("")
        passes: list = []
        scores: list = []
        for line, tmp in zip(script, tmps):
            if not tmp:
                passes.append(True)
                scores.append(0.0)
                continue
            try:
                s = score_images(line["text"], [tmp]).get(tmp, 0.0) or 0.0
            except Exception:  # noqa: BLE001
                s = 0.0
            scores.append(round(float(s), 3))
            passes.append(True if not s else s >= threshold)
            try:
                _os.remove(tmp)
            except Exception:  # noqa: BLE001
                pass
        return passes, scores
    except Exception as e:  # noqa: BLE001
        _probe_dark("qa.clip_final", f"{type(e).__name__}: {e}")
        return [True] * len(script), [0.0] * len(script)


# What the last final-video audit actually proved about footage-vs-words.
# {"measured": n_lines_with_a_frame, "confused": [i, ...], "detail": "..."}
LAST_SEMANTIC_AUDIT = {"measured": 0, "confused": [], "detail": "not run"}


def cross_match(video_path: str, script, line_durations, margin: float = 0.02,
                threshold: float = 0.20):
    """Ask each shown frame which line of the script it belongs to.

    The absolute floor cannot see a wrong clip: measured 2026-11-01 on the
    thrift render, all 8 lines scored 0.17-0.23 against their own footage --
    a blacksmith's forge next to "peel loose veneer off the drawer", an
    industrial sewing machine next to "wipe sanding dust" -- and every one of
    them passed, because CLIP cosine similarity sits in a narrow band no
    single threshold can separate. The 2026-10-07 calibration note in
    check_semantic discovered exactly this ("a full Tech video scored
    0.22-0.28 on EVERY cut") and answered it by lowering the bar.

    Relative scoring answers it properly. Build the 8x8 matrix of (frame from
    line i) x (caption j). A clip that belongs to its own line scores highest
    on that line's words. A clip that is generic stock, or the wrong clip,
    wins on some other line's caption -- so the row's argmax tells you which
    line the viewer is actually watching while a different one is spoken.

    This IS the call the render stage makes on the finished file. Returns
    (passes, scores) and records the confusion in LAST_SEMANTIC_AUDIT for the
    quality gate to judge. An abstain returns all-True with 0.0 scores and a
    "NOT MEASURED" detail: the caller must read the detail, because those
    passes are the absence of a measurement, not a clean bill of health.
    """
    global LAST_SEMANTIC_AUDIT
    try:
        from visual_matcher import available, score_images
        texts = [str((l or {}).get("text", "") or "") for l in (script or [])]
        n = len(texts)
        if not available() or n == 0:
            LAST_SEMANTIC_AUDIT = {"measured": 0, "confused": [],
                                   "detail": "NOT MEASURED: CLIP unavailable"}
            _probe_dark("qa.cross_match", "CLIP unavailable or no lines",
                        once=True)
            return [True] * n, [0.0] * n
        import tempfile
        import os as _os
        mids, t = [], 0.0
        for dur in line_durations:
            mids.append(t + dur / 2)
            t += dur
        if len(mids) != n:
            raise ValueError("line durations do not match narration")
        frames, kept = [], []
        for mid in mids:
            tmp = tempfile.mktemp(suffix=".jpg")
            kept.append(tmp)
            try:
                result = _run(["ffmpeg", "-y", "-ss", f"{mid:.2f}", "-i", video_path,
                               "-vframes", "1", "-s", "384x384", tmp], timeout=30)
                if result.returncode == 0 and _os.path.exists(tmp) and _os.path.getsize(tmp) > 2000:
                    frames.append(tmp)
                else:
                    frames.append("")
            except Exception:  # noqa: BLE001
                frames.append("")
        import math
        own, best_other, confused, judged = [], [], [], []
        for i, fr in enumerate(frames):
            if not fr:
                own.append(0.0)
                best_other.append(0.0)
                continue
            try:
                # One text encode per caption, one image: score_images takes a
                # list, so ask this frame about every line at once.
                row = {}
                for j, tx in enumerate(texts):
                    if not tx.strip():
                        continue
                    row[j] = score_images(tx, [fr]).get(fr, 0.0) or 0.0
            except Exception:  # noqa: BLE001
                row = {}
            if (len(row) != n or any(type(value) not in (int, float)
                    or not math.isfinite(value) or value == 0 for value in row.values())):
                own.append(0.0)
                best_other.append(0.0)
                continue
            judged.append(i)
            s_own = float(row.get(i, 0.0))
            others = {j: v for j, v in row.items() if j != i}
            s_other = max(others.values()) if others else 0.0
            j_best = max(others, key=others.get) if others else -1
            own.append(round(s_own, 3))
            best_other.append(round(s_other, 3))
            if s_other - s_own > margin:
                confused.append(i)
                print(f"   CLIP frame {i} favors caption {j_best} "
                      f"({s_other:.2f} vs {s_own:.2f} own): "
                      f"{texts[i][:44]!r}")
        for fr in kept:
            try:
                _os.remove(fr)
            except Exception:  # noqa: BLE001
                pass
        measured = len(judged)
        unmeasured = [i for i in range(n) if i not in judged]
        LAST_SEMANTIC_AUDIT = {
            "measured": measured, "confused": confused, "unmeasured": unmeasured,
            "extracted": sum(bool(frame) for frame in frames),
            "detail": (f"{measured}/{n} complete CLIP comparisons, {len(confused)} relative-score flags, "
                       f"{len(unmeasured)} unmeasured (margin {margin}); not demonstration verification"
                       if measured else
                       "NOT MEASURED: no complete frame-and-caption score matrix")}
        if unmeasured:
            _probe_dark("qa.cross_match_scores",
                        f"{len(unmeasured)}/{n} lines lack a complete comparison",
                        once=True)
        passes = [True if not o else (o >= threshold or o >= bo)
                  for o, bo in zip(own, best_other)]
        return passes, own
    except Exception as e:  # noqa: BLE001
        LAST_SEMANTIC_AUDIT = {"measured": 0, "confused": [],
                               "detail": f"NOT MEASURED: cross-match crashed "
                                         f"({str(e)[:60]})"}
        _probe_dark("qa.cross_match", f"{type(e).__name__}: {e}")
        n = len(script or [])
        return [True] * n, [0.0] * n
