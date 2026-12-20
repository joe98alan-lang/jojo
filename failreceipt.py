"""D-10 uniform failure receipts. One JSON line per failure, always.

Every fallback event in the company lands here:
  output/.fail_receipts.jsonl
{"ts", "provider", "error_class", "error", "fallback", "seconds",
 "extra"}
seconds = measured time-to-fallback-serve when the harness timed it,
-1 when the code side cannot measure (harness fills it via timed()).
error_class: dead-model-404 | quota-429 | sick-5xx | timeout |
auth | missing-key | both-dead | other.
The audit table is GENERATED from this file, never hand-typed.
Append-only, bounded (last 2000 kept), never raises.

Two kinds of row, because the file answers one question: "is the machine
sick?"  A FAULT is something that went wrong (a brain refused, a gate
parked a film, an upload died). A NOTE is something that happened and was
handled (captions landed, quiet hours held a ship, the diet fell back).
Measured 2026-12-18: 1,217 of the 2,000 live rows were notes -- 457
"insert xN" caption writes, 302 crew-table stamps, 169 footage bans, 143
diet fallbacks, 146 ship-queue weather -- and the 4 parks the owner
actually had to read were 0.2% of what the instrument printed. A chart
that plots weather as disease cannot answer the question it exists for, so
notes are filed apart, never counted as failures, and never cage a vendor.
"""
import json as _json
import os as _os
import re as _re
import time as _time

BASE = _os.path.dirname(_os.path.abspath(__file__))
RECEIPTS = _os.path.join(BASE, "output", ".fail_receipts.jsonl")
MAX_ROWS = 2000
KIND_FAULT = "fault"
KIND_NOTE = "note"

# Rows filed before the split existed. This is a READER rule, not a writer
# rule: the ledger must answer correctly about the past it already holds,
# and nobody may rewrite history to look healthier. Anything unrecognised
# stays a fault -- hiding an unknown row is how a disease gets a holiday.
_NOTE_SHAPES = (
    ("captions", r"^insert x\d+ \(\d+ units\)"),
    ("footage", r"^pre-render ban x\d+"),
    ("scout-diet", r"^low-confidence fallback used"),
    ("ship-queue", r"^(quiet hours|burst cap|offline:)"),
    ("build", r"^stale checkout:"),
    ("kpi", r"^flat curve:"),
    ("supervise", r"lesson filed"),
    # The old crew-table stamp could not tell a planning meeting from a
    # ship approval, so all of them are read as notes. The honest shape
    # ("ship signed with no eye on the draft") only exists with a kind
    # field on it, so it can never be swept into this bucket.
    ("table", r"^unanimous SHIP with no dissent row"),
)
_NOTE_RE = tuple((p, _re.compile(rx, _re.IGNORECASE)) for p, rx in _NOTE_SHAPES)

# Where the module pointed when it was imported. A test that retargets
# RECEIPTS/BASE to its own scratch directory is exercising the real lane on
# purpose; only a writer still aimed at the company's files is redirected.
_LIVE_BASE = BASE
_LIVE_RECEIPTS = RECEIPTS


def _aimed_at_live() -> bool:
    try:
        return (_os.path.abspath(RECEIPTS) == _os.path.abspath(_LIVE_RECEIPTS)
                and _os.path.abspath(BASE) == _os.path.abspath(_LIVE_BASE))
    except Exception:  # noqa: BLE001
        return True


def _in_test() -> bool:
    """True when a suite is driving: the runner's env var, or a test file run
    by hand (safe_state.test_process). The strike ledger below is production
    evidence -- a count that reaches 3 holds a real lane -- so it follows the
    same rule as the receipts, not a weaker one."""
    try:
        from safe_state import test_process as _tp
        if _tp():
            return True
    except Exception:  # noqa: BLE001
        pass
    return (_os.getenv("JOJO_TEST", "") or "").strip().lower() in (
        "1", "true", "yes", "on")


def classify(msg: str) -> str:
    try:
        m = str(msg or "")
        ml = m.lower()
        if "404" in m or "not found" in ml:
            return "dead-model-404"
        if "429" in m or "quota" in ml or "rate limit" in ml:
            return "quota-429"
        if "503" in m or "500" in m or "overloaded" in ml:
            return "sick-5xx"
        if "timed out" in ml or "timeout" in ml:
            return "timeout"
        if "401" in m or "403" in m or "rejected" in ml or \
                "denied" in ml or "expired" in ml:
            return "auth"
        if "no key" in ml or "missing" in ml or "refused" in ml or \
                "not linked" in ml:
            return "missing-key"
        return "other"
    except Exception:  # noqa: BLE001
        return "other"


