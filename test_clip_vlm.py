import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import clip_signals as signals


class VisualLanguageVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-vlm-test-')
        self.old_state = os.environ.get('JOJO_STATE_DIR')
        os.environ['JOJO_STATE_DIR'] = self.temporary.name

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop('JOJO_STATE_DIR', None)
        else:
            os.environ['JOJO_STATE_DIR'] = self.old_state
        self.temporary.cleanup()

    def test_yes_no_parser_rejects_other_words(self):
        self.assertEqual(signals._parse_yes_no(' Yes.'), 'yes')
        self.assertEqual(signals._parse_yes_no('NO'), 'no')
        self.assertEqual(signals._parse_yes_no(' No.'), 'no')
        self.assertEqual(signals._parse_yes_no('True'), 'unclear')
        self.assertEqual(signals._parse_yes_no('probably yes'), 'unclear')
        self.assertEqual(signals._parse_yes_no(''), 'unclear')

    def test_verification_frames_span_opening_action_and_outcome(self):
        # Rewritten 2026-12-15 against the exact lists [11.0, 20.0, 29.0] and
        # [10.0, 20.0, 30.0]. Those were the three-frame design; the sampler now
        # spreads a bounded grid across the candidate, so the assertions name the
        # LAWS the numbers were standing in for -- a frame near the opening, one
        # near the outcome, none outside the clip, and the moment the CLIP scan
        # actually measured is among them.
        candidate = {'start': 10.0, 'end': 30.0}
        measured = {'visual_samples': [
            {'timestamp': 20.0, 'scores': {'basketball_action': 0.31}},
            {'timestamp': 24.0, 'scores': {'basketball_action': 0.22}},
        ]}
        picks = signals._verification_timestamps(candidate, measured)
        span = candidate['end'] - candidate['start']
        self.assertGreaterEqual(len(picks), signals.VLM_FRAME_COUNT)
        self.assertEqual(len(set(picks)), len(picks), picks)
        self.assertTrue(all(candidate['start'] <= p <= candidate['end']
                            for p in picks), picks)
        self.assertLess(picks[0], candidate['start'] + span / 3, picks)
        self.assertGreater(picks[-1], candidate['start'] + 2 * span / 3, picks)
        self.assertIn(20.0, picks, picks)

    def test_a_measured_peak_anchors_whatever_the_subject_is_called(self):
        # The first anchor read scores["basketball_action"] and nothing else, so
        # every other subject in VISUAL_LABELS silently lost its anchor and the
        # sample set became pure arithmetic. An unknown key must anchor too.
        candidate = {'start': 0.0, 'end': 20.0}
        for key in ('basketball_action', 'crowd_celebration', 'cat_on_a_raft'):
            measured = {'visual_samples': [
                {'timestamp': 3.1, 'scores': {key: 0.9}},
                {'timestamp': 12.0, 'scores': {key: 0.1}},
            ]}
            picks = signals._verification_timestamps(candidate, measured)
            self.assertIn(3.1, picks, f'{key}: {picks}')
            self.assertNotIn(12.0, picks, f'the weak moment must not win: {picks}')

    def test_the_ask_budget_caps_a_long_candidate(self):
        # Two SmolVLM questions run per frame on the owner's box. The cap was 30
        # frames, which is 60 sequential asks for one candidate -- a hang shaped
        # like a check.
        picks = signals._verification_timestamps({'start': 0.0, 'end': 120.0}, {})
        self.assertLessEqual(len(picks), signals.VLM_FRAME_BUDGET, picks)
        self.assertLessEqual(signals.VLM_FRAME_BUDGET, 8,
                             'each frame costs two VLM asks')
        self.assertGreaterEqual(signals.VLM_FRAME_BUDGET, signals.VLM_FRAME_COUNT)

    def test_verification_frames_fall_back_to_three_distinct_boundaries(self):
        candidate = {'start': 10.0, 'end': 30.0}
        measured = {'visual_samples': [
            # One sample, and it is the candidate's own last frame: the boundary
            # is the frame ffmpeg most often fails to decode, and a sample
            # outside the window is not this candidate at all.
            {'timestamp': 30.0, 'scores': {'basketball_action': 0.31}},
            {'timestamp': 300.0, 'scores': {'basketball_action': 0.99}},
        ]}
        picks = signals._verification_timestamps(candidate, measured)
        self.assertGreaterEqual(len(picks), 3, picks)
        self.assertEqual(len(set(picks)), len(picks), picks)
        self.assertTrue(all(10.0 < p < 30.0 for p in picks), picks)
        self.assertNotIn(300.0, picks, picks)

    def test_vlm_snapshot_discovery_never_invokes_downloader(self):
        hf_home = Path(self.temporary.name) / 'hf'
        model = hf_home / 'hub' / 'models--HuggingFaceTB--SmolVLM-500M-Instruct'
        snapshot = model / 'snapshots' / 'local-revision'
        snapshot.mkdir(parents=True)
        for name in ('config.json', 'model.safetensors', 'tokenizer.json',
                     'preprocessor_config.json'):
            (snapshot / name).write_bytes(b'{}')
        (model / 'refs').mkdir()
        (model / 'refs' / 'main').write_text('local-revision', encoding='utf-8')
        environment = {
            'HF_HOME': str(hf_home), 'XDG_CACHE_HOME': str(Path(self.temporary.name) / 'xdg'),
            'HUGGINGFACE_HUB_CACHE': str(Path(self.temporary.name) / 'missing-hub'),
            'HF_HUB_CACHE': str(Path(self.temporary.name) / 'missing-old-hub'),
            'TRANSFORMERS_CACHE': str(Path(self.temporary.name) / 'missing-transformers'),
        }
        fake_hub = ModuleType('huggingface_hub')
        fake_hub.snapshot_download = mock.Mock(side_effect=AssertionError('downloader invoked'))
        with mock.patch.dict(os.environ, environment), mock.patch.dict(sys.modules, {'huggingface_hub': fake_hub}):
            discovered = signals._find_vlm_snapshot()
        self.assertEqual(discovered, snapshot.resolve())
        fake_hub.snapshot_download.assert_not_called()

    def test_vlm_loader_uses_only_local_snapshot_and_offline_flags(self):
        calls = []
        fake_torch = ModuleType('torch')
        fake_torch.cuda = SimpleNamespace(is_available=lambda: False)
        fake_torch.float32 = object()
        fake_torch.set_num_threads = mock.Mock()
        fake_transformers = ModuleType('transformers')

        class Pretrained:
            @classmethod
            def from_pretrained(cls, path, **kwargs):
                calls.append((cls.__name__, path, kwargs))
                return cls()

        class Processor(Pretrained):
            pass

        class Model(Pretrained):
            def eval(self):
                self.evaluated = True

        fake_transformers.AutoProcessor = Processor
        fake_transformers.AutoModelForImageTextToText = Model
        snapshot = Path(self.temporary.name) / 'local-snapshot'
        with mock.patch.dict(sys.modules, {'torch': fake_torch, 'transformers': fake_transformers}):
            model, processor, device = signals._load_vlm(snapshot)
        self.assertEqual(device, 'cpu')
        self.assertTrue(model.evaluated)
        self.assertIsInstance(processor, Processor)
        self.assertEqual(len(calls), 2)
        for name, path, options in calls:
            self.assertIn(name, {'Processor', 'Model'})
            self.assertEqual(path, str(snapshot))
            self.assertTrue(options['local_files_only'])
            self.assertFalse(options['trust_remote_code'])
            if name == 'Model':
                self.assertIs(options['torch_dtype'], fake_torch.float32)
        for flag in ('HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE', 'HF_DATASETS_OFFLINE'):
            self.assertEqual(os.environ[flag], '1')

    def test_missing_vlm_snapshot_refuses_without_reading_source(self):
        candidate = {'id': 'candidate', 'start': 0.0, 'end': 5.0}
        with mock.patch.object(signals, '_find_vlm_snapshot', return_value=None), \
                mock.patch.object(signals, '_source_path') as source:
            result = signals.verify_action_event({'source': 'missing'}, candidate)
        self.assertEqual(result['status'], 'unavailable')
        self.assertFalse(result['accepted'])
        source.assert_not_called()

    def test_action_verifier_requires_explicit_yes_for_completion_and_reaction(self):
        source = Path(self.temporary.name) / 'source.mp4'
        source.write_bytes(b'fixture')
        project = {'source': str(source)}
        candidate = {'id': 'candidate', 'start': 0.0, 'end': 6.0}
        with mock.patch.object(signals, '_find_vlm_snapshot', return_value=Path(self.temporary.name) / 'snapshot'), \
                mock.patch.object(signals, '_load_vlm', return_value=(object(), object(), 'cpu')), \
                mock.patch.object(signals, '_extract_visual_frames', return_value=[Path('a'), Path('b'), Path('c')]), \
                mock.patch.object(signals, '_load_verification_images', return_value=[
                    SimpleNamespace(close=mock.Mock()), SimpleNamespace(close=mock.Mock()),
                    SimpleNamespace(close=mock.Mock())]):
            with mock.patch.object(signals, '_vlm_answer', side_effect=[
                    {'answer': 'no', 'raw': 'No.'}, {'answer': 'no', 'raw': 'No.'},
                    {'answer': 'no', 'raw': 'No.'}, {'answer': 'no', 'raw': 'No.'},
                    {'answer': 'yes', 'raw': 'Yes.'}, {'answer': 'no', 'raw': 'No.'}]):
                refused = signals.verify_action_event(project, candidate)
            with mock.patch.object(signals, '_vlm_answer', side_effect=[
                    {'answer': 'no', 'raw': 'No.'}, {'answer': 'yes', 'raw': 'Yes.'},
                    {'answer': 'no', 'raw': 'No.'}, {'answer': 'no', 'raw': 'No.'},
                    {'answer': 'yes', 'raw': 'YES'}, {'answer': 'no', 'raw': 'No.'}]):
                accepted = signals.verify_action_event(project, candidate)
            with mock.patch.object(signals, '_vlm_answer', side_effect=[
                    {'answer': 'yes', 'raw': 'Yes.'}, {'answer': 'yes', 'raw': 'Yes.'},
                    {'answer': 'no', 'raw': 'No.'}, {'answer': 'no', 'raw': 'No.'},
                    {'answer': 'no', 'raw': 'No.'}, {'answer': 'no', 'raw': 'No.'}]):
                early_only = signals.verify_action_event(project, candidate)
        self.assertEqual(refused['status'], 'refused')
        self.assertTrue(refused['action_completed'])
        self.assertFalse(refused['reaction_visible'])
        self.assertFalse(refused['accepted'])
        self.assertEqual(accepted['status'], 'ok')
        self.assertEqual(accepted['candidate_id'], 'candidate')
        self.assertEqual(accepted['frame_count'], 3)
        self.assertTrue(accepted['accepted'])
        self.assertEqual(len(accepted['questions']['per_frame']), 3)
        self.assertEqual(accepted['ground_truth'], 'not_human_verified')
        self.assertFalse(early_only['action_completed'])
        self.assertFalse(early_only['accepted'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
