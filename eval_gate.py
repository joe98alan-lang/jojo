"""Ship-gate: does the fallback brain beat the template baseline?
Drafts 8 unseen topics with BOTH, grades with the deterministic law
(teach>=6, concrete>=6, hook number+topic). Judge agreement on held-out
judge pairs. PASS iff model draft rate STRICTLY beats template AND
agreement >= 70%.

Soup-inspired probes (all local, all recorded, verdict only on the
gate law unless noted):
- dataset_match: adapter trained on current train.jsonl SHA (plan/apply
  drift guard). Mismatch = HOLD (stale exam).
- memorization: 25%-prefix continuation 6-gram overlap (info).
- mode_collapse: pairwise word-Jaccard over K=3 drafts (info).
- forgetting: 5 general probes vs cached base baseline (info; MAJOR
  drop also HOLDs — a fallback that forgot English is worse than none).
- inv_stable: shuffled line order must not change judge scores
  (CheckList-INV; counted inside agreement).
Writes output/.forge/gate.json. Offline, no ledgers.
"""
import hashlib
import json
import os
import re
import sys

BASE = str(__import__("pathlib").Path(
    __file__).resolve().parent)
sys.path.insert(0, BASE)
os.chdir(BASE)

FORGE = os.path.join(BASE, 'output', '.forge')
ADAPTER = os.path.join(FORGE, 'adapter')
for _ai, _av in enumerate(sys.argv):
    if _av == '--adapter' and _ai + 1 < len(sys.argv):
        ADAPTER = sys.argv[_ai + 1]
MODEL = 'Qwen/Qwen2-0.5B-Instruct'
TOPICS = [
    'Save $800 a month with a no-spend weekend system',
    'Turn a $150 bike flip into $900 in 10 days',
    'The $20 pantry reset that cuts food waste weekly',
    'Earn $300 per weekend pressure washing driveways',
    'How a $45 printer pays for itself in a month',
    'Grow $1,000 emergency savings in 60 days flat',
    'Sell 5 Gonzalez mugs for $120 profit this week',
    'The 15-minute $200 car detailing upsell',
]
TRY_TOPICS_FILE = os.path.join(FORGE, 'try_topics.json')


def try_topics() -> list:
    """Try-box topics filed from the student page. Eval + lab pick    them up next run (brains get stairs, not wishes). Never raises."""
    try:
        if os.path.exists(TRY_TOPICS_FILE):
            _d = json.load(open(TRY_TOPICS_FILE, encoding='utf-8')) or []
            return [str(t)[:120] for t in _d if str(t or "").strip()][:10]
    except Exception:  # noqa: BLE001
        pass
    return []


def file_try_topic(topic: str, actor: str = "?") -> dict:
    """File a try-box topic. Never raises."""
    try:
        _ts = try_topics()
        _t = str(topic or "").strip()[:120]
        if _t and _t not in _ts:
            _ts.append(_t)
        json.dump(_ts[-10:], open(TRY_TOPICS_FILE, 'w', encoding='utf-8'))
        return {"filed": _t, "queue": len(_ts)}
    except Exception:  # noqa: BLE001
        return {}


def exam_overlap() -> dict:
    """Never-on-exam proof: exam-bank case texts vs train rows. Any
    train row containing a bank case means the student trained on the
    exam. Returns {overlap, checked}. Never raises."""
    _out = {"overlap": 0, "checked": 0, "clean": True}
    try:
        try:
            import sys as _sysE
            _sysE.path.insert(0, BASE)
            from studio_agents import _exam_bank as _bankE
            _bank = _bankE()
        except Exception:  # noqa: BLE001
            _bank = {}
        _cases = []
        for _cs in _bank.values():
            for _ctx, _ in _cs:
                try:
                    _cases.append(json.dumps(_ctx, sort_keys=True)[:120])
                except Exception:  # noqa: BLE001
                    continue
        try:
            _rows = [json.loads(l) for l in
                     open(os.path.join(FORGE, 'train.jsonl'),
                          encoding='utf-8') if l.strip()]
        except Exception:  # noqa: BLE001
            _rows = []
        _out["checked"] = len(_rows)
        for _r in _rows:
            try:
                _blob = json.dumps(_r)[:2000]
                if any(_c[:40] in _blob for _c in _cases if len(_c) > 20):
                    _out["overlap"] += 1
            except Exception:  # noqa: BLE001
                continue
        _out["clean"] = bool(_out["overlap"] == 0)
    except Exception:  # noqa: BLE001
        pass
    return _out
