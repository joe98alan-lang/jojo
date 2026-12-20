"""Error Budget / SLI-SLO — Google SRE style.

SLI: render_success_rate = successful_renders / total_renders
SLO: 99.9% (configurable)
Error Budget: 1 - SLO = 0.1% per period (weekly default)
When budget exhausted → feature freeze until next period.
"""
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent


def _state_root() -> Path:
    """JOJO_STATE_DIR-aware: tests and portable copies point the whole
    budget at a scratch folder instead of the real one. Resolved per read,
    never pinned to a module constant (that mistake made the suite write
    into live state once already)."""
    _env = (os.getenv("JOJO_STATE_DIR", "") or "").strip()
    if _env:
        return Path(_env) / ".forge"
    return BASE_DIR / "output" / ".forge"


def _budget_file() -> Path:
    return _state_root() / "error_budget.json"


def _ledger_file() -> Path:
    return _state_root() / "sli_ledger.jsonl"


def _freeze_file() -> Path:
    return _state_root() / "feature_freeze.json"

# Configurable (env-overridable)
_SLO_TARGET = float(os.getenv("JOJO_SLO", "0.999"))      # 99.9%
_PERIOD_DAYS = int(os.getenv("JOJO_SLO_PERIOD", "7"))    # weekly

# A 99.9% SLO measured against a handful of renders a week is a hair
# trigger: ONE failure in any sample drops SLI below the target, so the
# ratio arithmetic declared the budget 100% spent on the first bad video.
# Nothing dared obey a flag that lit that easily, which is exactly why the
# freeze was never consulted and stayed decorative. On small samples the
# honest signal is a count: N failed renders in the period.
_FREEZE_FAILS = max(1, int(os.getenv("JOJO_EB_FREEZE_FAILS", "3")))

# A run the internet killed is not a machine that broke. The budget counts
# renders the machine lost, and a bulk door that closes because the line was
# down punishes the machine for the weather -- and stays closed for a week
# after the weather leaves. These are the spellings of "no answer came back
# at all": name resolution and transport failures, where the request never
# reached a server.
# Deliberately NOT here: vendor replies (429/503 = a sick brain, still a
# real loss), "failed to connect" on its own (measured 2026-11-06: the two
# voiceover strikes that read that way also read "Invalid voice
# 'kokoro-heart'" -- a defect of ours wearing a network costume), and any
# timeout (a stage that hangs is a stage we want counted).
ENV_MARKS = (
    "getaddrinfo", "name resolution", "name or service not known",
    "nodename nor servname", "nameresolutionerror",
    "network is unreachable", "no route to host",
    "connectionreseterror", "connection aborted",
    "10054", "10053",
)


def is_environment(error_text) -> bool:
    """True when the error says the machine never got an answer because the
    connection itself failed. Never raises: an unreadable error is a failure
    we count, not one we excuse."""
    try:
        _m = str(error_text or "").lower()
        return any(k in _m for k in ENV_MARKS)
    except Exception:  # noqa: BLE001
        return False


#: A gate read the finished work and said "this is not good enough to publish".
#: The machine answered the question; it declined the answer. Those verdicts
#: belong on the pile of scripts to rework (`--retry-parked`), not in a budget
#: that measures breakdowns. Measured 2026-12-16: six `quality-gate FAIL` parks
#: -- the gate WORKING, on a Tuesday -- spent the whole 3-failure allowance and
#: froze batch/series/supervise for the rest of the period, six days, while the
#: ship lane stayed open and nothing was actually broken.
#: Deliberately NOT here: "could not run" (a gate that crashed is our defect),
#: `frozen-footage` and reading-time QA (the picture really was broken), the
#: `brain_off`/`encoding`/`abort` script doors (a voice that never came or a
#: title we mangled), stage deaths, tracebacks, bookkeeping holes. A refusal is
#: only a refusal when a check completed and named what it disliked.
REFUSAL_MARKS = (
    "quality-gate fail:",
    "hard gates fail:",
    "pre-render park (script teeth)",
    "pre-render park (title shape",
    "pre-render park (script door:",
)

