"""P4: the recovery spine, exposed rather than rebuilt.

Offline and sandboxed: a temp output/, a temp archive, a temp state dir.
No render runs (batch_run is stubbed), no vendor call, no quota spent, no
write to the crew's real lesson ledger, and nothing uploaded anywhere.
Run: python test_recovery_spine.py
"""
import ast
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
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

import failreceipt
import main
import proc
import script_ai as _sai
import safe_state
import script_ai
import studio_agents
import upload_engine

TMP = Path(tempfile.mkdtemp(prefix="recovery_"))
ARCH = TMP / "archive"
ARCH.mkdir()
OUT = TMP / "output"
OUT.mkdir()
# PARKED and DEAD are bound after JOJO_STATE_DIR is set below, from main's own
# helpers: the retry pile and its graveyard follow the sandbox pointer now, and
# a fixture that hardcodes OUT/.parked goes blind to whatever the code reads.
STATE = TMP / "state"
STATE.mkdir()
_back = {}

_OLD = time.time() - 6 * 86400


def _mk(name, parent=None, text="x"):
    p = (parent or OUT) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _park(run_id, **kw):
    """Write one park record the way park_upload would."""
    rec = {"run_id": run_id, "topic": kw.get("topic", run_id),
           "title": kw.get("title", run_id), "file": kw.get("file", ""),
           "description": "", "tags": [], "categoryId": "22",
           "thumbnail": None, "publish_at": None,
           "error": kw.get("error", "quality-gate FAIL: ['hook_30s']"),
           "time": "2026-10-01T00:00"}
    if kw.get("pre_render"):
        rec["pre_render"] = True
        rec["failed"] = kw.get("failed", ["hook_30s"])
    if kw.get("tries"):
        rec["tries"] = kw["tries"]
    p = PARKED / f"{run_id}.json"
    json.dump(rec, open(p, "w", encoding="utf-8"), indent=1)
    os.utime(p, (_OLD, _OLD))
    return p


def _receipt(video_path, verdict, checks=None):
    """Gate receipt beside a final, in the shape quality_gate writes."""
    gp = Path(str(video_path)[:-4] + ".gate.json")
    json.dump({"verdict": verdict,
               "failed": [k for k, v in (checks or {}).items()
                          if not v.get("ok")],
               "checks": checks or {}},
              open(gp, "w", encoding="utf-8"), indent=1)
    return gp


def _clear_park(run_id):
    with contextlib.suppress(Exception):
        (PARKED / f"{run_id}.json").unlink()
    with contextlib.suppress(Exception):
        (DEAD / f"{run_id}.json").unlink()


