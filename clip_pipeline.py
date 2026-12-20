import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import uuid

import clip_engine as engine


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def _proof_path(run_id):
    return engine.state_root() / 'proof' / f'{run_id}.json'


def start_run(project, min_seconds=3, max_seconds=60, count=3):
    minimum = engine.finite(min_seconds, 'Minimum auto clip duration', 3, 60)
    maximum = engine.finite(max_seconds, 'Maximum auto clip duration', minimum, 60)
    if type(count) is not int or not 1 <= count <= 10:
        raise engine.ClipError('Auto clip count must be between 1 and 10')
    run_id = uuid.uuid4().hex
    project['pipeline'] = {
        'v': 2, 'run_id': run_id, 'state': 'created',
        'min_seconds': minimum, 'max_seconds': maximum,
        'requested_count': count, 'created_at': _now(), 'updated_at': _now(),
        'stages': [], 'proof_path': str(_proof_path(run_id)),
        'publication': {'requested': False, 'approved': False,
                        'reason': 'Local auto-clip run; publication was not requested'},
    }
    return project['pipeline']


def _persist_proof(project):
    pipeline = project.get('pipeline')
    if not isinstance(pipeline, dict) or not pipeline.get('run_id'):
        return
    proof = {
        'v': 2, 'run_id': pipeline['run_id'], 'source_id': project['id'],
        'source_url': project.get('url', ''), 'rights': copy.deepcopy(project.get('rights', {})),
        'min_seconds': pipeline.get('min_seconds'), 'max_seconds': pipeline.get('max_seconds'),
        'signal_provenance': copy.deepcopy(pipeline.get('signal_provenance', {})),
        'visual_event_verification': copy.deepcopy(pipeline.get('visual_event_verification', {})),
        'event_completeness': copy.deepcopy(pipeline.get('event_completeness', {})),
        'events': copy.deepcopy(pipeline.get('events', {})),
        'selected_candidate_ids': list(pipeline.get('selected_candidate_ids', [])),
        'requested_count': pipeline.get('requested_count'),
        'completed_count': pipeline.get('completed_count', 0),
        'outputs': list(pipeline.get('outputs', [])),
        'state': pipeline.get('state'),
        'stages': copy.deepcopy(pipeline.get('stages', [])),
        'candidates': copy.deepcopy(project.get('candidates', [])),
        'exports': copy.deepcopy(project.get('exports', [])),
        'publication': copy.deepcopy(pipeline.get('publication', {})),
        'updated_at': _now(),
    }
    engine.atomic_json(pipeline['proof_path'], proof)


def record_stage(ctx, name, status, detail=None, state=None):
    project = ctx.project
    pipeline = project.get('pipeline')
    if not isinstance(pipeline, dict) or not pipeline.get('run_id'):
        raise engine.ClipError('Auto-clip stage recorded without a durable run')
    if status not in {'running', 'passed', 'skipped', 'failed'}:
        raise engine.ClipError('Unknown auto-clip stage status')
    row = {'name': str(name)[:60], 'status': status, 'time': _now(),
           'detail': str(detail or '')[:1000]}
    pipeline.setdefault('stages', []).append(row)
    pipeline['stages'] = pipeline['stages'][-100:]
    pipeline['updated_at'] = row['time']
    if status == 'running':
        pipeline['active_stage'] = name
    else:
        pipeline.pop('active_stage', None)
    if state:
        pipeline['state'] = state
    elif status == 'failed':
        pipeline['state'] = 'parked'
    ctx.save()
    _persist_proof(project)
    ctx.status(f"Auto clip: {name} {status}" + (f" — {detail}" if detail else ''))


def record_failure(ctx, exc):
    pipeline = ctx.project.get('pipeline') if isinstance(ctx.project, dict) else None
    if not isinstance(pipeline, dict) or not pipeline.get('run_id'):
        return
    try:
        record_stage(ctx, pipeline.get('active_stage', 'run'), 'failed',
                     f'{type(exc).__name__}: {exc}'[:1000], 'parked')
    except Exception:
        pass


