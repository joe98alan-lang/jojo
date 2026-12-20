"""Mac guard: the two locks must actually lock, and actually expire, on macOS.

Both bugs are the same shape -- code that only works on Windows, wrapped in a
handler that assumes success:

  safe_state._file_locked  imported msvcrt unconditionally. On a Mac that
      import raises, the handler answered "assume we hold it", and every
      ledger write believed it was exclusive while holding nothing: two
      processes quietly deleted each other's lessons.

  proc._pid_alive          probed liveness with ctypes.windll. On a Mac that
      does not exist, the handler answered "assume alive", so a crashed
      render's lock never died and the studio refused to make a single video
      for fifteen minutes with nothing running.

The Mac branches cannot be run from Windows (fcntl does not exist here), so
each is proven two ways: the Windows behaviour is measured for real, and the
platform branch is driven with a fake os so the code is forced down the POSIX
path in front of us.

Works in any copy -- factory, portable, buyer folder. No keys, no network, no
D: drive.
"""
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

FAILS = []


def check(name, cond, got=""):
    if cond:
        print(f"  [ok] {name}")
    else:
        print(f"  FAIL {name}" + (f" -> {got}" if got else ""))
        FAILS.append(name)


def posix_ledger_lock():
    """Force safe_state down the POSIX locking path and see what it grabs."""
    import types
    import safe_state as ss
    real_os_name = os.name
    calls = []
    fake_fcntl = types.ModuleType("fcntl")
    # The real numbers, so the test checks the request, not just the call.
    fake_fcntl.LOCK_EX = 2
    fake_fcntl.LOCK_NB = 4
    fake_fcntl.LOCK_UN = 8

    class _Busy(OSError):
        pass

    def _flock(fd, how):
        calls.append((fd, how))
        if getattr(_flock, "busy", False):
            raise _Busy("somebody else holds it")

    fake_fcntl.flock = _flock
    sys.modules["fcntl"] = fake_fcntl
    fh = None
    try:
        os.name = "posix"
        fh = open(tempfile.mkstemp()[1], "a+b")
        check("on a Mac the ledger reaches for fcntl, not msvcrt",
              ss._lock_try(fh) is True and len(calls) == 1, str(calls))
        check("the grab it asks for is exclusive AND non-blocking "
              "(a blocking lock would freeze the UI instead of timing out)",
              calls and calls[-1][1] == fake_fcntl.LOCK_EX | fake_fcntl.LOCK_NB,
              str(calls[-1:]))
        _flock.busy = True
        blocked = False
        try:
            ss._lock_try(fh)
        except OSError:
            blocked = True
        finally:
            _flock.busy = False
        check("a Mac lock that is taken reads as BUSY, so the retry loop "
              "waits instead of walking in unlocked", blocked)
        ss._lock_release(fh)
        check("and it is released through the same primitive",
              len(calls) >= 2 and calls[-1][1] == fake_fcntl.LOCK_UN,
              str(calls[-1:]))
    finally:
        if fh:
            fh.close()
        os.name = real_os_name
        sys.modules.pop("fcntl", None)


def posix_pid_probe():
    """Force proc._pid_alive down the POSIX path."""
    import types
    import proc
    real_os_name, real_kill, real_ctypes = os.name, os.kill, sys.modules.get(
        "ctypes")
    seen = []
    # A ctypes with no windll at all: if the code tried the Windows probe
    # anyway, it would fall into its own "assume alive" handler and answer
    # True for a pid we said is dead -- which is exactly the bug.
    broken_ctypes = types.ModuleType("ctypes")
    broken_ctypes.windll = None
    try:
        os.name = "posix"
        sys.modules["ctypes"] = broken_ctypes

        def _kill(pid, sig):
            seen.append((pid, sig))
            if pid == 4242:
                raise ProcessLookupError()
            if pid == 4343:
                raise PermissionError()

        os.kill = _kill
        check("a Mac asks the OS whether the holder is alive, with signal 0",
              proc._pid_alive(1234) is True and bool(seen) and
              seen[-1][1] == 0, str(seen[-1:]))
        check("a holder that is gone reads as GONE, so a crashed render "
              "cannot block the next one", proc._pid_alive(4242) is False)
        check("somebody else's live process reads as live, not as free",
              proc._pid_alive(4343) is True)
        check("pid 0 is never treated as a holder",
              proc._pid_alive(0) is False)
    finally:
        os.name = real_os_name
        os.kill = real_kill
        if real_ctypes is not None:
            sys.modules["ctypes"] = real_ctypes
        else:
            sys.modules.pop("ctypes", None)


