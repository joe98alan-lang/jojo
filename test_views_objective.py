"""The one scoreboard and the foreman's judgement, both proven offline.

Two laws live here and neither one is allowed to be a sentence:

1. Views on YouTube and Instagram are the objective. A bet written after the
   outcome is fiction, so `objective.place` is checked to land on disk before
   any hand runs, and `claim()`/`rank()` are checked to REFUSE a ranking while
   the measured feed is thin -- an honesty fence, not a scoreboard to farm.
2. The foreman decides the next thing from the state of the shift, retries
   what looks transient, parks what was judged, spends a budget it can read,
   aborts when the owner's event fires, and can never report `ok` for a line
   that did not close or a shift with no file on disk.

Every case carries its planted opposite: a guard that cannot fail is not
evidence. Run: python test_views_objective.py
"""
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.chdir(str(BASE))

# Sandbox FIRST: ledgers, memory and the OAuth home must never point at the
# owner's real night while these checks run.
_TMP = tempfile.mkdtemp(prefix="jojo_views_objective_")
os.environ["JOJO_STATE_DIR"] = str(_TMP)
os.environ["JOJO_TEST"] = "1"

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import objective as obj  # noqa: E402
import studio_agents as sa  # noqa: E402

# ============================ 1. THE SCOREBOARD ============================
check("the path is exactly the two platforms", obj.ON_PATH == ("youtube", "instagram"),
      obj.ON_PATH)
check("a destination with no name is not the path", obj.off_path("") != "")
check("PLANTED: tiktok is off the path and cannot be counted",
      "not the path" in obj.off_path("TikTok"), obj.off_path("tiktok"))
check("youtube counts", obj.off_path("youtube") == "")
check("instagram counts whatever the surface", obj.off_path("Instagram Reels") == "")

_bets = obj.bets_path()
_bets.parent.mkdir(parents=True, exist_ok=True)
if _bets.exists():
    _bets.unlink()
row = obj.place("foreman", "produce 'Alpha'", 300, "demand note", "run_alpha")
check("a bet is on disk before the fact", _bets.exists() and row["hoped_views"] == 300, row)
_rows = obj.read_bets()
check("the bet reads back with its ref and why",
      len(_rows) == 1 and _rows[0]["ref"] == "run_alpha"
      and _rows[0]["agent"] == "foreman", _rows)
check("PLANTED: a bet is never silently dropped", obj.read_bets() != [])
check("an off-path agent name is clamped, not trusted",
      len(obj.place("x" * 500, "a", 1, "b", "c")["agent"]) == 40)
if _bets.exists():
    _bets.unlink()

_out = obj.outcomes_path()
_out.parent.mkdir(parents=True, exist_ok=True)
_thin = [
    {"video_id": "v1", "platform": "youtube", "surface": "shorts", "views": 40},
    {"video_id": "v2", "platform": "instagram", "surface": "reel", "views": 10},
    {"video_id": "v3", "platform": "tiktok", "surface": "video", "views": 9999},
    {"video_id": "v4", "views": 5},
    "not even a json object",
    {"video_id": "v5", "platform": "youtube", "surface": "long", "views": 60},
]
_out.write_text("\n".join(r if isinstance(r, str) else json.dumps(r)
                          for r in _thin) + "\n", encoding="utf-8")
check("a malformed line is skipped, never fatal", len(obj.read_outcomes()) == 5,
      len(obj.read_outcomes()))
_board = obj.scoreboard()
check("off-path views never enter the scoreboard",
      _board["platforms"]["youtube"]["views"] == 100
      and _board["platforms"]["instagram"]["views"] == 10, _board["platforms"])
check("unattributed rows are counted as a gap, not as a win",
      _board["unattributed"] == 2, _board["unattributed"])
check("median survives one huge outlier", _board["platforms"]["youtube"]["median"] == 50,
      _board["platforms"]["youtube"])
check("surfaces are separated (shorts are not long)",
      _board["surfaces"][("youtube", "shorts")]["views"] == 40
      and _board["surfaces"][("youtube", "long")]["views"] == 60, _board["surfaces"])

_out.write_text("\n".join(json.dumps(r) for r in [
    {"video_id": "a1", "views": 70, "impressions": 400, "ctr": 0.1},
    {"video_id": "a2", "views": 8, "reach": 90},
    {"views": 5, "impressions": 12},
    {"video_id": "a3", "platform": "instagram", "views": 3},
]) + "\n", encoding="utf-8")
_infer = obj.read_outcomes()
_by_id = {str(r.get("video_id")): r for r in _infer}
check("a platform-less YouTube row is attributed from the writer's own fields",
      _by_id["a1"].get("platform") == "youtube"
      and _by_id["a1"].get("platform_inferred") is True, _by_id["a1"])
check("PLANTED: an Instagram-shaped row is never guessed into YouTube",
      _by_id["a2"].get("platform") is None, _by_id["a2"])
check("PLANTED: a row with no video id is not attributed either",
      all(r.get("platform_inferred") is not True for r in _infer if not r.get("video_id")),
      _infer)
check("a stated platform is never overwritten by the inference",
      _by_id["a3"]["platform"] == "instagram"
      and not _by_id["a3"].get("platform_inferred"), _by_id["a3"])
_ib = obj.scoreboard()
check("inferred attribution is counted separately, not blended in",
      _ib["platforms"]["youtube"]["inferred"] == 1
      and _ib["platforms"]["instagram"]["inferred"] == 0, _ib["platforms"])
check("PLANTED: inference alone cannot buy the floor",
      obj.claim(_ib)[0] is False, obj.claim(_ib)[1])
_out.write_text("\n".join(r if isinstance(r, str) else json.dumps(r)
                          for r in _thin) + "\n", encoding="utf-8")

_ok, _why = obj.claim(_board)
check("PLANTED: six uploads cannot authorise a ranking", _ok is False, _why)
check("the refusal says what it needs", "20 needed" in _why and "noise" in _why, _why)
_rank = obj.rank([{"name": "arabic-hooks", "hoped_views": 500},
                  {"name": "long-explainers", "hoped_views": 1200},
                  {"name": "reels-daily", "hoped_views": 900}], _board)
check("order is reported even while unauthorised",
      _rank["order"] == ["long-explainers", "reels-daily", "arabic-hooks"], _rank["order"])
check("PLANTED: no leader is crowned below the floor", _rank["leader"] is None, _rank)
check("the basis is named as a prior, not a result", _rank["basis"] == "stated prior",
      _rank["basis"])
_junk = obj.rank([{"name": "x"}, {"hoped_views": 9}, None, "not a dict"], _board)
check("a candidate with no name is dropped, never ranked as blank",
      _junk["order"] == ["x"] and _junk["bets"] == {"x": 0}, _junk)

_fat = [{"video_id": f"y{i}", "platform": "youtube", "surface": "shorts",
         "views": 100 + i} for i in range(obj.FLOOR)]
_fat += [{"video_id": f"i{i}", "platform": "instagram", "surface": "reel",
          "views": 50 + i} for i in range(obj.FLOOR)]
_out.write_text("\n".join(json.dumps(r) for r in _fat) + "\n", encoding="utf-8")
_board2 = obj.scoreboard()
_ok2, _why2 = obj.claim(_board2)
check("at the floor the same claim turns green", _ok2 is True, _why2)
_rank2 = obj.rank([{"name": "a", "hoped_views": 1}, {"name": "b", "hoped_views": 2}],
                  _board2)
