"""Exercise production batch/recovery functions without importing live state."""
import ast
import asyncio
import contextlib
import datetime as _dt_mod
import io
import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import series as _series_mod  # noqa: E402  the double must not drift from the real module
TREE = ast.parse((BASE / "main.py").read_text(encoding="utf-8"))
NAMES = {"night_exit_code", "batch_exit_code", "batch_run", "batch_file",
         "retry_parked", "park_repair", "repair_parked", "supervise_to_queue",
         # The one Instagram owner the batch calls; compiled with it, because a
         # sandbox that lacks the leg proves a pipeline that does not exist.
         # Added 2026-12-18 with the door's own clock-and-queue guard: the leg now
         # asks that helper before it posts, so a sandbox without it NameErrors and
         # every reels assertion in this file goes red for the wrong reason.
         "_reel_leg", "_reel_leg_block", "_ship_queue_read", "_voice_engine", "_voice_tongue", "_voice_door",
         "_enqueue_is_durable"}
FUNCTIONS = [n for n in TREE.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name in NAMES]
ENTRY = next(n for n in TREE.body if isinstance(n, ast.If)
             and isinstance(n.test, ast.Compare)
             and isinstance(n.test.left, ast.Name) and n.test.left.id == "__name__")
DISPATCH = next(n for n in ENTRY.body if isinstance(n, ast.If)
                and isinstance(n.test, ast.Attribute) and n.test.attr == "brain")
CLI_CODE = compile(ast.Module(body=[DISPATCH], type_ignores=[]), "main.py", "exec")
fails = []


def check(name, condition):
    print(("OK   " if condition else "FAIL ") + name)
    if not condition:
        fails.append(name)


async def no_sleep(*args):
    pass


