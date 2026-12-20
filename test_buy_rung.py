# -*- coding: utf-8 -*-
"""A line the archive cannot name gets its footage BOUGHT, not painted (2026-12-16).

Why this file exists: the shipped Space Shuttle Atlantis short aired SEVEN painted
cards out of eight lines. The obvious explanations were all wrong -- the keys work
(`fetch_fresh_pool` returned 145 clips in 4.1s), the index is current (5,174
indexed against 5,174 files on disk), and the referent window had already been
widened to 200. The real cause was the shape of the ladder:
`storyboard_review.bind_line` tried the local pool, then a card, and the pool is
5,174 clips of BUSINESS footage -- not one filename contains "shuttle", "orbiter"
or "launch". A new niche could therefore never be filmed, only captioned, and the
run log said it plainly: "Using 8 reviewed demonstration intervals; no stock search."
`filmable.subject_for` had already named the case ("noun-not-in-pool ... the
downloader should go get one"); nothing ever told the downloader.

These checks prove the rung exists, sits BETWEEN the pool and the card, is booked
as footage rather than as a card, refuses the painted pixels a vendor fallback
returns, stays inside its budget, cannot be reached by the test battery, and is
preferred over a card by a real decode of a real clip.

Run: python test_buy_rung.py
"""
import contextlib
import inspect
import io
import os
import shutil
import subprocess
import sys
import time
import types
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

FAILS = []
_SKIPPED = []

SCRATCH = Path(BASE) / "scratch" / "_buy_rung"


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name +
          (f" -- {str(detail)[:110]}" if detail else ""))
    if not cond:
        FAILS.append(name)


def skip_live(name, detail=""):
    print(f"  skip-live {name} -- {detail}")
    _SKIPPED.append(name)


@contextlib.contextmanager
def buying(fake_pool, calls, indexed):
    """Spend a purchase against fakes only -- never a real vendor.

    Clears JOJO_TEST (the rung is inert under it, which is section [4]) and
    replaces image_engine and clip_index with stubs FIRST, so a forgotten stub
    cannot reach Pexels from a test run. `fake_pool` is [(query, path_or_None)];
    a None path means the vendor answered but nothing was downloadable.
    """
    import storyboard_review as SR

    class FakeSource:
        def __init__(self, *a, **k):
            self.clip_meta = {}

        def download_videos(self, keyword, count=3, topic="", niche="",
                            line_text="", deadline=0.0, **kw):
            calls.append({"keyword": keyword, "count": count, "line": line_text,
                          "deadline": bool(deadline), "topic": topic,
                          "niche": niche})
            out = []
            for q, p in fake_pool:
                if p is None:
                    continue
                if not os.path.isfile(str(p)):
                    continue
                self.clip_meta[str(p)] = {"query": q,
                                          "id": os.path.basename(str(p))}
                out.append(str(p))
            return out

    fake_ie = types.ModuleType("image_engine")
    fake_ie.VideoSourcingSystem = FakeSource
    fake_ci = types.ModuleType("clip_index")
    fake_ci.build = lambda *a, **k: (indexed.append(True), {"n": 0, "added": 0})[1]
    saved = {n: sys.modules.get(n) for n in ("image_engine", "clip_index")}
    had_test = os.environ.pop("JOJO_TEST", None)
    sys.modules["image_engine"] = fake_ie
    sys.modules["clip_index"] = fake_ci
    SR._BUY_STATE.clear()
    try:
        yield SR
    finally:
        for n, mod in saved.items():
            if mod is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = mod
        if had_test is not None:
            os.environ["JOJO_TEST"] = had_test
        SR._BUY_STATE.clear()