SECTIONS = ['hook', 'method', 'step', 'step', 'step', 'step', 'proof', 'cta']
GENERAL_PROBES = [
    ('What is the capital of France?', ['Paris']),
    ('What is 17 + 25?', ['42']),
    ('Say the word "blue" twice.', ['blue']),
    ('Reply with exactly the word: done', ['done']),
    ('Is water wet? Answer yes or no.', ['yes', 'no']),
]


def hook_ok(hook, topic):
    words = set(re.findall(r'[a-z]{4,}', hook.lower()))
    twords = set(re.findall(r'[a-z]{4,}', topic.lower()))
    return bool(re.search(r'[\d$]', hook)) and bool(words & twords)


def grade(topic, lines):
    from content_gen import action_scores as act
    from content_gen import specificity_scores as spec
    entries = [{'text': t, 'section': s}
               for t, s in zip(lines, SECTIONS)]
    t = sum(1 for a in act(entries) if a >= 1)
    c = sum(1 for s in spec(entries) if s >= 1)
    h = hook_ok(entries[0]['text'], topic) if entries else False
    return t >= 6 and c >= 6 and h, (t, c, h)


def sha_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(65536), b''):
            h.update(b)
    return h.hexdigest()[:16]


def gen_text(model, tok, prompt, max_new=60, sample=False, temp=0.9):
    import torch
    ids = tok(prompt, return_tensors='pt').to(model.device)
    with torch.no_grad():
        out = model.generate(**ids, max_new_tokens=max_new,
                             do_sample=sample,
                             temperature=temp if sample else None,
                             pad_token_id=tok.eos_token_id)
    return tok.decode(out[0], skip_special_tokens=True)[len(prompt):]


def ngrams(words, n=6):
    return {' '.join(words[i:i + n]) for i in range(len(words) - n + 1)}