def _semantic_review_valid(project, candidate):
    from clip_ranker import _asr_quality, _evidence_quality, _language_code

    review = candidate.get('semantic_review') if isinstance(candidate, dict) else None
    transcript = project.get('transcript') or {}
    if (not isinstance(review, dict) or transcript.get('quality_version') != 2
            or transcript.get('source_id') != project.get('id')
            or review.get('intelligible') is not True
            or review.get('opening_evidence_verified') is not True
            or review.get('payoff_evidence_verified') is not True
            or review.get('provenance') != 'local_language_model_inferred'
            or review.get('ground_truth') != 'not_human_verified'
            or not isinstance(review.get('meaning'), str) or not 2 <= len(review['meaning'].split())
            or len(review['meaning']) > 400):
        return False
    quotes = review.get('source_summary_quotes')
    if not isinstance(quotes, list) or not 2 <= len(quotes) <= 4:
        return False
    try:
        start, end = float(candidate['start']), float(candidate['end'])
        inside_segments = [segment for segment in transcript.get('segments', [])
                           if float(segment['end']) > start and float(segment['start']) < end]
        quality = _asr_quality(transcript, inside_segments)
    except (KeyError, TypeError, ValueError):
        return False
    if not quality or quality.get('accepted') is not True:
        return False
    persisted_quality = review.get('transcript_quality')
    if not isinstance(persisted_quality, dict) or persisted_quality.get('accepted') is not True:
        return False
    speech = ' '.join(str(segment.get('text') or '') for segment in inside_segments)
    speech = ' '.join(speech.strip(' \t\r\n"\'“”‘’').split())
    evidence_quality = _evidence_quality(inside_segments, quotes + [speech])
    if (not evidence_quality.get('accepted')
            or review.get('evidence_quality') != evidence_quality):
        return False
    source_language = _language_code(transcript.get('language')) or 'und'
    review_language = _language_code(review.get('language'))
    if not review_language or source_language != 'und' and review_language != source_language:
        return False
    split = max(1, math.ceil(len(inside_segments) * 0.4))
    opening_area = ' '.join(' '.join(str(segment.get('text') or '') for segment in inside_segments[:split]).split())
    payoff_area = ' '.join(' '.join(str(segment.get('text') or '') for segment in inside_segments[-split:]).split())
    previous_end = -1
    normalized_quotes = []
    for quote in quotes:
        if not isinstance(quote, str):
            return False
        normalized = ' '.join(quote.strip(' \t\r\n"\'“”‘’').split())
        quote_at = speech.find(normalized)
        if len(normalized.split()) < 2 or quote_at < 0 or quote_at < previous_end:
            return False
        normalized_quotes.append(normalized)
        previous_end = quote_at + len(normalized)
    opening = ' '.join(str(review.get('opening_evidence') or '').strip(' \t\r\n"\'“”‘’').split())
    payoff = ' '.join(str(review.get('payoff_evidence') or '').strip(' \t\r\n"\'“”‘’').split())
    opening_at = speech.find(opening)
    payoff_at = speech.find(payoff, opening_at + len(opening)) if opening_at >= 0 else -1
    return bool(normalized_quotes[0] == opening and normalized_quotes[-1] == payoff
                and opening != payoff and opening_at >= 0 and payoff_at >= 0
                and opening in opening_area and payoff in payoff_area)


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode('utf-8')).hexdigest()


def _selection_inputs(project, minimum, maximum, count):
    from clip_ranker import EDITORIAL_VERSION
    from clip_signals import VLM_VERIFICATION_VERSION

    return _fingerprint({'source_id': project['id'], 'rights': project['rights'],
                         'transcript': project['transcript'], 'duration': project['duration'],
                         'editorial_version': EDITORIAL_VERSION, 'visual_version': VLM_VERIFICATION_VERSION,
                         'minimum': minimum, 'maximum': maximum, 'count': count})


