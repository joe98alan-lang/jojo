import asyncio
import json
import os
import re
from proc import run as _run
import sys
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from content_gen import ContentGenerator, BRAND_HANDLE
from tts_engine import generate_audio_with_background
from image_engine import VideoSourcingSystem
from video_engine import create_video
from sound_engine import SoundEngine
from upload_engine import get_authenticated_service, upload_video

BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)  # guarantee relative paths resolve even if launched elsewhere
try:
    # Emoji/GUI-safe console: never let a fancy character kill a run on print.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass
try:
    from proc import silence_popups, reap_stale_workers
    silence_popups()  # failed child processes log+retry instead of OS popups
    try:
        from proc import silence_consoles
        silence_consoles()  # libraries (moviepy/ffmpeg) pop cmd windows per cut
    except Exception:  # noqa: BLE001
        pass
    _reaped = reap_stale_workers()
    if _reaped:
        print(f"Cleaned up {_reaped} stale render process(es).")
    # Conservative resource mode: CPU/memory caps, batch limit.
    try:
        from proc import conservative_mode, batch_slicer
        _cons = conservative_mode()
        print(f"Conservative mode: CPU={_cons.get('cpu_mode', 'unavailable')} "
              f"MEM={_cons.get('mem_mode', 'unavailable')}"
              f"({_cons['mem_mb']}MB) batch≤{_cons['batch_limit']}")
    except Exception:  # noqa: BLE001
        pass
except Exception:  # noqa: BLE001
    pass
ASSETS_DIR = BASE_DIR / "assets"
OUTPUT_DIR = BASE_DIR / "output"
try:
    # MEGA-C lane select: JOJO_CHANNEL=chan2 reroutes every OUTPUT_DIR
    # ledger (uploads, titles, lines, sidecars, gate files) into that
    # channel's namespace. Default main is byte-identical to before.
    import os as _osC
    _chan = (_osC.getenv("JOJO_CHANNEL", "") or "").strip()
    if _chan and _chan != "main":
        from channels import channel_dir as _cdir
        OUTPUT_DIR = Path(_cdir(_chan))
except Exception as _e:  # noqa: BLE001
    # Reroute failed: render lands in main. Loud — a chan2 video in the
    # main ledger/namespace is a mis-ship, not a default.
    print(f"WARNING: JOJO_CHANNEL reroute failed ({_e}) — using main.")
AUDIO_DIR = ASSETS_DIR / "audio"
VIDEOS_DIR = ASSETS_DIR / "videos"

for d in [ASSETS_DIR, OUTPUT_DIR, AUDIO_DIR, VIDEOS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def _state_root(default: Path) -> Path:
    """The folder one family of live state files lives in.

    JOJO_STATE_DIR is the one sandbox pointer the house already uses -- health,
    error_budget, objective, reels, proc, script_ai and upload_engine all honour
    it. The park pile and the ship stamp did not. Measured 2026-12-15:
    test_views_objective set the sandbox, ran an upload hand over a fake path,
    and left output/.parked/crew.json among the owner's real parks, where the
    morning sweep and --retry-parked read a video that never existed. Ship state
    leaks the same way and worse: park_upload stamps status="parked" into
    output/.last_ship.json, and a test can therefore overwrite the record of
    what the channel really shipped last -- the file --retry-parked, the health
    stamp and ship_exit_code all read. run_tests.py sets this variable for every
    suite it runs, so any hand that fails on an unreachable channel poisons the
    owner's day while the machine believes it sandboxed the test.
    Unset -- every real run, every cron, every channel copy -- and each caller
    gets exactly the directory it has always used. Reading and writing move
    together, so a sandboxed run neither pollutes the real state nor reads
    itself out of it.
    """
    _sbx = (os.environ.get("JOJO_STATE_DIR", "") or "").strip()
    return Path(_sbx).expanduser() if _sbx else default


def _park_dir() -> Path:
    """Where script parks and quarantined uploads live. See _state_root."""
    return _state_root(OUTPUT_DIR) / ".parked"


def _ship_state_path() -> Path:
    """Where the last delivery decision is recorded. See _state_root.

    Defaults to the repository's own output folder rather than OUTPUT_DIR: a
    channel reroute moves media, and the single ship stamp must stay one record
    the owner can read no matter which channel ran last.
    """
    return _state_root(BASE_DIR / "output") / ".last_ship.json"

def sanitize_filename(text: str) -> str:
    return "".join(c if c.isalnum() or c in " _-" else "_" for c in text).strip().replace(" ", "_")[:80]


def _archive_dir() -> str:
    """Configurable finals archive. The rule lives in safe_state.archive_dir()
    so the janitor and the analytics join cannot drift to a different folder.
    Never raises."""
    try:
        from safe_state import archive_dir
        return str(archive_dir())
    except Exception:  # noqa: BLE001
        return str(OUTPUT_DIR / "_finished_videos")


def _archive_finished_video(final_output, title: str, topic: str) -> None:
    """Copy a finished video into its own labeled folder in the archive.

    Folder: <archive>/NN_Title/ with the mp4 (titled), thumbnail and
    info.txt. Numbering = browsing order, title = no mixups.
    Unreachable archive or any error -> skip with a warning, never break the
    pipeline.
    """
    try:
        dest_root = Path(_archive_dir())
    except Exception:  # noqa: BLE001
        dest_root = Path.home() / "JOJO Finished Videos"
    try:
        dest_root.mkdir(parents=True, exist_ok=True)
        existing = sorted(p for p in dest_root.iterdir() if p.is_dir())
        num = len(existing) + 1
        safe_title = sanitize_filename(title or Path(str(final_output)).stem)[:60]
        folder = dest_root / f"{num:02d}_{safe_title}"
        folder.mkdir(exist_ok=True)
        import shutil as _sh
        _sh.copy2(str(final_output), str(folder / f"{safe_title}.mp4"))
        # The cuts sidecar IS the memory: it holds the 8 spoken lines, and
        # analytics_engine joins a video's retention curve back to them by
        # run id. It used to archive the title only, so once output/ was
        # cleaned every outcome row lost its script -- proven: all 64
        # uploaded videos now read script_match="none" and the learning
        # loop has nothing to learn from.
        _stem = Path(str(final_output)).stem
        # The sidecar is named after the RUN, not the mixed file:
        # output/<run>_cuts.json sits beside output/<run>_final.mp4. Asking
        # for "<run>_final_cuts.json" found nothing, so the archived folder
        # held a video and no script and this whole memory stayed blind.
        _cuts = [_stem + "_cuts.json"]
        if _stem.endswith("_final"):
            _cuts.append(_stem[:-len("_final")] + "_cuts.json")
        # The thumbnail is named for the variant that won --
        # <run>_final_thumb_money.png, not <run>_final_thumb.png -- so the
        # fixed guess below matched nothing and every archived folder held a
        # video and a script but no picture (proven: render 16). Which
        # thumbnail a video shipped with is exactly what a click-through
        # curve needs, so glob for what is really there.
        _thumbs = []
        try:
            _thumbs = sorted(p.name for p in OUTPUT_DIR.glob(
                _stem + "_thumb*.png"))
        except Exception:  # noqa: BLE001
            pass
        for extra in (str(final_output) + ".meta.json",
                      *_cuts,
                      *_thumbs):
            try:
                from pathlib import Path as _P
                src = _P(extra)
                if not src.is_absolute():
                    src = OUTPUT_DIR / src.name
                if src.exists():
                    _sh.copy2(str(src), str(folder / src.name))
            except Exception:  # noqa: BLE001
                pass
        try:
            size_mb = Path(str(final_output)).stat().st_size // 1048576
        except Exception:  # noqa: BLE001
            size_mb = -1
        (folder / "info.txt").write_text(
            f"Title: {title}\nTopic: {topic}\n"
            f"File: {Path(str(final_output)).name}\nSize MB: {size_mb}\n",
            encoding="utf-8")
        print(f"   Archived to: {folder}")
    except Exception as _e:  # noqa: BLE001
        # Archive backup skipped: the only copy lives in output/. Loud so
        # "safe" is never assumed from a missing folder.
        print(f"   WARNING: archive backup skipped ({_e}) — only copy is in output/.")

def get_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def _probe_duration(path: str) -> float:
    try:
        r = _run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            timeout=20)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


# Mirrors upload_engine.MIN_UPLOAD_BYTES and controller_qt.MIN_VIDEO_BYTES: one
# measured fact (the smallest file this machine has ever shipped is 1.07 MB, a
# normal short is 3-6 MB), three doors, because the copy that lands on disk,
# the number on the screen and the byte the API is handed must not be allowed
# to disagree about whether a video exists.
MIN_SHIP_BYTES = 1024 * 1024


def _stub_bytes(path) -> bool:
    """True when the bytes on disk cannot hold a video. No helper binary, so
    the sweep can ask it about every queued row and it still answers on a
    machine where ffprobe is missing. A file that is not there is a stub."""
    try:
        return os.path.getsize(str(path or "")) < MIN_SHIP_BYTES
    except OSError:
        return True


def _unwatchable(path) -> str:
    """Why this file is not a video, or "" when a person could watch it.

    The byte door never needs a helper binary, so a 0-byte mux is caught even
    on a machine where ffprobe is missing. The length door runs only when
    ffprobe actually answers: a probe that cannot run is a blind spot and is
    filed as one, never read as a verdict.
    """
    try:
        _sz = os.path.getsize(str(path or ""))
    except OSError:
        return f"{path} is not on disk"
    if _sz < MIN_SHIP_BYTES:
        return f"{os.path.basename(str(path))} holds {_sz} bytes"
    try:
        _r = _run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            timeout=20)
    except FileNotFoundError as _e:  # noqa: PERF203
        # The tool is missing: no verdict is available, which is a blind spot
        # and never a pass. The byte door above still ran.
        _note_dark("merge-probe", f"ffprobe is not installed ({_e})")
        return ""
    except Exception as _e:  # noqa: BLE001
        _note_dark("merge-probe", f"ffprobe could not run ({_e})")
        return ""
    if getattr(_r, "returncode", 1) != 0:
        # ffprobe ran and refused the container. That is a verdict, not a
        # blind spot: a mux that died mid-write leaves exactly this answer --
        # "Invalid data found when processing input" -- behind bytes that look
        # like a file to anything counting them.
        return (f"{os.path.basename(str(path))} is not a readable container "
                f"({str(getattr(_r, 'stderr', '')).strip()[:70] or 'ffprobe refused it'})")
    try:
        _d = float(str(getattr(_r, "stdout", "") or "").strip())
    except (TypeError, ValueError):
        _note_dark("merge-probe", "ffprobe answered with no length")
        return ""
    if _d < 1.0:
        return f"{os.path.basename(str(path))} reads {_d:.2f}s of picture"
    return ""


def _note_dark(name: str, why) -> None:
    """A script-stage check that could not run (B54). NOTE: the click carries
    on -- these doors sit before the money is spent and the merge gate reads
    the same script again -- but the blind spot is filed, so a green run
    cannot quietly mean "half the judges never showed up". Never raises."""
    try:
        from safe_state import guard_unknown as _gu
        _gu(str(name)[:60], "note", str(why)[:160], default=True)
    except Exception:  # noqa: BLE001
        pass


def load_used_titles() -> list:
    """Every title this studio has ever shipped (persistent across runs)."""
    from safe_state import read_json
    data = read_json(str(OUTPUT_DIR / ".used_titles.json"), [])
    return data if isinstance(data, list) else []


def load_uploads() -> list:
    """Every successful YouTube upload (feeds the realtime counter)."""
    from safe_state import read_json
    data = read_json(str(OUTPUT_DIR / ".uploads.json"), [])
    return data if isinstance(data, list) else []


#: The ship throttle, in one place. Written 2026-12-16 because the cap's own
#: comment promised "Owner raises the number, never the code" while the number
#: was typed twice as a literal 6, so the only way to raise it was to edit the
#: spine at 11pm. Read from the environment, then .env, never from a guess: an
#: unreadable value returns the default rather than an unchecked channel.
BURST_CAP_DEFAULT = 6

#: How long a ship order stays an instruction. Measured 2026-12-17 at 05:06: a
#: queue drain fired SIX rows that had been sitting queued since October and
#: November and put FOUR of them public -- files no door on today's spine would
#: sign (tags empty, footage bound to lines they do not show, a script that
#: narrated the runtime of the film it read). A queued row is a note written on
#: an older day; the doors that would refuse that file today have to run again
#: before the network is touched, and an order nobody re-issued has no right to
#: an upload slot.
SHIP_ROW_MAX_AGE_H = 12
# The void pile is worked, not kept. Chosen owner law 2026-12-18: "ship IG,
# never void YT quietly" -- so a film the MACHINE voided gets its bytes
# re-read on a later sweep (VOID_REEARN_AFTER_H) and stops being a void when
# the defect is gone, and after VOID_REEARN_TRIES honest refusals it is
# abandoned out loud instead of sitting in the queue forever. A void HE
# signed is never re-earned by the machine: only his word puts such a film
# back on the lane.
VOID_REEARN_AFTER_H = 6
VOID_REEARN_TRIES = 3
# Voids signed by a human reading frames, not by arithmetic at the door.
OWNER_VOID_STATUSES = ("voided-visual", "voided-promise")


def _row_fit_now(row: dict) -> tuple:
    """(ok, why) -- re-read one queued order against the bytes on disk TODAY.

    Returns why the row must not fire. Called from fire_ship_queue for every
    row, so an order that aged, lost its gate receipt, lost its file, or was
    cut from footage that can only air as a crawl is stopped at the door that
    can still stop it. Never raises: an unreadable row is refused, not shipped
    on faith.
    """
    try:
        import datetime as _dtR
        import json as _jsR
        _fp = str(row.get("file", "") or "")
        _pa = str(row.get("publish_at", "") or "").strip()
        if _pa:
            try:
                if _dtR.datetime.fromisoformat(_pa) > _dtR.datetime.now():
                    pass  # a scheduled release is an instruction with a date
                else:
                    _pa = ""
            except Exception:  # noqa: BLE001
                _pa = ""
        if not _pa:
            _ord = str(row.get("ordered_at", "") or "")
            try:
                _age = (_dtR.datetime.now()
                        - _dtR.datetime.fromisoformat(_ord)).total_seconds() / 3600.0
            except Exception:  # noqa: BLE001
                return False, "the order carries no readable ordered_at"
            if _age > SHIP_ROW_MAX_AGE_H:
                return False, (f"the order is {int(_age)}h old (cap "
                               f"{SHIP_ROW_MAX_AGE_H}h) -- nobody re-issued it")
        if not os.path.isfile(_fp):
            return False, f"the file is not on disk ({_fp[-46:] or '?'})"
        _gp = (_fp[:-len(".mp4")] + ".gate.json"
               if _fp.endswith(".mp4") else "")
        try:
            _gd = _jsR.loads(open(_gp, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            return False, "no gate receipt for these bytes"
        if str(_gd.get("verdict", "")) != "PASS":
            return False, (f"gate says {str(_gd.get('verdict', '?')) or 'nothing'}")
        if _gd.get("fatal"):
            return False, f"gate fatal: {','.join(map(str, _gd['fatal']))[:70]}"
        if not [t for t in (row.get("tags") or []) if str(t).strip()]:
            return False, ("the order carries no search vocabulary "
                           "(tags empty)")
        # The crawl law, re-read at the door: a cut whose source window is
        # shorter than half the seconds it must fill is a held frame, not a
        # demonstration. Measured 2026-12-17 on the water-bottle final: line 3
        # bound 0.55s of footage to a 6.41s sentence (0.09x).
        _stem = os.path.splitext(os.path.basename(_fp))[0]
        _stem = _stem[:-len("_final")] if _stem.endswith("_final") else _stem
        _cp = os.path.join(os.path.dirname(_fp), _stem + "_cuts.json")
        if os.path.isfile(_cp):
            try:
                _cd = _jsR.loads(open(_cp, encoding="utf-8").read()) or {}
            except Exception:  # noqa: BLE001
                _cd = {}
            _crawling = []
            for _c in (_cd.get("cuts") or []):
                try:
                    _w = float(_c.get("source_end", 0)) - float(
                        _c.get("source_start", 0))
                    _d = float(_c.get("dur", 0))
                except Exception:  # noqa: BLE001
                    continue
                if _w > 0 and _d > 0 and (_w / _d) < 0.5:
                    _crawling.append(f"line {_c.get('line', '?')}: "
                                     f"{_w:.2f}s of shot over {_d:.2f}s")
            if _crawling:
                return False, ("footage would crawl below 0.5x -- "
                               + "; ".join(_crawling[:3]))
        return True, ""
    except Exception as _eR:  # noqa: BLE001
        return False, f"the order could not be re-read ({_eR})"


def burst_cap() -> int:
    """How many ships a rolling 24h window allows (owner-set, default 6).

    A junk value is not an instruction, so it falls back. Clamped 1-24: zero
    would ground every ship, and a big number stops being a spam guard.
    Never raises."""
    try:
        raw = str(os.getenv("JOJO_BURST_CAP", "") or "").strip()
        if not raw:
            try:
                from dotenv import dotenv_values
                raw = str((dotenv_values(str(BASE_DIR / ".env"))
                           or {}).get("JOJO_BURST_CAP", "") or "").strip()
            except Exception:  # noqa: BLE001
                raw = ""
        n = int(raw) if raw else BURST_CAP_DEFAULT
        return max(1, min(24, n))
    except Exception:  # noqa: BLE001
        return BURST_CAP_DEFAULT


def load_youtube_titles() -> list:
    """Titles actually shipped PUBLIC to the YouTube channel (uploads
    ledger). THE twin gate: local-only renders never block a re-run —
    only the channel does. PRIVATE uploads don't count (owner law:
    twins are what the audience saw; a private video is a draft with
    an ID, and blocking its re-render strands inventory). Rows without
    a privacy mark predate the private-default law and count as public.
    FLANK lawful erasure: rows flagged deleted (gone from the channel)
    release their titles. Never raises."""
    try:
        _out = []
        for e in load_uploads():
            _t = str(e.get("title") or "").strip()
            if not _t or e.get("deleted"):
                continue
            if "private" in str(e.get("privacy", "") or "").lower():
                continue
            _out.append(_t)
        return _out
    except Exception:  # noqa: BLE001
        return []


def is_shipped_to_youtube(topic: str) -> str:
    """Uploaded title this topic duplicates, or ''. File-level reruns
    count only when their content aired (meta title twins an upload).
    Never raises."""
    try:
        from content_gen import topic_twins
        _yt = load_youtube_titles()
        _hit = topic_twins(topic, _yt) or ""
        if _hit:
            return _hit
        try:
            from director import _topic_shipped_file as _sf
        except Exception:  # noqa: BLE001
            return ""
        _f = _sf(topic)
        if not _f:
            return ""
        try:
            import json as _js
            _meta = OUTPUT_DIR / f"{_f}.meta.json"
            if _meta.exists():
                _mt = (_js.loads(_meta.read_text(
                    encoding="utf-8")) or {}).get("title", "")
                return topic_twins(_mt, _yt) or ""
        except Exception:  # noqa: BLE001
            pass
        return ""
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------------------
# B55: the publish outbox lives in outbox.py.
#
# Six doors upload -- the CLI direct ship, the queue, the crew, the Tk app,
# the Qt controller and the late-upload button -- and every one of them calls
# upload_engine.upload_video. The refusal therefore lives at that chokepoint,
# which cannot import main (main imports it). outbox.py imports neither, so
# there is ONE implementation of the publish identity and all six doors obey
# it. The names below stay bound here because the CLI and the direct-ship
# path call them; `--outbox` is the reconciliation door.
# ---------------------------------------------------------------------------
from outbox import publish_key, outbox_state, print_outbox  # noqa: E402


def stamp_ship_sidecar(file_path: str, status: str, video_id: str = "",
                       reason: str = "") -> bool:
    """Write what happened to this file onto the file's own record.

    Measured 2026-12-16: the queue fired xiBT0-j8Br8, .uploads.json said public,
    and the mp4's sidecar still read {"status": "queued", "video_id": ""} --
    because only the direct render path stamped it. The phone console, the
    archive and the next re-upload all read that sidecar, so a video the channel
    already showed was filed as one that never left the shop. Stamped from the
    ship doors instead of from one of them. Never raises; False means the record
    stayed as it was.

    `reason` is for the states that have no video id and need explaining: a void
    or an abandonment. Without it the film's own record names the state but not
    the fault, and the owner has to open the queue file to learn either.
    """
    try:
        _mp = str(file_path or "") + ".meta.json"
        if not os.path.isfile(_mp):
            return False
        with open(_mp, encoding="utf-8") as _fh:
            _md = json.load(_fh)
        if not isinstance(_md, dict):
            return False
        _rec = {"status": str(status or ""), "video_id": str(video_id or "")}
        if str(reason or "").strip():
            _rec["reason"] = str(reason).strip()[:900]
        _md["upload"] = _rec
        with open(_mp, "w", encoding="utf-8") as _fw:
            json.dump(_md, _fw, indent=2)
        return True
    except Exception:  # noqa: BLE001
        return False


def _record_upload(video_id: str, title: str, file: str = ""):
    try:
        import datetime as _dt
        from safe_state import write_json
        # Ledger integrity: an empty id is a lost video (proven: the HI
        # lane shipped but recorded id-less). Refuse + receipt, never a
        # ghost row the joins can't see.
        if not str(video_id or "").strip():
            try:
                from failreceipt import emit as _emitR
                _emitR("upload-ledger",
                       f"empty video id refused for '{str(title)[:50]}'",
                       "id patched from channel", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
            return
        # MEASURE-2 run_id tagging: every row carries its run. Eyeball
        # forensics end; joins match by id, twins by title.
        _run = ""
        try:
            _stem = os.path.splitext(os.path.basename(
                str(file or "")))[0]
            if _stem.endswith("_final"):
                _stem = _stem[:-len("_final")]
            _run = _stem
        except Exception:  # noqa: BLE001
            pass
        done = load_uploads()
        if all(e.get("id") != video_id for e in done):
            # Privacy stamp at record time: the twin law counts PUBLIC
            # only, and it reads this mark. One status lookup (1 unit);
            # failure omits the key (grandfathered public, pivot rescues
            # any false block downstream — never the reverse).
            _priv = ""
            try:
                from upload_engine import get_authenticated_service as _gasP
                _ytP = _gasP()
                _its = _ytP.videos().list(
                    part="status", id=str(video_id)).execute().get(
                        "items", [])
                if _its:
                    _priv = str((_its[0].get("status", {}) or {}).get(
                        "privacyStatus", "")) or ""
            except Exception:  # noqa: BLE001
                pass
            done.append({"id": video_id, "title": title,
                         "time": _dt.datetime.now().isoformat(
                             timespec="minutes"),
                         "run_id": _run,
                         "file": os.path.basename(str(file or ""))} |
                        ({"privacy": _priv} if _priv else {}))
            write_json(str(OUTPUT_DIR / ".uploads.json"), done[-500:])
            # The video's own record follows the ledger, from the one door every
            # ship path passes through (see stamp_ship_sidecar).
            stamp_ship_sidecar(file, "shipped", video_id)
            # B51 (law A9): the video is now on YouTube, so whatever it said
            # -- "drop your number below, I read everything", "comment PLAN
            # and I will send the list" -- is a debt the channel owes in
            # front of viewers. Banked here, at the one door every ship path
            # passes through, and read back by --promises. The machine does
            # NOT answer the comment: it writes the IOU where he can see it.
            try:
                _prows = promise_note_ship(video_id, title, file)
                if _prows:
                    print(f"   Promise ledger: {len(_prows)} debt(s) banked "
                          f"for this video "
                          f"({', '.join(sorted({str(r['kind']) for r in _prows}))})"
                          f" -- python main.py --promises")
            except Exception as _eP0:  # noqa: BLE001
                print(f"   Promise ledger skipped "
                      f"({_eP0.__class__.__name__}: {str(_eP0)[:60]})")
            # The variety clock is stamped from the ONE door every ship path
            # passes through. Measured 2026-12-16: the crew uploaded
            # GkS8I6yBRIA, .last_ship.json said "shipped", and the served log
            # still read "delivered": false -- the stamp sat on two call sites
            # this path never reaches, so the shelf could hand the same subject
            # back the next night and a finished video looked like a promise.
            # The subject comes from the sidecar because the shipped TITLE is a
            # different sentence ("How do 33 million people earn money online
            # from home?" was the topic "Earn Money Online : 2 New Methods");
            # the title is the fallback when no sidecar survived.
            try:
                from director import mark_delivered as _mkD0, served_state as _ssD0
                _subjD = ""
                _mpD = str(file or "") + ".meta.json"
                if os.path.isfile(_mpD):
                    with open(_mpD, encoding="utf-8") as _fmD:
                        _subjD = str((json.load(_fmD) or {}).get("topic") or "")
                _subjD = _subjD or str(title or "")
                _mkD0(_subjD, video_id)
                # Read it back: mark_delivered swallows its own failures, so a
                # printed success would be a claim the clock never made.
                if (_ssD0(_subjD) or {}).get("delivered"):
                    print(f"   Variety clock: '{_subjD[:44]}' is DELIVERED -- "
                          "its subject holds the variety window now.")
                else:
                    print(f"   *** variety clock refused the delivery stamp for "
                          f"{video_id} ('{_subjD[:40]}'): the clock is dark, "
                          "and the shelf may offer this subject again ***")
            except Exception as _eD0:  # noqa: BLE001
                print(f"   *** variety clock NOT stamped for {video_id} "
                      f"({_eD0.__class__.__name__}: {str(_eD0)[:60]}) ***")
            # Fresh outcome on the channel: open the student's training
            # window. The loop wakes early, reforges with the new row,
            # and studies while the next render queues. Never raises.
            try:
                (OUTPUT_DIR / ".forge" / "train_due").write_text(
                    video_id, encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        from safe_state import log_error
        log_error("record_upload", e)


# D-10 owner order A (PARK): an upload failure parks the finished video
# with everything a retry needs, screams a banner that schedulers and
# phones cannot miss, and files a uniform receipt. The old sin was one
# printed line + PIPELINE COMPLETE. Never again.
LAST_SHIP_VERSION = 1
LAST_SHIP = {"v": LAST_SHIP_VERSION, "status": "", "park": "", "video_id": ""}
LAST_PROVENANCE = {"script": "unknown"}
LAST_HOOK_LAB = {"winner": "", "file": ""}
def _load_ship_state(path) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as e:  # noqa: BLE001
        print(f"SHIP STATE UNREADABLE: {path} preserved ({e}).")
        return {}
    if (not isinstance(data, dict)
            or data.get("v", LAST_SHIP_VERSION) != LAST_SHIP_VERSION):
        return {}
    return {k: str(data[k]) for k in ("status", "park", "video_id")
            if data.get(k)}


try:
    # Disk LAST_SHIP: the twin/ship truth survives restarts. Legacy rows
    # without a version are read once and upgraded on the next save.
    LAST_SHIP.update(_load_ship_state(_ship_state_path()))
except Exception:  # noqa: BLE001
    pass


def _set_ship(**kw) -> bool:
    global LAST_SHIP
    previous = dict(LAST_SHIP)
    candidate = {**previous, **kw, "v": LAST_SHIP_VERSION}
    try:
        from safe_state import modify_json
        path = _ship_state_path()

        def _merge(current):
            if (not isinstance(current, dict)
                    or current.get("v", LAST_SHIP_VERSION) != LAST_SHIP_VERSION):
                return current
            return {**current, **candidate}

        modify_json(str(path), candidate, _merge)
        saved = _load_ship_state(path)
        if all(saved.get(k, "") == str(candidate.get(k, ""))
               for k in ("status", "park", "video_id")):
            LAST_SHIP.clear()
            LAST_SHIP.update(saved)
            LAST_SHIP["v"] = LAST_SHIP_VERSION
            return True
    except Exception as e:  # noqa: BLE001
        print(f"SHIP STATE NOT SAVED: {e}")
    LAST_SHIP.clear()
    LAST_SHIP.update(previous)
    print("SHIP STATE NOT SAVED: last complete decision preserved; "
          "damaged or future-version history was not overwritten.")
    return False


def _ship_queue_path() -> str:
    return str(OUTPUT_DIR / ".ship_queue.jsonl")


# KEEPERS #12: series run context (set by --series / series paths,
# read by enqueue_ship). Not memory — flags on every run.
SERIES_CTX: dict = {}


def grandfather_ok(final_path: str, title: str) -> tuple:
    """Grandfather probation: a re-air (title twins a shipped upload)
    needs a rematch-PASS gate file FOR THIS FILE. Gate-FAIL never re-airs
    anywhere. Returns (ok, reason)."""
    try:
        from content_gen import topic_twins as _tw
    except Exception:  # noqa: BLE001
        return (True, "twins unavailable")
    try:
        # MEASURE-2 self-match excluded by file: the candidate's own
        # ledger row (same bytes, re-checked) is itself, not a twin.
        # PUBLIC only (owner law, same as load_youtube_titles): a private
        # upload never aired, so re-airing its topic needs no rematch —
        # rows without a privacy mark predate the law and count as public.
        _self_base = os.path.basename(str(final_path or ""))
        shipped = [str(u.get("title", "")) for u in load_uploads() or []
                   if os.path.basename(str(u.get("file", ""))) !=
                   _self_base or not _self_base
                   if "private" not in str(u.get("privacy", "") or "")
                   .lower()]
        if not _tw(title or "", [s for s in shipped if s]):
            return (True, "not a re-air")
        # J-2: undated ghosts hold their re-air. A twin of an
        # unknown-date row needs rematch PASS (same proof as G-2).
        try:
            from content_gen import topic_core as _tcG
            _core = _tcG(title or "")
            _rel = False
            try:
                _rm = json.loads(open(
                    str(OUTPUT_DIR / ".rematch.json"),
                    encoding="utf-8").read()) or {}
                for _t, _v in ((_rm.get("results", {}) or {}).items()):
                    try:
                        if _core and _tcG(str(_t)) == _core and str(
                                _v).upper() == "PASS":
                            _rel = True
                            break
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            if not _rel:
                for _u in load_uploads() or []:
                    try:
                        if not _u.get("reair_hold"):
                            continue
                        if _core and _tcG(str(_u.get("title", ""))) == _core:
                            return (False, "ghost HOLD: undated original "
                                           "needs rematch PASS")
                    except Exception:  # noqa: BLE001
                        continue
        except Exception:  # noqa: BLE001
            pass
        # HI edition exemption: a _hi dub with its handshake proof on
        # file is a new edition, not a re-air (CLOSERS #4 lane).
        try:
            _fp = str(final_path or "")
            if "_hi" in os.path.basename(_fp):
                _hl = os.path.splitext(_fp)[0] + ".hi_lane.json"
                if os.path.exists(_hl):
                    _hd = json.loads(open(_hl, encoding="utf-8").read()) or {}
                    if _hd.get("handshake_ok"):
                        return (True, "HI edition, twin-exempt")
        except Exception:  # noqa: BLE001
            pass
        gp = str(final_path or "")
        if gp.endswith("_final.mp4"):
            gp = gp[:-len("_final.mp4")] + ".gate.json"
        else:
            gp = os.path.splitext(gp)[0] + ".gate.json" if gp else ""
        if gp and os.path.exists(gp):
            try:
                gd = json.loads(open(gp, encoding="utf-8").read()) or {}
                if str(gd.get("verdict", "")) == "PASS":
                    return (True, "rematch PASS on file")
            except Exception:  # noqa: BLE001
                pass
        return (False, "re-air without rematch PASS")
    except Exception as e:  # noqa: BLE001
        return (False, f"grandfather check failed: {e}")


@contextmanager
def _ship_queue_locked():
    from safe_state import _file_locked, _lock_for
    _path = _ship_queue_path()
    _thread_lock = _lock_for(_path)
    _thread_lock.acquire()
    try:
        with _file_locked(_path, timeout_s=5.0) as _held:
            if not _held:
                raise TimeoutError("ship queue is locked by another process")
            yield
    finally:
        _thread_lock.release()


def _ship_queue_read_unlocked() -> list:
    import json as _jsQ
    _p = _ship_queue_path()
    if not os.path.exists(_p):
        return []
    _rows = []
    with open(_p, encoding="utf-8") as _f:
        for _number, _line in enumerate(_f, 1):
            if not _line.strip():
                continue
            _row = _jsQ.loads(_line)
            if not isinstance(_row, dict):
                raise ValueError(f"ship queue line {_number} is not an order")
            _rows.append(_row)
    return _rows


def _ship_queue_write_unlocked(rows: list) -> None:
    import tempfile as _tmpQ
    _path = _ship_queue_path()
    _fd, _temporary = _tmpQ.mkstemp(
        dir=os.path.dirname(_path), prefix=".ship_queue-", suffix=".tmp")
    try:
        with os.fdopen(_fd, "w", encoding="utf-8") as _f:
            for _row in rows:
                _f.write(json.dumps(_row) + "\n")
            _f.flush()
            os.fsync(_f.fileno())
        os.replace(_temporary, _path)
    finally:
        if os.path.exists(_temporary):
            os.remove(_temporary)


def _ship_queue_read() -> list:
    try:
        with _ship_queue_locked():
            return _ship_queue_read_unlocked()
    except Exception:  # noqa: BLE001
        return []


def _ship_queue_write(rows: list) -> bool:
    """Atomically replace the queue under its cross-process lock."""
    try:
        with _ship_queue_locked():
            _ship_queue_write_unlocked(rows)
        return True
    except Exception as _e:  # noqa: BLE001
        print(f"   *** ship queue write FAILED ({type(_e).__name__}) -- "
              "queue evidence was not updated. ***")
        return False


def _ship_queue_apply(updates: list, prune: bool = True) -> bool:
    """Merge this sweep's rows into the latest queue, never over a new order."""
    try:
        with _ship_queue_locked():
            _rows = _ship_queue_read_unlocked()
            _changes = {tuple(key): row for key, row in updates}
            _merged = []
            for _row in _rows:
                _key = (str(_row.get("ordered_at", "")),
                        str(_row.get("file", "")))
                _merged.append(_changes.pop(_key, _row))
            if prune:
                _merged = [_row for _row in _merged
                           if str(_row.get("status", "")) not in ("shipped", "gone")]
            _ship_queue_write_unlocked(_merged)
        return True
    except Exception as _e:  # noqa: BLE001
        print(f"   *** ship queue update FAILED ({type(_e).__name__}). ***")
        return False


def _enqueue_is_durable(row) -> bool:
    """A legacy/mock row without the new receipt fields remains acceptable;
    the real writer explicitly marks a refused append."""
    return bool(isinstance(row, dict) and row.get("status", "queued") == "queued"
                and row.get("durable", True) is not False)


def _ship_row_pending(row: dict) -> bool:
    """Whether this exact order is still queued on disk."""
    try:
        _qid = str((row or {}).get("ordered_at", ""))
        _file = str((row or {}).get("file", ""))
        return any(str(_r.get("ordered_at", "")) == _qid
                   and str(_r.get("file", "")) == _file
                   and str(_r.get("status", "")) == "queued"
                   for _r in _ship_queue_read())
    except Exception:  # noqa: BLE001
        return False


def _settle_ship_queue_row(row: dict, video_id: str = "") -> bool:
    """Mark one direct shipment settled without replacing concurrent orders."""
    try:
        _key = (str((row or {}).get("ordered_at", "")),
                str((row or {}).get("file", "")))
        return _ship_queue_apply([
            (_key, dict(row or {}, status="shipped",
                        video_id=str(video_id or "")))], prune=False)
    except Exception as _e:  # noqa: BLE001
        print(f"   *** ship queue settlement FAILED ({type(_e).__name__}). ***")
        return False


def _void_kind(row: dict) -> str:
    """Who decided this void: "owner" (his word, never auto-reversed) or
    "door" (arithmetic at the ship door, which the machine may re-earn).

    Rows written before this field existed are classified by their status
    word, because the words already carry the author: `voided-visual` and
    `voided-promise` were signed by a human watching frames, `voided-unfit`
    is only ever written by _row_fit_now.
    """
    _by = str((row or {}).get("voided_by") or "").strip().lower()
    if _by in ("owner", "door"):
        return _by
    return "owner" if str((row or {}).get("status") or "") in \
        OWNER_VOID_STATUSES else "door"


def _void_ship_row(row: dict, status: str, why: str, by: str = "door") -> bool:
    """Pull one film off the ship lane and leave three traces, not one.

    Measured 2026-12-18: a void wrote the queue line and nothing else. The
    film's own sidecar went on reading {"status": "queued", "video_id": ""} for
    a film nobody would ever upload -- five finals were in that state at once --
    the fail ledger filed it under "ship-queue" beside the quiet-hours notes,
    and the pile was invisible unless he pressed publish. So a void now says:
    the queue row (status + named reason + author + date), the file's own record
    (the same status, so no reader of the sidecar can be told it is "queued"),
    and a receipt under its own provider name, countable apart from notes.
    Caller writes the rows back; this mutates only the one row. Never raises.
    """
    import datetime as _dtV
    try:
        row["status"] = str(status or "voided-unfit")
        row["hold_reason"] = str(why or "")[:900]
        row["voided_at"] = _dtV.datetime.now().isoformat(timespec="seconds")
        row["voided_by"] = "owner" if by == "owner" else "door"
        row["re_earn"] = by != "owner"
        stamp_ship_sidecar(str(row.get("file") or ""), row["status"], "",
                           reason=row["hold_reason"])
        try:
            from failreceipt import emit as _emitV
            _emitV("ship-void",
                   f"{row['status']}: {str(row.get('title') or '')[:44]}",
                   ("waits for the owner's word" if row["voided_by"] == "owner"
                    else f"machine re-reads these bytes after "
                    f"{VOID_REEARN_AFTER_H}h"),
                   -1.0,
                   f"{os.path.basename(str(row.get('file') or ''))[:46]}"
                   f" :: {str(why or '')[:130]}")
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception:  # noqa: BLE001
        return False


def _re_earn_voids(rows: list) -> dict:
    """Work the void pile instead of keeping it. Called from a real sweep only.

    Instagram law is untouched: a film no platform may publish still cannot take
    the reel door (_reel_leg_block reads these same rows). What changes is the
    YouTube half of "never void quietly" -- a door void is a claim about the
    bytes as of that hour, so the bytes get re-read on a later sweep. Passing
    means the order is genuinely re-issued (a fresh ordered_at: the age cap is
    the point, an old order must not fire), and refusing means the count moves
    toward an honest end: after VOID_REEARN_TRIES refusals the row is abandoned
    out loud, with its reason, rather than resting in the file forever.

    An owner void is never touched here. Returns {"re_earned": [..],
    "abandoned": [..], "held": n} for the caller's receipt. Never raises.
    """
    import datetime as _dtW
    out = {"re_earned": [], "abandoned": [], "held": 0}
    try:
        _now = _dtW.datetime.now()
        for _r in rows:
            if not isinstance(_r, dict):
                continue
            _st = str(_r.get("status") or "")
            if not _st.startswith("voided"):
                continue
            if _void_kind(_r) == "owner":
                out["held"] += 1
                continue
            # The interval is measured from the last thing the machine DID with
            # this row: voided_at, or the most recent re-read. Rows written
            # before voided_at existed fall back to their order date, which is
            # why the re-read stamp is checked too -- otherwise every sweep in a
            # day spends a check and the "6 hours apart" law is a number in a
            # comment.
            _when = max(str(_r.get("voided_at") or ""),
                        str(_r.get("void_last_checked") or ""),
                        str(_r.get("ordered_at") or ""))
            try:
                _ageH = (_now - _dtW.datetime.fromisoformat(_when)
                         ).total_seconds() / 3600.0
            except Exception:  # noqa: BLE001
                _ageH = float(VOID_REEARN_AFTER_H)  # undated: work it now
            if _ageH < VOID_REEARN_AFTER_H:
                out["held"] += 1
                continue
            _title = str(_r.get("title") or "")[:44]
            # Re-issuing is what re-earning means: the fit door's age rule must
            # be asked about the order being written now, not the one voided.
            _ok, _why = _row_fit_now(dict(_r, ordered_at=_now.isoformat(
                timespec="seconds"), publish_at=""))
            if _ok:
                _r["status"] = "queued"
                _r["ordered_at"] = _now.isoformat(timespec="seconds")
                _r.pop("hold_reason", None)
                _r.pop("voided_at", None)
                _r["re_earned"] = int(_r.get("re_earned") or 0) + 1
                _r["re_earned_at"] = _r["ordered_at"]
                out["re_earned"].append(_title)
                print(f"   Ship queue RE-EARNED '{_title}' -- the bytes now "
                      "pass the door that voided them. Order re-issued.")
                try:
                    from failreceipt import emit as _emitW
                    _emitW("ship-void", f"re-earned: {_title}",
                           "order re-issued from current bytes", -1.0,
                           f"{os.path.basename(str(_r.get('file') or ''))[:46]}")
                except Exception:  # noqa: BLE001
                    pass
                continue
            _tries = int(_r.get("void_tries") or 0) + 1
            _r["void_tries"] = _tries
            _r["void_last_checked"] = _now.isoformat(timespec="seconds")
            _r["void_last_reason"] = str(_why or "")[:300]
            if _tries >= VOID_REEARN_TRIES:
                _r["status"] = "abandoned"
                _r["hold_reason"] = (f"abandoned after {_tries} re-reads: "
                                     f"{str(_why or '')[:260]}")
                stamp_ship_sidecar(str(_r.get("file") or ""), "abandoned", "",
                                   reason=_r["hold_reason"])
                out["abandoned"].append(_title)
                print(f"   Ship queue ABANDONED '{_title}' -- refused by the "
                      f"door {_tries} times. Last reason: {str(_why or '')[:90]}")
                try:
                    from failreceipt import emit as _emitA
                    _emitA("ship-void", f"abandoned: {_title}",
                           "file stays on disk; needs a re-cut, not a retry",
                           -1.0,
                           f"{os.path.basename(str(_r.get('file') or ''))[:46]}"
                           f" :: {str(_why or '')[:130]}")
                except Exception:  # noqa: BLE001
                    pass
            else:
                out["held"] += 1
    except Exception:  # noqa: BLE001
        pass
    return out


def _reconcile_void_sidecars(rows: list) -> int:
    """Tell each voided film's own record what the queue already knows.

    One-way repair, for the state the machine left behind before _void_ship_row
    existed: sidecars reading "queued" on films the queue voided. A queued
    record with no live order is the silent void -- every reader of that file
    (the phone console, the archive, the next re-upload) believes an upload is
    coming. Writes the queue's truth into the sidecar, never the reverse.
    Returns how many records were corrected. Never raises.
    """
    n = 0
    try:
        for _r in rows:
            if not isinstance(_r, dict):
                continue
            _st = str(_r.get("status") or "")
            if not (_st.startswith("voided") or _st == "abandoned"):
                continue
            _fp = str(_r.get("file") or "")
            if not _fp or not os.path.isfile(_fp + ".meta.json"):
                continue
            try:
                _md = json.loads(open(_fp + ".meta.json",
                                      encoding="utf-8").read()) or {}
            except Exception:  # noqa: BLE001
                continue
            _up = _md.get("upload") or {}
            if str(_up.get("status") or "") == _st:
                continue
            if str(_up.get("video_id") or "").strip():
                continue  # it really shipped; the queue word is the stale one
            if stamp_ship_sidecar(_fp, _st, "",
                                  reason=str(_r.get("hold_reason") or "")):
                n += 1
        if n:
            # The repair itself is said out loud: a silent fix is the same
            # disease with better manners.
            try:
                from failreceipt import emit as _emitN
                _emitN("ship-void", f"silent voids corrected: {n}",
                       "film records now match the queue; --voids names the pile",
                       -1.0, "upload.status was 'queued' with no live order")
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    return n


def work_void_pile() -> str:
    """The named door for the void pile: work it, name it, upload nothing.

    Read-mostly like --outbox: it re-earns the door voids whose bytes now pass,
    abandons the ones that refused three times, and corrects any film record
    still saying "queued" about a film that is not. It takes no render lock and
    makes no network call, so it is safe next to a running shift -- which is the
    point: a pile he can only inspect by pressing publish is not a pile he owns.
    """
    _rows = _ship_queue_read()
    _keys = {id(_r): (str(_r.get("ordered_at", "")),
                      str(_r.get("file", ""))) for _r in _rows
             if isinstance(_r, dict)}
    _res = _re_earn_voids(_rows)
    _res["records_corrected"] = _reconcile_void_sidecars(_rows)
    _ok = _ship_queue_apply([( _keys[id(_r)], _r) for _r in _rows
                             if id(_r) in _keys], prune=False)
    import collections as _clV
    _tally = _clV.Counter(str(_r.get("status") or "?") for _r in _rows
                          if isinstance(_r, dict))
    _out = ["THE YOUTUBE VOID PILE -- what is off the lane and why",
            "  rows on file: %d | %s" % (
                len(_rows), ", ".join(f"{k}={v}" for k, v in _tally.most_common())
                or "empty")]
    for _r in _rows:
        if not isinstance(_r, dict):
            continue
        _st = str(_r.get("status") or "")
        if not (_st.startswith("voided") or _st == "abandoned"):
            continue
        _why = str(_r.get("hold_reason") or _r.get("void_last_reason")
                   or "no reason was recorded")
        _out.append("  %-14s %-40s %s" % (
            _st, str(_r.get("title") or "")[:40],
            ("his call -- " if _void_kind(_r) == "owner" else "machine -- ")
            + _why[:120].replace("\n", " ")))
        _out.append("  %-14s %-40s %s" % (
            "", "state", "re-checks %s/%d, next one after %dh%s" % (
                _r.get("void_tries", 0), VOID_REEARN_TRIES, VOID_REEARN_AFTER_H,
                f" :: still refused: {str(_r.get('void_last_reason'))[:70]}"
                if _r.get("void_last_reason") else "")))
    _out.append("  re-earned this sweep: %s" % (
        ", ".join(_res["re_earned"]) or "none"))
    _out.append("  abandoned this sweep: %s" % (
        ", ".join(_res["abandoned"]) or "none"))
    _out.append("  film records corrected: %d" % _res["records_corrected"])
    _out.append("  queue write: %s" % ("on disk" if _ok else "FAILED -- "
                                       "the pile is unchanged on disk"))
    _out.append("  Instagram: unchanged law -- a film the queue voided is held "
                "from Reels too, and a film the queue never touched still posts "
                "the moment it goes public on Shorts.")
    return "\n".join(_out)


FAULT_WINDOW_H = 24.0


def fault_stats(hours: float = FAULT_WINDOW_H) -> dict:
    """The failure ledger answered in two numbers, then by name.

    Measured 2026-12-18: the owner's instrument held 2,000 rows of which 1,262
    were notes -- caption writes, quiet hours, footage bans, table stamps -- and
    the four script-door parks he actually had to read were 0.2% of what it
    printed. This reads the file the way a chart should: what broke, grouped by
    shape so the same death retried five times is one problem, with the newest
    row's own words and its own "do this instead". Notes are counted apart, and
    a note can never appear in `by`. Never raises.
    """
    import re as _rF
    try:
        import datetime as _dF
        import failreceipt as _frF
        _rows = _frF.load_all()
        _cut = (_dF.datetime.now()
                - _dF.timedelta(hours=max(0.5, float(hours)))
                ).isoformat(timespec="minutes")
        _t = _frF.tally(_rows)
        _by, _nby = {}, {}

        def _shape(_r):
            _p = str(_r.get("provider") or "?")[:24]
            _e = _rF.sub(r"\d+", "N", str(_r.get("error") or ""))[:88].strip()
            return _p, _e or "(no message)"

        def _words(_t):
            """The row's own sentence, with the payload dump taken out.

            Vendor SDKs file their error as a Python dict repr
            ("... {'error': {'code': N, 'message': 'This model is ...'}}"). The
            owner reads the message, so the braces go and the message stays.
            """
            _t = _rF.sub(r"\s+", " ", str(_t or "")).strip()
            if "{" in _t or "}" in _t:
                _m = (_rF.findall(r"'message':\s*'([^']+)'", _t)
                      or _rF.findall(r'"message":\s*"([^"]+)"', _t))
                _pre = _rF.sub(r"\{.*", "", _t).strip(" :,.")
                _t = _pre + ((" -- " + " / ".join(_m)) if _m else "")
                _t = _rF.sub(r"[{}]", "", _t)
            return _t[:160]

        for _r in _rows:
            if str(_r.get("ts") or "")[:16] < _cut:
                continue
            _k, _g = _shape(_r)
            _bank = _by if _frF.is_fault(_r) else _nby
            # Group by the scrubbed shape so the same death retried five times
            # is one line, but print the newest row's own words: on
            # 2026-12-18 the card showed "gemini-N.N-flash-lite: N UNAVAILABLE",
            # which the honesty walk rightly reads as a template nobody filled.
            _cur = _bank.get((_k, _g)) or {"provider": _k, "error": "",
                                           "shape": _g, "n": 0,
                                           "newest": "", "fix": ""}
            _cur["n"] += 1
            if str(_r.get("ts") or "") >= _cur["newest"]:
                _cur["newest"] = str(_r.get("ts") or "")[:16]
                _cur["fix"] = _words(_r.get("fallback"))[:90]
                _cur["error"] = _words(_r.get("error")) or "(no message)"
            _bank[(_k, _g)] = _cur
        _all_f = _frF.faults(_rows)
        return {"faults": len(_all_f), "notes": _t["notes"],
                "in_window": sum(v["n"] for v in _by.values()),
                "window_h": hours, "since": _cut,
                "by": sorted(_by.values(), key=lambda v: (-v["n"], v["provider"])),
                "note_shapes": sorted(_nby.values(),
                                      key=lambda v: (-v["n"], v["provider"]))}
    except Exception:  # noqa: BLE001
        return {"faults": 0, "notes": 0, "in_window": 0, "window_h": hours,
                "since": "", "by": [], "note_shapes": []}


def fault_report(hours: float = FAULT_WINDOW_H) -> str:
    """--faults: the named door. Reads the ledger, changes nothing."""
    try:
        _s = fault_stats(hours)
        _out = ["WHAT WENT WRONG -- last %dh, faults only"
                % int(_s.get("window_h") or hours)]
        _out.append("  faults on file: %d | notes filed apart: %d | "
                    "faults in this window: %d"
                    % (_s["faults"], _s["notes"], _s["in_window"]))
        if not _s["by"]:
            _out.append("  nothing broke in this window. The machine is quiet, "
                        "not healthy: this window has no ship in it either.")
        for _v in _s["by"][:9]:
            _out.append("  %dx %s -- %s" % (_v["n"], _v["provider"],
                                            _v["error"]))
            if _v.get("fix"):
                _out.append("        last %s :: do this instead: %s"
                            % (_v["newest"], _v["fix"]))
        if len(_s["by"]) > 9:
            _out.append("  +%d more fault shapes" % (len(_s["by"]) - 9))
        _ns = _s.get("note_shapes") or []
        if _ns:
            _out.append("  notes (happened, handled -- not failures): "
                        + ", ".join("%dx %s %s" % (v["n"], v["provider"],
                                                   v["error"][:40])
                                    for v in _ns[:5]))
        _out.append("  Nothing here rendered, shipped, published or moved.")
        return "\n".join(_out)
    except Exception as _e:  # noqa: BLE001
        return "fault report failed honestly: %s" % _e


def _park_status(parked, media=None) -> str:
    """What the ship state calls a park, in the fact it actually states.

    A park WITH a file on disk and a park that never rendered are different
    problems with different owners: the first belongs to `--retry-parked` (the
    upload leg), the second to the writer. They used to share the label
    "parked_script", and Autopilot read that label as "no media exists", spent
    a second crew render on the topic, and lost the finished 40-second video it
    already had (measured 2026-12-16, shift 12: a file was parked post-merge on
    one reused clip, then re-planned away).
    """
    if not parked:
        return "failed"
    _p = str(media or "")
    if _p and os.path.isfile(_p):
        return "parked_media"
    return "parked_script"


def _render_outcome(file_path, status: str, reason: str = "",
                    video_id: str = "", park: str = "") -> dict:
    """One terminal render/ship result for every caller and ledger.

    shipped means public evidence exists; queued means the durable order exists
    but has not fired; rendered_locally never requested public shipping;
    parked_script (no file) / parked_media (a file exists, the upload leg
    owns the retry) / failed are not successful renders for accounting purposes.
    """
    _set_ship(status=status, park=park, video_id=video_id)
    return {"file": str(file_path or ""), "status": status,
            "reason": str(reason or ""), "video_id": str(video_id or ""),
            "park": str(park or "")}


def _render_succeeded(status: str) -> bool:
    return str(status or "") in ("shipped", "queued", "rendered_locally", "local")


def _reel_leg_block(final_output: str) -> str:
    """Why Instagram may not take this file yet, or "" when it may.

    Two laws that already govern the YouTube door: the owner's silence window and
    the ship queue's own verdict on this exact file. Measured 2026-12-18: a film
    ordered at 00:10:58 was public on Instagram at 00:11, and the promise scan
    voided it at 03:30 -- the reel door read neither the clock nor the queue it was
    shipping out of. A film no platform may publish cannot take the platform whose
    door happens to be unwatched.
    """
    try:
        from ship_guard import ship_window
        _w = str(ship_window() or "")
    except Exception:  # noqa: BLE001
        _w = ""
    if _w:
        return _w
    try:
        _me = os.path.normcase(os.path.abspath(str(final_output or "")))
        for _row in _ship_queue_read():
            if not isinstance(_row, dict):
                continue
            _f = str(_row.get("file") or "")
            if not _f:
                continue
            try:
                _same = os.path.normcase(os.path.abspath(_f)) == _me
            except Exception:  # noqa: BLE001
                _same = False
            _st = str(_row.get("status") or "")
            if _same and _st.startswith("voided"):
                return "the ship queue voided this film (%s)" % _st
    except Exception:  # noqa: BLE001
        pass
    return ""


def _reel_leg(final_output: str) -> str:
    """A file that just went public on Shorts goes to Reels too, or the queue says why.

    Measured 2026-12-17: the ship shift had no Instagram leg at all. The batch lanes
    post behind a per-task `reels` flag (main.py:8228, 8354) and the app posts from
    its own button, but `launcher --ship-one` — the unattended overnight producer —
    imported neither `auto_post` nor `drain_queue`, so every video it ever shipped
    was YouTube-only while the standing order is to post on both platforms. The same
    file that passed the ship door and went public is handed to the one owner of that
    flow; a refusal parks it in .reels_queue.json with the reason, never a raise.
    """
    _block = _reel_leg_block(str(final_output))
    if _block:
        try:
            from reels_engine import queue_for_reels
            queue_for_reels(str(final_output), "", _block)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Instagram waits: {_block}")
        return "held: " + _block
    try:
        from reels_engine import auto_post as _autoReel
        _out = str(_autoReel(str(final_output)) or "")
        print(f"   Reels: {_out}")
        return _out
    except Exception as _eR:  # noqa: BLE001
        print(f"   Reels leg failed honestly: {str(_eR)[:160]}")
        return f"failed: {str(_eR)[:120]}"


def file_claim(final_path: str, number: str, source: str) -> dict:
    """UNSTOCK-2 receipt writer: files {number, source} into the video's
    .claim.json (sibling of the final). The arithmetic tooth reads it;
    unsourced figures PARK until this exists or the line is cut. Owner
    or producer files it; numbers without sources never ship. Never
    raises (returns the row or {})."""
    import json as _jsF
    _row = {"number": str(number or "").strip()[:60],
            "source": str(source or "").strip()[:200]}
    try:
        if not _row["number"] or not _row["source"]:
            return {}
        _stem = os.path.splitext(str(final_path or ""))[0]
        _cf = _stem + ".claim.json"
        _d = {"claims": []}
        try:
            if os.path.exists(_cf):
                _d = _jsF.loads(open(_cf, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            pass
        _claims = [c for c in (_d.get("claims", []) or [])
                   if isinstance(c, dict)]
        if all(str(c.get("number", "")).lower() !=
               _row["number"].lower() for c in _claims):
            _claims.append(_row)
        _d["claims"] = _claims
        with open(_cf, "w", encoding="utf-8") as _f:
            _f.write(_jsF.dumps(_d, indent=1))
        return _row
    except Exception:  # noqa: BLE001
        return {}


# Words a chapter row may not stop on. Two classes, both measured on the live
# descriptions of the three videos published 2026-12-16: connectors and
# determiners ("...swinging when", "...records from", "Note a hoodie and") and
# words that demand a noun after them ("...revealed a huge", "...stores
# generate", "...time to first"). A row is a link the viewer reads; a tail that
# leaves the sentence hanging reads as a broken export of someone else's script.
# "if" is absent from the title door's list on purpose ("What If" is a whole
# title); inside a truncated sentence it is a trap, so it stays here.
_CHAPTER_TAIL = tuple(dict.fromkeys((
    "and or the of to for in on with a an that then but so as at by like than "
    "when where which who what why how until since because his her their its if "
    "it was is are were be been being will would can could should may might "
    "must have has had do does did not no such very more most less least from "
    "into onto over under without toward upon our your my they we he she even "
    "other another same only own both each every several many few big small "
    "large huge tiny new old first last next best worst real true whole half "
    "get got gets getting make makes made take takes took give gives given "
    "put puts set sets show shows shown generate generates need needs want "
    "wants find finds found build builds built start starts switch switches "
    "switched turn turns hold holds let lets use uses run runs send sends "
    "pay pays cost costs earn earns keep keeps kept per via past through along "
    "across behind beside inside near above below against among during "
    "between plain bare blank padded coated lined leftover remaining "
    "entire".split())))

# Adjectives that finish a row when they are the predicate and dangle when they
# are not: "the beam reveals a huge" loses a noun, "the room stays huge" does
# not. Measured the same morning: dropping these unconditionally turned the
# pinned row "Follow to explore more dark records" into "Follow to explore".
_CHAPTER_DESC = frozenset((
    "big small large huge tiny new old first last next best worst real true "
    "whole half plain bare blank padded coated lined leftover remaining "
    "entire other another same only own several many few less most".split()))
_CHAPTER_LINK = frozenset((
    "is are was were be been being looks look seemed seems stayed stays stay "
    "felt feels sounds sound went goes turned turns grew grows became becomes "
    "appeared appears proved proves remained remains reads looked".split()))
# A figure hung on one of these is only half a range: the row "costs stay
# between $50" lost "and $150", which is the whole point of the line. Measured
# 2026-12-16 on GkS8I6yBRIA. A price after "for/at/to/of" ends a row cleanly
# ("a website for $2.99"), so the set stays short.
_CHAPTER_QUANT = frozenset((
    "between plus minus over under about around nearly almost more less than "
    "up down close near".split()))
# Verbs that cannot end a thought. Measured 2026-12-16 on the rebuilt public
# chapters: "Your platform costs stay" and "That flashlight beam revealed" --
# both inside the window, so the length trim never ran and the word list below
# was never asked. A linking verb plus an adjective still ends a row ("the room
# stays huge"), and a pronoun or relativizer in front of the verb usually means
# the object was fronted ("the money he kept", "the year they left"), where the
# verb honestly finishes the line.
_CHAPTER_HUNGRY = frozenset((
    "stay stays stayed remain remains remained reveal reveals revealed show "
    "shows showed become becomes became seem seems seemed turn turns turned "
    "take takes needs need wants wanted promise promises promised offer "
    "offers offered hand hands handed describe describes described".split()))
_CHAPTER_SUBJECT = frozenset((
    "i me my mine you your yours he him his she her hers it its we us our "
    "ours they them their who whom whose that which this these those someone "
    "nobody everybody anybody anyone no one everyone".split()))
# The same law in the other language this channel ships. An Arabic row that
# stops on "fi" (in) or "ala" (on) is the identical broken export; the word
# lists above are Latin-script only.
_CHAPTER_TAIL = frozenset(list(_CHAPTER_TAIL) + (
    "\u0641\u064a \u0639\u0644\u0649 \u0625\u0644\u0649 \u0645\u0646 \u0628"
    "\u0627\u0644 \u0648\u0627\u0644 \u0644\u0644 \u0623\u0646 \u0625\u0646 "
    "\u0643\u0644 \u0628\u064a\u0646".split()))


def _clause_seam(cut: str) -> str:
    """End the label at a clause the writer actually finished, if one fits.

    Measured 2026-12-16 on the live chapters of Sn_C7yvSUTU: the length cut
    landed inside a sentence -- "Outside that underwater habitat, pitch" (the
    line is "Outside that underwater habitat, pitch darkness"), "Reisman put on
    his mask and switched" ("...and switched on a flashlight") -- and each row
    reads as a broken export. A comma or a colon inside the window is the
    sentence saying where a thought ends, so the row stops there instead of at
    the 44th character.
    """
    for _sep in (". ", ": ", "; ", ", "):
        _i = cut.rfind(_sep)
        # Half the window is the floor: a seam earlier than that leaves a label
        # too thin to name the section ("At night" from a 90-character line).
        if _i >= max(12, len(cut) // 2):
            return cut[:_i].strip()
    # A clause-ending mark parked at the very end of the window is not a
    # separator: "Check the child's outfit:" already reads complete.
    _stripped = cut.rstrip(" .:;,").strip()
    return _stripped if _stripped else cut.strip()


def chapter_label(text, limit=44) -> str:
    """A chapter title cut to length ON A CLAUSE, then on a word.

    Measured 2026-12-16 on the public chapters of TVzZoRBNY9Q:
    "0:00 Why was the kid still swinging when the party" -- the sentence stops
    mid-clause because the old code took _txt[:45]. A chapter row is a link the
    viewer reads; half a word reads as a broken export.
    """
    t = " ".join(str(text or "").split())
    t = t.rstrip(".,:;!?\u2014\u2013-")
    # A short label is not automatically a whole thought. The early return
    # this replaced skipped the hungry-tail law entirely for anything under the
    # window, which is how two of the rebuilt public chapter rows shipped as
    # "Your platform costs stay" and "That flashlight beam revealed" (measured
    # 2026-12-16): both fit, both read as a broken export.
    _cut = t
    if len(t) > limit:
        _win = t[:limit]
        _seam = _clause_seam(_win)
        # The word-boundary trim belongs to a raw character window only: a
        # label that stopped at ", " or ": " already ends on a whole word, and
        # trimming again chopped "Check the child's outfit" down to "Check the
        # child's".
        if _seam == _win.rstrip(" .:;,") or len(_seam) < max(
                12, int(limit * 0.45)):
            _cut = _win
            _sp = _cut.rfind(" ")
            # A 12-word-less cut is worse than the raw cut: keep the tail only
            # when it actually lands on a word boundary with something to say.
            if _sp > 12:
                _cut = _cut[:_sp]
        else:
            _cut = _seam
    # A cut can still land on a connector: "Check the child's outfit: note a
    # hoodie and" reads as a truncation even though it ends on a whole word.
    while True:
        _t2 = _cut.rstrip(" ,.:;!?\u2014\u2013-")
        _w = _t2.rsplit(" ", 1)[-1].lower() if " " in _t2 else ""
        # The same tail list the title door grew on 2026-12-16: the public row
        # "0:00 Why was the kid still swinging when" ends on a subordinate that
        # demands a second half, and a viewer reads that as a broken export.
        # Adjectives and transitive verbs join it from the same live audit
        # ("revealed a huge", "stores generate", "time to first"): a row that
        # stops on a word needing a noun after it is a truncated sentence,
        # however whole the word looks. Three words and 16 characters is the
        # floor -- a label trimmed below that is worse than the dangling one.
        _toks = _t2.split(" ")
        _prev = _toks[-2].lower() if len(_toks) > 1 else ""
        _before = _toks[-3].lower() if len(_toks) > 2 else ""
        _nxt = (t[len(_t2):].strip().split(" ")[0].lower()
                if len(t) > len(_t2) else "")
        # A word that needs a noun after it is only dangling when nothing
        # finishes the thought: "the room stays huge" is a row, "revealed a
        # huge" is a truncation. Falling out of the trim here keeps the label
        # whole instead of starving it to "the room stays".
        _hungry = _w in _CHAPTER_TAIL or (
            _w in _CHAPTER_HUNGRY and _prev not in _CHAPTER_SUBJECT)
        if _hungry and not (
                _w in _CHAPTER_DESC and _prev in _CHAPTER_LINK):
            if len(_t2.rsplit(" ", 1)[0].split()) < 3:
                # The floor: a row trimmed below three words says less than the
                # dangling one it replaced, so the cut is returned as-is.
                return _t2
            _cut = _t2.rsplit(" ", 1)[0]
            continue
        # Two structural cuts the word list cannot know, both measured on the
        # rebuilt chapters of oR_rXEYiD3M the same morning:
        #   "mistake costs 2"            -- the number from "costs 2 weekends"
        #   "note the plain white card"  -- the noun riding on its article
        # A bare count or an article-bound noun is only dangling while the
        # sentence continues past the cut, which is exactly the case here. The
        # trim is refused when the word before the article is itself a hungry
        # word: dropping "a soap" from "start a soap flip" would cascade past
        # the verb into "if you'll", a worse row than the truncated one.
        _cut_word = ((_prev in ("a", "an", "the")
                      and _before not in _CHAPTER_TAIL)
                     or (bool(re.fullmatch(r"\d{1,3}", _w))
                         and bool(re.search(r"[a-z]s$", _nxt)))
                     or (bool(re.fullmatch(r"\$?\d[\d.,]*", _w))
                         and _prev in _CHAPTER_QUANT))
        if _cut_word:
            if len(_t2.rsplit(" ", 1)[0].split()) < 3:
                return _t2
            _cut = _t2.rsplit(" ", 1)[0]
            continue
        return _t2


def chapters_for(final_path: str) -> str:
    """LISTEN P2 chapters from the edit map: hook/method/proof/cta
    timestamps become YouTube chapters (0:00 start, m:ss). Empty when
    no cuts lines exist. Never raises."""
    try:
        import json as _jsC
        _stem = os.path.splitext(str(final_path or ""))[0]
        _cf = _stem + "_cuts.json"
        if not os.path.exists(_cf) and _stem.endswith("_final"):
            _cf = _stem[:-len("_final")] + "_cuts.json"
        if not os.path.exists(_cf):
            return ""
        _cd = _jsC.loads(open(_cf, encoding="utf-8").read()) or {}
        _lines = _cd.get("lines", []) or []
        if len(_lines) < 3:
            return ""
        # Real line texts first (cuts array carries what captions
        # couldn't: proven 10/13, shipped chapters were 8 empty
        # timestamps). Section names only as fallback.
        _by_line: dict = {}
        try:
            for _c in _cd.get("cuts", []) or []:
                try:
                    _by_line.setdefault(int(_c.get("line", -1)),
                                        str(_c.get("text", "")))
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        _names = {"hook": "Hook", "method": "Method", "step": "Step",
                  "proof": "Proof", "cta": "Takeaway"}
        _out = []
        for _i, _ln in enumerate(_lines):
            try:
                _t = float(_ln.get("t", 0) or 0)
                _m, _s = int(_t // 60), int(_t % 60)
                _txt = str(_ln.get("text", "") or _by_line.get(_i, "")
                           ).strip()
                _label = (chapter_label(_txt) if _txt
                          else _names.get(str(_ln.get(
                              "section", "")) or "step", "Step"))
                _out.append(f"{_m}:{_s:02d} {_label}")
            except Exception:  # noqa: BLE001
                continue
        if not _out or not _out[0].startswith("0:00"):
            return ""
        return "\n".join(_out)
    except Exception:  # noqa: BLE001
        return ""


def _ship_tags(tags, title: str, description: str, niche=None) -> list:
    """The search vocabulary that rides with an order -- never an empty list
    when the machine is able to name one.

    Measured 2026-12-17: the six rows a drain fired at 05:06, and tonight's
    source-watched water-bottle final, all carried tags []. The owner's question
    -- "are we uploading all vids with the correct and viral tags for them?" --
    was answered by the bytes: no. An upload with no tags gives YouTube nothing
    to place, and the video can only be found by whoever already typed its
    title. content_gen.tags_for exists for exactly this (niche phrases the video
    itself supports, plus the title's own searchable pairs), but only the app
    ever called it; the order door passed the lane's list straight through.
    Filled here, so every ship path shares it. Never raises.
    """
    out = [str(t).strip() for t in (tags or []) if str(t or "").strip()][:15]
    if out:
        return out
    try:
        from content_gen import tags_for as _tfS
        _fb = [str(t).strip() for t in (_tfS(
            title, str(niche or ""), f"{title} {description}") or [])
            if str(t or "").strip()][:15]
        if _fb:
            print(f"   Tags: the metadata lane left this order empty, so "
                  f"{len(_fb)} search phrases were taken from the niche and the "
                  f"title itself ({', '.join(_fb[:4])}).")
            return _fb
        print("   Tags: NOTHING in the machine can name a search for this "
              "title -- it goes out with no vocabulary but its own headline.")
    except Exception as _eS:  # noqa: BLE001
        print(f"   Tags: the fallback could not run ({_eS}); the order is "
              "written with none.")
    return []


def enqueue_ship(file_path: str, title: str, description: str, tags,
                 category_id: str, thumb_path, publish_at,
                 niche: str | None = None) -> dict:
    """Q-2 Tooth 5: ship queue on disk at ORDER time (not attempt time).
    Split checkpointing: intent is durable before the first byte moves.
    niche rides for playlist-per-promise shelving. Returns the row with an
    explicit durable receipt; a refused append is status=enqueue_failed.
    Never raises."""
    import datetime as _dtQ
    import json as _jsQ
    _row = {"file": str(file_path or ""), "title": str(title or ""),
            "description": str(description or "")[:4900],
            "tags": _ship_tags(list(tags or []), str(title or ""),
                               str(description or ""), niche),
            "categoryId": str(category_id or "22"),
            "thumbnail": str(thumb_path or "") or None,
            "publish_at": str(publish_at or "") or None,
            "attempts": 0, "max_attempts": 3, "next_try": "",
            "status": "queued",
            "durable": False,
            "niche": str(niche or "") or None,
            "ordered_at": _dtQ.datetime.now().isoformat(
                timespec="seconds")}
    # KEEPERS #12: series leash tags. A series run stamps its rows so
    # the sweep can hold them for morning approval.
    # MEASURE-2 run_id: rows carry their run stem for forensics.
    # UNSTOCK-3 CTA conversion tracking: goal + run_id per order; the
    # join measures comments and subs per goal post-10/07.
    try:
        _stem2 = os.path.splitext(os.path.basename(
            str(file_path or "")))[0]
        if _stem2.endswith("_final"):
            _stem2 = _stem2[:-len("_final")]
        _row["run_id"] = _stem2
        try:
            from script_ai import cta_goal as _cgQ
            _row["cta_goal"] = _cgQ()
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    try:
        _sx = globals().get("SERIES_CTX") or {}
        if _sx.get("name"):
            _row["series"] = str(_sx.get("name", ""))[:40]
            if _sx.get("hold"):
                _row["needs_approve"] = True
    except Exception:  # noqa: BLE001
        pass
    try:
        with _ship_queue_locked():
            _ship_queue_read_unlocked()
            with open(_ship_queue_path(), "a", encoding="utf-8") as _f:
                _f.write(_jsQ.dumps(dict(_row, durable=False)) + "\n")
                _f.flush()
                os.fsync(_f.fileno())
            _queued = _ship_queue_read_unlocked()
            _queued[-1] = dict(_row, durable=True)
            _ship_queue_write_unlocked(_queued)
        _row["durable"] = True
    except Exception as _eQ:  # noqa: BLE001
        _row["status"] = "enqueue_failed"
        _row["error"] = f"{type(_eQ).__name__}: {_eQ}"
        print(f"   *** ENQUEUE FAILED ({_row['error']}) -- nothing may "
              "be uploaded without a durable order. ***")
    # Claims ledger: money/guarantee titles ride with receipts. A claim
    # without a receipt is a rumor; this file is the difference.
    try:
        if not _row.get("durable"):
            raise OSError("ship queue append was not durable")
        import re as _reC
        if _reC.search(r"\$\d|guaranteed|passive income|no work",
                       str(title or ""), _reC.IGNORECASE):
            _cp = str(OUTPUT_DIR / "claims.csv")
            _new_c = not os.path.exists(_cp)
            with open(_cp, "a", encoding="utf-8") as _f:
                if _new_c:
                    _f.write("ordered_at,title,storage_ref\n")
                _f.write(f"{_row.get('ordered_at', '')},"
                         f"\"{str(title or '')[:80]}\","
                         f"ship_queue\n")
    except Exception:  # noqa: BLE001
        pass
    return _row


def _ship_due(_row: dict) -> bool:
    """Due-only firing: retry budget/time and schedule must all permit it.

    Missing max_attempts uses the safe default of three.  Malformed counters or
    timestamps wait for repair instead of firing irreversibly.  Never raises.
    """
    try:
        if not isinstance(_row, dict):
            return False
        _attempts = _row.get("attempts", 0)
        _maximum = _row.get("max_attempts", 3)
        if type(_attempts) is not int or _attempts < 0:
            return False
        if type(_maximum) is not int or _maximum < 1 or _attempts >= _maximum:
            return False
        import datetime as _dtD
        _now = _dtD.datetime.now().astimezone()

        def _due(value):
            if not value:
                return True
            try:
                _when = _dtD.datetime.fromisoformat(str(value))
            except (TypeError, ValueError):
                return False
            if _when.tzinfo is None:
                _when = _when.replace(tzinfo=_now.tzinfo)
            return _now >= _when.astimezone()

        # A backoff applies even to an otherwise-immediate order.
        if not _due(_row.get("next_try") or _row.get("retry_at") or ""):
            return False
        return _due(_row.get("publish_at") or "")
    except Exception:  # noqa: BLE001
        return False


class _AutoHold(Exception):
    """Autonomy gate signal: row waits for the human sweep. Never escapes
    fire_ship_queue (caught by name two lines below its raise sites)."""


def auto_gate_ok(final_path: str) -> tuple:
    """Autonomous-ship gate as a pure predicate (unit-testable): gate-PASS
    sibling + score >= bar + hook >= floor + cap unfilled + kill-switch
    clear. Returns (True, "") or (False, reason). Reads only. Never raises
    (False + reason on any doubt — doubt waits for the human)."""
    try:
        import os as _osG
        if (_osG.getenv("JOJO_AUTO_SHIP", "") or "").strip().lower() in (
                "0", "false", "no", "off"):
            return False, "kill-switch JOJO_AUTO_SHIP=0"
        _gp = str(final_path or "")
        # The render names the receipt "<stem>_final.gate.json" (it splits
        # the extension off, it does not strip "_final"). Asking for
        # "<stem>.gate.json" instead meant the autonomy gate never found
        # the PASS it was written, so every machine ship auto-held on
        # "gate unreadable" and only a human sweep could ever fire.
        if _gp.endswith("_final.mp4"):
            _gp = _gp[:-len(".mp4")] + ".gate.json"
        else:
            _gp = os.path.splitext(_gp)[0] + ".gate.json"
        if not _osG.path.exists(_gp):
            _altG = os.path.splitext(str(final_path or ""))[0]
            if _altG.endswith("_final"):
                _altG = _altG[:-len("_final")] + ".gate.json"
                if _osG.path.exists(_altG):
                    _gp = _altG
        import json as _jsG
        _gd = _jsG.loads(open(_gp, encoding="utf-8").read()) or {}
        if str(_gd.get("verdict", "")) != "PASS":
            return False, ("no gate-PASS sibling "
                           f"({str(_gd.get('verdict', '?'))})")
        try:
            from quality_gate import load_bar as _lbG
            _bar = _lbG() or {}
            _floor = float(_bar.get("floor_live",
                                    _bar.get("floor", 70)) or 70)
            _hook = float(_bar.get("hook_floor", 70) or 70)
        except Exception:  # noqa: BLE001
            _floor, _hook = 70.0, 70.0
        _sc = int(_gd.get("score", 0) or 0)
        _hk = int(_gd.get("hook_score", 0) or 0)
        if _sc and _sc < _floor:
            return False, f"score {_sc}<{_floor}"
        if _hk and _hk < _hook:
            return False, f"hook {_hk}<{_hook}"
        import datetime as _dtG
        _today = _dtG.date.today().isoformat()
        _n = 0
        try:
            for _ln in open(str(OUTPUT_DIR / ".forge" / "auto_ships.jsonl"),
                            encoding="utf-8"):
                try:
                    if str(_jsG.loads(_ln).get("date", "")) == _today:
                        _n += 1
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        if _n >= 2:
            return False, "2 auto-ships already today"
        return True, ""
    except Exception as _e:  # noqa: BLE001
        return False, f"gate unreadable ({_e})"


def fire_ship_queue(limit: int = 4, auto: bool = False) -> dict:
    """Q-2 Tooth 5: fire due rows, connectivity-gated, twin-checked,
    ledger anti-duplicate (via _record_upload). Not-due rows wait.
    Offline rows back off (attempts+1, +15min) with receipts. Power-cut
    rows ship late on the next sweep, narrated. Returns summary. Never
    raises (per-row isolation)."""
    import datetime as _dtF
    _rows = _ship_queue_read()
    # Bound before the spine: a sweep that dies on an import still reports the
    # void pile as untouched rather than raising out of its own return line.
    _voidwork = {"re_earned": [], "abandoned": [], "held": 0}
    _queue_keys = {id(_row): (str(_row.get("ordered_at", "")),
                              str(_row.get("file", ""))) for _row in _rows}
    _fired, _waiting, _failed = [], [], []
    # FLANK quiet hours: no ship 00:00-05:00 without override + reason.
    # Rested owner outlasts heroic — the night ships at 09:00.
    try:
        import datetime as _dtC
        import os as _oC
        _h = _dtC.datetime.now().hour
        if 0 <= _h < 5 and (_oC.getenv("JOJO_SHIP_OVERRIDE", "") or "") \
                .strip() not in ("1", "true", "yes", "override"):
            try:
                from failreceipt import emit_note as _emitC
                _emitC("ship-queue", f"quiet hours ({_h:02d}:xx): ships wait",
                       "override JOJO_SHIP_OVERRIDE=1 with reason", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
            return {"fired": [], "waiting": [
                str(_r.get("title", ""))[:40] for _r in _rows
                if str(_r.get("status", "")) == "queued"],
                "failed": [], "note": "quiet-hours"}
    except Exception:  # noqa: BLE001
        pass
    # Burst cap: max burst_cap() ships per rolling 24h (workdays take 4;
    # retries and singles share the rest). Overflow waits with receipt, never
    # fails. Owner raises the number (JOJO_BURST_CAP), never the code.
    try:
        import datetime as _dtB
        _cutB = _dtB.datetime.now() - _dtB.timedelta(hours=24)
        _n24 = 0
        for _e in load_uploads() or []:
            try:
                if _dtB.datetime.fromisoformat(
                        str(_e.get("time", ""))) >= _cutB:
                    _n24 += 1
            except Exception:  # noqa: BLE001
                continue
        if _n24 >= burst_cap():
            try:
                from failreceipt import emit_note as _emitB
                _emitB("ship-queue", f"burst cap: {_n24}/24h shipped",
                       f"raise JOJO_BURST_CAP above {_n24} to ship now",
                       -1.0, "")
            except Exception:  # noqa: BLE001
                pass
            return {"fired": [], "waiting": [
                str(_r.get("title", ""))[:40] for _r in _rows
                if str(_r.get("status", "")) == "queued"],
                "failed": [], "note": "burst-cap"}
    except Exception:  # noqa: BLE001
        pass
    # Quota freeze, vendor-split: only a NON-AI vendor freeze cages
    # ships. Gemini/Groq storms gate AI paths elsewhere; YouTube quota is
    # a different vendor and ships must not wait out a brain storm.
    try:
        from failreceipt import ships_frozen as _ships_frozen
        if _ships_frozen():
            return {"fired": [], "waiting": [
                str(_r.get("title", ""))[:40] for _r in _rows
                if str(_r.get("status", "")) == "queued"],
                "failed": [], "note": "quota-frozen (vendor)"}
    except Exception:  # noqa: BLE001
        pass
    try:
        import json as _jsQF
        import time as _tQF
        _qp = OUTPUT_DIR / ".quota_freeze.json"
        if _qp.exists():
            _qz = _jsQF.loads(_qp.read_text(encoding="utf-8")) or {}
            # Vendor-scoped: a sick AI brain (gemini/groq) must never
            # ground YouTube ships (proven: gemini 503 storm held a
            # gate-PASS Arabic final on the ground). Only upload-path
            # vendors (youtube/token/upload/quota) freeze ships.
            _frz = _qz.get("frozen") or {}
            _ship_vendors = {"youtube", "upload", "token", "quota",
                             "captions", "thumbnail"}
            _hit_ship = False
            try:
                if isinstance(_frz, dict):
                    _hit_ship = any(
                        str(_k).strip().lower() in _ship_vendors
                        for _k in _frz.keys())
                else:
                    _hit_ship = bool(_frz)
            except Exception:  # noqa: BLE001
                _hit_ship = bool(_frz)
            if _hit_ship and float(_qz.get("until", 0)) > _tQF.time():
                return {"fired": [], "waiting": [
                    str(_r.get("title", ""))[:40] for _r in _rows
                    if str(_r.get("status", "")) == "queued"],
                    "failed": [], "note": "quota-frozen"}
    except Exception:  # noqa: BLE001
        pass
    # Health freeze (subset): disk-critical, auth-missing parks ships.
    # Pexels-down does NOT freeze (footage fallbacks exist) -- freezing
    # YouTube on a footage hiccup would be the cure killing the patient.
    # The SLO governor does not freeze either: its job is to park
    # experiments until green (company.slo_check -> rematch slots), but one
    # of its three SLOs is the ship rate itself, so letting it cage ships
    # pointed the brake at its own pedal. Measured 2026-11-03: gate-PASS
    # finals sat on the ground under "slo-frozen" while the ledger showed
    # 0 ships / 2 renders and ship_rate 0.0 against a 0.5 bar.
    try:
        from health import status as _hst
        _hs = _hst() or {}
        if str(_hs.get("state", "")) == "DEGRADED":
            _rs = " ".join(str(_r).lower() for _r in
                           (_hs.get("reasons", []) or []))
            if any(_k in _rs for _k in
                   ("disk", "auth", "login", "token")):
                return {"fired": [], "waiting": [
                    str(_r.get("title", ""))[:40] for _r in _rows
                    if str(_r.get("status", "")) == "queued"],
                    "failed": [],
                    "note": f"health-frozen ({_hs.get('reasons', ['?'])[0][:60]})"}
    except Exception:  # noqa: BLE001
        pass
    # The hard spine runs on BOTH ship paths. The queue used to skip it
    # entirely, so a video could reach YouTube through the durable path
    # while the render path was being parked for the same red gate. Only
    # runs when a row is actually queued: an empty sweep costs no test.
    _cover_spent = ""
    try:
        if any(str(_r.get("status", "")) == "queued" for _r in _rows):
            from gates import all_gates
            _gg = all_gates(metric="render_success_rate", threshold=0.99)
            if not _gg["all_ok"]:
                try:
                    from failreceipt import emit as _emitGG
                    _emitGG("gate", "ship queue blocked on hard gates",
                            extra=f"red={_gg['red']}", seconds=-1.0)
                except Exception:  # noqa: BLE001
                    pass
                return {"fired": [], "waiting": [
                    str(_r.get("title", ""))[:40] for _r in _rows
                    if str(_r.get("status", "")) == "queued"],
                    "failed": [f"gates red: {','.join(_gg['red']) or '?'}"],
                    "note": "gates-red"}
            elif _gg["red"]:
                _cover_spent = _gg["covered_by"]
    except Exception as _eGq:  # noqa: BLE001
        # Fail-open like the render path (a broken spine must not cage every
        # ship), but never silent: an ungated queue ship is a receipt.
        try:
            from failreceipt import emit as _emitGq
            _emitGq("gate", "queue spine crashed, ships went ungated",
                    extra=f"{type(_eGq).__name__}: {_eGq}", seconds=-1.0)
        except Exception:  # noqa: BLE001
            pass
    try:
        from upload_engine import get_authenticated_service as _gasQ
        from upload_engine import upload_video as _uvQ
        from upload_engine import load_localizations as _llQ
        try:
            from upload_engine import connection_status as _csQ
            _probe = _csQ()
            _online = bool(getattr(_probe, "ok", False))
        except Exception:  # noqa: BLE001
            _online = False
        if not _online:
            try:
                from failreceipt import emit_note as _emitQ
                _emitQ("ship-queue", "offline: waiting, not burning",
                       "backoff all due", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
            return {"fired": [], "waiting": [
                str(_r.get("title", ""))[:40] for _r in _rows
                if str(_r.get("status", "")) == "queued"],
                "failed": [], "note": "offline"}
        # The cap is a RATE, so it has to be counted per ship. Measured
        # 2026-12-17: the door checked the 24h window ONCE, passed at 5/6, then
        # fired six rows in the same sweep -- the rule said 6, the channel got
        # 12. Counted here, spent as each row actually goes out.
        try:
            import datetime as _dtC2
            _cutC2 = _dtC2.datetime.now() - _dtC2.timedelta(hours=24)
            _live24 = 0
            for _eC2 in (load_uploads() or []):
                try:
                    if _dtC2.datetime.fromisoformat(
                            str(_eC2.get("time", ""))) >= _cutC2:
                        _live24 += 1
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            _live24 = 0
        # THE VOID PILE IS WORKED, ONCE PER REAL SWEEP. Placed after the
        # offline/quiet-hours/gate returns so a sweep that cannot ship does not
        # spend fit checks, and before the row loop so a film whose bytes now
        # pass goes out in this same sweep. The write-back at the end of the
        # loop persists every change made here.
        _voidwork = _re_earn_voids(_rows)
        _voidwork["records_corrected"] = _reconcile_void_sidecars(_rows)
        _n = 0
        for _r in _rows:
            try:
                if str(_r.get("status", "")) != "queued":
                    continue
                # A partially/refused append must never become an order merely
                # because its JSON line happened to reach disk.
                if _r.get("durable") is False:
                    continue
                # FIT AT FIRE TIME. A queued row is an instruction written on an
                # older day; the six October/November rows that reached the
                # channel at 05:06 were signed by no door that exists today. An
                # order that no longer passes is voided with its reason, so the
                # next shift has to re-earn it from current bytes.
                _okF, _whyF = _row_fit_now(_r)
                if not _okF:
                    _void_ship_row(_r, "voided-unfit",
                                   f"refused at the ship door: {_whyF}", "door")
                    _failed.append(f"voided: {_whyF[:80]}")
                    print(f"   Ship queue VOIDED "
                          f"'{str(_r.get('title', ''))[:40]}' -- {_whyF}")
                    continue
                if _live24 + _n >= burst_cap():
                    _waiting.append(str(_r.get("title", ""))[:40])
                    print(f"   Burst cap spent for this slot "
                          f"({_live24 + _n}/{burst_cap()} ships in 24h): the "
                          "row waits for a window instead of joining them.")
                    continue
                if not _ship_due(_r):
                    _waiting.append(str(_r.get("title", ""))[:40])
                    continue
                if _n >= limit:
                    _waiting.append(str(_r.get("title", ""))[:40])
                    continue
                # KEEPERS #12: series rows wait for morning approval —
                # unless the owner approved today or a gate PASS sibling
                # proves the video (approval-by-proof).
                _fp = str(_r.get("file", ""))
                if _r.get("needs_approve"):
                    try:
                        import series as _szQ
                        _sn = str(_r.get("series", "") or "")
                        _appr = _szQ.morning_approved(_sn) if _sn else False
                        if not _appr:
                            _gp = _fp.rsplit("_final.mp4", 1)[0] + \
                                "_final.gate.json" if _fp.endswith(
                                    "_final.mp4") else ""
                            if _gp:
                                try:
                                    import json as _jsAp
                                    _gd = _jsAp.loads(open(
                                        _gp,
                                        encoding="utf-8").read()) or {}
                                    if str(_gd.get("verdict", "")) == "PASS":
                                        _appr = True
                                        _r["needs_approve"] = False
                                except Exception:  # noqa: BLE001
                                    pass
                        if not _appr:
                            _waiting.append(
                                f"series-hold ({_sn or '?'}), kept: "
                                f"{_r.get('title','')[:40]}")
                            continue
                        _r["needs_approve"] = False
                    except Exception:  # noqa: BLE001
                        pass
                if _stub_bytes(_fp):
                    # A queued row whose final was archived, or whose merge
                    # died mid-write, is not a lost ship: follow the bytes, and
                    # the row write-back keeps the repaired path. Uploading the
                    # stub would publish a short nobody can watch.
                    _moved = find_parked_video(_fp)
                    if not _moved:
                        _r["status"] = "gone"
                        _failed.append(f"gone: {_fp[-40:]}")
                        continue
                    print(f"   ship queue RELOCATED -> {_moved[-58:]}")
                    _r["file"] = _fp = _moved
                # ATTIC idempotent ship: same bytes already on record are
                # never re-uploaded (race-tested same-minute, two triggers
                # share one outcome).
                try:
                    _base = os.path.basename(_fp)
                    _ids = {os.path.basename(str(_u.get("file", ""))):
                            str(_u.get("id") or _u.get("video_id") or "").strip()
                            for _u in (load_uploads() or [])
                            if str(_u.get("id") or _u.get("video_id") or "").strip()}
                    if _base and _base in _ids:
                        _r["status"] = "shipped"
                        _r["video_id"] = _ids[_base]
                        _fired.append({"id": _ids[_base],
                                       "title": str(_r.get("title", ""))[:80],
                                       "file": _fp, "note": "idempotent"})
                        _n += 1
                        continue
                except Exception:  # noqa: BLE001
                    pass
                try:
                    _gok, _gwhy = grandfather_ok(
                        _fp, str(_r.get("title", "")))
                    if not _gok:
                        _r["status"] = "twin-skipped"
                        _waiting.append(
                            f"grandfather ({_gwhy}), kept: "
                            f"{_r.get('title','')[:40]}")
                        continue
                except Exception:  # noqa: BLE001
                    pass
                try:
                    _locQ = _llQ(_fp)
                except Exception:  # noqa: BLE001
                    _locQ = {}
                # AUTONOMY (standing owner order: the machine ships what it
                # judges good, no per-video clicks). Runs ONLY when the
                # caller passes auto=True (boot resurrection, morning
                # ship). Manual sweeps (panel, CLI, retry, explicit
                # --upload renders) skip this block entirely and behave
                # exactly as before. A row fires itself ONLY when ALL hold:
                # gate-PASS sibling on disk, score >= bar, hook >= floor,
                # auto-cap unfilled. Anything less waits for the human
                # sweep. Kill-switch: JOJO_AUTO_SHIP=0. Every auto-fire
                # prints, receipts, and lands in auto_ships.jsonl (audit
                # which ships were machine decisions). Cap: 2 autonomous
                # ships/night (trust builds in daylight; volume comes
                # after proof).
                _auto_ship = False
                if auto:
                    try:
                        _okA, _whyA = auto_gate_ok(_fp)
                        if not _okA:
                            raise _AutoHold(_whyA)
                        _auto_ship = True
                    except _AutoHold as _h:
                        _waiting.append(
                            f"auto-hold ({_h}): "
                            f"{str(_r.get('title','')[:40])}")
                        continue
                    except Exception:  # noqa: BLE001
                        pass
                # LISTEN P2 chapters: edit-map timestamps join the
                # description at fire time (proof + timestamps pre-ship).
                try:
                    _ch = chapters_for(_fp)
                    if _ch and "0:00" not in str(_r.get("description", "")):
                        _r["description"] = (
                            str(_r.get("description", "")).rstrip() +
                            "\n\nChapters:\n" + _ch)
                except Exception:  # noqa: BLE001
                    pass
                _yt = _gasQ()
                _vid = _uvQ(_yt, _fp, _r.get("title", "JOJO Studio"),
                            _r.get("description", ""),
                            _r.get("tags") or [],
                            category=_r.get("categoryId", "22"),
                            thumbnail_path=_r.get("thumbnail"),
                            publish_at=_r.get("publish_at"),
                            localizations=_locQ,
                            niche=_r.get("niche") or None)
                if not str(_vid or "").strip():
                    raise RuntimeError("upload returned no video id")
                try:
                    _record_upload(_vid, _r.get("title", ""), _fp)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    from image_engine import VideoSourcingSystem as _VSQ
                    _VSQ().mark_shipped_for_final(_fp)
                except Exception:  # noqa: BLE001
                    pass
                _r["status"] = "shipped"
                _r["video_id"] = _vid
                _fired.append({"id": _vid,
                               "title": str(_r.get("title", ""))[:80],
                               "file": _fp,
                               "slot": str(_r.get("publish_at") or "now")})
                print(f"   Fired: {_vid} "
                      f"[slot {str(_r.get('publish_at') or 'now')[:16]}] "
                      f"{str(_r.get('title', ''))[:60]}")
                # Autonomy marker: only when the auto gate above passed for
                # this row (manual sweeps leave no marker — the audit tells
                # machine decisions from clicks).
                if _auto_ship:
                    try:
                        import datetime as _dtAM
                        import json as _jsAM
                        _apAM = str(OUTPUT_DIR / ".forge" / "auto_ships.jsonl")
                        _jsAM.dump({"date": _dtAM.date.today().isoformat(),
                                    "video_id": str(_vid),
                                    "title": str(_r.get("title", ""))[:80]},
                                   open(_apAM, "a", encoding="utf-8"))
                        open(_apAM, "a", encoding="utf-8").write("\n")
                    except Exception:  # noqa: BLE001
                        pass
                # P3 on-time rate: backlog-over-cannon (oldest first is
                # file order) + same-hour consistency measured, not
                # claimed. Scheduled rows ≤15min past slot = on time.
                try:
                    import datetime as _dtP3
                    import json as _jsP3
                    _late_min: float | None = None
                    try:
                        _pa = str(_r.get("publish_at", "") or "")
                        if _pa:
                            _late_min = round(
                                (_dtP3.datetime.now().astimezone() -
                                 _dtP3.datetime.fromisoformat(_pa)
                                 ).total_seconds() / 60, 1)
                    except Exception:  # noqa: BLE001
                        pass
                    _pp = str(OUTPUT_DIR / ".forge" / "punctuality.json")
                    _pd = {"fired": 0, "on_time": 0}
                    try:
                        _pd.update(_jsP3.loads(open(
                            _pp, encoding="utf-8").read()) or {})
                    except Exception:  # noqa: BLE001
                        pass
                    _pd["fired"] = int(_pd.get("fired", 0) or 0) + 1
                    if _late_min is None or _late_min <= 15:
                        _pd["on_time"] = int(
                            _pd.get("on_time", 0) or 0) + 1
                    _pd["rate"] = round(_pd["on_time"] / _pd["fired"], 3)
                    _pd["last_late_min"] = _late_min
                    with open(_pp, "w", encoding="utf-8") as _fP:
                        _fP.write(_jsP3.dumps(_pd, indent=1))
                except Exception:  # noqa: BLE001
                    pass
                _n += 1
            except Exception as _e:  # noqa: BLE001
                try:
                    _r["attempts"] = int(_r.get("attempts", 0) or 0) + 1
                    _r["next_try"] = (
                        _dtF.datetime.now() +
                        _dtF.timedelta(minutes=15)).isoformat(
                            timespec="seconds")
                    from failreceipt import emit as _emitQ2
                    _emitQ2("ship-queue",
                            f"attempt {_r['attempts']} failed: {_e}",
                            "backoff +15min", -1.0,
                            str(_r.get("title", ""))[:60])
                except Exception:  # noqa: BLE001
                    pass
                _failed.append(f"{str(_r.get('title', ''))[:40]}: "
                               f"{str(_e)[:80]}")
        try:
            _ship_queue_apply([(_queue_keys[id(_r)], _r) for _r in _rows])
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    # A stamp is one decision, not a licence. The render path spends it on
    # ship; the queue used to leave it on disk so the next sweep shipped
    # under a consent the human only gave once.
    if _fired and _cover_spent:
        try:
            from gates import clear_override
            clear_override()
        except Exception:  # noqa: BLE001
            pass
    return {"fired": _fired, "waiting": _waiting, "failed": _failed,
            "voids": _voidwork}


def sweep_ships(auto: bool = False) -> dict:
    """Boot resurrection scan: power cut → ships late, narrated. Called
    at serve/app boot + after each order. auto=True at boot and in the
    morning ship (autonomous contexts: gate-PASS rows may self-fire
    within cap); panel/CLI sweeps stay manual. Never raises."""
    try:
        _res = fire_ship_queue(auto=auto)
        if _res.get("fired"):
            print(f"   Ship queue resurrection: "
                  f"{len(_res['fired'])} late ship(s) complete: " +
                  ", ".join(str(_f.get("id", "")) for _f in
                            _res["fired"] if isinstance(_f, dict))[:120])
        return _res
    except Exception:  # noqa: BLE001
        return {"fired": [], "waiting": [], "failed": []}


def find_parked_video(recorded: str, extra_dirs=None) -> str:
    """A park holds a PATH, and the janitor moves every final older than two
    days into the archive folder — so that path is a memory, not a promise.
    Look for the same bytes where they actually are: the recorded path, then
    output/, then the archive (its top level, then one folder deep).

    Returns "" only when the video is genuinely gone. Never raises."""
    try:
        _p = str(recorded or "").strip()
        if not _p:
            return ""
        if os.path.isfile(_p):
            return _p
        _b = os.path.basename(_p)
        _dirs = [str(OUTPUT_DIR)] + [str(d) for d in (extra_dirs or [])]
        try:
            from safe_state import archive_dir
            _dirs.append(str(archive_dir()))
        except Exception:  # noqa: BLE001
            pass
        for _d in _dirs:
            try:
                _c = os.path.join(_d, _b)
                if os.path.isfile(_c):
                    return _c
            except Exception:  # noqa: BLE001
                continue
        for _d in _dirs[1:]:
            # The archive also keeps per-topic folders; the file is the same
            # bytes under the same name, so walk it rather than lose it.
            try:
                for _root, _fdirs, _files in os.walk(_d):
                    if _b in _files:
                        return os.path.join(_root, _b)
            except Exception:  # noqa: BLE001
                continue
        return ""
    except Exception:  # noqa: BLE001
        return ""


#: How many times one park may be attacked with each strategy. Per strategy,
#: not one lifetime number: "never re-rendered" and "re-rendered twice, same
#: teeth failed" are different facts, and the old single counter could only
#: say the second one after it had already forgotten the first.
STRATEGY_MAX = {"ship": 2, "render": 2, "rewrite": 1}

#: The short label each strategy shows the owner with. Slicing the name in
#: half -- which is what the first pass did -- gives "re" for BOTH render and
#: rewrite, so the line read "re 0/2 re 0/1" and looked like the same column
#: twice. Both surfaces call tries_line() instead of spelling it out again,
#: for the same reason the scheduler has one job table.
STRATEGY_ABBR = {"ship": "sh", "render": "re", "rewrite": "rw"}


def tries_line(counts) -> str:
    """'sh 0/2 re 0/2 rw 0/1' -- one spelling for the PC table and the phone
    triage page. Never raises."""
    try:
        return " ".join(
            f"{STRATEGY_ABBR[_k]} {int((counts or {}).get(_k, 0) or 0)}"
            f"/{STRATEGY_MAX[_k]}" for _k in ("ship", "render", "rewrite"))
    except Exception:  # noqa: BLE001
        return ""


def park_tries(record) -> dict:
    """Per-strategy try counts for one park record. A record healed under
    the old single `supervise_attempts` counter migrates into `render`, so
    a park that was already tried does not get a fresh allowance. Never
    raises; a damaged record reads as zero tries."""
    out = {k: 0 for k in STRATEGY_MAX}
    try:
        raw = (record or {}).get("tries")
        if isinstance(raw, dict):
            for k in STRATEGY_MAX:
                out[k] = max(0, int(raw.get(k, 0) or 0))
            return out
        out["render"] = max(0, int((record or {}).get(
            "supervise_attempts", 0) or 0))
    except Exception:  # noqa: BLE001
        pass
    return out


def bump_try(record, strategy) -> int:
    """Spend one try of one strategy IN THE RECORD (caller writes it).
    Returns the new count. Never raises."""
    try:
        _c = park_tries(record)
        _c[strategy] = int(_c.get(strategy, 0)) + 1
        record["tries"] = _c
        return _c[strategy]
    except Exception:  # noqa: BLE001
        return 0


def strategies_left(counts) -> list:
    """Strategies this park has not run out of. A park with an empty list
    is not waiting — it is finished, and belongs on the dead-letter list."""
    try:
        return [k for k, n in STRATEGY_MAX.items()
                if int(counts.get(k, 0) or 0) < int(n)]
    except Exception:  # noqa: BLE001
        return []


def supervise_move(left, teeth, pre_render=False) -> str:
    """What ONE supervise call will actually do to a park, in the owner's
    words.

    It is not "the first strategy with tries left": a park that has only
    `ship` left is not one heal away from a video, it is one UPLOAD away, and
    firing that is retry_parked's job, never the supervisor's. Saying "next
    ship" over a park that would only be re-rendered -- or saying nothing --
    is how a plan line stops being a plan. The phone page and the dry-run
    both read this one string, so neither can promise a move the other won't
    make. Never raises.

    `pre_render` says which heal actually comes next for a script park: its
    stored draft is repaired line by line (park_repair, B49) before the topic
    pays for fresh drafts, so the plan says "repair" rather than promising a
    lesson the repaired draft never needs.
    """
    try:
        _l = list(left or [])
        if "render" not in _l:
            return ("re-upload only (--retry-parked)" if "ship" in _l
                    else "nothing left (retire it)")
        if teeth and "rewrite" in _l:
            return ("repair the parked draft + render" if pre_render
                    else "lesson + re-render")
        return "re-render"
    except Exception:  # noqa: BLE001
        return "re-render"


def _dead_dir() -> Path:
    """Where retired parks are filed. Follows the pile it retires from
    (_park_dir), so a sandboxed run never files a test's graveyard among the
    owner's -- and the two never drift apart into different folders."""
    return _state_root(OUTPUT_DIR) / ".dead_letter"


def dead_letter(park_path: str, reason: str, by: str = "machine") -> str:
    """Retire a park: move the record out of the retry pile into a list the
    owner can read, with the reason attached.

    This files, it does not burn. The video (and its papers) stay exactly
    where they are — deleting media is the janitor's job on its own 2-day
    rule, never a side effect of a triage click. Never raises."""
    import datetime as _dtD
    import json as _jD
    try:
        _src = str(park_path or "")
        if not _src or not os.path.isfile(_src):
            return ""
        _dir = _dead_dir()
        try:
            _dir.mkdir(parents=True, exist_ok=True)
        except Exception:  # noqa: BLE001
            return ""
        _rec = _jD.loads(open(_src, encoding="utf-8").read() or "{}")
        if not isinstance(_rec, dict):
            _rec = {}
        _rec["dead_reason"] = str(reason or "")[:240]
        _rec["dead_by"] = str(by or "machine")[:40]
        _rec["dead_time"] = _dtD.datetime.now().isoformat(
            timespec="minutes")
        _rec["tries"] = park_tries(_rec)
        _dst = str(_dir / os.path.basename(_src))
        from safe_state import write_json
        _rec["v"] = 1
        if not write_json(_dst, _rec):
            return ""
        # Written, then the park is removed: a move that collided with its
        # own destination would leave the record in the retry pile looking
        # retired on the next read.
        try:
            os.remove(_src)
        except Exception:  # noqa: BLE001
            pass
        return _dst
    except Exception:  # noqa: BLE001
        return ""


def list_dead_letters() -> list:
    """Every retired park, newest first, as rows the owner can read.
    Never raises."""
    import glob as _gbD
    import json as _jD
    _rows = []
    try:
        for _p in _gbD.glob(str(_dead_dir() / "*.json")):
            try:
                _r = _jD.loads(open(_p, encoding="utf-8").read() or "{}")
                if isinstance(_r, dict):
                    _r["_path"] = _p
                    _rows.append(_r)
            except Exception:  # noqa: BLE001
                continue
        _rows.sort(key=lambda r: str(r.get("dead_time", "")), reverse=True)
    except Exception:  # noqa: BLE001
        pass
    return _rows


def gate_verdict_and_teeth(video_path: str) -> tuple:
    """(verdict, failed teeth) from THIS file's gate receipt, looking both
    beside the video and in output/ (the janitor moves the video; the
    receipt may not have moved with it). ("", []) when there is no receipt.
    Never raises."""
    import json as _jG
    try:
        _fp = str(video_path or "")
        if not _fp:
            return ("", [])
        for _cand in dict.fromkeys(
                [os.path.splitext(_fp)[0] + ".gate.json",
                 str(OUTPUT_DIR / (os.path.basename(_fp)[:-4]
                                   + ".gate.json"))]):
            try:
                if not os.path.isfile(_cand):
                    continue
                _gd = _jG.loads(open(_cand, encoding="utf-8").read()
                                or "{}")
                _fail = [str(x)[:60] for x in
                         (gd_fail_list(_gd) or [])]
                return (str(_gd.get("verdict", "")), _fail)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    return ("", [])


def gd_fail_list(gate_dict) -> list:
    """The failed teeth of a gate receipt, whichever key the writer used."""
    try:
        _f = gate_dict.get("failed")
        if isinstance(_f, list) and _f:
            return _f
        _out = []
        for _k, _v in (gate_dict.get("checks") or {}).items():
            try:
                if isinstance(_v, dict) and not _v.get("ok"):
                    _out.append(_k)
            except Exception:  # noqa: BLE001
                continue
        return _out
    except Exception:  # noqa: BLE001
        return []


def triage_rows() -> list:
    """One row per waiting park — what the machine knows about it right now.
    This is the triage table: same rows feed --triage on the PC and /parks
    on the phone, so the owner reads one truth, not two. Never raises."""
    import datetime as _dtT
    import glob as _gbT
    import json as _jT
    _rows = []
    try:
        for _rp in sorted(_gbT.glob(str(_park_dir() / "*.json"))):
            try:
                _r = _jT.loads(open(_rp, encoding="utf-8").read() or "{}")
                if not isinstance(_r, dict):
                    continue
            except Exception:  # noqa: BLE001
                continue
            _pre = bool(_r.get("pre_render"))
            _fp = "" if _pre else find_parked_video(str(_r.get("file", "")))
            _gv, _teeth = ("", []) if _pre else \
                gate_verdict_and_teeth(_fp or str(_r.get("file", "")))
            if _pre:
                _teeth = [str(x)[:60] for x in (_r.get("failed") or [])]
            # A PASS receipt can still carry checks that came out false --
            # the gate does not block on those. Printing them as "cut for"
            # on a row that says PASS is a table that contradicts itself,
            # so notes and cuts are two different fields.
            _notes = _teeth if (not _pre and _gv == "PASS") else []
            _blocking = [] if _notes else _teeth
            _c = park_tries(_r)
            try:
                _age = round((_dtT.datetime.now().timestamp() -
                               os.path.getmtime(_rp)) / 86400.0, 1)
            except Exception:  # noqa: BLE001
                _age = None
            _rows.append({
                "run_id": str(_r.get("run_id") or
                              os.path.basename(_rp)[:-5]),
                "topic": str(_r.get("topic") or _r.get("title") or "").strip(),
                "kind": "script" if _pre else "video",
                "file_found": bool(_fp),
                "file_at": _fp,
                "verdict": _gv,
                "failed": _blocking,
                "notes": _notes,
                "tries": _c,
                "strategies_left": strategies_left(_c),
                "age_days": _age,
                "error": str(_r.get("error", ""))[:120],
                "path": _rp})
    except Exception:  # noqa: BLE001
        pass
    _rows.sort(key=lambda r: -(r.get("age_days") or 0))
    return _rows


def find_park(run_id: str) -> str:
    """The park record for one run id (the phone triage page clicks a row,
    not the pile). Matches the sanitized file name first, then the run_id
    field. "" when nothing matches. Never raises."""
    import glob as _gbF
    import json as _jF
    try:
        _want = str(run_id or "").strip().lower()
        if not _want:
            return ""
        # park_upload names the file from the run id sanitized but NOT
        # lowered, so the guess has to keep the case the writer used. On this
        # PC a wrong-case guess still opens (Windows ignores case) and hands
        # back a path that isn't the real name; on the Mac it just misses and
        # the walk below is the only thing standing between the owner and
        # "nothing found" for a park he can see on screen.
        _flat = "".join(c for c in str(run_id or "").strip()
                        if c.isalnum() or c in "-_")[:60]
        _guess = str(_park_dir() / f"{_flat}.json")
        if os.path.isfile(_guess):
            return _guess
        for _p in _gbF.glob(str(_park_dir() / "*.json")):
            try:
                if _want in os.path.basename(_p).lower():
                    return _p
                _r = _jF.loads(open(_p, encoding="utf-8").read() or "{}")
                if _want == str(_r.get("run_id", "")).strip().lower():
                    return _p
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    return ""


def print_triage() -> str:
    """Owner-facing triage table (plain text, no phone needed).

    Rows that differ only in which run produced them are collapsed with an
    xN count: the pile holds the same topic parked seven times, and a table
    that repeats it seven times hides the one number that matters -- how
    many topics are actually waiting.
    """
    _rows = triage_rows()
    _dead = list_dead_letters()
    # B51 surfacing: the park pile is the page he already reads, so the
    # other kind of waiting -- promises made to viewers -- says its count
    # here too. Reads one file; never raises with the table.
    try:
        _pno = len(_promises_fold()[0])
    except Exception:  # noqa: BLE001
        _pno = 0
    if not _rows and not _dead:
        from safe_state import plural as _pl
        return ("triage: nothing parked, nothing retired."
                + (f" {_pl(_pno, 'promise')} still open — "
                   "python main.py --promises" if _pno else ""))

    _groups, _order = {}, []
    for _r in _rows:
        _key = (_r["kind"], _r["topic"].lower(), _r["verdict"],
                _r["file_found"], ",".join(_r["failed"]))
        if _key not in _groups:
            _groups[_key] = [_r]
            _order.append(_key)
        else:
            _groups[_key].append(_r)
    _lines = [f"TRIAGE — {len(_rows)} records, {len(_order)} topics waiting, "
              f"{len(_dead)} retired"]
    for _key in _order:
        _g = _groups[_key]
        _r = _g[0]
        _n = len(_g)
        _lines.append(
            f"  {_r['kind']:>5} x{_n} | {_r['topic'][:44]:<44} | "
            f"{_r['age_days']}d | "
            + (f"file {'FOUND' if _r['file_found'] else 'GONE'} "
               f"verdict={_r['verdict'] or 'no-receipt'}"
               + (f" (notes: {','.join(_r.get('notes') or [])[:40]})"
                  if _r.get("notes") else "")
               if _r["kind"] == "video" else
               f"teeth={','.join(_r['failed'])[:40] or '?'}")
            + f" | {tries_line(_r['tries'])} | left="
            + (",".join(_r["strategies_left"]) or "NONE (retire it)")
            + (f" | move=" + supervise_move(_r["strategies_left"],
                                            _r["failed"],
                                            _r["kind"] == "script")
               if "render" not in (_r["strategies_left"] or []) else ""))
    if _dead:
        _lines.append(f"  retired ({len(_dead)}):")
        for _d in _dead[:10]:
            _lines.append(f"    - {str(_d.get('topic') or _d.get('title'))[:44]}"
                          f" :: {str(_d.get('dead_reason', ''))[:70]}"
                          f" [{_d.get('dead_by', '?')} @ "
                          f"{_d.get('dead_time', '')}]")
    if _pno:
        _lines.append(f"  promises open to viewers: {_pno} "
                      f"(python main.py --promises)")
    return "\n".join(_lines)


def park_upload(run_id: str, file_path: str, title: str, description: str,
                tags, category_id: str, thumb_path, publish_at,
                error) -> str:
    """Quarantine a finished-but-unshipped video. Returns park path.
    Never raises."""
    try:
        import datetime as _dt
        import json as _j
        _dir = _park_dir()
        try:
            _dir.mkdir(parents=True, exist_ok=True)
        except Exception:  # noqa: BLE001
            pass
        _name = "".join(c for c in str(run_id or "run")
                        if c.isalnum() or c in "-_")[:60] or "run"
        _path = str(_dir / f"{_name}.json")
        from safe_state import write_json
        _record = {"v": 1, "run_id": str(run_id), "file": str(file_path),
                   "title": str(title), "description": str(description or ""),
                   "tags": tags or [], "categoryId": str(category_id or "22"),
                   "thumbnail": str(thumb_path or "") or None,
                   "publish_at": str(publish_at or "") or None,
                   "error": str(error or "")[:300],
                   "time": _dt.datetime.now().isoformat(timespec="minutes")}
        if not write_json(_path, _record):
            raise OSError("park record not saved")
        _set_ship(status="parked", park=_path, video_id="")
        _bar = "=" * 62
        print(f"\n{_bar}\n  !!! UPLOAD PARKED — VIDEO READY, NOT ON YOUTUBE !!!"
              f"\n  file : {file_path}\n  error: {str(error)[:160]}"
              f"\n  park : {_path}"
              f"\n  retry: python main.py --retry-parked"
              f"\n{_bar}\n")
        try:
            from failreceipt import emit as _emit
            _emit("youtube", error, "parked+retry-parked", -1.0, _path)
        except Exception:  # noqa: BLE001
            pass
        return _path
    except Exception:  # noqa: BLE001
        return ""


def ship_exit_code(res, status: str, asked_upload: bool) -> int:
    """0 only when this run owes the channel nothing and it got shipped.

    Two measured lies, both from 2026-11-04. First: an Arabic run printed
    "PIPELINE FAILED" with a traceback and exited 0, because the pipeline
    answers None on failure and the CLI branch threw the answer away. Second,
    attempt #5: the render was complete, the quality gate quarantined the
    upload, the banner shouted VIDEO READY, NOT ON YOUTUBE -- and the process
    still exited 0, because a parked run hands back the file path it never
    shipped. A waiter (or a cron, or the owner's phone) reading that 0 ships a
    video that does not exist. Never raises.
    """
    try:
        if res is None:
            return 1
        if asked_upload and str(status or "") != "shipped":
            return 1
        return 0
    except Exception:  # noqa: BLE001
        return 1


def night_exit_code(delivered: int, attempted: int, label: str,
                    error: bool = False) -> int:
    if error:
        print(f"{label}: incomplete check; {delivered}/{attempted} delivered.")
        return 1
    if attempted == 0:
        print(f"{label}: idle, nothing due (exit 3; no delivery claimed).")
        return 3
    print(f"{label}: {delivered}/{attempted} delivered.")
    if delivered == attempted:
        return 0
    return 2 if delivered else 1


def batch_exit_code(results, asked_upload: bool, label: str,
                    expected: int | None = None) -> int:
    delivered = sum(
        bool(row.get("output")) and row.get("status") in (
            ("shipped",) if row.get("upload", asked_upload)
            else ("shipped", "rendered_locally", "local"))
        for row in results)
    return night_exit_code(delivered,
                           len(results) if expected is None else expected,
                           label)


def ship_gate_unreadable(name: str, err) -> bool:
    """May this ship go out when the check that guards it did not run?

    B54b, and it reverses the two most expensive fail-opens in this file.
    Measured 2026-11-10: the verdict object is initialised to PASS before the
    gate is even called, so a gate that crashed left an unjudged video holding
    a PASS it never earned; and the hard-gate spine answered "shipping
    ungated, on record" -- true, and the record was the only consequence.

    Both sites carry the same defence in their comments: the night everything
    parked and nothing shipped. That defence is real and is kept here, but as
    an owner's explicit switch rather than as the machine's default:

        JOJO_GATE_UNAVAILABLE=ship-anyway

    A refused ship is not the parked-everything night, because the file is not
    lost: it is parked with its reason and the nightly door re-attempts it.
    Returns True only under the override. Never raises."""
    try:
        try:
            from safe_state import guard_unknown as _guS
            _guS(name, "stop",
                 f"{type(err).__name__}: {err}" if err is not None else "")
        except Exception:  # noqa: BLE001
            pass
        if (os.getenv("JOJO_GATE_UNAVAILABLE", "") or "").strip().lower() in (
                "ship-anyway", "1", "true", "yes"):
            try:
                from failreceipt import emit as _emitU
                _emitU("gate", f"{name} could not run; shipped under the "
                               "owner override JOJO_GATE_UNAVAILABLE",
                       extra=f"{type(err).__name__}: {err}"
                       if err is not None else "")
            except Exception:  # noqa: BLE001
                pass
            return True
        return False
    except Exception:  # noqa: BLE001
        return False


def park_ship_with_paper(*args, **kw) -> bool:
    """Park a ship, and never let the parking itself be the silent part.

    Every ship-time park in this file was wrapped in `except Exception: pass`
    -- including the one whose whole purpose is to leave a trail. Measured: six
    clicks in November died with a printed banner and no park record, so the
    nightly healer had nothing to re-attempt and the owner's only evidence was
    a scrollback he had already closed (task #153). The park still cannot
    break a run -- a run that cannot write paper is already failing -- but it
    can no longer fail quietly: a refused park is printed, receipted, and
    reported back to the caller. Never raises."""
    try:
        if not park_upload(*args, **kw):
            raise OSError("park_upload returned no record path")
        return True
    except Exception as _eP:  # noqa: BLE001
        print(f"   *** PARK PAPER FAILED ({_eP}) -- this video is shipped "
              "by nothing and parked by nothing. It will NOT be retried "
              "until a record exists. ***")
        try:
            from failreceipt import emit as _emitP
            _emitP("park", "park_upload itself raised; run has no record",
                   extra=f"{type(_eP).__name__}: {_eP}")
        except Exception:  # noqa: BLE001
            pass
        try:
            from safe_state import guard_unknown as _guP
            _guP("ship.park_paper", "stop", f"{type(_eP).__name__}: {_eP}")
        except Exception:  # noqa: BLE001
            pass
        return False


def retry_parked(only: str = "", outcome: dict | None = None) -> str:
    """Re-attempt every quarantined upload. Per-record isolation: one
    bad record never kills the rest. Prints a loud summary. Never raises.

    `only` narrows the run to one park (the phone triage page ships a row,
    not the pile): matched against run_id, case-insensitive, and a record
    that names a second topic is still only touched once.
    """
    import glob as _gb
    import json as _j
    import os as _o
    _outcome = outcome if outcome is not None else {}
    _outcome.update(delivered=0, attempted=0, error=False)
    _recs = sorted(_gb.glob(str(_park_dir() / "*.json")))
    if only:
        _want = str(only).strip().lower()
        _selected = []
        for _rp in _recs:
            try:
                if (_want in os.path.basename(_rp).lower()
                        or _want in str(_j.loads(
                            open(_rp, encoding="utf-8").read()
                            or "{}").get("run_id", "")).lower()):
                    _selected.append(_rp)
            except Exception:  # noqa: BLE001
                _outcome["error"] = True
        _recs = _selected
        if not _recs:
            _outcome["error"] = True
            return f"parked: nothing waiting under {str(only)[:40]!r}."
    if not _recs:
        return "parked: none waiting."
    _ok, _left = 0, 0
    for _rp in _recs:
        _outcome["attempted"] += 1
        try:
            _r = _j.loads(open(_rp, encoding="utf-8").read())
            if _r.get("pre_render"):
                # Script parked before any render: nothing to upload. B49
                # (law A8) changed what this line says: the parked draft is
                # no longer thrown away for a fresh lottery draw -- it is
                # repaired line by line and filmed, by --repair-parked here
                # or by the nightly heal. Still never an upload.
                _rep = _r.get("repair") or {}
                print(f"  parked PRE-RENDER (script teeth "
                      f"{(_r.get('failed') or [])}): {_rp} — left parked, "
                      f"nothing to upload. "
                      + (f"repaired draft on file "
                         f"({_rep.get('lines_changed', 0)} line(s) "
                         f"rewritten, teeth now "
                         f"{_rep.get('teeth_after') or 'clean'}"
                         + (", only the human review left"
                            if _rep.get('healed') else "")
                         + ")" if _rep else
                         "heal it: python main.py --repair-parked "
                         f"{str(_r.get('run_id', ''))[:40]}"))
                _left += 1
                continue
            _fp = find_parked_video(str(_r.get("file", "")))
            if not _fp:
                print(f"  parked GONE (file lost): {_rp}")
                _left += 1
                continue
            if _fp != str(_r.get("file", "")):
                # The janitor moved it; say where it is and remember that,
                # so the next reader does not call a live video "lost".
                _r["file"] = _fp
                _r["moved"] = "found in archive, pointer repaired"
                try:
                    from safe_state import write_json
                    _r["v"] = 1
                    if not write_json(_rp, _r):
                        raise OSError("relocated park record not saved")
                except Exception as exc:  # noqa: BLE001
                    print(f"  Park relocation not saved: {exc}")
                print(f"  parked RELOCATED -> {_fp[-58:]}")
            # A park is a video the machine turned down. Finding it again
            # must not become shipping it: every one of the 17 parks the
            # pointer repair just recovered carries a gate receipt that says
            # FAIL (measured 2026-11-03), so a retry that trusted the park
            # record alone would put rejected videos on YouTube.
            _gv = ""
            for _cand in dict.fromkeys(
                    [os.path.splitext(_fp)[0] + ".gate.json",
                     str(OUTPUT_DIR / (os.path.basename(_fp)[:-4]
                                       + ".gate.json"))]):
                try:
                    if os.path.isfile(_cand):
                        _gv = str(_j.loads(
                            open(_cand, encoding="utf-8").read()
                            or "{}").get("verdict", ""))
                        break
                except Exception:  # noqa: BLE001
                    continue
            if _gv != "PASS":
                # A park is a video the machine turned down on the evidence it
                # had, and the receipt keeps that evidence: the tooth names. So
                # when the door itself changes -- 2026-12-16, the merge gate
                # stopped parking on taste -- the pile is re-read against the
                # SAME receipt, not against a wish. A record with no tooth names
                # stays parked: nothing here overrules a truth tooth, and
                # --retry-parked still cannot invent a PASS it never earned.
                _fatD, _repD = ([], [])
                try:
                    _rcD = {}
                    for _candD in dict.fromkeys(
                            [os.path.splitext(_fp)[0] + ".gate.json",
                             str(OUTPUT_DIR / (os.path.basename(_fp)[:-4]
                                               + ".gate.json"))]):
                        try:
                            if os.path.isfile(_candD):
                                _rcD = _j.loads(open(
                                    _candD, encoding="utf-8").read() or "{}")
                                break
                        except Exception:  # noqa: BLE001
                            continue
                    _fatD, _repD = merge_teeth_split(_rcD.get("failed") or [])
                except Exception:  # noqa: BLE001
                    _fatD, _repD = ["receipt unreadable"], []
                if _gv == "FAIL" and not _fatD and _repD:
                    print(f"  parked SHAPE-ONLY ({_repD}): truth teeth and the "
                          f"file itself measure clean — shipping under the "
                          f"door that judges them now: {_rp}")
                else:
                    print(f"  parked REJECTED (gate verdict: {_gv or 'no receipt'}"
                          f", fatal {_fatD or 'none named'}): {_rp} — left "
                          f"parked. Re-render to fix it; --retry-parked does "
                          f"not overrule the quality teeth.")
                    _left += 1
                    continue
            # Grandfather probation: a parked file may duplicate an upload
            # that landed after parking. Re-air needs a rematch-PASS gate
            # file for THIS file; FAIL never re-airs.
            try:
                _gok, _gwhy = grandfather_ok(str(_r.get("file", "")),
                                             str(_r.get("title", "")))
                if not _gok:
                    print(f"  parked GRANDFATHER ({_gwhy}): {_rp} — left "
                          f"parked, not shipped twice")
                    _left += 1
                    continue
            except Exception:  # noqa: BLE001
                pass
            from upload_engine import (get_authenticated_service as _gas,
                                       upload_video as _uv)
            from upload_engine import load_localizations as _llR
            _yt = _gas()
            try:
                _locR = _llR(str(_r.get("file", "")))
            except Exception:  # noqa: BLE001
                _locR = {}
            _vid = _uv(_yt, _r["file"], _r.get("title", "JOJO Studio"),
                       _r.get("description", ""), _r.get("tags") or [],
                       category=_r.get("categoryId", "22"),
                       thumbnail_path=_r.get("thumbnail"),
                        publish_at=_r.get("publish_at"),
                        localizations=_locR)
            if not _vid:
                raise RuntimeError("upload returned no video id")
            _outcome["delivered"] += 1
            _ok += 1
            _record_upload(_vid, _r.get("title", ""),
                           str(_r.get("file", "")))
            # The variety clock has to know a park that shipped is a delivery,
            # not just an issue. studio_agents files mark_delivered on its own
            # lane; this lane used to record the upload and leave the served log
            # saying "issued", so the topic could be picked again tomorrow and
            # the shelf could never tell a finished video from a promise.
            try:
                from director import mark_delivered as _mkDR
                _mkDR(str(_r.get("topic") or _r.get("title") or ""), _vid)
            except Exception:  # noqa: BLE001
                pass
            try:
                from image_engine import VideoSourcingSystem as _VS
                _VS().mark_shipped_for_final(_r.get("file", ""))
            except Exception:  # noqa: BLE001
                pass
            try:
                _o.remove(_rp)
            except Exception:  # noqa: BLE001
                pass
            print(f"  parked SHIPPED: https://youtu.be/{_vid}")
        except Exception as _e:  # noqa: BLE001
            print(f"  parked STILL WAITING ({_rp}): {_e}")
            # An upload that was actually attempted and failed spends one
            # "ship" try. A park the quality teeth turned down spends
            # nothing — being rejected is not being close. And a vendor
            # that said "later" spends nothing either: a quota freeze ends
            # on its own, and a machine that retires videos because Google
            # was busy on Tuesday is a machine that buries good stock.
            _why = str(_e).lower()
            _transient = any(_k in _why for _k in (
                "quota", "429", "freeze", "timeout", "timed out",
                "connection", "tempunavailable", "503", "504", "500",
                "not due", "resume later", "rate"))
            if _transient:
                print("  vendor/transient failure — no try spent, "
                      "still waiting")
                _left += 1
                continue
            try:
                import json as _jF
                _r = _jF.loads(open(_rp, encoding="utf-8").read() or "{}")
                _n = bump_try(_r, "ship")
                _left_now = strategies_left(park_tries(_r))
                _r["tries"] = park_tries(_r)
                from safe_state import write_json
                _r["v"] = 1
                if not write_json(_rp, _r):
                    raise OSError("park attempt not saved")
                print(f"  ship try {_n}/{STRATEGY_MAX['ship']} spent."
                      + (f" Nothing left to try ({','.join(_left_now) or '—'}"
                         f")" if not _left_now else ""))
                if not _left_now:
                    _dl = dead_letter(_rp, f"out of strategies: last ship "
                                    f"attempt failed ({str(_e)[:110]})",
                                    by="retry-parked")
                    if _dl:
                        print(f"  parked RETIRED -> {_dl}")
            except Exception:  # noqa: BLE001
                pass
            _left += 1
    return f"parked: {_ok} shipped, {_left} still waiting."


def save_used_title(title: str):
    try:
        from safe_state import write_json
        used = load_used_titles()
        if title not in used:
            used.append(title)
            write_json(str(OUTPUT_DIR / ".used_titles.json"), used[-500:])
    except Exception as e:  # noqa: BLE001
        from safe_state import log_error
        log_error("save_title", e)


def load_used_lines() -> list:
    """Every script line ever shipped (kills cross-video word repetition).
    G-1: test waste filtered at load — history stays on disk, logic
    never sees it."""
    from safe_state import read_json
    data = read_json(str(OUTPUT_DIR / ".used_lines.json"), [])
    if not isinstance(data, list):
        return []
    try:
        from content_gen import is_test_waste as _w
        return [l for l in data if not _w(l)]
    except Exception:  # noqa: BLE001
        return data


def save_used_lines(lines: list):
    try:
        from safe_state import write_json
        from content_gen import is_test_waste as _w2
        used = load_used_lines()
        for line in lines:
            if line and line not in used and not _w2(line):
                used.append(line)
        write_json(str(OUTPUT_DIR / ".used_lines.json"), used[-2000:])
    except Exception as e:  # noqa: BLE001
        from safe_state import log_error
        log_error("save_lines", e)


def next_slots(n: int) -> list[str]:
    """Next n staggered release times (8:00 / 13:00 / 19:00 local), RFC3339."""
    from datetime import datetime, timedelta
    hours = [8, 13, 19]
    out, day = [], datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    while len(out) < n:
        for h in hours:
            slot = day.replace(hour=h)
            if slot > datetime.now() + timedelta(minutes=10):
                out.append(slot.astimezone().isoformat())
                if len(out) == n:
                    break
        day += timedelta(days=1)
    return out


def _quantity_is_honest(line, topic) -> bool:
    """Does the number in this line have a right to be on the page?

    The quantity rule was written to stop the critic from flattening good
    lines, and it did that job -- but it checked only that a digit existed.
    Measured 2026-11-03 on the GoDaddy Arabic run: the critic tried to drop
    "Their support ticket costs just $0.20 per request", a price no receipt
    in the research ever stated, and the rule defended it because defending
    digits is what the rule does. A fabricated number that survives every
    rewrite is the trash-video disease in one sentence, so an unreceipted
    world claim loses its protection and honest prose wins. The viewer's own
    spend or time ("45 min", "list it for $50") is not a claim at all, so
    those keep the protection exactly as before. Never raises: a broken
    check keeps the old behaviour, which is the safe half.
    """
    try:
        from quality_gate import line_figures_bare
        return not line_figures_bare(line, topic or "")
    except Exception:  # noqa: BLE001
        return True


def _repair_better(old, new, section, topic, niche):
    """Is the critic's rewrite actually better for the viewer?

    Measured 2026-11-01: on the thrift-flip draft the critic rewrote 5 of
    8 lines and every one of its replacements was FLATTER than what it
    replaced -- "Finish 1 piece in 45 min, list it for $50" became "That
    couch was listed and sold after the makeover", which carries no
    quantity at all. The teeth then parked it on credibility, twist and
    action_floor, so the "help" had cost the video three checks. The critic
    scores teaching, it does not proof-read against the slot rules, so its
    fixes are only taken when they keep what the original had:

    - no new money promise (script_ai already screens this; re-checked),
    - a checkable quantity survives if the original had one, and that
      quantity has a receipt behind it when it describes the world,
    - the subject is still named in the line,
    - a hook still satisfies the hook rule,
    - a method line still pays off the promise the teeth read there.

    Returns (True, reason) to accept, (False, reason) to keep the original.
    """
    import re as _re
    _old = str(old or "").strip()
    _new = str(new or "").strip()
    if len(_new) < 20:
        return False, "rewrite is a stub"
    try:
        from quality_gate import promise_figures as _pf
        # Refused when the money is a bare claim, kept when a page the
        # research read said that figure for this topic. Measured 2026-12-17
        # on run 12: the critic handed the proof line its receipted
        # "$145 billion", this door threw the rewrite out for naming money,
        # and the credibility tooth then parked the whole film for carrying no
        # number -- two guards with no line that satisfies both, so every
        # market-size topic died here whatever the writer chose.
        if _pf(_new) and not _quantity_is_honest(_new, topic):
            return False, "rewrite still promises money"
    except Exception:  # noqa: BLE001
        pass
    def _n3(_s):
        # 3+ letter words, singularised, so "sofas" still names "sofa". The
        # filter used to be 4+ letters, and that length rule is what quietly
        # vetoed law A6 (measured 2026-11-09): "Run the fan and let the room
        # cool down." repaired into "Angle the fan at the hot wall, not the
        # cold floor." came back REFUSED -- "stopped naming the subject" --
        # because on most topics the thing the viewer actually holds is
        # three letters (fan, bag, box, rod, gym, tax), and a 4+ filter is
        # blind to it in both lines. The guard then asks for the change and
        # refuses to keep it, which is the loop this law exists to close.
        return {w[:-1] if len(w) > 4 and w.endswith("s") else w
                for w in _re.findall(r"[a-z]{3,}", str(_s or "").lower())}
    _tw = _n3(topic)
    _ow = _n3(_old)
    # Grammar words are not subjects -- counting them as a naming match
    # would let an off-topic rewrite through. A 3-letter filter has to drop
    # the short function words too ("for", "not", "can"), or every "you can"
    # reads as a topic noun.
    _STOP = {"with", "this", "that", "from", "have", "will", "your", "into",
             "than", "then", "them", "they", "here", "when", "what", "make",
             "made", "just", "like", "over", "out", "about", "because",
             "could", "would", "should", "there", "every", "each", "some",
             "the", "and", "for", "not", "all", "any", "one", "two", "its",
             "him", "her", "she", "how", "why", "was", "are", "off", "let",
             "did", "does", "done", "can", "may", "must", "now", "too",
             "also", "more", "less", "same", "other", "get", "got", "put",
             "you", "our", "his", "who", "which", "while", "would", "than"}
    _nw = _n3(_new) - _STOP
    if _tw & _ow and not ((_tw & _nw) or (_ow & _nw)):
        # The original named the topic and the rewrite names neither the
        # topic nor any word the original carried ("couch"/"sofa" drifts,
        # so synonyms count).
        return False, "rewrite stopped naming the subject"
    if _re.search(r"\d", _old) and not _re.search(r"\d", _new):
        if section != "cta" and _quantity_is_honest(_old, topic):
            return False, "rewrite traded a checkable quantity for prose"
    # In the other direction, a repair may not bring in a figure the pages
    # never named. Measured live 2026-11-04 on the GoDaddy run -- line 5
    # scored 2, the critic "sharpened" it into "wait up to 5 minutes for the
    # guide's reply", no page anywhere says five minutes, and the arithmetic
    # tooth parked the video for a number the REPAIR invented. Teaching got
    # better; truth got worse. The guard only measures flatness, so it took
    # it. Refuse a new lie, keep the honest weaker line.
    try:
        from quality_gate import line_figures_bare as _lfb
        _old_bare = set(_lfb(_old, topic or ""))
        _new_bare = set(_lfb(_new, topic or ""))
        _fresh = sorted(_new_bare - _old_bare)
        if _fresh:
            return False, (f"rewrite invents "
                           f"{_fresh[:2]} the pages never said")
    except Exception:  # noqa: BLE001
        pass
    if section == "hook":
        try:
            from content_gen import ContentGenerator as _CG
            if not _CG(niche or "Finance")._hook_ok(_new, topic):
                return False, "rewrite fails the hook rule"
        except Exception:  # noqa: BLE001
            pass
    # Same rule, other slot. Measured 2026-11-06 02:19: the draft's method
    # line paid off its promise, a score-2 line elsewhere drew a repair that
    # replaced it with "Arrange a 2-meter workbench in your garage, lay...",
    # and hook_30s -- which reads the METHOD line, not the hook -- parked the
    # run. Nothing in this guard looked at the method line, so a repair could
    # quietly unpaid the video's promise.
    if section == "method":
        try:
            from content_gen import ContentGenerator as _CGP
            if not _CGP(niche or "Finance")._payoff_ok(_new, topic or ""):
                return False, "rewrite leaves the promise unpaid"
        except Exception:  # noqa: BLE001
            pass
    return True, "kept teaching, lost nothing"


# The rules that stay a veto. A claim this machine cannot tie to a page, a
# number the pages never read, a life this channel never lived, a proof with
# no source: those are not taste, and no amount of good writing wins the
# right to lie. Everything the other judges complain about is taste, measured
# against shapes nobody ever correlated with a view -- they rank and report,
# they do not kill.
SCRIPT_TRUTH_TEETH = ("evidence", "arithmetic", "lived_claim", "credibility",
                      # B36 (measured 2026-11-06): 12 of the 552 lines spoken
                      # by that day's 14 videos were the local brain's own
                      # notes-to-self. A line like "Maybe it's a typo?" is not
                      # weak writing a repair can punch up -- it is not a line
                      # at all, so it holds a veto with the truth teeth and
                      # the stage buys another draft instead of shipping it.
                      "reasoning_leak",
                      # Measured 2026-12-17: the watched source's own runtime
                      # aired as narration -- "This YouTube short runs 264.3
                      # seconds covering startup plans" -- and every existing
                      # tooth liked it. Describing the film the machine read is
                      # the same class of defect as thinking out loud: the
                      # sentence is not about the subject at all. critic_pass
                      # names such a line to the evidence critic so it is
                      # replaced where it was written; this tooth is what is
                      # left when the replacement still talks about the film.
                      "source_echo",
                      # B59 (measured 2026-11-10): 19 of the 31 titles on this
                      # channel's own files stop mid-sentence -- "Flipping free
                      # furniture from:", "5 side hustles 0:", "...with one
                      # 10-minute" -- and title_taste called every one of them
                      # tasty. The veto here is not about taste: whether a
                      # headline can end where it ends is decidable without an
                      # opinion, which is the same ground reasoning_leak stands
                      # on. Measured against the 60 topics this machine has
                      # really run, the lint leaves a clean title for 57 of
                      # them, so this veto costs 5% of clicks and saves the
                      # render quota on every one it catches.
                      "title_lint",
                      # The channel now names people, clubs, films and
                      # dynasties (owner, 2026-12-16: "any public figure,
                      # soccer players, actors"). A wrong number loses a
                      # viewer; a wrong sentence about a living person is
                      # something else entirely, and it is the one defect a
                      # re-edit cannot undo after the fact. An entity the read
                      # pages never named holds the ship.
                      "named_subject",
                      # A video can be true line by line and still say nothing.
                      # Measured 2026-12-16: with no shelf for the topic, the
                      # wide-lane writer filled all four steps with its own
                      # framing -- "one detail in X carries the weight, not the
                      # famous one" -- four sentences about a story that was
                      # never told, and every existing tooth passed it because
                      # nothing in it could be checked. An empty video is not a
                      # taste problem, and the cheapest place to learn it is
                      # before the render: park, and let the stage research or
                      # pick a topic this machine can actually read about.
                      "unsourced_beat",
                      # A story that was read off a creepypasta page is a story
                      # somebody invented, and the viewer has to be told which
                      # one it is. Measured 2026-12-16: TVzZoRBNY9Q ("Why the
                      # Swing Stops Moving") went PUBLIC with a shelf made of
                      # creepypasta.com and storymirror.com, cut and titled as
                      # an event, sending people into their own backyard at
                      # dusk. Truth teeth cannot catch this -- every one of
                      # them asks "does the page say so?", and a fiction page
                      # says whatever its author wrote. The fix is one honest
                      # sentence, so this veto costs the channel nothing
                      # except unlabelled invention.
                      "fiction_label",
                      # The same run, from the other direction: a story that
                      # gives the viewer an errand is a course upsell wearing a
                      # story, and on a ghost story it is a stranger telling a
                      # family to go outside at night. Measured 2026-12-16
                      # across the 23 storyboards on disk: the swing run is the
                      # only one that trips it, so the veto costs nothing that
                      # was ever worth airing.
                      "story_homework",
                      # The twin of the fiction door: a respectable shelf is not
                      # a receipt for the sentence that needs one. Measured
                      # 2026-12-16 on the public short Sn_C7yvSUTU (Garrett
                      # Reisman): the astronaut's page was wikipedia and
                      # nasa.gov, and the one line nobody could repeat -- that a
                      # flashlight found "a huge eyeball" outside the habitat --
                      # was cited to vt.co and ladbible.com. Content farms are
                      # allowed on the shelf for colour; they are not allowed to
                      # be the only page for what a person saw.
                      "source_authority")

# The same law past the render, which is where it was being broken. Measured
# 2026-12-16 on the live ship shift: a full video was built in 179s (script 79,
# voice 58, render 30, sound+merge 4), archived, audio-verified, thumbnail
# 100/100 -- and then parked by the merge gate on
# ['hook_30s', 'twist', 'action_floor', 'hook:50<70']. Four opinions about
# shape, zero facts about truth. main.py's own B59 block says a taste complaint
# "must not kill a click", quality_gate's docstring says the truth list lives
# HERE, and the door had no split at all: verdict FAIL meant park, so every
# tooth killed a video the script stage had been told not to kill. The gate now
# parks on what the FILE cannot be trusted for -- a lying claim, a broken mix, a
# silent gap, a reused clip, a caption the mouth does not say, a language
# edition that is not in the language -- and ships what is merely unexciting,
# with the complaints printed and the views casting the deciding vote.
MERGE_TRUTH_TEETH = SCRIPT_TRUTH_TEETH + (
    "audio", "silence", "no_repeat", "handshake", "calibration_state",
    # Measured 2026-12-17: the only gate-clean final on disk passed with all 8
    # of its cut-sheet rows saying score_basis "unjudged", and the owner's
    # harvest of that file was a gift bag under a water-bottle line. The machine
    # had the judge (torch and transformers both import, visual_matcher
    # .available() True) and never pointed it at the bytes it shipped. A film
    # cannot go PUBLIC asserting a picture matches a sentence that nothing
    # compared it to. quality_gate.pairing_floor holds the calibration for what
    # the cosine can and cannot see, which is why this vetoes an abstention and
    # not a low number.
    "pairing",
    # ...and the pairing was right. Measured 2026-12-17 on
    # Why_airplane_wings_bend_in_turbulence_20261216_223605: gate PASS 91, fatal
    # [], public, 69 views -- and the frame under "today's wings are longer and
    # thinner" is a woman on an aerial-yoga silk. CLIP scored that pairing 0.273,
    # which is HIGHER than the correct-footage median (0.220), so no threshold on
    # that axis can ever catch it. The machine already owns the instrument that
    # can: SmolVLM-500M, cached, used by the clip lane and never by the film lane.
    # quality_gate.eyes_floor asks it "is there an airplane wing in this picture?"
    # per line and needs two different objects to say no before it holds the ship:
    # measured 2026-12-17, that film's yoga frame is vetoed, the real wing footage
    # passes, and the text card and the follow-button CTA are recorded only.
    "eyes",
    # The words in the pixels, read. Measured 2026-12-17 on the same film: the
    # fact card at 34.0 s and the burned caption share the same rectangle, and
    # the OCR returned 'StaySTHUSTHE FLEK YOU' because two of our own layers are
    # printed on each other. Every tooth above it was green. A viewer cannot read
    # a caption that has its own card behind it, so this holds the ship. Frames
    # with no text, a script the reader cannot read (Arabic: PP-OCRv3 is
    # Chinese+Latin) and foreign words inside legitimate footage are recorded,
    # never vetoed. See quality_gate.text_floor.
    "text",
    # `bar` is deliberately NOT here, and was checked back in on 2026-12-16 and
    # taken out again the same day, by the battery. The score is a shape
    # opinion, so the law above decides it: measured on the four files that
    # went public that day -- 78, 80, 76 and 62 against bars of 74.5 and 70 --
    # the 62 was the swing short, and it shipped on a FAIL receipt that named
    # only opinions. What made adding the tooth wrong is the arithmetic: the
    # bar is the score against its own floor, so making it fatal turns every
    # scoring miscalibration into a locked channel. That is exactly the 21-day
    # silence test_park_resume.py records, where 11 finished videos sat parked
    # on ['hook_30s','twist','action_floor','bar:66<70']. The pressure belongs
    # where the number is still cheap to change: `_draft_teeth` ranks raw
    # drafts by their taste counts before one is kept, and the repair lane
    # reads `bar:NN<BB` off the receipt. Below-floor files are recorded and
    # repaired, never blocked at the last mile.
    # Mislabeling a video's audience is a promise to the platform and to a
    # parent, not a preference.
    "kids",
    # A translated edition that is not really in the tongue is a broken
    # artifact; the render cannot be trusted to have said the words.
    "arabic_dialect", "arabic_pacing", "arabic_tashkeel",
    "arabic_vowel_quality", "hindi_dialect", "hindi_pacing",
)


def merge_teeth_split(failed):
    """(fatal, reported) for the post-merge gate. Never raises.

    Matched on the name before its colon: the gate files receipts like
    "audio: NOT MEASURED" and "hook:50<70 (rework the method line)", and a
    truth tooth must stay fatal with its reason attached to it. Trimming to the
    bare key is what keeps a lie from escaping on a suffix.
    """
    try:
        _fatal, _reported = [], []
        for _x in (failed or []):
            _n = str(_x).split(":", 1)[0].strip()
            (_fatal if _n in MERGE_TRUTH_TEETH else _reported).append(str(_x))
        return _fatal, _reported
    except Exception:  # noqa: BLE001
        return [], []


def teeth_split(failed):
    """(truth, taste) for a list of teeth names: who gets a veto. Never
    raises."""
    try:
        _f = [str(x) for x in (failed or [])]
        _tr = [x for x in _f if x in SCRIPT_TRUTH_TEETH]
        return _tr, [x for x in _f if x not in SCRIPT_TRUTH_TEETH]
    except Exception:  # noqa: BLE001
        return [], []


def _draft_teeth(script, topic, niche) -> tuple:
    """(truth_fails, taste_fails, names) for one raw draft, read by the same
    script_teeth that will decide the park. Offline -- no calls, no audio,
    no render. Never raises."""
    try:
        from quality_gate import script_teeth as _stC
        _g = _stC(script, niche or "Finance", topic, "") or {}
        _f = [str(x) for x in (_g.get("failed") or [])]
        _tr, _ta = teeth_split(_f)
        return (len(_tr), len(_ta), _f)
    except Exception:  # noqa: BLE001
        return (0, 0, [])


def _park_line(line):
    """One draft line as the park record keeps it: the evidence contract, not
    just the words. A park that stored only {section, text} could never be
    repaired -- park_repair validates every line against the topic's saved
    snapshot, and a bare sentence has no quote to validate (measured the
    morning of 2026-12-08: the repair could name the weak lines and still
    write nothing, because the record it read had already thrown the sources
    away). Lines the contract rejects -- a template draft, a shape from before
    the contract -- are stored whole so the words they do have survive.

    Re-asking `draft_line` is lossless, not a rewrite: the binding is a digest
    of the six contract keys, so a line that carries extra keys (a storyboard
    back-reference) keeps the binding it arrived with. The teaching stamp is
    carried on purpose and re-sealed against the bytes being stored.
    Never raises.
    """
    try:
        from research_engine import (TEACH_KEYS, draft_line as _dlP,
                                     teach_of as _toP, teach_seal as _tsP)
        _row = _dlP(line)
        # The critic's read is bought with a model call, and a park that
        # dropped it made every repair pay for that call twice: the healed
        # draft reached `critic_pass` unstamped, so the review ran again on
        # words nobody had changed -- and died outright when the brain was
        # capped. Carry the stamp only while the six contract keys are
        # byte-identical to what the critic saw; a line whose words changed
        # loses the stamp instead of inheriting a verdict it never earned.
        _score = _toP(line)
        if _score and all(_row.get(_k) == line.get(_k) for _k in TEACH_KEYS):
            _seal = _tsP(_row, _score)
            if _seal:
                _row["teach"] = _seal
        return _row
    except Exception as _eL:  # noqa: BLE001
        # A contract rejection is expected here (template drafts, pre-contract
        # shapes). Anything else -- a typo, a bad import -- used to degrade
        # every park line in silence, which is how a misnamed alias made this
        # function store whole lines and never notice.
        if not isinstance(_eL, ValueError):
            print(f"   park line stored unnormalised: {type(_eL).__name__}: "
                  f"{str(_eL)[:90]}")
        import json as _jsL
        try:
            _jsL.dumps(line, ensure_ascii=False)
            _kept = {k: v for k, v in line.items() if k != "teach"}
            # A line the contract will not vouch for must not arrive at the
            # gate carrying a teaching verdict either.
            return _kept
        except Exception:  # noqa: BLE001
            return {"section": str(line.get("section", "")),
                    "text": str(line.get("text", ""))}


def park_script(run_id, topic, niche, script, final_title, fails, err,
                checks=None, telemetry=None) -> str:
    """Write the paper a script death leaves behind. No file exists yet, so
    this record is the only trace the click made -- and the only thing the
    recovery spine can heal later. Every script-stage death, the teeth or any
    of the nine doors in stage_script, comes through here. Returns the path
    written, "" when the write itself failed. Never raises."""
    try:
        import datetime as _dtP
        import json as _jsP
        _pdir = _park_dir()
        try:
            _pdir.mkdir(parents=True, exist_ok=True)
        except Exception:  # noqa: BLE001
            pass
        _pname = "".join(c for c in str(run_id or "run")
                         if c.isalnum() or c in "-_")[:60] or "run"
        _ppath = str(_pdir / f"{_pname}.json")
        from safe_state import write_json
        _record = {"v": 1, "run_id": str(run_id), "file": "",
                   "pre_render": True,
                   "title": str(final_title), "topic": str(topic),
                   "niche": str(niche),
                   "script": [_park_line(l) for l in (script or [])
                              if isinstance(l, dict)
                              and str(l.get("text") or "").strip()],
                   "failed": list(fails or []),
                   "checks": checks or {},
                   "hook_telemetry": telemetry or {},
                   "error": str(err)[:300],
                   "time": _dtP.datetime.now().isoformat(timespec="minutes")}
        if not write_json(_ppath, _record):
            raise OSError("script park record not saved")
        try:
            from failreceipt import emit as _emitP
            _emitP("gate", str(err), "pre-render park, quota saved",
                   -1.0, _ppath)
        except Exception:  # noqa: BLE001
            pass
        return _ppath
    except Exception:  # noqa: BLE001
        return ""


def park_repair(rec_path: str, outcome: dict | None = None) -> str:
    """B49 (law A8): run the line repair on the draft a park already paid
    for, instead of asking the drafter for another page on the same topic.

    The pile says what this door is worth: 64 script parks, 29 of them died
    on action_floor with a gate receipt that names the exact lines. The
    repair is the same evidence critic a fresh draft meets: every accepted
    fix replaces the WHOLE line (narration, section, claim type, source
    quotes, support note, demonstration requirement) and is re-validated
    against the topic's saved snapshot before it lands here. A park whose
    claims no longer match that snapshot is not repaired at all -- it is
    reported, because rewriting an unciteable sentence is how the pile grew.

    This reads the stored script, runs the evidence critic over it, reads
    every tooth again offline, and files the result in the park record as
    `repaired_script`. It renders nothing and uploads nothing: a park stays
    a park until a human signs the storyboard. The heal that follows re-files
    the repaired draft as a review seed (stage_script `seed_script`), which
    meets the same evidence door as any new draft -- the seed buys a reading,
    never a render.

    Returns one receipt line. Never raises.
    """
    import datetime as _dtR
    import json as _jsR
    _outcome = outcome if outcome is not None else {}
    _outcome.update(delivered=0, attempted=1, error=False)
    try:
        _r = _jsR.loads(open(rec_path, encoding="utf-8").read()) or {}
    except Exception as _eR:  # noqa: BLE001
        return f"repair: park unreadable ({_eR.__class__.__name__})"
    if not _r.get("pre_render"):
        return "repair: not a script park — the video already exists."
    _lines = [l for l in (_r.get("script") or []) if isinstance(l, dict)
              and str(l.get("text") or "").strip()]
    if not _lines:
        return "repair: this park left no script to repair."
    _topic = str(_r.get("topic") or _r.get("title") or "")
    _niche = str(_r.get("niche") or "Finance")
    # The park stored the draft WITH its evidence (source IDs, exact quotes,
    # the shot it claims to demonstrate). Repairing only the words used to
    # throw that away, so the seed the next heal films was a bare sentence --
    # and stage_script's seed door refuses exactly that. Keep the whole line.
    import copy as _cpR
    script = [_cpR.deepcopy(_l) for _l in _lines]
    from research_engine import (evidence_sources, load_cached,
                                 validate_draft_evidence)
    _research = load_cached(_topic)
    if not evidence_sources(_research):
        return ("repair: no source snapshot for this topic. A repair that "
                "cannot cite a page is a rewrite, so nothing was rewritten.")
    try:
        validate_draft_evidence(script, _research)
    except Exception as _eV:  # noqa: BLE001
        return (f"repair: these claims no longer match the saved source "
                f"snapshot ({str(_eV)[:90]}). Re-research before repairing.")
    _btr, _bta, _bf = _draft_teeth(script, _topic, _niche)
    _r.setdefault("repair_attempts", 0)
    _r["repair_attempts"] = int(_r.get("repair_attempts") or 0) + 1
    try:
        from script_ai import reset_critic_calls as _rcR
        _rcR("park repair")
    except Exception:  # noqa: BLE001
        pass
    # A cold read (the same draft scored with the topic withheld) used to be
    # bought here, on a run that was already dead, to feed numeric repair
    # rounds. Those rounds are retired, so the measurement had no reader left
    # and the paid call went with them.
    script = critic_pass(script, _topic, _niche, research=_research)
    try:
        validate_draft_evidence(script, _research)
    except Exception as _eA:  # noqa: BLE001
        return (f"repair: a rewrite lost its evidence ({str(_eA)[:90]}); "
                "the park record was left untouched.")
    _atr, _ata, _af = _draft_teeth(script, _topic, _niche)
    _before = [str(l.get("text", "")) for l in _lines]
    _changed = sum(1 for a, b in zip(_before, script) if a != b["text"])
    # No draft is filmable from this door. Since the evidence contract, the
    # FIRST truth tooth is "evidence" -- a claim this machine cannot verify --
    # and every unreviewed draft carries it, repaired or not. So a heal here
    # means "the only thing left is a human reading the sources", which is
    # the honest ceiling of an offline repair. Taste judges rank, they do not
    # veto (B19c); a remaining truth tooth is still a park.
    _healed = set(x for x in _af if x in SCRIPT_TRUTH_TEETH) <= {"evidence"}
    _r["repaired_script"] = script
    _r["repair"] = {"time": _dtR.datetime.now().isoformat(timespec="minutes"),
                    "teeth_before": _bf, "teeth_after": _af,
                    "truth_before": _btr, "truth_after": _atr,
                    "lines_changed": _changed, "healed": _healed,
                    "evidence_lane": True,
                    "sources_available": len(evidence_sources(_research))}
    try:
        from safe_state import write_json
        _r["v"] = 1
        if not write_json(rec_path, _r):
            raise OSError("repaired park record not saved")
    except Exception as _eW:  # noqa: BLE001
        return f"repair: receipt unwritten ({_eW.__class__.__name__})"
    _outcome["delivered"] = int(_healed)
    try:
        from failreceipt import emit as _emitR
        _emitR("repair", f"{_topic[:60]}: {_bf} -> {_af}",
               "repaired draft kept in the park record", -1.0, rec_path)
    except Exception:  # noqa: BLE001
        pass
    _say = (f"repair: {_topic[:44]}: {_changed} line(s) rewritten, teeth "
            f"{_bf or 'clean'} -> {_af or 'clean'}")
    return _say + (
        " — nothing left but the review: the next heal re-files THIS draft "
        "for you to read, it does not render it"
        if _healed else " — still a park (truth teeth stand)")


def repair_parked(only: str = "", limit: int = 3,
                  outcome: dict | None = None) -> str:
    """The `--repair-parked` door: park_repair over the pile, bounded.

    `only` names one park (run id, case-insensitive, the phone triage page
    ships a row). Without it, the OLDEST script parks that have never been
    repaired, up to `limit` -- each repair spends critic calls, so a 64-park
    pile is worked through over nights, not in one command that cages both
    brains (the 45-requests bug in CRITIC_CALLS_PER_RUN). A park that
    already holds a repaired draft is left alone here: the heal renders it,
    and a second repair would pay to argue with the first.

    Never renders, never uploads. Returns the receipts, one per line.
    """
    import glob as _gbX
    import json as _jsX
    _outcome = outcome if outcome is not None else {}
    _outcome.update(delivered=0, attempted=0, error=False)
    try:
        _recs = sorted(_gbX.glob(str(_park_dir() / "*.json")),
                       key=lambda _p: os.path.getmtime(_p))
    except Exception:  # noqa: BLE001
        _outcome["error"] = True
        return "repair: pile unreadable."
    _wantX = str(only or "").strip().lower()
    _pick = []
    for _xp in _recs:
        try:
            _xr = _jsX.loads(open(_xp, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            _outcome["error"] = True
            continue
        if not _xr.get("pre_render") or not (_xr.get("script") or []):
            continue
        if _wantX:
            if (_wantX in os.path.basename(_xp).lower()
                    or _wantX in str(_xr.get("run_id", "")).lower()):
                _pick.append(_xp)
        elif not _xr.get("repaired_script"):
            _pick.append(_xp)
    if not _pick:
        _outcome["error"] = _outcome["error"] or bool(_wantX)
        return (f"repair: no parked SCRIPT under {str(only)[:40]!r} "
                "(a finished video is --retry-parked's job)." if _wantX
                else "repair: nothing unrepaired in the script pile.")
    if not _wantX:
        _pick = _pick[:max(1, int(limit or 1))]
    _receipts = []
    for _xp in _pick:
        _outcome["attempted"] += 1
        _one = {}
        try:
            _receipts.append(park_repair(_xp, outcome=_one))
            _outcome["delivered"] += _one.get("delivered", 0)
        except Exception as exc:  # noqa: BLE001
            _receipts.append(f"repair: failed ({exc})")
    return "\n".join(_receipts)


def heal_seed_for(record, strategies_left) -> list:
    """Which draft the next heal re-files for one park record, [] = draw new.

    A repaired draft seeds only when the one tooth left on it is the
    evidence door -- no unreviewed draft can clear that tooth, so it is not
    held against the repair -- AND this park has its single rewrite try
    left. Spending the seed on a still-lying script, or twice on the same
    park, is the error-budget bug this spine was built to avoid. The seed
    buys a review of words this machine already fixed; it never buys a
    render, because stage_script stops at the storyboard door either way.
    A finished-video park has nothing to seed: its file already exists and
    its gate already spoke. Never raises.
    """
    try:
        if not (record or {}).get("pre_render"):
            return []
        _seed = (record or {}).get("repaired_script") or []
        if not isinstance(_seed, list) or not _seed:
            return []
        if not ((record or {}).get("repair") or {}).get("healed"):
            return []
        if "rewrite" not in list(strategies_left or []):
            return []
        return [dict(_l) for _l in _seed if isinstance(_l, dict)
                and str(_l.get("text") or "").strip()]
    except Exception:  # noqa: BLE001
        return []


def script_door(err) -> str:
    """Which of the nine script-stage doors an abort came through, so a park
    says what killed the click instead of quoting the traceback. Never
    raises."""
    _m = str(err or "").lower()
    for _key, _name in (("is filler", "filler"),
                        ("names its subject", "off_subject"),
                        ("twins a shipped", "twin"),
                        ("speaks code", "code_speak"),
                        ("non-ascii", "encoding"),
                        ("stacked for translation", "translation"),
                        ("no brain reachable", "brain_off"),
                        ("researched ai draft", "brain_off")):
        if _key in _m:
            return _name
    return "abort"


STAGE_ORDER = ("script", "voiceover", "sourcing", "render", "sound", "merge")
STAGE_FNS = (("stage_script", "script"), ("stage_voice", "voiceover"),
             ("stage_clips", "sourcing"), ("stage_render", "render"),
             ("stage_sound", "sound"), ("stage_merge", "merge"))


def death_stage(stages, tb="") -> str:
    """The stage that was running when a run died.

    The traceback comes first: the innermost frame that belongs to a stage
    function is the stage that raised. Measured 2026-11-06, the marks alone
    lied -- `stage_voice` marks "voiceover" softly BEFORE it synthesises the
    lines, so a voiceover that timed out was named a sourcing death. The
    marks stay as the fallback for a death with no traceback at all.
    Never raises."""
    try:
        for _ln in reversed(str(tb or "").splitlines()):
            for _fn, _nm in STAGE_FNS:
                if _fn in _ln:
                    return _nm
        _done = set(stages or {})
        for _n in STAGE_ORDER:
            if _n not in _done:
                return _n
        return "merge"
    except Exception:  # noqa: BLE001
        return "abort"


def _apply_audit_fixes(script, rep, topic, niche):
    """Replace the whole proposed claim and shot, never just its narration.

    A replacement lands only when both halves agree: the evidence says the
    new words are CITEABLE (rebound to a snapshot quote, own shot, same
    section), and `_repair_better` says they are not WORSE for the viewer.
    The first alone lets a perfectly sourced sentence flatten a line that
    taught something.

    Narration-only fixes are refused OUT LOUD. The retired numeric critic
    used to hand back {index: "new words"} with no evidence attached, and
    silently applying none of them read as "Audit: no repairs needed." -- a
    critic that answered and did nothing. The refusal stays behind so a future
    caller has to give the critic a snapshot to cite before it may move a
    sentence.
    """
    import copy
    from research_engine import draft_line
    changed = set()
    if not (rep.get("replacements") or {}) and (rep.get("fixes") or {}):
        raise RuntimeError("critic returned narration without evidence: a "
                           "rewrite has to carry its own source and shot")
    for index, replacement in (rep.get("replacements") or {}).items():
        if type(index) is not int or not 0 <= index < len(script):
            continue
        if script[index].get("_storyboard"):
            raise RuntimeError("EVIDENCE REQUIRED: reviewed narration cannot be rewritten")
        line = draft_line(replacement)
        if (replacement.get("_draft_binding") != line["_draft_binding"]
                or line["section"] != script[index]["section"]):
            raise ValueError("critic replacement has a stale evidence binding")
        if line != script[index]:
            # A quote can be perfect and the sentence still be worse. The
            # critic scores teaching and never proof-reads the slot, so a
            # rewrite has to keep what the line already had: the subject in
            # the sentence, a checkable quantity instead of prose, no figure
            # the pages never read, the hook rule, the promised payoff
            # (measured 2026-11-01: 5 of 8 "fixes" were flatter than what
            # they replaced and the video lost three checks to them).
            _better, _why = _repair_better(
                str(script[index].get("text") or ""), line["text"],
                line["section"], topic, niche)
            if not _better:
                print(f"   Kept line {index}: {str(_why)[:90]}")
                continue
            script[index] = copy.deepcopy(line)
            changed.add(index)
    return changed


def critic_pass(script, topic, niche, research=None, hook_target=""):
    """The evidence critic: a second brain re-reads the draft against the
    topic's saved source snapshot, replaces WHOLE lines (words + quote +
    shot) in place, and stamps each line it judged with its 1-5 read so the
    pre-render teeth judge teaching instead of re-counting digits
    (quality_gate.teach_floor).

    Runs on whichever script is CURRENT. It used to fire only on the first
    AI draft, and the coverage redraft then replaced `script` wholesale --
    so the lines that actually reached the gate had never been read by
    anyone (proven 2026-10-31: the redraft shipped "cash box grew to $63",
    an invented payoff, and parked on credibility + arithmetic).

    `research` is not optional. A line the critic may touch has to cite a
    page and name the shot that proves it, so a draft arriving here with no
    snapshot has nothing to check. The lane that used to accept that asked
    the critic for rewrites in words alone, then applied none of them -- so
    it now fails closed.

    An unreachable critic still returns the draft as it came: no rewrite
    lands, the lines keep their own quotes, and the gate judges them on its
    teeth. What is lost is the review, never the evidence.
    """
    if not script:
        return script
    if research is not None:
        from research_engine import teach_of as _toC, validate_draft_evidence
        from script_ai import audit_script
        validate_draft_evidence(script, research)
        # Name the lines the arithmetic tooth is going to park on: a digit no
        # page said, or one a page said about something else. Read by the
        # SAME measure the tooth uses (quality_gate.line_figures_bare,
        # cache-only), so the critic is asked to fix the lie before the gate
        # pays for finding it (the force law, measured 2026-11-06: line 4
        # scored 5 for teaching, never entered a round, and "250C" parked the
        # run). Offline, and empty is honest -- a draft with no bare figure
        # gets no accusation.
        _force = []
        try:
            from quality_gate import line_figures_bare as _lfbC
            for _i, _l in enumerate(script):
                if _lfbC(str(_l.get("text") or ""), topic or ""):
                    _force.append(_i)
        except Exception:  # noqa: BLE001
            _force = []
        # B36, restored 2026-12-15: a line that is the brain's own note-to-self
        # ("Hmm, the user is asking for 4 short concrete beginner steps") repeats
        # the subject, so every score reads it as good work -- measured 2026-11-06
        # on four of 14 clicked videos. The reasoning_leak TOOTH still parks such
        # a run, but the evidence rewrite dropped the call that named the line to
        # the critic, so a defect the repair lane can fix in place started costing
        # a whole click. Name it before the voice, where no downstream repair can
        # turn a memo into a step.
        try:
            from content_gen import reasoning_leak as _rlM
            _leaked = []
            for _i, _l in enumerate(script):
                if _rlM(str(_l.get("text", ""))):
                    if _i not in _force:
                        _force.append(_i)
                    _leaked.append(_i)
            if _leaked:
                print(f"   {len(_leaked)} line(s) are the brain's own thinking "
                      f"{_leaked} -- forcing a real line.")
        except Exception as _exc:  # noqa: BLE001
            _note_dark("critic.reasoning_leak", _exc)
        # One step further along the same seam: a line that reports on the film
        # the machine watched. Measured 2026-12-17, ship shift 8 -- the
        # source_echo tooth was registered fatal with no repair lane, so both
        # picks that wrote such a line parked at script, the shift spent all
        # three attempts and went out with no video. A tooth with no repair
        # turns a defect into a dark night, so the line is named to the critic
        # while it is still cheap to replace; the tooth stays as the backstop
        # for a critic that cannot produce a sourced line in its place.
        try:
            from content_gen import source_echo_lines as _seM
            _echoed = []
            for _i, _tx, _ph in _seM(script):
                if _i not in _force:
                    _force.append(_i)
                _echoed.append(_i)
                print(f"   Line {_i} talks about the film instead of the "
                      f"subject ({_ph!r}) -- asking for a real claim.")
        except Exception as _excE:  # noqa: BLE001
            _note_dark("critic.source_echo", _excE)
        if _force:
            print(f"   {len(_force)} line(s) carry figures the pages never "
                  f"read {list(_force)} -- asking the critic by number.")
        _held = [_toC(_l) for _l in script]
        if all(_held) and not _force:
            # Every line still carries a sealed teaching score, and a seal only
            # survives if the six contract keys are the bytes it was computed
            # from. A seal proves the words did not change under the score; it
            # is not a signature, which is why validate_storyboard still refuses
            # a stamp whose line has been edited. So the review this call would
            # buy has already been paid for: the repair lane re-ran the critic
            # over eight lines nobody had
            # changed, and on a capped brain that killed a draft whose only
            # fault was two edited sentences. Say it out loud -- an audit that
            # quietly does not run is the failure this function exists to stop.
            print(f"   Critic read reused for all {len(script)} lines from "
                  f"their sealed stamps "
                  f"(teaching {[int(h) for h in _held]}); no second review paid.")
            return script
        # THE OTHER HALF OF THE TEETH REPORT. quality_gate parks a draft on
        # action_floor for counting concreteness per line (specificity_scores)
        # and on hook_30s for an opener with no number and no stake, and until
        # 2026-12-15 nobody ever sent those line numbers back to the one call
        # that can rewrite them: the critic offered fixes for lines IT picked,
        # and the run paid a second cloud call to be told the same thing the
        # gate already measured (log 21:48: "Specificity: [1, 2, 0, 0, 1, 0, 0,
        # 0] (3/8 lines concrete)" -> parked on action_floor). Same measure,
        # same file, asked by number. Capped at three: the prompt allows five
        # fixes, and a critic asked to rewrite six lines answers four.
        _weak = []
        try:
            from content_gen import specificity_scores as _specC
            _sp = _specC(script) or []
            # Ascending index order already puts the opening breath (line 0)
            # at the front of the ask, so the cap keeps the hook and drops the
            # tail. A "reorder" step here measured as pure dead code.
            for _i, _v in enumerate(_sp):
                if _i in _force or int(_v or 0) > 0:
                    continue
                _weak.append(_i)
            _weak = _weak[:3]
        except Exception:  # noqa: BLE001
            _weak = []
        if _weak:
            print(f"   {len(_weak)} line(s) teach nothing concrete {_weak} -- "
                  "named to the critic by number, with the tested hook shape "
                  + ("in hand." if str(hook_target or "").strip()
                     else "not available to this run."))
        report = audit_script(script, topic, niche, force=_force,
                              weak=_weak, research=research,
                              hook_target=hook_target)
        for index, reason in (report.get("rejected") or {}).items():
            print(f"   Critic rewrite {index} rejected: {reason}")
        changed = _apply_audit_fixes(script, report, topic, niche)
        # The critic's 1-5 read is what quality_gate.teach_floor counts, so it
        # has to land on the line or the floor silently drops back to counting
        # words (which is how a teaching draft parked on action_floor after
        # 2026-12-08's evidence rewrite). The audit contract scores the words
        # it hands back, so the stamp describes the CURRENT line. It travels:
        # research_engine.write_storyboard_draft seals it into the plan and
        # storyboard_script hands it back to both gates, so the judgement this
        # call paid for is still there when the merge gate reads the file.
        _rejected = set(str(k) for k in (report.get("rejected") or {}))
        for _i, (_line, _s) in enumerate(zip(script,
                                             report.get("scores") or [])):
            # A score for a rewrite the harness threw out has no referent: the
            # line kept its old words, so stamping that number would let the
            # critic grade a draft it never saw. Leave it unstamped and the
            # floor counts the words it can actually read.
            if str(_i) in _rejected:
                continue
            try:
                if 1 <= int(_s) <= 5:
                    _line["teach"] = int(_s)
            except (TypeError, ValueError):
                continue
        validate_draft_evidence(script, research)
        print(f"   Evidence-linked editorial review: {len(changed)} replacements; "
              "claims and footage still await semantic review.")
        return script
    # The numeric lane is gone. It used to re-word a draft that has no
    # source snapshot: the critic answered with {index: "new words"} and
    # _apply_audit_fixes -- which refuses a rewrite carrying no quote and
    # no shot -- dropped every one of them while the run printed
    # "Audit: no repairs needed." A judge that answers and does nothing
    # is worse than one that is unreachable, so this lane fails closed.
    raise TypeError("critic_pass has one lane: the evidence critic. A draft with "
                    "no source snapshot has nothing to cite, so it cannot be"
                    "reviewed, only re-worded -- and re-wording is the retired"
                    "numeric lane.")


def print_guards(days: int = 30) -> str:
    """B54, the door: how much of a green night was actually measured.

    A pass, a fail and a check that could not run are three different states
    and this file spent years reporting the third as the first. Reads the
    guard ledger only; contacts nothing. Never raises."""
    try:
        from safe_state import guard_report as _grG
        return _grG(days=days)
    except Exception as _eG:  # noqa: BLE001
        return f"guards unreadable: {_eG.__class__.__name__}: {_eG}"


def print_outbox_door(days: int = 14) -> str:
    """B55, the door: what we meant to publish versus what we can prove
    went out. Reads only; never raises."""
    try:
        return print_outbox(days=days)
    except Exception as _eO:  # noqa: BLE001
        return f"outbox unreadable: {_eO.__class__.__name__}: {_eO}"


def _eastern_offset() -> str:
    """US Eastern UTC offset today (-04:00 daylight Mar-Nov, else -05:00).
    Pure date math, no tz database. Never raises."""
    try:
        from datetime import date as _dD
        _t = _dD.today()
        # DST: second Sunday Mar -> first Sunday Nov.
        def _nth(_y, _m, _n, _wd):
            _c = _dD(_y, _m, 1)
            _shift = (_wd - _c.weekday()) % 7 + 7 * (_n - 1)
            return _c.day + _shift
        _start = _dD(_t.year, 3, _nth(_t.year, 3, 2, 6))
        _end = _dD(_t.year, 11, _nth(_t.year, 11, 1, 6))
        return "-04:00" if _start <= _t < _end else "-05:00"
    except Exception:  # noqa: BLE001
        return "-05:00"


def next_slots_tz(n: int, multi_region: bool = False,
                  buffer_min: int = 10) -> list[str]:
    """G-4 release slots. Home lane: local 8/13/19 rotation (next_slots).
    Multi-region lane: alternate IST 19:00 (+05:30) and US-Eastern 19:00
    evenings, future-only. Zero quota, pure scheduler math. Never raises.
    """
    try:
        if not multi_region:
            return next_slots(n)
        import datetime as _dtM
        _local = _dtM.datetime.now().astimezone().tzinfo
        _now = _dtM.datetime.now().astimezone()
        out, _day = [], 0
        while len(out) < n and _day < 8:
            for _off in ("+05:30", _eastern_offset()):
                try:
                    _tz = _dtM.timezone(_dtM.timedelta(
                        hours=int(_off[:3]),
                        minutes=int(_off[0] + _off[4:])))
                    _there = (_now + _dtM.timedelta(days=_day)).astimezone(
                        _tz)
                    _slot = _there.replace(hour=19, minute=0, second=0,
                                           microsecond=0)
                    _back = _slot.astimezone(_local)
                    if _back > _now + _dtM.timedelta(minutes=buffer_min):
                        out.append(_back.isoformat())
                        if len(out) == n:
                            # Cross-zone day-boundary inverts IST/EST order
                            # (IST "today 19:00" can land tomorrow local while
                            # EST is still this evening): sort, never ship
                            # out of order. All entries share the local
                            # offset, so string sort == chronological.
                            return sorted(out)
                except Exception:  # noqa: BLE001
                    continue
            _day += 1
        return sorted(out) or next_slots(n)
    except Exception:  # noqa: BLE001
        try:
            return next_slots(n)
        except Exception:  # noqa: BLE001
            return []


#: How far one named evidence gap may send the machine back to reading. Per
#: refusal, not per run: a draft that keeps refusing while nothing new is
#: found would otherwise spend the night on lookups. Measured 2026-12-15:
#: groq answered a "5 AI tools every student must try" topic in 0.8s with
#: zero lines and six named gaps ("Exact excerpt listing ChatGPT features for
#: studying"), and the run parked as "no supported draft returned" -- while the
#: words that would have fixed it sat unread in stdout.
GAP_LOOKUPS = 5

#: Excerpts the drafter is shown. research_engine.evidence_sources() shows the
#: first N of the topic's facts, so a widened evidence set has to be ordered,
#: not just appended -- the gap-closers go first because they are what the
#: brain said it could not do without. Read from one place so the two cannot
#: drift apart.
try:
    from research_engine import SOURCE_WINDOW as EVIDENCE_WINDOW
except Exception:  # noqa: BLE001
    EVIDENCE_WINDOW = 8

#: Excerpts carried from each gap lookup. The window is eight, one refusal can
#: name five subjects, and a lookup that monopolises the window answers one
#: sentence and re-creates the other four -- so lookups are served round-robin
#: and the topic's own excerpts keep this many slots.
GAP_FACTS_PER_LOOKUP = 2
KEEP_TOPIC_FACTS = 3

#: How wide the window may get once a refusal has named its subjects. Measured
#: 2026-12-15 with every fix below already in: eight slots shared between three
#: topic excerpts and five named tools left two tools with a headline and a nav
#: label, and the refusal answered -- naming all five -- for the second time.
#: A five-subject demonstration needs two quotes per subject to say anything at
#: all, so the widening pass reads twelve. This is a bigger prompt, not a
#: looser law: a line still needs a quote out of the set to pass the gate.
GAP_WINDOW = 12

#: Words that name the artefact the prompt asked for rather than the subject
#: worth searching. "Exact excerpt listing ChatGPT features" is a lookup for
#: "ChatGPT features"; the prefix is instruction echo from the prompt's own
#: wording (script_ai._prompt asks for "exact excerpt" quotations).
_GAP_STOP = {"exact", "excerpt", "excerpts", "quote", "quotation", "citation",
             "source", "sources", "listing", "describing", "description",
             "detailing", "details", "explaining", "showing", "providing",
             "statement", "figure", "number", "numbers", "statistic",
             "supporting", "support", "needed", "need", "missing", "specific",
             "the", "an", "a", "of", "for", "that", "which", "any",
             # Measured 2026-12-15 in the parked topic's own gap and brief:
             # these are the words a refusal and a listicle headline are built
             # from. They ride on the end of a capitalised run ("Wolfram Alpha
             # Students") or stand alone as one ("Master", "Students"), and the
             # encyclopedia has no page called any of them.
             "student", "students", "people", "users", "beginners", "experts",
             "master", "usage", "mechanism", "mechanisms", "interface",
             "interfaces", "quantitative", "label", "labels", "results",
             "steps", "feature", "features", "claim", "claims", "lines",
             "script", "draft", "evidence", "topic", "content", "examples",
             # Sentence-initial words of the refusals themselves, measured in
             # tonight's two: "Explain the difference between ChatGPT and
             # Perplexity" must ask for the products, not for "Explain".
             "explain", "listed", "concrete", "verified", "verifiable",
             "official", "documented", "actual", "current", "recent", "clear",
             "named", "provided", "provide", "given", "required", "each",
             "every", "all", "both", "either", "several", "multiple"}


def _gap_query(gap: str) -> str:
    """Turn a named gap into the lookup that closes it. Drops the leading
    instruction-echo words only, and never returns an empty query."""
    try:
        _w = str(gap or "").replace(":", " ").split()
        _i = 0
        while _i < len(_w) - 1 and _w[_i].strip(".,;:()").lower() in _GAP_STOP:
            _i += 1
        return (" ".join(_w[_i:]) or " ".join(_w))[:120]
    except Exception:  # noqa: BLE001
        return str(gap or "")[:120]


#: A capitalised run inside a refusal: "Notion AI", "Wolfram Alpha", "ChatGPT".
#: research_engine._entities() glues a comma list into pairs ("ChatGPT
#: Perplexity") and the encyclopedia has no page called that, so the names a
#: gap points at are read off the capitalisation here instead.
_GAP_NAME_RE = re.compile(r"[A-Z][A-Za-z0-9]*(?:[ -][A-Z][A-Za-z0-9]*)*")


#: The words a refusal uses when it is describing evidence it REJECTED.
#: Measured 2026-12-16 on the live ship shift, verbatim:
#:   "Retrieved excerpts consist primarily of unrelated biographical entries
#:    (Gisela Schmidting, Fritz L'Allemand) and high-level summaries without
#:    concrete execution steps."
#: The gap lane read those names as a work order and spent five lookups --
#: ninety seconds and two brain calls -- reading wikipedia entries about German
#: film actors, for a topic about earning money. A refusal that names a thing as
#: an example of NOISE is not asking for that thing to be read; it is reporting
#: what already failed. Every name inside a clause carrying one of these cues is
#: therefore a verdict against, not a demand, unless the same name is also
#: demanded by a clean clause of the refusal.
_GAP_DISMISS = re.compile(
    r"\b(unrelated|irrelevant|off-?topic|biograph\w*|noise|instead of|"
    r"rather than|consists? primarily|consisted primarily|primarily of|"
    r"mostly|lacks?\b|lacking|without|do(?:es)? not (?:support|relate|pertin)|"
    r"not about|fail(?:s|ed)? to (?:support|address)|cannot support|"
    r"nothing? to do with)\b", re.I)


def _gap_verdicts(gaps) -> tuple:
    """(dismissed, demanded) name-keys carved out of the refusal's own clauses.

    A clause is a semicolon/newline-delimited piece of the gap text. Names in a
    clause that carries a rejection cue are dismissed; names anywhere else are
    demanded. Returns lowercase, whitespace-normalised keys so the caller can
    compare them against candidates it has already cleaned. Never raises."""
    _dismissed, _demanded = set(), set()
    try:
        for _g in list(gaps or []):
            _txt = str(_g or "")
            for _cl in re.split(r"[;\n]+", _txt):
                if not _cl.strip():
                    continue
                _names = {" ".join(str(_n).split()).lower().strip(" .-")
                          for _n in _GAP_NAME_RE.findall(_cl)}
                _names = {_k for _k in _names if len(_k) > 2}
                if _GAP_DISMISS.search(_cl):
                    _dismissed |= _names
                else:
                    _demanded |= _names
        return _dismissed - _demanded, _demanded
    except Exception:  # noqa: BLE001
        return set(), set()


#: Language that asks for the MEMBERS of a set the refusal did not name itself.
_GAP_LIST_CUE = re.compile(
    r"\b(list(?:ed|s)?|enumerat\w*|itemi[sz]ed|catalog\w*|aforementioned|"
    r"following|above-?mentioned)\b|"
    r"\b(?:each|every)\s+(?:of\s+)?(?:the\s+)?[a-z][a-z-]*\b|"
    r"\ball\s+(?:of\s+)?(?:the\s+)?(?:[a-z][a-z-]*\s+){0,2}[a-z][a-z-]*s\b",
    re.I)


def _gap_set_demand(gaps) -> bool:
    """True when the refusal asks for an enumerated set it did not itself name.

    2026-12-15 law: when it writes "the five tools listed in the sources", the
    sources are read for the members -- those names share no word with the topic
    because they ARE its subjects. The 2026-12-16 counter-case: a complaint that
    the excerpts are biographical noise is not a request for biographies.
    Clauses that carry a rejection cue are skipped, so a dismissal can never be
    the thing that opens the door. Never raises."""
    try:
        for _g in list(gaps or []):
            for _cl in re.split(r"[;\n]+", str(_g or "")):
                if not _cl.strip() or _GAP_DISMISS.search(_cl):
                    continue
                if _GAP_LIST_CUE.search(_cl):
                    return True
        return False
    except Exception:  # noqa: BLE001
        return False


#: The sentences that give away a biography rather than a product. Measured
#: 2026-12-16 in the corpus that poisoned the money run: "Gisela Schmidting
#: (* 3. April 1920 in Köln; † 11. August 2005 ...) war eine ..." and "That Can
#: Happen to Anyone is a 1952 West German comedy film directed by Paul
#: Verhoeven". A name that ONLY ever appears inside such a sentence is a person
#: the research lane stumbled over, not a subject the gap can be closed with --
#: and unlike a topic-word overlap test, this one cannot starve a real product
#: lookup: "ChatGPT" also sits in how-to sentences, so it stays clear.
_GAP_BIO = re.compile(
    r"\b(film|filme|movies?|cinema|kino|actor|actors|actress|schauspiel\w*|"
    r"regisseur|directed|director|starred|starring|cast|premiere|premieres|"
    r"novelist|singer|musician|painter|composer|athlete|politician|"
    r"born|died|geboren|gestorben|buried|"
    r"is a \d{4}|was a \d{4}|a \d{4} (?:film|comedy|drama|thriller|picture)|"
    r"\(\*|\u2020|\u2021|war eine|war ein)\b", re.I)


def _gap_bionames(text) -> set:
    """Lowercase names that appear ONLY inside biographical sentences."""
    try:
        _seen, _bio = {}, set()
        for _s in re.split(r"(?<=[.;!\n])", str(text or "")):
            _s = str(_s or "").strip()
            if len(_s) <= 12:
                continue
            _marker = bool(_GAP_BIO.search(_s))
            for _n in _GAP_NAME_RE.findall(_s):
                _k = " ".join(str(_n).split()).lower().strip(" .-")
                if len(_k) <= 3 or len(_k.split()) > 3:
                    continue
                _seen[_k] = _seen.get(_k, True) and _marker
        for _k, _only in _seen.items():
            if _only:
                _bio.add(_k)
        return _bio
    except Exception:  # noqa: BLE001
        return set()


#: Words that ride on the end of a capitalised run without being part of the
#: name: the brief's own heading "Wolfram Alpha How to build..." must ask for
#: "Wolfram Alpha", because the encyclopedia has no page called the tail.
_GAP_EDGE = {"how", "what", "why", "when", "where", "vs", "and", "or", "for",
             "in", "of", "the", "to", "a", "an", "is", "are", "do", "does",
             "can", "with", "your", "my", "best", "top", "new"}

#: The words a scraped page wears as chrome, not as a subject. Measured
#: 2026-12-16 on the live ship shift: the five lookups a money topic earned were
#: "Closing", "Compare", "Down", "First", "Home" -- nav labels and button verbs
#: lifted out of the page's own comma lists. They are what a list of links looks
#: like from the inside, so no amount of capitalisation scoring separates them
#: from a brand; the only thing that does is the word itself.
_GAP_NAV = {"home", "closing", "compare", "down", "up", "first", "second",
            "next", "previous", "back", "more", "less", "menu", "search",
            "apply", "install", "sign", "login", "log", "subscribe", "signup",
            "contact", "about", "overview", "faq", "help", "support", "shop",
            "buy", "rent", "pricing", "reviews", "submit", "continue",
            "get", "start", "learn", "read", "view", "share", "download",
            "upgrade", "trial", "plan", "plans", "features", "options",
            # Added 2026-12-16 after the shift spent read slots on "Check" and
            # "This": the verbs a page says AT the reader, and the words a video
            # says about itself. The veto needs every word of a name to be
            # chrome, so "Best Buy", "Check Point" and "Galaxy Note" stay.
            "check", "click", "tap", "see", "note", "watch", "visit", "select",
            "copy", "paste", "open", "add", "save", "follow", "comment",
            "like", "try", "use", "wait", "scroll", "subscribe", "today",
            "now", "below", "above", "here", "there", "this", "that", "these",
            "those", "video", "videos", "channel", "viewer", "viewers",
            "button", "link", "page", "website", "site", "post", "article"}

#: Grammar a refusal is built out of. _GAP_STOP holds the words that name the
#: ASK (excerpt, mechanism, evidence); this holds the words that carry a
#: sentence without naming anything, so a leftover phrase can be judged for
#: whether it still has a subject in it.
_GAP_FURNITURE = {"are", "is", "was", "were", "be", "been", "being", "am",
                  "it", "its", "this", "that", "these", "those", "there",
                  "here", "as", "at", "on", "by", "from", "into", "over",
                  "than", "then", "so", "no", "not", "nor", "only", "just",
                  "have", "has", "had", "would", "could", "should", "will",
                  "any", "all", "some", "such", "each", "which", "who",
                  "whom", "whose", "but", "if", "while", "about", "more",
                  "most", "other", "others", "one", "two", "three"}


def headline_subjects(text: str) -> list:
    """The words in a headline that a lookup could actually answer for.

    Measured 2026-12-16, shift 11: the pick "DO THIS To Make Money Online"
    cleared the evidence pre-flight, spent a whole crew run, and parked with
    "EVIDENCE REQUIRED: no supported draft returned; still missing -- the Hook
    requires a source that explicitly discusses a method or concept for making
    money online". A headline built entirely out of words a page says AT the
    reader has no subject, so no excerpt can ever support its opening claim.
    The gap lane got this law the same night (the _GAP_NAV shelf above,
    research_engine._distinctive); this applies it one stage earlier, where a
    refusal costs one pick instead of one shift.
    """
    from research_engine import _distinctive
    _out = []
    for _w in re.findall(r"[A-Za-z][A-Za-z0-9'\-]{2,}", str(text or "")):
        _l = _w.lower().strip("'")
        if _l in _GAP_NAV or _l in _GAP_FURNITURE or not _distinctive(_l):
            continue
        if _l not in _out:
            _out.append(_l)
    return _out

#: One or two capitalised words, the two shapes a list of subjects arrives in.
#: Kept shorter than _GAP_NAME_RE on purpose: measured 2026-12-15, a three-word
#: capture glued the next heading onto the product ("5) Wolfram Alpha Students"),
#: and the encyclopedia has no page called the glued tail. "Notion AI" and
#: "Wolfram Alpha" -- every tool the parked topic needed -- fit in two.
_GAP_ITEM = r"[A-Z][A-Za-z0-9]*(?:[ -][A-Z][A-Za-z0-9]*)?"

#: "Perplexity, Grammarly, Notion AI, or Wolfram Alpha" -- the shape a refusal
#: uses when it names the subjects it could not support.
_GAP_COMMAS = re.compile(_GAP_ITEM + r"(?:\s*,\s*(?:(?:and|or)\s+)?"
                         + _GAP_ITEM + r")+")

#: "1) ChatGPT 2) Perplexity 3) Grammarly" -- the shape the source pages use.
#: The delimiter is required so "5 AI Tools" in a headline is not read as an
#: enumeration; measured 2026-12-15 on the skilr excerpt of the parked topic.
_GAP_NUMBERS = re.compile(r"\d+[).]\s*(" + _GAP_ITEM + r")")


#: Page furniture a scraper hands back as an "excerpt": a nav label, a button,
#: an article headline. Measured 2026-12-15 inside a widened window: "Try
#: ChatGPT (opens in a new window) Login" and "Get Grammarly It's free" were
#: carried as evidence for two of five tools, beside two titles ("What is Notion
#: AI? And how to use it"). A headline names a page; it supports no claim about
#: how a tool works, and the draft said so.
_GAP_STUBS = re.compile(r"\(opens in|log ?in|sign ?up|subscribe|menu\b|cookie"
                        r"|privacy|follow us|share\b|buy now|shop\b"
                        r"|read more|download\b|newsletter|\bads?\b", re.I)
_GAP_MIN_CHARS = 45
#: Words that only appear in prose. A headline capitalises everything it can
#: ("How to Use Notion AI: Every Feature, Explained"), body copy cannot, so two
#: of these is the cheapest honest tell that the excerpt is a sentence and not
#: a link. 45 characters is where a nav label ends and a claim begins: "Get
#: Grammarly It's free" is 23, "Perplexity is a search engine founded in 2022."
#: is 46.
_GAP_PROSE = ("the", "a", "an", "of", "in", "to", "and", "is", "are", "was",
              "for", "with", "that", "from", "they", "it", "its", "on", "as",
              "by", "which", "when", "how")


def _gap_usable(fact) -> bool:
    """Could this excerpt carry a sentence of the script? Never raises."""
    try:
        _t = " ".join(str((fact or {}).get("text") or "").split())
        if len(_t) < _GAP_MIN_CHARS or _GAP_STUBS.search(_t):
            return False
        _ws = [str(_w).lower().strip(".,;:?!()\"'") for _w in _t.split()]
        return sum(1 for _w in _ws if _w in _GAP_PROSE) >= 2
    except Exception:  # noqa: BLE001
        return False


def topic_words(text) -> set:
    """The words a topic is really about: >=3 letters, lower case, no furniture.
    Lowered first: a set of furniture holding "that" never rejects a title's
    "That", and the topic's own case is not a fact about its subject."""
    try:
        return {_w.lower().strip("._+-") for _w in
                re.findall(r"[A-Za-z][A-Za-z0-9+._'-]{2,}", str(text or ""))
                if _w.lower().strip("._+-") not in _GAP_FURNITURE}
    except Exception:  # noqa: BLE001
        return set()


def _stems(words):
    """Each word cut back by up to three letters, so "hustles", "hustle" and
    "hustling" meet on "hustl" while "learn" never swallows "earn" -- an exact
    word match loses the first, and a plain substring match invents the second.
    Words shorter than four letters keep only themselves."""
    _out = set()
    for _w in words:
        _w = re.sub(r"[^a-z0-9+]", "", str(_w).lower())
        if not _w:
            continue
        if len(_w) < 4:
            _out.add(_w)
            continue
        for _cut in (0, 1, 2, 3):
            if len(_w) - _cut >= 4:
                _out.add(_w[:len(_w) - _cut])
    return _out


def _on_topic(fact, topic) -> bool:
    """Does this excerpt speak about THIS topic? Never raises.

    Presence is not relevance. Measured 2026-12-16 on the live ship shift: the
    autopilot asked whether anything usable existed, got "yes" from nine German
    film biographies that a money topic had dragged in through a broken anchor
    law, and spent the pick -- the count was honest and the corpus was about
    something else. An excerpt belongs to the topic when it repeats one of the
    topic's own words, or when it is hosted on the topic's own site: "Fiverr"
    earns a page at fiverr.com even where the copy never spells itself. A topic
    with no words to match is unmeasured, and unmeasured passes -- a gate that
    cannot read may not silently kill the shift's only chance at a video.
    """
    try:
        _tw = topic_words(topic)
        if not _tw:
            return True
        _body = _stems(re.findall(r"[A-Za-z][A-Za-z0-9+._'-]*",
                                  str((fact or {}).get("text") or "").lower()))
        if _body & _stems(_tw):
            return True
        _host = str((fact or {}).get("site") or "").lower()
        _host = re.split(r"[/:]", _host)[0].replace("www.", "")
        _dot = _host.split(".")[0]
        return bool(_dot) and any(_dot.startswith(_w) or _w.startswith(_dot)
                                  for _w in _tw)
    except Exception:  # noqa: BLE001
        return True


def _gap_pick(query: str, facts, limit: int = GAP_FACTS_PER_LOOKUP) -> list:
    """The excerpts from one gap lookup that may enter the window, best first.

    Carry the ones that spell the name the way the gap spelled it. Measured
    2026-12-15 on the lookup "Perplexity": the encyclopedia returns the
    information-theory measure first ("In information theory, perplexity is a
    measurement of how well a probability distribution ...") and the product
    line second ("Perplexity AI pulls answers from the web ..."). A sentence
    that never writes the name as a name cannot support a claim about the thing,
    and groq refused exactly that excerpt set with "Evidence for Perplexity as
    an AI tool usable by students". Case-sensitive on purpose: the lowercase
    word is the other meaning.

    A usable sentence beats a named stub. Eight slots and five subjects leave
    no room for a window full of buttons: the picks are ranked name-and-usable
    first, then usable, then everything that merely names the subject, so a
    lookup that returned only a headline still contributes rather than nothing.
    """
    _named, _other = [], []
    try:
        _q = str(query or "")
        for _f in list(facts or []):
            if _q and _q in str((_f or {}).get("text") or ""):
                _named.append(_f)
            else:
                _other.append(_f)
        _best = [_f for _f in _named if _gap_usable(_f)]
        _best += [_f for _f in _other if _gap_usable(_f)]
        _best += [_f for _f in _named if not _gap_usable(_f)]
        return _best[:max(0, int(limit))]
    except Exception:  # noqa: BLE001
        return list(facts or [])[:max(0, int(limit))]


#: What a refusal demands -> the words that make a lookup read that kind of
#: page. Measured 2026-12-15: gather("Perplexity") returns the information-
#: theory measure, while gather("Perplexity how to use") returns "Learn to use
#: Perplexity AI's source selector, Projects, and Pro features" -- an interface
#: label the script can cite. gather("Grammarly features pricing") returns a
#: customer's "20-30 hours a week ... cut by at least half", the number the
#: draft asked for. The bare brand name asks WHO it is; the demand word asks
#: what it DOES, and that is the half a demonstration script needs.
_GAP_DEMANDS = (
    # Measured 2026-12-17, run 13 attempt 3 ("Hello Around the World"): the
    # refusal asked for "specific greeting words or phrases from the listed
    # languages", which contains the word "steps", so the OLD table hung
    # "how to use" on every entity and the lane searched "Hungary how to use"
    # -- which returns a page about post-war squatters, not one hello. Five
    # lookups, 14 facts each, two carried, and the draft parked on an evidence
    # drought it could have quoted its way out of. A language gap asks for the
    # LANGUAGE, so the demand word names the thing wanted:
    # "Hungary greetings" / "Mexico greetings" both returned the greeting page
    # the script needed, measured on the live keyless lane.
    ("greeting", "greetings"), ("phrase", "phrases"),
    ("vocabulary", "vocabulary"), ("translation", "translation"),
    ("pronunciation", "pronunciation"),
    ("interface", "how to use"), ("step", "how to use"),
    ("usage", "how to use"), ("instruction", "how to use"),
    ("mechanism", "features"), ("feature", "features"),
    ("number", "pricing"), ("quantitative", "pricing"),
    ("metric", "review"), ("result", "review"))


def _gap_qualifier(gaps) -> str:
    """One demand word from the refusal, to hang on each entity lookup.
    First match wins; "" when the refusal asked for nothing classifiable,
    because a bare name still reads the encyclopedia page it needs."""
    try:
        _low = " ".join(str(_g or "") for _g in list(gaps or [])).lower()
        for _needle, _suffix in _GAP_DEMANDS:
            if _needle in _low:
                return _suffix
    except Exception:  # noqa: BLE001
        pass
    return ""


def _unverified_demand(script, err, research) -> str:
    """The words a draft claimed but the snapshot does not carry.

    `validate_draft_evidence` names the LINE and raises before any retry, so the
    demand has to be recovered from the draft itself: the offending quote first
    (it is the claim, verbatim, and the closest thing to what a page would say),
    the spoken line after it, and nothing at all for a refusal of another kind --
    so an unchanged-shape park stays exactly as honest as it was.
    """
    _m = re.search(r"line (\d+):", str(err or ""))
    # Measured 2026-12-16: the refusal was split into two honest sentences
    # (bytes on no page vs bytes under the wrong credit), and this matcher still
    # looked for the old single phrase -- so a parked draft filed no work order
    # and the next run started researching nothing. The demand has to survive
    # the wording of the door that produced it.
    _quote_refusal = ("quote is on no page" in str(err or "")
                      or "quote is not in the excerpt" in str(err or "")
                      or "quote is absent" in str(err or ""))
    if not _m or not _quote_refusal:
        return ""
    if not isinstance(script, list):
        return ""
    try:
        _line = script[int(_m.group(1))]
    except Exception:  # noqa: BLE001
        return ""
    if not isinstance(_line, dict):
        return ""
    try:
        from research_engine import (_quote_matches, draft_line,
                                     evidence_sources)
        _by = {s["id"]: s.get("text") or "" for s in evidence_sources(research)}
        for _ref in (draft_line(_line).get("support") or []):
            _q = str(_ref.get("quote") or "").strip()
            _txt = str(_by.get(_ref.get("source_id")) or "")
            if _q and not _quote_matches(_q, _txt):
                return _q
    except Exception:  # noqa: BLE001
        pass
    return " ".join(str(_line.get("text") or "").split())


def _gap_queries(gaps, limit: int = GAP_LOOKUPS, context: str = "",
                 topic: str = "") -> list:
    """The lookups that can close these gaps, best first.

    Measured 2026-12-15 on the sentence groq actually returned ("No source
    provides specific, verifiable mechanisms, numbers, or interface details for
    the five AI tools ... : ChatGPT, Perplexity, Grammarly, Notion AI, Wolfram
    Alpha"): asking it as one search reads an arxiv abstract about function
    calling, while asking "Grammarly" reads seven citable excerpts about what
    the tool does. A gap names what it needs; the names are the query.

    When the refusal points at "the five tools listed in the sources" without
    naming them -- which is what the second refusal on the same topic said --
    the sources are read for the names instead: the topic's own excerpt already
    lists ChatGPT, Claude, Gemini and Notion AI.

    Three gates on 2026-12-16, because that reading of the corpus is a shotgun:
    a name the refusal used as an example of the evidence it REJECTED is a
    verdict and not a work order; a name that only ever appears inside a
    biography is a person the research lane stumbled over, not a subject; and a
    word the page wears as chrome ("Home", "Sign Up") is a link. On the live
    ship shift the topic was "Earning money with Ai !" and the five lookups it
    earned were "Gisela Schmidting", "Gustav Knuth", "YouTube", "Earn Extra
    Money", "Fritz L" -- three German film actors scraped out of the cached
    biographical excerpts, ninety seconds and two brain calls spent on pages
    that cannot answer a gap about payout rates, while the gap itself stayed
    unfetched. None of the three gates touches a brand: "ChatGPT" sits in how-to
    sentences and keeps its slot, so the fix costs no real lookup.
    """
    _found = {}
    try:
        from research_engine import _distinctive
        _known = set()
        try:
            from content_gen import KNOWN_ENTITIES as _KE
            _known = {str(e).strip().lower() for e in (_KE or [])
                      if str(e).strip()}
        except Exception:  # noqa: BLE001
            _known = set()
        _all = " ".join([str(_g or "") for _g in list(gaps or [])]
                        + [str(context or "")])
        # What the refusal actually said, in its own words. A run found ONLY in
        # the scraped corpus is a word the page uses, not a subject the writer
        # asked for. Measured 2026-12-16 on the live ship shift: the five gap
        # lookups it earned were "Closing", "Compare", "Down", "First", "Home"
        # -- nav labels and button verbs from the page's own comma lists -- and
        # fifty seconds of reading bought excerpts about nothing while the
        # draft's real gap (a payout rate) stayed unfetched.
        _gap_blob = " ".join(str(_g or "") for _g in list(gaps or [])).lower()
        # The refusal's OWN verdicts, and the subject the run is about. Two
        # gates built on live measurements from 2026-12-16 (film-actor lookups
        # for a money topic, and five lookup slots spent on nav labels).
        _dismissed, _demanded = _gap_verdicts(gaps)
        _topic_words = {str(_w).lower() for _w in
                        re.findall(r"[A-Za-z]{2,}", str(topic or ""))
                        if str(_w).lower() not in _GAP_FURNITURE}
        # Names that live only inside life stories, read off the corpus the
        # refusal is complaining about.
        _bio = _gap_bionames(_all)
        # Does the refusal demand an ENUMERATED set ("the five tools listed in
        # the sources", "each of the platforms named above")? Only then does
        # hunting the corpus for the members of that set make sense; see the
        # list-cue rule in _consider.
        _list_cued = _gap_set_demand(gaps)
        _listed = {}
        for _seg in _GAP_COMMAS.findall(_all):
            for _part in str(_seg).split(","):
                _clean = " ".join(str(_part).split()).strip(" .-")
                for _c in ("and ", "or "):
                    if _clean.lower().startswith(_c):
                        _clean = _clean[len(_c):].strip(" .-")
                _key = _clean.lower()
                if 1 <= len(_key.split()) <= 2:
                    _listed.setdefault(_key, _clean)
        _numbered = {}
        for _it in _GAP_NUMBERS.findall(_all):
            _clean = " ".join(str(_it).split()).strip(" .-")
            _numbered.setdefault(_clean.lower(), _clean)
        _hits_all = {}
        _mid = {}
        for _m in _GAP_NAME_RE.finditer(_all):
            _key = " ".join(str(_m.group()).split()).lower().strip(" .-")
            _hits_all[_key] = _hits_all.get(_key, 0) + 1
            _pre = _all[:_m.start()]
            _before = _pre.rstrip()
            # A run counts as a subject when the text also puts it INSIDE a
            # sentence -- after a comma, a quote, or a lowercase word. Measured
            # 2026-12-15 on a live refusal: "During", "Real" and "Walk" each
            # reached the frequency bar by opening two headings, and the run
            # spent three of five lookup reads on pages about walking.
            if _before and "\n" not in _pre[len(_before):] and (
                    _before[-1] in ",;\"'([" or _before[-1].islower()):
                _mid[_key] = _mid.get(_key, 0) + 1

        def _repeated(_key):
            return _hits_all.get(_key, 0) >= 2 and _mid.get(_key, 0) >= 1

        def _consider(_raw, _score, _strict, _depth=0):
            _words = [str(x) for x in str(_raw).strip(" .,-").split()
                      if x.strip(" .,-")]
            while len(_words) > 1 and (
                    str(_words[-1]).lower() in _GAP_EDGE
                    or str(_words[-1]).lower() in _GAP_STOP):
                _words.pop()  # trim the heading tail, keep the name
            while len(_words) > 1 and str(_words[0]).lower() in _GAP_STOP:
                _words.pop(0)  # "Specific UI" is a demand about UI, not a name
            if not (1 <= len(_words) <= 3):
                return
            # A run must carry something worth a lookup: "No" and "AI" are
            # sentence furniture, and research_engine._distinctive holds the
            # genre words the encyclopedia cannot answer for.
            if not any(_distinctive(x) for x in _words):
                return
            _name = " ".join(_words)[:60]
            _key = _name.lower()
            if all(str(x).lower() in _GAP_STOP for x in _words):
                return  # "Exact Excerpt" -- instruction echo
            _known_hit = _key in _known
            _in_list = _key in _listed or _key in _numbered
            if not _known_hit and all(
                    str(x).lower().strip(" .,-") in _GAP_NAV for x in _words):
                return  # "Home", "Sign Up": page chrome, never a subject
            if _key in _dismissed or any(
                    _d.startswith(_key + " ") or _key.startswith(_d + " ")
                    for _d in _dismissed):
                # Named by the refusal as an example of the evidence it REJECTED.
                return
            if (not _known_hit and _key not in _gap_blob
                    and any(_b == _key or _key.startswith(_b + " ")
                            or _b.startswith(_key + " ") for _b in _bio)):
                # The name only ever appears inside a life story. Measured
                # 2026-12-16 on the live ship shift: the topic was side income
                # and the lookups that came back were "Gisela Schmidting",
                # "Gustav Knuth", "Fritz L" -- German film actors scraped out of
                # the biographical excerpts the research lane had let in, three
                # slots and sixty seconds spent on pages that cannot answer a
                # gap about payout rates. A brand that also sits in how-to
                # sentences is untouched, so this costs no real lookups.
                return
            if len(_words) == 1 and not _known_hit \
                    and _key not in _gap_blob and not _in_list:
                # "Apply", "Install", "During", "Real": one word, no brand the
                # machine knows, never named by the refusal, and standing in no
                # list -- it is a heading opener or an instruction echo, and a
                # lookup for it cannot answer a gap about payout rates. A word
                # that DOES stand in a comma list is kept: that is exactly how
                # "Perplexity, Grammarly, Notion AI" arrives, and 2026-12-16's
                # measured junk from those lists ("Closing", "Compare", "Home")
                # is now caught by _GAP_NAV and _gap_bionames instead, which
                # costs no real brand its slot.
                return
            if _strict and not (_known_hit or _in_list or _repeated(_key)):
                # A scraped page says "Students" once in a photo caption and
                # lists "ChatGPT, Perplexity, Grammarly" in its body. Only a
                # brand content_gen already knows, a name standing in a list,
                # or one the text keeps returning to is worth a lookup slot.
                return
            if len(_words) == 1 and not (_known_hit or _in_list) \
                    and not _repeated(_key):
                # The same law applies to the refusal's own words. Measured
                # 2026-12-15 on a live run: it read "During", "Real" and "Walk"
                # as subjects -- the capitalised first words of its headings --
                # and spent three of five lookup slots reading pages about
                # walking. A name is repeated AND used inside a sentence; a
                # heading word is only ever capitalised at the front of one.
                return
            _rank = _score + (3 if _known_hit else 0) + (4 if _in_list else 0)
            if _list_cued and _in_list:
                # The refusal asked for the members of a set: the names that
                # stand in the sources' lists ARE the answer, ahead of anything
                # scraped out of a heading.
                _rank += 3
            if _topic_words and {
                    _w for _w in re.findall(r"[a-z]{2,}", _key)
                    if _w not in _GAP_FURNITURE} & _topic_words:
                _rank += 2  # the run's own words name it: ask for it first
            _found[_key] = (_name, max(_rank, _found.get(_key, (None, 0))[1]))
            if len(_words) == 3 and _depth < 1:
                # The capitalisation matcher is greedy, so a three-word run can
                # glue a heading onto a product ("Wolfram Alpha Students"). The
                # first two words get their own shot at a lookup slot.
                _consider(" ".join(_words[:2]), _score, _strict, _depth + 1)

        for _g in list(gaps or []):
            for _cap in _GAP_NAME_RE.findall(str(_g or "")):
                _consider(_cap, 3, False)
        for _cap in _GAP_NAME_RE.findall(str(context or "")):
            _consider(_cap, 1, True)
        # The lists themselves are read directly: a refusal writing
        # "Perplexity, Grammarly, Notion AI, or Wolfram Alpha" is naming the
        # subjects it wants read, and a source page writing "1) ChatGPT
        # 2) Perplexity" is naming the five tools the topic is about.
        for _disp in list(_numbered.values()) + list(_listed.values()):
            _consider(_disp, 4, False)
        _ranked = sorted(_found.items(), key=lambda kv: (-kv[1][1], kv[0]))
        _out = [v[0] for _, v in _ranked][:max(1, int(limit))]
        if _out:
            return _out
        # Nothing searchable in the refusal or the sources. A whole sentence
        # is not a query (measured above), so it is only asked when it is short
        # enough to be a phrase rather than a paragraph -- and never when the
        # phrase is only grammar: "are missing for the claim" is what a refusal
        # sounds like with the subject removed, and searching it reads a page
        # about the word "claim".
        for _g in list(gaps or []):
            _q = _gap_query(_g)
            if not (_q and any(_c.isalpha() for _c in _q) and len(_q) <= 60
                    and _q not in _out):
                continue
            _ws = [str(_w).lower().strip(" .,;:") for _w in _q.split()
                   if _w.strip(" .,;:")]
            if all(_w in _GAP_STOP or _w in _GAP_FURNITURE for _w in _ws):
                continue
            _out.append(_q)
        return _out[:max(1, int(limit))]
    except Exception:  # noqa: BLE001
        return []



def _re_measure_storyboard(topic, niche, reason):
    """Look again at a draft the factory's own earlier review signed.

    A receipt is not permanent truth, it is the arithmetic of the engine that
    wrote it. When load_storyboard refuses a saved storyboard because the teeth
    moved -- or because no receipt is on it -- the run must not park for good on
    a file this machine produced itself: the machine review re-measures and
    re-signs it. A HUMAN attestation is different property. The promise belongs
    to the person who made it, so it is never overwritten here; it parks with
    the reason instead.
    """
    import research_engine as _R
    _rec = {}
    try:
        _rec = json.loads(_R.storyboard_path(topic).with_suffix(
            ".review.json").read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        _rec = {}
    if str(_rec.get("basis") or "") == "human-attestation":
        raise RuntimeError(
            "EVIDENCE REQUIRED: this storyboard carries a human review that the "
            f"current teeth cannot honour ({str(reason)[:150]}). Re-approve it, "
            "or let the machine review it from scratch.")
    from storyboard_review import review as _review_draft
    _ver = _review_draft(topic, niche=niche, budget_sec=240.0)
    if not _ver.get("ok"):
        _nfix, _ = _scrub_and_note(topic, _ver, "re-measure")
        if _nfix:
            _ver = _review_draft(topic, niche=niche, budget_sec=240.0)
    if not _ver.get("ok"):
        raise RuntimeError(
            f"EVIDENCE REQUIRED: re-measuring this saved storyboard failed "
            f"({str(_ver.get('why'))[:200]})")
    print(f"   Storyboard re-measured by the machine: {str(_ver.get('why'))[:90]}")
    return _ver


def _scrub_and_note(topic, ver, where="draft"):
    """Apply the repair a machine refusal asked for, and say it out loud.

    `storyboard_review.review` refuses with the line index and the exact
    unsourced token, so the refusal is a work order. This runs that order on
    the saved plan, prints what left, and returns how many lines changed so the
    caller can re-review. A repair that changes nothing is reported as nothing:
    the caller still parks, and the park paper keeps the original reason.
    """
    try:
        from storyboard_review import scrub_unsourced as _scrub
        _n, _changes = _scrub(topic, ver.get("checks") or {})
    except Exception as _eSb:  # noqa: BLE001
        _note_dark(f"storyboard.scrub.{where}", _eSb)
        return 0, []
    for _c in (_changes or [])[:6]:
        print(f"   Unsourced figure cut from line {_c['i']} ({_c['cut']}): "
              f"\"{_c['was'][:58]}\" -> \"{_c['now'][:58]}\""
              + (" | teaching stamp retired with it"
                 if _c.get("teach_retired") else ""))
    if _n:
        print(f"   Review asked for {_n} line(s) to lose an unbacked figure; "
              "re-reviewing the edited plan.")
    return _n, _changes


def _ship_title_into(meta, topic, niche, script, research, taken_titles):
    """Author the title this video ships with, or leave the metadata alone.

    research_engine.draft_metadata returns the topic string it was handed, and
    on the diet path the topic is a scraped YouTube headline -- another
    channel's click, worn by our video. content_gen.ship_title writes our own
    line from the research this run already read and vet it through shape,
    lint and taste. An author that cannot produce a vetted line hands the
    metadata back unchanged rather than promoting something unvetted, and a
    broken author is filed dark instead of silent. Returns (meta, note).
    """
    try:
        from content_gen import ship_title as _st
        # The hook lab already tested ten shapes for THIS topic and printed its
        # winner; the title lane never received it, so the line that reached
        # YouTube came from the brain lane's shortest lawful string instead.
        _tested = str((LAST_HOOK_LAB or {}).get("winner", "") or "").strip()
        _made, _note = _st(topic, niche, script, research, meta,
                           list(taken_titles or []), _tested)
    except Exception as _eTm:  # noqa: BLE001
        _note_dark("script.title_maker", _eTm)
        return meta, f"title maker could not run ({_eTm})"
    if not _made:
        return meta, _note or "no authored title"
    meta = dict(meta or {})
    meta["title"] = _made
    return meta, _note


def _voice_engine(v):
    """A voice setting as the engine names it, whether it arrived as a label.

    Measured 2026-12-18: the director stamps the storyboard with an engine id
    ("kokoro-heart") while app_settings.json carries the label the menu shows
    ("English Male - Brian (internet)"). The door compared those two strings
    with != and parked every shift, forever, on a machine doing nothing wrong.
    """
    from research_engine import voice_engine
    return voice_engine(v)


def _voice_tongue(engine_id):
    from research_engine import voice_tongue
    return voice_tongue(engine_id)


def _voice_door(plan, voice):
    """Why the reviewed storyboard refuses this voice, or "" when it accepts it.

    The law lives in research_engine.voice_conflict, next to the evidence
    contract it protects. Measured 2026-12-18: this door learned the
    label-vs-id truth and require_storyboard did not, so a shift printed
    "same tongue, promise unchanged", walked one stage on, and died in the gate
    -- two doors, one choice, two answers. A same-tongue difference continues,
    out loud; a different tongue is a different script and the review does not
    cover it.
    """
    from research_engine import voice_conflict
    return voice_conflict(plan or {}, voice)


async def stage_script(niche, topic, voice, title, taken_titles, taken_lines,
                       _mark, _chk, _crew, seed_script=None):
    """[1/6] Script + metadata. taken lists mutated in place. Out: (script, meta, final_title). Aborts via RuntimeError only.

    `seed_script` (B49, law A8) is a draft this machine already wrote and
    already paid for -- the repaired text a script park left behind. It
    enters as the single candidate, so the drafting lottery is skipped but
    every tooth downstream still reads it: the seed buys no pass.
    """
    from research_engine import storyboard_path, load_storyboard, storyboard_script
    if storyboard_path(topic).exists():
        try:
            _plan, _review = load_storyboard(topic)
        except RuntimeError as _eStale:
            # A draft with NO receipt is genuinely pending review -- park it with
            # the evidence demand, do not manufacture a machine review from a file
            # that was never measured. A receipt that will not load is different:
            # it is the engine's own earlier signature gone stale against teeth
            # that moved, which is this machine's job to re-measure, not the
            # topic's to sit parked on.
            if not storyboard_path(topic).with_suffix(".review.json").exists():
                raise
            _re_measure_storyboard(topic, niche, _eStale)
            _plan, _review = load_storyboard(topic)
        # A stale ruler can still LOAD (the arithmetic that broke the renderer
        # satisfied the arithmetic that approved it), so an exception is not the
        # only signal. The receipt names the ruler that signed it; if the engine
        # reading it now measures differently, the plan is re-measured here rather
        # than shipped to a render that parks on frozen-footage. Measured 2026-12-15:
        # a window-shift-v3 receipt loaded clean into the v4 engine and the render
        # died on Cut 0, because nothing re-measured a plan that merely loaded. A
        # machine-verified receipt written before rulers existed (no ruler field) is
        # equally unverifiable and re-measured too; a HUMAN attestation carries no
        # ruler and is left alone -- the promise belongs to the person, and
        # _re_measure_storyboard refuses to overwrite it anyway.
        try:
            from storyboard_review import RULER as _CUR_RULER, MACHINE_BASIS as _MB
        except Exception:  # noqa: BLE001
            _CUR_RULER, _MB = "", ""
        _got_ruler = str((_review or {}).get("ruler") or "")
        _stale = (_CUR_RULER and _got_ruler and _got_ruler != _CUR_RULER) or \
                 (_CUR_RULER and not _got_ruler
                  and str((_review or {}).get("basis") or "") == _MB)
        if _stale:
            _re_measure_storyboard(
                topic, niche,
                f"receipt ruler {(_review or {}).get('ruler') or 'none'} != "
                f"engine ruler {_CUR_RULER}")
            _plan, _review = load_storyboard(topic)
        if _plan["niche"] != niche:
            raise RuntimeError("EVIDENCE REQUIRED: niche differs from the "
                               "reviewed storyboard")
        _vwhy = _voice_door(_plan, voice)
        if _vwhy:
            raise RuntimeError(_vwhy)
        if _voice_engine(voice) != _voice_engine(_plan["voice"]):
            print(f"   Voice: reviewed in {_plan['voice']}, this run speaks "
                  f"{voice} -- same tongue, promise unchanged.")
        _meta = dict(_plan["metadata"])
        _reqT = " ".join(str(title or "").split())
        _gotT = " ".join(str(_meta.get("title") or "").split())
        if _reqT and _reqT.lower() != _gotT.lower():
            # The title maker authors the click, so a stored title is expected
            # to differ from the topic string it was made from. It may differ
            # only while it still names the same subject: two of the topic's
            # own content words survive in it. A stored title that drifted off
            # subject describes a different video and needs a new review.
            try:
                from content_gen import _topic_core as _tcT
                _coreT = set(_tcT(_reqT, niche).split())
                if not _coreT:
                    raise ValueError("empty core")
            except Exception:  # noqa: BLE001
                _coreT = {_w.strip(".,-:;?!\"'()").lower()
                          for _w in _reqT.split()} - {
                    "the", "a", "an", "of", "and", "to", "for", "in", "how",
                    "that", "with"}
            _hereT = [w.strip(".,-:;?!\"'()").lower() for w in _gotT.split()]
            _sharedT = sum(1 for _w in _coreT if any(
                _w in _h or _h in _w for _h in _hereT if len(_h) > 3))
            if len(_coreT) >= 2 and _sharedT < 2:
                raise RuntimeError("EVIDENCE REQUIRED: the requested title needs a new review")
        script = storyboard_script(_plan)
        LAST_PROVENANCE.clear()
        LAST_PROVENANCE.update(script="reviewed-storyboard",
                               research=("machine-checked-source-excerpts"
                                         if _review.get("basis") == "machine-verified"
                                         else "human-reviewed-source-excerpts"),
                               storyboard_sha256=_review["storyboard_sha256"],
                               reviewer=_review["reviewer"],
                               review_basis=_review.get("basis", ""),
                               review_checks=_review.get("checks_file", ""),
                               research_urls=[s["url"] for s in _plan["sources"]])
        LAST_HOOK_LAB.update(winner="", file="")
        _mark("script")
        _chk("script")
        return script, _meta, _meta["title"]
    if taken_lines is None:
        taken_lines = []
    for line_text in load_used_lines():
        if line_text not in taken_lines:
            taken_lines.append(line_text)
    # UNSTOCK-1: rotate the skeleton before drafting (never last).
    try:
        from script_ai import begin_draft as _begin
        _skel = _begin()
        print(f"   Skeleton: {_skel} (variety law — never last).")
    except Exception:  # noqa: BLE001
        _skel = "standard"
    script = None
    # READ BEFORE WRITE. Until 2026-11-03 the whole writing layer made ONE
    # outbound web call -- the Pexels footage search -- and every figure in
    # a script came out of a model's head. Measured on the shipped archive:
    # 8 finished videos, 2 topics, and lines like "I turned a $12 thrift
    # sofa into a sell-ready piece in 85 minutes", a life nobody lived. The
    # teeth never caught it because .claim.json receipts only police INCOME
    # figures; invented experience sails past them by design. So the topic
    # gets researched first, the facts travel with their URLs, and the draft
    # prompt is told those numbers are the only ones it may use.
    _facts_block = ""
    _research = {}
    _fb = None
    try:
        from research_engine import NO_FACTS_BLOCK as _NFB
        _facts_block = _NFB
    except Exception:  # noqa: BLE001
        _facts_block = ""
    try:
        from research_engine import as_prompt_block as _fb
        from research_engine import gather as _gather
        _research = _gather(topic, niche or "")
        # The watched source goes INTO the pack the writer must cite. Until now
        # the film that earned millions of views was named in the pick and never
        # opened by the writing lane: the draft cited an article about the
        # subject and copied no rhythm, no hook, no runtime from the thing that
        # actually worked. The graft adds one excerpt whose URL is the video,
        # copied verbatim from its transcript, plus the measured numbers.
        try:
            import source_watch as _swG
            _research = _swG.graft_into_research(_research, topic) or _research
            _swStamp = _research.get("source_watch") or {}
            if _swStamp.get("vid"):
                LAST_PROVENANCE["source_watch"] = {
                    "vid": _swStamp.get("vid"), "url": _swStamp.get("url"),
                    "status": _swStamp.get("status"),
                    "pairing": _swStamp.get("pairing") or "",
                    "duration": _swStamp.get("duration"),
                    "speech": _swStamp.get("speech"),
                    "words": _swStamp.get("words"),
                    "pace": _swStamp.get("pace"),
                    "tried": _swStamp.get("tried") or []}
                _pairTxt = {"own": "the pick's own film",
                            "subject": "a same-subject film",
                            "neighbour": "a same-niche SUBSTITUTE, not this "
                                         "subject"}.get(
                    str(_swStamp.get("pairing") or ""), "")
                print("   Source watch: the script is written against "
                      f"{_swStamp.get('url')} "
                      f"({_swStamp.get('status')}"
                      + (f", {_pairTxt})" if _pairTxt else ")."))
        except Exception as _eG:  # noqa: BLE001
            print(f"   Source watch skipped "
                  f"({type(_eG).__name__}: {str(_eG)[:60]}).")
        _facts_block = _fb(_research)
        LAST_PROVENANCE["research"] = str(_research.get("engine") or "none")
        LAST_PROVENANCE["research_urls"] = [
            str(f.get("url", ""))[:160]
            for f in (_research.get("facts") or [])][:6]
    except Exception as _eRs:  # noqa: BLE001
        print(f"   Research engine failed ({_eRs.__class__.__name__}: {str(_eRs)[:70]}).")
        if _fb is not None:
            _facts_block = _fb({"facts": []})
    if not (_research.get("facts") or []):
        raise RuntimeError("EVIDENCE REQUIRED: no supporting excerpts retrieved; no tutorial drafted.")
    from research_engine import validate_draft_evidence
    try:
        # The park pile is only worth keeping if the next draft reads it.
        # Nine parks on one topic, each blind, was the state of play on
        # 2026-11-03; this is the two lines that end the repeat.
        from research_engine import park_lessons as _pl
        _lessons = _pl(topic)
        if _lessons:
            _facts_block = f"{_facts_block}{_lessons}"
            print(f"   Park memory: teaching the draft from "
                  f"{_lessons.count(chr(10)) - 1} earlier rejection(s).")
    except Exception as _eLs:  # noqa: BLE001
        print(f"   Park memory skipped ({_eLs.__class__.__name__}).")
    # Read the shelf for its numbers, then tell the writer which ones it is
    # still not saying. Measured 2026-12-16 on "Space Shuttle Atlantis": three
    # runs parked -- twice on citations, then at the filler door with 1/8 lines
    # concrete -- on a shelf that literally printed "over 700 tiles", "October 3
    # to 7, 1985" and "135 shuttle missions". The tooth was right; the draft was
    # blind, so the figures are put in front of it by name.
    try:
        from research_engine import figure_demand as _fdQ
        _fign = _fdQ(_research)
        if _fign:
            _facts_block = f"{_facts_block}{_fign}"
    except Exception as _eFq:  # noqa: BLE001
        print(f"   Figure demand skipped ({_eFq.__class__.__name__}).")
    # The tested opening shape, computed once for every brain this stage asks.
    # An empty winner here means no shape passed the lab for this topic, not
    # that one was rejected: the storyboard branch clears the lab on purpose,
    # and that route never reaches this line.
    _hook_shape = str((LAST_HOOK_LAB or {}).get("winner") or "").strip()
    try:
        from script_ai import generate_ai_script, available as _ai_on
        if seed_script:
            # The park already holds a draft. Drawing four more on the same
            # topic pays the lottery again while the ticket that needed two
            # lines fixed burns in the pile (measured 2026-11-09: 64 script
            # parks, 29 of them one tooth short of a filmable script).
            script = [dict(_l) for _l in seed_script
                      if isinstance(_l, dict)
                      and str(_l.get("text") or "").strip()]
            if script:
                validate_draft_evidence(script, _research)
                print(f"   Seeded {len(script)} evidence-linked lines for review.")
        elif _ai_on():
            print("   Drafting from source excerpts and demonstration requirements...")
            script = generate_ai_script(topic, niche, taken_lines,
                                        taken_titles, hint=_facts_block,
                                        hook_target=_hook_shape)
            if script:
                validate_draft_evidence(script, _research)
                print("   Evidence-linked draft received; semantic review is still pending.")
    except Exception as e:  # noqa: BLE001
        print(f"   Draft unavailable ({e}); no template substitution.")
        # A rejected quote is a named demand, not a dead end. The gap lane below
        # reads for it and redrafts once; a refusal that names nothing searchable
        # files nothing and parks exactly as it did before.
        _demand = _unverified_demand(script, e, _research)
        if _demand:
            try:
                from script_ai import record_evidence_gap as _filegap
                if _filegap(_demand):
                    print(f"   Unsupported quote filed as a work order: "
                          f"\"{_demand[:70]}\"")
            except Exception:  # noqa: BLE001
                pass
        script = None
    # CLOSE THE LOOP the refusal opened. A brain that returns no lines and
    # names the excerpts it is missing has handed the factory a work order.
    # Reading for those words is free (the same wiki/vendor lane that found the
    # first six) and bounded: GAP_LOOKUPS lookups, one redraft, then the gates
    # decide. Before this, 4/4 series topics parked overnight on refusals whose
    # own text said what to fetch.
    _gaps = []
    try:
        from script_ai import evidence_gaps as _eg
        _gaps = [str(_g).strip() for _g in (_eg() or []) if str(_g).strip()]
    except Exception:  # noqa: BLE001
        _gaps = []
    if not script and not seed_script and _gaps and _fb is not None:
        _ctx = " ".join([str(topic or ""), str(_research.get("brief") or "")]
                        + [str(_f.get("text") or "") for _f in
                           (_research.get("facts") or [])])
        _queries = _gap_queries(_gaps, GAP_LOOKUPS, _ctx, topic)
        # The demand word rides on the lookup; the brand name alone selects the
        # excerpt. One lookup per named subject either way.
        _sfx = _gap_qualifier(_gaps)
        if _queries:
            print(f"   The draft named {len(_gaps)} missing excerpt(s); "
                  "reading for: " + ", ".join(_queries)
                  + (f" [{_sfx}]" if _sfx else "") + ".")
        _by_q = []
        for _q in _queries:
            try:
                _r2 = _gather((f"{_q} {_sfx}" if _sfx else _q),
                              niche or "", budget=20.0)
                _read = list(_r2.get("facts") or [])
                # Two per lookup, not all of them: the window is eight and a
                # refusal that names five tools needs a slot for each. Filling
                # it from one lookup answers one sentence and re-creates the
                # other four (measured 2026-12-15: the widened window held
                # ChatGPT twice and nothing for Perplexity, Grammarly, Notion
                # AI or Wolfram Alpha, and the redraw refused again).
                _got = _gap_pick(_q, _read, GAP_FACTS_PER_LOOKUP)
                _by_q.append(_got)
                print(f"   Gap lookup '{_q[:44]}': "
                      f"{len(_r2.get('facts') or [])} excerpt(s) read, "
                      f"{len(_got)} carried.")
            except Exception as _eG2:  # noqa: BLE001
                print(f"   Gap lookup '{_q[:44]}' could not run "
                      f"({_eG2.__class__.__name__}); filed as unread, not as "
                      "absent.")
        # Round-robin across the lookups, then capped: one excerpt per subject
        # before a second for any of them.
        _extra = []
        for _i in range(GAP_FACTS_PER_LOOKUP):
            for _lst in _by_q:
                if len(_lst) > _i:
                    _extra.append(_lst[_i])
        _extra = _extra[:max(0, GAP_WINDOW - KEEP_TOPIC_FACTS)]
        if not _queries:
            print("   The refusal named nothing searchable; nothing was read "
                  "for it. Parked as an evidence gap, not a render failure.")
        try:
            _have = list(_research.get("facts") or [])
            _seen = set()
            _fresh = []
            for _f in _extra:
                _u = str((_f or {}).get("url")) if isinstance(_f, dict) else ""
                if not _u or _u in _seen or _u in {
                        str(_h.get("url")) for _h in _have}:
                    continue
                _seen.add(_u)
                _fresh.append(_f)
            if _fresh:
                # Gap-closers first, the topic's own excerpts after: the brain
                # said which excerpts it could not do without, so its answers
                # get the head of the window.
                _keep = GAP_WINDOW - len(_fresh)
                _research["facts"] = (_fresh
                                      + (_have[:_keep] if _keep > 0 else []))
                # research_engine shows the first SOURCE_WINDOW of them; the
                # widening pass is allowed to show more, and says so.
                _research["window"] = GAP_WINDOW
                _facts_block = _fb(_research)
                # Tell the brain what changed. The redraft hands over the same
                # prompt shape it already refused, and a model that answered
                # "not present in the provided excerpts" re-reads and answers
                # it again (measured 2026-12-15, twice on one topic). The new
                # excerpts sit at the head of the window, so naming their span
                # is the one fact the second ask was missing.
                _facts_block = (f"NOTE: sources 1-{len(_fresh)} are new since "
                                "your last answer -- they were read for the "
                                "excerpts you said were missing. Answer from "
                                "this window as it stands now, not from the "
                                "window you last saw.\n\n" + _facts_block)
                print(f"   Evidence widened with {len(_fresh)} new "
                      "excerpt(s) from the named gaps; redrafting once.")
                script = generate_ai_script(topic, niche, taken_lines,
                                            taken_titles, hint=_facts_block,
                                            hook_target=_hook_shape)
                if script:
                    validate_draft_evidence(script, _research)
                    print("   Gap-closed draft received; semantic review is "
                          "still pending.")
                try:
                    # The park line must name what is STILL missing, not what
                    # the first refusal missed before the reading happened.
                    _gaps = ([str(_g).strip() for _g in (_eg() or [])
                              if str(_g).strip()] or _gaps)
                except Exception:  # noqa: BLE001
                    pass
            else:
                print("   The gap lookups found nothing new to read.")
        except Exception as _eR2:  # noqa: BLE001
            print(f"   Redraft after gap reading unavailable ({_eR2}); "
                  "no template substitution.")
            script = None
    ai_drafted = script is not None
    # D-10 provenance: the caller knows which brain wrote the script.
    # Lands in the sidecar so outcomes never learn template-grade rows
    # as if they were AI rows.
    try:
        LAST_PROVENANCE["script"] = "ai" if ai_drafted else "template"
    except Exception:  # noqa: BLE001
        pass
    # UNSTOCK-1: mark the ACTUAL skeleton (templates always standard).
    # UNSTOCK-3: mark the CTA goal (tracked with run_id at enqueue).
    try:
        from script_ai import mark_skeleton as _markS
        from script_ai import mark_cta_goal as _markC
        from script_ai import cta_goal as _cgG
        _used = _skel if ai_drafted else "standard"
        _markS(_used)
        LAST_PROVENANCE["skeleton"] = _used
        _goal = _cgG()
        _markC(_goal)
        LAST_PROVENANCE["cta_goal"] = _goal
    except Exception:  # noqa: BLE001
        pass
    if not script:
        raise RuntimeError(
            "EVIDENCE REQUIRED: no supported draft returned"
            + (f"; still missing {' | '.join(_gaps)[:300]}" if _gaps else "")
            + "; template substitution is disabled.")
    # The hook lab already tested ten openings for THIS topic before the run
    # lock was claimed; until 2026-12-15 its winner only ever reached the title
    # pool and the reply-bait comment, so the line the viewer actually hears at
    # 0:00 was untested. It goes to the critic as a shape to write toward, never
    # as words to air -- its figures came from a template.
    script = critic_pass(script, topic, niche, research=_research,
                         hook_target=str((LAST_HOOK_LAB or {}).get("winner")
                                         or ""))
    # Twin check FIRST: taken_lines must not yet contain this script
    # (every line trivially twins itself after appending).
    try:
        from content_gen import twin_score as _twin_score
        _twin = _twin_score(script, taken_lines)
    except Exception as e:  # noqa: BLE001
        _note_dark("script.twin_score", e)
        print(f"   Twin check could not run ({e}) — filed as unknown; 0.0 here "
              "means unmeasured, not original.")
        _twin = 0.0
    for line in script:
        if line["text"] not in taken_lines:
            taken_lines.append(line["text"])
    # Log the draft BEFORE gating: an aborted script must still be
    # debatable (proven: Groq's first draft died unseen at 0/8).
    for _i, _line in enumerate(script):
        print(f"     [draft{_i}] {_line['text'][:90]}...")
    # Twin alarm: 6 of 7 content lines word-for-word from shipped
    # videos means viewers get a rerun (proven: 3 Gap Framework videos,
    # channel questioned). CTAs excluded (follow-bait repeats by design).
    # Abort here in seconds, never after uploading a twin.
    try:
        print(f"   Twin score: {_twin} (overlap with shipped videos).")
        if _twin > 0.75:
            raise RuntimeError(
                f"Script twins a shipped video ({_twin * 100:.0f}% lines "
                f"recycled). Aborting before voiceover — pick a fresh "
                f"angle, not a sequel of the same words.")
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        _note_dark("script.twin_alarm", e)
        print(f"   Twin alarm could not run ({e}) — filed as unknown.")
    # About-nothing alarm: fewer than 2 of 8 lines naming the topic
    # means the script is about nothing (the Harry Potter render).
    # Dead-brain deformity (proven 10/10: ollama drafts at 1/8 and 4/8
    # while gemini 503s and groq empties): one constrained redraft
    # before any abort — a weak draft gets a second chance, a hopeless
    # topic still parks with the truth. Never after voiceover.
    try:
        from content_gen import topic_coverage, chain_score
        _cover = topic_coverage(script, topic)
        print(f"   Topic coverage: {_cover}/8 lines name the subject.")
        if _cover < 2:
            raise RuntimeError(
                f"Script needs subject review ({_cover}/8 lexical matches). "
                "No keyword-stuffed redraft substituted.")
        _chain = chain_score(script)
        print(f"   Chain score: {_chain} (linked-ness of the 8 lines).")
        # Ad-copy alarm: a line written by a product page for a product page.
        # Coverage, entities and specificity all LOVED the DANA printer
        # paragraphs at 03:37 on 2026-12-17 ("...using a DANA D9900 printer with
        # 108.3 mm print height"), because the numbers were real and the URL was
        # real. They are also an advertisement, and an advertisement is not a
        # video anybody chose to watch. Aborted before voiceover, same place the
        # twin alarm fires.
        try:
            from content_gen import ad_copy_lines as _adlines
            _ads = _adlines(script)
            if _ads:
                raise RuntimeError(
                    f"{len(_ads)} line(s) read as a vendor's product page, not "
                    "narration: "
                    + " | ".join(f"[{_i}] {_t[:60]} ({_w})" for _i, _t, _w
                                 in _ads[:2]))
        except RuntimeError:
            raise
        except Exception as _e:  # noqa: BLE001
            _note_dark("script.ad_copy", _e)
            print(f"   Ad-copy alarm could not run ({_e}) — filed as unknown.")
        if _chain < 0.5:
            try:
                from research_engine import voice_tongue_of as _vt4
                _vlang4 = _vt4(voice) if voice else "en"
            except Exception:  # noqa: BLE001
                _vlang4 = "en"
            if _vlang4 != "en":
                raise RuntimeError(
                    f"Script too stacked for translation (chain {_chain}). "
                    "Review the explanation before translating; no score-driven redraft.")
            else:
                print("   WARNING: lines feel stacked, not chained — "
                      "voiceover may sound like strangers. Continuing.")
        # Entity alarm: AI drafts invent confident-sounding products
        # ("SynthWriter", "VisionForge" — Groq, live). Templates can't
        # lie (no proper nouns), AI can. Flagged for human eyes, never
        # auto-aborted — verification takes seconds, a lie costs trust.
        from content_gen import unverified_entities as _unver
        _ents = _unver(script)
        if _ents:
            print(f"   WARNING: unverified names: {', '.join(_ents)} — "
                  f"confirm before upload.")
        # Fluff alarm: fewer than 2 of 8 lines carrying anything
        # concrete (numbers, units, payoffs) means 4 minutes of
        # filler. Aborts here, same philosophy as the coverage gate.
        from content_gen import specificity_scores
        _spec = specificity_scores(script)
        _n_spec = sum(1 for s in _spec if s >= 1)
        print(f"   Specificity: {_spec} ({_n_spec}/8 lines concrete).")
        if _n_spec < 2:
            # The park record is what the next draft reads, so it has to carry
            # the fix and not just the verdict: which numbers the shelf offered
            # and this script never said.
            try:
                from research_engine import (shelf_figures as _sfQ,
                                             _FIG_NUM_RX as _frx)
                _said = " ".join(str(_l.get("text") or "") for _l in script)

                def _num(_f):
                    _m0 = _frx.search(_f)
                    return _m0.group(0) if _m0 else ""

                _miss = [f for f in _sfQ(_research, 6)
                         if _num(f) and _num(f) not in _said]
            except Exception:  # noqa: BLE001
                _miss = []
            raise RuntimeError(
                f"Script is filler ({_n_spec}/8 lines concrete; the shelf "
                f"carried {', '.join(_miss[:4]) if _miss else 'no figures'} "
                "this draft never spoke). Aborting before voiceover — retry "
                "for a sharper draft.")
        if _n_spec < 4:
            print("   WARNING: fluffy script — voiceover may sound "
                  "generic. Continuing.")
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        _note_dark("script.coverage", e)
        print(f"   Coverage check could not run ({e}) — filed as unknown. The "
              "merge gate reads the same script again.")
    # Code-speak repair: viewers hear words, not syntax. Backticks,
    # URLs, markdown and endpoint-jargon get ONE audit rewrite here —
    # before a single second of voiceover burns. Still code after
    # that = abort with the truth (proven: a render died at sourcing
    # over 'image-search endpoint' lines, starving the upload).
    try:
        import re as _reC
        _codely = [i for i, l in enumerate(script)
                   if _reC.search(r"[`]|https?://|!\[\]\(\)|\bendpoint\b",
                                  l.get("text", ""))]
        if _codely:
            print(f"   Code-speak lines {_codely} — one audit rewrite.")
            try:
                from script_ai import audit_script as _auditC
                _repC = _auditC(script, topic, niche, research=_research) or {}
                _apply_audit_fixes(script, _repC, topic, niche)
                validate_draft_evidence(script, _research)
            except Exception as _ae:  # noqa: BLE001
                print(f"   Code repair skipped ({_ae}).")
            _still = [i for i, l in enumerate(script)
                      if _reC.search(r"[`]|https?://|!\[\]\(\)|\bendpoint\b",
                                     l.get("text", ""))]
            if _still:
                raise RuntimeError(
                    f"Script speaks code (lines {_still}) — unfilmable "
                    f"and unspeakable. Aborting before voiceover.")
            print("   Code-speak repaired — continuing in human.")
    except RuntimeError:
        raise
    except Exception as _e:  # noqa: BLE001
        _note_dark("script.code_speak", _e)
        print(f"   Code-speak check could not run ({_e}) — filed as unknown.")
    # Foreign-glyph guard. The prompt orders plain characters and models
    # disobey (proven: CJK slipped into a shipped candidate on 10/13); a glyph
    # the font lacks reads as tofu in the caption and the voice engines choke on
    # it. This law existed in the shipped copy and vanished from stage_script in
    # the storyboard rewrite -- no live file mentions it, so it is restored here
    # BEFORE the draft is written to the storyboard, because an attestation under
    # unspeakable pixels is worse than a parked click.
    # Scoped to the scripts this channel cannot speak: Arabic is an edition this
    # machine ships on purpose, so a plain "ASCII only" test would abort every
    # Arabic run (measured: 72 of the 1,511 shipped lines are Arabic).
    try:
        import re as _reA2
        _badch = _reA2.compile(r"[^\x00-\x7F\u0600-\u06FF\u0750-\u077F"
                              r"\uFB50-\uFDFF\uFE70-\uFEFF\n\r\t]")
        _dirtyA = [i for i, _l in enumerate(script)
                   if _badch.search(str(_l.get("text", "")))]
        # Repair the marks before asking anyone to rewrite the words. A curly
        # apostrophe, an arrow and a quotation mark are typography; the claim on
        # the line is the evidence the crew sealed against an excerpt, and a
        # full-script redraft is free to throw all of it away. Measured
        # 2026-12-16 01:52: it did exactly that -- the best draft of the shift
        # parked on lines [0, 4] while the redraft returned nothing at all.
        # A repaired line is adopted only when it is clean, still says every word
        # it said, and still passes the evidence seal; otherwise the draft keeps
        # its own words and the redraft lane answers the rest.
        #
        # The helpers are imported inside the dirty branch: a draft of plain text
        # must not gain a module dependency, and a suite that stubs content_gen
        # with the handful of names it exercises would otherwise lose the whole
        # guard to an ImportError (measured 2026-12-16 in
        # test_storyboard_pipeline: the guard died before it could read a line).
        if _dirtyA:
            from content_gen import speakable as _spkA, speech_preserving as _kspA
            _fxA = [_spkA(str(_l.get("text", ""))) for _l in script]
            _badA = [i for i, _l in enumerate(script)
                     if _badch.search(_fxA[i]) or not _fxA[i].strip()
                     or not _kspA(str(_l.get("text", "")), _fxA[i])]
            if _badA:
                print(f"   Lines {_badA} carry characters no replacement can "
                      "answer for -- a foreign script is a rewrite, not a mark.")
            else:
                from research_engine import draft_line as _dlA
                import copy as _cpA
                _candA = [_cpA.deepcopy(_l) for _l in script]
                for _l, _t in zip(_candA, _fxA):
                    _l["text"] = _t
                    if isinstance(_l.get("_draft_binding"), str):
                        # The seal digests the narration, so a repaired line must
                        # carry the digest of the line it now is -- the same
                        # re-bind re-point_citations does for a corrected credit.
                        _l["_draft_binding"] = _dlA(_l)["_draft_binding"]
                try:
                    validate_draft_evidence(_candA, _research)
                    for _l, _c in zip(script, _candA):
                        _l["text"] = _c["text"]
                        if isinstance(_c.get("_draft_binding"), str):
                            _l["_draft_binding"] = _c["_draft_binding"]
                    print(f"   Speakable repair on lines {_dirtyA}: plain marks, "
                          "every word of the claim kept, seal re-read and true.")
                    _dirtyA = []
                except (ValueError, RuntimeError) as _seA:
                    print(f"   The repair would break the evidence seal "
                          f"({str(_seA)[:60]}) -- the draft keeps its own words.")
                except Exception as _seA2:  # noqa: BLE001
                    _note_dark("script.glyph_repair_seal", _seA2)
                    print(f"   The repaired draft could not be re-verified "
                          f"({str(_seA2)[:60]}) -- the draft keeps its own words.")
        if _dirtyA:
            print(f"   Unspeakable characters on lines {_dirtyA} — one "
                  "redraft in plain text.")
            _redraftA = None
            try:
                _redraftA = generate_ai_script(
                    topic, niche,
                    list(taken_lines) + [_l.get("text", "") for _l in script],
                    taken_titles,
                    hint=(_facts_block +
                          "\n PLAIN CHARACTERS ONLY: plain English words, "
                          "plain quotes, no emojis, no CJK, no foreign "
                          "characters of any kind."),
                    hook_target=_hook_shape)
            except Exception as _reA:  # noqa: BLE001
                print(f"   Redraft failed ({_reA}).")
            if _redraftA and all(isinstance(_l, dict) for _l in _redraftA):
                # A brain told to write plain characters still types curly
                # quotes. Normalising the answer costs nothing and is the
                # difference between a draft and a dead topic.
                for _l in _redraftA:
                    _l["text"] = _spkA(str(_l.get("text", "")))
            _stillA = [_i for _i, _l in enumerate(_redraftA or [])
                       if _badch.search(str(_l.get("text", "")))] if (
                       _redraftA and all(isinstance(_l, dict)
                                         for _l in _redraftA)) else [-1]
            if _redraftA and not _stillA:
                script = _redraftA
                try:
                    validate_draft_evidence(script, _research)
                except RuntimeError:
                    raise
                except Exception as _ve:  # noqa: BLE001
                    _note_dark("script.glyph_redraft_evidence", _ve)
                    raise RuntimeError(
                        f"Redraft cleared the characters but not the evidence "
                        f"contract ({_ve}) — aborting before voiceover.")
                print("   Redraft accepted — continuing in speakable text.")
            else:
                raise RuntimeError(
                    "Script carries unspeakable characters after redraft "
                    f"(redraft lines {sorted(set(_stillA))}, draft lines "
                    f"{_dirtyA}) — aborting before voiceover, captions would "
                    "tofu.")
    except RuntimeError:
        raise
    except Exception as _eA:  # noqa: BLE001
        _note_dark("script.ascii_guard", _eA)
        print(f"   Character check could not run ({_eA}) — filed as unknown.")
    from content_gen import ensure_fiction_label
    # Applied before the storyboard is written, so the machine review attests
    # the labelled copy and the digest binds the words that air. Measured
    # 2026-12-16: the swing short's shelf was creepypasta.com and
    # storymirror.com and the render went out as an event; the review checked
    # each invented sentence against the page that invented it and passed every
    # one, which is what a fiction receipt is good for.
    script = ensure_fiction_label(script, topic, niche) or script
    from research_engine import draft_metadata
    meta = draft_metadata(script, _research, title)
    # The title maker writes the click; draft_metadata only echoes the topic.
    meta, _tnote = _ship_title_into(meta, topic, niche, script, _research,
                                    taken_titles)
    final_title = meta["title"]
    print(f"   Title maker: {_tnote} -> {final_title}")
    if final_title in taken_titles:
        print("   Proposed title repeats an earlier edition; review before publication.")
    print(f"   Title: {final_title}")
    print(f"   Script lines: {len(script)}")
    for i, line in enumerate(script):
        section = line.get('section', 'unknown')
        # Full line, no ellipsis: a caption is 110 characters and the whole
        # point is reading what the viewer will hear. "..." once hid the fact
        # that a line ended mid-word.
        print(f"     [{section}] {line['text']}")
        print(f"         Keyword: {line['keyword']} | Emphasis: {line.get('keywords', [])}")
    from research_engine import (write_storyboard_draft, reset_unreviewed_draft,
                                 load_storyboard, storyboard_script)
    # A topic that parked earlier tonight used to be blocked forever by the
    # draft it left behind (`open("x")`). Only this machine's own untouched
    # draft is moved; anything with a review or filled evidence stays put.
    _moved = reset_unreviewed_draft(topic)
    if _moved:
        print(f"   Previous unreviewed draft moved aside: {_moved.name}")
    try:
        _path = write_storyboard_draft(topic, niche, voice, "en", script,
                                       meta, _research)
    except FileExistsError as _e:
        _path = _e.args[0] if _e.args else storyboard_path(topic)
    # The crew reviews its own draft here. This is a machine decision with a
    # written reason and a digest-bound checks file, not the owner's morning
    # tap: he reads the audit trail afterwards, he does not authorise first.
    # Every line must survive excerpt-vs-spoken-number comparison and have a
    # real local demonstration bound to it; a refusal here is the fence working.
    from storyboard_review import review as _review_draft
    _ver = _review_draft(topic, niche=niche, budget_sec=240.0)
    if not _ver.get("ok"):
        # A refusal that names a line and a figure is a repair instruction, not
        # a dead end. Measured 2026-12-16: three attempts in one shift parked on
        # "line 4 speaks ['1 minute'], its excerpt says none" -- an invented
        # duration inside a step the footage demonstrates anyway. Cut the
        # unsourced figure, let the review re-run on the edited plan, and park
        # if it still refuses. The tooth itself is untouched.
        _nfix, _fixes = _scrub_and_note(topic, _ver, "draft")
        if _nfix:
            _ver = _review_draft(topic, niche=niche, budget_sec=240.0)
    if not _ver.get("ok"):
        raise RuntimeError(
            f"EVIDENCE REQUIRED: the machine review refused this draft. "
            f"Reason: {str(_ver.get('why') or 'none given')[:520]} "
            f"(storyboard {os.path.basename(str(_path))}). "
            "No voiceover, stock search or render started.")
    _plan, _rec = load_storyboard(topic)
    script = storyboard_script(_plan)
    meta = dict(_plan["metadata"])
    final_title = meta["title"]
    LAST_PROVENANCE.clear()
    LAST_PROVENANCE.update(script="machine-reviewed-storyboard",
                           research="machine-checked-source-excerpts",
                           storyboard_sha256=_rec["storyboard_sha256"],
                           reviewer=_rec["reviewer"],
                           review_basis=_rec["basis"],
                           review_checks=_rec.get("checks_file", ""),
                           research_urls=[s["url"] for s in _plan["sources"]])
    print(f"   Storyboard machine-reviewed: {_rec['reviewer']} "
          f"until {_rec['valid_until'][:16]} ({_rec['checks_file']})")
    _mark("script")
    _chk("script")
    return script, meta, final_title


async def stage_voice(niche, topic, voice, script, final_title, run_id, _mark, _chk, _crew):
    """[2/6] Voiceover. Out: (raw_audio_path, vo_timings, vo_dur). Aborts via RuntimeError only."""
    from research_engine import require_storyboard, voice_conflict
    from tts_engine import VOICE_PROFILES
    # The gate is asked without the voice here, because this stage has a better
    # sentence for the owner: "translate and review this edition". Measured
    # 2026-12-18 the gate carried a third copy of the voice comparison (a raw
    # VOICE_LANG.get on whatever string arrived), which is the label-vs-id defect
    # again -- it reads the menu label "Arabic Female - Salma (Egyptian, free)" as
    # an English voice. One law, read through voice_conflict, checked here before
    # any synthesis is paid for.
    _plan, _ = require_storyboard(script, topic, final_title, None)
    _voice = voice or VOICE_PROFILES.get(str(niche).lower(), VOICE_PROFILES["finance"])["primary"]
    if voice_conflict(_plan, _voice):
        raise RuntimeError("EVIDENCE REQUIRED: translate and review this edition before voiceover")
    from video_engine import validate_demonstrations
    validate_demonstrations(script)
    print("\n--- [2/6] Generating Voiceover (with prosody + background) ---")
    # Entry budget check: the old code marked AFTER synthesis, so slow
    # nights burned 250s of Kokoro and THEN aborted (proven 10/13:
    # audio saved, run dead). Fail before the work, not after it.
    _mark("voiceover")
    raw_audio_path = AUDIO_DIR / f"{run_id}_raw.mp3"
    await generate_audio_with_background(
        script=script,
        output_path=str(raw_audio_path),
        niche=niche,
        voice_override=voice,
        bg_volume=0.0
    )
    print(f"   Raw audio saved: {raw_audio_path} (voice: {voice or 'niche default'})")

    # Validate stage 2: voiceover must exist and be a plausible length.
    vo_dur = _probe_duration(str(raw_audio_path))
    if vo_dur < 5:
        raise RuntimeError(
            f"Voiceover too short ({vo_dur:.1f}s). TTS output corrupt, aborting run.")
    # This audit is telemetry, not proof that the synthesized words are correct.
    try:
        from tts_engine import audit_vo_with_whisper as _whispA
        _wa = _whispA(str(raw_audio_path), vo_dur, len(script or [])) or {}
        if _wa.get("ok") is False:
            print(f"   WARNING: VO whisper audit: {_wa.get('detail', '?')}")
    except Exception as _e:  # noqa: BLE001
        print(f"   Whisper audit skipped ({_e}).")
    # Exit mark is SOFT: audio exists and passed length audit above, so
    # slow-but-working Kokoro (250s under box load, proven 10/13) ships
    # instead of dying after doing the work. Entry mark stays hard:
    # an already-blown budget never starts synthesis. Hangs are still
    # bounded per line (wait_for 180s in tts_engine).
    _mark("voiceover", soft=True)
    _chk("voiceover")
    # Voice + Sound hear the REAL audio file.
    _crew("voice", {"topic": topic, "niche": niche, "voice": voice,
                    "script": script, "title": final_title,
                    "audio_path": str(raw_audio_path)})

    require_storyboard(script, topic, final_title, voice or "")
    try:
        import math
        with open(str(raw_audio_path) + ".timings.json", encoding="utf-8") as stream:
            timed_lines = json.load(stream)["lines"]
        if (len(timed_lines) != len(script)
                or any(row.get("text") != line["text"]
                       or row.get("section") != line["section"]
                       for row, line in zip(timed_lines, script))):
            raise ValueError("timings do not describe the reviewed narration")
        vo_timings = [row["duration"] for row in timed_lines]
        if (any(type(d) not in (int, float) or not math.isfinite(d) or d <= 0 for d in vo_timings)
                or not math.isfinite(vo_dur) or abs(sum(vo_timings) - vo_dur) > 0.1):
            raise ValueError("timings disagree with measured audio")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise RuntimeError(f"Measured voice timings required; no estimated sync: {exc}") from exc
    from video_engine import demonstration_plan
    demonstration_plan(script, vo_timings)
    return raw_audio_path, vo_timings, vo_dur


async def stage_clips(niche, topic, voice, script, final_title, videos_per_line, review_hook, visual, stop_event, fast, _t0, _mark, _chk, _crew):
    """Use the reviewed local demonstrations, never search-term substitutes."""
    from research_engine import require_storyboard
    require_storyboard(script, topic, final_title, voice or "")
    _chk("demonstrations")
    scene_videos = {line["text"]: [line["demonstration"]["path"]] for line in script}
    print(f"   Using {len(script)} reviewed demonstration intervals; no stock search.")
    _mark("sourcing", soft=True)
    return scene_videos, None


async def stage_render(niche, topic, voice, script, final_title, raw_audio_path, vo_timings, vo_dur, run_id, watermark, _mark, _chk, _crew, scene_videos=None):
    """[4/6] Assembly. Out: (final_video_path, vid_dur). Aborts via RuntimeError only."""
    print("\n--- [4/6] Assembling Reviewed Demonstrations + Captions ---")
    _chk("pre-render")
    final_video_path = OUTPUT_DIR / f"{run_id}.mp4"
    create_video(
        audio_path=str(raw_audio_path),
        videos_folder=str(VIDEOS_DIR),
        output_path=str(final_video_path),
        script=script,
        niche=niche,
        topic=topic,
        line_durations=vo_timings,
        watermark=watermark,
        scene_videos=scene_videos,
    )
    print(f"   Video rendered: {final_video_path}")
    _mark("render", soft=True)
    _chk("post-render")

    # Validate stage 4: video must cover the full voiceover (no cut ending).
    vid_dur = _probe_duration(str(final_video_path))
    if abs(vid_dur - vo_dur) > 1.0:
        raise RuntimeError(
            f"Render length mismatch (video {vid_dur:.1f}s vs audio {vo_dur:.1f}s). "
            f"Aborting before sound design.")
    # Render + Merge check the REAL assembled file.
    _crew("render", {"topic": topic, "niche": niche, "voice": voice,
                     "script": script, "title": final_title,
                     "audio_path": str(raw_audio_path),
                     "final_path": str(final_video_path),
                     "cuts": len(script), "coverage": len(script)})
    return final_video_path, vid_dur


async def stage_sound(niche, topic, script, final_video_path, raw_audio_path, vo_timings, run_id, _mark, _crew):
    """[5/6] Sound design. Out: final_audio_path. Aborts via RuntimeError only."""
    print("\n--- [5/6] Adding Sound Design (Music + SFX) ---")
    sound_engine = SoundEngine(niche)
    final_audio_path = AUDIO_DIR / f"{run_id}_final.mp3"
    # Reuse exact VO timings so SFX hits land on cuts (fallback: video cuts file)
    line_durations = vo_timings
    if line_durations is None:
        cuts_file = OUTPUT_DIR / f"{final_video_path.stem}_cuts.json"
        try:
            if cuts_file.exists():
                with open(cuts_file) as f:
                    cuts_data = json.load(f)
                line_durations = [l["dur"] for l in cuts_data.get("lines", [])] or None
        except Exception as e:
            print(f"   Could not load cut timings ({e}), estimating.")
    sound_engine.mix_audio(
        voiceover_path=str(raw_audio_path),
        output_path=str(final_audio_path),
        script=script,
        bg_volume=0.12,
        sfx_volume=0.2,
        line_durations=line_durations,
    )
    print(f"   Mixed audio saved: {final_audio_path}")
    # Sound/merge are soft: video is already rendered at this point.
    # Throwing it away at 325s to "save" time is the worst outcome —
    # warn, finish the merge, return the file. Budget still enforced
    # hard at script/voiceover (fast abort before expensive work).
    _mark("sound", soft=True)
    return final_audio_path


def _release_waiting(publish_at) -> bool:
    """True when the film has a release time that has not arrived yet.

    The ship exits need this question answered one way for both platforms:
    a row can be queued because OUR daily cap is full (the other platform has
    no such cap, so the second leg goes now) or because the OWNER set a
    premiere (then neither leg goes, and posting the reel would air the film
    before its own release). An unreadable stamp counts as waiting -- a hold
    costs one night, an early premiere costs the owner's word.
    """
    _pa = str(publish_at or "").strip()
    if not _pa:
        return False
    try:
        import datetime as _dtRw
        _now = _dtRw.datetime.now(_dtRw.timezone.utc)
        _when = _dtRw.datetime.fromisoformat(_pa)
        if _when.tzinfo is None:
            _when = _when.replace(tzinfo=_now.astimezone().tzinfo)
        return _now < _when.astimezone(_dtRw.timezone.utc)
    except Exception:  # noqa: BLE001
        return True


async def stage_merge(niche, topic, voice, script, meta, final_title, final_video_path, final_audio_path, upload, publish_at, run_id, _mark, _crew):
    """[6/6] Merge + sidecars + thumbnails + authorized ship.

    Out: an explicit terminal result (file/status/reason/video_id/park), never
    an ambiguous path. Unexpected stage failures still raise RuntimeError.
    """
    from research_engine import require_storyboard
    require_storyboard(script, topic, final_title, voice or "", meta)
    print("\n--- [6/6] Final Merge (Video + Mixed Audio) ---")
    final_output = OUTPUT_DIR / f"{run_id}_final.mp4"
    # Loudness is normalized HERE, at the one file that ships, and nowhere
    # else -- two passes of loudnorm on the same voice over-compress it.
    # Measured 2026-12-15 on rendered files: -21.5 and -23.4 LUFS integrated,
    # while sound_engine's own bed recipe assumes a -16 LUFS voice. The
    # machine was shipping 5-7 LU below its own target, which on a phone in
    # daylight reads as a video nobody bothered to mix.
    # -ar/-ac normalize the CONTAINER only. The free cloud voice is 24 kHz
    # mono at the source (tts_engine reads the rate from the provider's mime
    # type), so upsampling adds no audio content above 12 kHz; it is here so
    # players do not stumble on a 24 kHz stream, not to fool a bandwidth
    # check. Voice bandwidth is a provider limit, recorded as telemetry.
    cmd = [
        "ffmpeg", "-y",
        "-i", str(final_video_path),
        "-i", str(final_audio_path),
        "-c:v", "copy",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:a", "aac", "-b:a", "160k",
        "-ar", "48000", "-ac", "2",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-shortest",
        str(final_output)
    ]
    result = _run(cmd, timeout=180, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Final merge failed: {result.stderr}")
        final_output = final_video_path
    else:
        print(f"   Final video: {final_output}")
    # A returncode of 0 is ffmpeg's opinion about the command line, not a fact
    # about the file. Measured 2026-12-16: nothing after the merge looked at the
    # bytes, so a mux that died mid-write (disk full, process killed, a torn
    # moov atom) still walked into the ledgers as a finished video, the
    # scoreboard counted it, last_ship() handed the owner a file that plays
    # nothing, and the queue was free to publish it to the channel. The shipped
    # file is now judged the way every other stage output is judged.
    _bad = _unwatchable(final_output)
    if _bad:
        raise RuntimeError(
            f"Final merge wrote no watchable video ({_bad}). "
            f"Aborting before any ledger is written.")
    _mark("merge", soft=True)
    # Merge + QA sign the REAL final file before ledgers.
    _crew("merge", {"topic": topic, "niche": niche, "voice": voice,
                    "script": script, "title": final_title,
                    "audio_path": str(final_audio_path),
                    "final_path": str(final_output)})

    # Auto-archive: every finished video gets its own numbered+ titled
    # folder on D: (video + thumbnail + info), so browsing never mixes
    # them up. Skipped silently when D: is missing. Never raises.
    try:
        _archive_finished_video(final_output, final_title, topic)
    except Exception as e:  # noqa: BLE001
        print(f"   Archive skipped ({e}).")
    # Smart janitor: reclaim stale intermediates/twins by rules
    # (never shipped videos/ledgers/secrets). Runs at most daily now —
    # output was sitting at 3.5GB between sweeps. Never raises.
    try:
        import time as _t2
        import json as _j2
        _jfile = OUTPUT_DIR / ".janitor_last.json"
        _last = 0.0
        try:
            if _jfile.exists():
                _last = float((_j2.loads(_jfile.read_text()) or {}).get("last", 0))
        except Exception:  # noqa: BLE001
            pass
        if _t2.time() - _last > 86400:
            from health import janitor as _janitor
            _freed, _acts = _janitor(dry_run=False)
            if _acts:
                print(f"   Janitor: {len(_acts)} item(s), "
                      f"~{_freed // 1048576}MB reclaimed.")
            _jfile.write_text(_j2.dumps({"last": _t2.time()}))
        else:
            print("   Janitor: resting (runs every 2 days).")
    except Exception as e:  # noqa: BLE001
        print(f"   Janitor skipped ({e}).")

    # Metadata sidecar: enables one-click late upload with identical
    # title, tags and thumbnail, even days later.
    _mus = ""
    try:
        import sound_engine as _seM
        _mus = os.path.basename(str(getattr(_seM, "LAST_TRACK", "")
                                    or ""))
    except Exception:  # noqa: BLE001
        pass
    try:
        import json as _json
        _sp_lang = "en"
        try:
            from research_engine import voice_tongue_of as _vtx
            _sp_lang = str(_vtx(voice) or "en")
        except Exception:  # noqa: BLE001
            pass
        # G-2: multi-region lane gets Hindi title+description now (one
        # AI race at render, ships inside the same insert = zero quota).
        # The lane is for the English edition reaching India; a Hindi dub
        # title over an Arabic track is a different audience trick and
        # spends quota promising something the audio never says.
        _loc = {}
        try:
            from scout_diet import travels_well as _twL
            _goes, _, _ = _twL(topic)
        except Exception:  # noqa: BLE001
            _goes = False
        if _goes and _sp_lang == "en" and not any(l.get("_storyboard") for l in script):
            try:
                from script_ai import localize_hi as _lhi
                _loc = _lhi(final_title, meta.get("description", "")) or {}
                if _loc:
                    print(f"   Localized: Hindi title ready "
                          f"({len(_loc.get('hi', {}).get('title', ''))} chars).")
            except Exception:  # noqa: BLE001
                pass
        # A translated edition speaks a tongue its shipped title does not.
        # The hook the voice actually read is already on disk in that
        # tongue, so the matching title costs no AI call and no quota --
        # and YouTube shows searchers the language the video speaks
        # instead of an English line over an Arabic mouth.
        if _sp_lang != "en" and not any(l.get("_storyboard") for l in script):
            try:
                _hookx = str(((script or [{}])[0] or {}).get(
                    "text", "") or "").strip()
                if len(_hookx) > 100:
                    _hookx = _hookx[:100].rsplit(" ", 1)[0]
                if _hookx:
                    _loc[_sp_lang] = {"title": _hookx, "description": ""}
                    print(f"   Localized: {_sp_lang} title = the spoken "
                          f"hook ({len(_hookx)} chars).")
            except Exception:  # noqa: BLE001
                pass
        thumb_side = str(OUTPUT_DIR / f"{final_output.stem}_thumb.png")
        # B51: the spoken call-to-action is a promise, and until now the
        # words the voice read were nowhere on disk after the render -- so a
        # debt made out loud could not be read back. One key, no cost.
        _cta_txt = ""
        try:
            for _lC in (script or []):
                try:
                    if (isinstance(_lC, dict) and str(
                            _lC.get("section", "")).lower() == "cta"):
                        _cta_txt = str(_lC.get("text", "") or "").strip()
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        with open(str(final_output) + ".meta.json", "w") as f:
            _json.dump({
                "title": final_title, "description": meta["description"],
                "tags": meta["tags"], "categoryId": meta.get("categoryId", "22"),
                "niche": niche, "topic": topic,
                "language": _sp_lang,
                "cta": _cta_txt,
                "thumbnail": thumb_side if os.path.exists(thumb_side) else None,
                "provenance": dict(LAST_PROVENANCE),
                "localizations": _loc,
                "music_track": _mus,
                "hook_lab": {"winner": str(LAST_HOOK_LAB.get(
                    "winner", ""))[:200],
                    "file": str(LAST_HOOK_LAB.get("file", ""))},
            }, f, indent=2)
        # LISTEN P4 reply-bait: first comment generated from the hook
        # winner, saved for one-tap pinning (manual pin).
        try:
            from content_gen import first_comment as _fc1
            _mp2 = str(final_output) + ".meta.json"
            if os.path.exists(_mp2):
                with open(_mp2, encoding="utf-8") as _mf2:
                    _md2 = _json.load(_mf2) or {}
                # A pinned reply-bait comment quotes the film. Measured
                # 2026-12-18 on output/Cheapest_Business-class_flight_to_Japan_
                # with_ZipAir_20261218_145859_final.mp4.meta.json: the video
                # opens "ZipAir offers a cheap business flight to Japan, but
                # skips basic perks." and the sidecar pinned "Start cheapest
                # business-class flight japan with $0 and 2 hours a night." --
                # the hook lab's string, which the fit door had already refused
                # for this topic, so the first sentence a viewer is invited to
                # answer is one the film never said, about starting a plane
                # ticket the way you would start a side hustle.
                _aired0 = str(((script or [{}])[0] or {}).get(
                    "text", "") or "").strip()
                _md2["first_comment"] = _fc1(
                    _aired0 or str(LAST_HOOK_LAB.get("winner", "")).strip()
                    or final_title)
                with open(_mp2, "w", encoding="utf-8") as _f2:
                    _json.dump(_md2, _f2, indent=2)
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        print(f"   Metadata sidecar skipped ({e}).")
    # Q-1 add-task 3: final audio QA runs on the SUCCESS path, not buried
    # in the sidecar except (it was dead-on-success since day one).
    # Warns only in bare pipeline; crew path blocks on FAIL already.
    try:
        from qa_engine import check_final_audio as _cfa
        _ok, _detail = _cfa(str(final_output))
        print(f"   Final audio QA: {'OK' if _ok else 'WARNING'} ({_detail})")
    except Exception as e:  # noqa: BLE001
        try:
            from safe_state import guard_unknown as _guA
            _guA("pipeline.final_audio_qa", "note", str(e)[:160], default=True)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Final audio QA could not run ({e}) — filed as unknown. The "
              "merge gate reads the same probe and parks the ship on it.")

    # Thumbnails viewers click: render money + clean styles, audit both,
    # ship the winner — ALWAYS, even local-only (Shrek shipped thumb=null
    # because covers only rendered on upload). Never raises.
    video_title = final_title
    if video_title != meta["title"]:
        print(f"   Custom title: {video_title}")
    thumb_path = None
    try:
        from thumbnail_engine import render_thumbnail, thumbnail_audit
        _cands = []
        for _style in ("money", "clean"):
            _p = str(OUTPUT_DIR / f"{final_output.stem}_thumb_{_style}.png")
            try:
                render_thumbnail(str(final_output), video_title, _p, _style)
                _score, _issues = thumbnail_audit(_p, video_title, niche)
                _cands.append((_score, _p, _issues))
                print(f"   Thumbnail [{_style}]: score {_score}/100"
                      f"{' (' + ', '.join(_issues) + ')' if _issues else ''}")
            except Exception as e:  # noqa: BLE001
                print(f"   Thumbnail [{_style}] skipped ({e}).")
        if _cands:
            _cands.sort(key=lambda t: -t[0])
            thumb_path = _cands[0][1]
            print(f"   Thumbnail winner: {thumb_path} "
                  f"({_cands[0][0]}/100)")
            for _score, _p, _ in _cands[1:]:
                try:
                    os.remove(_p)
                except Exception:  # noqa: BLE001
                    pass
            # Thumb twin-or-delete: an identical thumbnail already
            # shipped on another video gets deleted, not re-aired
            # (twin thumbs read as reruns). Receipted, loud.
            try:
                import hashlib as _hhT
                import json as _jsT
                _th = _hhT.sha256(open(
                    thumb_path, "rb").read()).hexdigest()[:16]
                _tp = OUTPUT_DIR / ".thumb_hashes.json"
                _known = {}
                try:
                    _known = _jsT.loads(_tp.read_text(
                        encoding="utf-8")) or {}
                except Exception:  # noqa: BLE001
                    pass
                _dup_of = _known.get(_th, "")
                if _dup_of and _dup_of != os.path.basename(
                        str(final_video_path)):
                    try:
                        os.remove(thumb_path)
                    except Exception:  # noqa: BLE001
                        pass
                    thumb_path = None
                    print(f"   Thumbnail twin of {_dup_of[:40]} — "
                          f"deleted, video ships with auto-thumb.")
                    try:
                        from failreceipt import emit as _emitT
                        _emitT("thumbnail", f"twin deleted: {_dup_of[:40]}",
                               "auto-thumb", -1.0, "")
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    _known[_th] = os.path.basename(str(final_video_path))
                    try:
                        _tp.write_text(_jsT.dumps(_known), encoding="utf-8")
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001
                pass
            # Point the late-upload sidecar at the winner + file the
            # readability verdict (P-4: title+thumb+first line in 3s).
            try:
                import json as _json2
                _mp = str(final_output) + ".meta.json"
                if os.path.exists(_mp):
                    with open(_mp, encoding="utf-8") as f:
                        _md = _json2.load(f)
                    _md["thumbnail"] = thumb_path
                    _md["thumb_audit"] = {
                        "score": _cands[0][0],
                        "issues": list(_cands[0][2]),
                        "styles": len(_cands)}
                    # W-3: sidecar names the winning style + seed frame.
                    # No silent defaults: auto resolved here, on record.
                    try:
                        _md["thumb_style"] = os.path.basename(
                            str(thumb_path)).rsplit(
                                "_thumb_", 1)[-1].rsplit(".", 1)[0] \
                            if "_thumb_" in os.path.basename(
                                str(thumb_path or "")) else "auto-thumb"
                        _seedf = str(thumb_path) + ".seed.json" \
                            if thumb_path else ""
                        if _seedf and os.path.exists(_seedf):
                            _md["thumb_seed"] = _json2.loads(
                                open(_seedf,
                                     encoding="utf-8").read())
                    except Exception:  # noqa: BLE001
                        pass
                    with open(_mp, "w", encoding="utf-8") as f:
                        _json2.dump(_md, f, indent=2)
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        print(f"   Thumbnail skipped ({e}).")
    # Q-1 retention-proxy gate: post-render, pre-upload. PASS ships with
    # telemetry; FAIL parks via standing order A. Teeth only where
    # measurement exists (hook/audio/repeat/silence-anomaly); cadence,
    # graphics, voice policy are telemetry until retention proves quotas.
    _gate = {"verdict": "PASS", "failed": [], "checks": {},
             "telemetry": {}}
    try:
        import glob as _gbG
        import json as _jsG
        from quality_gate import evaluate as _gate_ev
        from quality_gate import merge_tongue_checks as _tg_merge
        _cuts_f = os.path.splitext(str(final_video_path))[0] + "_cuts.json"
        _cuts, _clines = [], []
        try:
            with open(_cuts_f, encoding="utf-8") as _cfG:
                _cd = _jsG.loads(_cfG.read())
            _cuts, _clines = _cd.get("cuts", []), _cd.get("lines", [])
        except Exception:  # noqa: BLE001
            pass
        _vo = [float(l.get("dur", 0)) for l in _clines] or None
        _gate = _gate_ev(script, _cuts, _vo, str(final_output),
                         voice=str(voice or ""), niche=niche, topic=topic,
                         final_title=str(video_title or final_title))
        # Translated editions: judge intent in English, tongue in the
        # rendered language. Teeth are English-calibrated (digits,
        # shared words, entities); running them on Arabic fails
        # everything by construction (proven 10/16: full-AR render
        # failed hook/story/twist/credibility/action + bar). Merge:
        # text teeth + score from the stashed English, and every tooth
        # that reads the mouth (handshake, audio/silence/repeat,
        # arabic_*/hindi_*) from the rendered tongue -- see
        # quality_gate.merge_tongue_checks for what the old four-key
        # merge did to the first complete Arabic edition.
        try:
            _en_script = None
            try:
                if any(isinstance(_l, dict) and _l.get("_en")
                       for _l in (script or [])):
                    _en_script = [dict(_l, text=str(_l.get("_en") or
                                                 _l.get("text", "")))
                                  for _l in (script or [])]
            except Exception:  # noqa: BLE001
                _en_script = None
            if _en_script:
                _en_gate = _gate_ev(_en_script, _cuts, _vo,
                                   str(final_output),
                                   voice=str(voice or ""), niche=niche,
                                   topic=topic,
                                   final_title=str(video_title or
                                                   final_title))
                _merged_checks = _tg_merge((_en_gate.get("checks", {}) or {}),
                                           ((_gate.get("checks", {})) or {}))
                _merged_failed = [str(_k) for _k, _v in
                                  _merged_checks.items()
                                  if not (_v or {}).get("ok")]
                # Same teeth as the house gate: cadence/graphics/
                # commodity stay telemetry until p2_calibration.json
                # exists (proven 10/16: my first merge counted them
                # and parked a 99-score video on telemetry). Kids
                # joins teeth only when it fires (see quality_gate).
                _cal_error2 = ""
                try:
                    import os as _oCal2
                    from gates import read_p2_calibration
                    _cal2 = _oCal2.path.join(
                        _oCal2.path.dirname(_oCal2.path.abspath(__file__)),
                        "output", ".forge", "p2_calibration.json")
                    _p2 = read_p2_calibration(_cal2)
                    _calibrated2 = bool(_p2 and _p2.get("calibrated") is True)
                except Exception as _eCal2:  # noqa: BLE001
                    _calibrated2 = False
                    _cal_error2 = str(_eCal2)[:160]
                    _merged_checks["calibration_state"] = {
                        "ok": False,
                        "detail": f"P2 calibration invalid: {_cal_error2}"}
                    if "calibration_state" not in _merged_failed:
                        _merged_failed.append("calibration_state")
                if not _calibrated2 and not _cal_error2:
                    _merged_failed = [
                        _x for _x in _merged_failed if _x not in (
                            "cadence", "graphics", "commodity")]
                try:
                    _bar_need = float(
                        (_en_gate.get("bar", 70) or 70))
                    _score_got = float(
                        (_en_gate.get("score", 0) or 0))
                except Exception:  # noqa: BLE001
                    _bar_need, _score_got = 70.0, 0.0
                if _score_got < _bar_need and not any(
                        str(_x).startswith("bar:") for _x in _merged_failed):
                    _merged_failed = list(_merged_failed) + [
                        f"bar:{_score_got:.0f}<{_bar_need:.0f}"]
                _txFatal, _txShape = merge_teeth_split(_merged_failed)
                _gate = {"verdict": ("PASS" if not _txFatal
                                     else "FAIL"),
                         "failed": _merged_failed,
                         "fatal": _txFatal, "shape": _txShape,
                         "checks": _merged_checks,
                         "telemetry": ((_en_gate.get("telemetry", {})
                                       or _gate.get("telemetry", {})) or {}),
                         "score": _en_gate.get("score"),
                         "hook_score": _en_gate.get("hook_score"),
                         "bar": _en_gate.get("bar"),
                         "tongue": "ar-judged-en-intent"}
                print(f"   Translated-edition gate: intent judged in "
                      f"English (score {_score_got:.0f}), tongue in "
                      f"rendered language.")
        except Exception as _eG:  # noqa: BLE001
            print(f"   Translated gate merge skipped ({_eG}).")
        try:
            # The receipt has to name the bytes it judged. upload_engine will
            # only let a video go PUBLIC when the sibling gate file carries a
            # digest or run id that matches the exact file being uploaded
            # ("legacy verdict-only receipts are intentionally no longer
            # public"). This writer never wrote either field, measured
            # 2026-12-16: every receipt on disk has keys
            # [bar, checks, failed, hook_score, score, telemetry, verdict] and
            # zero of them bind a byte, so the owner's public rule could only
            # ever be answered by publish_at or public_override -- a PASS
            # receipt could not publish a video. The identity is stamped here,
            # where the file and its verdict are both still in hand.
            _gate = dict(_gate)
            _gate["run_id"] = (os.path.splitext(os.path.basename(
                str(final_output)))[0].removesuffix("_final"))
            try:
                # Measured 2026-12-16: this line named a function that does not
                # exist in this module -- `_file_sha256` lives in upload_engine --
                # so every receipt raised NameError here, printed "digest
                # skipped", and went out carrying a run id but never a digest.
                # The upload door still opened (it accepts either), but on the
                # weaker proof: a renamed copy matches a run id, nothing matches
                # both a run id and the bytes the judge actually read. Imported
                # where it is used, because the renderer is the one holding the
                # file, and the digest has to be taken there to mean anything.
                from upload_engine import _file_sha256 as _shaG
                _gate["video_sha256"] = _shaG(str(final_output))
            except Exception as _eSha:  # noqa: BLE001
                print(f"   Gate receipt digest skipped ({_eSha}).")
            with open(os.path.splitext(str(final_output))[0] +
                      ".gate.json", "w", encoding="utf-8") as _gf:
                _jsG.dump(_gate, _gf, indent=1)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Quality gate: {_gate.get('verdict')} "
              f"({', '.join(_gate.get('failed', [])) or 'all checks pass'})")
        # One plain sentence about the hook, printed on every render and
        # judged by nothing: which shape aired, whether the second line pays
        # off what the first opened, what shape the title took, and whether
        # the picture under the first two seconds agrees with the words being
        # spoken. These are the laws the 2026-11-03 research says matter; the
        # ledger decides whether they earn teeth. They park no video today.
        try:
            _tG = _gate.get("telemetry") or {}
            _hg = _tG.get("hook_gap") or {}
            _f2 = _tG.get("first_2s") or {}
            _ts = _tG.get("title_shape") or {}
            _sd = _tG.get("search_door") or {}
            _bits = [f"hook shape: {_hg.get('family') or 'unread'}"]
            _bits.append("method pays the gap"
                         if _hg.get("both") else
                         ("gap opened on '" + str(_hg.get("opens_on")) + "'"
                          if _hg.get("opens_on") else "no gap opened"))
            _bits.append(f"title is a {_ts.get('shape') or 'statement'}")
            _bits.append("search door: " + (", ".join(_sd.get("title_tags")
                                                      or []) or
                                            "nothing a viewer would type"))
            if _f2.get("clip"):
                _bits.append(
                    f"first 2s shows {_f2['clip'][:22]} "
                    f"({len(_f2.get('shared_words') or [])} words shared with "
                    f"the line, clip judged "
                    f"{_f2.get('clip_score') or 'unknown'})")
            elif _f2:
                _bits.append(f"first 2s: {_f2.get('note') or 'unknown'}")
            print("   Hook read (reported, not judged): "
                  + " | ".join(_bits))
        except Exception:  # noqa: BLE001
            pass
        if _gate.get("verdict") == "FAIL":
            _fatal, _reported = merge_teeth_split(_gate.get("failed"))
            if not _fatal:
                # Shape complaints on a video whose claims, audio and captions
                # all measure clean. The file is already paid for; parking it
                # buys nothing, and the channel's own law says the opinion
                # teeth rank and report, they do not kill.
                print("\n   Gate FAIL on shape alone "
                      f"{_reported}: the claims tie to pages, the file "
                      "measures clean — shipping it. The views are the judge "
                      "with evidence here.\n")
                try:
                    from safe_state import guard_unknown as _guTaste
                    _guTaste("gate.merge_shape_only", "note",
                             f"shipped past shape complaints: {_reported}"[:180],
                             default=True)
                except Exception:  # noqa: BLE001
                    pass
            elif upload:
                _why = f"quality-gate FAIL: {_gate.get('failed')}"
                _parked = park_ship_with_paper(
                    run_id, str(final_output), final_title,
                    meta.get("description", ""), meta.get("tags"),
                    meta.get("categoryId", "22"), thumb_path,
                    publish_at, _why)
                return _render_outcome(
                    final_output, _park_status(_parked, final_output),
                    reason=_why, park=str(LAST_SHIP.get("park", "")))
            else:
                print("   Gate FAIL on local-only render: reported, not parked "
                      "(nothing would ship).")
    except Exception as e:  # noqa: BLE001
        # B54b, and this was the largest unjudged ship in the product. The
        # verdict object above is initialised to PASS before the gate is
        # called, so every crash in that long try left an unjudged video
        # holding a PASS it never earned and walking into upload -- with one
        # line printed about it. An unread gate is now a refusal; the owner
        # can still overrule it out loud, in one environment variable.
        print(f"   Quality gate CRASHED ({e}).")
        if upload and not ship_gate_unreadable("ship.quality_gate", e):
            print("   Ship REFUSED on an unread gate: parked for the nightly "
                  "door, not lost. Override: "
                  "JOJO_GATE_UNAVAILABLE=ship-anyway")
            _why = f"quality gate could not run: {type(e).__name__}: {e}"
            _parked = park_ship_with_paper(
                run_id, str(final_output), final_title,
                meta.get("description", ""), meta.get("tags"),
                meta.get("categoryId", "22"), thumb_path, publish_at,
                _why)
            return _render_outcome(
                final_output, _park_status(_parked, final_output),
                reason=_why, park=str(LAST_SHIP.get("park", "")))
    if upload:
        # HARD GATES: BUILD → TEST → EVIDENCE, with OVERRIDE as the human's
        # escape hatch for a red one (never a fourth gate a ship must satisfy).
        print("\n--- [GATES] Hard gate check before ship ---")
        try:
            from gates import all_gates, gate_summary
            _g = all_gates(metric="render_success_rate", threshold=0.99)
            print(gate_summary(_g["results"]))
            if not _g["all_ok"]:
                print(f"   GATES RED: ship blocked on "
                      f"{','.join(_g['red'])}. Fix it or demand an override "
                      f"(--override GATE WHO PAIN).")
                try:
                    from failreceipt import emit as _emitG
                    _oG = next(r for r in _g["results"]
                               if r["gate"] == "OVERRIDE")
                    _emitG("gate", "hard gates red, ship blocked",
                           extra=f"red={_g['red']} stamp="
                           f"{'; '.join(str(i) for i in _oG.get('issues', []))}")
                except Exception:
                    pass
                # Park for later
                _why = f"hard gates FAIL: {_g['red']}"
                _parked = park_ship_with_paper(
                    run_id, str(final_output), final_title,
                    meta.get("description", ""), meta.get("tags"),
                    meta.get("categoryId", "22"), thumb_path, publish_at,
                    _why)
                return _render_outcome(
                    final_output, _park_status(_parked, final_output),
                    reason=_why, park=str(LAST_SHIP.get("park", "")))
            else:
                if _g["red"]:
                    print(f"   Gates {_g['red']} red, shipped under "
                          f"{_g['covered_by']}: the stamp is spent, not "
                          f"saved.")
                    try:
                        from gates import clear_override
                        clear_override()
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    # Core gates green on their own: the override file was
                    # never consulted, so a human stamp nobody used stays
                    # exactly where the human left it.
                    print("   All core gates GREEN — proceeding to upload.")
        except Exception as e:
            # B54b reverses this one too, and keeps what it was defending.
            # The original comment is honest about the trade: a gates.py that
            # cannot import must not become the second "all videos parked,
            # zero ships" night this spine was built to end. True -- and the
            # answer to that night is not an ungated ship, it is a park that
            # the next morning can work through. The file survives, the
            # reason is written, --retry-parked re-attempts it once gates
            # import again, and the owner who disagrees has one switch:
            #   JOJO_GATE_UNAVAILABLE=ship-anyway
            print(f"   Gate spine CRASHED ({e}) -- ship refused, on record.")
            if not ship_gate_unreadable("ship.spine", e):
                try:
                    from failreceipt import emit as _emitGx
                    _emitGx("gate", "spine crashed, ship refused",
                            extra=f"{type(e).__name__}: {e}")
                except Exception:  # noqa: BLE001
                    pass
                _why = f"hard gates could not run: {type(e).__name__}: {e}"
                _parked = park_ship_with_paper(
                    run_id, str(final_output), final_title,
                    meta.get("description", ""), meta.get("tags"),
                    meta.get("categoryId", "22"), thumb_path, publish_at,
                    _why)
                return _render_outcome(
                    final_output, _park_status(_parked, final_output),
                    reason=_why, park=str(LAST_SHIP.get("park", "")))
            print("   Spine unreadable, ship allowed under "
                  "JOJO_GATE_UNAVAILABLE. Nobody is pretending this was "
                  "gated.")
        print("\n--- [7/7] Uploading to YouTube ---")
        if publish_at:
            print(f"   Scheduled release: {publish_at}")

        def _stamp_upload(status: str, video_id: str = "") -> None:
            if not stamp_ship_sidecar(str(final_output), status, video_id):
                if os.path.exists(str(final_output) + ".meta.json"):
                    print("   Upload sidecar not updated.")

        # Every authorized, gate-approved render gets ONE durable order before
        # any public call. A refused append is terminal, never a phantom
        # queued/shipped success.
        require_storyboard(script, topic, video_title, voice or "", meta)
        _qrow = enqueue_ship(str(final_output), video_title,
                             meta["description"], meta.get("tags"),
                             meta.get("categoryId", "22"), thumb_path,
                             publish_at, niche=niche)
        if not _enqueue_is_durable(_qrow):
            _why = str((_qrow or {}).get("error") or
                       "enqueue_ship returned no durable queue row")
            print(f"   Ship REFUSED: {_why}")
            _parked = park_ship_with_paper(
                run_id, str(final_output), final_title,
                meta.get("description", ""), meta.get("tags"),
                meta.get("categoryId", "22"), thumb_path, publish_at, _why)
            return _render_outcome(
                final_output, "failed", reason=_why,
                park=str(LAST_SHIP.get("park", "")))

        # Owner order (batch era restored): immediate uploads (no
        # publish_at) fire DIRECTLY here — make + upload the whole
        # batch, no slot waits. Scheduled releases still ride the
        # durable queue below. Direct failure falls back to the queue
        # (order durable on disk first), never to silence.
        # Burst cap rides ALONG (proven 10/13: direct path fired 7/6
        # overnight — cap exists against spam flags, not slowness).
        _direct_open = not publish_at
        if _direct_open:
            # Burst cap rides ALONG (proven 10/13: direct path fired 7/6
            # overnight — cap exists against spam flags, not slowness).
            try:
                import datetime as _dtBC
                _cutBC = _dtBC.datetime.now() - _dtBC.timedelta(hours=24)
                _n24BC = 0
                for _e in load_uploads() or []:
                    try:
                        if _dtBC.datetime.fromisoformat(
                                str(_e.get("time", ""))) >= _cutBC:
                            _n24BC += 1
                    except Exception:  # noqa: BLE001
                        continue
                if _n24BC >= burst_cap():
                    print(f"   Burst cap ({_n24BC}/{burst_cap()} per 24h): "
                          f"direct ship stands down — queuing for the window "
                          f"(owner number: JOJO_BURST_CAP).")
                    _direct_open = False
            except Exception:  # noqa: BLE001
                pass
        if _direct_open:
            try:
                from upload_engine import get_authenticated_service as _gasD
                from upload_engine import upload_video as _uvD
                from upload_engine import load_localizations as _llD
                try:
                    _chD = chapters_for(str(final_output))
                    _descD = str(meta.get("description", "") or "")
                    if _chD and "0:00" not in _descD:
                        _descD = _descD.rstrip() + "\n\nChapters:\n" + _chD
                except Exception:  # noqa: BLE001
                    _descD = str(meta.get("description", "") or "")
                try:
                    _locD = _llD(str(final_output))
                except Exception:  # noqa: BLE001
                    _locD = {}
                # B55, the second half of the direct path. The queue has
                # deduped on the finished file's name all along; a click did
                # not, so a re-run of a file that was already on the channel
                # could reach YouTube a second time and leave no evidence.
                _kD = publish_key(str(final_output))
                _idD = ""
                try:
                    for _eD in load_uploads() or []:
                        _keyD = str(_eD.get("run_id") or "") or publish_key(
                            str(_eD.get("file") or ""))
                        if (_keyD == _kD
                                and str(_eD.get("id") or "").strip()):
                            _idD = str(_eD.get("id")).strip()
                except Exception:  # noqa: BLE001
                    _idD = ""
                _dupD = bool(_kD) and (outbox_state(_kD) == "shipped"
                                       or bool(_idD))
                if _dupD and not _idD:
                    _why = ("publish record says shipped but carries no video "
                            "id; reconcile the outbox before any retry")
                    print(f"   Ship REFUSED: {_why}")
                    _parked = park_ship_with_paper(
                        run_id, str(final_output), final_title,
                        meta.get("description", ""), meta.get("tags"),
                        meta.get("categoryId", "22"), thumb_path, publish_at,
                        _why)
                    return _render_outcome(
                        final_output, _park_status(_parked, final_output),
                        reason=_why, park=str(LAST_SHIP.get("park", "")))
                if _dupD:
                    print(f"   DOUBLE-PUBLISH REFUSED: '{_kD}' is already on "
                          f"the channel (id {_idD}). Nothing uploaded.")
                    try:
                        from failreceipt import emit as _emitD
                        _emitD("upload", "direct ship refused: this file is "
                               "already published (outbox)", extra=_kD)
                    except Exception:  # noqa: BLE001
                        pass
                    _vidD = _idD
                else:
                    # The durable order above is the intent checkpoint;
                    # upload_video's outbox records the public attempt.
                    _ytD = _gasD()
                    _vidD = _uvD(_ytD, str(final_output), video_title,
                                 _descD, meta.get("tags") or [],
                                 category=meta.get("categoryId", "22"),
                                 thumbnail_path=thumb_path,
                                 publish_at=None,
                                 localizations=_locD,
                                 niche=niche or None)
                    if not str(_vidD or "").strip():
                        raise RuntimeError("upload returned no video id")
                    try:
                        _record_upload(_vidD, video_title, str(final_output))
                    except Exception as _eR5:  # noqa: BLE001
                        print(f"   *** uploaded, ledger refused ({_eR5}) -- "
                              "the outbox already holds the shipped row and "
                              "the video id. Fix the ledger, do not "
                              "re-upload. ***")
                try:
                    from image_engine import VideoSourcingSystem as _VSQD
                    _VSQD().mark_shipped_for_final(str(final_output))
                except Exception:  # noqa: BLE001
                    pass
                video_id = _vidD
                if not _settle_ship_queue_row(_qrow, str(video_id or "")):
                    print("   Direct ship is proven, but its queue row could "
                          "not be settled; outbox dedupe remains in force.")
                _stamp_upload("shipped", str(video_id or ""))
                if _dupD:
                    print(f"   Nothing new went out. Channel already holds "
                          f"{video_id}.")
                else:
                    print(f"   Upload successful! Video ID: {video_id}")
                    print(f"   URL: https://youtu.be/{video_id}")
                _shipA = _render_outcome(final_output, "shipped",
                                         video_id=str(video_id or ""))
                # A file the dedupe refused to publish twice is not aired twice on
                # the other platform either.
                _shipA["reels"] = "" if _dupD else _reel_leg(final_output)
                return _shipA
            except Exception as _de:  # noqa: BLE001
                _msgD = str(_de)
                print(f"   Direct upload unconfirmed ({_msgD[:120]}) - "
                      "falling back to the durable queue without claiming "
                      "a shipment.")
        # Durable-queue fallback: scheduled releases, or direct failure
        # above. The order was written once above for both paths.
        _qwhy = "queued, not due yet (scheduled release waits)"
        try:
            _res = fire_ship_queue(limit=4)
            _mine = [str(_f.get("id", "")).strip() for _f in
                     (_res or {}).get("fired", [])
                     if isinstance(_f, dict)
                     and str(_f.get("id", "")).strip() not in ("", "already")
                     and str(_f.get("file", "")) == str(final_output)]
            if _mine:
                video_id = _mine[0]
                if not _settle_ship_queue_row(_qrow, video_id):
                    print("   Queue fired, but its row could not be settled; "
                          "outbox dedupe remains in force.")
                _stamp_upload("shipped", video_id)
                print(f"   Upload successful! Video ID: {video_id}")
                print(f"   URL: https://youtu.be/{video_id}")
                _shipB = _render_outcome(final_output, "shipped",
                                         video_id=video_id)
                _shipB["reels"] = _reel_leg(final_output)
                return _shipB
            _waiting = list((_res or {}).get("waiting", []) or [])
            _errs = list((_res or {}).get("failed", []) or [])
            if _waiting:
                print(f"   Queued (not due yet): "
                      f"{', '.join(str(x) for x in _waiting)[:120]}")
            if _errs:
                _qwhy = "; ".join(str(x) for x in _errs)[:300]
                print(f"   Queue attempt did not ship ({_qwhy}).")
        except Exception as _eQ:  # noqa: BLE001
            _qwhy = f"{type(_eQ).__name__}: {_eQ}"
            print(f"   Queue sweep failed ({_qwhy}); checking durable row.")

        if _ship_row_pending(_qrow):
            _stamp_upload("queued", "")
            # Both platforms is the order, and the YouTube window is not
            # Instagram's window. Measured 2026-12-17 21:40: 9 uploads sat
            # inside the rolling 24h against `burst_cap()` = 6, so a film that
            # finished that night was visible on no platform at all until
            # ~05:06 -- while Instagram carries no per-day cap and has never
            # once refused for volume. A queued YouTube row is half the order
            # waiting; it is not a reason to hold the other half too.
            # EXCEPT when the row is queued because the OWNER set a release
            # time. Then the hold is the instruction, and the reel is the same
            # film: posting it now airs a video before its own premiere, which
            # is what test_a_queued_not_yet_public_render_does_not_open_the_reel
            # refuses. Volume is our limit, a premiere is their order.
            if _release_waiting(publish_at):
                _reelQ = ""
                print(f"   Instagram waits too: release is set for "
                      f"{str(publish_at)[:19]}, not due yet.")
            else:
                _reelQ = _reel_leg(str(final_output))
            print("   Ship queued durably; NOT shipped to YouTube. The queue "
                  "will retry.")
            _outQ = _render_outcome(final_output, "queued", reason=_qwhy)
            _outQ["reels"] = _reelQ
            return _outQ

        _why = f"ship queue row disappeared without a shipped id: {_qwhy}"
        print(f"   Ship FAILED: {_why}")
        _parked = park_ship_with_paper(
            run_id, str(final_output), final_title,
            meta.get("description", ""), meta.get("tags"),
            meta.get("categoryId", "22"), thumb_path, publish_at, _why)
        return _render_outcome(
            final_output, _park_status(_parked, final_output),
            reason=_why, park=str(LAST_SHIP.get("park", "")))
    else:
        print("\n--- [7/7] Skipping Upload (--upload flag not set) ---")
        print(f"   Output ready at: {final_output}")
        return _render_outcome(final_output, "rendered_locally")


def _pivot_topic(topic, niche, taken_titles):
    """Offline self-pivot shelf: fresh topic when the requested one is a
    twin. audience_ideas + hook-lab titles for this niche, each validated
    twin + taste + served-recency before adoption. Zero quota, zero network
    (storm-proof by construction). Returns a fresh topic or "". Never raises
    ("" = shelf dry, caller parks honestly)."""
    try:
        from content_gen import parse_topic as _pt
        from content_gen import audience_ideas as _ai
        from content_gen import topic_twins as _tw
        from content_gen import title_taste as _tt
        from content_gen import is_test_waste as _wst
        try:
            from director import served_recently as _srv
        except Exception:  # noqa: BLE001
            _srv = lambda _t: False
        _cands = []
        try:
            for _idea in (_ai(_pt(topic or "")) or []):
                _t = str(_idea[0] if isinstance(_idea, (tuple, list))
                         else _idea or "").strip()
                if _t:
                    _cands.append(_t)
        except Exception:  # noqa: BLE001
            pass
        try:
            from content_gen import hook_factory as _hfP
            _lab = _hfP(topic or "", niche or "Finance") or {}
            for _c in (_lab.get("candidates", []) or [])[:10]:
                _t = str(_c or "").strip()
                if _t:
                    _cands.append(_t)
        except Exception:  # noqa: BLE001
            pass
        _seen = set()
        _fit, _any = [], []
        for _c in _cands:
            _k = _c.lower()
            if _k in _seen:
                continue
            _seen.add(_k)
            try:
                if _tw(_c, taken_titles or []):
                    continue
                try:
                    if _wst(_c):
                        continue
                except Exception:  # noqa: BLE001
                    pass
                _ok, _ = _tt(_c)
                if not _ok:
                    continue
                if _srv(_c):
                    continue
            except Exception:  # noqa: BLE001
                continue
            _any.append(_c)
            # Niche fit: the pivot must belong to the run's niche, not
            # just pass generic gates (proven: a Finance shelf topic got
            # adopted into a Tech render). First pass demands niche
            # keywords; the fallback below takes any valid candidate
            # rather than stranding the run.
            try:
                from content_gen import extract_keywords as _ek
                if _ek(_c, niche or "Finance"):
                    _fit.append(_c)
            except Exception:  # noqa: BLE001
                _fit.append(_c)
        for _c in _fit + [c for c in _any if c not in _fit]:
            return _c
    except Exception:  # noqa: BLE001
        pass
    return ""


# How long one stage may be ASLEEP on a rate-limited free brain before the
# anti-hang law treats that sleep as the hang it was built to catch. Measured
# 2026-11-03 on run 15: two Groq windows of 495s and 452s ate 952s of an
# 1189s stage, so a 900s allowance still aborted a script the teeth had
# already accepted (289s charged against a 240s budget). 30 minutes covers
# three such windows; past that, waiting is the hang.
BRAIN_PATIENCE_SEC = 1800.0


def stage_clock(elapsed: float, waited: float, patience: float = None,
                budget: float = None) -> dict:
    """What the per-stage budget actually charges, as a pure function.

    The law exists to stop a HANG, not to punish an honest wait. Run 15
    proved the difference: the critic slept out Groq's own 429 windows, the
    stage clock kept ticking, and at 1189s the abort deleted a finished
    script. Waiting for a brain is now measured separately (script_ai
    counts it in brain_wait_s) and credited back -- up to a hard patience
    cap, so a genuinely stuck run still dies fast.

    Pure on purpose: the numbers are decided by a machine's rate limits and
    a human's patience, neither of which a test here can reproduce, but the
    ARITHMETIC can. See test_budget_law.py.
    """
    if patience is None:
        patience = BRAIN_PATIENCE_SEC
    _w = max(0.0, float(waited or 0.0))
    patient = min(_w, float(patience))
    worked = float(elapsed) - patient
    out = {"patient": patient, "worked": worked,
           "uncounted": max(0.0, _w - patient)}
    if budget is not None:
        out["over"] = worked > float(budget)
    return out


async def run_automation_pipeline(niche: str, topic: str, upload: bool = False,
                                    videos_per_line: int = 2,
                                    voice: str | None = None,
                                    title: str | None = None,
                                    taken_titles: list | None = None,
                                    watermark: str | None = BRAND_HANDLE,
                                    publish_at: str | None = None,
                                    taken_lines: list | None = None,
                                     review_hook=None,
                                     visual: bool = True,
                                     stop_event=None,
                                     fast: bool = False,
                                     pivot_depth: int = 0,
                                     seed_script: list | None = None):
    timestamp = get_timestamp()
    niche = niche or "Finance"
    topic = (topic or "").strip() or "Untitled Video"
    # Ask the render lock before anything is paid for. Measured 2026-12-18
    # 19:36: a press of "Ship today's video" ran two full crew debates and a
    # ten-candidate hook lab, reached the claim below, printed "joined, not
    # doubled", and returned None -- nothing joined, nothing queued, and the
    # model calls were spent for a video that was never started. The claim stays
    # where it is, because it is the race-proof door that takes ownership; this
    # peek only refuses early, and says what actually happens.
    try:
        from proc import busy_elsewhere as _busy0
        _b0, _who0 = _busy0()
    except Exception:  # noqa: BLE001
        _b0, _who0 = False, ""
    if _b0:
        print(f"\nNOT STARTED: another JOJO shift is rendering ({_who0}). "
              f"This press spent nothing -- no crew vote, no hook lab, no "
              f"render -- and made nothing. When that shift finishes, press "
              f"again.\n")
        return None
    # Persisted settings cross this door as a string handle, and older
    # builds saved the checkbox (True) in its place. Normalise once here so
    # no consumer downstream (handle check, captions) ever has to defend
    # against a bool — one of them crashed all 15 videos of a batch.
    if watermark is True:
        watermark = BRAND_HANDLE
    elif watermark is not None and not isinstance(watermark, str):
        watermark = None
    # Voice alternation: no explicit pick means alternate heart and
    # michael across renders (Tech weeks sounded cloned). Language
    # voices arrive explicit and bypass. The pick rides the sidecar.
    if not voice:
        try:
            from tts_engine import alternate_voice as _altV
            voice = _altV()
            print(f"   Voice alternates to: {voice}")
        except Exception:  # noqa: BLE001
            pass
    # G-1: test waste never renders. A tombstoned topic aborts here,
    # loudly — probe junk stops at the door, not in the ledger.
    try:
        from content_gen import is_test_waste as _wT
        if _wT(topic):
            raise RuntimeError(
                f"tombstoned topic refused: {topic[:60]} "
                f"(test waste never renders)")
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001
        pass
    # LISTEN sub-bleed HOLD: a twin of a bled core waits for rematch
    # PASS. The postmortem names the wound; this holds the knife.
    try:
        from content_gen import topic_core as _tcBl
        import json as _jsBl
        _blp = str(OUTPUT_DIR / ".forge" / "bleed.json")
        if os.path.exists(_blp):
            _bl = _jsBl.loads(open(_blp, encoding="utf-8").read()) or {}
            _cores = set(_bl.get("bled", []) or [])
            _tc = _tcBl(topic)
            if _tc and _tc in _cores:
                raise RuntimeError(
                    f"sub-bleed HOLD: core '{_tc[:50]}' bled subs — "
                    f"postmortem on file, rematch PASS to re-air")
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001
        pass
    # G-2 sequel cap: Part 4+ needs new proof. Three shipped videos on
    # one core = the audience has seen it; a fourth renders only when
    # the rematch program PASSED this core (new proof) — else PARKs here
    # before quota burns. 11-part farming ends.
    try:
        from content_gen import topic_core as _tcS
        _core = _tcS(topic)
        if _core:
            _same = sum(
                1 for _u in (load_youtube_titles() or [])
                if _tcS(str(_u)) == _core)
            if _same >= 3:
                _proven = False
                try:
                    import json as _jsR
                    _rm = _jsR.loads(open(
                        str(OUTPUT_DIR / ".rematch.json"),
                        encoding="utf-8").read()) or {}
                    for _t, _v in ((_rm.get("results", {}) or {}).items()):
                        try:
                            if _tcS(str(_t)) == _core and str(
                                    _v).upper() == "PASS":
                                _proven = True
                                break
                        except Exception:  # noqa: BLE001
                            continue
                except Exception:  # noqa: BLE001
                    pass
                if not _proven:
                    raise RuntimeError(
                        f"sequel cap: core '{_core[:50]}' aired {_same}x — "
                        f"Part {_same + 1} needs rematch PASS or PARKs")
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001
        pass
    # W-2: handle namespaced per lane. The watermark resolves from the
    # channel registry (main = house handle); a non-main lane stamping
    # main's handle (or anything while handleless) PARKS here, before a
    # single frame burns. Second room advertises itself or nothing.
    try:
        from channels import (channel_handle as _chH,
                              current_channel as _chC,
                              handle_ok as _hOk)
        _lane = _chC()
        if watermark in (None, BRAND_HANDLE):
            _rh = _chH(_lane)
            if _rh:
                watermark = _rh
        _hok, _hwhy = _hOk(_lane, watermark or "")
        if not _hok:
            raise RuntimeError(f"handle mismatch PARK: {_hwhy}")
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001
        pass
    if fast:
        # FAST MODE (<90s target): 1 clip/line, no review, tight deadlines.
        videos_per_line = 1
    videos_per_line = max(1, min(4, videos_per_line or 2))
    safe_topic = sanitize_filename(topic)
    run_id = f"{safe_topic}_{timestamp}"
    # P7 wallet: every brain call this process makes is tagged with this run,
    # so "how many requests did this video cost" is a lookup and not a guess.
    # Before this, output/.quota_log.jsonl counted refusals only and nothing
    # counted an answered call (proven 2026-11-03: 21 Gemini + 17 Groq
    # refusals in a day, and no number anywhere for the calls that worked).
    try:
        from script_ai import set_run as _set_run
        _set_run(run_id)
    except Exception:  # noqa: BLE001
        pass
    import time as _time
    _t0 = _time.time()
    _stages = {}
    # Kokoro renders ~1 min locally: same 240s budget as Edge.
    # Fast mode: 180s total (Kokoro voiceover alone costs ~60-110s, so a
    # 90s cap murdered legit fast runs at the voiceover stage — proven
    # live: 107s abort). Still ~45% of a full 324s render.
    BUDGET_SEC = 180 if fast else 240
    try:
        from script_ai import brain_wait_s as _bws
        _bw0 = _bws()
    except Exception:  # noqa: BLE001
        _bw0 = 0.0

    def _mark(name, soft=False):
        _stages[name] = round(_time.time() - _t0, 1)
        try:
            from proc import touch_run as _touch
            _touch()
        except Exception:  # noqa: BLE001
            pass
        elapsed = _time.time() - _t0
        # Waiting for a brain is not the work taking too long. Run 15 died at
        # 1189s on a 240s stage clock with a script the teeth had ALREADY
        # accepted, because two Groq windows (495s, 452s) sat inside the
        # elapsed time the budget measures — the law that exists to stop a
        # hang was deleting finished work instead.
        _waited = 0.0
        try:
            _waited = max(0.0, _bws() - _bw0)
        except Exception:  # noqa: BLE001
            pass
        _clock = stage_clock(elapsed, _waited, budget=BUDGET_SEC)
        _patient, _worked = _clock["patient"], _clock["worked"]
        if _patient > 0.5 and elapsed > BUDGET_SEC:
            print(f"   Budget: {elapsed:.0f}s at {name}, of which "
                  f"{_patient:.0f}s was waiting for a free brain and is "
                  "not charged to the stage.")
        if _clock["over"]:
            # Soft stages (sourcing) warn and continue when the work is DONE
            # — throwing away 17 sourced clips at 274s to "save" time is the
            # worst of both worlds. Hard stages still abort fast anti-hang.
            #
            # But every one of these checkpoints runs AFTER its stage
            # finished (main calls _mark at the stage boundary, never inside
            # the work), so the abort could only ever do one thing: delete a
            # script that was already written. Measured 2026-11-03 on the
            # Egyptian GoDaddy run: 421s at the script stage, of which the
            # machine charged 0s to brain waiting -- the seconds went into
            # Gemini 503s and Groq 429s that the SDK retried inside the call,
            # not into sleeps this clock can see. The run died holding an
            # accepted 8-line draft, for a hang that had already ended.
            #
            # So the anti-hang law keeps a ceiling, three budgets deep, and
            # below it a finished stage is finished work: warn and carry on.
            # A genuine hang still dies -- each network call carries its own
            # timeout and the run may sleep at most BRAIN_WAIT_CAP_SEC.
            _hard = BUDGET_SEC * 3
            if soft or _worked <= _hard:
                print(f"  WARNING: over budget at {name} ({_worked:.0f}s "
                      f"worked > {BUDGET_SEC}s"
                      + (f", under the {_hard}s hang ceiling"
                         if not soft else "")
                      + ") — continuing with finished work.")
                return
            _hint = ("even Fast mode overran — retry later (network/TTS "
                     "was slow this run)") if fast else \
                "Aborting fast instead of hanging — retry with --fast or fewer clips."
            raise RuntimeError(
                f"Budget exceeded at {name} ({_worked:.0f}s worked > "
                f"{BUDGET_SEC}s"
                + (f", {_waited:.0f}s waited uncounted" if _waited else "")
                + f"). {_hint}")

    def _chk(stage: str = ""):
        if stop_event is not None and stop_event.is_set():
            raise RuntimeError("STOPPED_BY_USER" + (f" at {stage}" if stage else ""))

    def _crew(stage: str, ctx: dict) -> None:
        """Hands get REAL work mid-pipeline (never drills): the Foreman
        wakes the stage owners with actual artifacts so run_step validates
        and lessons file under real names. Never raises, never blocks."""
        try:
            from studio_agents import crew_checkpoint as _cc
            _cc(stage, ctx)
        except Exception:  # noqa: BLE001
            pass

    # One JOJO at a time across desktop + phone + CLI: a second render
    # used to thrash CPU (Kokoro 7x slow) and both runs died. Refuse
    # honestly instead. Never raises out of the friendly message.
    if not _set_ship(status="", park="", video_id=""):
        raise RuntimeError(
            f"SHIP STATE NOT RESET: {_ship_state_path()} is unreadable, "
            "unsupported, or cannot be saved. The previous delivery decision "
            "was preserved; no new work started.")
    LAST_HOOK_LAB.update(winner="", file="")
    # The lab runs OFFLINE (ten shapes, no brain, no quota) and three places
    # downstream read what it returns: the sidecar's `hook_lab`, the reply-bait
    # first comment, and the alternate-title pool that rescues a fatal title.
    # It went missing from this pipeline in the storyboard rewrite, which left
    # all three reading an empty winner forever -- every .meta.json shipped
    # "hook_lab": {"winner": ""}. Restored 2026-12-15.
    # A HOLD means "no lab hook rides" -- the draft's own hook airs. It used to
    # be a raise here, before the lock and before the protected block, which is
    # why it left no record: measured 2026-11-06, four of six clicks died in two
    # seconds on question-shaped topics ("Is Lawn Mowing a Good Side Hustle?"),
    # because hook_phrase_fit calls a question lead an unfillable slot and the
    # lab then refuses all ten of its own shapes. The lab's own docstring says
    # what a hold is for: "the lab holds and the script's own hook airs". The
    # hold is still counted, so the pile can see it.
    _hook_lab = {}
    try:
        from content_gen import hook_factory as _hfP
        _hook_lab = _hfP(topic or "", niche or "Finance") or {}
        if _hook_lab.get("winner"):
            print(f"   Hook lab: 10 tested, winner: "
                  f"{str(_hook_lab['winner'])[:90]}")
        LAST_HOOK_LAB.update(winner=str(_hook_lab.get("winner", "")),
                             file=str(_hook_lab.get("file", "")))
    except Exception as _exc:  # noqa: BLE001
        print(f"   Hook lab skipped ({_exc}). The draft's own hook stands.")
    if _hook_lab.get("hold"):
        print("   Hook lab HOLD: 10 tested, none passed the gate -- the "
              "draft's own hook airs. Continuing (a missing hook is a "
              "quality note, not a reason to kill the click).")
        try:
            from failreceipt import emit as _emitHL
            _emitHL("hook-lab", "hold: no candidate passed",
                    str(topic or "")[:80], -1.0)
        except Exception:  # noqa: BLE001
            pass
    _claimed, _holder = True, ""
    try:
        from proc import try_claim_run as _claim
        _claimed, _holder = _claim(f"pipeline:{topic}"[:60])
    except Exception as _exc:  # noqa: BLE001
        print(f"\nPIPELINE BUSY: the render lock could not be checked ({_exc}). Nothing started.\n")
        return None
    if not _claimed:
        print(f"\nPIPELINE BUSY: JOJO is already rendering "
              f"({_holder}) — this shift stops here. Nothing joined it and "
              f"nothing was queued; the work above this line is spent and no "
              f"video was made. Press again when it finishes.\n")
        return None
    # Fresh ship status per run: a previous "shipped" must never leak
    # into this run's ledger marking (local-only stays unshipped).
    # Q-2 double-render rule: same topic-core rendered within the hour
    # files WHY (receipt + loud print) or gets flagged. Re-renders
    # explain themselves within the hour.
    try:
        import json as _jsRR
        import time as _tRR
        from content_gen import topic_core as _tcRR
        _rrp = OUTPUT_DIR / ".rerender.json"
        _rh = {}
        try:
            _rh = _jsRR.loads(_rrp.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            pass
        _core = ""
        try:
            _core = _tcRR(topic or "")
        except Exception:  # noqa: BLE001
            pass
        if _core:
            _hits = [float(_t) for _t in (_rh.get(_core, []) or [])
                     if _tRR.time() - float(_t) < 3600]
            if _hits:
                print(f"   DOUBLE-RENDER flagged: '{topic[:50]}' rendered "
                      f"{len(_hits)}x this hour — file WHY (lesson) or "
                      f"this flag stands.")
                try:
                    from failreceipt import emit as _emitRR
                    _emitRR("pipeline", "double-render without WHY",
                            str(topic or "")[:80], -1.0, "")
                except Exception:  # noqa: BLE001
                    pass
            _rh[_core] = ([_tRR.time()] + _hits)[-6:]
            try:
                _rrp.write_text(_jsRR.dumps(_rh), encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass

    print(f"\n{'='*60}")
    print(f"FACELESS AUTOMATION PIPELINE - {run_id}")
    print(f"   Niche: {niche} | Topic: {topic}")
    print(f"{'='*60}\n")

    try:
        print("--- [1/6] Generating Script & Metadata ---")
        # Permanent memory: seed this run's dedup with every title that
        # aired on YouTube AND lines ever written (freshness), so neither
        # repeats across videos. Local-only renders never block a re-run.
        if taken_titles is None:
            taken_titles = []
        for t in load_youtube_titles():
            if t not in taken_titles:
                taken_titles.append(t)
        # Shelf exhausted: director found only shipped topics (diet +
        # scout both dry). Refuse loudly with the reason -- never burn
        # a render on an empty order.
        if not str(topic or "").strip():
            raise RuntimeError(
                "Shelf exhausted: scout + diet shelves hold only shipped "
                "topics. Needs fresh research (poll the diet), not a "
                "rerun. Nothing rendered, nothing spent.")
        # Topic-twin block: same core as a video ON YOUTUBE (sequel
        # markers stripped) never re-renders — covers the channel AND
        # earlier videos in this batch. Local-only finals don't count:
        # unshipped work is a draft, not an audience memory. The
        # script-level twin gate catches paraphrase reruns; this catches
        # same-topic reruns before a single second burns.
        # EXCEPTION: translated editions (non-English voice). The same
        # topic in Arabic serves a different audience — new content, not
        # a rerun. The title gets a language tag downstream.
        try:
            from content_gen import topic_twins
            _dup = topic_twins(topic, taken_titles)
            if _dup:
                try:
                    from research_engine import voice_tongue_of as _vt2
                    _vlang2 = _vt2(voice) if voice else "en"
                except Exception:  # noqa: BLE001
                    _vlang2 = "en"
                if _vlang2 != "en":
                    print(f"   Translated edition ({_vlang2}): '{topic[:50]}' "
                          f"already shipped in English — rendering the "
                          f"{_vlang2} version for a new audience.")
                else:
                    # REMATCH exemption (standing retention law): a topic
                    # twinning a rematch-listed title ships ONCE more as a
                    # head-to-head (hook rebuilt, body kept). Count prior
                    # uploads twinning the base: original + 1 rematch max.
                    # Gate judges it like anything else; FAIL parks.
                    _rematch_ok = False
                    try:
                        import json as _jsR
                        _rm = _jsR.loads((OUTPUT_DIR / ".rematch.json")
                                         .read_text(encoding="utf-8")) or {}
                        _bases = [str(t) for t in
                                  (_rm.get("titles", []) or [])]
                        for _b in _bases:
                            if topic_twins(topic, [_b]) or \
                                    topic_twins(_b, [topic]):
                                _n = sum(
                                    1 for _u in taken_titles
                                    if topic_twins(_b, [_u]) or
                                    topic_twins(_u, [_b]))
                                if _n < 2:
                                    _rematch_ok = True
                                    print(f"   Rematch exemption: '{topic[:50]}' "
                                          f"re-ships '{_b[:50]}' head-to-head "
                                          f"(hook rebuilt).")
                                break
                    except Exception:  # noqa: BLE001
                        pass
                    if not _rematch_ok:
                        # SELF-PIVOT (opencode-independent): a twin no longer
                        # kills the run while the shelf holds fresh topics.
                        # Rules: explicit owner title = owner chose it, abort
                        # honest, never override. Translated editions never
                        # reach here (branched above). Max 3 pivots, then the
                        # shelf is honestly dry. Each pivot is offline (zero
                        # quota); recursion re-runs hook lab + twin check for
                        # the adopted topic, and the lock re-enters (same
                        # pid). Budget clock restarts with zero render work
                        # consumed — nothing free, nothing hidden.
                        if title and str(title).strip():
                            raise RuntimeError(
                                f"Topic already on YouTube as '{_dup}'. "
                                f"Twins are banned — pick a fresh angle, not "
                                f"a re-titled rerun. (Explicit title kept: "
                                f"not overridden by self-pivot.)")
                        if (pivot_depth or 0) >= 3:
                            raise RuntimeError(
                                f"Topic already on YouTube as '{_dup}' and "
                                f"3 pivots exhausted — shelf dry for this "
                                f"niche. Needs fresh research (poll the "
                                f"diet), not a rerun. Nothing rendered, "
                                f"nothing spent.")
                        _pivoted = ""
                        try:
                            _pivoted = _pivot_topic(
                                topic, niche, taken_titles or [])
                        except Exception:  # noqa: BLE001
                            _pivoted = ""
                        if not _pivoted:
                            raise RuntimeError(
                                f"Topic already on YouTube as '{_dup}'. "
                                f"Twins are banned — pick a fresh angle, not "
                                f"a re-titled rerun. (A translated edition — "
                                f"non-English voice — is allowed.)")
                        print(f"   Self-pivot #{(pivot_depth or 0) + 1}: "
                              f"'{topic[:50]}' twins '{_dup[:50]}' — shelf "
                              f"offers '{_pivoted[:60]}'. Adopting, run "
                              f"continues (no human, no opencode).")
                        try:
                            from failreceipt import emit as _emitPv
                            _emitPv("pivot",
                                    f"'{topic[:60]}' twinned, adopted "
                                    f"'{_pivoted[:60]}'",
                                    "self-pivot, run continues", -1.0,
                                    niche or "")
                        except Exception:  # noqa: BLE001
                            pass
                        try:
                            (taken_titles or []).append(topic)
                        except Exception:  # noqa: BLE001
                            pass
                        return await run_automation_pipeline(
                            niche, _pivoted, upload=upload,
                            videos_per_line=videos_per_line,
                            voice=voice, title=None,
                            taken_titles=taken_titles,
                            watermark=watermark, publish_at=publish_at,
                            taken_lines=taken_lines,
                            review_hook=review_hook, visual=visual,
                            stop_event=stop_event, fast=fast,
                            pivot_depth=(pivot_depth or 0) + 1)
        except RuntimeError:
            try:
                from proc import release_run as _rel1
                _rel1()
            except Exception:  # noqa: BLE001
                pass
            print("\nPIPELINE FAILED: Topic already on YouTube. "
                  "Aborting before work.\n")
            return None
        except Exception:  # noqa: BLE001
            pass
        try:
            script, meta, final_title = await stage_script(
                niche, topic, voice, title, taken_titles, taken_lines,
                _mark, _chk, _crew, seed_script=seed_script)
        except RuntimeError as _eDoor:
            if "STOPPED_BY_USER" in str(_eDoor):
                raise
            # stage_script guards nine doors that refuse to film a script --
            # filler, off-subject, twin, code-speak, encoding, translation,
            # brain-off. Until 2026-11-06 all nine left a traceback, a wallet
            # row and NO park, so the pile understated how a click really
            # dies (this hour's click died at the filler door, not at the
            # teeth) and the recovery spine had nothing to heal. Recorded
            # like a teeth park, then the same clean stop.
            _dn = script_door(_eDoor)
            _errD = (f"pre-render PARK (script door: {_dn}): "
                     f"{str(_eDoor)[:200]}")
            print(f"\nPIPELINE PARKED at script: {_errD} — no voice, no "
                  f"clips, no render quota burned.\n")
            _parkD = park_script(run_id, topic, niche, None, "", [_dn], _errD)
            _statusD = _park_status(_parkD)
            _render_outcome("", _statusD, reason=_errD, park=_parkD)
            _wallet_note(run_id, topic, niche, _statusD)
            try:
                (OUTPUT_DIR / ".last_error.txt").write_text(
                    f"{datetime.now().isoformat(timespec='seconds')} "
                    f"{_statusD}: {_errD}"[:300], encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            try:
                from proc import release_run as _relD
                _relD()
            except Exception:  # noqa: BLE001
                pass
            return None
        # Pre-render teeth: the post-merge gate fails scripts, never renders
        # — 10/08 proved it (4 evening renders, 4 parks, 0 ships, full quota
        # each). Same functions/thresholds as quality_gate.evaluate, so a
        # pre-render teeth read a SUBSET of the merge gate -- the ones a
        # script alone can answer. A TRUTH failure parks the SCRIPT now (no
        # file yet, so retry_parked skips it loudly) instead of burning voice
        # + clips + render on a doomed video. Advisory taste failures are
        # reported below, not called PARK. A PASS here is not a promise:
        # audio, silence, repeat, readability and the thumb teeth only exist
        # once the file does.
        try:
            from quality_gate import script_teeth as _pre_teeth
            _pre = _pre_teeth(script, niche, topic, final_title)
        except Exception as _e:  # noqa: BLE001
            _pre = {"ok": True, "failed": [], "checks": {}}
            try:
                from safe_state import guard_unknown as _guPre
                _guPre("gate.script_teeth_prerender", "note", str(_e)[:160],
                       default=True)
            except Exception:  # noqa: BLE001
                pass
            print(f"   Pre-render teeth could not run ({_e}) — render proceeds "
                  "and the merge gate judges the file. NOTE: filed as unknown, "
                  "not as clean.")
        # Two kinds of judge, and only one of them gets to kill a click. The
        # TRUTH teeth (SCRIPT_TRUTH_TEETH, five of them since B59) point at a
        # lie -- a number no page ever said, a life this channel never lived,
        # a proof with nothing behind it, the brain's own deliberation read
        # aloud, and a title cut mid-sentence -- and a lie costs the channel,
        # so they still park the SCRIPT for free.
        # The five TASTE teeth (hook, title, chain, twist, action floor) are
        # hand-written shapes that have never been checked against a single
        # view on this channel; measured 2026-11-06 across 114 scripts, each
        # one bit about a draft in ten and all eight sat in series with a
        # solo veto, which is what turned 53% of clicks into an error instead
        # of a video. They now rank the drafts and report on the kept one --
        # every one of them still prints at the merge gate, and the views get
        # the last vote.
        _fails = [str(x) for x in (_pre.get("failed") or [])]
        _truth, _taste = teeth_split(_fails)
        if _taste and not _truth:
            print(f"\n   Taste judges still complain about {_taste} after the "
                  "one evidence draft and every repair round -- "
                  "reported, not fatal. Rendering: the one judge with "
                  "evidence is the channel.\n")
        # B59's second chance, and it is short on purpose: the broken words
        # sit before a colon, so the repair is a different title the machine
        # already wrote for this topic -- not a rewrite of this one. Try the
        # metadata title, the hook lab winner and the script's own lines;
        # keep the first whose shape reads and whose taste passes; park only
        # when none of them does. Same rule the lived_claim lane learned: a
        # tooth with no second attempt is a draft lottery, not a verdict.
        # B60 widened the trigger to the length defect too: taste lost its
        # veto on purpose (a taste complaint must not kill a click), but a
        # title the muzzle will refuse for its length must not be paid for
        # first either. Fixing the string is cheaper than rendering it.
        from quality_gate import fatal_title_failure as _fatal_title_check
        # The headline of a reviewed storyboard is a human decision. Swapping
        # it here only moved the refusal to require_storyboard after the gate
        # calls were paid, so on that path the complaint is reported, not
        # routed around.
        _review_bound = bool(script and isinstance(script[0], dict)
                             and script[0].get("_storyboard"))
        _fatal_title = _fatal_title_check(_pre)
        if _fatal_title and _review_bound:
            print("   Title is bound to the reviewed storyboard: no silent "
                  "swap. Edit the headline and review the storyboard again.")
            _fatal_title = ""
        if _fatal_title:
            _alt = ""
            try:
                from content_gen import (title_lint as _lintS,
                                         title_taste as _tasteS,
                                         shorten_for_feed as _trimS)
                _poolS = [str((meta or {}).get("title") or ""),
                          str((LAST_HOOK_LAB or {}).get("winner", "") or "")]
                _poolS += [str((_l or {}).get("text", ""))
                           for _l in (script or [])
                           if str((_l or {}).get("section", ""))
                           in ("hook", "proof", "step")]
                for _cS in _poolS:
                    for _vS in (_cS, _trimS(_cS)):
                        _vS = " ".join(str(_vS or "").split())
                        if (_vS and _vS.lower() != str(final_title or ""
                                                       ).lower().strip()
                                and _lintS(_vS)[0] == "pass"
                                and _tasteS(_vS)[0]):
                            _alt = _vS
                            break
                    if _alt:
                        break
            except Exception as _eS:  # noqa: BLE001
                _alt = ""
            if _alt:
                try:
                    _rs = _pre_teeth(script, niche, topic, _alt) or {}
                except Exception:  # noqa: BLE001
                    _rs = {}
                _rst, _ = teeth_split([str(x) for x in
                                       (_rs.get("failed") or [])])
                if _rs.get("checks") and not _rst:
                    print(f"   The title as written would cost a render the "
                          f"muzzle refuses anyway ({final_title}) -- "
                          f"shipping a line this run already had: {_alt}")
                    final_title = _alt
                    _pre = _rs
                    _fails = [str(x) for x in (_rs.get("failed") or [])]
                    _truth, _taste = teeth_split(_fails)
                else:
                    print(f"   The clean alternative {_alt} still fails the "
                          f"truth teeth {_rst} -- the original title stands "
                          "and the run parks on what the teeth say.")
            else:
                print("   Nothing this run wrote both reads as a headline and "
                      "fits the feed -- the shape and length complaints are "
                      "in the park paper.")
        # A title-shaped lie was the one truth fail with no repair lane. The
        # critic rounds force SCRIPT LINES (see the lived_claim block in
        # _repair), but the title is chosen after them and never re-tested,
        # so "I Tried 5 Side Hustles In 1 Year" -- a shape this channel's own
        # hits use -- parked the click with zero fix attempted (measured
        # 2026-11-06 14:34, all seven other teeth ok). The lie is in five
        # words, not in the video: say what the pages say instead, and only
        # park if the honest title still fails. Nothing here loosens the
        # tooth -- it gives the tooth the same second chance every line got.
        if (not _review_bound
                and _truth == ["lived_claim"]
                and "title" in str((((_pre.get("checks") or {})
                                     .get("lived_claim") or {})
                                    .get("detail") or ""))):
            _honest = ""
            try:
                from quality_gate import honest_title as _ht
                _honest = str(_ht(final_title) or "").strip()
            except Exception:  # noqa: BLE001
                _honest = ""
            if not _honest:
                # No known claim opening, so the only title the metadata
                # step offers is the next thing to try -- it is written from
                # the topic, not from a life.
                _honest = str((meta or {}).get("title") or "").strip()
                if _honest == final_title:
                    _honest = ""
            if _honest and _honest != final_title:
                try:
                    _re = _pre_teeth(script, niche, topic, _honest) or {}
                except Exception:  # noqa: BLE001
                    _re = {}
                # An empty dict is NOT a pass -- it is the gate failing to
                # run. Only a verdict that actually lists its checks may
                # clear a truth fail.
                _rt, _ = teeth_split([str(x) for x in
                                      (_re.get("failed") or [])])
                # The evidence tooth cannot answer a title question honestly
                # here. The storyboard was attested under the OLD title, and
                # require_storyboard refuses any title that differs from the
                # plan it signed (research_engine.py:1510), while this whole
                # block only runs when `_honest != final_title`. So `evidence`
                # failed by construction: measured 2026-12-15, this reframe
                # could not fire on any run, ever, and the log blamed the new
                # title for a missing signature. An attestation gap is named
                # below as what it is; it is never counted as a lie about the
                # video, and never counted as a pass either.
                _reattest = (_rt == ["evidence"] and "changed after review"
                             in str(((_re.get("checks") or {}).get("evidence")
                                     or {}).get("detail") or ""))
                if _reattest:
                    # Re-measure the same script without putting the new title
                    # to the attestation, so the decision rests on the teeth
                    # that can actually judge it.
                    try:
                        _rn = _pre_teeth(script, niche, topic, "") or {}
                    except Exception:  # noqa: BLE001
                        _rn = {}
                    _rn_truth, _ = teeth_split([str(x) for x in
                                                (_rn.get("failed") or [])])
                    if _rn.get("checks") and not _rn_truth:
                        print("   Title claimed a life the channel never lived"
                              " -- the honest title passes every truth tooth"
                              f" ({final_title} -> {_honest}), but the "
                              "storyboard is attested under the old one.")
                        print("   PARKED for re-attestation, not for a lie: "
                              "approve the storyboard under the new title and"
                              " resume this run.")
                        final_title = _honest
                        _pre = _rn
                        _fails = ["lived_claim_title_needs_reattest"]
                        _truth = list(_fails)
                        _taste = []
                    else:
                        print("   Honest title still fails the truth teeth "
                              f"{_rn_truth} -- the original stands and the "
                              "run parks.")
                elif _re.get("checks") and not _rt:
                    print(f"   Title claimed a life the channel never lived "
                          f"-- reframed to what the pages say: {final_title} "
                          f"-> {_honest}")
                    final_title = _honest
                    _pre = _re
                    _fails = [str(x) for x in (_re.get("failed") or [])]
                    _truth, _taste = teeth_split(_fails)
                else:
                    print("   Honest title still fails the truth teeth "
                          f"{_rt} -- the original stands and the run parks.")
        _fatal_title = _fatal_title_check(_pre)
        if _truth or _fatal_title:
            _err = (f"pre-render PARK (script teeth): {_truth}" if _truth
                    else "pre-render PARK (title shape/length)")
            print(f"\nPIPELINE PARKED at script: {_err} — no voice, no "
                  f"clips, no render quota burned.\n")
            _parkP = park_script(run_id, topic, niche, script, final_title,
                                 _fails if _fatal_title else _truth,
                                 _err, _pre.get("checks"),
                                 _pre.get("telemetry"))
            _statusP = _park_status(_parkP)
            _render_outcome("", _statusP, reason=_err, park=_parkP)
            _wallet_note(run_id, topic, niche, _statusP)
            try:
                (OUTPUT_DIR / ".last_error.txt").write_text(
                    f"{datetime.now().isoformat(timespec='seconds')} "
                    f"{_statusP}: {_err}"[:300], encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            try:
                from proc import release_run as _relP
                _relP()
            except Exception:  # noqa: BLE001
                pass
            return None
        from research_engine import require_storyboard
        require_storyboard(script, topic, final_title, voice or "", meta)
        raw_audio_path, vo_timings, vo_dur = await stage_voice(
            niche, topic, voice, script, final_title, run_id,
            _mark, _chk, _crew)
        scene_videos, sourcer = await stage_clips(
            niche, topic, voice, script, final_title, videos_per_line,
            review_hook, visual, stop_event, fast, _t0,
            _mark, _chk, _crew)
        final_video_path, vid_dur = await stage_render(
            niche, topic, voice, script, final_title, raw_audio_path,
            vo_timings, vo_dur, run_id, watermark, _mark, _chk, _crew,
            scene_videos=scene_videos)
        final_audio_path = await stage_sound(
            niche, topic, script, final_video_path, raw_audio_path,
            vo_timings, run_id,
            _mark, _crew)
        _outcome = await stage_merge(
            niche, topic, voice, script, meta, final_title,
            final_video_path,
            final_audio_path, upload, publish_at, run_id, _mark, _crew)
        if not isinstance(_outcome, dict) or not _outcome.get("status"):
            raise RuntimeError("stage_merge returned no terminal render/ship status")
        final_output = str(_outcome.get("file") or "")
        _status = str(_outcome.get("status") or "")
        _reason = str(_outcome.get("reason") or "")
        _render_ok = _render_succeeded(_status)
        _uploaded = _status == "shipped"

        # Wallet, crew and SLI all read the SAME terminal fact. A durable queue
        # row is a successful render but not an upload; a gate park is neither.
        _wallet_note(run_id, topic, niche, _status)
        _crew("final", {"topic": topic, "niche": niche, "voice": voice,
                        "script": script, "title": final_title,
                        "final_path": final_output, "run_id": run_id,
                        "upload": False, "ship_status": _status,
                        "shipped": _uploaded,
                        "video_id": str(_outcome.get("video_id") or ""),
                        "reason": _reason})

        print(f"\n{'='*60}")
        if _status == "queued":
            print(f"PIPELINE QUEUED - {run_id} (durable; NOT shipped)")
        elif _render_ok:
            print(f"PIPELINE COMPLETE - {run_id} ({_status})")
        else:
            print(f"PIPELINE {_status.upper()} - {run_id}: {_reason}")
        prev, parts = 0.0, []
        for name, total in _stages.items():
            parts.append(f"{name} {total - prev:.0f}s")
            prev = total
        print(f"Stage times: {' | '.join(parts)} | TOTAL {round(_time.time() - _t0, 1)}s")
        print(f"{'='*60}\n")

        # Error Budget measures render success, not the upload flag. Queued and
        # local-only renders succeeded; parked/failed renders did not.
        try:
            from error_budget import record_render, budget_status, is_frozen
            _eb = record_render(success=_render_ok, metadata={
                "run_id": run_id, "niche": niche, "topic": topic,
                "uploaded": _uploaded, "ship_status": _status,
                "error": "" if _render_ok else _reason[:200], "fast": fast,
            })
            print(f"Error Budget: SLI={_eb['current_sli']*100:.2f}% "
                  f"Budget left={_eb['budget_remaining_pct']:.1f}% "
                  f"{'FROZEN' if _eb['freeze'] else ''}")
            if _eb["freeze"]:
                print(f"  Freeze reason: {_eb['freeze_reason']}")
        except Exception:
            pass

        # Only successful renders donate titles/lines to the learning stream.
        # A gate-rejected or unqueued file is not completed work.
        if _render_ok and not _stub_bytes(final_output):
            save_used_title(final_title)
            save_used_lines([line["text"] for line in script])
            try:
                from content_gen import action_scores as _fA
                from content_gen import specificity_scores as _fS
                _fl = [str(l.get("text", "")) for l in (script or [])]
                _fa = _fA(script)
                _fs = _fS(script)
                _stream = BASE_DIR / "output" / ".forge" / "stream.jsonl"
                _stream.parent.mkdir(parents=True, exist_ok=True)
                import json as _fJ
                with open(_stream, "a", encoding="utf-8") as _ff:
                    _ff.write(_fJ.dumps(
                        {"kind": "draft", "input": topic,
                         "target": "\n".join(_fl[:8])}) + "\n")
                    _ff.write(_fJ.dumps(
                        {"kind": "judge", "input": "\n".join(_fl[:8]),
                         "target": f"teach "
                         f"{sum(1 for x in _fa if x >= 1)}/8, concrete "
                         f"{sum(1 for x in _fs if x >= 1)}/8"}) + "\n")
            except Exception:  # noqa: BLE001
                pass
            # "Aired" means AIRED. Queued/local/failed outputs never ban clips.
            try:
                if _uploaded:
                    _shipped = [p for paths in scene_videos.values()
                                for p in paths]
                    sourcer._mark_shipped(_shipped)
            except Exception:  # noqa: BLE001
                pass
        try:
            from proc import release_run as _rel0
            _rel0()
        except Exception:  # noqa: BLE001
            pass
        try:
            _summary = (f"ok ({_status})" if _render_ok
                        else f"{_status}: {_reason or 'terminal refusal'}"[:300])
            (OUTPUT_DIR / ".last_error.txt").write_text(
                f"{datetime.now().isoformat(timespec='seconds')} {_summary}",
                encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return final_output if _render_ok else None

    except Exception as e:
        if "STOPPED_BY_USER" in str(e):
            print("\n■ Stopped by user — run halted cleanly, no partial upload.\n")
            try:
                from proc import release_run as _rel3
                _rel3()
            except Exception:  # noqa: BLE001
                pass
            raise
        print(f"\nPIPELINE FAILED: {e}")
        traceback.print_exc()
        _wallet_note(run_id, topic, niche, "failed")
        # A death that leaves no paper is a death nobody counts. Measured
        # 2026-11-06: a voiceover failure printed a traceback, cost the whole
        # click and wrote nothing into .parked, so the pile -- and every
        # verdict built from it -- could not see the stage at all.
        _died = death_stage(_stages, traceback.format_exc())
        print(f"\nPIPELINE PARKED at {_died}: the run died in that stage. "
              "A record is written, so the count sees it and the healer can "
              "find it.\n")
        _scr, _ttl = None, ""
        if "script" in _stages:
            try:
                _scr, _ttl = script, final_title
            except Exception:  # noqa: BLE001
                pass
        _pp = park_script(run_id, topic, niche, _scr, _ttl, [f"{_died}_death"],
                          f"pre-render PARK (stage death: {_died}): {str(e)[:200]}")
        if _pp:
            # The park paper was always written; the crew's cause reader follows
            # LAST_SHIP["park"], and nobody put the path there for a stage death.
            # Measured 2026-12-17, ship attempt 2: the record named the refused
            # dark cut in full while the table logged "Render failed (no cause
            # recorded)". No media exists, so this is the script-park status with a
            # death inside it, which `_failure_cause` reads out of `failed`.
            _set_ship(status=_park_status(True), park=_pp, video_id="")
        try:
            (OUTPUT_DIR / ".last_error.txt").write_text(
                f"{datetime.now().isoformat(timespec='seconds')} {e}"[:300],
                encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        # Error Budget: record failure
        try:
            from error_budget import record_render
            record_render(success=False, metadata={
                "run_id": run_id, "niche": niche, "topic": topic,
                "error": str(e)[:200],
            })
        except Exception:
            pass
        try:
            from proc import release_run as _rel2
            _rel2()
        except Exception:  # noqa: BLE001
            pass
        return None
    except BaseException:
        # Violent exits (Ctrl-C, task cancel, SystemExit) skip every
        # `except Exception` above — release the lock anyway so the next
        # run doesn't read BUSY for 90 min. Never swallows: re-raised.
        try:
            from proc import release_run as _relB
            _relB()
        except Exception:  # noqa: BLE001
            pass
        raise

def _wallet_note(run_id, topic, niche, status) -> dict:
    """Print and bank what this run cost the free brains, then return the row.

    The currency here is calls and minutes, not dollars: every brain in this
    loop is a free tier and the cash line is genuinely zero. `status` says what
    the calls bought -- shipped, queued, rendered_locally, parked_script,
    failed -- because 38 refusals that end in a park are a different story than 6 calls
    that end in a video. A resume of the same run id re-reads the same ledger,
    so its row is the CUMULATIVE cost of that video; readers take the last row
    per run, never the sum. Never raises: a missing wallet line must not cost
    a finished video.
    """
    try:
        import json as _JW
        import datetime as _dW
        from script_ai import brain_sheet as _bsW, sheet_line as _slW
        _sh = _bsW(run=str(run_id or ""))
        _row = {"v": 1, "run_id": str(run_id), "topic": str(topic),
                "niche": str(niche), "status": str(status),
                "day": _dW.datetime.now().strftime("%Y-%m-%d"),
                "calls": _sh["calls"], "answered": _sh["answered"],
                "refused": _sh["refused"], "tok_in": _sh["tok_in"],
                "tok_out": _sh["tok_out"],
                "tok_unknown": _sh["tok_unknown"],
                "by_brain": _sh["by_brain"],
                "by_purpose": _sh["by_purpose"],
                "wait_s": round(float(_sh["wait_s"]), 1)}
        _p = OUTPUT_DIR / ".forge" / "wallet.jsonl"
        _p.parent.mkdir(parents=True, exist_ok=True)
        from safe_state import append_jsonl
        if not append_jsonl(str(_p), _row):
            raise OSError("wallet record not saved")
        print(f"   {_slW(_sh)}")
        return _row
    except Exception as _eW:  # noqa: BLE001
        print(f"   Wallet note skipped ({_eW.__class__.__name__}: "
              f"{str(_eW)[:80]}).")
        return {}


def print_wallet(days: int = 7) -> str:
    """Read the run ledger: what the free brains were asked, answered,
    refused and charged, day by day, plus the one number the owner cannot get
    any other way -- calls per shipped video.

    Reads output/.forge/wallet.jsonl (written by `_wallet_note`) and nothing
    else: no brain is contacted, no run is started, no video is moved. Videos
    that shipped before this ledger existed are absent, and the print says so
    instead of averaging over a shorter history than it shows. Never raises.
    """
    try:
        import json as _JW
        import os as _oW
        import datetime as _dW
        _p = OUTPUT_DIR / ".forge" / "wallet.jsonl"
        if not _p.exists():
            return ("Wallet: no run ledger yet (output/.forge/wallet.jsonl "
                    "does not exist). It fills itself: the next run writes "
                    "its line at the end. Nothing was run to show this.")
        _runs, _bad = {}, 0
        for _ln in _p.read_text(encoding="utf-8",
                                errors="replace").splitlines():
            _ln = _ln.strip()
            if not _ln:
                continue
            try:
                _r = _JW.loads(_ln)
                if (not isinstance(_r, dict) or not _r.get("run_id")
                        or _r.get("v", 0) not in (0, 1)):
                    raise ValueError("unsupported wallet record")
                _dW.datetime.strptime(_r["day"], "%Y-%m-%d")
                for _key in ("calls", "refused", "tok_in", "tok_out"):
                    if type(_r.get(_key)) is not int or _r[_key] < 0:
                        raise ValueError("invalid wallet count")
                import math
                if not math.isfinite(float(_r.get("wait_s", 0))):
                    raise ValueError("invalid wallet wait")
            except Exception:  # noqa: BLE001
                _bad += 1
                continue
            # A resumed run replaces its cumulative cost, never adds to it.
            _runs[str(_r["run_id"])] = _r
        _cutoff = _dW.datetime.now() - _dW.timedelta(days=max(1, int(days)))
        _by_day = {}
        for _r in _runs.values():
            try:
                _d = _dW.datetime.strptime(str(_r.get("day", "")),
                                           "%Y-%m-%d")
            except Exception:  # noqa: BLE001
                continue
            if _d < _cutoff:
                continue
            _k = _d.strftime("%Y-%m-%d")
            _by_day.setdefault(_k, []).append(_r)
        _lines = [f"WALLET -- last {days} day(s), read from "
                  f"{_oW.path.relpath(_p, BASE_DIR)}",
                  "  (cost is calls and tokens, not dollars: every brain "
                  "here is a free tier)"]
        if _bad:
            _lines.append(f"  INCOMPLETE: {_bad} damaged or unsupported record(s); "
                          "totals cover readable records only.")
        _t_calls = _t_ref = _t_tok = 0
        _t_ship = _t_park = 0
        for _k in sorted(_by_day, reverse=True):
            _rs = _by_day[_k]
            _c = sum(int(r.get("calls", 0) or 0) for r in _rs)
            _rf = sum(int(r.get("refused", 0) or 0) for r in _rs)
            _tk = sum(int(r.get("tok_in", 0) or 0)
                      + int(r.get("tok_out", 0) or 0) for r in _rs)
            _wt = sum(float(r.get("wait_s", 0) or 0) for r in _rs)
            _sp = sum(1 for r in _rs if str(r.get("status")) == "shipped")
            _pk = sum(1 for r in _rs
                      if "parked" in str(r.get("status")))
            _fl = sum(1 for r in _rs if str(r.get("status")) == "failed")
            _t_calls += _c
            _t_ref += _rf
            _t_tok += _tk
            _t_ship += _sp
            _t_park += _pk
            _lines.append(
                f"  {_k}: {len(_rs)} run(s) -> {_sp} shipped, {_pk} parked, "
                f"{_fl} failed | {_c} calls ({_rf} refused) | "
                f"{_tk:,} tokens | {_wt / 60:.1f} min waited")
        if not _by_day:
            _lines.append(f"  nothing inside {days} day(s) of history.")
        _lines.append(
            f"  TOTAL {_t_calls} calls ({_t_ref} refused), {_t_tok:,} tokens"
            f" over {len(_by_day)} active day(s).")
        if _t_ship:
            _lines.append(f"  Per shipped video: "
                          f"{_t_calls / _t_ship:.1f} calls, "
                          f"{_t_tok // _t_ship:,} tokens.")
        else:
            _lines.append("  No shipped video in the readable records for this "
                          "window; local-only videos are not uploads.")
        if _t_calls:
            _lines.append(
                f"  Refusal rate: {_t_ref * 100.0 / _t_calls:.0f}% of all "
                "asks were turned away by a ceiling.")
        return "\n".join(_lines)
    except Exception as _eW2:  # noqa: BLE001
        return f"Wallet unreadable ({_eW2.__class__.__name__}: {_eW2})"


# ------------------------------------------------------------------
# B51 (law A9): the promise ledger.
#
# Measured 2026-11-09 on the 31 sidecars in output/: every single one ends
# with the machine's own words -- "... did it land for you? Drop your number
# below, I read everything." -- and the parked CTA pile includes "Comment
# PLAN and I will send the 3-bag list". Those are promises made to viewers in
# the channel's name. Nothing in the machine wrote them down, nothing showed
# them later, and no code path answered a comment, so the debt was invisible
# by construction: the owner cannot pay what he cannot see.
#
# The ledger is the seeing, not the paying. One append-only file
# (output/.promises.jsonl) holds one row per promise a SHIPPED video made
# (a park airs nothing, so it owes nothing), and --promises reads it back
# with the quoted words and the age of the debt. Deliberately no replies:
# automating comment answers needs his explicit word, and a machine that
# talks to viewers unattended is a different product than the one he bought.
# ------------------------------------------------------------------

#: Non-Latin script ranges, so an unscreened Arabic or Hindi CTA is reported
#: as unread instead of as "no promises" -- the B42 mistake (a tongue gate
#: that called every Latin string English and so could only find zero).
_NON_LATIN = "؀-ۿऀ-ॿל-ת"

#: The words that make the channel owe somebody something, with what they
#: owe. Kept to shapes this product actually emits, each measured above.
_P_SHAPES = (
    # (kind, what is owed, regexes over the promise text)
    ("answer_comments",
     "read and answer the comments on this video",
     (r"drop your number", r"i read everything",
      r"i(?:'ll|’ll| will)? (?:read|answer|reply to|respond to) "
      r"(?:every|all|each)",
      r"comment your \w", r"tell me (?:in the comments?|below)",
      r"let(?:s|')? (?:me|us) know (?:in the comments?|below)",
      # Arabic: "write to me / in the comments / send me".
      r"اكتب\s+(?:لي|في)", r"في\s+التعليقات", r"أرسل\s+لي")),
    ("deliver_artifact",
     "get the promised file to the viewers who asked for it",
     (r"link in the (?:description|bio|comments?)",
      r"(?:full|complete) (?:guide|list|template|checklist) in the")),
)

#: "Comment STEP and I'll send the checklist" -- keyword plus a delivery
#: verb is its own, heavier kind of debt: a named viewer is waiting on a
#: named thing. Extracted separately so the keyword and the artifact can be
#: quoted back, not just counted.
_P_KEYWORD = re.compile(
    r"comment(?:\s+with)?\s+[\"']([a-z0-9][a-z0-9+#_-]{1,15})[\"']"
    r"|comment(?:\s+with)?\s+([a-z0-9][a-z0-9+#_-]{1,15})\b",
    re.IGNORECASE)
#: "Comment your worst wait time" is not a keyword, and treating "your" as
#: one would invent a debt shaped like a promise nobody made. Measured on the
#: park pile: that sentence is a real CTA (1 of 23).
_P_KEYWORD_STOP = {"below", "here", "there", "in", "on", "with", "your",
                   "the", "a", "an", "and", "or", "to", "me", "it", "this",
                   "that", "what", "when", "if", "using", "us", "my", "any"}
_P_DELIVER = re.compile(
    r"(?:i|we)(?:'ll|’ll| will)?\s*(send|dm|message|mail|forward|put|"
    r"share|give|drop|post)\b", re.IGNORECASE)
_P_ARTIFACT = re.compile(
    r"(?:the|your|a|an)\s+((?:[a-z0-9_-]+\s+){0,3}?"
    r"(?:checklist|list|template|guide|pdf|sheet|spreadsheet|script|"
    r"calculator|plan|kit|file|breakdown|worksheet))\b", re.IGNORECASE)


def promise_debts(texts) -> list:
    """One debt dict per promise, for [(source, text)] of one ship. Pure.

    A text can owe more than one thing (a keyword send AND a link in the
    description), so this returns a list rather than a yes/no. Arabic or
    Hindi that no shape matched becomes a tongue_unscreened debt instead of
    nothing -- refusing to guess is the honest answer, and it is the only
    reason this file can be trusted on a channel that ships three tongues.
    """
    out = []
    for src, txt in (texts or []):
        t = str(txt or "").strip()
        if len(t) < 12:
            continue
        _hit = False
        for kind, owe, pats in _P_SHAPES:
            for p in pats:
                try:
                    _m = re.search(p, t.lower()) or re.search(p, t)
                except Exception:  # noqa: BLE001
                    continue
                if _m:
                    _hit = True
                    out.append({"source": str(src), "kind": kind,
                                "keyword": "", "artifact": "",
                                "owe": owe, "quote": t[:180]})
                    break
        _kw = ""
        try:
            _mk = _P_KEYWORD.search(t)
            if _mk:
                _kw = str(_mk.group(1) or _mk.group(2) or "").strip()
                if _kw.lower() in _P_KEYWORD_STOP:
                    _kw = ""
        except Exception:  # noqa: BLE001
            pass
        _dl = bool(_P_DELIVER.search(t))
        _ma = _P_ARTIFACT.search(t)
        _art = str(_ma.group(1)).strip() if _ma else ""
        if _kw and (_dl or _art):
            _hit = True
            out.append({
                "source": str(src), "kind": "keyword_send",
                "keyword": _kw, "artifact": _art,
                "owe": (f"send the {_art} to every viewer who comments "
                        f"{_kw.upper()}" if _art else
                        f"answer every viewer who comments {_kw.upper()}"),
                "quote": t[:180]})
        elif _kw or (_dl and _art):
            # Asked for something, promised something, but not in the clean
            # shape -- still a debt, still his eyes, just unnamed.
            _hit = True
            out.append({"source": str(src), "kind": "vague_send",
                        "keyword": _kw, "artifact": _art,
                        "owe": "work out what this line promised and pay it",
                        "quote": t[:180]})
        if not _hit and re.search(f"[{_NON_LATIN}]", t):
            out.append({"source": str(src), "kind": "tongue_unscreened",
                        "keyword": "", "artifact": "",
                        "owe": "read this line by eye: the ledger does not "
                               "speak its tongue",
                        "quote": t[:180]})
    return out


def _promises_path() -> str:
    return str(OUTPUT_DIR / ".promises.jsonl")


def _promise_id(video_id, kind, quote) -> str:
    import hashlib
    return hashlib.sha1(f"{video_id}|{kind}|{quote}".encode(
        "utf-8")).hexdigest()[:8]


def _promises_fold() -> tuple:
    """(open rows, closed ids, total rows) -- append-only events folded.

    An "open" row is a debt, a "close" row cancels it by id. Nothing rewrites
    history: a paid promise stays on paper with the day it was paid, which is
    the only way the report can say how long it took.
    """
    import json as _JP
    _open, _closed, _n = [], set(), 0
    try:
        _p = _promises_path()
        if not os.path.isfile(_p):
            return (_open, _closed, 0)
        for _ln in open(_p, encoding="utf-8", errors="replace"):
            _ln = _ln.strip()
            if not _ln:
                continue
            _n += 1
            try:
                _r = _JP.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(_r, dict):
                continue
            if str(_r.get("ev", "open")) == "close":
                _closed.add(str(_r.get("id", "")))
            else:
                _open.append(_r)
        _open = [r for r in _open if str(r.get("id", "")) not in _closed]
    except Exception:  # noqa: BLE001
        pass
    return (_open, _closed, _n)


def _promises_seen() -> set:
    """Every promise id ever opened, paid or not -- the dedupe key.

    Measured live 2026-11-09 in test_promise_ledger: a debt he had closed
    came back after --promises-scan, because the guard only looked at OPEN
    rows. A promise he paid off must not be re-banked by a second read of
    the same pile; the paper trail says "was owed, was paid", never "owed
    again".
    """
    import json as _JS
    out = set()
    try:
        _p = _promises_path()
        if not os.path.isfile(_p):
            return out
        for _ln in open(_p, encoding="utf-8", errors="replace"):
            _ln = _ln.strip()
            if not _ln:
                continue
            try:
                _r = _JS.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(_r, dict) and str(_r.get("ev", "open")) != "close":
                out.add(str(_r.get("id", "")))
    except Exception:  # noqa: BLE001
        pass
    return out


def promise_note_ship(video_id: str, title: str, file: str,
                      texts=None) -> list:
    """Bank every promise this SHIPPED video made. Called from
    _record_upload, so it fires on every ship door (main, queue, crew, app,
    Mac) and on no other path. Returns the new rows; never raises.

    Sources, in the order the viewer meets them: the spoken CTA (meta key
    "cta", added to the sidecar 2026-11-09 because the words the voice read
    were never kept on disk at all), the pinned first comment, and the
    description. Whatever is not on disk is not read -- and promises_scan
    says which videos that was, instead of reporting them as debt-free.
    """
    new = []
    try:
        import datetime as _dP
        from safe_state import append_jsonl
        if not str(video_id or "").strip():
            return []
        _txts = list(texts or [])
        if not _txts:
            _mp = str(file or "") + ".meta.json"
            if not os.path.isfile(_mp):
                _mp = str(OUTPUT_DIR / (os.path.basename(
                    str(file or "")) + ".meta.json"))
            try:
                import json as _jS
                _md = _jS.loads(open(_mp, encoding="utf-8",
                                     errors="replace").read() or "{}")
            except Exception:  # noqa: BLE001
                _md = {}
            for _k in ("cta", "first_comment", "description"):
                _v = str(_md.get(_k, "") or "")
                if _v:
                    _txts.append((_k, _v.replace("\n", " ")))
        _run = ""
        try:
            _stem = os.path.splitext(os.path.basename(str(file or "")))[0]
            if _stem.endswith("_final"):
                _stem = _stem[:-len("_final")]
            _run = _stem
        except Exception:  # noqa: BLE001
            pass
        _known = _promises_seen()
        _now = _dP.datetime.now()
        for _d in promise_debts(_txts):
            _id = _promise_id(str(video_id), _d["kind"] + _d["keyword"],
                              _d["quote"])
            if _id in _known:
                continue  # a re-ship or resume must not double-count a debt
            _row = dict(_d) | {
                "ev": "open", "id": _id,
                "video_id": str(video_id), "title": str(title)[:90],
                "run_id": _run, "day": _now.strftime("%Y-%m-%d"),
                "time": _now.isoformat(timespec="minutes")}
            if append_jsonl(_promises_path(), _row):
                _known.add(_id)
                new.append(_row)
    except Exception as _eP:  # noqa: BLE001
        try:
            from safe_state import log_error
            log_error("promise_note_ship", _eP)
        except Exception:  # noqa: BLE001
            pass
    return new


def promises_scan(limit: int = 200) -> str:
    """Read the sidecars of everything already shipped and bank their
    promises -- because the ledger starts empty and the channel does not.

    31 videos aired before this file existed, each carrying the same "I read
    everything" line. Without the scan, --promises would print "0 open"
    against a channel that owes 31 answers: a green light made of an
    instrument blind spot. Uploads whose sidecar is gone are counted as
    unread, not skipped in silence. Never uploads, never replies, never
    calls a brain.
    """
    lines = []
    try:
        _ups = load_uploads() or []
        _n_new = _n_nofile = _n_seen = 0
        for _u in _ups[:limit]:
            if _u.get("deleted"):
                continue
            _fp = str(_u.get("file", "") or "")
            if not _fp:
                _n_nofile += 1
                continue
            _mp = str(OUTPUT_DIR / _fp) + ".meta.json"
            if not os.path.isfile(_mp):
                _n_nofile += 1
                continue
            _rows = promise_note_ship(str(_u.get("id", "")),
                                      str(_u.get("title", "")),
                                      str(OUTPUT_DIR / _fp))
            _n_new += len(_rows)
            _n_seen += 1
            for _r in _rows:
                lines.append(
                    f"   + {_r['id']} {_r['kind']}"
                    f"{('/' + _r['keyword'].upper()) if _r['keyword'] else ''}"
                    f" :: {str(_r['title'])[:40]}")
        from safe_state import plural as _pl
        lines.insert(
            0, f"promise scan: {_pl(_n_seen, 'shipped video')} read, "
               f"{_pl(_n_new, 'promise row')} new, {_n_nofile} without a "
               "sidecar (unread, not zero).")
        lines.append("   nothing was replied to: this bank records the debt.")
    except Exception as _eS:  # noqa: BLE001
        return (f"Promise scan failed ({_eS.__class__.__name__}: "
                f"{str(_eS)[:90]}). Nothing uploaded.")
    return "\n".join(lines)


def close_promise(promise_id: str) -> str:
    """Mark one debt paid, in his name. Appends a close event and leaves the
    open row on paper with its age."""
    import datetime as _dC
    from safe_state import append_jsonl
    try:
        _pid = str(promise_id or "").strip().lower()
        if not _pid:
            return "close-promise: give a promise id (see --promises)."
        _open, _closed, _ = _promises_fold()
        _byid = {str(r.get("id", "")): r for r in _open}
        if _pid in ("last", "newest") and _open:
            _pid = str(_open[-1]["id"])
        elif _pid in ("first", "oldest") and _open:
            _pid = str(_open[0]["id"])
        if _pid not in _byid:
            return (f"close-promise: '{_pid}' is not an open promise "
                    f"({len(_byid)} open). --promises lists them.")
        _r = _byid[_pid]
        _now = _dC.datetime.now()
        ok = append_jsonl(_promises_path(), {
            "ev": "close", "id": _pid, "kind": str(_r.get("kind", "")),
            "video_id": str(_r.get("video_id", "")),
            "day": _now.strftime("%Y-%m-%d"),
            "time": _now.isoformat(timespec="minutes"), "by": "owner"})
        if not ok:
            return f"close-promise: could not write {_promises_path()}."
        return (f"promise {_pid} closed: {_r['kind']} on "
                f"{str(_r.get('title'))[:50]} -- took "
                f"{str(_r.get('day'))} to {str(_now)[:10]}.")
    except Exception as _eC:  # noqa: BLE001
        return f"close-promise failed ({str(_eC)[:90]}). Nothing uploaded."


def print_promises(days: int = 90) -> str:
    """The `--promises` door: what the channel still owes its viewers.

    Reads output/.promises.jsonl and nothing else -- no brain, no upload, no
    comment touched. Says which videos could not be read, because an honest
    "31 open" is worth more than a confident "0 open". Never raises.
    """
    try:
        import datetime as _dP
        _open, _closed, _ntot = _promises_fold()
        _p = _promises_path()
        if not _ntot:
            return ("Promises: no ledger yet ("
                    f"{os.path.relpath(_p, BASE_DIR)} does not exist).\n"
                    "  It fills itself two ways: every ship banks its own "
                    "promises, and\n"
                    "  python main.py --promises-scan reads the videos that "
                    "shipped before it\n"
                    "  existed. Nothing was run to show this.")
        _cut = _dP.datetime.now() - _dP.timedelta(days=max(1, int(days)))
        _in = []
        for _r in _open:
            try:
                if _dP.datetime.strptime(str(_r.get("day", "")),
                                         "%Y-%m-%d") < _cut:
                    continue
            except Exception:  # noqa: BLE001
                pass
            _in.append(_r)
        _lines = [f"PROMISES -- {len(_in)} open, {len(_closed)} paid, read "
                  f"from {os.path.relpath(_p, BASE_DIR)}",
                  "  A promise is this channel's own words, quoted below. "
                  "Nothing here answers\n  a viewer: jojo writes the debt, "
                  "you pay it. (Automated replies would need\n"
                  "  your word, and no comment has been touched to make "
                  "this page.)"]
        if not _in:
            _lines.append(f"  nothing open inside {days} day(s).")
            return "\n".join(_lines)
        _by_kind = {}
        for _r in _in:
            _by_kind.setdefault(str(_r.get("kind", "?")), []).append(_r)
        _now = _dP.datetime.now()
        for _k in sorted(_by_kind, key=lambda x: -len(_by_kind[x])):
            _rs = _by_kind[_k]
            _lines.append(f"\n  {_k} -- {len(_rs)} open")
            for _r in sorted(_rs, key=lambda x: str(x.get("day", "")))[:12]:
                try:
                    _age = (_now - _dP.datetime.strptime(
                        str(_r.get("day", "")), "%Y-%m-%d")).days
                except Exception:  # noqa: BLE001
                    _age = -1
                _lines.append(
                    f"    [{_age}d] {_r['id']} :: "
                    f"{str(_r.get('title'))[:44]} :: {_r.get('source', '?')}")
                _lines.append(f"          owes: {_r.get('owe', '')[:110]}")
                _lines.append(
                    f"          said: \"{str(_r.get('quote'))[:175]}\"")
            if len(_rs) > 12:
                _lines.append(f"    ... {len(_rs) - 12} more of this kind")
        _lines.append("\n  Pay one off:  python main.py --promise-done <id>")
        _lines.append("  Videos shipped before the ledger existed only appear "
                      "here after\n  --promises-scan; a sidecar that is gone "
                      "is counted as unread, not as\n"
                      "  a video that promised nothing.")
        return "\n".join(_lines)
    except Exception as _eP2:  # noqa: BLE001
        return (f"Promises unreadable ({_eP2.__class__.__name__}: "
                f"{str(_eP2)[:90]})")


def _park_failure_words(record) -> tuple:
    """(teeth, the gate's own detail strings) for one park. A pre-render
    park already carries its failed teeth; a post-render park's why lives in
    the gate receipt next to its video.

    The details are quoted, not written by us: the repair lesson the
    supervisor files is the gate's own sentence about its own tooth, so a
    resume changes an input without inventing a new theory of quality.
    Never raises."""
    import json as _jW
    try:
        if record.get("pre_render"):
            _t = [str(x) for x in (record.get("failed") or [])]
            return (_t, [])
        _fp = find_parked_video(str(record.get("file", "")))
        if not _fp:
            return ([], [])
        _cand = dict.fromkeys([
            os.path.splitext(_fp)[0] + ".gate.json",
            str(OUTPUT_DIR / (os.path.basename(_fp)[:-4] + ".gate.json"))])
        for _gp in _cand:
            try:
                if not os.path.isfile(_gp):
                    continue
                _gd = _jW.loads(open(_gp, encoding="utf-8").read() or "{}")
                if str(_gd.get("verdict", "")) == "PASS":
                    # Nothing to repair: this video passed its judges, so
                    # the reason it is parked is a ship problem (quota,
                    # paperwork, a dead link), not a script problem. A
                    # lesson here would teach the writer to fix a draft the
                    # gate already accepted.
                    return ([], [])
                _teeth, _det = [], []
                for _k, _v in (_gd.get("checks") or {}).items():
                    try:
                        if isinstance(_v, dict) and not _v.get("ok"):
                            _teeth.append(str(_k))
                            _d = str(_v.get("detail", "")).strip()
                            if _d:
                                _det.append(f"{_k}: {_d[:90]}")
                    except Exception:  # noqa: BLE001
                        continue
                if not _teeth:
                    _teeth = [str(x) for x in (_gd.get("failed") or [])]
                return (_teeth, _det)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    return ([], [])


def _teach_failure(topic: str, teeth, details) -> str:
    """One resume must change one input. This is that input: the exact
    teeth, in the gate's own words, filed in the crew's lesson ledger --
    the file script_ai already reads aloud into every prompt
    ("what this channel just learned the hard way: do not repeat it").

    Goes through studio_agents.teach, so a suite run stands it down instead
    of pushing the owner's real post-mortems out of the newest window (#63).
    Returns the lesson text, "" when nothing was filed. Never raises."""
    try:
        _t = ",".join(sorted({str(x).split(":")[0].strip()
                             for x in (teeth or []) if x}))[:120]
        if not _t:
            return ""
        _lesson = (f"{str(topic)[:60]}: the gate cut {_t}"
                   + (f" -- {('; '.join(details))[:170]}"
                      if details else "")
                   + ". Re-rendering this topic without fixing that is the "
                     "same park twice.")
        from studio_agents import teach as _teachS
        _teachS("supervisor", _lesson,
                artifact={"before": f"parked on {_t}",
                          "after": "re-render under repair"})
        return _lesson
    except Exception:  # noqa: BLE001
        return ""


def supervise_to_queue(limit: int = 1, dry_run: bool = False,
                       only_run: str = "", outcome: dict | None = None) -> str:
    """Bounded self-healing supervisor: oldest retryable parked topic gets
    ONE fresh render each (no upload), gate-PASS results get enqueued for
    the owner's ship click. Never fires an upload itself — the queue is
    the farthest autonomy reaches; PUBLIC stays a human decision.

    A re-render of the same inputs re-fails the same teeth, so this does
    not simply render again: the teeth that rejected the topic are filed in
    the crew's own lesson ledger first (_teach_failure), and that ledger is
    what the script prompt reads. Tries are counted PER STRATEGY
    (STRATEGY_MAX): a park out of every strategy is retired onto the
    dead-letter list with the reason attached, instead of sitting in the
    pile looking retryable forever.

    Bounds: `limit` topics per call, per-strategy tries per record
    (tracked in the park JSON), lock/refusal honored, every step
    receipted. `only_run` narrows to one park (the phone triage page).
    dry_run prints the plan and touches nothing. Never raises.
    """
    import glob as _gbS
    import json as _jsS
    _outcome = outcome if outcome is not None else {}
    _outcome.update(delivered=0, attempted=0, error=False)
    try:
        from proc import locked as _lockedS
        _held, _holder = _lockedS()
        if _held:
            _outcome["error"] = True
            return f"supervise: held (render running: {_holder}) — later."
    except Exception:  # noqa: BLE001
        _outcome["error"] = True
        return "supervise: render lock unreadable."
    try:
        _recs = sorted(
            _gbS.glob(str(_park_dir() / "*.json")),
            key=lambda _p: os.path.getmtime(_p))
    except Exception:  # noqa: BLE001
        _outcome["error"] = True
        return "supervise: park unreadable."
    if only_run:
        _wantS = str(only_run).strip().lower()
        _recs = [_p for _p in _recs
                 if _wantS in os.path.basename(_p).lower()]
        if not _recs:
            _outcome["error"] = True
            return f"supervise: no park under {str(only_run)[:40]!r}."
    _plan, _done = [], []
    for _rp in _recs:
        if len(_plan) >= max(1, limit):
            break
        try:
            _r = _jsS.loads(open(_rp, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            _outcome["error"] = True
            continue
        _topic = str(_r.get("topic") or _r.get("title") or "").strip()
        if not _topic:
            _outcome["error"] = True
            continue
        _c = park_tries(_r)
        _left_now = strategies_left(_c)
        if not _left_now:
            # Out of strategies: say it on a list the owner reads, rather
            # than skipping it quietly every day for the rest of its life.
            if dry_run:
                _done.append(f"{_topic[:40]}: would retire (out of strategies)")
                continue
            _outcome["attempted"] += 1
            _dst = dead_letter(_rp, f"out of strategies at "
                               f"tries={_c}", by="supervise")
            _done.append(f"{_topic[:40]}: "
                         + (f"RETIRED ({_dst})" if _dst
                            else f"out of strategies (retire failed)"))
            continue
        _teeth, _det = _park_failure_words(_r)
        _plan.append((_rp, _r, _topic, _c, _left_now, _teeth, _det))
    if dry_run:
        if not _plan:
            return "supervise dry-run: " + (
                "; ".join(_done) if _done else "nothing retryable parked.")
        _bits = list(_done)
        for _, _rec, _t, _c, _l, _te, _d in _plan:
            _bits.append(f"{_t[:50]} (tries {_c}, next "
                         f"{supervise_move(_l, _te, bool(_rec.get('pre_render')))}"
                         + (f", teeth {','.join(_te[:3])}" if _te else "")
                         + ")")
        return "supervise dry-run: " + "; ".join(_bits)
    import asyncio as _aioS
    try:
        # Stamped here, not at the top of the function: a call that was held
        # off by the run lock, or a --dry-run that touched nothing, did not
        # heal anything -- and a heartbeat that lies is worse than none.
        from health import stamp as _hbHeal
        _hbHeal("heal", f"{len(_plan)} park(s) planned")
    except Exception:  # noqa: BLE001
        pass
    for _rp, _r, _topic, _c, _left_now, _teeth, _det in _plan:
        _outcome["attempted"] += 1
        if "render" not in _left_now:
            # Nothing this function can do. Either only the upload strategy
            # is left -- and an upload is retry_parked's move, never this
            # one's -- or the tries are spent and the retire branch above
            # already had its turn. Rendering here would spend a try the
            # record does not have, which is the whole bound falling over.
            _done.append(f"{_topic[:40]}: "
                         f"{supervise_move(_left_now, _teeth,
                                           _r.get('pre_render'))}"
                         f" — this call renders nothing")
            continue
        # 1. A script park first gets its OWN draft repaired (B49, law A8).
        #    Drawing four fresh drafts on a topic whose parked script was
        #    one tooth short is the lottery paying twice for the same ticket;
        #    the repair is the changed input, and when it clears the truth
        #    teeth the render below films the repaired draft.
        _seed = None
        _rep = {}
        if _r.get("pre_render") and (_r.get("script") or []):
            if not _r.get("repaired_script"):
                _done.append(park_repair(_rp))
                try:
                    _r = _jsS.loads(open(_rp, encoding="utf-8").read()) or {}
                except Exception:  # noqa: BLE001
                    _r = {}
            _rep = _r.get("repair") or {}
            _seed = heal_seed_for(_r, _left_now) or None
            if _seed:
                _done.append(f"{_topic[:40]}: seeded the REPAIRED draft "
                             f"({_rep.get('lines_changed', 0)} line(s) "
                             f"rewritten, teeth "
                             f"{_rep.get('teeth_after') or 'clean'})")
        # 2. Change one input before repeating the run. Only the first
        #    healing gets a lesson (rewrite is allowed once); after that a
        #    lesson for the same teeth would be the same sentence filed
        #    again, and the ledger is prompt real estate. A repaired seed
        #    already spent that rewrite, so the lesson is not double-charged.
        if not _seed and _teeth and "rewrite" in _left_now:
            _lsn = _teach_failure(_topic, _teeth, _det)
            if _lsn:
                bump_try(_r, "rewrite")
                _done.append(f"{_topic[:40]}: lesson filed "
                             f"({_lsn[:60]})")
        # 3. One render, and the try is spent whether it heals or not.
        bump_try(_r, "render")
        try:
            _r["tries"] = park_tries(_r)
            _r.pop("supervise_attempts", None)
            from safe_state import write_json
            _r["v"] = 1
            if not write_json(_rp, _r):
                raise OSError("recovery attempt not saved")
        except Exception as exc:  # noqa: BLE001
            _done.append(f"{_topic[:40]}: attempt not saved ({exc}); no render")
            continue
        try:
            _res = _aioS.run(batch_run(
                str(_r.get("niche", "") or "Finance"), [_topic],
                upload=False, visual=True, fast=False,
                seed_script=_seed))
        except Exception as _e:  # noqa: BLE001
            _done.append(f"{_topic[:40]}: render failed ({_e})")
            _retire_if_done(_rp, _r, _topic, _done,
                            f"render raised ({str(_e)[:90]})")
            continue
        try:
            _out = ((_res or [{}])[0] or {}).get("output", "")
            _gp = (os.path.splitext(str(_out or ""))[0] + ".gate.json"
                   if str(_out or "").endswith(".mp4") else "")
            _verdict, _failed = "", []
            if _gp:
                _gd = _jsS.loads(open(_gp, encoding="utf-8").read()) or {}
                _verdict, _failed = str(_gd.get("verdict", "")), \
                    list(_gd.get("failed", []) or [])
            if _verdict == "PASS" and _out:
                _row = enqueue_ship(str(_out), _topic, "", [], "22",
                                    None, None,
                                    niche=str(_r.get("niche", "") or
                                            "Finance"))
                _queued = _enqueue_is_durable(_row)
                _done.append(f"{_topic[:40]}: PASS render, "
                             f"{'queued' if _queued else 'queue-refused'}")
                if _queued:
                    _outcome["delivered"] += 1
                    # This park is answered: the healed file is on the
                    # queue. Retire the old record so the pile counts what
                    # is still unresolved, and keep the pointer to the file
                    # that replaced it (dead_letter re-reads from disk, so
                    # the pointer has to be on disk first).
                    _r["superseded_by"] = str(_out)
                    try:
                        if not write_json(_rp, _r):
                            raise OSError("replacement pointer not saved")
                    except Exception as exc:  # noqa: BLE001
                        _done.append(f"{_topic[:40]}: {exc}; old park retained")
                        continue
                    _dst = dead_letter(_rp, "superseded by a PASS "
                                       "re-render, queued for the owner",
                                       by="supervise")
                    if _dst:
                        _done.append(f"{_topic[:40]}: old park retired")
            else:
                _done.append(f"{_topic[:40]}: re-render "
                             f"{_verdict or 'no-gate'} "
                             f"({','.join(_failed)[:60]}) — stays parked")
                _retire_if_done(_rp, _r, _topic, _done,
                                 f"re-render still "
                                 f"{_verdict or 'no-gate'}")
        except Exception as _e:  # noqa: BLE001
            _done.append(f"{_topic[:40]}: post-check failed ({_e})")
    try:
        from failreceipt import emit_note as _emitS
        _emitS("supervise",
                 "; ".join(_done)[:200] or "nothing done",
               "bounded healing, queue only", -1.0, "")
    except Exception:  # noqa: BLE001
        pass
    return "supervise: " + ("; ".join(_done) if _done else "nothing done")


def _retire_if_done(park_path: str, record, topic: str, ledger,
                    why: str) -> bool:
    """Retire a park the moment no strategy is left, so 'we will keep
    trying' never means 'this sits here unread forever'. Appends what it
    did to `ledger` and returns whether it retired anything. Never raises."""
    try:
        if strategies_left(park_tries(record)):
            return False
        _dst = dead_letter(park_path, f"out of strategies: {why} at "
                                      f"tries={park_tries(record)}",
                           by="supervise")
        if not _dst:
            return False
        ledger.append(f"{str(topic)[:40]}: RETIRED to dead-letter")
        return True
    except Exception:  # noqa: BLE001
        return False


async def batch_file(path: str, defaults: dict) -> dict:
    """Task-file batch: JSON array or JSONL, per-task overrides, shared
    taken lists (twin protection across tasks), stop_event honored,
    per-task isolation (one failure never kills the rest), summary +
    receipt at the end. Upload defaults False per task. Never raises
    (returns summary dict)."""
    import json as _jsB
    import os as _osB
    _summary = {"tasks": 0, "done": [], "failed": [], "file": str(path),
                "valid": False}
    try:
        if not path or not _osB.path.exists(str(path)):
            print(f"   Batch file missing: {path}")
            return _summary
        if _osB.path.getsize(str(path)) > 1048576:
            print("   Batch file over 1 MiB — refused (split it).")
            return _summary
        with open(str(path), encoding="utf-8") as _bf:
            _raw = _bf.read()
        try:
            _data = _jsB.loads(_raw)
            _items = _data if isinstance(_data, list) else [_data]
        except Exception:  # noqa: BLE001
            _items = [_jsB.loads(_ln) for _ln in _raw.splitlines()
                      if _ln.strip()]
        if len(_items) > 100:
            print("   Batch file over 100 tasks — refused (split it).")
            return _summary
        _tasks = []
        for _i, _it in enumerate(_items):
            if not isinstance(_it, dict):
                print(f"   Task {_i}: not an object — whole file refused, "
                      f"fix it, nothing rendered.")
                return _summary
            _topic = str(_it.get("topic", "") or "").strip()
            if not _topic:
                print(f"   Task {_i}: missing topic — whole file refused, "
                      f"fix it, nothing rendered.")
                return _summary
            _unknown = [k for k in _it
                        if k not in ("topic", "niche", "upload", "voice",
                                     "clips", "fast", "reels")]
            if _unknown:
                print(f"   Task {_i}: unknown keys {_unknown} — whole file "
                      f"refused, fix it, nothing rendered.")
                return _summary
            _tasks.append(_it)
        _summary["tasks"] = len(_tasks)
        _summary["valid"] = True
        _taken, _taken_lines = [], []
        for _n, _it in enumerate(_tasks):
            try:
                if (defaults.get("stop_event") is not None and
                        defaults["stop_event"].is_set()):
                    print("Batch stopped by user — remaining skipped.")
                    break
                _set_ship(status="", park="", video_id="")
                _upload = bool(_it.get("upload", defaults.get("upload", False)))
                _out = await run_automation_pipeline(
                    str(_it.get("niche") or defaults.get("niche",
                                                         "Finance")),
                    str(_it.get("topic") or ""),
                    upload=_upload,
                    videos_per_line=int(_it.get("clips") or
                                        defaults.get("clips", 2) or 2),
                    voice=_it.get("voice") or defaults.get("voice"),
                    taken_titles=_taken, taken_lines=_taken_lines,
                    watermark=defaults.get("watermark"),
                    visual=defaults.get("visual", True),
                    stop_event=defaults.get("stop_event"),
                    fast=bool(_it.get("fast", defaults.get("fast",
                                                           False))))
                _row = {"topic": str(_it.get("topic") or "")[:60],
                        "output": str(_out or ""), "upload": _upload,
                        "status": str(LAST_SHIP.get("status") or "failed"),
                        "park": str(LAST_SHIP.get("park") or "")}
                _delivered = bool(_out) and _row["status"] in (
                    ("shipped",) if _upload else
                    ("shipped", "rendered_locally", "local"))
                if _delivered and bool(_it.get("reels",
                                               defaults.get("reels", False))):
                    _row["reels"] = _reel_leg(str(_out))
                if _delivered:
                    _summary["done"].append(_row)
                else:
                    _row["error"] = f"not delivered ({_row['status']})"
                    _summary["failed"].append(_row)
            except Exception as _e:  # noqa: BLE001
                _summary["failed"].append(
                    {"topic": str(_it.get("topic") or "")[:60],
                     "output": "", "status": "failed",
                     "park": str(LAST_SHIP.get("park") or ""),
                     "error": str(_e)[:120]})
            if _n != len(_tasks) - 1:
                try:
                    import asyncio as _aioB
                    await _aioB.sleep(10)
                except Exception:  # noqa: BLE001
                    pass
        if any(bool(_it.get("reels", defaults.get("reels", False)))
               for _it in _tasks):
            try:
                from reels_engine import drain_queue as _drainB
                print(f"   Reels queue: {_drainB()}")
            except Exception as _eD:  # noqa: BLE001
                print(f"   Reels drain failed honestly: {_eD}")
    except Exception as _e:  # noqa: BLE001
        print(f"   Batch file failed honestly: {_e}")
    try:
        print(f"   Batch file: {len(_summary['done'])} done, "
              f"{len(_summary['failed'])} failed of "
              f"{_summary['tasks']}.")
        for _f in _summary["failed"][:5]:
            print(f"     failed: {_f['topic'][:60]} ({_f['error'][:80]})")
    except Exception:  # noqa: BLE001
        pass
    return _summary


async def batch_run(niche: str, topics: list, upload: bool = False,
                    videos_per_line: int = 2, voice: str | None = None,
                    title: str | None = None, stagger: bool = False,
                    watermark: str | None = BRAND_HANDLE,
                    visual: bool = True, fast: bool = False,
                    stop_event=None, seed_script: list | None = None,
                    reels_upload: bool = False):
    """`seed_script` films one already-written draft instead of drawing a new
    one (B49, law A8 — a repaired park). It belongs to a single topic, so a
    batch longer than one topic ignores it rather than speaking another
    topic's words. `reels_upload` ships every finished file to Instagram too;
    a file that cannot post is queued with its reason, so the reel survives
    the connection instead of silently never existing."""
    if seed_script and len(topics or []) != 1:
        seed_script = None
    results = []
    taken: list = []
    taken_lines: list = []
    # Stagger is timezone-aware (G-4): multi-region batches drop across
    # IST/EST evenings, home batches keep local rhythm. Quota-frozen
    # skies schedule nothing (slots stay None = immediate-or-manual).
    _multi = False
    try:
        from scout_diet import travels_well as _twB

        def _go(_t):
            try:
                return bool(_twB(_t)[0])
            except Exception:  # noqa: BLE001
                return False

        _goes = sum(1 for _t in (topics or []) if _go(_t))
        _multi = _goes * 2 >= len(topics or [])
    except Exception:  # noqa: BLE001
        pass
    try:
        import json as _jsQF2
        import time as _tQF2
        _qp2 = OUTPUT_DIR / ".quota_freeze.json"
        if _qp2.exists():
            _qz2 = _jsQF2.loads(_qp2.read_text(encoding="utf-8")) or {}
            if _qz2.get("frozen") and float(
                    _qz2.get("until", 0)) > _tQF2.time():
                _multi = False
                print("   Stagger: quota-frozen sky, no evening slots.")
    except Exception:  # noqa: BLE001
        pass
    slots = next_slots_tz(len(topics), _multi,
                          buffer_min=45) if (stagger and upload) \
        else [None] * len(topics)
    if stagger and upload:
        print(f"Staggered release: {', '.join(slots)}")
    for topic, slot in zip(topics, slots):
        # STOP is live between videos (Ctrl-C arms it — see __main__).
        try:
            if stop_event is not None and stop_event.is_set():
                print("■ Batch stopped by user — remaining topics skipped.")
                break
        except Exception:  # noqa: BLE001
            pass
        # A typed title applies to single-video runs; batch uses auto titles.
        # Batches rotate voices (no cloned tones); explicit --voice wins solo.
        v = voice
        if len(topics) > 1 and not voice:
            try:
                from tts_engine import rotate_voice
                v = rotate_voice(niche, len(results), None)
            except Exception:  # noqa: BLE001
                pass
        _set_ship(status="", park="", video_id="")
        try:
            result = await run_automation_pipeline(
                niche, topic, upload, videos_per_line, v,
                title if len(topics) == 1 else None,
                taken, watermark, slot, taken_lines,
                None, visual, stop_event, fast, seed_script=seed_script)
            _reel = ""
            if reels_upload and result:
                # The Instagram half of the same order. It used to live only
                # in the app, so a headless batch left no IG trace at all: no
                # post and no queue entry saying why. One file that cannot
                # post is queued with its reason, never forgotten.
                _reel = _reel_leg(str(result))
            results.append({"topic": topic, "output": result,
                            "status": str(LAST_SHIP.get("status") or "failed"),
                            "park": str(LAST_SHIP.get("park") or ""),
                            "upload": upload,
                            **({"reels": _reel} if _reel else {})})
        except Exception as exc:  # noqa: BLE001
            results.append({"topic": topic, "output": None,
                            "status": "failed",
                            "park": str(LAST_SHIP.get("park") or ""),
                            "upload": upload, "error": str(exc)[:120]})
            print(f"Batch topic failed: {topic}: {exc}")
        if topic != topics[-1]:
            print("--- 10s break before next video ---")
            await asyncio.sleep(10)
    if reels_upload:
        # An unattended run closes by emptying what it could not ship while the
        # connection was down. Reconnect mid-batch and the queue drains itself.
        try:
            from reels_engine import drain_queue as _drainR
            print(f"   Reels queue: {_drainR()}")
        except Exception as _eD:  # noqa: BLE001
            print(f"   Reels drain failed honestly: {_eD}")
    return results

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Faceless YouTube Automation Pipeline")
    parser.add_argument("--niche", default="Finance", help="Content niche (Finance, Business, Tech)")
    parser.add_argument("--topic", default="AI Agency Blueprint", help="Video topic")
    parser.add_argument("--upload", action="store_true", help="Upload to YouTube after rendering")
    parser.add_argument("--batch", nargs="+", help="Run multiple topics in batch")
    parser.add_argument("--batch-file", default=None,
                        metavar="TASKS.JSON",
                        help="Batch task file: JSON array or JSONL, each "
                             "with topic required plus niche/upload/voice/"
                             "clips/fast/reels overrides. Missing keys fall "
                             "back to CLI flags (upload defaults False per "
                             "task never by omission). Max 100 tasks / 1 MiB. "
                             "All entries validated BEFORE the first render; "
                             "one bad task never kills the rest.")
    parser.add_argument("--voice", default=None, help="Voice id (default: Kokoro Heart)")
    parser.add_argument("--clips", type=int, default=2, help="B-roll clips per script line")
    parser.add_argument("--title", default=None, help="Custom YouTube title (default: auto)")
    parser.add_argument("--no-watermark", action="store_true", help="Disable @handle watermark")
    parser.add_argument("--stagger", action="store_true",
                        help="Batch uploads release staggered at 8:00/13:00/19:00")
    parser.add_argument("--reels", action="store_true",
                        help="Also ship each finished file to Instagram "
                             "Reels. A file that cannot post is queued with "
                             "the reason it waited, so reconnecting Instagram "
                             "releases it instead of losing it.")
    parser.add_argument("--fast", action="store_true",
                        help="Skip visual scene matching (faster, less precise)")
    parser.add_argument("--series", default=None,
                        help="Run a saved Series (scouts fresh topics, batch renders)")
    parser.add_argument("--retry-parked", action="store_true",
                        help="Re-attempt quarantined uploads (output/.parked/)")
    parser.add_argument("--repair-parked", nargs="?", const="", default=None,
                        metavar="RUN_ID",
                        help="Run the per-line repair on a parked SCRIPT "
                             "(output/.parked/*.json with pre_render) and "
                             "file the repaired draft in its record. With a "
                             "run id, that park; without, the oldest park "
                             "nobody has repaired yet. Renders nothing, "
                             "uploads nothing: the next heal films the "
                             "repaired draft. Costs critic calls.")
    parser.add_argument("--sweep-ships", action="store_true",
                        help="Fire due ships from the durable queue "
                             "(resurrection scan)")
    parser.add_argument("--audit", action="store_true",
                        help="Read the one scoreboard out loud: views on "
                             "YouTube and Instagram, then every bet the crew "
                             "filed against what actually happened. Review, "
                             "not approval: nothing here waits on a tap.")
    parser.add_argument("--drain-reels", action="store_true",
                        help="Ship the Reels queue: every video Instagram "
                             "could not take before, oldest first, through the "
                             "same owner a live run uses. One probe first, so a "
                             "dead link costs one line, not eight requests.")
    parser.add_argument("--gates", action="store_true",
                        help="Read the ship spine out loud: BUILD + TEST + "
                             "EVIDENCE and whose override stamp (if any) is "
                             "on file. Runs the ship-path test.")
    parser.add_argument("--override", nargs=3, default=None,
                        metavar=("GATE", "WHO", "PAIN"),
                        help="YOUR stamp, in your name: --override TEST "
                             '"Alan" "no ships for a week, rent" — lets one '
                             "ship past that gate for one run (72h window).")
    parser.add_argument("--shorts", default=None,
                        help="Cut native shorts from a finished video "
                             "(P-3: provenance manifest, manual upload)")
    parser.add_argument("--twin", default=None,
                        help="Twin-law namespace: --twin check <topic> | "
                             "--twin show (single law, no duplicates)")
    parser.add_argument("--approve-series", default=None,
                        help="Morning approval: release a series' held "
                             "ship rows for today")
    parser.add_argument("--claim", nargs=3, default=None,
                        metavar=("FILE", "NUMBER", "SOURCE"),
                        help="File a claim receipt: --claim final.mp4 "
                             '"$3k/mo" "my Stripe dashboard Jul 2026"')
    parser.add_argument("--mark-deleted", default=None,
                        metavar="VIDEO_ID",
                        help="Lawful erasure: flag a ledger row deleted "
                             "(gone from channel) — releases its title")
    parser.add_argument("--dry-run", action="store_true",
                        help="Plan only: directive + zoned slots + gate "
                             "status, no render, no upload, no side effects")
    parser.add_argument("--supervise", action="store_true",
                        help="Bounded self-healing: oldest retryable parked "
                             "topic gets one fresh render (no upload); "
                             "gate-PASS results enqueue for your ship click. "
                             "Max 1/call, tries counted per strategy "
                             "(ship 2 / render 2 / rewrite 1) and a park "
                             "with nothing left to try is retired to the "
                             "dead-letter list. Add --dry-run for the plan "
                             "without rendering.")
    parser.add_argument("--supervise-one", metavar="RUN_ID",
                        help="Heal ONE park by run id (the phone triage "
                             "page uses this). Same bounds as --supervise.")
    parser.add_argument("--triage", action="store_true",
                        help="Read the park pile the way the machine sees "
                             "it: file found or gone, gate verdict, failed "
                             "teeth, tries per strategy, and the retired "
                             "list. Reads only -- nothing rendered, shipped "
                             "or moved.")
    parser.add_argument("--wallet", action="store_true",
                        help="Read the run ledger: calls made, calls refused, "
                             "tokens charged and minutes waited, day by day, "
                             "and calls per shipped video. Reads only -- "
                             "nothing is asked of any brain.")
    parser.add_argument("--promises", action="store_true",
                        help="Read the promise ledger: every promise a "
                             "SHIPPED video made to its viewers (answer the "
                             "comments, send the file people commented for), "
                             "quoted, with its age. Reads only -- no comment "
                             "is answered, nothing is uploaded.")
    parser.add_argument("--promises-scan", action="store_true",
                        help="Bank the promises of videos that shipped "
                             "before the ledger existed, by reading their "
                             "sidecars. Records debts; replies to nothing.")
    parser.add_argument("--promise-done", metavar="PROMISE_ID",
                        help="Pay one promise off in your name: appends a "
                             "close event for that id, keeps its age on "
                             "paper. Sends nothing to anyone.")
    parser.add_argument("--guards", action="store_true",
                        help="Read the guard ledger: which checks ran, "
                             "which refused a ship, and -- the number this "
                             "machine has never been able to give before -- "
                             "how often a law could not run at all. Reads "
                             "only.")
    parser.add_argument("--outbox", action="store_true",
                        help="Read the publish outbox: every direct ship "
                             "this build attempted, and whether an id came "
                             "back. The reconciliation door for 'did last "
                             "night's video actually go out'. Reads only.")
    parser.add_argument("--voids", action="store_true",
                        help="Work and name the YouTube void pile: re-earn the "
                             "films the ship door voided whose bytes now pass, "
                             "abandon the ones that keep refusing, correct any "
                             "film record still saying 'queued' about a film "
                             "that is not. No upload, no render, no lock.")
    parser.add_argument("--faults", action="store_true",
                        help="Read the failure ledger the way a chart should: "
                             "what broke, grouped by shape, with the newest "
                             "row's own fix -- and the notes (caption writes, "
                             "quiet hours, table stamps) counted apart instead "
                             "of drowning the faults. Reads only.")
    parser.add_argument("--footage", action="store_true",
                        help="Read the footage match scores: how well each "
                             "clip answered the line spoken over it, the "
                             "weak share, and the five worst lines. The "
                             "number behind 'the pictures don't match'. "
                             "Reads only.")
    parser.add_argument("--brain", action="store_true",
                        help="Read the Autopilot heartbeats: when each "
                             "scheduled job last actually ran, and which "
                             "ones are past the 36-hour budget. Reads "
                             "only -- nothing scheduled, run or booked.")

    args = parser.parse_args()

    # Error budget teeth. The budget has been FREEZEN since 10-31 and every
    # bulk path ignored it, because reporting a freeze after a render
    # (below) is not enforcement. Now unattended mass paths -- batch, series,
    # supervise -- refuse while it is frozen. A single --topic run he typed is
    # NEVER blocked: he is the human in the loop, and a machine that refuses
    # its owner is worse than one that warns him.
    _bulk = bool(args.batch or args.batch_file or args.series
                 or args.supervise or args.supervise_one)
    if _bulk and not args.dry_run:
        try:
            from error_budget import budget_status as _ebS
            _ebf = _ebS()
            if _ebf["freeze"] and str(os.getenv(
                    "JOJO_EB_OVERRIDE", "")).strip().lower() not in (
                    "1", "true", "yes", "on"):
                print(f"\nERROR BUDGET FROZEN: {_ebf['freeze_reason']}\n"
                      f"  Failed renders logged: {_ebf['requests_failed']}"
                      f"/{_ebf['requests_total']}\n"
                      f"  Connection failures this period (not counted): "
                      f"{_ebf.get('requests_env', 0)}\n"
                      f"  Bulk runs (--batch/--batch-file/--series/"
                      f"--supervise/--supervise-one) refuse until the period "
                      f"ends ({_ebf['period_end']}) or "
                      f"error_budget.unfreeze().\n"
                      f"  One --topic run is always allowed. To run this "
                      f"batch anyway: set JOJO_EB_OVERRIDE=1.\n")
                raise SystemExit(3)
            elif _ebf["freeze"]:
                print(f"ERROR BUDGET FROZEN -- overriding for this run: "
                      f"{_ebf['freeze_reason']}")
        except SystemExit:
            raise
        except Exception:  # noqa: BLE001
            pass

    wm = None if args.no_watermark else BRAND_HANDLE
    import threading as _thB
    import signal as _sigB
    _stopB = _thB.Event()

    def _onint(_s, _f):
        try:
            _stopB.set()
            print("\n■ STOP armed — halting after this video "
                  "(Ctrl-C again forces quit).\n")
            _sigB.signal(_sigB.SIGINT, _sigB.default_int_handler)
        except Exception:  # noqa: BLE001
            pass

    try:
        _sigB.signal(_sigB.SIGINT, _onint)
    except Exception:  # noqa: BLE001
        pass
    if any((args.series, args.batch, args.batch_file, args.supervise,
            args.supervise_one, args.retry_parked, args.repair_parked)):
        # A night that loses the run to a sleeping box produces nothing: the
        # lock heals in the morning and the queue waits. The request dies with
        # this process, so no power plan and no owner setting is touched.
        try:
            from proc import hold_awake as _holdAwake
            print(f"Sleep hold: {_holdAwake()}")
        except Exception as _eA:  # noqa: BLE001
            print(f"Sleep hold unavailable honestly: {_eA}")
    if args.fast:
        args.clips = 1
        print("FAST MODE: <180s target, 1 clip/line, tight deadlines.")
    if args.brain:
        try:
            from health import print_brain as _pbB
            print(_pbB())
        except Exception as _eB:  # noqa: BLE001
            print(f"nightly brain unreadable: {_eB}")
    elif args.wallet:
        print(print_wallet())
    elif args.promises:
        print(print_promises())
    elif args.promises_scan:
        print(promises_scan())
    elif args.promise_done:
        print(close_promise(str(args.promise_done)))
    elif args.guards:
        print(print_guards())
    elif args.outbox:
        print(print_outbox_door())
    elif args.voids:
        print(work_void_pile())
    elif args.faults:
        print(fault_report())
    elif args.footage:
        from image_engine import print_clip_matches as _pcm
        print(_pcm())
    elif args.triage:
        print(print_triage())
    elif args.retry_parked:
        _outcome = {}
        print(retry_parked(outcome=_outcome))
        sys.exit(night_exit_code(label="retry-parked", **_outcome))
    elif args.repair_parked is not None:
        _outcome = {}
        print(repair_parked(only=str(args.repair_parked or ""), outcome=_outcome))
        sys.exit(night_exit_code(label="repair-parked", **_outcome))
    elif args.supervise_one:
        _outcome = {}
        print(supervise_to_queue(limit=1, dry_run=bool(args.dry_run),
                                 only_run=str(args.supervise_one), outcome=_outcome))
        sys.exit(int(_outcome["error"]) if args.dry_run else
                 night_exit_code(label="supervise-one", **_outcome))
    elif args.supervise:
        _outcome = {}
        print(supervise_to_queue(limit=1, dry_run=bool(args.dry_run),
                                 outcome=_outcome))
        sys.exit(int(_outcome["error"]) if args.dry_run else
                 night_exit_code(label="supervise", **_outcome))
    elif args.claim:
        _cf, _cn, _cs = args.claim
        _row = file_claim(_cf, _cn, _cs)
        print(f"claim {'filed' if _row else 'FAILED'}: {_row}")
    elif args.mark_deleted:
        import json as _jsD
        _n = 0
        try:
            _ups = load_uploads() or []
            for _e in _ups:
                if str(_e.get("id", "")) == str(args.mark_deleted):
                    _e["deleted"] = True
                    _n += 1
            if _n:
                from safe_state import write_json as _wjD
                _wjD(str(OUTPUT_DIR / ".uploads.json"), _ups)
        except Exception:  # noqa: BLE001
            pass
        print(f"erasure: {_n} row(s) flagged deleted (title released)")
    elif args.approve_series:
        import series as _szAp
        _ok = _szAp.approve_series(args.approve_series)
        print(f"series '{args.approve_series}': "
              f"{'APPROVED for today' if _ok else 'approval failed'}")
    elif args.dry_run:
        # Clock dry-run: show what WOULD ship — directive, zoned slots
        # with publishAt, burst/quota state — zero side effects.
        _topics = list(args.batch) if args.batch else [args.topic]
        try:
            from content_gen import topic_twins as _twD
            _shipped = load_youtube_titles()
        except Exception:  # noqa: BLE001
            _twD, _shipped = None, []
        try:
            # Same multi-region derivation as the real path (scout_diet per
            # topic): passing the niche string here once made every dry-run
            # show IST/Eastern slots — a lie about what would ship.
            from scout_diet import travels_well as _twD2

            def _goD(_t):
                try:
                    return bool(_twD2(_t)[0])
                except Exception:  # noqa: BLE001
                    return False

            _multiD = sum(1 for _t in _topics if _goD(_t)) * 2 >= len(_topics)
            _slots = next_slots_tz(len(_topics), _multiD)
        except Exception:  # noqa: BLE001
            _slots = ["TBD"] * len(_topics)
        try:
            import datetime as _dtD
            _today = str(_dtD.date.today())
            _n24 = 0
            for _e in load_uploads() or []:
                try:
                    if str(_e.get("time", ""))[:10] >= _today and \
                            _dtD.date.fromisoformat(
                                str(_e.get("time", ""))[:10]):
                        _n24 += 1
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            _n24 = -1
        print(f"dry-run: niche={args.niche} upload={args.upload} "
              f"stagger={args.stagger} ships-today={_n24} (cap 6/24h)")
        try:
            # The plan is where the budget belongs: unattended mass paths
            # refuse while it is frozen, so show him the ledger before he
            # queues one.
            from error_budget import sli_report as _sliR
            print(_sliR())
        except Exception:  # noqa: BLE001
            pass
        for _t, _s in zip(_topics, _slots):
            _hit = ""
            try:
                _hit = _twD(_t, _shipped) if _twD else ""
            except Exception:  # noqa: BLE001
                pass
            print(f"  [{_s}] {_t[:60]}"
                  f"{' -- TWIN of ' + repr(_hit[:40]) if _hit else ''}"
                  f"{' -- grandfather: needs rematch PASS' if _hit else ''}")
        print("dry-run complete: nothing rendered, nothing uploaded.")
    elif args.gates:
        from gates import all_gates, gate_summary
        _gr = all_gates()
        print(gate_summary(_gr["results"]))
        print(f"ship allowed: {'YES' if _gr['all_ok'] else 'NO'} | "
              f"core gates red: {','.join(_gr['red']) or 'none'} | "
              f"covered by: {_gr['covered_by'] or 'no usable override'}")
    elif args.override:
        _og, _ow, _op = [str(x or "").strip() for x in args.override]
        if not _ow or not _op:
            print("override refused: a stamp needs a WHO and the PAIN "
                  "behind it -- that is what makes it yours.")
        else:
            from gates import all_gates, demand_override, gate_summary
            demand_override(_og.upper(), _ow, _op)
            _gr = all_gates()
            print(f"stamped: {_ow} takes {_og.upper()} off the ship. "
                  f"{_op[:90]}")
            print(gate_summary(_gr["results"]))
            print(f"ship allowed: {'YES' if _gr['all_ok'] else 'NO'}")
    elif args.twin:
        from content_gen import topic_twins as _twT
        _arg = str(args.twin or "")
        if _arg.startswith("check "):
            _hit = _twT(_arg[6:], load_youtube_titles())
            print(f"twin: {repr(_hit) if _hit else 'CLEAN — no twin'}")
        else:
            _yt = load_youtube_titles()
            print(f"twin law: {len(_yt)} shipped titles guarded, "
                  f"one implementation (content_gen.topic_twins)")
    elif args.shorts:
        from video_engine import cut_shorts as _cutS
        _m = _cutS(args.shorts) or {}
        print(f"shorts: {_m.get('bar')} -- {len(_m.get('segments', []))} "
              f"segments. {_m.get('note', '')}")
    elif args.sweep_ships:
        _sw = sweep_ships() or {}
        print(f"sweep: {len(_sw.get('fired', []))} shipped, "
              f"{len(_sw.get('waiting', []))} waiting, "
              f"{len(_sw.get('failed', []))} failed")
        for _f in _sw.get("failed", [])[:5]:
            print(f"  failed: {_f[:120]}")
        # The Reels queue outlives the render that filled it: a sweep day with no
        # new video still ships the reels that were waiting for the link to heal.
        try:
            from reels_engine import drain_queue as _drainS
            print(f"   Reels queue: {_drainS()}")
        except Exception as _eS:  # noqa: BLE001
            print(f"   Reels drain failed honestly: {_eS}")
    elif args.audit:
        try:
            import objective as _objA
            print(_objA.report())
        except Exception as _eA:  # noqa: BLE001
            print(f"audit unreadable: {_eA}")
            sys.exit(1)
    elif args.drain_reels:
        try:
            from reels_engine import drain_queue as _drainQ
            _line = str(_drainQ())
            print(f"reels drain: {_line}")
            # A drain that shipped nothing while reels waited is not a success:
            # exit 1, so a scheduled door cannot report green on a stuck queue.
            # By contract the line leads with "<n> posted" only when it tried.
            import re as _reD
            _mD = _reD.match(r"^(\d+) posted", _line)
            _posted = int(_mD.group(1)) if _mD else 0
            sys.exit(0 if _line.startswith("reels queue empty") or _posted else 1)
        except Exception as _eD:  # noqa: BLE001
            print(f"reels drain failed: {_eD}")
            sys.exit(1)
    elif args.series:
        import series as _sz
        all_s = _sz.load_all()
        if args.series not in all_s:
            print(f"Unknown series '{args.series}'. Saved: "
                  f"{sorted(all_s) or 'none'}")
            sys.exit(1)
        else:
            cfg = _sz.leash(all_s[args.series])
            topics = _sz.resolve_topics(cfg)
            print(f"Series '{args.series}': {len(topics)} topic(s).")
            # Leash on record: private-default kills stagger (no
            # scheduled public), morning-approve holds rows, no-expansion
            # keeps lanes + volume untouched.
            _hold = bool(cfg.get("morning_approve",
                                 _sz.MORNING_APPROVE_DEFAULT) and
                         not _sz.morning_approved(args.series))
            _stag = bool(cfg.get("stagger", False) and
                         not cfg.get("private_default", True))
            print(f"Series leash: private_default="
                  f"{cfg.get('private_default', True)} "
                  f"morning_approve={cfg.get('morning_approve', _sz.MORNING_APPROVE_DEFAULT)} "
                  f"no_expansion={cfg.get('no_expansion', True)} "
                  f"hold={_hold} stagger={_stag} "
                  f"reels={bool(cfg.get('reels_upload', False))}")
            globals()["SERIES_CTX"] = {"name": args.series, "hold": _hold}
            _sz.mark_run(args.series)
            _bres = asyncio.run(batch_run(
                cfg.get("niche", "Finance"), topics, cfg.get("upload", False),
                cfg.get("clips", args.clips), cfg.get("voice", args.voice),
                None, _stag,
                cfg.get("watermark", wm), not args.fast, args.fast, _stopB,
                reels_upload=bool(cfg.get("reels_upload", False))))
            globals()["SERIES_CTX"] = {}
            sys.exit(batch_exit_code(_bres, bool(cfg.get("upload", False)),
                                     "series", expected=len(topics)))
    elif args.batch_file:
        _bres = asyncio.run(batch_file(
            args.batch_file,
            {"niche": args.niche, "upload": args.upload,
             "clips": args.clips, "voice": args.voice,
             "watermark": wm, "visual": not args.fast,
             "fast": args.fast, "stop_event": _stopB, "reels": args.reels}))
        print(f"batch-file: {len(_bres.get('done', []))} done, "
              f"{len(_bres.get('failed', []))} failed")
        sys.exit(batch_exit_code(
            _bres["done"] + _bres["failed"], args.upload, "batch-file",
            expected=_bres["tasks"]) if _bres["valid"] else 1)
    elif args.batch:
        _bres = asyncio.run(batch_run(
            args.niche, args.batch, args.upload, args.clips,
            args.voice, None, args.stagger, wm,
            not args.fast, args.fast, _stopB, reels_upload=args.reels))
        sys.exit(batch_exit_code(_bres, args.upload, "batch",
                                 expected=len(args.batch)))
    else:
        _sres = asyncio.run(run_automation_pipeline(
            args.niche, args.topic, args.upload,
            args.clips, args.voice, args.title,
            None, wm, None, None, None,
            not args.fast, None, args.fast))
        # Measured 2026-11-04: an Arabic run printed "PIPELINE FAILED" plus a
        # traceback and still exited 0; attempt #5 rendered the first complete
        # Arabic edition, parked it, and still exited 0. Both lies died here.
        if ship_exit_code(_sres, str(LAST_SHIP.get("status") or ""),
                          bool(args.upload)) != 0:
            if _sres is not None and args.upload:
                print("EXIT 1: the video exists and was NOT uploaded "
                      f"(ship status {LAST_SHIP.get('status')!r}, "
                      f"park {LAST_SHIP.get('park') or 'none'}). "
                      "Fix the reason, then python main.py --retry-parked.")
            sys.exit(1)