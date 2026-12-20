import array
from bisect import bisect_left
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import tempfile

import clip_engine as engine


ANALYSIS_VERSION = "1"
CACHE_VERSION = 1
SCENE_THRESHOLD = 0.22
MAX_SCENE_CUTS = 1000
AUDIO_WINDOW_SECONDS = 0.5
AUDIO_SAMPLE_RATE = 8000
MAX_AUDIO_WINDOWS = 14400
MAX_AUDIO_PEAKS = 1000
MIN_PEAK_SEPARATION = 1.5
MAX_SPEECH_INTERVALS = 50000
MAX_VISUAL_FRAMES = 120
MIN_VISUAL_INTERVAL = 2.0
VISUAL_BATCH_SIZE = 8
MODEL_ID = "openai/clip-vit-base-patch32"
VLM_MODEL_ID = "HuggingFaceTB/SmolVLM-500M-Instruct"
# 4 as of 2026-12-15, when the frame-sampling law changed: v3 verdicts were
# decided on up to 30 grid frames anchored to scores["basketball_action"], and
# clip_pipeline.py:622 reuses a stored verdict whenever this number matches, so
# leaving it at 3 would let a verdict from a different measurement stand in for
# the one the current sampler would have made. Verdicts are cheap to redo (this
# sampler asks at most 12 questions, not 60); a stale credit is not.
VLM_VERIFICATION_VERSION = 4
VLM_FRAME_COUNT = 3
# Frames one candidate may cost the verifier. Every frame is TWO SmolVLM asks on
# a 500M model on the owner's own box, so this is a time budget, not a quality
# dial: a candidate is sampled every 2s up to this many frames. The cap used to be
# 30, which turns a 60-second candidate into 60 sequential asks and is the shape of
# a hang, not a check.
VLM_FRAME_BUDGET = 6
VISUAL_LABELS = (
    ("person_talking_to_camera", "a person talking to camera", "شخص يتحدث إلى الكاميرا"),
    ("basketball_action", "basketball dunk or sports action", "تسديد كرة السلة أو حركة رياضية"),
    ("crowd_celebration", "a crowd celebrating", "جمهور يحتفل"),
    ("presentation_graphic", "a presentation slide or graphic", "شريحة عرض أو رسم بياني"),
    ("scenic_other", "a scenic view or something else", "منظر طبيعي أو شيء آخر"),
)

for _flag in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE",
              "HF_HUB_DISABLE_TELEMETRY", "DO_NOT_TRACK"):
    os.environ[_flag] = "1"


def _status(ctx, message, progress=None):
    ctx.status(message, progress)


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _decode(output):
    return output.decode("utf-8", "replace") if isinstance(output, bytes) else str(output or "")