check("measured history now names a leader",
      _rank2["leader"] == "b" and _rank2["basis"] == "measured history", _rank2)

if _bets.exists():
    _bets.unlink()
# Restore a feed that can score the bets below (the fat feed above proved the
# floor flips, this one proves the gap arithmetic).
_out.write_text("\n".join(json.dumps(r) for r in _thin[:2] + [_thin[4]]) + "\n",
                encoding="utf-8")
obj.place("foreman", "produce 'Matched'", 100, "w", "v1")
obj.place("foreman", "produce 'Unmatched'", 200, "w", "no_such_video")
_audit = obj.audit(limit=5)
_by = {a["action"]: a for a in _audit}
check("a scored bet shows its gap", _by["produce 'Matched'"]["realised"] == 40
      and _by["produce 'Matched'"]["gap"] == -60, _by["produce 'Matched'"])
check("PLANTED: an unmeasured bet is pending, never zero",
      _by["produce 'Unmatched'"]["realised"] is None
      and _by["produce 'Unmatched'"]["gap"] is None, _by["produce 'Unmatched'"])
_line = obj.note("scout", "pick 'Beta'", 80, "because demand", "run_beta")
check("note() files the bet and answers in one line",
      "scout bets 80 views" in _line and len(obj.read_bets()) == 3, _line)

# ======================= 2. THE FOREMAN'S DECIDER =========================
fm = sa.ForemanAgent("Foreman", "supervisor", SimpleNamespace(send=lambda *a: None))
check("LINE is a menu of hands, not a hard walk",
      isinstance(fm.LINE, tuple) and "qa" in fm.LINE and "upload" in fm.LINE, fm.LINE)

_mv = fm.next_move({"done": [], "trouble": {}, "budget_left": 1.0, "stop": False})
check("empty shift: the first hand is chosen, not indexed",
      _mv["do"] == "hand" and _mv["name"] == fm.LINE[0], _mv)
_done = list(fm.LINE[:3])
check("the shift continues where its state says",
      fm.next_move({"done": _done})["name"] == fm.LINE[3],
      fm.next_move({"done": _done}))
check("PLANTED: a hurt hand is re-rolled in place, never dodged downstream",
      fm.next_move({"done": ["script"], "trouble": {"voice": 1}})["do"] == "replan"
      and fm.next_move({"done": [], "trouble": {"voice": 1}})["name"] == "script",
      fm.next_move({"done": [], "trouble": {"voice": 1}}))
check("trouble past the limit parks by name instead of looping",
      fm.next_move({"done": ["script"],
                    "trouble": {"voice": fm.REPLAN_LIMIT + 1}})["do"] == "park")
check("PLANTED: a QA verdict never re-rolls",
      fm.next_move({"done": list(fm.LINE[:-2]), "trouble": {"qa": 1}})["do"] == "park",
      fm.next_move({"done": list(fm.LINE[:-2]), "trouble": {"qa": 1}}))
check("spent budget still gives every hand its one honest try",
      fm.next_move({"done": [], "trouble": {}, "budget_left": 0.0})["do"] == "hand")
check("PLANTED: spent budget refuses the re-roll",
      fm.next_move({"done": ["script"], "trouble": {"voice": 1},
                    "budget_left": 0.0})["do"] == "park")
check("an unreadable budget refuses re-rolls, not work",
      fm.next_move({"done": [], "trouble": {}, "budget_left": "nan"})["do"] == "hand"
      and fm.next_move({"done": ["script"], "trouble": {"voice": 1},
                        "budget_left": None})["do"] == "park")
_fin = fm.next_move({"done": list(fm.LINE)})
check("a closed line stops AND says it closed",
      _fin["do"] == "stop" and _fin.get("complete") is True, _fin)
check("PLANTED: 'stop' alone is never proof the line closed",
      fm.next_move({"stop": True}).get("complete") is not True)
check("the owner's stop outranks every pending hand",
      fm.next_move({"done": [], "trouble": {"voice": 1}, "stop": True})["do"] == "stop")
check("garbage in, a decision out: next_move cannot raise",
      fm.next_move(None)["do"] in ("hand", "replan", "park", "stop")
      and fm.next_move({"done": "not-a-list"})["do"] in ("hand", "stop"))

sys.modules["error_budget"] = SimpleNamespace(
    budget_status=lambda: {"budget_remaining_pct": 40.0})
check("the foreman reads the machine's own allowance", fm.error_budget_left() == 0.4)
sys.modules["error_budget"] = SimpleNamespace(
    budget_status=lambda: {"budget_remaining_pct": 900.0})
check("PLANTED: a printed 900% cannot mint retries", fm.error_budget_left() == 1.0)
sys.modules["error_budget"] = SimpleNamespace(budget_status=lambda: {})
check("a ledger with no number reads as unspent, not spent",
      fm.error_budget_left() == 1.0)


def _boom_budget():
    raise RuntimeError("ledger gone")


sys.modules["error_budget"] = SimpleNamespace(budget_status=_boom_budget)
check("a ledger that cannot be read never stops the crew", fm.error_budget_left() == 1.0)


# ==================== 3. THE SHIFT THE FOREMAN RUNS =======================
class Hand:
    """A crew hand with a scripted record. `raise` plants an exception;
    `sets` mutates the shared context the way a real artifact would."""

    def __init__(self, name, script=None):
        self.name = name
        self.script = list(script or [])
        self.calls = 0

    def execute(self, ctx):
        self.calls += 1
        if not self.script:
            return {"ok": True, "notes": [f"{self.name} done"]}
        item = self.script.pop(0)
        if item == "raise":
            raise RuntimeError("planted explode in the hand")
        if item.get("sets"):
            ctx.update(item["sets"])
        return item


def run_shift(hands, ctx=None, budget=1.0, move_limit=None, said=None):
    """Run execute_produce against a hermetic crew; returns (result, crew)."""
    crew = {name: (hands.get(name) or Hand(name)) for name in fm.LINE}
    _ctx = {"topic": "How to save your first 10k", "niche": "Finance",
            "hoped_views": 700, "bet_why": "short-form finance hooks held 90%"}
    _ctx.update(ctx or {})
    _taught, _journaled = [], []
    sa.teach = lambda agent, lesson, *a, **k: _taught.append((agent, lesson))
    sa.journal = lambda agent, task, ok, detail="": _journaled.append(
        (agent, task, ok, detail))
    fm.error_budget_left = lambda: budget
    _said = [] if said is None else said
    _bus = SimpleNamespace(send=lambda *a: _said.append(a))
    fm.bus = _bus
    _limit = fm.MOVE_LIMIT
    if move_limit:
        fm.MOVE_LIMIT = move_limit
    # main/script_ai are stubbed so the shift never imports the live pipeline.
    _saved = {k: sys.modules.get(k) for k in ("main", "script_ai")}
    sys.modules["main"] = SimpleNamespace(
        sanitize_filename=lambda t: "saved_first_10k", get_timestamp=lambda: "20261215")
    sys.modules["script_ai"] = SimpleNamespace(set_run=lambda rid: None)
    try:
        out = fm.execute_produce(crew, _ctx)
    finally:
        fm.MOVE_LIMIT = _limit
        for k, v in _saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    out["_taught"] = _taught
    out["_journaled"] = _journaled
    out["_ctx"] = _ctx
    return out, crew