def _stated_window(err) -> float:
    """Seconds the vendor itself asked for, 0.0 when it said nothing.

    Free tiers hand out 429s as ordinary weather, and they always say when
    they reopen ("Please retry in 6m49.551s", "try again in 4h53m3.5s").
    Reading that number is the difference between a lockout that expires
    and one that never does. Only the leading number used to be read, so
    6m49s became 6 seconds and the retry walked back into the same door.

    This parser is deliberately a private copy of script_ai._retry_secs:
    failreceipt sits below the brains and must not import them. If one
    learns a new vendor phrasing, teach it to both.
    """
    try:
        import re as _rW
        _s = str(err or "")
        for _pat in (r"'retryDelay':\s*'(\d+)",
                     r'"retryDelay"\s*:\s*"(\d+)',
                     r"retry_after['\" :=]+(\d+)"):
            _m = _rW.search(_pat, _s, _rW.IGNORECASE)
            if _m:
                return max(0.0, float(_m.group(1)))
        _m = _rW.search(r"(?:retry in|retry after|try again in|please "
                        r"check back in)\s+(?:(\d+(?:\.\d+)?)\s*h)?"
                        r"(?:(\d+(?:\.\d+)?)\s*m)?"
                        r"(?:([\d.]+)\s*s)?", _s, _rW.IGNORECASE)
        if _m and any(_m.groups()):
            _h, _mi, _sc = _m.groups()
            return float(int(_h or 0) * 3600 + float(_mi or 0) * 60
                         + float(_sc or 0))
        return 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def kind_of(row) -> str:
    """Which kind a row is, for a writer AND for history.

    An explicit ``kind`` always wins. A row filed before the split is read
    by shape, so the instrument describes the ledger it actually holds.
    Anything unknown is a FAULT: a note mislabelled as a fault costs one
    extra look, a fault mislabelled as a note costs the video."""
    try:
        _k = str((row or {}).get("kind") or "").strip().lower()
        if _k in (KIND_FAULT, KIND_NOTE):
            return _k
        _prov = str((row or {}).get("provider") or "").strip().lower()
        _err = str((row or {}).get("error") or "")
        for _p, _rx in _NOTE_RE:
            if _p == _prov and _rx.search(_err):
                return KIND_NOTE
        return KIND_FAULT
    except Exception:  # noqa: BLE001
        return KIND_FAULT


def is_note(row) -> bool:
    return kind_of(row) == KIND_NOTE


def is_fault(row) -> bool:
    return kind_of(row) == KIND_FAULT


def faults(rows=None, limit: int = 2000) -> list:
    """Only the rows that mean the machine went wrong. Never raises."""
    try:
        _rows = load_all(limit) if rows is None else list(rows)
        return [r for r in _rows if is_fault(r)]
    except Exception:  # noqa: BLE001
        return []


def notes(rows=None, limit: int = 2000) -> list:
    """Only the rows that mean something happened and was handled."""
    try:
        _rows = load_all(limit) if rows is None else list(rows)
        return [r for r in _rows if is_note(r)]
    except Exception:  # noqa: BLE001
        return []


def tally(rows=None, limit: int = 2000) -> dict:
    """{'faults': n, 'notes': m} -- the two numbers any panel should show."""
    try:
        _rows = load_all(limit) if rows is None else list(rows)
        _n = sum(1 for r in _rows if is_note(r))
        return {"faults": len(_rows) - _n, "notes": _n}
    except Exception:  # noqa: BLE001
        return {"faults": 0, "notes": 0}