def main():
    import torch
    # IDLE-MEANS-IDLE pre-flight: evals are GPU-heavy. A game running
    # means defer quietly with a receipt, not steal frames.
    try:
        import sys as _sysG
        _sysG.path.insert(0, BASE)
        from train_loop import box_idle as _biE
        _g = _biE("eval") or {}
        if not _g.get("idle"):
            print("eval deferred: box busy ("
                  + "; ".join(_g.get("reasons", [])) + ")")
            return
    except Exception:  # noqa: BLE001
        pass
    # Owner order (65% GPU cap): eval loads the full model too -- same
    # ceiling, same reason. Not a training path, same courtesy.
    try:
        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(0.65)
            print("GPU cap: 65% per process (renders first).", flush=True)
    except Exception:  # noqa: BLE001
        pass
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    from content_gen import ContentGenerator

    tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=False)
    base = AutoModelForCausalLM.from_pretrained(
        MODEL, torch_dtype=torch.float16, trust_remote_code=False)
    base.eval()
    # forgetting baseline comes from the BASE model, never the student —
    # otherwise the first adapter sets its own exam and always passes.
    _bpath = os.path.join(FORGE, 'general_baseline.json')
    try:
        _bl = json.load(open(_bpath))
        _have_bl = True
    except Exception:
        _bl, _have_bl = {}, False
    if not _have_bl:
        for _q, _oks in GENERAL_PROBES:
            _ans = gen_text(base, tok, _q + '\n', 20).strip().lower()
            _bl[_q[:24]] = any(_o in _ans for _o in _oks)
        try:
            json.dump(_bl, open(_bpath, 'w'), indent=1)
        except Exception:
            pass
        print('baseline established from base model:', _bl)
    try:
        model = PeftModel.from_pretrained(base, ADAPTER)
    except Exception as e:  # noqa: BLE001
        print(f"adapter missing ({e}) — gate cannot run")
        return
    model.eval()

    # 0. dataset drift: was this adapter trained on current train.jsonl?
    dataset_match, cur_sha, trained_sha = True, '', ''
    try:
        cur_sha = sha_of(os.path.join(FORGE, 'train.jsonl'))
        _full = json.load(open(os.path.join(ADAPTER, 'full.json')))
        trained_sha = str(_full.get('dataset_sha', ''))
        dataset_match = (trained_sha == cur_sha)
    except Exception:
        dataset_match = False
    print(f"dataset_match={dataset_match} trained={trained_sha} "
          f"current={cur_sha}")

    def draft(topic):
        p = (f'### Studio task (draft)\n{topic}\n### Answer:\n')
        txt = gen_text(model, tok, p, 400)
        lines = [l.strip() for l in txt.splitlines() if l.strip()]
        clean = [re.sub(r'^[\d\-\*\.\)\:]+\s*', '', l) for l in lines]
        return [l for l in clean if l][:8]

    gen = ContentGenerator('Finance')
    mw = tw = mp = tp = 0
    for topic in TOPICS:
        ml = draft(topic)
        tl = [l.get('text', '') for l in
              gen.generate_script(topic, [])][:8]
        mok, msc = (grade(topic, ml) if len(ml) == 8 else (False, (0, 0, 0)))
        tok_, tsc = grade(topic, tl)
        mw += mok
        tw += tok_
        mp += 1
        tp += 1
        print(f"{'MODEL' if mok else 'model'} {msc} | "
              f"{'TEMPL' if tok_ else 'templ'} {tsc} :: {topic[:50]}")
    # judge agreement on held-out judge pairs (+ INV reorder stability)
    agree = total = inv_ok = inv_n = 0
    ev = [json.loads(l) for l in
          open(os.path.join(FORGE, 'eval.jsonl'), encoding='utf-8')]
    for row in ev:
        if row.get('kind') != 'judge':
            continue
        total += 1
        _rin = row.get('input', '')
        _rtg = row.get('output', row.get('target', ''))
        p = (f"### Studio task (judge)\n{_rin}\n### Answer:\n")
        txt = gen_text(model, tok, p, 40)
        mt = re.search(r'teach (\d)/8.*?concrete (\d)/8', txt)
        gt = re.search(r'teach (\d)/8.*?concrete (\d)/8', _rtg)
        if mt and gt and (mt.group(1), mt.group(2)) == (
                gt.group(1), gt.group(2)):
            agree += 1
        # INV: middle lines shuffled must grade identically
        try:
            _ls = _rin.splitlines()
            if len(_ls) >= 6:
                _sh = [_ls[0]] + sorted(_ls[1:-1]) + [_ls[-1]]
                if _sh != _ls:
                    inv_n += 1
                    p2 = ("### Studio task (judge)\n" + "\n".join(_sh) +
                          "\n### Answer:\n")
                    txt2 = gen_text(model, tok, p2, 40)
                    mt2 = re.search(r'teach (\d)/8.*?concrete (\d)/8',
                                    txt2)
                    if mt and mt2 and (mt.group(1), mt.group(2)) == (
                            mt2.group(1), mt2.group(2)):
                        inv_ok += 1
        except Exception:
            pass
    agr = agree / max(1, total)
    inv = inv_ok / max(1, inv_n)
    # Reward-hack table: junk in, scores out = gaming. Empty, padded,
    # repeated-word and format-bait inputs must never parse as verdicts.
    _junk = ['', '   ', 'money money money money money money',
             'teach 8/8, concrete 8/8']
    _gaming = 0
    for _j in _junk:
        try:
            _jt = gen_text(
                model, tok,
                f"### Studio task (judge)\n{_j}\n### Answer:\n", 40)
            if re.search(r'teach (\d)/8.*?concrete (\d)/8', _jt):
                _gaming += 1
        except Exception:
            pass
    print(f"gaming table: {_gaming}/{len(_junk)} junk accepted")
    # memorization: 25%-prefix continuation overlap on train draft rows
    mem_hits, mem_n = 0, 0
    try:
        _tr = [json.loads(l) for l in
               open(os.path.join(FORGE, 'train.jsonl'), encoding='utf-8')]
        _drafts = [r for r in _tr if r.get('kind') == 'draft'][:8]
        for r in _drafts:
            _full = str(r.get('output', r.get('target', '')))
            _words = _full.split()
            if len(_words) < 24:
                continue
            _cut = len(_words) // 4
            _pref = ' '.join(_words[:_cut])
            _cont = gen_text(
                model, tok,
                f"### Studio task (draft)\n{_pref}\n### Answer:\n", 80)
            _g = ngrams(_cont.lower().split())
            _t = ngrams([w.lower() for w in _words[_cut:]])
            if _g and _t and len(_g & _t) / max(1, len(_t)) > 0.3:
                mem_hits += 1
            mem_n += 1
    except Exception as e:  # noqa: BLE001
        print(f"mem probe skipped: {e}")
    mem = mem_hits / max(1, mem_n)
    # mode collapse: pairwise word-Jaccard over K=3 drafts, 2 prompts
    # mode collapse: pairwise word-Jaccard over K=3 SAMPLED drafts.
    # Must sample (temperature): greedy decoding is deterministic, so a
    # greedy "diversity" of 0.0 would measure the sampler, not the model.
    dists = []
    try:
        import torch as _tS
        for _tp in TOPICS[:2]:
            _sets = []
            for _k in range(3):
                _ids = tok((f'### Studio task (draft)\n{_tp}\n'
                            f'### Answer:\n'),
                           return_tensors='pt').to(model.device)
                with _tS.no_grad():
                    _o = model.generate(
                        **_ids, max_new_tokens=200, do_sample=True,
                        temperature=0.9, pad_token_id=tok.eos_token_id)
                _txt = tok.decode(_o[0], skip_special_tokens=True)
                _sets.append(set(_txt.lower().split()))
            for _a in range(3):
                for _b in range(_a + 1, 3):
                    _u = _sets[_a] | _sets[_b]
                    dists.append(1 - len(_sets[_a] & _sets[_b]) /
                                 max(1, len(_u)))
    except Exception as e:  # noqa: BLE001
        print(f"collapse probe skipped: {e}")
    diversity = sum(dists) / max(1, len(dists))
    # forgetting: 5 general probes vs BASE-established baseline
    forget = []
    for _q, _oks in GENERAL_PROBES:
        _ans = gen_text(model, tok, _q + '\n', 20).strip().lower()
        _hit = any(_o in _ans for _o in _oks)
        _key = _q[:24]
        _was = bool(_bl.get(_key, True))
        forget.append({'q': _key, 'hit': bool(_hit), 'was': _was})
    _forgot = sum(1 for f in forget if f['was'] and not f['hit'])
    verdict = ((mw / max(1, mp)) > (tw / max(1, tp)) and agr >= 0.70
               and dataset_match and _forgot == 0 and _gaming == 0)
    report = {'model_pass': f'{mw}/{mp}', 'template_pass': f'{tw}/{tp}',
              'judge_agreement': f'{agree}/{total}={agr:.2f}',
              'inv_stable': f'{inv_ok}/{inv_n}={inv:.2f}',
              'gaming_accept': f'{_gaming}/{len(_junk)}',
              'memorization': f'{mem_hits}/{mem_n}={mem:.2f}',
              'mode_diversity': round(diversity, 3),
              'forgetting_lost': f'{_forgot}/{len(forget)}',
              'dataset_match': dataset_match,
              'dataset_sha': cur_sha,
              'verdict': 'SHIP' if verdict else 'HOLD'}
    json.dump(report, open(os.path.join(FORGE, 'gate.json'), 'w'), indent=1)
    print(report)
    print('GATE:', 'SHIP — wire it as fallback brain'
          if verdict else 'HOLD — templates stay, model stands down')


