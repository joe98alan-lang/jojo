import copy
import contextlib
import json
import socket
import uuid
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import clip_engine as E
import clip_pipeline as P
import clip_ranker as R


def semantic_proof_for(project, candidate, language='en'):
    segments = [segment for segment in project['transcript']['segments']
                if segment['end'] > candidate['start'] and segment['start'] < candidate['end']]
    opening = segments[0]['text']
    payoff = segments[-1]['text']
    quotes = [opening, payoff]
    proof = semantic_proof(language)
    proof.update(opening_evidence=opening, payoff_evidence=payoff,
                 source_summary_quotes=quotes,
                 evidence_quality=R._evidence_quality(
                     segments, quotes + [' '.join(segment['text'] for segment in segments)]))
    return proof


def semantic_proof(language='en'):
    return {'language': language, 'intelligible': True,
            'meaning': 'A complete setup leads to a verified payoff.',
            'source_summary_quotes': ['First choose one clear problem to solve.',
                                      'But the result still needs careful measurement.'],
            'opening_evidence_verified': True, 'payoff_evidence_verified': True,
            'transcript_quality': {'accepted': True, 'word_probability_median': 0.95},
            'provenance': 'local_language_model_inferred', 'ground_truth': 'not_human_verified'}


def signal_fixture(action=0.01):
    return {'scene_cuts': [], 'audio_peaks': [], 'visual_status': 'ok',
            'visual_measurement': {'status': 'ok', 'reason': ''},
            'visual_samples': [{'timestamp': 5.0, 'scores': {
                'person_talking_to_camera': 0.9, 'basketball_action': action,
                'crowd_celebration': 0.01, 'presentation_graphic': 0.01,
                'scenic_other': 0.01}}]}


def project_fixture(language='en'):
    texts = [
        'How does this simple system work?',
        'First choose one clear problem to solve.',
        'Then build the smallest useful version today.',
        'Because speed matters more than perfect planning.',
        'But the result still needs careful measurement.',
        'Remember that every number has a source.',
        'This proof shows what changed and why.',
        'Finally repeat only what the evidence supports.',
        'Never confuse a prediction with a measured result.',
        'So test the complete idea with real people.',
        'Once the outcome is clear improve the weak step.',
        'Then share the proven lesson without exaggeration.',
    ]
    segments, cursor = [], 0.0
    for text in texts:
        start = cursor + 0.2
        words = []
        tokens = text.split()
        for index, token in enumerate(tokens):
            ws = start + index * 0.55
            words.append({'start': ws, 'end': ws + 0.45, 'probability': 0.95,
                          'word': (' ' if index else '') + token})
        end = words[-1]['end']
        segments.append({'start': start, 'end': end, 'text': text, 'words': words,
                         'avg_logprob': -0.15, 'no_speech_prob': 0.05,
                         'compression_ratio': 1.2})
        cursor = end + 1.2
    return {'v': 1, 'revision': 0, 'id': 'a' * 64, 'source': str(Path(tempfile.gettempdir()) / 'fixture.mp4'),
            'title': 'Fixture', 'url': '', 'duration': cursor + 1, 'width': 640, 'height': 360,
            'fps': 30.0, 'has_audio': True, 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
            'transcript': {'language': language, 'model': 'tiny', 'quality_version': 2,
                           'source_id': 'a' * 64, 'segments': segments}, 'candidates': [], 'edits': {}, 'exports': []}


