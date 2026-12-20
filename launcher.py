"""JOJO one-tap launcher: phone/PC/Mac reach the Foreman.

Two doors, one Foreman:
1. OneDrive drop (PHONE): edit JOJO-Directive/directive.txt in the
   OneDrive app (it syncs to this PC), Foreman polls it. Format:
     ACTION=render            # render | wake | table
     NICHE=Finance
     TOPIC=Are Gumball Machines a Good Side Hustle?
     VOICE=kokoro-heart       # optional
     FAST=1                   # optional
     AGENT=                   # optional (wake one employee)
     DIRECTIVE=wake up and shine
   A .ack file confirms execution; errors land in .err instead of
   silence. Never raises out of CLI.
2. Local page (PC/MAC): http://localhost:8787 — one big button runs
   the current directive, plus wake/table buttons and live status.
   stdlib only, no deps. Never raises out of CLI.

Run: python launcher.py --write   (create the OneDrive drop template)
     python launcher.py --once    (consume one pending drop)
     python launcher.py --poll    (watch forever, 30s)
     python launcher.py --serve   (local one-tap page, :8787)
"""
import argparse
import datetime as _dt
import json as _json
import os as _os
import threading as _th
import time as _time
from pathlib import Path as _P
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE = _P(__file__).resolve().parent

# The phone console and the desktop window must not own two palettes. This
# file used to carry twelve copies of an Apple-blue sheet (#0A84FF, #0B0B0E)
# that no screen in the app ever agreed with, so the page on the phone looked
# like a demo of a different product.
import sys as _sys
_sys.path.insert(0, str(BASE))
import theme as _theme

_BASE_CSS = _theme.css_vars() + _theme.css_sheet()


def _load_env() -> None:
    """Read .env into the process environment once, at import.

    --rotate-portal-pass minted JOJO_WEB_PASS into .env, and the console read
    it back with os.getenv -- but nothing in this file ever loaded that file,
    so the owner's password was invisible to the process that needed it and
    every login fell through to the literal default below. One pocket writing,
    another reading. A real environment variable still wins (setdefault).
    Never raises.
    """
    if _os.environ.get("JOJO_TEST") == "1":
        return
    try:
        for _ln in (BASE / ".env").read_text(
                encoding="utf-8", errors="ignore").splitlines():
            _ln = _ln.strip()
            if not _ln or _ln.startswith("#") or "=" not in _ln:
                continue
            _k, _v = _ln.split("=", 1)
            _k, _v = _k.strip(), _v.strip().strip('"').strip("'")
            if _k and _v:
                _os.environ.setdefault(_k, _v)
    except Exception:  # noqa: BLE001
        pass


_load_env()


def _portal_pass() -> str:
    """The console password, or a freshly minted one. Never a default.

    The fallback used to be a password typed into this source file, which
    ships to the Desktop copies, the flash disk and the Mac mirror: anyone
    holding the product holds the key. An unset password now mints a real
    secret into .env and says where to read it, so the owner is never locked
    out and nobody else is ever let in.
    """
    _p = (_os.getenv("JOJO_WEB_PASS", "") or "").strip()
    if _p:
        return _p
    if _os.environ.get("JOJO_TEST") == "1":
        return ""
    try:
        rotate_portal_pass("startup")
        for _ln in (BASE / ".env").read_text(
                encoding="utf-8", errors="ignore").splitlines():
            if _ln.strip().startswith("JOJO_WEB_PASS="):
                _p = _ln.split("=", 1)[1].strip().strip('"').strip("'")
                break
    except Exception:  # noqa: BLE001
        _p = ""
    if _p:
        _os.environ["JOJO_WEB_PASS"] = _p
        try:
            print("JOJO console: no password was configured, so one was "
                  "minted into .env as JOJO_WEB_PASS. Copy it from that "
                  "file to sign in.")
        except Exception:  # noqa: BLE001
            pass
    return _p


def portal_open_mode() -> bool:
    """Is the portal password-free right now? One implementation: the
    request-time gate and the Away link answer from here, so the link can
    never be told "locked" by a second copy of this rule that drifted.
    Never raises."""
    try:
        if (_os.getenv("JOJO_WEB_OPEN", "") or "").strip().lower() in (
                "1", "true", "yes", "on"):
            return True
        return (BASE / "output" / ".portal_open").exists()
    except Exception:  # noqa: BLE001
        return False

# Silence OS popups and console flashes at module load — every entry point.
if _os.environ.get("JOJO_TEST") != "1":
    try:
        from proc import silence_popups, reap_stale_workers
        silence_popups()
        try:
            from proc import silence_consoles
            silence_consoles()
        except Exception:
            pass
        _reaped = reap_stale_workers()
        if _reaped:
            print(f"Cleaned up {_reaped} stale render process(es).")
    except Exception:
        pass


def drop_dir() -> _P:
    """OneDrive-synced inbox. Env override JOJO_DIRECTIVE_DIR. Never raises."""
    try:
        _env = (_os.getenv("JOJO_DIRECTIVE_DIR", "") or "").strip()
        if _env:
            _p = _P(_env)
            _p.mkdir(parents=True, exist_ok=True)
            return _p
    except Exception:  # noqa: BLE001
        pass
    try:
        _p = _P.home() / "OneDrive" / "Documents" / "JOJO-Directive"
        _p.mkdir(parents=True, exist_ok=True)
        return _p
    except Exception:  # noqa: BLE001
        _p = BASE / "output" / "JOJO-Directive"
        _p.mkdir(parents=True, exist_ok=True)
        return _p


def drop_file() -> _P:
    try:
        return drop_dir() / "directive.txt"
    except Exception:  # noqa: BLE001
        return BASE / "output" / "directive.txt"


def write_template() -> str:
    """Create the phone-editable template. Returns path. Never raises."""
    try:
        _f = drop_file()
        if not _f.exists():
            _f.write_text(
                "ACTION=render\nNICHE=Finance\n"
                "TOPIC=\nVOICE=\nFAST=1\nAGENT=\n"
                "DIRECTIVE=\n", encoding="utf-8")
        print(f"Drop template: {_f}\nEdit it in the OneDrive app from "
              f"your phone — Foreman polls it.")
        return str(_f)
    except Exception as e:  # noqa: BLE001
        print(f"Drop template failed honestly: {e}")
        return ""


ORDER_TTL_S = 600


def write_drop(body: dict, actor: str = "phone") -> str:
    """Atomic order write (tmp+replace) with timestamp + actor. Single
    inbox (directive.txt). Stale orders (>10min) never fire -- the
    consumer checks age first. Never raises."""
    try:
        import datetime as _dtW
        _f = drop_file()
        _lines = [f"ORDER_TS={_dtW.datetime.now().isoformat(timespec='seconds')}",
                  f"ORDER_ACTOR={actor}"]
        for _k, _v in (body or {}).items():
            _lines.append(f"{str(_k).upper()}={_v}")
        _tmp = str(_f) + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _fh:
            _fh.write("\n".join(_lines) + "\n")
        import os as _oW
        _oW.replace(_tmp, str(_f))
        return str(_f)
    except Exception:  # noqa: BLE001
        return ""


def parse_drop(text: str) -> dict:
    """KEY=VALUE lines (+ freeform DIRECTIVE). Never raises."""
    _d: dict = {}
    try:
        for _ln in (text or "").splitlines():
            _ln = _ln.strip()
            if not _ln or _ln.startswith("#") or "=" not in _ln:
                continue
            _k, _v = _ln.split("=", 1)
            _d[_k.strip().upper()] = _v.strip()
    except Exception:  # noqa: BLE001
        pass
    return _d


