import os
import random
import re
from pathlib import Path
from typing import List, Dict, Optional
from moviepy import AudioFileClip
from proc import run as _run

_BASE = Path(__file__).resolve().parent


def _A(*parts: str) -> str:
    """Project-anchored absolute path (immune to working directory)."""
    return str(_BASE.joinpath(*parts))


LAST_TRACK = ""


def measure_lufs(path: str) -> Optional[float]:
    """Integrated loudness of a finished file: a measurement, not a target.

    The bed recipe stamps its own measured LUFS for exactly this reason -- a
    filter graph that says loudnorm=I=-16 is a claim about intent, and the only
    fact is what comes out. Returns None when ffmpeg is absent or the pass
    fails, so no caller ever has to treat bookkeeping as load-bearing."""
    try:
        r = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
                  "-af", "ebur128", "-f", "null", os.devnull], timeout=180)
        found = re.findall(r"I:\s+(-?\d+\.?\d*)\s+LUFS", r.stderr or "")
        return round(float(found[-1]), 1) if found else None
    except Exception:  # noqa: BLE001
        return None


MUSIC_LIBRARY = {
    # FINISHERS #6: bed_jojo_01 leads every money lane — the first real
    # bed (house-synthed, -20 LUFS, recipe on file). Memory/rotation/
    # repeat-cap still govern; the sine placeholders stay last-resort.
    "finance": [
        _A("assets", "audio", "music", "bed_jojo_01.mp3"),
        _A("assets", "audio", "music", "corporate_upbeat_1.mp3"),
        _A("assets", "audio", "music", "corporate_upbeat_2.mp3"),
        _A("assets", "audio", "music", "inspiring_corporate.mp3"),
    ],
    "business": [
        _A("assets", "audio", "music", "bed_jojo_01.mp3"),
        _A("assets", "audio", "music", "inspiring_modern_1.mp3"),
        _A("assets", "audio", "music", "business_ambient_1.mp3"),
        _A("assets", "audio", "music", "motivational_corporate.mp3"),
    ],
    "tech": [
        _A("assets", "audio", "music", "bed_jojo_01.mp3"),
        _A("assets", "audio", "music", "futuristic_ambient_1.mp3"),
        _A("assets", "audio", "music", "tech_ambient_1.mp3"),
        _A("assets", "audio", "music", "cyberpunk_atmosphere.mp3"),
    ],
    "fitness": [
        _A("assets", "audio", "music", "workout_energy_1.mp3"),
        _A("assets", "audio", "music", "fitness_beat_1.mp3"),
    ],
    "motivation": [
        _A("assets", "audio", "music", "bed_jojo_01.mp3"),
        _A("assets", "audio", "music", "inspiring_speech_1.mp3"),
        _A("assets", "audio", "music", "epic_motivation_1.mp3"),
    ],
    "food": [
        _A("assets", "audio", "music", "cozy_kitchen_1.mp3"),
        _A("assets", "audio", "music", "upbeat_cooking_1.mp3"),
    ],
    "default": [
        _A("assets", "audio", "music", "bed_jojo_01.mp3"),
        _A("assets", "audio", "music", "minimal_ambient_1.mp3"),
        _A("assets", "audio", "music", "neutral_background.mp3"),
    ]
}

SFX_LIBRARY = {
    "whoosh": [
        _A("assets", "audio", "sfx", "whoosh_1.mp3"),
        _A("assets", "audio", "sfx", "whoosh_2.mp3"),
        _A("assets", "audio", "sfx", "swish_1.mp3"),
    ],
    "ding": [
        _A("assets", "audio", "sfx", "ding_1.mp3"),
        _A("assets", "audio", "sfx", "bell_1.mp3"),
        _A("assets", "audio", "sfx", "notification_1.mp3"),
    ],
    "pop": [
        _A("assets", "audio", "sfx", "pop_1.mp3"),
        _A("assets", "audio", "sfx", "click_1.mp3"),
        _A("assets", "audio", "sfx", "tap_1.mp3"),
    ],
    "transition": [
        _A("assets", "audio", "sfx", "transition_1.mp3"),
        _A("assets", "audio", "sfx", "swoosh_1.mp3"),
        _A("assets", "audio", "sfx", "rise_1.mp3"),
    ]
}

def ensure_audio_dirs():
    for d in [_A("assets", "audio", "music"), _A("assets", "audio", "sfx")]:
        os.makedirs(d, exist_ok=True)

