"""Self-training loop: the student trains, sits the exam, and on HOLD
adjusts itself and retries — never trains on exam questions, stands
down for renders. --continuous runs forever: idle-gated sessions that
compound into months of training, keep-best by eval loss, SHIP only
promotes. Writes output/.forge/loop.json.
Run: python train_loop.py [--rounds 3] | [--continuous]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

FORGE = os.path.join(BASE, 'output', '.forge')
PY = sys.executable
LOOP_GUARD = os.path.join(FORGE, 'loop.guard')
TRAIN_DUE = os.path.join(FORGE, 'train_due')
LOOP_PAUSE = os.path.join(BASE, 'output', '.loop_pause.json')


def loop_paused() -> dict:
    """Pause flag: POST /pause sets {actor, at}; the loop sleeps
    instead of training (responds in seconds, actor-logged). Empty =
    running. Never raises."""
    try:
        if os.path.exists(LOOP_PAUSE):
            return json.load(open(LOOP_PAUSE, encoding='utf-8')) or {}
    except Exception:  # noqa: BLE001
        pass
    return {}


def set_paused(actor: str, on: bool) -> dict:
    """Pause/unpause the loop with actor log. Never raises."""
    try:
        import datetime as _dtP
        if on:
            json.dump({"actor": str(actor or "?")[:60],
                       "at": _dtP.datetime.now().isoformat(
                           timespec="seconds")},
                      open(LOOP_PAUSE, 'w', encoding='utf-8'))
            return {"paused": True, "actor": actor}
        try:
            os.remove(LOOP_PAUSE)
        except Exception:  # noqa: BLE001
            pass
        return {"paused": False}
    except Exception:  # noqa: BLE001
        return {}


def idle_status() -> dict:
    """STUDENT TRUTH idle, defined in one file: lock-free AND
    00:00-05:00 window AND quota unfrozen. next_window shown on page.
    Unscheduled = undone — this schedule is the definition. Never
    raises."""
    import datetime as _dtI
    _out = {"idle": False, "lock_free": False, "night_window": False,
            "quota_ok": False, "next_window": "", "reason": ""}
    try:
        _now = _dtI.datetime.now()
        _out["lock_free"] = not lock_held()
        _out["night_window"] = 0 <= _now.hour < 5
        try:
            _qz = json.load(open(os.path.join(
                BASE, 'output', '.quota_freeze.json'))) or {}
            import time as _tI
            _frozen = bool(_qz.get("frozen")) and float(
                _qz.get("until", 0) or 0) > _tI.time()
            _out["quota_ok"] = not _frozen
        except Exception:  # noqa: BLE001
            _out["quota_ok"] = True
        _out["idle"] = bool(_out["lock_free"] and _out["night_window"]
                            and _out["quota_ok"])
        try:
            _nx = _now.replace(hour=0, minute=0, second=0,
                               microsecond=0)
            if _now.hour >= 5:
                _nx += _dtI.timedelta(days=1)
            _out["next_window"] = _nx.strftime("%m-%d %H:%M")
        except Exception:  # noqa: BLE001
            pass
        if not _out["idle"]:
            _miss = [k for k in ("lock_free", "night_window",
                                 "quota_ok") if not _out[k]]
            _out["reason"] = "waiting: " + ",".join(_miss)
    except Exception:  # noqa: BLE001
        pass
    return _out


def student_wired() -> bool:
    """Does any GENERATION path load a PEFT adapter? Training writes
    output/.forge/adapter/, but a trained student only earns its compute
    if a writer actually loads it. Scan the shipped source (trainers and
    the evaluator excepted -- they load it to build and grade it, not to
    ship). Never raises."""
    try:
        _skip = ("train_loop.py", "train_full.py", "eval_gate.py",
                 "forge_dataset.py")
        for _fn in sorted(os.listdir(BASE)):
            if not _fn.endswith(".py") or _fn in _skip:
                continue
            try:
                _src = open(os.path.join(BASE, _fn), encoding="utf-8",
                            errors="replace").read()
            except Exception:  # noqa: BLE001
                continue
            if "PeftModel" in _src or ("ADAPTER" in _src and
                                       "from_pretrained" in _src):
                return True
        return False
    except Exception:  # noqa: BLE001
        return False


def promote_student(actor: str, confirmed: bool = False) -> dict:
    """Manual promote with meddling-guard: adapter-best copies to
    adapter/ ONLY on held-out lift eligibility (same rule as the loop)
    AND explicit owner confirm AND WHY.md with the lift row attached.
    Vibe promotes nothing. Returns the record. Never raises."""
    import datetime as _dtM
    _out = {"promoted": False, "reason": ""}
    try:
        if not confirmed:
            _out["reason"] = "needs explicit confirm (second eyes)"
            return _out
        _pd = {}
        try:
            sys.path.insert(0, BASE)
            from analytics_engine import promotion_eligible as _pe
            _pd = _pe() or {}
        except Exception:  # noqa: BLE001
            pass
        if not bool((_pd or {}).get("eligible", False)):
            _out["reason"] = (
                f"no held-out lift (lift "
                f"{float((_pd or {}).get('lift_pp', 0) or 0):+.1f}pp, "
                f"need +2.0)")
            return _out
        _src = os.path.join(FORGE, 'adapter-best')
        _dst = os.path.join(FORGE, 'adapter')
        if not os.path.isdir(_src):
            _out["reason"] = "no adapter-best to promote"
            return _out
        if os.path.isdir(_dst):
            shutil.rmtree(_dst, ignore_errors=True)
        shutil.copytree(_src, _dst)
        _row = {"at": _dtM.datetime.now().isoformat(timespec="seconds"),
                "actor": str(actor or "?")[:60],
                "lift_pp": float((_pd or {}).get("lift_pp", 0) or 0),
                "channel_avg": (_pd or {}).get("channel_avg"),
                "baseline": (_pd or {}).get("baseline"),
                "n": (_pd or {}).get("n")}
        _wired = student_wired()
        _cons = ("YES" if _wired else
                 "NO -- nothing loads this adapter; it is a checkpoint, "
                 "not a ship change.")
        try:
            with open(os.path.join(_dst, 'WHY.md'), 'w',
                      encoding='utf-8') as _f:
                _f.write(f"# WHY promoted\n\nLift row: {_row}\n\n"
                         f"Rule: held-out lift >= +2pp plus gate SHIP. "
                         f"Notes or midden — this is the note.\n\n"
                         f"Consumed by a generator: {_cons}\n")
        except Exception:  # noqa: BLE001
            pass
        _out.update({"promoted": True, "why": _row, "wired": _wired})
        try:
            from failreceipt import emit as _emitP
            _emitP("student", f"promoted by {actor}: lift "
                              f"{_row['lift_pp']:+.1f}pp",
                   "WHY.md attached", -1.0, "")
        except Exception:  # noqa: BLE001
            pass
        return _out
    except Exception as _e:  # noqa: BLE001
        _out["reason"] = f"promote failed honestly ({_e})"
        return _out


def training_due():
    """True when a fresh upload opened a training window. The uploader
    touches this flag with the new video id; the loop wakes early,
    reforges with the new outcome row, and studies in the gap between
    uploads. One-shot: consumed on read. Never raises."""
    try:
        if os.path.exists(TRAIN_DUE):
            try:
                vid = open(TRAIN_DUE, encoding='utf-8').read().strip()
            except Exception:  # noqa: BLE001
                vid = ''
            try:
                os.remove(TRAIN_DUE)
            except Exception:  # noqa: BLE001
                pass
            print(f"training window open (upload {vid or '?'} landed)",
                  flush=True)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def lock_held():
    try:
        from proc import locked
        held, _ = locked()
        return bool(held)
    except Exception:
        return False


def box_readings() -> dict:
    """One snapshot: GPU util %, VRAM free MB, CPU %, GPU temp C.
    FC-25-class loads pin GPU + CPU together — the gate reads both,
    so games never sneak past a GPU-only check. Temp guard: 80C pauses
    training by law, not luck (throttle line ~87C, danger past 83C).
    Never raises (unknowns are None)."""
    _r = {"gpu_util": None, "vram_free_mb": None, "cpu_pct": None,
          "gpu_temp_c": None}
    try:
        import subprocess as _sp
        _g = _sp.run(
            ['nvidia-smi',
             '--query-gpu=utilization.gpu,memory.free,temperature.gpu',
             '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=30)
        _parts = (str(_g.stdout or "").strip().split(",") + ["", "", ""])
        try:
            _r["gpu_util"] = float(_parts[0].strip())
        except Exception:  # noqa: BLE001
            pass
        try:
            _r["vram_free_mb"] = float(_parts[1].strip())
        except Exception:  # noqa: BLE001
            pass
        try:
            _r["gpu_temp_c"] = float(_parts[2].strip())
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    try:
        import psutil as _ps
        _r["cpu_pct"] = float(_ps.cpu_percent(interval=1))
    except Exception:  # noqa: BLE001
        pass
    return _r


def _gate_log() -> str:
    """Where the idle gate files its rows. JOJO_GATE_LOG moves the file, so a
    test run can prove the log works without appending rows the trainer will
    read as history -- 223 'idle-test' rows sat in the real log before this
    escape hatch existed. Blank means default. Never raises."""
    try:
        _p = (os.getenv("JOJO_GATE_LOG", "") or "").strip()
        if _p:
            return _p
    except Exception:  # noqa: BLE001
        pass
    return os.path.join(BASE, 'output', '.idle_gate.jsonl')


def box_idle(context: str = "") -> dict:
    """IDLE-MEANS-IDLE gate: background work starts ONLY on a truly
    idle box — GPU util <15% AND VRAM free >=1GB AND CPU <50% AND GPU
    temp <80C AND no render lock. A game running equals box busy, full
    stop; a feverish box rests regardless of load. Every
    check logs to .idle_gate.jsonl (checks plus defers with reasons).
    User-ordered renders always preempt (they hold the lock, which
    fails this gate by design). Never raises."""
    _r = box_readings()
    _reasons = []
    try:
        if lock_held():
            _reasons.append("render lock held (user preempts)")
        _t = _r.get("gpu_temp_c")
        if _t is not None and _t >= 80:
            _reasons.append(f"gpu fever {_t:.0f}C (line 80C, rests)")
        _g = _r.get("gpu_util")
        if _g is None:
            _reasons.append("no GPU meter")
        elif _g >= 15:
            _reasons.append(f"gpu {_g:.0f}% (game-class load?)")
        _v = _r.get("vram_free_mb")
        if _v is not None and _v < 1024:
            _reasons.append(f"vram free {_v:.0f}MB")
        _c = _r.get("cpu_pct")
        if _c is None:
            pass
        elif _c >= 50:
            _reasons.append(f"cpu {_c:.0f}%")
    except Exception:  # noqa: BLE001
        pass
    _idle = not _reasons
    try:
        import datetime as _dtG
        import json as _jsG
        with open(_gate_log(), "a", encoding="utf-8") as _f:
            _f.write(_jsG.dumps(
                {"at": _dtG.datetime.now().isoformat(timespec="seconds"),
                 "context": str(context or "")[:60],
                 "idle": bool(_idle),
                 "readings": _r,
                 "reason": "; ".join(_reasons) or "idle"}) + "\n")
    except Exception:  # noqa: BLE001
        pass
    return {"idle": bool(_idle), "readings": _r,
            "reasons": _reasons}


def gpu_busy():
    """True when the GPU is hot with someone else's work."""
    try:
        import subprocess as _spG
        r = _spG.run(
            ['nvidia-smi', '--query-gpu=utilization.gpu',
             '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=30,
            creationflags=getattr(_spG, "CREATE_NO_WINDOW", 0))
        return int((r.stdout or '0').strip().split()[0]) > 50
    except Exception:  # noqa: BLE001
        return False


def claim_loop():
    """Single instance, heartbeat-guarded. A dead loop's guard goes
    stale within 30 min and is reclaimable. Returns True if WE own it."""
    try:
        now = time.time()
        try:
            d = json.load(open(LOOP_GUARD))
        except Exception:
            d = {}
        if d:
            try:
                age = now - float(d.get('t', 0))
            except Exception:
                age = 9999
            if age < 1800 and d.get('pid') not in (None, os.getpid()):
                return False
        json.dump({'pid': os.getpid(), 't': now},
                  open(LOOP_GUARD, 'w'))
        return True
    except Exception:  # noqa: BLE001
        return False


def heartbeat():
    try:
        json.dump({'pid': os.getpid(), 't': time.time()},
                  open(LOOP_GUARD, 'w'))
    except Exception:  # noqa: BLE001
        pass


def loop_watch(max_idle_h: float = 6.0) -> dict:
    """Loop-death watchdog: heartbeat per round + banner if no round in
    N idle hours. Renders excluded (a hot camera pauses training by
    design — same lock respected, never alarmed). A loop that dies
    silently gaps training with no alarm; this is the alarm. Returns
    {alive, age_h, reason}. Never raises."""
    _out = {"alive": True, "age_h": 0.0, "reason": "beating"}
    try:
        import datetime as _dtW
        _now = _dtW.datetime.now()
        _last = None
        try:
            _st = json.load(open(os.path.join(FORGE, 'loop.json')))
            for _r in (_st.get('rounds', []) or [])[::-1]:
                try:
                    _last = _dtW.datetime.fromisoformat(
                        str(_r.get('t_end', ''))[:16])
                    break
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        if _last is None:
            try:
                _g = json.load(open(LOOP_GUARD))
                _last = _dtW.datetime.fromtimestamp(
                    float(_g.get('t', 0)))
            except Exception:  # noqa: BLE001
                pass
        # Fresher wins: the guard beats every round START (a running
        # session's t_end doesn't exist yet). Stale guard + stale rounds
        # together mean dead.
        try:
            _g = json.load(open(LOOP_GUARD))
            _gt = _dtW.datetime.fromtimestamp(float(_g.get('t', 0)))
            if _gt > (_last or _gt):
                _last = _gt
        except Exception:  # noqa: BLE001
            pass
        if _last is None:
            _out.update({"alive": False, "reason": "no heartbeat ever"})
            return _out
        _age_h = (_now - _last).total_seconds() / 3600
        _out["age_h"] = round(_age_h, 1)
        if _age_h <= max_idle_h:
            return _out
        # Renders excluded: hot cameras pause the loop by design.
        try:
            import sys as _sysW
            _sysW.path.insert(0, BASE)
            from proc import locked as _lkW
            _held, _ = _lkW()
            if _held:
                _out["reason"] = "paused (renders hot — by design)"
                return _out
        except Exception:  # noqa: BLE001
            pass
        try:
            _recent_render = False
            for _p in (os.path.join(BASE, 'output'),):
                import glob as _gbW
                for _f in _gbW.glob(_p + '/*_final.mp4'):
                    try:
                        if (_now.timestamp() - os.path.getmtime(_f)
                                < max_idle_h * 3600):
                            _recent_render = True
                            break
                    except Exception:  # noqa: BLE001
                        continue
            if _recent_render:
                _out["reason"] = "paused (recent render — by design)"
                return _out
        except Exception:  # noqa: BLE001
            pass
        _out.update({"alive": False,
                     "reason": f"no round in {_out['age_h']}h (idle)"})
        try:
            _sysW.path.insert(0, BASE)
            from failreceipt import emit as _emitW
            _emitW("student-loop",
                   f"dead {_out['age_h']}h — no round, no render excuse",
                   "restart train_loop --continuous", -1.0, "")
        except Exception:  # noqa: BLE001
            pass
        return _out
    except Exception:  # noqa: BLE001
        return _out


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=3600,
                           creationflags=getattr(
                               subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, (r.stdout or "")[-2000:]
    except Exception as e:  # noqa: BLE001
        return 99, f"loop-step failed honestly: {e}"


def session(n, base_steps=100, device='cuda', out=None, resume=False):
    """One train+gate session. CPU sessions are exam-free micro-tunes
    (10 steps) that accumulate into adapter-cpu for GPU sessions to
    evaluate later. Returns (verdict, eval_loss or None)."""
    if device == 'cpu':
        steps, rank, seed = 10, 8, 7 + (n - 1) * 4
        out = out or os.path.join(FORGE, 'adapter-cpu')
    else:
        steps = int(base_steps * (1.5 ** ((n - 1) % 4)))
        rank = 16 if n % 3 == 0 else 8
        seed = 7 + (n - 1) * 4
        out = out or os.path.join(FORGE, f'adapter-r{n}')
    print(f"\n=== SESSION {n}: steps={steps} rank={rank} seed={seed} "
          f"device={device} ===", flush=True)
    run([PY, os.path.join(BASE, 'forge_dataset.py')])
    _cmd = [PY, os.path.join(BASE, 'train_full.py'),
            '--steps', str(steps), '--rank', str(rank),
            '--seed', str(seed), '--out', out, '--no-gate',
            '--device', device]
    if resume:
        _cmd.append('--resume')
    code, _ = run(_cmd)
    if code != 0:
        return 'ERROR', None, out
    if device == 'cpu':
        # CPU micro-sessions bank weights for GPU sessions to examine
        # later; examining here would steal the render's GPU.
        print(f"SESSION {n} BANKED (cpu micro-tune, exam later)",
              flush=True)
        return 'STUDY', None, out
    run([PY, os.path.join(BASE, 'eval_gate.py'), '--adapter', out])
    try:
        g = json.load(open(os.path.join(FORGE, 'gate.json')))
    except Exception:
        g = {}
    try:
        shutil.copyfile(os.path.join(FORGE, 'gate.json'),
                        os.path.join(FORGE, f'gate-r{n}.json'))
    except Exception:
        pass
    verdict = str(g.get('verdict', 'HOLD'))
    try:
        f = json.load(open(os.path.join(FORGE, 'full.json')))
        ev = f.get('eval_loss')
    except Exception:
        ev = None
    print(f"SESSION {n} GATE: {verdict} {g}", flush=True)
    return verdict, ev, out


def keep_best(ev, out, best):
    """Keep the lowest-eval-loss adapter ever. Loss is TELEMETRY, not a
    promotion ticket (U-1): falling loss with flat retention promotes
    nothing. Promotion happens at the SHIP gate below, and only with
    retention-lift eligibility. Returns updated best."""
    try:
        if ev is None:
            return best
        if best is None or ev < best['eval_loss']:
            dest = os.path.join(FORGE, 'adapter-best')
            if os.path.isdir(dest):
                shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(out, dest)
            _pin = ""
            try:
                import hashlib as _hhB
                _w = os.path.join(dest, 'adapter_model.safetensors')
                if os.path.exists(_w):
                    _h = _hhB.sha256()
                    with open(_w, 'rb') as _f:
                        for _b in iter(lambda: _f.read(65536), b''):
                            _h.update(_b)
                    _pin = _h.hexdigest()[:16]
            except Exception:  # noqa: BLE001
                pass
            best = {'eval_loss': ev, 'adapter': dest,
                    'at': time.strftime('%Y-%m-%dT%H:%M'),
                    'weights_sha': _pin}
            json.dump(best, open(os.path.join(FORGE, 'best.json'), 'w'),
                      indent=1)
            print(f"new best (telemetry only): eval_loss={ev:.3f}", flush=True)
        return best
    except Exception:  # noqa: BLE001
        return best


def main(rounds=3, continuous=False):
    if not claim_loop():
        print('another loop owns training — exiting')
        return 'BUSY'
    log = {'rounds': []}
    try:
        best = None
        try:
            best = json.load(open(os.path.join(FORGE, 'best.json')))
        except Exception:
            pass
        try:
            state = json.load(open(os.path.join(FORGE, 'loop.json')))
            n0 = len(state.get('rounds', []))
        except Exception:
            n0 = 0
        n = n0
        verdict = 'HOLD'
        while True:
            n += 1
            # Stopwatch (owner order): every round stamps start/end so
            # session time becomes a visible, optimizable metric. Rounds
            # before this stamp have no clock -- averages honestly start
            # from the first stamped round, never backfilled.
            _t0 = time.time()
            _t0s = time.strftime('%Y-%m-%dT%H:%M')

            def _timed(_d):
                try:
                    _d = dict(_d)
                    _d["t_start"] = _t0s
                    _d["t_end"] = time.strftime('%Y-%m-%dT%H:%M')
                    _d["elapsed_s"] = round(time.time() - _t0, 1)
                except Exception:  # noqa: BLE001
                    pass
                return _d

            heartbeat()
            _pz = loop_paused()
            if _pz:
                print(f"paused by {_pz.get('actor', '?')} "
                      f"({_pz.get('at', '?')}) — sleeping, not training",
                      flush=True)
                time.sleep(60)
                continue
            if lock_held():
                # Cameras hot: study on CPU at lowest priority instead of
                # idling — 10 quiet steps into adapter-cpu, then re-check.
                # User-ordered renders always preempt background.
                print(f'session {n}: cameras hot — CPU micro-study',
                      flush=True)
                v, ev, out = session(n, device='cpu', resume=True)
                log['rounds'].append(_timed({'n': n,
                                             'trained': v != 'ERROR',
                                             'device': 'cpu',
                                             'adapter': out, 'verdict': v}))
                json.dump({'verdict': verdict, 'best': best,
                           'rounds': log['rounds'][-20:]},
                          open(os.path.join(FORGE, 'loop.json'), 'w'),
                          indent=1)
                time.sleep(300)
                continue
            # IDLE-MEANS-IDLE pre-flight: a game running equals box busy.
            # No render lock here, so box-busy means play, not work —
            # full sleep, not even micro-study. Gaming is sacred.
            _gate = box_idle(f"session-{n}")
            if not _gate.get("idle"):
                print(f"session {n}: box busy "
                      f"({'; '.join(_gate.get('reasons', []))}) — "
                      f"sleeping 10 min, student waits for quiet",
                      flush=True)
                time.sleep(600)
                continue
            # Mid-session yield resume: a game interrupted a round, and
            # checkpoints reload here warm instead of restarting cold.
            try:
                _yp = os.path.join(FORGE, ".yielded")
                if os.path.exists(_yp):
                    _yd = json.load(open(_yp, encoding="utf-8")) or {}
                    _yo = str(_yd.get("out", "") or "")
                    if _yo and os.path.isdir(_yo):
                        print(f"resuming yielded round -> {_yo} "
                              f"(warm start, game left?)", flush=True)
                        _yv, _yev, _yout = session(
                            n, device="cuda", out=_yo, resume=True)
                        try:
                            os.remove(_yp)
                        except Exception:  # noqa: BLE001
                            pass
                        v, ev, out = _yv, _yev, _yout
                        if v == 'ERROR':
                            log['rounds'].append(
                                _timed({'n': n, 'trained': False,
                                        'resumed': True}))
                        else:
                            best = keep_best(ev, out, best)
                            log['rounds'].append(
                                _timed({'n': n, 'trained': True,
                                        'device': 'cuda',
                                        'adapter': out,
                                        'eval_loss': ev, 'verdict': v,
                                        'resumed': True}))
                            verdict = v
                        json.dump(
                            {'verdict': verdict, 'best': best,
                             'rounds': log['rounds'][-20:]},
                            open(os.path.join(FORGE, 'loop.json'),
                                 'w'), indent=1)
                        continue
                    try:
                        os.remove(_yp)
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001
                pass
            v, ev, out = session(n)
            if v == 'ERROR':
                log['rounds'].append(_timed({'n': n, 'trained': False}))
            else:
                best = keep_best(ev, out, best)
                # CPU bank gets examined too when it has fresh weights:
                # quiet study still earns its exam.
                try:
                    _cpu = os.path.join(FORGE, 'adapter-cpu')
                    _mark = os.path.join(FORGE, 'cpu-gated')
                    _w = os.path.join(
                        _cpu, 'adapter_model.safetensors')
                    _fresh = (os.path.isdir(_cpu) and os.path.exists(_w)
                              and str(os.path.getmtime(_w)))
                    _done = ''
                    try:
                        _done = open(_mark).read().strip()
                    except Exception:
                        pass
                    if _fresh and _fresh != _done:
                        run([PY, os.path.join(BASE, 'eval_gate.py'),
                             '--adapter', _cpu])
                        try:
                            _g = json.load(
                                open(os.path.join(FORGE, 'gate.json')))
                            _f2 = json.load(
                                open(os.path.join(FORGE, 'full.json')))
                            best = keep_best(_f2.get('eval_loss'), _cpu,
                                             best)
                            log['rounds'].append(
                                _timed({'n': n, 'trained': True,
                                        'device': 'cpu',
                                        'adapter': _cpu,
                                        'eval_loss': _f2.get('eval_loss'),
                                        'verdict': _g.get('verdict')}))
                            open(_mark, 'w').write(str(_fresh))
                        except Exception:
                            pass
                except Exception:
                    pass
                log['rounds'].append(_timed({'n': n, 'trained': True,
                                              'device': 'cuda',
                                              'adapter': out,
                                              'eval_loss': ev,
                                              'verdict': v}))
                verdict = v
            # prune old round adapters (best + latest + cpu bank survive)
            try:
                _keep = {out, os.path.join(FORGE, 'adapter-cpu')}
                try:
                    if isinstance(best, dict) and best.get('adapter'):
                        _keep.add(best['adapter'])
                except Exception:
                    pass
                for _d in os.listdir(FORGE):
                    if _d.startswith('adapter-r'):
                        _p = os.path.join(FORGE, _d)
                        if _p not in _keep and os.path.isdir(_p):
                            shutil.rmtree(_p, ignore_errors=True)
            except Exception:
                pass
            json.dump({'verdict': verdict, 'best': best,
                       'rounds': log['rounds'][-20:]},
                      open(os.path.join(FORGE, 'loop.json'), 'w'), indent=1)
            if verdict == 'SHIP':
                # U-1: SHIP alone doesn't promote. Held-out retention
                # lift (>=+2pp) must agree -- falling loss with flat
                # retention promotes nothing. Logged loudly either way.
                _elig, _lift = False, 0.0
                try:
                    import json as _jsP
                    _pp = os.path.join(FORGE, 'promotion.json')
                    try:
                        from analytics_engine import promotion_eligible \
                            as _pe
                        _pd = _pe() or {}
                    except Exception:  # noqa: BLE001
                        _pd = _jsP.loads(open(_pp, encoding='utf-8').read()) \
                            if os.path.exists(_pp) else {}
                    _elig = bool((_pd or {}).get("eligible", False))
                    _lift = float((_pd or {}).get("lift_pp", 0.0) or 0.0)
                except Exception:  # noqa: BLE001
                    pass
                if not _elig:
                    print(f"promotion HELD: gate SHIP but retention lift "
                          f"{_lift:+.1f}pp < +2. Loss is telemetry.",
                          flush=True)
                    try:
                        from failreceipt import emit as _emitH
                        _emitH("student", "promotion held: no lift",
                               f"lift {_lift:+.1f}pp", -1.0, "")
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    try:
                        cur = os.path.join(FORGE, 'adapter')
                        if os.path.isdir(cur):
                            shutil.rmtree(cur, ignore_errors=True)
                        shutil.copytree(out, cur)
                        _note = ("" if student_wired() else
                                 " -- no generator loads it yet")
                        print(f"promoted {out} -> adapter "
                              f"(lift {_lift:+.1f}pp){_note}", flush=True)
                    except Exception as _e:  # noqa: BLE001
                        print(f"promote skipped honestly: {_e}", flush=True)
                if not continuous:
                    break
                verdict = 'HOLD'
            if not continuous and n - n0 >= rounds:
                break
            print('cooling down 15 min (wakes early on upload)', flush=True)
            for _ in range(3):
                time.sleep(300)
                heartbeat()
                if lock_held() or training_due():
                    break
        print(f"\nLOOP DONE: {verdict}", flush=True)
        return verdict
    finally:
        try:
            if os.path.exists(LOOP_GUARD):
                os.remove(LOOP_GUARD)
        except Exception:
            pass


if __name__ == '__main__':
    _ap = argparse.ArgumentParser(description='Self-training loop')
    _ap.add_argument('--rounds', type=int, default=3)
    _ap.add_argument('--continuous', action='store_true',
                     help='run forever: idle-gated sessions compounding '
                          'into months of training')
    _a = _ap.parse_args()
    main(rounds=max(1, _a.rounds), continuous=_a.continuous)