def _ack(name: str, body: str) -> None:
    try:
        (drop_dir() / name).write_text(body, encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


class _Tee:
    """Split prints to console AND output/.server_<date>.log — phone runs
    used to vanish into pythonw silence with nothing to diagnose."""
    def __init__(self, *streams):
        self._streams = streams

    def write(self, data):
        # Q-3: quarantine at the tee — bad bytes become [?xx] markers
        # everywhere (log opens strict below). Uniform and honest;
        # the console never crashes on a Hindi title again.
        try:
            from safe_state import quarantine_text as _qt
            data = _qt(str(data))
        except Exception:  # noqa: BLE001
            pass
        for _s in self._streams:
            try:
                _s.write(data)
            except Exception:  # noqa: BLE001
                pass

    def flush(self):
        for _s in self._streams:
            try:
                _s.flush()
            except Exception:  # noqa: BLE001
                pass


def _server_tee():
    """Redirect prints into the server log too. Returns (old_out, old_err,
    file) for _server_untee. Never raises."""
    try:
        import sys as _sys
        _logp = BASE / "output" / (f".server_"
                                   f"{_dt.datetime.now():%Y-%m-%d}.log")
        _f = open(_logp, "a", encoding="utf-8")
        _old = (_sys.stdout, _sys.stderr)
        _sys.stdout = _Tee(_sys.stdout, _f)
        _sys.stderr = _Tee(_sys.stderr, _f)
        return (_old[0], _old[1], _f)
    except Exception:  # noqa: BLE001
        return (None, None, None)


def _server_untee(state) -> None:
    """Restore console prints. Never raises."""
    try:
        import sys as _sys2
        _old_out, _old_err, _f = state or (None, None, None)
        if _old_out is not None:
            _sys2.stdout = _old_out
        if _old_err is not None:
            _sys2.stderr = _old_err
        if _f is not None:
            try:
                _f.close()
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def _mark_working(action: str, detail: str) -> None:
    """Phone banner shows live WORKING (state field, amber — never green)
    while cameras roll — the final _report overwrites it. No toast.
    Never raises."""
    try:
        _pf = BASE / "output" / ".phone_result.json"
        from safe_state import write_json as _wjW
        _wjW(str(_pf),
             {"action": action, "ok": True, "state": "working",
              "detail": f"working — {str(detail)[:150]}",
              "time": _dt.datetime.now().isoformat(
                  timespec="seconds")})
    except Exception:  # noqa: BLE001
        pass


def _last_pipeline_error() -> str:
    """Real failure reason left by main.py, or ''. Never raises."""
    try:
        _p = BASE / "output" / ".last_error.txt"
        if not _p.exists():
            return ""
        _t = _p.read_text(encoding="utf-8", errors="replace").strip()
        if _t.endswith(" ok"):
            return ""
        return _t[:200]
    except Exception:  # noqa: BLE001
        return ""


def consume_once() -> dict:
    """Execute one pending drop (ack/err files). Token gate: when
    JOJO_DROP_TOKEN is set, drops must carry an HMAC line or they are
    quarantined (forged-drop PARK: receipt + .err, never executed).
    Every consumed drop logs actor+action. Never raises."""
    try:
        _f = drop_file()
        if not _f.exists():
            return {"action": "none"}
        _txt = _f.read_text(encoding="utf-8", errors="replace")
        if not _txt.strip() or not _txt.strip().splitlines()[0].strip():
            return {"action": "empty"}
        try:
            import hmac as _hmD
            import hashlib as _hlD
            _tok = (_os.getenv("JOJO_DROP_TOKEN", "") or "").strip()
            if _tok:
                _lines = _txt.splitlines()
                _sig = ""
                _body = []
                for _ln in _lines:
                    if _ln.strip().upper().startswith("HMAC:"):
                        _sig = _ln.split(":", 1)[1].strip()
                    else:
                        _body.append(_ln)
                _good = _hmD.new(_tok.encode(), "\n".join(_body).encode(),
                                 _hlD.sha256).hexdigest()
                if not _sig or not _hmD.compare_digest(_sig, _good):
                    try:
                        from safe_state import append_jsonl as _ajF
                        _ajF(str(BASE / "output" / ".drops_forged.jsonl"),
                             {"at": _dt.datetime.now().isoformat(
                                 timespec="seconds"),
                              "actor": "drop-file",
                              "result": "PARKED (forged/missing HMAC)"},
                             bound=200)
                    except Exception:  # noqa: BLE001
                        pass
                    _ack(".err", f"{_dt.datetime.now():%H:%M} forged drop "
                                 f"PARKED — bad/missing HMAC.")
                    return {"action": "forged"}
        except Exception:  # noqa: BLE001
            pass
        try:
            from safe_state import append_jsonl as _ajA
            _ajA(str(BASE / "output" / ".drops.jsonl"),
                 {"at": _dt.datetime.now().isoformat(timespec="seconds"),
                  "actor": "drop-file",
                  "action": "consumed"}, bound=500)
        except Exception:  # noqa: BLE001
            pass
        _d = parse_drop(_txt)
        # F-2 order expiry: a stale phone order holds, never fires.
        try:
            import datetime as _dtX
            _tsx = str((_d.get("ORDER_TS", "") or "")).strip()
            if _tsx:
                _agex = (_dtX.datetime.now() -
                         _dtX.datetime.fromisoformat(_tsx)).total_seconds()
                try:
                    from safe_state import append_jsonl as _ajX
                    _ajX(str(BASE / "output" / ".drops.jsonl"),
                         {"actor": str((_d.get("ORDER_ACTOR", "") or "")
                                       or "phone"),
                          "age_s": round(_agex, 1),
                          "action": _d.get("ACTION", "")}, bound=500)
                except Exception:  # noqa: BLE001
                    pass
                if _agex > ORDER_TTL_S:
                    _ack(".err", f"{_dtX.datetime.now():%H:%M} order "
                                 f"expired ({_agex / 60:.0f}min old) -- "
                                 f"send a fresh one.")
                    try:
                        _f.write_text("", encoding="utf-8")
                    except Exception:  # noqa: BLE001
                        pass
                    return {"action": "expired", "age_s": round(_agex, 1)}
        except Exception:  # noqa: BLE001
            pass
        _action = (_d.get("ACTION", "") or "").lower()
        if _action == "render":
            # Autonomy: empty TOPIC means employees choose (Director
            # issues fresh). No manual scout/pick needed.
            _topic = (_d.get("TOPIC") or "").strip()
            _niche = (_d.get("NICHE", "Finance") or "Finance").strip() \
                or "Finance"
            _voice = (_d.get("VOICE") or "").strip() or None
            if not _topic:
                try:
                    from director import issue as _issue2
                    _fresh = _issue2() or {}
                    _topic = str(_fresh.get("topic") or "")
                    _niche = str(_fresh.get("niche") or _niche)
                    _voice = _fresh.get("voice") or _voice
                except Exception:  # noqa: BLE001
                    pass
            if not _topic:
                _ack(".err", f"{_dt.datetime.now():%H:%M} no topic and "
                             f"Director could not choose.")
                return {"action": "error", "error": "no topic"}
            try:
                _ew = globals().get("_ensure_warm_models")
                if _ew:
                    _ew()
            except Exception:  # noqa: BLE001
                pass
            from studio_agents import run_with_crew
            _r = run_with_crew(
                _topic, _niche, _voice,
                (_d.get("FAST", "") or "").strip() in
                ("1", "true", "yes", "on"), True)
            _ack(".ack", f"{_dt.datetime.now():%H:%M} render "
                         f"{_r.get('verdict')} -> {_r.get('output')}")
            try:
                _f.write_text("", encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            return {"action": "render", "result": _r}
        if _action == "wake":
            from studio_agents import build_crew
            _crew, _ = build_crew()
            _fm = _crew.get("foreman")
            if _d.get("AGENT"):
                _r = _fm.wake_one(_crew, _d["AGENT"], _d,
                                  _d.get("DIRECTIVE", ""))
            else:
                _r = _fm.wake_crew(_crew, _d, _d.get("DIRECTIVE", ""))
            _ack(".ack", f"{_dt.datetime.now():%H:%M} wake "
                         f"{'ok' if _r.get('ok') else 'FAILED'}")
            try:
                _f.write_text("", encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            return {"action": "wake", "result": _r}
        if _action == "table":
            from company import run_table
            _r = run_table(_d.get("TOPIC", ""), _d.get("DIRECTIVE", ""))
            _ack(".ack", f"{_dt.datetime.now():%H:%M} table: "
                         f"{_r.get('ruling', '')[:120]}")
            try:
                _f.write_text("", encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            return {"action": "table", "result": _r}
        _ack(".err", f"{_dt.datetime.now():%H:%M} unclear drop — need "
                     f"ACTION=render|wake|table with TOPIC. Left untouched.")
        return {"action": "unclear"}
    except Exception as e:  # noqa: BLE001
        try:
            _ack(".err", f"{_dt.datetime.now():%H:%M} failed honestly: {e}")
        except Exception:  # noqa: BLE001
            pass
        return {"action": "error", "error": str(e)}


def _stamp_remote(fp, order: dict, extra: dict) -> None:
    """
    Stamp a remote queue file (picked flag / result). Never raises.
    """
    try:
        order.update(extra or {})
        fp.write_text(_json.dumps(order, ensure_ascii=False),
                      encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def json_dumps_short(d: dict) -> str:
    """
    One-line receipt preview (500 chars max). Never raises.
    """
    try:
        return _json.dumps(d, ensure_ascii=False)[:500]
    except Exception:  # noqa: BLE001
        return "{}"


def _report_remote(oid: str, status: str, receipt: str) -> None:
    """
    Report order outcome back to the site (best-effort; local receipts
    are the record of truth). Never raises.
    """
    try:
        import urllib.request as _urR
        _tok = _os.getenv("JOJO_READ_TOKEN", "")
        if _os.environ.get("JOJO_TEST") != "1" and not _tok:
            try:
                for _ln in (BASE / ".env").read_text(
                        encoding="utf-8", errors="ignore").splitlines():
                    if _ln.startswith("JOJO_READ_TOKEN="):
                        _tok = _ln.split("=", 1)[1].strip().strip("\"'")
                        break
            except Exception:  # noqa: BLE001
                pass
        if not _tok:
            return
        # The same law as poll_orders.py: the old literal was a dev tunnel that
        # stopped answering, so this call burned 30 seconds of timeout on every
        # reported order and changed nothing. No configured host means nothing to
        # report to; the local receipt is already the record of truth.
        _host = ""
        for _hn in ("JOJO_PORTAL_URL", "JOJO_SITE_URL"):
            _hv = (_os.getenv(_hn, "") or "").strip().rstrip("/")
            if _hv and ".workers.dev" not in _hv.lower():
                _host = _hv
                break
        if not _host:
            return
        _data = _json.dumps({"id": oid, "status": status,
                             "receipt": (receipt or "")[:500]}).encode()
        _req = _urR.Request(
            _host + "/api/portal/order-done",
            data=_data, method="POST",
            headers={"Content-Type": "application/json",
                     "User-Agent": "JOJO-Poll/1.0",
                     "x-read-token": _tok})
        with _urR.urlopen(_req, timeout=30):
            pass
    except Exception:  # noqa: BLE001
        pass


def consume_remote() -> dict:
    """
    Execute one validated remote order (site -> KV -> home queue).
    Allowlist only (ping/make/workday/stop/retry); 24h TTL (offline
    mornings are legal, rot is not); double-tap guarded; every outcome
    receipted locally AND reported back via order-done (best-effort).
    Never raises.
    """
    try:
        import time as _tR
        _q = BASE / "output" / ".remote_queue"
        if not _q.is_dir():
            return {"action": "none"}
        _cands = sorted(_q.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for _fp in _cands:
            try:
                _o = _json.loads(_fp.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(_o, dict) or _o.get("picked"):
                continue
            _oid = str(_o.get("id", ""))[:16]
            _act = str(_o.get("action", ""))
            if _act not in ("ping", "make", "workday", "stop", "retry"):
                continue
            _age = _tR.time() - int(_o.get("at", 0) or 0)
            if _age < 0:
                _age = 0
            _res = {"action": _act, "id": _oid}
            if _age > 86400:
                _res = {"action": "expired", "id": _oid, "age_s": round(_age, 1)}
                _stamp_remote(_fp, _o, _res)
                _report_remote(_oid, "expired", "older than 24h")
                return _res
            _stamp_remote(_fp, _o, {"picked": True})
            _params = _o.get("params") or {}
            if not isinstance(_params, dict):
                _params = {}
            if _act == "ping":
                _res = {"action": "ping", "id": _oid, "ok": True}
            elif _act == "stop":
                _hit = _stop_all()
                _res = {"action": "stop", "id": _oid, "stopped": _hit}
            elif _act == "retry":
                try:
                    from main import retry_parked as _rp
                    _res = {"action": "retry", "id": _oid,
                            "result": str(_rp())[:300]}
                except Exception as _e:  # noqa: BLE001
                    _res = {"action": "retry", "id": _oid,
                            "error": str(_e)[:200]}
            elif _act == "workday":
                if not _try_claim("workday"):
                    _res = {"action": "workday", "id": _oid,
                            "result": "joined: already running"}
                else:
                    try:
                        from company import start_workday as _sw
                        _r = _sw()
                        _res = {"action": "workday", "id": _oid,
                                "result": str(_r)[:300]}
                    except Exception as _e:  # noqa: BLE001
                        _res = {"action": "workday", "id": _oid,
                                "error": str(_e)[:200]}
                    finally:
                        _release("workday")
            elif _act == "make":
                if not _try_claim("run"):
                    _res = {"action": "make", "id": _oid,
                            "result": "joined: already running"}
                else:
                    try:
                        _topic = str(_params.get("topic", "") or "").strip()
                        _niche = str(_params.get("niche", "") or "Finance").strip() or "Finance"
                        _voice = str(_params.get("voice", "") or "").strip() or None
                        if not _topic:
                            try:
                                from director import issue as _issueR
                                _fresh = _issueR() or {}
                                _topic = str(_fresh.get("topic") or "")
                                _niche = str(_fresh.get("niche") or _niche)
                                _voice = _fresh.get("voice") or _voice
                            except Exception:  # noqa: BLE001
                                pass
                        if not _topic:
                            _res = {"action": "make", "id": _oid,
                                    "error": "no topic and Director chose none"}
                        else:
                            try:
                                _ew = globals().get("_ensure_warm_models")
                                if _ew:
                                    _ew()
                            except Exception:  # noqa: BLE001
                                pass
                            from studio_agents import run_with_crew as _rwR
                            _rr = _rwR(_topic, _niche, _voice, True, True)
                            _res = {"action": "make", "id": _oid,
                                    "verdict": str(_rr.get("verdict", "")),
                                    "output": str(_rr.get("output", ""))[:200]}
                    except Exception as _e:  # noqa: BLE001
                        _res = {"action": "make", "id": _oid,
                                "error": str(_e)[:200]}
                    finally:
                        _release("run")
            _stamp_remote(_fp, _o, _res)
            _report_remote(_oid, "done" if "error" not in _res else "error",
                           json_dumps_short(_res))
            try:
                from safe_state import append_jsonl as _ajR
                _ajR(str(BASE / "output" / ".remote_receipts.jsonl"),
                     {"at": _dt.datetime.now().isoformat(timespec="seconds"),
                      "id": _oid, "action": _act, "result": _res},
                     bound=500)
            except Exception:  # noqa: BLE001
                pass
            return _res
        return {"action": "none"}
    except Exception as _e:  # noqa: BLE001
        return {"action": "error", "error": str(_e)[:200]}


def poll_forever(interval: int = 30) -> None:
    """Watch the drop forever. Never raises out (Ctrl+C stops)."""
    print(f"Foreman polling {drop_file()} every {interval}s. Ctrl+C stops.")
    try:
        while True:
            try:
                _r = consume_once()
                if _r.get("action") not in ("none", "empty"):
                    print(f"  consumed: {_r.get('action')}")
                _rr = consume_remote()
                if _rr.get("action") not in ("none",):
                    print(f"  remote: {_rr.get('action')}")
            except Exception:  # noqa: BLE001
                pass
            _time.sleep(interval)
    except KeyboardInterrupt:
        print("Poll stopped.")
    except Exception:  # noqa: BLE001
        pass


def _try_claim(kind: str) -> bool:
    """Double-tap guard: only one long job (run/workday) at a time.
    Returns True when the caller owns the job. Never raises."""
    try:
        import threading as _th2
        _lk = getattr(_try_claim, "_lk", None)
        if _lk is None:
            _lk = _th2.Lock()
            _try_claim._lk = _lk
        _busy = getattr(_try_claim, "_busy", None)
        if _busy is None:
            _busy = set()
            _try_claim._busy = _busy
        with _lk:
            if kind in _busy:
                return False
            _busy.add(kind)
            return True
    except Exception:  # noqa: BLE001
        return True


def _release(kind: str) -> None:
    """Release a guard claim. Never raises."""
    try:
        _lk = getattr(_try_claim, "_lk", None)
        _busy = getattr(_try_claim, "_busy", None)
        if _lk is not None and _busy is not None:
            with _lk:
                _busy.discard(kind)
    except Exception:  # noqa: BLE001
        pass


_STOPS: dict = {}
_STOPS_LK = None


def _stop_event_for(kind: str):
    """Shared stop event for a long job kind (run/workday share "job").
    Created on demand, thread-safe. Never raises (returns None instead)."""
    global _STOPS_LK
    try:
        import threading as _thS
        if _STOPS_LK is None:
            _STOPS_LK = _thS.Lock()
        with _STOPS_LK:
            _ev = _STOPS.get(kind)
            if _ev is None:
                _ev = _thS.Event()
                _STOPS[kind] = _ev
            return _ev
    except Exception:  # noqa: BLE001
        return None


def _stop_forget(kind: str) -> None:
    """Drop a finished job's stop event. Never raises."""
    try:
        global _STOPS_LK
        if _STOPS_LK is not None:
            with _STOPS_LK:
                _STOPS.pop(kind, None)
    except Exception:  # noqa: BLE001
        pass


def _stop_all() -> list:
    """Set every live stop event. Returns kinds stopped. Never raises."""
    _hit = []
    try:
        global _STOPS_LK
        if _STOPS_LK is not None:
            with _STOPS_LK:
                _items = list(_STOPS.items())
            for _k, _ev in _items:
                try:
                    _ev.set()
                    _hit.append(_k)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        pass
    return _hit


def _heartbeat(note, stop, poll_s: int = 60, rounds: int = 20) -> None:
    """Live pulse for long jobs: every minute, one line about what
    actually grew (pieces ready, video size) — and every ~3rd minute even
    when nothing grew, so a stalled-but-alive run (model loading, slow
    sourcing) never looks dead on the phone. Never raises."""
    try:
        import time as _t4
        _t0 = _t4.time()
        _last_cuts, _last_mb, _quiet = 0, 0.0, 0
        for _ in range(max(1, rounds)):
            if stop.is_set():
                return
            _t4.sleep(poll_s)
            if stop.is_set():
                return
            try:
                _cuts = len(list((BASE / "output").glob("cut_*.mp4")))
                _mps = [p for p in (BASE / "output").glob("*.mp4")
                        if not p.name.startswith("cut_")]
                _big = max((p.stat().st_size for p in _mps
                            if p.stat().st_mtime >= _t0 - 120),
                           default=0) / 1048576
                _mins = int((_t4.time() - _t0) / 60)
                if _cuts != _last_cuts or _big > _last_mb + 0.5:
                    note(f"Still working ({_mins}m): {_cuts} pieces ready, "
                         f"video {_big:.1f}MB")
                    _last_cuts, _last_mb, _quiet = _cuts, _big, 0
                else:
                    _quiet += 1
                    if _quiet >= 3:
                        note(f"Still alive ({_mins}m): {_cuts} clips cut "
                             f"so far — models/loading, not stuck")
                        _quiet = 0
                # JARVIS speaks on the bus too — the Eye, Talk and Map
                # read the bus, not this log. Without this the crew works
                # minutes of silence and JARVIS looks dead.
                try:
                    from studio_agents import Bus as _BusHB
                    _BusHB().send("JARVIS", "all", "note",
                                  f"render pulse ({_mins}m): {_cuts} clips, "
                                  f"render {_big:.1f}MB"[:160])
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def _last_result_html(raw: bool = False) -> str:
    """Last phone action as HTML (survives refresh). A running job shows
    an amber WORKING state — never green — until _report overwrites it.
    Details pass through the friendly translator unless raw (?raw=1:
    codes stay codes for engineers). Never raises."""
    try:
        import html as _h
        try:
            from studio_agents import friendly as _fr3
        except Exception:  # noqa: BLE001
            _fr3 = None
        _pf = BASE / "output" / ".phone_result.json"
        if not _pf.exists():
            return ""
        _d = _json.loads(_pf.read_text(encoding="utf-8") or "{}")
        if not _d.get("action"):
            return ""
        _det = str(_d.get("detail", ""))[:150]
        try:
            if _fr3 is not None and not raw:
                _det = _fr3(_det)
        except Exception:  # noqa: BLE001
            pass
        if str(_d.get("state", "")) == "working":
            return (f"<div class='result warn'>{_icon("hour", "%%MUTED%%")} "
                    f"{_h.escape(str(_d.get('action')))} — working "
                    f"({_h.escape(str(_d.get('time', '')))})<br>"
                    f"{_h.escape(_det)}</div>")
        _ok = _d.get("ok")
        if _ok is None:
            return (f"<div class='result warn'>{_icon("hour", "%%MUTED%%")} "
                    f"{_h.escape(str(_d.get('action')))} — working "
                    f"({_h.escape(str(_d.get('time', '')))})<br>"
                    f"{_h.escape(_det)}</div>")
        _ok = bool(_ok)
        # Stale results stop impersonating the present: older than 12h
        # renders muted with age, never as the current state.
        try:
            import datetime as _dtS
            _age_h = (_dtS.datetime.now() - _dtS.datetime.fromisoformat(
                str(_d.get("time", "")))).total_seconds() / 3600
        except Exception:  # noqa: BLE001
            _age_h = -1
        _age_txt = ""
        if _age_h >= 0:
            _age_txt = (f"{int(_age_h)}h ago" if _age_h >= 1
                        else f"{int(_age_h * 60)}m ago")
        if _age_h > 12:
            _cls = "result warn"
        _mark = _icon("check", "%%OK%%") if _ok else _icon("cross", "%%BAD%%")
        return (f"<div class='{_cls}'>{_mark} "
                f"{_h.escape(str(_d.get('action')))} — "
                f"{'done' if _ok else 'FAILED'} "
                f"({_h.escape(str(_d.get('time', '')))}"
                f"{', ' + _age_txt if _age_txt else ''})<br>"
                f"{_h.escape(_det)}</div>")
    except Exception:  # noqa: BLE001
        return ""


_PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<link rel=manifest href="/manifest.json">
<meta name=theme-color content="%%CANVAS%%">
<title>JOJO One-Tap — Foreman</title>
<style>%%CSS%%</style></head><body>
<div class=sticky><h2>%%ICON:shield%% JOJO One-Tap — Foreman</h2>
<div id=pills><span class="pill idle"><svg width='11' height='11' viewBox='0 0 12 12' style='vertical-align:0'><circle cx='6' cy='6' r='5' fill='currentColor'/></svg> …</span></div>
<div><small>%%PHONE%%</small></div>
<div>%%DIRECTIVE%%</div>
<div id=live-result>%%RESULT%%</div></div>
<div class=card><h3>%%ICON:shield%% Make — one video at a time</h3>
<form method=post action=/run><button><svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><path d='M4 2.5l9 5.5-9 5.5z' fill='currentColor'/></svg> Make 1 video now<small>from the current job · posts it · 3-8 min · tap once</small></button></form>
<form method=post action=/workday style="margin-top:10px"><button class=ghost><svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><circle cx='8' cy='8' r='3.5' fill='currentColor'/></svg> Start the day's work<small>4 videos · ~1hr · tap once</small></button></form>
<div class=cap>Tap once. Tapping twice doesn't start two jobs. Watch progress below.</div></div>
<details class=more><summary>More checks — safe, start nothing big</summary>
<div class=card><h3>%%ICON:shield%% Checks</h3>
<div class=grid2>
<form method=post action=/wake><button class=ghost>%%ICON:hour%% Morning check<small>team hello · 10s · makes nothing</small></button></form>
<form method=post action=/exam><button class=ghost>%%ICON:cap%% Skills check<small>tests the team · 1-3 min</small></button></form>
<form method=post action=/table><button class=ghost>%%ICON:scale%% Group vote<small>team judges · 30s · Go means make it</small></button></form>
<form method=post action=/kpi><button class=ghost>%%ICON:chart%% Scores + winners<small>scores · top-3 · 10s</small></button></form>
</div>
<form method=post action=/study-pack style="margin-top:10px"><button class=ghost>%%ICON:book%% Teach the crew<small>fresh reading · 1 min · how the team remembers</small></button></form>
<div class=cap>Good order: Check → Skills → Vote → Make → Scores. Teaching anytime.</div></div>
<div class=card><h3>%%ICON:screen%% This PC <span class=tag>safe</span></h3>
<form method=post action=/desktop><button class=ghost>%%ICON:screen%% Open the big-screen app<small>same team, big screen · does nothing if already open</small></button></form>
<div class=cap>Same company, big screen. The server and the app are two doors into the same rooms.</div></div>
</details>
<div class=card><h3>%%ICON:eye%% Watch — safe, starts nothing</h3>
<div class=grid3>
<form method=get action=/jarvis><button class=nav>%%ICON:spark%%<br>Jarvis</button></form>
<form method=get action=/company><button class=nav>%%ICON:building%%<br>Company</button></form>
<form method=get action=/crew><button class=nav>%%ICON:people%%<br>Crew + start 1</button></form>
<form method=get action=/talk><button class=nav>%%ICON:bubble%%<br>Chat</button></form>
<form method=get action=/academy><button class=nav>%%ICON:cap%%<br>School</button></form>
<form method=get action=/map><button class=nav>%%ICON:pin%%<br>Map</button></form>
<form method=get action=/workday><button class=nav><svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><circle cx='8' cy='8' r='3.5' fill='currentColor'/></svg><br>Day plan</button></form>
<form method=get action=/eye><button class=nav>%%ICON:eye%%<br>Live view</button></form>
<form method=get action=/qr><button class=nav>QR<br>Phone QR</button></form>
<form method=get action=/link><button class=nav>%%ICON:link%%<br>Away link</button></form>
</div>
<div class=cap>Live view: Jarvis. To start one helper: Crew. To order by typing: Live view → Send.</div></div>
<small>%%STATUS%% (live — updates in place)</small><pre id=live-log>%%LOG%%</pre>
<script>
// L-1 fetch, not refresh: swap live nodes in place every 15s. Focus
// inside a node freezes its swaps (typing never loses the cursor);
// scroll position is untouched (no reload, ever).
async function live(){
 try{
  var r=await fetch(location.pathname,{headers:{'X-Live':'1'}});
  var t=await r.text();
  var d=new DOMParser().parseFromString(t,'text/html');
  ['live-result','live-log'].forEach(function(id){
   var fresh=d.getElementById(id), cur=document.getElementById(id);
   if(!fresh||!cur)return;
   if(cur.contains(document.activeElement))return;
   if(fresh.innerHTML!==cur.innerHTML)cur.innerHTML=fresh.innerHTML;
  });
 }catch(e){}
}
setInterval(live,15000);
async function pill(){try{var r=await fetch('/api/panel');var S=await r.json();
var st=(S.status||{}),lk=(S.lock||{}),busy=(S.busy||[]);
var running=lk.held||busy.length>0||st.working;
document.getElementById('pills').innerHTML=running
?'<span class="pill busy"><svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="currentColor"/></svg> BUSY — making a video</span>'+(lk.held?' <span class="pill lock"><svg width="11" height="11" viewBox="0 0 16 16" style="vertical-align:-1px"><rect x="3" y="7" width="10" height="7" rx="1.5" fill="currentColor"/><path d="M5.5 7V5a2.5 2.5 0 015 0v2" stroke="currentColor" stroke-width="1.8" fill="none"/></svg> busy making a video</span>':'')
:'<span class="pill idle"><svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="currentColor"/></svg> FREE — team standing by</span>';}catch(e){}}
setInterval(pill,4000);pill();
</script></body></html>"""


_EYE_PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Live view</title>
<style>%%CSS%%</style></head><body>
<h2>◉ Live view</h2>
<div>I'm JARVIS. I listen when you call and keep an eye on everything.
Type below like you talk — I'll translate it for the team.</div>
<pre id=live>%%EYE%%</pre>
<script>
// L-1 fetch, not refresh: eye updates in place every 10s. Typing in
// the order box never loses focus (focus inside #live freezes swaps).
async function live(){
 try{
  var r=await fetch(location.pathname);
  var t=await r.text();
  var d=new DOMParser().parseFromString(t,'text/html');
  var fresh=d.getElementById('live'), cur=document.getElementById('live');
  if(!fresh||!cur)return;
  if(cur.contains(document.activeElement))return;
  if(fresh.innerHTML!==cur.innerHTML)cur.innerHTML=fresh.innerHTML;
 }catch(e){}
}
setInterval(live,10000);</script>
<form method=post action=/order>
<input name=order placeholder="e.g. make the gumball video fast — or just type a topic">
<button>SEND ORDER</button></form>
<form method=get action=/><button class=ghost>« BACK TO ONE-TAP</button></form>
<small>%%STATUS%%</small></body></html>"""


def _godseye() -> str:
    """Human-language live status: pulse, progress, directive, crew roll,
    clubhouse, lessons, rooms tail, disk. No jargon without translation.
    Never raises."""
    _lines = []
    try:
        _lines.append("— JARVIS sees all —")
        try:
            import datetime as _dt2
            _now2 = _dt2.datetime.now()
            _pulse, _talklast = "quiet — nothing spoken yet", []
            try:
                _tl = (BASE / "output" / ".crew_talk.jsonl").read_text(
                    encoding="utf-8", errors="replace").splitlines()
                for _ln in _tl[-5:]:
                    try:
                        _m = _json.loads(_ln)
                        try:
                            from studio_agents import friendly as _fr
                            _tb = _fr(str(_m.get("body") or ''))[:90]
                        except Exception:  # noqa: BLE001
                            _tb = str(_m.get("body") or '')[:90]
                        _talklast.append(f"{_m.get('from') or 'crew'}: {_tb}")
                    except Exception:  # noqa: BLE001
                        pass
                if _tl:
                    _lm = _json.loads(_tl[-1])
                    _mt = None
                    for _fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
                        try:
                            _mt = _dt2.datetime.strptime(
                                f"{_now2.date()} {_lm.get('t', '00:00')}",
                                _fmt)
                            break
                        except Exception:  # noqa: BLE001
                            pass
                    _age = int((_now2 - _mt).total_seconds()) if _mt else -1
                    try:
                        from studio_agents import friendly as _fr2
                        _pb = _fr2(str(_lm.get("body") or ''))[:80]
                    except Exception:  # noqa: BLE001
                        _pb = str(_lm.get("body") or '')[:80]
                    _pulse = (f"last spoke {_age}s ago "
                              f"({_lm.get('from') or 'crew'}: {_pb})"
                              if _age >= 0 else "speaking now")
            except Exception:  # noqa: BLE001
                pass
            _lines.append(f"Pulse: {_pulse}")
            try:
                _w = _json.loads((BASE / "output" / ".workday.json")
                                 .read_text(encoding="utf-8"))
                _p = (_w.get("produce") or {})
                if _p.get("state") == "working":
                    _lines.append(f"Progress: "
                                  f"{(_p.get('detail') or '')[:100]}")
            except Exception:  # noqa: BLE001
                pass
            try:
                _r = _json.loads((BASE / "output" / ".phone_result.json")
                                 .read_text(encoding="utf-8"))
                if _r.get("action"):
                    _stW = ("working…" if _r.get("ok") is None else
                            ("done" if _r.get("ok") else "FAILED"))
                    _lines.append(
                        f"Last order: {_r.get('action')} "
                        f"{_stW} "
                        f"({_r.get('time', '')}) — "
                        f"{str(_r.get('detail') or '')[:90]}")
            except Exception:  # noqa: BLE001
                pass
            for _t in _talklast:
                _lines.append(f"Heard: {_t}")
        except Exception:  # noqa: BLE001
            pass
        try:
            _d = _json.loads((BASE / "output" / ".directive.json")
                             .read_text(encoding="utf-8"))
            # A directive file that exists but carries no topic is not a job.
            # Printed raw, that gap read "Job: [None] None (None)" on the phone
            # panel -- the interpreter's own word for a missing value, on the
            # face of a product. Same words a person would use instead.
            _lines.append(f"Job: [{_d.get('niche') or 'any'}] "
                          f"{_d.get('topic') or 'no topic named yet'} "
                          f"({_d.get('date') or 'unscheduled'})")
        except Exception:  # noqa: BLE001
            _lines.append("Orders: none issued yet.")
        try:
            from studio_agents import build_crew, examine
            _c, _ = build_crew()
            _r = examine(_c)
            _cert = sum(1 for v in _r.values() if v.get("pass"))
            _lines.append(f"Team: {_cert}/{len(_r)} ready.")
        except Exception as e:  # noqa: BLE001
            _lines.append(f"Team: roll call failed honestly ({e}).")
        try:
            _ct = (BASE / "output" / ".clubhouse.txt").read_text(
                encoding="utf-8", errors="replace").strip().splitlines()
            _lines.append("Winners: " + (" | ".join(_ct[1:4])
                                           if len(_ct) > 1 else "no scores yet"))
        except Exception:  # noqa: BLE001
            _lines.append("Winners: no scores yet.")
        try:
            _mem = _json.loads((BASE / "output" / ".agent_lessons.json")
                               .read_text(encoding="utf-8")) or []
            _lines.append(f"What the team remembers: {len(_mem)} notes.")
        except Exception:  # noqa: BLE001
            _lines.append("What the team remembers: empty.")
        try:
            _rl = (BASE / "output" / ".rooms.jsonl").read_text(
                encoding="utf-8", errors="replace").strip().splitlines()
            _last = _rl[-3:] if _rl else []
            for _row in _last:
                try:
                    _e = _json.loads(_row)
                    _lines.append(f"Rooms: {_e.get('room') or 'unnamed room'} — "
                                  f"{(_e.get('event') or '')[:80]}")
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
        try:
            import shutil as _sh
            _free = _sh.disk_usage(str(BASE / "output")).free // 10**9
            _vids = len(list((BASE / "output").glob("*_final.mp4")))
            _lines.append(f"Vault: {_vids} finished videos, {_free}GB space left.")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(_lines) or "JARVIS is waking up."


def _human_order(text: str) -> dict:
    """Translate a human order into a drop directive. render/wake/table
    by intent words; everything else becomes a wake directive for the
    Foreman to interpret. Returns the drop dict. Never raises."""
    try:
        _t = (text or "").strip()
        _low = _t.lower()
        if any(w in _low for w in ("render", "make", "produce", "generate",
                                   "video")):
            _topic = _t
            for _w in ("render", "make", "produce", "generate", "video",
                       "please", "now", "fast"):
                import re as _re
                _topic = _re.sub(rf"\b{_w}\b", "", _topic,
                                 flags=_re.I).strip(" :,-")
            return {"ACTION": "render", "NICHE": "Finance",
                    "TOPIC": _topic or _t, "VOICE": "", "FAST": "1",
                    "AGENT": "", "DIRECTIVE": _t}
        if any(w in _low for w in ("wake", "check", "exam", "review",
                                   "fix", "clean")):
            return {"ACTION": "wake", "AGENT": "", "DIRECTIVE": _t,
                    "NICHE": "", "TOPIC": "", "VOICE": "", "FAST": ""}
        if "table" in _low or "meet" in _low:
            return {"ACTION": "table", "TOPIC": _t, "DIRECTIVE": _t,
                    "NICHE": "", "VOICE": "", "FAST": "", "AGENT": ""}
        if len(_t) > 12:
            # Bare topic text ("gumball machines side hustle"): no intent
            # verb, but clearly an order — render it as written. Short
            # chatter ("hello?") stays a harmless wake check.
            return {"ACTION": "render", "NICHE": "Finance",
                    "TOPIC": _t, "VOICE": "", "FAST": "1",
                    "AGENT": "", "DIRECTIVE": _t}
        return {"ACTION": "wake", "AGENT": "", "DIRECTIVE": _t,
                "NICHE": "", "TOPIC": "", "VOICE": "", "FAST": ""}
    except Exception:  # noqa: BLE001
        return {"ACTION": "wake", "AGENT": "", "DIRECTIVE": text or "",
                "NICHE": "", "TOPIC": "", "VOICE": "", "FAST": ""}


_NAV = ("<div style='margin:10px 0;white-space:nowrap;overflow-x:auto;"
        "padding-bottom:6px'>"
        "<a href='/' style='color:%%ACCENT%%;margin-right:12px'>One-Tap</a>"
        "<a href='/jarvis' style='color:%%ACCENT%%;margin-right:12px'>Jarvis</a>"
        "<a href='/eye' style='color:%%ACCENT%%;margin-right:12px'>Live view</a>"
        "<a href='/crew' style='color:%%ACCENT%%;margin-right:12px'>Helpers</a>"
        "<a href='/company' style='color:%%ACCENT%%;margin-right:12px'>Team</a>"
        "<a href='/talk' style='color:%%ACCENT%%;margin-right:12px'>Chat</a>"
        "<a href='/workday' style='color:%%ACCENT%%;margin-right:12px'>Day</a>"
        "<a href='/map' style='color:%%ACCENT%%;margin-right:12px'>Map</a>"
        "<a href='/doctor' style='color:%%ACCENT%%;margin-right:12px'>Health</a>"
        "<a href='/memory' style='color:%%ACCENT%%;margin-right:12px'>Memory</a>"
        "<a href='/student' style='color:%%ACCENT%%;margin-right:12px'>Student</a>"
        "<a href='/qr' style='color:%%ACCENT%%;margin-right:12px'>QR</a>"
        "<a href='/academy' style='color:%%ACCENT%%;margin-right:12px'>School</a>"
        "<span style='color:%%MUTED%%'>Channel:</span> "
        "<a href='?chan=main' style='color:%%ACCENT%%;margin-right:8px'>main</a>"
        "<a href='?chan=chan2' style='color:%%ACCENT%%'>chan2</a></div>")


def rotate_portal_pass(actor: str = "owner") -> str:
    """Mint a fresh JOJO_WEB_PASS into .env (atomic rewrite of the line,
    append if missing) + rotations receipt. Old password dies on next
    serve restart (env read at boot). Never prints the secret. Never
    raises."""
    import datetime as _dtR
    import secrets as _sec
    try:
        _new = _sec.token_hex(12)
        _env = BASE / ".env"
        _lines = []
        try:
            _lines = _env.read_text(encoding="utf-8").splitlines()
        except Exception:  # noqa: BLE001
            pass
        _seen = False
        _out = []
        for _ln in _lines:
            if _ln.strip().startswith("JOJO_WEB_PASS="):
                _out.append(f"JOJO_WEB_PASS={_new}")
                _seen = True
            else:
                _out.append(_ln)
        if not _seen:
            _out.append(f"JOJO_WEB_PASS={_new}")
        _tmp = str(_env) + ".rot"
        with open(_tmp, "w", encoding="utf-8") as _f:
            _f.write("\n".join(_out) + "\n")
        _os.replace(_tmp, str(_env))
        # Rotation revokes every live session: new password, new room.
        try:
            _sessions_revoke_all(actor)
        except Exception:  # noqa: BLE001
            pass
        try:
            from safe_state import append_jsonl as _ajR
            _ajR(str(BASE / "output" / ".portal_rotations.jsonl"),
                 {"at": _dtR.datetime.now().isoformat(timespec="seconds"),
                  "actor": str(actor or "owner")}, bound=50)
        except Exception:  # noqa: BLE001
            pass
        return ("portal password rotated (receipt filed). Restart serve "
                "to arm it; the secret never prints.")
    except Exception as e:  # noqa: BLE001
        return f"rotation failed honestly: {e}"


def _sessions_load() -> dict:
    """Session store + revoke list. Never raises."""
    try:
        from safe_state import read_json as _rjS
        _d = _rjS(str(BASE / "output" / ".sessions.json"), {})
        return _d if isinstance(_d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _sessions_save(d: dict) -> None:
    try:
        from safe_state import write_json as _wjS
        _wjS(str(BASE / "output" / ".sessions.json"), d or {})
    except Exception:  # noqa: BLE001
        pass


def _session_check(cookie_header: str = "") -> tuple:
    """Validate SITE_SESSION cookie. Returns (ok, reason). Idle 24h,
    absolute 7d, revoked list honored. Touches last_seen on pass.
    Never raises."""
    try:
        import time as _tS
        _tok = ""
        try:
            for _part in str(cookie_header or "").split(";"):
                _k, _, _v = _part.strip().partition("=")
                if _k.strip() == "SITE_SESSION" and _v.strip():
                    _tok = _v.strip()[:64]
                    break
        except Exception:  # noqa: BLE001
            pass
        if not _tok:
            return False, "no-cookie"
        try:
            _rev = _sessions_load().get("_revoked", []) or []
            if _tok in _rev:
                return False, "revoked"
        except Exception:  # noqa: BLE001
            pass
        _d = _sessions_load()
        _s = _d.get(_tok) or {}
        if not _s:
            try:
                from safe_state import append_jsonl as _ajF
                _ajF(str(BASE / "output" / ".drops_forged.jsonl"),
                     {"actor": "web",
                      "result": "PARKED (forged cookie)"}, bound=200)
            except Exception:  # noqa: BLE001
                pass
            return False, "forged-cookie"
        _now = _tS.time()
        try:
            _age_idle = _now - float(_s.get("seen", 0) or 0)
            _age_abs = _now - float(_s.get("created", 0) or 0)
        except Exception:  # noqa: BLE001
            return False, "bad-clock"
        if _age_abs > 7 * 86400:
            return False, "expired-absolute"
        if _age_idle > 24 * 3600:
            return False, "expired-idle"
        try:
            _s["seen"] = _now
            _d[_tok] = _s
            _sessions_save(_d)
        except Exception:  # noqa: BLE001
            pass
        return True, "cookie"
    except Exception:  # noqa: BLE001
        return False, "error"


def _session_mint() -> str:
    """Mint a session token (32B hex), store with timestamps. The
    secret value never logs. Never raises ("" on failure)."""
    try:
        import secrets as _secS
        import time as _tS2
        _tok = _secS.token_hex(32)
        _d = _sessions_load()
        _now = _tS2.time()
        _d[_tok] = {"created": _now, "seen": _now}
        _sessions_save(_d)
        return _tok
    except Exception:  # noqa: BLE001
        return ""


def _sessions_revoke_all(actor: str = "owner") -> int:
    """One-tap revoke: every live token moves to the revoke list.
    Rotation (password change) calls this too. Returns count revoked.
    Never raises."""
    try:
        import datetime as _dtRv
        _d = _sessions_load()
        _live = [k for k in _d.keys() if not k.startswith("_")]
        _rev = set(_d.get("_revoked", []) or [])
        for _k in _live:
            _rev.add(_k)
            try:
                del _d[_k]
            except Exception:  # noqa: BLE001
                pass
        _d["_revoked"] = sorted(list(_rev))[-200:]
        _sessions_save(_d)
        try:
            from safe_state import append_jsonl as _ajRv
            _ajRv(str(BASE / "output" / ".portal_rotations.jsonl"),
                  {"at": _dtRv.datetime.now().isoformat(timespec="seconds"),
                   "actor": str(actor or "owner"),
                   "action": "revoke-all",
                   "count": len(_live)}, bound=50)
        except Exception:  # noqa: BLE001
            pass
        return len(_live)
    except Exception:  # noqa: BLE001
        return 0


def _doctor_html() -> str:
    """Health tab: traffic-light readout of the house checks. Display
    only: runs health.run_all() (already read-only) and renders. Never
    raises, never changes anything."""
    try:
        from health import run_all as _ra
        _rows = []
        for _c in _ra() or []:
            try:
                _n, _ok, _d = _c[0], bool(_c[1]), str(_c[2])[:140]
            except Exception:  # noqa: BLE001
                continue
            # A green dot and a red dot are the same shape in two colours,
            # which is the one signal a colorblind reader cannot take. The
            # house marks are a tick and a cross, in those colours.
            _dot = (_icon("check", "%%OK%%") if _ok
                    else _icon("cross", "%%BAD%%"))
            _rows.append(f"<div>{_dot} <b>{_n}</b><br><small>{_d}</small>"
                         f"</div>")
        _body = "".join(_rows) or "<div>No checks came back.</div>"
    except Exception as e:  # noqa: BLE001
        _body = f"<div>Health check couldn't run ({e}).</div>"
    # MEGA-C per-channel lane status: token present vs owner-pending.
    try:
        from channels import registry as _cregD
        import os as _osD
        for _cid, _ce in (_cregD() or {}).items():
            _tok = str((_ce or {}).get("oauth_token", "token.json"))
            _tp = _tok if _osD.path.isabs(_tok) else str(BASE / _tok)
            _ok = _osD.path.exists(_tp)
            _dot = ("<svg width='11' height='11' viewBox='0 0 12 12' "
                    "style='vertical-align:0'><circle cx='6' cy='6' r='5' "
                    f"fill='{('%%OK%%' if _ok else '%%BAD%%')}'/></svg>")
            _body += (f"<div>{_dot} <b>channel {_cid}</b>"
                      f"<br><small>{'login linked' if _ok else 'waiting on owner: create channel + consent'}"
                      f" ({_tok})</small></div>")
    except Exception:  # noqa: BLE001
        pass
    return (f"<div class=card>{_body}</div>"
            "<div class=cap>Green = fine. Red = needs a look. Nothing here "
            "changes anything — it's a checkup, not surgery.</div>")


def _student_html(chan: str = "main") -> str:
    """Student monitor tab: verdict, best score, rounds, stream, gate,
    graduation progress. Display only: reads loop.json + gate + train
    rows, writes nothing. Never raises."""
    try:
        import json as _jsS
        import os as _osS
        try:
            from channels import channel_dir as _cdS
            _fg = _osS.path.join(_cdS(chan), ".forge")
        except Exception:  # noqa: BLE001
            _fg = _osS.path.join(str(BASE / "output"), ".forge")
        _loop, _gate = {}, {}
        try:
            with open(_osS.path.join(_fg, "loop.json"),
                      encoding="utf-8") as _lf:
                _loop = _jsS.loads(_lf.read()) or {}
        except Exception:  # noqa: BLE001
            pass
        try:
            with open(_osS.path.join(_fg, "gate.json"),
                      encoding="utf-8") as _gf2:
                _gate = _jsS.loads(_gf2.read()) or {}
        except Exception:  # noqa: BLE001
            pass
        _verdict = str(_loop.get("verdict",
                                 _gate.get("verdict", "HOLD")))
        _best = (_loop.get("best") or {})
        _rounds = _loop.get("rounds", []) or []
        _gpu = sum(1 for _r in _rounds
                   if str(_r.get("device", "")) != "cpu")
        _cpu = sum(1 for _r in _rounds
                   if str(_r.get("device", "")) == "cpu")
        # Session timing: averages over stamped rounds only. History
        # before the stopwatch has no clock and is never backfilled.
        _timed_r = [ _r for _r in _rounds
                     if isinstance(_r.get("elapsed_s"), (int, float)) ]
        _tline = "no timed sessions yet — averaging starts next round."
        try:
            if _timed_r:
                def _avg(_rs):
                    return sum(_r["elapsed_s"] for _r in _rs) / len(_rs)
                _all = _avg(_timed_r)
                _g = [_r for _r in _timed_r
                      if str(_r.get("device", "")) != "cpu"]
                _c = [_r for _r in _timed_r
                      if str(_r.get("device", "")) == "cpu"]
                _long = max(_timed_r, key=lambda _r: _r["elapsed_s"])
                _short = min(_timed_r, key=lambda _r: _r["elapsed_s"])
                _half = max(1, len(_timed_r) // 2)
                _trend = _avg(_timed_r[-_half:]) - _avg(_timed_r[:-_half]) \
                    if len(_timed_r) > 1 else 0.0
                _arrow = ("getting slower" if _trend > 60 else
                          ("getting faster" if _trend < -60 else "steady"))
                _since = min(str(_r.get("t_start", "?")) for _r in _timed_r)
                _tline = (f"averaging since {_since}, {len(_timed_r)} "
                          f"rounds: {_all / 60:.1f} min/session"
                          + (f" (GPU {_avg(_g) / 60:.1f}m" if _g else "")
                          + (f" · CPU {_avg(_c) / 60:.1f}m" if _c else "")
                          + (")" if (_g or _c) else "")
                          + f" · longest {_long['elapsed_s'] / 60:.1f}m "
                          f"(r{_long.get('n', '?')}) · shortest "
                          f"{_short['elapsed_s'] / 60:.1f}m · {_arrow}")
        except Exception:  # noqa: BLE001
            pass
        _train_n, _last_train = 0, ""
        try:
            _tp = _osS.path.join(_fg, "train.jsonl")
            if _osS.path.exists(_tp):
                with open(_tp, encoding="utf-8",
                          errors="replace") as _tf:
                    _ls = _tf.read().splitlines()
                _train_n = sum(1 for _l in _ls if _l.strip())
                _last_train = _dt.datetime.fromtimestamp(
                    _osS.path.getmtime(_tp)).strftime("%m-%d %H:%M")
        except Exception:  # noqa: BLE001
            pass
        try:
            from proc import locked as _lkS
            _held, _ = _lkS()
        except Exception:  # noqa: BLE001
            _held = False
        _state = ("resting (renders run first)" if _held
                  else ("studying" if _verdict == "HOLD" else "studying"))
        _grad = ("graduated — leading" if False else
                 "propose → judge → lead: hooks live, switch off "
                 "(crew leads until ordered)")
        _pill = ("<span class=\"pill idle\"><svg width='11' height='11' viewBox='0 0 12 12' style='vertical-align:0'><circle cx='6' cy='6' r='5' fill='currentColor'/></svg> HOLD — studying</span>"
                 if _verdict == "HOLD" else
                 f"<span class=\"pill busy\"><svg width='11' height='11' viewBox='0 0 12 12' style='vertical-align:0'><circle cx='6' cy='6' r='5' fill='currentColor'/></svg> {_verdict}</span>")
        _hist = "".join(
            f"<div><small>r{_r.get('n', '?')} · "
            f"{_r.get('device') or '—'} · "
            f"{round(float(_r.get('eval_loss')), 3) if _r.get('eval_loss') is not None else '—'} · "
            f"{_r.get('verdict', '')}</small></div>"
            for _r in _rounds[-8:]) or "<div><small>No rounds yet.</small></div>"
        try:
            _best_loss = round(float(_best.get("eval_loss")), 3)
        except Exception:  # noqa: BLE001
            _best_loss = "?"
        _body = (
            f"<div class=card><h3>Now</h3><div>{_pill}</div>"
            f"<div>{_state}; best score "
            f"{_best_loss} "
            f"({_best.get('at', '?')})</div>"
            f"{_loop_banner()}"
            f"</div>"
            f"<div class=card><h3>Training</h3><div>{_train_n} rows · "
            f"last fed {_last_train or '?'} · GPU rounds {_gpu} · "
            f"CPU micro {_cpu}</div></div>"
            f"<div class=card><h3>Rounds</h3>{_hist}</div>"
            f"{_student_extra(_fg, _rounds)}"
            f"<div class=card><h3>Session time</h3><div>{_tline}</div>"
            f"<div><small>Overhead is now visible so it can be worked "
            f"down — same doctrine as retention.</small></div></div>"
            f"<div class=card><h3>Graduation</h3><div>{_grad}</div>"
            f"<div><small>Gate: {str(_gate.get('verdict', '?'))} · "
            f"exam bar holds.</small></div></div>")
    except Exception as e:  # noqa: BLE001
        _body = f"<div>Student monitor couldn't load ({e}).</div>"
    return _body


def _req_chan(handler) -> str:
    """?chan= lane select for channel-aware tabs. Defaults main.
    Never raises."""
    try:
        import urllib.parse as _up
        _q = _up.urlparse(getattr(handler, "path", "") or "")
        _c = (_up.parse_qs(_q.query).get("chan", ["main"])[0] or "main")
        return "".join(c for c in _c if c.isalnum() or c in "-_")[:24]
    except Exception:  # noqa: BLE001
        return "main"


def _chan_links() -> str:
    """Portal channel switcher (registry-driven). Never raises."""
    try:
        from channels import registry as _creg
        _r = _creg() or {"main": {}}
        _ls = []
        for _cid in _r:
            _ls.append(f"<a href='?chan={_cid}' style='color:%%ACCENT%%;"
                       f"margin-right:10px'>{_cid}</a>")
        return ("<div style='margin:8px 0'><small>Channel: </small>" +
                "".join(_ls) + "</div>")
    except Exception:  # noqa: BLE001
        return ""


def _memory_html(chan: str = "main") -> str:
    """Memory tab: browsable team notes. Display only: reads the lesson
    ledger + counts per helper. Never raises, never writes."""
    try:
        import json as _jsM
        _all = []
        try:
            from channels import channel_dir as _cdM
            _lp = _os.path.join(_cdM(chan), ".agent_lessons.json")
            _all = _jsM.loads(open(_lp, encoding="utf-8").read()) or []
        except Exception:  # noqa: BLE001
            pass
        _counts: dict = {}
        for _e in _all:
            _a = str((_e or {}).get("agent", "?"))
            _counts[_a] = _counts.get(_a, 0) + 1
        _top = " · ".join(f"{_a}: {_n}" for _a, _n in
                          sorted(_counts.items(), key=lambda kv: -kv[1]))
        _notes = "".join(
            f"<div><b>{str((_e or {}).get('agent', '?'))}</b> "
            f"<small>{str((_e or {}).get('time', ''))}</small><br>"
            f"{str((_e or {}).get('lesson', ''))[:160]}</div>"
            for _e in _all[-40:])
        _body = (f"<div class=card><h3>Notes per helper "
                   f"[{chan}]</h3><div>{_top or 'none yet'}</div></div>"
                 f"<div class=card><h3>Latest 40 notes</h3>{_notes or '<div>Nothing remembered yet.</div>'}</div>")
    except Exception as e:  # noqa: BLE001
        _body = f"<div>Memory couldn't load ({e}).</div>"
    return _body


_QR_CACHE = {"url": "", "b64": ""}


def _qr_b64(url: str) -> str:
    """QR code PNG (base64) for a URL, cached per URL. Empty string when
    the qrcode package is missing (page still shows the typed URL).
    Never raises."""
    try:
        if not url:
            return ""
        if _QR_CACHE.get("url") == url and _QR_CACHE.get("b64"):
            return _QR_CACHE["b64"]
        import base64 as _b64
        import io as _io
        import qrcode as _qr
        _img = _qr.make(url, box_size=10, border=2)
        _buf = _io.BytesIO()
        _img.save(_buf, format="PNG")
        _QR_CACHE["url"] = url
        _QR_CACHE["b64"] = _b64.b64encode(_buf.getvalue()).decode("ascii")
        return _QR_CACHE["b64"]
    except Exception:  # noqa: BLE001
        return ""


def _qr_html(port: int) -> str:
    """Android onboarding page: scan code + typed URL + steps. Never raises."""
    try:
        _url = lan_url(port)
        _img = ""
        try:
            _b = _qr_b64(_url)
            if _b:
                _img = (f"<img src='data:image/png;base64,{_b}' "
                        f"style='width:100%;max-width:320px;"
                        f"border-radius:12px;background:#fff;padding:8px'>")
        except Exception:  # noqa: BLE001
            pass
        return ("<!doctype html><html><head><meta charset=utf-8>"
                "<meta name=viewport content=\"width=device-width,"
                "initial-scale=1\">"
                "<title>JOJO Portal — Android setup</title>"
                "<style>%%CSS%%</style></head><body>"
                + _NAV +
                "<h2>JOJO Portal — Android setup</h2>"
                "<div class=card><h3>1. Point your Android camera here</h3>"
                + (_img if _img else "<small>QR unavailable — type the "
                                     "address below by hand.</small>")
                + "</div>"
                "<div class=card><h3>2. Or type this by hand</h3>"
                f"<code>{_url or 'connect WiFi, then reload'}</code>"
                "<br><small>On the phone use the numbers (192.168…) — never the word localhost; "
                "the phone itself.</small></div>"
                "<div class=card><h3>3. Same WiFi + sign-in</h3><ul>"
                "<li>Computer and phone on the <b>same WiFi</b> (phone internet "
                "cannot reach it).</li>"
                "<li>Sign in as <b>JOJO</b> + your password.</li>"
                "<li>Phone still refused? On the computer, allow it once "
                "(needs one admin step — ask for help).</li>"
                "</ul></div>"
                "<form method=get action=/><button><svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><path d='M4 2.5l9 5.5-9 5.5z' fill='currentColor'/></svg> OPEN ONE-TAP "
                "CONSOLE</button></form>"
                "</body></html>")
    except Exception:  # noqa: BLE001
        return "<html><body>QR page failed honestly.</body></html>"


def _away_body(port: int) -> str:
    """THE AWAY LINK — the studio's own door, on any phone, anywhere.

    Product law this page obeys: it never hides what the tunnel company can
    see, it never offers a link the door cannot safely carry (open mode is
    refused by portal_link.link_guard), and every state it prints comes from
    the status file the supervisor wrote, not from an assumption.
    Read + two buttons. Never raises."""
    try:
        import html as _hA
        import portal_link as _pl
        _st = _pl.status(port=port)
        _state = str(_st.get("state", "off"))
        _url = str(_st.get("url") or "")
        _line = str(_st.get("line") or "")
        # A coloured dot states "fine" / "meh" / "broken" by hue alone, which
        # is the one signal a colorblind reader cannot take. The house marks
        # carry the same meaning as shape: tick, hour hand, cross.
        _dot = {"live": _icon("check", "%%OK%%"),
                "starting": _icon("hour", "%%MUTED%%"),
                "rebuilding": _icon("hour", "%%MUTED%%"),
                "expired": _icon("hour", "%%MUTED%%"),
                "refused": _icon("cross", "%%BAD%%"),
                "unsupported": _icon("cross", "%%BAD%%")}.get(
                    _state, _icon("dot", "%%MUTED%%"))
        _nredial = _st.get("rebuilds", 0)
        try:
            _nredial = int(_nredial)
        except (TypeError, ValueError):
            _nredial = 0
        _detail = []
        if not _st.get("ssh_present"):
            _detail.append("This PC has no ssh, so no link can be dialled "
                           "from it here.")
        _detail.append("Your studio door is port "
                       f"{_hA.escape(str(_st.get('port', port)))}.")
        if _nredial:
            _detail.append(f"It has re-dialled itself {_nredial} "
                           f"time{'s' if _nredial != 1 else ''} to stay "
                           "open.")
        _out = [f"<div class=card><h3>{_dot} Status</h3><b>"
                f"{_hA.escape(_line)}</b>"
                f"<div><small>{' '.join(_detail)}</small></div></div>"]
        if _url:
            _out.append("<div class=card><h3>Your link</h3>"
                        f"<code>{_hA.escape(_url)}</code>"
                        f"<div><small><a href='{_hA.escape(_url)}' "
                        "target=_blank rel='noopener noreferrer'>open it on "
                        "this PC</a> — or type it into your phone. Sign in "
                        "as <b>JOJO</b> with the portal password.</small>"
                        "</div></div>")
        _out.append(
            "<div class=card><h3>Turn it on</h3>"
            "<form method=post action=/link-on>"
            "<label>keep it open for "
            "<select name=hours>"
            "<option value=2>2 hours</option>"
            "<option value=6 selected>6 hours</option>"
            "<option value=12>12 hours</option>"
            "<option value=24>24 hours</option></select></label>"
            "<button>Open the link</button>"
            "<div class=cap>No account, no app, no download: this PC dials "
            "out with the ssh that ships with Windows/macOS and asks for a "
            "free address. It closes by itself at the end of the hours you "
            "pick. Nothing is uploaded — your videos, keys and files stay "
            "here; the link only lets a screen in.</div></form></div>")
        _out.append(
            "<div class=card><h3>Turn it off now</h3>"
            "<form method=post action=/link-off>"
            "<button class=ghost>Close the link</button>"
            "<div class=cap>Also closes itself if you restart the console, "
            "or when the hours run out. Off means nobody outside this PC "
            "can reach it.</div></form></div>")
        _out.append(
            "<div class=card><h3>What the tunnel company can see</h3>"
            "<ul><li>Your phone talks to <b>localhost.run</b> first, and "
            "their server forwards to this PC. They can see the page you "
            "open and the password you type.</li>"
            "<li>So: use it for your own studio, never reuse this password "
            "anywhere else, and turn the link off when you are done.</li>"
            "<li>Nothing of yours is stored or uploaded by this feature. "
            "No video, script, key or file leaves the PC.</li>"
            "<li>The link is refused while the portal is in OPEN mode or "
            "has no password — an unlocked door never faces the "
            "internet.</li></ul>"
            "<div class=cap>Prefer not to use this? The phone door on the "
            "same WiFi (/qr) needs no tunnel at all, and the order queue "
            "works with nothing inbound.</div></div>")
        return "".join(_out)
    except Exception as e:  # noqa: BLE001
        try:
            import html as _hA2
            _why = _hA2.escape(str(e)[:160])
        except Exception:  # noqa: BLE001
            _why = "?"
        return (f"<div class=card>Link page failed honestly: {_why}</div>")


def _serve_workday_page(handler):
    """Schedule + live phases page. Never raises out."""
    try:
        _raw = _fill(_workday_html()).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _serve_map_page(handler):
    """Pixel company map page. Never raises out."""
    try:
        _raw = _fill(_MAP_PAGE).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _vitals_state() -> dict:
    """COMMAND sheet vitals: Views, Retention, Shipped, Holds + deltas,
    max-2 smart alerts, retention bars, insight sentence. All numbers
    carry ages; empty states stay honest. Never raises."""
    _out: dict = {"views": {}, "retention": {}, "shipped": {},
                  "holds": {}, "alerts": [], "bars": [],
                  "insight": "", "ages": {}}
    try:
        import datetime as _dtV
        import time as _tV
        _now = _dtV.datetime.now()
        # Views: 48h pulse.
        try:
            _pd = _json.loads((BASE / "output" / ".views_pulse.json")
                              .read_text(encoding="utf-8")) or {}
            _out["views"] = {"n": int(_pd.get("views", 0) or 0),
                             "window": str(_pd.get("window", "48h")),
                             "lag": bool(_pd.get("lag", True))}
        except Exception:  # noqa: BLE001
            pass
        # Retention: promotion file + age.
        try:
            _pr = _json.loads((BASE / "output" / ".forge" /
                               "promotion.json").read_text(
                                   encoding="utf-8")) or {}
            _out["retention"] = {
                "avg": _pr.get("channel_avg"), "lift": _pr.get("lift_pp"),
                "n": _pr.get("n"), "wins": _pr.get("wins")}
            try:
                _out["ages"]["promotion_h"] = round(
                    (_tV.time() - (BASE / "output" / ".forge" /
                                   "promotion.json").stat().st_mtime)
                    / 3600, 1)
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass
        # Shipped: uploads today + 7d.
        try:
            import sys as _sysV
            _sysV.path.insert(0, str(BASE))
            from main import load_uploads as _luV
            _today = _now.date().isoformat()
            _week = (_now.date() - _dtV.timedelta(days=7)).isoformat()
            _t0, _w0 = 0, 0
            for _u in _luV() or []:
                try:
                    _d = str(_u.get("time", ""))[:10]
                    if _d >= _today:
                        _t0 += 1
                    if _d >= _week and _d != "unknown":
                        _w0 += 1
                except Exception:  # noqa: BLE001
                    continue
            _out["shipped"] = {"today": _t0, "week": _w0}
        except Exception:  # noqa: BLE001
            pass
        # Holds: parked rows + queued ships.
        try:
            import glob as _gbV
            _park = [f for f in _gbV.glob(
                str(BASE / "output" / ".parked" / "*.json"))]
            _q = 0
            try:
                for _ln in (BASE / "output" / ".ship_queue.jsonl"
                            ).read_text(encoding="utf-8").splitlines():
                    try:
                        if _json.loads(_ln).get("status") == "queued":
                            _q += 1
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            _out["holds"] = {"parked": len(_park), "queued": _q}
        except Exception:  # noqa: BLE001
            pass
        # Alerts: max 2, last 24h FAULTS, newest first. The chart used to
        # be drowned by notes -- 1,262 of 2,000 rows on 2026-12-18 were
        # caption writes, quiet hours and table stamps -- so two slots could
        # fill with weather while a parked film went unseen. Notes are
        # counted and named in one line instead.
        try:
            from failreceipt import is_fault as _is_fault
        except Exception:  # noqa: BLE001
            def _is_fault(_r):
                return True
        try:
            _cut = _now - _dtV.timedelta(hours=24)
            _rows = []
            _notes_24h = 0
            for _ln in (BASE / "output" / ".fail_receipts.jsonl"
                        ).read_text(encoding="utf-8",
                                    errors="replace").splitlines()[-40:]:
                try:
                    _r = _json.loads(_ln)
                    _ts = str(_r.get("ts", ""))
                    try:
                        _dt = _dtV.datetime.fromisoformat(_ts)
                    except Exception:  # noqa: BLE001
                        continue
                    if _dt >= _cut:
                        if not _is_fault(_r):
                            _notes_24h += 1
                            continue
                        _rows.append({"ts": _ts,
                                      "what": str(_r.get("error", ""))[:90],
                                      "fix": str(_r.get("fallback",
                                                        ""))[:90]})
                except Exception:  # noqa: BLE001
                    continue
            # The same failure retried three times is one problem, not
            # three. Shown once with a count, newest timestamp kept.
            _uniq = {}
            for _r in _rows:
                _k = (_r["what"], _r["fix"])
                _e = _uniq.get(_k)
                if _e is None:
                    _uniq[_k] = dict(_r, n=1)
                else:
                    _e["n"] += 1
                    _e["ts"] = _r["ts"]
            _out["alerts"] = list(_uniq.values())[-2:]
            _out["notes_24h"] = _notes_24h
        except Exception:  # noqa: BLE001
            pass
        # The stale-brain alert. Fail receipts cannot carry this one: a job
        # nobody ever scheduled raises nothing, so it produced no receipt and
        # the rail stayed green while outcomes.jsonl aged past 289 hours.
        # One line, naming the worst job and how many are behind, because the
        # rail is 2 lines tall and this one does not expire until he books it.
        try:
            from health import brain_report as _brainR
            _bs = [r for r in (_brainR() or []) if not r.get("ok")]
            if _bs:
                _w = _bs[0]
                _age = (f"{_w['hours']:.0f} h" if _w.get("hours") is not None
                        else "never")
                _out["alerts"].append({
                    "ts": str(_w.get("last", "")),
                    "what": (f"nightly brain: {len(_bs)} of 5 jobs past "
                             f"36 h — worst {_w['job']} ({_age})"),
                    "fix": "python launcher.py --install-autopilot"})
        except Exception:  # noqa: BLE001
            pass
        # Bars: last 12 converting outcomes for the hero curve.
        try:
            _oc = []
            for _ln in (BASE / "output" / ".forge" / "outcomes.jsonl"
                        ).read_text(encoding="utf-8").splitlines():
                try:
                    _r = _json.loads(_ln)
                    if int(_r.get("views", 0) or 0) > 0:
                        _oc.append(_r)
                except Exception:  # noqa: BLE001
                    continue
            for _r in _oc[-12:]:
                try:
                    _rt = _r.get("retention") or {}
                    _out["bars"].append({
                        "t": str(_r.get("title", ""))[:44],
                        "avg": float(_r.get("retention_pct", 0) or 0),
                        "hook": round(float((_rt.get("hook30") or 0))
                                      * 100, 1),
                        "low": round(float((_rt.get("low") or 0)) * 100,
                                     1)})
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        # Insight: cited numbers only.
        try:
            _rt = _out["retention"]
            _sh = _out["shipped"]
            _hd = _out["holds"]
            _out["insight"] = (
                f"Retention {_rt.get('avg', '?')}% "
                f"({float(_rt.get('lift', 0) or 0):+.1f}pp) · "
                f"{_sh.get('today', 0)} shipped today · "
                f"{_hd.get('parked', 0)} parked + "
                f"{_hd.get('queued', 0)} queued.")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def _serve_api_vitals(handler):
    """Vitals JSON for COMMAND. Never raises out."""
    try:
        _raw = _json.dumps(_vitals_state()).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


_SHEET_CSS = _BASE_CSS + (
    ".vitals{display:grid;grid-template-columns:1fr 1fr;gap:8px}"
    ".vital{background:var(--canvas);border:1px solid var(--line);"
    "border-radius:12px;padding:10px 12px}"
    ".vital b{font-size:22px;color:var(--ink)}"
    ".vital small{color:var(--muted)}"
    ".skel{background:var(--raised);border-radius:12px;min-height:58px;"
    "animation:sk 1.2s infinite alternate}"
    "@keyframes sk{from{opacity:.5}to{opacity:.9}}"
)

_LIVE_JS = (
    "<script>async function live(){try{var r=await fetch("
    "location.pathname,{headers:{'X-Live':'1'}});var t=await r.text();"
    "var d=new DOMParser().parseFromString(t,'text/html');"
    "document.querySelectorAll('[data-live]').forEach(function(cur){"
    "var fresh=d.querySelector('[data-live=\"'+cur.getAttribute("
    "'data-live')+'\"]');if(!fresh)return;"
    "if(cur.contains(document.activeElement))return;"
    "if(fresh.innerHTML!==cur.innerHTML)cur.innerHTML=fresh.innerHTML;});"
    "}catch(e){}}setInterval(live,15000);</script>")


def _make_html(topic: str = "") -> str:
    """SHEET 2 MAKE: topic, clarify-list, 7-stage rail, log tail, gate
    chips, ship card, STOP. Built on workday.json + panel log + gate +
    queue (no duplicate faces). Never raises."""
    try:
        import html as _hM
        import urllib.parse as _upM
        try:
            _q = _upM.urlparse(topic or "").query
        except Exception:  # noqa: BLE001
            _q = ""
        _topic = ""
        try:
            _topic = (_upM.parse_qs(_q).get("topic", [""])[0] or ""
                      ).strip()[:120]
        except Exception:  # noqa: BLE001
            pass
        if not _topic:
            try:
                from director import show as _showM
                _d = _showM() or {}
                _topic = str(_d.get("topic", "") or "")[:120]
            except Exception:  # noqa: BLE001
                pass
        # Clarify-list: fuzzy over diet shelf + recent titles.
        _clar = ""
        try:
            if _topic:
                import json as _jsM
                _cands = []
                try:
                    _dp = _jsM.loads((BASE / "output" / ".forge" /
                                      "diet_top10.json").read_text(
                                          encoding="utf-8")) or {}
                    for _rows in (_dp.get("rows", {}) or {}).values():
                        for _r in _rows or []:
                            _t = str((_r or {}).get("topic", ""))
                            if _t and (_topic.lower() in _t.lower()
                                       or _t.lower() in _topic.lower()):
                                _cands.append(_t)
                except Exception:  # noqa: BLE001
                    pass
                _cands = _cands[:5]
                if len(_cands) > 1:
                    _clar = ("<div class=card><h3>Which one?</h3>" + "".join(
                        f"<div><a href='/make?topic={_upM.quote(_c)}'>"
                        f"{_hM.escape(_c[:70])}</a></div>"
                        for _c in _cands) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        # 7-stage rail from workday phases.
        _rail = ("<div class=card><small>No shift running — "
                 "pick a topic above or tap MAKE on Command.</small></div>")
        try:
            _w = _json.loads((BASE / "output" / ".workday.json")
                             .read_text(encoding="utf-8")) or {}
            _order = ["exams", "directive", "study", "brainstorm",
                      "table", "produce", "review"]
            _rows = []
            try:
                from studio_agents import friendly as _frR
            except Exception:  # noqa: BLE001
                _frR = lambda s: s
            for _n in _order:
                _ph = _w.get(_n) or {}
                _st = str(_ph.get("state", ""))
                _dot = ("%%OK%%" if _st == "done" else
                        ("%%ACCENT%%" if _st == "working" else
                         ("%%BAD%%" if _st == "failed" else "%%MUTED%%")))
                _rows.append(
                    f"<div><svg width='11' height='11' viewBox='0 0 12 12'>"
                    f"<circle cx='6' cy='6' r='5' fill='{_dot}'/></svg> "
                    f"<b>{_n}</b> — {_hM.escape(_frR(str(_ph.get('detail', ''))[:80]))} "
                    f"<small>{_hM.escape(str(_ph.get('t', '')))}</small></div>")
            if _rows:
                _rail = ("<div class=card><h3>Shift rail</h3>" +
                         "".join(_rows) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        # Log tail (pause on touch) + gate chips.
        _logt, _gate = "", ""
        try:
            _ps = _panel_state() or {}
            _ll = (_ps.get("log") or [])[-8:]
            _clean = []
            for _l in _ll:
                try:
                    from studio_agents import friendly as _frL
                    _clean.append(_frL(str(_l))[:120])
                except Exception:  # noqa: BLE001
                    _clean.append(str(_l)[:120])
            _logt = ("<div class=card><h3>Log</h3><pre id=live-log>" +
                     "<br>".join(_hM.escape(_c) for _c in _clean) +
                     "</pre><small>touch the log to pause updates</small>"
                     "<script>document.querySelectorAll('pre').forEach("
                     "function(p){p.ontouchstart=function(){p.dataset.hold="
                     "'1'};});</script></div>")
        except Exception:  # noqa: BLE001
            pass
        try:
            _g = _json.loads((BASE / "output" / ".forge" / "gate.json")
                             .read_text(encoding="utf-8")) or {}
            _chs = _g.get("checks", {}) or {}
            _chips = "".join(
                f"<span class=pill "
                f"{'idle' if _v.get('ok') else 'lock'}>"
                f"{_hM.escape(str(_k))}</span>"
                for _k, _v in list(_chs.items())[:14])
            _gate = (f"<div class=card><h3>Gate: "
                     f"{_hM.escape(str(_g.get('verdict', '?')))}</h3>"
                     f"<div>{_chips}</div></div>")
        except Exception:  # noqa: BLE001
            pass
        # Ship card: queued + next slot + Publish confirm + private note.
        _ship = ""
        try:
            _qr = []
            try:
                for _ln in (BASE / "output" / ".ship_queue.jsonl"
                            ).read_text(encoding="utf-8").splitlines():
                    try:
                        _r = _json.loads(_ln)
                        if _r.get("status") == "queued":
                            _qr.append(str(_r.get("title", ""))[:60])
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            _ship = (f"<div class=card><h3>Ship</h3>"
                     f"<div><small>queued: {len(_qr)}</small></div>" +
                     "".join(f"<div><small>• {_hM.escape(_t)}</small></div>"
                             for _t in _qr[:5]) +
                     f"<form method=post action=/sweep-ships "
                     f"onsubmit=\"return confirm('Publish due ships now?')\">"
                     f"<button>Publish due</button></form>"
                     f"<small>Unreviewed ships go private. One confirm, "
                     f"no surprises.</small></div>")
        except Exception:  # noqa: BLE001
            pass
        return (
            f"<!doctype html><html><head><meta charset=utf-8>"
            f"<meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>Make</title><style>{_SHEET_CSS}</style></head><body>"
            f"<h2>Make</h2>{_nova_nav('make')}"
            f"<div class=card><h3>{_hM.escape(_topic) if _topic else 'No topic staged'}</h3>"
            f"<form method=get action=/make><input name=topic "
            f"placeholder=\"Name a topic…\" value=\"{_hM.escape(_topic)}\">"
            f"<button class=ghost>Pick</button></form></div>"
            f"{_clar}{_rail}"
            f"<div data-live=\"makelog\">{_logt}</div>"
            f"{_gate}{_ship}"
            f"<form method=post action=/stop "
            f"onsubmit=\"return confirm('Stop the run?')\">"
            f"<button style='background:%%RAISED%%;border:1px solid %%BAD%%;"
            f"color:%%BAD%%'>■ Stop</button></form>"
            f"{_LIVE_JS}</body></html>")
    except Exception:  # noqa: BLE001
        return "<p>Make failed honestly.</p>"


def _grow_html() -> str:
    """SHEET 3 GROW: headline, per-video curves, winners/losers + WHY,
    rematch tracker, student strip, diet Top-10, insight. Built on
    outcomes + promotion + rematch + diet (no duplicate faces).
    Never raises."""
    try:
        import html as _hG
        _rows, _pr, _rm, _diet = [], {}, {}, {}
        try:
            for _ln in (BASE / "output" / ".forge" / "outcomes.jsonl"
                        ).read_text(encoding="utf-8").splitlines():
                try:
                    _r = _json.loads(_ln)
                    if int(_r.get("views", 0) or 0) > 0:
                        _rows.append(_r)
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        try:
            _pr = _json.loads((BASE / "output" / ".forge" /
                               "promotion.json").read_text(
                                   encoding="utf-8")) or {}
            _rm = _json.loads((BASE / "output" / ".rematch.json")
                              .read_text(encoding="utf-8")) or {}
            _diet = _json.loads((BASE / "output" / ".forge" /
                                 "diet_top10.json").read_text(
                                     encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            pass
        _avgs = [float(_r.get("retention_pct", 0) or 0) for _r in _rows]
        _avg = round(sum(_avgs) / len(_avgs), 1) if _avgs else 0.0
        _head = (f"<div class=card><h3>Headline</h3><div><b>{_avg}%</b> "
                 f"avg over {len(_avgs)} videos · "
                 f"lift {float(_pr.get('lift_pp', 0) or 0):+.1f}pp</div>"
                 f"</div>" if _avgs else
                 "<div class=card><small>No measured videos yet "
                 "(24–72h honesty).</small></div>")
        _curves = ""
        try:
            _parts = []
            for _r in _rows[-10:]:
                _rt = _r.get("retention") or {}
                _h30 = round(float(_rt.get("hook30", 0) or 0) * 100, 1)
                _av = float(_r.get("retention_pct", 0) or 0)
                _lw = round(float(_rt.get("low", 0) or 0) * 100, 1)
                _w = max(2, _av * 2)
                _parts.append(
                    f"<div><small>{_hG.escape(str(_r.get('title', ''))[:44])}</small><br>"
                    f"<svg viewBox='0 0 220 26' style='width:100%'>"
                    f"<rect x='0' y='4' width='{_w:.0f}' height='10' "
                    f"fill='%%ACCENT%%'><title>avg {_av}%</title></rect>"
                    f"<circle cx='{_h30 * 2:.0f}' cy='9' r='4' "
                    f"fill='%%OK%%'><title>hook {_h30}%</title></circle>"
                    f"<circle cx='{_lw * 2:.0f}' cy='9' r='4' "
                    f"fill='%%BAD%%'><title>low {_lw}%</title></circle>"
                    f"</svg> <small>hold {_av}% · "
                    f"{_hG.escape(str((_r.get('cohort') or ''))[:20])}</small>"
                    f"<details><summary>cliffs + reasons</summary><small>"
                    f"{_hG.escape(str(_r.get('verdict', ''))[:140])}"
                    f"</small></details></div>")
            if _parts:
                _curves = ("<div class=card><h3>Per-video curves</h3>" +
                           "".join(_parts) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        _wl = ""
        try:
            _srt = sorted(_rows,
                          key=lambda r: float(r.get("retention_pct", 0)
                                              or 0))
            _los = _srt[:3]
            _win = list(reversed(_srt[-3:]))
            def _li(_r):
                return (f"<div><small>{_hG.escape(str(_r.get('title', ''))[:50])} — "
                        f"{_r.get('retention_pct', '?')}% · "
                        f"WHY: {_hG.escape(str(_r.get('verdict', ''))[:60])}</small></div>")
            _wl = ("<div class=card><h3>Winners</h3>" +
                   "".join(_li(_r) for _r in _win) +
                   "</div><div class=card><h3>Losers</h3>" +
                   "".join(_li(_r) for _r in _los) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        _rmt = ""
        try:
            _ts = (_rm.get("titles", []) or [])[:6]
            if _ts:
                _rmt = ("<div class=card><h3>Rematch tracker</h3>" + "".join(
                    f"<div><small>• {_hG.escape(str(_t)[:60])}</small></div>"
                    for _t in _ts) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        _stu = ""
        try:
            _lp = _json.loads((BASE / "output" / ".forge" / "loop.json")
                              .read_text(encoding="utf-8")) or {}
            _gt = _json.loads((BASE / "output" / ".forge" / "gate.json")
                              .read_text(encoding="utf-8")) or {}
            _rs = _lp.get("rounds", []) or []
            _stu = (f"<div class=card><h3>Student</h3><div><small>"
                    f"verdict {_hG.escape(str(_lp.get('verdict', '?')))} · "
                    f"{len(_rs)} rounds · gate "
                    f"{_hG.escape(str(_gt.get('verdict', '?')))} · "
                    f"<a href='/student'>open tab</a></small></div></div>")
        except Exception:  # noqa: BLE001
            pass
        _dt10 = ""
        try:
            _n = 0
            _parts = []
            for _rows2 in ((_diet.get("rows", {}) or {}).values()):
                for _r in _rows2 or []:
                    _n += 1
                    if _n <= 10:
                        _parts.append(
                            f"<div><small>• {_hG.escape(str((_r or {}).get('topic', ''))[:60])}</small></div>")
            if _parts:
                _dt10 = ("<div class=card><h3>Diet Top-10</h3>" +
                         "".join(_parts) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        return (
            f"<!doctype html><html><head><meta charset=utf-8>"
            f"<meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>Grow</title><style>{_SHEET_CSS}</style></head><body>"
            f"<h2>Grow</h2>{_nova_nav('grow')}{_head}{_curves}{_wl}{_rmt}{_stu}{_dt10}"
            f"{_LIVE_JS}</body></html>")
    except Exception:  # noqa: BLE001
        return "<p>Grow failed honestly.</p>"


_TEAM_ROLES = {
    "scout": "Finder", "script": "Writer", "voice": "Speaker",
    "clips": "Researcher", "render": "Builder", "sound": "Mixer",
    "merge": "Packer", "upload": "Publisher", "qa": "Inspector",
    "fixer": "Janitor", "foreman": "Boss", "crew": "Crew",
    "jarvis": "JARVIS",
}


def _tree_html() -> str:
    """
    L4 RUN TREE: Goal (directive topic) -> Plan (workday phases) ->
    Working (gate checks) -> Outcome (gate verdict) -> Tools+units
    (receipts count). Every edge actor+hash where known; confidence
    numbers carry unproven badges until the join. Never raises.
    """
    try:
        import html as _hR
        _goal, _plan, _work, _out, _tools = [], [], [], [], []
        try:
            _d = _json.loads((BASE / "output" / ".directive.json")
                             .read_text(encoding="utf-8"))
            if _d.get("topic"):
                _goal.append("[" + str(_d.get("niche", "")) + "] "
                             + str(_d.get("topic", ""))[:70])
        except Exception:  # noqa: BLE001
            pass
        try:
            _w = _json.loads((BASE / "output" / ".workday.json")
                             .read_text(encoding="utf-8"))
            for _k in ("exams", "directive", "table", "produce",
                       "review", "clubhouse"):
                _ph = (_w.get(_k) or {})
                if _ph.get("state"):
                    _plan.append(_k + ": " + str(_ph.get("state", "")))
                    if _k == "produce":
                        _work.append(str(_ph.get("detail", ""))[:80])
        except Exception:  # noqa: BLE001
            pass
        try:
            _gates = sorted((BASE / "output").glob("*final.gate.json"),
                            key=lambda p: p.stat().st_mtime, reverse=True)
            if _gates:
                _g = _json.loads(_gates[0].read_text(encoding="utf-8"))
                _out.append(str(_g.get("verdict", "?")) + " — "
                            + _gates[0].stem[:50])
                for _ck, _cv in (_g.get("checks") or {}).items():
                    try:
                        _work.append(_ck + ": "
                                     + ("PASS" if _cv.get("ok") else "FAIL"))
                    except Exception:  # noqa: BLE001
                        continue
        except Exception:  # noqa: BLE001
            pass
        try:
            from failreceipt import tally as _tal
            _t = _tal() or {}
            _tools.append(f"{_t.get('faults', 0)} faults, "
                          f"{_t.get('notes', 0)} notes filed")
        except Exception:  # noqa: BLE001
            pass
        def _sec(_t, _rows):
            if not _rows:
                return ""
            return ("<h3>" + _t + "</h3><div>" + "".join(
                "<div><small>" + _hR.escape(str(_r)[:90]) + "</small></div>"
                for _r in _rows) + "</div>")
        _html = (_sec("Goal", _goal) + _sec("Plan", _plan)
                 + _sec("Working", _work) + _sec("Outcome", _out)
                 + _sec("Tools+units", _tools))
        if not _html:
            return "<small>no run yet — tree grows with the next shift</small>"
        return _html
    except Exception as _e:  # noqa: BLE001
        return f"Tree failed honestly: {_e}"


def _floor_html(query: str = "") -> str:
    """
    L2 STATIC FLOOR: 15 zone cards from _MAP_ROOMS with occupant chips
    (avatar initials SVG + name + STATE WORD + age), lock ring on Render
    Floor when the lock is held, handoff strip (last 5 bus relays),
    Show-idle toggle (?show=all), LIVE/STALE pill by newest talk age.
    Zero local paths (map state already friendly-renders). No motion,
    no refresh tags, no new hex (locked 8 only). Never raises.
    """
    try:
        import html as _hF
        import urllib.parse as _upF
        _show_all = False
        try:
            _show_all = (_upF.parse_qs(
                _upF.urlparse(query or "").query).get(
                    "show", [""])[0] == "all")
        except Exception:  # noqa: BLE001
            pass
        _st = _map_state() or {}
        _agents = _st.get("agents") or []
        _by_room: dict = {}
        for _a in _agents:
            try:
                _by_room.setdefault(str(_a.get("room", "")), []).append(_a)
            except Exception:  # noqa: BLE001
                continue
        try:
            from proc import locked as _lockedF
            _heldF, _ = _lockedF()
        except Exception:  # noqa: BLE001
            _heldF = False
        _newest = None
        for _a in _agents:
            try:
                _ag = _a.get("age_min")
                if _ag is not None and (_newest is None or _ag < _newest):
                    _newest = _ag
            except Exception:  # noqa: BLE001
                continue
        if _newest is None:
            _pill = "<span class=tag>STALE · no talk yet</span>"
        elif _newest <= 1.5:
            _pill = ("<span class=tag>LIVE · "
                     + _hF.escape(f"{_newest:.1f}m ago") + "</span>")
        else:
            _pill = ("<span class=tag>STALE · "
                     + _hF.escape(f"{_newest:.0f}m ago") + "</span>")
        try:
            import sys as _sysL
            _sysL.path.insert(0, str(BASE))
            from studio_agents import load_lessons as _llF
            _lesF = _llF(200) or []
        except Exception:  # noqa: BLE001
            _lesF = []
        try:
            _shipq = 0
            for _ln in (BASE / "output" / ".ship_queue.jsonl").read_text(
                    encoding="utf-8", errors="ignore").splitlines():
                try:
                    if _json.loads(_ln).get("status") == "queued":
                        _shipq += 1
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            _shipq = 0
        _ZDisp = [
            ("01", "Foreman Office", "office"),
            ("02", "Briefing Room", "table"),
            ("03", "War Room", "produce"),
            ("04", "Strategy Deck", "study"),
            ("05", "Intel Hub", "exam"),
            ("06", "Story Forge", "script"),
            ("07", "Voice Booth", "voice"),
            ("08", "Render Bay", "render"),
            ("09", "QA Lab", "qa"),
            ("10", "Compliance", "merge"),
            ("11", "Release Gate", "upload"),
            ("12", "Analytics Hub", "sound"),
            ("13", "Archive Vault", "clips"),
            ("14", "Scout Den", "scoutden"),
        ]
        _FILL = {"scout": "%%OK%%", "script": "%%ACCENT%%",
                 "upload": "%%OK%%", "foreman": "%%ACCENT%%",
                 "render": "%%ACCENT%%"}
        _zones = []
        for _num, _dn, _rk in _ZDisp:
            try:
                _occ = _by_room.get(_rk, [])
                _chips = ""
                for _o in _occ:
                    try:
                        _nm = str(_o.get("name", "?"))
                        _nl = _nm.lower()
                        _role = _TEAM_ROLES.get(_nl, "Hand")
                        _ag2 = _o.get("age_min")
                        _agestr = ("now" if (_ag2 is not None and _ag2 < 1)
                                   else (f"{int(_ag2)}m" if _ag2 is not None
                                         and _ag2 < 60 else "—"))
                        _errc = sum(1 for _e in _lesF
                                    if str(_e.get("agent", "")).lower() == _nl)
                        if _errc >= 3:
                            _word, _ring = "ERROR", "%%BAD%%"
                        elif _o.get("active"):
                            _word, _ring = "WORKING", "%%ACCENT%%"
                        elif _ag2 is not None and _ag2 > 180:
                            _word, _ring = "STALE", "%%MUTED%%"
                        else:
                            _word, _ring = "IDLE", "%%MUTED%%"
                        if _word == "IDLE" and not _show_all:
                            continue
                        _fill = _FILL.get(_nl, "%%MUTED%%")
                        _ink = ("%%CANVAS%%" if _fill in
                                ("%%INK%%", "%%MUTED%%", "%%OK%%")
                                else "%%INK%%")
                        _init = _hF.escape(_nm[:1].upper())
                        _task = _hF.escape(str(_o.get("task", "") or "")[:60])
                        _pulse = ("<animate attributeName='opacity' "
                                  "values='1;.4;1' dur='1.6s' "
                                  "repeatCount='indefinite'/>"
                                  if _word == "WORKING" else "")
                        _chips += (
                            "<div class=chip><svg width='40' height='40' "
                            "viewBox='0 0 40 40'><circle cx='20' cy='20' r='17' "
                            "fill='" + _fill + "' stroke='" + _ring
                            + "' stroke-width='2.5'>" + _pulse + "</circle>"
                            "<text x='20' y='26' text-anchor='middle' "
                            "font-size='17' font-weight='700' fill='" + _ink
                            + "'>" + _init + "</text></svg> <b>"
                            + _hF.escape(_nm) + "</b> <span class=tag>"
                            + _word + " · " + _agestr + "</span><br><small>"
                            + _hF.escape(_role) + " — " + _task
                            + "</small></div>")
                    except Exception:  # noqa: BLE001
                        continue
                _extra = ""
                if _rk == "render" and _heldF:
                    _extra = " <span class=tag>lock: cameras rolling</span>"
                if _rk == "upload" and _shipq:
                    _extra += f" <span class=tag>queue {_shipq}</span>"
                if not _chips and not _show_all:
                    _zones.append(
                        "<div class=card><h3>" + _num + " " + _hF.escape(_dn)
                        + "</h3><small>quiet — idle</small></div>")
                    continue
                _shown = _chips.count("class=chip")
                _zones.append(
                    "<div class=card><h3>" + _num + " " + _hF.escape(_dn)
                    + " · Occupancy " + str(_shown) + "</h3>" + _extra
                    + (_chips or "<small>quiet</small>") + "</div>")
            except Exception:  # noqa: BLE001
                continue
        _hands = ""
        try:
            _n = 0
            for _m in read_talk_file(200):
                try:
                    if str(_m.get("kind", "")) == "idle":
                        continue
                    _fr = str(_m.get("from", "?"))
                    _to = str(_m.get("to", "?"))
                    _bd = str(_m.get("body", "") or "")[:70]
                    _hands += ("<div><small>" + _hF.escape(_fr) + " to "
                               + _hF.escape(_to) + ": " + _hF.escape(_bd)
                               + "</small></div>")
                    _n += 1
                    if _n >= 5:
                        break
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        _tgl = ("?show=all" if not _show_all else "?show=idle")
        _tlabel = ("Show idle" if not _show_all else "Hide idle")
        try:
            import hashlib as _hlV
            _ver = _hlV.sha256(open(__file__, "rb").read()).hexdigest()[:8]
        except Exception:  # noqa: BLE001
            _ver = "unknown"
        _rail = ("<div class=card><h3>Run rail</h3>" + _tree_html()
                 + "<div><form method=post action=/workday style='display:inline'>"
                 "<button>Proceed</button></form> "
                 "<a href='/make'>Edit</a> "
                 "<form method=post action=/stop style='display:inline'>"
                 "<button>Stop</button></form> "
                 "<form method=post action=/retry-parked style='display:inline'>"
                 "<button>Undo</button></form> "
                 "<a href='/parks'>Triage</a></div>"
                 + "<small>build " + _hF.escape(_ver) + "</small></div>")
        _club = ""
        try:
            _cj = _json.loads((BASE / "output" / ".clubhouse.json")
                              .read_text(encoding="utf-8")) or {}
            _top = _cj.get("top3", []) or _cj.get("top", []) or []
            if _top:
                _club = ("<div class=card><h3>Clubhouse</h3><small>"
                         + _hF.escape(" · ".join(str(_t)[:30]
                                                 for _t in _top[:3]))
                         + "</small></div>")
        except Exception:  # noqa: BLE001
            pass
        return (_pill + _rail
                + "<div class=grid2>" + "".join(_zones) + "</div>"
                + _club
                + "<h3>Handoffs (last 5)</h3>" + (_hands or "<small>none yet</small>")
                + "<p><a href='/floor" + _tgl + "'>" + _tlabel + "</a></p>")
    except Exception as _e:  # noqa: BLE001
        return f"Floor failed honestly: {_e}"


def _ver_stamp() -> str:
    """
    Build stamp comment (invisible, fetch-verifiable): proves which code
    serves a page. Never raises.
    """
    try:
        import hashlib as _hlS
        return ("<!-- build " + _hlS.sha256(
            open(__file__, "rb").read()).hexdigest()[:8] + " -->")
    except Exception:  # noqa: BLE001
        return ""


def _team_html(query: str = "") -> str:
    """SHEET 4 TEAM: adopts the map roster card (avatar + name + task +
    age + dot, launcher roster()) and extends it: role-first line,
    STATE WORD, last win, expand (recent lines + lessons + KPI spark),
    handoff strip, working-first sort, Show-idle (?show=all disables
    the solo filter). Zero local paths. Never raises."""
    try:
        import html as _hT
        import urllib.parse as _upT
        _show_all = False
        try:
            _show_all = (_upT.parse_qs(
                _upT.urlparse(query or "").query).get(
                    "show", [""])[0] == "all")
        except Exception:  # noqa: BLE001
            pass
        _st = _map_state() or {}
        _agents = _st.get("agents") or []
        try:
            import sys as _sysT
            _sysT.path.insert(0, str(BASE))
            from studio_agents import load_lessons as _llT
            _les = _llT(200) or []
        except Exception:  # noqa: BLE001
            _les = []
        try:
            _mem = _json.loads((BASE / "output" / ".agent_memory.json")
                               .read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            _mem = {}
        try:
            import datetime as _dtT
            _kpi = _json.loads((BASE / "output" / ".kpi.json").read_text(
                encoding="utf-8")) or {}
            _days = sorted(_kpi.keys())[-8:]
        except Exception:  # noqa: BLE001
            _days, _kpi = [], {}
        _cards = []
        for _a in _agents:
            try:
                _nm = str(_a.get("name", "?"))
                _nl = _nm.lower()
                _role = _TEAM_ROLES.get(_nl, "Hand")
                _age = _a.get("age_min")
                _agestr = ("now" if (_age is not None and _age < 1)
                           else (f"{int(_age)}m" if _age is not None
                                 and _age < 60 else
                                 (f"{_age / 60:.1f}h" if _age is not None
                                  else "—")))
                _err = sum(1 for _e in _les
                           if str(_e.get("agent", "")).lower() == _nl)
                if _a.get("active"):
                    _word, _cls = "WORKING", "busy"
                elif _err >= 3:
                    _word, _cls = "ERROR", "lock"
                elif _age is not None and _age > 180:
                    _word, _cls = "STALE", "lock"
                else:
                    _word, _cls = "IDLE", "idle"
                _wins = int(((_mem.get(_nl, {}) or {}).get("wins", 0))
                            or 0)
                _task = str(_a.get("task", "") or "standing by")[:110]
                _rlines = []
                try:
                    for _m in read_talk_file(60)[::-1]:
                        if str(_m.get("from", "")).lower() == _nl:
                            _rlines.append(str(_m.get("body", ""))[:90])
                            if len(_rlines) >= 3:
                                break
                except Exception:  # noqa: BLE001
                    pass
                _llines = [str(_e.get("lesson", ""))[:90] for _e in _les
                           if str(_e.get("agent", "")).lower() == _nl][:2]
                _pts = []
                try:
                    for _d in _days:
                        _v = ((_kpi.get(_d, {}) or {}).get(_nl, {}) or {})
                        _pts.append(float(_v.get("total", 0) or 0))
                except Exception:  # noqa: BLE001
                    pass
                _spark = ""
                try:
                    if _pts:
                        _mx = max(_pts) or 1
                        _bars = "".join(
                            f"<rect x='{_i * 12}' y='30 - {_p / _mx * 28:.0f}' "
                            f"width='9' height='{_p / _mx * 28:.0f}' "
                            f"fill='%%ACCENT%%'/>"
                            for _i, _p in enumerate(_pts))
                        _spark = (f"<svg viewBox='0 0 {len(_pts) * 12} 32' "
                                  f"style='width:120px'>{_bars}</svg>")
                except Exception:  # noqa: BLE001
                    pass
                _cards.append({
                    "rank": (0 if _word == "WORKING" else
                             (1 if _word == "ERROR" else 2)),
                    "active": bool(_a.get("active")), "html": (
                        f"<div class=card data-state='{_word}'><div>"
                        f"<span style='display:inline-block;width:30px;"
                        f"height:30px;border-radius:15px;background:"
                        f"{_a.get('color', '%%MUTED%%')};color:%%ON_ACCENT%%;"
                        f"font-weight:700;text-align:center;line-height:"
                        f"30px;margin-right:8px'>"
                        f"{_hT.escape(_nm[:1].upper())}</span>"
                        f"<b>{_hT.escape(_nm)}</b> · {_role} · "
                        f"<span class='pill {_cls}'>{_word}</span> "
                        f"<small>{_agestr} ago</small></div>"
                        f"<div><small>{_hT.escape(_task)}</small></div>"
                        f"<div><small>last win: {_wins} wins banked</small> "
                        f"<a href='/talk'>Log</a> "
                        f"<a href='/crew'>Wake</a></div>"
                        f"<details><summary>recent</summary>"
                        f"<small>{'<br>'.join(_hT.escape(_l) for _l in _rlines) or '—'}</small><br>"
                        f"<small>lessons: {' · '.join(_hT.escape(_l) for _l in _llines) or '—'}</small><br>"
                        f"{_spark}</details></div>")})
            except Exception:  # noqa: BLE001
                continue
        _cards.sort(key=lambda c: (c["rank"], c.get("active") is False))
        _n_idle = sum(1 for _c in _cards
                      if "data-state='IDLE'" in _c["html"])
        if not _show_all:
            _shown = [_c for _c in _cards if "data-state='IDLE'" not in _c["html"]]
            if not _shown:
                _shown = _cards
        else:
            _shown = _cards
        _body_cards = "".join(_c["html"] for _c in _shown)
        _hands = ""
        try:
            _tl = read_talk_file(40) or []
            _relays = [m for m in _tl
                       if str(m.get("kind", "")).lower() in (
                           "handoff", "directive", "ruling", "table",
                           "deliberate")][-5:]
            if _relays:
                _hands = ("<div class=card><h3>Handoffs</h3>" + "".join(
                    f"<div><small>{_hT.escape(str(_m.get('from', '')))} → "
                    f"{_hT.escape(str(_m.get('body', ''))[:80])}</small></div>"
                    for _m in _relays) + "</div>")
        except Exception:  # noqa: BLE001
            pass
        return (
            f"<!doctype html><html><head><meta charset=utf-8>"
            f"<meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>Team</title><style>{_SHEET_CSS}</style></head><body>"
            f"<h2>Team</h2>{_nova_nav('team')}"
            f"<div><small>{_n_idle} idle behind filter · "
            f"<a href='/team?show=all'>Show idle</a> · "
            f"<a href='/team'>Solo filter</a></small></div>"
            f"<div data-live=\"team\">{_body_cards or '<div class=card><small>No agents? Impossible — showing all idle.</small></div>'}</div>"
            f"{_hands}{_LIVE_JS}</body></html>")
    except Exception:  # noqa: BLE001
        return "<p>Team failed honestly.</p>"


_NOVA_CSS = _BASE_CSS + (
    "body{background:radial-gradient(1200px 600px at 50% -10%,var(--glow),"
    "transparent 60%)}"
    "h2{font-size:26px;font-weight:800;margin:10px 0 2px;"
    "letter-spacing:-.4px}"
    ".sub{color:var(--muted);font-size:14px;margin:0 0 6px}"
    ".glass{background:var(--glass-strong);backdrop-filter:blur(14px);"
    "-webkit-backdrop-filter:blur(14px);border:1px solid var(--line);"
    "border-radius:20px;padding:18px;margin:16px 0}"
    ".grad-text{background:var(--grad);-webkit-background-clip:text;"
    "background-clip:text;color:transparent}"
    ".btn{display:block;width:100%;margin:8px 0 0;padding:14px 10px;"
    "font-family:var(--font);font-size:19px;font-weight:700;border:0;"
    "border-radius:16px;background:var(--primary);color:var(--on-primary);"
    "min-height:58px;touch-action:manipulation;cursor:pointer}"
    ".btn:hover{background:var(--primary-hover)}"
    ".btn.ghost{background:var(--raised);border:1px solid var(--line);"
    "font-size:15px;min-height:52px;color:var(--ink)}"
    ".btn.ghost:hover{background:var(--hover);border-color:var(--line-strong)}"
    ".btn.danger{background:var(--raised);border:1px solid var(--bad);"
    "color:var(--bad);font-size:15px;min-height:52px}"
    ".btn.danger:hover{background:var(--bad-bg)}"
    ".vitals{display:grid;grid-template-columns:1fr 1fr;gap:10px}"
    ".vital{background:var(--canvas);border:1px solid var(--line);"
    "border-radius:14px;padding:12px}"
    ".vital b{font-size:24px;color:var(--ink)}"
    ".vital small{color:var(--muted)}"
    ".light{width:12px;height:12px;border-radius:6px;display:inline-block;"
    "background:var(--faint)}"
    ".light.on{background:var(--ok);box-shadow:0 0 12px var(--ok)}"
    ".light.work{background:var(--accent);box-shadow:0 0 12px var(--accent);"
    "animation:pulse 1.6s infinite alternate}"
    ".light.warn{background:var(--warn)}"
    "@keyframes pulse{from{opacity:.55}to{opacity:1}}"
    ".rail{height:10px;border-radius:5px;background:var(--canvas);"
    "overflow:hidden;margin:8px 0;border:1px solid var(--line)}"
    ".rail>i{display:block;height:100%;background:var(--grad);"
    "border-radius:5px;transition:width .8s ease}"
    ".rail.live>i{animation:shimmer 1.8s infinite linear;"
    "background-size:200% 100%;background-image:var(--grad-rail)}"
    "@keyframes shimmer{from{background-position:200% 0}"
    "to{background-position:-200% 0}}"
    ".strip{display:flex;gap:8px;overflow-x:auto;padding:4px 0}"
    ".mate{flex:0 0 auto;text-align:center;min-width:64px}"
    ".face{width:44px;height:44px;border-radius:22px;margin:0 auto 4px;"
    "font-weight:800;font-size:19px;line-height:44px;"
    "color:var(--on-accent);background:var(--accent)}"
    ".alert{border-left:3px solid var(--bad);padding:8px 12px;margin:8px 0;"
    "background:var(--bad-bg);border-radius:0 12px 12px 0}"
    ".nav{display:flex;gap:8px;margin:8px 0 2px;flex-wrap:wrap}"
    ".nav a{padding:10px 18px;border-radius:var(--r-pill);"
    "background:var(--raised);border:1px solid var(--line);"
    "color:var(--ink);text-decoration:none;font-size:14px;font-weight:600}"
    ".nav a:hover{border-color:var(--line-strong);background:var(--hover)}"
)


def _nova_nav(current: str = "") -> str:
    """NOVA rail: Home/Make/Grow/Team/Floor, current marked.
    Never raises."""
    try:
        _out = ["<div class=nav>"]
        for _slug, _lbl in (("", "Home"), ("make", "Make"),
                            ("grow", "Grow"), ("team", "Team"),
                            ("floor", "Floor")):
            _href = "/" + _slug
            _cls = "here" if (_slug == current or
                              (not _slug and current in ("", "home"))) else ""
            _out.append(f"<a href='{_href}'"
                        + (f" class={_cls}" if _cls else "") + f">{_lbl}</a>")
        _out.append("</div>")
        _out.append("<div><small><a href='/logout'>Sign out</a> · "
                   "<a href='/revoke'>Revoke all sessions</a></small></div>")
        return "".join(_out)
    except Exception:  # noqa: BLE001
        return ""


def _nova_html() -> str:
    """NOVA FACE: new skin, new smarts, one door. Deep-black ground,
    signature gradient, glass cards, glowing animated hero curve,
    rails with motion, status as light. Built on vitals + map +
    workday + queue (no duplicate faces). Never raises."""
    try:
        import html as _hN
        _v = _vitals_state() or {}
        _rt, _sh, _hd = (_v.get("retention") or {},
                         _v.get("shipped") or {}, _v.get("holds") or {})
        _vw = _v.get("views") or {}
        _bars = _v.get("bars") or []
        # Hero curve: glowing path through per-video avgs + cliff dots.
        _hero = "<div class=glass><small>No converting videos yet.</small></div>"
        try:
            if _bars:
                _W, _H, _n = 640, 170, len(_bars)
                _pts = []
                for _i, _b in enumerate(_bars):
                    _x = 20 + _i * ((_W - 40) / max(1, _n - 1) if _n > 1 else 0)
                    _y = _H - 20 - (float(_b.get("avg", 0) or 0) / 100) * (_H - 40)
                    _pts.append((_x, _y, _b))
                _d = "M" + " L".join(f"{_x:.0f},{_y:.0f}" for _x, _y, _ in _pts)
                _els = [f"<path d='{_d}' fill='none' stroke='%%ACCENT%%' "
                        f"stroke-width='3' pathLength='100' class='draw curve'/>"]
                _vals = [float(_b.get("avg", 0) or 0) for _, _, _b in _pts]
                _mx, _mn = max(_vals), min(_vals)
                for _x, _y, _b in _pts:
                    _col = "%%ACCENT%%"
                    if _b.get("avg", 0) == _mx and _mx:
                        _col = "%%OK%%"
                    if _b.get("avg", 0) == _mn:
                        _col = "%%BAD%%"
                    _els.append(
                        f"<circle cx='{_x:.0f}' cy='{_y:.0f}' r='5' "
                        f"fill='{_col}'><title>{_hN.escape(str(_b.get('t', '')))}"
                        f" — {_b.get('avg')}% (hook {_b.get('hook')}%)"
                        f"</title></circle>")
                    if float(_b.get("low", 0) or 0) < 15 and _b.get("avg"):
                        _els.append(
                            f"<circle cx='{_x:.0f}' cy='{_H - 8:.0f}' r='4' "
                            f"fill='none' stroke='%%BAD%%' stroke-width='2'>"
                            f"<title>cliff: {_hN.escape(str(_b.get('t', '')))}"
                            f"</title></circle>")
                _hero = (f"<div class=glass><h3>Retention — last {_n}</h3>"
                         f"<svg viewBox='0 0 {_W} {_H}' style='width:100%'>"
                         + "".join(_els) + "</svg></div>")
        except Exception:  # noqa: BLE001
            pass
        # Status light + shift rail with %.
        _light, _rail = "", ""
        try:
            _ps = _panel_state() or {}
            _lk = (_ps.get("lock") or {})
            _busy = bool(_lk.get("held") or (_ps.get("busy") or []))
            _lc = "work" if _busy else "on"
            _verb = "making video" if _busy else "standing by"
            _light = (f"<div><span class='light {_lc}'></span> "
                      f"<b>{_verb}</b></div>")
            _w = _json.loads((BASE / "output" / ".workday.json")
                             .read_text(encoding="utf-8")) or {}
            _order = ["exams", "directive", "study", "brainstorm",
                      "table", "produce", "review"]
            _done = sum(1 for _k in _order
                        if isinstance(_w.get(_k), dict) and
                        _w.get(_k, {}).get("state") == "done")
            _pct = int(100 * _done / len(_order)) if _order else 0
            _live = " live" if any(
                isinstance(_w.get(_k), dict) and
                _w.get(_k, {}).get("state") == "working"
                for _k in _order) else ""
            _rail = (f"<div class=glass><h3>Shift — {_pct}%</h3>"
                     f"<div class='rail{_live}'><i style='width:{_pct}%'>"
                     f"</i></div></div>")
        except Exception:  # noqa: BLE001
            pass
        # Alerts, team strip, ship, insight.
        _alerts = "".join(
            f"<div class=alert><b>{_hN.escape(str(_a.get('what', ''))[:90])}"
            f"{'' if int(_a.get('n', 1)) < 2 else ' &times;' + str(int(_a['n']))}"
            f"</b><br>"
            f"<small>fix: {_hN.escape(str(_a.get('fix', ''))[:90])}</small></div>"
            for _a in (_v.get("alerts") or []))
        _team = ""
        try:
            _ms = _map_state() or {}
            _mates = []
            for _a in (_ms.get("agents") or [])[:11]:
                _nm = str(_a.get("name", "?"))
                _st = "●" if _a.get("active") else "○"
                _mates.append(
                    f"<div class=mate><div class=face style='background:"
                    f"{_a.get('color', '%%MUTED%%')}'>{_hN.escape(_nm[:1].upper())}</div>"
                    f"<small>{_hN.escape(_nm)}<br>{_st}</small></div>")
            if _mates:
                _team = ("<div class=glass><h3>Crew</h3><div class=strip>"
                         + "".join(_mates) +
                         "</div><small><a href='/team'>open Team</a></small></div>")
        except Exception:  # noqa: BLE001
            pass
        _ship = ""
        try:
            _qr = []
            try:
                for _ln in (BASE / "output" / ".ship_queue.jsonl"
                            ).read_text(encoding="utf-8").splitlines():
                    try:
                        _r = _json.loads(_ln)
                        if _r.get("status") == "queued":
                            _qr.append(str(_r.get("title", ""))[:50])
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            _ship = (f"<div class=glass><h3>Ship ({len(_qr)} queued)</h3>"
                     f"<form method=post action=/sweep-ships "
                     f"onsubmit=\"return confirm('Publish due ships now?')\">"
                     f"<button class=btn>Publish due</button></form>"
                     f"<small>Unreviewed ships go private. One confirm.</small></div>")
        except Exception:  # noqa: BLE001
            pass
        return (
            f"<!doctype html><html><head><meta charset=utf-8>"
            f"<meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>JOJO</title><style>{_NOVA_CSS}</style></head><body>"
            f"<h2>JOJO <span class=grad-text>Studio</span></h2>"
            f"{_nova_nav('home')}"
            f"<div data-live=\"nova-top\">{_light}</div>"
            f"{_hero}"
            f"<div class=vitals data-live=\"nova-vitals\">"
            f"<div class=vital><b>{_vw.get('n', '?')}</b><br><small>Views "
            f"{_hN.escape(str(_vw.get('window', '')))}</small></div>"
            f"<div class=vital><b>{_rt.get('avg', '?')}%</b><br><small>"
            f"Retention ({float(_rt.get('lift', 0) or 0):+.1f}pp)</small></div>"
            f"<div class=vital><b>{_sh.get('today', 0)}</b><br><small>"
            f"Shipped today</small></div>"
            f"<div class=vital><b><a href='/parks'>"
            f"{_hd.get('parked', 0) + _hd.get('queued', 0)}</a></b><br>"
            f"<small>Holds (triage)</small></div></div>"
            f"<div data-live=\"nova-alerts\">{_alerts}</div>"
            f"{_rail}"
            f"<div class=glass><h3>Intend</h3>"
            f"<form method=get action=/make><input name=topic "
            f"placeholder=\"Name a topic…\">"
            f"<button class=btn>Stage it</button></form>"
            f"<small>Staging only — MAKE fires, never this box.</small></div>"
            f"<div class=glass><h3>Make</h3>"
            f"<form method=post action=/run>"
            f"<button class=btn>Make 1 video now</button></form>"
            f"<form method=post action=/workday>"
            f"<button class='btn ghost'>Start the day's work</button></form></div>"
            f"{_team}{_ship}"
            f"<div class=glass><small>{_hN.escape(str(_v.get('insight', '')))}</small></div>"
            f"{_LIVE_JS}</body></html>")
    except Exception:  # noqa: BLE001
        return "<p>Nova failed honestly.</p>"


def _serve_api_map(handler):
    """Realtime positions JSON. Never raises out."""
    try:
        _raw = _json.dumps(_map_state()).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _panel_state() -> dict:
    """Live control-room snapshot: map status + crew, render lock, busy
    jobs, stoppable jobs, server log tail, crew talk tail. Never raises."""
    _out: dict = {"tick": 0, "status": {}, "agents": [],
                  "lock": {"held": False, "holder": ""},
                  "busy": [], "stoppable": [], "log": [], "talk": [],
                  "pulse": {"views": 0, "window": "48h", "lag": True,
                            "at": "", "ok": False}}
    try:
        try:
            _pf = BASE / "output" / ".views_pulse.json"
            if _pf.exists():
                _pd = _json.loads(_pf.read_text(encoding="utf-8"))
                _out["pulse"] = {"views": int(_pd.get("views", 0) or 0),
                                 "window": str(_pd.get("window", "48h")),
                                 "lag": bool(_pd.get("lag", True)),
                                 "at": str(_pd.get("at", "")),
                                 "ok": bool(_pd.get("ok", False))}
        except Exception:  # noqa: BLE001
            pass
        try:
            _ms = _map_state() or {}
            _out["tick"] = _ms.get("tick", 0)
            _out["status"] = _ms.get("status", {})
            _out["agents"] = _ms.get("agents", [])
        except Exception:  # noqa: BLE001
            pass
        try:
            from proc import locked as _locked
            _held, _holder = _locked()
            _out["lock"] = {"held": bool(_held),
                            "holder": str(_holder or "")}
            try:
                import time as _tHB
                _inf = BASE / "output" / ".run_lock.d" / "info.json"
                if _inf.exists():
                    _it = _json.loads(_inf.read_text(encoding="utf-8"))
                    _age = _tHB.time() - float(_it.get("t", 0) or 0)
                    _out["lock"]["heartbeat_age_s"] = round(_age, 1)
                    _out["lock"]["stale"] = bool(_held and _age > 90)
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass
        try:
            global _STOPS_LK
            _lk = getattr(_try_claim, "_lk", None)
            _busy = getattr(_try_claim, "_busy", None)
            if _lk is not None and _busy is not None:
                with _lk:
                    _out["busy"] = sorted(list(_busy))
            if _STOPS_LK is not None:
                with _STOPS_LK:
                    _out["stoppable"] = sorted(list(_STOPS.keys()))
        except Exception:  # noqa: BLE001
            pass
        try:
            _lf = BASE / "output" / ".app_launcher.log"
            if _lf.exists():
                _out["log"] = _lf.read_text(
                    encoding="utf-8", errors="replace").splitlines()[-30:]
        except Exception:  # noqa: BLE001
            pass
        try:
            for _m in read_talk_file(12):
                _out["talk"].append(
                    {"t": _m.get("t", ""), "from": _m.get("from", ""),
                     "body": str(_m.get("body", ""))[:140]})
        except Exception:  # noqa: BLE001
            pass
        # Data ages: every number carries its freshness. Retention is
        # only as current as the last join, and the portal says so.
        try:
            import time as _tA
            _ages = {}
            for _fn in ("outcomes.jsonl", "promotion.json",
                        "voice_retention.json"):
                try:
                    _p = BASE / "output" / ".forge" / _fn
                    _ages[_fn] = round(
                        (_tA.time() - _p.stat().st_mtime) / 3600, 1)
                except Exception:  # noqa: BLE001
                    _ages[_fn] = -1
            _out["data_age_h"] = _ages
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def _serve_api_panel(handler):
    """Control-room JSON for the JARVIS panel. Never raises out."""
    try:
        _raw = _json.dumps(_panel_state()).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _serve_api_floor(handler):
    """
    Floor JSON: zones + occupancy + lock + pill, same _map_state source
    as the HTML floor (no duplicate faces). Auth-gated by the portal
    gate like all /api routes (forged/expired PARK). Never raises out.
    """
    try:
        _st = _map_state() or {}
        _agents = _st.get("agents") or []
        _zones = []
        for _a in _agents:
            try:
                _zones.append({
                    "hand": str(_a.get("name", "?")),
                    "room": str(_a.get("room", "")),
                    "active": bool(_a.get("active")),
                    "task": str(_a.get("task", "") or "")[:90],
                    "age_min": _a.get("age_min"),
                })
            except Exception:  # noqa: BLE001
                continue
        try:
            from proc import locked as _lockedJ
            _heldJ, _ = _lockedJ()
        except Exception:  # noqa: BLE001
            _heldJ = False
        _raw = _json.dumps({"zones": _zones, "lock": bool(_heldJ)}).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _pwa_manifest() -> dict:
    """Installable-app manifest: JOJO panel as a phone home-screen app.
    Never raises."""
    try:
        return {"name": "JOJO Studio — Jarvis Control",
                "short_name": "JOJO",
                "description": "Live control room for the JOJO video company.",
                "start_url": "/jarvis/",
                "scope": "/",
                "display": "standalone",
                "orientation": "portrait",
                "background_color": "%%CANVAS%%",
                "theme_color": "%%CANVAS%%",
                "icons": [
                    {"src": "/icon-192.png", "sizes": "192x192",
                     "type": "image/png", "purpose": "any"},
                    {"src": "/icon-512.png", "sizes": "512x512",
                     "type": "image/png", "purpose": "any maskable"}]}
    except Exception:  # noqa: BLE001
        return {}


def _serve_bytes(handler, data: bytes, ctype: str) -> None:
    """Raw bytes send (icons, manifest). Never raises out."""
    try:
        handler.send_response(200)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "max-age=86400")
        handler.end_headers()
        try:
            handler.wfile.write(data)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _serve_pwa(handler, path: str) -> bool:
    """Manifest + icons for Add-to-Home-screen. True if served."""
    try:
        if path == "/manifest.json":
            _serve_bytes(handler,
                         _json.dumps(_pwa_manifest()).encode("utf-8"),
                         "application/manifest+json")
            return True
        _icons = {"/icon-192.png": "assets/pwa/icon-192.png",
                  "/icon-512.png": "assets/pwa/icon-512.png",
                  "/apple-touch-icon.png":
                      "assets/pwa/apple-touch-icon.png"}
        if path in _icons:
            _p = BASE / _icons[path]
            if _p.exists():
                _serve_bytes(handler, _p.read_bytes(), "image/png")
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


_JARVIS_PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<link rel=manifest href="/manifest.json">
<meta name=theme-color content="%%CANVAS%%">
<meta name=mobile-web-app-capable content="yes">
<meta name=apple-mobile-web-app-capable content="yes">
<meta name=apple-mobile-web-app-status-bar-style content="black-translucent">
<link rel=apple-touch-icon href="/apple-touch-icon.png">
<link rel=icon type="image/png" sizes="192x192" href="/icon-192.png">
<title>JARVIS Control — JOJO Live</title>
<style>%%CSS%%</style></head><body>
<div class=sticky><h2>%%ICON:eye%% JARVIS Control</h2>
<div id=pills><span class="pill idle">…</span></div></div>
<div class=card><h3>Status — live</h3><div id=status><small>waiting…</small></div>
<div class=cap id=crewline></div>%%ACTION_NOTE%%</div>
<div class=card><h3>%%ICON:spark%% Make — one video at a time</h3>
<form method=post action=/run><button>%%ICON:play%% Make 1 video now<small>from the current job · posts it for you</small></button></form>
<details class=more><summary>More ways to make</summary>
<form method=post action=/workday style="margin-top:10px"><button class=ghost>%%ICON:spark%% Start the day's work<small>4 videos · ~1hr</small></button></form>
<form method=post action=/run style="margin-top:10px">
<input name=topic id=topic placeholder="Type a topic — makes exactly this">
<select name=niche id=niche>
<option value="">Let the machine choose the type</option>
%%LANE_OPTIONS%%
</select>
<label class=cap><input type=checkbox name=fast value=1 style="width:auto"> quick try — skips the last polish</label>
<button class=ghost>%%ICON:pin%% Make my topic<small>your topic · your type · posts it for you</small></button></form>
</details>
<form method=post action=/stop style="margin-top:22px;border-top:1px solid %%LINE_STRONG%%;padding-top:14px" onsubmit="return confirm('Stop the run? It halts safely between steps.')"><button class=stop id=stopbtn>%%ICON:stop%% Stop<small>stops safely between steps</small></button></form>
<div class=cap>Stops safely between steps — never ruins a video halfway.</div></div>
<div class=card><h3>%%ICON:shield%% Check — safe, fast</h3><div class=grid3>
<form method=post action=/wake><button class=ghost>%%ICON:hour%%<br>Wake</button></form>
<form method=post action=/table><button class=ghost>%%ICON:scale%%<br>Vote</button></form>
<form method=post action=/exam><button class=ghost>%%ICON:cap%%<br>Skills</button></form>
<form method=post action=/kpi><button class=ghost>%%ICON:chart%%<br>Scores</button></form>
<form method=post action=/study-pack><button class=ghost>%%ICON:book%%<br>Teach</button></form>
<form method=post action=/desktop><button class=ghost>%%ICON:screen%%<br>Big screen</button></form>
</div></div>
<div class=card><h3>%%ICON:mic%% Order in words</h3>
<form method=post action=/order><input name=order placeholder="e.g. make the gumball video fast — or just type a topic">
<button>SEND ORDER</button></form></div>
<div class=card><h3>%%ICON:eye%% Watch</h3><div class=grid3>
<form method=get action=/company><button class=nav>%%ICON:building%%<br>Team</button></form>
<form method=get action=/crew><button class=nav>%%ICON:people%%<br>Helpers</button></form>
<form method=get action=/talk><button class=nav>%%ICON:bubble%%<br>Chat</button></form>
<form method=get action=/academy><button class=nav>%%ICON:cap%%<br>School</button></form>
<form method=get action=/map><button class=nav>%%ICON:pin%%<br>Map</button></form>
<form method=get action=/eye><button class=nav>%%ICON:eye%%<br>Live view</button></form>
<form method=get action=/doctor><button class=nav>%%ICON:pulse%%<br>Health</button></form>
<form method=get action=/memory><button class=nav>%%ICON:brain%%<br>Memory</button></form>
</div></div>
<div class=card><h3>%%ICON:screen%% Put it on your phone</h3>
<div class=cap>On your Android: open this page in Chrome → ⋮ menu → <b>Add to Home screen</b> → the JOJO icon opens this room full-screen, like a real app.</div></div>
<div class=card><h3>%%ICON:pulse%% What's happening — live</h3><pre id=log>…</pre></div>
<div class=card><h3>%%ICON:bubble%% What the team is saying — live</h3><pre id=talk>…</pre></div>
<small>auto-refreshes every 4s · <a href='/' style='color:%%ACCENT%%'>One-Tap</a></small>
<script>
var S={};
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
// The same line-icon language the server-side markup uses, for the parts
// this script paints. Double quotes throughout: this string lives inside a
// JS single-quoted literal, where a single quote would end the line.
function ic(d){return '<svg width="14" height="14" viewBox="0 0 16 16" style="vertical-align:-2px" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'+d+'</svg>';}
var IC_JOB='<rect x="3.4" y="2.6" width="9.2" height="10.8" rx="1.6"/><path d="M6 6h4M6 8.4h4M6 10.8h2.4"/>';
var IC_HANDS='<circle cx="6" cy="5.4" r="2.3"/><path d="M2.2 13.2c0-2.2 1.7-3.5 3.8-3.5s3.8 1.3 3.8 3.5"/><path d="M11 3.6a2.1 2.1 0 010 4M12 9.9c1.6.3 2.6 1.5 2.6 3.3"/>';
var IC_EYE='<path d="M1.8 8S4 3.8 8 3.8 14.2 8 14.2 8 12 12.2 8 12.2 1.8 8 1.8 8z"/><circle cx="8" cy="8" r="1.8"/>';
async function poll(){
 try{var r=await fetch('/api/panel');S=await r.json();}catch(e){return;}
 var st=(S.status||{}),lk=(S.lock||{}),busy=(S.busy||[]),stop=(S.stoppable||[]);
 var running=lk.held||busy.length>0||st.working;
 var pills=running?'<span class="pill busy"><svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="currentColor"/></svg> WORKING'+(lk.holder?' — '+esc(lk.holder):'')+'</span>'
  :'<span class="pill idle"><svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="currentColor"/></svg> IDLE — crew standing by</span>';
  if(lk.held)pills+=' <span class="pill lock"><svg width="11" height="11" viewBox="0 0 16 16" style="vertical-align:-1px"><rect x="3" y="7" width="10" height="7" rx="1.5" fill="currentColor"/><path d="M5.5 7V5a2.5 2.5 0 015 0v2" stroke="currentColor" stroke-width="1.8" fill="none"/></svg> busy making a video</span>';
 if(busy.length)pills+=' <span class="pill busy">'+esc(busy.join(','))+'</span>';
 document.getElementById('pills').innerHTML=pills;
 var cls=st.working?'warn':(st.ok===false?'bad':'ok');
 document.getElementById('status').innerHTML=
  '<div>'+ic(IC_JOB)+(esc(st.directive)||'<small>no jobs yet</small>')+'</div>'
  +(st.phase?'<div>'+esc(st.phase)+'</div>':'')
  +(st.result?'<div class="'+cls+'">'+(st.working?'<svg width="14" height="14" viewBox="0 0 16 16" style="vertical-align:-2px"><circle cx="8" cy="8" r="6.5" stroke="%%MUTED%%" stroke-width="2" fill="none"/><path d="M8 4.5V8l2.5 2" stroke="%%MUTED%%" stroke-width="2" fill="none" stroke-linecap="round"/></svg> ':(st.ok===false?'<svg width="15" height="15" viewBox="0 0 16 16" style="vertical-align:-2px"><path d="M3 3l10 10M13 3L3 13" stroke="%%BAD%%" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg> ':'<svg width="15" height="15" viewBox="0 0 16 16" style="vertical-align:-2px"><path d="M2.5 8.5l3.5 3.5 7-8" stroke="%%OK%%" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg> '))+esc(st.result)+'</div>':'');
 document.getElementById('stopbtn').disabled=!running;
  var ag=(S.agents||[]),on=0,i;
  for(i=0;i<ag.length;i++)if(ag[i].active)on++;
  document.getElementById('crewline').innerHTML=ic(IC_HANDS)+' '+on+'/'+ag.length+' hands active now'
   +((S.pulse&&S.pulse.ok)?' · '+ic(IC_EYE)+' '+S.pulse.views+' views / '+(S.pulse.window||'48h'):'');
 document.getElementById('log').textContent=(S.log||[]).join('\\n')||'…';
 var th='';
 for(i=0;i<(S.talk||[]).length;i++){var m=S.talk[i];
  th+='['+m.t+'] '+m.from+': '+m.body+'\\n';}
 document.getElementById('talk').textContent=th||'…';}
setInterval(poll,4000);poll();
</script></body></html>"""


def _jarvis_note(handler) -> str:
    """The one-line answer to the tap he just made, ready for the page.

    Every action on the cockpit used to answer with a DIFFERENT page: the old
    single-screen `_PAGE`, so one tap flipped the phone between two designs
    and the confirmation looked like a screensaver from another product. The
    cockpit now keeps him on the cockpit and says the thing here instead.

    The note arrives through a URL query, which is text a browser can be
    talked into carrying, so it is escaped before it is HTML. Typed markup in
    an order line must not become markup on the panel.
    """
    _txt = ""
    try:
        import urllib.parse as _upJ
        _q = _upJ.parse_qs(_upJ.urlparse(
            str(getattr(handler, "path", "") or "")).query)
        _txt = str((_q.get("note") or [""])[0] or "")[:300]
    except Exception:  # noqa: BLE001
        _txt = ""
    if not _txt.strip():
        return ""
    import html as _hN
    _lead = _icon("check", "%%OK%%")
    return (f"<div class='result' id='actionnote'>{_lead} "
            f"{_hN.escape(_txt)}</div>")


def _serve_jarvis_page(handler):
    """JARVIS live control room page. Never raises out."""
    try:
        _raw = _fill(_JARVIS_PAGE.replace("%%ACTION_NOTE%%",
                                          _jarvis_note(handler))).encode(
            "utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(_raw)))
        handler.end_headers()
        try:
            handler.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _talk_html(limit: int = 100) -> str:
    """What the agents said — translated to baby-steps human language.
    Never raises."""
    try:
        from studio_agents import read_talk, humanize
        _msgs = read_talk(limit) or []
        if not _msgs:
            _h = "<small>Quiet so far — tap Morning check first.</small>"
        else:
            _h = "<pre>"
            for _m in _msgs:
                try:
                    _spoken = humanize(_m)
                    if _spoken.strip():
                        _h += _spoken + "\n"
                except Exception:  # noqa: BLE001
                    _h += (f"[{_m.get('t', '')}] {_m.get('from', '?')}: "
                           f"{(_m.get('body', ''))[:160]}\n")
            _h += "</pre>"
        return (_h + "<form method=get action=/talk><button class=ghost>"
                "↻ Reload chat</button></form>"
                "<small>Plain words above.</small>")
    except Exception as e:  # noqa: BLE001
        return f"Talk failed honestly: {e}"


def _wrap(title: str, body: str) -> str:
    try:
        return ("<!doctype html><html><head><meta charset=utf-8>"
                "<meta name=viewport content=\"width=device-width,"
                "initial-scale=1\">"
                f"<title>{title}</title>"
                "<style>%%CSS%%</style></head><body>" + _NAV + f"<h2>{title}</h2>" +
                body + "</body></html>")
    except Exception:  # noqa: BLE001
        return f"<html><body>{title}</body></html>"


def _crew_html() -> str:
    """Roll call: certification, exam scores, wake buttons. Never raises."""
    try:
        from studio_agents import build_crew, examine, OWNERSHIP
        _c, _ = build_crew()
        _r = examine(_c)
        _rows = ""
        for _n in ("foreman", "scout", "script", "voice", "clips",
                   "render", "sound", "merge", "upload", "qa",
                   "fixer"):
            _v = _r.get(_n, {})
            _cls = "ok" if _v.get("pass") else "warn"
            _rows += (f"<tr><td>{_n}</td><td class={_cls}>"
                      f"{_v.get('score', '?')}</td>"
                      f"<td class={_cls}>"
                      f"{'Ready' if _v.get('pass') else 'Learning'}"
                      f"</td>"
                      f"<td><small>{OWNERSHIP.get(_n, '?')}</small></td>"
                      f"<td><form method=post action=/wake-one>"
                      f"<input type=hidden name=agent value={_n}>"
                      f"<button class=ghost>Wake</button></form></td></tr>")
        return (f"<form method=post action=/exam>"
                f"<button>Check everyone now</button></form>"
                f"<table><tr><th>Helper</th><th>Skills check</th><th>Ready?</th>"
                f"<th>Where</th>"
                f"<th></th></tr>{_rows}</table>")
    except Exception as e:  # noqa: BLE001
        return f"Crew roll failed honestly: {e}"


def _parks_html() -> str:
    """THE TRIAGE TABLE. Every park, what the machine actually knows about
    it now, and the three moves that are genuinely different:

      re-upload  -- the file is on disk and the judges passed it (the only
                    case a ship is allowed; a rejected video cannot be
                    uploaded from a phone by tapping it),
      re-render  -- bounded healing: files the failed teeth in the crew's
                    own lesson ledger FIRST, so the next draft is not the
                    same draft, then renders once and queues a PASS,
      retire     -- takes it off the retry pile with a written reason, onto
                    the dead-letter list. The video is left on disk: this
                    files, it does not burn.

    Read-only. Never raises out (shows what it found instead)."""
    try:
        import html as _hP
        import sys as _sysP
        _sysP.path.insert(0, str(BASE))
        from main import (list_dead_letters, supervise_move, triage_rows,
                         tries_line)
        _rows = triage_rows() or []
        _dead = list_dead_letters() or []
        _vid = [r for r in _rows if r.get("kind") == "video"]
        _scr = [r for r in _rows if r.get("kind") != "video"]
        _found = [r for r in _vid if r.get("file_found")]
        _pass = [r for r in _vid if str(r.get("verdict")) == "PASS"]
        _out = [
            "<div class=card><h3>Waiting pile</h3><small>"
            + f"{len(_rows)} records: {len(_vid)} finished videos "
            + f"({len(_found)} found on disk, {len(_pass)} the judges "
            + f"passed) and {len(_scr)} scripts that never got rendered. "
            + f"{len(_dead)} retired.</small></div>"]
        if not _rows:
            _out.append("<div class=card><b>Nothing is parked.</b>"
                        "<div><small>Every render either shipped or is "
                        "still on the queue.</small></div></div>")
        for _r in _rows[:40]:
            _run = _hP.escape(str(_r.get("run_id", ""))[:60])
            _top = _hP.escape(str(_r.get("topic", ""))[:60])
            _facts = [f"<small>{_hP.escape(str(_r.get('kind', '')))} · "
                      f"{_r.get('age_days')} days old · "
                      f"{tries_line(_r.get('tries'))}</small>"]
            if _r.get("kind") == "video":
                _facts.append(
                    "<small>file: "
                    + ("<span style='color:%%OK%%'>found</span>"
                       if _r.get("file_found") else
                       "<span style='color:%%BAD%%'>gone</span>")
                    + f" · judges: {_hP.escape(str(_r.get('verdict') or 'no receipt'))}"
                    + (f" · cut for {_hP.escape(', '.join(_r.get('failed') or [])[:60])}"
                       if _r.get("failed") else "")
                    + (f" · passed with notes: "
                       f"{_hP.escape(', '.join(_r.get('notes') or [])[:60])}"
                       if _r.get("notes") else "") + "</small>")
            else:
                _facts.append("<small>script teeth: "
                              + _hP.escape(", ".join(
                                  _r.get("failed") or [])[:90] or "?")
                              + "</small>")
            _ctl = []
            if _r.get("kind") == "video" and _r.get("file_found") \
                    and str(_r.get("verdict")) == "PASS":
                _ctl.append("<form method=post action=/park-ship "
                            "style=display:inline><input type=hidden "
                            f"name=run value='{_run}'>"
                            "<button>Re-upload</button></form>")
            elif _r.get("kind") == "video":
                _why = ("the file is gone"
                        if not _r.get("file_found")
                        else f"judges said {_r.get('verdict')}")
                _ctl.append(f"<small>no re-upload: {_hP.escape(_why)} — "
                            "re-render instead</small>")
            if "render" in (_r.get("strategies_left") or []):
                _ctl.append("<form method=post action=/park-heal "
                            "style=display:inline><input type=hidden "
                            f"name=run value='{_run}'>"
                            "<button>Re-render</button></form>")
            elif _r.get("strategies_left"):
                # Tries left, but none of them are a render: the supervisor
                # would spend a try it does not have. Say which move is real.
                _ctl.append("<small>nothing to re-render — "
                            + _hP.escape(
                                supervise_move(_r["strategies_left"],
                                               _r.get("failed")))
                            + "</small>")
            else:
                _ctl.append("<small>out of tries — retire it</small>")
            _ctl.append("<form method=post action=/park-retire "
                        "style=display:inline>"
                        f"<input type=hidden name=run value='{_run}'>"
                        "<input type=text name=reason size=14 "
                        "placeholder='why retire?'> "
                        "<button>Retire</button></form>")
            _out.append("<div class=card><b>" + (_top or _run) + "</b>"
                        + "<div>" + "".join(_facts) + "</div>"
                        + "<div>" + " ".join(_ctl) + "</div></div>")
        if len(_rows) > 40:
            _out.append(f"<small>… {len(_rows) - 40} more records not "
                        "shown here (same pile, older).</small>")
        _out.append(f"<div class=card><h3>Retired ({len(_dead)})</h3>")
        if not _dead:
            _out.append("<small>Nothing retired yet. A park only lands here "
                        "when every strategy is used up or you retire it "
                        "with a reason.</small>")
        for _d in _dead[:15]:
            _out.append("<div><small><b>"
                        + _hP.escape(str(_d.get("topic")
                                          or _d.get("title") or "")[:52])
                        + "</b> — "
                        + _hP.escape(str(_d.get("dead_reason", ""))[:120])
                        + f" <i>({_hP.escape(str(_d.get('dead_by', '?')))}"
                        f" @ {_hP.escape(str(_d.get('dead_time', ''))[:16])})"
                        "</small></div>")
        _out.append("</div>")
        _out.append("<p><small>Retiring a record never deletes the video. "
                    "Re-render goes to the queue, never straight to "
                    "public — that button stays yours.</small></p>")
        return "".join(_out)
    except Exception as e:  # noqa: BLE001
        return (f"<div class=card>Triage could not read the pile: "
                f"{str(e)[:120]}</div>")


def _sale_html() -> str:
    """O-3 buyer calm: clean tier visible, paper present, version
    banner, no tofu, no Windows-only surprises. Read-only. Never
    raises."""
    try:
        import html as _hS
        import sys as _sysS
        _rows = []
        # Tier: free stamp vs paid clean, from the license itself.
        _rows.append("<h3>Your tier</h3>")
        try:
            _lic = (BASE / "LICENSE-BUYER.txt").read_text(
                encoding="utf-8", errors="replace").splitlines()
            # The tier is found by its heading. Reading fixed line numbers
            # meant any reflow of the licence printed unrelated words as the
            # buyer's own tier.
            _at = -1
            for _i, _l in enumerate(_lic):
                if _l.strip().upper().startswith("THE MARK ON YOUR VIDEOS"):
                    _at = _i + 1
                    break
            _keep = []
            for _l in _lic[_at:] if _at >= 0 else []:
                if not _l.strip():
                    break
                _keep.append(_l.strip())
            _tier = (" ".join(_keep) if _keep
                     else "Free tier: watermark + site mark on renders.")
            _rows.append(f"<p>{_hS.escape(_tier[:240])}</p>")
        except Exception:  # noqa: BLE001
            _rows.append("<p>Free tier: watermark + site mark on "
                         "renders.</p>")
        # Paper: present or named missing.
        _rows.append("<h3>Paper</h3><ul>")
        for _fn, _lbl in (("LICENSE-BUYER.txt", "buyer license"),
                          ("THIRD-PARTY-NOTICES", "third-party notices"),
                          ("output/clip_licenses.json", "clip provenance"),
                          ("output/claims.csv", "claims ledger")):
            try:
                _ok = (BASE / _fn).exists()
            except Exception:  # noqa: BLE001
                _ok = False
            _rows.append(f"<li>{'present' if _ok else 'MISSING'} — "
                         f"{_lbl} ({_hS.escape(_fn)})</li>")
        _rows.append("</ul>")
        # Version banner: master SHA + age, stale named loudly.
        try:
            import sys as _sysV
            _sysV.path.insert(0, str(BASE))
            from proc import build_stamp as _bsS
            _st = _bsS() or {}
            _rows.append(
                f"<h3>Version</h3><p>Master {_hS.escape(str(_st.get('sha', '?')))} "
                f"({_hS.escape(str(_st.get('date', '?')))}, "
                f"{_st.get('age_d', '?')}d old)"
                f"{' — STALE (>7d): pull before trusting' if _st.get('stale') else ''}</p>")
        except Exception:  # noqa: BLE001
            _rows.append("<h3>Version</h3><p>unknown</p>")
        # Platform notes: no Windows-only surprises.
        try:
            _plat = _sysS.platform
            _notes = ("Windows-first (toasts via tray/ToastManager). "
                      if _plat == "win32" else
                      "macOS/Linux toast paths present, untested on "
                      "this box — first ring proves them. ")
            _notes += (f"Python {_sysS.version_info.major}."
                       f"{_sysS.version_info.minor}. Sale builds strip "
                       f"XTTS (JOJO_SALE_BUILD=1, model license). No "
                       f"tofu: pages serve UTF-8, logs quarantine "
                       f"[?xx].")
            _rows.append(f"<h3>Platform</h3><p>{_hS.escape(_notes)}</p>")
        except Exception:  # noqa: BLE001
            pass
        _rows.append("<h3>Support</h3><p>Questions go to <a href='/talk'>"
                     "Crew Talk</a> — human reply within 48 hours, "
                     "business days. Terms: as-licensed, no warranty "
                     "(see buyer license paper).</p>")
        return "\n".join(_rows)
    except Exception:  # noqa: BLE001
        return "<p>Buyer page failed honestly.</p>"


def _esc(text) -> str:
    """Text as HTML may display it, never as HTML.

    The panel prints things a person typed -- a topic in "make the gumball
    video fast", an order line, an exception that carries a filename. Two
    pages injected the status string raw into the document, which on a
    signed-in surface means typed markup runs with the session cookie in
    hand. Measured 2026-12-16 in `_page` and `_eye`.
    """
    try:
        import html as _hE
        return _hE.escape(str(text if text is not None else ""))
    except Exception:  # noqa: BLE001
        return str(text or "")


def _icon(name: str, color: str = "currentColor") -> str:
    """L-4 inline SVG icons for functional glyphs (status marks, pills,
    transport, and every mark on the phone control room).

    Crisp at any DPI, readable without emoji fonts, colorblind-distinct
    shapes, and they take the page's own colour. Measured 2026-12-16: the
    cockpit ran on ~20 emoji, so the same button rendered as a different
    picture on iOS and Android, tinted itself by OS default, and the screen
    read as a prototype instead of a product. Pages that a buyer signs into
    carry no emoji now; `%%ICON:name%%` in a page string resolves here at
    render time. Never raises, and an unknown name returns "" so a typo
    cannot print a raw token -- the panel suite pins that every name a page
    asks for has a glyph behind it.
    """
    try:
        _svgs = {
            "check": (f"<svg width='15' height='15' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M2.5 8.5l3.5 "
                      f"3.5 7-8' stroke='{color}' stroke-width='2.5' "
                      f"fill='none' stroke-linecap='round'/></svg>"),
            "cross": (f"<svg width='15' height='15' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M3 3l10 10M13 "
                      f"3L3 13' stroke='{color}' stroke-width='2.5' "
                      f"fill='none' stroke-linecap='round'/></svg>"),
            "dot": (f"<svg width='11' height='11' viewBox='0 0 12 12' "
                    f"style='vertical-align:0'><circle cx='6' cy='6' r='5' "
                    f"fill='{color}'/></svg>"),
            "stop": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                     f"style='vertical-align:-2px'><rect x='2.5' y='2.5' "
                     f"width='11' height='11' rx='2' fill='{color}'/></svg>"),
            "play": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                     f"style='vertical-align:-2px'><path d='M4 2.5l9 5.5-9 "
                     f"5.5z' fill='{color}'/></svg>"),
            "hour": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                     f"style='vertical-align:-2px'><circle cx='8' cy='8' "
                     f"r='6.5' stroke='{color}' stroke-width='2' "
                     f"fill='none'/><path d='M8 4.5V8l2.5 2' stroke='{color}' "
                     f"stroke-width='2' fill='none' "
                     f"stroke-linecap='round'/></svg>"),
            # One line-icon language for the whole control room. The phone
            # panel used twenty emoji for its buttons and headings: the same
            # action looked different on iOS and Android, tinted itself pink
            # or blue by the OS, and read as a prototype rather than a
            # product. These carry the same meaning as crisp strokes that
            # take the page's own colour at any DPI.
            "spark": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M8 2l1.5 3.7L13 "
                      f"7l-3.5 1.3L8 12l-1.5-3.7L3 7l3.5-1.3z' fill='"
                      f"{color}'/></svg>"),
            "shield": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                       f"style='vertical-align:-2px'><path d='M8 2.2l4.6 "
                       f"1.7v4c0 3.1-4.6 5-4.6 5s-4.6-1.9-4.6-5v-4z' "
                       f"stroke='{color}' stroke-width='1.8' fill='none' "
                       f"stroke-linejoin='round'/></svg>"),
            "mic": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                    f"style='vertical-align:-2px'><rect x='6' y='2.2' "
                    f"width='4' height='7' rx='2' stroke='{color}' "
                    f"stroke-width='1.8' fill='none'/><path d='M4 8a4 4 0 "
                    f"008 0M8 12v1.8' stroke='{color}' stroke-width='1.8' "
                    f"fill='none' stroke-linecap='round'/></svg>"),
            "eye": (f"<svg width='15' height='15' viewBox='0 0 16 16' "
                    f"style='vertical-align:-2px'><path d='M1.8 8S4 3.8 8 "
                    f"3.8 14.2 8 14.2 8 12 12.2 8 12.2 1.8 8 1.8 8z' "
                    f"stroke='{color}' stroke-width='1.7' fill='none'/>"
                    f"<circle cx='8' cy='8' r='2' fill='{color}'/></svg>"),
            "scale": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M8 2.5v10M3.5 "
                      f"13h9M4 5.5l-2 4h4zM12 5.5l-2 4h4z M2 5.5h12' "
                      f"stroke='{color}' stroke-width='1.6' fill='none' "
                      f"stroke-linejoin='round'/></svg>"),
            "cap": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                    f"style='vertical-align:-2px'><path d='M1.6 6.2L8 "
                    f"3.2l6.4 3L8 9.2z' fill='{color}'/><path d='M4 "
                    f"7.6v3c0 1.3 8 1.3 8 0v-3' stroke='{color}' "
                    f"stroke-width='1.6' fill='none'/></svg>"),
            "chart": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M2.5 13.5h11' "
                      f"stroke='{color}' stroke-width='1.6'/><rect x='3.5' "
                      f"y='8' width='2.4' height='4' fill='{color}'/><rect "
                      f"x='7' y='4.5' width='2.4' height='7.5' "
                      f"fill='{color}'/><rect x='10.5' y='6.5' width='2.4' "
                      f"height='5.5' fill='{color}'/></svg>"),
            "book": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                     f"style='vertical-align:-2px'><path d='M8 4.6C6.6 3.5 "
                     f"4.6 3.4 3 3.9v8.2c1.6-.5 3.6-.4 5 .7 1.4-1.1 3.4-1.2 "
                     f"5-.7V3.9c-1.6-.5-3.6-.4-5 .7z M8 4.6v8.2' "
                     f"stroke='{color}' stroke-width='1.6' fill='none' "
                     f"stroke-linejoin='round'/></svg>"),
            "screen": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                       f"style='vertical-align:-2px'><rect x='2' y='3.2' "
                       f"width='12' height='8' rx='1.4' stroke='{color}' "
                       f"stroke-width='1.7' fill='none'/><path d='M6 13.6h4' "
                       f"stroke='{color}' stroke-width='1.7' "
                       f"stroke-linecap='round'/></svg>"),
            "building": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                         f"style='vertical-align:-2px'><path d='M3 13.5V5.4L8 "
                         f"3l5 2.4v8.1z M6.2 7.2h1.2M8.6 7.2h1.2M6.2 9.8h1.2"
                         f"M8.6 9.8h1.2M2 13.5h12' stroke='{color}' "
                         f"stroke-width='1.5' fill='none' "
                         f"stroke-linejoin='round'/></svg>"),
            "people": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                       f"style='vertical-align:-2px'><circle cx='6' cy='5.4' "
                       f"r='2.3' stroke='{color}' stroke-width='1.6' "
                       f"fill='none'/><path d='M2.2 13.2c0-2.2 1.7-3.5 "
                       f"3.8-3.5s3.8 1.3 3.8 3.5' stroke='{color}' "
                       f"stroke-width='1.6' fill='none'/><path d='M11 "
                       f"3.6a2.1 2.1 0 010 4M12 9.9c1.6.3 2.6 1.5 2.6 "
                       f"3.3' stroke='{color}' stroke-width='1.5' "
                       f"fill='none' stroke-linecap='round'/></svg>"),
            "bubble": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                       f"style='vertical-align:-2px'><path d='M2.4 3.4h11.2"
                       f"v7.2H7.4l-3 2.4v-2.4H2.4z' stroke='{color}' "
                       f"stroke-width='1.7' fill='none' "
                       f"stroke-linejoin='round'/></svg>"),
            "pin": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                    f"style='vertical-align:-2px'><path d='M8 14.2S12 9.8 12 "
                    f"6.6A4 4 0 004 6.6c0 3.2 4 7.6 4 7.6z' stroke='{color}' "
                    f"stroke-width='1.7' fill='none'/><circle cx='8' cy='6.4' "
                    f"r='1.7' fill='{color}'/></svg>"),
            "pulse": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M1.8 8.6h2.8L6.2 "
                      f"4l2.4 8 1.8-3.4h2.8' stroke='{color}' "
                      f"stroke-width='1.8' fill='none' "
                      f"stroke-linecap='round' "
                      f"stroke-linejoin='round'/></svg>"),
            "brain": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                      f"style='vertical-align:-2px'><path d='M8 3.2a2.8 2.8 "
                      f"0 00-2.8 2.7 2.4 2.4 0 00-.9 4.5A2.5 2.5 0 008 "
                      f"12.9a2.5 2.5 0 003.7-2.5 2.4 2.4 0 00-.9-4.5A2.8 2.8 "
                      f"0 008 3.2z M8 3.2v9.7' stroke='{color}' "
                      f"stroke-width='1.5' fill='none' "
                      f"stroke-linejoin='round'/></svg>"),
            "link": (f"<svg width='14' height='14' viewBox='0 0 16 16' "
                     f"style='vertical-align:-2px'><path d='M6.6 9.4l2.8-2.8' "
                     f"stroke='{color}' stroke-width='1.7' fill='none' "
                     f"stroke-linecap='round'/><path d='M5.4 7.2L4 8.6a2.5 "
                     f"2.5 0 003.5 3.5l1.4-1.4M10.6 8.8L12 7.4a2.5 2.5 0 "
                     f"00-3.5-3.5L7.1 5.3' stroke='{color}' "
                     f"stroke-width='1.6' fill='none' "
                     f"stroke-linecap='round'/></svg>"),
        }
        return _svgs.get(str(name or ""), "")
    except Exception:  # noqa: BLE001
        return ""


def _student_extra(fg: str, rounds: list) -> str:
    """Student confirm cards: dataset SHA/rows, last-round age, rounds
    bar, model-vs-template, agreement/memorization/forgetting/drift
    chips, human counter + verify toggle, never-on-exam proof, idle
    window, try/promote/pause/verify forms. Read-only except the four
    forms (all guarded, all logged). Never raises."""
    try:
        import html as _hE
        import json as _jE
        import os as _oE
        import sys as _sysE
        _sysE.path.insert(0, str(BASE))
        _h = ""
        # Dataset SHA + rows + filter counter.
        try:
            _sha, _rows_n = "?", 0
            _tp = _oE.path.join(fg, "train.jsonl")
            if _oE.path.exists(_tp):
                import hashlib as _hhE
                _hh = _hhE.sha256()
                with open(_tp, "rb") as _f:
                    for _b in iter(lambda: _f.read(65536), b""):
                        _hh.update(_b)
                _sha = _hh.hexdigest()[:12]
                with open(_tp, encoding="utf-8",
                          errors="replace") as _f:
                    _rows_n = sum(1 for _l in _f if _l.strip())
            _flt = {}
            try:
                _rep = _jE.loads(open(_oE.path.join(
                    fg, "report.json"), encoding="utf-8").read()) or {}
                _flt = _rep.get("lesson_filter", {}) or {}
            except Exception:  # noqa: BLE001
                pass
            _h += (f"<div class=card><h3>Dataset</h3><div>SHA {_sha} · "
                   f"{_rows_n} rows · filter kept {_flt.get('kept', '?')} "
                   f"/ poison {_flt.get('poison', '?')} / unverified "
                   f"{_flt.get('unverified', '?')}</div></div>")
        except Exception:  # noqa: BLE001
            pass
        # Last-round age + rounds bar.
        try:
            import datetime as _dtE
            _last_age, _bar = "?", ""
            _ts = []
            for _r in (rounds or [])[-12:]:
                try:
                    _ts.append(_dtE.datetime.fromisoformat(
                        str(_r.get("t_end", ""))[:16]))
                except Exception:  # noqa: BLE001
                    continue
            if _ts:
                _age = (_dtE.datetime.now() - max(_ts)
                        ).total_seconds() / 3600
                _last_age = (f"{_age:.1f}h ago" if _age >= 1
                             else f"{int(_age * 60)}m ago")
            _cells = []
            for _r in (rounds or [])[-12:]:
                _v = str(_r.get("verdict", ""))
                _c = ("%%OK%%" if _v == "SHIP" else
                      ("%%MUTED%%" if _v == "HOLD" else "%%BAD%%"))
                _cells.append(
                    f"<span style='display:inline-block;width:14px;"
                    f"height:14px;border-radius:3px;background:{_c};"
                    f"margin-right:3px' title='r{_r.get('n', '?')} "
                    f"{_hE.escape(_v)}'></span>")
            _bar = "".join(_cells) or "<small>no rounds</small>"
            _h += (f"<div class=card><h3>Pulse</h3><div>last round "
                   f"{_last_age}</div><div>{_bar}</div></div>")
        except Exception:  # noqa: BLE001
            pass
        # Model-vs-template + chips + drift + never-on-exam + humans.
        try:
            _g = {}
            try:
                _g = _jE.loads(open(_oE.path.join(
                    fg, "gate.json"), encoding="utf-8").read()) or {}
            except Exception:  # noqa: BLE001
                pass
            _chips = (f"model {_g.get('model_pass', '?')} · template "
                      f"{_g.get('template_pass', '?')} · agree "
                      f"{_g.get('judge_agreement', '?')} · mem "
                      f"{_g.get('memorization', '?')} · forgot "
                      f"{_g.get('forgetting_lost', '?')} · drift "
                      f"{'match' if _g.get('dataset_match') else 'STALE'}")
            try:
                from eval_gate import exam_overlap as _xo
                _xo_r = _xo() or {}
                _exam = ("clean" if _xo_r.get("clean") else
                         f"OVERLAP {_xo_r.get('overlap')}")
            except Exception:  # noqa: BLE001
                _exam = "uncheckable"
            _hv_n = 0
            try:
                _hvp = str(BASE / "output" / ".human_verified.jsonl")
                if _oE.path.exists(_hvp):
                    with open(_hvp, encoding="utf-8",
                              errors="replace") as _f:
                        _hv_n = sum(1 for _l in _f if _l.strip())
            except Exception:  # noqa: BLE001
                pass
            _vo = True
            try:
                _vp = str(BASE / "output" / ".verified_only.json")
                if _oE.path.exists(_vp):
                    _vo = bool(_jE.loads(open(
                        _vp, encoding="utf-8").read()))
            except Exception:  # noqa: BLE001
                pass
            _h += (f"<div class=card><h3>Chips</h3><div><small>"
                   f"{_hE.escape(_chips)}</small></div>"
                   f"<div><small>exam-overlap: {_exam} · human-verified: "
                   f"{_hv_n} (filter {'ON' if _vo else 'OFF'})</small></div>"
                   f"<form method=post action=/verify>"
                   f"<input name=text placeholder='paste gold text'>"
                   f"<button class=ghost>Stamp gold</button></form>"
                   f"</div>")
        except Exception:  # noqa: BLE001
            pass
        # Idle window.
        try:
            from train_loop import idle_status as _idle
            _id = _idle() or {}
            _h += (f"<div class=card><h3>Idle</h3><div><small>"
                   f"{'idle now' if _id.get('idle') else _hE.escape(str(_id.get('reason', 'busy')))}"
                   f" · next window {_hE.escape(str(_id.get('next_window', '?')))}</small></div></div>")
        except Exception:  # noqa: BLE001
            pass
        # Try / promote / pause / verify forms.
        _h += ("""<div class=card><h3>Try</h3><form method=post action=/try>"""
               """<input name=topic placeholder="topic for a student draft">"""
               """<button>File try-topic</button></form>"""
               """<small>Template side shows now; student side lands next eval.</small></div>"""
               """<div class=card><h3>Promote</h3><form method=post action=/promote>"""
               """<input name=actor placeholder="owner name">"""
               """<label><input type=checkbox name=confirm value=YES> I reviewed the lift row</label>"""
               """<button>Promote on lift</button></form>"""
               """<small>Needs held-out lift plus explicit confirm. Vibe promotes nothing.</small></div>"""
               """<div class=card><h3>Pause</h3><form method=post action=/pause>"""
               """<input name=actor placeholder="owner name">"""
               """<button class=ghost>Pause loop</button></form>"""
               """<form method=post action=/resume><button class=ghost>Resume</button></form></div>""")
        return _h
    except Exception:  # noqa: BLE001
        return ""


def _loop_banner() -> str:
    """Student-loop watchdog banner: heartbeat per round, alarm when
    the loop dies silently (renders excluded, same lock respected).
    Never raises."""
    try:
        import sys as _sysL
        _sysL.path.insert(0, str(BASE))
        from train_loop import loop_watch as _lw
        _w = _lw() or {}
        if _w.get("alive"):
            return (f"<div><small>loop pulse: last round "
                    f"{_w.get('age_h', 0)}h ago — beating</small></div>")
        return (f"<div class='result bad'>LOOP DEAD — "
                f"{_w.get('reason', '?')}. Restart train_loop "
                f"--continuous.</div>")
    except Exception:  # noqa: BLE001
        return ""


def _company_html() -> str:
    """KPIs, clubhouse, rooms tail, curriculum status. Never raises."""
    try:
        _h = "<h3>Winners</h3>"
        try:
            _ct = (BASE / "output" / ".clubhouse.txt").read_text(
                encoding="utf-8", errors="replace")
            _h += f"<pre>{_ct[:800]}</pre>"
        except Exception:  # noqa: BLE001
            _h += "<small>No scores yet — run: KPI refresh.</small>"
        _h += ("<form method=post action=/kpi><button>Update scores"
               "</button></form>"
               "<form method=post action=/study-pack>"
               "<button class=ghost>Teach the crew</button></form>")
        # Outcome KPI trio: retention + parks + quota, one strip.
        # Cached KPI file only (score_day runs exams -- never on a
        # page view).
        try:
            _ret, _prk, _quo = "?", "?", "?"
            try:
                import datetime as _dtK
                _kp = _json.loads((BASE / "output" / ".kpi.json")
                                  .read_text(encoding="utf-8")) or {}
                _today_k = _kp.get(_dtK.date.today().isoformat(), {})
                _vals = [v for v in _today_k.values()
                         if isinstance(v, dict)]
                if _vals:
                    _ret = f"{sum(float(v.get('retention', 0) or 0) for v in _vals) / len(_vals):.1f}%"
            except Exception:  # noqa: BLE001
                pass
            try:
                _np = len(list((BASE / "output" / ".parked").glob("*.json")))
                _prk = f"{_np} parked"
            except Exception:  # noqa: BLE001
                pass
            try:
                import datetime as _dtQ
                _qp = BASE / "output" / ".quota_log.jsonl"
                _nq = 0
                if _qp.exists():
                    _today = _dtQ.date.today().isoformat()
                    for _ln in _qp.read_text(
                            encoding="utf-8",
                            errors="replace").splitlines():
                        if _today in _ln:
                            _nq += 1
                _quo = f"{_nq} quota hits today"
            except Exception:  # noqa: BLE001
                pass
            _h += (f"<div class=strip>{_icon('chart', '%%MUTED%%')} retention "
                   f"{_ret} · {_icon('stop', '%%MUTED%%')} {_prk} · "
                   f"{_icon('hour', '%%MUTED%%')} {_quo}</div>")
        except Exception:  # noqa: BLE001
            pass
        try:
            _rl = (BASE / "output" / ".rooms.jsonl").read_text(
                encoding="utf-8", errors="replace").strip().splitlines()
            _h += "<h3>Rooms — latest</h3><pre>"
            for _row in _rl[-8:]:
                try:
                    _e = _json.loads(_row)
                    _h += (f"{_e.get('t', '')} [{_e.get('room', '')}] "
                           f"{(_e.get('event') or '')[:90]}\n")
                except Exception:  # noqa: BLE001
                    pass
            _h += "</pre>"
        except Exception:  # noqa: BLE001
            _h += "<small>No room activity yet.</small>"
        try:
            _mem = _json.loads((BASE / "output" / ".agent_lessons.json")
                               .read_text(encoding="utf-8")) or []
            _h += f"<small>What the team remembers: {len(_mem)} notes.</small>"
        except Exception:  # noqa: BLE001
            _h += "<small>What the team remembers: empty.</small>"
        return _h
    except Exception as e:  # noqa: BLE001
        return f"Company failed honestly: {e}"


def _academy_html() -> str:
    """Curriculum per employee + exam trigger. Never raises."""
    try:
        from studio_agents import ACADEMY
        _h = ("<form method=post action=/exam>"
              "<button>Check everyone now</button></form>")
        for _n in ("foreman", "scout", "script", "voice", "clips",
                   "render", "sound", "merge", "upload", "qa",
                   "fixer"):
            _ls = (ACADEMY or {}).get(_n, [])
            _h += f"<h3>{_n} — {len(_ls)} notes</h3><pre>"
            for _l in _ls:
                _h += f"- {_l[:140]}\n"
            _h += "</pre>"
        return _h
    except Exception as e:  # noqa: BLE001
        return f"Academy failed honestly: {e}"


_MAP_ROOMS = [
    ("office", "Foreman Office", 2, 2, 20, 14),
    ("table", "Meeting Table", 40, 2, 20, 14),
    ("qa", "QA Review", 78, 2, 20, 14),
    ("script", "Script Desks", 2, 20, 20, 16),
    ("voice", "Voice Booth", 26, 20, 14, 16),
    ("clips", "Clips Library", 44, 20, 18, 16),
    ("render", "Render Floor", 66, 20, 32, 16),
    ("sound", "Sound Den", 2, 40, 16, 14),
    ("merge", "Merge Dock", 22, 40, 16, 14),
    ("upload", "Upload Gate", 42, 40, 16, 14),
    ("study", "Study Room", 62, 40, 16, 14),
    ("exam", "Exam Hall", 82, 40, 16, 14),
    ("produce", "Producing", 2, 58, 30, 14),
    ("scoutden", "Scout Den", 34, 58, 30, 14),
    ("club", "Clubhouse", 66, 58, 32, 14),
]
_MAP_AGENTS = [
    ("foreman", "office", "%%ACCENT%%"), ("scout", "scoutden", "%%MUTED%%"),
    ("script", "script", "%%OK%%"),
    ("voice", "voice", "%%INK%%"), ("clips", "clips", "%%MUTED%%"),
    ("render", "render", "%%INK%%"), ("sound", "sound", "%%ACCENT%%"),
    ("merge", "merge", "%%MUTED%%"), ("upload", "upload", "%%OK%%"),
    ("qa", "qa", "%%INK%%"), ("fixer", "produce", "%%MUTED%%"),
]
_MAP_ROOM_OF = {"scout": "scoutden", "script": "script", "voice": "voice", "clips": "clips",
                "render": "render", "sound": "sound", "merge": "merge",
                "upload": "upload", "qa": "qa", "foreman": "office",
                "fixer": "produce"}


def _map_state() -> dict:
    """Realtime company map: room per agent from live talk (talked in
    last 5 min = at their station working, else table/clubhouse),
    deterministic wander so every viewer sees the same pixel crew,
    plus each agent's last words and a status snapshot (directive,
    workday phase, last phone result). Never raises."""
    import hashlib as _hl
    import time as _tt
    try:
        _recent: dict = {}
        _words: dict = {}
        _ages: dict = {}
        try:
            _now = _dt.datetime.now()
            for _m in read_talk_file(200):
                try:
                    _who = str(_m.get("from", "")).lower()
                    _body = str(_m.get("body", "") or "")[:90]
                    if _who and _body:
                        # Zero local paths on the map: friendly renders
                        # file paths as words before they ever ship.
                        try:
                            from studio_agents import friendly as _frM
                            _body = _frM(_body)
                        except Exception:  # noqa: BLE001
                            pass
                        _words[_who] = _body
                    _mt = None
                    for _fmt in ("%Y-%m-%d %H:%M:%S",
                                 "%Y-%m-%d %H:%M"):
                        try:
                            _mt = _dt.datetime.strptime(
                                f"{_now.date()} {_m.get('t', '00:00')}",
                                _fmt)
                            break
                        except Exception:  # noqa: BLE001
                            pass
                    if _mt is None:
                        continue
                    _age = (_now - _mt).total_seconds() / 60
                    # Mission-map reskin: every agent carries task (last
                    # words) + age (minutes since). Empties stay visible
                    # server-side (client toggles Show-idle).
                    try:
                        _prev = _ages.get(_who)
                        if _prev is None or _age < _prev:
                            _ages[_who] = round(_age, 1)
                    except Exception:  # noqa: BLE001
                        pass
                    if _age < 5 and _age >= -2:
                        _recent[_who] = True
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
        _status = {"directive": "", "phase": "", "result": "",
                   "ok": True, "working": False}
        try:
            _d = _json.loads((BASE / "output" / ".directive.json")
                             .read_text(encoding="utf-8"))
            if _d.get("topic"):
                _status["directive"] = (
                    f"[{_d.get('niche', '')}] {_d.get('topic', '')}")[:90]
        except Exception:  # noqa: BLE001
            pass
        try:
            _w = _json.loads((BASE / "output" / ".workday.json")
                             .read_text(encoding="utf-8"))
            _p = (_w.get("produce") or {})
            if _p.get("state") == "working":
                _status["phase"] = str((_p.get("detail") or ""))[:90]
                # Stale-job guard: renders always hold the run lock. A
                # "produce: working" with no lock is a dead run whose
                # phase file never cleared (proven: map showed working
                # for hours with no render). Downgrade, don't lie.
                try:
                    from proc import locked as _lockedM
                    _heldM, _ = _lockedM()
                except Exception:  # noqa: BLE001
                    _heldM = True
                if not _heldM:
                    _status["phase"] += " — job ended?"
                    _status["working"] = False
            else:
                for _k in ("table", "exams", "directive", "clubhouse"):
                    _ph = (_w.get(_k) or {})
                    if _ph.get("detail"):
                        _status["phase"] = (
                            f"{_k}: {_ph.get('detail')[:70]}")
        except Exception:  # noqa: BLE001
            pass
        try:
            _r = _json.loads((BASE / "output" / ".phone_result.json")
                             .read_text(encoding="utf-8"))
            if _r.get("action"):
                try:
                    from studio_agents import friendly as _fr4
                    _rd = _fr4(str(_r.get("detail", ""))[:70])
                except Exception:  # noqa: BLE001
                    _rd = str(_r.get("detail", ""))[:70]
                if str(_r.get("state", "")) == "working":
                    _status["result"] = (
                        f"<svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><circle cx='8' cy='8' r='6.5' stroke='%%MUTED%%' stroke-width='2' fill='none'/><path d='M8 4.5V8l2.5 2' stroke='%%MUTED%%' stroke-width='2' fill='none' stroke-linecap='round'/></svg> {_r.get('action')}: {_rd}")
                    _status["ok"] = True
                    _status["working"] = True
                    try:
                        from proc import locked as _lockedR
                        _heldR, _ = _lockedR()
                    except Exception:  # noqa: BLE001
                        _heldR = True
                    if not _heldR:
                        _status["result"] += " — ended?"
                        _status["working"] = False
                else:
                    _status["result"] = (
                        f"{_r.get('action')}: {_rd}")
                    _status["ok"] = bool(_r.get("ok"))
        except Exception:  # noqa: BLE001
            pass
        _tick = int(_tt.time() // 4)
        _agents = []
        for _name, _room, _color in _MAP_AGENTS:
            try:
                _rect = next(r for r in _MAP_ROOMS if r[0] == _room)
                _, _, _rx, _ry, _rw, _rh = _rect
                _seed = int(_hl.md5(
                    f"{_name}{_tick}".encode()).hexdigest(), 16)
                _x = _rx + 3 + (_seed % max(1, _rw - 6))
                _y = _ry + 4 + ((_seed >> 8) % max(1, _rh - 7))
                _agents.append({"name": _name, "room": _room,
                                "x": _x, "y": _y, "color": _color,
                                "active": bool(_recent.get(_name)),
                                "msg": _words.get(_name, ""),
                                "task": _words.get(_name, ""),
                                "age_min": _ages.get(_name)})
            except Exception:  # noqa: BLE001
                pass
        return {"tick": _tick, "status": _status, "rooms": [
            {"id": r[0], "label": r[1], "x": r[2], "y": r[3],
             "w": r[4], "h": r[5]} for r in _MAP_ROOMS],
            "agents": _agents}
    except Exception:  # noqa: BLE001
        return {"tick": 0, "rooms": [], "agents": []}


def read_talk_file(limit: int = 100):
    """Crew talk tail from disk (shared with studio_agents). Never raises."""
    try:
        _p = BASE / "output" / ".crew_talk.jsonl"
        if not _p.exists():
            return []
        _lines = _p.read_text(encoding="utf-8",
                              errors="replace").splitlines()
        _out = []
        for _ln in _lines[-limit:]:
            try:
                _out.append(_json.loads(_ln))
            except Exception:  # noqa: BLE001
                pass
        return _out
    except Exception:  # noqa: BLE001
        return []


_MAP_PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Team map</title>
<style>%%CSS%%</style></head><body>
<h2>◉ Team map</h2>
<div class=strip id=status><small>waiting…</small></div>
<canvas id=m width=400 height=288></canvas>
<div class=chips id=rooms></div>
<div class=roster id=roster><small>Tap a room to see who is inside.</small></div>
<div><small id=legend></small></div>
<script>
var cv=document.getElementById('m'),ctx=cv.getContext('2d');
var S={rooms:[],agents:[],status:{}},pos={},sel=null;
function px(v){return v*4}
function esc(s){return String(s||'').replace(/&/g,'&amp;')
 .replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function draw(){
 ctx.fillStyle='%%CANVAS%%';ctx.fillRect(0,0,400,288);
 var i,r,a,k,p,X,Y,t,ex;
 for(i=0;i<(S.rooms||[]).length;i++){r=S.rooms[i];
  ctx.fillStyle=(r.id===sel)?'%%RAISED%%':'%%RAISED%%';
  ctx.fillRect(px(r.x),px(r.y),px(r.w),px(r.h));
  ctx.strokeStyle=(r.id===sel)?'%%ACCENT%%':'%%LINE_STRONG%%';ctx.lineWidth=(r.id===sel)?2:1;
  ctx.strokeRect(px(r.x),px(r.y),px(r.w),px(r.h));
   ctx.font='600 13px sans-serif';
   var tw=ctx.measureText(r.label).width;
   ctx.fillStyle='rgba(0,0,0,0.65)';
   ctx.fillRect(px(r.x)+2,px(r.y)+2,tw+10,20);
   ctx.fillStyle='%%INK%%';ctx.fillText(r.label,px(r.x)+7,px(r.y)+16);}
 for(i=0;i<(S.agents||[]).length;i++){a=S.agents[i];
  k=a.name;p=pos[k]||{x:a.x,y:a.y,face:1};
  if(Math.abs(a.x-p.x)>0.4)p.face=a.x>p.x?1:-1;
  p.x+=(a.x-p.x)*0.2;p.y+=(a.y-p.y)*0.2;pos[k]=p;
  X=px(p.x);Y=px(p.y);
  if(a.active){ctx.save();ctx.shadowColor='%%OK%%';ctx.shadowBlur=8;
   ctx.strokeStyle='%%OK%%';ctx.lineWidth=2;
   ctx.strokeRect(X-4,Y-6,24,30);ctx.restore();}
  ctx.fillStyle='%%ON_ACCENT%%';ctx.fillRect(X-1,Y-1,18,22);
  ctx.fillStyle=a.color;ctx.fillRect(X,Y+6,16,8);
  ctx.fillRect(X+3,Y,10,6);ctx.fillStyle='%%ON_ACCENT%%';
  ex=p.face<0?X+4:X+10;ctx.fillRect(ex,Y+2,3,3);
  t=Math.floor(Date.now()/300)%2;ctx.fillStyle=a.color;
  if(t===0){ctx.fillRect(X+3,Y+14,4,4);ctx.fillRect(X+9,Y+14,4,4);}
  else{ctx.fillRect(X+3,Y+15,4,3);ctx.fillRect(X+9,Y+15,4,3);}
   ctx.font='600 13px sans-serif';ctx.lineWidth=3;
   ctx.strokeStyle='%%ON_ACCENT%%';ctx.strokeText(a.name,X-2,Y+32);
   ctx.fillStyle=a.active?'%%OK%%':'%%INK%%';
   ctx.fillText(a.name,X-2,Y+32);}}
function age(t){if(t==null||t==undefined)return'—';if(t<1)return'now';if(t<60)return Math.round(t)+'m';return (t/60).toFixed(1)+'h';}
function dot(a){return a.active?'<svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="%%OK%%"/></svg>':'<span style="color:%%MUTED%%">○</span>';}
function avatar(a){return '<span style="display:inline-block;width:26px;height:26px;border-radius:13px;background:'+a.color+';color:%%ON_ACCENT%%;font-weight:700;font-size:14px;line-height:26px;text-align:center;margin-right:8px">'+esc(a.name?a.name[0].toUpperCase():'?')+'</span>';}
var showIdle=false;
function roster(){
 var box=document.getElementById('roster');
 if(!sel){box.innerHTML='<small>Tap a room to see who is inside.</small>';return;}
 var room=null,i;for(i=0;i<S.rooms.length;i++)if(S.rooms[i].id===sel)room=S.rooms[i];
 var h='<div><b>'+esc(room?room.label:sel)+'</b> '
  +'<button class=ghost style="width:auto;min-height:0;padding:4px 10px;font-size:14px" onclick="showIdle=!showIdle;roster();">'
  +(showIdle?'Hide idle':'Show idle')+'</button></div>',n=0;
 for(i=0;i<S.agents.length;i++){var a=S.agents[i];if(a.room!==sel)continue;
  if(!a.active&&!showIdle)continue;n++;
  h+='<div style="display:flex;align-items:center;margin:8px 0">'+avatar(a)
   +'<div><b>'+esc(a.name)+'</b> '+dot(a)+' <small>'+age(a.age_min)+' ago</small><br>'
   +'<small>'+(a.task?esc(a.task):'standing by')+'</small><br>'
   +'<button class=ghost data-wake="'+esc(a.name)+'" style="width:auto;min-height:0;padding:4px 10px;font-size:14px">Wake</button> '
   +'<a href="/talk" style="font-size:14px">Log</a></div></div>';}
 if(!n)h+='<small>nobody here right now.</small>';
 box.innerHTML=h;
 var ws=box.querySelectorAll('[data-wake]');
 for(var k=0;k<ws.length;k++)(function(b){b.onclick=function(){
  fetch('/wake-one',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'agent='+encodeURIComponent(b.getAttribute('data-wake'))});};})(ws[k]);
 try{if(sel)location.hash='room='+sel;}catch(e){}}
function wireChips(occ){
 var box=document.getElementById('rooms'),h='',i;
 box.style.cssText='position:sticky;bottom:0;background:rgba(11,11,14,.94);padding:8px 0;z-index:4';
 for(i=0;i<(S.rooms||[]).length;i++){var r=S.rooms[i],n=occ[r.id]||0;
  h+='<button data-r="'+r.id+'"'+(r.id===sel?' class=sel style="background:%%ACCENT%%;border-color:%%ACCENT%%;color:%%ON_ACCENT%%"':'')+'>'+esc(r.label)+(n?' ('+n+')':'')+'</button>';}
 box.innerHTML=h;
 var bs=box.getElementsByTagName('button'),i2;
 for(i2=0;i2<bs.length;i2++)(function(b){
  b.onclick=function(){sel=(sel===b.getAttribute('data-r'))?null:b.getAttribute('data-r');poll();};
 })(bs[i2]);
 try{var m=(location.hash||'').match(/room=([^&]+)/);if(m&&!sel){sel=decodeURIComponent(m[1]);} }catch(e){}}
async function poll(){
 try{var r=await fetch('/api/map');S=await r.json();}catch(e){}
  var st=S.status||{};
  var cls=st.working?'warn':(st.ok===false?'bad':'ok');
  var now=new Date(),hh=('0'+now.getHours()).slice(-2),mm=('0'+now.getMinutes()).slice(-2),ss=('0'+now.getSeconds()).slice(-2);
  var topdot=st.working?'<svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="%%MUTED%%"/></svg> ':(st.ok===false?'<svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="%%BAD%%"/></svg> ':'<svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="%%OK%%"/></svg> ');
  var verb=st.working?'working':(st.ok===false?'held':'ready');
  document.getElementById('status').innerHTML=
   '<div>'+topdot+'<b>'+verb+'</b> <small>as of '+hh+':'+mm+':'+ss+'</small></div>'
   +'<div>'+ic(IC_JOB)+(esc(st.directive)||'<small>no jobs yet</small>')+'</div>'
   +(st.phase?'<div>'+esc(st.phase)+'</div>':'')
   +(st.result?'<div class="'+cls+'">'+(st.working?'<svg width="14" height="14" viewBox="0 0 16 16" style="vertical-align:-2px"><circle cx="8" cy="8" r="6.5" stroke="%%MUTED%%" stroke-width="2" fill="none"/><path d="M8 4.5V8l2.5 2" stroke="%%MUTED%%" stroke-width="2" fill="none" stroke-linecap="round"/></svg> ':(st.ok===false?'<svg width="15" height="15" viewBox="0 0 16 16" style="vertical-align:-2px"><path d="M3 3l10 10M13 3L3 13" stroke="%%BAD%%" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg> ':'<svg width="15" height="15" viewBox="0 0 16 16" style="vertical-align:-2px"><path d="M2.5 8.5l3.5 3.5 7-8" stroke="%%OK%%" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg> '))+esc(st.result)+'</div>':'');
  var lg=document.getElementById('legend');
  function dot_for(color){return '<svg width="14" height="14" viewBox="0 0 16 16" style="vertical-align:-2px"><rect x="2.5" y="2.5" width="11" height="11" rx="2" fill="'+color+'"/></svg>';}
  function dot_green(){return '<svg width="11" height="11" viewBox="0 0 12 12" style="vertical-align:0"><circle cx="6" cy="6" r="5" fill="%%OK%%"/></svg>';}
  lg.innerHTML=(S.agents||[]).map(function(a){
   return '<span>'+dot_for(a.color)+' '+esc(a.name)+(a.active?' '+dot_green():'')+'</span>';}).join(' ');
 var occ={},i;for(i=0;i<(S.agents||[]).length;i++){var a=S.agents[i];occ[a.room]=(occ[a.room]||0)+1;}
 wireChips(occ);roster();}
setInterval(poll,4000);poll();setInterval(draw,120);draw();
</script></body></html>"""


_WORKDAY_PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Working Day — Schedule</title>
<style>%%CSS%%</style></head><body>
<h2><svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><circle cx='8' cy='8' r='3.5' fill='currentColor'/></svg> Working Day</h2>
<div><small>%%SCHEDULE%%</small></div>
<h3>Live</h3>
<div id=live>%%LIVE%%</div>
<script>
// L-1 fetch, not refresh: phases update in place every 10s.
async function live(){
 try{
  var r=await fetch(location.pathname);
  var t=await r.text();
  var d=new DOMParser().parseFromString(t,'text/html');
  var fresh=d.getElementById('live'), cur=document.getElementById('live');
  if(!fresh||!cur)return;
  if(cur.contains(document.activeElement))return;
  if(fresh.innerHTML!==cur.innerHTML)cur.innerHTML=fresh.innerHTML;
 }catch(e){}
}
setInterval(live,10000);</script>
<form method=post action=/workday><button><svg width='14' height='14' viewBox='0 0 16 16' style='vertical-align:-2px'><circle cx='8' cy='8' r='3.5' fill='currentColor'/></svg> Start the day's work</button></form>
</body></html>"""


def _workday_html() -> str:
    """Schedule + live phases, baby-steps. Never raises."""
    try:
        from company import WORKDAY_PLAN
        _sched = "<ul>" + "".join(
            f"<li><b>{n}</b> — {d}</li>" for n, d in WORKDAY_PLAN) + "</ul>"
    except Exception:  # noqa: BLE001
        _sched = "<small>Plan not ready.</small>"
    try:
        import json as _jj
        _wf = BASE / "output" / ".workday.json"
        _live = "No working day running yet today."
        if _wf.exists():
            _st = _jj.loads(_wf.read_text(encoding="utf-8")) or {}
            _rows = []
            try:
                from company import WORKDAY_PLAN as _WP
                _order = [n for n, _ in _WP]
            except Exception:  # noqa: BLE001
                _order = list(_st.keys())
            for _n in _order:
                _v = _st.get(_n)
                if not isinstance(_v, dict):
                    continue
                _cls = {"done": "done", "working": "run",
                        "failed": "fail", "skipped": "warn"}.get(
                            _v.get("state", ""), "")
                _rows.append(
                    f"<li class={_cls}><svg width='11' height='11' viewBox='0 0 12 12' style='vertical-align:0'><circle cx='6' cy='6' r='5' fill='currentColor'/></svg> {_esc(_n)}: {_esc(_v.get('state', '?'))}"
                    f"{(' — ' + _esc(str(_v.get('detail', ''))[:100])) if _v.get('detail') else ''}"
                    f" <small>{_esc(_v.get('t', ''))}</small></li>")
            if _rows:
                _live = "<ul>" + "".join(_rows) + "</ul>"
    except Exception:  # noqa: BLE001
        _live = "Live view not ready."
    return _WORKDAY_PAGE.replace("%%SCHEDULE%%", _sched).replace(
        "%%LIVE%%", _live)


def _directive_line() -> str:
    try:
        from director import show as _show
        import io as _io
        import contextlib as _cl
        _b = _io.StringIO()
        try:
            with _cl.redirect_stdout(_b):
                _d = _show()
        except Exception:  # noqa: BLE001
            _d = {}
        if _d:
            return (f"<b>[{_d.get('niche')}] {_d.get('topic')}</b><br>"
                    f"<small>voice {_d.get('voice')} · {_d.get('date')} · "
                    f"{_d.get('demand_why', '')[:100]}</small>")
    except Exception:  # noqa: BLE001
        pass
    return "<small>No job yet — the team will pick one.</small>"


def _pid_alive(pid: int) -> bool:
    """Is this pid a live python? tasklist-based (wmic is gone on Win11,
    os.kill(pid, 0) lies with WinError 87 here). Never raises."""
    try:
        import subprocess as _sp
        import time as _tt
        _r = _sp.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV",
                      "/NH"], capture_output=True, text=True, timeout=15)
        for _ln in (_r.stdout or "").splitlines():
            if str(pid) in _ln and "python" in _ln.lower():
                return True
        return False
    except Exception:  # noqa: BLE001
        # Check itself broken: trust only a fresh lock (5 min), so a
        # dead app can't brick the button forever.
        try:
            _age = _tt.time() - (BASE / "output" / ".app.pid").stat().st_mtime
            return _age < 300
        except Exception:  # noqa: BLE001
            return True


def _desktop_status() -> tuple:
    """Is the desktop app open on this PC? Reads its pid lock and checks
    liveness (stale locks from crashes clean themselves). Returns
    (pid, '') or (0, ''). Never raises."""
    try:
        _pf = BASE / "output" / ".app.pid"
        if not _pf.exists():
            return 0, ""
        try:
            _pid = int(_pf.read_text(encoding="utf-8").strip().split()[0])
        except Exception:  # noqa: BLE001
            return 0, ""
        if _pid_alive(_pid):
            return _pid, ""
        try:
            _pf.unlink()
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return 0, ""


def _launch_desktop() -> tuple:
    """Open the desktop app on this PC. Guarded: already-open is a
    no-op, never a second window. Returns (ok, detail). Never raises."""
    try:
        _pid, _ = _desktop_status()
        if _pid:
            return True, "big-screen app already open"
        import subprocess as _sp2
        import sys as _sys2
        _null = getattr(_sp2, "DEVNULL", None)
        try:
            # DETACHED + NO_WINDOW first: no console flash, ever. (DETACHED
            # alone was tried first historically and could still surface a
            # window on some configs — combined flags are the proven shape;
            # the bare-DETACHED attempt below stays as last-resort fallback.)
            _sp2.Popen([_sys2.executable, str(BASE / "app.py")],
                       cwd=str(BASE), stdin=_null, stdout=_null,
                       stderr=_null, close_fds=False,
                       creationflags=getattr(_sp2, "DETACHED_PROCESS", 0)
                       | getattr(_sp2, "CREATE_NO_WINDOW", 0))
        except Exception:  # noqa: BLE001
            _sp2.Popen([_sys2.executable, str(BASE / "app.py")],
                       cwd=str(BASE), stdin=_null, stdout=_null,
                       stderr=_null, close_fds=False,
                       creationflags=getattr(_sp2, "DETACHED_PROCESS", 0))
        return True, "desktop opening on this PC"
    except Exception as e:  # noqa: BLE001
        return False, f"desktop launch failed honestly: {e}"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _portal_open(self) -> bool:
        """Open mode: password off. Enabled by env JOJO_WEB_OPEN=1 or the
        output/.portal_open flag file (create = open, delete = locked).
        Read per request — no restart needed either way. Delegates to the
        one implementation, portal_open_mode(). Never raises."""
        return portal_open_mode()

    def _guard(self) -> bool:
        """Gate: open mode, else Basic JOJO+secret, else SITE_SESSION
        cookie (24h idle / 7d absolute / revoke list). Constant-time
        compare, no secrets in logs, 401 with realm otherwise. Drop
        HMAC stays machine (untouched by web sessions). Never raises."""
        try:
            if self._portal_open():
                return True
            import base64 as _b64
            import hmac as _hm
            _want_user = (_os.getenv("JOJO_WEB_USER", "") or "JOJO")
            _want_pass = _portal_pass()
            if not _want_pass:
                # No password configured AND the mint failed: deny. The old
                # behaviour here was to fall through to a password printed in
                # the source, which every mirror of this app carries.
                return False
            _got = (self.headers.get("Authorization") or "")
            _ok = False
            if _got.startswith("Basic "):
                try:
                    _raw = _b64.b64decode(_got[6:]).decode("utf-8",
                                                           errors="replace")
                    _u, _, _p = _raw.partition(":")
                    _ok = _hm.compare_digest(_u, _want_user) and \
                        _hm.compare_digest(_p, _want_pass)
                except Exception:  # noqa: BLE001
                    _ok = False
            if not _ok:
                try:
                    _ok, _ = _session_check(
                        self.headers.get("Cookie", ""))
                except Exception:  # noqa: BLE001
                    _ok = False
            if not _ok:
                try:
                    self.send_response(401)
                    self.send_header("WWW-Authenticate",
                                     'Basic realm="JOJO Studio"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except Exception:  # noqa: BLE001
                    pass
                return False
            return True
        except Exception:  # noqa: BLE001
            return False

    def _cockpit_back(self, note: str = "") -> bool:
        """Send a cockpit tap's answer back to the cockpit.

        True means the response is already written. The referer is the only
        honest signal for which screen he was standing on, because the same
        handlers serve the phone, the old page and the desktop app.

        Measured 2026-12-16: every action posted from /jarvis answered with
        the legacy single-screen page. One tap, two designs -- the exact
        "not a real product" tell on the screen he uses most.
        """
        try:
            if "/jarvis" not in str(self.headers.get("Referer", "") or ""):
                return False
        except Exception:  # noqa: BLE001
            return False
        try:
            import urllib.parse as _upC
            _loc = "/jarvis"
            _txt = str(note or "").strip()
            if _txt:
                _loc += "?note=" + _upC.quote(_txt[:300])
            self.send_response(302)
            self.send_header("Location", _loc)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception:  # noqa: BLE001
            pass
        return True

    def _page(self, status="Ready."):
        if self._cockpit_back(status):
            return
        try:
            _raw1 = "raw=1" in str(getattr(self, "path", ""))
        except Exception:  # noqa: BLE001
            _raw1 = False
        try:
            _log = ""
            _lf = BASE / "output" / ".app_launcher.log"
            if _lf.exists():
                _log = _lf.read_text(encoding="utf-8",
                                     errors="replace")[-1500:]
        except Exception:  # noqa: BLE001
            _log = ""
        _html = _PAGE.replace("%%DIRECTIVE%%", _directive_line())
        _html = _html.replace("%%RESULT%%", _last_result_html(_raw1))
        _html = _html.replace("%%STATUS%%", _esc(status))
        _html = _html.replace("%%LOG%%", _esc(_log))
        try:
            _port = self.server.server_port
        except Exception:  # noqa: BLE001
            _port = 8787
        _lan = lan_url(_port)
        _html = _html.replace(
            "%%PHONE%%",
            f"Phone (same WiFi): {_lan or 'connect WiFi + reload'}"
            f" — sign in as JOJO. On the phone use the numbers, "
            f"never the word localhost.")
        _raw = _fill(_html).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(_raw)))
        self.end_headers()
        try:
            self.wfile.write(_raw)
        except Exception:  # noqa: BLE001
            pass

    def _note(self, text: str):
        try:
            _lf = BASE / "output" / ".app_launcher.log"
            with open(_lf, "a", encoding="utf-8") as _f:
                _f.write(f"{_dt.datetime.now():%H:%M} {text}\n")
        except Exception:  # noqa: BLE001
            pass

    def _work(self, kind: str, extra: str = "", form=None):
        def _report(action: str, ok: bool, detail: str = "") -> None:
            """Phone-action result: phone page block + phone log line +
            result file the desktop app picks up + a Windows toast on
            this PC. ok is None until done (pending file at start);
            completion carries started + age_s. Never raises."""
            try:
                self._note(f"{action} {'done' if ok else 'FAILED'} — "
                           f"{str(detail)[:120]}")
            except Exception:  # noqa: BLE001
                pass
            try:
                _pf = BASE / "output" / ".phone_result.json"
                from safe_state import write_json as _wjP
                _prev = {}
                try:
                    import json as _jsPr
                    _prev = _jsPr.loads(_pf.read_text(
                        encoding="utf-8")) or {}
                except Exception:  # noqa: BLE001
                    _prev = {}
                _st = str(_prev.get("started", "") or "")
                _age = None
                try:
                    if _st:
                        _age = round((
                            _dt.datetime.now() - _dt.datetime.fromisoformat(
                                _st)).total_seconds(), 1)
                except Exception:  # noqa: BLE001
                    _age = None
                _wjP(str(_pf),
                     {"action": action, "ok": bool(ok),
                      "detail": str(detail)[:200],
                      "started": _st,
                      "age_s": _age,
                      "time": _dt.datetime.now().isoformat(
                          timespec="seconds")})
            except Exception:  # noqa: BLE001
                pass
            try:
                import sys as _sys
                _sys.path.insert(0, str(BASE))
                from app import notify as _notify
                _notify(f"JOJO: phone started {action}",
                        ("done — " if ok else "FAILED — ") +
                        str(detail)[:120])
            except Exception:  # noqa: BLE001
                pass

        def _do():
            import threading as _th3

            def _stop_latency(action: str) -> None:
                """STOP latency log: request → halt-ack seconds, appended
                to stop_latency.jsonl. Target ≤5s to checkpoint; the number
                is the proof, not the promise."""
                try:
                    import json as _jsSl
                    _sr = _jsSl.loads((BASE / "output" /
                                       ".stop_request.json").read_text(
                                           encoding="utf-8")) or {}
                    _t0 = _dt.datetime.fromisoformat(str(_sr.get("time")))
                    _lat = round((_dt.datetime.now() - _t0).total_seconds(),
                                 1)
                    with open(BASE / "output" / ".forge" /
                              "stop_latency.jsonl", "a",
                              encoding="utf-8") as _f:
                        _f.write(_jsSl.dumps(
                            {"action": action, "latency_s": _lat,
                             "within_5s": bool(_lat <= 5),
                             "time": _dt.datetime.now().isoformat(
                                 timespec="seconds")}) + "\n")
                except Exception:  # noqa: BLE001
                    pass
            try:
                _stop = _th3.Event()
            except Exception:  # noqa: BLE001
                _stop = None
            if kind in _RENDER_KINDS:
                # Shared stop event: the panel STOP button halts the same
                # job at the next safe checkpoint. Registered for its life.
                try:
                    _stop = _stop_event_for("job") or _stop
                    if _stop is not None:
                        _stop.clear()
                except Exception:  # noqa: BLE001
                    pass
            _hb = None
            if kind in _RENDER_KINDS and _stop is not None:
                try:
                    _hb = _th3.Thread(target=_heartbeat,
                                      args=(self._note, _stop),
                                      daemon=True)
                    _hb.start()
                except Exception:  # noqa: BLE001
                    pass
            try:
                self._note(f"{kind} started")
                # ok:null until done: pending file so pollers never read a
                # stale ok:true as fresh.
                try:
                    from safe_state import write_json as _wjPend
                    _wjPend(str(BASE / "output" / ".phone_result.json"),
                            {"action": kind, "ok": None,
                             "detail": "running…",
                             "started": _dt.datetime.now().isoformat(
                                 timespec="seconds"),
                             "age_s": None,
                             "time": _dt.datetime.now().isoformat(
                                 timespec="seconds")})
                except Exception:  # noqa: BLE001
                    pass
                if kind == "run":
                    # Desktop parity: a typed topic renders as written
                    # (same twin law as desktop generate). Empty topic =
                    # current directive flow with Scout auto-pick.
                    _ftopic = str(((form or {}).get("topic")) or "").strip()
                    _fniche = str(((form or {}).get("niche")) or "").strip()
                    _ffast = str(((form or {}).get("fast")) or "").strip() \
                        in ("1", "true", "yes", "on")
                    if _ftopic:
                        from main import is_shipped_to_youtube as _ytf
                        try:
                            _aired = _ytf(_ftopic)
                        except Exception:  # noqa: BLE001
                            _aired = ""
                        if _aired:
                            self._note(f"typed topic already on YouTube "
                                       f"as '{_aired}'")
                            _report("run", False,
                                    f"already posted — '{_aired}' — "
                                    f"pick a fresh angle")
                            return
                        if not _fniche:
                            try:
                                from director import show as _showN
                                _fniche = str((_showN() or {}).get(
                                    "niche", "") or "").strip()
                            except Exception:  # noqa: BLE001
                                pass
                        _d = {"topic": _ftopic,
                              "niche": _fniche or "Finance", "voice": None}
                        self._note(f"typed order: [{_d['niche']}] "
                                   f"{_ftopic[:80]}")
                        _mark_working(
                            "run", f"[{_d['niche']}] {_ftopic[:80]}")
                        _tee = _server_tee()
                        try:
                            _ew2 = globals().get("_ensure_warm_models")
                            if _ew2:
                                _ew2()
                        except Exception:  # noqa: BLE001
                            pass
                        try:
                            from studio_agents import run_with_crew as _rwU
                            _r = _rwU(
                                _ftopic, _d["niche"], None, _ffast, True)
                        finally:
                            _server_untee(_tee)
                        self._note(f"run {_r.get('verdict')} -> "
                                   f"{_r.get('output')}")
                        if _r.get("output"):
                            _report("run", True,
                                    f"{_r.get('verdict')} -> {_r.get('output')}")
                        else:
                            _real0 = _last_pipeline_error()
                            _report("run", False,
                                    _real0 or
                                    f"{_r.get('verdict')} with no output — "
                                    f"something broke — check What's happening.")
                        return
                    from director import show as _show
                    _d = _show() or {}
                    # Autonomy: employees choose. No directive, or the
                    # directive already aired on YouTube -> Scout picks a
                    # fresh one. Local-only finals are drafts, never blocks.
                    _need_fresh = not _d.get("topic")
                    if not _need_fresh:
                        try:
                            from main import is_shipped_to_youtube as _ytw
                            from tts_engine import VOICE_LANG as _VL
                            _dup = _ytw(str(_d["topic"]))
                            _vlang = _VL.get(_d.get("voice") or "", "en") \
                                if _d.get("voice") else "en"
                            if _dup and _vlang == "en":
                                _need_fresh = True
                                self._note(f"old directive aired on YouTube "
                                           f"as '{_dup}' — Scout "
                                           f"re-choosing")
                        except Exception:  # noqa: BLE001
                            pass
                    if _need_fresh:
                        # The Scouter decides: Scout studies the channel and
                        # picks ONE fresh demand (niche-fit + twin guards).
                        # Director.issue is the fallback, never the boss.
                        _picked = False
                        try:
                            from studio_agents import build_crew as _bc
                            _c3, _ = _bc(run_exams=False)
                            _fm3 = (_c3 or {}).get("foreman")
                            _sc = (_c3 or {}).get("scout")
                            if _fm3 is not None and _sc is not None:
                                _sctx = {"mission": "choose",
                                         "niche": (_d or {}).get(
                                             "niche", "Finance")}
                                _sr = _fm3.wake_one(_c3, "scout", _sctx,
                                                    "choose today's video")
                                if bool((_sr or {}).get("ok")) \
                                        and _sctx.get("topic"):
                                    _d = {"niche": _sctx.get(
                                              "niche", "Finance"),
                                          "topic": _sctx.get("topic"),
                                          "voice": _sctx.get(
                                              "voice") or (_d or {}).get(
                                                  "voice")}
                                    _picked = True
                                    self._note(
                                        f"Scout chose: [{_d.get('niche')}] "
                                        f"{_d.get('topic')}")
                        except Exception as _e:  # noqa: BLE001
                            self._note(f"scout choose failed ({_e})")
                        if not _picked:
                            try:
                                from director import issue as _issue
                                _d = _issue() or _d
                                self._note(
                                    f"Director chose: [{_d.get('niche')}] "
                                    f"{_d.get('topic')}")
                            except Exception as _e:  # noqa: BLE001
                                self._note(f"auto-issue failed ({_e})")
                    if not (_d or {}).get("topic"):
                        self._note("run aborted: no directive issued")
                        _report("run", False, "no directive issued")
                        return
                    _mark_working(
                        "run",
                        f"[{(_d or {}).get('niche', '')}] "
                        f"{(_d or {}).get('topic', '')}")
                    _tee = _server_tee()
                    try:
                        from studio_agents import run_with_crew
                        _r = run_with_crew(
                            _d["topic"], _d.get("niche", "Finance"),
                            _d.get("voice"), True, True,
                            stop_event=_stop)
                    except RuntimeError as _se:
                        if "STOPPED_BY_USER" in str(_se):
                            self._note("run stopped by user")
                            _stop_latency("run")
                            _report("run", False, "stopped by user")
                            return
                        raise
                    finally:
                        _server_untee(_tee)
                    self._note(f"run {_r.get('verdict')} -> "
                               f"{_r.get('output')}")
                    if _r.get("output"):
                        _report("run", True,
                                f"{_r.get('verdict')} -> {_r.get('output')}")
                    else:
                        _real = _last_pipeline_error()
                        _report("run", False,
                                _real or
                                f"{_r.get('verdict')} with no output — "
                                f"pipeline error. See server log "
                                f"(.server_<date>.log).")
                elif kind == "wake":
                    from studio_agents import build_crew
                    _c, _ = build_crew()
                    _r = _c["foreman"].wake_crew(_c, {}, "one-tap check")
                    _reps = (_r.get("reports") or {})
                    _okn = sum(1 for v in _reps.values()
                               if (v or {}).get("ok"))
                    _idle = ", ".join(
                        n for n, v in _reps.items()
                        if not (v or {}).get("ok")) or "none"
                    _detail = (f"crew awake: {_okn}/{len(_reps)} ok" +
                               (f" — {_idle} idle (no work given, "
                                f"drill filed nothing)" if _okn < len(_reps)
                                else ""))
                    self._note(f"wake executed ({_okn}/{len(_reps)} ok)")
                    _report("wake", True, _detail)
                elif kind == "table":
                    from company import run_table
                    from director import show as _show2
                    _d = _show2() or {}
                    _r = run_table(_d.get("topic", ""),
                                   "one-tap table")
                    self._note(f"table: {_r.get('ruling', '')[:100]}")
                    _report("table", True, _r.get("ruling", "")[:150])
                elif kind == "exam":
                    # Exams cache 24h: crew certification doesn't change
                    # between taps; re-running burns minutes for same news.
                    from studio_agents import build_crew, examine
                    _ecp = BASE / "output" / ".exam_cache.json"
                    _ec = {}
                    try:
                        import json as _jsEc
                        _ec = _jsEc.loads(_ecp.read_text(
                            encoding="utf-8")) or {}
                        _ageEc = (_dt.datetime.now() - _dt.datetime.
                                  fromisoformat(str(_ec.get("time", "")))
                                  ).total_seconds()
                        if _ageEc > 86400:
                            _ec = {}
                    except Exception:  # noqa: BLE001
                        _ec = {}
                    if _ec.get("summary"):
                        self._note(f"exam day (cached): "
                                   f"{_ec['summary']}")
                        _report("exam", True,
                                f"{_ec['summary']} (cached)")
                    else:
                        _c, _ = build_crew()
                        _r = examine(_c)
                        _ok = sum(1 for v in _r.values() if v.get("pass"))
                        _summ = f"{_ok}/{len(_r)} certified"
                        try:
                            from safe_state import write_json as _wjEc
                            _wjEc(str(_ecp), {
                                "summary": _summ,
                                "time": _dt.datetime.now().isoformat(
                                    timespec="seconds")})
                        except Exception:  # noqa: BLE001
                            pass
                        self._note(f"exam day: {_summ}")
                        _report("exam", True, _summ)
                elif kind == "kpi":
                    from company import score_day, clubhouse
                    score_day()
                    _c2 = clubhouse()
                    self._note("kpi+clubhouse refreshed: " + ", ".join(
                        n for n, _ in _c2.get("top3", [])))
                    _report("kpi", True, "clubhouse refreshed")
                elif kind == "study-pack":
                    from company import study_pack
                    study_pack()
                    self._note("study pack fed")
                    _report("study-pack", True, "study pack fed")
                elif kind == "desktop":
                    _ok, _detail = _launch_desktop()
                    self._note(f"desktop: {_detail[:100]}")
                    _report("desktop", _ok, _detail[:150])
                elif kind == "workday":
                    from company import start_workday
                    _mark_working("workday", "full shift — 4 videos")
                    _tee2 = _server_tee()
                    try:
                        _r = start_workday(stop_event=_stop)
                    except RuntimeError as _se2:
                        if "STOPPED_BY_USER" in str(_se2):
                            self._note("workday stopped by user")
                            _stop_latency("workday")
                            _report("workday", False, "stopped by user")
                            return
                        raise
                    finally:
                        _server_untee(_tee2)
                    _vids = _r.get("videos", []) or []
                    _ships = [v for v in _vids if v.get("output")]
                    _names = ", ".join(
                        str((v.get("output") or "").split("\\")[-1])[:40]
                        for v in _ships)[:120]
                    self._note("workday: " + "; ".join(
                        f"{k}={v}" for k, v in
                        _r.get("phases", {}).items())[:200])
                    _report("workday", bool(_ships),
                            f"{len(_ships)}/{len(_vids)} videos shipped" +
                            (f" -> {_names}" if _names
                             else " — nothing shipped"))
                elif kind == "wake-one":
                    from studio_agents import build_crew
                    _c, _ = build_crew()
                    _r = _c["foreman"].wake_one(_c, extra, {}, "web wake")
                    self._note(f"wake {extra}: "
                               f"{'ok' if _r.get('ok') else 'FAILED'}")
                    _report(f"wake {extra}", bool(_r.get("ok")), "")
                elif kind == "heal":
                    # One park, one bounded re-render, queue only. The
                    # render happens here (minutes), which is why this is a
                    # background job and not an inline phone click.
                    import sys as _sysH
                    _sysH.path.insert(0, str(BASE))
                    from main import supervise_to_queue as _supH
                    _r = str(_supH(limit=1, only_run=str(extra or "")))
                    self._note(f"heal {extra}: {_r[:140]}")
                    _report(f"heal {str(extra)[:28]}", True, _r[:150])
            except Exception as e:  # noqa: BLE001
                try:
                    if "STOPPED_BY_USER" in str(e):
                        self._note(f"{kind} stopped by user")
                        _report(kind, False, "stopped by user")
                    else:
                        self._note(f"{kind} failed honestly: {e}")
                        _report(kind, False, str(e)[:150])
                except Exception:  # noqa: BLE001
                    pass
            finally:
                try:
                    if _stop is not None:
                        _stop.set()
                except Exception:  # noqa: BLE001
                    pass
                if kind in _RENDER_KINDS:
                    _stop_forget("job")
                # run + workday share ONE bucket: a render is a render, and
                # the phone must never run both at once.
                _release("job" if kind in _RENDER_KINDS else kind)
        if kind in _RENDER_KINDS and not _try_claim("job"):
            self._note(f"{kind} already going — watching, not starting two.")
            _report(kind, True, "already going — watching, not starting two.")
            return
        _th.Thread(target=_do, daemon=True).start()

    def _eye(self, status="JARVIS waiting."):
        """GOD'S EYE page. Never raises out (shows error instead)."""
        if self._cockpit_back(status):
            return
        try:
            _html = _EYE_PAGE.replace("%%EYE%%", _godseye())
            _html = _html.replace("%%STATUS%%", _esc(status))
            _raw = _fill(_html).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(_raw)))
            self.end_headers()
            try:
                self.wfile.write(_raw)
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            try:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Eye failed honestly: {e}".encode())
            except Exception:  # noqa: BLE001
                pass

    def _serve_wrapped(self, title: str, body: str):
        """Full page send. Never raises out."""
        try:
            _raw = _fill((_wrap(title, body) + _ver_stamp())).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(_raw)))
            self.end_headers()
            try:
                self.wfile.write(_raw)
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass

    def _serve_login(self, note: str = "") -> None:
        """Public login door: NOVA-skinned form, no gate. POST verifies
        the portal password (constant-time, never logged) and mints a
        SITE_SESSION cookie on success. Never raises."""
        try:
            import html as _hL
            _html = (
                "<!doctype html><html><head><meta charset=utf-8>"
                "<meta name=viewport content=\"width=device-width,"
                "initial-scale=1\">"
                f"<title>JOJO sign in</title><style>{_NOVA_CSS}</style>"
                "</head><body><h2>JOJO <span class=grad-text>Studio"
                "</span></h2>"
                "<div class=glass><h3>Sign in</h3>"
                "<form method=post action=/login>"
                "<input type=password name=password "
                "placeholder=\"Portal password\" autocomplete=\"off\">"
                "<button class=btn>Open the door</button></form>"
                + (f"<div><small>{_hL.escape(note)}</small></div>"
                   if note else "") +
                "<small>Cookie session: 24h idle, 7 days absolute. "
                "Tunnel + LAN only — never the open web.</small></div>"
                "</body></html>")
            _raw = _fill(_html).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(_raw)))
            self.end_headers()
            try:
                self.wfile.write(_raw)
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass

    def _do_logout(self):
        """Clear this browser's session cookie and send it to the login page.

        The console prints the sign-out link as <a href='/logout'>, so the
        browser asks with a GET -- and the only handler lived in do_POST.
        Clicking 'Sign out' rendered the page you were on and kept you
        logged in. Both verbs now take this one path."""
        try:
            self.send_response(302)
            self.send_header("Location", "/login")
            self.send_header(
                "Set-Cookie",
                "SITE_SESSION=; Path=/; Max-Age=0; HttpOnly; "
                "SameSite=Lax")
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception:  # noqa: BLE001
            pass

    def do_GET(self):
        # Site door: /login serves the login form with NO gate (the
        # door must open before credentials exist). Everything else
        # stays gated. Never raises out.
        try:
            import urllib.parse as _upG
            if _upG.urlparse(self.path or "").path in ("/login", "/login/"):
                self._serve_login()
                return
        except Exception:  # noqa: BLE001
            pass
        # Sign out is a link, so it arrives as a GET; it must work before the
        # guard too -- a browser that is already gone should still be told to
        # go to the login page, not challenged for credentials it discarded.
        try:
            if _upG.urlparse(self.path or "").path.rstrip("/") == "/logout":
                self._do_logout()
                return
        except Exception:  # noqa: BLE001
            pass
        if not self._guard():
            return
        try:
            # ONE PORTAL LAW (owner order): old display pages retire into
            # the NOVA sheets. POST actions + /api + login/qr/sale/floor/
            # team/make/grow stay exactly where they are. Redirects only.
            import urllib.parse as _upR
            _rpath = _upR.urlparse(self.path or "").path.rstrip("/") or "/"
            _moved = {
                "/jarvis": "/make",
                "/workday": "/make",
                "/map": "/floor",
                "/eye": "/",
                "/talk": "/team",
                "/crew": "/team",
                "/company": "/grow",
                "/academy": "/grow",
                "/doctor": "/",
                "/memory": "/team",
                "/student": "/grow",
                "/classic": "/",
            }
            _dest = _moved.get(_rpath)
            if _dest:
                try:
                    self.send_response(302)
                    self.send_header("Location", _dest)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except Exception:  # noqa: BLE001
                    pass
                return
        except Exception:  # noqa: BLE001
            pass
        if self.path.startswith("/api/map"):
            _serve_api_map(self)
        elif self.path.startswith("/api/vitals"):
            _serve_api_vitals(self)
        elif self.path.startswith("/cmd"):
            # Retired twin: Command detail merged into the NOVA door.
            # Old bookmarks land home, nothing breaks.
            try:
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
            except Exception:  # noqa: BLE001
                pass
        elif self.path.startswith("/sale"):
            self._serve_wrapped("Buyer — what this copy is",
                                _sale_html())
        elif self.path.startswith("/revoke"):
            # GET revoke shows the guillotine with a confirm. It never
            # fires on GET (that would be CSRF bait). POST swings it.
            self._serve_wrapped(
                "Revoke sessions",
                "<div class=card><h3>Revoke all sessions?</h3>"
                "<div><small>Every browser signs in again, including "
                "this one.</small></div>"
                "<form method=post action=/revoke>"
                "<button>Revoke everything</button></form></div>")
        elif self.path.startswith("/parks"):
            # Triage door: the waiting pile with the three moves that are
            # actually different. Read-only page; the forms do the writes.
            self._serve_wrapped("Parks — triage", _parks_html())
        elif self.path.startswith("/api/panel"):
            _serve_api_panel(self)
        elif self.path.startswith("/api/floor"):
            _serve_api_floor(self)
        elif self.path in ("/manifest.json", "/icon-192.png",
                           "/icon-512.png", "/apple-touch-icon.png"):
            _serve_pwa(self, self.path)
        elif self.path.startswith("/jarvis"):
            _serve_jarvis_page(self)
        elif self.path.startswith("/workday"):
            _serve_workday_page(self)
        elif self.path.startswith("/map"):
            _serve_map_page(self)
        elif self.path.startswith("/cmd"):
            # Retired twin: Command detail merged into the NOVA door.
            # Old bookmarks land home, nothing breaks.
            try:
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
            except Exception:  # noqa: BLE001
                pass
        elif self.path.startswith("/make"):
            try:
                _raw = _fill((_make_html(self.path) + _ver_stamp())).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(_raw)))
                self.end_headers()
                try:
                    self.wfile.write(_raw)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
        elif self.path.startswith("/grow"):
            try:
                _raw = _fill((_grow_html() + _ver_stamp())).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(_raw)))
                self.end_headers()
                try:
                    self.wfile.write(_raw)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
        elif self.path.startswith("/team"):
            try:
                _raw = _fill((_team_html(self.path) + _ver_stamp())).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(_raw)))
                self.end_headers()
                try:
                    self.wfile.write(_raw)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
        elif self.path.startswith("/floor"):
            self._serve_wrapped("Floor — where the crew stands",
                                _floor_html(self.path))
        elif self.path.startswith("/eye"):
            self._eye()
        elif self.path.startswith("/talk"):
            self._serve_wrapped("Crew Talk", _talk_html())
        elif self.path.startswith("/crew"):
            self._serve_wrapped("Helpers", _crew_html())
        elif self.path.startswith("/company"):
            self._serve_wrapped("Company", _company_html())
        elif self.path.startswith("/academy"):
            self._serve_wrapped("Academy", _academy_html())
        elif self.path.startswith("/doctor"):
            self._serve_wrapped("Health — is everything working?",
                                _doctor_html())
        elif self.path.startswith("/memory"):
            self._serve_wrapped("Memory — what the team remembers",
                                _memory_html(_req_chan(self)))
        elif self.path.startswith("/student"):
            self._serve_wrapped("Student — the fallback brain",
                                _student_html(_req_chan(self)))
        elif self.path.startswith("/link"):
            try:
                _port = self.server.server_port
            except Exception:  # noqa: BLE001
                _port = 8787
            self._serve_wrapped("Away Link — the studio on any phone",
                                _away_body(_port))
        elif self.path.startswith("/qr"):
            try:
                _port = self.server.server_port
            except Exception:  # noqa: BLE001
                _port = 8787
            try:
                _raw = _fill(_qr_html(_port)).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(_raw)))
                self.end_headers()
                try:
                    self.wfile.write(_raw)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
        else:
            # ONE-DOOR: / serves COMMAND (the front door). Old One-Tap
            # lives at /classic (kept, not deleted). Unknown paths keep
            # the old fallback so no bookmark breaks.
            try:
                import urllib.parse as _upD
                _pp = _upD.urlparse(self.path or "").path
            except Exception:  # noqa: BLE001
                _pp = self.path
            if _pp == "/classic":
                self._page()
            elif _pp == "/":
                try:
                    _raw = _fill((_nova_html() + _ver_stamp())).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type",
                                     "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(_raw)))
                    self.end_headers()
                    try:
                        self.wfile.write(_raw)
                    except Exception:  # noqa: BLE001
                        pass
                except Exception:  # noqa: BLE001
                    self._page()
            else:
                self._page()

    def do_POST(self):
        # Login POST is public (it verifies the password itself); the
        # door must work while padlocked. Everything else stays gated.
        try:
            import urllib.parse as _upP0
            if _upP0.urlparse(self.path or "").path in ("/login",
                                                        "/login/"):
                try:
                    _n = int(self.headers.get("Content-Length") or 0)
                    _b = self.rfile.read(max(0, _n)).decode(
                        "utf-8", errors="replace")
                except Exception:  # noqa: BLE001
                    _b = ""
                try:
                    import hmac as _hmP
                    _q = _upP0.parse_qs(_b)
                    _pw = (_q.get("password", [""])[0] or "")
                    _want = _portal_pass()
                    if _pw and _want and _hmP.compare_digest(_pw, _want):
                        _tok = _session_mint()
                        if _tok:
                            self.send_response(302)
                            self.send_header("Location", "/")
                            self.send_header(
                                "Set-Cookie",
                                f"SITE_SESSION={_tok}; Path=/; "
                                f"Max-Age={7 * 86400}; HttpOnly; "
                                f"SameSite=Lax")
                            self.send_header("Content-Length", "0")
                            self.end_headers()
                            return
                except Exception:  # noqa: BLE001
                    pass
                self._serve_login("Wrong password — try again.")
                return
        except Exception:  # noqa: BLE001
            pass
        if not self._guard():
            return
        try:
            _n = int(self.headers.get("Content-Length") or 0)
            _body = self.rfile.read(max(0, _n)).decode("utf-8",
                                                       errors="replace")
        except Exception:  # noqa: BLE001
            _body = ""
        if self.path.startswith("/link-on"):
            # THE AWAY LINK, dialled from inside the console process: the
            # link lives and dies with this server, which is the honest
            # arrangement -- a tunnel pointing at a dead port is a fake
            # door. Refused outright while the portal is unlocked.
            try:
                import portal_link as _plLk
                import urllib.parse as _upLk
                try:
                    _portLk = int(self.server.server_port)
                except Exception:  # noqa: BLE001
                    _portLk = 8787
                _hrs = (_upLk.parse_qs(_body).get("hours", [""])[0] or "")
                _st = _plLk.start(
                    port=_portLk, hours=_hrs,
                    portal_open=portal_open_mode(),
                    has_password=bool(_portal_pass()))
                self._note("AWAY LINK requested for "
                           f"{_plLk.hours_requested(_hrs)}h")
                self._serve_wrapped("Away Link — the studio on any phone",
                                    _away_body(_portLk))
            except Exception as e:  # noqa: BLE001
                self._page(f"Link failed honestly: {e}")
            return
        if self.path.startswith("/link-off"):
            try:
                import portal_link as _plOff
                try:
                    _portOff = int(self.server.server_port)
                except Exception:  # noqa: BLE001
                    _portOff = 8787
                _plOff.stop()
                self._note("AWAY LINK closed by owner")
                self._serve_wrapped("Away Link — the studio on any phone",
                                    _away_body(_portOff))
            except Exception as e:  # noqa: BLE001
                self._page(f"Link close failed honestly: {e}")
            return
        if self.path.startswith("/order"):
            # JARVIS takes the order: human words → drop directive →
            # Foreman's poll executes. One click from phone or PC.
            try:
                import urllib.parse as _up
                _q = _up.parse_qs(_body)
                _order = (_q.get("order", [""])[0] or "").strip()
                if not _order:
                    self._eye("Empty — type what to make.")
                    return
                _d = _human_order(_order)
                _f = drop_file()
                _f.write_text("\n".join(f"{k}={v}" for k, v in
                                        _d.items()) + "\n", encoding="utf-8")
                self._note(f"JARVIS heard: {_order[:80]}")
                self._eye(f"Got it — starting: {_order[:80]} — "
                          f"Foreman executes.")
            except Exception as e:  # noqa: BLE001
                self._eye(f"Order failed honestly: {e}")
            return
        if self.path.startswith("/stop"):
            # Control-room STOP: halts run/workday at the next safe
            # checkpoint (never mid-encode). Honest either way.
            try:
                _hit = _stop_all()
                # Latency anchor: jobs compute request→halt on ack.
                try:
                    from safe_state import write_json as _wjStop
                    _wjStop(str(BASE / "output" / ".stop_request.json"),
                            {"time": _dt.datetime.now().isoformat(
                                timespec="seconds"),
                             "hit": list(_hit or [])})
                except Exception:  # noqa: BLE001
                    pass
                if _hit:
                    self._note(f"STOP requested — halting {','.join(_hit)}")
                    _pfS = BASE / "output" / ".phone_result.json"
                    from safe_state import write_json as _wjS
                    _wjS(str(_pfS),
                         {"action": "stop", "ok": True,
                          "detail": f"stopping {','.join(_hit)} — "
                                    f"halts at next safe checkpoint",
                          "time": _dt.datetime.now().isoformat(
                              timespec="seconds")})
                else:
                    self._note("STOP requested — nothing running")
                self._page("Stopping." if _hit else "Nothing to stop.")
            except Exception as e:  # noqa: BLE001
                self._page(f"Stop failed honestly: {e}")
            return
        if self.path.startswith("/retry-parked"):
            # Rail Undo: retry parked uploads via main.retry_parked.
            try:
                import sys as _sysRp
                _sysRp.path.insert(0, str(BASE))
                from main import retry_parked as _rp
                _r = _rp()
                self._page(f"Retry parked: {_r}")
            except Exception as e:  # noqa: BLE001
                self._page(f"Retry failed honestly: {e}")
            return
        if self.path.startswith("/park-ship"):
            # Triage, one row at a time: ship THIS park, not the pile. Still
            # gated by the PASS-verdict guard inside retry_parked, so a
            # video the quality teeth turned down cannot be re-uploaded
            # from a phone just because somebody tapped it.
            try:
                import urllib.parse as _upPk
                _q = _upPk.parse_qs(_body)
                _rid = (_q.get("run", [""])[0] or "").strip()
                import sys as _sysPk
                _sysPk.path.insert(0, str(BASE))
                from main import retry_parked as _rpPk
                _r = _rpPk(only=_rid)
                self._note(f"park-ship {_rid[:24]}: {str(_r)[:120]}")
                self._page(f"Ship that park: {_r}")
            except Exception as e:  # noqa: BLE001
                self._page(f"Ship failed honestly: {e}")
            return
        if self.path.startswith("/park-heal"):
            # One bounded re-render of THIS topic, in the background: the
            # render takes minutes and a phone tap must not hang. Gate-PASS
            # lands on the queue; PUBLIC stays your finger.
            try:
                import urllib.parse as _upHk
                _q = _upHk.parse_qs(_body)
                _rid = (_q.get("run", [""])[0] or "").strip()
                if not _rid:
                    self._page("Heal needs a park to heal — open /parks.")
                    return
                self._work("heal", _rid)
                self._page(f"Healing {_rid[:28]} in the background. A "
                           f"re-render takes minutes; a PASS goes to the "
                           f"queue, never straight to public.")
            except Exception as e:  # noqa: BLE001
                self._page(f"Heal failed honestly: {e}")
            return
        if self.path.startswith("/park-retire"):
            # Retire-with-reason: files the record onto the dead-letter list
            # so it stops looking retryable. It does NOT delete the video —
            # retirement is a filing decision, and media is the janitor's
            # call on its own two-day rule, never a side effect of a click.
            try:
                import urllib.parse as _upRk
                _q = _upRk.parse_qs(_body)
                _rid = (_q.get("run", [""])[0] or "").strip()
                _why = (_q.get("reason", [""])[0] or "").strip()
                if not _why:
                    self._page("Retiring needs a reason — one line, so the "
                               "list still means something.")
                    return
                import sys as _sysRk
                _sysRk.path.insert(0, str(BASE))
                from main import dead_letter as _dlRk
                from main import find_park as _fpRk
                _pp = _fpRk(_rid)
                if not _pp:
                    self._page(f"No park found under {_rid[:32]!r}.")
                    return
                _dst = _dlRk(_pp, _why[:200], by="phone")
                self._note(f"park-retire {_rid[:24]}: {_why[:80]}")
                self._page(f"Retired to the dead-letter list: "
                           f"{_dst or 'FAILED (record still parked)'} — "
                           f"the video file was left exactly where it is.")
            except Exception as e:  # noqa: BLE001
                self._page(f"Retire failed honestly: {e}")
            return
        if self.path.startswith("/sweep-ships"):
            # MAKE ship card: fire due ships, one confirm upstream.
            try:
                import sys as _sysSw
                _sysSw.path.insert(0, str(BASE))
                from main import sweep_ships as _sw
                _r = _sw() or {}
                _fired = len(_r.get("fired", []) or [])
                _wait = len(_r.get("waiting", []) or [])
                self._page(f"Ships fired: {_fired}, waiting: {_wait}.")
            except Exception as e:  # noqa: BLE001
                self._page(f"Sweep failed honestly: {e}")
            return
        if self.path.startswith("/run"):
            # Direct order from the panel: topic (+niche/fast) renders as
            # written, like desktop generate. Empty topic = directive flow.
            try:
                import urllib.parse as _upR
                _qR = _upR.parse_qs(_body)
                _form = {"topic": (_qR.get("topic", [""])[0] or "").strip(),
                         "niche": (_qR.get("niche", [""])[0] or "").strip(),
                         "fast": (_qR.get("fast", [""])[0] or "").strip()}
            except Exception:  # noqa: BLE001
                _form = {}
            self._work("run", "", _form)
            self._page("Run started in background.")
            return
        _kind = {"POST /wake": "wake",
                 "POST /table": "table", "POST /exam": "exam",
                 "POST /kpi": "kpi", "POST /workday": "workday",
                 "POST /desktop": "desktop",
                 "POST /study-pack": "study-pack"}.get(
                     f"POST {self.path}", "")
        if _kind:
            self._work(_kind)
            self._page(f"{_kind} started in background.")
            return
        if self.path.startswith("/wake-one"):
            try:
                import urllib.parse as _up2
                _q = _up2.parse_qs(_body)
                _agent = (_q.get("agent", [""])[0] or "").strip()
            except Exception:  # noqa: BLE001
                _agent = ""
            self._work("wake-one", _agent)
            self._serve_wrapped("Helpers",
                                f"Waking {_agent or '?'}..."
                                f"<script>setTimeout(()=>location.href='/crew',2500)</script>")
            return
        if self.path.startswith("/try"):
            # Try-box: file the topic, show the template side now.
            # Student side lands next eval (brains get stairs).
            try:
                import urllib.parse as _upT
                _q = _upT.parse_qs(_body)
                _tt = (_q.get("topic", [""])[0] or "").strip()[:120]
                _side = ""
                try:
                    import sys as _sysT
                    _sysT.path.insert(0, str(BASE))
                    from eval_gate import file_try_topic as _ftt
                    _r = _ftt(_tt) or {}
                    from content_gen import ContentGenerator as _CGT
                    _tl = [l.get("text", "") for l in
                           _CGT("Finance").generate_script(
                               _tt or "Save money this week", [])][:8]
                    _side = "<br>".join(_t for _t in _tl) or "no draft"
                except Exception as _eT:  # noqa: BLE001
                    _side = f"template side failed ({_eT})"
                self._serve_wrapped(
                    "Try filed",
                    f"<div class=card><h3>Template side (now)</h3>"
                    f"<div>{_side}</div></div>"
                    f"<div class=card><h3>Student side</h3><div>Queued "
                    f"as try-topic #{(_r or {}).get('queue', '?')} — "
                    f"lands next eval.</div></div>")
            except Exception:  # noqa: BLE001
                self._page("Try failed honestly.")
            return
        if self.path.startswith("/promote"):
            # Meddling-guard: lift plus explicit confirm, actor logged.
            try:
                import urllib.parse as _upP
                _q = _upP.parse_qs(_body)
                _actor = (_q.get("actor", ["owner"])[0] or "owner")
                _conf = (_q.get("confirm", [""])[0] or "") == "YES"
                import sys as _sysP
                _sysP.path.insert(0, str(BASE))
                from train_loop import promote_student as _prom
                _r = _prom(_actor, _conf) or {}
                _msg = ("PROMOTED with WHY.md" if _r.get("promoted")
                        else f"not promoted: {_r.get('reason', '?')}")
                if _r.get("promoted") and not _r.get("wired", True):
                    _msg += ("<br>No generator loads this adapter yet, so "
                             "nothing you ship changes. The student is a "
                             "checkpoint, not a writer.")
                self._serve_wrapped("Promote", f"<div class=card><div>"
                                     f"{_msg}</div></div>")
            except Exception:  # noqa: BLE001
                self._page("Promote failed honestly.")
            return
        if self.path.startswith("/pause"):
            try:
                import urllib.parse as _upZ
                _q = _upZ.parse_qs(_body)
                _actor = (_q.get("actor", ["owner"])[0] or "owner")
                import sys as _sysZ
                _sysZ.path.insert(0, str(BASE))
                from train_loop import set_paused as _spZ
                _r = _spZ(_actor, True) or {}
                self._serve_wrapped(
                    "Paused",
                    f"<div class=card><div>Loop paused by "
                    f"{_r.get('actor', '?')} — sleeps, not trains. "
                    f"Resume below.</div></div>")
            except Exception:  # noqa: BLE001
                self._page("Pause failed honestly.")
            return
        if self.path.startswith("/resume"):
            try:
                import sys as _sysR
                _sysR.path.insert(0, str(BASE))
                from train_loop import set_paused as _spR
                _spR("owner", False)
                self._serve_wrapped("Resumed",
                                    "<div class=card><div>Loop resumed — "
                                    "next round trains.</div></div>")
            except Exception:  # noqa: BLE001
                self._page("Resume failed honestly.")
            return
        if self.path.startswith("/logout"):
            self._do_logout()
            return
        if self.path.startswith("/revoke"):
            # One-tap revoke: every live session dies now. Rotation
            # calls the same guillotine. Logged with actor.
            try:
                _n = _sessions_revoke_all("portal-tap")
                self._serve_wrapped(
                    "Revoked",
                    f"<div class=card><div>{_n} session(s) revoked — "
                    f"every browser signs in again.</div></div>")
            except Exception:  # noqa: BLE001
                self._page("Revoke failed honestly.")
            return
        if self.path.startswith("/verify"):
            # Human verification: owner stamps a lesson or lab text as
            # gold. Feeds the verified-wins filter plus counter.
            try:
                import urllib.parse as _upV
                import datetime as _dtV
                _q = _upV.parse_qs(_body)
                _tx = (_q.get("text", [""])[0] or "").strip()[:300]
                _by = (_q.get("by", ["owner"])[0] or "owner")[:40]
                if _tx:
                    from safe_state import append_jsonl as _ajV
                    _ajV(str(BASE / "output" / ".human_verified.jsonl"),
                         {"text": _tx, "by": _by,
                          "at": _dtV.datetime.now().isoformat(
                              timespec="seconds")}, bound=2000)
                    self._serve_wrapped(
                        "Verified",
                        "<div class=card><div>Stamped gold — training "
                        "feed prefers it.</div></div>")
                else:
                    self._page("Nothing to verify.")
            except Exception:  # noqa: BLE001
                self._page("Verify failed honestly.")
            return
        self._page()


def lan_url(port: int = 8787) -> str:
    """Phone URL (LAN IP, never localhost — localhost on a phone means
    the phone itself). Never raises."""
    try:
        import socket as _so
        _lan = _so.gethostbyname(_so.gethostname())
        if _lan.startswith("127."):
            raise RuntimeError("loopback")
        return f"http://{_lan}:{port}"
    except Exception:  # noqa: BLE001
        return ""


def serve(port: int = 8787) -> None:
    """Serve the console on LAN (phone reaches it via WiFi) + localhost.
    Basic-auth gated. Never raises out (Ctrl+C stops)."""
    try:
        from http.server import ThreadingHTTPServer as _THttp
        _srv = _THttp(("0.0.0.0", port), _Handler)
        _lan = lan_url(port)
        print(f"JOJO console: http://localhost:{port}")
        try:
            _open = (BASE / "output" / ".portal_open").exists() or \
                (_os.getenv("JOJO_WEB_OPEN", "") or "").strip() in (
                    "1", "true", "yes", "on")
            print("PORTAL: OPEN (no password)" if _open else
                  "PORTAL: locked (login JOJO)")
        except Exception:  # noqa: BLE001
            pass
        if _lan:
            print(f"PHONE (same WiFi): {_lan}  (login: JOJO / your password)")
        else:
            print("PHONE: LAN IP undetectable — connect WiFi and retry.")
        print("If the phone still can't open it: allow the firewall once — "
              "run: python launcher.py --firewall (admin).")
        print("Ctrl+C stops.")
        try:
            # F-4 forensics path must exist (errors log is evidence, not
            # exhaust -- created empty, protected 14d+, capped in writer).
            _ef = BASE / "output" / ".errors.log"
            if not _ef.exists():
                _ef.write_text("", encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        try:
            # Q-2 Tooth 5 boot resurrection: power cut -> ships late,
            # narrated. Late ships fire here, never silently.
            from main import sweep_ships as _sweep0
            _res0 = _sweep0(auto=True) or {}
            if _res0.get("fired"):
                print(f"BOOT SWEEP: {len(_res0['fired'])} late ship(s) "
                      f"complete.")
            elif _res0.get("waiting"):
                print(f"BOOT SWEEP: {len(_res0['waiting'])} ship(s) "
                      f"waiting for slots.")
        except Exception:  # noqa: BLE001
            pass
        try:
            # Heavy models (CLIP/torch) load ONCE in the background --
            # lazily on first render, never at boot: serve stays lean
            # (boot prewarm ate ~700MB in the web process). Set
            # JOJO_PREWARM=1 to restore boot-time warming.
            # Render workers run in-process, so first render still pays
            # one warm in the background instead of silence.
            import threading as _th0

            def _prewarm():
                try:
                    from visual_matcher import prewarm as _pw
                    _pw()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    from tts_engine import prewarm_voice as _pwv
                    _pwv()
                except Exception:  # noqa: BLE001
                    pass

            def _ensure_warm():
                if getattr(_ensure_warm, "done", False):
                    return
                _ensure_warm.done = True
                _th0.Thread(target=_prewarm, daemon=True).start()
            globals()["_ensure_warm_models"] = _ensure_warm
            if ((_os.getenv("JOJO_PREWARM", "") or "").strip().lower()
                    in ("1", "true", "on", "yes")):
                _ensure_warm()
        except Exception:  # noqa: BLE001
            pass
        try:
            # Idle life: cameras down = company stays human (2-4 lines
            # per 5 min, quota-free, silent during renders).
            from idle_life import start_idle_thread as _idle
            _idle(300)
        except Exception:  # noqa: BLE001
            pass
        try:
            # God's-Eye SEND ORDER lands in directive.txt — serve mode now
            # consumes the drop itself every 30s, so orders never rot
            # waiting for a separate --poll process.
            import threading as _thP
            import time as _tP

            def _drop_poll():
                try:
                    while True:
                        try:
                            _tP.sleep(30)
                        except Exception:  # noqa: BLE001
                            return
                        try:
                            _r = consume_once()
                            if _r.get("action") not in ("none", "empty"):
                                print(f"  drop consumed: "
                                      f"{_r.get('action')}")
                            _rr = consume_remote()
                            if _rr.get("action") not in ("none",):
                                print(f"  remote consumed: "
                                      f"{_rr.get('action')}")
                        except Exception:  # noqa: BLE001
                            pass
                except Exception:  # noqa: BLE001
                    pass

            _thP.Thread(target=_drop_poll, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass
        _srv.serve_forever()
    except KeyboardInterrupt:
        print("One-tap stopped.")
    except Exception as e:  # noqa: BLE001
        print(f"One-tap failed honestly: {e}")


def firewall_allow(port: int = 8787) -> None:
    """Open Windows Firewall for the console port (needs admin).
    Never raises out."""
    try:
        import subprocess as _sp
        _r = _sp.run(["netsh", "advfirewall", "firewall", "add", "rule",
                      "name=JOJO Studio", "dir=in", "action=allow",
                      "protocol=TCP", f"localport={port}"],
                     capture_output=True, text=True, timeout=30,
                     creationflags=getattr(
                         _sp, "CREATE_NO_WINDOW", 0))
        print((_r.stdout or "") + (_r.stderr or ""))
        if _r.returncode != 0:
            print("Needs admin: right-click Terminal → Run as "
                  "administrator, retry. Also: phone + PC on the SAME "
                  "WiFi, and use the LAN address (http://192.168.x.x:8787)"
                  " — never localhost on the phone.")
    except Exception as e:  # noqa: BLE001
        print(f"Firewall failed honestly: {e}")


#: How hard one autopilot shift pushes for ONE public video. Measured
#: 2026-12-15: three shifts in a row died at the evidence door on three
#: different topics, each one simply ended the night, and the channel carried
#: nothing while the scout's own shelf still held two picks the machine never
#: tried. A park at a door before any media exists is the cheap kind — no voice,
#: no clips, no render quota burned, and the failed topic is already written to
#: the crew's lesson memory that director.decide() filters for a week — so the
#: shift spends what is left of its budget on the next topic instead of filing
#: another apology. It never re-renders a video that exists: that case belongs
#: to --retry-parked, and a second render would burn quota to make the same file.
SHIP_ATTEMPTS = 3
SHIP_SHIFT_S = 55 * 60
#: Excerpts a pick must carry before the crew is woken for it. Measured
#: 2026-12-16 against the parked pile, and the measurement killed the bigger
#: number I first wrote here: two topics that parked the script stage carried
#: 11/12 and 12/12 usable excerpts, so "few good sentences" does NOT predict a
#: park and a gate built on it would have blocked shippable work. What does
#: predict one is a lane that answered nothing at all -- the writer's own refusal
#: words are "no source provides", and no draft, critic or redraft turns that
#: into a video. One excerpt is therefore the floor: it is the only claim the
#: data supports. The gather call stays because it warms the research cache the
#: script stage reads from (measured: the second read costs ~2s against ~18s).
#: The floor stays at one because it counts sentences; what the same shift
#: learned is that a count says nothing about SUBJECT -- the parked money topic
#: offered 9 usable excerpts and every one of them was a film biography. The
#: relevance test is _on_topic, next to the gap laws in main.py.
SHIP_EVIDENCE_MIN = 1


def _ship_state() -> dict:
    """What the channel can actually see after one crew run. Never raises."""
    try:
        from main import LAST_SHIP as _LS
        return dict(_LS or {})
    except Exception:  # noqa: BLE001
        return {}


def _researchable(topic: str, niche: str = "") -> tuple:
    """Can the evidence lanes answer this topic at all? (ok, why). Never raises.

    Reads the same cached research the script stage would read, so a topic that
    passes costs the crew nothing extra (main.stage_script reuses the cache) and
    a topic that cannot be sourced costs one search instead of a whole attempt.
    A search that could not run says so out loud and lets the pick through --
    "unmeasured" is not "unproducible", and a gate that cannot read is not
    allowed to silently kill the shift's only chance at a video.
    """
    try:
        from research_engine import gather
        from main import _gap_usable, _on_topic, headline_subjects
        # A headline with no nameable subject cannot be sourced at any depth:
        # "DO THIS To Make Money Online" is an empty set of words a page could
        # be about. Measured 2026-12-16, shift 11 -- that pick passed the count,
        # burned a crew run and parked with an unsatisfiable hook demand, while
        # the two picks beside it with a real subject reached media. Refusing it
        # here costs a scout call, not an attempt.
        if not headline_subjects(topic):
            return False, (f"the headline names nothing a lookup could answer "
                           f"for ({str(topic)[:40]!r} is all page chrome)")
        _r = gather(topic, niche or "", budget=45.0) or {}
        _facts = list(_r.get("facts") or [])
        _us = [f for f in _facts if _gap_usable(f)]
        # Count was the wrong axis (see above); subject is the right one. A
        # money topic with nine usable sentences about German film actors has
        # nothing to cite, and it is the one pick that will still burn a shift.
        _on = [f for f in _us if _on_topic(f, topic)]
        if len(_on) < SHIP_EVIDENCE_MIN:
            return False, (f"{len(_on)}/{len(_facts)} excerpts speak about this "
                           f"topic ({len(_us)} usable sentences, "
                           f"{_r.get('engine') or 'no lane'}: "
                           f"{str(_r.get('why') or '')[:70]})")
        return True, (f"{len(_on)}/{len(_us)} usable excerpts on-topic via "
                      f"{_r.get('engine') or 'cache'}")
    except Exception as _e:  # noqa: BLE001
        return True, f"research pre-check could not run ({_e}) — unmeasured"


def _autopilot_pick() -> dict:
    """One fresh topic from the machine's own chooser: Scout first, the
    director's issued directive as backup. Returns {} when nothing was chosen."""
    try:
        from studio_agents import build_crew
        _c3, _ = build_crew(run_exams=False)
        _fm3 = (_c3 or {}).get("foreman")
        if _fm3 is not None and (_c3 or {}).get("scout") is not None:
            _sctx: dict = {"mission": "choose", "niche": "Finance"}
            _sr = _fm3.wake_one(_c3, "scout", _sctx, "choose today's video")
            if bool((_sr or {}).get("ok")) and _sctx.get("topic"):
                return {"niche": _sctx.get("niche", "Finance"),
                        "topic": _sctx.get("topic"),
                        "voice": _sctx.get("voice"),
                        # The source travels with its pick. Without this key the
                        # ship path holds a topic and a vibe and no address, which
                        # is the exact state that produced a script written about
                        # a video nobody opened.
                        "source": dict(_sctx.get("source") or {}),
                        "verdict": _sctx.get("verdict", "")}
    except Exception as _e:  # noqa: BLE001
        print(f"AUTOPILOT: scout choose failed ({_e})")
    try:
        from director import issue as _issue
        return _issue() or {}
    except Exception as _e:  # noqa: BLE001
        print(f"AUTOPILOT: directive issue failed ({_e})")
        return {}


def _short_reason(text, limit: int = 120) -> str:
    """Keep the half of a vendor error that names the fault.

    A ClipError opens with standing policy -- "The site may be unsupported,
    require a login, or block automated access. Private links, playlists and
    livestreams are not imported." -- and puts what actually happened after
    "Details:". Cutting the string at 120 characters from the front deleted the
    diagnosis and left the audit line ending mid-word at "P" (measured
    2026-12-17 on the live ship shift, where the reason was worth a pick and the
    boilerplate was not).
    """
    _t = " ".join(str(text or "").split())
    if not _t:
        return "no address to open"
    if len(_t) <= limit:
        return _t
    _tail = _t.rfind("Details:")
    if _tail > 0:
        return "... " + _t[_tail:][:limit - 4]
    return _t[:limit]


def _audit(agent: str, decision: str, why: str, topic: str = "") -> None:
    """One line in the trail he reads afterwards, instead of a prompt in the
    morning. Never worth breaking a ship."""
    try:
        from storyboard_review import note as _note
        _note(agent, decision, why, topic)
    except Exception:  # noqa: BLE001
        pass


def ship_one() -> dict:
    """Headless autopilot: the Scouter chooses fresh, the crew ships, and a door
    that stops the video before any media exists sends the shift back for the
    next topic. No desktop, no manual scout, no topic pick, no GENERATE click.
    Used by phone RUN, Task Scheduler, and CLI. Never raises."""
    try:
        # Heartbeat first: if the run dies ten steps in, "I started" is still
        # the true record -- which is the difference between a job that
        # failed and a job nobody ever booked.
        from health import stamp as _hbShip
        _hbShip("ship")
    except Exception:  # noqa: BLE001
        pass
    try:
        # Morning sweep first: queued gate-PASS rows self-fire within
        # cap before the fresh render (autonomous context). Manual panel
        # sweeps stay manual; this path is headless by definition.
        from main import sweep_ships as _swM
        _swM(auto=True)
    except Exception:  # noqa: BLE001
        pass
    try:
        from studio_agents import run_with_crew
        _last: dict = {"output": None, "verdict": "no directive"}
        _t0 = _time.monotonic()
        _holds = 0
        _seen: dict = {}
        for _try in range(1, SHIP_ATTEMPTS + 1):
            _d = _autopilot_pick() or {}
            _pk = " ".join(str(_d.get("topic") or "").lower().split())
            if _pk:
                # A HOLD does not file the topic as served (by law: it was never
                # delivered), so the chooser hands the same row back. Counting
                # the repeats is what keeps "three picks" from being a lie about
                # one pick tried three times.
                _seen[_pk] = _seen.get(_pk, 0) + 1
                if _seen[_pk] > 1:
                    _audit("autopilot", "repeat-pick",
                           f"attempt {_try} was offered the same pick again",
                           _pk)
            # W-1: directive HOLD is a decision about THIS pick's demand data,
            # not a dead topic and not the whole shift. Measured 2026-12-16
            # (shift 7): picks 1 and 2 carried through to the crew and only the
            # third held, and a pick costs about two seconds (00:07:43 ->
            # 00:07:45) against the 40-minute render that never happens. So a
            # hold spends a pick and asks the scout again; the shift ends in
            # HOLD only when every pick held, which is the data being stale.
            if str(_d.get("verdict", "")) == "HOLD":
                _holds += 1
                print(f"AUTOPILOT [{_try}/{SHIP_ATTEMPTS}]: HOLD — "
                      + str(_d.get("demand_why", ""))[:120])
                _audit("autopilot", "hold",
                       str(_d.get("demand_why", ""))[:200],
                       str(_d.get("topic", "")))
                # A held row is taken off THIS shift's menu, not off the
                # channel's: the director's own clock is what keeps the next
                # attempt from being the same topic again. Without it three
                # attempts are one attempt, and the log reads as three
                # refusals. A delivery keeps its seven-day window; a hold
                # expires with the process that wrote it.
                try:
                    if str(_d.get("topic") or "").strip():
                        from director import mark_served as _mkH
                        _mkH(str(_d["topic"]), hold=True)
                except Exception as _eH:  # noqa: BLE001
                    _audit("autopilot", "hold-clock-dark",
                           f"{type(_eH).__name__}: {_eH}"[:120],
                           str(_d.get("topic", "")))
                if _time.monotonic() - _t0 > SHIP_SHIFT_S:
                    break
                continue
            _topic = str(_d.get("topic") or "")
            if not _topic:
                if _try == 1:
                    print("AUTOPILOT: Scouter could not choose.")
                    return {"output": None, "verdict": "no directive"}
                break
            _can, _why = _researchable(_topic, _d.get("niche", "Finance"))
            if "could not run" in _why:
                # A pre-flight that could not read is not a pre-flight that
                # passed. The pick goes through (an unmeasured topic is not an
                # unproducible one) but the dark instrument is written down.
                _audit("autopilot", "pre-flight-dark", _why, _topic)
                print(f"AUTOPILOT: evidence pre-flight is DARK: {_why}")

            if not _can:
                print(f"AUTOPILOT [{_try}/{SHIP_ATTEMPTS}]: "
                      f"\"{_topic[:46]}\" found nothing to cite ({_why}) — no "
                      "crew run, next pick")
                _audit("autopilot", "no-evidence", _why, _topic)
                if _time.monotonic() - _t0 > SHIP_SHIFT_S:
                    break
                continue
            print(f"AUTOPILOT [{_try}/{SHIP_ATTEMPTS}]: Scout chose "
                  f"[{_d.get('niche', 'Finance')}] {_topic}")
            # WATCH THE SOURCE BEFORE THE CREW SPEAKS. The pick arrived with the
            # address of the video that earned millions of views; until tonight
            # the shift wrote a script from a title and cited an article about
            # the subject instead. One download, one transcript, one measured
            # rhythm -- then the dossier rides into the writing lane.
            _watch = {}
            try:
                import source_watch as _swW
                _watch = _swW.watch_for_pick(
                    _topic, _d.get("niche", "Finance"),
                    sources=[_d.get("source") or {}]) or {}
                _swW.set_active(_watch.get("vid") or _watch.get("url") or "",
                                _topic, _d.get("niche", "Finance"))
            except Exception as _eW:  # noqa: BLE001
                _watch = {"status": "unwatched",
                          "reason": _short_reason(f"{type(_eW).__name__}: {_eW}", 160)}
                _audit("autopilot", "watch-lane-dark",
                       str(_watch["reason"]), _topic)
            if str(_watch.get("status") or "") != "watched":
                _rsn = _short_reason(_watch.get("reason") or "no address to open")
                _audit("autopilot", "source-unwatched", _rsn, _topic)
                print(f"AUTOPILOT [{_try}/{SHIP_ATTEMPTS}]: could not open the "
                      f"source ({_rsn})")
                # Two different failures wear the same words, and only one of
                # them is worth another pick. An address that refused the fetch
                # is vendor weather: spend the attempt on a neighbour that opens.
                # A shelf with no address at all is a blind machine: no further
                # pick fixes it, so burning the shift here ships nothing and
                # reports nothing. Measured 2026-12-17 in the objective suite:
                # three picks, zero words of script, verdict "no directive".
                _blind = int(_watch.get("candidates") or 0) == 0
                if _blind:
                    # No address anywhere on this niche's shelf is a dark lane,
                    # not a bad pick. The ledger has to say which one the owner
                    # is looking at: one needs a scout fix, the other needs time.
                    _audit("autopilot", "watch-lane-dark", _rsn, _topic)
                if _try < SHIP_ATTEMPTS and not _blind \
                        and _time.monotonic() - _t0 <= SHIP_SHIFT_S:
                    continue  # spend this attempt on a pick whose source opens
                # Last attempt, the clock is out, or the shelf is blind: ship
                # what the machine has. An unwatched source is a worse film, and
                # no film at all is worse still -- the ledger says which happened.
                _audit("autopilot", "ship-unwatched",
                       f"no source opened in {SHIP_ATTEMPTS} picks; last one: "
                       f"{_rsn}", _topic)
                print("AUTOPILOT: shipping without a watched source -- written "
                      "from articles only, and filed as such.")
            else:
                try:
                    import source_watch as _swS
                    _summ = _swS.summary_line(_watch.get("vid")
                                              or _watch.get("url") or "")
                except Exception:  # noqa: BLE001
                    _summ = ""
                print("AUTOPILOT: source watched — " + (_summ or _topic)[:170])
            _r = run_with_crew(_topic, _d.get("niche", "Finance"),
                               _d.get("voice"), True, True) or {}
            _last = dict(_r)
            _last["attempts"] = _try
            _last["topic"] = _topic
            _st = _ship_state()
            _status = str(_st.get("status") or "")
            # Media existence is read from the BYTES, not from the label: a
            # park that carries a finished file is not a script park, and no
            # amount of renaming may make the shift throw a rendered video
            # away again (measured 2026-12-16, shift 12: the file was labelled
            # "parked_script", the autopilot read "no media", re-rendered the
            # topic and lost both films).
            import os as _osM
            _has_media = any(_osM.path.isfile(str(_x or "")) for _x in (
                _r.get("output"), _r.get("file"), _st.get("file"),
                _st.get("path"), _st.get("video")))
            if not _has_media and _st.get("park"):
                # The park record is the upload leg's own manifest: it names the
                # file it refused to send. Reading it beats trusting a label.
                try:
                    import json as _jP
                    with open(str(_st["park"]), encoding="utf-8") as _fP:
                        _pk = _jP.load(_fP) or {}
                    _has_media = _osM.path.isfile(str(_pk.get("file") or ""))
                except Exception as _eP:  # noqa: BLE001
                    # A park record that cannot be read is not proof that no
                    # media exists: say the instrument is dark, then decide.
                    print(f"AUTOPILOT: the park record at {_st.get('park')} "
                          f"could not be read ({type(_eP).__name__}: "
                          f"{str(_eP)[:60]}) — media existence UNCHECKED.")
            if _status in ("shipped", "queued"):
                # `queued` is an order at the door, not a video on the channel.
                # Measured 2026-12-18 00:12: the ship state said "queued", the
                # trail wrote decision="published" and the console printed
                # "public", for a film whose YouTube leg was still waiting for
                # the 09:00 door. A night that books an order as a publish cannot
                # be audited, and an owner reading this file counts videos that
                # no viewer has seen yet. Same control flow, true words.
                _public = _status == "shipped"
                print(f"AUTOPILOT: {'public' if _public else 'ordered, not yet public'}"
                      f" — {_st.get('video_id') or _status}")
                _audit("autopilot", "published" if _public else "ordered",
                       f"attempt {_try} of {SHIP_ATTEMPTS}: ship state "
                       f"{_status}", _topic)
                # The crew's verdict is an opinion about the FILM ("fix" = what
                # to improve next). The shift's own fact is that a video is now
                # on the channel -- measured 2026-12-16, shift 16: the run ended
                # with a public video and printed {'verdict': 'fix'}, which
                # reads as a night that produced nothing.
                _last["shipped"] = _status
                _last["video_id"] = str(_st.get("video_id") or "")
                return _last
            if _has_media or _r.get("output") or _status in (
                    "parked", "parked_media", "rendered_locally", "local"):
                # A finished file that could not leave the box: the render is
                # paid for, the upload leg owns the retry (--retry-parked), and
                # a second topic would spend another render to make one video
                # that already exists.
                print(f"AUTOPILOT: media exists ({_status or _r.get('verdict')})"
                      " — leaving it to --retry-parked, not re-rendering.")
                _audit("autopilot", "held-for-retry",
                       f"attempt {_try}: verdict {_r.get('verdict')}, ship "
                       f"state {_status or 'unset'}", _topic)
                return _last
            _why = (f"attempt {_try}: no media ({_r.get('verdict')}, ship state "
                    f"{_status or 'reset'})")
            # Before spending another pick: was the failure the TOPIC or the
            # WRITER? Measured 2026-12-16 14:35, shift 17: Gemini was snoozed
            # for an hour of silence, Groq sat in a 24-hour strike hold and the
            # local brain's server had died with a reboot, so the crew parked
            # with "EVIDENCE REQUIRED: no supported draft returned" -- and the
            # shift answered by asking the scout for two more topics, which met
            # the same wall. A closed lane is a clock, not a pick problem.
            _wout = {}
            try:
                from script_ai import writer_outage as _woL
                _wout = _woL() or {}
            except Exception:  # noqa: BLE001
                _wout = {}
            if _wout.get("all_down"):
                _ln = ", ".join(f"{k}: {v}" for k, v in
                                (_wout.get("lanes") or {}).items())
                _ag = int(_wout.get("again_in_s") or 0)
                _when = f" first lane opens in {_ag // 60}m" if _ag else ""
                print(f"AUTOPILOT: no writer lane is open ({_ln[:170]}){_when} "
                      "— stopping the shift instead of spending picks on a "
                      "door that is shut.")
                _audit("autopilot", "brains-out",
                       f"attempt {_try}: {_ln}{_when}", _topic)
                _last["verdict"] = ("no writer: all lanes closed"
                                    + (_when if _ag else ""))
                return _last
            print(f"AUTOPILOT: {_why} — next pick")
            _audit("autopilot", "replan", _why, _topic)
            if _time.monotonic() - _t0 > SHIP_SHIFT_S:
                print(f"AUTOPILOT: shift window ({SHIP_SHIFT_S // 60} min) "
                      "spent, stopping short of the attempt cap.")
                _audit("autopilot", "shift-spent",
                       f"{_why}; wall clock spent after {_try} attempt(s)",
                       _topic)
                break
        if _holds == SHIP_ATTEMPTS:
            # The shift asked three times and the data refused three times. That
            # is a HOLD on the channel, stated as one, not a silent no-directive.
            # And when the three asks were the same topic, the verdict says so --
            # the owner needs to know the shelf is thin, not that three topics
            # were tested and all three failed on their merits.
            _same = len(_seen) == 1 and _holds > 1
            _last = {"output": None,
                     "verdict": ("HOLD (one pick held "
                                 f"{_holds} times: {next(iter(_seen), '')[:40]})"
                                 if _same else "HOLD (every pick held)")}
        return _last
    except Exception as e:  # noqa: BLE001
        print(f"AUTOPILOT failed honestly: {e}")
        return {"output": None, "verdict": f"failed ({e})"}


#: The five jobs Autopilot owns, in the shape BOTH schedulers understand.
#: (label, script, args, when, win) -- `when` is (Hour, Minute) for a daily
#: job and (None, Minute) for the hourly one, which launchd reads; `win` is
#: the argument tail schtasks reads.
#:
#: There used to be two lists: the Mac branch read this one and the Windows
#: branch re-typed its own job list by hand inside the install function. A job
#: added on one side simply did not exist on the other, which is how a
#: self-healing supervisor stayed unreachable for its whole life. One table,
#: both sides iterate it. Task names derive as "JOJO <Label>", which is
#: byte-identical to the names the old hand-typed list installed, so
#: re-running this on a machine that already has Autopilot renames nothing and
#: strands nothing -- it only adds the jobs the table gained.
_AUTOPILOT_JOBS = (
    ("ship", "launcher.py", "--ship-one", (9, 0),
     ["daily", "/st", "09:00"]),
    ("daily", "company.py", "--daily", (8, 0),
     ["daily", "/st", "08:00"]),
    # The recovery spine, on a schedule: one parked topic re-rendered per
    # day, gate-PASS goes to the queue, exhausted parks go to the dead
    # letter list. It never uploads -- PUBLIC stays your finger.
    ("heal", "main.py", "--supervise", (10, 30),
     ["daily", "/st", "10:30"]),
    ("outcomes", "analytics_engine.py", "--join", (22, 0),
     ["daily", "/st", "22:00"]),
    ("pulse", "analytics_engine.py", "--pulse", (None, 5),
     ["hourly", "/st", "00:05"]),
)

#: Windows builds a scheduled task that refuses to start on a laptop battery,
#: kills the run if the cord is pulled mid-flight, and drops the clock entirely
#: if the machine was asleep when it was due. Measured 2026-12-18 on all five of
#: his JOJO tasks: DisallowStartIfOnBatteries=true, StopIfGoingOnBatteries=true,
#: no StartWhenAvailable, no wake -- so an unplugged or closed laptop meant no
#: ship, no outcomes, no heal, and the app printed a schedule as if it had run.
#: These four flags are the difference between a crew and a rumour.
TASK_POWER_FLAGS = ("-AllowStartIfOnBatteries", "-DontStopIfGoingOnBatteries",
                    "-StartWhenAvailable", "-WakeToRun")


def _task_power_cmd(names) -> str:
    """The PowerShell that makes the named tasks survive the power cable."""
    _lst = ",".join('"%s"' % _n for _n in names)
    return ("$s = New-ScheduledTaskSettingsSet " + " ".join(TASK_POWER_FLAGS)
            + "; foreach ($n in @(" + _lst
            + ")) { try { Set-ScheduledTask -TaskName $n -Settings $s "
              "| Out-Null; Write-Output ('power: ok ' + $n) } catch "
              "{ Write-Output ('power: FAILED ' + $n + ' :: ' "
              "+ $_.Exception.Message) } }")


def harden_task_power(names) -> dict:
    """Set TASK_POWER_FLAGS on each named task; report per task; never raises."""
    import subprocess as _spP
    _out: dict = {}
    try:
        _r = _spP.run(["powershell", "-NoProfile", "-Command",
                       _task_power_cmd(list(names))],
                      capture_output=True, text=True, timeout=180)
        for _ln in (_r.stdout or "").splitlines():
            _p = _ln.strip()
            if not _p.startswith("power: "):
                continue
            _tail = _p[len("power: "):]
            _hit = _tail.split(None, 1)
            _nm = _hit[1].split(" :: ")[0] if len(_hit) > 1 else "?"
            _out[_nm] = "ok" if _tail.startswith("ok ") else \
                _tail.split("::", 1)[-1].strip()
    except Exception as _eP:  # noqa: BLE001
        for _n in names:
            _out[_n] = f"unreadable: {str(_eP)[:60]}"
    return _out


#: The kinds of phone job that ENCODE VIDEO. One bucket, because a render is
#: a render: the laptop has 4 GB and must never run a workday, a direct order
#: and a heal at the same time. `main.supervise_to_queue` already honors the
#: cross-process run lock; this is the phone's own half of the same rule, so
#: the panel cannot be the thing that starts a second encode.
_RENDER_KINDS = ("run", "workday", "heal")


def _mac_python():
    """The interpreter the Mac copy was installed with, in the order the
    starter script uses it. Never raises."""
    import sys as _S
    for c in ("/opt/homebrew/bin/python3", "/usr/local/bin/python3",
              _S.executable, "python3"):
        try:
            import os as _O
            if _O.path.isabs(c) and not _O.path.exists(c):
                continue
            return c
        except Exception:  # noqa: BLE001
            continue
    return "python3"


def _install_autopilot_mac() -> None:
    """launchd, the macOS scheduler, for every job in _AUTOPILOT_JOBS --
    the same table the Windows branch reads.

    Before this branch the function went straight to schtasks, which is a
    Windows program: on a Mac every call raised and the owner got
    "schedule failed honestly: [WinError 2]" -- a Windows error code, on a
    machine that has never seen Windows, with no next step.

    The jobs become LaunchAgents in ~/Library/LaunchAgents (per-user, no
    admin password, gone if he deletes the files) and each one logs to
    output/, so a silent night is still readable in the morning.

    What is NOT scheduled here, and why it says so: the Windows side also
    drops a Startup-folder batch for the phone portal and a continuous
    training loop. A Mac can do both (RunAtLoad), but a keep-alive loop on a
    laptop that also edits video is a fan-and-battery decision, not a
    scheduler one, so it stays the owner's call.
    """
    import os
    import plistlib
    import subprocess
    import sys
    from pathlib import Path
    base = str(BASE)
    py = _mac_python()
    agents = Path(os.path.expanduser("~/Library/LaunchAgents"))
    out = Path(base) / "output"
    try:
        agents.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)
    except Exception as e:  # noqa: BLE001
        print(f"autopilot: cannot write ~/Library/LaunchAgents ({e})")
        return
    # getuid only exists on POSIX; the fallback keeps this function runnable
    # outside a Mac, which is what lets its tests run at all.
    uid = str(getattr(os, "getuid", lambda: 0)())
    # launchd hands a job almost no PATH at all (usually /usr/bin:/bin:/usr/
    # sbin/sbin). Homebrew's ffmpeg lives in neither, so the night crew would
    # boot, fail to find the encoder, and log a "file not found" that reads
    # like a broken video rather than a missing folder in a variable. The
    # same two prefixes the starter script and Setup use, in the same order.
    job_path = ":".join([
        "/opt/homebrew/bin", "/usr/local/bin",
        "/usr/bin", "/bin", "/usr/sbin", "/sbin",
        os.path.expanduser("~/.local/bin"),
    ])
    done = 0
    for label, script, arg, when, _win in _AUTOPILOT_JOBS:
        hour, minute = when
        interval = ({"Hour": hour, "Minute": minute} if hour is not None
                    else {"Minute": minute})
        plist = agents / f"com.jojostudio.{label}.plist"
        body = {
            "Label": f"com.jojostudio.{label}",
            "ProgramArguments": [py, f"{base}/{script}", arg],
            "WorkingDirectory": base,
            "StartCalendarInterval": interval,
            "EnvironmentVariables": {"PATH": job_path},
            "StandardOutPath": str(out / f".autopilot_{label}.out.log"),
            "StandardErrorPath": str(out / f".autopilot_{label}.err.log"),
            # A laptop that was asleep at 09:00 wakes to a missed job; launchd
            # drops it unless asked to make up for lost time.
            "RunAtLoad": False,
        }
        try:
            with open(plist, "wb") as f:
                plistlib.dump(body, f)
        except Exception as e:  # noqa: BLE001
            print(f"autopilot: {label} plist not written ({e})")
            continue
        # bootstrap is the current spelling (macOS 10.11+ GUI domain);
        # `load -w` is what older Macs answer to. Try both, report which one
        # actually took, and never claim a schedule that launchd refused.
        # Each spelling has its own argument shape, so the "do it by hand"
        # line has to be the exact command for the lane that failed -- a
        # `load -w gui/501 ...` line is not a command macOS accepts.
        noway = f"launchctl load -w \"{plist}\""
        by_hand = f"launchctl bootstrap gui/{uid} \"{plist}\""
        try:
            r = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}",
                                str(plist)], capture_output=True, text=True,
                               timeout=60)
            if r.returncode != 0:
                r2 = subprocess.run(["launchctl", "load", "-w", str(plist)],
                                    capture_output=True, text=True, timeout=60)
                r, by_hand = r2, noway
        except Exception as e:  # noqa: BLE001
            print(f"  {label} NOT scheduled (launchctl did not answer: {e})")
            print(f"    the file is written; to do it by hand: {by_hand}")
            continue
        if r.returncode == 0:
            done += 1
            clock = (f"every day at {hour:02d}:{minute:02d}"
                     if hour is not None
                     else f"every hour at :{minute:02d}")
            print(f"  scheduled {label}: {script} {arg} -- {clock}")
        else:
            print(f"  {label} NOT scheduled ({(r.stderr or r.stdout or '')[:120]})")
            print(f"    to do it by hand: {by_hand}")
    if done:
        print(f"Autopilot is registered with macOS ({done} of "
              f"{len(_AUTOPILOT_JOBS)} jobs). The Mac has to be awake: a "
              f"closed lid stops the crew, so plug it in and set "
              f"Energy Saver to wake for scheduled jobs.")
        print("  to undo: launchctl bootout gui/" + uid +
              " ~/Library/LaunchAgents/com.jojostudio.<job>.plist")
    else:
        print("Autopilot did not register. The plists are written anyway, in "
              + str(agents) + " - tell JOJO the line above and he will fix "
              "the command.")