try:
    # ---- sandbox the whole module surface, once, up front ----
    _back["main_out"] = main.OUTPUT_DIR
    main.OUTPUT_DIR = OUT
    _back["arch"] = safe_state.archive_dir
    safe_state.archive_dir = lambda *a, **k: ARCH
    _back["emit"] = failreceipt.emit
    failreceipt.emit = lambda *a, **k: None
    _back["locked"] = proc.locked
    proc.locked = lambda *a, **k: (False, "")
    _back["setship"] = main._set_ship
    main._set_ship = lambda *a, **k: True
    _back["grand"] = main.grandfather_ok
    main.grandfather_ok = lambda *a, **k: (True, "")
    _back["recup"] = main._record_upload
    main._record_upload = lambda *a, **k: None
    _back["teach"] = studio_agents.teach
    _lessons_filed = []
    studio_agents.teach = lambda agent, lesson, **k: (
        _lessons_filed.append((agent, lesson)))
    os.environ["JOJO_STATE_DIR"] = str(STATE)
    PARKED = main._park_dir()
    PARKED.mkdir(parents=True, exist_ok=True)
    DEAD = main._dead_dir()
    DEAD.mkdir(parents=True, exist_ok=True)
    _back["batch"] = main.batch_run

    # ================= 1. one job table, both schedulers =================
    _src = open(os.path.join(BASE, "launcher.py"), encoding="utf-8").read()
    _m = re.search(r"_AUTOPILOT_JOBS = (\(.*?\n\))", _src, re.S)
    check("the scheduler job table is readable as data", _m is not None)
    _jobs = ast.literal_eval(_m.group(1)) if _m else ()
    check("every job carries BOTH a launchd clock and a schtasks tail",
          all(len(j) == 5 and isinstance(j[4], list) for j in _jobs),
          [j[0] for j in _jobs])
    _labels = [j[0] for j in _jobs]
    check("the heal job is scheduled", "heal" in _labels, _labels)
    _heal = next((j for j in _jobs if j[0] == "heal"), None)
    check("the heal job runs the supervisor, not a new script",
          _heal is not None and _heal[1] == "main.py"
          and _heal[2] == "--supervise", _heal)
    check("Windows reads the same table (no second hand-typed list)",
          re.search(r"for _label, _script, _args, _when, _sched in "
                    r"_AUTOPILOT_JOBS:", _src) is not None
          and '"JOJO Ship"' not in _src)
    check("a phone heal shares the one-render bucket",
          "heal" in re.search(r"_RENDER_KINDS = (\(.*?\))", _src,
                              re.S).group(1))

    # A task that only runs while the laptop is plugged in and awake is not a
    # crew. Windows ships schtasks that way by default, and all five JOJO tasks
    # inherited it: measured 2026-12-18, DisallowStartIfOnBatteries=true,
    # StopIfGoingOnBatteries=true, no StartWhenAvailable, no wake -- an
    # unplugged morning silently meant no ship, no outcomes, no heal.
    _inst = re.search(r"def install_autopilot\(.*?\n(?=def |\Z)", _src, re.S)
    check("the installer sets every job to outlive the power cable",
          _inst is not None and "harden_task_power(_names)" in _inst.group(0),
          "install_autopilot no longer repairs the task power flags")
    check("planted: it is handed the job table, not an empty list",
          _inst is not None
          and re.search(r"_names\s*=\s*\[[^\]]*_AUTOPILOT_JOBS",
                        _inst.group(0)) is not None,
          "the hardening is called on nothing, so no task gets fixed")
    import launcher as _LZ
    check("and it names all four flags, not the two obvious ones",
          set(_LZ.TASK_POWER_FLAGS) == {"-AllowStartIfOnBatteries",
                                        "-DontStopIfGoingOnBatteries",
                                        "-StartWhenAvailable", "-WakeToRun"},
          _LZ.TASK_POWER_FLAGS)
    _pc = _LZ._task_power_cmd(["JOJO Ship", "JOJO Pulse"])
    check("the command carries each flag and each task to PowerShell",
          all(_f in _pc for _f in _LZ.TASK_POWER_FLAGS)
          and '"JOJO Ship"' in _pc and '"JOJO Pulse"' in _pc
          and "Set-ScheduledTask" in _pc, _pc[:100])
    check("planted: a flag dropped from the list is caught here, not at 09:00",
          "-WakeToRun" in _pc and "-StartWhenAvailable" in _pc, _pc[:80])
    check("repairing nothing reports nothing, and never raises",
          _LZ.harden_task_power([]) == {})
    check("the promise the installer prints matches what it now does",
          "on battery" in _inst.group(0)
          and "PC on + logged in = crew works alone." not in _inst.group(0),
          "still promising that a powered-on PC is the whole condition")

    # ================= 2. tries are counted PER STRATEGY =================
    check("a fresh park has every strategy available",
          main.park_tries({}) == {"ship": 0, "render": 0, "rewrite": 0}
          and len(main.strategies_left(main.park_tries({}))) == 3)
    _legacy = {"supervise_attempts": 2}
    check("the old lifetime counter migrates into render, not a free pass",
          main.park_tries(_legacy)["render"] == 2
          and main.park_tries(_legacy)["ship"] == 0,
          main.park_tries(_legacy))
    _r = {}
    main.bump_try(_r, "ship")
    main.bump_try(_r, "ship")
    check("two ship tries spent leaves the other strategies",
          main.park_tries(_r)["ship"] == 2
          and main.strategies_left(main.park_tries(_r)) == ["render",
                                                            "rewrite"],
          main.strategies_left(main.park_tries(_r)))
    check("a park out of everything reports no strategies left",
          main.strategies_left({"ship": 2, "render": 2, "rewrite": 1}) == [])
    # "re" for render AND rewrite (the first pass sliced the names in half)
    # made the owner's line read "re 0/2 re 0/1" -- one column twice.
    check("the two spellings the owner sees are different",
          main.tries_line({"ship": 1, "render": 0, "rewrite": 1})
          == "sh 1/2 re 0/2 rw 1/1", main.tries_line({}))
    check("the phone page uses that one spelling, not its own",
          "tries_line(_r.get('tries'))" in _src
          and "_k[:2]" not in _src)
    # What the plan line promises has to be what the call does. "next ship"
    # over a park the supervisor can only re-render -- or can't touch at all
    # -- is a plan the machine never meant to keep.
    check("the move named for a fresh park is a heal, not a ship",
          main.supervise_move(["ship", "render", "rewrite"], ["hook_30s"])
          == "lesson + re-render"
          and main.supervise_move(["ship", "render"], []) == "re-render",
          main.supervise_move(["ship", "render", "rewrite"], ["x"]))
    check("a park with only the upload left is sent to the upload path",
          main.supervise_move(["ship"], []) == "re-upload only "
          "(--retry-parked)", main.supervise_move(["ship"], []))
    check("a park with nothing left says so",
          main.supervise_move([], ["hook_30s"])
          == "nothing left (retire it)")

    # ================= 3. dead-letter: files, does not burn =============
    _v1 = _mk("ZZ_dead_final.mp4")
    _receipt(_v1, "PASS", {"cadence": {"ok": True}})
    _p1 = _park("ZZ_dead", file=str(_v1))
    _dst = main.dead_letter(str(_p1), "owner said the topic is dead",
                            by="phone")
    check("retiring a park moves the record",
          _dst.endswith("ZZ_dead.json")
          and os.path.isfile(_dst) and not _p1.exists(), _dst)
    _dl = json.load(open(_dst, encoding="utf-8"))
    check("the reason, the who and the when ride on the record",
          _dl.get("dead_reason") == "owner said the topic is dead"
          and _dl.get("dead_by") == "phone" and _dl.get("dead_time"),
          _dl.get("dead_reason"))
    check("retiring NEVER deletes the video",
          os.path.isfile(str(_v1)))
    check("the retired row reads back newest-first",
          main.list_dead_letters()[0]["run_id"] == "ZZ_dead",
          [d.get("run_id") for d in main.list_dead_letters()])
    check("a park on the dead-letter list is out of the waiting pile",
          all(r["run_id"] != "ZZ_dead" for r in main.triage_rows()))

    # ================= 4. ship tries: real failure vs "come back later" ==
    _v2 = _mk("ZZ_ship_final.mp4")
    _receipt(_v2, "PASS", {"cadence": {"ok": True}})
    _p2 = _park("ZZ_ship", file=str(_v2))
    _back["gas"] = upload_engine.get_authenticated_service
    _back["uv"] = upload_engine.upload_video
    _back["ll"] = upload_engine.load_localizations
    upload_engine.load_localizations = lambda *a, **k: {}
    _boom = {"err": RuntimeError("403 quotaExceeded per day")}

    def _raise(*a, **k):
        raise _boom["err"]

    upload_engine.get_authenticated_service = _raise
    upload_engine.upload_video = _raise
    _txt = io.StringIO()
    with contextlib.redirect_stdout(_txt):
        main.retry_parked(only="ZZ_ship")
    _r2 = json.load(open(_p2, encoding="utf-8"))
    check("a quota freeze spends NO ship try (it ends on its own)",
          main.park_tries(_r2)["ship"] == 0, main.park_tries(_r2))
    check("and says so instead of pretending to have tried",
          "no try spent" in _txt.getvalue(), _txt.getvalue()[-90:])

    _boom["err"] = RuntimeError("400 invalid thumbnail payload")
    _txt = io.StringIO()
    with contextlib.redirect_stdout(_txt):
        main.retry_parked(only="ZZ_ship")
    _r2 = json.load(open(_p2, encoding="utf-8"))
    check("a real failure spends exactly one ship try",
          main.park_tries(_r2)["ship"] == 1, main.park_tries(_r2))

    # now run it out: render + rewrite get spent, ship hits its cap
    _r2["tries"] = {"ship": 1, "render": 2, "rewrite": 1}
    json.dump(_r2, open(_p2, "w", encoding="utf-8"), indent=1)
    _txt = io.StringIO()
    with contextlib.redirect_stdout(_txt):
        main.retry_parked(only="ZZ_ship")
    check("the last failed ship empties the strategies and retires the park",
          not _p2.exists()
          and (DEAD / "ZZ_ship.json").is_file()
          and "RETIRED" in _txt.getvalue(), _txt.getvalue()[-120:])
    _dl4 = [d for d in main.list_dead_letters()
            if d.get("run_id") == "ZZ_ship"]
    check("the retired reason names the failure that finished it",
          _dl4 and "out of strategies" in _dl4[0]["dead_reason"]
          and "invalid thumbnail" in _dl4[0]["dead_reason"],
          _dl4[0]["dead_reason"] if _dl4 else "")
    check("retiring still left the video on disk",
          os.path.isfile(str(_v2)))

    # ================= 5. triage reads the pile honestly =================
    _clear_park("ZZ_ship")
    _v3 = _mk("ZZ_notes_final.mp4")
    _receipt(_v3, "PASS", {"cadence": {"ok": False, "detail": "jitter"},
                           "graphics": {"ok": True}})
    _park("ZZ_notes", file=str(_v3))
    _park("ZZ_script", pre_render=True, failed=["action_floor"])
    _rows = {r["run_id"]: r for r in main.triage_rows()}
    check("a video park reports its kind, verdict and found file",
          _rows["ZZ_notes"]["kind"] == "video"
          and _rows["ZZ_notes"]["verdict"] == "PASS"
          and _rows["ZZ_notes"]["file_found"], _rows["ZZ_notes"])
    check("checks that did not block a PASS are notes, not 'cut for'",
          _rows["ZZ_notes"]["failed"] == []
          and _rows["ZZ_notes"]["notes"] == ["cadence"],
          _rows["ZZ_notes"]["failed"])
    check("a script park reports its teeth and no video",
          _rows["ZZ_script"]["kind"] == "script"
          and _rows["ZZ_script"]["failed"] == ["action_floor"],
          _rows["ZZ_script"])
    _t = main.print_triage()
    check("the owner table counts records, topics and retirements",
          _t.startswith("TRIAGE —") and "topics waiting" in _t, _t[:80])

    # ================= 6. a resume changes ONE input =====================
    _park("ZZ_heal", file="", topic="Save 500 Dollars In 30 Days",
          pre_render=True, failed=["hook_30s", "action_floor"])
    _lessons_filed.clear()
    _render_calls = []
    _newvid = OUT / "ZZ_healed_final.mp4"

    async def _fake_batch(niche, topics, **kw):
        _render_calls.append(list(topics))
        _newvid.write_text("x", encoding="utf-8")
        _receipt(_newvid, "PASS", {"hook_30s": {"ok": True}})
        return [{"output": str(_newvid)}]

    main.batch_run = _fake_batch
    _back["enqueue"] = main.enqueue_ship
    _queued = []
    main.enqueue_ship = lambda f, t, *a, **k: (_queued.append((f, t)),
                                               {"file": f})[1]
    _txt = io.StringIO()
    with contextlib.redirect_stdout(_txt):
        _out = main.supervise_to_queue(limit=1, only_run="ZZ_heal")
    check("healing one park files the failed teeth in the crew's own lane",
          len(_lessons_filed) == 1
          and "hook_30s" in _lessons_filed[0][1]
          and "Save 500 Dollars" in _lessons_filed[0][1],
          _lessons_filed[:1])
    check("the lesson is filed as the supervisor's, not invented prose",
          _lessons_filed and _lessons_filed[0][0] == "supervisor",
          _lessons_filed[0][0] if _lessons_filed else "")
    check("then it renders that topic once",
          _render_calls == [["Save 500 Dollars In 30 Days"]], _render_calls)
    check("a PASS render goes to the queue, never straight to public",
          _queued and _queued[0][1] == "Save 500 Dollars In 30 Days",
          _queued[:1])
    check("the answered park is retired as superseded, with the new file",
          not (PARKED / "ZZ_heal.json").is_file()
          and (DEAD / "ZZ_heal.json").is_file()
          and "superseded" in str(json.load(open(
              DEAD / "ZZ_heal.json",
              encoding="utf-8")).get("dead_reason")),
          _out[:120])
    _sup = json.load(open(DEAD / "ZZ_heal.json",
                          encoding="utf-8"))
    check("the retired record names the video that replaced it",
          _sup.get("superseded_by") == str(_newvid), _sup.get(
              "superseded_by"))
    check("tries after one heal: rewrite and render spent",
          main.park_tries(_sup) == {"ship": 0, "render": 1, "rewrite": 1},
          main.park_tries(_sup))

    # the filed lesson has to REACH the prompt, or it is a print statement.
    # teach() itself stays stubbed for the whole run: studio_agents resolves
    # LESSONS_FILE at IMPORT time, before JOJO_STATE_DIR was set here, so the
    # real function would aim at the crew's own ledger. The record written
    # below is byte-for-byte what teach() files (agent/lesson/time/grade), and
    # script_ai resolves its ledger at READ time -- so this leg still proves
    # the real reader picks the supervisor's line up out of the real shape.
    _lsn = _lessons_filed[0][1]
    json.dump([{"agent": "supervisor", "lesson": _lsn,
                "time": "2026-11-03", "grade": "filed"}],
              open(STATE / ".agent_lessons.json", "w", encoding="utf-8"))
    _prompt = script_ai._recent_lessons()
    check("the supervisor's lesson is what the script prompt reads aloud",
          "hook_30s" in _prompt, _prompt[:110])

    # ================= 7. a re-render that still fails stays parked ======
    _park("ZZ_stuck", file="", topic="Micro-SaaS Weekend", pre_render=True,
          failed=["arithmetic"])
    _lessons_filed.clear()

    async def _fail_batch(niche, topics, **kw):
        _newvid2 = OUT / "ZZ_stuck2_final.mp4"
        _newvid2.write_text("x", encoding="utf-8")
        _receipt(_newvid2, "FAIL", {"arithmetic": {
            "ok": False, "detail": "promise-figures need receipts"}})
        return [{"output": str(_newvid2)}]

    main.batch_run = _fail_batch
    _queued.clear()
    _txt = io.StringIO()
    with contextlib.redirect_stdout(_txt):
        main.supervise_to_queue(limit=1, only_run="ZZ_stuck")
    check("a FAIL re-render does not enqueue anything",
          _queued == [], _queued[:1])
    _st = json.load(open(PARKED / "ZZ_stuck.json", encoding="utf-8"))
    check("the stuck park is kept, counted, and still has a render left",
          main.park_tries(_st) == {"ship": 0, "render": 1, "rewrite": 1}
          and "render" in main.strategies_left(main.park_tries(_st)),
          main.park_tries(_st))
    check("the lesson is filed ONCE (a repeat would be the same sentence)",
          len(_lessons_filed) == 1, _lessons_filed)

    # ================= 8. exhaustion retires, quietly and loudly ========
    _st["tries"] = {"ship": 2, "render": 2, "rewrite": 1}
    json.dump(_st, open(PARKED / "ZZ_stuck.json", "w", encoding="utf-8"),
              indent=1)
    _lessons_filed.clear()
    _render_calls.clear()
    _txt = io.StringIO()
    with contextlib.redirect_stdout(_txt):
        _out = main.supervise_to_queue(limit=1, only_run="ZZ_stuck")
    check("a park out of strategies is never rendered again",
          _render_calls == [], _render_calls)
    check("and is retired onto the list with the reason, not skipped",
          not (PARKED / "ZZ_stuck.json").is_file()
          and "RETIRED" in _out, _out[:120])

    # =============== 8b. tries left that this function cannot spend ======
    # Ship is still open, render is not. The bounded supervisor used to bump
    # `render` anyway -- 3/2 -- because the cap was only ever checked when the
    # pile was picked, not when the try was spent.
    _park("ZZ_uploadonly", file="", topic="Ship Only Topic",
          tries={"ship": 0, "render": 2, "rewrite": 1})
    _render_calls.clear()
    _lessons_filed.clear()
    _queued.clear()

    async def _record_batch(niche, topics, **kw):
        _render_calls.append(list(topics))
        return [{"output": ""}]

    main.batch_run = _record_batch
    _out = main.supervise_to_queue(limit=1, only_run="ZZ_uploadonly")
    _up = json.load(open(PARKED / "ZZ_uploadonly.json", encoding="utf-8"))
    check("a ship-only park is not rendered by the supervisor",
          _render_calls == [] and _queued == [], _out[:110])
    check("and its render count is never pushed past the cap",
          main.park_tries(_up) == {"ship": 0, "render": 2, "rewrite": 1},
          main.park_tries(_up))
    check("it stays in the pile, pointed at the path that can take it",
          (PARKED / "ZZ_uploadonly.json").is_file()
          and "--retry-parked" in _out and "renders nothing" in _out,
          _out[:120])

    # ================= 9. the run lock still decides ====================
    _park("ZZ_lock", file="", topic="Locked Topic", pre_render=True,
          failed=["hook_30s"])
    proc.locked = lambda *a, **k: (True, "jojo-app")
    _render_calls.clear()
    _out = main.supervise_to_queue(limit=1, only_run="ZZ_lock")
    proc.locked = _back["locked"]
    check("a running render holds the healer off (no double encode)",
          "held" in _out and _render_calls == [], _out[:80])

    # ================= 10. the console offers the three moves ===========
    _hp = main.find_park("ZZ_lock")
    check("one park can be addressed by run id",
          _hp.endswith("ZZ_lock.json"), _hp[-40:])
    # A park file keeps the case park_upload wrote it with (the real ids are
    # like "Chatgpt_top_3_..._20261004"), and a guess that lowercases the
    # name hands back a path that only opens on Windows -- on the Mac it
    # finds nothing, so the owner taps a row he can see and gets silence.
    check("and it is answered by the real name, not a lower-case guess",
          os.path.basename(_hp) == "ZZ_lock.json",
          os.path.basename(_hp))
    check("an unknown run id says nothing was found instead of guessing",
          main.find_park("no-such-park-anywhere") == "")
    _post = re.search(r"def do_POST\(self\)(.*?)def ", _src, re.S)
    _post = _post.group(1) if _post else ""
    check("the phone page exists and is routed",
          '/parks' in _src and "_parks_html()" in _src)
    for _route, _name in (("/park-ship", "re-upload"),
                          ("/park-heal", "re-render"),
                          ("/park-retire", "retire-with-reason")):
        check(f"the phone offers {_name}", _route in _post, _route)
    check("retiring from the phone refuses an empty reason",
          "Retiring needs a reason" in _src)
    check("the phone heal calls the SAME supervisor the schedule calls",
          re.search(r"kind == \"heal\"[\s\S]{0,400}supervise_to_queue",
                    _src) is not None)
    # A button that fires a call which cannot act is a lie with a tap on it.
    check("the phone offers Re-render only while a render is actually left",
          '"render" in (_r.get("strategies_left") or [])' in _src
          and "supervise_move" in _src)
    _msrc = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("the PC has the same table without the phone",
          '"--triage"' in _msrc and "print_triage()" in _msrc
          and '"--supervise-one"' in _msrc)

    # ================= 11. nothing was ever uploaded ====================
    # load_uploads() reads main.OUTPUT_DIR at call time -- the sandbox -- so
    # the crew's real .uploads.json was never even in the path. A scratch row
    # reaching any ledger would show up here.
    check("no ship in this test reached an upload ledger",
          "ZZ_" not in str(main.load_uploads() or [])
          and (OUT / ".uploads.json").exists() is False,
          "sandbox ledger empty")
    # =============== 12. a strike is a rest, not a calendar day ==========
    # Measured 2026-12-16 14:35, shift 17: the strike file counted
    # self-recoveries over a ROLLING 24 HOURS, so three rough runs before
    # 07:00 held Groq until tomorrow. Gemini was already snoozed for an hour of
    # silence and the local brain's server had died with a reboot, so the shift
    # had no writer at all -- and it answered by spending three picks on a wall.
    # A strike now rests a brain for STRIKE_REST_SEC, and the ladder says so.
    import script_ai as _sai
    _back["strike_file"] = _sai._strike_file
    _sf = OUT / ".recovery_strikes.json"
    _sai._strike_file = lambda: str(_sf)
    _now = time.time()
    _sf.write_text(json.dumps({"groq": [_now - 60, _now - 40, _now - 20]}),
                   encoding="utf-8")
    check("three self-recoveries inside the rest window hold the brain",
          _sai.brain_rest("groq") > 0, str(_sai.brain_rest("groq")))
    _sf.write_text(json.dumps({"groq": [_now - 86400, _now - 86000,
                                        _now - 85000]}), encoding="utf-8")
    check("PLANTED: the same three strikes a day older leave it open",
          _sai.brain_rest("groq") == 0, str(_sai.brain_rest("groq")))
    _sf.write_text(json.dumps({"groq": [_now - 60, _now - 30]}),
                   encoding="utf-8")
    check("PLANTED: two recoveries rest nobody",
          _sai.brain_rest("groq") == 0, str(_sai.brain_rest("groq")))
    _sf.write_text("{ torn", encoding="utf-8")
    check("a strike file that cannot be read asks the brain anyway",
          _sai.brain_rest("groq") == 0, str(_sai.brain_rest("groq")))

    # The outage record the shift reads: which lane is shut and when one opens.
    _sai._OUTAGE["state"] = {}
    check("no failed ask means no outage is claimed",
          _sai.writer_outage().get("all_down") is False,
          str(_sai.writer_outage())[:90])
    # A lane that is STANDING is what these two planted checks need, and the
    # only lane this box can ever call standing is the local brain — gemini and
    # groq have no key here. Measured 2026-12-18 14:30 the check asked the real
    # 127.0.0.1:11434, found nothing listening because the server was merely
    # asleep, and turned a red suite on a machine whose ladder logic was fine.
    # The law is about how an available lane is FILED, so the availability is
    # planted, exactly like the strike file above.
    _back["ollama"] = _sai._ollama_down
    _back["ollama_best"] = _sai._ollama_best
    _sai._ollama_down = lambda: False
    _sai._ollama_best = lambda: "planted-model:latest"
    _sai._note_outage("planted: every lane refused")
    _o = _sai.writer_outage()
    # 2026-12-17, live at 00:51: this same record read all_down=True while groq
    # and ollama were both standing and healthy, and the shift slept an hour on a
    # writer that had just answered — our parser had eaten the draft. `all_down`
    # now means the words say: no lane is open. The lane names and the positive
    # wait below are the parts that were always the law, and they stay pinned.
    check("a defeated ladder names every lane it tried",
          {"gemini", "groq", "ollama"} <= set(_o.get("lanes") or {}),
          json.dumps(_o, ensure_ascii=False)[:150])
    check("PLANTED: a standing lane is not filed as a closed door",
          _o.get("all_down") is False
          and "asked" in list((_o.get("lanes") or {}).values())
          and str(_o.get("why", "")).startswith("answered-unreadable"),
          json.dumps(_o, ensure_ascii=False)[:150])
    # Measured 2026-12-16 15:44: this check read `int(_o.get("again_in_s") or
    # -1) >= 0`, which turned the honest answer "0" into a red suite -- and "0"
    # was what the code produced once every lane was healthy again. A defeated
    # ladder that reports opening again in zero seconds hands the next shift no
    # clock, so the law is a positive wait, not a present field.
    check("and says when the first one opens again",
          isinstance(_o.get("again_in_s"), int) and _o["again_in_s"] > 0,
          str(_o.get("again_in_s")))
    check("PLANTED: a ladder that was defeated with nobody snoozing still "
          "names a wait",
          isinstance(_o.get("again_in_s"), int)
          and _o["again_in_s"] >= _sai.OUTAGE_FLOOR_SEC,
          json.dumps(_o, ensure_ascii=False)[:200])
    # The free lane's own strike rest belongs in the clock the shift reads:
    # measured 2026-12-16 the ledger held three ollama rescues inside the rest
    # window while the outage record counted only groq's, so the shift was told
    # a lane was shut when the only lane that could answer was asleep.
    _sf.write_text(json.dumps({"ollama": [_now - 60, _now - 40, _now - 20]}),
                   encoding="utf-8")
    _sai._note_outage("planted: the free lane is asleep")
    _o2 = _sai.writer_outage()
    check("PLANTED: the rested free lane is in the clock and in its label",
          _o2.get("again_in_s") >= _sai.STRIKE_REST_SEC - 90
          and "resting" in str((_o2.get("lanes") or {}).get("ollama")),
          json.dumps(_o2, ensure_ascii=False)[:220])
    _ls = open(os.path.join(BASE, "launcher.py"), encoding="utf-8").read()
    check("the ship shift reads that record BEFORE spending another pick",
          "writer_outage" in _ls and '"brains-out"' in _ls,
          "shift still chewing the shelf on a closed lane")
    _ws = open(os.path.join(BASE, "script_ai.py"), encoding="utf-8").read()
    check("and the free local brain is woken before it is declared dead",
          "wake_local_brain()" in _ws
          and "started `ollama serve` itself" in _ws,
          "the machine is telling the owner to open an app again")