def _event_clip(dst, secs=5.5, size="720x1280", at=2.6):
    """Real video with an event that ARRIVES and then settles: a yellow plate
    slides into place and completes at `at`.

    The binder's own law is what this has to satisfy -- a constant drift (which is
    what a card is) is refused as footage, and a change that lands too late in the
    window cannot be signed -- so the fixture is an event, not movement.

    It used to appear at 0.4s and sit there. Measured 2026-12-17, ship shift 8:
    bind_line answered "89% of the signed window is dead frame after the change",
    and it was right -- a plate that pops in and freezes is the still-photo crawl
    this channel got complaints about, not the footage the buying rung exists to
    find. A real bought event clip (a landing, a pour, a strike) moves up to the
    change, so the motion is in the fixture and the settled tail is what follows
    it: still a step, still too early to sign if it lands late, still not a drift.
    """
    if not shutil.which("ffmpeg"):
        return None
    _from = max(0.0, at - 0.6)
    _x = f"-620+((t-{_from:.2f})/0.6)*700"
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi",
           "-i", f"color=c=0x404040:s={size}:d={secs:.2f},noise=alls=14",
           "-vf", f"drawbox=x='if(lt(t,{at:.2f}),{_x},80)':y=330:w=560:h=600:"
                  f"color=yellow@1.0:t=fill:enable='gte(t,{_from:.2f})'",
           "-r", "30", "-pix_fmt", "yuv420p", str(dst)]
    r = subprocess.run(cmd, capture_output=True, timeout=180)
    if r.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) < 20000:
        raise AssertionError("fixture clip would not render: "
                             + (r.stderr or b"")[-160:].decode("utf-8", "replace"))
    return str(dst)


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    os.environ["JOJO_STATE_DIR"] = str(SCRATCH)
    import storyboard_review as SR

    print("[1] the ladder has a buying rung, between the pool and the card")
    _bind = inspect.getsource(SR.bind_line)
    _pool_at = _bind.find('attempts = [(p, w, s, "pool")')
    _buy_at = _bind.find("buy_visual(")
    _card_at = _bind.find('attempts.append((None, None, None, "card"))')
    check("the rung is wired into the binder", _buy_at > 0)
    check("PLANTED: it is tried only when the archive came back empty",
          0 < _pool_at < _buy_at and "if not pool:" in _bind[_pool_at:_buy_at],
          _bind[_pool_at:_buy_at].splitlines()[:4])
    check("and a card is still the last resort, never the first",
          0 < _pool_at < _buy_at < _card_at, (_pool_at, _buy_at, _card_at))
    _doc = inspect.getsource(SR.buy_visual)
    check("it goes through the house sourcer, not a hand-rolled request",
          "VideoSourcingSystem" in _doc and "download_videos" in _doc)
    check("and it hands the sourcer a deadline, so one line cannot eat the run",
          "deadline=" in _doc)

    print("[2] only real footage counts as a purchase")
    calls, indexed = [], []
    with buying([("space shuttle orbiter landing", None)], calls, indexed):
        _out = SR.buy_visual({"text": "The shuttle never flew again."},
                             "Space Shuttle Atlantis", "History",
                             {"query": "space shuttle orbiter landing"}, set())
    check("PLANTED: a vendor answer with nothing downloadable buys nothing",
          not _out and len(calls) == 1, (_out, len(calls)))
    check("and nothing is indexed when nothing arrived", not indexed)
    check("the ask is the line's own subject, not the channel's default office",
          calls[-1]["keyword"] == "space shuttle orbiter landing"
          and calls[-1]["count"] == SR.BUY_COUNT
          and calls[-1]["niche"] == "History", calls[-1])
    (SCRATCH / "fake_card.mp4").write_bytes(b"x" * 4000)
    (SCRATCH / "fake_ai.mp4").write_bytes(b"y" * 4000)
    (SCRATCH / "real.mp4").write_bytes(b"z" * 4000)
    with buying([("orbiter landing (local card)", str(SCRATCH / "fake_card.mp4"))],
                calls, indexed):
        _out2 = SR.buy_visual({"text": "The orbiter came home."},
                              "Space Shuttle Atlantis", "History",
                              {"query": "orbiter"}, set())
    check("PLANTED: a painted card handed back by the sourcer is refused",
          not _out2, _out2)
    with buying([("orbiter (ai-drawn)", str(SCRATCH / "fake_ai.mp4"))],
                calls, indexed):
        _out2b = SR.buy_visual({"text": "The orbiter came home."},
                               "Space Shuttle Atlantis", "History",
                               {"query": "orbiter"}, set())
    check("PLANTED: an AI-drawn still is refused the same way",
          not _out2b, _out2b)
    check("and the ledger never books a refusal as a purchase", not indexed)
    with buying([("pexels space shuttle launch", str(SCRATCH / "real.mp4"))],
                calls, indexed):
        _out3 = SR.buy_visual({"text": "The stack left the pad at 07:30."},
                              "Space Shuttle Atlantis", "History",
                              {"query": "space shuttle launch"}, set())
    check("real vendor footage is accepted", len(_out3) == 1, _out3)
    check("and it is labelled bought, with the file that proves it",
          bool(_out3) and _out3[0][1].startswith("bought:")
          and "real.mp4" in _out3[0][1], _out3[:1])
    check("PLANTED: the new clip is indexed, or the next line cannot see it",
          len(indexed) == 1, indexed)

    # The rung spent real vendor money on the wrong video. Measured 2026-12-16 in
    # output/ship_cat_1.log: "Buy rung: 2 clip(s) bought for 'bank account
    # balance'" -- on a short about why cats land on their feet. The phrase came
    # from the archive's own filenames, because one word of the line ("balance")
    # is also a money noun, and `subject_for` answers with a stem rather than a
    # judgement. Buying a query this video does not name is not a purchase, it is
    # a rental of unrelated footage.
    print("[2b] a query this video does not name is not bought")
    _cat_line = {"text": "A tail aids balance, but tailless cats still right "
                         "themselves."}
    _cat_topic = "Why a cat always lands on its feet"
    with buying([("bank account balance", str(SCRATCH / "real.mp4"))],
                calls, indexed) as _sr2:
        _n3 = len(calls)
        _said = io.StringIO()
        with contextlib.redirect_stdout(_said):
            _wrong = _sr2.buy_visual(_cat_line, _cat_topic, "Animals",
                                     {"query": "bank account balance"}, set())
    check("PLANTED: money footage is not bought for a cat line",
          _wrong == [] and len(calls) == _n3, (_wrong, len(calls) - _n3))
    check("and the refusal says the phrase came from the shelf, in its own words",
          "refused 'bank account balance'" in _said.getvalue()
          and "came from the shelf" in _said.getvalue(), _said.getvalue()[:120])
    with buying([("bank account balance", str(SCRATCH / "real.mp4"))],
                calls, indexed) as _sr2:
        _n4 = len(calls)
        _right = _sr2.buy_visual(
            {"text": "Check the bank account balance before you send the invoice."},
            "Freelance cash flow", "Money Online",
            {"query": "bank account balance"}, set())
    check("the same phrase IS bought when the video is about money",
          len(_right) == 1 and len(calls) == _n4 + 1, (_right, len(calls) - _n4))
    _bv = inspect.getsource(SR.buy_visual)
    check("PLANTED: the guard runs before the vendor call, not after it",
          0 < _bv.find("_support * 3 < len(_qwords) * 2")
          < _bv.find("download_videos"),
          "refusing after the spend proves nothing")

    # The second real one from the same night, in output/ship_wing_1.log:
    # "Buy rung: 2 clip(s) bought for 'ai load balancing' (69.0s)" -- on the
    # line "Regulations require wings to survive 1.5x the greatest expected
    # load." of a film about airplane wings. "load" is said by the line, so a
    # half-of-the-words bar cleared on one word of two, and the footage that
    # arrived is a server rack. A query is buyable when this video's own words
    # carry most of it, OR when its words run consecutively through what the
    # video says -- which is what a legitimate expansion looks like.
    print("[2c] a domain phrase that only shares one word is not bought")
    _wing_line = {"text": "Regulations require wings to survive 1.5x the "
                          "greatest expected load."}
    _wing_topic = "Why airplane wings bend in turbulence"
    with buying([("ai load balancing", str(SCRATCH / "real.mp4"))],
                calls, indexed) as _sr3:
        _n5 = len(calls)
        _said3 = io.StringIO()
        with contextlib.redirect_stdout(_said3):
            _rack = _sr3.buy_visual(_wing_line, _wing_topic, "Facts",
                                    {"query": "ai load balancing"}, set())
    check("PLANTED: server-rack footage is not bought for a wing line",
          _rack == [] and len(calls) == _n5, (_rack, len(calls) - _n5))
    check("and the refusal says which words were missing",
          "refused 'ai load balancing'" in _said3.getvalue()
          and "run together" in _said3.getvalue(), _said3.getvalue()[:150])
    # The same rung on the SAME film, with the two queries it bought correctly
    # (19.3s and 36.3s in the same log) -- a tighter bar that killed these would
    # be a rung that never films anything.
    for _q, _l, _want in (
            ("why airplane wings bend turbulence",
             "Why do airplane wings bend when turbulence hits?", "bend"),
            ("today wings longer thinner giving flexibility",
             "Today's wings are longer and thinner, giving them more "
             "flexibility.", "flex")):
        with buying([(_q, str(SCRATCH / "real.mp4"))], calls, indexed) as _sr3:
            _n6 = len(calls)
            _good = _sr3.buy_visual({"text": _l}, _wing_topic, "Facts",
                                    {"query": _q}, set())
        check(f"and the query the line really names is still bought ({_q[:18]})",
              len(_good) == 1 and len(calls) == _n6 + 1, (_good, len(calls)))
    # A synonym the script never said, but whose head runs through the topic:
    # "space shuttle orbiter landing" for a Space Shuttle Atlantis film. The
    # ratio alone cannot tell this from a domain drift; the phrase can.
    with buying([("space shuttle orbiter landing", str(SCRATCH / "real.mp4"))],
                calls, indexed) as _sr3:
        _n7 = len(calls)
        _syn = _sr3.buy_visual({"text": "The shuttle never flew again."},
                               "Space Shuttle Atlantis", "History",
                               {"query": "space shuttle orbiter landing"},
                               set())
    check("an expansion of the video's own phrase is bought",
          len(_syn) == 1 and len(calls) == _n7 + 1, (_syn, len(calls) - _n7))
    # The niche is a channel category, not a subject. "ai" in a query is
    # shared by every clip a technology channel owns, so it anchors nothing.
    with buying([("ai earnings growth", str(SCRATCH / "real.mp4"))],
                calls, indexed) as _sr3:
        _n8 = len(calls)
        _niche = _sr3.buy_visual({"text": "Earnings rose again."},
                                 "Quarterly results", "AI Money",
                                 {"query": "ai earnings growth"}, set())
    check("PLANTED: a niche word cannot anchor a purchase on its own",
          _niche == [] and len(calls) == _n8, (_niche, len(calls) - _n8))
    check("niche words are out of the anchor set entirely",
          "str(niche or \"\").lower()" not in _bv, _bv[:200])

    print("[3] the purchase is bounded, and says so when the budget is gone")
    _cap0 = len(calls)
    with buying([("orbiter", None)], calls, indexed) as _sr:
        for _i in range(30):
            _sr.buy_visual({"text": f"Line {_i} about the space orbiter"},
                           "CAP", "History", {"query": "space orbiter"}, set())
        _made = len(calls) - _cap0
    check("PLANTED: the topic's line cap stops the buying", _made == SR.BUY_MAX_LINES,
          f"{_made} calls, cap {SR.BUY_MAX_LINES}")
    check("the budget is measured in vendor seconds, not in wishes",
          SR.BUY_SEC > 0 and SR.BUY_BUDGET_SEC >= SR.BUY_SEC)
    with buying([("orbiter", None)], calls, indexed) as _sr:
        _sr._BUY_STATE["SPENT"] = {"spent": SR.BUY_BUDGET_SEC + 1, "lines": 0,
                                   "warned": False}
        _n0 = len(calls)
        _no = _sr.buy_visual({"text": "a line after the money ran out"}, "SPENT",
                             "History", {"query": "space orbiter"}, set())
    check("PLANTED: an exhausted budget spends no vendor call",
          len(calls) == _n0 and not _no, (len(calls), _n0, _no))
    with buying([("orbiter", str(SCRATCH / "real.mp4"))], calls, indexed) as _sr:
        _e1 = _sr.buy_visual({"text": "abstract nothing here"}, "Q", "History",
                             {"query": ""}, set())
        _n1 = len(calls)
        _e2 = _sr.buy_visual({"text": ""}, "Q", "History", {"query": "two words"},
                             set())
        _e3 = _sr.buy_visual({"text": "one word only"}, "Q", "History",
                             {"query": "orbiter"}, set())
    check("a line that names nothing is not a reason to call a vendor",
          _e1 == [] and _e2 == [] and _e3 == [] and len(calls) == _n1,
          (len(calls), _n1))

    print("[4] the battery never spends a vendor call")
    _n2 = len(calls)
    _had = os.environ.get("JOJO_TEST")
    os.environ["JOJO_TEST"] = "1"
    try:
        _guard = SR.buy_visual({"text": "The orbiter landed."}, "Atlantis",
                               "History", {"query": "orbiter landing"}, set())
    finally:
        if _had is None:
            os.environ.pop("JOJO_TEST", None)
        else:
            os.environ["JOJO_TEST"] = _had
    check("PLANTED: with JOJO_TEST set, the rung is inert",
          _guard == [] and len(calls) == _n2, (_guard, len(calls), _n2))
    check("the inertness is the module's own rule, not this file skipping it",
          "JOJO_TEST" in inspect.getsource(SR.buy_visual))

    print("[5] the binder prefers bought footage over a painted card")
    _clip = None
    try:
        _clip = _event_clip(SCRATCH / "bought_event.mp4")
    except Exception as _e:  # noqa: BLE001
        print("  note: fixture render failed --", str(_e)[:140])
    if not _clip:
        skip_live("a bought clip passes review as footage", "no ffmpeg")
        skip_live("the card is not reached when footage passes", "no ffmpeg")
    else:
        _real = (SR.choose_visual, SR.buy_visual, SR.card_clip)
        _reached = []
        SR.choose_visual = lambda *_a, **_k: ([], {"query": "orbiter"}, [])
        SR.buy_visual = lambda *_a, **_k: [(_clip, "bought:orbiter landing")]
        SR.card_clip = lambda *_a, **_k: (_reached.append("card"),
                                          None, "card: stub")[1:]
        try:
            _demo, _rec, _err = SR.bind_line(
                {"text": "The orbiter touched down at Edwards.",
                 "claim_type": "fact", "keyword": "orbiter landing"},
                "Bought Rung Check", "History", {}, set())
        finally:
            SR.choose_visual, SR.buy_visual, SR.card_clip = _real
        check("the line bound", bool(_demo), str(_err)[:130])
        check("PLANTED: it bound to the bought clip",
              bool(_demo) and _demo.get("path") == os.path.abspath(_clip),
              _demo.get("path") if _demo else None)
        check("PLANTED: the card painter was never reached", not _reached, _reached)
        check("and the evidence says bought, so a card cannot hide in that row",
              bool(_rec) and _rec.get("source") == "bought",
              _rec.get("source") if _rec else None)
        check("the observation is written as footage, not as a painted figure",
              bool(_demo) and "machine-sighted" in
              str(_demo["observed"]["action"]["description"]),
              str((_demo or {}).get("observed", {}))[:120])

    print("[6] a starved line says what failed, without inventing footage")
    _real = (SR.choose_visual, SR.buy_visual, SR.card_clip)
    SR.choose_visual = lambda *_a, **_k: ([], {"query": "orbiter"}, [])
    SR.buy_visual = lambda *_a, **_k: []
    SR.card_clip = lambda *_a, **_k: (None, "card: nothing painted")
    try:
        _d2, _r2, _e2 = SR.bind_line(
            {"text": "Nothing in the archive shows this.", "claim_type": "fact"},
            "Bought Rung Check", "History", {}, set())
    finally:
        SR.choose_visual, SR.buy_visual, SR.card_clip = _real
    check("PLANTED: the refusal names the card and never claims a purchase",
          _d2 is None and "card:" in str(_e2) and "bought" not in str(_e2), _e2)
    check("the ledger keeps no half-record for a line that could not bind",
          not _r2, _r2)

    print("[7] the caption sight measures the picture the render will make")
    _land = None
    try:
        _land = _event_clip(SCRATCH / "landscape_event.mp4", size="1920x1080")
    except Exception as _e:  # noqa: BLE001
        print("  note: landscape fixture failed --", str(_e)[:140])
    if not _land:
        skip_live("a non-canvas clip still gets a caption sight", "no ffmpeg")
        skip_live("a real off-canvas pool clip is not thrown away", "no ffmpeg")
    else:
        _fr = str(SCRATCH / "landscape_frame.png")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-ss", "1.5", "-i", _land, "-vframes", "1", _fr],
                       capture_output=True, timeout=90)
        _cap = SR.sight_caption("THE ORBITER TOUCHED DOWN AT EDWARDS", _fr)
        check("PLANTED: a 1920x1080 clip gets a caption verdict, not an error",
              _cap.get("ran") is True and _cap.get("ok") is True, _cap)
        check("and the sight fits the frame the way the render does, not by cropping",
              "thumbnail" in inspect.getsource(SR.sight_caption)
              and "0, 0, 0, 255" in inspect.getsource(SR.sight_caption))
        _real = (SR.choose_visual, SR.buy_visual, SR.card_clip)
        SR.choose_visual = lambda *_a, **_k: ([], {"query": "orbiter"}, [])
        SR.buy_visual = lambda *_a, **_k: [(_land, "bought:orbiter wide")]
        SR.card_clip = lambda *_a, **_k: (None, "card: stub")
        try:
            _d3, _r3, _e3 = SR.bind_line(
                {"text": "The orbiter touched down at Edwards.",
                 "claim_type": "fact", "keyword": "orbiter landing"},
                "Bought Rung Check", "History", {}, set())
        finally:
            SR.choose_visual, SR.buy_visual, SR.card_clip = _real
        check("PLANTED: a real clip that is not 1080x1920 is not thrown away",
              bool(_d3), str(_e3)[:150])
        _sc = inspect.getsource(SR.sight_caption)
        check("and the canvas it fits to is the renderer's, not a number here",
              "WIDTH as _CW" in _sc and "render_caption_png" in _sc)

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    if _SKIPPED:
        print(f"RESULT: PASS with {len(_SKIPPED)} skip-live ({_SKIPPED}) "
              "-- the rung is proven against stubs; the decode half unmeasured.")
        return 3
    print("buying rung holds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