def clean_hands(extra=None):
    _h = {n: Hand(n) for n in fm.LINE}
    _h["merge"] = Hand("merge", [{"ok": True, "sets": {"final_path": "C:/out/vid.mp4"},
                                 "notes": ["merged"]}])
    for k, v in (extra or {}).items():
        _h[k] = Hand(k, v)
    return _h


if obj.bets_path().exists():
    obj.bets_path().unlink()
_said = []
_res, _crew = run_shift(clean_hands(), said=_said)
check("a clean shift ships and names the artifact",
      _res["ok"] is True and _res["output"] == "C:/out/vid.mp4"
      and _res["stage"] == "done", _res)
check("every hand ran exactly once on a clean night",
      all(_crew[n].calls == 1 for n in fm.LINE), {n: _crew[n].calls for n in fm.LINE})
_bets_now = obj.read_bets()
check("PLANTED: the bet is filed BEFORE the hands, and points at the run",
      len(_bets_now) == 1 and _bets_now[0]["agent"] == "foreman"
      and _bets_now[0]["hoped_views"] == 700
      and _bets_now[0]["ref"] == _res["_ctx"]["run_id"], _bets_now)
check("the run id tags the cloud spend", _res["_ctx"]["run_id"].startswith("saved_first")
      or _res["_ctx"]["run_id"] == "crewrun", _res["_ctx"]["run_id"])
check("the plan is on the bus for the owner to read after",
      any(m[2] == "plan" and "bets 700 views" in m[3] for m in _said), _said[:2])
check("the shift says what it bet on before it spends",
      _said and _said[0][2] == "directive" and "hands execute" in _said[0][3],
      _said[:1])

_res, _crew = run_shift(clean_hands({"voice": [
    {"ok": False, "notes": ["voice failed (tts timeout)"]}, {"ok": True}]}))
check("a transient failure is attempted again and the shift ships",
      _res["ok"] is True and _crew["voice"].calls == 2, _res)
check("fixing itself is taught under the hand's own name",
      ("voice", "fixed myself: second attempt landed") in _res["_taught"], _res["_taught"])
_res, _crew = run_shift(clean_hands({"script": [
    {"ok": False, "notes": ["hook is flat, cut it shorter"]}]}))
check("a quality verdict parks the video by name",
      _res["ok"] is False and _res["stage"] == "script"
      and "parked" in _res["notes"][0], _res)
check("PLANTED: a re-judged draft is still a weak draft (script ran once)",
      _crew["script"].calls == 1, _crew["script"].calls)
_res, _crew = run_shift(clean_hands({"clips": [
    {"ok": False, "notes": ["failed (asset missing)"]} for _ in range(4)]}))
check("repeated transient trouble parks after the limit, not forever",
      _res["ok"] is False and _res["stage"] == "clips"
      and _crew["clips"].calls == 1 + fm.REPLAN_LIMIT, _crew["clips"].calls)
_res, _crew = run_shift(clean_hands({"qa": [
    {"ok": False, "notes": ["retention risk: no payoff"]}]}))
check("PLANTED: QA's no is final on the first pass",
      _crew["qa"].calls == 1 and _res["stage"] == "qa", _crew["qa"].calls)
_res, _crew = run_shift(clean_hands({"upload": [
    {"ok": False, "notes": ["upload refused (quota)"]}]}))
check("a refused upload costs the night, not the video",
      _res["ok"] is True and _res["stage"] == "done"
      and _crew["upload"].calls == 1, _res)
_res, _crew = run_shift(clean_hands({"render": ["raise", {"ok": True}]}))
check("a hand that explodes is retried, then the line closes",
      _res["ok"] is True and _crew["render"].calls == 2, _res)
_res, _crew = run_shift(clean_hands({"render": ["raise"] * 4}))
check("PLANTED: an exploding hand gets the same allowance as a reported one",
      _res["ok"] is False and _res["stage"] == "render"
      and _crew["render"].calls == 1 + fm.REPLAN_LIMIT, _crew["render"].calls)
_res, _crew = run_shift({})
check("PLANTED: an empty crew is never a pass",
      _res["ok"] is False and "no file" in _res["notes"][0], _res)
_res, _crew = run_shift(clean_hands(), budget=0.0)
check("a spent budget still walks the whole line once",
      _res["ok"] is True and all(_crew[n].calls == 1 for n in fm.LINE), _res)
_res, _crew = run_shift(clean_hands({"sound": [
    {"ok": False, "notes": ["failed (bed missing)"]}, {"ok": True}]}), budget=0.0)
check("PLANTED: a spent budget refuses the second try and parks honestly",
      _res["ok"] is False and _crew["sound"].calls == 1
      and _res["stage"] == "sound", _crew["sound"].calls)
_stop = threading.Event()
_stop.set()
_res, _crew = run_shift(clean_hands(), ctx={"stop_event": _stop})
check("the owner's stop button ends the shift before the hands",
      _res["ok"] is False and _res["stage"] == "foreman"
      and all(_crew[n].calls == 0 for n in fm.LINE), _res)
_note_fails = [{"ok": False, "notes": ["failed (bed missing)"]} for _ in range(4)]
_raising = ["raise" for _ in range(4)]
_res, _crew = run_shift(clean_hands({"sound": list(_note_fails)}))
_calls_note = _crew["sound"].calls
_res2, _crew2 = run_shift(clean_hands({"sound": _raising}))
check("PLANTED: an exception and a reported failure spend the same allowance",
      _calls_note == _crew2["sound"].calls == 1 + fm.REPLAN_LIMIT,
      f"notes={_calls_note} raises={_crew2['sound'].calls}")
check("both park with the hand's name on them",
      _res["stage"] == _res2["stage"] == "sound"
      and _res["ok"] is False and _res2["ok"] is False, (_res["stage"], _res2["stage"]))
_res, _crew = run_shift(clean_hands(), move_limit=2)
check("PLANTED: the move cap stops the loop and admits it stopped",
      _res["ok"] is False and "move budget spent" in _res["notes"][0]
      and "stopped before the line closed" in _res["notes"][0], _res)
_res, _ = run_shift(clean_hands(), ctx={"topic": "   "})
check("no topic ordered is not a failed production run",
      _res["ok"] is False and _res["stage"] == "foreman"
      and "no topic" in _res["notes"][0].lower(), _res)
# The fallback run_id when main cannot be imported, proved by planting it.
sys.modules["main"] = SimpleNamespace()
_safer = fm.error_budget_left
fm.error_budget_left = lambda: 1.0
_out2 = fm.execute_produce({n: Hand(n) for n in fm.LINE}, {"topic": "Fallback"})
fm.error_budget_left = _safer
check("an unbuildable run id falls back, the shift never dies",
      _out2.get("ok") is False and _out2.get("stage") != "foreman", _out2)
del sys.modules["main"]

# The scoreboard is an obligation, not a decoration: a missing module must not
# take the shift with it.
_obj_saved = sys.modules.get("objective")
sys.modules["objective"] = None
_res, _crew = run_shift(clean_hands())
check("PLANTED: a missing scoreboard says so and still runs the line",
      _res["ok"] is True, _res)
sys.modules["objective"] = _obj_saved

# ======================= 5. THE OWNER'S READ-AFTER DOOR ====================
if _bets.exists():
    _bets.unlink()
