"""Visual-semantic matcher: CLIP scores candidate posters against the
spoken line, so 'tomato' gets tomatoes.

Local model (openai/clip-vit-base-patch32, ~350MB, first run downloads it
once). CPU-friendly: one batched session per video. If torch/weights are
unavailable, everything degrades gracefully to query-only matching.
"""
import os
import re
from typing import Dict, List

_MODEL_ID = "openai/clip-vit-base-patch32"
# CLIP pin: revision requested explicitly (default branch until the
# owner pins a commit SHA after verifying it). The resolved local
# bytes are hashed into .forge/clip_pin.json on prewarm -- model
# drift shows up as a hash change, loudly.
CLIP_REVISION = "main"
_available: bool | None = None
_model = None
_processor = None


def available() -> bool:
    global _available
    if _available is not None:
        return _available
    try:
        import torch
        import transformers
        _available = bool(torch.__name__ and transformers.__name__)
    except Exception:  # noqa: BLE001
        _available = False
    return _available


def _hf_token():
    try:
        import os as _os
        from dotenv import load_dotenv as _ld
        from pathlib import Path as _P
        _ld(_P(__file__).resolve().parent / ".env")
        return (_os.getenv("HF_TOKEN", "") or "").strip().strip("\"'")
    except Exception:  # noqa: BLE001
        return ""


def prewarm():
    """Download+cache CLIP once (first run ~1 min), then silent. Call at
    app startup so the first video doesn't pay it inside the 240s budget."""
    return _load()


def _device() -> str:
    """cuda when an NVIDIA GPU + CUDA torch exist, else cpu.
    Never raises (unknown = cpu)."""
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
    except Exception:  # noqa: BLE001
        pass
    return "cpu"


def _load():
    global _model, _processor
    if _model is not None:
        return True
    try:
        import torch
        from transformers import CLIPProcessor, CLIPModel
        _tok = _hf_token() or None  # authenticated = higher limits, no warnings
        _processor = CLIPProcessor.from_pretrained(
            _MODEL_ID, revision=CLIP_REVISION, token=_tok)
        _model = CLIPModel.from_pretrained(
            _MODEL_ID, revision=CLIP_REVISION, token=_tok)
        _model.eval()
        _dev = _device()
        try:
            _model.to(_dev)
        except Exception:  # noqa: BLE001
            _dev = "cpu"
        if _dev == "cpu":
            torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
        else:
            print(f"  Visual matcher on GPU ({_dev}) — rerank flies.")
        # Pin record: which bytes actually loaded (drift shows loudly).
        try:
            import hashlib as _hhV
            import json as _jsV
            from pathlib import Path as _PV
            _h = _hhV.sha256()
            _n = 0
            from huggingface_hub import snapshot_download as _snap
            try:
                _dir = _snap(_MODEL_ID, revision=CLIP_REVISION)
                for _f in sorted(_PV(_dir).rglob("config.json"))[:1]:
                    _h.update(_f.read_bytes())
                    _n += 1
            except Exception:  # noqa: BLE001
                pass
            _jsV.dump({"model": _MODEL_ID, "revision": CLIP_REVISION,
                       "config_sha": _h.hexdigest()[:16] if _n else "?"},
                      open(_PV(__file__).resolve().parent / "output" /
                           ".forge" / "clip_pin.json", "w"))
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  Visual matcher unavailable ({str(e)[:120]}). Query-only mode.")
        return False


def score_images(text: str, image_paths: List[str]) -> Dict[str, float]:
    """True CLIP cosine similarity of speech vs candidate posters.

    Typical scale: random ~0.15, decent match 0.22+, strong match 0.28+.
    Returns {} when the model is unavailable (caller falls back gracefully).
    """
    import torch
    from PIL import Image
    if not _load():
        return {}
    images = []
    valid = []
    for p in image_paths:
        try:
            images.append(Image.open(p).convert("RGB"))
            valid.append(p)
        except Exception:  # noqa: BLE001
            continue
    if not images:
        return {}
    try:
        inputs = _processor(text=[text] * len(images), images=images,
                            return_tensors="pt", padding=True, truncation=True)
        try:
            _dev = next(_model.parameters()).device
            inputs = {k: (v.to(_dev) if hasattr(v, "to") else v)
                      for k, v in inputs.items()}
        except Exception:  # noqa: BLE001
            pass
        with torch.no_grad():
            out = _model(**inputs)
            img = out.image_embeds / out.image_embeds.norm(dim=-1, keepdim=True)
            txt = out.text_embeds / out.text_embeds.norm(dim=-1, keepdim=True)
            cos = (img * txt).sum(dim=-1)
        return {p: round(float(v), 3) for p, v in zip(valid, cos)}
    except Exception:  # noqa: BLE001
        return {}