def install_autopilot() -> None:
    """Register boot persistence + scheduled jobs (phase 2 conjunction):
    - JOJO Serve: Startup-folder bat at logon, no admin (phone reachable)
    - JOJO Ship: launcher --ship-one daily 09:00 (employees ship alone)
    - JOJO Heal: main --supervise daily 10:30 (one parked topic gets one
      fresh render; a PASS goes to the queue for the owner's click, never
      straight to public)
    - JOJO Train: fallback-brain continuous loop at logon (Startup
      folder, no admin; trains only while cameras are down)
    - JOJO Daily: company --daily 08:00 (exams + KPI + clubhouse, so
      the 09:00 ship decides on this morning's numbers, not
      yesterday's)
    - JOJO Outcomes: analytics --join 22:00 (fresh outcome rows land
      before the night's training window opens)
    - JOJO Pulse: analytics --pulse hourly (48h views pulse, 0 Data
      units, visible in the portal)
    Never raises out."""
    import sys as _sysA
    if _sysA.platform == "darwin":
        _install_autopilot_mac()
        return
    try:
        import subprocess as _sp
        import sys as _sys2
        _py = _sys2.executable
        _base = str(BASE)
        try:
            import os as _osS
            _startup = _osS.path.join(
                _osS.path.expanduser("~"), "AppData", "Roaming",
                "Microsoft", "Windows", "Start Menu", "Programs",
                "Startup")
            _pyw = _py.replace("python.exe", "pythonw.exe")
            for _bat, _args in (
                    ("JOJO-Serve.bat", f'"{_base}\\launcher.py" --serve'),
                    ("JOJO-TrainLoop.bat",
                     f'"{_base}\\train_loop.py" --continuous'),):
                try:
                    with open(_osS.path.join(_startup, _bat), "w") as _f:
                        _f.write('@echo off\nstart "" /min '
                                 f'"{_pyw}" {_args}\n')
                    print(f"at logon: {_bat}")
                except Exception as _e:  # noqa: BLE001
                    print(f"{_bat} failed honestly: {_e}")
        except Exception as _e:  # noqa: BLE001
            print(f"serve shortcut failed honestly: {_e}")
        for _label, _script, _args, _when, _sched in _AUTOPILOT_JOBS:
            _name = f"JOJO {_label.title()}"
            # pythonw, never python.exe: scheduled runs are headless — a
            # console window flashing daily/hourly is the bug being fixed.
            # Proven safe: print() survives headless (verified live), logs
            # live in files, Task Scheduler keeps Last Run Result.
            _pyw2 = _py.replace("python.exe", "pythonw.exe")
            _tr = f'"{_pyw2}" "{_base}\\{_script}"'
            if _args:
                _tr += f" {_args}"
            _cmd = (["schtasks", "/create", "/tn", _name, "/tr", _tr,
                     "/sc"] + _sched + ["/f"])
            _r = _sp.run(_cmd, capture_output=True, text=True, timeout=60)
            print((_r.stdout or "") + (_r.stderr or ""))
        # Clocks set; now make them fire whatever his laptop is doing. A task
        # that only runs while the cord is in is a task that skips his income.
        _names = [f"JOJO {_l.title()}" for _l, _, _, _, _ in _AUTOPILOT_JOBS]
        for _nm, _st in sorted(harden_task_power(_names).items()):
            print(("  ok  " if _st == "ok" else "  !!  ") + f"{_nm}: {_st}")
        print("Autopilot scheduled: awake or asleep, plugged or on battery, "
              "the crew runs and catches up on a missed clock.")
    except Exception as e:  # noqa: BLE001
        print(f"schedule failed honestly: {e}")


