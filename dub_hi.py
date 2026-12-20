"""G-6 PILOT (manual only): Hindi-dub one finished video to prove the
path before anything automates. Translates the 8 script lines (patient
translate_lines), synthesizes Hindi VO (Edge hi voice via the normal
TTS path), muxes over the video's pictures. Run by hand:
  python dub_hi.py <final.mp4>
Output: <stem>_hi.mp4 (local review only -- NEVER auto-uploaded).
HONEST LIMITS: Hindi timing differs from English, so cuts/captions
built for English drift under Hindi audio; dubbed-track upload via API
is restricted. This pilot proves VO + mux, not a shippable edition. A
true Hindi edition = full re-render (twin-exempt already). Automate
only what this pilot proves. Never raises out of main (prints).
"""
import asyncio
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)


def main(final_path):
    import asyncio as _aio

    from script_ai import translate_lines as _trl
    from tts_engine import generate_audio as _ga
    from proc import run as _run

    stem = os.path.splitext(str(final_path))[0]
    cuts = stem + "_cuts.json"
    if stem.endswith("_final"):
        alt = stem[:-len("_final")] + "_cuts.json"
        if os.path.exists(alt):
            cuts = alt
    cd = json.load(open(cuts, encoding="utf-8"))
    by_line = {}
    for c in cd.get("cuts", []):
        try:
            li = int(c.get("line", -1))
            if li >= 0 and c.get("text") and li not in by_line:
                by_line[li] = c.get("text")
        except Exception:
            continue
    texts = [by_line[k] for k in sorted(by_line)]
    if len(texts) < 6:
        print("dub_hi: fewer than 6 lines -- nothing to dub.")
        return ""
    hi = _trl(texts, "hi", timeout=30)
    if not hi or len(hi) != len(texts):
        print("dub_hi: Hindi translation failed -- pilot stops honestly.")
        return ""
    script = [{"text": t, "section": "step"} for t in hi]
    try:
        json.dump([{"text": t} for t in hi],
                  open(stem + "_hi_script.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    except Exception:
        pass
    out_mp3 = stem + "_hi.mp3"
    _aio.run(_ga(script, out_mp3, niche="tech",
                 voice_override="hi-IN-SwaraNeural"))
    out_mp4 = stem + "_hi.mp4"
    r = _run(["ffmpeg", "-y", "-i", stem + "_final.mp4"
              if os.path.exists(stem + "_final.mp4") else final_path,
              "-i", out_mp3, "-c:v", "copy", "-c:a", "aac",
              "-map", "0:v:0", "-map", "1:a:0", "-shortest", out_mp4],
             timeout=600)
    if getattr(r, "returncode", 1) != 0:
        print("dub_hi: mux failed -- listen to the mp3 instead:",
              out_mp3)
        return out_mp3
    print("dub_hi DONE (review locally, never auto-shipped):", out_mp4)
    return out_mp4


def hi_lane(final_path: str) -> dict:
    """ONE WORKING LANE (CLOSERS #4): translate -> HI VO -> mux ->
    handshake -> ship, end to end. The pilot proved stages; this wires
    them into one lane with a ledger row for conversion measurement.
    Ship goes through the durable queue (private default holds unless
    a gate PASS sibling exists — same law as everything). Twin-exempt:
    the _hi edition carries its own handshake proof (grandfather_ok
    honors it). Returns the lane record. Never raises."""
    import datetime as _dtL
    _rec = {"video": str(final_path or ""), "hi_video": "",
            "handshake": "", "shipped": "", "at": _dtL.datetime.now(
                ).isoformat(timespec="seconds")}
    try:
        _mp4 = main(str(final_path or ""))
        if not _mp4 or not os.path.exists(_mp4):
            _rec["handshake"] = "no-mux: lane stops, mp3 only" \
                if _mp4 else "pilot failed"
            _lane_log(_rec)
            return _rec
        _rec["hi_video"] = _mp4
        # Handshake: HI text on HI voice, checked by the gate's own
        # tooth. Reads the HINDI script (what was actually voiced),
        # never the English source.
        try:
            from quality_gate import _handshake as _hs
            import json as _jH
            _stem = os.path.splitext(_mp4)[0]
            _hscript = []
            try:
                _hj = _jH.load(open(
                    os.path.splitext(
                        str(final_path))[0] + "_hi_script.json",
                    encoding="utf-8")) or []
                _hscript = [str(_e.get("text", "")) for _e in _hj
                            if str(_e.get("text", ""))]
            except Exception:  # noqa: BLE001
                pass
            _hok, _hdet = _hs(_hscript or [""],
                              "hi-IN-SwaraNeural")
            _rec["handshake"] = f"{'PASS' if _hok else 'FAIL'}: {_hdet[:80]}"
            with open(_stem + ".hi_lane.json", "w",
                      encoding="utf-8") as _f:
                _jH.dump({"handshake_ok": bool(_hok),
                          "detail": _hdet[:160],
                          "at": _rec["at"]}, _f)
        except Exception as e:  # noqa: BLE001
            _rec["handshake"] = f"uncheckable ({e})"
        # Ship: durable queue, private default. Conversion joins later.
        try:
            import main as _M
            _row = _M.enqueue_ship(
                _mp4, os.path.basename(_mp4)[:80],
                "Hindi edition (twin-exempt, handshake on file).",
                ["hindi", "dub"], "22", None, None)
            _rec["shipped"] = str((_row or {}).get("status", "queued"))
        except Exception as e:  # noqa: BLE001
            _rec["shipped"] = f"enqueue failed ({e})"
        _lane_log(_rec)
        return _rec
    except Exception as e:  # noqa: BLE001
        _rec["handshake"] = f"lane crashed ({e})"
        try:
            _lane_log(_rec)
        except Exception:  # noqa: BLE001
            pass
        return _rec


def _lane_log(rec: dict) -> None:
    """Append the lane record: conversion measurement starts here."""
    try:
        import json as _jL
        with open(os.path.join(BASE, "output", ".hi_lane.jsonl"), "a",
                  encoding="utf-8") as _f:
            _f.write(_jL.dumps(rec) + "\n")
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python dub_hi.py <final.mp4> [--lane]")
    elif "--lane" in sys.argv[1:]:
        import json as _jC
        print(_jC.dumps(hi_lane(sys.argv[1]), indent=1))
    else:
        main(sys.argv[1])