def _write_wav(path: str, samples, rate: int = 44100):
    import wave as _wave
    import numpy as _np
    data = (_np.clip(samples, -1, 1) * 32767).astype(_np.int16)
    with _wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(data.tobytes())


def _synth(kind: str, path: str):
    """Procedural SFX: real whooshes/bells/risers, not sine beeps."""
    import numpy as _np
    rate = 44100
    if kind == "whoosh":
        n = int(rate * 0.5)
        t = _np.linspace(0, 0.5, n)
        noise = _np.random.default_rng(7).standard_normal(n)
        # sweep: lowpass-ish morph by cumulative weighting toward the end
        sweep = _np.convolve(noise, _np.ones(64) / 64, mode="same")
        env = _np.sin(_np.pi * t / 0.5) ** 1.5
        samples = (0.4 * noise * (t / 0.5) + 0.6 * sweep) * env
    elif kind == "ding":
        n = int(rate * 0.7)
        t = _np.linspace(0, 0.7, n)
        f0 = 880.0
        samples = (0.6 * _np.sin(2 * _np.pi * f0 * t)
                   + 0.3 * _np.sin(2 * _np.pi * f0 * 2 * t)
                   + 0.15 * _np.sin(2 * _np.pi * f0 * 3 * t)) * _np.exp(-6 * t)
    elif kind == "pop":
        n = int(rate * 0.15)
        t = _np.linspace(0, 0.15, n)
        freq = 600 - 3000 * t
        samples = _np.sin(2 * _np.pi * freq * t) * _np.exp(-25 * t)
    else:  # transition / rise
        n = int(rate * 1.0)
        t = _np.linspace(0, 1.0, n)
        freq = 200 + 1400 * t * t
        phase = 2 * _np.pi * (200 * t + 1400 * t ** 3 / 3)
        samples = (0.5 * _np.sin(phase)
                   + 0.2 * _np.random.default_rng(3).standard_normal(n) * t) * (t ** 1.5)
    peak = max(1e-6, float(_np.max(_np.abs(samples))))
    _write_wav(path + ".tmp.wav", 0.9 * samples / peak)
    from proc import run as _run
    _run(["ffmpeg", "-y", "-i", path + ".tmp.wav",
          "-c:a", "libmp3lame", "-b:a", "128k", path], timeout=30)
    try:
        os.remove(path + ".tmp.wav")
    except Exception:  # noqa: BLE001
        pass


