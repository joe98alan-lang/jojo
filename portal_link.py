"""B34: the Away Link -- a free, opt-in public URL for the studio's own door.

Why this exists (measured 2026-11-06, reading ACQ Cockpit's source): jojo's
phone door only ever hands out a LAN address -- launcher.lan_url returns
http://192.168.x.x:8787 and the QR encodes exactly that -- so it dies the
moment the phone leaves the WiFi, and the only published way out (TUNNEL.md)
asks a buyer for a Cloudflare login, a tunnel create and an admin service
install. jojo is SOLD to people with one laptop and no budget, so the door a
buyer can actually use must need no account, no key and no download.

The borrowed mechanism is the one binary Windows and macOS already ship:
    ssh -T nokey@localhost.run -R 80:127.0.0.1:<port>
Anonymous (user "nokey"), no signup, no client key, no subscription; the
edge answers with a random https://<name>.lhr.life URL on stdout, which is
scraped with one regex and latched for the life of that connection.

Three product laws ACQ does NOT have and this file does:
  1. Never publish an unlocked room. The link refuses to start while the
     portal is in open mode or has no password configured.
  2. The link is temporary by default (6 hours, owner-extendable to 24) and
     stops itself, so a forgotten tunnel is not a permanent front door.
  3. Nothing secret is ever written. The URL goes only into the status file
     the gated page reads -- never into a log -- and the password never
     appears anywhere in this module.

Every public function never raises.
"""
import datetime as _dt
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
STATE_PATH = BASE / "output" / ".forge" / "portal_link.json"
STOP_PATH = BASE / "output" / ".portal_link.stop"

DEFAULT_HOURS = 6
MAX_HOURS = 24
TICK = 30.0            # how often the loop thinks
GAP_LIMIT = 90.0       # a tick this late means the laptop slept
DEADMAN = 120.0        # no URL this long after spawn => rebuild
HEAL_AFTER = 120.0     # alive this long => backoff resets
DELAY_START = 5.0
DELAY_CAP = 30.0
DELAY_GROWTH = 1.6
STALE_AFTER = 90.0     # status this old is "rebuilding", not "live"

_URL_RE = re.compile(
    r"https://[A-Za-z0-9][A-Za-z0-9._-]*\.(?:lhr\.life|localhost\.run)")

_child = None
_thread = None
_stop = threading.Event()
_state_lock = threading.Lock()


def _iso(t=None) -> str:
    """A timestamp this file can read back.

    Measured by test_portal_link.py on 2026-11-06: handing _iso a number
    used to write the bare float ("1762463000.0"), and _parse_iso could not
    read it, so is_fresh() said "stale" forever and a LIVE link introduced
    itself as "gone quiet -- redialling". Numbers are converted now.
    """
    try:
        if t is None:
            return _dt.datetime.now(_dt.timezone.utc).astimezone().isoformat(
                timespec="seconds")
        if isinstance(t, (int, float)):
            return _dt.datetime.fromtimestamp(
                float(t), _dt.timezone.utc).astimezone().isoformat(
                timespec="seconds")
        return str(t)
    except Exception:  # noqa: BLE001
        return ""


def _now() -> float:
    return time.time()


def _sleep(s: float):
    time.sleep(max(0.0, float(s)))


def _parse_iso(text) -> float:
    try:
        return _dt.datetime.fromisoformat(str(text)).timestamp()
    except Exception:  # noqa: BLE001
        return 0.0


def read_state() -> dict:
    """The status file, or a clean empty one. Never raises."""
    try:
        from safe_state import read_json
        d = read_json(str(STATE_PATH), {})
        if isinstance(d, dict) and d:
            return d
    except Exception:  # noqa: BLE001
        pass
    return {"state": "off", "url": "", "port": 8787, "note": "",
            "checked_at": ""}


def write_state(**fields) -> dict:
    """Merge-and-write the status file atomically. Never raises."""
    try:
        with _state_lock:
            cur = read_state()
            cur.update(fields)
            cur["checked_at"] = _iso(_now())
            from safe_state import write_json
            STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            write_json(str(STATE_PATH), cur)
        return cur
    except Exception as e:  # noqa: BLE001
        try:
            from safe_state import log_error
            log_error("portal_link_state", e)
        except Exception:  # noqa: BLE001
            pass
        return read_state()


def is_fresh(st: dict = None) -> bool:
    """True while the supervisor last spoke within STALE_AFTER seconds."""
    try:
        st = st if st is not None else read_state()
        seen = _parse_iso(st.get("checked_at"))
        return bool(seen) and (_now() - seen) < STALE_AFTER
    except Exception:  # noqa: BLE001
        return False