_HEX_TOKENS = {"%%CANVAS%%": _theme.CANVAS, "%%RAISED%%": _theme.RAISED,
               "%%LINE_STRONG%%": _theme.HAIRLINE_STRONG,
               "%%MUTED%%": _theme.MUTED, "%%INK%%": _theme.INK,
               "%%ACCENT%%": _theme.ACCENT, "%%OK%%": _theme.SUCCESS,
               "%%BAD%%": _theme.DANGER, "%%ON_ACCENT%%": _theme.ON_ACCENT}


def _lane_options_html() -> str:
    """Every type the machine can make, as <option> lines for the phone.

    Measured 2026-12-16: the cockpit carried eight hand-typed lanes while
    director.NICHES held seventeen, so History, Sports, People, Animals,
    Facts, Culture, Auto, Travel and Psychology could not be asked for from
    a phone at all -- the man holding the app cannot request the content the
    product is sold on. Read from NICHES instead of copied from it.

    The fallback mirrors NICHES on purpose. A hand-mirrored list drifts, so
    test_panel pins the two against each other: an import that dies loses a
    lane to a red suite, not to a silently short menu.
    """
    _fallback = ("Finance", "Business", "Tech", "Motivation", "Fitness",
                 "Food", "Movies", "Stories", "Auto", "Travel",
                 "Psychology", "History", "Sports", "People", "Animals",
                 "Facts", "Culture")
    try:
        from director import NICHES as _N
        _lanes = [str(_x).strip() for _x in _N if str(_x).strip()]
    except Exception:  # noqa: BLE001
        _lanes = list(_fallback)
    if not _lanes:
        _lanes = list(_fallback)
    import html as _hL
    _seen = set()
    _out = []
    for _l in _lanes:
        if _l.lower() in _seen:
            continue
        _seen.add(_l.lower())
        _out.append(f"<option>{_hL.escape(_l)}</option>")
    return "".join(_out)