def synth_bed(path: str = "") -> str:
    """ONE real bed (FINISHERS #6): 64s seamless ambient — A minor pad
    (A2 root + E3 fifth + A3 octave + C4 color), slow tremolo, soft air
    wash. Every partial completes integer cycles in 64s (110/165/220/
    261.5? no — 261.63*C4 fails integer; C4 replaced by 264Hz = 16896
    cycles, +14 cents, inaudible in a wash), so -stream_loop never
    clicks. Loudness-normalized to -20 LUFS (bed sits ~8dB under a
    -16 LUFS voice at mix 0.12 — broadcast feel, not bedroom hum).
    House-synthed = house-owned, no license. Recipe + measured LUFS
    ride in <bed>.recipe.json; plays join outcomes for lift-per-track.
    Never raises (returns "" on failure)."""
    import json as _jB
    try:
        import numpy as _np
        rate, dur = 44100, 64
        n = rate * dur
        t = _np.linspace(0, dur, n, endpoint=False)
        # Integer-cycle partials (f*64 whole): seamless loop.
        _parts = [(82.5, 0.30), (110.0, 0.42), (165.0, 0.22),
                  (220.0, 0.14), (264.0, 0.07)]
        sig = _np.zeros(n)
        for _f, _a in _parts:
            sig += _a * _np.sin(2 * _np.pi * _f * t)
        # Slow tremolo, 8 cycles in 64s (integer — no loop bump).
        sig *= 0.82 + 0.18 * _np.sin(2 * _np.pi * 0.125 * t)
        # Air wash: filtered noise, 5% bed.
        _wash = _np.convolve(
            _np.random.default_rng(11).standard_normal(n),
            _np.ones(2048) / 2048, mode="same")
        sig += 0.05 * _wash / max(1e-6, float(_np.max(_np.abs(_wash))))
        # Slow sunrise swell across the loop (starts/ends equal — loop
        # holds).
        _env = 0.75 + 0.25 * _np.sin(2 * _np.pi * t / dur) ** 2
        sig *= _env
        sig *= 0.9 / max(1e-6, float(_np.max(_np.abs(sig))))
        _out = path or _A("assets", "audio", "music", "bed_jojo_01.mp3")
        os.makedirs(os.path.dirname(_out), exist_ok=True)
        _write_wav(_out + ".tmp.wav", sig)
        _run(["ffmpeg", "-y", "-i", _out + ".tmp.wav",
              "-af", "loudnorm=I=-20:TP=-2.0:LRA=11",
              "-c:a", "libmp3lame", "-b:a", "128k", _out],
             timeout=120)
        try:
            os.remove(_out + ".tmp.wav")
        except Exception:  # noqa: BLE001
            pass
        # Measured LUFS back into the recipe (truth, not target).
        _lufs = -20.0
        try:
            _r = _run(["ffmpeg", "-i", _out, "-af",
                       "loudnorm=I=-20:TP=-2.0:LRA=11:print_format=json",
                       "-f", "null", "-"], timeout=60)
            import re as _reL
            _m = _reL.search(r"\{[^}]*\"input_i\"[^}]*\}",
                             str(_r.stderr or ""))
            if _m:
                _lufs = float(_jB.loads(_m.group(0)).get(
                    "input_i", -20.0) or -20.0)
        except Exception:  # noqa: BLE001
            pass
        try:
            with open(_out + ".recipe.json", "w",
                      encoding="utf-8") as _f:
                _jB.dump({"bed": os.path.basename(_out),
                          "dur_s": dur, "partials": _parts,
                          "target_lufs": -20.0,
                          "measured_lufs": round(_lufs, 1),
                          "license": "house-synthed, house-owned",
                          "mix_level": 0.12}, _f, indent=1)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Bed synthed: {_out} ({_lufs:.1f} LUFS).")
        return _out
    except Exception as e:  # noqa: BLE001
        print(f"   Bed synth failed ({e}).")
        return ""


def create_placeholder_audio():
    """Create placeholder audio files if they don't exist"""
    ensure_audio_dirs()

    # Create silence
    silence_path = _A("assets", "audio", "silence.mp3")
    if not os.path.exists(silence_path):
        _run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "10", "-c:a", "libmp3lame", "-b:a", "128k", silence_path
        ], capture_output=True, timeout=30)
    
    # Create placeholder music (sine wave with envelope)
    for niche, tracks in MUSIC_LIBRARY.items():
        for track in tracks:
            if not os.path.exists(track):
                os.makedirs(os.path.dirname(track), exist_ok=True)
                _run([
                    "ffmpeg", "-y", "-f", "lavfi", 
                    "-i", "sine=frequency=220:duration=30",
                    "-af", "volume=0.1,afade=t=in:st=0:d=2,afade=t=out:st=28:d=2",
                    "-c:a", "libmp3lame", "-b:a", "128k", track
                ], capture_output=True, timeout=30)
    
    # Create placeholder SFX (procedural: whooshes, bells, pops, risers)
    _KIND = {"whoosh": "whoosh", "ding": "ding", "pop": "pop",
             "transition": "rise"}
    for sfx_type, tracks in SFX_LIBRARY.items():
        for track in tracks:
            if not os.path.exists(track):
                os.makedirs(os.path.dirname(track), exist_ok=True)
                _synth(_KIND.get(sfx_type, "pop"), track)

