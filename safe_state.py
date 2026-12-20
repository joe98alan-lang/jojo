"""Atomic JSON state + visible error log. Replaces bare open()/pass that hid
the next bug for weeks. Every ledger read/write goes through here.

Cross-process safe: file locks (msvcrt on Windows, fcntl on macOS/Linux,
released by the OS itself if a holder dies — no stuck locks) + atomic
temp+replace + fsync.
Read-modify-write goes through modify_json / append_jsonl so concurrent
desktop + server processes stop silently losing lessons.
"""
import json
import os
import tempfile
import threading
import time as _time
from pathlib import Path
from contextlib import contextmanager

_BASE = Path(__file__).resolve().parent
_ERROR_LOG = _BASE / "output" / ".errors.log"
_LOCKS: dict = {}
_LOCKS_GUARD = threading.Lock()


def test_process() -> bool:
    """True when a suite, not the machine, is driving this process.

    Two ways to be a suite: the runner says so (JOJO_TEST=1, which
    run_tests.py sets for every child), or the process *is* a test file.
    The second case used to be missing, and it is the one that bites: an
    owner who runs `python test_x.py` to see what broke sets no env var, so
    the suite's fake vendors were recorded as real ones. Measured
    2026-12-16: hand-run suites planted 180 refusal rows in
    output/.brain_calls.jsonl, the file the writer lane picker reads as
    evidence about live accounts -- four of them landed inside the hour that
    decided a ship shift, which then reported "groq: silent for an hour" and
    stopped. A machine can be caged by its own tests.
    """
    try:
        if (os.getenv("JOJO_TEST", "") or "").strip().lower() in (
                "1", "true", "yes", "on"):
            return True
        import sys as _sy
        _argv = [str(a or "") for a in (getattr(_sy, "argv", None) or [])]
        _n = os.path.basename(_argv[0] or "").lower()
        if _n.startswith("test_") and _n.endswith(".py"):
            return True
        # Measured 2026-12-20: `pytest test_connection_checks.py` names pytest as
        # argv[0] and no JOJO_TEST, so the suite was invisible and its fake
        # vendors reached the owner's real ledgers -- three fixture reel failures
        # braked the live Instagram lane and the brake read "refused by Meta",
        # which nothing but a hand press can release. A run is a suite when the
        # test runner is in the process, whatever the command line looked like.
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return True
        if any("pytest" in os.path.basename(a).lower() for a in _argv[:2]):
            return True
        try:
            if "_pytest" in _sy.modules or "pytest" in _sy.modules:
                return True
        except Exception:  # noqa: BLE001
            pass
        return any(os.path.basename(a).lower().startswith("test_")
                   and a.lower().endswith(".py") for a in _argv[1:3])
    except Exception:  # noqa: BLE001
        return False


def plural(n, word: str, many: str = "") -> str:
    """Count in English, because the owner reads these strings on screen.

    The machine used to write "3 clip(s)" and "6 reel path(s)" — programmer
    shorthand that the front-door law already bans on any label. A shared
    helper is the only reason the habit can stop: app_qt._s() existed, was
    private to the window, and the ledgers kept their parentheses.
    """
    try:
        _n = int(n or 0)
    except (TypeError, ValueError):
        _n = 0
    _word = word if _n == 1 else (many or (word if word.endswith("s")
                                          else word + "s"))
    return f"{_n} {_word}"


def quarantine_text(s: str) -> str:
    """Strict UTF-8 with visible quarantine: returns s unchanged when
    clean; undecodable bytes become [?xx] hex markers (grep-able,
    honest) instead of tofu squares. Writers call this at the source.
    Never raises."""
    try:
        _s = str(s or "")
        _s.encode("utf-8", errors="strict")
        return _s
    except Exception:  # noqa: BLE001
        pass
    try:
        _out = []
        for _ch in str(s or ""):
            try:
                _ch.encode("utf-8", errors="strict")
                _out.append(_ch)
            except Exception:  # noqa: BLE001
                _out.append(f"[?{ord(_ch):04x}]")
        return "".join(_out)
    except Exception:  # noqa: BLE001
        return "[?unreadable]"