def _extract_frames(video_path: str, n: int = 3) -> List[str]:
    """Pull n evenly-spaced small frames from a video file for CLIP judging.

    Returns list of temp png paths (caller deletes). Empty on failure.
    Posters lie; motion tells the truth — this is what the AI judge watches.
    """
    import tempfile
    from proc import run as _run
    outs: List[str] = []
    try:
        r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                  "-of", "default=noprint_wrappers=1:nokey=1", video_path],
                 timeout=15)
        dur = float((r.stdout or "8").strip().split()[0])
    except Exception:  # noqa: BLE001
        dur = 8.0
    dur = max(1.0, min(dur, 60.0))
    times = [dur * (0.2 + 0.6 * i / max(1, n - 1)) for i in range(n)] if n > 1 else [dur / 2]
    for t in times:
        tmp = tempfile.mktemp(suffix=".jpg")
        try:
            _run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", video_path,
                  "-vframes", "1", "-s", "384x384", tmp], timeout=30)
            import os as _os
            if _os.path.exists(tmp) and _os.path.getsize(tmp) > 2000:
                outs.append(tmp)
            else:
                try:
                    _os.remove(tmp)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            continue
    return outs


def reference_scores(candidate_paths: List[str],
                       reference_paths: List[str]) -> Dict[str, float]:
    """Image-to-image CLIP similarity: how much each candidate looks like the
    reference set (e.g. real YouTube thumbnails of the actual movie).

    Returns {candidate: max cosine vs any reference}. One batched forward.
    {} when unavailable — caller falls back to text-only scoring.
    """
    import torch
    from PIL import Image
    if not available() or not _load():
        return {}
    refs, cands, ref_paths, cand_paths = [], [], [], []
    for p in reference_paths:
        try:
            refs.append(Image.open(p).convert("RGB"))
            ref_paths.append(p)
        except Exception:  # noqa: BLE001
            continue
    for p in candidate_paths:
        try:
            cands.append(Image.open(p).convert("RGB"))
            cand_paths.append(p)
        except Exception:  # noqa: BLE001
            continue
    if not refs or not cands:
        return {}
    try:
        inputs = _processor(images=refs + cands, return_tensors="pt",
                            padding=True)
        try:
            _dev = next(_model.parameters()).device
            inputs = {k: (v.to(_dev) if hasattr(v, "to") else v)
                      for k, v in inputs.items()}
        except Exception:  # noqa: BLE001
            pass
        with torch.no_grad():
            out = _model.get_image_features(**inputs)
            feats = out.pooler_output
            emb = feats / feats.norm(dim=-1, keepdim=True)
        r, c = emb[:len(refs)], emb[len(refs):]
        sim = c @ r.T
        best, _ = sim.max(dim=1)
        return {p: round(float(v), 3) for p, v in zip(cand_paths, best)}
    except Exception:  # noqa: BLE001
        return {}


#: A stock file is named for what it shows ("pouring_olive_oil"). When the same
#: frames answer that name far better than they answer the sentence they air
#: under, the clip is a picture of something else that happens to share a word.
#: Measured 2026-12-17 on output/best_mechanic_seriously_20261217_000624_cuts.json
#: -- the clip that aired under "an oil change shouldn't take three hours" was
#: `pouring_olive_oil_10432073.mp4`: 0.342 against its own name, 0.258 against
#: the line (gap +0.084). Every other clip in that video, including the ones
#: that belong, sat between -0.046 and +0.027. The absolute floors cannot see
#: this (cross_match on the finished file passed all 8 lines at 0.209-0.323)
#: because CLIP reads a frying pan and an sump as the same oil.
SELF_GAP_FLOOR = 0.06
_STOP_WORDS = {"the", "a", "an", "and", "or", "of", "to", "in", "for", "on",
               "with", "your", "our", "it", "is", "at", "by", "from", "as",
               "be", "this", "that", "video", "footage", "shot", "clip"}


def _authored_names():
    """Words a cut filename carries that never name a picture.

    Measured 2026-12-17 on the live ship shift: the refused cut was
    `card_fit1_culture_person_good_fortune_person_good_for_96028774_7.0s_z0.34`
    -- a card PAINTED for the line about a senior "person of good fortune". The
    guard read the machine's own furniture ("card", "fit", the lane word) as a
    rival subject, saw a gap of 0.083 against a 0.06 floor, and killed a film
    that had already cleared research, script, voice and seven other cuts.
    """
    _words = {"card", "fit", "still", "plate", "sight", "demo", "cut", "pool"}
    try:
        from director import NICHES
        _words |= {str(_n).lower() for _n in NICHES}
    except Exception:  # noqa: BLE001
        pass
    return _words


def _stem_words(video_path: str):
    """The words a filename claims about its own picture."""
    import os as _os
    import re as _re
    _stem = _os.path.splitext(_os.path.basename(str(video_path)))[0]
    _stem = _re.sub(r"[_-]?\d{3,}$", "", _stem)
    return [w for w in _re.split(r"[^a-z]+", _stem.lower())
            if len(w) > 2 and w not in _STOP_WORDS]


def _named_by_the_line(line_text: str, words) -> bool:
    """True when the name says nothing that the line did not already say.

    Such a picture was made FOR the line, so "does it illustrate its own
    subject better?" has no answer in it -- abstain, which is what `None` means
    here. A clip named by someone else keeps the question and the veto.
    """
    import re as _re
    if not words:
        return False
    _furniture = _authored_names()
    # Only the words that claim to describe a picture get counted; the lane tag
    # and the painter's own prefix are not a subject, and leaving them in the
    # denominator would let a card painted for a DIFFERENT line walk free.
    _content = {w for w in words if w not in _furniture}
    if not _content:
        return True
    _spoken = {w for w in _re.split(r"[^a-z]+", str(line_text or "").lower())
               if len(w) > 2}
    # Not "mostly the same words" but "nothing the line did not already say": a
    # single foreign noun is enough to keep the question, because that noun is
    # what the picture claims to show (`oil_change_garage` under a sentence
    # about an oil change still answers it, and was measured at gap -0.046).
    return not {w for w in _content if w not in _spoken}


