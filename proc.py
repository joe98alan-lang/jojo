"""Central subprocess helper for ffmpeg/ffprobe.

Three Windows-specific protections:
1. SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX (via silence_popups(),
   called once at startup): a child that fails to launch returns an error
   code instead of popping a system dialog per process. Child processes
   inherit the mode.
2. CREATE_NO_WINDOW: no console-window flashes while rendering in the
   background (the desktop app runs under pythonw).
3. MANDATORY timeouts: every call dies on its own. A hung encoder can never
   become a zombie that eats CPU for hours. Default 10 minutes.
"""
import contextlib
import subprocess
import sys

# UTF-8 everywhere, at import: any module importing proc (nearly the whole
# machine) gets a console that cannot die on Arabic/Hindi/emoji output.
# cp1252 UnicodeEncodeError killed real work repeatedly (receipt listings,
# test output, translations). errors=replace keeps bytes flowing; worst
# case shows ? instead of aborting. Children inherit UTF-8 via env below.
try:
    if getattr(sys, "stdout", None) is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if getattr(sys, "stderr", None) is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass
try:
    import os as _osIO
    _osIO.environ.setdefault("PYTHONUTF8", "1")
    _osIO.environ.setdefault("PYTHONIOENCODING", "utf-8:replace")
except Exception:  # noqa: BLE001
    pass

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
DEFAULT_TIMEOUT = 600


def silence_popups():
    try:
        import ctypes
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002)
    except Exception:  # noqa: BLE001
        pass


def silence_consoles():
    """Hide console flashes from libraries that spawn their own
    subprocesses (moviepy -> imageio-ffmpeg pops a cmd window per
    cut on Windows; ~20+ flashes per video, hundreds a night).
    Patches Popen defaults process-wide: adds STARTUPINFO /
    USESHOWWINDOW when the caller set none. Respects explicit
    startupinfo/creationflags. Idempotent, never raises."""
    try:
        import subprocess as _spC
        import sys as _sysC
        if _sysC.platform != "win32":
            return
        if getattr(_spC.Popen, "_jojo_quiet", False):
            return
        _orig_init = _spC.Popen.__init__

        def _quiet_init(self, *args, **kwargs):
            try:
                if kwargs.get("startupinfo") is None and hasattr(
                        _spC, "STARTUPINFO"):
                    _si = _spC.STARTUPINFO()
                    try:
                        _si.dwFlags |= _spC.STARTF_USESHOWWINDOW
                    except Exception:  # noqa: BLE001
                        pass
                    kwargs["startupinfo"] = _si
            except Exception:  # noqa: BLE001
                pass
            _orig_init(self, *args, **kwargs)

        _spC.Popen.__init__ = _quiet_init
        _spC.Popen._jojo_quiet = True
    except Exception:  # noqa: BLE001
        pass


def run(cmd, **kwargs):
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("text", True)
    kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
    if _NO_WINDOW:
        kwargs.setdefault("creationflags", _NO_WINDOW)
    return subprocess.run(cmd, **kwargs)


def build_google(service, version, creds, timeout=60):
    """Google API client with a socket timeout. Bare discovery.build()
    hangs forever on a dead connection (no timeout param on execute) —
    every read/query path in the machine must go through here. Uploads
    pass timeout=600 (per-chunk; a stalled chunk fails loudly into
    park+retry instead of hanging the night). Never raises out of the
    helper itself (falls back to untimed build)."""
    try:
        import googleapiclient.discovery as _gd
        try:
            import httplib2 as _hl
            _http = _hl.Http(timeout=timeout)
        except Exception:  # noqa: BLE001
            _http = None
        _kw = {"credentials": creds}
        if _http is not None:
            _kw["http"] = _http
        return _gd.build(service, version, **_kw)
    except Exception:  # noqa: BLE001
        import googleapiclient.discovery as _gd2
        return _gd2.build(service, version, credentials=creds)


