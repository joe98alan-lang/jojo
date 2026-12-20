"""Startup + preflight diagnostics. Every failure the pipeline can hit in the
middle of a run is checked here first, with a plain-English fix attached."""
import os
import shutil
import sys
from pathlib import Path
from typing import List, Tuple

BASE_DIR = Path(__file__).resolve().parent

Check = Tuple[str, bool, str]  # (name, ok, detail)


def _run(cmd: List[str], timeout: int = 20) -> Tuple[bool, str]:
    from proc import run as _prun
    try:
        r = _prun(cmd, timeout=timeout)
        out = (r.stdout or "") + (r.stderr or "")
        return r.returncode == 0, out.strip().splitlines()[0] if out.strip() else ""
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def check_ffmpeg() -> Check:
    ok, ver = _run(["ffmpeg", "-version"])
    if not ok:
        return ("ffmpeg", False, "not found. Install it and add to PATH (https://ffmpeg.org).")
    ok2, _ = _run(["ffprobe", "-version"])
    if not ok2:
        return ("ffprobe", False, "ffmpeg ok but ffprobe missing. Reinstall full build.")
    return ("ffmpeg+ffprobe", True, ver[:60])


def check_python_pkgs() -> Check:
    missing = []
    for pkg in ("moviepy", "edge_tts", "PIL", "requests", "dotenv"):
        try:
            __import__(pkg)
        except Exception:  # noqa: BLE001
            missing.append(pkg)
    if missing:
        return ("python packages", False, f"missing: {', '.join(missing)}. Run: pip install -r requirements.txt")
    return ("python packages", True, f"python {sys.version.split()[0]}")


def check_folders() -> Check:
    for d in ("assets/audio", "assets/videos", "output"):
        (BASE_DIR / d).mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(str(BASE_DIR)).free / 1e9
    if free_gb < 2:
        return ("disk space", False, f"only {free_gb:.1f} GB free. Renders need 2GB+.")
    return ("folders + disk", True, f"{free_gb:.0f} GB free")


def check_pexels() -> Check:
    if os.environ.get("JOJO_TEST") != "1":
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR / ".env")
    key = os.getenv("PEXELS_API_KEY", "")
    if not key:
        return ("pexels api", False, "PEXELS_API_KEY missing in .env. B-roll sourcing will fail.")
    try:
        import requests
        r = requests.get("https://api.pexels.com/videos/search",
                         headers={"Authorization": key},
                         params={"query": "office", "per_page": 1}, timeout=15)
        if r.status_code == 401:
            return ("pexels api", False, "key rejected (401). Check the key at pexels.com/api.")
        r.raise_for_status()
        n = len(list((BASE_DIR / "assets" / "videos").glob("*.mp4")))
        px = " + Pixabay" if os.getenv("PIXABAY_API_KEY", "") else " (Pixabay key missing)"
        return ("pexels api", True, f"key works, {n} cached b-roll clips{px}")
    except Exception as e:  # noqa: BLE001
        return ("pexels api", False, f"unreachable ({e}). Check internet and retry.")


def check_edge_tts() -> Check:
    try:
        import edge_tts
        return ("edge-tts voices", True,
                f"module ok ({edge_tts.__name__}, live synth tested at render time)")
    except Exception as e:  # noqa: BLE001
        return ("edge-tts voices", False, f"{e}. Run: pip install edge-tts")


def check_youtube_auth() -> Check:
    try:
        from upload_engine import connection_status
        result = connection_status()
        ok = result.ok
        detail = result.detail + (" Renders are unaffected; reconnect explicitly."
                                  if not ok else "")
        return ("youtube upload", ok, detail)
    except Exception:  # noqa: BLE001 - never echo raw auth exceptions
        if not (BASE_DIR / "client_secrets.json").exists():
            return ("youtube upload", False, "client_secrets.json missing. Uploads will fail; renders still work.")
        return ("youtube upload", False, "YouTube auth check failed; see the account probe.")