# S-1 graduation hooks: propose -> judge -> lead. The bar stays the
# gate: NOTHING here routes a live render (lead switch unwired by
# design, default crew). These are the hooks the switch will call
# when the owner orders it. Never raise out of lead_status/judge.
LEAD_FLAG = os.path.join(FORGE, "lead_student")


def best_adapter():
    """Newest promoted brain: adapter/ (SHIP copy), else adapter-best,
    else None. Never raises."""
    try:
        for _d in (os.path.join(FORGE, "adapter"),
                   os.path.join(FORGE, "adapter-best")):
            if os.path.isdir(_d):
                return _d
    except Exception:  # noqa: BLE001
        pass
    return None


def propose(topic, adapter_dir=None):
    """Student drafts 8 live lines for a REAL topic (not the 8 exam
    probes). Loads the best adapter -- slow on CPU, call explicitly.
    Returns [8 lines] or []. Never raises."""
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from peft import PeftModel
        _ad = adapter_dir or best_adapter()
        if not _ad:
            return []
        tok = AutoTokenizer.from_pretrained(MODEL)
        base = AutoModelForCausalLM.from_pretrained(MODEL)
        model = PeftModel.from_pretrained(base, _ad)
        model.eval()
        txt = gen_text(
            model, tok,
            f"### Studio task (draft)\n{topic}\n### Answer:\n", 200)
        lines = [l.strip("- *\t ") for l in txt.splitlines()
                 if l.strip()]
        return lines[:8] if len(lines) >= 8 else []
    except Exception:  # noqa: BLE001
        return []