_out.write_text("\n".join(json.dumps(r) for r in [
    {"video_id": "v1", "platform": "youtube", "surface": "shorts", "views": 40},
    {"video_id": "v2", "platform": "instagram", "surface": "reel", "views": 900},
]) + "\n", encoding="utf-8")
obj.place("foreman", "produce 'Overcalled'", 500, "w", "v1")
obj.place("foreman", "produce 'Underrated'", 10, "w", "v2")
obj.place("foreman", "produce 'Unmeasured'", 20, "w", "v_missing")
_page = obj.report()
check("the report names the two platforms and their totals",
      "40 views" in _page and "900 views" in _page, _page[:260])
check("an unattributed row is reported as a debt, not a win",
      "no platform" in _page, _page)
check("the honesty fence speaks for itself", "claim: REFUSED" in _page, _page)
check("a missed bet is called a miss, not rounded up to a hit",
      "miss" in _page and "bet    500" in _page.replace("\r", ""), _page)
check("a beaten bet is called a hit", "hit" in _page)
check("PLANTED: an unmeasured bet reads pending, never zero", "pending" in _page)
if _bets.exists():
    _bets.unlink()
check("an empty ledger prints a page, not a crash",
      "no bets filed yet" in obj.report())

# ================= 6. THE HAND THAT LEAVES THE BOX ========================
_up_journal = []
sa.journal = lambda agent, task, ok, detail="": _up_journal.append(
    (agent, task, ok, detail))
_up = sa.UploadAgent("Upload", "ship-out", SimpleNamespace(send=lambda *a: None))
_up.own_mistake = lambda *a, **k: None
_said = []
_up.say = lambda *a: _said.append(a)
_r = _up.execute({"final_path": "C:/out/vid.mp4", "title": "A Real Honest Title",
                  "upload": True, "destination": "TikTok"})
check("PLANTED: an off-path destination is refused by the upload hand",
      _r["ok"] is False and "not the path" in _r["notes"][0], _r)
check("the refusal is on the crew ledger, not just on the bus",
      any(j[0] == "upload" and "TikTok" in j[1] for j in _up_journal), _up_journal)
_up_journal.clear()
_r = _up.execute({"final_path": "C:/out/vid.mp4", "title": "A Real Honest Title",
                  "upload": False, "destination": "instagram"})
check("an on-path destination is never refused", "not the path" not in _r["notes"][0],
      _r)
check("PLANTED: an allowed order leaves no refusal in the ledger",
      not _up_journal, _up_journal)
_r = _up.execute({"final_path": "C:/out/vid.mp4", "title": "A Real Honest Title",
                  "upload": False})
check("no destination named is the ordinary YouTube night, not a refusal",
      "not the path" not in _r["notes"][0], _r)
check("PLANTED: a YouTube-only order posts no reel",
      not any("Reels:" in n for n in _r["notes"]), _r)

# Measured 2026-12-15 06:00: the hand above parked into output/.parked/crew.json
# -- the owner's real pile -- while this suite already ran under JOJO_STATE_DIR,
# and the morning sweep and --retry-parked read a video that never existed.
# Reaching that branch used to depend on the owner's credentials working, which
# a test may neither decide nor spend, so the failure is planted here: the login
# door is made to raise the exact error of that night, and no request can leave
# the box. The record must land where the sandbox points and nowhere else.
import upload_engine as _ueP  # noqa: E402

_old_auth = _ueP.get_authenticated_service
try:
    def _login_down(*a, **k):
        raise RuntimeError("YouTube login or additional permissions required; "
                           "use Connect YouTube explicitly.")
    _ueP.get_authenticated_service = _login_down
    _up_journal.clear()
    _parked = _up.execute({"final_path": "C:/out/vid.mp4",
                           "title": "A Real Honest Title", "upload": True})
finally:
    _ueP.get_authenticated_service = _old_auth
check("PLANTED: a refused upload is called a failure, not a silence",
      _parked["ok"] is False and "Upload failed honestly" in _parked["notes"][0],
      _parked)
_sbx_park = Path(os.environ["JOJO_STATE_DIR"]) / ".parked" / "crew.json"
_rec = None
if _sbx_park.exists():
    _rec = json.loads(_sbx_park.read_text(encoding="utf-8"))
check("PLANTED: a parked hand writes where the sandbox points",
      _rec is not None and _rec["file"] == "C:/out/vid.mp4"
      and "login" in _rec["error"].lower(), _sbx_park)
check("and the owner's pile never sees a test's video",
      not list((Path("output") / ".parked").glob("crew*")),
      [p.name for p in (Path("output") / ".parked").glob("crew*")])
# The same call stamps the ship record. If it stamped the owner's, every reader
# of --retry-parked, the health card and ship_exit_code would believe a test's
# fake file was his last delivery.
_ship_repo = Path("output") / ".last_ship.json"
_ship_rec = json.loads(_ship_repo.read_text(encoding="utf-8")
                       ) if _ship_repo.exists() else {}
check("PLANTED: a test's park never restamps the owner's last ship",
      str(_ship_rec.get("park", "")).find(str(_TMP)) < 0, _ship_rec)

# ================= 7. THE SECOND PLATFORM IN THE CREW ======================
# Measured 2026-12-15: `grep -n reels studio_agents.py` was empty, so the crew
# that "ships it to the world" shipped half a world. These checks hold the
# Upload hand to both platforms, and hold the queue to its reason.
_reel_calls = []
_reel_line = ["queued: Instagram authorization was rejected"]
sys.modules["main"] = SimpleNamespace()
sys.modules["reels_engine"] = SimpleNamespace(
    auto_post=lambda path, reels_url="", log=None: (
        _reel_calls.append((path, reels_url)) or _reel_line[0]))
_up_journal.clear()
check("a hand with no reels order stays silent",
      _up.reels_leg({"final_path": "C:/out/vid.mp4"}, "C:/out/vid.mp4") == ""
      and _reel_calls == [], _reel_calls)
check("PLANTED: no file means no Instagram call",
      _up.reels_leg({"reels_upload": True}, "") == "" and _reel_calls == [])
_line = _up.reels_leg({"reels_upload": True, "reels_url": "https://cdn/x.mp4"},
                      "C:/out/vid.mp4")
check("the reel goes through the one owner with the link it was given",
      _line.startswith("queued:") and _reel_calls == [("C:/out/vid.mp4",
                                                      "https://cdn/x.mp4")],
      (_line, _reel_calls))
check("the whole crew hears what happened to the reel",
      any("reels: queued:" in str(a) for a in _said), _said[-2:])
check("the reel attempt is on the crew ledger, with its refusal",
      any(j[0] == "upload" and j[2] is False and "rejected" in j[3]
          for j in _up_journal), _up_journal)
_ctx = {"reels_upload": True, "reels_url": ""}
_up.reels_leg(_ctx, "C:/out/vid.mp4")
_before = len(_reel_calls)
check("a re-rolled hand never posts the same reel twice",
      _up.reels_leg(_ctx, "C:/out/vid.mp4").startswith("queued:")
      and len(_reel_calls) == _before, _reel_calls)


def _angry_reel(path, reels_url="", log=None):
    raise RuntimeError("planted reels explosion")


sys.modules["reels_engine"] = SimpleNamespace(auto_post=_angry_reel)
try:
    _crash = _up.reels_leg({"reels_upload": True}, "C:/out/vid.mp4")