def check_ai_writer() -> Check:
    try:
        from script_ai import available
        if available():
            return ("ai scriptwriter", True, "Gemini key present. Expert drafts on.")
        return ("ai scriptwriter", True, "No Gemini key. Template blueprints in use.")
    except Exception as e:  # noqa: BLE001
        return ("ai scriptwriter", False, f"writer module broken: {e}")


def check_instagram() -> Check:
    try:
        from reels_engine import status
        result = status()
        ok = result.ok
        return ("instagram reels", ok,
                result.detail + (" Renders and YouTube are unaffected."
                                 if not ok else ""))
    except Exception:  # noqa: BLE001 - vendor exceptions may contain secrets
        return ("instagram reels", False,
                "Instagram check failed; see the account probe. Renders are unaffected.")


def run_all() -> List[Check]:
    return [check_ffmpeg(), check_python_pkgs(), check_folders(),
            check_pexels(), check_edge_tts(), check_youtube_auth(),
            check_instagram(), check_ai_writer(), check_nightly_brain()]


def status() -> dict:
    """READY/DEGRADED honesty: machine-readable health for the portal.
    DEGRADED when disk<5GB, Pexels 401, auth missing, SLO breached, or an
    Autopilot job has not stamped inside its budget (a crew that never ran
    is a fault, not a quiet morning). Never raises."""
    _bad = []
    try:
        import shutil as _sh
        _free = _sh.disk_usage(str(BASE_DIR)).free / 1e9
        if _free < 5:
            _bad.append(f"disk {round(_free, 1)}GB")
    except Exception:  # noqa: BLE001
        pass
    try:
        for _c in run_all():
            try:
                if not _c[1]:
                    _bad.append(str(_c[0]))
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    try:
        import json as _jsS
        _sp = str(BASE_DIR / "output" / ".forge" / "slo.json")
        import os as _oS
        if _oS.path.exists(_sp):
            _slo = _jsS.loads(open(_sp, encoding="utf-8").read()) or {}
            if _slo.get("frozen"):
                _bad.append("slo-frozen")
    except Exception:  # noqa: BLE001
        pass
    return {"state": "DEGRADED" if _bad else "READY",
            "reasons": _bad[:6]}


# ---------------- NIGHTLY BRAIN: did it actually run? ----------------
# The console's alerts are built from fail receipts, so they only ever show a
# job that RAISED. A job that was never scheduled raises nothing: measured on
# 2026-11-03, output/.forge/outcomes.jsonl was 289 hours old (12 days) and
# every page still looked quiet-and-fine, because quiet is what an unbooked
# schedule looks like from the outside. So each Autopilot job stamps its own
# card as it starts and the AGE of the stamp is what the owner reads.
#
# BRAIN_JOBS must match the labels in launcher._AUTOPILOT_JOBS -- health
# cannot import launcher (launcher imports half the repo) so test_nightly_
# brain.py compares the two lists instead, which is the drift that made the
# healer bookable on one OS and invisible on the other.
BRAIN_BUDGET_H = 36.0
BRAIN_JOBS = ("ship", "daily", "heal", "outcomes", "pulse")

#: Where each job leaves its work on disk. A brand-new instrument has no
#: history of its own, and "never ran" is a sentence the machine has no right
#: to say about a job that ran last Tuesday -- so the report reads the
#: product file's timestamp until the job stamps for itself. `heal` has no
#: product file, which is exactly why it is allowed to say "never ran": the
#: supervisor had tried 0 of 74 parks.
BRAIN_PRODUCTS = {
    "ship": ".forge/auto_ships.jsonl",
    "daily": ".kpi.json",
    "outcomes": ".forge/outcomes.jsonl",
    "pulse": ".views_pulse.json",
}


def _state_base() -> Path:
    """Resolved at CALL time, like every other ledger this crew reads, so a
    test can point JOJO_STATE_DIR at a scratch folder instead of stamping on
    the machine's real record."""
    _env = (os.getenv("JOJO_STATE_DIR", "") or "").strip()
    return Path(_env) if _env else (BASE_DIR / "output")


