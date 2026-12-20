"""Stay-green batteries: forge real paths, bans enforced, allowlist
tripwire. Real files for the machine's own history; the ban LAW runs on a
throwaway ledger so an isolated state dir cannot turn a clean machine red.
Run: python <file>."""
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:80])
    if not cond:
        fails.append(name)


# The first two sections measure this machine's own training history: the
# forge dataset, its report, the clip history the bans are drawn from. A
# buyer's copy ships none of that (correctly -- it is our channel's memory),
# and reading it unguarded made a clean Tesla install report FileNotFoundError
# for a law that had nothing to break on his machine. So: measure it where the
# history exists, say plainly where it does not, and never turn a missing
# dataset into either a red or a silent green.
_hist = {
    "report": "output/.forge/report.json",
    "train": "output/.forge/train.jsonl",
    "history": "output/.clip_history.json",
}
_have = all(os.path.exists(p) for p in _hist.values())

if _have:
    # 1. Forge real paths: rows == report, sha matches, dotfiles exist.
    rep = json.load(open(_hist["report"], encoding="utf-8"))
    train = [ln for ln in open(_hist["train"], encoding="utf-8") if ln.strip()]
    check("forge rows==report", len(train) == rep.get("train"), len(train))
    import hashlib
    h = hashlib.sha256()
    with open(_hist["train"], "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    check("forge sha matches", h.hexdigest()[:16] == rep.get("dataset_sha"),
          rep.get("dataset_sha"))
    for fn in (".used_lines.json", ".agent_lessons.json",
               ".forge/outcomes.jsonl"):
        check("dotfile " + fn, os.path.exists(os.path.join("output", fn)))

    # 2. Bans enforced: a shipped basename fails the gate + the ladder.
    hist = json.load(open(_hist["history"], encoding="utf-8"))
    shipped = [os.path.basename(k) for k, v in hist.items()
               if isinstance(v, dict) and v.get("shipped")]
    check("bans file exists", os.path.exists("output/.forge/bans.json"))
    if shipped:
        from quality_gate import _repeat_scan
        from image_engine import VideoSourcingSystem
        _live_ledger = os.path.abspath(VideoSourcingSystem()._history_file())
        # Measured again 2026-12-16 under `python run_tests.py`: this section
        # names a clip from the REPO ledger while the gate and the ladder answer
        # from JOJO_STATE_DIR's, so a machine with 1,884 shipped clips reported
        # its own law RED. Nothing was broken; the test asked two files the same
        # question. Both laws are proven on a planted ledger in 2b.
        if _live_ledger != os.path.abspath(_hist["history"]):
            print("SKIP  gate + ladder on the repo ledger -- both read "
                  f"{_live_ledger}, not the "
                  f"{os.path.abspath(_hist['history'])} measured above "
                  "(JOJO_STATE_DIR); the laws themselves are proven in 2b")
        else:
            ok, hits = _repeat_scan([{"src": shipped[0]}])
            check("gate refuses banned src", (not ok) and bool(hits),
                  shipped[0])
            kept, banned = VideoSourcingSystem()._ban_repeats(
                [os.path.join("assets", "videos", shipped[0])], "probe")
            check("and this machine's own ledger convicts its own shipped clip",
                  banned >= 1 and not kept, shipped[0])
    else:
        print("SKIP  bans enforced (nothing has shipped from this copy yet)")
else:
    missing = ", ".join(p for p in _hist.values()
                        if not os.path.exists(p))
    print(f"SKIP  forge real paths + bans enforced -- this copy carries no "
          f"training history ({missing})")

# 2b. The LADDER LAW, proven on a ledger the ladder can actually see.
# "ladder refuses banned src" read output/.clip_history.json through the repo
# path, but VideoSourcingSystem._history_file() resolves through
# image_engine._state_dir(), which honours JOJO_STATE_DIR. Measured 2026-12-15:
# under `python run_tests.py` those are different directories, so the suite
# reported this law RED on a machine whose real ledger held 446 KB of shipped
# clips -- the isolated-state run manufactured a red for nothing broken, the
# exact move this file's docstring forbids. The law does not depend on whose
# history is on disk, so it is now proven with a ledger written into the sandbox
# the code reads, and it runs on a buyer's empty copy as well as on ours.
import tempfile
from image_engine import VideoSourcingSystem as _VSS

