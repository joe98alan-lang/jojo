"""A pixel index for the footage pool.

WHY THIS EXISTS. The pool is 5174 files named <search-query>_<id>.mp4, and that
name is the only content record that survives on disk: image_engine.clip_meta
holds the provider's own fields but is an in-memory dict that dies with the
process. So "does this clip show the sentence" has been answered by comparing
the sentence to the query that fetched the clip -- a question that cannot be
wrong and therefore cannot be right either. Measured on the window-washing video
that shipped with every score green: the line "bucket, squeegee, scrub pad"
shares ZERO content words with the clip it aired, and the clip is a barefoot
toddler carrying a stick.

Coverage makes it worse. Median clips per query is 1 (53% of queries have
exactly one clip), so a line whose query was already used has no alternative to
choose from. The only way to give a line a real choice is to search the whole
pool by pixels, which is what this file makes cheap: encode every clip once,
then answer "what in the pool actually shows this?" with a cosine.

The same pass records what the frame looks like in the crudest useful sense --
luminance, chroma, and whether it is near-blank -- because the highest-scoring
"cleaning supplies" clip in the pool turned out to be a pale empty wall, and a
blank frame should be rejected on its own merits before any semantic question
is asked.

Nothing here blocks or rewrites a decision; it measures. Callers gate.
"""
import base64
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
POOL_DIR = os.path.join(BASE, "assets", "videos")
INDEX_PATH = os.path.join(BASE, "output", ".forge", "clip_index.npz")
FRAME_S = "384x384"
FRAME_AT = 1.5
_BLANK_LUM_STD = 9.0      # a frame flatter than this has no subject in it
_BLANK_CHROMA = 10.0      # and no colour either
# AND, not OR. Measured 2026-12-14: the old OR-rule flagged 498 of 5174 clips
# (9.6%), and the frames it flagged included wet concrete, grey offices and
# other desaturated-but-detailed footage -- a frame with a subject in it. Low
# chroma alone means "monochrome", which is a look, not a defect. Only a frame
# that is flat in luminance AND colourless has nothing to show.


def _ffmpeg() -> str:
    return os.environ.get("JOJO_FFMPEG", "ffmpeg")


def _one_frame(clip: str, dst_dir: str) -> Optional[str]:
    """One representative frame per clip, in a single process spawn.

    Tries FRAME_AT, then 0.2s: stock clips are often shorter than 1.5s and the
    index must not silently skip them.
    """
    stem = os.path.splitext(os.path.basename(clip))[0][:120]
    for at in (FRAME_AT, 0.2):
        png = os.path.join(dst_dir, f"{stem}_{at}.png")
        try:
            subprocess.run([_ffmpeg(), "-hide_banner", "-loglevel", "error",
                            "-y", "-ss", str(at), "-i", clip, "-frames:v", "1",
                            "-vf", f"scale={FRAME_S}", png],
                           capture_output=True, timeout=45)
        except Exception:  # noqa: BLE001
            continue
        if os.path.exists(png) and os.path.getsize(png) > 1500:
            return png
        try:
            if os.path.exists(png):
                os.remove(png)
        except Exception:  # noqa: BLE001
            pass
    return None


def _stats(png: str) -> Tuple[float, float, float, bool]:
    """(mean luminance, luminance spread, mean chroma, blank) off the frame.

    The spread is stored, not just used: it is the number that decides whether a
    clip is refused, so an index that kept only the mean could never be audited
    or retuned after its rule changed. That is how 9.6% of the pool came to be
    flagged without anyone being able to ask why."""
    try:
        from PIL import Image
        a = np.asarray(Image.open(png).convert("RGB"), dtype=np.float32)
    except Exception:  # noqa: BLE001
        return 0.0, 0.0, 0.0, True
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    lstd = float(lum.std())
    chroma = float(np.mean(np.max(a, axis=2) - np.min(a, axis=2)))
    blank = bool(lstd < _BLANK_LUM_STD and chroma < _BLANK_CHROMA)
    return round(float(lum.mean()), 1), round(lstd, 1), round(chroma, 1), blank


LAST_ERROR = ""