#: Script doors that are breakdowns wearing a park's clothes. Checked first, so
#: a verdict that quotes one of these in its detail stays counted.
REFUSAL_NOT = ("could not run", "door: brain_off", "door: encoding",
               "door: abort")


def is_refusal(error_text) -> bool:
    """True when the failure is a completed gate VERDICT on the work, not a
    breakdown. Never raises: an unreadable error is a failure we count."""
    try:
        _m = str(error_text or "").lower()
        if any(k in _m for k in REFUSAL_NOT):
            return False
        return any(k in _m for k in REFUSAL_MARKS)
    except Exception:  # noqa: BLE001
        return False


#: How many times ONE defect may re-break in a period before the repeats start
#: spending again. Measured 2026-12-15/16: the same topic was re-run four times
#: in three hours and every retry wrote its own failure row, so two broken
#: things read as four and closed the bulk door. The allowance counts DEFECTS;
#: a fifth hit on the same wall means the wall is not being fixed, so it pays.
_REPEAT_FREE = 3
#: Rows kept per fingerprint, so a long period cannot grow the file forever.
_REASON_KEYS = 40


def _safe_int(v) -> int:
    """A count from a file we may not fully trust: damage reads as zero, never
    as an exception out of the function that decides freezes."""
    try:
        return int(v or 0)
    except Exception:  # noqa: BLE001
        return 0


def _reason_key(err: str) -> str:
    """A failure's fingerprint: the text with quoted script lines and numbers
    folded away, so "Line 7 ... 0.546s" and "Line 9 ... 1.20s" are the same
    defect. Never raises."""
    try:
        import re as _rE
        _k = str(err or "").lower()
        _k = _rE.sub(r"'[^']{0,160}'", "'", _k)
        _k = _rE.sub(r"\d+(?:\.\d+)?", "N", _k)
        _k = " ".join(_k.split())
        return _k[:160]
    except Exception:  # noqa: BLE001
        return str(err or "")[:160]


def _now() -> float:
    return time.time()

def _period_start(ts: float) -> float:
    """Start of current period (aligned to epoch weeks)."""
    _d = _PERIOD_DAYS * 86400
    return (int(ts / _d) * _d)

def _fresh(period_start: float) -> dict:
    return {
        "period_start": period_start,
        "period_end": period_start + _PERIOD_DAYS * 86400,
        "slo_target": _SLO_TARGET,
        "budget_total": float(_FREEZE_FAILS),  # failures allowed
        "budget_spent": 0.0,
        "requests_total": 0,
        "requests_failed": 0,
        "requests_env": 0,
        "requests_refused": 0,
        "requests_repeat": 0,
        "spent_reasons": {},
        "freeze": False,
        "freeze_reason": "",
    }