def _saved_selection(project, minimum, maximum, count):
    pipeline = project.get('pipeline') or {}
    if pipeline.get('selection_inputs') != _selection_inputs(project, minimum, maximum, count):
        return []
    ids = pipeline.get('selected_candidate_ids')
    if not isinstance(ids, list) or not 1 <= len(ids) <= count or len(set(ids)) != len(ids):
        return []
    by_id = {item['id']: item for item in project['candidates']}
    selected = [by_id[key] for key in ids if key in by_id]
    if (len(selected) != len(ids) or pipeline.get('selection_digest') != _fingerprint(selected)
            or not all(_semantic_review_valid(project, item) for item in selected)):
        return []
    prepared = pipeline.get('prepared_edits', {})
    for item in selected:
        saved_edit = project.get('edits', {}).get(item['id'])
        if item['id'] in prepared and saved_edit != prepared[item['id']]:
            raise engine.ClipError('A saved auto cut was edited; review it before restarting automatic export')
    return selected


def _auto_edit(project, candidate, event, layout, font_size):
    captions = engine.caption_cues(project, candidate['start'], candidate['end'])
    proof = engine.validate_caption_proof(project, candidate['start'], candidate['end'], captions,
                                         layout=layout, font_size=font_size)
    if not proof.get('ok'):
        raise engine.ClipError('Caption proof failed: ' + '; '.join(proof.get('issues', [])))
    return engine.validate_edit({
        'candidate_id': candidate['id'], 'start': candidate['start'], 'end': candidate['end'],
        'title': candidate['title'], 'layout': layout, 'font_size': font_size,
        'crop_x': 0.5, 'captions': True, 'caption_segments': captions,
        'approved': True, 'selected': True, 'auto_generated': True,
        'approval': {'actor': 'owner-authorized-auto-clip', 'time': _now(), 'scope': 'local_export_only'},
        'publication_approved': False, 'caption_proof': proof,
        'event_completeness': copy.deepcopy(event),
    }, project, require_approval=True)


def _resume_complete(ctx, minimum=3, maximum=60, count=3, model=None, language=None,
                     layout='portrait-fit', font_size=48):
    pipeline = ctx.project.get('pipeline') or {}
    if (pipeline.get('state') != 'complete' or pipeline.get('min_seconds') != minimum
            or pipeline.get('max_seconds') != maximum or pipeline.get('requested_count') != count):
        return False
    transcript = ctx.project.get('transcript') or {}
    if (transcript.get('quality_version') != 2
            or transcript.get('source_id') != ctx.project.get('id')):
        return False
    selected = _saved_selection(ctx.project, minimum, maximum, count)
    if not selected:
        return False
    if model is not None and transcript.get('model') != model:
        return False
    if language is not None and transcript.get('requested_language', transcript.get('language')) != language:
        return False
    original_outputs = list(ctx.outputs)
    complete = False
    try:
        for candidate in selected:
            event = pipeline.get('events', {}).get(candidate['id'], {})
            if event.get('semantic_review') != candidate['semantic_review']:
                return False
            edit = _auto_edit(ctx.project, candidate, event, layout, font_size)
            if not engine.reuse_export(edit, ctx):
                return False
        complete = True
    except engine.Cancelled:
        raise
    except engine.ClipError:
        return False
    finally:
        if not complete:
            ctx.outputs[:] = original_outputs
    ctx.status(f'Reusing {len(selected)} verified auto-clip export(s)', 100)
    return True


def _check(name, ok, detail, required=True):
    return {'name': name, 'status': 'ready' if ok else ('blocked' if required else 'warning'),
            'required': required, 'detail': str(detail)[:500]}