def _unwrap(out) -> np.ndarray:
    """The projected embedding, whichever shape transformers handed back.

    On 5.17 get_image_features()/get_text_features() return a
    BaseModelOutputWithPooling whose .pooler_output IS the joint-space vector:
    verified against visual_matcher.score_images() on the same (line, frame)
    pair, both report 0.222. Older versions return a bare tensor. Getting this
    wrong is not loud -- dividing an output object by .norm() raises, and if the
    caller swallows exceptions the index fills with zeros that still load,
    still query and still print a confident clip count.
    """
    t = getattr(out, "pooler_output", None)
    if t is None:
        t = out
    return t.float().cpu().numpy().astype(np.float32)


def _embed_many(paths: List[str]) -> np.ndarray:
    """L2-normalised CLIP image vectors, in model order. Zeros where unusable."""
    import torch
    import visual_matcher as vm
    out = np.zeros((len(paths), 512), dtype=np.float16)
    if not paths or not vm._load():
        LAST_ERROR = "model unavailable"
        return out
    from PIL import Image
    good, idx = [], []
    for i, p in enumerate(paths):
        try:
            good.append(Image.open(p).convert("RGB"))
            idx.append(i)
        except Exception:  # noqa: BLE001
            continue
    if not good:
        LAST_ERROR = "no image could be decoded"
        return out
    try:
        inputs = vm._processor(images=good, return_tensors="pt")
        inputs = {k: (v.to(next(vm._model.parameters()).device)
                      if hasattr(v, "to") else v) for k, v in inputs.items()}
        with torch.no_grad():
            vecs = _unwrap(vm._model.get_image_features(**inputs))
    except Exception as e:  # noqa: BLE001
        LAST_ERROR = f"{type(e).__name__}: {e}"[:200]
        return out
    if vecs.shape[0] != len(good):
        LAST_ERROR = f"image vector count {vecs.shape[0]} != {len(good)}"
        return out
    vecs = vecs / np.maximum(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-9)
    for j, i in enumerate(idx):
        out[i] = vecs[j].astype(np.float16)
    return out


def embed_texts(texts: List[str]) -> np.ndarray:
    """L2-normalised CLIP text vectors, same space as the index."""
    import torch
    import visual_matcher as vm
    out = np.zeros((len(texts), 512), dtype=np.float16)
    if not texts or not vm._load():
        LAST_ERROR = "model unavailable"
        return out
    try:
        inputs = vm._processor(text=[str(t)[:400] for t in texts],
                               return_tensors="pt", padding=True,
                               truncation=True)
        inputs = {k: (v.to(next(vm._model.parameters()).device)
                      if hasattr(v, "to") else v) for k, v in inputs.items()}
        with torch.no_grad():
            vecs = _unwrap(vm._model.get_text_features(**inputs))
    except Exception as e:  # noqa: BLE001
        LAST_ERROR = f"{type(e).__name__}: {e}"[:200]
        return out
    if vecs.shape[0] != len(texts):
        LAST_ERROR = f"text vector count {vecs.shape[0]} != {len(texts)}"
        return out
    return (vecs / np.maximum(
        np.linalg.norm(vecs, axis=1, keepdims=True), 1e-9)).astype(np.float16)


def pool_files(pool_dir: str = POOL_DIR) -> List[str]:
    try:
        return sorted(f for f in os.listdir(pool_dir)
                      if f.lower().endswith(".mp4"))
    except Exception:  # noqa: BLE001
        return []


