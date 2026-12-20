import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock
import wave

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if os.environ.get("JOJO_TEST") == "1" and os.environ.get("JOJO_MEDIA_TESTS") != "1":
    print("SKIP-media: synthetic signal-analysis tests require JOJO_MEDIA_TESTS=1")
    raise SystemExit(3)

import clip_engine as engine
import clip_signals as signals


def ffmpeg(*args):
    executable = shutil.which("ffmpeg")
    if not executable:
        raise unittest.SkipTest("ffmpeg is required for synthetic media tests")
    return subprocess.run(
        [executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)],
        capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


class CancelContext:
    def __init__(self, cancelled=None):
        self.cancelled = cancelled or (lambda: False)
        self.messages = []

    def check(self):
        if self.cancelled():
            raise engine.Cancelled("cancelled by test")

    def status(self, message, progress=None):
        self.messages.append((message, progress))
        self.check()


class ClipSignalsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.TemporaryDirectory(prefix="jojo-clip-signals-media-")
        cls.source = Path(cls.media.name) / "synthetic.mp4"
        silent = Path(cls.media.name) / "silent.mp4"
        audio = Path(cls.media.name) / "bursts.wav"
        result = ffmpeg(
            "-f", "lavfi", "-i", "color=c=red:s=320x240:r=10:d=2",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:r=10:d=2",
            "-f", "lavfi", "-i", "color=c=green:s=320x240:r=10:d=2",
            "-f", "lavfi", "-i", "color=c=white:s=320x240:r=10:d=2",
            "-filter_complex", "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0[v]",
            "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-t", "8", silent,
        )
        if result.returncode:
            cls.media.cleanup()
            raise RuntimeError(result.stderr.decode("utf-8", "replace"))
        sample_rate = 48000
        samples = bytearray()
        for index in range(sample_rate * 8):
            timestamp = index / sample_rate
            active = 1.0 <= timestamp < 1.5 or 3.0 <= timestamp < 3.5 or 5.0 <= timestamp < 6.0
            value = 0.25 * math.sin(2 * math.pi * 440 * timestamp) if active else 0.0
            samples.extend(struct.pack("<h", round(value * 32767)))
        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(sample_rate)
            stream.writeframes(samples)
        result = ffmpeg("-i", silent, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-t", "8", cls.source)
        if result.returncode:
            cls.media.cleanup()
            raise RuntimeError(result.stderr.decode("utf-8", "replace"))

    @classmethod
    def tearDownClass(cls):
        cls.media.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jojo-clip-signals-state-")
        self.old_state = os.environ.get("JOJO_STATE_DIR")
        os.environ["JOJO_STATE_DIR"] = self.temporary.name

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop("JOJO_STATE_DIR", None)
        else:
            os.environ["JOJO_STATE_DIR"] = self.old_state
        self.temporary.cleanup()

    def project(self, source_id="synthetic-source", has_audio=True, transcript=None):
        return {
            "id": source_id, "source": str(self.source), "duration": 8.0,
            "has_audio": has_audio, "transcript": transcript or {},
        }

    def analyze_without_visual(self, project, ctx=None):
        with mock.patch.object(signals, "_find_clip_snapshot", return_value=None):
            return signals.analyze(project, ctx)

    def test_scene_cut_timestamp_extraction_and_bound(self):
        result = self.analyze_without_visual(self.project())
        self.assertEqual(result["scene_status"], "ok")
        self.assertEqual(result["scene_threshold"], 0.22)
        self.assertLessEqual(len(result["scene_cuts"]), 1000)
        for expected in (2.0, 4.0, 6.0):
            self.assertTrue(any(abs(timestamp - expected) <= 0.3 for timestamp in result["scene_cuts"]),
                            (expected, result["scene_cuts"]))
        self.assertTrue(all(detail["score"] >= 0.22 for detail in result["scene_cut_details"]))

        output = "".join(
            f"frame:{index} pts:{index * 512} pts_time:{index + 0.25}\nlavfi.scene_score=0.5\n"
            for index in range(1005)
        )
        bounded = signals._parse_scene_output(output)
        self.assertEqual(len(bounded), 1000)
        self.assertEqual(bounded[0]["timestamp"], 0.25)
        self.assertEqual(bounded[-1]["timestamp"], 999.25)

    def test_audio_peaks_are_bounded_and_mark_speech_overlap(self):
        transcript = {"segments": [{"words": [{"start": 1.0, "end": 1.5, "word": "synthetic"}]}]}
        result = self.analyze_without_visual(self.project(transcript=transcript))
        envelope = result["audio_envelope"]
        self.assertEqual(result["audio_status"], "ok")
        self.assertEqual(len(envelope), 16)
        self.assertTrue(all(item["end"] - item["start"] <= 0.5 for item in envelope))
        self.assertTrue(all(-120 <= item["rms_dbfs"] <= 0 for item in envelope))
        peaks = result["audio_peaks"]
        self.assertTrue(peaks)
        self.assertTrue(any(peak["speech_overlap"] for peak in peaks))
        self.assertTrue(any(not peak["speech_overlap"] for peak in peaks))
        self.assertTrue(any(peak["label"] == "audio_energy_peak" for peak in peaks))
        self.assertTrue(any(peak["label"] == "non_speech_energy_peak" for peak in peaks))
        self.assertTrue(all(peak["label"] in {"audio_energy_peak", "non_speech_energy_peak"} for peak in peaks))
        for left, right in zip(peaks, peaks[1:]):
            self.assertGreaterEqual(right["timestamp"] - left["timestamp"], 1.5)

        crowded = [{"start": index * 0.5, "end": index * 0.5 + 0.5,
                    "rms_dbfs": -10.0 if index % 2 == 0 else -80.0}
                   for index in range(5000)]
        bounded = signals._select_audio_peaks(crowded, [])
        self.assertEqual(len(bounded), signals.MAX_AUDIO_PEAKS)
        for left, right in zip(bounded, bounded[1:]):
            self.assertGreaterEqual(right["timestamp"] - left["timestamp"], 1.5)

    def test_cache_reuse_and_analysis_version_invalidation(self):
        project = self.project()
        with mock.patch.object(engine, "run_process", wraps=engine.run_process) as runner:
            first = self.analyze_without_visual(project)
            first_calls = runner.call_count
            second = self.analyze_without_visual(project)
            self.assertEqual(runner.call_count, first_calls)
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(first["created_at"], second["created_at"])
        cache_path = engine.state_root() / "analysis" / "synthetic-source-v1.json"
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        self.assertEqual(cached["v"], 1)
        self.assertEqual(cached["source_id"], project["id"])
        self.assertEqual(cached["source_path"], str(self.source.resolve()))
        self.assertEqual(cached["source_size"], self.source.stat().st_size)
        self.assertEqual(cached["source_mtime_ns"], self.source.stat().st_mtime_ns)
        self.assertEqual(len(cached["source_sha256"]), 64)
        self.assertEqual(cached["analysis_version"], signals.ANALYSIS_VERSION)
        self.assertIn("created_at", cached)
        self.assertIn("provenance", cached)

        with mock.patch.object(signals, "ANALYSIS_VERSION", "2-test"), \
                mock.patch.object(engine, "run_process", wraps=engine.run_process) as runner:
            invalidated = self.analyze_without_visual(project)
            self.assertGreater(runner.call_count, 0)
        self.assertFalse(invalidated["cache_hit"])
        self.assertEqual(invalidated["analysis_version"], "2-test")

    def test_transcript_change_invalidates_speech_overlap_cache(self):
        project = self.project()
        self.analyze_without_visual(project)
        project["transcript"] = {"words": [{"start": 0.0, "end": 8.0, "word": "synthetic"}]}
        with mock.patch.object(signals, "_find_clip_snapshot", return_value=None), \
                mock.patch.object(engine, "run_process", wraps=engine.run_process) as runner:
            result = signals.analyze(project)
        self.assertGreater(runner.call_count, 0)
        self.assertTrue(all(peak["speech_overlap"] for peak in result["audio_peaks"]))

    def test_missing_clip_fails_open_only_for_visual_measurement(self):
        result = self.analyze_without_visual(self.project())
        self.assertEqual(result["scene_status"], "ok")
        self.assertEqual(result["audio_status"], "ok")
        self.assertEqual(result["visual_status"], "unavailable")
        self.assertEqual(result["visual_samples"], [])
        self.assertIsNone(result["talking_head_score"])
        self.assertIsNone(result["action_score"])
        self.assertIsNone(result["celebration_score"])
        self.assertIn("cached", result["visual_measurement"]["reason"])
        self.assertEqual(result["measurements"]["visual_samples"]["kind"], "unavailable")
        self.assertFalse(result["provenance"]["remote_or_paid_calls"])
        self.assertFalse(result["provenance"]["model_downloads"])

        with mock.patch.object(signals, "_find_clip_snapshot", return_value=Path(self.temporary.name) / "snapshot"), \
                mock.patch.object(signals, "_load_visual_model", side_effect=ImportError("torch missing")):
            missing_dependency = signals.analyze(self.project(source_id="missing-torch"))
        self.assertEqual(missing_dependency["visual_status"], "unavailable")
        self.assertIn("torch missing", missing_dependency["visual_measurement"]["reason"])
        self.assertTrue(missing_dependency["scene_cuts"])
        self.assertTrue(missing_dependency["audio_envelope"])

    def test_missing_audio_is_recorded_not_available(self):
        result = self.analyze_without_visual(self.project(has_audio=False))
        self.assertEqual(result["audio_status"], "not_available")
        self.assertEqual(result["audio_envelope"], [])
        self.assertEqual(result["audio_peaks"], [])
        self.assertEqual(result["measurements"]["audio_envelope"]["kind"], "unavailable")
        self.assertEqual(result["measurements"]["audio_peaks"]["kind"], "unavailable")

    def test_scene_ffmpeg_failure_is_explicit_and_not_cached(self):
        with mock.patch.object(engine, "run_process", side_effect=engine.ClipError("ffmpeg failed")):
            with self.assertRaisesRegex(engine.ClipError, "ffmpeg failed"):
                signals.analyze(self.project())
        self.assertFalse((engine.state_root() / "analysis" / "synthetic-source-v1.json").exists())

    def test_cancellation_stops_analysis_and_cleans_frames(self):
        cancel_path = Path(self.temporary.name) / "cancel"
        cancel_path.touch()
        ctx = engine.Context(cancel=cancel_path)
        with self.assertRaises(engine.Cancelled):
            signals.analyze(self.project(), ctx)
        self.assertFalse((engine.state_root() / "analysis" / "synthetic-source-v1.json").exists())

        cancelled = {"value": False}
        ctx = CancelContext(lambda: cancelled["value"])
        real_run = engine.run_process

        def cancel_after_frame(command, context, timeout=900, cwd=None):
            output = real_run(command, context, timeout=timeout, cwd=cwd)
            if str(command[-1]).endswith(".jpg"):
                cancelled["value"] = True
            return output

        def cancel_at_score(*args):
            args[-1].check()
            return []

        with mock.patch.object(signals, "_find_clip_snapshot", return_value=Path(self.temporary.name) / "snapshot"), \
                mock.patch.object(signals, "_load_visual_model", return_value=(object(), object(), "cpu")), \
                mock.patch.object(signals, "_score_visual_frames", side_effect=cancel_at_score), \
                mock.patch.object(engine, "run_process", side_effect=cancel_after_frame):
            with self.assertRaises(engine.Cancelled):
                signals.analyze(self.project(source_id="cancel-frames"), ctx)
        work = engine.state_root() / "work"
        self.assertEqual(list(work.iterdir()), [])
        self.assertFalse((engine.state_root() / "analysis" / "cancel-frames-v1.json").exists())

    def test_mocked_clip_batches_frames_and_cleans_temporary_folder(self):
        import torch
        from PIL import Image

        processor_calls = []
        image_batches = []

        class Processor:
            def __call__(self, **kwargs):
                processor_calls.append(kwargs)
                if "images" in kwargs:
                    image_batches.append(len(kwargs["images"]))
                return {}

        class Model:
            def get_text_features(self, **kwargs):
                return SimpleNamespace(pooler_output=torch.eye(len(signals.VISUAL_LABELS)))

            def get_image_features(self, **kwargs):
                count = image_batches[-1]
                rows = torch.zeros(count, len(signals.VISUAL_LABELS))
                rows[:, 0] = 1.0
                return SimpleNamespace(pooler_output=rows)

        extracted = {}
        real_extract = signals._extract_visual_frames

        def inspect_frames(source, timestamps, identity, ctx, folder):
            paths = real_extract(source, timestamps, identity, ctx, folder)
            extracted["folder"] = Path(folder)
            extracted["timestamps"] = timestamps
            for path in paths:
                with Image.open(path) as image:
                    self.assertLessEqual(max(image.size), 336)
            return paths

        project = self.project(source_id="mocked-clip")
        with mock.patch.object(signals, "_find_clip_snapshot", return_value=Path(self.temporary.name) / "snapshot"), \
                mock.patch.object(signals, "_load_visual_model", return_value=(Model(), Processor(), "cpu")), \
                mock.patch.object(signals, "_extract_visual_frames", side_effect=inspect_frames):
            result = signals.analyze(project)
        self.assertEqual(result["visual_status"], "ok")
        self.assertEqual(result["talking_head_score"], 1.0)
        self.assertEqual(result["action_score"], 0.0)
        self.assertEqual(result["celebration_score"], 0.0)
        self.assertEqual(len(result["visual_samples"]), len(extracted["timestamps"]))
        self.assertTrue(all(sample["top_label"] == "person_talking_to_camera" for sample in result["visual_samples"]))
        self.assertTrue(all(sample["provenance"] == "visual_similarity_inferred" for sample in result["visual_samples"]))
        self.assertTrue(all(0 < size <= signals.VISUAL_BATCH_SIZE for size in image_batches))
        self.assertFalse(extracted["folder"].exists())
        self.assertEqual(list((engine.state_root() / "work").iterdir()), [])
        self.assertEqual(result["measurements"]["visual_samples"]["kind"], "inferred")

    def test_visual_sampling_is_even_bounded_and_at_least_two_seconds(self):
        for duration in (0.5, 8.0, 7200.0):
            timestamps = signals._visual_timestamps(duration)
            self.assertLessEqual(len(timestamps), 120)
            self.assertTrue(all(0 <= timestamp < duration for timestamp in timestamps))
            for left, right in zip(timestamps, timestamps[1:]):
                self.assertGreaterEqual(right - left, 2.0)
            if len(timestamps) > 1:
                intervals = [right - left for left, right in zip(timestamps, timestamps[1:])]
                self.assertLessEqual(max(intervals) - min(intervals), 0.000002)

    def test_local_clip_snapshot_discovery_never_invokes_downloader(self):
        hf_home = Path(self.temporary.name) / "hf"
        model = hf_home / "hub" / "models--openai--clip-vit-base-patch32"
        snapshot = model / "snapshots" / "local-revision"
        snapshot.mkdir(parents=True)
        for name in ("config.json", "preprocessor_config.json", "tokenizer.json", "model.safetensors"):
            (snapshot / name).write_bytes(b"{}")
        (model / "refs").mkdir()
        (model / "refs" / "main").write_text("local-revision", encoding="utf-8")
        environment = {
            "HF_HOME": str(hf_home), "XDG_CACHE_HOME": str(Path(self.temporary.name) / "xdg"),
            "HUGGINGFACE_HUB_CACHE": str(Path(self.temporary.name) / "missing-hub"),
            "HF_HUB_CACHE": str(Path(self.temporary.name) / "missing-old-hub"),
            "TRANSFORMERS_CACHE": str(Path(self.temporary.name) / "missing-transformers"),
        }
        fake_hub = ModuleType("huggingface_hub")
        fake_hub.snapshot_download = mock.Mock(side_effect=AssertionError("downloader invoked"))
        with mock.patch.dict(os.environ, environment), mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
            discovered = signals._find_clip_snapshot()
        self.assertEqual(discovered, snapshot.resolve())
        fake_hub.snapshot_download.assert_not_called()

    def test_clip_loader_uses_only_local_snapshot_and_offline_flags(self):
        calls = []
        fake_torch = ModuleType("torch")
        fake_torch.cuda = SimpleNamespace(is_available=lambda: False)
        fake_torch.set_num_threads = mock.Mock()
        fake_pil = ModuleType("PIL")
        fake_pil.Image = object()
        fake_transformers = ModuleType("transformers")

        class Pretrained:
            @classmethod
            def from_pretrained(cls, path, **kwargs):
                calls.append((cls.__name__, path, kwargs))
                instance = cls()
                return instance

        class Processor(Pretrained):
            pass

        class Model(Pretrained):
            def eval(self):
                self.evaluated = True

            def to(self, device):
                self.device = device

        fake_transformers.CLIPProcessor = Processor
        fake_transformers.CLIPModel = Model
        snapshot = Path(self.temporary.name) / "local-snapshot"
        with mock.patch.dict(sys.modules, {"torch": fake_torch, "PIL": fake_pil,
                                           "transformers": fake_transformers}):
            model, processor, device = signals._load_visual_model(snapshot)
        self.assertEqual(device, "cpu")
        self.assertTrue(model.evaluated)
        self.assertEqual(model.device, "cpu")
        self.assertIsInstance(processor, Processor)
        self.assertEqual(len(calls), 2)
        for name, path, options in calls:
            self.assertIn(name, {"Processor", "Model"})
            self.assertEqual(path, str(snapshot))
            self.assertTrue(options["local_files_only"])
            self.assertFalse(options["trust_remote_code"])
        for flag in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
            self.assertEqual(os.environ[flag], "1")


if __name__ == "__main__":
    unittest.main()
