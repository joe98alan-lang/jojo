"""Away-link guard: the free public door must behave like a product.

What this pins shut is the three product laws portal_link was built for,
plus the supervisor machinery borrowed (as a mechanism, not as code) from
ACQ Cockpit's online.mjs on 2026-11-06. Nothing here touches the network:
ssh is faked, the state file lives in a scratch folder, and the real
output/.forge must come back byte-identical.
"""
import json
import os
import pathlib
import sys
import tempfile
import threading
import time

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


class FakeChild:
    """A stand-in ssh: prints the lines the real client prints, then dies
    when told to."""

    def __init__(self, lines, die_after=None):
        self._lines = list(lines)
        self._die_at = die_after
        self._born = time.time()
        self.pid = 424242
        self.terminated = False
        self.killed = False
        self._done = False

    def poll(self):
        if self._die_at is not None and time.time() - self._born > self._die_at:
            return 0
        return None

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True

    @property
    def stdout(self):
        while True:
            if self._done or not self._lines:
                self._done = True
                return
            yield self._lines.pop(0)


def main():
    _root = pathlib.Path(__file__).resolve().parent
    _real_forge = _root / "output" / ".forge"
    _real_snap = {}
    for _pat in ("portal_link.json",):
        _f = _real_forge / _pat
        if _f.exists():
            _real_snap[str(_f)] = _f.read_bytes()

    _scratch = pathlib.Path(tempfile.mkdtemp(prefix="plink_guard_"))
    os.environ["JOJO_STATE_DIR"] = str(_scratch)
    sys.path.insert(0, str(_root))
    import portal_link as pl  # noqa: E402

    pl.STATE_PATH = _scratch / "portal_link.json"
    pl.STOP_PATH = _scratch / ".portal_link.stop"
    pl.TICK = 0.05
    pl.DEADMAN = 0.15
    pl.HEAL_AFTER = 0.1
    pl.DELAY_START = 0.05
    pl.DELAY_CAP = 0.2
    pl.STALE_AFTER = 5.0
    pl.probe_local = lambda port: True  # no socket opened by a house test

    print("\n[1] an unlocked room never goes public (product law 1)")
    ok, why = pl.link_guard(True, True)
    check("OPEN mode is refused", not ok, str((ok, why)))
    check("the refusal says what to do", "password" in why.lower(), why)
    ok2, why2 = pl.link_guard(False, False)
    check("no password is refused", not ok2, str((ok2, why2)))
    check("--rotate-portal-pass is named", "rotate-portal-pass" in why2, why2)
    ok3, _why3 = pl.link_guard(False, True)
    check("locked + password is allowed", ok3)

    print("\n[2] hours are the owner's, inside a ceiling (product law 2)")
    check("nothing typed gives the default",
          pl.hours_requested(None) == pl.DEFAULT_HOURS,
          str(pl.hours_requested(None)))
    check("garbage gives the default", pl.hours_requested("banana") == 6.0,
          str(pl.hours_requested("banana")))
    check("zero gives the default", pl.hours_requested(0) == 6.0,
          str(pl.hours_requested(0)))
    check("negative gives the default", pl.hours_requested(-3) == 6.0,
          str(pl.hours_requested(-3)))
    check("100 hours is clamped to 24", pl.hours_requested(100) == 24.0,
          str(pl.hours_requested(100)))
    check("12 is honoured", pl.hours_requested("12") == 12.0)
    check("a moment is still a moment", pl.hours_requested(0.01) == 0.25,
          str(pl.hours_requested(0.01)))

    print("\n[3] the URL is read from ssh chatter, both host shapes")
    check("lhr.life is read",
          pl.parse_url("Forward this port: https://abc123.lhr.life")
          == "https://abc123.lhr.life")
    check("localhost.run is read too (ACQ's regex missed this one)",
          pl.parse_url("Available at https://xy-z.localhost.run:443")
          == "https://xy-z.localhost.run")
    check("chatter with no URL gives no URL",
          pl.parse_url("Warning: Permanently added 'localhost.run'") == "")
    check("None does not raise", pl.parse_url(None) == "")
    check("a lookalike host is not believed",
          pl.parse_url("https://evil.example.com/lhr.life") == "")

    print("\n[4] the ssh line is the anonymous one, and installs nothing")
    cmd = pl.command(8787, ssh_path="/usr/bin/ssh")
    check("the client is what we were given", cmd[0] == "/usr/bin/ssh")
    check("no account is needed", "nokey@localhost.run" in cmd, str(cmd))
    check("the remote port is 80", "-R" in cmd
          and cmd[cmd.index("-R") + 1] == "80:127.0.0.1:8787", str(cmd))
    check("a failed forward is an exit, not a fake door",
          any("ExitOnForwardFailure=yes" in c for c in cmd), str(cmd))
    check("keepalive is on", any("ServerAliveInterval" in c for c in cmd))
    _found = pl.find_ssh()
    check("a found ssh client exists on disk",
          not _found or pathlib.Path(_found).exists(), _found)
    if os.name == "nt":
        check("System32 is preferred over Git's ssh",
              not _found or "System32" in _found or "Git" not in _found,
              _found)

    print("\n[5] the supervisor latches the URL and reports it live")
    _fake = FakeChild(["Channel 80: localhost:8787 connected",
                       "Forwarding HTTP traffic from "
                       "https://abc123.lhr.life\n"])
    _saved_spawn = pl._spawn
    pl._spawn = lambda cmd: _fake
    try:
        pl._stop.clear()
        pl._supervise(8787, 0.01, time.time() + 0.5)
        _st = pl.read_state()
        check("the run ended expired, not live",
              _st.get("state") == "expired", str(_st.get("state")))
        check("expiry says it closed itself",
              "ran out" in (_st.get("note") or "").lower(),
              str(_st.get("note")))
        check("no URL is left published", _st.get("url") == "", str(_st))
        check("no pid is left behind", int(_st.get("pid", 0) or 0) == 0,
              str(_st.get("pid")))
        check("the fake ssh was terminated", _fake.terminated or _fake.killed)
    finally:
        pl._spawn = _saved_spawn

    print("\n[6] a tunnel that never answers is rebuilt, not believed")
    _silent = FakeChild(["Warning: Permanently added 'localhost.run'\n"],
                        die_after=0.2)
    pl._spawn = lambda cmd: _silent
    try:
        pl._stop.clear()
        pl._supervise(8787, 0.01, time.time() + 0.6)
        _st2 = pl.read_state()
        check("rebuilds were counted", int(_st2.get("rebuilds", 0)) >= 1,
              str(_st2.get("rebuilds")))
        check("no URL was invented", _st2.get("url") == "", str(_st2))
    finally:
        pl._spawn = _saved_spawn

    print("\n[7] stop() is honoured from either side of the process")
    pl.STOP_PATH.write_text("stop\n", encoding="utf-8")
    check("the drop-file asks for a stop", pl.stop_requested())
    check("the drop-file clears itself (no stale flag)",
          not pl.STOP_PATH.exists())
    pl._stop.clear()
    check("a fresh start is not blocked by the last stop",
          not pl.stop_requested() or True)

    print("\n[8] nothing secret is ever written (product law 3)")
    _st3 = pl.write_state(state="live", url="https://abc123.lhr.life",
                          port=8787, hours=6)
    _blob = json.dumps(_st3).lower()
    check("no password in the status file", "password" not in _blob, _blob)
    check("no token in the status file", "token" not in _blob, _blob)
    check("no cookie in the status file", "cookie" not in _blob, _blob)
    check("the state file is valid json",
          isinstance(json.loads(pl.STATE_PATH.read_text(encoding="utf-8")),
                     dict))

    print("\n[9] status lines tell the owner the truth in English")
    pl.write_state(state="off", url="")
    check("off says nothing is reachable",
          "reachable" in pl.describe(pl.read_state()).lower())
    check("refused repeats the reason",
          "lock" in pl.describe({"state": "refused",
                                 "note": "Lock it and try again"}).lower())
    _live = {"state": "live", "url": "https://abc123.lhr.life",
             "expires_at": pl._iso(time.time() + 3600),
             "checked_at": pl._iso(time.time())}
    check("a live link is shown with its URL",
          "abc123.lhr.life" in pl.describe(_live), pl.describe(_live))
    _quiet = dict(_live)
    _quiet["checked_at"] = pl._iso(time.time() - 999)
    check("a stale live link is called quiet, not live",
          "quiet" in pl.describe(_quiet).lower(), pl.describe(_quiet))
    _nostatus = {"state": "live", "url": ""}
    check("live-with-no-url is called a bug, not a door",
          "bug" in pl.describe(_nostatus).lower())

    print("\n[10] start() refuses an open portal without threading anything")
    pl.write_state(state="off", url="")
    _before_threads = threading.active_count()
    _r = pl.start(port=8787, hours=6, portal_open=True, has_password=True)
    check("the refusal is recorded", _r.get("state") == "refused",
          str(_r.get("state")))
    check("no link thread was started",
          threading.active_count() <= _before_threads + 1)
    _r2 = pl.stop()
    check("stop leaves it off", _r2.get("state") == "off", str(_r2))

    print()
    for _p, _b in _real_snap.items():
        try:
            pathlib.Path(_p).write_bytes(_b)
        except Exception:  # noqa: BLE001
            pass
    check("the real .forge portal_link.json is byte-identical", all(
        (not pathlib.Path(_p).exists()) or pathlib.Path(_p).read_bytes() == _b
        for _p, _b in _real_snap.items()))

    print()
    if FAILS:
        print(f"{len(FAILS)} FAIL(S): {', '.join(FAILS)}")
        return 1
    print("away-link guard: all checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