def build(pool_dir: str = POOL_DIR, out_path: str = INDEX_PATH,
          workers: int = 8, limit: int = 0, verbose: bool = True) -> dict:
    """Encode every pool clip once. Resumable: files already in the index are
    skipped, so an interrupted backfill continues where it stopped."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    names, embs, lums, lumstds, chroma, blanks = [], [], [], [], [], []
    if os.path.exists(out_path):
        try:
            z = np.load(out_path, allow_pickle=False)
            names = [str(x) for x in z["names"]]
            embs = list(z["emb"])
            lums = [float(x) for x in z["lum"]]
            lumstds = ([float(x) for x in z["lumstd"]] if "lumstd" in z
                       else [0.0] * len(names))
            chroma = [float(x) for x in z["chroma"]]
            blanks = [bool(x) for x in z["blank"]]
        except Exception:  # noqa: BLE001
            names, embs, lums, lumstds, chroma, blanks = [], [], [], [], [], []
    have = set(names)
    todo = [f for f in pool_files(pool_dir) if f not in have]
    if limit:
        todo = todo[:limit]
    if verbose:
        print(f"pool: {len(pool_files(pool_dir))} clips, "
              f"{len(have)} already indexed, {len(todo)} to encode")
    tmp = os.path.join(os.path.dirname(out_path), ".clip_frames")
    os.makedirs(tmp, exist_ok=True)
    done = 0
    while done < len(todo):
        chunk = todo[done:done + 512]
        with ThreadPoolExecutor(max_workers=workers) as ex:
            paths = list(ex.map(
                lambda f: _one_frame(os.path.join(pool_dir, f), tmp), chunk))
        vecs = _embed_many([p for p in paths if p])
        if not len(paths) or not float(np.abs(vecs).sum()):
            # A zero-vector index loads, queries and prints a confident row
            # count while measuring nothing. Refuse to produce one.
            print(f"  ABORT: CLIP returned no vectors ({LAST_ERROR or 'all zero'}).")
            return {"n": len(names), "added": done, "error": LAST_ERROR}
        stats = {}
        for f, p in zip(chunk, paths):
            if p:
                stats[f] = _stats(p)
                try:
                    os.remove(p)
                except Exception:  # noqa: BLE001
                    pass
        vi = 0
        for f, p in zip(chunk, paths):
            if not p:
                names.append(f)
                embs.append(np.zeros(512, dtype=np.float16))
                lums.append(0.0)
                lumstds.append(0.0)
                chroma.append(0.0)
                blanks.append(True)   # unwatchable counts as unusable
                continue
            lum, lstd, chr_, blank = stats.get(f, (0.0, 0.0, 0.0, True))
            names.append(f)
            embs.append(vecs[vi])
            vi += 1
            lums.append(lum)
            lumstds.append(lstd)
            chroma.append(chr_)
            blanks.append(blank)
        done += len(chunk)
        _save(out_path, names, embs, lums, lumstds, chroma, blanks)
        if verbose:
            print(f"  indexed {done}/{len(todo)}")
    try:
        os.rmdir(tmp)
    except Exception:  # noqa: BLE001
        pass
    return {"n": len(names), "added": done}


def restats(pool_dir: str = POOL_DIR, out_path: str = INDEX_PATH,
            workers: int = 10, verbose: bool = True) -> dict:
    """Recompute the pixel statistics without touching the embeddings.

    The blank flag is a threshold on measurements the index already has to make,
    and a threshold is a claim that can turn out wrong. Re-encoding 5174 CLIP
    vectors to correct a flag would cost an hour of GPU for a number that took
    milliseconds per frame to compute, so this pass reads frames only and rewrites
    lum/lumstd/chroma/blank in place, keeping names and emb exactly as they are.
    """
    if not os.path.exists(out_path):
        return {"n": 0, "error": "no index"}
    z = np.load(out_path, allow_pickle=False)
    names = [str(x) for x in z["names"]]
    embs = z["emb"]
    lums, lumstds, chroma, blanks = [], [], [], []
    tmp = os.path.join(os.path.dirname(out_path), ".clip_frames")
    os.makedirs(tmp, exist_ok=True)
    changed = 0

    def one(f):
        p = _one_frame(os.path.join(pool_dir, f), tmp)
        try:
            return f, (p, _stats(p) if p else (0.0, 0.0, 0.0, True))
        finally:
            if p:
                try:
                    os.remove(p)
                except Exception:  # noqa: BLE001
                    pass

    with ThreadPoolExecutor(max_workers=workers) as ex:
        got = dict(ex.map(one, names))
    for f in names:
        _p, (lum, lstd, chr_, blank) = got.get(f, (None, (0.0, 0.0, 0.0, True)))
        lums.append(lum)
        lumstds.append(lstd)
        chroma.append(chr_)
        blanks.append(blank)
    changed = int(np.sum(np.array(blanks, dtype=bool) !=
                         np.array(z["blank"], dtype=bool))) if "blank" in z else len(names)
    _save(out_path, names, list(embs), lums, lumstds, chroma, blanks)
    _CACHE.update(path=None, mtime=None, data=None)
    if verbose:
        print(f"  restats: {len(names)} clips, {int(sum(blanks))} now flagged "
              f"blank ({changed} decisions changed)")
    try:
        os.rmdir(tmp)
    except Exception:  # noqa: BLE001
        pass
    return {"n": len(names), "blank": int(sum(blanks)), "changed": changed}


def _save(out_path, names, embs, lums, lumstds, chroma, blanks):
    np.savez(out_path,
             names=np.array(names, dtype="U140"),
             emb=np.stack(embs).astype(np.float16) if len(embs) else
             np.zeros((0, 512), dtype=np.float16),
             lum=np.array(lums, dtype=np.float32),
             lumstd=np.array(lumstds, dtype=np.float32),
             chroma=np.array(chroma, dtype=np.float32),
             blank=np.array(blanks, dtype=bool))


_CACHE = {"path": None, "mtime": None, "data": None}


def load(out_path: str = INDEX_PATH) -> Optional[dict]:
    if not os.path.exists(out_path):
        return None
    try:
        mt = os.path.getmtime(out_path)
        if _CACHE["path"] == out_path and _CACHE["mtime"] == mt:
            return _CACHE["data"]
        z = np.load(out_path, allow_pickle=False)
        d = {"names": [str(x) for x in z["names"]],
             "emb": z["emb"].astype(np.float32),
             "lum": z["lum"], "chroma": z["chroma"], "blank": z["blank"],
             "lumstd": (z["lumstd"] if "lumstd" in z
                        else np.zeros(len(z["names"]), dtype=np.float32))}
        _CACHE.update(path=out_path, mtime=mt, data=d)
        return d
    except Exception:  # noqa: BLE001
        return None


def search(line_text: str, k: int = 8, pool_dir: str = POOL_DIR,
           exclude: Tuple[str, ...] = (), drop_blank: bool = True,
           out_path: str = INDEX_PATH) -> List[Tuple[str, float]]:
    """Every clip in the pool ranked by what its pixels show, for one sentence.

    This is the question the filename could never answer. drop_blank removes
    frames with no subject in them (a pale wall is not B-roll of anything).
    Returns [] when there is no index -- callers must treat empty as UNMEASURED,
    not as "nothing matches".
    """
    d = load(out_path)
    if not d or not line_text:
        return []
    if not float(np.abs(d["emb"]).sum()):
        return []          # an empty index is not a pool of bad clips
    q = embed_texts([str(line_text)[:400]])
    if not float(np.abs(q).sum()):
        return []
    sims = d["emb"] @ q[0]
    keep = np.ones(len(d["names"]), dtype=bool)
    if drop_blank:
        keep &= ~d["blank"]
    if exclude:
        ex = {os.path.basename(str(e)) for e in exclude}
        for i, n in enumerate(d["names"]):
            if n in ex:
                keep[i] = False
    order = np.argsort(-np.where(keep, sims, -2.0))[:k]
    return [(d["names"][i], round(float(sims[i]), 3))
            for i in order if keep[i] and sims[i] > -1.0]


def stats_for(name: str, out_path: str = INDEX_PATH) -> Optional[dict]:
    d = load(out_path)
    if not d:
        return None
    base = os.path.basename(str(name))
    try:
        i = d["names"].index(base)
    except ValueError:
        return None
    return {"file": base, "lum": float(d["lum"][i]),
            "lumstd": float(d["lumstd"][i]),
            "chroma": float(d["chroma"][i]), "blank": bool(d["blank"][i])}


def summary(out_path: str = INDEX_PATH) -> str:
    d = load(out_path)
    if not d:
        return "clip index: absent (nothing has been measured)"
    nb = int(d["blank"].sum())
    return (f"clip index: {len(d['names'])} clips, {nb} near-blank "
            f"({100 * nb / max(1, len(d['names'])):.0f}%), "
            f"median luminance {float(np.median(d['lum'])):.0f}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--query", default="")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--restats", action="store_true",
                    help="recompute pixel stats under the current rule, "
                         "keeping every CLIP vector already earned")
    a = ap.parse_args()
    if a.restats:
        restats(workers=a.workers)
        print(summary())
    elif a.query:
        for f, s in search(a.query, k=12):
            st = stats_for(f) or {}
            print(f"  {s:.3f}  lum {st.get('lum', 0):6.1f}  "
                  f"spread {st.get('lumstd', 0):6.1f}  "
                  f"chroma {st.get('chroma', 0):5.1f}  {f[:48]}")
    elif a.summary:
        print(summary())
    else:
        build(workers=a.workers, limit=a.limit)
        print(summary())