def emit(provider: str, error, fallback: str = "",
         seconds: float = -1.0, extra: str = "",
         kind: str = KIND_FAULT) -> dict:
    row = {"ts": _time.strftime("%Y-%m-%dT%H:%M"),
           "provider": str(provider or "?"),
           "error_class": classify(str(error or "")),
           "error": str(error or "")[:200],
           "fallback": str(fallback or "")[:120],
           "seconds": seconds,
           "extra": str(extra or "")[:200],
           "kind": kind if str(kind or "").lower() in (KIND_FAULT,
                                                       KIND_NOTE)
                   else KIND_FAULT}

    # MEGA-C per-channel metering: every receipt carries its lane.
    try:
        row["channel"] = (_os.getenv("JOJO_CHANNEL", "") or "main").strip() \
            or "main"
    except Exception:  # noqa: BLE001
        row["channel"] = "main"
    # A test run is not a failure the company lived through. Measured
    # 2026-11-04: the suite wrote into the live ledger on every green pass
    # (the audit table and the error budget are GENERATED from that file, so
    # the budget has been reading test noise as production sickness all
    # along), and one check that simulates a vendor 429 was enough to cage a
    # real brain. Under JOJO_TEST the row lands in a file of its own and the
    # quota lane is never touched -- the same rule safe_state.log_error
    # already follows.
    _divert = _in_test() and _aimed_at_live()
    if _divert:
        row["test"] = True
    _sink = RECEIPTS
    if _divert:
        _sink = _os.path.join(_os.path.dirname(RECEIPTS),
                              ".fail_receipts.test.jsonl")
    try:
        from safe_state import append_jsonl as _aj
        _aj(_sink, row, bound=MAX_ROWS)
    except Exception:  # noqa: BLE001
        try:
            _os.makedirs(_os.path.dirname(_sink), exist_ok=True)
            with open(_sink, "a", encoding="utf-8") as f:
                f.write(_json.dumps(row) + "\n")
        except Exception:  # noqa: BLE001
            pass
    # Quota freeze. A vendor that says "done for the day" gets rested, and
    # the rest length is THE CLOCK THE VENDOR ITSELF SHOWED -- not a fixed
    # 24 hours. The old rule ("3 quota-429 in 24h freezes that vendor for
    # 24h", and the expiry was rewritten to now+86400 on every new hit) was
    # a trapdoor on free tiers: 17 Gemini hits and 10 Groq hits on
    # 2026-11-03 caged both brains for 24h, and because nothing honored the
    # cage, every later run re-armed it before it could ever expire. The
    # machine was not stupid, it was locked out -- that is the real cause
    # behind "jojo can't generate any video". A repeat hit may now only
    # shorten a brain's cage to fresher evidence, never lengthen it; the
    # upload-side vendors keep the hard 24h rest because a half-burned
    # YouTube quota is a strike, not a weather front.
    try:
        if row.get("error_class") == "quota-429" and not _divert \
                and row.get("kind") != KIND_NOTE:
            import time as _tQ
            _qp = _os.path.join(BASE, "output", ".quota_log.jsonl")
            try:
                with open(_qp, "a", encoding="utf-8") as _f:
                    _f.write(_json.dumps({"at": _tQ.time(),
                                          "provider": row.get("provider",
                                                              "?")}) + "\n")
            except Exception:  # noqa: BLE001
                pass
            try:
                _prov = str(row.get("provider", "?") or "?")[:60]
                _hits = []
                for _ln in open(_qp, encoding="utf-8"):
                    try:
                        _r = _json.loads(_ln)
                        if _r.get("provider") == _prov and \
                                _tQ.time() - float(
                                    _r.get("at", 0)) < 86400:
                            _hits.append(float(_r.get("at", 0)))
                    except Exception:  # noqa: BLE001
                        continue
                _fp = _os.path.join(BASE, "output", ".quota_freeze.json")

                def _rebuild(_fz):
                    _fz = _fz if isinstance(_fz, dict) else {}
                    _bk = _fz.get("frozen")
                    _buckets = (dict(_bk) if isinstance(_bk, dict)
                                else {})
                    # A model-scoped key ("groq/openai/gpt-oss-120b") is still
                    # an AI brain: the vendor word before the first slash owns
                    # the bucket rule, because free-tier ceilings are counted
                    # per model and the ladder now cages the rung that said so
                    # instead of the whole account.
                    _ai = (str(_prov).strip().lower() in _AI_VENDORS
                           or str(_prov).strip().lower().split("/")[0]
                           in _AI_VENDORS)
                    _old = 0.0
                    try:
                        _old = float((_buckets.get(_prov) or {}).get(
                            "until", 0) or 0)
                    except Exception:  # noqa: BLE001
                        _old = 0.0
                    if len(_hits) >= 3:
                        _say = _stated_window(row.get("error"))
                        if _ai:
                            if _say:
                                _new = _tQ.time() + min(_say, 86400)
                            elif _old > _tQ.time():
                                # No clock offered and the cage is still
                                # on: leave it alone. This single branch is
                                # what stops the runaway.
                                _new = _old
                            else:
                                # First cage with no clock: rest an hour,
                                # then ask again. An hour is long enough to
                                # matter to a daily cap and short enough to
                                # expire on its own.
                                _new = _tQ.time() + 3600
                        else:
                            _new = max(_old, _tQ.time()
                                       + min(_say or 86400, 86400))
                        _buckets[_prov] = {"hits": len(_hits),
                                           "until": _new}
                    else:
                        _b = _buckets.get(_prov) or {}
                        try:
                            if float(_b.get("until", 0) or 0) <= _tQ.time():
                                _buckets.pop(_prov, None)
                        except Exception:  # noqa: BLE001
                            pass
                    _latest = 0.0
                    for _b in _buckets.values():
                        try:
                            _latest = max(
                                _latest,
                                float((_b or {}).get("until", 0) or 0))
                        except Exception:  # noqa: BLE001
                            pass
                    return {"frozen": _buckets, "until": _latest,
                            "hits": sum(
                                int((_b or {}).get("hits", 0) or 0)
                                for _b in _buckets.values())}

                # Atomic: a half-written freeze file reads as empty and
                # un-cages ships into a dead quota (fail-open by
                # corruption).
                try:
                    from safe_state import modify_json as _modF
                    _modF(_fp, {}, _rebuild)
                except Exception:  # noqa: BLE001
                    try:
                        _fz = {}
                        if _os.path.exists(_fp):
                            _fz = _json.loads(
                                open(_fp, encoding="utf-8").read()) or {}
                    except Exception:  # noqa: BLE001
                        _fz = {}
                    try:
                        with open(_fp, "w", encoding="utf-8") as _f:
                            _f.write(_json.dumps(_rebuild(_fz)) + "\n")
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    return row


