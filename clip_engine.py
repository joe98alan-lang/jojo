import argparse
from collections import Counter
import contextlib
import copy
import functools
import hashlib
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import uuid


BASE = Path(__file__).resolve().parent
MAX_DURATION = 7200
MAX_BYTES = 2 * 1024 ** 3
MAX_DOWNLOAD_HEIGHT = 480
DOWNLOAD_FORMAT = (f'bestvideo[height<={MAX_DOWNLOAD_HEIGHT}][vcodec^=avc1]+bestaudio[acodec^=mp4a]/'
                   f'bestvideo[height<={MAX_DOWNLOAD_HEIGHT}][vcodec^=avc1]/best[height<={MAX_DOWNLOAD_HEIGHT}]/'
                   f'bestvideo[height<={MAX_DOWNLOAD_HEIGHT}]+bestaudio/best[height<={MAX_DOWNLOAD_HEIGHT}]')
ACTIONS = {'import', 'transcribe', 'suggest', 'review', 'export', 'preview', 'export_batch', 'auto_clip', 'clip_preflight'}
LAYOUTS = {'portrait-fit', 'portrait-crop', 'square-fit', 'original'}


class ClipError(Exception):
    pass


class Cancelled(ClipError):
    pass


def state_root():
    return Path(os.environ.get('JOJO_STATE_DIR') or BASE / 'output').expanduser().resolve() / 'clips'