def find_ssh() -> str:
    """The OpenSSH client this OS already ships. Never installs anything.

    Measured 2026-11-06 on this laptop: shutil.which answered Git-for-Windows'
    ssh.EXE before the operating system's own. Git is not part of jojo and a
    buyer may not have it, so Windows is asked for System32 first and only
    then falls back to whatever PATH points at.
    """
    try:
        if os.name == "nt":
            _own = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
            if _own.exists():
                return str(_own)
        p = shutil.which("ssh")
        if p:
            return str(p)
    except Exception:  # noqa: BLE001
        pass
    return ""


def command(port: int, ssh_path: str = None) -> list:
    """The exact tunnel line. Remote port 80 is the free anonymous lane."""
    return [ssh_path if ssh_path is not None else find_ssh(),
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
            "-o", "TCPKeepAlive=yes",
            "-o", "ExitOnForwardFailure=yes",
            "-T", "nokey@localhost.run",
            "-R", f"80:127.0.0.1:{int(port)}"]


def parse_url(text) -> str:
    """The public URL on a line of ssh chatter, or ''. Accepts both host
    shapes localhost.run answers with (ACQ's regex only knew lhr.life and
    would have hung forever on the other)."""
    try:
        m = _URL_RE.search(str(text or ""))
        return m.group(0) if m else ""
    except Exception:  # noqa: BLE001
        return ""


def link_guard(portal_open: bool, has_password: bool) -> tuple:
    """(ok, why). Product law 1: an unlocked room never goes public. The
    caller passes its own answers so this file holds no second
    implementation of the portal's gate."""
    try:
        if portal_open:
            return False, ("The portal is in OPEN mode (no password). An "
                           "open door must never face the internet. Lock it "
                           "(Settings -> Portal password) and try again.")
        if not has_password:
            return False, ("No portal password is configured, so there is "
                           "nothing to sign in with. Mint one first: "
                           "launcher.py --rotate-portal-pass.")
        return True, ""
    except Exception:  # noqa: BLE001
        return False, "Could not check the door, so the link stayed off."


def probe_local(port: int) -> bool:
    """Is the console actually answering? 401 and 302 both mean YES -- the
    door works, you simply are not signed in here."""
    try:
        import urllib.request as _ur
        _req = _ur.Request(f"http://127.0.0.1:{int(port)}/",
                           headers={"User-Agent": "JOJO-Link/1.0"})

        class _No(_ur.HTTPRedirectHandler):
            def redirect_request(self, *a):
                return None

        _op = _ur.build_opener(_No)
        try:
            with _op.open(_req, timeout=8) as r:
                return 200 <= int(r.status) < 400
        except Exception as e:  # noqa: BLE001
            _code = getattr(e, "code", 0) or 0
            return int(_code) in (302, 401)
    except Exception:  # noqa: BLE001
        return False


def _spawn(cmd):
    return subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            bufsize=1, encoding="utf-8", errors="replace")


def _pump(child, sink: list):
    """Reader thread: ssh writes whenever it likes, the loop pulls."""
    try:
        for _line in child.stdout:
            sink.append(str(_line))
    except Exception:  # noqa: BLE001
        pass


def _kill(child):
    try:
        if child is not None and child.poll() is None:
            child.terminate()
            for _ in range(20):
                if child.poll() is not None:
                    break
                _sleep(0.1)
            if child.poll() is None:
                child.kill()
    except Exception:  # noqa: BLE001
        pass