def _load_budget() -> dict:
    if _budget_file().exists():
        b = None
        _unreadable = False
        try:
            b = json.loads(_budget_file().read_text(encoding="utf-8"))
            import math
            if (not isinstance(b, dict) or b.get("v", 0) not in (0, 1)
                    or type(b.get("freeze")) is not bool
                    or any(type(b.get(k)) not in (int, float)
                           or not math.isfinite(b[k])
                           for k in ("period_start", "period_end", "slo_target",
                                     "budget_total", "budget_spent"))
                    or any(type(b.get(k)) is not int or b[k] < 0
                           for k in ("requests_total", "requests_failed"))
                    # Additive key: a file written before refusals were counted
                    # stays legal (its absence is not damage), a present one
                    # must still be a real count.
                    or ("requests_refused" in b
                        and (type(b["requests_refused"]) is not int
                             or b["requests_refused"] < 0))
                    or ("requests_repeat" in b
                        and (type(b["requests_repeat"]) is not int
                             or b["requests_repeat"] < 0))
                    or ("spent_reasons" in b
                        and not isinstance(b["spent_reasons"], dict))
                    or b["requests_failed"] > b["requests_total"]):
                raise ValueError("unsupported or damaged budget record")
        except Exception:
            _unreadable = True
            b = None
        if isinstance(b, dict) and "period_end" in b:
            # Rollover happens on READ, not only on record. A freeze from an
            # expired period must not block forever because the machine sat
            # idle past period_end and no render ever came to reset it.
            if _now() >= float(b["period_end"]):
                return _fresh(_period_start(_now()))
            return b
        # B56, and this was the quietest hole in the file. Half-written JSON
        # -- which is what a power cut during the old non-atomic write_text
        # leaves behind -- fell through to a FRESH budget. The one file that
        # remembers failures, refusals and a freeze answered "no history,
        # nothing spent, nothing frozen", and the week started again with the
        # machine's memory of why it stopped deleted.
        # An unreadable budget is now the STOP side: it keeps the freeze it
        # was holding rather than granting the amnesia. The escape hatch is
        # not a hidden default, it is the door that already exists --
        # `unfreeze` -- and it is named in the message.
        if _unreadable:
            try:
                from safe_state import guard_unknown as _guB
                _guB("budget.read", "stop",
                     f"{_budget_file().name} unreadable")
            except Exception:  # noqa: BLE001
                pass
            _f = _fresh(_period_start(_now()))
            _f["freeze"] = True
            _f["freeze_reason"] = (
                "error_budget.json is unreadable (half-written file?). The "
                "budget keeps its freeze instead of forgetting the week. "
                "Confirm the failures are gone, then clear it with the door "
                "that already exists: error_budget.unfreeze(). Deleting "
                f"{_budget_file()} also works, and forgets the week.")
            _f["budget_spent"] = float(_FREEZE_FAILS)
            return _f
    # Fresh budget
    return _fresh(_period_start(_now()))


def _save_budget(b: dict) -> None:
    # B56: through safe_state, so this file is written the way every ledger
    # in the product is -- temp, fsync, atomic rename, cross-process lock.
    # `write_text` here meant the one file that decides freezes could be
    # caught mid-word by a power cut, and _load_budget's answer to that was
    # amnesia (see above). The version field is additive and is what a future
    # migration reads instead of guessing from a buyer's folder.
    _bf = _budget_file()
    _bf.parent.mkdir(parents=True, exist_ok=True)
    _out = dict(b or {})
    _out.setdefault("v", 1)
    try:
        from safe_state import write_json as _wjB
        if not _wjB(str(_bf), _out):
            raise OSError("safe_state.write_json refused")
    except Exception as _eB:  # noqa: BLE001
        # A budget that cannot be saved is a budget that will be re-read as
        # empty tomorrow. Say so where a human will see it, and file the
        # blind spot rather than passing on it.
        try:
            from safe_state import guard_unknown as _guB2
            _guB2("budget.write", "note", f"{type(_eB).__name__}: {_eB}")
        except Exception:  # noqa: BLE001
            pass
        print(f"   [error budget] budget NOT saved ({_eB}) -- tomorrow's "
              "runs will not know what today spent.")


def _append_ledger(entry: dict) -> None:
    _lf = _ledger_file()
    _lf.parent.mkdir(parents=True, exist_ok=True)
    entry["time"] = datetime.now().isoformat(timespec="seconds")
    try:
        from safe_state import append_jsonl as _apB
        if _apB(str(_lf), dict(entry), bound=20000):
            return
    except Exception:  # noqa: BLE001
        pass
    # The locked append refused (permissions, a full disk): fall back to the
    # plain append rather than lose the row, and say which path was taken.
    with _lf.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