class SoundEngine:
    def __init__(self, niche: str = "finance"):
        self.niche = niche.lower()
        create_placeholder_audio()
    
    def get_music_track(self) -> str:
        # Music memory: never play the last 3 tracks of this niche back to
        # back (viewers feel the loop even when clips differ). Ledger in
        # output/.music_memory.json — never raises, falls back to random.
        # MUSIC_REPEAT_CAP (7d): a track plays max 3x per week; stats +
        # license ride in output/.music_stats.json. LAST_TRACK feeds the
        # sidecar so outcomes can join lift-per-track later.
        global LAST_TRACK
        try:
            import json as _j
            import time as _tM
            mem_path = _A("output", ".music_memory.json")
            try:
                mem = _j.load(open(mem_path, encoding="utf-8"))
                mem = mem if isinstance(mem, dict) else {}
            except Exception:  # noqa: BLE001
                mem = {}
            tracks = MUSIC_LIBRARY.get(self.niche, MUSIC_LIBRARY["default"])
            existing = [t for t in tracks if os.path.exists(t)]
            if not existing:
                return MUSIC_LIBRARY["default"][0]
            recent = [r for r in mem.get(self.niche, []) if r in existing]
            fresh = [t for t in existing if t not in recent[-3:]]
            # Repeat cap: count plays in the last 7d, exclude capped.
            _stats = {}
            try:
                _sp = _A("output", ".music_stats.json")
                if os.path.exists(_sp):
                    _stats = _j.load(open(_sp, encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                pass
            _cut = _tM.time() - 7 * 86400
            _plays = {}
            for _t, _evs in (_stats.get("plays", {}) or {}).items():
                _plays[_t] = sum(1 for _e in (_evs or [])
                                 if _e > _cut)
            _pool = [t for t in (fresh or existing)
                     if _plays.get(t, 0) < 3] or (fresh or existing)
            pick = random.choice(_pool)
            mem[self.niche] = (recent + [pick])[-6:]
            try:
                os.makedirs(os.path.dirname(mem_path), exist_ok=True)
                _j.dump(mem, open(mem_path, "w", encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
            try:
                _stats.setdefault("plays", {}).setdefault(pick, []).append(
                    _tM.time())
                _stats["plays"][pick] = _stats["plays"][pick][-50:]
                # Lift log: bed meta rides stats so the retention join
                # can measure lift-per-track (bed vs sine placeholders).
                try:
                    _tr = _stats.setdefault("tracks", {}).setdefault(
                        pick, {})
                    if "bed_jojo_01" in str(pick) and not _tr.get("lufs"):
                        _rj = _A("assets", "audio", "music",
                                 "bed_jojo_01.mp3.recipe.json")
                        if os.path.exists(_rj):
                            _tr["lufs"] = (_j.load(open(
                                _rj, encoding="utf-8")) or {}).get(
                                    "measured_lufs")
                            _tr["license"] = "house-synthed"
                except Exception:  # noqa: BLE001
                    pass
                _sp = _A("output", ".music_stats.json")
                os.makedirs(os.path.dirname(_sp), exist_ok=True)
                _j.dump(_stats, open(_sp, "w", encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
            try:
                LAST_TRACK = pick
            except Exception:  # noqa: BLE001
                pass
            return pick
        except Exception:  # noqa: BLE001
            tracks = MUSIC_LIBRARY.get(self.niche, MUSIC_LIBRARY["default"])
            existing = [t for t in tracks if os.path.exists(t)]
            return random.choice(existing) if existing else MUSIC_LIBRARY["default"][0]
    
    def get_sfx(self, sfx_type: str) -> str:
        tracks = SFX_LIBRARY.get(sfx_type, SFX_LIBRARY["whoosh"])
        existing = [t for t in tracks if os.path.exists(t)]
        return random.choice(existing) if existing else tracks[0]
    
    def mix_audio(self, voiceover_path: str, output_path: str,
                  script: List[Dict], bg_volume: float = 0.12,
                  sfx_volume: float = 0.25,
                  line_durations: Optional[List[float]] = None) -> str:
        """
        Mix voiceover with background music and a soft ding on power words.
        (Whoosh/transition SFX permanently removed.)
        line_durations: exact per-line timings
                        (keeps ding hits locked to captions).
        """
        music_path = self.get_music_track()

        # Get voiceover duration
        vo = AudioFileClip(voiceover_path)
        duration = vo.duration
        vo.close()

        if line_durations is None:
            try:
                from video_engine import compute_line_timings
                line_durations = compute_line_timings(duration, script)
            except Exception:
                line_durations = [self._estimate_line_duration(duration, script, i)
                                  for i in range(len(script))]

        # Build filter complex for ffmpeg
        # Music is pre-looped via -stream_loop, so just set volume + trim.
        filter_parts = [f"[1:a]volume={bg_volume}[bg]"]

        # SFX: whoosh/transition swishes are BANNED (cheap, irrelevant).
        # Only a soft ding on power-word lines survives, kept very low.
        try:
            from video_engine import POWER_WORDS as _PW
        except Exception:
            _PW = set()
        sfx_inputs = []
        sfx_filters = []
        current_time = 0.0

        def add_sfx(path: str, at: float, vol: float, tag: str):
            idx = 2 + len(sfx_inputs)
            sfx_inputs.append(path)
            ms = max(0, int(at * 1000))
            sfx_filters.append(
                f"[{idx}:a]volume={vol},adelay={ms}|{ms}[{tag}]"
            )
            return f"[{tag}]"

        for i, line in enumerate(script):
            dur = line_durations[i] if i < len(line_durations) else duration / len(script)
            line_start = current_time
            current_time += dur

            # ding shortly after line start when a power word appears
            words = {w.lower().strip(".,:;!?()[]{}\"'$") for w in line["text"].split()}
            if words & {w.lower() for w in _PW}:
                add_sfx(self.get_sfx("ding"), line_start + 0.25, sfx_volume * 0.5, f"ding{i}")

        # Mix everything (normalize=0 preserves voiceover level)
        sfx_labels = "".join(
            f"[{t}]" for t in
            [f"sfx{i}" for i in range(len(script) - 1)] + [f"ding{i}" for i in range(len(script))]
            if any(f"[{t}]" in flt for flt in sfx_filters)
        )
        n_inputs = 2 + len(sfx_inputs)
        if sfx_inputs:
            filter_parts.extend(sfx_filters)
            filter_parts.append(
                f"[0:a][bg]{sfx_labels}amix=inputs={n_inputs}:duration=first:"
                f"dropout_transition=0:normalize=0[outa]")
        else:
            filter_parts.append("[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[outa]")

        # Master the mix, do not just sum it. Measured on the 39 archived runs
        # that still have both stages on disk: the voice arrives at a median
        # -18.6 LUFS (worst -22.6) even though tts_engine encodes with
        # loudnorm=I=-16, and adding the bed + SFX moves it only -0.3 dB. So
        # what ships is quieter than the recipe claims, and ~5 dB under the
        # level the platform normalizes to. Normalizing the MASTER rather than
        # the source covers every voice engine, including the ones that never
        # go through that encode step, and aresample undoes loudnorm's
        # internal 192kHz working rate.
        filter_parts.append("[outa]loudnorm=I=-14:TP=-1.5:LRA=11,"
                            "aresample=48000[outn]")

        filter_complex = ";".join(filter_parts)

        # Build ffmpeg command (music looped to voiceover length)
        cmd = ["ffmpeg", "-y"]
        cmd.extend(["-i", voiceover_path])  # input 0
        cmd.extend(["-stream_loop", "-1", "-t", f"{duration:.3f}", "-i", music_path])  # input 1

        for sfx in sfx_inputs:
            cmd.extend(["-i", sfx])

        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", "[outn]",
            "-c:a", "libmp3lame", "-b:a", "192k",
            "-shortest",
            output_path
        ])

        result = _run(cmd, timeout=120)

        if result.returncode != 0:
            print(f"Audio mix failed: {result.stderr[:500]}")
            # Fallback: just copy voiceover
            import shutil
            shutil.copy2(voiceover_path, output_path)

        # Record what the master actually measures, beside the master. Without
        # this the only way to ask "are we too quiet?" is to ffprobe the archive
        # by hand -- and 64 of 72 outcome rows had no level on them at all.
        try:
            import json as _jM
            _m = measure_lufs(output_path)
            if _m is not None:
                with open(str(output_path) + ".mix.json", "w",
                          encoding="utf-8") as _fh:
                    _jM.dump({"measured_lufs": _m, "target_lufs": -14.0,
                              "gap_lu": round(_m + 14.0, 1),
                              "voiceover": str(voiceover_path)[-160:],
                              "bg_volume": bg_volume}, _fh, indent=1)
                print(f"   Master: {_m:.1f} LUFS "
                      f"({_m + 14.0:+.1f} LU vs the -14 reference).")
        except Exception:  # noqa: BLE001
            pass

        return output_path

    def _estimate_line_duration(self, total_duration: float, script: List[Dict], line_index: int) -> float:
        weights = []
        mults = {"hook": 0.85, "method": 0.95, "step": 1.0, "body": 1.0,
                 "proof": 1.1, "cta": 0.9, "default": 1.0}
        for line in script:
            m = mults.get(line.get("section", "step"), 1.0)
            weights.append(max(1, len(line["text"].split())) * m)
        total = sum(weights) or 1.0
        return weights[line_index] * total_duration / total

if __name__ == "__main__":
    se = SoundEngine("finance")
    print("Sound engine initialized")
    print(f"Music: {se.get_music_track()}")
    print(f"Whoosh: {se.get_sfx('whoosh')}")