def finite(value, name, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ClipError(f'{name} must be a finite number')
    if low is not None and value < low or high is not None and value > high:
        raise ClipError(f'{name} must be between {low} and {high}')
    return float(value)


# `reference_study` is not permission to publish. It is the basis the
# source-watch lane records when it downloads someone else's viral video to
# measure why it worked, and render() refuses to export a frame of it. Keeping
# it inside the same validator as the publishable bases means a study project
# carries a real rights record -- with a note -- rather than no record at all.
STUDY_BASIS = 'reference_study'
PUBLISH_BASIS = {'owned', 'licensed', 'public_domain'}


def rights_checked(rights):
    if not isinstance(rights, dict) or rights.get('basis') not in (PUBLISH_BASIS | {STUDY_BASIS}):
        raise ClipError('Rights must specify owned, licensed, public_domain or reference_study')
    if not isinstance(rights.get('note'), str) or not rights['note'].strip():
        raise ClipError('A nonempty rights note is required before importing')
    if len(rights['note']) > 2000:
        raise ClipError('Rights record must be 2,000 characters or fewer')
    return rights


def interval(item, duration, label):
    if not isinstance(item, dict):
        raise ClipError(f'{label} must be an object')
    start = finite(item.get('start'), f'{label} start', 0, duration)
    end = finite(item.get('end'), f'{label} end', 0, duration)
    if end <= start:
        raise ClipError(f'{label} end must be after start')
    return start, end


def validate_edit_shape(edit, duration, candidate_ids=None, require_approval=False):
    if not isinstance(edit, dict):
        raise ClipError('Edit must be an object')
    result = copy.deepcopy(edit)
    start, end = interval(result, duration, 'Clip')
    finite(end - start, 'Clip duration', 3, 180)
    candidate_id = result.get('candidate_id')
    if candidate_ids is not None and (not isinstance(candidate_id, str) or candidate_id not in candidate_ids):
        raise ClipError('This edit does not identify an existing moment')
    if result.get('layout') not in LAYOUTS:
        raise ClipError('Unknown clip layout')
    if not isinstance(result.get('title'), str) or not result['title'].strip() or len(result['title']) > 500:
        raise ClipError('Enter an accurate, bounded title for this excerpt')
    for key in ('approved', 'selected'):
        if key in result and type(result[key]) is not bool:
            raise ClipError(f'{key.capitalize()} must be boolean')
    if require_approval and result.get('approved') is not True:
        raise ClipError('Review and approve this cut before export')
    result['crop_x'] = finite(result.get('crop_x', 0.5), 'Horizontal crop position', 0, 1)
    if type(result.get('captions')) is not bool:
        raise ClipError('Captions must be boolean')
    size = result.get('font_size', 48)
    if type(size) is not int or not 16 <= size <= 96:
        raise ClipError('Caption font size must be between 16 and 96')
    result['font_size'] = size
    captions = result.get('caption_segments', [])
    if not isinstance(captions, list) or len(captions) > 5000:
        raise ClipError('Caption segments must be a bounded list')
    cleaned = []
    for caption in captions:
        cs, ce = interval(caption, duration, 'Caption')
        if not isinstance(caption.get('text'), str) or not caption['text'].strip() or len(caption['text']) > 10000:
            raise ClipError('Caption text must be nonempty and bounded')
        if ce <= start or cs >= end:
            if result['captions']:
                raise ClipError('Caption lies outside the selected source interval')
            continue
        cleaned.append({**caption, 'start': max(cs, start), 'end': min(ce, end)})
    if result['captions'] and not cleaned:
        raise ClipError('Captions are enabled but no selected caption text was supplied')
    result['caption_segments'] = sorted(cleaned, key=lambda item: (item['start'], item['end']))
    result['start'], result['end'] = start, end
    return result


def validate_receipt_checks(checks, edit, project, preview):
    if not isinstance(checks, dict) or checks.get('full_decode') is not True:
        raise ClipError('Export receipt lacks a completed technical check')
    expected = edit['end'] - edit['start']
    fps = min(project['fps'], 60)
    tolerance = finite(checks.get('duration_tolerance'), 'Receipt duration tolerance', max(0.15, 2 / fps), 1.0)
    duration = finite(checks.get('duration'), 'Receipt duration', 0)
    expected_duration = finite(checks.get('expected_duration'), 'Receipt expected duration', 0)
    if abs(expected_duration - expected) > 0.001 or abs(duration - expected) > tolerance:
        raise ClipError('Receipt duration does not match the selected interval')
    width, height = dimensions(project, edit, preview)
    if finite(checks.get('width'), 'Receipt width', 0) != width or finite(checks.get('height'), 'Receipt height', 0) != height:
        raise ClipError('Receipt dimensions do not match the requested layout')
    if checks.get('has_audio') is not project['has_audio']:
        raise ClipError('Receipt audio presence does not match the source')
    frames = checks.get('frames')
    expected_frames = round(expected * fps)
    if type(frames) is not int or frames < 2 or abs(frames - expected_frames) > max(2, math.ceil(fps * 0.1)):
        raise ClipError('Receipt frame count does not match the selected interval')
    size = checks.get('bytes')
    if type(size) is not int or size <= 0:
        raise ClipError('Receipt output size is invalid')
    return checks


def validate_project(project):
    if not isinstance(project, dict) or type(project.get('v')) is not int or project['v'] != 1:
        raise ClipError('Unsupported project: expected version 1')
    if type(project.get('revision', 0)) is not int or project.get('revision', 0) < 0:
        raise ClipError('Project revision must be a nonnegative integer')
    project.setdefault('revision', 0)
    if not isinstance(project.get('id'), str) or not re.fullmatch('[0-9a-f]{64}', project['id']):
        raise ClipError('Project ID must be a source SHA256')
    for key in ('source', 'title', 'url'):
        if not isinstance(project.get(key), str):
            raise ClipError(f'Project {key} must be text')
    if not Path(project['source']).is_absolute():
        raise ClipError('Project source must be an absolute local path')
    duration = finite(project.get('duration'), 'Source duration', 0.001, MAX_DURATION)
    for key in ('width', 'height'):
        if type(project.get(key)) is not int or not 2 <= project[key] <= 16384:
            raise ClipError(f'Invalid source {key}')
    finite(project.get('fps'), 'Source FPS', 0.001, 1000)
    if type(project.get('has_audio')) is not bool:
        raise ClipError('has_audio must be boolean')
    rights_checked(project.get('rights'))
    history = project.get('rights_history', [])
    if not isinstance(history, list) or len(history) > 20:
        raise ClipError('Rights history must be a list of at most 20 superseded records')
    for record in history:
        rights_checked(record)
        if not isinstance(record.get('replaced_at'), str) or not record['replaced_at']:
            raise ClipError('A superseded rights record must say when it was replaced')
    transcript = project.get('transcript')
    if not isinstance(transcript, dict):
        raise ClipError('Transcript must be an object')
    if transcript:
        if not isinstance(transcript.get('language'), str) or transcript.get('model') not in {'tiny', 'base', 'small'}:
            raise ClipError('Invalid transcript language/model')
        if not isinstance(transcript.get('segments'), list):
            raise ClipError('Transcript segments must be a list')
        previous = 0.0
        for segment in transcript['segments']:
            start, end = interval(segment, duration, 'Transcript segment')
            if start < previous - 0.001 or not isinstance(segment.get('text'), str):
                raise ClipError('Transcript segments must be ordered and contain text')
            previous = start
            if not isinstance(segment.get('words'), list):
                raise ClipError('Transcript words must be a list')
            word_previous = start
            for word in segment['words']:
                ws, we = interval(word, duration, 'Transcript word')
                if ws < start - 0.001 or we > end + 0.001 or ws < word_previous - 0.001 or not isinstance(word.get('word'), str):
                    raise ClipError('Invalid transcript word boundaries')
                word_previous = ws
    if not isinstance(project.get('candidates'), list) or len(project['candidates']) > 50:
        raise ClipError('Candidates must be a list of at most 50 moments')
    ids = set()
    for candidate in project['candidates']:
        interval(candidate, duration, 'Candidate')
        if any(not isinstance(candidate.get(k), str) or not candidate[k] for k in ('id', 'title', 'reason')):
            raise ClipError('Invalid candidate metadata')
        if len(candidate['title']) > 500 or len(candidate['reason']) > 2000:
            raise ClipError('Candidate title or reason is too long')
        if 'manual' in candidate and type(candidate['manual']) is not bool:
            raise ClipError('Manual candidate marker must be boolean')
        if candidate['id'] in ids:
            raise ClipError('Duplicate candidate ID')
        ids.add(candidate['id'])
    if not isinstance(project.get('edits'), dict) or any(not isinstance(v, dict) for v in project['edits'].values()):
        raise ClipError('Edits must map candidate IDs to objects')
    render_fields = {'start', 'end', 'title', 'layout', 'crop_x', 'captions',
                     'caption_segments', 'font_size'}
    for candidate_id, edit in project['edits'].items():
        if candidate_id not in ids:
            raise ClipError('An edit refers to a missing candidate')
        if render_fields.intersection(edit):
            validate_edit_shape({**edit, 'candidate_id': edit.get('candidate_id', candidate_id)},
                                duration, ids)
    if not isinstance(project.get('exports'), list) or any(not isinstance(v, dict) for v in project['exports']):
        raise ClipError('Exports must be a list of objects')
    for record in project['exports']:
        if record.get('status') not in {'preview', 'exported'} or record.get('source_id') != project['id']:
            raise ClipError('Invalid export receipt identity')
        rights_checked(record.get('rights'))
        edit = validate_edit_shape(record.get('edit'), duration,
                                   require_approval=record['status'] == 'exported')
        validate_receipt_checks(record.get('checks'), edit, project, record['status'] == 'preview')
        files = record.get('files')
        if (not isinstance(files, list) or len(files) != 3
                or any(not isinstance(path, str) or not Path(path).is_absolute() for path in files)
                or len(set(files)) != 3
                or [Path(path).suffix.lower() for path in files] != ['.mp4', '.srt', '.json']):
            raise ClipError('Export receipt must name a video, caption and sidecar')
        finite(record.get('created_at'), 'Export creation time', 0)
        digests = record.get('output_sha256')
        if digests is not None and (not isinstance(digests, dict)
                or any(not isinstance(digests.get(path), str)
                       or not re.fullmatch('[0-9a-f]{64}', digests[path]) for path in files[:2])):
            raise ClipError('Export receipt has invalid output fingerprints')
    pipeline = project.get('pipeline')
    if pipeline is not None:
        if not isinstance(pipeline, dict) or not re.fullmatch('[0-9a-f]{32}', str(pipeline.get('run_id', ''))):
            raise ClipError('Invalid auto-clip run identity')
        if pipeline.get('state') not in {'created', 'source_approved', 'downloaded', 'transcribed',
                                         'moments_ranked', 'captions_proven', 'render_verified',
                                         'complete', 'parked'}:
            raise ClipError('Invalid auto-clip run state')
        legacy_target = pipeline.get('target_seconds')
        minimum = finite(pipeline.get('min_seconds', legacy_target if legacy_target is not None else 3),
                         'Minimum auto-clip duration', 3, 60)
        maximum = finite(pipeline.get('max_seconds', legacy_target if legacy_target is not None else minimum),
                         'Maximum auto-clip duration', minimum, 60)
        stages = pipeline.get('stages')
        if not isinstance(stages, list) or len(stages) > 100:
            raise ClipError('Auto-clip stages must be a bounded list')
        for stage in stages:
            if (not isinstance(stage, dict) or not isinstance(stage.get('name'), str)
                    or stage.get('status') not in {'running', 'passed', 'skipped', 'failed'}
                    or not isinstance(stage.get('time'), str)):
                raise ClipError('Invalid auto-clip stage record')
        proof_path = pipeline.get('proof_path')
        if not isinstance(proof_path, str) or not Path(proof_path).is_absolute():
            raise ClipError('Auto-clip proof path must be absolute')
        if Path(proof_path).parent.resolve() != (state_root() / 'proof').resolve():
            raise ClipError('Auto-clip proof path is outside the proof directory')
        publication = pipeline.get('publication')
        if not isinstance(publication, dict):
            raise ClipError('Auto-clip runs must record their publication state')
        if (type(publication.get('requested')) is not bool
                or type(publication.get('approved')) is not bool):
            raise ClipError('Publication request and approval flags must be booleans')
        if publication['approved'] and not publication['requested']:
            raise ClipError('Publication cannot be approved without an explicit request')
        if not isinstance(publication.get('reason', ''), str):
            raise ClipError('Publication reason must be text')
        destinations = publication.get('destinations', [])
        if (not isinstance(destinations, list)
                or any(not isinstance(item, str) or item not in {'youtube', 'instagram'}
                       for item in destinations)
                or (publication['requested'] and not destinations)):
            raise ClipError('Publication needs known destinations once it is requested')
        results = publication.get('results', [])
        if not isinstance(results, list) or len(results) > 10:
            raise ClipError('Publication results must be a bounded list')
        if results and not publication['requested']:
            raise ClipError('An unpublished run cannot carry upload results')
        for item in results:
            rows = item.get('destinations') if isinstance(item, dict) else None
            if (not isinstance(item, dict) or not isinstance(item.get('export'), str)
                    or not isinstance(rows, list) or not 1 <= len(rows) <= 2
                    or any(not isinstance(row, dict)
                           or row.get('status') not in {'published', 'refused', 'blocked',
                                                        'failed', 'uncertain'}
                           for row in rows)):
                raise ClipError('Publication result must name its export and verified destination states')
        outputs = pipeline.get('outputs', [])
        if not isinstance(outputs, list) or any(not isinstance(path, str) or not Path(path).is_absolute() for path in outputs):
            raise ClipError('Auto-clip outputs must be absolute paths')
    try:
        json.dumps(project, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise ClipError('Project contains invalid JSON values') from exc
    return project


def atomic_json(path, value):
    path = Path(path)
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temp.open('x', encoding='utf-8') as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


_PROJECT_LOCKS = {}
_PROJECT_LOCKS_GUARD = threading.Lock()


@contextlib.contextmanager
def project_save_lock(path):
    path = str(path)
    with _PROJECT_LOCKS_GUARD:
        thread_lock = _PROJECT_LOCKS.setdefault(path, threading.Lock())
    with thread_lock:
        lock_path = Path(path + '.lock')
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open('a+b') as stream:
            deadline = time.monotonic() + 10
            while True:
                try:
                    if os.name == 'nt':
                        import msvcrt
                        stream.seek(0)
                        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise ClipError('Project is being saved by another window; try again') from exc
                    time.sleep(0.05)
                except Exception as exc:
                    raise ClipError('Cannot secure the project save') from exc
            try:
                yield
            finally:
                try:
                    if os.name == 'nt':
                        import msvcrt
                        stream.seek(0)
                        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass


def save_project(project, expected_revision=None):
    validate_project(project)
    path = state_root() / 'projects' / (project['id'] + '.json')
    expected = project['revision'] if expected_revision is None else expected_revision
    if type(expected) is not int or expected < 0:
        raise ClipError('Expected project revision must be a nonnegative integer')
    with project_save_lock(path):
        if path.exists():
            current = load_project(path)
            if current['revision'] != expected:
                raise ClipError('This project changed in another window. Reopen it before saving.')
        elif expected != 0:
            raise ClipError('The saved project no longer exists')
        updated = copy.deepcopy(project)
        updated['revision'] = expected + 1
        atomic_json(path, updated)
    project['revision'] = expected + 1
    return str(path)


def load_project(path):
    try:
        with Path(path).open(encoding='utf-8') as stream:
            project = json.load(stream)
    except (OSError, ValueError) as exc:
        raise ClipError(f'Cannot read project: {exc}') from exc
    return validate_project(project)


def create_job(action, params):
    if action not in ACTIONS or not isinstance(params, dict):
        raise ClipError('Invalid action or parameters')
    request = {'action': action, 'params': params}
    json.dumps(request, allow_nan=False)
    folder = state_root() / 'jobs' / uuid.uuid4().hex
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / 'request.json'
    atomic_json(path, request)
    return str(path)


class Context:
    def __init__(self, cancel=None, emit=None, timeout=3600):
        self.cancel = Path(cancel) if cancel else None
        self.emit = emit or (lambda message, progress=None: None)
        self.deadline = time.monotonic() + timeout
        self.project = {}
        self.project_path = ''
        self.project_revision = 0
        self.outputs = []

    def check(self):
        if self.cancel and self.cancel.exists():
            raise Cancelled('Cancelled; completed exports and saved project remain available')
        if time.monotonic() > self.deadline:
            raise ClipError('Job exceeded its overall time limit')

    def status(self, message, progress=None):
        self.check()
        self.emit(str(message), progress)

    def save(self):
        self.project_path = save_project(self.project, self.project_revision)
        self.project_revision = self.project['revision']


def run_process(command, ctx, timeout=900, cwd=None):
    ctx.check()
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen([str(x) for x in command], stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=errors, cwd=cwd, creationflags=flags)
        deadline = time.monotonic() + timeout
        try:
            while True:
                ctx.check()
                if time.monotonic() > deadline:
                    raise ClipError(f'{Path(str(command[0])).name} exceeded subprocess time limit')
                try:
                    process.wait(timeout=0.15)
                    break
                except subprocess.TimeoutExpired:
                    pass
            ctx.check()
            errors.seek(0, 2)
            size = errors.tell()
            errors.seek(max(0, size - 8000))
            error = errors.read().decode('utf-8', 'replace').strip()
            if process.returncode:
                raise ClipError(f'{Path(str(command[0])).name} failed: {error or process.returncode}')
            output.seek(0, 2)
            if output.tell() > 16 * 1024 ** 2:
                raise ClipError('Subprocess output exceeded limit')
            output.seek(0)
            return output.read()
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()


def executable(name):
    path = shutil.which(name)
    if not path:
        raise ClipError(f'{name} is not installed or not on PATH')
    return path


def ffmpeg_command():
    return [executable('ffmpeg'), '-hide_banner', '-nostdin', '-v', 'error', '-n', '-threads', '2', '-filter_threads', '2', '-filter_complex_threads', '2']


def probe(source, ctx=None):
    ctx = ctx or Context()
    data = json.loads(run_process([executable('ffprobe'), '-v', 'error', '-show_streams', '-show_format', '-of', 'json', source], ctx, 60))
    videos = [s for s in data.get('streams', []) if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')]
    if not videos:
        raise ClipError('Source has no video stream')
    video = videos[0]
    try:
        duration = float(video.get('duration') or data.get('format', {}).get('duration'))
        rate = video.get('avg_frame_rate') or video.get('r_frame_rate', '0/1')
        numerator, denominator = (float(x) for x in rate.split('/'))
        fps = numerator / denominator
        width, height = int(video['width']), int(video['height'])
        rotation = float(video.get('tags', {}).get('rotate', 0))
        for side in video.get('side_data_list', []):
            if 'rotation' in side:
                rotation = float(side['rotation'])
        finite(rotation, 'Rotation')
        sar = video.get('sample_aspect_ratio', '1:1')
        if sar not in {'N/A', '0:1'}:
            a, b = (float(x) for x in sar.split(':'))
            width = round(width * finite(a / b, 'Pixel aspect ratio', 0.01, 100))
        if round(rotation) % 180:
            if abs(rotation % 90) > 0.01:
                raise ClipError('Only right-angle source rotation is supported')
            width, height = height, width
    except (KeyError, ValueError, TypeError, ZeroDivisionError) as exc:
        raise ClipError('Invalid video metadata') from exc
    finite(duration, 'Source duration', 0.001, MAX_DURATION)
    finite(fps, 'Source FPS', 0.001, 1000)
    if not 2 <= width <= 16384 or not 2 <= height <= 16384:
        raise ClipError('Invalid video dimensions')
    audio = any(s.get('codec_type') == 'audio' for s in data.get('streams', []))
    return {'duration': duration, 'width': width, 'height': height, 'fps': fps,
            'has_audio': audio, 'rotation': rotation, 'video_index': video['index']}


def hash_source(path, ctx):
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0 or path.stat().st_size > MAX_BYTES:
        raise ClipError('Source must be a nonempty local file no larger than 2 GiB')
    before = path.stat()
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        while True:
            ctx.check()
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ClipError('Source changed while being read')
    return digest.hexdigest()


def file_digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def public_url_addresses(url):
    if not isinstance(url, str) or any(ord(c) < 33 for c in url) or '\\' in url:
        raise ClipError('Invalid public source URL')
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ClipError('Only public HTTP(S) URLs without credentials are allowed')
        host = parsed.hostname.rstrip('.').lower()
        if host == 'localhost' or host.endswith(('.localhost', '.local', '.internal')) or '%' in host:
            raise ClipError('Local/private source URLs are not allowed')
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            addresses = [ipaddress.ip_address(entry[4][0])
                         for entry in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
        if not addresses or any(not address.is_global or getattr(address, 'ipv4_mapped', None)
                                and not address.ipv4_mapped.is_global for address in addresses):
            raise ClipError('Local/private source URLs are not allowed')
        return list(dict.fromkeys(addresses))[:4]
    except (ValueError, OSError) as exc:
        raise ClipError(f'Cannot validate public URL: {exc}') from exc


def safe_public_url(url):
    public_url_addresses(url)
    return url


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, jojo_addresses, **kwargs):
        self._jojo_addresses = jojo_addresses
        super().__init__(*args, **kwargs)

    def _connect_pinned(self, address, timeout, source_address):
        del address
        last_error = None
        for ip_address in self._jojo_addresses:
            try:
                return socket.create_connection((str(ip_address), self.port), timeout, source_address)
            except OSError as exc:
                last_error = exc
        raise last_error or OSError('No validated public address is reachable')

    def connect(self):
        self._create_connection = self._connect_pinned
        super().connect()


class _PinnedHTTPSConnection(_PinnedHTTPConnection, http.client.HTTPSConnection):
    pass


def _pinned_connection(connection_class, addresses, source_address, *args, **kwargs):
    connection = connection_class(*args, jojo_addresses=addresses, **kwargs)
    if source_address is not None:
        connection.source_address = (source_address, 0)
    return connection


def require_space(folder, needed=256 * 1024 ** 2):
    if shutil.disk_usage(folder).free < needed:
        raise ClipError('Insufficient disk space for clipping')


def _checked_redirect(original_redirect, ctx, request, response, code, message, headers, new_url):
    safe_public_url(new_url)
    ctx.check()
    return original_redirect(request, response, code, message, headers, new_url)


def configure_downloader_transport(downloader, ctx):
    from yt_dlp.networking._urllib import UrllibRH, HTTPHandler as YtdlHTTPHandler, RedirectHandler

    class PublicHTTPHandler(YtdlHTTPHandler):
        def http_open(self, request):
            addresses = public_url_addresses(request.full_url)
            ctx.check()
            connection_class = self._make_conn_class(_PinnedHTTPConnection, request)
            return self.do_open(functools.partial(
                _pinned_connection, connection_class, addresses, self._source_address), request)

        def https_open(self, request):
            addresses = public_url_addresses(request.full_url)
            ctx.check()
            connection_class = self._make_conn_class(_PinnedHTTPSConnection, request)
            return self.do_open(functools.partial(
                _pinned_connection, connection_class, addresses, self._source_address),
                request, context=self._context)

    class PublicOnlyRH(UrllibRH):
        _SUPPORTED_URL_SCHEMES = ('http', 'https')

        def _create_instance(self, *args, **kwargs):
            opener = super()._create_instance(*args, **kwargs)
            for handler in list(opener.handlers):
                if isinstance(handler, YtdlHTTPHandler):
                    opener.handlers.remove(handler)
                    opener.add_handler(PublicHTTPHandler(
                        context=handler._context, source_address=handler._source_address))

            for handler in opener.handlers:
                if isinstance(handler, RedirectHandler):
                    handler.redirect_request = functools.partial(
                        _checked_redirect, handler.redirect_request, ctx)
            return opener

        def _send(self, request):
            ctx.check()
            safe_public_url(request.url)
            return super()._send(request)

    if '_request_director' in downloader.__dict__:
        downloader._request_director.close()
    downloader._request_director = downloader.build_request_director([PublicOnlyRH])


def installed_js_runtimes():
    for name in ('node', 'deno', 'bun', 'quickjs'):
        path = shutil.which(name)
        if path:
            return {name: {'path': path}}
    return {}


def download_source(url, folder, ctx):
    safe_public_url(url)
    try:
        import yt_dlp
        from yt_dlp.globals import plugin_dirs
    except ImportError as exc:
        raise ClipError('Installed yt-dlp is required for URL import') from exc
    plugin_dirs.value = []
    require_space(folder)
    started = time.monotonic()

    def hook(data):
        ctx.check()
        if time.monotonic() - started > 1800:
            raise ClipError('Download exceeded its time limit')
        amount = data.get('downloaded_bytes') or 0
        total = data.get('total_bytes') or data.get('total_bytes_estimate')
        if amount > MAX_BYTES or total and total > MAX_BYTES:
            raise ClipError('Download exceeds 2 GiB')
        used = sum(p.stat().st_size for p in folder.iterdir() if p.is_file())
        if used > MAX_BYTES:
            raise ClipError('Combined download exceeds 2 GiB')
        require_space(folder)
        ctx.status('Downloading authorized source', min(99, 100 * amount / total) if total else None)

    def match_filter(info, *, incomplete=False):
        if info.get('_type') in {'playlist', 'multi_video'} or info.get('is_live') or info.get('live_status') == 'is_live':
            return 'Playlists and live sources are not supported'
        duration = info.get('duration')
        if duration is not None:
            finite(duration, 'Download duration', 0.001, MAX_DURATION)
        elif not incomplete:
            return 'Source must have a known bounded duration'
        size = info.get('filesize') or info.get('filesize_approx')
        if size and size > MAX_BYTES:
            return 'Source exceeds 2 GiB'
        height = info.get('height')
        if height is not None:
            finite(height, 'Downloaded source height (480p maximum)', 1, MAX_DOWNLOAD_HEIGHT)
        ctx.check()
        return None

    class Logger:
        def debug(self, message):
            pass

        def warning(self, message):
            ctx.status(str(message))

        def error(self, message):
            ctx.status(str(message))

    def download_error(exc):
        detail = str(exc).strip()[:500]
        return ClipError('Could not fetch this public video. The site may be unsupported, '
                         'require a login, or block automated access. Private links, playlists '
                         'and livestreams are not imported.' + (f' Details: {detail}' if detail else ''))

    options = {'format': DOWNLOAD_FORMAT,
               'noplaylist': True, 'playlist_items': '1', 'quiet': True, 'no_warnings': False,
               'logger': Logger(), 'progress_hooks': [hook], 'match_filter': match_filter,
               'max_filesize': MAX_BYTES, 'socket_timeout': 15, 'retries': 2, 'fragment_retries': 2,
               'http_headers': {'Accept-Encoding': 'identity'},
               'concurrent_fragment_downloads': 1, 'overwrites': False, 'continuedl': False,
               'cachedir': False, 'cookiefile': None, 'cookiesfrombrowser': None,
               'external_downloader': None, 'postprocessors': [], 'remote_components': [],
               'js_runtimes': installed_js_runtimes(), 'plugin_dirs': [], 'proxy': ''}
    with yt_dlp.YoutubeDL(options) as downloader:
        configure_downloader_transport(downloader, ctx)
        original_open = downloader.urlopen

        def guarded_open(request):
            requested_url = request if isinstance(request, str) else request.url
            safe_public_url(requested_url)
            ctx.check()
            response = original_open(request)
            try:
                safe_public_url(response.url)
            except Exception:
                response.close()
                raise
            return response

        downloader.urlopen = guarded_open
        ctx.status('Reading authorized source metadata; CDN requests are controlled by yt-dlp')
        try:
            info = downloader.extract_info(url, download=False)
        except ClipError:
            raise
        except Exception as exc:
            raise download_error(exc) from exc
        if not isinstance(info, dict) or info.get('_type') in {'playlist', 'multi_video'} or info.get('entries') is not None:
            raise ClipError('A single video source is required')
        rejected = match_filter(info)
        if rejected:
            raise ClipError(rejected)
        formats = info.get('requested_formats') or [info]
        if not isinstance(formats, list) or not 1 <= len(formats) <= 2:
            raise ClipError('Unexpected source stream count')
        video_count = 0
        for selected in formats:
            if not isinstance(selected, dict):
                raise ClipError('Invalid selected source stream')
            if selected.get('vcodec') != 'none':
                finite(selected.get('height'), 'Selected video height (480p maximum)', 1, MAX_DOWNLOAD_HEIGHT)
                video_count += 1
            if selected.get('protocol') not in {'http', 'https'} or selected.get('has_drm'):
                raise ClipError('Only direct unencrypted HTTP(S) media streams are supported; external downloaders are disabled')
            safe_public_url(selected.get('url'))
        if video_count != 1:
            raise ClipError('Exactly one known video stream at 480p or lower is required')
        formats = sorted(formats, key=lambda selected: selected.get('vcodec') == 'none')
        expected_bytes = sum(selected.get('filesize') or selected.get('filesize_approx') or 0 for selected in formats)
        require_space(folder, min(MAX_BYTES, expected_bytes) + 256 * 1024 ** 2)
        downloaded = []
        for index, selected in enumerate(formats):
            ctx.check()
            item = dict(info)
            for key in ('requested_formats', 'requested_downloads', '__postprocessors', 'entries'):
                item.pop(key, None)
            item.update(selected)
            item['filepath'] = str(folder / f'stream-{index}.media')
            downloader.params['outtmpl'] = {'default': item['filepath']}
            try:
                downloader.process_info(item)
            except ClipError:
                raise
            except Exception as exc:
                raise download_error(exc) from exc
            path = Path(item['filepath'])
            if not path.is_file():
                raise ClipError('Downloader did not produce a complete media file')
            downloaded.append(path)
        ctx.check()
        output = folder / 'source.mp4'
        command = ffmpeg_command()
        for path in downloaded:
            command += ['-i', str(path)]
        command += ['-map', '0:v:0']
        command += ['-map', '1:a:0'] if len(downloaded) == 2 else ['-map', '0:a:0?']
        command += ['-c', 'copy', '-movflags', '+faststart', str(output)]
        run_process(command, ctx, 600)
        if output.stat().st_size > MAX_BYTES:
            raise ClipError('Merged source exceeds 2 GiB')
        for path in downloaded:
            path.unlink()
        return output, str(info.get('title') or 'Authorized source')


RIGHTS_CONFLICT = 'rights_conflict'
RIGHTS_DECISIONS = {'keep_saved', 'update_saved'}


def find_saved_project(source):
    """The project already saved for this exact link or local path, if its file survives.

    Looking it up before downloading is what keeps a second run of the same link
    from spending the quota again on a video that is already on disk.
    """
    if not isinstance(source, str) or not source.strip():
        return None, None
    wanted = source.strip()
    local = None if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', wanted) else Path(wanted).expanduser().resolve()
    folder = state_root() / 'projects'
    if not folder.is_dir():
        return None, None
    for path in sorted(folder.glob('*.json'), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            project = load_project(path)
        except (ClipError, OSError, ValueError):
            continue
        matched = project['url'] == wanted if local is None else Path(project['source']) == local
        if matched and Path(project['source']).is_file():
            return project, str(path)
    return None, None


def resolve_rights(project, rights, params, ctx):
    """A saved consent record is never overwritten by silence.

    The caller either keeps it, or explicitly replaces it and the old record is
    kept in the project so the change is auditable.
    """
    saved = project['rights']
    if saved == rights:
        return
    if saved.get('basis') == rights.get('basis') == STUDY_BASIS:
        # A study record is a restriction, not a permission, and the note only
        # names which topic sent us to the page. Measured 2026-12-17 on the live
        # ship shift: the diet shelf row had already been watched for another
        # topic, so the notes differed, `saved == rights` was false, and the
        # unattended run was told "this source is already recorded as
        # 'reference_study'" -- it shipped from articles with no watched source
        # for a file that was already on disk. Keeping the saved record (never
        # replacing it) is the same decision the caller would make by hand.
        ctx.status(f"Keeping the saved study record for this source "
                   f"({saved['basis']}); the topic in the note does not widen it")
        return
    decision = params.get('rights_decision')
    if decision == 'keep_saved':
        ctx.status(f"Keeping the saved rights record ({saved['basis']}) for this source")
        return
    if decision == 'update_saved':
        history = project.setdefault('rights_history', [])
        if len(history) >= 20:
            raise ClipError('This source has too many superseded rights records to add another')
        history.append({**saved, 'replaced_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
        project['rights'] = copy.deepcopy(rights)
        ctx.save()
        ctx.status(f"Rights record replaced ({saved['basis']} -> {rights['basis']}); the previous record stays in the project")
        return
    raise ClipError(
        f"{RIGHTS_CONFLICT}: this source is already recorded as '{saved['basis']}' "
        f"({saved['note'][:80]}) and you asked for '{rights['basis']}'. "
        f"Choose rights_decision=keep_saved to run with the saved record, "
        f"or rights_decision=update_saved to replace it")


def import_source(params, ctx):
    rights = copy.deepcopy(rights_checked(params.get('rights')))
    source = params.get('source')
    if not isinstance(source, str) or not source.strip():
        raise ClipError('A source path or public URL is required')
    owned_folder = None
    completed = False
    url = ''
    try:
        if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', source):
            url = safe_public_url(source)
            saved, saved_path = find_saved_project(url)
            if saved is not None:
                ctx.project, ctx.project_path = saved, saved_path
                ctx.project_revision = saved['revision']
                if hash_source(saved['source'], ctx) != saved['id']:
                    raise ClipError('Original source bytes changed; import the changed source as a new project')
                resolve_rights(saved, rights, params, ctx)
                ctx.status('Reusing the saved source for this link; nothing was downloaded again')
                return
            owned_folder = state_root() / 'sources' / uuid.uuid4().hex
            owned_folder.mkdir(parents=True, exist_ok=False)
            path, title = download_source(url, owned_folder, ctx)
        else:
            path = Path(source).expanduser().resolve()
            title = path.stem
        ctx.status('Checking source fingerprint and video metadata')
        source_id = hash_source(path, ctx)
        metadata = probe(path, ctx)
        if url and metadata['height'] > MAX_DOWNLOAD_HEIGHT:
            raise ClipError('Downloaded source exceeds the 480p limit')
        if metadata['duration'] < 3:
            raise ClipError('Source must be at least three seconds long to make a short')
        project_path = state_root() / 'projects' / (source_id + '.json')
        if project_path.exists():
            project = load_project(project_path)
            ctx.project, ctx.project_path = project, str(project_path)
            ctx.project_revision = project['revision']
            if not Path(project['source']).is_file():
                raise ClipError('Existing project source is missing; restore its original path before resuming')
            if hash_source(project['source'], ctx) != project['id']:
                raise ClipError('Original source bytes changed; import the changed source as a new project')
            resolve_rights(project, rights, params, ctx)
            return
        ctx.project = {'v': 1, 'id': source_id, 'source': str(path.resolve()), 'title': title,
                       **{k: metadata[k] for k in ('duration', 'width', 'height', 'fps', 'has_audio')},
                       'rights': rights, 'url': url, 'transcript': {}, 'candidates': [], 'edits': {}, 'exports': []}
        if url:
            ctx.project['download_checks'] = {'initial_url_public': True, 'request_urls_checked': True,
                                              'max_source_height': MAX_DOWNLOAD_HEIGHT,
                                              'format': DOWNLOAD_FORMAT,
                                              'redirect_policy': 'Every redirect is revalidated and each connection is pinned to a validated public address'}
        ctx.check()
        ctx.save()
        completed = True
    finally:
        if owned_folder and not completed:
            shutil.rmtree(owned_folder, ignore_errors=True)


def attach_project(params, ctx, verify_source=False):
    ctx.project = load_project(params.get('project_path', ''))
    ctx.project_path = str(Path(params['project_path']).resolve())
    ctx.project_revision = ctx.project['revision']
    if verify_source:
        ctx.status('Verifying unchanged original source')
        if hash_source(ctx.project['source'], ctx) != ctx.project['id']:
            raise ClipError('Original source bytes changed; import the changed source as a new project')
    return ctx.project


def load_local_model(model):
    try:
        from faster_whisper import WhisperModel
        from faster_whisper.utils import download_model
        model_path = download_model(model, local_files_only=True)
        return WhisperModel(model_path, device='cpu', compute_type='int8',
                            cpu_threads=max(1, min(8, os.cpu_count() or 1)),
                            num_workers=1, local_files_only=True)
    except Exception as exc:
        raise ClipError(f'Cannot load cached {model} transcription model offline; no model download is permitted: {exc}') from exc


def transcribe(params, ctx):
    project = attach_project(params, ctx, True)
    model_name, language = params.get('model', 'base'), params.get('language', '')
    if model_name not in {'base', 'tiny', 'small'} or not isinstance(language, str) or language and not re.fullmatch('[a-z]{2,3}', language):
        raise ClipError('Choose cached small/base/tiny and an empty or lowercase language code')
    if not project['has_audio']:
        raise ClipError('Source has no audio; manually mark a clip instead of transcribing')
    existing = project['transcript']
    if (existing and existing.get('quality_version') == 2 and existing.get('model') == model_name
            and existing.get('requested_language', existing.get('language')) == language
            and existing.get('source_id') == project['id']):
        ctx.status('Reusing complete cached transcript', 100)
        return
    ctx.status('Loading cached offline transcription model')
    model = load_local_model(model_name)
    try:
        import numpy as np
    except ImportError as exc:
        raise ClipError('Installed NumPy is required for transcription') from exc
    ctx.check()
    segments = []
    unmeasured = 0
    detected_language = language
    duration = project['duration']
    work = state_root() / 'work'
    work.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix='transcribe-', dir=work) as temporary:
            for core_start in range(0, math.ceil(duration), 300):
                ctx.check()
                core_end = min(duration, core_start + 300)
                decode_start, decode_end = max(0, core_start - 1), min(duration, core_end + 1)
                audio_path = Path(temporary) / 'audio.f32'
                run_process(ffmpeg_command() + ['-ss', str(decode_start), '-i', project['source'],
                            '-t', str(decode_end - decode_start), '-vn', '-map', '0:a:0',
                            '-ac', '1', '-ar', '16000', '-f', 'f32le', str(audio_path)], ctx, 180)
                audio = np.fromfile(audio_path, dtype=np.float32)
                audio_path.unlink()
                if not audio.size:
                    raise ClipError('Source audio decoded to no samples')
                iterator, info = model.transcribe(audio, language=language or None, word_timestamps=True,
                                                 vad_filter=True, beam_size=3)
                detected_language = detected_language or info.language
                for segment in iterator:
                    ctx.check()
                    try:
                        quality = {
                            'avg_logprob': finite(getattr(segment, 'avg_logprob', None), 'Transcription average log probability', -10, 0),
                            'no_speech_prob': finite(getattr(segment, 'no_speech_prob', None), 'Transcription no-speech probability', 0, 1),
                            'compression_ratio': finite(getattr(segment, 'compression_ratio', None), 'Transcription compression ratio', 1, 10),
                        }
                    except ClipError as _segq:
                        # One unmeasurable segment is not a broken pipeline. A
                        # Whisper segment whose compression ratio sits outside the
                        # sane band is the model repeating itself over music or
                        # noise -- which is exactly the segment the ranker is
                        # built to distrust -- and killing the whole transcription
                        # over it cost the watch lane its source at 05:29 on
                        # 2026-12-17 ("Transcription compression ratio must be
                        # between 1 and 10") and the shift shipped with nothing
                        # watched. Drop the segment, count it, say so in the
                        # transcript the reviewer reads.
                        unmeasured += 1
                        ctx.status(f'Skipping an unmeasurable segment: {_segq}', 99)
                        continue
                    words = []
                    for word in segment.words or []:
                        if word.start is None or word.end is None:
                            continue
                        ws, we = float(word.start) + decode_start, float(word.end) + decode_start
                        finite(ws, 'Model word start')
                        finite(we, 'Model word end')
                        if not core_start <= (ws + we) / 2 < core_end:
                            continue
                        ws, we = max(core_start, ws), min(core_end, we)
                        if we > ws:
                            words.append({'start': ws, 'end': we, 'word': str(word.word),
                                          'probability': finite(getattr(word, 'probability', None),
                                                                'Transcription word probability', 0, 1)})
                    if words:
                        start, end = words[0]['start'], words[-1]['end']
                        text = ''.join(word['word'] for word in words).strip()
                    else:
                        start = max(core_start, float(segment.start) + decode_start)
                        end = min(core_end, float(segment.end) + decode_start)
                        midpoint = (start + end) / 2
                        if end <= start or segment.words and not core_start <= midpoint < core_end:
                            continue
                        text = str(segment.text).strip()
                    if text:
                        segments.append({'start': start, 'end': end, 'text': text, 'words': words, **quality})
                    ctx.status('Transcribing source audio', min(99, 100 * end / duration))
                ctx.status('Completed audio chunk', min(99, 100 * core_end / duration))
        ctx.check()
        segments.sort(key=lambda item: (item['start'], item['end']))
        project['transcript'] = {'language': detected_language or language or 'und', 'requested_language': language,
                                 'model': model_name, 'quality_version': 2, 'source_id': project['id'],
                                 'unmeasured_segments': unmeasured, 'segments': segments}
        ctx.save()
        ctx.status('Complete transcript saved', 100)
    finally:
        del model


_SENTENCE_END = re.compile(r'[.!?؟。！…][\s\"\'”’»)]*$')


def _sentence_units(segments):
    sentences = []
    for segment in segments:
        words = segment.get('words') or []
        if words:
            pending = []
            for word in words:
                pending.append(word)
                if _SENTENCE_END.search(word['word'].strip()):
                    sentences.append({'start': pending[0]['start'], 'end': pending[-1]['end'],
                                      'text': ''.join(w['word'] for w in pending).strip(),
                                      'boundary_basis': 'punctuation'})
                    pending = []
            if pending:
                sentences.append({'start': pending[0]['start'], 'end': pending[-1]['end'],
                                  'text': ''.join(w['word'] for w in pending).strip(),
                                  'boundary_basis': 'asr_segment'})
            continue
        text = segment['text'].strip()
        if not text:
            continue
        parts = [m.group() for m in re.finditer(r'.*?[.!?؟。！…][\s\"\'”’»)]*|.+$', text, re.S)]
        cursor = 0
        for part in parts:
            span = (segment['end'] - segment['start']) * len(part) / len(text)
            sentences.append({'start': segment['start'] + cursor,
                              'end': segment['start'] + cursor + span, 'text': part.strip(),
                              'boundary_basis': ('punctuation' if _SENTENCE_END.search(part.strip())
                                                 else 'asr_segment')})
            cursor += span
    return [sentence for sentence in sentences if sentence['text'] and sentence['end'] > sentence['start']]


def select_candidates(project, min_seconds=15, max_seconds=60, count=5):
    minimum = finite(min_seconds, 'Minimum clip duration', 3, 180)
    maximum = finite(max_seconds, 'Maximum clip duration', minimum, 180)
    if type(count) is not int or not 1 <= count <= 50:
        raise ClipError('Candidate count must be between 1 and 50')
    sentences = _sentence_units(project.get('transcript', {}).get('segments', []))
    windows = []
    for index, sentence in enumerate(sentences):
        texts = []
        for ending in sentences[index:]:
            span = ending['end'] - sentence['start']
            if span > maximum:
                break
            texts.append(ending['text'])
            if span < minimum:
                continue
            text = ' '.join(texts)
            lower = text.casefold()
            cues, score = [], 0
            if re.search(r'[?؟].+\w', text):
                cues.append('question followed by context')
                score += 3
            if re.search(r'\b(first|second|finally|step|how to|because|try|remember)\b', lower):
                cues.append('explanation or practical steps')
                score += 3
            if re.search(r'\b(but|however|instead|until|although|then|once|learned)\b', lower):
                cues.append('story or contrast language')
                score += 2
            caution = bool(re.match(r'^(it|this|that|they|he|she|these|those|and|but|so|because)\b', lower))
            if caution:
                cues.append('opening may depend on earlier context')
                score -= 4
            if sentence['text'][:1].islower():
                cues.append('possible mid-sentence opening')
                score -= 3
            if not cues:
                cues.append('complete punctuation-bounded thought')
            title = ' '.join(sentence['text'].split()[:12])
            fingerprint = f"{project['id']}:{sentence['start']:.6f}:{ending['end']:.6f}:{text}"
            candidate = {'id': hashlib.sha256(fingerprint.encode()).hexdigest()[:24], 'title': title,
                         'start': sentence['start'], 'end': ending['end'],
                         'reason': 'Offline transcript suggestion — review context; ' + '; '.join(cues)}
            windows.append((score, span, candidate))
    selected = []
    for _, _, candidate in sorted(windows, key=lambda w: (-w[0], w[1], w[2]['start'], w[2]['id'])):
        if all(candidate['end'] <= other['start'] or candidate['start'] >= other['end'] for other in selected):
            selected.append(candidate)
            if len(selected) == count:
                break
    return sorted(selected, key=lambda item: item['start'])


def _context_opening(text):
    lower = text.casefold().lstrip(chr(34) + chr(39) + chr(0x201c) + chr(0x201d) + chr(0x2018) + chr(0x2019) + chr(40) + chr(91) + chr(123))
    latin = re.match(r'^(it|this|that|they|he|she|these|those|and|but|so|because)\b', lower)
    arabic = re.match(
        r'^(?:هو|هي|هذا|هذه|ذلك|تلك|هم|هؤلاء|إنهم|انهم|لكن|ثم|لأن|أنه|انه|'
        r'ده|دي|دول|ها|آه|ايه|إيه|يعني|طبعا|المهم|بس|كده|برضه|اه)\b', lower)
    arabic_after = re.match(r'^(?:بعد|قبل)[\s\u064b-\u065f]*ما\b', lower)
    arabic_continuation = re.match(
        r'^(?:و|ف)(?:هو|هي|هذا|هذه|ذلك|تلك|هم|هؤلاء|إنهم|انهم|لكن|ثم|لأن|أنه|انه|'
        r'ده|دي|دول|ها|آه|ايه|إيه|يعني|طبعا|المهم|بس|كده|برضه|اه|'
        r'(?:بعد|قبل)[\s\u064b-\u065f]*ما\b|في|من|إلى|الى|على|أن|ان)', lower)
    arabic_definite_after = re.match(
        r'^(?:و|ف)ال[^\s]{2,}\s+(?:بعد|قبل)[\s\u064b-\u065f]*ما\b', lower)
    return bool(latin or arabic or arabic_after or arabic_continuation or arabic_definite_after) or text[:1].islower()


def select_event_candidates(project, min_seconds=3, max_seconds=60, count=20, signals=None):
    minimum = finite(min_seconds, 'Minimum clip duration', 3, 60)
    maximum = finite(max_seconds, 'Maximum clip duration', minimum, 60)
    if type(count) is not int or not 1 <= count <= 50:
        raise ClipError('Candidate count must be between 1 and 50')
    sentences = _sentence_units(project.get('transcript', {}).get('segments', []))
    duration = finite(project.get('duration'), 'Source duration', 0.001)
    signals = signals if isinstance(signals, dict) else {}
    scene_cuts = sorted({float(item) for item in signals.get('scene_cuts', [])
                         if isinstance(item, (int, float)) and math.isfinite(item)})
    audio_peaks = [item for item in signals.get('audio_peaks', []) if isinstance(item, dict)]
    visual_samples = [item for item in signals.get('visual_samples', []) if isinstance(item, dict)]

    def nearest_after(items, moment, horizon, keys=('timestamp', 'time')):
        values = []
        for item in items:
            if isinstance(item, dict):
                value = next((float(item.get(key)) for key in keys
                              if isinstance(item.get(key), (int, float))), None)
            elif not keys and isinstance(item, (int, float)):
                value = float(item)
            else:
                value = None
            if value is None or not math.isfinite(value):
                continue
            if moment - 0.05 <= value <= moment + horizon:
                values.append((value, item))
        return min(values, key=lambda pair: pair[0]) if values else None

    def rows_between(start, end):
        rows = []
        for sample in visual_samples:
            value = sample.get('timestamp', sample.get('time'))
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                continue
            if start <= float(value) <= end and isinstance(sample.get('scores'), dict):
                rows.append((float(value), sample))
        return rows

    def top_visual(row, label, minimum=0.18):
        sample = row[1]
        scores = sample.get('scores', {})
        ordered = sorted(((float(value or 0), key) for key, value in scores.items()), reverse=True)
        if not ordered or ordered[0][1] != label or ordered[0][0] < minimum:
            return 0.0
        return ordered[0][0]

    windows = []
    for index, sentence in enumerate(sentences):
        if _context_opening(sentence['text']):
            continue
        for ending_index in range(index, len(sentences)):
            ending = sentences[ending_index]
            speech_span = ending['end'] - sentence['start']
            if speech_span > maximum + 0.001:
                break
            if speech_span < minimum - 0.001:
                continue
            if not _SENTENCE_END.search(ending['text'].strip()):
                if ending.get('boundary_basis') != 'asr_segment':
                    continue
                following = sentences[ending_index + 1] if ending_index + 1 < len(sentences) else None
                pause = (following['start'] - ending['end']) if following else (duration - ending['end'])
                if pause < 0.4:
                    continue
            group = sentences[index:ending_index + 1]
            boundary_basis = ending.get('boundary_basis', 'punctuation')
            opening_basis = sentence.get('boundary_basis', 'punctuation')
            text = ' '.join(item['text'] for item in group)
            lower = text.casefold()
            words = re.findall(r'[\w\u0600-\u06ff]+', lower)
            if not words:
                continue
            lead_room = sentence['start'] - (sentences[index - 1]['end'] if index else 0)
            tail_room = sentences[ending_index + 1]['start'] - ending['end'] if ending_index + 1 < len(sentences) else duration - ending['end']
            lead = min(0.75, max(0.0, lead_room), sentence['start'])
            tail_reason = 'sentence boundary'
            tail = min(0.45, max(0.0, tail_room))
            peak = nearest_after(audio_peaks, ending['end'], 3.0)
            peak = peak if peak and peak[1].get('speech_overlap') is not True else None
            cut = nearest_after(scene_cuts, ending['end'], 3.0, keys=())
            visual_rows = rows_between(ending['end'] - 0.1, ending['end'] + 3.0)
            celebration = max((top_visual(row, 'crowd_celebration') for row in visual_rows), default=0.0)
            if celebration >= 0.18:
                tail = max(tail, 1.4)
                tail_reason = 'visual celebration similarity after final word'
            elif peak:
                tail = max(tail, min(2.2, peak[0] - ending['end'] + 0.8))
                tail_reason = 'non-speech audio energy after final word'
            elif cut:
                tail = max(tail, min(2.0, cut[0] - ending['end'] + 0.9))
                tail_reason = 'scene change after final word'
            if speech_span + lead + tail > maximum + 0.001:
                available = maximum - speech_span
                if available < 0:
                    continue
                lead = min(lead, available * 0.25)
                tail = min(tail, max(0.0, available - lead))
            start = max(0.0, sentence['start'] - lead)
            end = min(duration, ending['end'] + tail)
            if end - start < minimum - 0.001 or end > duration + 0.001:
                continue
            opening = ' '.join(group[0]['text'].split()[:10]).casefold()
            reasons = []
            score = 0.0
            if re.search(r'[?؟]', opening) or re.match(r'^(how|why|what|if|imagine|ماذا|لماذا|كيف|اذا|تخيل)\b', opening):
                reasons.append('question or curiosity opening')
                score += 5
            if re.search(r'\b(first|second|finally|step|because|try|remember|secret|mistake|before|after|never|always)\b', opening) or re.search(r'(أول|ثاني|أخيرا|خطوة|لأن|جرب|تذكر|سر|خطأ|قبل|بعد|أبدا|دائما)', opening):
                reasons.append('promise or practical opening')
                score += 4
            if re.search(r'\b(but|however|instead|until|although|then|once|learned|result|proof|finally|react|celebrat)\w*\b', lower) or re.search(r'(لكن|بدلا|حتى|ثم|تعلمت|نتيجة|دليل|أخيرا|احتفل|ردة فعل)', lower):
                reasons.append('contrast, story or payoff')
                score += 3
            if re.search(r'\d', text):
                reasons.append('specific information')
                score += 1.5
            speaking = sum(item['end'] - item['start'] for item in group)
            rate = len(words) / max(speaking, 0.001)
            if 1.4 <= rate <= 4.2:
                score += 2
            else:
                score -= min(3, abs(rate - 2.6))
            gaps = [b['start'] - a['end'] for a, b in zip(group, group[1:])]
            if gaps and max(gaps) <= 1.25:
                reasons.append('continuous thought')
                score += 1
            if len(set(words)) / len(words) > 0.55:
                score += 1
            if len(group) <= 8:
                score += 1
            if 12 <= end - start <= 45:
                score += 1
            if any(start - 0.6 <= cut_time <= start + 0.6 for cut_time in scene_cuts):
                score += 0.5
                reasons.append('starts at a measured scene boundary')
            if tail_reason != 'sentence boundary':
                score += 1.5
                reasons.append(tail_reason)
            action = max((top_visual(row, 'basketball_action')
                          for row in rows_between(start, end)), default=0.0)
            talking = max((top_visual(row, 'person_talking_to_camera')
                           for row in rows_between(start, end)), default=0.0)
            if action >= 0.18:
                score += 2
                reasons.append('visual action similarity inside event')
            if talking >= 0.18:
                score += 0.5
                reasons.append('talking-head visual context')
            if boundary_basis == 'asr_segment':
                reasons.append('ASR-segment-bounded event; semantic completeness review required')
            else:
                reasons.append('complete sentence-bounded event; payoff tail is evidence-based')
            reasons.append('editorial priority only; audience performance not measured')
            title = ' '.join(sentence['text'].split()[:12])[:500]
            fingerprint = f"{project['id']}:{start:.6f}:{end:.6f}:{text}"
            windows.append({'id': hashlib.sha256(fingerprint.encode()).hexdigest()[:24],
                            'title': title, 'start': round(start, 6), 'end': round(end, 6),
                            'reason': 'Offline event ranking — ' + '; '.join(reasons),
                            'priority_score': round(score, 3),
                            'speech_start': sentence['start'], 'speech_end': ending['end'],
                            'features': {'words': len(words), 'sentences': len(group),
                                         'duration': round(end - start, 3),
                                         'opening_boundary_basis': opening_basis,
                                         'ending_boundary_basis': boundary_basis,
                                         'payoff_tail_seconds': round(end - ending['end'], 3),
                                         'payoff_tail_basis': tail_reason,
                                         'ending_pause_seconds': round(tail_room, 3),
                                         'words_per_speaking_second': round(rate, 3),
                                         'max_internal_pause': round(max(gaps, default=0), 3),
                                         'visual_action_similarity': round(action, 4),
                                         'talking_head_similarity': round(talking, 4)},
                            'score_type': 'predicted_editorial_priority',
                            'measurement': {'basis': 'multimodal_signals' if (scene_cuts or audio_peaks or visual_samples) else 'transcript_only',
                                            'transcript_boundary': ('measured_punctuation'
                                                                   if boundary_basis == 'punctuation'
                                                                   else 'asr_segment_fallback'),
                                            'scene_change': 'measured' if scene_cuts else 'not_measured',
                                            'audio_energy': 'measured_energy_only' if audio_peaks else 'not_measured',
                                            'visual': 'inferred_similarity' if visual_samples else 'not_measured',
                                            'reaction': 'not_proven',
                                            'audience_performance': 'not_measured'}})
    selected = []
    token_sets = []
    all_sentences = sentences
    for candidate in sorted(windows, key=lambda item: (-item['priority_score'], item['features']['duration'], item['start'], item['id'])):
        candidate_length = candidate['end'] - candidate['start']
        if any((min(candidate['end'], old['end']) - max(candidate['start'], old['start'])) /
               max(0.001, min(candidate_length, old['end'] - old['start'])) >= 0.70 for old in selected):
            continue
        text = ' '.join(item['text'] for item in all_sentences
                        if item['start'] < candidate['end'] and item['end'] > candidate['start']).casefold()
        current = set(re.findall(r'[\w\u0600-\u06ff]+', text))
        if any(len(current & old) / max(1, len(current | old)) >= 0.68 for old in token_sets):
            continue
        selected.append(candidate)
        token_sets.append(current)
        if len(selected) == count:
            break
    return sorted(selected, key=lambda item: (-item['priority_score'], item['start']))


def select_peak_candidates(project, target_seconds=30, count=20, signals=None):
    return select_event_candidates(project, target_seconds, target_seconds, count, signals)


def _kept_candidates(project):
    return [candidate for candidate in project.get('candidates', [])
            if candidate.get('manual') is True or project.get('edits', {}).get(candidate['id'], {}).get('approved') is True]


def _merge_candidates(project, incoming, count):
    merged = _kept_candidates(project)
    for candidate in incoming:
        if candidate['id'] in {item['id'] for item in merged}:
            continue
        if any(candidate['start'] < item['end'] and candidate['end'] > item['start'] for item in merged):
            continue
        merged.append(candidate)
        if len(merged) >= count:
            break
    return sorted(merged, key=lambda item: (item['start'], item['end'], item['id']))


def suggest(params, ctx):
    project = attach_project(params, ctx)
    ctx.check()
    count = params.get('count', 5)
    if type(count) is not int or not 1 <= count <= 50:
        raise ClipError('Candidate count must be between 1 and 50')
    suggestions = select_candidates(project, params.get('min_seconds', 15), params.get('max_seconds', 60), 50)
    project['candidates'] = _merge_candidates(project, suggestions, count)
    candidate_ids = {candidate['id'] for candidate in project['candidates']}
    project['edits'] = {key: value for key, value in project['edits'].items() if key in candidate_ids}
    ctx.save()
    ctx.status(f"Saved {len(project['candidates'])} offline suggestions; manual and approved cuts were kept", 100)


def review(params, ctx):
    project = attach_project(params, ctx)
    count = params.get('count', 5)
    if type(count) is not int or not 1 <= count <= 12:
        raise ClipError('Choose between one and twelve moments for local review')
    from clip_ranker import review_candidates
    reviewed = review_candidates(project, count, ctx.cancel, ctx.emit)
    ctx.check()
    project['candidates'] = _merge_candidates(project, reviewed, count)
    candidate_ids = {candidate['id'] for candidate in project['candidates']}
    project['edits'] = {key: value for key, value in project['edits'].items() if key in candidate_ids}
    ctx.save()
    ctx.status(f"Saved {len(project['candidates'])} locally reviewed moments; human approval is still required", 100)


def validate_edit(edit, project, require_approval=False):
    return validate_edit_shape(edit, project['duration'],
                               {item['id'] for item in project['candidates']}, require_approval)


def _caption_language(project):
    return 'ar' if (project.get('transcript', {}).get('language') or '').casefold().startswith('ar') else 'latin'


def _caption_words(project, start, end):
    rows = []
    for segment in project.get('transcript', {}).get('segments', []):
        for word in segment.get('words', []):
            if float(word['end']) > start and float(word['start']) < end:
                rows.append(word)
    return sorted(rows, key=lambda item: (item['start'], item['end']))


def _caption_text(words):
    text = ''.join(str(word.get('word', '')) for word in words)
    return re.sub(r'[ \t]+', ' ', text).strip()


def caption_cues(project, start, end):
    start, end = finite(start, 'Caption interval start', 0, project['duration']), finite(end, 'Caption interval end', 0, project['duration'])
    if end <= start:
        raise ClipError('Caption interval must have positive duration')
    words = _caption_words(project, start, end)
    if not words:
        rows = []
        for segment in project.get('transcript', {}).get('segments', []):
            if segment.get('words') or segment['end'] <= start or segment['start'] >= end or not segment.get('text', '').strip():
                continue
            rows.append({'start': max(start, segment['start']), 'end': min(end, segment['end']),
                         'text': re.sub(r'\s+', ' ', segment['text']).strip()})
        return rows
    arabic = _caption_language(project) == 'ar'
    max_chars = 34 if arabic else 48
    max_duration = 3.2 if arabic else 3.8
    cues, group = [], []
    for index, word in enumerate(words):
        candidate = group + [word]
        text = _caption_text(candidate)
        duration = float(word['end']) - float(group[0]['start']) if group else 0
        previous = words[index - 1] if index else None
        gap = float(word['start']) - float(previous['end']) if previous else 0
        if group and (len(text) > max_chars or duration > max_duration or gap > 0.85):
            carry = []
            while len(group) > 1 and gap <= 0.85:
                next_group = carry + [word]
                next_duration = min(end, float(word['end'])) - max(start, float(next_group[0]['start']))
                if len(_caption_text(next_group)) <= next_duration * (18 if arabic else 20):
                    break
                carry.insert(0, group.pop())
            cs, ce = max(start, float(group[0]['start'])), min(end, float(group[-1]['end']))
            if ce > cs:
                cues.append({'start': cs, 'end': ce, 'text': _caption_text(group)})
            group = carry
        group.append(word)
        boundary = bool(_SENTENCE_END.search(str(word['word']).strip()))
        if boundary and len(_caption_text(group)) >= 12:
            cs, ce = max(start, float(group[0]['start'])), min(end, float(group[-1]['end']))
            if ce > cs:
                cues.append({'start': cs, 'end': ce, 'text': _caption_text(group)})
            group = []
    if group:
        cs, ce = max(start, float(group[0]['start'])), min(end, float(group[-1]['end']))
        if ce > cs:
            cues.append({'start': cs, 'end': ce, 'text': _caption_text(group)})
    return cues


def _normalized_caption_tokens(text):
    return re.findall(r'[^\W_]+', text.casefold(), re.UNICODE)


def _caption_lines(text, language, width, font_size):
    max_width = width * 0.86
    try:
        from PIL import ImageFont
        path = 'C:/Windows/Fonts/arial.ttf' if os.name == 'nt' else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        font = ImageFont.truetype(path, font_size) if Path(path).is_file() else ImageFont.load_default()
        measure = lambda value: float(font.getlength(value))
    except Exception:
        font = None
        measure = lambda value: len(value) * font_size * (0.58 if language == 'ar' else 0.52)
    lines, current = [], ''
    tokens = text.split()
    for token in tokens:
        candidate = f'{current} {token}'.strip()
        if current and measure(candidate) > max_width:
            lines.append(current)
            current = token
        else:
            current = candidate
    if current:
        lines.append(current)
    if font is not None:
        bounded = []
        for line in lines:
            while measure(line) > max_width and len(line) > 1:
                cut = len(line)
                while cut > 1 and measure(line[:cut]) > max_width:
                    cut -= 1
                bounded.append(line[:cut])
                line = line[cut:]
            if line:
                bounded.append(line)
        lines = bounded
    return lines


def validate_caption_proof(project, start, end, captions, layout='portrait-fit', font_size=48):
    issues = []
    if not isinstance(captions, list) or not captions:
        return {'ok': False, 'issues': ['No caption cues were supplied'], 'coverage': 0.0}
    previous_end = 0.0
    max_cps, max_lines, max_width_ratio, max_duration = 0.0, 0, 0.0, 0.0
    all_text = []
    for cue in captions:
        try:
            cs, ce = interval(cue, project['duration'], 'Caption proof')
        except ClipError as exc:
            issues.append(str(exc))
            continue
        if cs < start - 0.001 or ce > end + 0.001:
            issues.append('Caption extends outside the selected clip')
        if cs < previous_end - 0.001:
            issues.append('Caption cues overlap')
        previous_end = ce
        text = str(cue.get('text', '')).strip()
        all_text.append(text)
        duration = ce - cs
        cps = len(text) / duration if duration > 0 else 999
        max_cps = max(max_cps, cps)
        max_duration = max(max_duration, duration)
        if duration < 0.4:
            issues.append('Caption cue is too short to read')
        if duration > 4.2:
            issues.append('Caption cue is too long')
        if cps > (18 if _caption_language(project) == 'ar' else 20) + 0.001:
            issues.append(f'Caption reading speed is too high ({cps:.1f} CPS)')
        width, height = dimensions(project, {'layout': layout})
        lines = _caption_lines(text, _caption_language(project), width, font_size)
        max_lines = max(max_lines, len(lines))
        if len(lines) > 2:
            issues.append('Caption needs more than two lines')
        try:
            from PIL import ImageFont
            path = 'C:/Windows/Fonts/arial.ttf' if os.name == 'nt' else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
            face = ImageFont.truetype(path, font_size) if Path(path).is_file() else ImageFont.load_default()
            ratio = max((float(face.getlength(line)) / width for line in lines), default=0)
        except Exception:
            ratio = max((len(line) * font_size * .6 / width for line in lines), default=0)
        max_width_ratio = max(max_width_ratio, ratio)
        if ratio > 0.87:
            issues.append('Caption exceeds the horizontal safe zone')
        if len(lines) * font_size * 1.25 > height * 0.24:
            issues.append('Caption block exceeds the vertical safe zone')
    expected = _caption_words(project, start, end)
    if expected:
        expected_tokens = _normalized_caption_tokens(_caption_text(expected))
        actual_tokens = _normalized_caption_tokens(' '.join(all_text))
    else:
        expected_text = ' '.join(segment.get('text', '') for segment in project.get('transcript', {}).get('segments', [])
                                 if segment['end'] > start and segment['start'] < end)
        expected_tokens = _normalized_caption_tokens(expected_text)
        actual_tokens = _normalized_caption_tokens(' '.join(all_text))
    matched = sum((Counter(actual_tokens) & Counter(expected_tokens)).values())
    coverage = matched / len(expected_tokens) if expected_tokens else (1.0 if actual_tokens else 0.0)
    if coverage < 0.999:
        issues.append(f'Transcript word coverage is only {coverage:.1%}')
    return {'ok': not issues, 'issues': issues[:30], 'coverage': round(coverage, 6),
            'cues': len(captions), 'max_cps': round(max_cps, 3), 'max_cue_seconds': round(max_duration, 3),
            'max_lines': max_lines, 'max_width_ratio': round(max_width_ratio, 4),
            'safe_zone': {'horizontal_fraction': 0.86, 'vertical_fraction': 0.24},
            'transcript_tokens': len(expected_tokens), 'caption_tokens': len(actual_tokens),
            'readability_measured': True, 'appeal_measured': False}


def ass_escape(text):
    return text.replace('\\', '＼').replace('{', '｛').replace('}', '｝').replace('\r\n', '\n').replace('\r', '\n').replace('\n', r'\N').replace('\x00', '')


def subtitle_time(seconds, ass=False):
    scale = 100 if ass else 1000
    ticks = max(0, round(seconds * scale))
    hours, remainder = divmod(ticks, 3600 * scale)
    minutes, remainder = divmod(remainder, 60 * scale)
    seconds, fraction = divmod(remainder, scale)
    return f'{hours}:{minutes:02}:{seconds:02}.{fraction:02}' if ass else f'{hours:02}:{minutes:02}:{seconds:02},{fraction:03}'


def write_subtitles(edit, folder, width, height):
    captions = edit['caption_segments'] if edit['captions'] else []
    folder = Path(folder)
    size = max(8, round(edit['font_size'] * width / 720))
    margin_x, margin_y = round(width * 0.07), round(height * 0.08)
    header = (f'[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n'
              '[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
              f'Style: Default,Arial,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,{max(1, width / 360):.2f},0,2,{margin_x},{margin_x},{margin_y},1\n'
              '[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n')
    ass_lines, srt_lines = [header], []
    ass_path = str(folder / 'captions.ass')
    arabic_plan = []
    has_arabic = any(re.search(r'[\u0590-\u08FF]', str(row.get('text', ''))) for row in captions)
    if has_arabic:
        try:
            from video_engine import build_arabic_caption_plan
            script, durations = [], []
            for row in captions:
                script.append({'text': str(row['text'])})
                durations.append(float(row['end']) - float(row['start']))
            arabic_plan = build_arabic_caption_plan(script, durations, ass_path)
            for item in arabic_plan:
                row = captions[item['line_index']]
                item['start'] = float(row['start']) - edit['start']
                item['end'] = float(row['end']) - edit['start']
                scale = height / 1920
                item['font_size'] = max(12, round(item['font_size'] * scale))
                item['y'] = item['y'] * scale
        except Exception as exc:
            raise ClipError(f'Arabic captions could not be shaped: {exc}') from exc
    from video_engine import is_power_word
    line_step = round(size * 1.22)
    for index, segment in enumerate(captions, 1):
        start, end = segment['start'] - edit['start'], segment['end'] - edit['start']
        text = str(segment['text'])
        srt_lines.append(f'{index}\n{subtitle_time(start)} --> {subtitle_time(end)}\n{text.replace(chr(0), "")}\n\n')
        if re.search(r'[\u0590-\u08FF]', text):
            continue
        lines = _caption_lines(text, 'latin', width, size)
        top = round(height * 0.64) - (len(lines) - 1) * line_step / 2
        for line_index, line in enumerate(lines):
            parts = []
            for word in line.split():
                escaped = ass_escape(word)
                parts.append(('{\\c&H7FFF00&}' + escaped + '{\\c&HFFFFFF&}')
                             if is_power_word(word.casefold()) else escaped)
            y = top + line_index * line_step
            pop = (f'{{\\an8\\move({width / 2:.1f},{y + 12:.1f},{width / 2:.1f},{y:.1f},0,140)'
                   '\\fad(60,60)\\t(0,120,\\fscx104\\fscy104)\\t(120,200,\\fscx100\\fscy100)}')
            ass_lines.append(f'Dialogue: 0,{subtitle_time(start, True)},{subtitle_time(end, True)},Default,,0,0,0,,{pop}{" ".join(parts)}\n')
    (folder / 'captions.ass').write_text(''.join(ass_lines), encoding='utf-8')
    (folder / 'captions.srt').write_text(''.join(srt_lines), encoding='utf-8')
    extra_filters = []
    if arabic_plan:
        from video_engine import _arabic_drawtext_filter
        for item in arabic_plan:
            expression = _arabic_drawtext_filter(item)
            border = max(1, round(item['font_size'] / 22))
            box = max(2, round(border * 2))
            expression = expression.replace(':boxborderw=14', f':boxborderw={box}')
            expression = expression.replace(':borderw=3', f':borderw={border}')
            expression = expression.replace('-14*(', f'-{max(3, border)}*(')
            extra_filters.append(expression)
    return extra_filters


def dimensions(project, edit, preview=False):
    if edit['layout'].startswith('portrait'):
        width, height = 720, 1280
    elif edit['layout'] == 'square-fit':
        width, height = 720, 720
    else:
        ratio = min(1, 1920 / max(project['width'], project['height']))
        width, height = max(2, int(project['width'] * ratio) // 2 * 2), max(2, int(project['height'] * ratio) // 2 * 2)
    if preview:
        width, height = max(2, width // 4 * 2), max(2, height // 4 * 2)
    return width, height


def video_filter(project, edit, width, height, extra_filters=None):
    source_width, source_height = project['width'], project['height']
    filters = ['setpts=PTS-STARTPTS', f'scale={source_width}:{source_height}', 'setsar=1']
    if edit['layout'] == 'portrait-crop':
        filters += [f'scale={width}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2',
                    f"crop={width}:{height}:(iw-ow)*{edit['crop_x']:.8f}:(ih-oh)/2"]
    else:
        filters += [f'scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2',
                    f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black']
    filters += ['setsar=1']
    if edit['captions']:
        filters += ['ass=filename=captions.ass']
    if extra_filters:
        filters += list(extra_filters)
    return ','.join(filters)


def verify_render(path, edit, width, height, has_audio, ctx):
    if not path.is_file() or path.stat().st_size < 1000:
        raise ClipError('Rendered output is empty')
    metadata = probe(path, ctx)
    expected = edit['end'] - edit['start']
    tolerance = max(0.15, 2 / metadata['fps'])
    if abs(metadata['duration'] - expected) > tolerance:
        raise ClipError('Rendered duration does not match the selected interval')
    if (metadata['width'], metadata['height']) != (width, height) or metadata['has_audio'] != has_audio:
        raise ClipError('Rendered dimensions/audio do not match the requested output')
    raw = json.loads(run_process([executable('ffprobe'), '-v', 'error', '-count_frames', '-show_streams', '-of', 'json', str(path)], ctx, 300))
    video = next(s for s in raw['streams'] if s.get('codec_type') == 'video')
    frames = int(video.get('nb_read_frames') or 0)
    expected_frames = round(expected * metadata['fps'])
    if (frames < 2 or abs(frames - expected_frames) > max(2, math.ceil(metadata['fps'] * 0.1))
            or video.get('codec_name') != 'h264' or video.get('pix_fmt') != 'yuv420p'):
        raise ClipError('Rendered video has missing frames or incorrect encoding')
    if has_audio:
        audio = next(s for s in raw['streams'] if s.get('codec_type') == 'audio')
        if audio.get('codec_name') != 'aac' or int(audio.get('nb_read_frames') or 0) < 1:
            raise ClipError('Rendered audio is empty or not AAC')
        try:
            audio_duration = float(audio.get('duration') or 0)
        except (TypeError, ValueError) as exc:
            raise ClipError('Rendered audio duration is missing') from exc
        if abs(audio_duration - expected) > max(0.25, tolerance):
            raise ClipError('Rendered audio duration does not match the clip')
    run_process(ffmpeg_command() + ['-xerror', '-i', str(path), '-map', '0:v:0', '-map', '0:a:0?', '-f', 'null', '-'], ctx, 300)
    return {'duration': metadata['duration'], 'expected_duration': expected, 'duration_tolerance': tolerance,
            'width': width, 'height': height, 'has_audio': has_audio, 'frames': frames,
            'full_decode': True, 'bytes': path.stat().st_size}


def verify_output_receipts(outputs, action, project):
    if action not in {'preview', 'export', 'export_batch'}:
        raise ClipError('Unknown render action')
    if not isinstance(outputs, list) or not outputs or any(not isinstance(path, str) for path in outputs):
        raise ClipError('Render receipt has no output files')
    paths = [Path(path) for path in outputs]
    if any(not path.is_absolute() or not path.is_file() for path in paths):
        raise ClipError('A rendered output file is missing')
    videos = [path for path in paths if path.suffix.lower() == '.mp4']
    receipts = [path for path in paths if path.suffix.lower() == '.json']
    expected_status = 'preview' if action == 'preview' else 'exported'
    expected_count = len(videos)
    if expected_count < 1 or len(receipts) != expected_count:
        raise ClipError('Render receipt does not match the finished video count')
    covered = set()
    for receipt_path in receipts:
        try:
            receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise ClipError('Cannot read the render receipt') from exc
        if (not isinstance(receipt, dict) or receipt.get('v') != 1
                or receipt.get('status') != expected_status
                or receipt.get('source_id') != project['id']
                or receipt.get('source') != project['source']
                or receipt.get('rights') != project['rights']):
            raise ClipError('Render receipt identity does not match this project')
        files = receipt.get('files')
        if (not isinstance(files, list) or len(files) != 3
                or [Path(path).suffix.lower() for path in files] != ['.mp4', '.srt', '.json']
                or any(not isinstance(path, str) or not Path(path).is_file() for path in files)):
            raise ClipError('Render receipt does not name a complete video, caption and receipt set')
        if Path(files[2]).resolve() != receipt_path.resolve():
            raise ClipError('Render receipt points to a different sidecar')
        edit = validate_edit_shape(receipt.get('edit'), project['duration'],
                                   require_approval=expected_status == 'exported')
        offsets = receipt.get('source_offsets')
        if (not isinstance(offsets, dict)
                or finite(offsets.get('start'), 'Receipt source start', 0, project['duration']) != edit['start']
                or finite(offsets.get('end'), 'Receipt source end', 0, project['duration']) != edit['end']):
            raise ClipError('Render receipt source offsets do not match the edit')
        checks = validate_receipt_checks(receipt.get('checks'), edit, project, action == 'preview')
        if checks['bytes'] != Path(files[0]).stat().st_size:
            raise ClipError('Render receipt technical checks do not match the video')
        digests = receipt.get('output_sha256')
        if not isinstance(digests, dict):
            raise ClipError('Render receipt has no output fingerprints')
        for path in files[:2]:
            expected = digests.get(path)
            if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
                raise ClipError('Render receipt has an invalid output fingerprint')
            if file_digest(path) != expected:
                raise ClipError('A rendered file changed after its technical check')
        covered.update(str(Path(path).resolve()) for path in files)
    if covered != {str(path.resolve()) for path in paths}:
        raise ClipError('Job outputs contain files outside the verified receipt set')
    return [str(path) for path in videos]


def reuse_export(edit, ctx):
    clean = validate_edit(edit, ctx.project, require_approval=True)
    fields = ('candidate_id', 'start', 'end', 'title', 'layout', 'crop_x',
              'captions', 'caption_segments', 'font_size', 'caption_proof', 'event_completeness')
    for receipt in reversed(ctx.project.get('exports', [])):
        saved = receipt.get('edit', {})
        if (receipt.get('status') != 'exported' or saved.get('approved') is not True
                or any(saved.get(key) != clean.get(key) for key in fields)):
            continue
        try:
            on_disk = json.loads(Path(receipt['files'][2]).read_text(encoding='utf-8'))
            if on_disk != receipt:
                continue
            verify_output_receipts(receipt['files'], 'export', ctx.project)
        except (ClipError, OSError, ValueError, KeyError, TypeError):
            continue
        ctx.outputs.extend(path for path in receipt['files'] if path not in ctx.outputs)
        ctx.status('Reusing verified export; no re-render needed')
        return True
    return False


def render(edit, ctx, preview=False):
    project = ctx.project
    if not preview and (project.get('rights') or {}).get('basis') == STUDY_BASIS:
        raise ClipError(
            'This source is recorded as reference_study: it was downloaded to be '
            'measured, not published. A real export needs an owned, licensed or '
            'public_domain rights record; the study frames stay in analysis.')
    edit = validate_edit(edit, project, require_approval=not preview)
    ctx.check()
    root = state_root()
    work = root / 'work'
    work.mkdir(parents=True, exist_ok=True)
    require_space(work)
    width, height = dimensions(project, edit, preview)
    ctx.status('Rendering checked preview' if preview else 'Rendering export; original remains unchanged')
    finalized = []
    old_project = copy.deepcopy(project)
    old_revision = ctx.project_revision
    try:
        with tempfile.TemporaryDirectory(prefix='render-', dir=work) as temporary:
            temporary = Path(temporary)
            extra_filters = write_subtitles(edit, temporary, width, height)
            video = temporary / 'video.mp4'
            command = ffmpeg_command() + ['-ss', str(edit['start']), '-i', project['source'],
                       '-t', str(edit['end'] - edit['start']), '-map', f"0:{probe(project['source'], ctx)['video_index']}",
                       '-vf', video_filter(project, edit, width, height, extra_filters), '-c:v', 'libx264', '-threads', '2',
                       '-preset', 'ultrafast' if preview else 'veryfast', '-crf', '26' if preview else '20',
                       '-pix_fmt', 'yuv420p', '-fps_mode', 'cfr', '-r', str(min(project['fps'], 60)),
                       '-map_metadata', '-1', '-metadata:s:v:0', 'rotate=0']
            if project['has_audio']:
                command += ['-map', '0:a:0', '-af', 'asetpts=PTS-STARTPTS,aresample=async=1:first_pts=0,apad',
                            '-c:a', 'aac', '-b:a', '128k', '-ar', '48000']
            else:
                command += ['-an']
            command += ['-movflags', '+faststart', str(video)]
            run_process(command, ctx, 1200, cwd=str(temporary))
            ctx.status('Verifying encoded frames, audio, dimensions and duration')
            checks = verify_render(video, edit, width, height, project['has_audio'], ctx)
            ctx.check()
            output_dir = root / ('previews' if preview else 'exports') / project['id']
            output_dir.mkdir(parents=True, exist_ok=True)
            identifier = uuid.uuid4().hex
            paths = [output_dir / (identifier + suffix) for suffix in ('.mp4', '.srt', '.json')]
            if any(path.exists() for path in paths):
                raise ClipError('Output path collision; no files were overwritten')
            receipt = {'v': 1, 'status': 'preview' if preview else 'exported', 'source_id': project['id'],
                       'source': project['source'], 'source_url': project['url'], 'rights': copy.deepcopy(project['rights']),
                       'edit': edit, 'source_offsets': {'start': edit['start'], 'end': edit['end']},
                       'checks': checks, 'files': [str(path) for path in paths],
                       'output_sha256': {str(paths[0]): file_digest(video),
                                         str(paths[1]): file_digest(temporary / 'captions.srt')},
                       'created_at': time.time()}
            atomic_json(temporary / 'receipt.json', receipt)
            for source, destination in ((temporary / 'captions.srt', paths[1]), (temporary / 'receipt.json', paths[2]), (video, paths[0])):
                os.replace(source, destination)
                finalized.append(destination)
            if not preview:
                project['exports'].append(receipt)
                candidate_id = edit.get('candidate_id')
                if candidate_id is not None:
                    if not isinstance(candidate_id, str):
                        raise ClipError('Candidate ID must be text')
                    project['edits'][candidate_id] = edit
                ctx.save()
            ctx.outputs.extend(str(path) for path in paths)
    except Exception:
        for path in finalized:
            path.unlink(missing_ok=True)
        ctx.project = old_project
        ctx.project_revision = old_revision
        raise


def dispatch(action, params, ctx=None):
    ctx = ctx or Context()
    if action not in ACTIONS or not isinstance(params, dict):
        raise ClipError('Unknown action or invalid parameters')
    ctx.check()
    if action == 'import':
        import_source(params, ctx)
    elif action == 'clip_preflight':
        from clip_pipeline import preflight
        if params.get('project_path'):
            attach_project(params, ctx, True)
        result = preflight(params)
        if ctx.project:
            ctx.project['preflight'] = result
            ctx.save()
        ctx.status('Preflight ready' if result['ok'] else 'Preflight blocked: ' + ', '.join(result['blockers']), 100)
    elif action == 'auto_clip':
        from clip_pipeline import auto_clip, record_failure
        try:
            auto_clip(params, ctx)
        except Exception as exc:
            record_failure(ctx, exc)
            raise
    elif action == 'transcribe':
        transcribe(params, ctx)
    elif action == 'suggest':
        suggest(params, ctx)
    elif action == 'review':
        review(params, ctx)
    else:
        attach_project(params, ctx, True)
        if action == 'export_batch':
            edits = params.get('edits')
            if not isinstance(edits, list) or not 1 <= len(edits) <= 50:
                raise ClipError('Batch must contain between 1 and 50 edits')
            validated, seen = [], set()
            for edit in edits:
                clean = validate_edit(edit, ctx.project, require_approval=True)
                if clean['candidate_id'] in seen:
                    raise ClipError('A batch may contain each moment only once')
                seen.add(clean['candidate_id'])
                validated.append(clean)
            for index, edit in enumerate(validated):
                ctx.status(f'Rendering batch item {index + 1} of {len(validated)}', 100 * index / len(validated))
                render(edit, ctx)
        else:
            render(params.get('edit'), ctx, preview=action == 'preview')
    ctx.check()
    return ctx


def pid_alive(pid):
    if type(pid) is not int or pid <= 0:
        return None
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False if ctypes.get_last_error() == 87 else None
        try:
            code = wintypes.DWORD()
            return code.value == 259 if kernel.GetExitCodeProcess(handle, ctypes.byref(code)) else None
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return None


@contextlib.contextmanager
def clip_lock():
    root = state_root()
    legacy = root.parent / '.run_lock.d' if os.environ.get('JOJO_STATE_DIR') else BASE / 'output' / '.run_lock.d'
    if legacy.exists():
        raise ClipError('Generation lock exists; wait for generation to stop before clipping')
    root.mkdir(parents=True, exist_ok=True)
    lock = root / '.clip_lock.d'
    token = uuid.uuid4().hex
    try:
        lock.mkdir()
    except FileExistsError:
        try:
            owner = json.loads((lock / 'owner.json').read_text(encoding='utf-8'))
            alive = pid_alive(owner.get('pid'))
        except (OSError, ValueError):
            alive = None
        if alive is False:
            raise ClipError(f'Stale clipping lock: confirm its owner has stopped, remove {lock}, then resume the saved project')
        raise ClipError(f'Clipping is busy or lock ownership is unknown: {lock}')
    try:
        atomic_json(lock / 'owner.json', {'pid': os.getpid(), 'token': token, 'created_at': time.time()})
        if legacy.exists():
            raise ClipError('Generation started while acquiring the clipping lock')
        yield
    finally:
        try:
            owner = json.loads((lock / 'owner.json').read_text(encoding='utf-8'))
            if owner.get('token') == token:
                (lock / 'owner.json').unlink()
                lock.rmdir()
        except (OSError, ValueError):
            pass


def execute_job(request_path):
    request_path = Path(request_path).expanduser().resolve()
    result_path = request_path.parent / 'result.json'

    def emit(message, progress=None):
        print(json.dumps({'message': message, 'progress': progress}, ensure_ascii=True, allow_nan=False), flush=True)

    ctx = Context(request_path.parent / 'cancel', emit)
    ok, error = False, ''
    try:
        with clip_lock():
            ctx.check()
            request = json.loads(request_path.read_text(encoding='utf-8'))
            if not isinstance(request, dict) or set(request) != {'action', 'params'}:
                raise ClipError('Job request must contain action and params')
            dispatch(request['action'], request['params'], ctx)
            ctx.check()
            ok = True
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        emit(error)
    result = {'ok': ok, 'project': ctx.project, 'project_path': ctx.project_path,
              'outputs': ctx.outputs, 'error': error}
    try:
        atomic_json(result_path, result)
    except Exception as exc:
        emit(f'Cannot persist job result: {exc}')
        return 1
    if ok:
        emit('Completed', 100)
    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--job', required=True)
    arguments = parser.parse_args()
    return execute_job(arguments.job)


if __name__ == '__main__':
    sys.exit(main())