except Exception as _eC:  # noqa: BLE001
    _crash = f"ESCAPED: {_eC}"
check("a crashing Instagram leg cannot crash the hand",
      _crash.startswith("failed: planted reels explosion"), _crash)

sys.modules["reels_engine"] = SimpleNamespace(
    auto_post=lambda path, reels_url="", log=None: (
        _reel_calls.append((path, reels_url)) or _reel_line[0]))
_r = _up.execute({"final_path": "C:/out/vid.mp4", "title": "A Real Honest Title",
                  "upload": False, "reels_upload": True})
check("a local-only order still posts the reel it was told to",
      _r["ok"] and any(n.startswith("Reels: queued:") for n in _r["notes"]), _r)
sys.modules["upload_engine"] = SimpleNamespace(
    get_authenticated_service=lambda: object(),
    upload_video=lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("planted quota wall")))
_r = _up.execute({"final_path": "C:/out/vid.mp4", "title": "A Real Honest Title",
                  "upload": True, "reels_upload": True})
check("YouTube refusing does not cost Instagram its attempt",
      _r["ok"] is False and any(n.startswith("Reels: queued:") for n in _r["notes"]),
      _r)

# Wiring proof (static, labelled as such): the door the owner reads after must
# exist in the shipped CLI, or the audit trail is a function nobody can call.
_msrc = (BASE / "main.py").read_text(encoding="utf-8")
check("main.py exposes --audit and prints the scoreboard, not an approval prompt",
      '"--audit"' in _msrc and "args.audit" in _msrc and "_objA.report()" in _msrc,
      "cli wiring")
_csrc = (BASE / "controller_qt.py").read_text(encoding="utf-8")
_qsrc = (BASE / "app_qt.py").read_text(encoding="utf-8")
_tsrc = (BASE / "app.py").read_text(encoding="utf-8")
_ssrc = (BASE / "studio_agents.py").read_text(encoding="utf-8")
# Measured 2026-12-17: main.py shipped the reels import twice (once per batch
# lane) and never once in the unattended ship shift. The lanes now share
# `_reel_leg`, so the proof is one import plus a call in each shipping half --
# counting imports alone would pass a main.py that never posts.
check("every half of JOJO calls the one reels owner",
      _csrc.count("from reels_engine import auto_post") == 1
      and _tsrc.count("from reels_engine import auto_post") == 1
      and _ssrc.count("from reels_engine import auto_post") == 2
      and _msrc.count("from reels_engine import auto_post") == 1
      and len([l for l in _msrc.splitlines() if "_reel_leg(" in l]) == 6, "wiring")
check("PLANTED: a film whose YouTube row only QUEUED still reaches Instagram",
      '_reelQ = _reel_leg(str(final_output))' in _msrc
      and '_outQ["reels"] = _reelQ' in _msrc
      and 'if _ship_row_pending(_qrow):' in _msrc,
      "the burst-capped half of the order used to air on no platform at all")
_qcode = [l.strip() for l in _csrc.splitlines() if not l.strip().startswith("#")]
check("PLANTED: the Qt app's dead two-argument queue call stays dead",
      not any(l.startswith("queue_for_reels(video_path, cfg)") for l in _qcode),
      "old bug")
check("the Qt 'Post now' button does real work, not a crew roll call",
      "_post_reel_work" in _qsrc and 'crew_action("reels")' not in _qsrc,
      "cli wiring")
check("the crew CLI carries the reels order into the foreman's context",
      '"--reels"' in _ssrc and '"reels_upload": _a.reels' in _ssrc
      and "reels=_a.reels" in _ssrc, "cli wiring")
check("main.py's series path reads the reels switch off the series file",
      'reels_upload=bool(cfg.get("reels_upload", False))' in _msrc, "cli wiring")

# ============ 8. THE SHIFT THAT KEEPS GOING UNTIL ONE IS PUBLIC =============
# Measured 2026-12-15: three autopilot shifts died at a door on their FIRST
# topic and each one simply ended the night -- nothing published, while the
# scout's own shelf still held picks the machine never tried. This runs the real
# launcher.ship_one source against stubbed hands (no quota, no render, no
# network) and holds the shift to the one objective: keep picking after a park,
# stop the instant one is public, and never re-render a file that already exists.
import ast as _astS  # noqa: E402
import contextlib as _clS  # noqa: E402

_lsrc = (BASE / "launcher.py").read_text(encoding="utf-8")
_treeS = _astS.parse(_lsrc)
_wantF = {"ship_one", "_ship_state", "_autopilot_pick", "_audit",
          "_researchable",
          # ship_one's source lane trims a vendor refusal to the fault before it
          # files the row (launcher._short_reason). Compiled with the shift, or
          # the sandbox runs a loop the product does not have: measured
          # 2026-12-17, every check under here died on
          # "name '_short_reason' is not defined" and the audit list came back
          # empty, which the tail of this suite then read as IndexError.
          "_short_reason"}
_wantC = {"SHIP_ATTEMPTS", "SHIP_SHIFT_S", "SHIP_EVIDENCE_MIN"}
_defs = [n for n in _treeS.body
         if (isinstance(n, _astS.FunctionDef) and n.name in _wantF)
         or (isinstance(n, _astS.Assign)
             and getattr(n.targets[0], "id", "") in _wantC)]
check("the shift loop is real code, not a promise in a comment",
      len(_defs) == len(_wantF) + len(_wantC),
      sorted(getattr(d, "name", "?") for d in _defs))
_CLK = [0.0]
_ns = {"_time": SimpleNamespace(monotonic=lambda: _CLK[0])}
exec(compile(_astS.Module(body=_defs, type_ignores=[]), "launcher.py", "exec"),
     _ns)


