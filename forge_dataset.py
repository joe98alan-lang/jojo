"""Forge SFT dataset from studio ledgers. No network, no quota, no GPU.
Writes output/.forge/sft.jsonl + eval.jsonl + report. Never raises out.
"""
import json
import os
import random
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'output', '.forge')
os.makedirs(OUT, exist_ok=True)


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, (list, dict)) else default
    except Exception:
        return default


def main():
    import glob
    pairs = []  # (kind, input, target)
    # A. shipped videos: (topic/niche -> script) from cuts sidecars.
    # Topic recovery: meta title or stem; niche via keyword scan is
    # overkill — tag Finance default only when unknown is WRONG, so
    # keep pairs only where a .meta.json title exists is also wrong
    # (cuts carry line texts; titles live in used_titles without links).
    # Honest cut: pair (line texts -> teach/concrete verdict) which the
    # scorers grade deterministically, plus (topic -> hook) where the
    # topic string survives in the filename stem.
    n_cuts = 0
    for cf in glob.glob(os.path.join(BASE, 'output', '*_cuts.json')):
        try:
            cuts = json.load(open(cf, encoding='utf-8'))
        except Exception:
            continue
        by_line = {}
        for c in cuts.get('cuts', []):
            try:
                li = int(c.get('line', -1))
                if li >= 0 and c.get('text') and li not in by_line:
                    by_line[li] = c.get('text')
            except Exception:
                continue
        lines = [by_line[k] for k in sorted(by_line)]
        if len(lines) >= 6:
            stem = os.path.basename(cf).rsplit('_cuts.json', 1)[0]
            topic = ' '.join(stem.split('_')[:8])
            pairs.append(('draft', topic, '\n'.join(lines[:8])))
            n_cuts += 1
    # B. scored-line verdicts: regenerate deterministic grades for every
    # used line batch (8-line windows) -> (script -> scores).
    sys.path.insert(0, BASE)
    from content_gen import action_scores as act, specificity_scores as spec
    used = load_json(os.path.join(BASE, 'output', '.used_lines.json'), [])
    # G-1: test waste never trains the student. Filtered here (defense
    # in depth — loaders already filter; the forge doesn't trust them).
    try:
        sys.path.insert(0, BASE)
        from content_gen import is_test_waste as _wF
        used = [u for u in used if not _wF(u)]
    except Exception:
        pass
    n_win = 0
    for i in range(0, len(used) - 7, 8):
        win = [str(x) for x in used[i:i + 8]]
        try:
            a = act([{'text': t, 'section': 'step'} for t in win])
            s = spec([{'text': t, 'section': 'step'} for t in win])
            pairs.append(('judge', '\n'.join(win),
                          f"teach {sum(1 for x in a if x >= 1)}/8, "
                          f"concrete {sum(1 for x in s if x >= 1)}/8"))
            n_win += 1
        except Exception:
            continue
    # C. lessons as principle pairs: (situation -> lesson).
    # Ranked best-first by the crew's own review (field-tested with
    # upload evidence teaches; thin echoes are capped, not preached).
    lessons = load_json(os.path.join(BASE, 'output', '.agent_lessons.json'), [])
    n_les = 0
    # STUDENT TRUTH clean lunch: verified-wins-only default-ON, poison
    # tombstoned always (test markers, Part>=4 sequels, freak all-caps
    # shouting). Fallback: fewer than 20 verified rows trains on all
    # (logged) — the filter never starves the student into silence.
    _flt = {"kept": 0, "poison": 0, "unverified": 0, "verified": 0}
    _verified_texts = set()
    _verified_only = True
    _deferred: list = []
    try:
        _tog = os.path.join(BASE, 'output', '.verified_only.json')
        if os.path.exists(_tog):
            _verified_only = bool(load_json(_tog, True))
        _hv = os.path.join(BASE, 'output', '.human_verified.jsonl')
        if os.path.exists(_hv):
            for _ln in open(_hv, encoding='utf-8'):
                try:
                    _verified_texts.add(str(json.loads(_ln).get(
                        "text", ""))[:300])
                except Exception:
                    continue
    except Exception:
        pass
    try:
        sys.path.insert(0, BASE)
        from studio_agents import rank_lessons as _rankL
        from studio_agents import lesson_quality as _qualL
        lessons = _rankL(lessons, thin_cap=10)
    except Exception:
        def _qualL(e):
            return 0, "unreviewed"
    for e in lessons:
        try:
            ag, ls = str(e.get('agent', '')), str(e.get('lesson', ''))
            # G-1: waste lessons don't teach.
            try:
                from content_gen import is_test_waste as _wL
                if _wL(ls) or _wL(ag):
                    _flt["poison"] += 1
                    continue
            except Exception:
                pass
            # Poison: Part>=4 farming + freak all-caps shouting.
            try:
                import re as _reP
                _freak = len(ls) > 40 and sum(
                    1 for _c in ls if _c.isupper()) / max(1, len(ls)) > 0.6
                if _reP.search(r"[Pp]art\s*[4-9]\b", ls) or _freak:
                    _flt["poison"] += 1
                    continue
            except Exception:
                pass
            if _verified_only and _verified_texts and \
                    ls[:300] not in _verified_texts:
                _flt["unverified"] += 1
                try:
                    _deferred.append((ag, ls))
                except Exception:
                    pass
                continue
            if ls[:300] in _verified_texts:
                _flt["verified"] += 1
            if len(ls) > 20:
                _v = _qualL(e)[1]
                pairs.append(('principle', f'As {ag}, what did you learn?',
                              f"[{_v}] {ls}"[:300]))
                n_les += 1
                _flt["kept"] += 1
        except Exception:
            continue
    # Fallback: verified-only must never starve the student into
    # silence. Fewer than 20 lesson rows with unverified skipped
    # means training on all (logged in report.json).
    try:
        if _verified_only and n_les < 20 and _deferred:
            for _ag2, _ls2 in _deferred:
                try:
                    _v2 = _qualL({"agent": _ag2, "lesson": _ls2})[1]
                    pairs.append(('principle',
                                  f'As {_ag2}, what did you learn?',
                                  f"[{_v2}] {_ls2}"[:300]))
                    n_les += 1
                except Exception:
                    continue
            _flt["fallback_all"] = True
    except Exception:
        pass
    # D. flywheel stream: pairs appended by every completed render.
    # Merged with dedupe — the dataset grows while the studio works.
    n_stream = 0
    # E. doctrine: academy principles + today's research focus lines.
    # This is the research shelf actually entering the student's head.
    n_doc = 0
    # G. outcomes: joined upload rows (title + metrics + verdict).
    # Only rows with real views teach — zero-view rows are lag, not signal.
    # Script lines ride along when the run_id join landed them.
    n_out = 0
    try:
        sys.path.insert(0, BASE)
        from studio_agents import ACADEMY
        import datetime as _dtD
        _today = _dtD.date.today().isoformat()
        for _ag, _ls in (ACADEMY or {}).items():
            for _l in list(_ls or []):
                if len(str(_l)) > 20:
                    pairs.append(('doctrine',
                                  f'As {_ag}, state one working principle.',
                                  str(_l)[:300]))
                    n_doc += 1
        for _f in os.listdir(os.path.join(BASE, 'output', '.research')):
            if not _f.startswith(_today) or not _f.endswith('.txt'):
                continue
            try:
                _ag2 = _f[len(_today) + 1:-4]
                _txt = open(os.path.join(BASE, 'output', '.research', _f),
                            encoding='utf-8', errors='replace').read()
                _focus = ''
                for _ln in _txt.splitlines():
                    if _ln.startswith('Focus:'):
                        _focus = _ln[6:].strip()[:200]
                        break
                if _focus:
                    pairs.append(('doctrine',
                                  f'As {_ag2}, what does today\'s research '
                                  f'say?',
                                  f'{_focus}'))
                    n_doc += 1
            except Exception:
                continue
    except Exception:
        pass
    try:
        _sp = os.path.join(OUT, 'stream.jsonl')
        if os.path.exists(_sp):
            with open(_sp, encoding='utf-8') as _f:
                for _ln in _f:
                    try:
                        _e = json.loads(_ln)
                        if _e.get('input') and _e.get('target'):
                            pairs.append((_e.get('kind', 'draft'),
                                          str(_e['input'])[:2000],
                                          str(_e['target'])[:4000]))
                            n_stream += 1
                    except Exception:
                        continue
    except Exception:
        pass
    # F. watch: sight through words. Each shipped video contributes
    # (script line + footage filename + QA score -> match verdict).
    # Clip filenames are human descriptions of the footage, so the
    # student learns show-vs-tell correspondence as text. No GPU.
    n_watch = 0
    try:
        import glob as _gb2
        for _cf in _gb2.glob(os.path.join(BASE, 'output', '*_cuts.json')):
            try:
                _cd = json.load(open(_cf, encoding='utf-8'))
            except Exception:
                continue
            _by_line = {}
            for _c in _cd.get('cuts', []):
                try:
                    _li = int(_c.get('line', -1))
                    _src = str(_c.get('src', ''))
                    _tx = str(_c.get('text', ''))
                    if _li >= 0 and _src and _li not in _by_line:
                        _by_line[_li] = (_tx, _src)
                except Exception:
                    continue
            if len(_by_line) < 6:
                continue
            _shown = []
            for _k in sorted(_by_line):
                _tx, _src = _by_line[_k]
                _shown.append(f"L{_k}: {_tx[:80]} | shows: "
                              f"{_src[:60]}")
            pairs.append(('watch',
                          'Do these visuals match these words?\n' +
                          '\n'.join(_shown),
                          'match: footage names the spoken subject '
                          'line by line'))
            n_watch += 1
    except Exception:
        pass
    # Dedupe by full (kind, input): identical rows teach nothing twice.
    # First occurrence wins, stream included.
    _seen, _uniq = set(), []
    for _p in pairs:
        _k = (_p[0], _p[1])
        if _k not in _seen:
            _seen.add(_k)
            _uniq.append(_p)
    pairs = _uniq
    try:
        _of = os.path.join(OUT, 'outcomes.jsonl')
        if os.path.exists(_of):
            with open(_of, encoding='utf-8') as _f:
                for _ln in _f:
                    try:
                        _r = json.loads(_ln)
                    except Exception:
                        continue
                    try:
                        if int(_r.get('views', 0) or 0) <= 0:
                            continue
                        # Human-wins-only: the student learns from videos
                        # humans validated (PUSHING/OK verdicts), not from
                        # hook-issue rows. Views prove reach; verdict
                        # proves humans stayed.
                        _vd0 = str(_r.get('verdict', ''))
                        if not (_vd0.startswith('PUSHING') or
                                _vd0.startswith('OK')):
                            continue
                        _t = str(_r.get('title', ''))
                        _v = int(_r.get('views', 0))
                        _rk = float(_r.get('retention_pct', 0) or 0)
                        _vd = str(_r.get('verdict', ''))
                        _inp = (f"Result: '{_t}' — {_v} views, "
                                f"{_rk}% watched. What worked?")
                        _tgt = f"{_vd} — {_v} views at {_rk}% kept."
                        _sl = _r.get('script_lines') or []
                        if _sl:
                            _inp += (' Script: ' +
                                     ' / '.join(str(x)[:60]
                                                for x in _sl[:8]))
                        pairs.append(('outcome', _inp[:2000], _tgt[:500]))
                        n_out += 1
                    except Exception:
                        continue
    except Exception:
        pass
    # H. negatives (S-1 addendum: student wired into ALL of it). What NOT
    # to do, earned the hard way: fail receipts (provider deaths + what
    # saved the night), gate FAILs (what got parked and why), ban logs
    # (what footage must never air twice). Scarcest, most valuable rows:
    # the house learns its scars, not just its wins. Capped per source
    # so scars season the curriculum without becoming it.
    n_neg = 0
    try:
        import glob as _gbH
        _seen_neg = set()
        _rf = os.path.join(BASE, 'output', '.fail_receipts.jsonl')
        if os.path.exists(_rf):
            with open(_rf, encoding='utf-8', errors='replace') as _f:
                for _ln in _f:
                    try:
                        _r = json.loads(_ln)
                    except Exception:
                        continue
                    try:
                        try:
                            from failreceipt import is_fault as _if_f
                        except Exception:
                            _if_f = lambda _x: True  # noqa: E731
                        if not _if_f(_r):
                            continue
                        _p = str(_r.get('provider', '?'))
                        _e = str(_r.get('error', ''))[:160]
                        _fb = str(_r.get('fallback', ''))
                        _ec = str(_r.get('error_class', 'other'))
                        # Thin errors (empty exception strings, e.g.
                        # TimeoutError with no message) teach nothing as
                        # text -- the CLASS carries the lesson instead.
                        import re as _reN
                        _core = _reN.sub(r'[^a-z]', '', _e.lower())
                        if len(_core) < 12:
                            _e = f"{_p} failed ({_ec})"
                        if (_p, _e) in _seen_neg:
                            continue
                        _seen_neg.add((_p, _e))
                        pairs.append(('negative',
                                      f"{_p} failed ({_e}). What saves "
                                      f"the night?",
                                      f"Do not {_e[:80]} again. "
                                      f"Fallback that held: {_fb[:120] or 'none yet'}."
                                      ))
                        n_neg += 1
                        if n_neg >= 60:
                            break
                    except Exception:
                        continue
        for _gf in _gbH.glob(os.path.join(BASE, 'output', '*.gate.json')):
            try:
                _g = json.load(open(_gf, encoding='utf-8'))
            except Exception:
                continue
            try:
                if str(_g.get('verdict', '')) != 'FAIL':
                    continue
                _fl = ', '.join(_g.get('failed', []))
                _key = ('gate', _fl)
                if _fl and _key not in _seen_neg:
                    _seen_neg.add(_key)
                    pairs.append(('negative',
                                  f"A finished video failed the gate on "
                                  f"{_fl}. Ship or park?",
                                  f"Park. {_fl} means the video is not "
                                  f"shippable until fixed; loud banner, "
                                  f"retry when green."))
                    n_neg += 1
            except Exception:
                continue
    except Exception:
        pass
    # Pinned eval: yesterday's exam questions stay exam questions.
    # Without this, each rebuild reshuffles rows across the split and
    # the model ends up examined on its own homework.
    _pinned = set()
    try:
        _old_eval = os.path.join(OUT, 'eval.jsonl')
        if os.path.exists(_old_eval):
            with open(_old_eval, encoding='utf-8') as _f:
                for _ln in _f:
                    try:
                        _pinned.add(json.loads(_ln).get('input', ''))
                    except Exception:
                        continue
    except Exception:
        pass
    _eval_rows = [p for p in pairs if p[1] in _pinned]
    _rest = [p for p in pairs if p[1] not in _pinned]
    random.Random(7).shuffle(_rest)
    _need = max(1, len(pairs) // 10) - len(_eval_rows)
    _eval_rows += _rest[:max(0, _need)]
    _train_rows = [p for p in pairs if p not in _eval_rows]
    # Curriculum: easy (short) first, hard later. Stable sort keeps the
    # seeded variety inside each length band.
    _train_rows.sort(key=lambda p: len(p[1]))
    eval_pairs, train_pairs = _eval_rows, _train_rows

    def dump(path, rows):
        # Alpaca schema (instruction/input/output): loader-clean for
        # soup data tools and any SFT trainer. kind rides along.
        with open(path, 'w', encoding='utf-8') as f:
            for kind, inp, tgt in rows:
                f.write(json.dumps(
                    {'instruction': f'### Studio task ({kind})',
                     'input': inp, 'output': tgt,
                     'kind': kind}) + '\n')

    dump(os.path.join(OUT, 'train.jsonl'), train_pairs)
    dump(os.path.join(OUT, 'eval.jsonl'), eval_pairs)
    # Manifest: per-row SHA so any tampering or drift is provable.
    # Written AFTER the file SHA exists (it once read an undefined
    # name and silently skipped every run, so manifests went missing).
    _manifest_rows = []
    try:
        import hashlib as _hM
        for _k, _i, _t in train_pairs:
            _manifest_rows.append({"sha256": _hM.sha256(
                (_i + "\n" + _t).encode("utf-8")).hexdigest()[:16],
                "kind": _k})
    except Exception:
        pass
    report = {'train': len(train_pairs), 'eval': len(eval_pairs),
              'cuts_videos': n_cuts, 'judge_windows': n_win,
              'lessons': n_les, 'stream': n_stream,
              'doctrine': n_doc, 'outcomes': n_out,
              'negatives': n_neg, 'unique': len(pairs),
              'lesson_filter': _flt,
              'verified_only': _verified_only}
    # N-3 dataset hash + skew: SHA of the train file pins the bytes the
    # student ate; kind-histogram drift vs the previous report flags
    # silent pipeline changes (a source dying looks like skew first).
    try:
        import hashlib as _hH
        from collections import Counter as _Ctr
        _h = _hH.sha256()
        with open(os.path.join(OUT, 'train.jsonl'), 'rb') as _f:
            for _b in iter(lambda: _f.read(65536), b''):
                _h.update(_b)
        report['dataset_sha'] = _h.hexdigest()[:16]
        _kinds = dict(_Ctr(p[0] for p in pairs))
        report['kinds'] = _kinds
        try:
            _prev = {}
            _rp = os.path.join(OUT, 'report.json')
            if os.path.exists(_rp):
                _prev = json.load(open(_rp, encoding='utf-8')) or {}
            _pk = (_prev.get('kinds') or {})
            _skew = {k: _kinds.get(k, 0) - _pk.get(k, 0)
                     for k in set(_kinds) | set(_pk)}
            report['skew_vs_prev'] = _skew
            # First kinds-bearing run has no baseline: record, don't flag.
            _big = {k: v for k, v in _skew.items()
                    if _pk and abs(v) > max(5, (_pk.get(k, 0) or 0))}
            if _big:
                report['skew_flag'] = _big
        except Exception:
            pass
    except Exception:
        pass
    json.dump(report, open(os.path.join(OUT, 'report.json'), 'w'), indent=1)
    try:
        json.dump({"dataset_sha": report.get("dataset_sha", "?"),
                   "rows": _manifest_rows},
                  open(os.path.join(OUT, 'manifest.json'), 'w'))
    except Exception:
        pass
    # IDLE-MEANS-IDLE log-only: forge rebuilds run in seconds, so the
    # gate records instead of blocking (state rides the report).
    try:
        import sys as _sysF
        _sysF.path.insert(0, BASE)
        from train_loop import box_idle as _biF
        report["idle_gate"] = _biF("forge") or {}
        json.dump(report, open(os.path.join(OUT, 'report.json'), 'w'),
                  indent=1)
    except Exception:
        pass
    print(report)


if __name__ == "__main__":
    # Import-safe (sweep: bare main() rebuilt the dataset on any import).
    main()
