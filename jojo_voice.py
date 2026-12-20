"""JOJO-dedicated local voice engine (XTTS-v2 pilot).

What this is: JOJO's own voice stack — open model, JOJO reference voice,
zero keys, zero quotas, zero storms. What it is NOT: a replacement today.
Personal-use pilot (the XTTS MODEL license, coqui-public-model-license,
is non-commercial — sale videos and sale builds must use ElevenLabs /
Kokoro / Edge; this engine refuses commercial contexts honestly).

Requirements (else every function returns clean unavailability):
  Python < 3.12  (coqui TTS pins it; this box runs 3.14, so the engine
                  sleeps here and wakes on 3.11 machines)
  pip install TTS torch  (~2GB model auto-downloads once to assets/xtts)
  Reference wav: assets/voice_ref/jojo_ar_ref.wav (JOJO's Arabic seed,
                 generated once via ElevenLabs, ships with sync)

Never raises out of availability probes; synthesis raises plain-English.
"""
import hashlib
import os
import stat
import threading
from pathlib import Path

_BASE = Path(__file__).resolve().parent
MODEL_DIR = _BASE / "assets" / "xtts"
REF_AR = _BASE / "assets" / "voice_ref" / "jojo_ar_ref.wav"
MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
MODEL_IDENTITY_SCHEMA = "xtts-artifact-sha256-v1"

_XTTS = None
_UNAVAILABLE = ""

# The model checkpoint is ~2 GB. Hash it once, then use cheap stat signatures
# on every line. A loaded model is never silently paired with replacement
# files: if its artifacts change, model_identity() returns "" and the caller
# disables cache reads/writes instead of claiming an identity it cannot prove.
_ARTIFACT_LOCK = threading.RLock()
_ARTIFACT_OWNER = None
_ARTIFACT_PATHS = ()
_ARTIFACT_SIGNATURE = None
_ARTIFACT_DIGEST = ""
_ARTIFACT_LOADED_SIGNATURE = None
_ARTIFACT_DISABLED = False


def _model_artifact_paths():
    """Actual XTTS files used by Coqui's loader, without loading weights.

    Current Coqui stores the manager on TTS and downloads named models under
    ``manager.output_prefix / MODEL_NAME.replace('/', '--')``. Explicit-path
    synthesizers are supported too. vocab.json is required: XTTS loads its
    tokenizer from it, so a checkpoint-only fingerprint would be incomplete.
    """
    model = _XTTS
    synth = getattr(model, "synthesizer", None)
    checkpoint = str(getattr(synth, "tts_checkpoint", "") or "")
    config = str(getattr(synth, "tts_config_path", "") or "")
    if checkpoint and config and os.path.isfile(checkpoint) and os.path.isfile(config):
        parent = Path(checkpoint).resolve().parent
        paths = [Path(checkpoint).resolve(), Path(config).resolve(),
                 (parent / "vocab.json").resolve()]
        speakers = (parent / "speakers_xtts.pth").resolve()
        if speakers.is_file():
            paths.append(speakers)
        return tuple(str(p) for p in paths)

    root = None
    tts_model = getattr(model, "tts_model", None)
    model_dir = str(getattr(tts_model, "models_dir", "") or "")
    if model_dir and os.path.isdir(model_dir):
        root = Path(model_dir)
    if root is None:
        manager = getattr(model, "manager", None)
        prefix = str(getattr(manager, "output_prefix", "") or "")
        if prefix:
            root = Path(prefix) / MODEL_NAME.replace("/", "--")
    if root is None:
        try:
            from TTS.utils.generic_utils import get_user_data_dir
            root = Path(get_user_data_dir("tts")) / MODEL_NAME.replace("/", "--")
        except Exception:  # noqa: BLE001
            return ()
    paths = [root / "model.pth", root / "config.json", root / "vocab.json"]
    speakers = root / "speakers_xtts.pth"
    if speakers.is_file():
        paths.append(speakers)
    return tuple(str(p.resolve()) for p in paths)


def _artifact_snapshot():
    """(paths, stat signature); an absent/unreadable artifact is unproven."""
    try:
        paths = _model_artifact_paths()
        if not paths:
            return (), None
        signature = []
        for path in paths:
            info = os.stat(path)
            if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
                return paths, None
            signature.append((path, info.st_size, info.st_mtime_ns,
                              info.st_ctime_ns, info.st_ino, info.st_dev))
        return paths, tuple(signature)
    except Exception:  # noqa: BLE001
        return (), None


def _hash_artifact_files(paths):
    digest = hashlib.sha256()
    for path in paths:
        digest.update(os.path.basename(path).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.encode("utf-8"))
        digest.update(b"\0")
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def _verified_artifact_digest(paths, signature):
    """Hash once and refuse a file set that changed while it was read."""
    digest = _hash_artifact_files(paths)
    after_paths, after_signature = _artifact_snapshot()
    if after_paths != paths or after_signature != signature:
        return ""
    return digest