@_clS.contextmanager
def _shift(topics, outcomes, states, step_s=0.0, usable=None, holds=None,
           watches=None):
    """Ship_one over stubbed hands. `outcomes[i]` is what the crew returns for
    the i-th attempt and `states[i]` what the channel record says afterwards.
    `usable[i]` is how many excerpts the pages offer for the i-th pick and
    `holds[i]` asks the scout to HOLD on it, which is what the shift has to
    survive instead of ending on it. `watches[i]` is what the source lane says
    about the i-th pick; the default is a shelf that carries no address at all.
    Stubbed on purpose: a test that dialed YouTube would be a test that only
    passes on a machine that happens to be allowed to."""
    _tries, _picks, _rows, _audit_rows = [], [], [], []
    _ls = {"status": "", "park": "", "video_id": ""}

    def _rwc(topic, niche, voice, fast, upload):
        _tries.append(topic)
        _CLK[0] += step_s
        _ls.clear()
        _ls.update(states[len(_tries) - 1] or {})
        return dict(outcomes[len(_tries) - 1])

    class _Fm:
        def wake_one(self, crew, who, ctx, why):
            _i = len(_picks)
            _picks.append(1)
            ctx["topic"] = topics[_i] if _i < len(topics) else ""
            ctx["niche"] = "Finance"
            if holds and _i < len(holds) and holds[_i]:
                ctx["verdict"] = "HOLD"
                ctx["demand_why"] = "planted: channel data older than a day"
            return {"ok": bool(ctx.get("topic"))}

    def _gather(topic, niche="", **kw):
        _i = len(_picks) - 1
        _u = int((usable[_i] if usable and _i < len(usable) else 6))
        # Named after the pick it was gathered for, because the pre-check now
        # asks whether the corpus is ABOUT the topic, not merely whether it is
        # long. "offtopic" in the pick's name is the planted drought: usable
        # sentences about somebody else.
        _sbj = ("German film actors" if "offtopic" in str(topic).lower()
                else topic)
        return {"facts": ([{"text": f"usable sentence about {_sbj}"}] * _u
                          + [{"text": "Login"}] * max(0, 6 - _u)),
                "engine": "test-lane", "why": "", "cached": False}

    _wI = [0]

    def _watch_i(topic, niche, sources=None, **kw):
        _i = _wI[0]
        _wI[0] += 1
        _w = (watches[_i] if watches and _i < len(watches)
              else {"status": "unwatched", "candidates": 0,
                    "reason": "planted: this shelf carries no address"})
        return dict(_w)

    mods = {
        "source_watch": SimpleNamespace(
            watch_for_pick=_watch_i,
            set_active=lambda *a, **k: {},
            summary_line=lambda *a, **k: "planted: watched a 40s source"),
        "studio_agents": SimpleNamespace(
            build_crew=lambda **kw: ({"foreman": _Fm(), "scout": object()},
                                     None),
            run_with_crew=_rwc),
        "main": SimpleNamespace(
            LAST_SHIP=_ls, sweep_ships=lambda **kw: None,
            _gap_usable=lambda f: str((f or {}).get("text") or "")
            .startswith("usable"),
            # The real law lives beside the gap laws in main.py and is proven
            # there, against the film corpus that measured this hole; here it is
            # the same question in one line: does the sentence name the subject.
            _on_topic=lambda f, t: str(t or "").lower()
            in str((f or {}).get("text") or "").lower(),
            # The subject law lives in main.py next to the gap laws and is
            # proven there against the real corpus. Here it is the same
            # question: does the headline name a thing a lookup can answer for?
            headline_subjects=lambda t: [
                w for w in "".join(c if c.isalnum() else " "
                                   for c in str(t or "").lower()).split()
                if len(w) > 3 and w not in ("make", "money", "online", "this",
                                            "that", "with", "your", "have",
                                            "from")][:3]),

        "research_engine": SimpleNamespace(gather=_gather),
        "health": SimpleNamespace(stamp=lambda *a: None),
        "storyboard_review": SimpleNamespace(
            note=lambda agent, decision, why, topic="": _audit_rows.append(
                (decision, str(topic)[:40], str(why)[:160]) or True),
            _decisions_path=lambda: Path(_TMP) / ".decisions.jsonl"),
        "director": SimpleNamespace(
            issue=lambda: {},
            # The shift's own anti-spin: a pick the door refused is stamped so
            # the SAME shift stops being offered it, and the stamp says hold --
            # never delivered, never an issue the day has to remember.
            mark_served=lambda topic, delivered=False, video_id="",
                              hold=False: _audit_rows.append(
                ("hold-stamped", str(topic)[:40],
                 f"hold={bool(hold)} delivered={bool(delivered)}") or True)),
    }
    _saved = {k: sys.modules.get(k) for k in mods}
    sys.modules.update(mods)
    try:
        yield _ns["ship_one"](), _tries, _audit_rows
    finally:
        for _k, _v in _saved.items():
            if _v is None:
                sys.modules.pop(_k, None)
            else:
                sys.modules[_k] = _v


import io as _ioS  # noqa: E402


def _quiet(fn, *a, **kw):
    with _clS.redirect_stdout(_ioS.StringIO()):
        return fn(*a, **kw)


_NS_FAIL = {"output": None, "verdict": "failed"}
_park = [{"status": "parked_script"}, {"status": "parked_script"},
         {"status": "parked_script"}]
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta", "Gamma"], [_NS_FAIL] * 3, _park) as \
            (_rA, _tA, _aA):
        pass
check("PLANTED: a door that stops the video sends the shift to the next topic",
      _tA == ["Alpha", "Beta", "Gamma"], _tA)
# The trail is a ledger, not a script: the source lane writes its own honest rows
# beside the re-plans, so the law is "one re-plan per pick the crew was given",
# not "nothing else was ever written".
check("every re-plan is written to the trail he reads afterwards",
      [d for d, *_ in _aA if d == "replan"] == ["replan"] * len(_tA)
      and len(_tA) == 3, _aA)
check("the shift is bounded by a cap, not by patience",
      len(_tA) <= _ns["SHIP_ATTEMPTS"], f"{len(_tA)} of {_ns['SHIP_ATTEMPTS']}")

with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta", "Gamma"],
                [_NS_FAIL, _NS_FAIL, {"output": "C:/v.mp4", "verdict": "ship"}],
                [{"status": "parked_script"}, {"status": "parked_script"},
                 {"status": "shipped", "video_id": "vid-9"}]) as (_rB, _tB, _aB):
        pass
check("the third topic ships and the night ends public, not parked",
      _rB.get("verdict") == "ship" and _rB.get("attempts") == 3, _rB)
check("PLANTED: a published video closes the shift on the spot",
      _tB == ["Alpha", "Beta", "Gamma"] and _aB[-1][0] == "published", _aB)

with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta"],
                [{"output": "C:/v.mp4", "verdict": "failed"}, _NS_FAIL],
                [{"status": "parked", "park": "C:/p.json"}, None]) as \
            (_rC, _tC, _aC):
        pass
check("PLANTED: a finished file is left to --retry-parked, never re-rendered",
      _tC == ["Alpha"] and _aC[-1][0] == "held-for-retry", (_tC, _aC))

# Measured 2026-12-18 00:12: the ship state read "queued", and this same branch
# printed "AUTOPILOT: public" and filed decision="published" for a film whose
# YouTube leg the 09:00 door had not touched. An order is not a publish, and a
# trail that books one as the other is how a channel ends up with videos nobody
# watched and a night that reads as productive.
with _clS.redirect_stdout(_bufD := _ioS.StringIO()):
    with _shift(["Alpha"], [{"output": "C:/v.mp4", "verdict": "ship"}],
                [{"status": "queued"}]) as (_rD, _tD, _aD):
        pass
check("an order waiting at the door is filed as ordered, never as published",
      _aD[-1][0] == "ordered", _aD)
check("and the console says out loud that it is not public yet",
      "ordered, not yet public" in _bufD.getvalue(),
      _bufD.getvalue()[-160:])
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha"], [{"output": "C:/v.mp4", "verdict": "ship"}],
                [{"status": "shipped", "video_id": "vid-1"}]) as \
            (_rE, _tE, _aE):
        pass
check("PLANTED: a video that really went out is still filed published",
      _aE[-1][0] == "published", _aE)


def _hold_shift():
    _tries = []

    class _FmH:
        def wake_one(self, crew, who, ctx, why):
            ctx["topic"] = "Alpha"
            ctx["verdict"] = "HOLD"
            return {"ok": True}
    saved = dict(sys.modules)
    sys.modules["studio_agents"] = SimpleNamespace(
        build_crew=lambda **kw: ({"foreman": _FmH(), "scout": object()}, None),
        run_with_crew=lambda *a, **k: _tries.append(a) or _NS_FAIL)
    try:
        with _clS.redirect_stdout(_ioS.StringIO()):
            return _ns["ship_one"](), _tries
    finally:
        sys.modules.clear()
        sys.modules.update(saved)

