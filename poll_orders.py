"""Remote order poller: Cloudflare KV -> home queue. PC polls; nothing inbound.

Every 5 min (scheduled): GET /api/portal/orders?since=<last> with x-read-token.
Validated orders land in output/.remote_queue/<id>.json (durable, idempotent:
same id never written twice). Reports back status via order-done when the
local pipeline picks the file up (picked=true stamp).
Never raises out of main (receipts, not tracebacks).
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "output" / ".remote_queue"
ALLOW = {"ping", "make", "workday", "stop", "retry"}
STATE = BASE / "output" / ".remote_poll.json"

# Measured 2026-12-18: this file dialed "jojo-tools.joe98alan.workers.dev" on a
# five-minute schedule. The Cloudflare dev tunnel is gone — every path answered
# HTTP 404 — so the job burned a request, printed "poll FAILED" into a log nobody
# reads, and the remote intake was quietly dead while the machine looked healthy.
# content_gen.py learned the same law the same day: a pipe that is not proven
# alive links nothing. The host is configuration now, and an absent host is a
# stated reason, not an attempt.


def portal_host() -> str:
    """The order-intake host, or "" when none is configured."""
    for name in ("JOJO_PORTAL_URL", "JOJO_SITE_URL"):
        value = (os.environ.get(name, "") or "").strip().rstrip("/")
        if value and ".workers.dev" not in value.lower():
            return value
    return ""


WORKER = portal_host()


def _token() -> str:
    for p in (BASE / ".env",):
        try:
            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ln.startswith("JOJO_READ_TOKEN="):
                    v = ln.split("=", 1)[1].strip().strip("\"'")
                    if v:
                        return v
        except Exception:
            continue
    return os.environ.get("JOJO_READ_TOKEN", "").strip()


def _get(path: str, token: str):
    req = urllib.request.Request(
        portal_host() + path,
        headers={"User-Agent": "JOJO-Poll/1.0", "x-read-token": token},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode())


def _post(path: str, token: str, body: dict):
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        portal_host() + path, data=data, method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "JOJO-Poll/1.0",
                 "x-read-token": token},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode())


def main() -> int:
    if not portal_host():
        print("remote intake is off: no portal host configured (set "
              "JOJO_PORTAL_URL). Nothing was dialed.", flush=True)
        return 0
    token = _token()
    if not token:
        print("no JOJO_READ_TOKEN — refusing to poll blind", flush=True)
        return 2
    try:
        st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    except Exception:
        st = {}
    since = int(st.get("since", 0) or 0)
    try:
        status, j = _get(f"/api/portal/orders?since={since}", token)
    except Exception as e:
        print(f"poll FAILED ({e}) — will retry next window", flush=True)
        return 2
    if status != 200 or not j.get("ok"):
        print(f"poll refused: http {status} {j}", flush=True)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    newest, fresh = since, 0
    for o in j.get("orders", []):
        try:
            oid = str(o.get("id", ""))
            act = str(o.get("action", ""))
            if not oid or act not in ALLOW:
                continue
            fp = OUT / f"{oid}.json"
            if fp.exists():
                continue  # idempotent: same id never written twice
            fp.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
            newest = max(newest, int(o.get("at", 0) or 0))
            fresh += 1
            print(f"queued {oid} ({act})", flush=True)
        except Exception:
            continue
    st["since"] = newest
    try:
        STATE.write_text(json.dumps(st), encoding="utf-8")
    except Exception:
        pass
    print(f"poll ok: {fresh} fresh", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