def _etime_to_minutes(etime: str) -> float:
    """Read one `ps -o etime` age string and answer in minutes. Pure -- a
    Mac prints "1-02:03:04", "02:03:04" or "03:04" for the same process and
    this function can be checked from any machine. -1 means unreadable, which
    the caller treats as "young, leave it alone" rather than "kill it"."""
    try:
        s = (etime or "").strip()
        days = 0
        if "-" in s:
            d, s = s.split("-", 1)
            days = int(d)
        parts = s.split(":")
        if len(parts) == 3:
            hours, minutes, seconds = parts
        elif len(parts) == 2:
            hours, minutes, seconds = "0", parts[0], parts[1]
        else:
            return -1.0
        return (days * 1440 + int(hours) * 60 + int(minutes)
                + int(seconds) / 60.0)
    except Exception:  # noqa: BLE001
        return -1.0


def _is_our_worker(cmdline: str, base: str) -> bool:
    """Does this command line belong to a render JOJO started? Pure so the
    Mac rule can be checked on any machine.

    The old test was the literal folder name "yt_automation", which is only
    true of the factory copy: a buyer's Mac runs from ~/JOJO Studio and its
    orphans were invisible to a rule written for another folder. So the rule
    is now this copy's own folder, whatever it is called, plus the two
    markers that appear in every JOJO temp filename."""
    low = (cmdline or "").lower()
    if "ffmpeg" not in low:
        return False
    for mark in (base.lower(), ".cuts_", "jojo", "yt_automation"):
        if mark and mark in low:
            return True
    return False


def _reap_posix(max_age_min: int) -> int:
    """The macOS/Linux lane: `ps` for the list, os.kill for the hand.

    Before this, the function answered "not Windows, nothing to do" and
    returned 0. A Mac whose render was interrupted kept encoding until the
    battery died, and the studio said "Cleaned up 0 stale processes" --
    a number that looked like proof of a clean machine while the fans were
    still screaming."""
    import os
    import signal
    import subprocess as _sp
    try:
        base = os.path.dirname(os.path.abspath(__file__))
        out = _sp.run(["ps", "-axo", "pid=,etime=,command="],
                      capture_output=True, text=True, timeout=30).stdout or ""
    except Exception:  # noqa: BLE001
        return 0
    killed = 0
    me = os.getpid()
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) != 3 or not parts[0].isdigit():
            continue
        pid, age_s, cmd = int(parts[0]), parts[1], parts[2]
        if pid == me:
            continue
        if not _is_our_worker(cmd, base):
            continue
        if _etime_to_minutes(age_s) < max_age_min:
            continue
        try:
            # TERM first: an encoder that is halfway through writing a file
            # gets the chance to close it, which KILL does not.
            os.kill(pid, signal.SIGTERM)
            killed += 1
        except Exception:  # noqa: BLE001
            pass
    return killed


def reap_stale_workers(max_age_min: int = 30):
    """Kill ffmpeg processes from previous crashed runs (ours only).

    Matches only processes whose command line points inside this copy's
    folder AND that started over max_age_min ago. The currently
    rendering job is always younger, so it is never touched. Never raises.
    """
    if sys.platform != "win32":
        return _reap_posix(max_age_min)
    try:
        import os as _osW
        import subprocess as _sp
        from datetime import datetime
        _mine = _osW.path.dirname(_osW.path.abspath(__file__))
        ps = (
            "Get-CimInstance Win32_Process -Filter \"Name='ffmpeg.exe'\" | "
            "ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.CreationDate, "
            "$_.CommandLine }"
        )
        out = _sp.run(["powershell", "-NoProfile", "-Command", ps],
                      capture_output=True, text=True, timeout=60,
                      creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0)
                      ).stdout or ""
        killed = 0
        now = datetime.now().astimezone()
        for line in out.splitlines():
            parts = line.split("|", 2)
            if len(parts) != 3 or not parts[0].strip().isdigit():
                continue
            pid, created, cmdline = parts[0].strip(), parts[1].strip(), parts[2]
            if not _is_our_worker(cmdline, _mine):
                continue
            try:
                # CIM date looks like 20260913T160743.000000+0200
                stamp = created.split(".")[0]
                started = datetime.strptime(stamp, "%Y%m%dT%H%M%S")
                started = started.replace(tzinfo=now.tzinfo)
                age_min = (now - started).total_seconds() / 60
            except Exception:  # noqa: BLE001
                continue
            if age_min > max_age_min:
                try:
                    _sp.run(["taskkill", "/f", "/pid", str(pid)],
                            capture_output=True, timeout=15,
                            creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0))
                    killed += 1
                except Exception:  # noqa: BLE001
                    pass
        return killed
    except Exception:  # noqa: BLE001
        return 0