def windows_lock_is_real():
    """The same primitive must still block on the machine that ships this."""
    import safe_state as ss
    if os.name != "nt":
        print("  [skip] not Windows; the child-process lock test is the "
              "Windows half")
        return
    d = tempfile.mkdtemp()
    p = os.path.join(d, "ledger.jsonl")
    child = (
        "import sys, time\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import safe_state as ss\n"
        "with ss._file_locked(sys.argv[2], timeout_s=2.0) as held:\n"
        "    print('HELD', held, flush=True)\n"
        "    time.sleep(2.5)\n"
    )
    c = subprocess.Popen([sys.executable, "-c", child, str(BASE), p],
                         stdout=subprocess.PIPE, text=True,
                         creationflags=0x08000000)
    line = c.stdout.readline().strip()
    time.sleep(0.3)
    t0 = time.time()
    with ss._file_locked(p, timeout_s=6.0) as held:
        waited = time.time() - t0
    c.wait(timeout=20)
    check("the ledger lock keeps a second process out for real",
          line.startswith("HELD") and waited > 0.5,
          f"child={line!r} waited={waited:.2f}s")
    t0 = time.time()
    with ss._file_locked(p, timeout_s=2.0):
        pass
    check("and hands it straight back when nothing holds it",
          time.time() - t0 < 0.5, f"{time.time() - t0:.2f}s")


def stale_run_lock_is_reclaimed():
    """A lock whose holder is dead must not own the studio.

    Runs against a throwaway lock directory: this test removes lock
    directories, and pointing it at the real output/.run_lock.d would let a
    test run steal a lock from a render that happens to be going on.
    """
    import json
    import shutil
    import proc
    sandbox = Path(tempfile.mkdtemp()) / ".run_lock.d"
    real_dir, real_alive = proc._lock_dir, proc._pid_alive
    # Whatever the real studio lock looks like before we start, it must look
    # exactly like that when we finish -- a guard test that steals a live
    # render's lock is worse than no guard test.
    before = (proc._lock_dir().exists(),) + proc._lock_info()
    try:
        proc._lock_dir = lambda: (sandbox.mkdir(parents=True,
                                               exist_ok=True) or sandbox)
        sandbox.mkdir(parents=True, exist_ok=True)
        (sandbox / "info.json").write_text(json.dumps(
            {"pid": 999999, "t": time.time() - 30,
             "source": "crashed-render"}), encoding="utf-8")
        ok, holder = proc.try_claim_run("guard-test")
        check("a render lock left by a dead process is taken back at once",
              ok is True, f"ok={ok} holder={holder!r}")
        # And a holder that IS alive still keeps its claim.
        shutil.rmtree(str(sandbox), ignore_errors=True)
        sandbox.mkdir()
        (sandbox / "info.json").write_text(json.dumps(
            {"pid": os.getpid() + 7, "t": time.time() - 5,
             "source": "live-render"}), encoding="utf-8")
        proc._pid_alive = lambda pid: True
        ok2, holder2 = proc.try_claim_run("guard-test-2")
        check("a live holder is still refused (no double render)",
              ok2 is False and holder2 == "live-render",
              f"ok={ok2} holder={holder2!r}")
        proc._pid_alive = lambda pid: True
        proc.release_run()
        check("a process that does not own the lock cannot delete it",
              sandbox.exists(), "release_run() removed somebody else's lock")
    finally:
        proc._lock_dir = real_dir
        proc._pid_alive = real_alive
        shutil.rmtree(str(sandbox.parent), ignore_errors=True)
    after = (proc._lock_dir().exists(),) + proc._lock_info()
    check("the studio's real lock folder is exactly as this test found it",
          after == before, f"before={before} after={after}")