_rE, _tE = _quiet(_hold_shift)
check("a HOLD on the data is not a failed topic: no crew run at all",
      _rE.get("verdict", "").startswith("HOLD") and _tE == [], (_rE, _tE))

# Measured 2026-12-16 (shift 7): the shift died on the third pick's HOLD after
# two picks had gone to the crew, and a pick costs about two seconds. A hold is
# one dish being off the menu, not the kitchen closing.
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta"], [_NS_FAIL], [{"status": "parked_script"}],
                holds=[True, False]) as (_rG, _tG, _aG):
        pass
check("PLANTED: a held pick asks the scout again instead of ending the shift",
      _tG == ["Beta"] and [d for d, *_ in _aG
                           if d in ("hold", "hold-stamped", "replan",
                                    "published")]
      == ["hold", "hold-stamped", "replan"], (_tG, _aG))
check("the hold is stamped against the pick that held, as a hold and not a service",
      [r[1:] for r in _aG if r[0] == "hold-stamped"]
      == [("Alpha", "hold=True delivered=False")], _aG)

# A HOLD does not file the topic as served -- by law, it was never delivered --
# so the chooser hands the same row back. Measured 2026-12-16 01:40: the shift
# reported three held picks and had tried one. The repeats are now written down,
# and the verdict says one pick instead of implying three topics failed.
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Alpha", "Alpha"], [_NS_FAIL] * 3, _park,
                holds=[True, True, True]) as (_rK, _tK, _aK):
        pass
check("the shift counts the pick it was handed twice as a repeat",
      [d for d, *_ in _aK].count("repeat-pick") == 2, _aK)
check("and the HOLD verdict names one pick, not three",
      _rK.get("verdict", "").startswith("HOLD (one pick held 3 times"),
      _rK)

# The other half of the same night: a pick whose research lane answers nothing
# cannot become a script, and the writer says so in its own refusal words. That
# is the one floor the parked pile supports -- topics that parked with 11/12 and
# 12/12 usable excerpts prove a higher bar would block shippable work.
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta", "Gamma"], [_NS_FAIL, _NS_FAIL],
                [{"status": "parked_script"}, {"status": "parked_script"}],
                usable=[0, 6, 6]) as (_rH, _tH, _aH):
        pass
check("PLANTED: a pick with nothing to cite never wakes the crew",
      _tH == ["Beta", "Gamma"] and _aH[0][0] == "no-evidence", (_tH, _aH))
check("and the pick that found no evidence is written with its numbers",
      "0/6" in str(_aH[0][2]), _aH[0])
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha"], [_NS_FAIL], [{"status": "parked_script"}],
                usable=[1]) as (_rI, _tI, _aI):
        pass
check("a thin shelf is not an empty one: one excerpt still wakes the crew",
      _tI == ["Alpha"] and not any(d == "no-evidence" for d, *_ in _aI),
      (_tI, _aI))

# The same night's other lie, and the one the count could not see: the money
# pick had nine usable excerpts and every one of them was a German film
# biography scraped in by a broken anchor law. 9/12 "usable" read as research,
# the crew rolled, and the pick was spent. Relevance to the subject is the floor
# these numbers do support -- a shelf of true sentences about the wrong thing
# cannot become this video.
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["offtopic Alpha", "Beta", "Gamma"], [_NS_FAIL] * 3, _park,
                usable=[9, 6, 6]) as (_rJ, _tJ, _aJ):
        pass
check("PLANTED: sentences about somebody else are not evidence for this topic",
      _tJ == ["Beta", "Gamma"] and _aJ[0][0] == "no-evidence", (_tJ, _aJ))
check("and the refusal says how many excerpts were usable but elsewhere",
      "0/9" in str(_aJ[0][2]), _aJ[0])

_CLK[0] = 0.0
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta", "Gamma"], [_NS_FAIL] * 3, _park,
                step_s=_ns["SHIP_SHIFT_S"] + 1) as (_rF, _tF, _aF):
        pass
check("PLANTED: the wall clock stops the shift before it runs the schedule over",
      len(_tF) == 1 and _aF[-1][0] == "shift-spent", (len(_tF), _aF))

# ---- the 2026-12-17 stall: a blind source shelf ate an entire shift ----
# Three picks, each refused by the watch lane with "no viral row for this niche
# had a video address", and the crew never woke once. The night produced no
# script, no file, and a result of {'verdict': 'no directive'}. Refusing to write
# from an address that failed to OPEN is the law (a neighbour usually opens);
# spending the shift hunting for an address the shelf does not contain is not,
# because the shelf is the same shelf on the next pick and the next night.
_CLK[0] = 0.0
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta", "Gamma"], [_NS_FAIL] * 3, _park) as \
            (_rM, _tM, _aM):
        pass
check("PLANTED: a shelf with no address never starves the shift of a writer",
      _tM[:1] == ["Alpha"], (_tM, _aM))
check("and the night is filed as shipped-unwatched, not as silence",
      any(d == "ship-unwatched" for d, *_ in _aM)
      and any(d == "watch-lane-dark" for d, *_ in _aM), _aM)

# The opposite case keeps its retry law: the row HAD an address, the fetch
# refused it, and the next viral row is a real second chance.
_OKW = {"output": "/x/final.mp4", "verdict": "fix"}
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta", "Gamma"], [_OKW] * 3,
                [{"status": "shipped", "video_id": "PLANTED2"}] * 3,
                watches=[{"status": "unwatched", "candidates": 2,
                          "vid": "aaa", "reason": "planted: fetch refused"},
                         {"status": "watched", "candidates": 2, "vid": "bbb",
                          "url": "https://youtu.be/bbb"}]) as (_rN, _tN, _aN):
        pass
check("PLANTED: an address that refused the fetch costs a pick, not the night",
      _tN == ["Beta"] and _aN[0][0] == "source-unwatched", (_tN, _aN))
check("...and the shift stops on the pick whose source it watched",
      _aN[-1][0] == "published", _aN)

# ---- the shift-12 death: a FINISHED file thrown away because a label lied ----
# The merge gate parked a rendered 40-second video and main stamped the outcome
# "parked_script" -- the same word used for a script that never rendered. The
# shift read the word, called it "no media", spent its next attempt on another
# topic, and the night ended with a complete video on disk and nothing public.
_real_render = Path(_TMP) / "already_rendered_final.mp4"
_real_render.write_bytes(b"\x00" * 64)
_park_rec = Path(_TMP) / "park_shift12.json"
_park_rec.write_text(json.dumps({
    "v": 1, "run_id": "shift12", "file": str(_real_render),
    "error": "quality-gate FAIL: ['no_repeat']"}), encoding="utf-8")
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha", "Beta"], [_NS_FAIL, _NS_FAIL],
                [{"status": "parked_script", "park": str(_park_rec)},
                 None]) as (_rK, _tK, _aK):
        pass
check("PLANTED: a park whose bytes exist is never replanned as no media",
      _tK == ["Alpha"] and _aK[-1][0] == "held-for-retry", (_tK, _aK))
check("and the shift stops there, leaving the file to --retry-parked",
      _rK.get("verdict") is None or "held" in str(_rK.get("verdict")).lower()
      or _rK.get("attempts") == 1, _rK)