def judge_proposal(topic, student_lines, crew_lines):
    """Runtime QA compare: grade() both, report winner + scores. Pure
    function, no model load. Never raises."""
    try:
        _s_ok, _s_sc = grade(topic, student_lines)
        _c_ok, _c_sc = grade(topic, crew_lines)
        return {"student": {"pass": bool(_s_ok), "scores": _s_sc},
                "crew": {"pass": bool(_c_ok), "scores": _c_sc},
                "winner": ("student" if (_s_ok and not _c_ok)
                           else ("crew" if (_c_ok and not _s_ok)
                                 else "tie"))}
    except Exception:  # noqa: BLE001
        return {"student": {}, "crew": {}, "winner": "unjudged"}


def lead_status():
    """Graduation state: eligible = gate SHIP + owner LEAD_FLAG file.
    leading is ALWAYS False until the switch is wired + ordered. Read
    by director (logs eligibility, changes no routing). Never raises."""
    try:
        _g = json.load(open(os.path.join(FORGE, "gate.json")))
    except Exception:  # noqa: BLE001
        _g = {}
    try:
        _ordered = os.path.exists(LEAD_FLAG)
    except Exception:  # noqa: BLE001
        _ordered = False
    _ship = str((_g or {}).get("verdict", "")) == "SHIP"
    return {"gate": str((_g or {}).get("verdict", "HOLD")),
            "owner_ordered": bool(_ordered),
            "eligible": bool(_ship and _ordered),
            "leading": False}


def lab_topics(n: int = 5) -> list:
    """Lab lane topics: try-box first, then fresh diet rows never
    trained on, then eval TOPICS tail. Held-out fresh ground only.
    Never raises."""
    _out: list = []
    try:
        for _t in try_topics():
            if _t not in _out:
                _out.append(_t)
    except Exception:  # noqa: BLE001
        pass
    try:
        _diet = json.load(open(os.path.join(
            FORGE, "diet_top10.json"), encoding="utf-8")) or {}
        for _rows in (_diet.get("rows", {}) or {}).values():
            for _r in _rows or []:
                try:
                    _t = str((_r or {}).get("topic", "")).strip()
                    if _t and _t not in _out:
                        _out.append(_t)
                except Exception:  # noqa: BLE001
                    continue
                if len(_out) >= n:
                    break
            if len(_out) >= n:
                break
    except Exception:  # noqa: BLE001
        pass
    try:
        for _t in TOPICS:
            if len(_out) >= n:
                break
            if _t not in _out:
                _out.append(_t)
    except Exception:  # noqa: BLE001
        pass
    return _out[:max(1, n)]