def preflight(params):
    """Check local prerequisites before a source download or model analysis begins."""
    source = str(params.get('source') or params.get('project_path') or '').strip()
    if not source:
        raise engine.ClipError('Choose a local source, public link, or saved project before preflight')
    checks = []
    rights = params.get('rights')
    if rights is None and params.get('project_path'):
        try:
            rights = engine.load_project(params['project_path']).get('rights')
        except Exception:
            rights = None
    try:
        engine.rights_checked(rights)
        rights_ok, rights_detail = True, 'Ownership or permission record is present'
    except engine.ClipError as exc:
        rights_ok, rights_detail = False, str(exc)
    checks.append(_check('Rights', rights_ok, rights_detail))

    path = Path(source).expanduser()
    if path.exists():
        try:
            local_ok = path.is_file() and path.stat().st_size > 0
            local_detail = 'Local source file is present and nonempty' if local_ok else 'Local source is not a readable video file'
        except OSError as exc:
            local_ok, local_detail = False, f'Local source could not be read: {exc}'
    else:
        try:
            engine.safe_public_url(source)
            local_ok, local_detail = True, 'Public link passed the local URL-shape check; platform access is checked during download'
        except engine.ClipError as exc:
            local_ok, local_detail = False, str(exc)
    checks.append(_check('Source', local_ok, local_detail))

    root = engine.state_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ('.' + uuid.uuid4().hex + '.preflight')
        probe.write_bytes(b'')
        probe.unlink(missing_ok=True)
        writable, writable_detail = True, str(root)
    except OSError as exc:
        writable, writable_detail = False, f'Clipping state folder is not writable: {exc}'
    checks.append(_check('Disk access', writable, writable_detail))
    try:
        engine.require_space(root, 128 * 1024 ** 2)
        space_ok, space_detail = True, 'At least 128 MB is available for the 480p working set'
    except engine.ClipError as exc:
        space_ok, space_detail = False, str(exc)
    checks.append(_check('Disk space', space_ok, space_detail))

    download_ceiling = getattr(engine, 'MAX_DOWNLOAD_HEIGHT', None)
    checks.append(_check('480p download ceiling', download_ceiling == 480,
                         f'Configured maximum is {download_ceiling!r}; 480 is required'))

    tools = []
    for label, name in (('FFmpeg', 'ffmpeg'), ('FFprobe', 'ffprobe')):
        try:
            executable = engine.executable(name)
            tools.append(f'{label} {Path(str(executable)).name}')
        except Exception as exc:
            tools.append(f'{label} missing: {exc}')
    checks.append(_check('Media tools', all('missing' not in item for item in tools), '; '.join(tools)))

    model = params.get('model') or 'base'
    try:
        from faster_whisper.utils import download_model
        cached = Path(download_model(model, local_files_only=True))
        asr_ok = cached.is_file() or (cached.is_dir() and any(cached.iterdir()))
        asr_detail = f'Cached {model} transcription model found' if asr_ok else f'{model} cache is empty'
    except Exception as exc:
        asr_ok, asr_detail = False, f'{model} is not available offline; no download is permitted: {exc}'
    checks.append(_check('Transcription model', asr_ok, asr_detail))

    language = str(params.get('language') or '').strip().casefold()
    if language and language not in {'en', 'ar'}:
        checks.append(_check('Language', False, 'Automatic story review is currently proven for English and Arabic only'))
    else:
        checks.append(_check('Language', True, 'English and Arabic word timing paths are available' if language
                             else 'Language will be detected locally'))

    visual_ok, visual_detail = False, 'Cached CLIP model not found'
    try:
        from huggingface_hub import scan_cache_dir
        cache = scan_cache_dir()
        visual_ok = any('clip-vit-base-patch32' in str(getattr(repo, 'repo_id', ''))
                        for repo in cache.repos)
        if visual_ok:
            visual_detail = 'Cached CLIP model found'
    except Exception as exc:
        visual_detail = f'Cannot inspect the cached CLIP model offline: {exc}'
    checks.append(_check('Visual model', visual_ok, visual_detail))

    try:
        import clip_ranker
        host = clip_ranker._host()
        models = clip_ranker.installed_review_models(host)
        checks.append(_check('Semantic model service', bool(models),
                             f'{host} answered; review model {models[0]["name"]}' if models else
                             f'{host} answered but no small review model is installed'))
    except Exception as exc:
        checks.append(_check('Semantic model service', False,
                             f'Local semantic review is unreachable, so automatic export would fail after transcription: {exc}'))

    destinations = [item for item in (params.get('destinations') or []) if item in {'youtube', 'instagram'}]
    if params.get('publish') is True and not destinations:
        destinations = ['youtube']
    if destinations:
        ready, detail = False, ''
        try:
            import clip_publisher
            import upload_engine
            channel = str(params.get('youtube_channel_id') or '').strip()
            configured = upload_engine._configured_youtube_channel_id()
            policy = params.get('publication_policy') or {}
            signed = clip_publisher._policy(
                policy, channel,
                str(params.get('source_sha256') or policy.get('source_sha256') or ''))
            if 'instagram' in destinations:
                detail = 'Instagram publication is not wired; no Reel was created'
            elif not channel:
                detail = 'The exact YouTube channel ID is required'
            elif not configured:
                detail = ('No channel ID is configured locally, so the upload target cannot be '
                          'verified; set YOUTUBE_CHANNEL_ID for the app and restart it')
            elif configured != channel:
                detail = f'The requested channel {channel} is not the configured channel {configured}'
            elif signed is None:
                detail = 'No signed publish policy covers this channel and source'
            elif not Path(upload_engine.TOKEN_FILE).is_file():
                detail = 'No saved YouTube login exists on this machine'
            else:
                ready, detail = True, f'YouTube channel {channel} is addressed and a publish policy is signed'
        except Exception as exc:
            detail = f'Publication cannot be prepared offline: {type(exc).__name__}: {exc}'
        checks.append(_check('Publication', ready, detail))
    blockers = [item['name'] for item in checks if item['status'] == 'blocked']
    return {'ok': not blockers, 'checks': checks, 'blockers': blockers}