# ---- the shift that WON and did not say so (2026-12-16, shift 16) ----
# A video went public and the shift's own printed result was
# {'verdict': 'fix'}: the crew's opinion about the film was the only word the
# summary carried, so a night that shipped read like a night that produced
# nothing. The ship fact belongs beside the verdict, named.
_NS_OK = {"output": "/x/final.mp4", "verdict": "fix"}
with _clS.redirect_stdout(_ioS.StringIO()):
    with _shift(["Alpha"], [_NS_OK],
                [{"status": "shipped", "video_id": "PLANTED1"}]) as (_rL, _tL, _aL):
        pass
check("a shipped night reports the video it made, not only the crew's verdict",
      _rL.get("shipped") == "shipped" and _rL.get("video_id") == "PLANTED1",
      str(_rL)[:150])
check("and the crew's own verdict still travels with it",
      _rL.get("verdict") == "fix", str(_rL)[:90])
check("the published attempt is filed in the audit trail",
      any(_a0[0] == "published" for _a0 in _aL), str(_aL)[:120])

# The label itself, read out of the source that writes it: a park is named for
# what is on disk, never for which door refused.
_msrc2 = (BASE / "main.py").read_text(encoding="utf-8")
_pk = [n for n in _astS.parse(_msrc2).body
       if isinstance(n, _astS.FunctionDef) and n.name == "_park_status"]
_nsP = {"os": os}
exec(compile(_astS.Module(body=_pk, type_ignores=[]), "main.py", "exec"), _nsP)
_ps = _nsP["_park_status"]
check("a park that carries a rendered file says so",
      _ps(True, str(_real_render)) == "parked_media", _ps(True, str(_real_render)))
check("a park with no file still says script",
      _ps(True, str(_real_render.parent / "nothing.mp4")) == "parked_script")
check("and a park that was never written is still a failure",
      _ps(False, str(_real_render)) == "failed")

# ============ BOTH PLATFORMS, EVERY TIME (owner, 2026-12-17) =================
# "from now on, no only one platform, we go for both always for maximum
# reach." Until that order, one platform was a normal outcome: the ship shift
# imported no reels owner at all, and every video it ever published was
# YouTube-only. So the invariant is nailed to the two branches that may call a
# file shipped -- a half-ship is a failed ship, and the machine has to say so.
print("\n[12] a shipped file answers for YouTube AND Instagram")
_ylines = _msrc2.splitlines()
_yship = [i for i, l in enumerate(_ylines)
          if l.strip().startswith('return _shipA')
          or l.strip().startswith('return _shipB')]
check("both ship branches exist (direct upload, queue fire)",
      len(_yship) == 2, str(_yship))
check("no branch may return a shipment without a reels answer",
      all(any('["reels"]' in _ylines[j]
              for j in range(max(0, i - 14), i)) for i in _yship),
      "a one-platform return found")
check("the leg is asked to answer, not to succeed silently",
      '_shipA["reels"] = "" if _dupD else _reel_leg(final_output)' in _msrc2
      and '_shipB["reels"] = _reel_leg(final_output)' in _msrc2, "wiring")
check("the leg never raises a ship apart, it returns the refusal as words",
      "def _reel_leg(final_output: str) -> str:" in _msrc2
      and 'return f"failed: {str(_eR)[:120]}"' in _msrc2, "no silent half-ship")
check("and it files into the reels owner's queue, not a private list",
      ".reels_queue.json" in (BASE / "reels_engine.py").read_text(
          encoding="utf-8"), "refusal has to survive the night")

print()
print(f"FAILURES: {', '.join(fails) if fails else 'none — all green'}")
# ---- the outcome row names the clock its number came from -----------------
# Measured 2026-12-18: of the 12 newest films, 7 were recorded at 0 views in
# output/.forge/outcomes.jsonl while the counter on the video itself said 5-104,
# because the join reads the Analytics report and the report lands 24-48h late.
# The channel's best film was a flop in the machine's own memory, and every
# ranking downstream trained on that. The row now carries the better of the two
# clocks and says which one it used.
import analytics_engine as _AE  # noqa: E402
import inspect as _inspectKH  # noqa: E402
from analytics_engine import _pick_views as _pv  # noqa: E402
check("a film the report never counted carries its counter, not a zero",
      _pv(0, 104) == (104, "live_counter"), str(_pv(0, 104)))
check("the report still wins where it is the fuller window",
      _pv(1200, 91) == (1200, "report"), str(_pv(1200, 91)))
check("a lagging report loses to a live counter on the same film",
      _pv(18, 91) == (91, "live_counter"), str(_pv(18, 91)))
check("a snapshot that never read the film is not written as a measured zero",
      _pv(0, None)[1] == "no measurement", str(_pv(0, None)))
check("and a film genuinely at zero on both clocks says zero, from the counter",
      _pv(0, 0) == (0, "live_counter"), str(_pv(0, 0)))
check("planted: a row that dropped the source label is caught",
      _pv(0, 5)[1] != "report" and _pv(5, 0)[1] == "report",
      f"{_pv(0, 5)} {_pv(5, 0)}")
check("the join reads the live half off disk, so the 22:00 pass costs no new quota",
      "numbers_engine" in Path(_AE.__file__).read_text(
          encoding="utf-8"), "no numbers_engine read in analytics_engine")

# The second fault of the night, and the one that cost real data: join_outcomes
# rewrites outcomes.jsonl whole from the batch it fetched, so a `--limit 14`
# sanity run deleted 72 uploads' history. Untracked, no backup, one copy on the
# machine. Rebuilt from output/.forge/views_daily.jsonl plus a full re-join, and
# now a partial run carries the films it did not read instead of dropping them.
_KH = _AE._keep_history
_hL = Path(tempfile.mkdtemp(prefix="jojo_hist_")) / "outcomes.jsonl"
_hL.write_text("\n".join(json.dumps({"video_id": v, "views": n}) for v, n in
                         (("aaa", 10), ("bbb", 20), ("ccc", 30))) + "\n",
               encoding="utf-8")
_out = _KH(_hL, [{"video_id": "bbb", "views": 25}])
check("a partial join keeps the films it did not read",
      len(_out) == 3 and {str(r["video_id"]) for r in _out} == {"aaa", "bbb", "ccc"},
      str(_out))
check("and the film it did read carries the fresh number, once",
      sum(1 for r in _out if r["video_id"] == "bbb") == 1
      and [r for r in _out if r["video_id"] == "bbb"][0]["views"] == 25,
      str(_out))
check("a ledger that does not exist yet is a full batch, not a crash",
      _KH(_hL.parent / "never_written.jsonl", [{"video_id": "zzz"}])
      == [{"video_id": "zzz"}])
check("a run that covers every film adds nothing back",
      len(_KH(_hL, [{"video_id": v} for v in ("aaa", "bbb", "ccc")])) == 3)
_jnSrc = _inspectKH.getsource(_AE.join_outcomes)
check("the guard runs before the ledger is opened for writing",
      0 < _jnSrc.find("_keep_history(") < _jnSrc.find('open(_dest, "w"'),
      "join_outcomes writes the file before carrying history")
check("planted: a keep whose result is thrown away would still truncate",
      "_rows = _keep_history(" in _jnSrc,
      "the merged rows are never handed back to the writer")

try:
    import shutil
    shutil.rmtree(_TMP, ignore_errors=True)
except Exception:  # noqa: BLE001
    pass
sys.exit(1 if fails else 0)