with tempfile.TemporaryDirectory(prefix="batch_outcomes_") as tmp:
    root = Path(tmp)
    parked = root / ".parked"
    parked.mkdir()
    ns = {"os": os, "sys": sys, "asyncio": asyncio, "OUTPUT_DIR": root,
          # The park pile moved under the sandbox pointer (main._park_dir), and
          # this fixture's pile is root/.parked -- which is exactly what that
          # helper returns when JOJO_STATE_DIR names root. The helper itself is
          # proven by test_views_objective's mutants; here it is the shape of
          # the fixture that matters, so the exec'd production code is handed
          # the pile instead of globbing some other folder and reporting an
          # empty one.
          "_park_dir": lambda: parked,
          "BRAND_HANDLE": "test", "LAST_SHIP": {}, "wm": None,
          "_stopB": threading.Event()}
    ns["_set_ship"] = lambda **kw: (ns["LAST_SHIP"].update(kw), True)[1]
    exec(compile(ast.Module(body=FUNCTIONS, type_ignores=[]), "main.py", "exec"), ns)
    calls = []

    async def pipeline(niche, topic, *args, **kwargs):
        calls.append(topic)
        if topic == "crash":
            raise RuntimeError("planted crash")
        if topic == "none":
            return None
        if topic == "stale":
            return "exists.mp4"
        ns["LAST_SHIP"].update(status=topic, park="park.json" if topic == "parked" else "")
        return "exists.mp4"

    ns["run_automation_pipeline"] = pipeline
    deps = {
        "scout_diet": SimpleNamespace(travels_well=lambda topic: (False, "")),
        "proc": SimpleNamespace(locked=lambda: (False, "")),
        "health": SimpleNamespace(stamp=lambda *a, **kw: None),
        "failreceipt": SimpleNamespace(emit=lambda *a, **kw: None),
        "script_ai": SimpleNamespace(reset_critic_calls=lambda *a: None),
    }

    def cli(**overrides):
        attrs = {n.attr: False for n in ast.walk(DISPATCH)
                 if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                 and n.value.id == "args"}
        attrs.update(repair_parked=None, niche="Home", voice="test", clips=1,
                     topic="local", batch=None, batch_file=None, series=None)
        attrs.update(overrides)
        ns["args"] = SimpleNamespace(**attrs)
        try:
            exec(CLI_CODE, ns)
        except SystemExit as exc:
            return exc.code
        return 0

    def write_park(name, **extra):
        p = parked / (name + ".json")
        p.write_text(json.dumps({"topic": name, "run_id": name, **extra}), encoding="utf-8")
        return p

    def clear_parks():
        for p in parked.iterdir():
            p.unlink()

    def outcome_code(outcome):
        return ns["night_exit_code"](label="test", **outcome)

    with patch.dict(sys.modules, deps), patch.object(asyncio, "sleep", no_sleep):
        with contextlib.redirect_stdout(io.StringIO()):
            codes = [ns["night_exit_code"](d, a, "test", error=e)
                     for d, a, e in [(0, 0, False), (0, 2, False), (1, 2, False),
                                     (2, 2, False), (0, 0, True)]]
        check("idle/all-failed/partial/all-delivered/unreadable are distinct", codes == [3, 1, 2, 0, 1])
        results = asyncio.run(ns["batch_run"]("Home", ["shipped", "stale", "crash", "local"], voice="test"))
        check("batch continues after a planted crash", len(results) == 4 and results[-1]["status"] == "local")
        check("previous success cannot certify the next topic", results[1]["status"] == "failed")
        check("batch preserves per-topic failure details", results[2]["error"] == "planted crash")
        check("mixed batch reports partial delivery", ns["batch_exit_code"](results, False, "batch") == 2)
        check("upload requested: local file is not delivery", cli(batch=["local"], upload=True) == 1)
        check("local requested: saved file is delivery", cli(batch=["local"]) == 0)
        check("parked upload is a failed batch", cli(batch=["parked"], upload=True) == 1)
        check("a missing output cannot inherit success", cli(batch=["shipped", "none"], upload=True) == 2)
        ns["_stopB"].set()
        check("cancelled batch is not idle success", cli(batch=["local"]) == 1)
        ns["_stopB"].clear()

        tasks = root / "tasks.json"
        tasks.write_text(json.dumps([{"topic": "local", "upload": False},
                                     {"topic": "parked", "upload": True},
                                     {"topic": "none"}, {"topic": "crash"}]), encoding="utf-8")
        summary = asyncio.run(ns["batch_file"](str(tasks), {}))
        check("task file counts only delivered rows as done", len(summary["done"]) == 1 and len(summary["failed"]) == 3)
        check("park reason survives in task-file result", summary["failed"][0]["park"] == "park.json")
        check("per-task upload overrides control the CLI result", cli(batch_file=str(tasks), upload=True) == 2)
        check("missing task file fails instead of claiming idle", cli(batch_file=str(root / "missing.json")) == 1)
        tasks.write_text("[{broken", encoding="utf-8")
        check("damaged task file fails", cli(batch_file=str(tasks)) == 1)
        tasks.write_text("[]", encoding="utf-8")
        check("valid empty task file is explicitly idle, never success",
      cli(batch_file=str(tasks)) == 3)
        series = SimpleNamespace(
            load_all=lambda: {"test": {"upload": True}}, leash=lambda cfg: cfg,
            resolve_topics=lambda cfg: ["parked"],
            morning_approved=lambda name: False, mark_run=lambda name: None,
            # The double carries the module's real default so this file cannot
            # drift from series.py without failing here.
            MORNING_APPROVE_DEFAULT=_series_mod.MORNING_APPROVE_DEFAULT)
        holds = []
        _pipe = ns["run_automation_pipeline"]

        async def watched(niche, topic, *a, **kw):
            holds.append(dict(ns.get("SERIES_CTX") or {}))
            return await _pipe(niche, topic, *a, **kw)

        ns["run_automation_pipeline"] = watched
        with patch.dict(sys.modules, {"series": series}):
            check("unknown series fails", cli(series="missing") == 1)
            check("series propagates delivery failure", cli(series="test") == 1)
            series.resolve_topics = lambda cfg: ["shipped"]
            check("series propagates confirmed delivery", cli(series="test") == 0)
            check("no flag means no daily check-in: scheduled run ships unheld",
                  holds and all(h.get("hold") is False for h in holds))
            holds.clear()
            series.leash = lambda cfg: dict(cfg, morning_approve=True)
            check("PLANTED: a series that opts back in still holds",
                  cli(series="test") == 0 and holds and all(
                      h.get("hold") is True for h in holds))
            holds.clear()
            series.leash = lambda cfg: dict(cfg, morning_approve=True)
            series.morning_approved = lambda name: True
            check("opted-in series releases once the approval file exists",
                  cli(series="test") == 0 and holds and all(
                      h.get("hold") is False for h in holds))
        ns["run_automation_pipeline"] = _pipe

        # The Instagram half of an unattended run. Measured 2026-12-15 before
        # these lines existed: `grep -n reel main.py` returned nothing, so an
        # overnight --series batch posted nothing to Instagram AND queued
        # nothing -- the missing platform left no record anywhere. A leg you
        # cannot call is a leg you do not have, so it is called here.
        reels_seen = []
        drains = []

        def fake_post(path, reels_url="", log=None):
            reels_seen.append(str(path))
            return "queued: Instagram authorization was rejected"

        def fake_drain(limit=10, log=None):
            drains.append(True)
            return "0 posted, 2 still waiting — planted"

        reels_mod = SimpleNamespace(auto_post=fake_post, drain_queue=fake_drain)
        with patch.dict(sys.modules, {"reels_engine": reels_mod}):
            rows = asyncio.run(ns["batch_run"]("Home", ["shipped", "local"],
                                               voice="test", reels_upload=True))
            check("reels leg runs once per finished file",
                  len(reels_seen) == 2 and all(r.get("reels", "").startswith("queued:") for r in rows))
            reels_seen.clear()
            asyncio.run(ns["batch_run"]("Home", ["local"], voice="test"))
            check("PLANTED: no flag means no Instagram call", reels_seen == [])
            asyncio.run(ns["batch_run"]("Home", ["crash", "none"], voice="test",
                                        reels_upload=True))
            check("PLANTED: a crashed or missing file never reaches Reels",
                  reels_seen == [])
            drains.clear()
            rows = asyncio.run(ns["batch_run"]("Home", ["local"], voice="test",
                                               reels_upload=True))
            check("queue outcome is written on the row, not only the console",
                  rows[0].get("reels") == "queued: Instagram authorization was rejected")
            check("one run drains the queue once, not per file",
                  len(drains) == 1)
            drains.clear()
            reels_mod.drain_queue = lambda limit=10, log=None: (_ for _ in ()).throw(
                RuntimeError("planted drain blow-up"))
            rows = asyncio.run(ns["batch_run"]("Home", ["local"], voice="test",
                                               reels_upload=True))
            check("a Reels drain that crashes cannot lose the batch",
                  rows[0]["output"] == "exists.mp4")
            reels_mod.drain_queue = fake_drain
            drains.clear()
            asyncio.run(ns["batch_run"]("Home", ["local"], voice="test"))
            check("PLANTED: reels off never touches the queue", drains == [])

            def angry_post(path, reels_url="", log=None):
                raise RuntimeError("planted Reels blow-up")

            reels_mod.auto_post = angry_post
            rows = asyncio.run(ns["batch_run"]("Home", ["local"], voice="test",
                                               reels_upload=True))
            check("a broken Reels leg cannot sink the rendered video",
                  rows[0]["output"] == "exists.mp4"
                  and rows[0].get("reels", "").startswith("failed: planted Reels"))
            reels_mod.auto_post = fake_post

            tasks = root / "reels_tasks.json"
            tasks.write_text(json.dumps([{"topic": "local"},
                                         {"topic": "shipped", "reels": False}]),
                             encoding="utf-8")
            reels_seen.clear()
            drains.clear()
            summary = asyncio.run(ns["batch_file"](str(tasks), {"reels": True}))
            check("task file reels default and per-task opt-out both obeyed",
                  len(summary["done"]) == 2 and reels_seen == ["exists.mp4"])
            check("the task-file door drains the queue as well", len(drains) == 1)
            reels_seen.clear()
            cli(batch=["local"], reels=True)
            check("CLI --reels reaches the batch path", reels_seen == ["exists.mp4"])
            reels_seen.clear()
            cli(batch=["local"])
            check("PLANTED: CLI without --reels stays silent", reels_seen == [])

            ig_series = SimpleNamespace(
                load_all=lambda: {"ig": {"upload": True, "reels_upload": True}},
                leash=lambda cfg: cfg, resolve_topics=lambda cfg: ["shipped"],
                morning_approved=lambda name: True, mark_run=lambda name: None,
                MORNING_APPROVE_DEFAULT=_series_mod.MORNING_APPROVE_DEFAULT)
            with patch.dict(sys.modules, {"series": ig_series}):
                reels_seen.clear()
                code = cli(series="ig")
            check("a series with reels_upload runs the Instagram leg too",
                  code == 0 and reels_seen == ["exists.mp4"])
            reels_seen.clear()
            ig_series.load_all = lambda: {"ig": {"upload": True}}
            with patch.dict(sys.modules, {"series": ig_series}):
                code = cli(series="ig")
            check("PLANTED: a series without the flag renders for YouTube only",
                  code == 0 and reels_seen == [])

        check("empty retry queue reports idle without claiming success",
      cli(retry_parked=True) == 3)
        p = write_park("script", pre_render=True)
        check("retry does not claim a script park was uploaded", cli(retry_parked=True) == 1 and p.exists())
        clear_parks()
        ns["find_parked_video"] = lambda file: file if Path(file).exists() else ""
        p = write_park("lost", file=str(root / "gone.mp4"))
        outcome = {}
        receipt = ns["retry_parked"](outcome=outcome)
        check("missing video is counted as still waiting", "1 still waiting" in receipt and outcome_code(outcome) == 1)
        clear_parks()
        video = root / "video.mp4"
        video.write_bytes(b"test")
        video.with_suffix(".gate.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
        ns.update(grandfather_ok=lambda *a: (True, ""), _record_upload=lambda *a: None,
                  bump_try=lambda *a: 1, strategies_left=lambda *a: ["render"],
                  park_tries=lambda *a: {}, STRATEGY_MAX={"ship": 3})
        uploads = SimpleNamespace(get_authenticated_service=lambda: object(),
                                  load_localizations=lambda path: {},
                                  upload_video=lambda *a, **kw: "VIDEO_ID")
        sourcing = SimpleNamespace(VideoSourcingSystem=lambda: SimpleNamespace(mark_shipped_for_final=lambda *a: None))
        with patch.dict(sys.modules, {"upload_engine": uploads, "image_engine": sourcing}):
            write_park("upload", file=str(video))
            check("confirmed retry succeeds", cli(retry_parked=True) == 0)
            p = write_park("no-id", file=str(video))
            uploads.upload_video = lambda *a, **kw: ""
            check("PLANTED: no video ID never deletes the park", cli(retry_parked=True) == 1 and p.exists())
        clear_parks()

        ns.update(_draft_teeth=lambda *a: (0, 0, []), critic_pass=lambda lines, *a, **kw: lines)
        # The repair door only takes a park that still carries its evidence --
        # the shape main.park_script writes since 2026-12-08 -- and refuses a
        # bare sentence, because a sentence with no quote cannot be validated
        # against the topic's snapshot. So this fixture is built through the
        # contract; the exit codes around it are what this suite polices.
        import research_engine as _reB
        _srcB = "The test page states one measured figure: 12 listings."
        _snapB = {"topic": "repair", "engine": "web",
                  "facts": [{"text": _srcB, "url": "https://example.org/t"}]}
        _sidB = _reB.evidence_sources(_snapB)[0]["id"]
        _lineB = _reB.draft_line({
            "section": "hook", "text": "Test line.", "keyword": "test",
            "claim_type": "factual",
            "support": [{"source_id": _sidB, "quote": "12 listings"}],
            "support_note": "The figure comes from the retrieved page; "
                            "nothing here claims a lived result.",
            "demonstration_required": {
                "starting_state": "An empty board",
                "action": "Post one listing on the board",
                "observable_result": "One listing visible on the board"}})
        with patch.object(_reB, "load_cached", lambda _t, *a, **k: _snapB):
            p = write_park("repair", pre_render=True, script=[_lineB])
            check("written filmable repair reports success",
                  cli(repair_parked="repair") == 0)
            ns["_draft_teeth"] = lambda *a: (1, 0, ["truth"])
            check("still-failing repair does not borrow the old success",
                  cli(repair_parked="repair") == 1)
        check("targeted missing repair is not idle", cli(repair_parked="missing") == 1)
        clear_parks()
        (parked / "broken.json").write_text("{broken", encoding="utf-8")
        check("corrupt repair pile is not empty success", cli(repair_parked="") == 1)
        clear_parks()

        ns.update(_park_failure_words=lambda record: ([], ""),
                  dead_letter=lambda *a, **kw: "retired", _retire_if_done=lambda *a: False,
                  supervise_move=lambda *a: "ship", enqueue_ship=lambda *a, **kw: {"id": "queue"})
        async def rendered(*a, **kw):
            return [{"output": str(video)}]
        real_batch = ns["batch_run"]
        ns["batch_run"] = rendered
        write_park("recover")
        check("recovery succeeds only when gate-pass file is queued", cli(supervise=True) == 0)
        ns["enqueue_ship"] = lambda *a, **kw: None
        check("PLANTED: refused queue is not a successful recovery", cli(supervise=True) == 1)
        video.with_suffix(".gate.json").write_text('{"verdict":"FAIL"}', encoding="utf-8")
        check("recovery cannot call a rejected render delivered", cli(supervise_one="recover") == 1)
        deps["proc"].locked = lambda: (True, "active")
        check("busy recovery is deferred, not successful", cli(supervise=True) == 1)
        deps["proc"].locked = lambda: (False, "")
        ns["strategies_left"] = lambda *a: []
        retired = []
        ns["dead_letter"] = lambda *a, **kw: retired.append(a) or "retired"
        check("dry-run returns without claiming delivery", cli(supervise=True, dry_run=True) == 0)
        check("PLANTED: dry-run cannot retire an exhausted park", not retired and (parked / "recover.json").exists())
        clear_parks()
        check("empty recovery queue reports idle without claiming success",
      cli(supervise=True) == 3)
        ns["batch_run"] = real_batch

# --- the series picks topics it can actually evidence (2026-12-15) ---------
# Measured tonight: --series Overnight scouted 4, rendered 0, and every park
# said the same thing before a frame was cut -- "no supporting excerpts
# retrieved" / a draft with filler lines. The evidence base of a topic is
# knowable in seconds, and research_engine.gather() caches, so a topic that
# passes the probe here costs the run nothing extra.
_scout_calls = []


def _fake_scout(niche, limit=30, platform="youtube"):
    _scout_calls.append(limit)
    return ["thick one", "thin two", "thick three", "thin four"]


def _fake_gather(topic, niche="", budget=90.0, use_cache=True, live_test=""):
    return {"facts": [{"text": "x"}] * (3 if "thick" in topic else 1),
            "engine": "vendor-pages"}


_sc_mod = SimpleNamespace(scout=_fake_scout)
_re_mod = SimpleNamespace(gather=_fake_gather)
with patch.dict(sys.modules, {"scout_engine": _sc_mod,
                              "research_engine": _re_mod}):
    _got = _series_mod.resolve_topics({"niche": "Tech", "count": 2})
check(f"a series ships the topics whose evidence is already readable: {_got}",
      _got == ["thick one", "thick three"])
check(f"it looks wider than it ships, and ships exactly the count: "
      f"{_scout_calls}",
      bool(_scout_calls) and _scout_calls[-1] == 6 and len(_got) == 2)
with patch.dict(sys.modules, {"scout_engine": _sc_mod,
                              "research_engine": SimpleNamespace(
                                  gather=lambda *a, **k: {"facts": []})}):
    _got2 = _series_mod.resolve_topics({"niche": "Tech", "count": 2})
check(f"an unpromising night still runs the scouted names, not nothing: "
      f"{_got2}", _got2 == ["thick one", "thin two"])


def _gather_boom(topic, niche="", budget=90.0, **k):
    raise RuntimeError("network gone")


with patch.dict(sys.modules, {"scout_engine": _sc_mod,
                              "research_engine": SimpleNamespace(
                                  gather=_gather_boom)}):
    _got3 = _series_mod.resolve_topics({"niche": "Tech", "count": 2})
check(f"a probe that crashes cannot lose the series: {_got3}",
      _got3 == ["thick one", "thin two"])
with patch.dict(sys.modules, {"scout_engine": SimpleNamespace(
        scout=lambda niche, limit=30, platform="youtube": []),
        "research_engine": _re_mod}):
    _got4 = _series_mod.resolve_topics({"niche": "Tech", "count": 2})
    check(f"no scouted topic is an empty run, not an exception: {_got4}",
          _got4 == [])

# ---------------------------------------------------------------------------
# A dead topic is swapped out, not retried (measured 2026-12-15: the same three
# topics were scouted, probed and parked four times across one afternoon --
# 17:16 and 17:34 on the identical missing excerpt -- while the scouted names
# that the evidence lane COULD feed never got a single read).
_park_tmp = Path(tempfile.mkdtemp(prefix="jojo_parks_"))
_park_dir = _park_tmp / "output" / ".parked"
_park_dir.mkdir(parents=True)
_today = _dt_mod.date.today().isoformat()
_yday = (_dt_mod.date.today() - _dt_mod.timedelta(days=1)).isoformat()
for _i, (_topic, _time, _err) in enumerate([
        ("Dead Topic", _today, "EVIDENCE REQUIRED: no excerpt shows the step"),
        ("Dead Topic", _today, "an evidence gap remains in the window"),
        ("Dead Topic", _yday, "EVIDENCE REQUIRED: no excerpt shows the step"),
        ("Other Topic", _today, "EVIDENCE REQUIRED: nothing"),
        ("Dead Topic", _today, "action_floor: no visible change on screen"),
]):
    (_park_dir / f"{_i}.json").write_text(json.dumps(
        {"topic": _topic, "time": f"{_time}T10:0{_i}", "error": _err}),
        encoding="utf-8")
_old_file = getattr(_series_mod, "__file__", None)
_old_parks = _series_mod.evidence_parks_today
_series_mod.__file__ = str(_park_tmp / "series.py")
try:
    check(f"only today's evidence parks count against a topic: "
          f"{_series_mod.evidence_parks_today('Dead Topic')}",
          _series_mod.evidence_parks_today("Dead Topic") == 2)
    check("and the pile is read case-blind, by name",
          _series_mod.evidence_parks_today("dead topic") == 2
          and _series_mod.evidence_parks_today("Other Topic") == 1
          and _series_mod.evidence_parks_today("") == 0)
    (_park_dir / "corrupt.json").write_text("{not json at all",
                                            encoding="utf-8")
    check("planted: a torn receipt is skipped, not counted and not fatal",
          _series_mod.evidence_parks_today("Dead Topic") == 2)
    _series_mod.__file__ = str(_park_tmp / "gone" / "nowhere.py")
    check("planted: an absent pile is zero, never an exception",
          _series_mod.evidence_parks_today("Dead Topic") == 0)
finally:
    _series_mod.__file__ = _old_file
    _series_mod.evidence_parks_today = _old_parks
    shutil.rmtree(_park_tmp, ignore_errors=True)


def _gather_graded(topic, niche="", budget=90.0, **k):
    _n = {"richest": 8, "middle": 5, "barely": 3, "nope": 1}[topic]
    return {"facts": [{"text": "x"}] * _n, "engine": "vendor-pages"}


_gr = SimpleNamespace(scout=lambda niche, limit=30, platform="youtube": (
    ["middle", "richest", "nope", "barely"]))
with patch.dict(sys.modules, {"scout_engine": _gr,
                              "research_engine": SimpleNamespace(
                                  gather=_gather_graded)}):
    _ordered = _series_mod.resolve_topics({"niche": "Tech", "count": 3})
check(f"the richest evidence ships first when the night is short: {_ordered}",
      _ordered == ["richest", "middle", "barely"])
_parked = {"richest": _series_mod.PROBE_DEFER_PARKS}
with patch.dict(sys.modules, {"scout_engine": _gr,
                              "research_engine": SimpleNamespace(
                                  gather=_gather_graded)}):
    _series_mod.evidence_parks_today = lambda t: _parked.get(str(t), 0)
    try:
        _swapped = _series_mod.resolve_topics({"niche": "Tech", "count": 3})
    finally:
        _series_mod.evidence_parks_today = _old_parks
check(f"a topic that parked twice today is deferred, not retried: {_swapped}",
      _swapped == ["middle", "barely"])
check("planted: the deferral is what moved, not the ordering",
      _swapped != _ordered and "richest" not in _swapped
      and _ordered[0] == "richest")

print(f"BATCH OUTCOMES: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