def _publish_run(params, ctx, videos):
    """Publish each verified export after its bytes exist, one destination at a time."""
    pipeline = ctx.project['pipeline']
    destinations = [] if params.get('publish') is not True else list(dict.fromkeys(
        [item for item in (params.get('destinations') or ['youtube']) if item in ('youtube', 'instagram')]))
    record = {'requested': bool(destinations), 'approved': False, 'channel_id': '',
              'destinations': destinations, 'results': [], 'reason': ''}
    pipeline['publication'] = record
    if not destinations:
        record['reason'] = 'Local auto-clip run; publication was not requested'
        ctx.save()
        return record
    import clip_publisher
    channel = str(params.get('youtube_channel_id') or '').strip()
    record['channel_id'] = channel
    if 'instagram' in destinations:
        record['reason'] = ('Publication refused: Instagram publication is not wired; '
                            'no Reel was created')
        record_stage(ctx, 'publication', 'failed', record['reason'], 'complete')
        return record
    try:
        approvals = clip_publisher.build_approvals(videos, params.get('publication_policy'), channel)
    except Exception as exc:
        record['reason'] = f'Publication refused: {type(exc).__name__}: {exc}'[:500]
        record_stage(ctx, 'publication', 'failed', record['reason'], 'complete')
        return record
    record['approved'] = True
    ctx.check()
    ctx.save()
    record_stage(ctx, 'publication', 'running',
                 'Uploading %d verified export(s) to %s' % (len(videos), ', '.join(destinations)),
                 'complete')
    try:
        results = clip_publisher.publish(videos, approvals, channel, destinations)
    except Exception as exc:
        record['reason'] = f'Publication failed: {type(exc).__name__}: {exc}'[:500]
        record_stage(ctx, 'publication', 'failed', record['reason'], 'complete')
        return record
    record['results'] = copy.deepcopy(results)
    rows = [row for item in results for row in item.get('destinations', [])]
    counts = {}
    for row in rows:
        counts[row['status']] = counts.get(row['status'], 0) + 1
    published = counts.get('published', 0)
    record['reason'] = (f"{published} of {len(rows)} destination upload(s) confirmed; "
                        + ', '.join(f'{status}={count}' for status, count in sorted(counts.items())))[:500]
    record_stage(ctx, 'publication', 'passed' if rows and published == len(rows) else 'failed',
                 record['reason'], 'complete')
    return record


