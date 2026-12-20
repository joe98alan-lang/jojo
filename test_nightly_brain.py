"""P5: the nightly brain has a pulse, and the machine says what it is.

Offline and sandboxed: JOJO_STATE_DIR points at a temp folder, so no stamp
touches the crew's real heartbeats.json and no read reaches the real ledgers.
Nothing is scheduled, nothing renders, nothing ships, nothing uploads.
Run: python test_nightly_brain.py
"""
import ast
import contextlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

TMP = Path(tempfile.mkdtemp(prefix="brain_"))
FORGE = TMP / ".forge"
FORGE.mkdir()
_old_env = os.environ.get("JOJO_STATE_DIR")
os.environ["JOJO_STATE_DIR"] = str(TMP)

import health
import safe_state
_real_base = health.BASE_DIR
health.BASE_DIR = TMP  # status() must not inspect the install's real SLO file

HB = FORGE / "heartbeats.json"
# run_all() includes vendor checks and folder/subprocess probes. The instrument
# under test is the brain check, so every unrelated probe is explicitly stubbed
# offline; no saved credentials or live services are touched.
_real_checks = {name: getattr(health, name) for name in (
    "check_pexels", "check_youtube_auth", "check_instagram", "check_folders",
    "check_ffmpeg", "check_python_pkgs", "check_edge_tts", "check_ai_writer")}


def _write_hb(entries):
    """Plant stamps the way the jobs leave them, at N hours ago."""
    data = {}
    for _job, _hours_ago in entries.items():
        data[_job] = {"time": (datetime.now() - timedelta(
            hours=_hours_ago)).isoformat(timespec="seconds"),
            "note": f"planted {_job}", "attempts": 1}
    json.dump(data, open(HB, "w", encoding="utf-8"), indent=1)