def _lock_for(path: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(path, threading.Lock())


def _lock_try(fh) -> bool:
    """One non-blocking grab of an open lock file. True = held.
    OSError = somebody else holds it (retry). Any other error = this
    platform gave us no primitive at all.

    fcntl on macOS/Linux, msvcrt on Windows. Before this split the function
    imported msvcrt unconditionally inside a try whose handler answered
    "assume we hold it" -- so on a Mac every ledger write believed it was
    exclusive while holding nothing, and two processes kept losing each
    other's rows. The docstring promised cross-process safety the code did
    not deliver."""
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    import fcntl
    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    return True


def _lock_release(fh) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except Exception:  # noqa: BLE001
        pass


@contextmanager
def _file_locked(path: str, timeout_s: float = 10.0):
    """Cross-process exclusive lock for one ledger path. Lock files live
    beside the ledger (<name>.lock); the OS releases them if we die.
    Times out fail-open (logged) so a ledger never bricks a render."""
    _lf = str(path) + ".lock"
    _fh = None
    _held = False
    try:
        try:
            _fh = open(_lf, "a+b")
        except Exception:  # noqa: BLE001
            _fh = None
        if _fh is not None:
            try:
                _end = _time.time() + max(0.1, timeout_s)
                while True:
                    try:
                        _held = _lock_try(_fh)
                        break
                    except OSError:
                        if _time.time() >= _end:
                            break
                        _time.sleep(0.05)
                    except Exception:  # noqa: BLE001
                        # No locking primitive here at all: proceed, and
                        # say so, rather than silently pretending we hold.
                        _held = True
                        break
                if not _held:
                    log_error(f"lock {Path(path).name}",
                              TimeoutError("busy 10s, proceeding"))
            except Exception:  # noqa: BLE001
                _held = True
        else:
            _held = True
        yield _held
    finally:
        try:
            if _fh is not None and _held:
                _lock_release(_fh)
                try:
                    _fh.close()
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass


def log_error(where: str, err: Exception) -> None:
    try:
        # Drills and tests are noise, not signal. The trail is meant for a
        # man who did not cause the entries: a sandboxed test that plants an
        # unwritable folder would otherwise become the whole file (measured
        # 2026-11-03, the day the heartbeat instrument was wired -- 8 of 8
        # lines in .errors.log were test chatter and the crew's real faults
        # would have had to queue behind them).
        if (os.getenv("JOJO_TEST", "") or "").strip().lower() in (
                "1", "true", "yes", "on"):
            return
        _ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
        # Q-3: strict log, quarantined bytes. The message is encoded
        # strict UTF-8; bad bytes become visible [?xx] markers, never
        # tofu squares. The logger stops minting what it displays.
        with open(_ERROR_LOG, "a", encoding="utf-8") as f:
            import datetime as _dt
            f.write(f"{_dt.datetime.now().isoformat(timespec='seconds')} "
                    f"[{where}] {type(err).__name__}: "
                    f"{quarantine_text(str(err))[:300]}\n")
        # Cap + rotate: 2000 lines, keep .1 (unbounded logs ate disks
        # before; the trail survives, the bloat doesn't).
        try:
            with open(_ERROR_LOG, encoding="utf-8",
                      errors="replace") as f:
                _ls = f.readlines()
            if len(_ls) > 2000:
                with open(str(_ERROR_LOG) + ".1", "w",
                          encoding="utf-8") as f:
                    f.writelines(_ls[-2000:])
                import os as _oE
                _oE.replace(str(_ERROR_LOG) + ".1", str(_ERROR_LOG))
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def lock_metrics(note: str = "") -> dict:
    """Lock contention metric: waits/timeouts by ledger. Reads the error
    log's lock lines (no new files). Never raises."""
    try:
        import re as _reM
        _w = _t = 0
        try:
            _s = _ERROR_LOG.read_text(encoding="utf-8", errors="replace")
            _w = len(_reM.findall(r"\[lock ", _s))
            _t = len(_reM.findall(r"busy 10s", _s))
        except Exception:  # noqa: BLE001
            pass
        return {"waits": _w, "busy_timeouts": _t, "note": str(note)[:80]}
    except Exception:  # noqa: BLE001
        return {"waits": 0, "busy_timeouts": 0}


def read_json(path: str, default):
    try:
        with _file_locked(path, timeout_s=10.0):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data
    except FileNotFoundError:
        return default
    except Exception as e:  # noqa: BLE001
        log_error(f"read {Path(path).name}", e)
        # Corrupt ledger: rotate backups (.corrupt.1..3), start fresh —
        # never crash a render, never lose more than one generation.
        try:
            bad = Path(path)
            for _i in (3, 2, 1):
                try:
                    _src = bad if _i == 1 else Path(str(bad) + f".corrupt.{_i - 1}")
                    if _i == 1 and not bad.exists():
                        break
                    if _src.exists():
                        _src.rename(str(bad) + f".corrupt.{_i}")
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        return default


def _atomic_write(path: str, data) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
            try:
                f.flush()
                os.fsync(f.fileno())
            except Exception:  # noqa: BLE001
                pass
        os.replace(tmp, str(p))  # atomic: readers never see half-file
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:  # noqa: BLE001
            pass


def write_json(path: str, data) -> bool:
    lock = _lock_for(path)
    with lock:
        try:
            with _file_locked(path, timeout_s=10.0):
                _atomic_write(path, data)
            return True
        except Exception as e:  # noqa: BLE001
            log_error(f"write {Path(path).name}", e)
            return False


def modify_json(path: str, default, fn):
    """Atomic read-modify-write: fn(data) -> new data, saved under the
    cross-process lock. Returns the saved data (or default on failure).
    This is what teach/journal/KPI-style writers must use. Never raises."""
    lock = _lock_for(path)
    with lock:
        try:
            with _file_locked(path, timeout_s=10.0):
                try:
                    with open(path, encoding="utf-8") as f:
                        data = json.load(f)
                except FileNotFoundError:
                    # A copy, never the caller's object. fn() below usually
                    # mutates what it is handed and the failure path at the
                    # bottom returns `default` -- so without this copy, a
                    # write that never happened reports the mutated default
                    # as if it had been saved. Measured 2026-11-03: stamping
                    # a heartbeat into an unwritable folder returned True and
                    # wrote nothing.
                    import copy as _cpM
                    data = _cpM.deepcopy(default)
                try:
                    data = fn(data)
                except Exception as e:  # noqa: BLE001
                    log_error(f"modify {Path(path).name}", e)
                    return data
                _atomic_write(path, data)
                return data
        except Exception as e:  # noqa: BLE001
            log_error(f"modify {Path(path).name}", e)
            return default


def write_versioned_json(path: str, data, version: int = 1) -> bool:
    """Atomic versioned state write; refuses corrupt files and downgrades."""
    if not isinstance(data, dict) or type(version) is not int or version < 1:
        return False
    payload = dict(data)
    payload["v"] = version

    def save(current):
        if current is not None:
            if not isinstance(current, dict) or type(current.get("v")) is not int:
                raise ValueError("existing state has no valid version")
            if current["v"] > version:
                raise ValueError("refusing a version downgrade")
        return payload

    saved = modify_json(path, None, save)
    return isinstance(saved, dict) and saved == payload


def append_jsonl(path: str, obj: dict, bound: int = 0) -> bool:
    """Atomic append (+ optional tail bound) for jsonl ledgers: talk,
    tasks, rooms. One lock hold, no read-all-rewrite races. Rows carry
    hash-chain fields (_prev = sha of previous tail, _hash = sha of
    this row): tampering breaks the chain, verify_chain() proves it.
    Additive only -- readers using .get() never notice. Returns False on any
    write, fsync, lock, or trim durability failure; never raises."""
    lock = _lock_for(path)
    with lock:
        try:
            import hashlib as _hh
            import json as _js
            with _file_locked(path, timeout_s=10.0):
                p = Path(path)
                p.parent.mkdir(parents=True, exist_ok=True)
                _prev = ""
                try:
                    with open(path, "rb") as _rf:
                        _rf.seek(0, 2)
                        _sz = _rf.tell()
                        _rf.seek(max(0, _sz - 4096))
                        _tail = _rf.read().decode("utf-8",
                                                  errors="replace")
                        _ls = [l for l in _tail.splitlines() if l.strip()]
                        if _ls:
                            _prev = _hh.sha256(
                                _ls[-1].encode("utf-8")).hexdigest()[:16]
                except Exception:  # noqa: BLE001
                    pass
                try:
                    _row = dict(obj)
                except Exception:  # noqa: BLE001
                    _row = {"v": str(obj)[:200]}
                _row["_prev"] = _prev
                _row["_hash"] = _hh.sha256(_js.dumps(
                    _row, sort_keys=True).encode("utf-8")).hexdigest()[:16]
                with open(path, "a", encoding="utf-8",
                          errors="replace") as f:
                    f.write(_js.dumps(_row) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                if bound and bound > 0:
                    try:
                        _lines = p.read_text(
                            encoding="utf-8",
                            errors="replace").splitlines()
                        if len(_lines) > bound:
                            _fd, _tmp = tempfile.mkstemp(
                                dir=str(p.parent), suffix=".tmp")
                            try:
                                with os.fdopen(
                                        _fd, "w",
                                        encoding="utf-8") as _f2:
                                    _f2.write("\n".join(_lines[-bound:]) +
                                              "\n")
                                    _f2.flush()
                                    os.fsync(_f2.fileno())
                                os.replace(_tmp, str(p))
                            finally:
                                try:
                                    if os.path.exists(_tmp):
                                        os.remove(_tmp)
                                except Exception:  # noqa: BLE001
                                    pass
                    except Exception as e:  # noqa: BLE001
                        log_error(f"trim {Path(path).name}", e)
                        raise
            return True
        except Exception as e:  # noqa: BLE001
            log_error(f"append {Path(path).name}", e)
            return False


def verify_chain(path: str) -> dict:
    """Verify a jsonl ledger's hash chain. Bound-trimmed heads dangle
    by design: verification starts at the second present row. Returns
    {ok, rows, bad_at}. Never raises."""
    import hashlib as _hh
    import json as _jsV
    try:
        with open(path, encoding="utf-8", errors="replace") as _f:
            _ls = [ln for ln in _f.read().splitlines() if ln.strip()]
        _prev = None
        for _i, _ln in enumerate(_ls):
            try:
                _r = _jsV.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            # Pre-chain rows (no _hash) reset the run: only contiguous
            # hashed runs verify (old files mix both shapes, honestly).
            if "_hash" not in _r:
                _prev = None
                continue
            if _i > 0 and _prev is not None and "_prev" in _r:
                if _r.get("_prev") != _prev:
                    return {"ok": False, "rows": len(_ls), "bad_at": _i}
            _prev = _hh.sha256(_ln.encode("utf-8")).hexdigest()[:16]
        return {"ok": True, "rows": len(_ls), "bad_at": -1}
    except Exception:  # noqa: BLE001
        return {"ok": False, "rows": 0, "bad_at": -1}


def _archive_path_string(os_name, d_present, env_value, home):
    """The decision, with nothing read from the running machine.

    Split out because a Mac's answer cannot be tested by pretending to be a
    Mac inside pathlib -- Path() refuses to be a PosixPath on Windows. Feed
    this the inputs and it proves the branch: os_name='posix' must never
    produce a 'D:/...' string, because on macOS that string is a RELATIVE
    path and every render would archive into a folder named "D:" inside the
    app. Never raises."""
    env = (env_value or "").strip()
    if env:
        return os.path.expandvars(os.path.expanduser(env))
    if os_name == "nt" and d_present:
        return "D:/JOJO Finished Videos"
    # The separator follows the platform we were told about, not the one
    # running: this function answers for a Mac from inside a Windows test.
    import ntpath
    import posixpath
    joiner = ntpath if os_name == "nt" else posixpath
    return joiner.join(home or ".", "JOJO Finished Videos")


def archive_dir():
    """The one answer to "where do finished videos go", for every module.

    ARCHIVE_DIR wins; then a real D: drive; then a folder in the user's home.

    Why this exists as a function: main.py, health.py and analytics_engine.py
    each carried their own hardcoded "D:/JOJO Finished Videos", and on macOS
    that string is a RELATIVE path -- so every render made of a Mac created a
    folder literally named "D:" inside the app and archived the finals there.
    Never raises; never returns a path that cannot at least be reported."""
    from pathlib import Path
    try:
        home = os.path.expanduser("~")
        d_present = os.name == "nt" and Path("D:/").exists()
        return Path(_archive_path_string(os.name, d_present,
                                         os.getenv("ARCHIVE_DIR", ""), home))
    except Exception:  # noqa: BLE001
        try:
            return Path(os.path.expanduser("~")) / "JOJO Finished Videos"
        except Exception:  # noqa: BLE001
            return Path("JOJO Finished Videos")


# ---------------------------------------------------------------------------
# B54: the failure-direction law.
#
# Measured 2026-11-10 against this repo: 2,053 broad "except Exception"
# blocks, 1,122 of them answering with nothing at all. That is how a ship
# gate that cannot import ships "ungated, on record", how the language
# lookup that cannot read answers "English" and lets the handshake pass by
# doing nothing, and how a run lock that errors lets two renders start.
#
# Every one of those was a defensible choice in isolation -- the comment at
# each says so, usually citing the night everything parked and nothing
# shipped. The defect is not the choices, it is that they are all the same
# choice: an unavailable check always reads as a pass. A serious product
# splits that by ONE question, which is whether the thing being checked can
# be undone afterwards.
#
#   STOP    the action cannot be undone (a video published, a voice speaking
#           a tongue we cannot prove, a ship going out) -- a check that
#           cannot run means the action does not happen.
#   NOTE    it costs time or money and can be redone (a render, a draft) --
#           a check that cannot run lets the work proceed, and the blind
#           spot is counted, not hidden.
#   RECORD  measurement only, it never decides anything.
#
# The third thing this adds is the part the old code had no word for:
# "unknown". A pass, a fail and a check that could not run are three
# different states, and the ledger proves which one happened. Until now the
# third one wore the first one's clothes, which is why a night with zero
# measurements looked identical to a night with a clean machine.
# ---------------------------------------------------------------------------

def _guard_ledger_path() -> Path:
    """Where guard rows live -- and a suite never writes the machine's file.

    Measured 2026-12-16 in the live ledger: 679 rows of
    "gate.audio: NOT MEASURED, volumedetect printed no mean_volume" and 134 rows
    of "muzzle.outbox: ModuleNotFoundError: import of outbox halted", all of them
    filed by test rigs probing paths like C:\\v\\x.mp4. Nearly half the failure
    history was drills recorded as damage, so the first thing a diagnosis read was
    wrong: the live ship log measures audio correctly on every render, and outbox
    imports fine in production, yet the ledger said both were broken. The same
    pollution is what "froze" the error budget -- nine fake failed renders against
    an allowance of three.

    A suite gets its own file so its rows stay inspectable instead of vanishing;
    the live ledger only ever carries what the machine actually did.
    """
    root = Path(os.environ.get("JOJO_STATE_DIR")
                or (_BASE / "output")).expanduser()
    return root / (".forge-test" if test_process() else ".forge") / "guards.jsonl"


_GUARD_LEDGER = _guard_ledger_path()
_GUARD_BOUND = 4000


def run_guard(name: str, fn, mode: str = "note", default=None,
              file: bool = True) -> dict:
    """Run one check and answer with a DECLARED failure direction.

    fn() must return a truthy/falsy answer (or a dict carrying "ok"). Its
    crash is not swallowed silently: it becomes state="unknown", and `mode`
    decides what an unknown costs.

    Returns {"name", "mode", "ok", "state", "detail"} where state is
    "pass" | "fail" | "unknown" and ok is what the caller must obey:
      mode="stop"    unknown -> ok False  (the action does not happen)
      mode="note"    unknown -> ok `default`, and the unknown is filed
      mode="record"  unknown -> ok `default`, filed, nobody is blocked

    Every STOP guard files its pass too, because the only way to tell a
    guard that passes from a guard that never ran is a row that says which.
    RECORD files pass and fail alike -- it is the counting mode. NOTE files
    only what went wrong or could not run.
    Never raises."""
    _mode = str(mode or "note").strip().lower()
    if _mode not in ("stop", "note", "record"):
        _mode = "note"
    _res = {"name": str(name)[:60], "mode": _mode, "ok": bool(default),
            "state": "unknown", "detail": ""}
    try:
        _ans = fn()
        if isinstance(_ans, dict):
            _res["ok"] = bool(_ans.get("ok"))
            _res["detail"] = str(_ans.get("detail") or "")[:200]
            _res["state"] = "pass" if _res["ok"] else "fail"
        else:
            _res["ok"] = bool(_ans)
            _res["state"] = "pass" if _res["ok"] else "fail"
            if isinstance(_ans, str):
                _res["detail"] = _ans[:200]
    except Exception as e:  # noqa: BLE001
        _res["state"] = "unknown"
        _res["detail"] = f"{type(e).__name__}: {str(e)[:160]}"
        # The law, in one line: an unrunnable check is a FAIL when the
        # action cannot be undone, and a counted blind spot otherwise.
        _res["ok"] = _mode != "stop" and bool(default)
        log_error(f"guard {name}", e)
    try:
        # STOP files everything (a pass must be distinguishable from a guard
        # that never ran). RECORD files everything too: it exists to count,
        # and until 2026-11-11 it only filed crashes -- so a RECORD guard that
        # ran and FAILED wrote no row at all, which is how B64's repaired
        # queries were invisible on the ledger the test went looking for.
        # NOTE files its failures and blind spots, never its routine passes.
        if file and (_mode in ("stop", "record") or _res["state"] != "pass"):
            import datetime as _dtG
            append_jsonl(str(_GUARD_LEDGER), {
                "time": _dtG.datetime.now().isoformat(timespec="seconds"),
                "name": _res["name"], "mode": _mode, "state": _res["state"],
                "ok": bool(_res["ok"]), "detail": _res["detail"][:200]},
                bound=_GUARD_BOUND)
    except Exception:  # noqa: BLE001
        pass
    return _res


def guard_unknown(name: str, mode: str = "note", detail: str = "",
                  default=None):
    """For the checks already written as inline try/except, which is most
    of them: file the fact that this one could not run, and hand back the
    answer the law says an unknown owes.

    mode="stop"  -> returns False. The caller must refuse the action.
    mode="note"  -> returns `default` (True at most call sites: the work
                    proceeds) and the blind spot is on the ledger.
    mode="record"-> returns `default` and never blocks anything.

    This is the difference between a guard that passed and a guard that
    never ran, stated out loud at the one place that knows which it is.
    Never raises."""
    _mode = str(mode or "note").strip().lower()
    if _mode not in ("stop", "note", "record"):
        _mode = "note"
    _ok = _mode != "stop" and bool(default)
    try:
        import datetime as _dtU
        append_jsonl(str(_GUARD_LEDGER), {
            "time": _dtU.datetime.now().isoformat(timespec="seconds"),
            "name": str(name)[:60], "mode": _mode, "state": "unknown",
            "ok": bool(_ok), "detail": str(detail)[:200]},
            bound=_GUARD_BOUND)
    except Exception:  # noqa: BLE001
        pass
    return _ok


def guard_report(days: int = 30) -> str:
    """Read the guard ledger: which checks ran, and which could not.

    The answer to a question the machine has never been able to answer: how
    much of a green night was actually measured. Unknowns are the whole
    point -- a guard that has not run for the last week is a missing law,
    not a clean channel. Never raises."""
    import datetime as _dtR
    try:
        _cut = _dtR.datetime.now() - _dtR.timedelta(days=max(1, int(days)))
        _rows = []
        try:
            with open(_GUARD_LEDGER, encoding="utf-8",
                      errors="replace") as _f:
                for _ln in _f:
                    _ln = _ln.strip()
                    if not _ln:
                        continue
                    try:
                        import json as _jsR
                        _r = _jsR.loads(_ln)
                    except Exception:  # noqa: BLE001
                        continue
                    if not isinstance(_r, dict):
                        continue
                    _t = str(_r.get("time") or "")
                    try:
                        _d = _dtR.datetime.fromisoformat(_t)
                    except Exception:  # noqa: BLE001
                        continue
                    if _d >= _cut:
                        _rows.append((_d, _r))
        except FileNotFoundError:
            return ("no guard ledger yet -- the guards have run nothing. "
                    f"Expected: {_GUARD_LEDGER}")
        _by = {}
        for _d, _r in sorted(_rows, key=lambda x: x[0]):
            _n = str(_r.get("name") or "?")
            _e = _by.setdefault(_n, {"mode": "note", "runs": 0,
                                     "fails": 0, "unknown": 0, "last": None,
                                     "last_unknown": "", "detail": ""})
            _e["mode"] = str(_r.get("mode") or _e["mode"])
            _e["runs"] += 1
            _st = str(_r.get("state") or "")
            if _st == "fail":
                _e["fails"] += 1
            elif _st == "unknown":
                _e["unknown"] += 1
                _e["last_unknown"] = _d.isoformat(timespec="seconds")
                _e["detail"] = str(_r.get("detail") or "")[:90]
            _e["last"] = _d
        _out = ["Guards seen in the last "
                f"{days} day(s): {len(_rows)} row(s), {len(_by)} check(s)",
                "  MODE   = stop: cannot-run BLOCKS the action | "
                "note: counted blind spot | record: measurement only"]
        if not _by:
            _out.append("  (no guard has filed a row -- nothing is being "
                        "measured, which is not the same as everything "
                        "passing)")
        _ranked = sorted(_by.items(),
                         key=lambda kv: (kv[0], -kv[1]["unknown"]))
        for _n, _e in _ranked:
            _blind = ("" if not _e["unknown"] else
                      f"   last could-not-run: {_e['last_unknown']}"
                      f" ({_e['detail']})")
            _out.append(
                f"  {_n:<26} {_e['mode']:<6} ran={_e['runs']:<4} "
                f"fail={_e['fails']:<4} could-not-run={_e['unknown']:<4}"
                f"{_blind}")
        _u = sum(1 for _n, _e in _by.items() if _e["unknown"] > 0)
        _s = sum(1 for _n, _e in _by.items()
                 if _e["mode"] == "stop" and _e["unknown"] > 0)
        _out.append(f"\n  {_u} check(s) could not run at least once; "
                    f"{_s} of them on the STOP side, so those actions "
                    "were refused, not passed.")
        return "\n".join(_out)
    except Exception as e:  # noqa: BLE001
        return f"guard report unreadable: {e}"