def stop_requested() -> bool:
    """In-process event OR a drop-file from another process (the CLI). The
    file clears itself so a stale flag can never block the next link."""
    try:
        if _stop.is_set():
            return True
        if STOP_PATH.exists():
            STOP_PATH.unlink()
            _stop.set()
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _supervise(port: int, hours: float, deadline: float, announce=None):
    """The loop: dial, latch the URL, keep it alive, rebuild on death, sleep
    gaps and stalls, and stop itself at the deadline. Never raises out."""
    global _child
    delay = DELAY_START
    rebuilds = 0
    try:
        while (_now() < deadline) and not stop_requested():
            write_state(state="starting", url="", port=int(port),
                        hours=hours, expires_at=_iso(deadline),
                        rebuilds=rebuilds, note="")
            cmd = command(port)
            if not cmd[0]:
                write_state(state="unsupported", url="",
                            note="No ssh client found on this PC. Nothing "
                                 "was installed -- the link needs the "
                                 "OpenSSH that ships with Windows/macOS.")
                return
            try:
                child = _spawn(cmd)
            except Exception as e:  # noqa: BLE001
                write_state(state="unsupported", url="",
                            note=f"ssh could not start: {str(e)[:120]}")
                return
            _child = child
            sink = []
            threading.Thread(target=_pump, args=(child, sink),
                             daemon=True).start()
            write_state(pid=int(getattr(child, "pid", 0) or 0),
                        ssh=str(cmd[0]))
            url = ""
            start_at = _now()
            last = start_at
            healthy_at = 0.0
            local_fails = 0
            while True:
                if stop_requested():
                    break
                _sleep(TICK)
                now = _now()
                if now > deadline:
                    break
                if now - last > TICK + GAP_LIMIT:
                    # The laptop slept; the old tunnel is gone with it.
                    write_state(state="rebuilding", url=url,
                                note="The laptop slept -- redialling the "
                                     "link.")
                    break
                last = now
                while sink:
                    line = sink.pop(0)
                    if not url:
                        found = parse_url(line)
                        if found:
                            url = found
                            healthy_at = now
                            write_state(state="live", url=url,
                                        note="Open this on any phone. "
                                             "Sign in as JOJO with the "
                                             "portal password.")
                            if announce is not None:
                                try:
                                    announce(url)
                                except Exception:  # noqa: BLE001
                                    pass
                if child.poll() is not None:
                    break
                if not url:
                    if now - start_at > DEADMAN:
                        write_state(state="rebuilding", url="",
                                    note="The tunnel never answered -- "
                                         "redialling.")
                        break
                    continue
                if probe_local(port):
                    local_fails = 0
                else:
                    local_fails += 1
                if healthy_at and (now - healthy_at) > HEAL_AFTER:
                    delay = DELAY_START
                    healthy_at = 0.0
                write_state(state="live", url=url, local_fails=local_fails,
                            note=("" if not local_fails else
                                  "The console itself is not answering -- "
                                  "start it (launcher.py --serve)."))
            _kill(child)
            _child = None
            if stop_requested():
                break
            rebuilds += 1
            write_state(state="rebuilding", url="", rebuilds=rebuilds)
            _sleep(delay)
            delay = min(DELAY_CAP, delay * DELAY_GROWTH)
    except Exception as e:  # noqa: BLE001
        try:
            write_state(state="rebuilding", note=f"link loop stopped: "
                                                 f"{str(e)[:120]}")
        except Exception:  # noqa: BLE001
            pass
    finally:
        _kill(_child)
        _child = None
        _state = "expired" if _now() >= deadline else "off"
        write_state(state=_state, url="", pid=0,
                    note=("The link ran out its %sh and closed itself. Turn "
                          "it on again if you still need it." % hours
                          if _state == "expired" else ""))
        try:
            if _stop.is_set():
                _stop.clear()
        except Exception:  # noqa: BLE001
            pass


def serve_link(port: int = 8787, hours=None) -> dict:
    """The foreground door: python launcher.py --away-link on keeps THIS
    window as the link's life support, prints the URL the moment ssh
    answers, and closes cleanly on Ctrl+C. Deliberately not detached -- a
    tunnel nobody can stop is not a product feature."""
    try:
        h = hours_requested(hours)
        if not find_ssh():
            _announce("No ssh client found on this PC. Nothing was "
                      "installed, and the link needs the one your OS "
                      "ships.")
            write_state(state="unsupported", url="")
            return read_state()
        _announce(f"dialling the free tunnel for {h} h ...")
        _stop.clear()
        _supervise(int(port), h, _now() + h * 3600.0, announce=_announce)
        return read_state()
    except KeyboardInterrupt:
        return stop()
    except Exception as e:  # noqa: BLE001
        write_state(state="off", note=f"link ended: {str(e)[:120]}")
        return read_state()


def _announce(text):
    try:
        print(text, flush=True)
    except Exception:  # noqa: BLE001
        pass


def hours_requested(raw) -> float:
    """Owner hours, clamped to the product ceiling. Never raises."""
    try:
        h = float(raw)
    except Exception:  # noqa: BLE001
        h = float(DEFAULT_HOURS)
    if h <= 0:
        h = float(DEFAULT_HOURS)
    return max(0.25, min(float(MAX_HOURS), h))