#: 0xC0000142 - transient Windows loader failure under parallel spawn.
SPAWN_CRASH = -1073741502


def open_path(target) -> tuple:
    """Ask the operating system to open a file or folder in whatever the
    owner already uses for it. Returns (ok, reason); never raises.

    Every button that opens something used to call os.startfile directly.
    That function exists only on Windows: on a Mac it raises AttributeError,
    and each caller's except-branch either swallowed it (so the Library
    rows and the Open Folder button did nothing at all, on any machine) or
    printed the error as though the file itself were broken. One answer for
    the three platforms, and a reason to show when it fails.

    No shell: the path is passed as its own argument, so a filename with
    spaces, quotes or ; in it cannot run anything."""
    try:
        import os as _O
        import subprocess as _sp
        import sys as _S
        p = str(target or "")
        if not p:
            return False, "nothing to open"
        if not _O.path.exists(p):
            return False, f"{p} is not on this disk"
        if _S.platform == "win32":
            _O.startfile(p)  # noqa: S606
        elif _S.platform == "darwin":
            _sp.Popen(["open", p])
        else:
            _sp.Popen(["xdg-open", p])
        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:160]


def open_url(url) -> tuple:
    """Ask the operating system to open a web address. Returns (ok, reason).

    open_path() cannot serve this: it refuses anything that is not on disk, and
    https://youtu.be/<id> is not. The shift record started carrying video ids
    the day the Autopilot page grew a "watch" row, and a row that opens nothing
    is the dead button this file exists to prevent -- on Mac via a handler
    lookup, on every platform without a shell.
    """
    try:
        u = str(url or "").strip()
        if not u:
            return False, "nothing to open"
        if not u.lower().startswith(("http://", "https://")):
            return False, "not a web address"
        if "://" not in u or "\n" in u or "\r" in u:
            return False, "not a web address"
        import webbrowser
        if webbrowser.open(u):
            return True, ""
        return False, ("no browser is registered on this machine; the link is "
                       f"{u}")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:160]


def _state_root():
    import os as _O
    from pathlib import Path as _P
    return _P(_O.environ.get("JOJO_STATE_DIR") or _P(__file__).resolve().parent / "output")


def _lock_dir():
    _d = _state_root() / ".run_lock.d"
    _d.parent.mkdir(parents=True, exist_ok=True)
    return _d


def _clip_lock_dir():
    return _state_root() / "clips" / ".clip_lock.d"


def _lock_info():
    """(pid, timestamp, source) of the current holder, or (0, 0, '').
    Never raises."""
    try:
        import json as _J
        _f = _lock_dir() / "info.json"
        _d = _J.loads(_f.read_text(encoding="utf-8") or "{}")
        return (int(_d.get("pid") or 0), float(_d.get("t") or 0),
                str(_d.get("source") or ""))
    except Exception:  # noqa: BLE001
        return 0, 0.0, ""