class EventSelectionTests(unittest.TestCase):
    def test_complete_events_are_variable_and_bounded(self):
        candidates = E.select_event_candidates(project_fixture(), 3, 60, 5)
        self.assertTrue(candidates)
        durations = set()
        for candidate in candidates:
            duration = candidate['end'] - candidate['start']
            durations.add(round(duration))
            self.assertGreaterEqual(duration, 3)
            self.assertLessEqual(duration, 60)
            self.assertFalse(E._context_opening(candidate['title']))
            self.assertEqual(candidate['score_type'], 'predicted_editorial_priority')
            self.assertEqual(candidate['measurement']['transcript_boundary'], 'measured_punctuation')
            self.assertEqual(candidate['measurement']['audience_performance'], 'not_measured')
            self.assertEqual(candidate['measurement']['reaction'], 'not_proven')
            self.assertLessEqual(candidate['features']['sentences'],
                                 len(project_fixture()['transcript']['segments']))
        self.assertGreater(len(durations), 1)

    def test_punctuationless_asr_segments_use_labeled_fallback(self):
        project = project_fixture()
        for segment in project['transcript']['segments']:
            segment['text'] = segment['text'].rstrip('.?!؟')
            tokens = segment['text'].split()
            for index, word in enumerate(segment['words']):
                word['word'] = (' ' if index else '') + tokens[index].rstrip('.?!؟')
        candidates = E.select_event_candidates(project, 3, 60, 10)
        self.assertTrue(candidates)
        self.assertTrue(all(item['features']['ending_boundary_basis'] == 'asr_segment'
                            for item in candidates))
        self.assertTrue(all(item['measurement']['transcript_boundary'] == 'asr_segment_fallback'
                            for item in candidates))
        self.assertTrue(all('semantic completeness review required' in item['reason']
                            for item in candidates))

    def test_a_punctuationless_cut_never_ends_while_speech_continues(self):
        project = project_fixture()
        segments = project['transcript']['segments']
        for segment in segments:
            segment['text'] = segment['text'].rstrip('.?!؟')
            tokens = segment['text'].split()
            for index, word in enumerate(segment['words']):
                word['word'] = (' ' if index else '') + tokens[index].rstrip('.?!؟')
        cursor = 0.0
        for position, segment in enumerate(segments):
            if position == 6:
                cursor += 0.9
            offset = cursor - segment['start']
            segment['start'] += offset
            segment['end'] += offset
            for word in segment['words']:
                word['start'] += offset
                word['end'] += offset
            cursor = segment['end']
        project['duration'] = cursor + 1.0
        units = E._sentence_units(segments)
        candidates = E.select_event_candidates(project, 3, 60, 20)
        self.assertTrue(candidates)
        self.assertTrue(any(item['speech_end'] == segments[5]['end'] for item in candidates))
        for candidate in candidates:
            index = next(i for i, unit in enumerate(units) if unit['end'] == candidate['speech_end'])
            following = units[index + 1] if index + 1 < len(units) else None
            pause = (following['start'] - units[index]['end']) if following else project['duration'] - units[index]['end']
            self.assertGreaterEqual(pause, 0.4, candidate['title'])

    def test_payoff_tail_uses_measured_audio_energy_without_claiming_laughter(self):
        project = project_fixture()
        segments = project['transcript']['segments']
        peak_time = segments[3]['end'] + 0.5
        candidates = E.select_event_candidates(project, 3, 60, 50, {
            'scene_cuts': [], 'audio_peaks': [{'time': peak_time, 'dbfs': -8.0,
                                               'overlaps_speech': False}],
            'visual_samples': [],
        })
        tailed = [item for item in candidates if item['speech_end'] == segments[3]['end']
                  and item['features']['payoff_tail_basis'] == 'non-speech audio energy after final word']
        self.assertTrue(tailed)
        self.assertTrue(all(item['end'] > item['speech_end'] for item in tailed))
        self.assertTrue(all(item['measurement']['audio_energy'] == 'measured_energy_only'
                            and item['measurement']['reaction'] == 'not_proven' for item in tailed))
        overlapping = E.select_event_candidates(project, 3, 60, 50, {
            'audio_peaks': [{'timestamp': peak_time, 'speech_overlap': True}],
        })
        self.assertFalse(any(item['speech_end'] == segments[3]['end']
                             and item['features']['payoff_tail_basis'] == 'non-speech audio energy after final word'
                             for item in overlapping))

    def test_visual_action_is_inferred_and_never_called_a_proven_reaction(self):
        project = project_fixture()
        moment = project['transcript']['segments'][2]['start'] + 0.5
        candidates = E.select_event_candidates(project, 3, 60, 50, {
            'scene_cuts': [], 'audio_peaks': [], 'visual_samples': [
                {'timestamp': moment, 'top_label': 'basketball_action', 'top_score': 0.31,
                 'scores': {'person_talking_to_camera': 0.12, 'basketball_action': 0.31,
                            'crowd_celebration': 0.20, 'presentation_graphic': 0.10,
                            'scenic_other': 0.08},
                 'provenance': 'visual_similarity_inferred'},
            ],
        })
        action = [item for item in candidates if item['start'] <= moment <= item['end']
                  and item['features']['visual_action_similarity'] >= 0.18]
        self.assertTrue(action)
        self.assertTrue(all(item['measurement']['visual'] == 'inferred_similarity'
                            and item['measurement']['reaction'] == 'not_proven' for item in action))

    def test_visual_celebration_similarity_can_extend_a_payoff_tail(self):
        project = project_fixture()
        project['transcript']['segments'] = project['transcript']['segments'][4:6]
        end = project['transcript']['segments'][1]['end']
        project['duration'] = end + 3
        candidates = E.select_event_candidates(project, 3, 60, 50, {
            'scene_cuts': [], 'audio_peaks': [], 'visual_samples': [
                {'timestamp': end + 0.25, 'top_label': 'crowd_celebration', 'top_score': 0.29,
                 'scores': {'person_talking_to_camera': 0.10, 'basketball_action': 0.20,
                            'crowd_celebration': 0.29, 'presentation_graphic': 0.08,
                            'scenic_other': 0.07},
                 'provenance': 'visual_similarity_inferred'},
            ],
        })
        tailed = [item for item in candidates if item['speech_end'] == end
                  and item['features']['payoff_tail_basis'] == 'visual celebration similarity after final word']
        self.assertTrue(tailed)
        self.assertTrue(all(item['measurement']['reaction'] == 'not_proven' for item in tailed))

    def test_context_dependent_opening_is_not_an_auto_event(self):
        project = project_fixture()
        project['transcript']['segments'][0]['text'] = 'This changes everything after that introduction.'
        for index, word in enumerate(project['transcript']['segments'][0]['words']):
            word['word'] = (' ' if index else '') + project['transcript']['segments'][0]['text'].split()[index]
        candidates = E.select_event_candidates(project, 3, 60, 10)
        self.assertTrue(candidates)
        self.assertFalse(any(item['start'] == 0 for item in candidates))

    def test_arabic_conjunction_and_after_clause_need_earlier_context(self):
        for text in ('والمومية بعد ما بدأ بالتحل', 'بعد ما بدأ التحلل', 'بعدما بدأ التحلل',
                     'بعدَ ما بدأ التحلل', 'وهو يكمل الحكاية', 'ها؟',
                     'طبعا ده مهم', 'ده أهم درس', 'دي النتيجة', 'دول مشتركين في الحدث',
                     'وده اللي حدث', 'إنهم يكملون الحكاية'):
            with self.subTest(text=text):
                self.assertTrue(E._context_opening(text))
        for text in ('المومية تعود إلى مصر', 'قبل النوم أغسل يدي', 'بعد الظهر نلتقي',
                     'والدتي تعلمتني الصبر'):
            with self.subTest(text=text):
                self.assertFalse(E._context_opening(text))

    def test_event_duration_and_count_are_bounded(self):
        with self.assertRaises(E.ClipError):
            E.select_event_candidates(project_fixture(), 61, 60)
        with self.assertRaises(E.ClipError):
            E.select_event_candidates(project_fixture(), 20, 10)
        with self.assertRaises(E.ClipError):
            E.select_event_candidates(project_fixture(), 3, 60, 0)

    def test_overlap_suppression_does_not_select_the_same_event_twice(self):
        candidates = E.select_event_candidates(project_fixture(), 3, 60, 10)
        for index, first in enumerate(candidates):
            for second in candidates[index + 1:]:
                overlap = max(0.0, min(first['end'], second['end']) - max(first['start'], second['start']))
                ratio = overlap / max(0.001, min(first['end'] - first['start'],
                                                 second['end'] - second['start']))
                self.assertLess(ratio, 0.70)