try:
    for name in _real_checks:
        setattr(health, name, lambda name=name: (name.replace("check_", ""), True,
                                                 "stubbed offline"))
    # ================= 1. a job that runs says that it ran ==============
    check("a stamp writes the heartbeat file",
          health.stamp("outcomes", "outcome rows: 42") is True
          and HB.is_file(), str(HB))
    _hb = json.loads(HB.read_text(encoding="utf-8"))
    check("it carries the time, the note and the try count",
          _hb["outcomes"]["note"] == "outcome rows: 42"
          and _hb["outcomes"]["attempts"] == 1
          and datetime.fromisoformat(_hb["outcomes"]["time"]), _hb)
    health.stamp("outcomes")
    _hb2 = json.loads(HB.read_text(encoding="utf-8"))
    check("the same job keeps ONE card, not one line per run",
          list(_hb2.keys()) == ["outcomes"]
          and _hb2["outcomes"]["attempts"] == 2, _hb2)

    # ================= 2. the age maths, in hours he can picture ========
    _rows = {r["job"]: r for r in health.brain_report()}
    check("a job that just stamped is inside the budget",
          _rows["outcomes"]["ok"] is True
          and _rows["outcomes"]["hours"] < 1, _rows["outcomes"])
    check("every Autopilot job has a row, even one that never ran",
          set(_rows) == set(health.BRAIN_JOBS), sorted(_rows))
    check("a job with no proof at all reads as never, not as zero",
          _rows["heal"]["hours"] is None
          and _rows["heal"]["why"] == "never ran", _rows["heal"])
    check("and a job that never ran sits above one that ran late",
          health.brain_report()[0]["hours"] is None,
          [(r["job"], r["hours"]) for r in health.brain_report()])

    _write_hb({"ship": 2.0, "daily": 40.0, "heal": 100.0,
               "outcomes": 1.0, "pulse": 3.0})
    _rows = {r["job"]: r for r in health.brain_report()}
    check("40 hours is past a 36-hour budget",
          _rows["daily"]["ok"] is False and _rows["daily"]["hours"] > 36,
          _rows["daily"])
    check("3 hours is inside it", _rows["pulse"]["ok"] is True,
          _rows["pulse"])
    check("the worst thing is the first thing",
          health.brain_report()[0]["job"] == "heal",
          [r["job"] for r in health.brain_report()])

    # ================= 3. the check the preflight actually runs =========
    _chk = health.check_nightly_brain()
    check("the check is named and red while jobs are stale",
          _chk[0] == "nightly brain" and _chk[1] is False, _chk)
    check("its detail names the worst job",
          "heal" in _chk[2] and "100 h" in _chk[2], _chk[2])
    check("and hands the owner the one command that fixes it",
          "--install-autopilot" in _chk[2], _chk[2])
    _write_hb({j: 1.0 for j in health.BRAIN_JOBS})
    _chk2 = health.check_nightly_brain()
    check("all five fresh turns the same check green",
          _chk2[1] is True and "all 5" in _chk2[2], _chk2[2])

    # ================= 4. DEGRADED without a false brake ================
    # main.sweep_ships freezes ships on a DEGRADED box, but only for reasons
    # naming disk/auth/login/token. A stale brain must inform him, not cage
    # the crew -- that is the brake-pointed-at-its-own-pedal bug all over.
    _write_hb({j: 200.0 for j in health.BRAIN_JOBS})
    _st = health.status()
    check("a stale brain is a fault the portal can see",
          _st.get("state") == "DEGRADED"
          and any("nightly brain" in str(r) for r in _st.get("reasons", [])),
          _st)
    _chk = health.check_nightly_brain()
    _msrc = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    _brake = re.search(r'\("disk",\s*"auth",\s*"login",\s*"token"\)', _msrc)
    check("the ship brake is still the same four words", _brake is not None,
          "main.py freezes ships only on disk/auth/login/token")
    check("and a stale brain does not read as one of them",
          _brake is not None
          and not any(_k in f"{_chk[0]} {_chk[2]}".lower()
                      for _k in ("disk", "auth", "login", "token")),
          f"{_chk[0]} | {_chk[2]}"[:120])
    _all = health.run_all()
    check("the new check is part of the preflight run_all",
          any(c[0] == "nightly brain" for c in _all), [c[0] for c in _all])

    # ================= 5. no heartbeat yet is not no history ============
    HB.unlink()
    (TMP / ".views_pulse.json").write_text("{}", encoding="utf-8")
    os.utime(TMP / ".views_pulse.json",
             (time.time() - 50 * 3600, time.time() - 50 * 3600))
    _rows = {r["job"]: r for r in health.brain_report()}
    check("with no stamp the pulse job is still measured by its own file",
          _rows["pulse"]["hours"] is not None
          and 49 < _rows["pulse"]["hours"] < 51
          and ".views_pulse.json" in _rows["pulse"]["source"],
          _rows["pulse"])
    check("and the table admits where the number came from",
          "no heartbeat yet" in _rows["pulse"]["source"],
          _rows["pulse"]["source"])
    check("a job with no product file and no stamp still says never",
          _rows["heal"]["hours"] is None, _rows["heal"])
    _p = health.print_brain()
    check("the owner table counts the stale jobs and shows the budget",
          _p.startswith("NIGHTLY BRAIN — 5 jobs,") and "36 h)" in _p,
          _p.splitlines()[0])

    # ================= 6. the instrument cannot break the work ==========
    # A heartbeat that can stop a render is worse than no heartbeat.
    os.environ["JOJO_STATE_DIR"] = str(TMP / "not-a-folder-here")
    (TMP / "not-a-folder-here").write_text("blocked", encoding="utf-8")
    check("a stamp against an unwriteable path returns False, quietly",
          health.stamp("ship") is False)
    check("and reading a heartbeat that is not there returns nothing",
          health.heartbeats() == {}, health.heartbeats())
    # WHY this line exists: the ledger writer hands back `default` when the
    # write fails, and the mutators that failed wrote INTO that same object.
    # A failed stamp therefore reported itself as saved -- the instrument
    # lying, which is the one thing a heartbeat must never do.
    _card = {}
    _failed = safe_state.modify_json(
        str(Path(os.environ["JOJO_STATE_DIR"]) / ".forge"
            / "heartbeats.json"), _card,
        lambda d: (d.update({"ship": {"time": "lied"}}), d)[1])
    check("a write that failed does not hand back a mutated 'default'",
          _failed == {} and _card == {}, (_failed, _card))
    os.environ["JOJO_STATE_DIR"] = str(TMP)
    with contextlib.suppress(Exception):
        HB.unlink()
    check("a missing heartbeat file reads as an empty ledger, not a crash",
          health.heartbeats() == {})
    check("and the table prints even with nothing stamped",
          "NIGHTLY BRAIN" in health.print_brain(), health.print_brain()[:70])

    # ================= 7. every booked job actually stamps ==============
    # The drift that made the healer unreachable: two lists, two schedulers.
    # Here it is the other direction -- a job the schedule books that never
    # marks its own card would sit "never ran" forever and train him to
    # ignore the instrument.
    _lsrc = open(os.path.join(BASE, "launcher.py"), encoding="utf-8").read()
    _m = re.search(r"_AUTOPILOT_JOBS = (\(.*?\n\))", _lsrc, re.S)
    _jobs = ast.literal_eval(_m.group(1)) if _m else ()
    _labels = sorted(j[0] for j in _jobs)
    check("the health list and the scheduler table name the SAME jobs",
          _labels == sorted(health.BRAIN_JOBS), (_labels,
                                                 sorted(health.BRAIN_JOBS)))
    _stamped = {}
    for _f, _key in (("launcher.py", "ship"), ("company.py", "daily"),
                     ("main.py", "heal"),
                     ("analytics_engine.py", "outcomes"),
                     ("analytics_engine.py", "pulse")):
        _src = open(os.path.join(BASE, _f), encoding="utf-8").read()
        # Each call site imports the stamp under a local name and calls it
        # with its job: find that pair rather than a literal line.
        _alias = re.findall(r"from health import stamp as (\w+)", _src)
        _stamped[_key] = bool(_alias) and any(
            re.search(r'\b%s\(\s*["\']%s["\']' % (_a, _key), _src)
            for _a in _alias)
    check("each job stamps its own card where it actually runs",
          all(_stamped.values()), _stamped)
    # A heartbeat that lies is worse than none: a call held off by the run
    # lock, or a --dry-run that touched nothing, healed nothing and must not
    # claim it did.
    _hsrc = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    _stamp_at = _hsrc.index('_hbHeal("heal"')
    check("the healer stamps only after the lock has been honored",
          _hsrc.index("held (render running") < _stamp_at,
          "stamp sits below the lock return")
    check("and only after the dry run has already left",
          _hsrc.index('return "supervise dry-run: "') < _stamp_at,
          "stamp sits below the dry-run return")

    # ================= 8. the surfaces that show it =====================
    _msrc = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("the PC can ask, read-only",
          '"--brain"' in _msrc and "args.brain" in _msrc
          and re.search(r'from health import print_brain as \w+', _msrc)
          is not None, "flag + dispatch + the table printer")
    check("the phone rail carries the stale-brain alert",
          "brain_report" in _lsrc and "--install-autopilot" in _lsrc)
    check("and the doctor page gets it free, through run_all",
          "from health import run_all as _ra" in _lsrc)
except Exception as _e:
    import traceback
    traceback.print_exc()
    fails.append(f"crash: {_e}")
finally:
    health.BASE_DIR = _real_base
    for name, fn in _real_checks.items():
        setattr(health, name, fn)
    if _old_env is None:
        os.environ.pop("JOJO_STATE_DIR", None)
    else:
        os.environ["JOJO_STATE_DIR"] = _old_env
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print("=" * 62)
    print("FAILURES:", ", ".join(fails) if fails else
          "none — the crew stamps its own cards and says when it did not")
    sys.exit(1 if fails else 0)