def _fill(html):
    """Resolve the palette tokens a page was written with.

    %%CSS%% pulls in the one stylesheet and the colour tokens cover what a
    stylesheet cannot reach: an SVG fill generated per request, a canvas
    call, a browser theme-color. Doing this at render time rather than at
    import is what makes the dynamically built pages match the static ones.
    %%LANE_OPTIONS%% is content, not paint: it pulls the type menu from the
    one lane list the machine works from, same reason.
    """
    if "%%" not in html:
        return html
    html = html.replace("%%CSS%%", _BASE_CSS)
    if "%%LANE_OPTIONS%%" in html:
        html = html.replace("%%LANE_OPTIONS%%", _lane_options_html())
    # %%ICON:name%% and %%ICON:name:TOKEN%% -- the glyph, optionally wearing a
    # palette colour that the loop below resolves right after this one.
    if "%%ICON:" in html:
        import re as _reF
        html = _reF.sub(
            r"%%ICON:([a-z_]+)(?::([A-Z_]+))?%%",
            lambda m: _icon(m.group(1),
                            f"%%{m.group(2)}%%" if m.group(2)
                            else "currentColor"),
            html)
    for _k, _v in _HEX_TOKENS.items():
        if _k in html:
            html = html.replace(_k, _v)
    return html