def self_report_gap(line_text: str, video_path: str, frames: int = 2):
    """(score against the clip's own name) - (score against its spoken line).

    None when nothing was learned -- no model, no frames, no descriptive words
    in the filename, or either side unjudged. A caller must treat None as
    "abstain", never as a pass or a fail. Never raises.
    """
    import os as _os
    try:
        if not line_text or not available() or not _load():
            return None
        _words = _stem_words(video_path)
        if len(_words) < 2:
            # "model_speed" can name a subject; "3996894" names nothing, and an
            # empty caption scores high on everything, which would veto at random.
            return None
        # The question this guard asks only has an answer when somebody OTHER
        # than this run named the picture. A card painted from the line, or a
        # clip bought with the line's own words as the query, reports its own
        # subject back at the sentence: measuring that gap compares a quote with
        # itself and lets CLIP noise veto a picture that is exactly the subject.
        if _named_by_the_line(line_text, _words):
            return None
        tmps = _extract_frames(video_path, n=frames)
        if not tmps:
            return None
        try:
            own = score_images("a video of " + " ".join(_words), tmps)
            line = score_images(str(line_text), tmps)
        finally:
            for f in tmps:
                try:
                    _os.remove(f)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        return None
    try:
        a = max(own.values(), default=0.0)
        b = max(line.values(), default=0.0)
    except Exception:  # noqa: BLE001
        return None
    if not a or not b:
        return None
    return {"own": round(float(a), 3), "line": round(float(b), 3),
            "gap": round(float(a) - float(b), 3), "subject": " ".join(_words)}


def score_video(text: str, video_path: str, frames: int = 3) -> float:
    """CLIP similarity of spoken line vs ACTUAL video frames (not poster).

    Samples `frames` evenly-spaced frames, scores each, returns max.
    Max (not mean): one strong on-topic moment proves the clip; posters
    average out lies. Scale matches score_images: 0.22+ decent, 0.28+ strong.
    Returns 0.0 when unavailable — caller treats as abstain, never as fail.
    """
    import os as _os
    if not available():
        return 0.0
    if not _load():
        return 0.0
    tmps = _extract_frames(video_path, n=frames)
    if not tmps:
        return 0.0
    try:
        return max(score_images(text, tmps).values(), default=0.0)
    finally:
        for f in tmps:
            try:
                _os.remove(f)
            except Exception:  # noqa: BLE001
                pass


#: ---------------------------------------------------------------------------
#: THE EYES. CLIP puts a picture and a sentence on one axis, and measured
#: 2026-12-17 that axis cannot do this job: the frame that aired under "today's
#: wings are longer and thinner, giving them more flexibility" was a woman on an
#: aerial-yoga silk, scoring 0.273 -- above the 0.14 flat-frame bar, and inside
#: the same band as a correct clip (0.254) and a wrong one (0.261). Every number
#: in that receipt was green while the film showed the wrong thing. A model that
#: reads the frame instead of the embedding can answer the only question that
#: settles it: is this the thing the voice is naming?
EYES_MODEL_ID = "HuggingFaceTB/SmolVLM-500M-Instruct"
#: Lines one review may cost. An 8-line film is 8 asks; the budget is the cap,
#: and a film with more lines is recorded as partly reviewed, never as passed.
EYES_FRAME_BUDGET = 8
#: Total seconds the whole review may take. Past it the eyes stop and say so --
#: a ship shift waits, a gate does not stall.
EYES_BUDGET_S = 240.0
_eyes = None
_filmable_cache = None
_ocr = None


def eyes_available() -> bool:
    """True only when the vision model's bytes are ALREADY on this machine.

    Never downloads. A shift that stops to pull 1 GB of weights is a shift that
    ships nothing, and the owner's rule is that the eyes cost no ship speed.
    """
    try:
        from clip_signals import _find_vlm_snapshot
        return bool(_find_vlm_snapshot())
    except Exception:  # noqa: BLE001
        return False


def _eyes_load():
    """Load SmolVLM once per process (cuda, else cpu float32). False = no eyes."""
    global _eyes
    if _eyes is not None:
        return _eyes
    try:
        from clip_signals import _find_vlm_snapshot, _load_vlm
        _snap = _find_vlm_snapshot()
        _eyes = _load_vlm(_snap) if _snap else False
    except Exception:  # noqa: BLE001
        _eyes = False
    return _eyes


def eyes_release() -> None:
    """Put the model down. The gate runs inside the shift process, and 1 GB of
    weights parked there is RAM the next render needs."""
    global _eyes
    if not _eyes:
        return
    try:
        import gc
        _eyes = None
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        _eyes = None