def open_the_file_lanes():
    """proc.open_path: the one way the interface opens anything.

    os.startfile is Windows-only. Every button that used it directly became
    a dead click on a Mac (the Library rows swallowed the error outright),
    so all of them now go through a helper with a platform branch. Proven
    here without opening a single window on the owner's desktop.
    """
    import types
    import proc
    ok, why = proc.open_path("")
    check("nothing to open is answered, not raised",
          ok is False and "nothing" in why, f"{ok} {why!r}")
    ok2, why2 = proc.open_path(str(BASE / "no_such_video_xyz.mp4"))
    check("a file that is not on the disk says so",
          ok2 is False and "not on this disk" in why2, f"{ok2} {why2!r}")

    real_platform, real_popen = sys.platform, subprocess.Popen
    seen = []
    try:
        sys.platform = "darwin"
        subprocess.Popen = lambda cmd, **kw: seen.append(cmd)
        # a path that exists on THIS machine, so only the branch differs
        victim = str(BASE / "test_mac_readiness.py")
        okm, whym = proc.open_path(victim)
        check("on macOS the folder/file opens with `open`",
              okm is True and seen and seen[-1][0] == "open", str(seen[-1:]))
        check("and the path travels as its own argument, never through a "
              "shell (a filename with ; cannot run anything)",
              seen and len(seen[-1]) == 2 and seen[-1][1] == victim,
              str(seen[-1:]))
        seen.clear()
        sys.platform = "linux"
        proc.open_path(victim)
        check("on Linux it is xdg-open",
              seen and seen[-1][0] == "xdg-open", str(seen[-1:]))
    finally:
        sys.platform = real_platform
        subprocess.Popen = real_popen

    ui = [(BASE / "app_qt.py").read_text(encoding="utf-8", errors="replace"),
          (BASE / "controller_qt.py").read_text(encoding="utf-8",
                                                 errors="replace"),
          (BASE / "app.py").read_text(encoding="utf-8", errors="replace")]
    check("no interface file reaches for the Windows-only opener any more",
          not any("os.startfile" in t for t in ui),
          "an os.startfile call is still wired into a page")


def mac_font_stack():
    """theme._families(): the names the interface is drawn with.

    Segoe UI and Consolas were the answer on every platform. Qt does not
    warn about a font it cannot find -- it substitutes quietly -- so the Mac
    copy shipped a look nobody had chosen."""
    import theme
    real = sys.platform
    try:
        sys.platform = "darwin"
        fam, mono = theme._families()
        check("a Mac is given faces that exist on a Mac",
              "Segoe" not in fam and "Consolas" not in mono, f"{fam} / {mono}")
        check("and the pair is a text face plus a mono face, not one twice",
              bool(fam) and bool(mono) and fam != mono, f"{fam} / {mono}")
        sys.platform = "win32"
        check("Windows still gets Segoe UI and Consolas, unchanged",
              theme._families() == ("Segoe UI", "Consolas"),
              str(theme._families()))
        sys.platform = "linux"
        lf, lm = theme._families()
        check("Linux is not handed a Windows name either",
              "Segoe" not in lf and "Consolas" not in lm, f"{lf} / {lm}")
    finally:
        sys.platform = real
    check("this machine's real interface font is a name its OS knows",
          theme.FONT_FAMILY == theme._families()[0],
          f"module says {theme.FONT_FAMILY!r}, this OS wants "
          f"{theme._families()[0]!r}")