if __name__ == "__main__":
    _ap = argparse.ArgumentParser(description="JOJO one-tap launcher")
    _ap.add_argument("--write", action="store_true")
    _ap.add_argument("--once", action="store_true")
    _ap.add_argument("--poll", action="store_true")
    _ap.add_argument("--serve", action="store_true")
    _ap.add_argument("--port", type=int, default=8787)
    _ap.add_argument("--firewall", action="store_true",
                     help="Open Windows Firewall for the console port "
                          "(needs admin) so the phone can reach it.")
    _ap.add_argument("--ship-one", action="store_true",
                     help="Headless autopilot: Director chooses fresh, "
                          "crew ships one video. No desktop needed.")
    _ap.add_argument("--install-autopilot", action="store_true",
                     help="Persistence: on Windows a Startup-folder login "
                          "item + scheduled "
                          + "/".join(_j[0] for _j in _AUTOPILOT_JOBS)
                          + "; on macOS the same jobs as launchd agents "
                          "(no admin). The list is read from the job table, "
                          "so this line cannot fall behind the schedule.")
    _ap.add_argument("--rotate-portal-pass", action="store_true",
                     help="Mint a fresh portal password into .env "
                          "(receipt in rotations log).")
    _ap.add_argument("--away-link", choices=["on", "off", "status"],
                     help="The free phone door: 'on' dials a public URL "
                          "for this console and keeps this window as its "
                          "life support (add HOURS, default 6); 'off' "
                          "closes it; 'status' reports. Refused while the "
                          "portal is unlocked.")
    _ap.add_argument("--hours", default="",
                     help="Hours for --away-link on (capped at 24).")
    _a = _ap.parse_args()
    if _a.rotate_portal_pass:
        print(rotate_portal_pass())
    elif _a.away_link:
        import portal_link as _plk
        if _a.away_link == "status":
            _st = _plk.status()
            print(f"link: {_st.get('state')} — {_st.get('line')}")
        elif _a.away_link == "off":
            _st = _plk.stop()
            print(f"link: {_st.get('state')} — {_st.get('line')}")
        else:
            _portA = _a.port or 8787
            _openA = portal_open_mode()
            _passA = bool(_portal_pass())
            _okA, _whyA = _plk.link_guard(_openA, _passA)
            if not _okA:
                print(_whyA)
                raise SystemExit(2)
            _hA = _plk.hours_requested(_a.hours)
            print(f"Dialling the away link for {_hA}h. Keep THIS window "
                  f"open — it is the link's life support. Ctrl+C closes "
                  f"it. Sign in on the phone as JOJO with the portal "
                  f"password.")
            _plk.serve_link(_portA, _hA)
    elif _a.write:
        write_template()
    elif _a.once:
        print(consume_once())
    elif _a.poll:
        poll_forever()
    elif _a.serve:
        serve(_a.port)
    elif _a.firewall:
        firewall_allow(_a.port)
    elif _a.ship_one:
        # Scheduled-task runs have no console: mirror everything into a
        # dated ship log, or failures vanish without a trace.
        import datetime as _dtS
        _ship_log = (BASE / "output" /
                     f".ship_{_dtS.date.today().isoformat()}.log")
        try:
            _res = ship_one()
            print(_res)
            with open(_ship_log, "a", encoding="utf-8",
                      errors="replace") as _f:
                _f.write(f"{_dtS.datetime.now().isoformat(timespec='seconds')} "
                         f"{_res}\n")
        except Exception as _e:  # noqa: BLE001
            try:
                with open(_ship_log, "a", encoding="utf-8",
                          errors="replace") as _f:
                    _f.write(f"{_dtS.datetime.now().isoformat(timespec='seconds')} "
                             f"FAILED honestly: {_e}\n")
            except Exception:  # noqa: BLE001
                pass
            print(f"ship-one failed honestly: {_e}")
    elif _a.install_autopilot:
        install_autopilot()
    else:
        _ap.print_help()
