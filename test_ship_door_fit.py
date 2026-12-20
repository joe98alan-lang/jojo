"""A queued order is a note written on an older day; it must be re-read.

At 05:06 on 2026-12-17 a ship-queue drain fired SIX rows that had been sitting
queued since October, November and December 15. Four went out PUBLIC:

    NGQyx3FZbkg  "Why are discarded plastic bags turning into sneakers?"
    GMxJjkwWiPQ  "Jbl startup sound: the $0 start I would use, step by step."
    abOYxj_Q0Q0  "Paper plate making business: the $0 start I would use..."
    vmBlobVFuJ0  "This AI tool will assist you during live interviews!"

None of them were re-checked on the way out. Three carried `tags: []`, so the
upload had no search vocabulary at all; the files predate every law written
since -- the vendor-copy door, the title-to-script bond, the subject-gap veto,
the crawl floor -- and the owner, who asked on 2026-12-16 "are we uploading all
vids with the correct and viral tags for them?", got six more videos he never
approved on a channel that feeds his family. The cap meant to pace the channel
also failed at the same moment: it was checked ONCE before the loop (5 of 6
shipped, so the sweep passed) and then spent six slots in the same sweep, which
is how the ledger reached 12 ships in 24 hours against a limit of 6.

Three doors, all owned here:

  * `main._ship_tags` -- an order never leaves the shop without search words.
  * `main._row_fit_now` -- every row is re-read against today's bytes at fire
    time: age, the file, its gate receipt, its tags, and whether its footage can
    play at a watchable rate instead of crawling.
  * `main.fire_ship_queue` -- spends the burst cap PER ROW, not per sweep.

Run: python -X utf8 test_ship_door_fit.py
"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

# The state sandbox is set BEFORE main is imported: enqueue_ship resolves
# OUTPUT_DIR at import time, and a suite that writes a live ship order is the
# exact accident this file exists to stop.
_TMP = tempfile.mkdtemp(prefix="jojo_doorfit_")
os.environ["JOJO_TEST"] = "1"
os.environ["JOJO_STATE_DIR"] = _TMP
os.environ.pop("JOJO_BURST_CAP", None)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import main as M  # noqa: E402

NOW = dt.datetime.now()
_TMP_P = Path(_TMP)


def _iso(hours_ago):
    return (NOW - dt.timedelta(hours=hours_ago)).isoformat(timespec="seconds")


# ---------------------------------------------------------------- the tags
print("\n--- an order never carries zero search words ---")
_FILLED = M._ship_tags([], "How to start Water Bottle Business Like Bisleri",
                       "Costs, machinery and margins for a bottling plant.",
                       "Business")
check("the fallback names searchable phrases for a business title",
      len(_FILLED) >= 3, _FILLED[:6])
check("lane tags are passed through untouched, in order and capped",
      M._ship_tags(["one", "two"], "T", "D", "Auto") == ["one", "two"],
      M._ship_tags(["one", "two"], "T", "D", "Auto"))
check("blank entries do not count as vocabulary",
      M._ship_tags(["", "  ", None], "How to start Water Bottle Business",
                   "about water bottles", "Business")
      == M._ship_tags([], "How to start Water Bottle Business",
                      "about water bottles", "Business"),
      "whitespace and None fall through to the same fallback")
check("a title nobody can search returns a list, never a crash",
      isinstance(M._ship_tags([], "!!! ??? 1234", "", "NoSuchNiche"), list),
      M._ship_tags([], "!!! ??? 1234", "", "NoSuchNiche"))

# enqueue_ship must be the one owner of the rule, not the call sites.
_QSRC = Path("main.py").read_text(encoding="utf-8")
check("the order door routes tags through the law",
      '"tags": _ship_tags(list(tags or [])[:15]' not in _QSRC
      and '"tags": _ship_tags(list(tags or []), str(title or ""),\n'
      "                               str(description or \"\"), niche)," in _QSRC,
      "enqueue_ship builds tags through _ship_tags")

# -------------------------------------------------------------------- the fit
print("\n--- every row is re-read before it fires ---")
_VID = Path(_TMP) / "Good_final.mp4"
_VID.write_bytes(b"x" * 2048)
_VID_STEM = _VID.parent / "Good_final"
(_VID.parent / "Good_final.gate.json").write_text(json.dumps(
    {"verdict": "PASS", "fatal": [], "failed": []}), encoding="utf-8")
(_VID.parent / "Good_cuts.json").write_text(json.dumps(
    {"cuts": [{"line": 0, "source_start": 1.0, "source_end": 6.0, "dur": 5.0},
              {"line": 1, "source_start": 2.0, "source_end": 7.0, "dur": 4.0}]}),
    encoding="utf-8")
_BASE = {"file": str(_VID), "title": "Good", "tags": ["water bottle business"],
         "ordered_at": _iso(1), "publish_at": None, "durable": True}


def _row(**kw):
    r = dict(_BASE)
    r.update(kw)
    return r


_ok, _why = _row_fit = M._row_fit_now(_row())
check("a fresh, gated, tagged, watchable order passes", _ok, _why)

_ok, _why = M._row_fit_now(_row(ordered_at=_iso(400)))
check("an order queued since October is refused, not shipped", not _ok, _why)
check("the refusal says nobody re-issued it",
      "re-issued" in _why or "400h" in _why, _why)

_ok, _why = M._row_fit_now(_row(tags=[]))
check("an order with no tags cannot reach the upload", not _ok, _why)

_ok, _why = M._row_fit_now(_row(file=str(_VID.parent / "Gone_final.mp4")))
check("an order whose file vanished is refused", not _ok, _why)

_ok, _why = M._row_fit_now(_row(ordered_at=""))
check("an order with no timestamp is refused rather than trusted", not _ok, _why)

# A gate receipt that says anything other than PASS is not a reason to ship.
(_VID.parent / "Bad_final.mp4").write_bytes(b"x" * 2048)
(_VID.parent / "Bad_final.gate.json").write_text(json.dumps(
    {"verdict": "FAIL", "fatal": ["evidence"], "failed": ["evidence"]}),
    encoding="utf-8")
_ok, _why = M._row_fit_now(_row(file=str(_VID.parent / "Bad_final.mp4")))
check("a FAIL receipt stops the row at the door", not _ok, _why)

# The crawl law, read off the bytes that aired on 2026-12-17: line 3 of the
# water-bottle final bound 0.55s of footage to a 6.41s sentence (0.09x playback).
_CRAWL = Path(_TMP) / "Crawl_final.mp4"
_CRAWL.write_bytes(b"x" * 2048)
(_TMP_P / "Crawl_final.gate.json").write_text(json.dumps(
    {"verdict": "PASS", "fatal": []}), encoding="utf-8")
(_TMP_P / "Crawl_cuts.json").write_text(json.dumps({"cuts": [
    {"line": 0, "source_start": 0.0, "source_end": 4.0, "dur": 4.0},
    {"line": 3, "source_start": 4.95, "source_end": 5.5, "dur": 6.41}]}),
    encoding="utf-8")
_ok, _why = M._row_fit_now(_row(file=str(_CRAWL)))
check("footage that would crawl below 0.5x is refused", not _ok, _why)
check("the refusal names the line and the seconds",
      "line 3" in _why and "0.55" in _why, _why)

# A scheduled release is an instruction with a date on it, so the age clock
# starts when the viewer is meant to see it, not when the file was rendered.
(_TMP_P / "Sched_final.mp4").write_bytes(b"x" * 2048)
(_TMP_P / "Sched_final.gate.json").write_text(json.dumps(
    {"verdict": "PASS", "fatal": []}), encoding="utf-8")
(_TMP_P / "Sched_cuts.json").write_text(json.dumps({"cuts": [
    {"line": 0, "source_start": 0.0, "source_end": 5.0, "dur": 5.0}]}),
    encoding="utf-8")
_ok, _why = M._row_fit_now(_row(
    file=str(_TMP_P / "Sched_final.mp4"), ordered_at=_iso(96),
    publish_at=(NOW + dt.timedelta(hours=20)).isoformat(timespec="seconds")))
check("a future-dated release is not stale because it waits", _ok, _why)

# ------------------------------------------------------------- the cap in the loop
print("\n--- the cap is spent per ship, not per sweep ---")
_fire = _QSRC[_QSRC.index("def fire_ship_queue"):]
check("the loop re-reads fit before any upload",
      "_row_fit_now(_r)" in _fire and 'voided-unfit' in _fire, "")
check("the refusal is written onto the row for the morning to read",
      '_void_ship_row(_r, "voided-unfit"' in _fire
      and 'row["hold_reason"] = str(why or "")'
      in _QSRC[_QSRC.index("def _void_ship_row"):],
      "the door must void through the three-trace writer, and that writer "
      "must write the reason on the row")
check("the window is counted as ships leave, not once at the door",
      "_live24 + _n >= burst_cap()" in _fire, "")
check("an over-cap row waits for a slot instead of joining them",
      "waits for a window instead of joining them" in _fire, "")
check("the cap has ONE number and the owner sets it",
      len(re.findall(r">= burst_cap\(\)", _QSRC)) == 3,
      "door + per-row + direct ship path")
check("the age law is a number in one place",
      "SHIP_ROW_MAX_AGE_H = 12" in _QSRC, "")
check("the void pile is worked by the sweep that can ship, not by a reader",
      "_re_earn_voids(_rows)" in _fire and "_reconcile_void_sidecars(_rows)"
      in _fire, "")
check("a re-earned order is re-issued, never just relabelled",
      '_r["ordered_at"] = _now.isoformat(' in _QSRC, "")
check("an owner void is outside the machine's reach",
      '_void_kind(_r) == "owner"' in _QSRC, "")

# ------------------------------------------------------- the bytes that prove it
print("\n--- live bytes: what the ledger actually holds ---")
_led = json.loads(Path("output/.uploads.json").read_text(encoding="utf-8"))
_cut = [u for u in _led if str(u.get("time", "")) >= "2026-12-17T05:00"
        and str(u.get("time", "")) <= "2026-12-17T05:15"]
check("the 05:06 drain is on record as six ships in nine minutes",
      len(_cut) >= 6, f"{len(_cut)} rows")
_pub = [u for u in _cut if u.get("privacy") == "public"]
check("four of them went public without a re-check",
      len(_pub) == 4, [u.get("id") for u in _pub])
# Measured 2026-12-18 14:2x: this window was measured from the wall clock, so
# the same six ships that passed at 05:15 read "0 rows in window" 33 hours later.
# A claim about one finished sweep must age at the speed of the sweep, not the
# speed of whoever runs the suite -- otherwise the suite is red on a machine that
# did nothing wrong, which is the exact failure this file exists to catch.
_ok_ts = lambda u: re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", str(u.get("time", "")))
_when = max((dt.datetime.fromisoformat(str(u["time"])) for u in _cut if _ok_ts(u)),
            default=None)
_win = [u for u in _led if _ok_ts(u) and _when is not None
        and 0 <= (_when - dt.datetime.fromisoformat(
            str(u["time"]))).total_seconds() < 86400]
check("the 24h window was past the cap the moment the sweep finished",
      len(_win) > 6, f"{len(_win)} rows in window at "
      f"{_when.isoformat(timespec='minutes') if _when else 'no sweep'}")
_q = [json.loads(l) for l in
      Path("output/.ship_queue.jsonl").read_text(
          encoding="utf-8").splitlines() if l.strip()]
_live_rows = [r for r in _q if r.get("status") == "queued"]
check("no row on disk today is both queued and unfit",
      all(M._row_fit_now(r)[0] for r in _live_rows),
      [f"{str(r.get('title'))[:28]}: {M._row_fit_now(r)[1]}"
       for r in _live_rows if not M._row_fit_now(r)[0]][:3])
check("the water-bottle order was voided by this door, not by a hand",
      any(r.get("status") in ("voided-unfit", "abandoned")
          and "search vocabulary" in str(r.get("hold_reason", ""))
          for r in _q),
      [str(r.get("status")) for r in _q])

print()
if fails:
    print(f"SHIP DOOR RED -- {len(fails)} check(s): {fails}")
    sys.exit(1)
print("SHIP DOOR GREEN")