def mac_notification_bell():
    """controller_qt.notify: the bell that says a video is ready.

    The Qt interface (the one a Mac actually runs) used to try plyer once
    and swallow the failure. plyer's macOS backend needs pyobjus or
    terminal-notifier; without one of them the owner simply never heard that
    a render finished, and nothing recorded that the bell went unrung.
    Stubbed here so no notification is actually posted and nothing is
    written into this copy's error log."""
    import controller_qt as C
    import subprocess
    real_run, real_plat = subprocess.run, sys.platform
    seen = []

    class _R:
        returncode = 0

    def fake_ok(cmd, **kw):
        seen.append((cmd[0], " ".join(str(c) for c in cmd[1:])))
        return _R()

    try:
        subprocess.run = fake_ok
        sys.platform = "darwin"
        rang = C.notify("JOJO Studio: videos ready", "2 video(s) finished.")
        check("a Mac bell goes through osascript",
              rang is True and seen and seen[-1][0] == "osascript",
              str(seen[-1:]))
        check("and the words he sees are actually in the command",
              seen and "videos ready" in seen[-1][1] and
              "2 video(s) finished" in seen[-1][1], str(seen[-1:]))
        seen.clear()
        sys.platform = "linux"
        check("Linux reaches for notify-send",
              C.notify("t", "m") is True and seen and
              seen[-1][0] == "notify-send", str(seen[-1:]))
    finally:
        subprocess.run = real_run
        sys.platform = real_plat

    # The failure lane must be RECORDED, and must not write into this copy's
    # real ledger while doing so.
    import safe_state as ss
    real_append, real_run2 = ss.append_jsonl, subprocess.run

    rows = []
    ss.append_jsonl = lambda path, obj, bound=0: rows.append((path, obj)) or True

    class _Failed:
        returncode = 1

    def fake_fail(cmd, **kw):
        return _Failed()

    try:
        subprocess.run = fake_fail
        sys.platform = "aix-not-a-desk"
        rang2 = C.notify("JOJO Studio: videos ready", "finished")
    finally:
        ss.append_jsonl = real_append
        subprocess.run = real_run2
        sys.platform = real_plat
    check("when no bell can ring, the answer is False, not silence",
          rang2 is False, repr(rang2))
    check("and the unrung bell is written to the error log like every other "
          "failure (never into this test's own copy of it)",
          rows and rows[-1][1].get("bell") == "unrung", str(rows[-1:]))


def mac_caption_face():
    """video_engine._ass_font_decision: the name burned into every caption.

    The .ass style asks for a font by NAME and libass finds it -- or does not,
    and substitutes silently. The old rule was: ask fontconfig for Impact, and
    if the answer is not Impact say "Helvetica". Two holes. A Mac without
    fontconfig installed (no Homebrew, or a brew install that stopped early)
    raised, the handler answered "Impact" -- a face no Mac has -- and every
    caption was burned in whatever libass felt like, video to video. And on a
    Mac that does have fontconfig, "Helvetica" threw away the one face this
    copy actually ships and installs: Anton, the free stand-in for Impact that
    the thumbnails and the Setup script both use.

    The decision is a pure function, so a Mac's answer can be read from
    inside a Windows test instead of guessed at.
    """
    import video_engine as ve
    check("Windows keeps Impact, the face every video here was built with",
          ve._ass_font_decision("win32", False, False) == "Impact")
    check("Windows keeps it even when fontconfig is missing (no change, no "
          "silent restyle of a working machine)",
          ve._ass_font_decision("win32", True, True) == "Impact")
    check("a Mac with the shipped Anton installs Anton, not a mystery face",
          ve._ass_font_decision("darwin", False, True) == "Anton",
          ve._ass_font_decision("darwin", False, True))
    check("and a Mac with no Anton at all falls to a face it guarantees",
          ve._ass_font_decision("darwin", False, False) == "Helvetica Neue")
    check("Linux is not handed a Mac name",
          ve._ass_font_decision("linux", False, False) == "DejaVu Sans")
    check("the Windows path never returns a Mac face",
          all(ve._ass_font_decision("win32", f, a) == "Impact"
              for f in (True, False) for a in (True, False)))
    # The bundled file the decision leans on must actually exist here, or the
    # Mac copy is being judged on a promise nobody checked.
    bundled = BASE / "assets" / "fonts" / "Anton-Regular.ttf"
    check("this copy really carries the face it names",
          bundled.exists(), str(bundled))
    # And the shipped .ass must ask for the name the decision chose, not a
    # hard-coded Impact: that is the whole difference between a rule and a
    # comment.
    import re as _re
    src = (BASE / "video_engine.py").read_text(encoding="utf-8",
                                              errors="replace")
    style_lines = [ln for ln in src.splitlines() if "Style: JOJO" in ln]
    check("every caption style asks for the decided face",
          bool(style_lines) and all("_ass_font()" in ln for ln in style_lines),
          style_lines[:1])
    check("no style line still hard-codes Impact",
          not _re.search(r"Style:\s*JOJO\w*[,，]Impact", src),
          [ln for ln in src.splitlines() if "Style: JOJO" in ln][:1])