def _pid_alive(pid: int) -> bool:
    """OS-level liveness: a handle probe on Windows, signal 0 on
    macOS/Linux. Probe failure on a platform we do not know = assume alive
    (fail closed, never double-render). Never raises.

    Why the branch matters: this used to be windll-only, and its handler
    answered "assume alive" for any exception. On a Mac ctypes.windll does
    not exist, so every holder looked immortal -- a crashed render left its
    .run_lock.d behind and the studio refused to make a single video for the
    next fifteen minutes, on a machine that had nothing running at all."""
    try:
        import os as _O
        if pid <= 0:
            return False
        if _O.name == "nt":
            import ctypes as _ct
            _h = _ct.windll.kernel32.OpenProcess(0x1000, False, pid)
            _alive = bool(_h)
            if _h:
                _ct.windll.kernel32.CloseHandle(_h)
            return _alive
        # POSIX: kill(pid, 0) asks "is this process here" without touching it.
        try:
            _O.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # it exists, it is just somebody else's
    except Exception:  # noqa: BLE001
        return True


@contextlib.contextmanager
def _claim_guard():
    import os as _O
    handle = (_state_root() / ".run_lock.guard").open("a+b")
    try:
        if _O.name == "nt":
            import msvcrt as _M
            handle.seek(0)
            if handle.read(1) == b"":
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            _M.locking(handle.fileno(), _M.LK_NBLCK, 1)
        else:
            import fcntl as _F
            _F.flock(handle.fileno(), _F.LOCK_EX | _F.LOCK_NB)
        yield
    finally:
        try:
            if _O.name == "nt":
                import msvcrt as _M
                handle.seek(0)
                _M.locking(handle.fileno(), _M.LK_UNLCK, 1)
            else:
                import fcntl as _F
                _F.flock(handle.fileno(), _F.LOCK_UN)
        except Exception:  # noqa: BLE001
            pass
        handle.close()