def _hb_path() -> Path:
    return _state_base() / ".forge" / "heartbeats.json"


def stamp(job: str, note: str = "") -> bool:
    """One Autopilot job saying "I am running, now".

    Merged (one entry per job, newest wins), atomic across processes, and it
    NEVER raises: a stamp is an instrument, not a gate. A heartbeat that can
    break the run it is watching is worse than no heartbeat -- the crew would
    stop shipping so it could report on shipping.
    """
    try:
        import datetime as _dtH
        from safe_state import modify_json
        _now = _dtH.datetime.now().isoformat(timespec="seconds")

        def _add(_d):
            _d = _d if isinstance(_d, dict) else {}
            _d[str(job)] = {"time": _now,
                            "note": str(note or "")[:120],
                            "attempts": int((_d.get(str(job)) or {}).get(
                                "attempts", 0)) + 1}
            return _d
        return bool(modify_json(str(_hb_path()), {}, _add))
    except Exception:  # noqa: BLE001
        return False


def heartbeats() -> dict:
    """The raw stamps. {} when the file is missing or unreadable."""
    try:
        from safe_state import read_json
        _d = read_json(str(_hb_path()), {})
        return _d if isinstance(_d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


#: A job that ran and could not do its work stamps this prefix on its own
#: heartbeat. Freshness alone cannot tell "ran and delivered" from "ran and was
#: locked out": measured 2026-12-11, the outcomes join stamped 02:32 the same
#: day while the ledger it writes was 36 days old, because the YouTube
#: authorization had been revoked and the failure was swallowed.
FAILURE_NOTE = "FAILED: "


def note_failed(note) -> bool:
    """Whether a heartbeat note is a job reporting its own failure."""
    return str(note or "").startswith(FAILURE_NOTE)


def brain_report(now: float = None) -> list:
    """One row per Autopilot job: when it last ran, how many hours ago, and
    whether that is inside the budget.

    The stamp comes first; with no stamp yet, the job's own product file is
    the proof it ran, and the row says so (`source`). Only when neither
    exists does it read `ok: False, hours: None` with "never ran" -- not as
    zero, and not as missing. Newest-worst first so the worst thing is the
    first thing. Never raises.
    """
    import datetime as _dtB
    try:
        _hb = heartbeats()
    except Exception:  # noqa: BLE001
        _hb = {}
    _rows = []
    for _job in BRAIN_JOBS:
        _e = _hb.get(_job) or {}
        _iso = str(_e.get("time", "") or "")
        _src = "heartbeat" if _iso else ""
        if not _iso and BRAIN_PRODUCTS.get(_job):
            try:
                _fp = _state_base() / BRAIN_PRODUCTS[_job]
                _iso = _dtB.datetime.fromtimestamp(
                    _fp.stat().st_mtime).isoformat(timespec="seconds")
                _src = f"{BRAIN_PRODUCTS[_job]} (no heartbeat yet)"
            except Exception:  # noqa: BLE001
                _iso = ""
        _hours, _ok, _why = None, False, "never ran"
        try:
            _when = _dtB.datetime.fromisoformat(_iso)
            _nowd = (_dtB.datetime.now() if now is None else
                     _dtB.datetime.fromtimestamp(now))
            _hours = round((_nowd - _when).total_seconds() / 3600.0, 1)
            _ok = _hours <= BRAIN_BUDGET_H
            _why = "" if _ok else f"over the {BRAIN_BUDGET_H:.0f} h budget"
        except Exception:  # noqa: BLE001
            pass
        _rows.append({"job": _job, "last": _iso, "hours": _hours,
                      "ok": _ok, "why": _why, "source": _src,
                      "failed": note_failed(_e.get("note")),
                      "note": str(_e.get("note", "") or "")})
    # Newest-worst first: a job that reported its own failure leads, because a
    # fresh stamp over a dead ledger is the row that used to read as healthy.
    # Then the job that never ran (nobody booked it), then the oldest stamp.
    # Ascending would bury the 488-hour-old one under the 2-hour-old one and
    # the check that reads _bad[0] would name the wrong job.
    _rows.sort(key=lambda r: (r["failed"], float("inf") if r["hours"] is None
                              else r["hours"]), reverse=True)
    return _rows


def check_nightly_brain() -> Check:
    """The preflight answer to "is the crew working while I sleep?"

    ok is False when any job is past budget, and the detail names the worst
    one -- because "DEGRADED" alone sends him digging, and the digging is the
    part the machine should do.
    """
    try:
        _rows = brain_report()
        _bad = [r for r in _rows if not r["ok"] or r["failed"]]
        if not _bad:
            return ("nightly brain", True,
                    f"all {len(_rows)} Autopilot jobs stamped within "
                    f"{BRAIN_BUDGET_H:.0f} h")
        # A job that reported its own failure outranks a merely late one:
        # "outcomes is 4 hours old" is reassuring and wrong, "outcomes says it
        # was locked out" is the thing he has to act on.
        _f = [r for r in _bad if r["failed"]]
        if _f:
            return ("nightly brain", False,
                    f"{len(_f)} job(s) ran and failed — "
                    + "; ".join(f"{r['job']}: {r['note'][len(FAILURE_NOTE):][:90]}"
                                for r in _f[:3]))
        _w = _bad[0]
        _age = (f"{_w['hours']:.0f} h ago" if _w["hours"] is not None
                else "never")
        return ("nightly brain", False,
                f"{len(_bad)}/{len(_rows)} jobs stale — worst: {_w['job']} "
                f"({_age}, budget {BRAIN_BUDGET_H:.0f} h). Book them: "
                f"python launcher.py --install-autopilot")
    except Exception as e:  # noqa: BLE001
        return ("nightly brain", False, f"heartbeat reader broken: {e}")


def print_brain() -> str:
    """The owner's table: one line per job, newest-worst first. Read-only."""
    try:
        _rows = brain_report()
        _bad = sum(1 for r in _rows if not r["ok"] or r["failed"])
        _out = [f"NIGHTLY BRAIN — {len(_rows)} jobs, {_bad} stale "
                f"(budget {BRAIN_BUDGET_H:.0f} h)"]
        for _r in _rows:
            _out.append(
                f"  {_r['job']:<9} "
                + (f"{_r['hours']:>6.1f} h ago" if _r["hours"] is not None
                   else "  never ran")
                + f" | {'FAILED' if _r['failed'] else ('ok' if _r['ok'] else 'STALE')}"
                + (f" | {_r['note'][len(FAILURE_NOTE):60]}"
                   if note_failed(_r["note"]) else
                   (f" | {_r['note'][:60]}" if _r["note"] else ""))
                + (f" | read from {_r['source']}"
                   if _r.get("source") and _r["source"] != "heartbeat"
                   else ""))
        if _bad:
            _out.append("  to book them all: python launcher.py "
                        "--install-autopilot")
        return "\n".join(_out)
    except Exception as e:  # noqa: BLE001
        return f"nightly brain: unreadable ({e})"


# ---------------- Smart janitor: 2-DAY MAX ----------------
# Rule: JOJO keeps NO output older than 2 days. Finals are MOVED to the
# archive folder (safe_state.archive_dir()) first (never deleted into thin
# air); everything
# else (twins, audio sidecars, thumbs, captions, cuts, logs, AI-fail dumps)
# is deleted. Memory ledgers (.used_*, .clip_history, .query_memory,
# .scout_*, .niche_views, uploads, .music_memory, .sync_log) are NEVER
# touched — forgetting what aired is how repeats happen.
# Secrets (.env, token, client_secrets) are NEVER touched.
_JANITOR_GRACE_D = 2.0
_NEVER_NAMES = (".used_titles.json", ".used_lines.json", ".scout_cache.json",
                ".scout_suggested.json", ".scout_snaps.json",
                ".niche_views.json", ".clip_history.json",
                ".query_memory.json", ".music_memory.json", ".uploads.json",
                "uploads.json", ".sync_log.json", ".janitor_last.json",
                ".errors.log", ".errors.log.1",
                ".env", "token.json", "JOJO_RECOVERY_",
                "TRIAL_README.txt", "LICENSE")
_NEVER_PARTS = ("secret", ".timings.json")
# Q-1 add-task 2 (revised): timings sidecars are the silence gate's
# input. ~190 live in assets/audio (never swept today), but no rule
# protected them — one janitor expansion away from deletion. Exempt
# by pattern so the gate never reads janitored files.


def _parked_stems(out_dir: Path):
    """Name-prefixes of finished videos that are still PARKED — waiting on a
    human fix, not on the bin.

    A park keeps the path it was written with, and this janitor moves every
    final older than two days into the archive, so the sweep was quietly
    emptying the parks: measured 2026-11-03, all 21 post-render park records
    pointed at paths that no longer existed and --retry-parked answered GONE
    for every one of them. A parked video is work that is not done with."""
    _s = set()
    try:
        import json as _js
        for _p in (out_dir / ".parked").glob("*.json"):
            try:
                _d = _js.loads(_p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            _f = str(_d.get("file") or "")
            if _d.get("pre_render") or not _f:
                continue
            _b = Path(_f).name
            _s.add(_b[:-len("_final.mp4")] if _b.endswith("_final.mp4")
                   else Path(_b).stem)
    except Exception:  # noqa: BLE001
        pass
    return _s


def _janitor_plan(out_dir: Path, now: float):
    """2-day max: every output artifact older than grace is planned.
    Finals are (archive-to-D:, delete-local) — never deleted into thin air
    while D: is reachable; without D: they are KEPT and reported (can't
    archive = can't delete). Ledgers/secrets never planned. Returns
    [(path, size, reason)] where reason starting with 'archive:' means
    move-to-D-then-delete. Never raises."""
    plan = []  # (path, size, reason)
    if not out_dir.exists():
        return plan
    _prot = _parked_stems(out_dir)
    for p in out_dir.iterdir():
        try:
            name = p.name
            if any(nv in name for nv in _NEVER_NAMES) or \
                    any(k in name for k in _NEVER_PARTS):
                continue
            if any(name.startswith(_ps) for _ps in _prot):
                continue
            age_d = (now - p.stat().st_mtime) / 86400
            if p.is_dir():
                if name.startswith(".cuts_") or name in (".captions", ".tomatotest",
                                                         ".posters", ".cutcache"):
                    try:
                        size = sum(f.stat().st_size for f in p.rglob("*")
                                   if f.is_file())
                    except Exception:  # noqa: BLE001
                        size = 0
                    plan.append((p, size, "intermediates always safe"))
                continue
            if age_d <= _JANITOR_GRACE_D:
                continue
            size = p.stat().st_size if p.is_file() else 0
            low = name.lower()
            if low.endswith("_final.mp4"):
                plan.append((p, size, "archive: final >2d, move to D: first"))
            elif low.endswith(".mp4"):
                plan.append((p, size, "non-final twin >2d"))
            elif low.endswith((".mp3", ".wav")) or ".timings.json" in low:
                plan.append((p, size, "audio sidecar >2d"))
            elif low.endswith((".png", ".jpg", ".jpeg")):
                plan.append((p, size, "thumbnail/frame >2d"))
            elif "_cuts.json" in low or low.endswith(".meta.json") or low.endswith(".ass"):
                plan.append((p, size, "render sidecar >2d"))
            elif low.startswith(".app_") and low.endswith(".log"):
                if age_d > 14:
                    plan.append((p, size, "app log >14d"))
            elif low.startswith(".server_") and low.endswith(".log"):
                if age_d > 14:
                    plan.append((p, size, "server log >14d"))
            elif low.startswith(".ai_fail_") and low.endswith(".txt"):
                plan.append((p, size, "AI-fail forensics >2d"))
            elif low.startswith(".smoke_"):
                plan.append((p, size, "smoke artifact >2d"))
            elif low == ".cutcache":
                plan.append((p, size, "cut cache >2d"))
        except Exception:  # noqa: BLE001
            continue
    return plan


def janitor(dry_run: bool = True):
    """Clean by 2-day rules. Finals are copied to the archive folder
    (safe_state.archive_dir()) before the local copy goes (archive, not
    loss). Returns (freed_bytes, [descriptions]). dry_run=True reports only.
    Never raises.
    """
    try:
        import shutil as _sh
        import time as _t
        out_dir = BASE_DIR / "output"
        plan = _janitor_plan(out_dir, _t.time())
        try:
            from safe_state import archive_dir
            _droot = Path(archive_dir())
            _droot.mkdir(parents=True, exist_ok=True)
            _d_ok = True
        except Exception:  # noqa: BLE001
            _d_ok = False
        freed = 0
        actions = []
        _dlabel = str(_droot) if _d_ok else ""
        if _d_ok and not dry_run:
            # "Archive, not loss" has to cover the papers too: the cuts file
            # is what captions and a localized title are built from, and it
            # used to be deleted while its video was copied away — so every
            # archived video became unshippable with captions (measured
            # 2026-11-03: 17 parked finals alive in the archive, 0 of them
            # with a cuts file anywhere). Do this before the loop below, so
            # the order the plan happens to be in cannot eat the papers.
            for _p0, _s0, _r0 in plan:
                if not _r0.startswith("archive:"):
                    continue
                try:
                    _b0 = _p0.name
                    _b0 = (_b0[:-len("_final.mp4")]
                           if _b0.endswith("_final.mp4") else _p0.stem)
                    for _q in out_dir.iterdir():
                        if _q == _p0 or not _q.name.startswith(_b0):
                            continue
                        try:
                            if _q.is_dir():
                                _ln = _q / "lines.txt"
                                if _ln.is_file():
                                    _dd = _droot / _q.name
                                    _dd.mkdir(parents=True, exist_ok=True)
                                    _sh.copy2(str(_ln),
                                              str(_dd / "lines.txt"))
                            else:
                                if not (_droot / _q.name).exists():
                                    _sh.copy2(str(_q), str(_droot / _q.name))
                        except Exception:  # noqa: BLE001
                            continue
                except Exception:  # noqa: BLE001
                    continue
        for p, size, reason in plan:
            label = f"{p.name} ({size // 1048576}MB, {reason})"
            if reason.startswith("archive:"):
                if not _d_ok:
                    actions.append(f"KEPT {label} (archive folder unreachable, can't archive)")
                    continue
                if dry_run:
                    actions.append(f"archive {label} -> {_dlabel}")
                    freed += size
                    continue
                try:
                    dest = _droot / p.name
                    if not dest.exists():
                        _sh.copy2(str(p), str(dest))
                    p.unlink(missing_ok=True)
                    actions.append("archived " + label + " -> " + _dlabel)
                    freed += size
                except Exception as e:  # noqa: BLE001
                    actions.append(f"SKIPPED {p.name} ({e})")
                continue
            if dry_run:
                actions.append(label)
                freed += size
                continue
            try:
                if p.is_dir():
                    _sh.rmtree(p, ignore_errors=True)
                else:
                    p.unlink(missing_ok=True)
                actions.append("deleted " + label)
                freed += size
            except Exception as e:  # noqa: BLE001
                actions.append(f"SKIPPED {p.name} ({e})")
        return freed, actions
    except Exception as e:  # noqa: BLE001
        return 0, [f"janitor crashed: {e}"]


def print_report() -> bool:
    print("\n--- SYSTEM HEALTH CHECK ---")
    results = run_all()
    for name, ok, detail in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {name}: {detail}")
    fatal = [n for n, ok, _ in results if not ok and n != "youtube upload"]
    if fatal:
        print(f"\n{len(fatal)} blocking issue(s). Fix above before rendering.\n")
        return False
    print("\nReady to render.\n")
    return True


if __name__ == "__main__":
    sys.exit(0 if print_report() else 1)