def auto_clip(params, ctx):
    minimum = engine.finite(params.get('min_seconds', 3), 'Minimum auto clip duration', 3, 60)
    maximum = engine.finite(params.get('max_seconds', 60), 'Maximum auto clip duration', minimum, 60)
    count = params.get('count', 3)
    if type(count) is not int or not 1 <= count <= 10:
        raise engine.ClipError('Auto clip count must be between 1 and 10')
    layout = params.get('layout', 'portrait-fit')
    font_size = params.get('font_size', 48)
    if layout not in engine.LAYOUTS:
        raise engine.ClipError('Unknown clip layout')
    if type(font_size) is not int or not 16 <= font_size <= 96:
        raise engine.ClipError('Caption font size must be between 16 and 96')
    requested_model = params.get('model')
    requested_language = params.get('language')
    project_path = params.get('project_path')
    readiness = preflight(params)
    if not readiness['ok']:
        raise engine.ClipError('Preflight blocked: ' + ', '.join(readiness['blockers']))
    if project_path:
        engine.attach_project(params, ctx, True)
    else:
        engine.import_source(params, ctx)
    if _resume_complete(ctx, minimum, maximum, count, requested_model, requested_language, layout, font_size):
        videos = [path for path in ctx.outputs if Path(path).suffix.lower() == '.mp4']
        outcome = _publish_run(params, ctx, videos)
        ctx.status(f'Reusing {len(videos)} verified export(s); {outcome["reason"]}', 100)
        return
    pipeline = ctx.project.get('pipeline')
    if (not isinstance(pipeline, dict) or pipeline.get('min_seconds') != minimum
            or pipeline.get('max_seconds') != maximum or pipeline.get('requested_count') != count):
        start_run(ctx.project, minimum, maximum, count)
        ctx.save()
    record_stage(ctx, 'source', 'passed', 'Rights record and unchanged source verified', 'source_approved')

    transcript = ctx.project.get('transcript') or {}
    transcript_matches = (
        bool(transcript.get('segments'))
        and transcript.get('quality_version') == 2
        and transcript.get('source_id') == ctx.project.get('id')
        and (requested_model is None or transcript.get('model') == requested_model)
        and (requested_language is None
             or transcript.get('requested_language', transcript.get('language')) == requested_language)
    )
    if not transcript_matches:
        record_stage(ctx, 'transcription', 'running', 'Cached offline model; no download', 'downloaded')
        engine.transcribe({'project_path': ctx.project_path,
                           'model': requested_model if requested_model is not None else 'base',
                           'language': requested_language if requested_language is not None else ''}, ctx)
    record_stage(ctx, 'transcription', 'passed',
                 f"{ctx.project['transcript'].get('model')} / {ctx.project['transcript'].get('language')}",
                 'transcribed')

    signals = {}
    signal_error = None
    record_stage(ctx, 'signals', 'running',
                 'Measuring scene cuts, audio energy and cached visual similarity', 'transcribed')
    try:
        from clip_signals import analyze
        signals = analyze(ctx.project, ctx)
        if not isinstance(signals, dict):
            raise engine.ClipError('Signal analysis returned an invalid object')
        ctx.project['pipeline']['signal_provenance'] = {
            key: copy.deepcopy(signals.get(key)) for key in
            ('analysis_version', 'created_at', 'source_sha256', 'scene_status', 'audio_status',
             'visual_status', 'provenance', 'measurements', 'visual_measurement', 'audio_measurement')
            if key in signals
        }
        ctx.save()
    except engine.Cancelled:
        raise
    except Exception as exc:
        signal_error = exc
        signals = {}
    visual_measurement = signals.get('visual_measurement') or {}
    if (signal_error is not None or signals.get('visual_status') != 'ok'
            or not isinstance(signals.get('visual_samples'), list) or not signals['visual_samples']):
        detail = str(signal_error or visual_measurement.get('reason') or 'No visual frames were scored')
        record_stage(ctx, 'signals', 'skipped', detail[:500])
        raise engine.ClipError(
            'Visual analysis is unavailable; automatic export refused because an action payoff or reaction could be missed')
    record_stage(ctx, 'signals', 'passed',
                 'Scene/audio measurements and visual similarity cached; audience performance remains unmeasured',
                 'transcribed')

    record_stage(ctx, 'moments', 'running',
                 f'Ranking complete events from {minimum:g} to {maximum:g} seconds', 'moments_ranked')
    saved_selection = _saved_selection(ctx.project, minimum, maximum, count)
    peaks = saved_selection or engine.select_event_candidates(ctx.project, minimum, maximum, 50, signals)
    if not peaks:
        raise engine.ClipError(f'No complete standalone event between {minimum:g} and {maximum:g} seconds was found')
    previous_candidates = ctx.project.get('candidates', [])
    previous_edits = ctx.project.get('edits', {})
    review_project = {**ctx.project, 'candidates': peaks[:12], 'edits': {}}
    record_stage(ctx, 'editorial_model', 'running',
                 'Local semantic review must approve a complete opening, story and payoff before export')
    from clip_ranker import review_candidates
    reviewed = saved_selection or review_candidates(review_project, count, ctx.cancel, ctx.emit)
    if not reviewed:
        raise engine.ClipError('Local semantic review found no complete event; automatic export refused')
    for item in reviewed:
        if not _semantic_review_valid(ctx.project, item):
            raise engine.ClipError('Semantic review lacks verified language and transcription confidence; automatic export refused')
    reviewed_by_id = {item['id']: item for item in reviewed}
    peak_by_id = {item['id']: item for item in peaks}
    if (len(reviewed_by_id) != len(reviewed) or len(reviewed) > count
            or any(item['id'] not in peak_by_id
                   or any(item[key] != peak_by_id[item['id']][key] for key in ('start', 'end'))
                   for item in reviewed)):
        raise engine.ClipError('Semantic review changed or duplicated the selected source intervals')
    ordered = [reviewed_by_id[item['id']] for item in peaks if item['id'] in reviewed_by_id]
    for index, candidate in enumerate(ordered):
        if any(candidate['start'] < other['end'] and candidate['end'] > other['start']
               for other in ordered[:index]):
            raise engine.ClipError('Reviewed events overlap; automatic export refused')
        engine.finite(candidate['end'] - candidate['start'], 'Reviewed event duration', minimum, maximum)
    kept_by_id = {item['id']: item for item in engine._kept_candidates(ctx.project)}
    for item in ordered:
        previous = kept_by_id.get(item['id'], {})
        previous_edit = previous_edits.get(item['id'], {})
        if previous.get('manual') or previous_edit and not previous_edit.get('auto_generated'):
            raise engine.ClipError('A saved manual cut conflicts with this auto selection; use its reviewed export')
        kept_by_id[item['id']] = item
    kept = list(kept_by_id.values())
    if len(kept) > 50:
        raise engine.ClipError('This project already has too many saved cuts; no owner edits were removed')
    ctx.project['candidates'] = kept
    ctx.project['edits'] = {key: value for key, value in previous_edits.items() if key in kept_by_id}
    pipeline = ctx.project['pipeline']
    pipeline['selected_candidate_ids'] = [item['id'] for item in ordered]
    pipeline['selection_inputs'] = _selection_inputs(ctx.project, minimum, maximum, count)
    pipeline['selection_digest'] = _fingerprint(ordered)
    if not saved_selection:
        pipeline['events'] = {}
    ctx.save()
    record_stage(ctx, 'editorial_model', 'passed',
                 f'{len(reviewed)} complete event(s) approved by installed local semantic review',
                 'moments_ranked')
    record_stage(ctx, 'moments', 'passed',
                 f'{len(peaks)} ranked; {len(kept)} kept; unreviewed moments cannot auto-export',
                 'moments_ranked')

    pipeline['outputs'] = []
    pipeline['completed_count'] = 0
    ctx.save()
    for index, candidate in enumerate(ordered):
        ctx.status(f'Preparing clip {index + 1} of {len(ordered)}', 100 * index / len(ordered))
        _export_candidate(params, ctx, candidate, signals)
        pipeline['outputs'] = list(ctx.outputs)
        pipeline['completed_count'] = index + 1
        ctx.save()
    videos = engine.verify_output_receipts(ctx.outputs, 'export', ctx.project)
    if len(videos) != len(ordered):
        raise engine.ClipError('Completed exports do not match the reviewed selection')
    record_stage(ctx, 'render', 'passed',
                 f'{len(videos)} of {count} requested clips verified on disk', 'complete')
    outcome = _publish_run(params, ctx, videos)
    if outcome['requested']:
        ctx.status(f'Auto clip complete: {len(videos)} export(s); {outcome["reason"]}', 100)
    else:
        ctx.status(f'Auto clip complete: {len(videos)} local export(s). Nothing published.', 100)