class CaptionProofTests(unittest.TestCase):
    def test_phrase_cues_prove_complete_readable_captions(self):
        project = project_fixture()
        cues = E.caption_cues(project, 0, 30)
        proof = E.validate_caption_proof(project, 0, 30, cues)
        self.assertTrue(proof['ok'], proof['issues'])
        self.assertEqual(proof['coverage'], 1.0)
        self.assertLessEqual(proof['max_cps'], 20)
        self.assertLessEqual(proof['max_lines'], 2)
        self.assertTrue(any(cue['text'].endswith('?') for cue in cues))

    def test_long_final_word_is_not_isolated_into_an_unreadable_cue(self):
        project = project_fixture()
        segments = project['transcript']['segments'][8:12]
        start, end = segments[0]['start'], segments[-1]['end']
        cues = E.caption_cues(project, start, end)
        proof = E.validate_caption_proof(project, start, end, cues)
        self.assertTrue(proof['ok'], proof['issues'])
        self.assertEqual(proof['coverage'], 1.0)
        self.assertTrue(any('without exaggeration.' in cue['text'] for cue in cues))

    def test_missing_transcript_words_fail_closed(self):
        project = project_fixture()
        cues = E.caption_cues(project, 0, 30)
        cues[0]['text'] = 'wrong words'
        proof = E.validate_caption_proof(project, 0, 30, cues)
        self.assertFalse(proof['ok'])
        self.assertLess(proof['coverage'], 1)
        self.assertTrue(any('coverage' in issue for issue in proof['issues']))

    def test_unreadable_caption_speed_fails_closed(self):
        project = project_fixture()
        cues = [{'start': 0.0, 'end': 0.5, 'text': 'This sentence is deliberately far too long to read safely.'}]
        proof = E.validate_caption_proof(project, 0, 30, cues)
        self.assertFalse(proof['ok'])
        self.assertTrue(any('reading speed' in issue for issue in proof['issues']))

    def test_arabic_captions_use_shaped_drawtext_and_complete_srt(self):
        project = project_fixture('ar')
        segment = project['transcript']['segments'][0]
        segment['text'] = 'كيف يعمل هذا النظام؟'
        segment['words'] = [{'start': 1 + i * .4, 'end': 1.2 + i * .4, 'word': (' ' if i else '') + token}
                            for i, token in enumerate(segment['text'].split())]
        edit = {'start': 1.0, 'end': 3.0, 'font_size': 48, 'captions': True,
                'caption_segments': E.caption_cues(project, 1, 3)}
        with tempfile.TemporaryDirectory() as folder:
            filters = E.write_subtitles(edit, folder, 720, 1280)
            self.assertTrue(filters)
            self.assertTrue(all('text_shaping=1' in item for item in filters))
            ass = (Path(folder) / 'captions.ass').read_text(encoding='utf-8')
            self.assertNotIn('كيف', ass)
            srt = (Path(folder) / 'captions.srt').read_text(encoding='utf-8')
            self.assertIn('كيف يعمل هذا النظام؟', srt)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-auto-test-')
        self.old_state = os.environ.get('JOJO_STATE_DIR')
        os.environ['JOJO_STATE_DIR'] = self.temporary.name
        os.environ['JOJO_TEST'] = '1'
        preflight = mock.patch.object(P, 'preflight', return_value={'ok': True, 'checks': [], 'blockers': []})
        preflight.start()
        self.addCleanup(preflight.stop)

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop('JOJO_STATE_DIR', None)
        else:
            os.environ['JOJO_STATE_DIR'] = self.old_state
        self.temporary.cleanup()

    def test_publish_without_a_signed_policy_never_reaches_the_platform(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def rendered(edit, context):
            folder = E.state_root() / 'exports' / context.project['id']
            folder.mkdir(parents=True, exist_ok=True)
            video = folder / 'fixture.mp4'
            video.write_bytes(b'video fixture')
            context.outputs.append(str(video))

        def accepted(source, *args, **kwargs):
            candidate = source['candidates'][0]
            return [dict(candidate, reason='Complete story with setup and payoff.',
                         semantic_review=semantic_proof_for(source, candidate))]

        def forbidden(*args, **kwargs):
            raise AssertionError('The platform was contacted without a signed publish policy')

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value={
                    'analysis_version': 'test', 'scene_status': 'ok', 'audio_status': 'ok',
                    'visual_status': 'ok', 'scene_cuts': [], 'audio_peaks': [],
                    'visual_samples': signal_fixture()['visual_samples'],
                    'provenance': {'remote_or_paid_calls': False},
                    'measurements': {'scene_cuts': {'kind': 'measured'}},
                }), \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted), \
                mock.patch.object(E, 'render', side_effect=rendered), \
                mock.patch('upload_engine.get_authenticated_service', side_effect=forbidden), \
                mock.patch('upload_engine.upload_video', side_effect=forbidden), \
                mock.patch.object(E, 'verify_output_receipts',
                                  side_effect=lambda outputs, action, project: list(outputs)):
            P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                         'min_seconds': 3, 'max_seconds': 60, 'count': 1, 'publish': True}, ctx)
        pipeline = E.load_project(ctx.project_path)['pipeline']
        self.assertEqual(pipeline['state'], 'complete')
        self.assertTrue(pipeline['publication']['requested'])
        self.assertFalse(pipeline['publication']['approved'])
        self.assertIn('Publication refused', pipeline['publication']['reason'])
        self.assertTrue(any(row['name'] == 'publication' and row['status'] == 'failed'
                            for row in pipeline['stages']))

    def test_invalid_count_is_refused_before_import(self):
        with mock.patch.object(E, 'import_source') as imported:
            with self.assertRaisesRegex(E.ClipError, 'between 1 and 10'):
                P.auto_clip({'source': 'fixture', 'count': True}, E.Context())
        imported.assert_not_called()

    def test_auto_run_persists_proof_and_never_publishes(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def rendered(edit, context):
            folder = E.state_root() / 'exports' / context.project['id']
            folder.mkdir(parents=True, exist_ok=True)
            video = folder / 'fixture.mp4'
            srt = folder / 'fixture.srt'
            receipt_path = folder / 'fixture.json'
            video.write_bytes(b'video fixture')
            srt.write_text('fixture', encoding='utf-8')
            receipt_path.write_text(json.dumps({'output_sha256': {str(video): 'b' * 64}}), encoding='utf-8')
            context.outputs.extend([str(video), str(srt), str(receipt_path)])

        def accepted(source, *args, **kwargs):
            self.assertEqual(args[0], 1)
            candidate = source['candidates'][0]
            return [dict(candidate, reason='Complete story with setup and payoff.',
                         semantic_review=semantic_proof_for(source, candidate))]

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value={
                    'analysis_version': 'test', 'scene_status': 'ok', 'audio_status': 'ok',
                    'visual_status': 'ok', 'scene_cuts': [], 'audio_peaks': [],
                    'visual_samples': signal_fixture()['visual_samples'],
                    'provenance': {'remote_or_paid_calls': False},
                    'measurements': {'scene_cuts': {'kind': 'measured'}},
                }) as analyze, \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted), \
                mock.patch.object(E, 'render', side_effect=rendered), \
                mock.patch.object(E, 'verify_output_receipts', return_value=[str(E.state_root() / 'exports' / ('a' * 64) / 'fixture.mp4')]):
            P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                         'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        project = E.load_project(ctx.project_path)
        pipeline = project['pipeline']
        self.assertEqual(pipeline['state'], 'complete')
        self.assertEqual((pipeline['min_seconds'], pipeline['max_seconds']), (3.0, 60.0))
        self.assertFalse(pipeline['publication']['requested'])
        self.assertFalse(pipeline['publication']['approved'])
        self.assertTrue(any(row['name'] == 'editorial_model' and row['status'] == 'passed'
                            for row in pipeline['stages']))
        proof = json.loads(Path(pipeline['proof_path']).read_text(encoding='utf-8'))
        self.assertEqual(proof['state'], 'complete')
        self.assertEqual(proof['publication']['requested'], False)
        self.assertEqual(proof['event_completeness']['review'], 'accepted_by_local_semantic_model')
        self.assertEqual(proof['event_completeness']['semantic_review']['language'], 'en')
        self.assertEqual(proof['event_completeness']['semantic_review']['ground_truth'], 'not_human_verified')
        self.assertEqual(proof['signal_provenance']['analysis_version'], 'test')
        analyze.assert_called_once()
        edit = next(iter(project['edits'].values()))
        self.assertTrue(edit['caption_proof']['ok'])
        self.assertGreaterEqual(edit['end'] - edit['start'], 3)
        self.assertLessEqual(edit['end'] - edit['start'], 60)

    def test_equivalent_language_aliases_keep_valid_semantic_proof(self):
        ctx = E.Context()
        ctx.project = project_fixture()
        segments = ctx.project['transcript']['segments'][1:5]
        candidate = {'id': 'alias', 'start': segments[0]['start'], 'end': segments[-1]['end'],
                     'title': 'Complete event'}
        candidate['semantic_review'] = semantic_proof_for(ctx.project, candidate, language='en-US')
        ctx.project['candidates'] = [candidate]
        self.assertTrue(P._semantic_review_valid(ctx.project, candidate))
        candidate['semantic_review'] = semantic_proof_for(ctx.project, candidate, language='en-GB')
        self.assertTrue(P._semantic_review_valid(ctx.project, candidate))
        candidate['semantic_review'] = semantic_proof_for(ctx.project, candidate, language='ar')
        self.assertFalse(P._semantic_review_valid(ctx.project, candidate))

    def test_missing_visual_analysis_cannot_automatically_render(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value={
                    'visual_status': 'unavailable', 'visual_samples': [],
                    'visual_measurement': {'status': 'unavailable', 'reason': 'No cached CLIP model'},
                }), \
                mock.patch('clip_ranker.review_candidates') as review, \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'Visual analysis is unavailable'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        review.assert_not_called()
        render.assert_not_called()

    def test_unproven_transcription_confidence_cannot_automatically_render(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def accepted(source, *args, **kwargs):
            candidate = source['candidates'][0]
            proof = semantic_proof_for(source, candidate)
            proof['transcript_quality']['accepted'] = False
            return [dict(candidate, semantic_review=proof)]

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted), \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'transcription confidence'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        render.assert_not_called()

    def test_missing_grounded_excerpts_cannot_automatically_render(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def accepted(source, *args, **kwargs):
            candidate = source['candidates'][0]
            proof = semantic_proof_for(source, candidate)
            del proof['source_summary_quotes']
            return [dict(candidate, semantic_review=proof)]

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted), \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'Semantic review lacks verified language'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        render.assert_not_called()

    def test_fabricated_grounded_excerpts_cannot_automatically_render(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def accepted(source, *args, **kwargs):
            candidate = source['candidates'][0]
            proof = semantic_proof_for(source, candidate)
            proof['opening_evidence'] = 'An invented opening not spoken.'
            proof['source_summary_quotes'][0] = proof['opening_evidence']
            return [dict(candidate, semantic_review=proof)]

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted), \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'Semantic review lacks verified language'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        render.assert_not_called()

    def test_unreviewed_event_cannot_automatically_render(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', return_value=[]), \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'automatic export refused'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        render.assert_not_called()

    def test_unverified_action_reaction_cannot_automatically_render(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def accepted_action(source, *args, **kwargs):
            candidate = dict(source['candidates'][0])
            candidate['features'] = {**candidate.get('features', {}), 'visual_action_similarity': 0.91}
            candidate['measurement'] = {**candidate.get('measurement', {}),
                                        'reaction': 'confirmed_by_visual_model'}
            candidate['semantic_review'] = semantic_proof_for(source, candidate)
            return [candidate]

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted_action), \
                mock.patch('clip_signals.verify_action_event', return_value={
                    'accepted': False, 'status': 'unavailable', 'frame_count': 0,
                    'reason': 'No accepted local VLM evidence',
                }) as verifier, \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'payoff and reaction'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        verifier.assert_called_once()
        render.assert_not_called()

    def test_vlm_verified_action_and_reaction_can_render_locally(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def accepted_action(source, *args, **kwargs):
            candidate = dict(source['candidates'][0])
            candidate['features'] = {**candidate.get('features', {}), 'visual_action_similarity': 0.91}
            candidate['semantic_review'] = semantic_proof_for(source, candidate)
            return [candidate]

        def verified(project, candidate, *args, **kwargs):
            return {'accepted': True, 'status': 'ok', 'candidate_id': candidate['id'],
                    'action_completed': True, 'reaction_visible': True, 'frame_count': 3,
                    'model_id': 'HuggingFaceTB/SmolVLM-500M-Instruct', 'device': 'cuda',
                    'ground_truth': 'not_human_verified',
                    'reason': 'Local VLM explicitly confirmed completed action and visible reaction'}

        def rendered(edit, context):
            folder = E.state_root() / 'exports' / context.project['id']
            folder.mkdir(parents=True, exist_ok=True)
            video = folder / 'fixture.mp4'
            srt = folder / 'fixture.srt'
            receipt_path = folder / 'fixture.json'
            video.write_bytes(b'video fixture')
            srt.write_text('fixture', encoding='utf-8')
            receipt_path.write_text(json.dumps({'output_sha256': {str(video): 'b' * 64}}), encoding='utf-8')
            context.outputs.extend([str(video), str(srt), str(receipt_path)])

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', side_effect=accepted_action), \
                mock.patch('clip_signals.verify_action_event', side_effect=verified) as verifier, \
                mock.patch.object(E, 'render', side_effect=rendered), \
                mock.patch.object(E, 'verify_output_receipts', return_value=[str(E.state_root() / 'exports' / ('a' * 64) / 'fixture.mp4')]):
            P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                         'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        verifier.assert_called_once()
        project = E.load_project(ctx.project_path)
        self.assertEqual(project['pipeline']['state'], 'complete')
        self.assertTrue(project['pipeline']['visual_event_verification']['accepted'])
        self.assertEqual(project['pipeline']['event_completeness']['reaction'], 'supported_by_local_vlm')
        self.assertTrue(any(row['name'] == 'visual_verifier' and row['status'] == 'passed'
                            for row in project['pipeline']['stages']))
        proof = json.loads(Path(project['pipeline']['proof_path']).read_text(encoding='utf-8'))
        self.assertTrue(proof['visual_event_verification']['accepted'])
        self.assertFalse(proof['publication']['approved'])

    def test_incomplete_legacy_run_cannot_skip_current_selection_checks(self):
        ctx = E.Context()
        ctx.project = project_fixture()
        P.start_run(ctx.project)
        ctx.project['pipeline']['state'] = 'complete'
        segments = ctx.project['transcript']['segments'][1:5]
        candidate = {'id': 'resume', 'start': segments[0]['start'], 'end': segments[-1]['end'],
                     'title': 'Complete event'}
        receipt_path = Path(self.temporary.name) / 'resume-receipt.json'
        receipt = {'edit': {'candidate_id': candidate['id'],
                            'start': candidate['start'], 'end': candidate['end']}}
        receipt_path.write_text(json.dumps(receipt), encoding='utf-8')
        ctx.project['pipeline']['outputs'] = [str(receipt_path)]
        ctx.project['pipeline']['selected_candidate_id'] = candidate['id']
        with mock.patch.object(E, 'verify_output_receipts', return_value=['fixture.mp4']), \
                mock.patch.object(E, 'render') as render:
            self.assertFalse(P._resume_complete(ctx, model='base'))
            self.assertFalse(P._resume_complete(ctx, language='ar'))
            ctx.project['candidates'] = [candidate]
            proof = semantic_proof_for(ctx.project, candidate)
            ctx.project['pipeline']['event_completeness'] = {
                'candidate_id': candidate['id'], 'semantic_review': proof}
            candidate['semantic_review'] = proof
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en', count=2))
            del candidate['semantic_review']
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en'))
            candidate['semantic_review'] = dict(proof, source_summary_quotes=['Invented words that were never spoken.'])
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en'))
            candidate['semantic_review'] = proof
            receipt['edit']['candidate_id'] = 'another-candidate'
            receipt_path.write_text(json.dumps(receipt), encoding='utf-8')
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en'))
            receipt['edit']['candidate_id'] = candidate['id']
            receipt_path.write_text(json.dumps(receipt), encoding='utf-8')
            ctx.project['pipeline']['selected_candidate_id'] = 'another-candidate'
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en'))
            ctx.project['pipeline']['selected_candidate_id'] = candidate['id']
            ctx.project['transcript']['source_id'] = 'b' * 64
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en'))
            ctx.project['transcript']['source_id'] = ctx.project['id']
            self.assertFalse(P._resume_complete(ctx, model='tiny', language='en'))
        render.assert_not_called()
        self.assertEqual(ctx.outputs, [])

    def test_foreign_source_transcript_forces_transcription(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project['transcript']['source_id'] = 'b' * 64
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def transcribed(params, context):
            context.project['transcript']['source_id'] = context.project['id']
            context.save()

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch.object(E, 'transcribe', side_effect=transcribed) as transcribe, \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', return_value=[]), \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'automatic export refused'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'min_seconds': 3, 'max_seconds': 60, 'count': 1}, ctx)
        transcribe.assert_called_once()
        render.assert_not_called()

    def test_requested_model_change_forces_transcription_instead_of_reusing_old_story(self):
        ctx = E.Context()

        def imported(params, context):
            context.project = project_fixture()
            context.project_path = str(E.state_root() / 'projects' / (context.project['id'] + '.json'))
            context.save()

        def transcribed(params, context):
            self.assertEqual(params['model'], 'base')
            context.project['transcript']['model'] = 'base'
            context.project['transcript']['requested_language'] = 'ar'
            context.save()

        with mock.patch.object(E, 'import_source', side_effect=imported), \
                mock.patch.object(E, 'transcribe', side_effect=transcribed) as transcribe, \
                mock.patch('clip_signals.analyze', return_value=signal_fixture()), \
                mock.patch('clip_ranker.review_candidates', return_value=[]), \
                mock.patch.object(E, 'render') as render:
            with self.assertRaisesRegex(E.ClipError, 'automatic export refused'):
                P.auto_clip({'source': 'fixture', 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                             'model': 'base', 'language': 'ar', 'min_seconds': 3,
                             'max_seconds': 60, 'count': 1}, ctx)
        transcribe.assert_called_once()
        render.assert_not_called()


class MultiClipRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-multiclip-test-')
        self.addCleanup(self.temporary.cleanup)
        env = mock.patch.dict(os.environ, {'JOJO_STATE_DIR': self.temporary.name, 'JOJO_TEST': '1'})
        env.start()
        self.addCleanup(env.stop)
        preflight = mock.patch.object(P, 'preflight', return_value={'ok': True, 'checks': [], 'blockers': []})
        preflight.start()
        self.addCleanup(preflight.stop)
        self.params = {'source': 'fixture', 'count': 3, 'model': 'tiny', 'language': 'en',
                       'min_seconds': 3, 'max_seconds': 60, 'layout': 'portrait-fit'}
        self.renders = []
        self.peaks = []
        project = project_fixture()
        for index in range(3):
            segments = project['transcript']['segments'][index * 4:index * 4 + 4]
            self.peaks.append({'id': 'event-' + str(index), 'title': segments[0]['text'],
                               'start': segments[0]['start'], 'end': segments[-1]['end'],
                               'reason': 'Complete test event', 'features': {}, 'measurement': {}})
        for target, effect in ((E, ('import_source', self.imported)),
                               (E, ('select_event_candidates', lambda *a: copy.deepcopy(self.peaks))),
                               (E, ('render', self.rendered))):
            patch = mock.patch.object(target, effect[0], side_effect=effect[1])
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch('clip_signals.analyze', return_value=signal_fixture())
        self.analyze = patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch('clip_ranker.review_candidates', side_effect=self.accepted)
        self.review = patch.start()
        self.addCleanup(patch.stop)

    def imported(self, params, ctx):
        ctx.project = project_fixture()
        source = Path(self.temporary.name) / 'source.mp4'
        source.write_bytes(b'isolated source fixture ' + uuid.uuid4().hex.encode('ascii'))
        ctx.project['source'] = str(source)
        ctx.project['id'] = E.file_digest(source)
        ctx.project['transcript']['source_id'] = ctx.project['id']
        ctx.save()

    def accepted(self, project, count, *args):
        return [dict(item, semantic_review=semantic_proof_for(project, item))
                for item in project['candidates'][:count]]

    def rendered(self, edit, ctx):
        self.renders.append(edit['candidate_id'])
        folder = E.state_root() / 'exports' / ctx.project['id']
        folder.mkdir(parents=True, exist_ok=True)
        name = uuid.uuid4().hex
        video, srt, sidecar = [folder / (name + suffix) for suffix in ('.mp4', '.srt', '.json')]
        video.write_bytes(b'isolated export fixture, no FFmpeg was run')
        srt.write_text('isolated caption fixture', encoding='utf-8')
        duration = edit['end'] - edit['start']
        width, height = E.dimensions(ctx.project, edit, False)
        receipt = {'v': 1, 'status': 'exported', 'created_at': 1.0,
                   'source_id': ctx.project['id'], 'source': ctx.project['source'],
                   'rights': copy.deepcopy(ctx.project['rights']), 'edit': copy.deepcopy(edit),
                   'source_offsets': {'start': edit['start'], 'end': edit['end']},
                   'checks': {'full_decode': True, 'duration': duration, 'expected_duration': duration,
                              'duration_tolerance': .15, 'width': width, 'height': height,
                              'has_audio': True, 'frames': round(duration * 30), 'bytes': video.stat().st_size},
                   'files': [str(video), str(srt), str(sidecar)],
                   'output_sha256': {str(video): E.file_digest(video), str(srt): E.file_digest(srt)}}
        E.atomic_json(sidecar, receipt)
        ctx.project['exports'].append(receipt)
        ctx.save()
        ctx.outputs.extend(receipt['files'])

    def resume(self, first, **overrides):
        ctx = E.Context()
        E.dispatch('auto_clip', {**self.params, 'project_path': first.project_path, **overrides}, ctx)
        return ctx

    def test_three_events_create_three_verified_exports(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        self.assertEqual(self.renders, ['event-0', 'event-1', 'event-2'])
        self.assertEqual(len(E.verify_output_receipts(ctx.outputs, 'export', ctx.project)), 3)
        self.assertEqual(ctx.project['pipeline']['completed_count'], 3)
        self.assertEqual(ctx.project['pipeline']['selected_candidate_ids'], self.renders)
        self.assertFalse(ctx.project['pipeline']['publication']['requested'])

    def test_fewer_defensible_events_are_not_padded(self):
        self.peaks = self.peaks[:1]
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        self.assertEqual(self.renders, ['event-0'])
        self.assertEqual(ctx.project['pipeline']['completed_count'], 1)
        self.assertEqual(ctx.project['pipeline']['requested_count'], 3)

    def test_resume_after_failure_or_cancel_keeps_first_export(self):
        for exception in (E.ClipError('simulated interruption'), E.Cancelled('simulated stop')):
            with self.subTest(exception=type(exception).__name__):
                self.renders.clear()
                self.review.reset_mock()
                ctx = E.Context()

                def interrupted(edit, context):
                    if edit['candidate_id'] == 'event-1':
                        raise exception
                    self.rendered(edit, context)

                with mock.patch.object(E, 'render', side_effect=interrupted):
                    with self.assertRaises(type(exception)):
                        E.dispatch('auto_clip', self.params, ctx)
                saved = E.load_project(ctx.project_path)
                self.assertEqual(saved['pipeline']['state'], 'parked')
                self.assertEqual(len(saved['exports']), 1)
                first_files = list(saved['exports'][0]['files'])
                original_bytes = [Path(path).read_bytes() for path in first_files]
                resumed = self.resume(ctx)
                self.assertEqual(self.renders, ['event-0', 'event-1', 'event-2'])
                self.assertEqual(len(resumed.project['exports']), 3)
                self.assertEqual(len(E.verify_output_receipts(resumed.outputs, 'export', resumed.project)), 3)
                self.assertTrue(set(first_files).issubset(resumed.outputs))
                self.assertEqual(original_bytes, [Path(path).read_bytes() for path in first_files])
                self.review.assert_called_once()

    def test_complete_resume_avoids_model_review_and_render(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        self.renders.clear()
        self.review.reset_mock()
        self.analyze.reset_mock()
        resumed = self.resume(ctx)
        self.assertEqual(resumed.outputs, ctx.outputs)
        self.assertEqual(self.renders, [])
        self.review.assert_not_called()
        self.analyze.assert_not_called()

    def test_changed_caption_bytes_regenerate_only_affected_export(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        Path(ctx.project['exports'][1]['files'][1]).write_text('changed captions', encoding='utf-8')
        self.renders.clear()
        resumed = self.resume(ctx)
        self.assertEqual(self.renders, ['event-1'])
        self.assertEqual(len(E.verify_output_receipts(resumed.outputs, 'export', resumed.project)), 3)

    def test_changed_sidecar_cannot_reuse_registered_export(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        receipt = copy.deepcopy(ctx.project['exports'][0])
        receipt['edit']['title'] = 'Different title'
        E.atomic_json(receipt['files'][2], receipt)
        self.renders.clear()
        self.resume(ctx)
        self.assertEqual(self.renders, ['event-0'])

    def test_changed_layout_and_font_are_used_in_caption_proof_and_exports(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        self.renders.clear()
        with mock.patch.object(E, 'validate_caption_proof', wraps=E.validate_caption_proof) as proof:
            resumed = self.resume(ctx, layout='square-fit', font_size=40)
        self.assertEqual(self.renders, ['event-0', 'event-1', 'event-2'])
        for call in proof.call_args_list:
            self.assertEqual(call.kwargs, {'layout': 'square-fit', 'font_size': 40})
        self.assertTrue(all(edit['layout'] == 'square-fit' and edit['font_size'] == 40
                            for edit in resumed.project['edits'].values()))

    def test_changed_source_is_refused_before_render_or_review(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        Path(ctx.project['source']).write_bytes(b'changed source')
        self.renders.clear()
        self.review.reset_mock()
        with self.assertRaises(E.ClipError):
            self.resume(ctx)
        self.assertEqual(self.renders, [])
        self.review.assert_not_called()

    def test_owner_edit_is_not_overwritten_or_reused_as_old_output(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        ctx.project['edits']['event-0']['title'] = 'Owner edited title'
        ctx.save()
        self.renders.clear()
        with self.assertRaisesRegex(E.ClipError, 'was edited'):
            self.resume(ctx)
        self.assertEqual(self.renders, [])
        self.assertEqual(E.load_project(ctx.project_path)['edits']['event-0']['title'], 'Owner edited title')

    def test_fresh_same_id_review_replaces_stale_evidence(self):
        ctx = E.Context()
        E.dispatch('auto_clip', self.params, ctx)
        ctx.project['candidates'][0]['semantic_review']['meaning'] = 'Stale summary no longer used.'
        ctx.save()
        self.renders.clear()
        self.review.reset_mock()
        resumed = self.resume(ctx)
        self.review.assert_called_once()
        current = next(item for item in resumed.project['candidates'] if item['id'] == 'event-0')
        self.assertNotEqual(current['semantic_review']['meaning'], 'Stale summary no longer used.')
        self.assertEqual(self.renders, [])

    def test_overlapping_reviews_are_refused_before_render(self):
        self.peaks[1]['start'] = self.peaks[0]['start']
        ctx = E.Context()
        with self.assertRaisesRegex(E.ClipError, 'overlap'):
            E.dispatch('auto_clip', self.params, ctx)
        self.assertEqual(self.renders, [])


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-preflight-')
        self.addCleanup(self.temporary.cleanup)
        env = mock.patch.dict(os.environ, {'JOJO_STATE_DIR': self.temporary.name, 'JOJO_TEST': '1'})
        env.start()
        self.addCleanup(env.stop)
        self.source = Path(self.temporary.name) / 'source.mp4'
        self.source.write_bytes(b'preflight fixture, no media analysis')
        self.params = {'source': str(self.source), 'rights': {'basis': 'owned', 'note': 'Fixture owner'},
                       'model': 'tiny', 'language': 'en'}

        class Repo:
            repo_id = 'openai/clip-vit-base-patch32'

        class Cache:
            def __init__(self, *repos):
                self.repos = frozenset(repos)

        self.Repo = Repo
        self.Cache = Cache

    def test_ready_local_preflight_checks_without_network_download_or_render(self):
        def cached_model(model, local_files_only=False):
            self.assertTrue(local_files_only)
            return str(self.source)

        with mock.patch.object(E, 'executable', return_value='ffmpeg'), \
                mock.patch('faster_whisper.utils.download_model', side_effect=cached_model), \
                mock.patch('huggingface_hub.scan_cache_dir', return_value=self.Cache(self.Repo())), \
                mock.patch('clip_ranker._host', return_value='http://127.0.0.1:11434'), \
                mock.patch('clip_ranker.installed_review_models', return_value=[{'name': 'qwen3:4b', 'size': 2500000000}]), \
                mock.patch.object(E, 'require_space') as space:
            result = P.preflight(self.params)
        space.assert_called_once()
        self.assertTrue(result['ok'], result)
        self.assertEqual({item['name'] for item in result['checks']},
                         {'Rights', 'Source', 'Disk access', 'Disk space', '480p download ceiling',
                          'Media tools', 'Transcription model', 'Language', 'Visual model', 'Semantic model service'})

    def test_missing_rights_or_cached_model_blocks_before_source_import(self):
        with mock.patch.object(E, 'executable', return_value='ffmpeg'), \
                mock.patch('faster_whisper.utils.download_model', side_effect=OSError('not cached')), \
                mock.patch('huggingface_hub.scan_cache_dir', return_value=self.Cache()), \
                mock.patch('clip_ranker._host', return_value='http://127.0.0.1:11434'), \
                mock.patch('clip_ranker.installed_review_models', return_value=[{'name': 'qwen3:4b', 'size': 2500000000}]), \
                mock.patch.object(E, 'import_source') as imported:
            blocked = P.preflight({**self.params, 'rights': {}})
            self.assertFalse(blocked['ok'])
            self.assertIn('Rights', blocked['blockers'])
            self.assertIn('Transcription model', blocked['blockers'])
            with self.assertRaisesRegex(E.ClipError, 'Preflight blocked'):
                P.auto_clip({**self.params, 'rights': {}}, E.Context())
            imported.assert_not_called()

    def test_a_saved_project_supplies_its_own_rights_to_preflight(self):
        path = E.save_project(project_fixture())
        with contextlib.ExitStack() as stack:
            for patcher in self.ready_checks():
                stack.enter_context(patcher)
            stack.enter_context(mock.patch.object(E, 'require_space'))
            result = P.preflight({'project_path': path, 'model': 'tiny', 'language': 'en'})
        rights = next(item for item in result['checks'] if item['name'] == 'Rights')
        self.assertEqual(rights['status'], 'ready', rights)
        self.assertNotIn('Rights', result['blockers'])

    def test_an_unreachable_review_service_blocks_before_transcription(self):
        with contextlib.ExitStack() as stack:
            for patcher in self.ready_checks():
                stack.enter_context(patcher)
            stack.enter_context(mock.patch.object(E, 'require_space'))
            stack.enter_context(mock.patch('clip_ranker.installed_review_models',
                                           side_effect=OSError('connection refused')))
            result = P.preflight(self.params)
        self.assertFalse(result['ok'])
        self.assertIn('Semantic model service', result['blockers'])

    def test_the_cache_fixture_matches_the_installed_huggingface_hub_shape(self):
        import dataclasses
        from huggingface_hub import scan_cache_dir
        info = scan_cache_dir()
        self.assertIn('repos', {field.name for field in dataclasses.fields(info)})
        self.assertIsInstance(info.repos, frozenset)
        for repo in info.repos:
            self.assertIn('repo_id', {field.name for field in dataclasses.fields(repo)})
            break

    def publish_params(self, **overrides):
        channel = 'UC' + 'R' * 22
        base = {**self.params, 'publish': True, 'destinations': ['youtube'],
                'youtube_channel_id': channel,
                'publication_policy': {'authorized': True, 'scope': 'publish_auto_clips',
                                       'actor': 'fixture owner', 'channel_id': channel,
                                       'source_sha256': 'a' * 64}}
        return {**base, **overrides}

    def ready_checks(self):
        return (mock.patch.object(E, 'executable', return_value='ffmpeg'),
                mock.patch('faster_whisper.utils.download_model', return_value=str(self.source)),
                mock.patch('huggingface_hub.scan_cache_dir', return_value=self.Cache(self.Repo())),
                mock.patch('clip_ranker._host', return_value='http://127.0.0.1:11434'),
                mock.patch('clip_ranker.installed_review_models', return_value=[{'name': 'qwen3:4b', 'size': 2500000000}]))

    def test_publish_destination_is_blocked_without_policy_channel_or_login(self):
        channel = 'UC' + 'R' * 22
        token = Path(self.temporary.name) / 'absent-token.json'
        for label, params in (
                ('no channel', {**self.params, 'destinations': ['youtube']}),
                ('no policy', self.publish_params(publication_policy=None)),
                ('wrong channel', self.publish_params(youtube_channel_id='UC' + 'X' * 22)),
                ('instagram', self.publish_params(destinations=['instagram']))):
            with contextlib.ExitStack() as stack:
                for patcher in self.ready_checks():
                    stack.enter_context(patcher)
                stack.enter_context(mock.patch.dict(os.environ, {'YOUTUBE_CHANNEL_ID': channel}))
                stack.enter_context(mock.patch('upload_engine.TOKEN_FILE', str(token)))
                result = P.preflight(params)
            self.assertIn('Publication', result['blockers'], label)
            with self.assertRaisesRegex(E.ClipError, 'Preflight blocked'):
                P.auto_clip({**params, 'min_seconds': 3, 'max_seconds': 60, 'count': 1}, E.Context())

    def test_signed_policy_configured_channel_and_saved_login_pass(self):
        token = Path(self.temporary.name) / 'token.json'
        token.write_bytes(b'{}')
        with contextlib.ExitStack() as live:
            for patcher in self.ready_checks():
                live.enter_context(patcher)
            live.enter_context(mock.patch.dict(os.environ, {'YOUTUBE_CHANNEL_ID': 'UC' + 'R' * 22}))
            live.enter_context(mock.patch('upload_engine.TOKEN_FILE', str(token)))
            result = P.preflight(self.publish_params())
        self.assertNotIn('Publication', result['blockers'], result)

    def test_publication_checks_do_not_open_a_network_connection(self):
        token = Path(self.temporary.name) / 'token.json'
        token.write_bytes(b'{}')
        with contextlib.ExitStack() as live:
            for patcher in self.ready_checks():
                live.enter_context(patcher)
            live.enter_context(mock.patch.dict(os.environ, {'YOUTUBE_CHANNEL_ID': 'UC' + 'R' * 22}))
            live.enter_context(mock.patch('upload_engine.TOKEN_FILE', str(token)))
            live.enter_context(mock.patch.object(socket.socket, 'connect',
                                                 side_effect=AssertionError('Network forbidden')))
            P.preflight(self.publish_params())


class AutoClipPublicationTests(unittest.TestCase):
    CHANNEL = 'UC' + 'P' * 22

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-auto-publish-')
        self.addCleanup(self.temporary.cleanup)
        env = mock.patch.dict(os.environ, {'JOJO_STATE_DIR': self.temporary.name, 'JOJO_TEST': '1',
                                           'YOUTUBE_CHANNEL_ID': self.CHANNEL})
        env.start()
        self.addCleanup(env.stop)
        network = mock.patch.object(socket.socket, 'connect',
                                    side_effect=AssertionError('Network forbidden in tests'))
        network.start()
        self.addCleanup(network.stop)
        from test_clip_publisher import verified_export
        self.source, self.source_hash, self.export, self.export_hash = verified_export(
            self.temporary.name, source_bytes=b'published source fixture ' + uuid.uuid4().hex.encode())
        self.ctx = E.Context()
        self.ctx.project_path = str(E.state_root() / 'projects' / (self.source_hash + '.json'))
        self.ctx.project = E.load_project(self.ctx.project_path)
        self.ctx.project_revision = self.ctx.project['revision']
        P.start_run(self.ctx.project, 3, 60, 1)
        self.ctx.project['pipeline']['state'] = 'complete'
        self.ctx.project['pipeline']['outputs'] = [str(self.export)]
        self.ctx.project['pipeline']['completed_count'] = 1
        self.ctx.save()
        self.calls = []
        service = mock.patch('upload_engine.get_authenticated_service', return_value='fake-service')
        service.start()
        self.addCleanup(service.stop)
        upload = mock.patch('upload_engine.upload_video', side_effect=self.fake_upload)
        upload.start()
        self.addCleanup(upload.stop)

    def fake_upload(self, youtube, file_path, title, description, **kwargs):
        self.calls.append({'path': file_path, 'title': title, 'description': description,
                           'claim': kwargs.get('publication_claim')})
        return 'yt-offline-%d' % len(self.calls)

    def params(self, **overrides):
        base = {'publish': True, 'youtube_channel_id': self.CHANNEL,
                'publication_policy': {'authorized': True, 'scope': 'publish_auto_clips',
                                       'actor': 'fixture owner', 'channel_id': self.CHANNEL,
                                       'source_sha256': self.source_hash,
                                       'authorized_at': '2026-12-06T00:00:00+00:00'}}
        return {**base, **overrides}

    def test_signed_policy_uploads_the_verified_export_and_records_the_platform_id(self):
        record = P._publish_run(self.params(), self.ctx, [str(self.export)])
        self.assertEqual([row['path'] for row in self.calls], [str(self.export)])
        claim = self.calls[0]['claim']
        self.assertTrue(claim and claim.get('claimed'))
        self.assertEqual(claim.get('channel_id'), self.CHANNEL)
        self.assertIn('Export SHA256', self.calls[0]['description'])
        row = record['results'][0]['destinations'][0]
        self.assertEqual(row['status'], 'published')
        self.assertEqual(row['platform_id'], 'yt-offline-1')
        self.assertTrue(record['approved'])
        self.assertEqual(record['channel_id'], self.CHANNEL)
        saved = E.load_project(self.ctx.project_path)['pipeline']['publication']
        self.assertEqual(saved['results'][0]['destinations'][0]['platform_id'], 'yt-offline-1')
        stages = E.load_project(self.ctx.project_path)['pipeline']['stages']
        self.assertTrue(any(item['name'] == 'publication' and item['status'] == 'passed'
                            for item in stages))

    def test_second_run_reports_the_durable_proof_without_uploading_again(self):
        P._publish_run(self.params(), self.ctx, [str(self.export)])
        again = P._publish_run(self.params(), self.ctx, [str(self.export)])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(again['results'][0]['destinations'][0]['status'], 'published')
        self.assertEqual(again['results'][0]['destinations'][0]['platform_id'], 'yt-offline-1')

    def test_unsigned_or_foreign_policy_is_refused_before_the_login_call(self):
        signed = self.params()['publication_policy']
        cases = {'no policy': self.params(publication_policy=None),
                 'foreign source': self.params(publication_policy={**signed, 'source_sha256': 'f' * 64}),
                 'foreign channel': self.params(youtube_channel_id='UC' + 'X' * 22)}
        for label, params in cases.items():
            with self.subTest(case=label):
                record = P._publish_run(params, self.ctx, [str(self.export)])
                self.assertFalse(record['approved'])
                self.assertIn('Publication refused', record['reason'])
        self.assertEqual(self.calls, [])

    def test_instagram_destination_is_refused_without_touching_youtube(self):
        record = P._publish_run(self.params(destinations=['instagram']), self.ctx, [str(self.export)])
        self.assertEqual(record['destinations'], ['instagram'])
        self.assertIn('Instagram', record['reason'])
        self.assertEqual(self.calls, [])

    def test_local_run_records_that_nothing_was_published(self):
        record = P._publish_run({'publish': False}, self.ctx, [str(self.export)])
        self.assertFalse(record['requested'])
        self.assertEqual(record['reason'], 'Local auto-clip run; publication was not requested')
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
