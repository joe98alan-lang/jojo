"""JOJO 3AM drill (N-3 hunt + N-5 drill + N-6 age check, monthly).
Dry-run only: lock, gate on latest final, pulse freshness, dataset
verify (parse + counts + pinned eval intact), skin tokens present in
portal CSS, evidence-file ages (theater-docs rot check). Prints a
report, writes nothing but the report echo. Never ships, never trains.
Run: python drill.py
"""
import json as _j
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

rep = {"at": "", "checks": {}, "ok": True}


def _ok(name, good, detail=""):
    rep["checks"][name] = {"ok": bool(good), "detail": str(detail)[:120]}
    if not good:
        rep["ok"] = False


try:
    import datetime as _dt
    rep["at"] = _dt.datetime.now().isoformat(timespec="minutes")
except Exception:  # noqa: BLE001
    pass

try:
    from proc import locked as _lk
    _held, _holder = _lk()
    _ok("lock_free", not _held, str(_holder or "free"))
except Exception as e:  # noqa: BLE001
    _ok("lock_free", False, e)

try:
    import glob as _gb
    _finals = sorted(_gb.glob(os.path.join(BASE, "output", "*_final.mp4")),
                     key=os.path.getmtime)
    if _finals:
        from quality_gate import evaluate as _ge
        _stem = os.path.splitext(_finals[-1])[0]
        _cdf = _stem.replace("_final", "") + "_cuts.json"
        try:
            _cd = _j.loads(open(_cdf, encoding="utf-8").read())
        except Exception:  # noqa: BLE001
            _cd = {}
        _seen = {}
        for _c in _cd.get("cuts", []):
            try:
                _li = int(_c.get("line", -1))
                if _li >= 0 and _c.get("text") and _li not in _seen:
                    _seen[_li] = _c.get("text")
            except Exception:  # noqa: BLE001
                continue
        _g = _ge([{"text": t} for t in _seen.values()],
                 _cd.get("cuts", []),
                 [float(x.get("dur", 0)) for x in _cd.get("lines", [])],
                 _finals[-1], topic=os.path.basename(_finals[-1])[:60])
        _ok("gate_dry_run", True,
            f"{os.path.basename(_finals[-1])[:40]} -> {_g['verdict']}")
    else:
        _ok("gate_dry_run", False, "no finals on disk")
except Exception as e:  # noqa: BLE001
    _ok("gate_dry_run", False, e)

try:
    _p = os.path.join(BASE, "output", ".views_pulse.json")
    _pd = _j.loads(open(_p, encoding="utf-8").read())
    import time as _t
    _age = (_t.time() - os.path.getmtime(_p)) / 3600
    _ok("pulse_fresh", _age < 26, f"{_age:.1f}h old")
except Exception as e:  # noqa: BLE001
    _ok("pulse_fresh", False, e)

try:
    _rp = _j.loads(open(os.path.join(
        BASE, "output", ".forge", "report.json"),
        encoding="utf-8").read())
    _tr = os.path.join(BASE, "output", ".forge", "train.jsonl")
    _n = sum(1 for _l in open(_tr, encoding="utf-8") if _l.strip())
    _ok("dataset", _n == _rp.get("train", -1),
        f"{_n} rows, sha {str(_rp.get('dataset_sha', '?'))[:8]}")
    _fl = _rp.get("skew_flag")
    _ok("dataset_skew", not _fl, str(_fl or "flat")[:100])
except Exception as e:  # noqa: BLE001
    _ok("dataset", False, e)

try:
    _src = open(os.path.join(BASE, "launcher.py"),
                encoding="utf-8").read()
    _skin = _j.loads(open(os.path.join(
        BASE, "assets", "skin", "palette.json"),
        encoding="utf-8").read())
    _allowed = {str(v).upper() for v in
                _skin.get("tokens", {}).values()}
    import re as _reS
    _used = {m.group(0).upper() for m in
             _reS.finditer(r"#[0-9A-Fa-f]{6}", _src)}
    _new = sorted(_used - _allowed)
    _ok("skin_present", not _new,
        f"outside locked 8: {_new[:4]}" if _new else "locked 8 hold")
except Exception as e:  # noqa: BLE001
    _ok("skin_present", False, e)

try:
    import time as _t2
    _stale = []
    for _fn in ("outcomes.jsonl", "diet_top10.json", "gate.json",
                "q1_static.json", "scout_diet.json"):
        _p = os.path.join(BASE, "output", ".forge", _fn)
        if _fn == "diet_top10.json":
            pass
        try:
            _age = (_t2.time() - os.path.getmtime(_p)) / 86400
            if _age > 30:
                _stale.append(f"{_fn}:{_age:.0f}d")
        except Exception:  # noqa: BLE001
            continue
    _ok("evidence_fresh", not _stale, str(_stale[:4] or "all <30d"))