def _bind_loaded_artifacts(before=None):
    """Bind a loaded model to the files that were stable across its load."""
    global _ARTIFACT_OWNER, _ARTIFACT_PATHS, _ARTIFACT_SIGNATURE
    global _ARTIFACT_DIGEST, _ARTIFACT_LOADED_SIGNATURE, _ARTIFACT_DISABLED
    with _ARTIFACT_LOCK:
        _ARTIFACT_OWNER = _XTTS
        paths, signature = _artifact_snapshot()
        before_paths, before_signature = before or ((), None)
        if not signature or (before_paths and before_signature is not None
                             and (before_paths, before_signature) !=
                             (paths, signature)):
            _ARTIFACT_LOADED_SIGNATURE = None
            _ARTIFACT_DISABLED = True
            _ARTIFACT_DIGEST = ""
            return
        digest = (_ARTIFACT_DIGEST
                  if (_ARTIFACT_PATHS == paths
                      and _ARTIFACT_SIGNATURE == signature) else "")
        if not digest:
            digest = _verified_artifact_digest(paths, signature)
        if not digest:
            _ARTIFACT_LOADED_SIGNATURE = None
            _ARTIFACT_DISABLED = True
            _ARTIFACT_DIGEST = ""
            return
        _ARTIFACT_PATHS = paths
        _ARTIFACT_SIGNATURE = signature
        _ARTIFACT_DIGEST = digest
        _ARTIFACT_LOADED_SIGNATURE = signature
        _ARTIFACT_DISABLED = False


def model_identity():
    """Exact loaded-artifact identity, or "" when reuse cannot be proven.

    Before the first load this fingerprints the files the named Coqui loader
    will use. The loader binds that fingerprint only if the stat signature is
    unchanged across model construction. After a load, any artifact change
    fails closed because the in-memory weights still belong to the old files.
    """
    global _ARTIFACT_OWNER, _ARTIFACT_PATHS, _ARTIFACT_SIGNATURE
    global _ARTIFACT_DIGEST
    if _XTTS is not None and _ARTIFACT_OWNER is not _XTTS:
        _bind_loaded_artifacts()
    with _ARTIFACT_LOCK:
        if _ARTIFACT_DISABLED:
            return ""
        paths, signature = _artifact_snapshot()
        if not signature:
            return ""
        if _XTTS is not None and _ARTIFACT_LOADED_SIGNATURE != signature:
            return ""
        if (_ARTIFACT_PATHS == paths and _ARTIFACT_SIGNATURE == signature
                and _ARTIFACT_DIGEST):
            return f"{MODEL_IDENTITY_SCHEMA}|sha256={_ARTIFACT_DIGEST}"
        digest = _verified_artifact_digest(paths, signature)
        if not digest:
            return ""
        _ARTIFACT_PATHS = paths
        _ARTIFACT_SIGNATURE = signature
        _ARTIFACT_DIGEST = digest
        return f"{MODEL_IDENTITY_SCHEMA}|sha256={digest}"


def available() -> bool:
    """True when XTTS can synthesize on THIS machine right now.
    Sale builds (JOJO_SALE_BUILD=1) strip XTTS entirely — the model
    license is non-commercial, so sale contexts never see it."""
    global _UNAVAILABLE
    try:
        if (os.getenv("JOJO_SALE_BUILD", "") or "").strip() in (
                "1", "true", "yes", "on"):
            _UNAVAILABLE = "stripped from sale builds (model license)"
            return False
        import sys as _sys
        if _sys.version_info >= (3, 12):
            _UNAVAILABLE = "needs Python < 3.12 (this box: 3.14)"
            return False
        import torch  # noqa: F401
        import TTS  # noqa: F401
        if not REF_AR.exists() or REF_AR.stat().st_size < 10000:
            _UNAVAILABLE = "missing reference voice assets/voice_ref/jojo_ar_ref.wav"
            return False
        return True
    except Exception as e:  # noqa: BLE001
        _UNAVAILABLE = str(e)[:100]
        return False


def why_not() -> str:
    """Plain-English reason the engine sleeps here. Never raises."""
    try:
        available()
        return _UNAVAILABLE or "ready"
    except Exception:  # noqa: BLE001
        return "unknown"


def _model():
    """Loaded-once XTTS (GPU when present, CPU otherwise). Never raises
    anything but plain-English RuntimeError."""
    global _XTTS
    if _XTTS is not None:
        return _XTTS
    try:
        import torch as _torch
        from TTS.api import TTS as _TTS
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"XTTS packages missing ({e}). "
                           f"Run: pip install TTS torch (Python < 3.12).")
    try:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        _before = _artifact_snapshot()
        _XTTS = _TTS(model_name=MODEL_NAME,
                     progress_bar=False,
                     gpu=_torch.cuda.is_available())
        try:
            _bind_loaded_artifacts(_before)
        except Exception:  # noqa: BLE001
            # Synthesis may continue; an unproven model identity only disables
            # audio-cache reuse in tts_engine.
            pass
        return _XTTS
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"XTTS model failed to load ({e}). "
                           f"Needs ~2GB download once + 8GB RAM.")


def synth_xtts_line(text: str, path: str, lang: str = "ar") -> None:
    """One line through JOJO's local voice. Raises plain-English."""
    model = _model()
    try:
        model.tts_to_file(text=text, file_path=path,
                          speaker_wav=str(REF_AR), language=lang)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"XTTS synth failed ({e}).")
    try:
        if (not os.path.exists(path)) or os.path.getsize(path) < 1000:
            raise RuntimeError("XTTS wrote an empty file.")
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"XTTS output unreadable ({e}).")


if __name__ == "__main__":
    print("XTTS available:", available(), "-", why_not())