except Exception as _e:
    import traceback
    traceback.print_exc()
    fails.append(f"crash: {_e}")
finally:
    for _name, _obj, _attr in (
            ("main_out", main, "OUTPUT_DIR"), ("arch", safe_state,
                                               "archive_dir"),
            ("emit", failreceipt, "emit"), ("locked", proc, "locked"),
            ("setship", main, "_set_ship"), ("grand", main,
                                             "grandfather_ok"),
            ("recup", main, "_record_upload"),
            ("teach", studio_agents, "teach"),
            ("enqueue", main, "enqueue_ship"),
            ("gas", upload_engine, "get_authenticated_service"),
            ("uv", upload_engine, "upload_video"),
            ("ll", upload_engine, "load_localizations"),
            ("batch", main, "batch_run"),
            ("strike_file", _sai, "_strike_file"),
            ("ollama", _sai, "_ollama_down"),
            ("ollama_best", _sai, "_ollama_best")):
        if _name in _back:
            setattr(_obj, _attr, _back[_name])
    os.environ.pop("JOJO_STATE_DIR", None)
    with contextlib.suppress(Exception):
        shutil.rmtree(TMP, ignore_errors=True)
    print("=" * 62)
    print("FAILURES:", ", ".join(fails) if fails else
          "none — the recovery spine is reachable and it keeps its bounds")
    sys.exit(1 if fails else 0)