def _export_candidate(params, ctx, candidate, signals):
    features = candidate.get('features', {})
    measurement = copy.deepcopy(candidate.get('measurement', {}))
    visual_verification = {}
    ctx.project['pipeline'].pop('visual_event_verification', None)
    if float(features.get('visual_action_similarity', 0) or 0) >= 0.18:
        record_stage(ctx, 'visual_verifier', 'running',
                     'Local VLM must confirm completed action and visible reaction across three frames')
        from clip_signals import VLM_VERIFICATION_VERSION, verify_action_event
        previous_event = ctx.project['pipeline'].get('events', {}).get(candidate['id'], {})
        previous = previous_event.get('visual_verification') or {}
        visual_verification = (previous if previous.get('v') == VLM_VERIFICATION_VERSION else None) or verify_action_event(
            ctx.project, candidate, signals, ctx)
        ctx.project['pipeline']['visual_event_verification'] = visual_verification
        verified = (visual_verification.get('accepted') is True
                    and visual_verification.get('candidate_id') == candidate['id']
                    and visual_verification.get('action_completed') is True
                    and visual_verification.get('reaction_visible') is True
                    and visual_verification.get('frame_count', 0) >= 3)
        if not verified:
            record_stage(ctx, 'visual_verifier', 'failed',
                         visual_verification.get('reason', 'Visual verification was not accepted'), 'parked')
            raise engine.ClipError(
                'An action moment needs verified payoff and reaction. '
                + str(visual_verification.get('reason') or 'No accepted local VLM evidence')
                + '; automatic export refused')
        measurement['visual'] = 'vlm_supported_multiple_frames'
        measurement['reaction'] = 'supported_by_local_vlm'
        ctx.save()
        record_stage(ctx, 'visual_verifier', 'passed',
                     f"{visual_verification.get('model_id')} on {visual_verification.get('device')}; "
                     'completed action and visible reaction explicitly confirmed', 'moments_ranked')
    ctx.project['pipeline']['event_completeness'] = {
        'candidate_id': candidate['id'], 'review': 'accepted_by_local_semantic_model',
        'opening': features.get('opening_boundary_basis', 'punctuation'),
        'ending': features.get('ending_boundary_basis', 'punctuation'),
        'payoff_tail_seconds': features.get('payoff_tail_seconds', 0),
        'payoff_tail_basis': features.get('payoff_tail_basis', 'sentence boundary'),
        'reaction': measurement.get('reaction', 'not_measured'),
        'audience_performance': 'not_measured',
        'semantic_review': copy.deepcopy(candidate.get('semantic_review', {})),
        'visual_verification': copy.deepcopy(visual_verification),
    }
    ctx.save()
    event = ctx.project['pipeline']['event_completeness']
    ctx.project['pipeline'].setdefault('events', {})[candidate['id']] = copy.deepcopy(event)
    edit = _auto_edit(ctx.project, candidate, event, params.get('layout', 'portrait-fit'),
                      params.get('font_size', 48))
    proof = edit['caption_proof']
    ctx.project.setdefault('edits', {})[candidate['id']] = edit
    ctx.project['pipeline'].setdefault('prepared_edits', {})[candidate['id']] = copy.deepcopy(edit)
    ctx.save()
    record_stage(ctx, 'captions', 'passed',
                 f"{proof['cues']} cues; {proof['coverage']:.1%} word coverage; max {proof['max_cps']:.1f} CPS",
                 'captions_proven')

    record_stage(ctx, 'render', 'running', 'Local FFmpeg export; no upload', 'render_verified')
    before = len(ctx.outputs)
    if not engine.reuse_export(edit, ctx):
        engine.render(edit, ctx)
    outputs = ctx.outputs[before:]
    videos = engine.verify_output_receipts(outputs, 'export', ctx.project)
    if len(videos) != 1:
        raise engine.ClipError('Expected exactly one verified export for this event')
    record_stage(ctx, 'render', 'passed',
                 f'Verified {Path(videos[0]).name}; publication is tracked per destination', 'render_verified')