AIRING = "small_business_owner_shop_px1016.mp4"
RESUME = "market_stall_ledger_px99114.mp4"
_NEW_STATE = None
_prev_state = os.environ.get("JOJO_STATE_DIR")
with tempfile.TemporaryDirectory(prefix="jojo_ladder_law_") as _tmp:
    os.environ["JOJO_STATE_DIR"] = _tmp
    _air_path = os.path.abspath(os.path.join("assets", "videos", AIRING))
    _resume_path = os.path.abspath(os.path.join("assets", "videos", RESUME))
    with open(os.path.join(_tmp, ".clip_history.json"), "w",
              encoding="utf-8") as _lh:
        json.dump({
            _air_path: {"topic": "Small business bookkeeping", "shipped": True,
                        "hash": 0x1111111111111111},
            _resume_path: {"topic": "Small business bookkeeping",
                           "shipped": False, "hash": 0x7777777777777777},
        }, _lh)
    _kept, _banned = _VSS()._ban_repeats(
        [os.path.join("assets", "videos", AIRING),
         os.path.join("assets", "videos", RESUME)],
        "Small business bookkeeping")
    # The same ledger, the other owner: the post-merge tooth. It judges cut src
    # BASENAMES, so an absolute path written by the sourcing lane still convicts
    # a relative cut made by the merge lane -- and the clip that never aired
    # passes it. Proven here rather than against the repo history because the
    # tooth resolves its ledger through JOJO_STATE_DIR (see section 2).
    from quality_gate import _repeat_scan as _rscan
    _g_ok, _g_hits = _rscan([{"src": os.path.join("assets", "videos", AIRING)},
                             {"src": os.path.join("assets", "videos", RESUME)}])
    _f_ok, _f_hits = _rscan([{"src": os.path.join("assets", "videos",
                                                  "never_aired_px777.mp4")}])
    # Planted the other way round: with the ledger gone the SAME filename is
    # kept, so the ban above is the history's doing and not a path pattern.
    os.remove(os.path.join(_tmp, ".clip_history.json"))
    _bare_kept, _bare_banned = _VSS()._ban_repeats(
        [os.path.join("assets", "videos", AIRING)],
        "Small business bookkeeping")
    if _prev_state is None:
        os.environ.pop("JOJO_STATE_DIR", None)
    else:
        os.environ["JOJO_STATE_DIR"] = _prev_state
    check("a clip a shipped video already aired never gets used again",
          _banned >= 1 and AIRING not in [os.path.basename(_p) for _p in _kept],
          f"banned={_banned}, kept={[os.path.basename(p) for p in _kept]}")
    check("and a failed run's own clip is still reusable for its retry",
          RESUME in [os.path.basename(_p) for _p in _kept],
          f"kept={[os.path.basename(p) for p in _kept]}")
    check("planted: with no history the same filename is kept, so the ban "
          "comes from the ledger",
          _bare_banned == 0 and _bare_kept and _bare_kept[0].endswith(AIRING),
          f"banned={_bare_banned}, kept={[os.path.basename(p) for p in _bare_kept]}")
    check("the merge tooth reads the ledger the ladder writes",
          (not _g_ok) and _g_hits == [AIRING],
          f"ok={_g_ok}, hits={_g_hits}")
    check("planted: a clip the ledger does not convict passes the tooth",
          _f_ok and not _f_hits, f"ok={_f_ok}, hits={_f_hits}")

# 3. Allowlist tripwire: diet module clean, fixture caught, shelf clean.
# Needs no factory data, so it runs everywhere.
from scout_diet import scan_keyed
import scout_diet as _sd
check("diet module keyless", scan_keyed(_sd.__file__) == [])
_fx = os.path.join(BASE, "output", ".allowlist_fixture.py")
with open(_fx, "w") as f:
    f.write("from groq import Groq\n")
check("fixture trips wire", scan_keyed(_fx) != [])
os.remove(_fx)
if os.path.exists("output/.forge/diet_top10.json"):
    diet = json.load(open("output/.forge/diet_top10.json", encoding="utf-8"))
    check("shelf scan clean", diet.get("keyed_scan") == [])
else:
    print("SKIP  shelf scan clean (no diet shelf in this copy)")

print("FAILURES:", fails if fails else "none — stay green")
sys.exit(1 if fails else 0)