def record_render(success: bool, metadata: Optional[dict] = None) -> dict:
    """Record a render attempt (success/failure). Returns budget status."""
    b = _load_budget()
    # Period rollover lives in _load_budget (it must happen on READ, so an
    # expired freeze cannot outlive the machine's idle time). A reset period
    # also clears a stale sidecar left behind by the old freeze.
    if not b["requests_total"] and not b["freeze"]:
        try:
            if _freeze_file().exists():
                _freeze_file().unlink()
        except Exception:
            pass
    b["requests_total"] += 1
    _err_txt = (metadata or {}).get("error")
    _env = bool(not success) and is_environment(_err_txt)
    _ref = bool(not success) and not _env and is_refusal(_err_txt)
    _key = "" if (success or _env or _ref) else _reason_key(_err_txt)
    _seen = b.get("spent_reasons")
    if not isinstance(_seen, dict):
        _seen = {}
    _seen = {str(k): _safe_int(v) for k, v in _seen.items()}
    _rep = bool(_key) and _key in _seen and _safe_int(_seen.get(_key, 0)) < _REPEAT_FREE
    if _env:
        # A connection failure leaves paper (the ledger row below says so)
        # but does not spend the machine's budget: the bulk door is a
        # judgement about our defects, and the internet is not one.
        b["requests_env"] = int(b.get("requests_env", 0)) + 1
        print(f"  Error budget: connection failure, not a machine failure -- "
              f"counted as environment (#{b['requests_env']} this period), "
              f"budget untouched.")
    elif _ref:
        # The gate finished reading and refused the work. That is the pile of
        # scripts to rework, not a breakdown: it leaves paper, it never spends
        # the allowance that grounds the bulk lanes.
        b["requests_refused"] = int(b.get("requests_refused", 0)) + 1
        print(f"  Error budget: gate verdict refused the work, not a machine "
              f"failure -- counted as refusal (#{b['requests_refused']} this "
              f"period), budget untouched.")
        _rep = False
    elif _rep:
        _seen[_key] = int(_seen.get(_key, 0) or 0) + 1
        b["spent_reasons"] = _seen
        b["requests_repeat"] = int(b.get("requests_repeat", 0)) + 1
        print(f"  Error budget: a defect already banked this period broke again "
              f"-- counted as repeat (#{b['requests_repeat']} this period, "
              f"{_seen[_key] - 1} before this one), budget spent once.")
    elif not success:
        b["requests_failed"] += 1
        _rep = False
        if _key:
            _seen[_key] = int(_seen.get(_key, 0) or 0) + 1
            while len(_seen) > _REASON_KEYS:
                _seen.pop(next(iter(_seen)), None)
            b["spent_reasons"] = _seen
    # Recalculate spent budget: failures consumed against the period's
    # failure allowance (see _FREEZE_FAILS), not against a 0.1% ratio that
    # one bad render in ten years would have exhausted.
    _apply_freeze(b)
    _save_budget(b)
    _append_ledger({
        "success": success,
        "environment": _env,
        "refusal": _ref,
        "repeat": _rep,
        "metadata": metadata or {},
        "budget_spent_pct": round(b["budget_spent"] * 100, 2),
        "sli": round(1.0 - (b["requests_failed"] / max(1, b["requests_total"])), 4),
        "requests_total": b["requests_total"],
        "requests_failed": b["requests_failed"],
        "freeze": b["freeze"],
    })
    return budget_status()

def _apply_freeze(b: dict) -> float:
    """Spend and freeze arithmetic from the counters, in ONE place. Both the
    live record and a recount go through here, so a recount cannot invent a
    rule the running machine does not use. Returns the period's SLI."""
    b["budget_spent"] = min(1.0, b["requests_failed"] / float(_FREEZE_FAILS))
    if b["requests_total"] > 0:
        current_sli = 1.0 - (b["requests_failed"] / b["requests_total"])
    else:
        current_sli = 1.0
    # Check freeze
    if b["requests_failed"] >= _FREEZE_FAILS and not b["freeze"]:
        b["freeze"] = True
        b["freeze_reason"] = (
            f"{b['requests_failed']} broken renders this period "
            f"(allowance {_FREEZE_FAILS}; SLI={current_sli:.4f}; gate "
            f"verdicts, outages and repeats of a banked defect are not "
            f"counted here)")
        _freeze_file().write_text(json.dumps({
            "frozen_at": datetime.now().isoformat(timespec="seconds"),
            "reason": b["freeze_reason"],
            "period_end": b["period_end"],
        }, indent=1), encoding="utf-8")
    elif b["requests_failed"] < _FREEZE_FAILS:
        # Budget recovered (new period, a recount that finds fewer defects, or a
        # file this process was handed by an older rule). The sidecar is removed
        # even when this budget object was never frozen: Measured 2026-12-16 the
        # recount lifted the freeze in error_budget.json and left
        # feature_freeze.json on disk saying "9 failed renders", because the
        # branch below only fired for a freeze it could see in memory. Two files
        # that disagree about whether the machine is grounded is one lie, no
        # matter which one a reader happens to open.
        b["freeze"] = False
        b["freeze_reason"] = ""
        try:
            if _freeze_file().exists():
                _freeze_file().unlink()
        except Exception:  # noqa: BLE001
            pass
    return current_sli