def mac_autopilot_scheduler():
    """launcher._install_autopilot_mac: the crew that works while he sleeps.

    Autopilot used to hand the Mac the Windows task scheduler (schtasks). That
    program does not exist there, so every job in the table raised, the
    owner saw a Windows error code on a Mac, and the ship / daily / heal /
    outcomes / pulse loop never ran again without him noticing for days.

    A Mac has its own scheduler (launchd, driven by launchctl). Its lanes are
    driven here from inside Windows with a temporary home folder and a stubbed
    subprocess, so nothing is installed and no real schedule is claimed.
    """
    import contextlib
    import plistlib
    import launcher as L
    import subprocess
    real_run = subprocess.run
    real_base, real_py = L.BASE, L._mac_python
    tmp = Path(tempfile.mkdtemp(prefix="jojo_launchd_"))
    agents = tmp / "home" / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    L.BASE = tmp / "repo"
    L.BASE.mkdir()
    L._mac_python = lambda: "/opt/homebrew/bin/python3"
    old_home = os.environ.get("HOME"), os.environ.get("USERPROFILE")
    os.environ["HOME"] = str(tmp / "home")
    os.environ["USERPROFILE"] = os.environ["HOME"]

    def run(lane):
        class _R:
            pass

        def fake(cmd, *a, **k):
            if lane == "absent":
                raise FileNotFoundError(2, "The system cannot find the file specified")
            rc = {"new": 0, "old": 0 if cmd[1] == "load" else 1,
                  "refused": 1}[lane]
            r = _R()
            r.returncode, r.stdout = rc, ""
            r.stderr = "" if rc == 0 else "Bootstrap failed: 5"
            return r
        subprocess.run = fake
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                L._install_autopilot_mac()
        finally:
            subprocess.run = real_run
        return buf.getvalue()

    try:
        # Every count below is read from the job table, not typed in. This
        # test used to insist on "four jobs", which is a number that changes
        # the day a job is added -- and a test that fails for a job being
        # added teaches the owner nothing about a job being missing.
        _n = len(L._AUTOPILOT_JOBS)
        _labels = sorted(_j[0] for _j in L._AUTOPILOT_JOBS)
        out1 = run("absent")
        check("when launchctl is not on the machine, every job in the "
              "table says so",
              out1.count("NOT scheduled (launchctl did not answer") == _n,
              out1[:200])
        check("and no crash escapes into the studio",
              "Traceback" not in out1 and "Autopilot did not register" in out1)
        check("each one still gets the exact command to paste",
              out1.count('launchctl bootstrap gui/') == _n, out1[:200])

        out2 = run("new")
        check("a current macOS books every job the table holds",
              out2.count("  scheduled ") == _n, out2[:200])
        check("and names the clock for each",
              "every day at 09:00" in out2 and "every hour at :05" in out2)
        check("it warns that a closed lid stops the crew",
              "has to be awake" in out2, out2[-300:])
        check("and tells him how to undo it",
              "launchctl bootout gui/" in out2)

        out4 = run("refused")
        check("when launchd refuses, nothing is claimed as scheduled",
              "  scheduled " not in out4
              and out4.count("NOT scheduled") == _n)
        check("the older-Mac command it offers is a real command",
              out4.count('launchctl load -w "') == _n
              and "load -w gui/" not in out4,
              [ln for ln in out4.splitlines() if "by hand" in ln][:1])

        files = sorted(agents.glob("*.plist"))
        check("every job in the table gets a file, whatever launchctl "
              "answered",
              [f.stem.split(".")[-1] for f in files] == _labels,
              str([f.name for f in files]))
        # The one line that makes this the P4 guard instead of a count: the
        # supervisor was scheduled on Windows and invisible on macOS for its
        # whole life because the two schedulers read two lists.
        check("the healer is booked on the Mac too, not just on Windows",
              "heal" in _labels
              and any("main.py" in str(plistlib.load(
                  open(_f, "rb"))["ProgramArguments"])
                  for _f in files if _f.stem.endswith("heal")),
              str(_labels))
        if files:
            body = plistlib.load(open(files[-1], "rb"))
            check("the ship job runs this copy's launcher, not a saved path",
                  body["ProgramArguments"][1].replace("\\", "/").endswith(
                      "/launcher.py") and body["ProgramArguments"][2] == "--ship-one",
                  str(body["ProgramArguments"]))
            check("its output is written down where the morning can read it",
                  body["StandardOutPath"].replace("\\", "/").endswith(
                      "output/.autopilot_ship.out.log"), body["StandardOutPath"])
            check("a wake-up does not fire a second crew on an open laptop",
                  body["RunAtLoad"] is False, str(body["RunAtLoad"]))
            check("the daily job keeps the hour it was given",
                  plistlib.load(open(files[0], "rb"))["StartCalendarInterval"] ==
                  {"Hour": 8, "Minute": 0})
            hourly = [f for f in files if f.stem.endswith("pulse")][0]
            check("the hourly job asks for minutes only",
                  plistlib.load(open(hourly, "rb"))["StartCalendarInterval"] ==
                  {"Minute": 5})
            env = body.get("EnvironmentVariables") or {}
            check("the night crew is told where Homebrew's ffmpeg lives "
                  "(launchd gives a job almost no PATH, and 'ffmpeg not found' "
                  "reads like a broken video, not a missing folder)",
                  "/opt/homebrew/bin" in (env.get("PATH") or ""), str(env)[:120])
    finally:
        L.BASE, L._mac_python = real_base, real_py
        os.environ["HOME"], os.environ["USERPROFILE"] = old_home
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def mac_orphan_reap():
    """proc.reap_stale_workers: the ffmpeg that outlived its render.

    Every entry point (studio, company, launcher, main) calls this on startup
    to clean up encoders left behind by a crashed or interrupted run. The
    first version answered "not Windows, nothing to do" and returned 0, so on
    a Mac the studio reported a tidy machine while an orphan kept burning CPU
    until the battery died. The ages are read here through a canned `ps`,
    because this machine has no ps to ask.
    """
    import proc
    # 1. the age parser, which is where a Mac's three spellings bite
    check("a Mac's mm:ss is minutes and seconds",
          abs(proc._etime_to_minutes("03:04") - 3.07) < 0.02,
          str(proc._etime_to_minutes("03:04")))
    check("hh:mm:ss is hours too",
          abs(proc._etime_to_minutes("02:03:04") - 123.1) < 0.1,
          str(proc._etime_to_minutes("02:03:04")))
    check("days-elapsed counts, that is the one that matters at 30 min",
          proc._etime_to_minutes("1-02:03:04") > 1500,
          str(proc._etime_to_minutes("1-02:03:04")))
    check("an age the Mac did not print is 'young', never 'kill it'",
          proc._etime_to_minutes("garbage") == -1.0)

    # 2. whose ffmpeg is it -- the rule that used to name one factory folder
    mine = "/Users/ahmed/JOJO Studio"
    check("an encoder working inside this copy is ours",
          proc._is_our_worker(f"/opt/homebrew/bin/ffmpeg -i "
                              f"{mine}/output/.cuts_7/work.mp4 x", mine) is True)
    check("so is one from the factory folder",
          proc._is_our_worker("ffmpeg -i /x/yt_automation/output/a.mp4", mine) is True)
    check("someone else's ffmpeg is NOT ours (a buyer's HandBrake must "
          "survive our cleanup)",
          proc._is_our_worker("/Applications/HandBrake/ffmpeg -i holiday.mp4",
                              mine) is False)
    check("and our own python is never mistaken for an encoder",
          proc._is_our_worker(f"/usr/bin/python3 {mine}/main.py", mine) is False)

    # 3. drive the whole Mac lane with a canned process list
    table = "\n".join([
        "  101 45:00 /opt/homebrew/bin/ffmpeg -i /Users/x/JOJO Studio/output/a.mp4",
        "  102 03:00 /opt/homebrew/bin/ffmpeg -i /Users/x/JOJO Studio/output/b.mp4",
        "  103 99:00 /Applications/Other/ffmpeg -i holiday.mp4",
        "  104 2-01:00 /opt/homebrew/bin/ffmpeg -i /somewhere/else.mp4",
        f"  {os.getpid()} 60:00 /usr/bin/python3 /Users/x/JOJO Studio/app.py",
    ])

    class _PS:
        stdout = table
        stderr = ""
        returncode = 0

    killed = []
    real_run, real_kill = subprocess.run, os.kill

    def fake_run(cmd, *a, **k):
        assert cmd[0] == "ps", f"the Mac should ask ps, not {cmd[0]}"
        return _PS()

    def fake_kill(pid, sig):
        killed.append((pid, sig))

    try:
        import signal as _sig
        subprocess.run = fake_run
        os.kill = fake_kill
        n = proc._reap_posix(30)
        check("the day-old orphan of this copy is reaped",
              (101, _sig.SIGTERM) in killed, str(killed))
        check("the 3-minute job still rendering is left alone",
              102 not in [p for p, _ in killed], str(killed))
        check("another app's ffmpeg is never touched",
              103 not in [p for p, _ in killed], str(killed))
        check("an ffmpeg outside this folder is not ours to kill",
              104 not in [p for p, _ in killed], str(killed))
        check("and JOJO never kills the very window it is talking through",
              os.getpid() not in [p for p, _ in killed], str(killed))
        check("the count he is told matches the hand he sees",
              n == len(killed), f"count {n}, killed {len(killed)}")

        killed.clear()

        class _Empty:
            stdout = ""
            returncode = 1

        subprocess.run = lambda *a, **k: _Empty()
        check("a machine whose ps does not answer returns 0, not a crash",
              proc._reap_posix(30) == 0)
    finally:
        subprocess.run = real_run
        os.kill = real_kill


