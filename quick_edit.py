"""Quick edit: change a finished video WITHOUT a full re-source.

Usage:
  python quick_edit.py meta <final_mp4> --title "..." [--desc "..."]
  python quick_edit.py rethumb <final_mp4> [--style money|clean]
  python quick_edit.py recut <final_mp4> [--line N --keyword "new search"]
      Swaps B-roll for one line (or all lines if --line omitted) using
      clips already in assets/videos — no Pexels sourcing, no TTS.
      Re-renders via video_engine.create_video with the SAME audio.

Why: competitors swap caption/b-roll/music/voice without re-rendering
from scratch. Sourcing (110s) + TTS (60s) are the slow parts — this
skips both. Never raises out (CLI prints plain-English errors).
"""
import argparse
import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent


def _final_and_meta(arg: str):
    p = Path(arg)
    if not p.is_absolute():
        p = BASE / "output" / arg
    if p.suffix != ".mp4":
        raise RuntimeError(f"not an mp4: {arg}")
    meta = Path(str(p) + ".meta.json")
    if not meta.exists():
        # allow passing the non-final twin; resolve to final
        stem = p.stem.replace("_final", "")
        cands = sorted((BASE / "output").glob(stem + "*_final.mp4"))
        if cands:
            p = cands[-1]
            meta = Path(str(p) + ".meta.json")
    if not meta.exists():
        raise RuntimeError(f"no .meta.json next to {p.name} — is it a JOJO render?")
    return p, meta


def cmd_meta(final_mp4, title=None, desc=None):
    p, meta = _final_and_meta(final_mp4)
    m = json.loads(meta.read_text(encoding="utf-8"))
    if title:
        m["title"] = title[:95]
    if desc is not None:
        m["description"] = desc
    meta.write_text(json.dumps(m, indent=2), encoding="utf-8")
    print(f"META updated: {p.name} -> {m.get('title', '')[:80]}")


def cmd_rethumb(final_mp4, style="money"):
    p, meta = _final_and_meta(final_mp4)
    m = json.loads(meta.read_text(encoding="utf-8"))
    from thumbnail_engine import render_thumbnail
    stem = p.stem
    out = BASE / "output" / f"{stem}_thumb_{style}.png"
    render_thumbnail(str(p), m.get("title", stem), str(out))
    m["thumbnail"] = str(out)
    meta.write_text(json.dumps(m, indent=2), encoding="utf-8")
    print(f"THUMBNAIL rebuilt: {out.name}")


def get_lines(final_mp4):
    """Script line texts for a finished video (for pickers). Returns
    [text] (possibly empty). Never raises."""
    try:
        p, _meta = _final_and_meta(final_mp4)
        head = p.stem.split("__")[0]
        cuts_file = None
        for cand in sorted((BASE / "output").glob(head + "*cuts.json")):
            cuts_file = cand
        if cuts_file is None:
            return []
        cuts = json.loads(Path(cuts_file).read_text(encoding="utf-8"))
        seen = []
        for c in cuts.get("cuts", []):
            li = int(c.get("line", 0) or 0)
            while len(seen) <= li:
                seen.append("")
            if not seen[li]:
                seen[li] = str(c.get("text", ""))
        return seen
    except Exception:  # noqa: BLE001
        return []


def cmd_recut(final_mp4, line=None, keyword=None):
    p, meta = _final_and_meta(final_mp4)
    m = json.loads(meta.read_text(encoding="utf-8"))
    # script recovery: cuts.json holds per-line text; rebuild script lines
    cuts_path = str(p).replace("_final.mp4", ".mp4").replace(".mp4", "")
    cuts_file = None
    for cand in (BASE / "output").glob(Path(cuts_path).name + "*cuts.json"):
        cuts_file = cand
        break
    if cuts_file is None:
        # fall back: any cuts.json matching the stem head
        head = p.stem.split("__")[0][:30]
        cands = sorted((BASE / "output").glob(head + "*cuts.json"))
        if cands:
            cuts_file = cands[-1]
    if cuts_file is None:
        raise RuntimeError("no _cuts.json found — cannot rebuild script for recut.")
    cuts = json.loads(Path(cuts_file).read_text(encoding="utf-8"))
    seen = []
    for c in cuts.get("cuts", []):
        li = c.get("line", 0)
        while len(seen) <= li:
            seen.append({"text": c.get("text", ""), "keyword": "",
                         "section": "step"})
        if keyword and line is not None and li == line:
            seen[li]["keyword"] = keyword
    # fill missing keywords from existing clip names per line
    import glob as _g
    vids = sorted(_g.glob(os.path.join(str(BASE / "assets" / "videos"), "*.mp4")))
    if line is not None and keyword:
        kw = keyword.replace(" ", "_")
        matches = [v for v in vids if os.path.basename(v).startswith(kw)]
        if not matches:
            raise RuntimeError(
                f"no cached clips for keyword '{keyword}' — drop mp4s named "
                f"{kw}_*.mp4 into assets/videos first (no download in recut).")
        print(f"   {len(matches)} cached clip(s) for '{keyword}' — re-rendering.")
    script = seen
    # audio: the raw voiceover twin (same stem, _raw.mp3 in assets/audio)
    audio = None
    head = p.stem.split("__")[0]
    for a in sorted((BASE / "assets" / "audio").glob(head + "*_raw.mp3")):
        audio = a
    if audio is None:
        # newest raw as fallback
        raws = sorted((BASE / "assets" / "audio").glob("*_raw.mp3"),
                      key=lambda x: x.stat().st_mtime)
        if raws:
            audio = raws[-1]
    if audio is None:
        raise RuntimeError("no raw voiceover found in assets/audio — full render needed.")
    from video_engine import create_video
    out = BASE / "output" / f"{p.stem}_edit.mp4"
    create_video(audio_path=str(audio),
                 videos_folder=str(BASE / "assets" / "videos"),
                 output_path=str(out), script=script,
                 niche=m.get("niche", "finance"))
    print(f"RECUT done (no sourcing, no TTS): {out.name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="JOJO quick edit (no full re-render)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("meta", help="retitle / re-describe (instant, no render)")
    m.add_argument("mp4"); m.add_argument("--title"); m.add_argument("--desc")
    t = sub.add_parser("rethumb", help="rebuild thumbnail (seconds)")
    t.add_argument("mp4"); t.add_argument("--style", default="money")
    r = sub.add_parser("recut", help="swap B-roll, fast re-render (no sourcing/TTS)")
    r.add_argument("mp4"); r.add_argument("--line", type=int, default=None)
    r.add_argument("--keyword", default=None)
    a = ap.parse_args()
    try:
        if a.cmd == "meta":
            cmd_meta(a.mp4, a.title, a.desc)
        elif a.cmd == "rethumb":
            cmd_rethumb(a.mp4, a.style)
        elif a.cmd == "recut":
            cmd_recut(a.mp4, a.line, a.keyword)
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {e}")
        sys.exit(1)