def recount_from_ledger() -> dict:
    """Re-derive this period's counters from the ledger rows the period holds.

    A classifier that changes mid-period (verdicts stopped spending, repeats of
    one defect stopped double-charging) leaves a budget whose numbers describe
    the OLD rules, and the bulk lanes stay grounded on arithmetic nobody would
    write today. This reads the paper again instead of trusting the tally: it
    cannot invent a row the ledger does not have, and it changes a freeze only
    when the recomputed defect count says the freeze was never earned.
    Returns budget_status()."""
    b = _load_budget()
    _start = datetime.fromtimestamp(float(b.get("period_start") or 0)).isoformat(
        timespec="seconds")
    _fresh_b = _fresh(float(b.get("period_start") or _period_start(_now())))
    _fresh_b["slo_target"] = b.get("slo_target", _fresh_b["slo_target"])
    _seen: dict = {}
    try:
        _lines = _ledger_file().read_text(encoding="utf-8").splitlines()
    except Exception:  # noqa: BLE001
        _lines = None
    _rows, _damaged = [], False
    for _ln in (_lines or []):
        if not _ln.strip():
            continue
        try:
            _r = json.loads(_ln)
        except Exception:  # noqa: BLE001
            # A line the machine cannot read is a row it cannot account for.
            # Recounting over a hole would turn "we lost the paper" into "the
            # week is clean", which is the one answer this function must never
            # give: the freeze stays, with the reason named.
            _damaged = True
            continue
        if not isinstance(_r, dict) or "success" not in _r:
            continue
        _rows.append(_r)
    if _lines is None or _damaged or (not _rows and _safe_int(
            b.get("requests_total")) > 0):
        if b.get("freeze"):
            b["freeze_reason"] = (str(b.get("freeze_reason") or "") +
                                  " | ledger damaged: not recounted")
            _save_budget(b)
        print("  Error budget recount: REFUSED -- the ledger has unreadable or "
              "missing rows, so the freeze stands. Repair the paper first.")
        return budget_status()
    for _r in _rows:
        if str(_r.get("time") or "") < _start:
            continue
        _fresh_b["requests_total"] += 1
        if _r.get("success"):
            continue
        _e = str((_r.get("metadata") or {}).get("error") or "")
        if is_environment(_e):
            _fresh_b["requests_env"] += 1
            continue
        if is_refusal(_e):
            _fresh_b["requests_refused"] += 1
            continue
        _k = _reason_key(_e)
        if _k and _k in _seen and _safe_int(_seen[_k]) < _REPEAT_FREE:
            _seen[_k] += 1
            _fresh_b["requests_repeat"] += 1
            continue
        _fresh_b["requests_failed"] += 1
        if _k:
            _seen[_k] = _safe_int(_seen.get(_k, 0)) + 1
            while len(_seen) > _REASON_KEYS:
                _seen.pop(next(iter(_seen)), None)
    _fresh_b["spent_reasons"] = _seen
    _was = bool(b.get("freeze"))
    _apply_freeze(_fresh_b)
    _fresh_b["recount_at"] = datetime.now().isoformat(timespec="seconds")
    _save_budget(_fresh_b)
    print(f"  Error budget recount: {_fresh_b['requests_total']} rows since "
          f"{_start} -> {_fresh_b['requests_failed']} defects "
          f"({_fresh_b['requests_refused']} gate verdicts, "
          f"{_fresh_b['requests_repeat']} repeats, "
          f"{_fresh_b['requests_env']} outages) | freeze "
          f"{'lifted' if _was and not _fresh_b['freeze'] else 'kept'}")
    return budget_status()