def _project_values(project):
    if not isinstance(project, dict):
        raise engine.ClipError("Project must be an object")
    source_id = project.get("id")
    if not isinstance(source_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", source_id):
        raise engine.ClipError("Project id must be a safe cache filename")
    if source_id in {".", ".."}:
        raise engine.ClipError("Project id must be a safe cache filename")
    if not isinstance(project.get("source"), str) or not project["source"].strip():
        raise engine.ClipError("Project source must be a local file path")
    duration = engine.finite(project.get("duration"), "Project duration", 0.001, 7200)
    if type(project.get("has_audio")) is not bool:
        raise engine.ClipError("Project has_audio must be boolean")
    if not isinstance(project.get("transcript"), dict):
        raise engine.ClipError("Project transcript must be an object")
    return source_id, duration, project["has_audio"], project["transcript"]


def _source_path(value):
    try:
        path = Path(value).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise engine.ClipError(f"Source must be an accessible local file: {exc}") from exc
    if not path.is_file():
        raise engine.ClipError("Source must be an accessible local file")
    return path


def _source_identity(path):
    stat = path.stat()
    return {"path": str(path), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def _check_identity(path, identity, ctx):
    ctx.check()
    if _source_identity(path) != identity:
        raise engine.ClipError("Source changed during analysis; retry with a stable local file")


def _source_sha256(path, identity, ctx):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            ctx.check()
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    _check_identity(path, identity, ctx)
    return digest.hexdigest()


def _transcript_sha256(transcript):
    encoded = json.dumps(transcript, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _cache_path(source_id):
    return engine.state_root() / "analysis" / f"{source_id}-v1.json"


def _read_cache(path, expected):
    try:
        with path.open(encoding="utf-8") as stream:
            cached = json.load(stream)
    except (OSError, ValueError):
        return None
    if not isinstance(cached, dict) or cached.get("v") != CACHE_VERSION:
        return None
    if any(cached.get(key) != value for key, value in expected.items()):
        return None
    if not isinstance(cached.get("provenance"), dict):
        return None
    if not isinstance(cached.get("measurements"), dict):
        return None
    if not isinstance(cached.get("scene_cuts"), list):
        return None
    if not isinstance(cached.get("audio_envelope"), list):
        return None
    if not isinstance(cached.get("audio_peaks"), list):
        return None
    if not isinstance(cached.get("visual_samples"), list):
        return None
    return cached


def _parse_scene_output(output, threshold=SCENE_THRESHOLD, limit=MAX_SCENE_CUTS):
    cuts = []
    timestamp = None
    for line in _decode(output).splitlines():
        match = re.match(r"^frame:\d+\s+pts:\S+\s+pts_time:(\S+)", line.strip())
        if match:
            try:
                timestamp = float(match.group(1))
            except ValueError:
                timestamp = None
            continue
        if not line.startswith("lavfi.scene_score=") or timestamp is None:
            continue
        try:
            score = float(line.split("=", 1)[1])
        except ValueError:
            continue
        if math.isfinite(score) and score >= threshold:
            timestamp = max(0.0, timestamp)
            if not cuts or abs(cuts[-1]["timestamp"] - timestamp) > 0.000001:
                cuts.append({"timestamp": round(timestamp, 6), "score": round(score, 6)})
                if len(cuts) >= limit:
                    break
    return cuts


def _detect_scene_cuts(source, duration, identity, ctx):
    _check_identity(source, identity, ctx)
    _status(ctx, "Detecting scene cuts with FFmpeg", 5)
    command = engine.ffmpeg_command() + [
        "-v", "info", "-i", str(source), "-map", "0:v:0", "-an",
        "-vf", f"select='gt(scene,{SCENE_THRESHOLD})',metadata=mode=print:file=-",
        "-fps_mode", "passthrough", "-f", "null", "-",
    ]
    output = engine.run_process(command, ctx, timeout=min(3600, max(60, duration * 4)))
    ctx.check()
    cuts = _parse_scene_output(output)
    _status(ctx, f"Measured {len(cuts)} scene cuts", 25)
    return cuts


def _speech_intervals(transcript, duration):
    words = transcript.get("words")
    if isinstance(words, list):
        groups = [words]
    else:
        groups = []
        segments = transcript.get("segments", [])
        if isinstance(segments, list):
            groups = [segment.get("words", []) for segment in segments if isinstance(segment, dict)]
    intervals = []
    truncated = False
    for group in groups:
        if not isinstance(group, list):
            continue
        for word in group:
            if not isinstance(word, dict):
                continue
            try:
                start = float(word["start"])
                end = float(word["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(start) or not math.isfinite(end):
                continue
            start, end = max(0.0, start), min(duration, end)
            if end <= start:
                continue
            if len(intervals) >= MAX_SPEECH_INTERVALS:
                truncated = True
                break
            intervals.append((start, end))
        if truncated:
            break
    intervals.sort()
    merged = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged, truncated


def _rms_dbfs(samples):
    if not samples:
        return -120.0
    mean_square = math.fsum(sample * sample for sample in samples) / len(samples)
    if not math.isfinite(mean_square) or mean_square <= 0:
        return -120.0
    return max(-120.0, min(0.0, 20.0 * math.log10(math.sqrt(mean_square))))


def _audio_envelope(audio_path, duration, ctx):
    sample_count = AUDIO_SAMPLE_RATE * AUDIO_WINDOW_SECONDS
    bytes_per_window = int(sample_count * 4)
    decoded_samples = audio_path.stat().st_size // 4
    if decoded_samples <= 0:
        raise engine.ClipError("FFmpeg decoded no audio samples")
    windows = min(MAX_AUDIO_WINDOWS, math.ceil(duration / AUDIO_WINDOW_SECONDS),
                  math.ceil(decoded_samples / sample_count))
    envelope = []
    with audio_path.open("rb") as stream:
        for index in range(windows):
            ctx.check()
            raw = stream.read(bytes_per_window)
            if not raw:
                break
            usable = len(raw) - len(raw) % 4
            samples = array.array("f")
            samples.frombytes(raw[:usable])
            if sys.byteorder != "little":
                samples.byteswap()
            if any(not math.isfinite(value) for value in samples):
                raise engine.ClipError("FFmpeg returned non-finite audio samples")
            start = index * AUDIO_WINDOW_SECONDS
            end = min(duration, decoded_samples / AUDIO_SAMPLE_RATE, start + AUDIO_WINDOW_SECONDS)
            if end <= start:
                break
            envelope.append({"start": round(start, 6), "end": round(end, 6),
                             "rms_dbfs": round(_rms_dbfs(samples), 3)})
            if index and index % 1000 == 0:
                _status(ctx, "Measuring audio energy", min(55, 30 + 25 * index / windows))
    if not envelope:
        raise engine.ClipError("FFmpeg decoded no complete audio window")
    return envelope, decoded_samples / AUDIO_SAMPLE_RATE, decoded_samples > duration * AUDIO_SAMPLE_RATE


def _overlaps_speech(start, end, intervals, starts):
    index = bisect_left(starts, end) - 1
    return index >= 0 and intervals[index][0] < end and intervals[index][1] > start


def _select_audio_peaks(envelope, intervals):
    if not envelope:
        return []
    energies = [item["rms_dbfs"] for item in envelope]
    baseline = statistics.median(energies)
    threshold = max(-40.0, baseline + 6.0)
    candidates = []
    for index, item in enumerate(envelope):
        energy = item["rms_dbfs"]
        if energy < threshold:
            continue
        left = energies[index - 1] if index else -120.0
        right = energies[index + 1] if index + 1 < len(envelope) else -120.0
        if energy >= left and energy >= right and (energy > left or energy > right):
            candidates.append(index)
    starts = [interval[0] for interval in intervals]
    selected = []
    for index in sorted(candidates, key=lambda value: (-energies[value], envelope[value]["start"])):
        item = envelope[index]
        if any(abs(item["start"] - other["timestamp"]) < MIN_PEAK_SEPARATION for other in selected):
            continue
        overlap = _overlaps_speech(item["start"], item["end"], intervals, starts)
        if intervals:
            basis = "transcript_word_timestamp_overlap" if overlap else "no_transcript_word_timestamp_overlap"
        else:
            basis = "no_transcript_word_timestamps_available"
        selected.append({
            "timestamp": item["start"], "start": item["start"], "end": item["end"],
            "rms_dbfs": item["rms_dbfs"], "label": "audio_energy_peak" if overlap else "non_speech_energy_peak",
            "speech_overlap": overlap, "speech_overlap_basis": basis,
            "threshold_dbfs": round(threshold, 3),
        })
        if len(selected) >= MAX_AUDIO_PEAKS:
            break
    return sorted(selected, key=lambda item: item["timestamp"])


def _measure_audio(source, duration, transcript, identity, ctx):
    if not duration:
        return None
    _check_identity(source, identity, ctx)
    _status(ctx, "Measuring temporal audio energy", 30)
    work = engine.state_root() / "work"
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clip-signals-audio-", dir=work) as temporary:
        audio_path = Path(temporary) / "audio.f32le"
        command = engine.ffmpeg_command() + [
            "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(AUDIO_SAMPLE_RATE),
            "-f", "f32le", "-codec:a", "pcm_f32le", str(audio_path),
        ]
        engine.run_process(command, ctx, timeout=min(3600, max(60, duration * 4)))
        ctx.check()
        envelope, decoded_duration, truncated = _audio_envelope(audio_path, duration, ctx)
    intervals, speech_truncated = _speech_intervals(transcript, duration)
    peaks = _select_audio_peaks(envelope, intervals)
    _status(ctx, f"Measured {len(envelope)} audio windows and {len(peaks)} energy peaks", 60)
    return {
        "status": "ok", "window_seconds": AUDIO_WINDOW_SECONDS, "sample_rate": AUDIO_SAMPLE_RATE,
        "decoded_duration": round(decoded_duration, 6), "envelope_truncated": truncated,
        "speech_intervals_truncated": speech_truncated, "envelope": envelope, "peaks": peaks,
        "peak_separation_seconds": MIN_PEAK_SEPARATION,
    }


def _visual_timestamps(duration):
    count = min(MAX_VISUAL_FRAMES, max(1, int(duration // MIN_VISUAL_INTERVAL)))
    return [round((index + 0.5) * duration / count, 6) for index in range(count)]


def _cache_roots():
    candidates = []
    for name in ("HUGGINGFACE_HUB_CACHE", "HF_HUB_CACHE", "TRANSFORMERS_CACHE"):
        value = os.environ.get(name)
        if value:
            candidates.append(Path(value).expanduser())
    hf_home = Path(os.environ.get("HF_HOME") or (Path.home() / ".cache" / "huggingface"))
    candidates.append(hf_home / "hub")
    xdg = os.environ.get("XDG_CACHE_HOME")
    candidates.append((Path(xdg).expanduser() if xdg else Path.home() / ".cache") / "huggingface" / "hub")
    unique = []
    seen = set()
    for candidate in candidates:
        key = str(candidate.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _valid_snapshot(snapshot):
    if not snapshot.is_dir() or not (snapshot / "config.json").is_file():
        return False
    weights = (snapshot / "model.safetensors").is_file() or (snapshot / "pytorch_model.bin").is_file()
    tokenizer = (snapshot / "tokenizer.json").is_file() or (
        (snapshot / "vocab.json").is_file() and (snapshot / "merges.txt").is_file())
    return weights and tokenizer and (snapshot / "preprocessor_config.json").is_file()


def _find_snapshot(model_id):
    for root in _cache_roots():
        model = root / f"models--{model_id.replace('/', '--')}" / "snapshots"
        try:
            ref = model.parent / "refs" / "main"
            if ref.is_file():
                revision = ref.read_text(encoding="utf-8").strip()
                snapshot = model / revision
                if revision and _valid_snapshot(snapshot):
                    return snapshot.resolve()
            snapshots = [path for path in model.iterdir() if _valid_snapshot(path)]
            if snapshots:
                snapshots.sort(key=lambda path: (path / "config.json").stat().st_mtime_ns, reverse=True)
                return snapshots[0].resolve()
        except OSError:
            continue
    return None


def _find_clip_snapshot():
    return _find_snapshot(MODEL_ID)


def _find_vlm_snapshot():
    return _find_snapshot(VLM_MODEL_ID)


def _load_visual_model(snapshot):
    import torch
    from PIL import Image  # noqa: F401
    from transformers import CLIPModel, CLIPProcessor

    device = "cuda" if torch.cuda.is_available() else "cpu"
    options = {"local_files_only": True, "trust_remote_code": False}
    processor = CLIPProcessor.from_pretrained(str(snapshot), **options)
    model = CLIPModel.from_pretrained(str(snapshot), **options)
    model.eval()
    model.to(device)
    if device == "cpu":
        torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    return model, processor, device


def _extract_visual_frames(source, timestamps, identity, ctx, folder):
    _check_identity(source, identity, ctx)
    paths = []
    for index, timestamp in enumerate(timestamps):
        ctx.check()
        _check_identity(source, identity, ctx)
        path = Path(folder) / f"frame-{index:04d}.jpg"
        command = engine.ffmpeg_command() + [
            "-ss", str(timestamp), "-i", str(source), "-map", "0:v:0", "-an",
            "-vf", "scale=w=336:h=336:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-frames:v", "1", "-q:v", "3", "-update", "1", str(path),
        ]
        engine.run_process(command, ctx, timeout=60)
        if not path.is_file() or path.stat().st_size <= 0:
            raise engine.ClipError(f"FFmpeg did not produce sampled frame at {timestamp:.3f}s")
        paths.append(path)
        if index and index % 20 == 0:
            _status(ctx, "Sampling local video frames", min(85, 65 + 20 * index / len(timestamps)))
    return paths


def _move_inputs(inputs, device):
    return {key: value.to(device) if hasattr(value, "to") else value for key, value in inputs.items()}


def _feature_tensor(value):
    pooled = getattr(value, "pooler_output", None)
    if pooled is not None:
        return pooled
    if isinstance(value, tuple) and len(value) == 1:
        return value[0]
    return value


def _score_visual_frames(model, processor, device, paths, timestamps, ctx):
    import torch
    from PIL import Image

    prompts = [f"a neutral photo of {english} / صورة محايدة تمثل {arabic}"
               for _, english, arabic in VISUAL_LABELS]
    samples = []
    with torch.inference_mode():
        text_inputs = processor(text=prompts, padding=True, return_tensors="pt")
        text_features = _feature_tensor(model.get_text_features(**_move_inputs(text_inputs, device)))
        text_features = torch.nn.functional.normalize(text_features.float(), dim=-1)
        for offset in range(0, len(paths), VISUAL_BATCH_SIZE):
            ctx.check()
            batch_paths = paths[offset:offset + VISUAL_BATCH_SIZE]
            images = []
            try:
                for path in batch_paths:
                    with Image.open(path) as image:
                        images.append(image.convert("RGB"))
                inputs = processor(images=images, return_tensors="pt")
                features = _feature_tensor(model.get_image_features(**_move_inputs(inputs, device)))
                features = torch.nn.functional.normalize(features.float(), dim=-1)
                scores = (features @ text_features.T).detach().float().cpu().tolist()
            finally:
                for image in images:
                    image.close()
            if len(scores) != len(batch_paths):
                raise engine.ClipError("CLIP returned an unexpected number of frame scores")
            for timestamp, row in zip(timestamps[offset:offset + len(batch_paths)], scores):
                if len(row) != len(VISUAL_LABELS) or any(not math.isfinite(value) for value in row):
                    raise engine.ClipError("CLIP returned invalid similarity scores")
                full_scores = {label[0]: round(float(value), 6)
                               for label, value in zip(VISUAL_LABELS, row)}
                top_label = max(full_scores, key=full_scores.get)
                samples.append({"timestamp": timestamp, "top_label": top_label,
                                "top_score": full_scores[top_label], "scores": full_scores,
                                "provenance": "visual_similarity_inferred"})
    return samples


def _measure_visual(source, duration, identity, ctx):
    result = {"status": "unavailable", "reason": "", "provenance": "visual_similarity_inferred",
              "model_id": MODEL_ID, "snapshot_path": None, "device": None, "batch_size": VISUAL_BATCH_SIZE,
              "samples": []}
    try:
        ctx.check()
        snapshot = _find_clip_snapshot()
        if snapshot is None:
            result["reason"] = ("No complete cached openai/clip-vit-base-patch32 snapshot was found. "
                                "Provision it locally in a Hugging Face snapshots directory; downloads are disabled.")
            return result
        result["snapshot_path"] = str(snapshot)
        _status(ctx, "Loading cached offline CLIP model", 65)
        model, processor, device = _load_visual_model(snapshot)
        result["device"] = device
        timestamps = _visual_timestamps(duration)
        ctx.check()
        work = engine.state_root() / "work"
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="clip-signals-frames-", dir=work) as temporary:
            paths = _extract_visual_frames(source, timestamps, identity, ctx, temporary)
            samples = _score_visual_frames(model, processor, device, paths, timestamps, ctx)
        if not samples:
            raise engine.ClipError("No visual frames were scored")
        result["status"] = "ok"
        result["samples"] = samples
        _status(ctx, f"Inferred visual similarity for {len(samples)} sampled frames", 95)
        return result
    except engine.Cancelled:
        raise
    except Exception as exc:
        result["status"] = "unavailable"
        result["samples"] = []
        result["reason"] = f"Optional CLIP visual measurement is unavailable: {exc}"
        _status(ctx, "Optional visual similarity unavailable; continuing with measured signals", 95)
        return result


def _load_vlm(snapshot):
    import gc
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    options = {"local_files_only": True, "trust_remote_code": False}
    processor = AutoProcessor.from_pretrained(str(snapshot), **options)
    if torch.cuda.is_available():
        try:
            model = AutoModelForImageTextToText.from_pretrained(
                str(snapshot), torch_dtype=torch.float16, attn_implementation="eager", **options)
            model.eval()
            model.to("cuda")
            return model, processor, "cuda"
        except Exception:
            model = None
            gc.collect()
            torch.cuda.empty_cache()
    model = AutoModelForImageTextToText.from_pretrained(
        str(snapshot), torch_dtype=torch.float32, attn_implementation="eager", **options)
    model.eval()
    torch.set_num_threads(max(1, min(8, os.cpu_count() or 1)))
    return model, processor, "cpu"


def _parse_yes_no(text):
    match = re.match(r"^\s*(yes|no)\b", str(text or ""), re.IGNORECASE)
    return match.group(1).lower() if match else "unclear"


def _vlm_answer(model, processor, device, images, question, ctx):
    import torch

    ctx.check()
    content = [{"type": "image"} for _ in images]
    content.append({"type": "text", "text": question})
    messages = [{"role": "user", "content": content}]
    prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
    inputs = processor(text=prompt, images=images, return_tensors="pt")
    inputs = _move_inputs(inputs, device)
    with torch.inference_mode():
        generated = model.generate(**inputs, max_new_tokens=4, do_sample=False)
    ctx.check()
    decoded = processor.batch_decode(
        generated[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]
    return {"answer": _parse_yes_no(decoded), "raw": decoded.strip()[:80]}


def _verification_timestamps(candidate, signals):
    try:
        start = float(candidate["start"])
        end = float(candidate["end"])
    except (KeyError, TypeError, ValueError) as exc:
        raise engine.ClipError("Visual verification candidate has invalid boundaries") from exc
    if not math.isfinite(start) or not math.isfinite(end) or end <= start:
        raise engine.ClipError("Visual verification candidate has invalid boundaries")
    span = end - start
    count = max(VLM_FRAME_COUNT, min(VLM_FRAME_BUDGET, math.ceil(span / 2)))
    picks = [start + span * (index + 0.5) / count for index in range(count)]
    # The scan already paid for per-moment CLIP scores; spend them here instead of
    # guessing. The anchor is the strongest score inside the window, read across
    # whatever key the subject used -- the first version asked for
    # scores["basketball_action"], so every non-basketball subject silently lost
    # its anchor and the sample set was pure arithmetic.
    best, best_score = None, None
    for sample in (signals or {}).get("visual_samples", []) if isinstance(signals, dict) else []:
        if not isinstance(sample, dict):
            continue
        scores = sample.get("scores")
        stamp = sample.get("timestamp")
        if not isinstance(scores, dict) or not isinstance(stamp, (int, float)):
            continue
        if not math.isfinite(float(stamp)) or not (start + 0.25 <= float(stamp) <= end - 0.25):
            # A frame at the exact boundary is the frame ffmpeg most often fails
            # to decode, and a sample outside the candidate is not this candidate.
            continue
        vals = [float(v) for v in scores.values()
                if isinstance(v, (int, float)) and math.isfinite(float(v))]
        if not vals:
            continue
        score = max(vals)
        if best_score is None or score > best_score:
            best, best_score = float(stamp), score
    if best is not None and all(abs(best - p) > 0.25 for p in picks):
        nearest = min(range(len(picks)), key=lambda i: abs(picks[i] - best))
        picks[nearest] = best
    return [round(value, 6) for value in sorted(picks)]


def _load_verification_images(paths):
    from PIL import Image

    images = []
    try:
        for path in paths:
            with Image.open(path) as source:
                image = source.convert("RGB")
                image.thumbnail((384, 384))
                images.append(image)
        return images
    except Exception:
        for image in images:
            image.close()
        raise


def verify_action_event(project, candidate, signals=None, ctx=None):
    ctx = ctx or engine.Context()
    result = {
        "v": VLM_VERIFICATION_VERSION, "status": "unavailable", "accepted": False,
        "candidate_id": candidate.get("id"), "model_id": VLM_MODEL_ID, "snapshot_path": None, "device": None,
        "timestamps": [], "frame_count": 0, "questions": {},
        "action_completed": False, "reaction_visible": False,
        "provenance": "local_vlm_multiple_frames_inferred",
        "ground_truth": "not_human_verified", "reason": "",
    }
    try:
        ctx.check()
        snapshot = _find_vlm_snapshot()
        if snapshot is None:
            result["reason"] = ("No complete cached HuggingFaceTB/SmolVLM-500M-Instruct snapshot was found. "
                                "Action export requires a local vision-language verifier; downloads are disabled.")
            return result
        result["snapshot_path"] = str(snapshot)
        source = _source_path(project["source"])
        identity = _source_identity(source)
        timestamps = _verification_timestamps(candidate, signals if isinstance(signals, dict) else {})
        result["timestamps"] = timestamps
        _status(ctx, "Loading cached offline vision-language verifier", 70)
        model, processor, device = _load_vlm(snapshot)
        result["device"] = device
        work = engine.state_root() / "work"
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="clip-vlm-frames-", dir=work) as temporary:
            paths = _extract_visual_frames(source, timestamps, identity, ctx, temporary)
            images = _load_verification_images(paths)
            try:
                if len(images) < VLM_FRAME_COUNT:
                    raise engine.ClipError("Visual verifier needs at least three distinct frames")
                result["frame_count"] = len(images)
                # SmolVLM-500M denies plainly visible facts when several images share one prompt; ask per frame.
                per_frame = []
                for image in images:
                    per_frame.append({
                        "play_outcome": _vlm_answer(
                            model, processor, device, [image],
                            "Is a ball or player reaching the goal or scoring area visible in this image? Answer only YES or NO.",
                            ctx),
                        "reaction": _vlm_answer(
                            model, processor, device, [image],
                            "Is a player or spectator visibly reacting, for example jumping, raising arms or cheering? Answer only YES or NO.",
                            ctx),
                    })
                result["questions"]["per_frame"] = per_frame
            finally:
                for image in images:
                    image.close()
        result["action_completed"] = per_frame[-1]["play_outcome"]["answer"] == "yes"
        result["reaction_visible"] = any(frame["reaction"]["answer"] == "yes" for frame in per_frame)
        result["accepted"] = result["action_completed"] and result["reaction_visible"]
        result["status"] = "ok" if result["accepted"] else "refused"
        result["reason"] = ("Local VLM explicitly confirmed completed action and visible reaction"
                            if result["accepted"] else
                            "Local VLM did not explicitly confirm both completed action and visible reaction")
        _status(ctx, result["reason"], 85)
        return result
    except engine.Cancelled:
        raise
    except Exception as exc:
        result["status"] = "unavailable"
        result["accepted"] = False
        result["reason"] = f"Local vision-language verification unavailable: {exc}"
        _status(ctx, result["reason"], 85)
        return result


def _summary_scores(visual_samples):
    if not visual_samples:
        return None, None, None
    talking = [sample["scores"]["person_talking_to_camera"] for sample in visual_samples]
    action = max(sample["scores"]["basketball_action"] for sample in visual_samples)
    celebration = max(sample["scores"]["crowd_celebration"] for sample in visual_samples)
    return round(statistics.mean(talking), 6), round(action, 6), round(celebration, 6)


def _measurement_map(audio, visual):
    entries = {
        "scene_cuts": {"kind": "measured", "status": "ok", "source": "ffmpeg_scene_score",
                       "threshold": SCENE_THRESHOLD},
        "audio_envelope": {"kind": "measured", "status": audio["status"],
                           "source": "ffmpeg_mono_8khz_f32le_rms_dbfs"},
        "audio_peaks": {"kind": "measured_energy_with_transcript_overlap", "status": audio["status"],
                        "source": "local_audio_energy_maxima",
                        "limitation": "non_speech means no supplied word-timestamp overlap, not semantic event detection"},
        "visual_samples": {"kind": "inferred", "status": visual["status"],
                           "source": "visual_similarity_inferred"},
        "talking_head_score": {"kind": "inferred", "status": visual["status"],
                               "source": "mean_person_talking_to_camera_similarity"},
        "action_score": {"kind": "inferred", "status": visual["status"],
                         "source": "max_basketball_action_similarity"},
        "celebration_score": {"kind": "inferred", "status": visual["status"],
                              "source": "max_crowd_celebration_similarity"},
    }
    if audio["status"] == "not_available":
        for key in ("audio_envelope", "audio_peaks"):
            entries[key]["kind"] = "unavailable"
            entries[key]["reason"] = "Project reports no audio stream"
    if visual["status"] == "unavailable":
        for key in ("visual_samples", "talking_head_score", "action_score", "celebration_score"):
            entries[key]["kind"] = "unavailable"
            entries[key]["reason"] = visual["reason"]
    return entries


def analyze(project, ctx=None):
    ctx = ctx or engine.Context()
    ctx.check()
    source_id, duration, has_audio, transcript = _project_values(project)
    source = _source_path(project["source"])
    identity = _source_identity(source)
    _status(ctx, "Hashing local source for analysis cache", 0)
    source_sha256 = _source_sha256(source, identity, ctx)
    transcript_sha256 = _transcript_sha256(transcript)
    expected = {
        "v": CACHE_VERSION, "source_id": source_id, "source_path": identity["path"],
        "source_size": identity["size"], "source_mtime_ns": identity["mtime_ns"],
        "source_sha256": source_sha256, "duration": duration, "has_audio": has_audio,
        "transcript_sha256": transcript_sha256, "analysis_version": ANALYSIS_VERSION,
    }
    cache_path = _cache_path(source_id)
    cached = _read_cache(cache_path, expected)
    if cached is not None:
        cached["cache_hit"] = True
        _status(ctx, "Reused cached local source analysis", 100)
        return cached

    cuts = _detect_scene_cuts(source, duration, identity, ctx)
    audio = (_measure_audio(source, duration, transcript, identity, ctx) if has_audio else
             {"status": "not_available", "reason": "Project reports no audio stream",
              "envelope": [], "peaks": []})
    visual = _measure_visual(source, duration, identity, ctx)
    ctx.check()
    talking, action, celebration = _summary_scores(visual["samples"])
    _check_identity(source, identity, ctx)
    result = {
        **expected,
        "created_at": _utc_now(),
        "cache_hit": False,
        "scene_status": "ok",
        "scene_threshold": SCENE_THRESHOLD,
        "scene_cuts": [cut["timestamp"] for cut in cuts],
        "scene_cut_details": cuts,
        "audio_status": audio["status"],
        "audio_window_seconds": AUDIO_WINDOW_SECONDS,
        "audio_envelope": audio["envelope"],
        "audio_peaks": audio["peaks"],
        "audio_measurement": {key: value for key, value in audio.items() if key not in {"envelope", "peaks"}},
        "visual_status": visual["status"],
        "visual_measurement": {key: value for key, value in visual.items() if key != "samples"},
        "visual_samples": visual["samples"],
        "talking_head_score": talking,
        "action_score": action,
        "celebration_score": celebration,
        "provenance": {
            "local_only": True, "remote_or_paid_calls": False, "model_downloads": False,
            "cache_key": ["source_sha256", "analysis_version", "source_identity", "duration",
                          "has_audio", "transcript_sha256"],
            "scene": "ffmpeg_scene_score",
            "audio": "ffmpeg_rms_dbfs_with_transcript_word_timestamp_overlap",
            "visual": "visual_similarity_inferred",
            "visual_model": MODEL_ID,
            "visual_snapshot": visual["snapshot_path"],
            "visual_unavailable_reason": visual["reason"] or None,
        },
    }
    result["measurements"] = _measurement_map(audio, visual)
    try:
        engine.atomic_json(cache_path, result)
    except OSError as exc:
        raise engine.ClipError(f"Cannot write source analysis cache: {exc}") from exc
    ctx.check()
    _status(ctx, "Local source analysis complete", 100)
    return result