def _frame_at(video_path: str, t: float, size: str = "384x384") -> str:
    """One frame at t seconds as a jpg temp path (caller deletes).

    `size` is an ffmpeg scale: "384x384" squares the frame for the vision model,
    "-2:854" keeps the portrait aspect for reading text -- squashing 1080x1920
    into a square leans the letters and PP-OCRv3 reads them worse.
    """
    import os as _os
    import tempfile
    from proc import run as _run
    tmp = tempfile.mktemp(suffix=".jpg")
    try:
        _sq = size.lower().split("x") if "x" in size else None
        if _sq and all(s.strip().isdigit() for s in _sq):
            _arg = ["-s", size]
        else:
            _arg = ["-vf", f"scale={size}"]
        _run(["ffmpeg", "-y", "-ss", f"{float(t):.2f}", "-i", str(video_path),
              "-vframes", "1"] + _arg + [tmp], timeout=30)
        if _os.path.exists(tmp) and _os.path.getsize(tmp) > 2000:
            return tmp
    except Exception:  # noqa: BLE001
        pass
    try:
        _os.remove(tmp)
    except Exception:  # noqa: BLE001
        pass
    return ""


def ocr_available() -> bool:
    """True when the 13.8 MB PP-OCRv3 ONNX reader is installed. Never installs."""
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def read_text(frame_path: str) -> list:
    """[{"text","conf","x0","y0","x1","y1"}] for one frame; [] when it cannot read.

    The boxes come back because the defect worth catching is not only WHICH
    words, but where they landed: our own caption printed on top of a card is
    unreadable and no embedding score has ever noticed.
    """
    if not ocr_available() or not frame_path:
        return []
    global _ocr
    try:
        if _ocr is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr = RapidOCR()
        _res, _el = _ocr(frame_path)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for _r in (_res or []):
        try:
            _pts = [(float(_p[0]), float(_p[1])) for _p in _r[0]]
            out.append({"text": str(_r[1]), "conf": float(_r[2]),
                        "x0": min(_p[0] for _p in _pts),
                        "x1": max(_p[0] for _p in _pts),
                        "y0": min(_p[1] for _p in _pts),
                        "y1": max(_p[1] for _p in _pts)})
        except Exception:  # noqa: BLE001
            continue
    return out


def latin_share(text) -> float:
    """Share of this text's letters that the bundled reader can read at all.

    PP-OCRv3 ch is Chinese + Latin. The Arabic editions' captions come back as
    nothing, and a tooth that reads "no caption found" as "caption is wrong"
    would park every Arabic film for a limit of the instrument. Measured
    2026-12-17 on Thrift_Store_Furniture_Flipping_For_Cash_20261104_151950: 17
    Arabic lines, every one vetoed at coverage 0.0 while the only text the
    reader saw was a workers.dev URL inside a stock screen-recording.
    """
    t = str(text or "")
    _lat = len(re.findall(r"[A-Za-z]", t))
    _all = _lat + len(re.findall(r"[\u0600-\u06FF\u4e00-\u9fff]", t))
    return (_lat / _all) if _all else 0.0


def _brand_tokens() -> set:
    toks = set()
    try:
        from content_gen import BRAND_CHANNEL, BRAND_HANDLE
        src = [BRAND_HANDLE, BRAND_CHANNEL]
    except Exception:  # noqa: BLE001
        src = ["@JoJoMoneyTips", "JoJoMoneyTips"]
    for _t in list(src) + ["jojostudio", "studio", "facts"]:
        for _w in re.sub(r"[^a-z ]", " ", str(_t or "").lower()).split():
            if len(_w) > 2:
                toks.add(_w)
        toks.add(re.sub(r"[^a-z]", "", str(_t or "").lower()))
    return toks


def _is_brand(text: str, br: set) -> bool:
    """Our own watermark, even misread: '@loioMoneyTins' is the handle, not a
    third party's mark. Compared by shape because OCR noise is the norm here."""
    from difflib import SequenceMatcher
    n = re.sub(r"[^a-z]", "", str(text or "").lower())
    if not n:
        return True
    for _b in br:
        if len(_b) < 4:
            continue
        if _b in n or n in _b or SequenceMatcher(None, n, _b).ratio() > 0.62:
            return True
    return False