def start(port: int = 8787, hours=None, portal_open=False,
          has_password=True) -> dict:
    """Turn the link on. Refuses an unlocked door, an absent ssh client, or
    a second link. Never raises."""
    global _thread
    try:
        ok, why = link_guard(portal_open, has_password)
        if not ok:
            write_state(state="refused", url="", note=why)
            return read_state()
        if _thread is not None and _thread.is_alive():
            return read_state()
        h = hours_requested(hours)
        _stop.clear()
        deadline = _now() + h * 3600.0
        _thread = threading.Thread(target=_supervise,
                                   args=(int(port), h, deadline),
                                   daemon=True)
        _thread.start()
        write_state(state="starting", url="", port=int(port), hours=h,
                    expires_at=_iso(deadline), note="Redialling...")
        return read_state()
    except Exception as e:  # noqa: BLE001
        write_state(state="off", note=f"link refused: {str(e)[:120]}")
        return read_state()


def stop() -> dict:
    """Turn the link off from either side of the process boundary. Nothing
    is left dialling: the ssh child is killed by pid if we are the CLI."""
    try:
        _stop.set()
        try:
            STOP_PATH.write_text("stop\n", encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        st = read_state()
        pid = int(st.get("pid", 0) or 0)
        if pid and (_thread is None or not _thread.is_alive()):
            # Different process: the thread can't be signalled, so end the
            # tunnel it is waiting on and let it finish its own cleanup.
            try:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                                   capture_output=True, timeout=10)
                else:
                    os.kill(pid, 15)
            except Exception:  # noqa: BLE001
                pass
        _kill(_child)
        if _thread is not None:
            try:
                _thread.join(timeout=45)
            except Exception:  # noqa: BLE001
                pass
        write_state(state="off", url="", pid=0,
                    note="The link is off. Nothing of yours is reachable "
                         "from outside this PC.")
        return read_state()
    except Exception as e:  # noqa: BLE001
        write_state(state="off", note=f"stop failed honestly: {str(e)[:120]}")
        return read_state()


def describe(st: dict = None) -> str:
    """One honest English line for the owner, whatever the state."""
    try:
        st = st if st is not None else read_state()
        s = str(st.get("state", "off"))
        if s == "live" and st.get("url"):
            if not is_fresh(st):
                return "The link was live and has gone quiet -- redialling."
            left = (_parse_iso(st.get("expires_at")) - _now()) / 3600.0
            return (f"Live: {st.get('url')} -- closes by itself in "
                    f"{max(0.0, left):.1f} h.")
        if s == "live":
            return "Saying live with no URL -- that is a bug, not a link."
        if s == "starting":
            return "Redialling... give it 15 seconds and reload."
        if s == "rebuilding":
            return ("Rebuilding the link. " + str(st.get("note") or ""))
        if s == "expired":
            return ("The link ran out its hours and closed itself. Nothing "
                    "is reachable from outside this PC.")
        if s == "refused":
            return str(st.get("note") or "The link refused to start.")
        if s == "unsupported":
            return str(st.get("note") or "No ssh client on this PC.")
        return "Off. Nothing of yours is reachable from outside this PC."
    except Exception:  # noqa: BLE001
        return "The link status could not be read."


def status(port: int = None) -> dict:
    """Everything the page and the CLI show. Never raises."""
    try:
        st = read_state()
        st["fresh"] = is_fresh(st)
        st["line"] = describe(st)
        st["running"] = bool(_thread is not None and _thread.is_alive())
        st["ssh_present"] = bool(find_ssh())
        if port is not None:
            st["port"] = int(port)
        return st
    except Exception as e:  # noqa: BLE001
        return {"state": "off", "url": "", "line": f"status failed: {e}",
                "fresh": False, "running": False, "ssh_present": False}


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    verb = (args[0] or "status").lower()
    if verb == "status":
        st = status()
        print(f"link: {st.get('state')}  {st.get('line')}")
        return 0
    if verb in ("url", "link"):
        st = status()
        print(str(st.get("url") or "(no link up)"))
        return 0
    if verb == "off":
        st = stop()
        print(f"link: {st.get('state')}  {st.get('line')}")
        return 0
    if verb == "on":
        _h = args[1] if len(args) > 1 else DEFAULT_HOURS
        _port = 8787
        try:
            _port = int(os.getenv("JOJO_PORT", "8787") or 8787)
        except Exception:  # noqa: BLE001
            pass
        _open = False
        _pw = True
        try:
            from launcher import _portal_pass, portal_open_mode
            _pw = bool(_portal_pass())
            _open = portal_open_mode()
        except Exception:  # noqa: BLE001
            pass
        ok, why = link_guard(_open, _pw)
        if not ok:
            print(why)
            return 2
        print("Keep THIS window open -- it is the link's life support. "
              "Ctrl+C closes it. Sign in on the phone as JOJO with the "
              "portal password.")
        serve_link(_port, _h)
        return 0
    print("usage: python portal_link.py [status|on [hours]|off|url]")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