def budget_status() -> dict:
    """Current error budget status."""
    b = _load_budget()
    if b["requests_total"] > 0:
        sli = 1.0 - (b["requests_failed"] / b["requests_total"])
    else:
        sli = 1.0
    # Derived from the counts, never from the stored ratio: a file written by
    # the old arithmetic reported "Budget Used: 55455%" from a status read
    # long after the freeze logic changed.
    spent = min(1.0, b.get("requests_failed", 0) / float(_FREEZE_FAILS))
    return {
        "slo_target": b["slo_target"],
        "current_sli": round(sli, 4),
        "budget_spent_pct": round(spent * 100, 2),
        "budget_remaining_pct": round(max(0.0, 1.0 - spent) * 100, 2),
        "freeze_fails_allowed": _FREEZE_FAILS,
        "requests_total": b["requests_total"],
        "requests_failed": b["requests_failed"],
        "requests_env": int(b.get("requests_env", 0)),
        "requests_refused": int(b.get("requests_refused", 0)),
        "requests_repeat": _safe_int(b.get("requests_repeat", 0)),
        "freeze": b["freeze"],
        "freeze_reason": b["freeze_reason"],
        "period_end": datetime.fromtimestamp(b["period_end"]).isoformat(),
    }

def is_frozen() -> bool:
    """True if feature freeze is active."""
    b = _load_budget()
    return b.get("freeze", False)

def freeze_reason() -> str:
    b = _load_budget()
    return b.get("freeze_reason", "")

def feature_freeze_check(feature: str) -> bool:
    """Check if a feature is allowed to run. Returns False if frozen."""
    if is_frozen():
        print(f"FEATURE FREEZE: {feature} blocked — {freeze_reason()}")
        return False
    return True

def force_freeze(reason: str) -> None:
    """Manual freeze by human."""
    b = _load_budget()
    b["freeze"] = True
    b["freeze_reason"] = f"Manual: {reason}"
    _save_budget(b)
    _freeze_file().write_text(json.dumps({
        "frozen_at": datetime.now().isoformat(timespec="seconds"),
        "reason": b["freeze_reason"],
        "manual": True,
    }, indent=1), encoding="utf-8")

def unfreeze() -> None:
    """Manual unfreeze by human (new period or explicit)."""
    b = _load_budget()
    b["freeze"] = False
    b["freeze_reason"] = ""
    _save_budget(b)
    try:
        _freeze_file().unlink()
    except Exception:
        pass

def sli_report() -> str:
    """Human-readable SLI/SLO report."""
    s = budget_status()
    bar = "█" * int(s["budget_remaining_pct"] / 5) + "░" * (20 - int(s["budget_remaining_pct"] / 5))
    freeze = " FROZEN" if s["freeze"] else ""
    return (
        f"SLI/SLO Report\n"
        f"  SLO Target:    {s['slo_target']*100:.1f}%\n"
        f"  Current SLI:   {s['current_sli']*100:.2f}%\n"
        f"  Budget Used:   {s['budget_spent_pct']:.1f}%\n"
        f"  Budget Left:   {s['budget_remaining_pct']:.1f}% [{bar}]{freeze}\n"
        f"  Total Renders: {s['requests_total']}\n"
        f"  Failed:        {s['requests_failed']}\n"
        f"  Gate verdicts: {s.get('requests_refused', 0)} (refused the work, "
        f"not a breakdown)\n"
        f"  Repeats:       {s.get('requests_repeat', 0)} (same defect "
        f"re-breaking)\n"
        f"  Outages:       {s.get('requests_env', 0)}\n"
        f"  Period Ends:   {s['period_end']}"
    )