except Exception as e:  # noqa: BLE001
    _ok("evidence_fresh", False, e)

try:
    # U-1 forge disk SLO: 0.17GB today vs 2GB bar. Adapters are GBs;
    # the prune rule (best+latest+cpu) holds the line. Receipt on breach.
    _ftot = 0
    for _rt, _ds, _fs in os.walk(os.path.join(BASE, "output", ".forge")):
        for _fn in _fs:
            try:
                _ftot += os.path.getsize(os.path.join(_rt, _fn))
            except Exception:  # noqa: BLE001
                continue
    _fgb = round(_ftot / 1e9, 2)
    _ok("forge_slo", _fgb < 2.0, f"{_fgb}GB / 2GB")
except Exception as e:  # noqa: BLE001
    _ok("forge_slo", False, e)

try:
    import glob as _gbL
    _logs = sorted(_gbL.glob(os.path.join(BASE, "output", ".server_*.log")),
                   key=os.path.getmtime)
    if _logs:
        _tail = open(_logs[-1], encoding="utf-8",
                     errors="replace").read().splitlines()[-5:]
        _ok("server_tail", bool(_tail),
            "; ".join(_tail)[-160:] if _tail else "empty")
    else:
        _ok("server_tail", False, "no server log on disk")
except Exception as e:  # noqa: BLE001
    _ok("server_tail", False, e)

try:
    _rb = _j.loads(open(os.path.join(
        BASE, "output", ".forge", "runbook.json"),
        encoding="utf-8").read())
    _nsteps = len((_rb or {}).get("steps", []))
    # Step count is law: 8 as of sequencing rule. Rot returns silently;
    # the drill shouts.
    _ok("runbook_steps", _nsteps >= 8, f"{_nsteps} steps")
except Exception as e:  # noqa: BLE001
    _ok("runbook_steps", False, e)

try:
    # Rules registry law: every live rule carries office + reversal +
    # metric (a rule without an undo is advice, not an order).
    # Missing file = no rules yet = green (law starts empty).
    import json as _jR
    _rp = os.path.join(BASE, "output", ".forge", "rules.json")
    if not os.path.exists(_rp):
        _ok("rules_valid", True, "no rules filed yet")
    else:
        _rd = _jR.loads(open(_rp, encoding="utf-8").read()) or {}
        _rr = _rd.get("rules", []) if isinstance(_rd, dict) else []
        _bad = [str(_r.get("id", "?")) for _r in _rr
                if str(_r.get("status", "")) == "live"
                and (not str(_r.get("reversal", "")).strip()
                     or not str(_r.get("metric", "")).strip()
                     or str(_r.get("office", "")) not in (
                         "scout", "clips", "script", "voice", "render",
                         "qa", "upload", "fixer"))]
        _live = sum(1 for _r in _rr
                    if str(_r.get("status", "")) == "live")
        _ok("rules_valid", not _bad,
            f"{_live} live, {_bad[:3] or 'all carry undo+metric'}")
except Exception as e:  # noqa: BLE001
    _ok("rules_valid", False, e)

try:
    # J-1/J-2: memory fit + ghosts dated. Load-time SLO 2s; zero
    # timeless uploads; zero waste in live ban set.
    import time as _tJ
    _t0 = _tJ.time()
    _uh = _j.loads(open(os.path.join(
        BASE, "output", ".uploads.json"),
        encoding="utf-8").read()) or []
    _timeless = sum(1 for _e in _uh if not _e.get("time"))
    _ok("ghosts_dated", _timeless == 0, f"{_timeless} timeless")
    from image_engine import VideoSourcingSystem as _VSJ
    _hist = _VSJ()._load_history()
    _loadms = round((_tJ.time() - _t0) * 1000)
    _waste_ban = 0
    try:
        for _k, _v in _hist.items():
            if isinstance(_v, dict) and _v.get("shipped") and any(
                    _m in str(_v.get("topic", "")).lower()
                    for _m in ("zxq", "qwq", "blorpt")):
                _waste_ban += 1
    except Exception:  # noqa: BLE001
        pass
    _ok("memory_fit", _loadms < 2000 and _waste_ban == 0,
        f"{len(_hist)} rows/{_loadms}ms, waste-ban {_waste_ban}")
except Exception as e:  # noqa: BLE001
    _ok("memory_fit", False, e)