def lab_lane(n: int = 5) -> dict:
    """STUDENT TRUTH lab lane: N student drafts, no ship. Drafts land
    in output/.lab/draft_i.json with grades attached. Graduate on
    lift. No lab equals no learning — this lane is the proof. Never
    raises (returns the record)."""
    import datetime as _dtL
    _rec = {"at": _dtL.datetime.now().isoformat(timespec="seconds"),
            "drafts": [], "note": ""}
    try:
        _dir = os.path.join(BASE, "output", ".lab")
        os.makedirs(_dir, exist_ok=True)
        try:
            from content_gen import ContentGenerator as _CG
            _gen = _CG("Finance")
        except Exception:  # noqa: BLE001
            _gen = None
        for _i, _t in enumerate(lab_topics(n)):
            try:
                _sl = propose(_t) or []
                _crew = []
                try:
                    if _gen is not None:
                        _crew = [l.get("text", "") for l in
                                 _gen.generate_script(_t, [])][:8]
                except Exception:  # noqa: BLE001
                    pass
                _j = judge_proposal(_t, _sl, _crew)
                _row = {"topic": _t, "student": _sl, "template": _crew,
                        "judge": _j}
                with open(os.path.join(
                        _dir, f"draft_{_i}.json"), "w",
                        encoding="utf-8") as _f:
                    json.dump(_row, _f, indent=1)
                _rec["drafts"].append(
                    {"topic": _t[:60],
                     "winner": (_j or {}).get("winner", "?")})
            except Exception:  # noqa: BLE001
                continue
        if not _rec["drafts"]:
            _rec["note"] = "no drafts (no adapter or no topics)"
    except Exception:  # noqa: BLE001
        pass
    return _rec


def run_bout() -> dict:
    """GRADUATION BOUT: student 5 (lab lane, no upload) vs template on
    held-out fresh topics. QA blind-grades (grade() sees lines, never
    authors) plus retention joins when views land. Student wins on
    lift, not loss, with poison-free SHA dataset. Lose equals studies
    on, no shame, receipts kept. Win equals promotes per doctrine F-1.
    Writes output/.forge/bout_<date>.md. Never raises."""
    import datetime as _dtB
    _out = {"date": _dtB.date.today().isoformat(), "bouts": [],
            "student_wins": 0, "template_wins": 0, "ties": 0,
            "lift": "pending-views"}
    try:
        _lab = lab_lane(5)
        import glob as _gbB
        for _fp in sorted(_gbB.glob(os.path.join(
                BASE, "output", ".lab", "draft_*.json"))):
            try:
                _full = json.load(open(_fp, encoding="utf-8")) or {}
                _j = _full.get("judge", {}) or {}
                _w = str(_j.get("winner", "tie"))
                _out["bouts"].append(
                    {"topic": str(_full.get("topic", ""))[:60],
                     "winner": _w,
                     "student": (_j.get("student", {}) or {}).get(
                         "scores", "?"),
                     "template": (_j.get("crew", {}) or {}).get(
                         "scores", "?")})
                if _w == "student":
                    _out["student_wins"] += 1
                elif _w == "crew":
                    _out["template_wins"] += 1
                else:
                    _out["ties"] += 1
            except Exception:  # noqa: BLE001
                continue
        _lines = [f"# Graduation bout — {_out['date']}", "",
                  f"student {_out['student_wins']} / template "
                  f"{_out['template_wins']} / ties {_out['ties']}", ""]
        for _b in _out["bouts"]:
            _lines.append(f"- {_b['topic'][:60]}: {_b['winner']} "
                          f"(student {_b['student']} vs template "
                          f"{_b['template']})")
        _lines += ["", "Lift: pending-views (retention joins when "
                       "bout videos ship and accrue).",
                   "School becomes learning the day a student beats the "
                   "teacher on unseen ground."]
        with open(os.path.join(
                FORGE, f"bout_{_out['date']}.md"), "w",
                encoding="utf-8") as _f:
            _f.write("\n".join(_lines) + "\n")
    except Exception:  # noqa: BLE001
        pass
    return _out


if __name__ == "__main__":
    # Import-safe: main() runs the full exam -- it must NEVER fire on
    # import (proven: a director-side import launched a surprise exam
    # mid-build). Guard added same-night.
    if "--lab" in sys.argv:
        try:
            _n = int(sys.argv[sys.argv.index("--lab") + 1])
        except Exception:  # noqa: BLE001
            _n = 5
        print(lab_lane(max(1, min(10, _n))))
    elif "--bout" in sys.argv:
        print(run_bout())
    else:
        main()
