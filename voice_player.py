"""Hear a voice inside the app, without stealing his window.

The Preview button used to finish by handing the mp3 to the operating
system. On Windows that opens Groove Music (or whatever the .mp3 belongs
to) on top of the product, takes keyboard focus, and leaves the user
looking for the window he was working in. A normal user does not call
that a preview; he calls it a crash. This module plays the sample in
process: ffmpeg turns the mp3 into a small mono wav once, winsound plays
it, and JOJO keeps the screen.

No installs and no new packages: winsound is Windows itself, afplay is
macOS itself, ffmpeg already ships with the product for the render.
"""
import os
import subprocess
import sys
import threading
import time

_WIN = sys.platform.startswith("win")
_MAC = sys.platform == "darwin"

_LOCK = threading.Lock()
_PROC = None          # mac/linux child process
_ENDS = 0.0           # windows: when the current sample is expected to stop
_WAV = None           # last wav played, for stop() bookkeeping


def _wav_for(sample: str) -> str:
    """A 24 kHz mono wav beside the mp3, reused while the mp3 is unchanged.

    Keyed on size and mtime rather than a hash: the preview cache rewrites
    the file whenever a voice changes, and a stat is free on a 4-core laptop.
    """
    stamp = f"{int(os.path.getsize(sample))}-{int(os.path.getmtime(sample))}"
    stem = os.path.splitext(os.path.abspath(sample))[0]
    out = f"{stem}.{stamp}.wav"
    if os.path.exists(out) and os.path.getsize(out) > 44:
        return out
    try:
        import shutil
        ff = shutil.which("ffmpeg")
        if not ff:
            raise RuntimeError("ffmpeg is not on this machine")
        tmp = out + ".part"
        kwargs = {"timeout": 60, "capture_output": True}
        if _WIN:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        # -f wav is not decoration: the temp file ends in .part, so ffmpeg
        # cannot guess the container from the name and exits on EINVAL.
        run = subprocess.run(
            [ff, "-hide_banner", "-loglevel", "error", "-y", "-i", sample,
             "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", "-f", "wav",
             tmp], **kwargs)
        if run.returncode or not os.path.exists(tmp):
            raise RuntimeError("ffmpeg said: "
                               + (run.stderr or b"").decode("utf-8", "replace")[:120])
        os.replace(tmp, out)
        return out
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"could not get the sample ready to play: {e}")


def _seconds(wav_path: str) -> float:
    try:
        import wave
        with wave.open(wav_path, "rb") as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except Exception:  # noqa: BLE001
        return 6.0


def play(sample: str):
    """Start the sample in process. Returns (ok, plain-English reason)."""
    global _PROC, _ENDS, _WAV
    if not sample or not os.path.exists(sample):
        return False, "the sample was never created"
    if os.path.getsize(sample) < 200:
        return False, "the sample came out empty"
    try:
        if _WIN:
            import winsound
            wav = _wav_for(sample)
            _WAV = wav
            with _LOCK:
                winsound.PlaySound(wav, winsound.SND_FILENAME
                                   | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                _ENDS = time.monotonic() + _seconds(wav)
            return True, ""
        if _MAC:
            cmd = ["afplay", sample]
        else:
            # aplay only speaks wav, so Linux goes through ffmpeg's own
            # player, which decodes the mp3 and exits by itself.
            cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                   sample]
        with _LOCK:
            _PROC = subprocess.Popen(cmd, stderr=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL)
        return True, ""
    except FileNotFoundError:
        return False, ("this machine has no built-in player for the sample "
                       "(the preview file is saved anyway)")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:160]


def stop():
    """Silence the current sample. Safe to call when nothing is playing."""
    global _PROC, _ENDS
    try:
        if _WIN:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        with _LOCK:
            if _PROC is not None and _PROC.poll() is None:
                _PROC.terminate()
            _PROC = None
            _ENDS = 0.0
    except Exception:  # noqa: BLE001
        pass


def is_playing() -> bool:
    with _LOCK:
        if _WIN:
            return _ENDS > time.monotonic()
        return _PROC is not None and _PROC.poll() is None


def preview_file(base_dir: str) -> str:
    """Where a voice preview lives, so both interfaces agree on one file."""
    return os.path.join(base_dir, ".voice_preview.mp3")