def mac_arabic_probe_shows_its_work():
    """video_engine._rtl_paints_logical: what he sees when it cannot answer.

    Arabic captions read word-by-word backwards unless the renderer is told
    to reverse them, so the engine probes this machine's ffmpeg once. The
    probe's honest answer when it cannot run used to be a bare None, and the
    caller read that as "leave the order alone" -- which on a Mac (Homebrew's
    ffmpeg not on the PATH of an app launched from Finder, or a libass built
    without the subtitle filter) meant a whole edition of possibly-backwards
    captions and not one line of complaint in the Log. The answer is still
    None; the silence is not.
    """
    import contextlib
    import io
    import shutil as _shutil
    import subprocess
    import video_engine as ve
    import safe_state as ss

    tmp = Path(tempfile.mkdtemp(prefix="jojo_bidi_"))
    (tmp / "output").mkdir()
    real_which, real_run = _shutil.which, subprocess.run
    real_sig, real_file = ve._ffmpeg_sig, ve.__file__
    real_append = ss.append_jsonl
    rows = []
    ss.append_jsonl = lambda path, obj, bound=0: rows.append((path, obj)) or True
    ve.__file__ = str(tmp / "video_engine.py")

    class _NoFrame:
        returncode = 1
        stdout = ""
        stderr = "Unknown filter 'subtitles'.\n"

    try:
        ve._BIDI_CACHE.clear()
        _shutil.which = lambda name: None
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ans = ve._rtl_paints_logical()
        check("a Mac that cannot see ffmpeg still gets an answer of None "
              "(the safe old order, never a guess)", ans is None, repr(ans))
        check("but the owner is TOLD the check did not run",
              "could not check" in buf.getvalue(), buf.getvalue()[:160])
        check("the reason names the machine, not a stack trace",
              "PATH" in buf.getvalue() or "ffmpeg" in buf.getvalue().lower(),
              buf.getvalue()[:160])
        check("and it is written to the error log the Settings page badges",
              rows and rows[-1][1].get("where") == "bidi_probe"
              and "PATH" in str(rows[-1][1].get("why", "")).upper(),
              str(rows[-1:]))
        check("the note goes into this copy's own log file, not a test one",
              rows and str(rows[-1][0]).replace("\\", "/").endswith(
                  "output/.errors.jsonl"), str(rows[-1:]))

        rows.clear()
        ve._BIDI_CACHE.clear()
        _shutil.which = lambda name: "/opt/homebrew/bin/ffmpeg"
        ve._ffmpeg_sig = lambda: "test-sig"
        subprocess.run = lambda *a, **k: _NoFrame()
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            ans2 = ve._rtl_paints_logical()
        check("ffmpeg present but unable to burn the test frame is also said",
              ans2 is None and "could not check" in buf2.getvalue(),
              buf2.getvalue()[:160])
        check("and the ffmpeg complaint itself is kept, so JOJO can read it",
              rows and "subtitles" in str(rows[-1][1].get("detail", "")),
              str(rows[-1:]))

        rows.clear()
        ve._BIDI_CACHE.clear()
        buf3 = io.StringIO()
        with contextlib.redirect_stdout(buf3):
            ve._rtl_paints_logical()
        check("one warning per run, not one per caption",
              buf3.getvalue().count("could not check") <= 1,
              buf3.getvalue()[:160])
    finally:
        _shutil.which, subprocess.run = real_which, real_run
        ve._ffmpeg_sig, ve.__file__ = real_sig, real_file
        ss.append_jsonl = real_append
        ve._BIDI_CACHE.clear()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    print("--- the ledger lock, on the Mac path ---")
    posix_ledger_lock()
    print("--- the ledger lock, measured on this machine ---")
    windows_lock_is_real()
    print("--- is the lock holder alive? on the Mac path ---")
    posix_pid_probe()
    print("--- a crashed render must not own the studio ---")
    stale_run_lock_is_reclaimed()
    print("--- opening a video, a folder, a document ---")
    open_the_file_lanes()
    print("--- the fonts the interface is drawn with ---")
    mac_font_stack()
    print("--- the bell that says a video is ready ---")
    mac_notification_bell()
    print("--- the crew that works while he sleeps, on the Mac scheduler ---")
    mac_autopilot_scheduler()
    print("--- the encoder that outlived its render ---")
    mac_orphan_reap()
    print("--- the face the captions are burned in ---")
    mac_caption_face()
    print("--- the Arabic word-order check, when it cannot check ---")
    mac_arabic_probe_shows_its_work()
    print()
    if FAILS:
        print(f"RESULT: {len(FAILS)} FAILING -> {FAILS}")
        sys.exit(1)
    print("RESULT: PASS -- the Mac copy locks, expires, opens, reads and "
          "schedules in its own system's languages.")


if __name__ == "__main__":
    main()