# AI-brain vendors: their storms gate AI-heavy paths, never YouTube ships.
_AI_VENDORS = frozenset({"gemini", "groq", "ollama", "openai"})


def emit_note(provider: str, text, handled: str = "",
              seconds: float = -1.0, extra: str = "") -> dict:
    """File something that happened and was handled.

    Same line, same file, different kind: it counts in the note tally, it
    never appears in the fault view, and it cannot cage a vendor. Use it for
    progress the owner may want to audit ("captions landed x2"), not for
    anything the machine worked around by guessing."""
    return emit(provider, text, handled, seconds, extra, kind=KIND_NOTE)


def ships_frozen() -> bool:
    """True when a NON-AI vendor freeze is active (YouTube-side quota).
    Gemini/Groq/Ollama/OpenAI storms never cage ships — different vendor,
    different quota. Legacy-shaped files (frozen: true) count as global
    (fail closed, old behavior). Missing/unreadable file = clear.
    Never raises."""
    try:
        import time as _tS
        _fp = _os.path.join(BASE, "output", ".quota_freeze.json")
        _fz = _json.loads(open(_fp, encoding="utf-8").read()) or {}
        _bk = _fz.get("frozen")
        if isinstance(_bk, dict):
            for _prov, _b in _bk.items():
                try:
                    if str(_prov or "").lower() not in _AI_VENDORS and \
                            float((_b or {}).get("until", 0) or 0) > \
                            _tS.time():
                        return True
                except Exception:  # noqa: BLE001
                    continue
            return False
        if _bk:
            try:
                return float(_fz.get("until", 0) or 0) > _tS.time()
            except Exception:  # noqa: BLE001
                return True
        return False
    except Exception:  # noqa: BLE001
        return False


def load_all(limit: int = 2000) -> list:
    # Tolerant reader: concurrent writers once tore a line (proven
    # 2026-10-03, since fixed by atomic append). Fragments are skipped,
    # never fatal — the table generates from intact rows.
    try:
        rows = []
        with open(RECEIPTS, encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                try:
                    rows.append(_json.loads(ln))
                except Exception:  # noqa: BLE001
                    continue
        return rows[-limit:]
    except Exception:  # noqa: BLE001
        return []


def recovered(where: str, detail: str = "") -> bool:
    """H-5 transient postmortems: every self-recovery files a receipt
    and counts a strike (output/.recovery_strikes.json). 3rd strike
    returns True: the caller HOLDS instead of recovering blind a third
    time. Mystery recoveries get paperwork, then limits. Never raises.
    """
    try:
        import time as _tR
        _p = _os.path.join(BASE, "output", ".recovery_strikes.json")
        if _in_test() and _aimed_at_live():
            # Measured 2026-12-16: a suite run by hand set no env var, so its
            # planted "we recovered" events filed strikes against the real
            # lanes -- and 3 strikes inside the rest window is what tells the
            # writer to hold a brain. A recovery the suite imagined cannot be
            # evidence that the machine kept failing.
            _p = _os.path.join(_os.path.dirname(RECEIPTS),
                               ".recovery_strikes.test.json")
        _k = str(where or "?")[:60]

        def _strike(_d):
            _d = _d if isinstance(_d, dict) else {}
            _hits = [t for t in (_d.get(_k, []) or [])
                     if _tR.time() - float(t) < 86400]
            _hits.append(_tR.time())
            _d[_k] = _hits[-10:]
            return _d

        # Atomic read-modify-write: a torn file reads as {} and would
        # hand the machine unlimited blind recoveries -- the exact
        # runaway this counter exists to cage.
        try:
            from safe_state import modify_json as _modR
            _after = _modR(_p, {}, _strike) or {}
        except Exception:  # noqa: BLE001
            _after = _strike(_json.loads(open(_p, encoding="utf-8").read())
                             or {}) if _os.path.exists(_p) else {}
        _n = len(_after.get(_k, []) or [])
        emit(str(where), f"self-recovered ({detail[:100]})",
             "strike filed", -1.0, f"strike {_n}/3")
        return _n >= 3
    except Exception:  # noqa: BLE001
        return False