try:
    # Loop-death watchdog: the student gets a pulse check like
    # everything else. Dead-silent gaps end here.
    import sys as _sysW
    _sysW.path.insert(0, BASE)
    from train_loop import loop_watch as _lwD
    _w = _lwD() or {}
    _ok("loop_watch", bool(_w.get("alive")),
        f"last round {_w.get('age_h', '?')}h ago ({_w.get('reason', '?')})")
except Exception as e:  # noqa: BLE001
    _ok("loop_watch", False, e)

try:
    # HONESTY-1 lift-or-nothing: every outcome pair the greens claim
    # must exist as a join row. Button, hex and exit counts are
    # footnotes; these files are the proof. Stale over 36h fails.
    import time as _tJ
    _joins = ["outcomes.jsonl", "voice_retention.json", "map_join.json",
              "bleed.json", "head_to_head.md", "unit_economics.json",
              "reply_ideas.jsonl", "promotion.json", "punctuality.json"]
    _missing, _stale = [], []
    for _jf in _joins:
        _p = os.path.join(BASE, "output", ".forge", _jf)
        try:
            _age = (_tJ.time() - os.path.getmtime(_p)) / 3600
            if _age > 36:
                _stale.append(f"{_jf}:{_age:.0f}h")
        except Exception:  # noqa: BLE001
            _missing.append(_jf)
    _ok("joins_fresh", not _missing and not _stale,
        f"missing={_missing[:4]} stale={_stale[:4]}"
        if (_missing or _stale) else f"{len(_joins)} joins present")
except Exception as e:  # noqa: BLE001
    _ok("joins_fresh", False, e)

try:
    # ATTIC registry + REAR map: unknown dotfiles fail; map older
    # than 30d fails. Zoo mapped, factory learnable, or the drill
    # says so.
    import glob as _gbA
    _dots = [os.path.basename(f) for f in
             _gbA.glob(os.path.join(BASE, "output", ".*")) +
             _gbA.glob(os.path.join(BASE, "output", ".forge", "*"))
             if os.path.isfile(f)]
    _reg = ""
    try:
        _reg = open(os.path.join(BASE, "output", "STATE.md"),
                    encoding="utf-8").read()
    except Exception:  # noqa: BLE001
        pass
    _unk = []
    # Versioned families: dated logs, hook-lab versions, eval-gate rounds.
    # Each is a known class (purpose in STATE.md attic-families row), so
    # new instances don't need individual registration — but the family
    # list itself is closed: anything outside it still fails. Deliberately
    # NOT matched: .ai_fail_* forensics (must be archived, never accumulate).
    import re as _reA
    _families = [
        (r"^\.\w+_\d{4}-\d{2}-\d{2}\.(log|json|md)$", "dated logs/state"),
        (r"^hooks_v\d+\.(md|sidecar\.json)$", "hook-lab versions"),
        (r"^hooks_v\d+$", "hook-lab version dirs"),
        (r"^gate-r\d+\.json$", "eval-gate round records"),
        (r"^\.storm-\d{8}$", "archived storm dirs"),
        (r"^storm-\d{8}$", "archived storm dirs"),
    ]
    for _d in _dots:
        if _d in (_reg or "") or _d.endswith(".lock"):
            continue
        if any(_reA.match(_pat, _d) for _pat, _ in _families):
            continue
        _unk.append(_d)
    _ok("attic_registry", not _unk and bool(_reg),
        f"{len(_dots)} files, unknown: {_unk[:5]}" if _unk
        else f"{len(_dots)} files mapped")
    import time as _tM
    _mp = os.path.join(BASE, "README_MAP.md")
    try:
        _mage = (_tM.time() - os.path.getmtime(_mp)) / 86400
    except Exception:  # noqa: BLE001
        _mage = 9999
    try:
        _npy = len(_gbA.glob(os.path.join(BASE, "*.py")))
        _mapok = (_mage < 30 and str(_npy) in open(
            _mp, encoding="utf-8").read())
    except Exception:  # noqa: BLE001
        _mapok = False
    _ok("rear_map", bool(_mapok), f"map {_mage:.0f}d old, {_npy} scripts")
except Exception as e:  # noqa: BLE001
    _ok("attic_registry", False, e)
    _ok("rear_map", False, e)

print(_j.dumps(rep, indent=1))
try:
    with open(os.path.join(BASE, "output", ".forge", "drill_report.json"),
              "w", encoding="utf-8") as _f:
        _f.write(_j.dumps(rep, indent=1))
except Exception:  # noqa: BLE001
    pass
