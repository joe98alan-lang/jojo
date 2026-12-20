import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if os.environ.get("JOJO_TEST") == "1" and os.environ.get("JOJO_MEDIA_TESTS") != "1":
    print("SKIP-media: synthetic video tests require JOJO_MEDIA_TESTS=1")
    raise SystemExit(3)


def ffmpeg(*args):
    return subprocess.run([shutil.which('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', *map(str, args)],
                          capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


class ClipEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.TemporaryDirectory(prefix='jojo-clip-media-')
        cls.source = Path(cls.media.name) / 'speaking-tone.mp4'
        result = ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=320x240:rate=10',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000',
                        '-t', '8', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
                        '-c:a', 'aac', '-b:a', '96k', '-shortest', cls.source)
        if result.returncode:
            raise RuntimeError(result.stderr.decode('utf-8', 'replace'))

    @classmethod
    def tearDownClass(cls):
        cls.media.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-clip-state-')
        self.old_state = os.environ.get('JOJO_STATE_DIR')
        self.old_test = os.environ.get('JOJO_TEST')
        os.environ['JOJO_STATE_DIR'] = self.temporary.name
        os.environ['JOJO_TEST'] = '1'
        import clip_engine as engine
        self.E = engine

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop('JOJO_STATE_DIR', None)
        else:
            os.environ['JOJO_STATE_DIR'] = self.old_state
        if self.old_test is None:
            os.environ.pop('JOJO_TEST', None)
        else:
            os.environ['JOJO_TEST'] = self.old_test
        self.temporary.cleanup()

    def rights(self, note='Owner test record'):
        return {'basis': 'owned', 'note': note}

    def imported(self):
        ctx = self.E.dispatch('import', {'source': str(self.source), 'rights': self.rights()})
        return ctx.project, ctx.project_path

    def candidate(self, project, cid='cut-one', start=0.8, end=3.8):
        item = {'id': cid, 'title': 'Synthetic excerpt', 'start': start, 'end': end,
                'reason': 'Manual test selection'}
        project['candidates'].append(item)
        return item

    def edit(self, cid='cut-one', start=0.8, end=3.8, approved=True, captions=True):
        return {'candidate_id': cid, 'start': start, 'end': end, 'title': 'Synthetic excerpt',
                'layout': 'portrait-fit', 'crop_x': 0.5, 'captions': captions,
                'caption_segments': ([{'start': start + 0.2, 'end': end - 0.2, 'text': 'Synthetic caption'}]
                                     if captions else []),
                'font_size': 48, 'approved': approved, 'selected': True}

    def test_rights_import_resume_and_source_integrity(self):
        with self.assertRaises(self.E.ClipError):
            self.E.dispatch('import', {'source': str(self.source), 'rights': {'basis': 'owned', 'note': ''}})
        request = self.E.create_job('import', {'source': str(self.source), 'rights': self.rights()})
        self.assertEqual(self.E.execute_job(request), 0)
        result = json.loads((Path(request).parent / 'result.json').read_text(encoding='utf-8'))
        self.assertTrue(result['ok'])
        project = self.E.load_project(result['project_path'])
        self.assertEqual(project['id'], hashlib.sha256(self.source.read_bytes()).hexdigest())
        self.assertEqual(project['duration'], 8.0)
        again = self.E.dispatch('import', {'source': str(self.source), 'rights': self.rights()})
        self.assertEqual(again.project['id'], project['id'])
        with self.assertRaises(self.E.ClipError):
            self.E.dispatch('import', {'source': str(self.source), 'rights': self.rights('Different record')})
        mutable = Path(self.temporary.name) / 'mutable.mp4'
        shutil.copy2(self.source, mutable)
        with mutable.open('ab') as stream:
            stream.write(b'unique before import')
        changed = self.E.dispatch('import', {'source': str(mutable), 'rights': self.rights()}).project
        with mutable.open('ab') as stream:
            stream.write(b'changed after import')
        with self.assertRaises(self.E.ClipError):
            self.E.attach_project({'project_path': self.E.save_project(changed)}, self.E.Context(), True)

    def test_a_link_already_on_disk_is_reused_without_downloading_again(self):
        project, path = self.imported()
        url = 'https://example.com/already-fetched'
        project['url'] = url
        self.E.save_project(project)
        with mock.patch.object(self.E, 'safe_public_url', side_effect=lambda value: value), \
                mock.patch.object(self.E, 'download_source', side_effect=AssertionError('downloaded twice')):
            again = self.E.dispatch('import', {'source': url, 'rights': self.rights()})
            self.assertEqual(again.project['id'], project['id'])
            self.assertEqual(again.project_path, path)
            with self.assertRaises(self.E.ClipError) as caught:
                self.E.dispatch('import', {'source': url, 'rights': self.rights('Another record')})
            self.assertIn(self.E.RIGHTS_CONFLICT, str(caught.exception))
            kept = self.E.dispatch('import', {'source': url, 'rights': self.rights('Another record'),
                                              'rights_decision': 'keep_saved'})
            self.assertEqual(kept.project['rights'], self.rights())
            self.assertEqual(kept.project.get('rights_history', []), [])
            replaced = self.E.dispatch('import', {'source': url, 'rights': {'basis': 'licensed', 'note': 'Licence 42'},
                                                  'rights_decision': 'update_saved'})
        self.assertEqual(replaced.project['rights'], {'basis': 'licensed', 'note': 'Licence 42'})
        history = replaced.project['rights_history']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['basis'], 'owned')
        self.assertEqual(history[0]['note'], self.rights()['note'])
        self.assertTrue(history[0]['replaced_at'])
        self.assertEqual(self.E.load_project(path)['rights']['basis'], 'licensed')

    def test_a_superseded_rights_record_must_stay_auditable(self):
        project, path = self.imported()
        project['rights_history'] = [{'basis': 'owned', 'note': 'Old record'}]
        with self.assertRaises(self.E.ClipError):
            self.E.save_project(project)
        project['rights_history'] = [{'basis': 'owned', 'note': 'Old record', 'replaced_at': '2026-01-01T00:00:00Z'}] * 21
        with self.assertRaises(self.E.ClipError):
            self.E.save_project(project)
        project['rights_history'] = [{'basis': 'owned', 'note': 'Old record', 'replaced_at': '2026-01-01T00:00:00Z'}]
        self.assertEqual(self.E.load_project(self.E.save_project(project))['rights_history'], project['rights_history'])

    def test_public_url_boundary_rejects_private_targets(self):
        for url in ('file:///tmp/video.mp4', 'https://user:pass@example.com/video',
                    'http://localhost/video', 'http://127.0.0.1/video',
                    'http://10.0.0.1/video', 'http://169.254.169.254/latest',
                    'http://[::ffff:127.0.0.1]/video', 'https://example.com/a b'):
            with self.subTest(url=url), self.assertRaises(self.E.ClipError):
                self.E.safe_public_url(url)
        self.assertEqual(self.E.safe_public_url('https://8.8.8.8/video'), 'https://8.8.8.8/video')
        with mock.patch.object(self.E.socket, 'getaddrinfo', return_value=[(0, 0, 0, '', ('127.0.0.1', 443))]):
            with self.assertRaises(self.E.ClipError):
                self.E.safe_public_url('https://public-looking.example/video')

    def test_downloader_is_single_video_cookie_free_and_plugin_free(self):
        import yt_dlp
        from yt_dlp.globals import plugin_dirs
        captured = {}

        class Director:
            def close(self):
                pass

        class FakeDownloader:
            def __init__(self, options):
                captured.update(options)
                self.params = {}
                self.info = {'_type': 'video', 'duration': 8, 'title': 'Permitted test source',
                             'url': 'https://8.8.8.8/media.mp4', 'protocol': 'https',
                             'height': 480, 'filesize': self_source.stat().st_size, 'is_live': False}

            def __enter__(self):
                return self

            def __exit__(self, *unused):
                return False

            def build_request_director(self, handlers):
                captured['handlers'] = handlers
                return Director()

            def urlopen(self, request):
                raise AssertionError('The fake downloader must not open a network request')

            def extract_info(self, url, download=False):
                return self.info

            def process_info(self, item):
                shutil.copyfile(self_source, item['filepath'])

        self_source = self.source

        def fake_merge(command, ctx, timeout=900, cwd=None):
            inputs = [command[index + 1] for index, value in enumerate(command[:-1]) if value == '-i']
            shutil.copyfile(inputs[0], command[-1])
            return b''

        folder = Path(self.temporary.name) / 'download'
        folder.mkdir()
        with mock.patch.object(plugin_dirs, 'value', []), mock.patch.object(yt_dlp, 'YoutubeDL', FakeDownloader), \
                mock.patch.object(self.E, 'run_process', side_effect=fake_merge):
            output, title = self.E.download_source('https://8.8.8.8/video', folder, self.E.Context())
        self.assertEqual(title, 'Permitted test source')
        self.assertEqual(self.E.probe(output)['duration'], 8.0)
        self.assertTrue(captured['noplaylist'])
        self.assertEqual(captured['cookiefile'], None)
        self.assertEqual(captured['cookiesfrombrowser'], None)
        self.assertEqual(captured['plugin_dirs'], [])
        self.assertEqual(captured['remote_components'], [])
        self.assertEqual(captured['js_runtimes'], self.E.installed_js_runtimes())
        self.assertIsNone(captured['external_downloader'])
        self.assertEqual(captured['max_filesize'], self.E.MAX_BYTES)
        self.assertEqual(captured['concurrent_fragment_downloads'], 1)
        self.assertEqual(len(captured['handlers']), 1)
        self.assertLessEqual(self.E.MAX_DOWNLOAD_HEIGHT, 480)
        self.assertNotIn('1080', captured['format'])

    def test_downloaded_source_above_the_ceiling_is_refused_after_probe(self):
        metadata = {'duration': 8.0, 'width': 1280, 'height': 720, 'fps': 30.0,
                    'has_audio': True, 'rotation': 0, 'video_index': 0}
        with mock.patch.object(self.E, 'download_source', return_value=(self.source, 'Too large')), \
                mock.patch.object(self.E, 'hash_source', return_value='a' * 64), \
                mock.patch.object(self.E, 'probe', return_value=metadata):
            with self.assertRaisesRegex(self.E.ClipError, '480p limit'):
                self.E.dispatch('import', {'source': 'https://8.8.8.8/video', 'rights': self.rights()})

    def test_transcription_is_cached_offline_and_suggestions_use_real_times(self):
        project, project_path = self.imported()

        def word(text, start, end):
            return SimpleNamespace(word=text, start=start, end=end, probability=0.95)

        segments = [
            SimpleNamespace(start=0.4, end=3.6, text='First explain the problem.',
                            avg_logprob=-0.15, no_speech_prob=0.05, compression_ratio=1.2,
                            words=[word(' First', 0.4, 0.9), word(' explain', 0.9, 1.8),
                                   word(' the', 1.8, 2.8), word(' problem.', 2.8, 3.6)]),
            SimpleNamespace(start=4.0, end=7.6, text='Then try one clear step.',
                            avg_logprob=-0.2, no_speech_prob=0.05, compression_ratio=1.3,
                            words=[word(' Then', 4.0, 4.8), word(' try', 4.8, 5.6),
                                   word(' one', 5.6, 6.2), word(' clear', 6.2, 6.8),
                                   word(' step.', 6.8, 7.6)])]

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                self.kwargs = kwargs
                return iter(segments), SimpleNamespace(language='en')

        model = FakeModel()
        with mock.patch.object(self.E, 'load_local_model', return_value=model) as loader:
            self.E.dispatch('transcribe', {'project_path': project_path, 'language': 'en', 'model': 'small'})
        loader.assert_called_once_with('small')
        self.assertTrue(model.kwargs['word_timestamps'])
        self.assertTrue(model.kwargs['vad_filter'])
        saved = self.E.load_project(project_path)
        self.assertEqual(saved['transcript']['language'], 'en')
        self.assertEqual(saved['transcript']['quality_version'], 2)
        self.assertEqual(saved['transcript']['source_id'], saved['id'])
        self.assertEqual(len(saved['transcript']['segments']), 2)
        self.assertEqual(saved['transcript']['segments'][0]['words'][0]['probability'], 0.95)
        self.assertEqual(saved['transcript']['segments'][0]['avg_logprob'], -0.15)
        with mock.patch.object(self.E, 'load_local_model', side_effect=AssertionError('must reuse transcript')):
            self.E.dispatch('transcribe', {'project_path': project_path, 'language': 'en', 'model': 'small'})
        with mock.patch.object(self.E, 'load_local_model', side_effect=self.E.ClipError('cached model missing; no download')):
            with self.assertRaises(self.E.ClipError):
                self.E.dispatch('transcribe', {'project_path': project_path, 'language': 'en', 'model': 'base'})
        self.assertEqual(self.E.load_project(project_path)['transcript']['model'], 'small')
        suggestions = self.E.select_candidates(saved, 3, 4, 5)
        self.assertEqual([(item['start'], item['end']) for item in suggestions], [(0.4, 3.6), (4.0, 7.6)])
        self.assertIn('First explain', suggestions[0]['title'])
        self.assertEqual(suggestions, self.E.select_candidates(saved, 3, 4, 5))
        manual = self.candidate(saved, 'manual', 0.1, 3.1)
        manual['manual'] = True
        approved = self.candidate(saved, 'approved', 4.1, 7.5)
        saved['edits'] = {'manual': {'selected': True}, 'approved': {'approved': True}}
        self.E.save_project(saved)
        self.E.dispatch('suggest', {'project_path': project_path, 'min_seconds': 3, 'max_seconds': 4, 'count': 5})
        kept = self.E.load_project(project_path)
        self.assertEqual({item['id'] for item in kept['candidates']}, {'manual', 'approved'})
        self.assertEqual(set(kept['edits']), {'manual', 'approved'})

    def test_a_segment_that_cannot_be_measured_is_dropped_not_fatal(self):
        """PLANTED 2026-12-17 05:29: the watch lane refused a whole film with
        "Transcription compression ratio must be between 1 and 10" because ONE
        segment of it repeated itself over music. The shift ended with nothing
        watched and nothing shipped. An unmeasurable segment is the segment the
        ranker already distrusts, so it is dropped and counted; the rest of the
        film is still read.
        """
        project, project_path = self.imported()

        def word(text, start, end):
            return SimpleNamespace(word=text, start=start, end=end, probability=0.95)

        segments = [
            SimpleNamespace(start=0.4, end=2.6, text='First explain the problem.',
                            avg_logprob=-0.15, no_speech_prob=0.05, compression_ratio=1.2,
                            words=[word(' First', 0.4, 0.8), word(' explain', 0.8, 1.3),
                                   word(' the', 1.3, 1.8), word(' problem.', 1.8, 2.6)]),
            SimpleNamespace(start=3.0, end=5.6, text='la la la la la la la la la',
                            avg_logprob=-0.3, no_speech_prob=0.6, compression_ratio=11.0,
                            words=[word(' la', 3.0, 3.3), word(' la', 3.3, 3.6),
                                   word(' la', 3.6, 3.9), word(' la', 3.9, 4.2),
                                   word(' la', 4.2, 4.5), word(' la', 4.5, 4.8),
                                   word(' la', 4.8, 5.0), word(' la', 5.0, 5.2),
                                   word(' la', 5.2, 5.6)]),
            SimpleNamespace(start=5.8, end=7.6, text='Then try one clear step.',
                            avg_logprob=-0.2, no_speech_prob=0.05, compression_ratio=1.3,
                            words=[word(' Then', 5.8, 6.1), word(' try', 6.1, 6.4),
                                   word(' one', 6.4, 6.7), word(' clear', 6.7, 7.0),
                                   word(' step.', 7.0, 7.6)])]

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                return iter(segments), SimpleNamespace(language='en')

        with mock.patch.object(self.E, 'load_local_model', return_value=FakeModel()):
            self.E.dispatch('transcribe', {'project_path': project_path,
                                           'language': 'en', 'model': 'small'})
        saved = self.E.load_project(project_path)
        self.assertEqual(saved['transcript']['unmeasured_segments'], 1,
                         'the dropped segment must be counted, not hidden')
        self.assertEqual(len(saved['transcript']['segments']), 2,
                         'the measurable segments must survive their neighbour')
        self.assertEqual([s['text'] for s in saved['transcript']['segments']],
                         ['First explain the problem.', 'Then try one clear step.'])
        self.assertNotIn('la la', ' '.join(s['text'] for s in
                                           saved['transcript']['segments']))

    def test_sentence_splitter_handles_multiple_sentences_in_one_segment(self):
        project, _ = self.imported()
        words = []
        for text, start, end in [('First sentence.', 0.2, 3.8), ('Second sentence.', 4.0, 7.8)]:
            words.append({'word': text, 'start': start, 'end': end})
        project['transcript'] = {'language': 'en', 'model': 'tiny', 'source_id': project['id'],
                                 'segments': [{'start': 0.2, 'end': 7.8, 'text': 'First sentence. Second sentence.', 'words': words}]}
        found = self.E.select_candidates(project, 3, 4, 5)
        self.assertEqual([(item['start'], item['end']) for item in found], [(0.2, 3.8), (4.0, 7.8)])

    def test_edit_approval_identity_and_caption_bounds_are_enforced(self):
        project, _ = self.imported()
        self.candidate(project)
        edit = self.edit(approved=False)
        with self.assertRaises(self.E.ClipError):
            self.E.validate_edit(edit, project, require_approval=True)
        edit['approved'] = True
        self.E.validate_edit(edit, project, require_approval=True)
        with self.assertRaises(self.E.ClipError):
            self.E.validate_edit({**edit, 'candidate_id': 'invented'}, project, require_approval=True)
        with self.assertRaises(self.E.ClipError):
            self.E.validate_edit({**edit, 'title': ' '}, project, require_approval=True)
        outside = {**edit, 'caption_segments': [{'start': 4.5, 'end': 5.5, 'text': 'Outside'}]}
        with self.assertRaises(self.E.ClipError):
            self.E.validate_edit(outside, project, require_approval=True)
        cleaned = self.E.validate_edit({**outside, 'captions': False}, project, require_approval=True)
        self.assertEqual(cleaned['caption_segments'], [])
        self.assertEqual(self.E.dimensions(project, {**edit, 'layout': 'portrait-crop'}), (720, 1280))
        self.assertEqual(self.E.dimensions(project, {**edit, 'layout': 'square-fit'}), (720, 720))
        self.assertIn('crop=720:1280', self.E.video_filter(project, {**edit, 'layout': 'portrait-crop', 'crop_x': 0.25}, 720, 1280))

    def test_real_preview_export_receipts_and_resume(self):
        project, project_path = self.imported()
        self.candidate(project)
        self.E.save_project(project)
        source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        preview = self.E.dispatch('preview', {'project_path': project_path, 'edit': self.edit(approved=False)})
        self.assertEqual(len(preview.outputs), 3)
        video = next(Path(path) for path in preview.outputs if path.endswith('.mp4'))
        srt = next(Path(path) for path in preview.outputs if path.endswith('.srt'))
        receipt_path = next(Path(path) for path in preview.outputs if path.endswith('.json'))
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        self.assertEqual(receipt['status'], 'preview')
        self.assertTrue(receipt['checks']['full_decode'])
        self.assertEqual((receipt['checks']['width'], receipt['checks']['height']), (360, 640))
        self.assertIn('00:00:00,200 --> 00:00:02,800', srt.read_text(encoding='utf-8'))
        self.assertEqual(self.E.load_project(project_path)['exports'], [])
        exported = self.E.dispatch('export', {'project_path': project_path, 'edit': self.edit(approved=True)})
        output = next(Path(path) for path in exported.outputs if path.endswith('.mp4'))
        exported_receipt = json.loads(next(Path(path) for path in exported.outputs if path.endswith('.json')).read_text(encoding='utf-8'))
        self.assertEqual(exported_receipt['source_offsets'], {'start': 0.8, 'end': 3.8})
        self.assertEqual(exported_receipt['rights'], self.rights())
        self.assertTrue(exported_receipt['checks']['full_decode'])
        self.assertGreater(exported_receipt['checks']['frames'], 2)
        self.assertEqual(self.E.probe(output)['has_audio'], True)
        resumed = self.E.load_project(exported.project_path)
        self.assertEqual(len(resumed['exports']), 1)
        self.assertTrue(resumed['edits']['cut-one']['approved'])
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), source_hash)

    def test_batch_prevalidates_every_approval_then_exports_checked_cuts(self):
        project, project_path = self.imported()
        self.candidate(project, 'one', 0.5, 3.5)
        self.candidate(project, 'two', 4.0, 7.0)
        self.E.save_project(project)
        edits = [self.edit('one', 0.5, 3.5, captions=False), self.edit('two', 4.0, 7.0, approved=False, captions=False)]
        with self.assertRaises(self.E.ClipError):
            self.E.dispatch('export_batch', {'project_path': project_path, 'edits': edits})
        self.assertEqual(self.E.load_project(project_path)['exports'], [])
        edits[1]['approved'] = True
        batch = self.E.dispatch('export_batch', {'project_path': project_path, 'edits': edits})
        self.assertEqual(len([path for path in batch.outputs if path.endswith('.mp4')]), 2)
        self.assertEqual(len(self.E.load_project(project_path)['exports']), 2)
        with self.assertRaises(self.E.ClipError):
            self.E.dispatch('export_batch', {'project_path': project_path, 'edits': [edits[0], edits[0]]})

    def test_verifier_rejects_a_planted_missing_frames_failure(self):
        planted = Path(self.temporary.name) / 'one-frame.mp4'
        result = ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=320x240:rate=10', '-frames:v', '1',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', planted)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))
        metadata = {'duration': 3.0, 'width': 320, 'height': 240, 'fps': 10.0, 'has_audio': False}
        edit = {'start': 0, 'end': 3}
        with mock.patch.object(self.E, 'probe', return_value=metadata):
            with self.assertRaisesRegex(self.E.ClipError, 'missing frames'):
                self.E.verify_render(planted, edit, 320, 240, False, self.E.Context())

    def test_cancellation_kills_only_owned_worker_and_failure_receipt_is_not_success(self):
        cancel = Path(self.temporary.name) / 'cancel'
        ctx = self.E.Context(cancel, timeout=30)
        timer = threading.Timer(0.35, cancel.touch)
        timer.start()
        started = time.monotonic()
        try:
            with self.assertRaises(self.E.Cancelled):
                self.E.run_process([sys.executable, '-c', 'import time; time.sleep(30)'], ctx, timeout=30)
        finally:
            timer.cancel()
        self.assertLess(time.monotonic() - started, 5)
        missing = Path(self.temporary.name) / 'missing.mp4'
        request = self.E.create_job('import', {'source': str(missing), 'rights': self.rights()})
        self.assertEqual(self.E.execute_job(request), 1)
        result = json.loads((Path(request).parent / 'result.json').read_text(encoding='utf-8'))
        self.assertIs(result['ok'], False)
        self.assertEqual(result['outputs'], [])
        self.assertTrue(result['error'])
        self.assertFalse((self.E.state_root() / '.clip_lock.d').exists())

    def test_generation_and_clipping_locks_fail_closed_without_deleting_stale_state(self):
        legacy = self.E.state_root().parent / '.run_lock.d'
        legacy.mkdir()
        try:
            with self.assertRaises(self.E.ClipError):
                with self.E.clip_lock():
                    pass
        finally:
            legacy.rmdir()
        with self.E.clip_lock():
            with self.assertRaises(self.E.ClipError):
                with self.E.clip_lock():
                    pass
        lock = self.E.state_root() / '.clip_lock.d'
        lock.mkdir()
        (lock / 'owner.json').write_text(json.dumps({'pid': 99999999, 'token': 'stale'}), encoding='utf-8')
        with self.assertRaisesRegex(self.E.ClipError, 'Stale clipping lock'):
            with self.E.clip_lock():
                pass
        self.assertTrue((lock / 'owner.json').is_file())


class ClipHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='jojo-clip-hardening-')
        self.old_state = os.environ.get('JOJO_STATE_DIR')
        self.old_test = os.environ.get('JOJO_TEST')
        os.environ['JOJO_STATE_DIR'] = self.temporary.name
        os.environ['JOJO_TEST'] = '1'
        import clip_engine as engine
        self.E = engine

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop('JOJO_STATE_DIR', None)
        else:
            os.environ['JOJO_STATE_DIR'] = self.old_state
        if self.old_test is None:
            os.environ.pop('JOJO_TEST', None)
        else:
            os.environ['JOJO_TEST'] = self.old_test
        self.temporary.cleanup()

    def project(self):
        source = Path(self.temporary.name) / 'source.mp4'
        source.write_bytes(b'isolated project fixture')
        return {'v': 1, 'revision': 0, 'id': hashlib.sha256(source.read_bytes()).hexdigest(),
                'source': str(source), 'title': 'Fixture', 'url': '', 'duration': 8.0,
                'width': 320, 'height': 240, 'fps': 10.0, 'has_audio': False,
                'rights': {'basis': 'owned', 'note': 'Isolated test record'},
                'transcript': {}, 'candidates': [], 'edits': {}, 'exports': []}

    def test_two_loaded_projects_cannot_silently_overwrite_each_other(self):
        project = self.project()
        path = self.E.save_project(project)
        first = self.E.load_project(path)
        second = self.E.load_project(path)
        first['title'] = 'Saved by the first window'
        self.E.save_project(first)
        second['title'] = 'Stale write from the second window'
        with self.assertRaisesRegex(self.E.ClipError, 'changed in another window'):
            self.E.save_project(second)
        self.assertEqual(self.E.load_project(path)['title'], 'Saved by the first window')
        self.assertEqual(self.E.load_project(path)['revision'], 2)

    def test_receipt_verifier_rejects_a_changed_output(self):
        project = self.project()
        candidate = {'id': 'one', 'title': 'One', 'start': 0.5, 'end': 3.5,
                     'reason': 'Manual fixture'}
        project['candidates'] = [candidate]
        edit = {'candidate_id': 'one', 'start': 0.5, 'end': 3.5, 'title': 'One',
                'layout': 'portrait-fit', 'crop_x': 0.5, 'captions': False,
                'caption_segments': [], 'font_size': 48, 'approved': True}
        folder = Path(self.temporary.name) / 'outputs'
        folder.mkdir()
        video, captions, receipt_path = (folder / name for name in ('one.mp4', 'one.srt', 'one.json'))
        video.write_bytes(b'finished video fixture')
        captions.write_text('fixture captions', encoding='utf-8')
        checks = {'duration': 3.0, 'expected_duration': 3.0, 'duration_tolerance': 0.2,
                  'width': 720, 'height': 1280, 'has_audio': False, 'frames': 30,
                  'full_decode': True, 'bytes': video.stat().st_size}
        receipt = {'v': 1, 'status': 'exported', 'source_id': project['id'],
                   'source': project['source'], 'source_url': '', 'rights': project['rights'],
                   'edit': edit, 'source_offsets': {'start': 0.5, 'end': 3.5},
                   'checks': checks, 'files': [str(video), str(captions), str(receipt_path)],
                   'output_sha256': {str(video): self.E.file_digest(video),
                                     str(captions): self.E.file_digest(captions)},
                   'created_at': 1.0}
        receipt_path.write_text(json.dumps(receipt), encoding='utf-8')
        outputs = receipt['files']
        self.assertEqual(self.E.verify_output_receipts(outputs, 'export', project), [str(video)])
        original = video.read_bytes()
        video.write_bytes(b'x' * len(original))
        with self.assertRaisesRegex(self.E.ClipError, 'changed after its technical check'):
            self.E.verify_output_receipts(outputs, 'export', project)

    def test_persisted_render_fields_and_export_records_are_validated(self):
        project = self.project()
        project['candidates'] = [{'id': 'one', 'title': 'One', 'start': 0.5, 'end': 3.5,
                                  'reason': 'Manual fixture'}]
        edit = {'candidate_id': 'one', 'start': 0.5, 'end': 3.5, 'title': 'One',
                'layout': 'portrait-fit', 'crop_x': 0.5, 'captions': False,
                'caption_segments': [], 'font_size': 48, 'approved': True}
        for field, value, message in (
                ('layout', 'invented-layout', 'Unknown clip layout'),
                ('captions', 'yes', 'Captions must be boolean'),
                ('caption_segments', [{'start': 1, 'end': 2, 'text': ''}], 'nonempty'),
                ('font_size', 2, 'between 16 and 96'),
                ('end', 0.4, 'end must be after start')):
            project['edits'] = {'one': {**edit, field: value}}
            with self.subTest(field=field), self.assertRaisesRegex(self.E.ClipError, message):
                self.E.validate_project(project)
        folder = Path(self.temporary.name) / 'records'
        folder.mkdir()
        paths = [folder / name for name in ('one.mp4', 'one.srt', 'one.json')]
        for path in paths:
            path.write_bytes(b'fixture')
        record = {'status': 'exported', 'source_id': project['id'],
                  'rights': project['rights'], 'edit': edit,
                  'files': [str(path) for path in paths],
                  'checks': {'duration': 3.0, 'expected_duration': 3.0,
                             'duration_tolerance': 0.2, 'width': 720, 'height': 1280,
                             'has_audio': False, 'frames': 30, 'full_decode': True,
                             'bytes': paths[0].stat().st_size}, 'created_at': 1.0}
        project['edits'] = {}
        project['exports'] = [record]
        self.E.validate_project(project)
        for field, value, message in (
                ('status', 'probably-finished', 'Invalid export receipt identity'),
                ('edit', {**edit, 'approved': False}, 'Review and approve'),
                ('files', [str(paths[0]), str(paths[1]), str(folder / 'wrong.txt')], 'video, caption and sidecar'),
                ('checks', {**record['checks'], 'full_decode': False}, 'completed technical check'),
                ('checks', {**record['checks'], 'width': 1}, 'requested layout'),
                ('created_at', 'today', 'Export creation time')):
            project['exports'] = [{**record, field: value}]
            with self.subTest(export_field=field), self.assertRaisesRegex(self.E.ClipError, message):
                self.E.validate_project(project)

    def test_reimport_resume_hashes_the_original_not_just_the_duplicate(self):
        original = Path(self.temporary.name) / 'original.mp4'
        duplicate = Path(self.temporary.name) / 'duplicate.mp4'
        original.write_bytes(b'same original bytes')
        duplicate.write_bytes(b'same original bytes')
        project = self.project()
        project['id'] = hashlib.sha256(original.read_bytes()).hexdigest()
        project['source'] = str(original)
        self.E.save_project(project)
        original.write_bytes(b'original changed after the project was saved')
        metadata = {'duration': 8.0, 'width': 320, 'height': 240, 'fps': 10.0, 'has_audio': False}
        with mock.patch.object(self.E, 'probe', return_value=metadata):
            with self.assertRaisesRegex(self.E.ClipError, 'Original source bytes changed'):
                self.E.import_source({'source': str(duplicate), 'rights': project['rights']}, self.E.Context())

    def test_downloader_cannot_enable_remote_code_or_cookies(self):
        import yt_dlp
        captured = {}

        class StopBeforeNetwork(Exception):
            pass

        class FakeDownloader:
            def __init__(self, options):
                captured.update(options)
                raise StopBeforeNetwork

        folder = Path(self.temporary.name) / 'download'
        folder.mkdir()
        with mock.patch.object(yt_dlp, 'YoutubeDL', FakeDownloader):
            with self.assertRaises(StopBeforeNetwork):
                self.E.download_source('https://8.8.8.8/video', folder, self.E.Context())
        self.assertEqual(captured['js_runtimes'], self.E.installed_js_runtimes())
        self.assertEqual(captured['remote_components'], [])
        self.assertEqual(captured['plugin_dirs'], [])
        self.assertIsNone(captured['cookiefile'])
        self.assertIsNone(captured['cookiesfrombrowser'])
        self.assertIsNone(captured['external_downloader'])
        self.assertEqual(captured['proxy'], '')

    def test_public_connections_use_the_validated_address_and_keep_the_host(self):
        address = ipaddress.ip_address('8.8.8.8')
        fake_socket = mock.Mock()
        with mock.patch.object(self.E.socket, 'create_connection', return_value=fake_socket) as connect:
            connection = self.E._PinnedHTTPConnection('public-looking.example', 80,
                                                       jojo_addresses=[address], timeout=5)
            connection.connect()
        connect.assert_called_once_with(('8.8.8.8', 80), 5, None)
        self.assertEqual(connection.host, 'public-looking.example')
        connection.close()
        context = mock.Mock()
        context.wrap_socket.return_value = fake_socket
        with mock.patch.object(self.E.socket, 'create_connection', return_value=fake_socket):
            secure = self.E._PinnedHTTPSConnection('public-looking.example', 443,
                                                    jojo_addresses=[address], timeout=5,
                                                    context=context)
            secure.connect()
        self.assertEqual(context.wrap_socket.call_args.kwargs['server_hostname'], 'public-looking.example')
        secure.close()

    def test_generation_and_clipping_locks_refuse_each_other(self):
        import proc
        clip_lock = self.E.state_root() / '.clip_lock.d'
        clip_lock.mkdir(parents=True)
        self.assertEqual(proc.try_claim_run('hardening-test'), (False, 'clipping'))
        clip_lock.rmdir()
        with self.E.clip_lock():
            self.assertEqual(proc.try_claim_run('hardening-test'), (False, 'clipping'))
        self.assertFalse((self.E.state_root().parent / '.run_lock.d').exists())

    def test_generation_lock_never_steals_live_or_unreadable_ownership(self):
        import proc
        lock = self.E.state_root().parent / '.run_lock.d'
        lock.mkdir()
        info = lock / 'info.json'
        info.write_text('{', encoding='utf-8')
        self.assertEqual(proc.try_claim_run('hardening-test'), (False, 'render lock ownership is unknown'))
        self.assertEqual(proc.locked(), (True, 'ownership unknown'))
        proc.release_run()
        self.assertTrue(info.exists())
        info.write_text(json.dumps({'pid': 43210, 't': 1, 'source': 'live-render'}), encoding='utf-8')
        with mock.patch.object(proc, '_pid_alive', return_value=True):
            self.assertEqual(proc.try_claim_run('hardening-test'), (False, 'live-render'))
            self.assertEqual(proc.locked(), (True, 'live-render'))
        self.assertTrue(info.exists())
        info.write_text(json.dumps({'pid': 43210, 't': 1, 'source': 'crashed-render'}), encoding='utf-8')
        with mock.patch.object(proc, '_pid_alive', return_value=False):
            self.assertEqual(proc.try_claim_run('hardening-test'), (True, ''))
        self.assertEqual(proc.locked(), (True, 'hardening-test'))
        proc.release_run()
        self.assertFalse(lock.exists())


if __name__ == '__main__':
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        print('CLIP ENGINE AUDIT: SKIP - ffmpeg/ffprobe unavailable')
        sys.exit(3)
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(ClipHardeningTests),
        unittest.defaultTestLoader.loadTestsFromTestCase(ClipEngineTests),
    ])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