def _write_lock_info(pid, timestamp, source):
    import json as _J
    import os as _O
    import uuid as _U
    path = _lock_dir() / "info.json"
    temporary = path.with_name(f".info.{_O.getpid()}.{_U.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            _J.dump({"pid": pid, "t": timestamp, "source": str(source)[:60]}, stream)
            stream.flush()
            _O.fsync(stream.fileno())
        _O.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def try_claim_run(source: str = "jojo") -> tuple:
    """Claim the render lock, reclaiming only a verifiably dead holder."""
    try:
        import os as _O
        import shutil as _Sh
        import time as _T
        _d = _lock_dir()
        with _claim_guard():
            if _clip_lock_dir().exists():
                return False, "clipping"
            try:
                _d.mkdir()
            except FileExistsError:
                _pid, _ts, _src = _lock_info()
                if _pid <= 0 or _ts <= 0:
                    return False, "render lock ownership is unknown"
                if _pid == _O.getpid():
                    return True, ""
                if _pid_alive(_pid):
                    return False, (_src or "unknown")
                _Sh.rmtree(str(_d))
                try:
                    _d.mkdir()
                except FileExistsError:
                    return False, "render lock is changing hands"
            except Exception:  # noqa: BLE001
                return False, "render lock is unavailable"
            try:
                _write_lock_info(_O.getpid(), _T.time(), source)
            except Exception:  # noqa: BLE001
                _Sh.rmtree(str(_d), ignore_errors=True)
                return False, "render lock could not be recorded"
            if _clip_lock_dir().exists():
                _Sh.rmtree(str(_d), ignore_errors=True)
                return False, "clipping"
            return True, ""
    except Exception:  # noqa: BLE001
        return False, "render lock is unavailable"


def release_run() -> None:
    """Release only a valid lock owned by this process."""
    try:
        import os as _O
        import shutil as _Sh
        _d = _lock_dir()
        with _claim_guard():
            _pid, _ts, _src = _lock_info()
            if _pid > 0 and _pid == _O.getpid():
                _Sh.rmtree(str(_d), ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass


def touch_run() -> None:
    """Atomically refresh a valid lock owned by this process."""
    try:
        import os as _O
        import time as _T
        _pid, _ts, _src = _lock_info()
        if _pid > 0 and _pid == _O.getpid():
            _write_lock_info(_pid, _T.time(), _src)
    except Exception:  # noqa: BLE001
        pass


def locked() -> tuple:
    """Report live or unreadable locks as held; never delete lock state."""
    try:
        _d = _lock_dir()
        if not _d.is_dir():
            return False, ""
        with _claim_guard():
            _pid, _ts, _src = _lock_info()
            if _pid <= 0 or _ts <= 0:
                return True, "ownership unknown"
            if _pid_alive(_pid):
                return True, (_src or "unknown")
            return False, ""
    except Exception:  # noqa: BLE001
        return True, "lock state unavailable"


def busy_elsewhere() -> tuple:
    """(True, holder) only when ANOTHER live process owns the render lock.

    This is the free peek, meant to be asked before a shift spends anything.
    ``try_claim_run`` cannot be used there because it takes ownership as a side
    effect, and ``locked()`` cannot be used because it counts this process's own
    lock as busy -- the pipeline re-enters itself, and a GUI press that already
    holds the lock would refuse its own rerender. An unreadable or unknown
    holder answers busy, the same way ``locked`` does: a render is too expensive
    to double-book on a guess. Never deletes lock state, never raises.
    """
    try:
        import os as _O
        _d = _lock_dir()
        if not _d.is_dir():
            return False, ""
        with _claim_guard():
            _pid, _ts, _src = _lock_info()
            if _pid > 0 and _pid == _O.getpid():
                return False, ""
            if _pid <= 0 or _ts <= 0:
                return True, "render lock ownership is unknown"
            if _pid_alive(_pid):
                return True, (_src or "unknown")
            return False, ""
    except Exception:  # noqa: BLE001
        return True, "render lock state unavailable"


def build_stamp() -> dict:
    """Sale-hygiene boot version: master SHA + commit date + age days.
    The buyer never runs stale blind: >7d-stale callers warn (and the
    desktop boot banner refuses calm). Never raises."""
    _out = {"sha": "unknown", "date": "", "age_d": -1, "stale": False}
    try:
        import datetime as _dtB
        import os as _oB
        _git = "git"
        _pg = (r"C:\Users\youssef\AppData\Local\Temp\opencode\pgit"
               r"\bin\git.exe")
        if _oB.path.exists(_pg):
            _git = _pg
        _r = run([_git, "log", "-1", "--format=%H|%ci"],
                 timeout=15,
                 cwd=str(_oB.path.dirname(_oB.path.abspath(__file__))))
        _line = ((_r.stdout or "").strip().splitlines() or [""])[0]
        if "|" in _line:
            _sha, _ci = _line.split("|", 1)
            _out["sha"] = _sha[:12]
            _out["date"] = _ci[:10]
            try:
                _cd = _dtB.datetime.fromisoformat(
                    _ci[:19]).replace(tzinfo=None)
                _out["age_d"] = int((
                    _dtB.datetime.now() - _cd).total_seconds() // 86400)
                _out["stale"] = bool(_out["age_d"] > 7)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    return _out


# ────────────────────────────────────────────────────────────────
# Conservative Resource Mode — JOJO never starves the host.
# ────────────────────────────────────────────────────────────────
import os as _osR
import sys as _sysR

# Configurable limits (env-overridable)
_MAX_CPU_PERCENT = int(_osR.getenv("JOJO_MAX_CPU", "50"))      # % of one core
_MAX_MEMORY_MB = int(_osR.getenv("JOJO_MAX_MEM_MB", "2048"))   # hard cap
_BATCH_LIMIT = int(_osR.getenv("JOJO_BATCH_LIMIT", "4"))       # videos per cycle
_RENDER_TIMEOUT_SEC = int(_osR.getenv("JOJO_RENDER_TIMEOUT", "600"))  # 10 min default

#: How long the keyboard has to be quiet before a render stops yielding.
#: Below it, the owner is on the machine and JOJO steps behind their windows.
#: Above it nobody is using the box and the yield only buys latency.
IDLE_YIELD_S = int(_osR.getenv("JOJO_IDLE_YIELD_S", "90"))


def system_idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input; -1 when unknowable.

    -1 is "no reading", which is not "idle": an unreadable machine keeps the
    yield, because the promise of conservative mode is that JOJO never starves
    the host. Never raises.
    """
    try:
        import ctypes as _ctI
        from ctypes import wintypes as _wtI

        class _LASTINPUTINFO(_ctI.Structure):
            _fields_ = [("cbSize", _wtI.UINT), ("dwTime", _wtI.DWORD)]

        _u32 = _ctI.WinDLL("user32", use_last_error=True)
        _k32I = _ctI.WinDLL("kernel32", use_last_error=True)
        _info = _LASTINPUTINFO()
        _info.cbSize = _ctI.sizeof(_info)
        if not _u32.GetLastInputInfo(_ctI.byref(_info)):
            return -1.0
        return max(0.0, (_k32I.GetTickCount() - _info.dwTime) / 1000.0)
    except Exception:  # noqa: BLE001
        return -1.0


#: Module attribute, not a call: the branch tests below need to hand the
#: priority rule a reading the owner's keyboard did not produce.
_idle_reader = system_idle_seconds


def set_cpu_limit(percent: int = None) -> str:
    """Yield this process's CPU to the owner's other apps.

    The old code created a Windows job object with
    JOB_OBJECT_LIMIT_JOB_TIME (0x00000004) and a budget of pct*10000
    100ns units -- 0.05 seconds at the default 50. That flag is not a
    percentage cap, it is a total CPU-time budget, and a job that
    exhausts it is TERMINATED. Measured live 2026-11-03: the assignment
    silently fails here (IsProcessInJob False before and after, and a
    6 s CPU burn completed), so the "CPU<=50%" line in the log was
    describing nothing -- but on a machine where the assignment SUCCEEDS
    it would kill the first ffmpeg of every render 0.05 s in.

    So: no kill switch. Priority class is the mechanism that actually
    means "never starve the host". It reads the keyboard: the yield only
    means something while a person is using the box. Measured 2026-12-16 --
    the old code stepped BELOW_NORMAL unconditionally and the docstring
    claimed it "keeps full speed when the laptop is idle", which nothing in
    the file did: an unattended 00:30 autopilot render was losing CPU to
    whatever else was awake, on a machine with nobody on it, and the owner's
    complaint was 40 minutes per video. Now: input within IDLE_YIELD_S keeps
    the yield, a quiet machine renders at NORMAL.
    Returns "below_normal", "normal-idle" or "unavailable"; never raises.
    """
    if _sysR.platform != "win32":
        return "unavailable"
    try:
        import ctypes as _ct
        from ctypes import wintypes as _wt
        _k32 = _ct.WinDLL("kernel32", use_last_error=True)
        # Typed explicitly: with the default c_int return for
        # GetCurrentProcess the pseudo-handle arrives truncated on x64 and
        # SetPriorityClass fails (measured live 2026-11-03 -- the untyped
        # call returns 0, the typed one returns 1 and the class really
        # changes).
        _k32.GetCurrentProcess.restype = _wt.HANDLE
        _k32.SetPriorityClass.argtypes = [_wt.HANDLE, _wt.DWORD]
        _k32.SetPriorityClass.restype = _wt.BOOL
        _idle = _idle_reader()
        _cls, _name = 0x00004000, "below_normal"
        # max(1, ...): a machine that cannot read its keyboard returns -1, and
        # no environment value may be able to promote that into "idle".
        if _idle >= max(1, IDLE_YIELD_S):
            _cls, _name = 0x00000040, "normal-idle"
        if _k32.SetPriorityClass(_k32.GetCurrentProcess(), _cls):
            return _name
    except Exception:  # noqa: BLE001
        pass
    return "unavailable"

def set_memory_limit(mb: int = None) -> str:
    """Hard memory cap via Job Object (Windows).

    Returns "capped" only when the process really landed in the job --
    measured 2026-11-03 on the owner's laptop the assignment silently
    fails, so the cap has never applied here and the old unconditional
    `MEM<=2048MB` log line was a claim, not a fact. The failing
    assignment is left failing on purpose: making it succeed would put a
    real 2GB ceiling under every ffmpeg child on machines where today it
    has none, and that needs its own render test before it ships.
    """
    if _sysR.platform != "win32":
        return "unavailable"
    try:
        import ctypes as _ct
        from ctypes import wintypes as _wtM
        _mb = mb if mb is not None else _MAX_MEMORY_MB
        _bytes = _mb * 1024 * 1024
        _h = _ct.windll.kernel32.CreateJobObjectW(None, None)
        if not _h:
            return "unavailable"
        _info = _ct.wintypes.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        _info.BasicLimitInformation.LimitFlags = 0x00000200  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        _info.ProcessMemoryLimit = _bytes
        _ct.windll.kernel32.SetInformationJobObject(
            _h, 9, _ct.byref(_info), _ct.sizeof(_info))  # JobObjectExtendedLimitInformation
        # Untyped on purpose (the truncation that makes this call fail on
        # x64 is what keeps the cap from ever binding here; correcting it
        # would drop a real 2GB ceiling on every ffmpeg child without a
        # render test first). The result is MEASURED rather than assumed.
        _ct.windll.kernel32.AssignProcessToJobObject(
            _h, _ct.windll.kernel32.GetCurrentProcess())
        _k32 = _ct.WinDLL("kernel32", use_last_error=True)
        _k32.GetCurrentProcess.restype = _wtM.HANDLE
        _k32.IsProcessInJob.argtypes = [_wtM.HANDLE, _wtM.HANDLE,
                                        _ct.POINTER(_wtM.BOOL)]
        _in = _wtM.BOOL()
        _k32.IsProcessInJob(_k32.GetCurrentProcess(), None, _ct.byref(_in))
        # The handle was created and never closed: every call leaked one.
        _ct.windll.kernel32.CloseHandle(_h)
        return "capped" if _in.value else "unavailable"
    except Exception:
        return "unavailable"

def conservative_mode(cpu_pct: int = None, mem_mb: int = None, batch_limit: int = None) -> dict:
    """Enter conservative mode: set limits, return effective config.

    cpu_pct is accepted for call-site compatibility but no longer buys a
    percentage cap -- see set_cpu_limit for why the old one was a kill
    switch that never fired here. The log line must say what the code
    actually does.
    """
    _cpu = set_cpu_limit(cpu_pct)
    _mem = set_memory_limit(mem_mb)
    _batch = batch_limit if batch_limit is not None else _BATCH_LIMIT
    return {
        "cpu_pct": cpu_pct or _MAX_CPU_PERCENT,
        "cpu_mode": _cpu,
        "mem_mb": mem_mb or _MAX_MEMORY_MB,
        "mem_mode": _mem,
        "batch_limit": _batch,
        "render_timeout": _RENDER_TIMEOUT_SEC,
    }

def batch_slicer(items: list, limit: int = None) -> list:
    """Return first N items respecting conservative batch limit."""
    _lim = limit if limit is not None else _BATCH_LIMIT
    return items[:max(1, _lim)]

def render_timeout() -> int:
    return _RENDER_TIMEOUT_SEC

def hold_awake() -> str:
    """Ask the box not to sleep while a hand is working. Returns one word.

    An unattended night that renders four videos and loses the fifth to a
    machine that slept at 03:00 delivered nothing: the run lock healed in the
    morning, the queue waited, and the log said "active". The request belongs to
    this process, so it dies with the run: no power plan is touched and nothing
    about the owner's settings survives it. Display sleep is left alone -- the
    render does not need a lit screen.
    """
    if sys.platform != "win32":
        return "not-windows"
    try:
        import ctypes as _ct
        _ES_CONTINUOUS, _ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        if _ct.windll.kernel32.SetThreadExecutionState(
                _ES_CONTINUOUS | _ES_SYSTEM_REQUIRED):
            return "held"
        return "refused"
    except Exception:  # noqa: BLE001
        return "unavailable"