def _is_caption(text: str, lw: list) -> bool:
    """Ours if enough of the line's words are inside this block's letters --
    the renderer welds wrapped words together ("COMPOSITEAND"), so matching is
    by substring, not by token."""
    n = re.sub(r"[^a-z]", "", str(text or "").lower())
    if not n or not lw:
        return False
    _hit = sum(1 for _w in lw if _w in n)
    return _hit >= max(1, int(0.5 * min(len(lw), max(1, len(n) // 4))))


def text_review(video_path: str, cuts: list = None, script: list = None,
                budget_s: float = 120.0) -> dict:
    """Read the words the viewer actually sees and ask if they are the words
    the voice is saying.

    The eyes ask whether the picture matches; nothing on this machine could
    answer "is the caption on screen this sentence, whole, and not printed over
    something else". Measured 2026-12-17 across the 22 cut sheets on disk,
    4.6-12.7 s per film: 20 films clean, the airplane film's line 6 vetoed (our
    card text and our caption occupy the same pixels -- the reader returned
    'StaySTHUSTHE FLEK YOU' because the two blocks are literally on top of each
    other), and the Arabic film abstains instead of vetoing.

    Vetoes only on what the reader can prove:
      coverage of the line's words under 0.6 -> the words on screen are not the
                                               words spoken
      two of our own blocks overlapping >30%  -> our text is printed on itself
    A frame with no readable text, a script the reader cannot read, a line with
    no readable words, and foreign words inside legitimate footage (a shop sign,
    a bottle label, a marker brand) are recorded, never vetoed.

    Returns {"rows":[{"line","t","cov","missing","foreign","overlap","verdict"}],
    "vetoes","recorded","unavailable"}. Never raises.
    """
    import time as _tT
    out = {"rows": [], "vetoes": [], "recorded": [], "unavailable": False}
    try:
        if not ocr_available():
            out["unavailable"] = True
            return out
        _cl = list(cuts or [])
        if not _cl and script:
            _cl = [{"text": (l.get("text") if isinstance(l, dict) else l),
                    "t": 0.0, "dur": 0.0} for l in script]
        _cl = [c for c in _cl if str(c.get("text") or "").strip()]
        if not _cl or not video_path or not os.path.exists(video_path):
            out["unavailable"] = True
            return out
        _br = _brand_tokens()
        _start = _tT.time()
        for _i, _c in enumerate(_cl[:EYES_FRAME_BUDGET]):
            if _tT.time() - _start > budget_s:
                break
            _txt = str(_c.get("text") or "").strip()
            _t = float(_c.get("t") or 0.0) + float(_c.get("dur") or 0.0) / 2.0
            _row = {"line": _i, "t": round(_t, 2), "cov": 0.0, "missing": [],
                    "foreign": [], "overlap": [], "verdict": ""}
            if latin_share(_txt) < 0.4:
                _row["verdict"] = "the reader cannot read this script"
                out["recorded"].append(_i)
                out["rows"].append(_row)
                continue
            _fp = _frame_at(video_path, _t, size="-2:854")
            if not _fp:
                _row["verdict"] = "no frame"
                out["recorded"].append(_i)
                out["rows"].append(_row)
                continue
            _blocks = read_text(_fp)
            try:
                os.remove(_fp)
            except Exception:  # noqa: BLE001
                pass
            try:
                from quality_gate import content_words as _cwT
                _lw = sorted({w for w in _cwT(_txt) if len(w) > 2})
            except Exception:  # noqa: BLE001
                _lw = sorted({w for w in re.findall(r"[a-z]{3,}", _txt.lower())})
            if not _lw:
                _row["verdict"] = "the line has no words to read"
                out["recorded"].append(_i)
                out["rows"].append(_row)
                continue
            _good = [b for b in _blocks if b["conf"] > 0.5]
            _ours = [b for b in _good if _is_caption(b["text"], _lw)]
            _joined = "".join(re.sub(r"[^a-z]", "", str(b["text"]).lower())
                              for b in _good)
            _hit = [w for w in _lw if w in _joined]
            _row["cov"] = round(len(_hit) / len(_lw), 2)
            _row["missing"] = [w for w in _lw if w not in _joined][:5]
            _row["foreign"] = [b["text"] for b in _good
                               if b not in _ours
                               and not _is_brand(b["text"], _br)][:3]
            for _a in range(len(_ours)):
                for _b in range(_a + 1, len(_ours)):
                    _A, _B = _ours[_a], _ours[_b]
                    _ix = max(0.0, min(_A["x1"], _B["x1"])
                              - max(_A["x0"], _B["x0"]))
                    _iy = max(0.0, min(_A["y1"], _B["y1"])
                              - max(_A["y0"], _B["y0"]))
                    _sm = min((_A["x1"] - _A["x0"]) * (_A["y1"] - _A["y0"]),
                              (_B["x1"] - _B["x0"]) * (_B["y1"] - _B["y0"]))
                    if _sm > 0 and (_ix * _iy) / _sm > 0.30:
                        _row["overlap"].append((_A["text"], _B["text"],
                                               round((_ix * _iy) / _sm, 2)))
            if not _good:
                _row["verdict"] = "no readable text on this frame"
                out["recorded"].append(_i)
            elif _row["cov"] < 0.6:
                _row["verdict"] = "the words on screen are not the words spoken"
                out["vetoes"].append(_i)
            elif _row["overlap"]:
                _row["verdict"] = "our own text is printed on top of itself"
                out["vetoes"].append(_i)
            elif _row["foreign"]:
                _row["verdict"] = "caption matches; footage carries its own words"
                out["recorded"].append(_i)
            else:
                _row["verdict"] = "caption matches the voice"
            out["rows"].append(_row)
        return out
    except Exception:  # noqa: BLE001
        out["unavailable"] = True
        return out


def eyes_ask(frame_path: str, question: str) -> str:
    """One yes/no about one frame: "yes", "no", "unclear", "" for abstain.

    One image per ask, always. The clip lane learned this the hard way
    (clip_signals.py:684): SmolVLM-500M denies plainly visible facts when
    several images share one prompt, so batching frames to save seconds buys
    lies instead of speed.
    """
    loaded = _eyes_load()
    if not loaded or not frame_path:
        return ""
    try:
        from PIL import Image
        from clip_signals import _vlm_answer

        class _NoCancel:
            @staticmethod
            def check():
                return None

        with Image.open(frame_path) as _im:
            _img = _im.convert("RGB")
        try:
            _r = _vlm_answer(loaded[0], loaded[1], loaded[2], [_img],
                             question, _NoCancel())
        finally:
            _img.close()
        return str((_r or {}).get("answer") or "unclear")
    except Exception:  # noqa: BLE001
        return ""


def _stem(w: str) -> str:
    w = str(w or "")
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("s"):
        return w[:-1]
    return w


def filmable() -> set:
    """Words this machine owns FOOTAGE of, stemmed.

    Built from the names of the 5198 clips in assets/videos, so it is evidence
    about what can be pointed a camera at, not a word list I invented. It is a
    *permissive* list ("flexibility" is in it because a clip was once named for
    it), which is why it only ever chooses which word to ask about and never
    decides a veto on its own.
    """
    global _filmable_cache
    if _filmable_cache is not None:
        return _filmable_cache
    words: set = set()
    try:
        for _f in os.listdir(os.path.join("assets", "videos")):
            if not _f.endswith(".mp4"):
                continue
            for _w in re.split(r"[^a-z]+", _f.lower()):
                if len(_w) > 3 and not _w.isdigit():
                    words.add(_stem(_w))
    except Exception:  # noqa: BLE001
        pass
    _filmable_cache = words
    return words


def clip_words(src: str) -> set:
    """Stems the stock site put in the clip's own filename: what the picker
    believed it was downloading, in its own words."""
    base = os.path.splitext(os.path.basename(str(src or "")))[0]
    return {_stem(w) for w in re.split(r"[^a-z]+", base.lower())
            if len(w) > 3 and not w.isdigit()}


def _is_plate(src: str) -> bool:
    """A card, CTA or brand plate we rendered on purpose: its job IS words."""
    base = os.path.basename(str(src or "")).lower()
    return bool(re.match(r"^(card|fit\d|cta|brand|plate|outro|end_?card)", base))


def subjects_of(text: str, src: str, topic: str = "") -> tuple:
    """(topic_nouns, shared_nouns) for one spoken line, in sentence order.

    topic_nouns = filmable words the line speaks that the film's own title also
        names. That intersection is what makes the question safe: the title is
        the one string on this machine that says what the whole film is about,
        so "wing" qualifies and "today" does not, even though a clip name on this
        disk contains both.
    shared_nouns = filmable words the line speaks AND the aired clip's filename
        claims -- what the picker believed it was fetching.
    """
    lw = _words(text)
    tw = set(_words(topic))
    _fl = filmable()
    cw_ = clip_words(src)
    seen, topic_in_line, shared_in_line = set(), [], []
    for w in lw:
        if w in seen or len(w) < 4 or w not in _fl:
            continue
        seen.add(w)
        if w in tw:
            topic_in_line.append(w)
        if w in cw_:
            shared_in_line.append(w)
    return (topic_in_line, shared_in_line)


def _words(text) -> list:
    """Content words in the order they were SPOKEN, stemmed.

    quality_gate.content_words answers "which words are here" with a set, which
    is right for a receipt and wrong here: the first noun in a sentence is its
    subject, and the title's word order is what turns "wing" + "airplane" into
    "airplane wing" instead of "wing airplane".
    """
    try:
        from quality_gate import content_words as _cw
        keep = set(_cw(text))
    except Exception:  # noqa: BLE001
        keep = None
    out = []
    for w in re.findall(r"[a-z]{4,}", str(text or "").lower()):
        if keep is not None and w not in keep:
            continue
        out.append(_stem(w))
    return out


def _singular(w: str) -> str:
    """One thing, spelled the way English spells it.

    `_stem` is a matching key, not a word: it drops any trailing "s", so
    "business" arrives as "busines" and "classes" as "classe". This is the same
    job done with the two endings `_stem` cannot tell apart.
    """
    w = str(w or "")
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("sses", "shes", "ches", "xes", "zes")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _speak(stem: str, *texts: str) -> str:
    """A matching stem back into a word a picture can actually be asked about.

    Asking a vision model "Is there a busines in this picture?" is not a question
    it can answer -- the string is `_stem`'s doing, not a word -- so it can only
    say no. Measured 2026-12-18 on
    output/Cheapest_Business-class_flight_to_Japan_with_ZipAir_20261218_145859
    line 5, where that string was asked over a frame of a jet wing on an apron
    and the finished film was parked on a fatal eyes veto.

    The spelling comes out of the film's own words (title, then line, then the
    clip's name) and is singularized, because the title says "wings" and the
    question wants "wing".
    """
    for _t in texts:
        for _w in re.findall(r"[a-z]{4,}", str(_t or "").lower()):
            if _stem(_w) == stem:
                return _singular(_w)
    return stem


# The head-nouns of questions that name an event, a service, a number or a
# stretch of time: nothing a camera can point at inside one still frame. This is
# a word list, and it is deliberately short -- it only ever decides whether a
# "no" is allowed to VETO, never whether a frame passes. Measured 2026-12-18: the
# same word "flight" answered yes on lines 0 and 1 of one film and no on line 5
# of the same film over the same kind of jet-wing footage, so a no on it carries
# no information about the picture. A line whose every question is unpointable is
# recorded as an abstention, which is what this tooth's own law says to do with
# "one unphotographable word".
UNPOINTABLE = frozenset(_stem(w) for w in (
    "flight", "business", "trip", "journey", "travel", "tour", "vacation",
    "holiday", "deal", "offer", "discount", "sale", "refund", "booking",
    "reservation", "appointment", "meeting", "interview", "class", "lesson",
    "course", "training", "service", "support", "delivery", "shipping",
    "price", "cost", "fee", "salary", "income", "profit", "loss", "revenue",
    "budget", "growth", "trend", "future", "idea", "method", "option",
    "choice", "strategy", "mistake", "problem", "solution", "secret",
    "benefit", "risk", "reason", "hustle", "time", "hour", "minute",
    "second", "day", "week", "month", "year",
))


def pointable(phrase: str) -> bool:
    """Does this question name a thing that can be seen in one frame?

    The head-noun decides: "airplane wing" is about a wing, and "business class"
    is about a class. Both words of a two-word question are asked in the same
    frame, so a modifier cannot make an event visible.
    """
    _ws = re.findall(r"[a-z]+", str(phrase or "").lower())
    if not _ws:
        return False
    return _stem(_singular(_ws[-1])) not in UNPOINTABLE


def title_nouns(topic: str) -> list:
    """Filmable nouns in the film's own title, in title order."""
    _fl = filmable()
    out, seen = [], set()
    for w in _words(topic):
        if w not in seen and w in _fl and len(w) > 3:
            seen.add(w)
            out.append(w)
    return out


def ask_phrase(noun: str, topic: str = "", line_text: str = "",
               src: str = "") -> str:
    """The noun as the TITLE says it, because the bare word is not the question.

    Measured 2026-12-17: "Is there a wing in this picture?" against an upward
    revenue chart -> yes, and against aerial yoga silk -> yes. The same frame
    against "Is there an airplane wing in this picture?" -> no, no. A 500M model
    reads "wing" as any wing-like shape; the modifier is the whole test. So the
    modifier comes out of the title's own adjacent words, which is the same
    string the film was researched and cut against.

    Both halves are spoken, not stemmed: a question built out of a matching key
    asks about a word that does not exist (see `_speak`).
    """
    ws = _words(topic)
    _fl = filmable()
    _say = (topic, line_text, src)
    for _i, _w in enumerate(ws):
        if _w != noun:
            continue
        for _j in (_i - 1, _i + 1):
            if 0 <= _j < len(ws) and ws[_j] in _fl and ws[_j] != noun:
                _a = _speak(ws[_j], *_say)
                _b = _speak(noun, *_say)
                return (_a + " " + _b) if _j < _i else (_b + " " + _a)
    return _speak(noun, *_say)


def eyes_review(video_path: str, script: list = None, spans: list = None,
                cuts: list = None, topic: str = "",
                budget_s: float = EYES_BUDGET_S) -> dict:
    """Look at the frame each line airs over and ask if the thing the film is
    about is in it.

    Measured 2026-12-17 on the airplane film, three question shapes:
      "does this picture show what this sentence is about" -> yes on 8/8,
        including the aerial-yoga silk under the wing sentence. USELESS.
      "what is the main object" -> Airplane / Water / Curtain / Wings, and our
        own watermark on 5 of 8. It reads burned-in text, not footage. UNSTABLE.
      "Is there an airplane wing in this picture?" -> Yes on wing footage, No on
        the yoga silk, No on the text card. CORRECT on all three.
    So the question names ONE concrete noun, taken from the line but limited to
    nouns the film's TITLE also names, and a second noun is asked only when the
    first gets a "no". A veto needs both to say no, so one awkward word can
    never sink a film:

      topic noun found in the pixels                   -> matches
      both nouns "no", both pointable, clip name agreed-> frame contradicts its
                                                          own label
      both nouns "no", both pointable, clip name shares
      nothing                                          -> off-topic clip
      both nouns "no" but a noun names an event, not a
      thing                                            -> recorded, never vetoed
      card/CTA plate, no askable noun, one "no" only   -> recorded, never vetoed

    Measured 2026-12-18 on the ZipAir film, before those last two rules existed:
    line 5 airs over a jet wing on an apron and the tooth asked "Is there a
    flight in this picture?" and "Is there a busines in this picture?" -- the
    second string is `_stem`'s doing, not a word, and the first is an event no
    still frame can contain. Both said no, the veto fired, the finished film was
    parked, and the same word "flight" had already said YES on lines 0 and 1 of
    the same film over the same kind of footage.

    Measured result on that film, 26.7 s, 8 lines: lines 3 (aerial-yoga silk), 4
    (revenue chart) and 5 (AI-server animation) vetoed -- all three are frames
    I had already condemned by eye. Two known misses, both conservative: the
    seagull frame at 12.3 s answers "yes, an airplane wing" because a gull's wing
    is a wing to a 500M model, and a line that never names the title's subject
    cannot veto at all. This tooth catches a picture of the wrong SUBJECT, not a
    picture of a near-miss.

    Returns {"rows":[{"line","t","src","asked","answers","offlabel","plate",
    "verdict"}], "judged","vetoes","recorded","unavailable","spread"}.
    Never raises.
    """
    import time as _tE
    out = {"rows": [], "judged": 0, "vetoes": [],
           "recorded": [], "unavailable": False,
           "spread": not bool(cuts) and not bool(spans)}
    try:
        lines = []
        if cuts:
            for _i, _c in enumerate(cuts):
                _txt = str(_c.get("text") or "").strip()
                if _txt:
                    lines.append((_i, _txt, float(_c.get("t") or 0.0)
                                  + float(_c.get("dur") or 0.0) / 2.0,
                                  str(_c.get("src") or "")))
        else:
            _sc = [str((l.get("text") if isinstance(l, dict) else l) or "").strip()
                   for l in (script or [])]
            _sp = list(spans or [])
            _dur = 0.0
            for _i, _txt in enumerate(_sc):
                if not _txt:
                    continue
                if _i < len(_sp) and _sp[_i]:
                    _t = float(_sp[_i][0] or 0.0) + float(_sp[_i][1] or 0.0) / 2.0
                else:
                    if not _dur:
                        try:
                            from proc import run as _run
                            _r = _run(["ffprobe", "-v", "error", "-show_entries",
                                       "format=duration", "-of",
                                       "default=noprint_wrappers=1:nokey=1",
                                       str(video_path)], timeout=15)
                            _dur = float((_r.stdout or "0").strip().split()[0])
                        except Exception:  # noqa: BLE001
                            _dur = 0.0
                    _t = (_dur or 30.0) * (_i + 0.5) / max(1, len(_sc))
                lines.append((_i, _txt, _t, ""))
        if not lines or not video_path or not os.path.exists(video_path):
            out["unavailable"] = True
            return out
        if not eyes_available():
            out["unavailable"] = True
            return out
        _start = _tE.time()
        for _i, _txt, _t, _src in lines[:EYES_FRAME_BUDGET]:
            if _tE.time() - _start > budget_s:
                break
            _topic, _shared = subjects_of(_txt, _src, topic)
            _can_veto = bool(_topic)
            _cands = []
            _head = title_nouns(topic)
            _first = (_topic or _shared)[:1]
            if _first:
                _cands.append(ask_phrase(_first[0], topic, _txt, _src))
            if _can_veto:
                # The second question must name a DIFFERENT OBJECT, not the same
                # object with a different modifier. Measured 2026-12-17 on the
                # aerial-yoga frame: "airplane wing" -> no (correct), then the
                # modifier-swap "wing bend" -> YES, because her bent arm looks
                # like a bending shape, and the bad frame walked free. Asking
                # "airplane" instead -> no, and the veto fires.
                for _w in _head:
                    _ph = _speak(_w, topic, _txt, _src)
                    if _ph in _cands:
                        continue
                    _cands.append(_ph)
                    if len(_cands) >= 2:
                        break
                _cands = _cands[:2]
            else:
                _cands = _cands[:1]
            _row = {"line": _i, "t": round(_t, 2),
                    "src": os.path.basename(_src)[:38], "asked": _cands,
                    "answers": {}, "offlabel": not _shared,
                    "veto_ok": _can_veto, "plate": _is_plate(_src),
                    "text": _txt[:78], "verdict": ""}
            if _row["plate"]:
                _row["verdict"] = "text plate"
                out["recorded"].append(_i)
                out["rows"].append(_row)
                continue
            if not _cands:
                _row["verdict"] = "line names nothing filmable"
                out["recorded"].append(_i)
                out["rows"].append(_row)
                continue
            _fp = _frame_at(video_path, _t)
            if not _fp:
                _row["verdict"] = "no frame"
                out["recorded"].append(_i)
                out["rows"].append(_row)
                continue
            for _w in _cands:
                _row["answers"][_w] = eyes_ask(
                    _fp, f"Is there {'an' if _w[0] in 'aeiou' else 'a'} {_w} "
                    "in this picture? Answer yes or no.")
                if _row["answers"][_w] == "yes":
                    break
            try:
                os.remove(_fp)
            except Exception:  # noqa: BLE001
                pass
            _ans = list(_row["answers"].values())
            out["judged"] += len([a for a in _ans if a in ("yes", "no")])
            if "yes" in _ans:
                _row["verdict"] = "matches"
            elif not _can_veto:
                _row["verdict"] = "line names nothing about the subject"
                out["recorded"].append(_i)
            elif len(_ans) < 2:
                _row["verdict"] = ("one no, no second noun" if _ans
                                   else "no answer")
                out["recorded"].append(_i)
            elif all(a == "no" for a in _ans):
                # Two "no"s only mean something if two of the questions named a
                # thing that could be in the frame. Measured 2026-12-18 on the
                # ZipAir film: line 5 airs over a jet wing on an apron, both
                # questions were about a flight and a business, both said no, and
                # the tooth vetoed a correct picture. A frame can be condemned by
                # two object-nouns; it cannot be condemned by two events.
                if len([w for w in _row["answers"] if pointable(w)]) < 2:
                    _row["verdict"] = "no pointable noun to veto on"
                    out["recorded"].append(_i)
                else:
                    _row["verdict"] = ("off-topic clip" if _row["offlabel"]
                                       else "frame contradicts its label")
                    out["vetoes"].append(_i)
            else:
                _row["verdict"] = "unclear"
                out["recorded"].append(_i)
            out["rows"].append(_row)
        return out
    except Exception:  # noqa: BLE001
        out["unavailable"] = True
        return out

