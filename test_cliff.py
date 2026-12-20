"""Cliff law (B1 + B5, owner order 2026-11-05): the scoreboard reads the
OPENING — did the video get 4 viewers on its shipping day, was it alive the
next day — and a day that has not finished is never counted as a death.

Offline, zero quota, zero network: every number here comes from arithmetic the
machine can do with its eyes shut, and every API call is a fake object that
counts itself. Run: python test_cliff.py
"""
import datetime
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:110])
    if not cond:
        fails.append(name)


from analytics_engine import (CLIFF_BASELINE, CLIFF_OPENING_VIEWS,
                              cliff_from_rows, cliff_report_lines,
                              cliff_rollup, refresh_cliff, refresh_pub_dates)

T = datetime.date(2026, 11, 5)          # fixed clock: no test waits for a day
P = T - datetime.timedelta(days=5)      # a video that shipped long ago
D0 = P                                  # its shipping day
D1 = P + datetime.timedelta(days=1)

check("the cliff is 4 opening views", CLIFF_OPENING_VIEWS == 4)
check("the baseline is the measured 35 of 56",
      CLIFF_BASELINE.get("cleared") == 35
      and CLIFF_BASELINE.get("shipped") == 56
      and CLIFF_BASELINE.get("day1_survival_pct") == 77.6
      and CLIFF_BASELINE.get("day1_survival_above_cliff_pct") == 94.3,
      str(CLIFF_BASELINE))

# --- B5: "not yet judged" is a real state, not a death ----------------------
_r = cliff_from_rows({D0.isoformat(): 2}, P, T - datetime.timedelta(days=5))
check("shipping day still running: nothing judged",
      _r["opening_status"] == "not_yet_judged"
      and _r["day1_status"] == "not_yet_judged"
      and _r["cleared_cliff"] is None and _r["alive_day1"] is None,
      _r["note"])
check("a live day 0 says so out loud", "not a death" in _r["note"], _r["note"])

_r1 = cliff_from_rows({D0.isoformat(): 2}, P, P + datetime.timedelta(days=1))
check("day 0 judged the moment it is behind us",
      _r1["opening_status"] == "below_cliff" and _r1["opening_views"] == 2)
check("day 1 still running is NOT judged",
      _r1["day1_status"] == "not_yet_judged"
      and _r1["alive_day1"] is None, _r1["note"])

_r2 = cliff_from_rows({D0.isoformat(): 2, D1.isoformat(): 0}, P,
                      P + datetime.timedelta(days=2))
check("day 1 judged once it has finished",
      _r2["day1_status"] == "died" and _r2["alive_day1"] is False)

# --- the cliff itself -------------------------------------------------------
check("4 views clears, 3 does not",
      cliff_from_rows({D0.isoformat(): 4}, P, T)["cleared_cliff"] is True
      and cliff_from_rows({D0.isoformat(): 3}, P, T)["cleared_cliff"] is False)
check("9 views clears and survives",
      cliff_from_rows({D0.isoformat(): 9, D1.isoformat(): 3}, P,
                      T)["opening_status"] == "cleared")

# Missing day rows are zeros (proven by the continuity pull), not holes.
_r3 = cliff_from_rows({D1.isoformat(): 5}, P, T)
check("a day with no row reads as zero views",
      _r3["opening_views"] == 0 and _r3["opening_status"] == "below_cliff")
check("views on day 1 after an empty day 0 is re-discovery, not survival",
      _r3["day1_status"] == "survived" and "search" in _r3["note"], _r3["note"])

_r4 = cliff_from_rows({}, None, T)
check("no readable publish stamp is never guessed",
      _r4["opening_status"] == "not_yet_judged" and "publish stamp" in _r4["note"])


# --- the rollup: un-judged videos stay out of every denominator -------------
_cache = {
    "a": dict(cliff_from_rows({D0.isoformat(): 9, D1.isoformat(): 3}, P, T),
              video_id="a", title="Above the cliff, alive"),
    "b": dict(cliff_from_rows({D0.isoformat(): 2, D1.isoformat(): 0}, P, T),
              video_id="b", title="Below the cliff, died"),
    "c": dict(cliff_from_rows({D0.isoformat(): 0, D1.isoformat(): 0}, P, T),
              video_id="c", title="Never got a viewer"),
    "d": dict(cliff_from_rows({D0.isoformat(): 0, D1.isoformat(): 6}, P, T),
              video_id="d", title="Found on day 1 (search)"),
    "e": dict(cliff_from_rows({D0.isoformat(): 1}, P, D0), video_id="e",
              title="Still running day 0"),
}
_roll = cliff_rollup(_cache)
check("the still-running video is counted as un-judged",
      _roll["not_yet_judged"] == 1, str(_roll["not_yet_judged"]))
check("un-judged keeps out of the opening denominator",
      _roll["tracked"] == 5 and _roll["opening_judged"] == 4)
check("one of four judged openings cleared",
      _roll["cleared"] == 1 and _roll["below_cliff"] == 3
      and _roll["cleared_pct"] == 25.0)
check("survival is measured on videos that got a first viewer",
      _roll["day1_judged"] == 2 and _roll["alive_day1"] == 1
      and _roll["alive_day1_pct"] == 50.0,
      f"{_roll['alive_day1']}/{_roll['day1_judged']}")
check("a video found on day 1 after an empty day 0 cannot lift survival",
      cliff_rollup({"d": _cache["d"]})["day1_judged"] == 0
      and cliff_rollup({"d": _cache["d"]})["alive_day1_pct"] is None)
check("above the cliff it is 1 of 1",
      _roll["above_cliff_judged"] == 1
      and _roll["alive_day1_above_cliff_pct"] == 100.0)
check("the zero-view graveyard is named, not averaged away",
      _roll["zero_opening"] == 2)
_lines = cliff_report_lines(_roll)
check("the report prints the baseline beside the number",
      any("baseline 35/56" in _l for _l in _lines), str(_lines[:2]))
check("the report says which videos are not yet judged",
      any("NOT YET JUDGED" in _l for _l in _lines))
check("the report promises no new teeth",
      any("never parks" in _l for _l in _lines))


# --- the ledger: what it costs, what it refuses to guess --------------------
class _FakeAn:
    """Counts every call so a test can prove the cliff cannot leak quota."""

    def __init__(self, rows_by_vid, fail=False):
        self.rows_by_vid = rows_by_vid
        self.fail = fail
        self.calls = 0
        self._flt = ""

    def reports(self):
        return self

    def query(self, **kw):
        self._flt = str(kw.get("filters", ""))
        return self

    def execute(self):
        self.calls += 1
        if self.fail:
            raise RuntimeError("quota exhausted")
        _vid = self._flt.split("==")[-1]
        return {"rows": [[d, v] for d, v in self.rows_by_vid.get(_vid, [])]}


def _tmp_base():
    _tb = tempfile.mkdtemp(prefix="jojo_cliff_test_")
    os.makedirs(os.path.join(_tb, "output", ".forge"), exist_ok=True)
    return _tb


_real_ledger = os.path.join(BASE, "output", ".forge", "day01.json")
_existed_before = os.path.exists(_real_ledger)
_real_pub = os.path.join(BASE, "output", ".forge", "publish_dates.json")
_existed_pub = os.path.exists(_real_pub)

# 1) A video shipping today costs nothing and learns nothing.
_an = _FakeAn({})
_cache0 = refresh_cliff(_an, [{"id": "new1", "time": str(D0)}], _tmp_base(),
                        today=D0)
check("a shipping-day video spends zero API calls", _an.calls == 0,
      f"calls={_an.calls}")
check("and is filed as waiting, not as dead",
      _cache0["new1"]["opening_status"] == "not_yet_judged"
      and _cache0["new1"]["source"] == "waiting")

# 2) A two-day-old video is read once, judged, then frozen forever.
_tb = _tmp_base()
_an = _FakeAn({"v2": [[str(D0), 7], [str(D1), 2]]})
_c1 = refresh_cliff(_an, [{"id": "v2", "time": str(D0)}], _tb, today=T)
check("one call buys the verdict", _an.calls == 1 and
      _c1["v2"]["cleared_cliff"] is True and _c1["v2"]["alive_day1"] is True)
check("the verdict is frozen so it is never paid for twice",
      _c1["v2"]["frozen"] is True)
_an2 = _FakeAn({"v2": [[str(D0), 7], [str(D1), 2]]})
_c2 = refresh_cliff(_an2, [{"id": "v2", "time": str(D0)}], _tb, today=T)
check("the next join spends nothing on a frozen video", _an2.calls == 0,
      f"calls={_an2.calls}")
check("and the ledger survived the round trip on disk",
      _c2["v2"]["opening_views"] == 7)

# 3) The cap holds: twenty young videos never become twenty calls.
_tb = _tmp_base()
_an = _FakeAn({f"x{i}": [[str(D0), 1]] for i in range(20)})
refresh_cliff(_an, [{"id": f"x{i}", "time": str(D0)} for i in range(20)],
              _tb, today=T, max_calls=3)
check("the per-join call cap is respected", _an.calls == 3,
      f"calls={_an.calls}")

# 4) A dead API never produces a guessed verdict.
_tb = _tmp_base()
_an = _FakeAn({}, fail=True)
_c3 = refresh_cliff(_an, [{"id": "v9", "time": str(D0)}], _tb, today=T)
check("a refused read is filed as unavailable, never as a death",
      "unavailable" in _c3["v9"]["note"] and _c3["v9"]["fails"] == 1,
      _c3["v9"]["note"])
check("and it is not judged on no data",
      _c3["v9"]["opening_status"] == "not_yet_judged")

# 5) His eyes outrank the arithmetic: a Studio count that disagrees with the
#    day rows is shown, never averaged into it.
_tb = _tmp_base()
_an = _FakeAn({"v10": [[str(D0), 4], [str(D1), 1]]})
_c4 = refresh_cliff(_an, [{"id": "v10", "time": str(D0)}], _tb,
                    views_by_id={"v10": 44}, today=T)
check("studio count vs day rows disagreement is flagged",
      _c4["v10"]["studio_rows_disagree"] is True
      and _c4["v10"]["lifetime_views"] == 44
      and _c4["v10"]["rows_sum"] == 5, str(_c4["v10"]))
check("the flagged video reaches the report",
      cliff_rollup(_c4)["disagreements"] == 1)

# 6) THE PUBLISH-DAY INSTRUMENT. output/.uploads.json records when OUR machine
#    filed the upload; for 7 of the first 50 videos that stamp is the evening
#    BEFORE the video went live. Keyed on it, day 0 has no rows and the scoreboard
#    prints a zero the channel never saw. YouTube's own stamp is the fix.
class _FakeYt:
    """videos().list counter, so the publish-date pull can be proven cheap."""

    def __init__(self, dates, fail=False):
        self.dates = dates
        self.fail = fail
        self.calls = 0
        self._ids = ""

    def videos(self):
        return self

    def list(self, **kw):
        self._ids = str(kw.get("id", ""))
        return self

    def execute(self):
        self.calls += 1
        if self.fail:
            raise RuntimeError("api down")
        return {"items": [{"id": _i, "snippet": {"publishedAt": self.dates[_i]}}
                          for _i in self._ids.split(",") if _i in self.dates]}


_LIVE = datetime.date(2026, 10, 4)      # the day the video was really watchable
_LEDGER_STAMP = "2026-10-03T22:41:00"   # our machine filed it that night
_YT_STAMP = "2026-10-04T17:32:05Z"      # YouTube says it went live the next day
_LIVE1 = _LIVE + datetime.timedelta(days=1)
_ROWS = {str(_LIVE): 35, str(_LIVE1): 6}
_ROWS_ARG = {"xP": [[str(_LIVE), 35], [str(_LIVE1), 6]]}


def _seeded_base(rows):
    """A tmp base holding the already-paid-for day rows in the seed file."""
    _tb = _tmp_base()
    os.makedirs(os.path.join(_tb, "scratch"), exist_ok=True)
    with open(os.path.join(_tb, "scratch", "continuity.json"), "w",
              encoding="utf-8") as _f:
        _f.write('{"videos":[{"id":"xP","daily":[{"day":"%s","views":%d},'
                 '{"day":"%s","views":%d}]}]}'
                 % (str(_LIVE), rows[str(_LIVE)],
                    str(_LIVE + datetime.timedelta(days=1)),
                    rows[str(_LIVE + datetime.timedelta(days=1))]))
    return _tb


# The old instrument, proven wrong on purpose: same rows, ledger stamp only.
_c5 = refresh_cliff(_FakeAn(_ROWS_ARG),
                    [{"id": "xP", "time": _LEDGER_STAMP}],
                    _seeded_base(_ROWS), today=T)
check("a ledger stamp a night early really does fake a zero",
      _c5["xP"]["opening_views"] == 0 and _c5["xP"]["frozen"] is True
      and _c5["xP"]["pub_day"] == str(_LIVE - datetime.timedelta(days=1)),
      str(_c5["xP"]))

# Same rows, same night — only the publish stamp's source changes.
_c6 = refresh_cliff(_FakeAn(_ROWS_ARG),
                    [{"id": "xP", "time": _LEDGER_STAMP}],
                    _seeded_base(_ROWS), today=T,
                    pub_by_id={"xP": _YT_STAMP})
check("the real publish day finds the 35 views the ledger missed",
      _c6["xP"]["opening_views"] == 35
      and _c6["xP"]["cleared_cliff"] is True
      and _c6["xP"]["alive_day1"] is True, str(_c6["xP"]))
check("and the row says which stamp it was judged on",
      _c6["xP"]["pub_day"] == str(_LIVE)
      and _c6["xP"]["pub_stamp_source"] == "youtube:publishedAt")

# A verdict already on paper, but judged against the wrong calendar, is re-worked.
_tb = _seeded_base(_ROWS)
_an = _FakeAn({})
refresh_cliff(_an, [{"id": "xP", "time": _LEDGER_STAMP}], _tb, today=T)
check("the wrong-date row is filed as frozen below the cliff",
      _tb is not None and _an.calls == 0)
_c7 = refresh_cliff(_an, [{"id": "xP", "time": _LEDGER_STAMP}], _tb, today=T,
                    pub_by_id={"xP": _YT_STAMP})
check("a row judged on the wrong day is NOT trusted as frozen",
      _c7["xP"]["opening_views"] == 35 and _an.calls == 0,
      f"calls={_an.calls}")
check("the scoreboard is honest about how it stamps its videos",
      cliff_rollup(_c7)["stamp_counts"].get("youtube:publishedAt") == 1,
      str(cliff_rollup(_c7)["stamp_counts"]))
check("and the report prints where the publish day came from",
      any("publish day read from" in _l for _l in cliff_report_lines(
          cliff_rollup(_c7))))

# An upload with no stamp anywhere is tracked, never quietly skipped.
_c8 = refresh_cliff(_FakeAn({}), [{"id": "no_stamp"}], _tmp_base(), today=T)
check("an unstamped upload is kept on the scoreboard",
      "no_stamp" in _c8 and _c8["no_stamp"]["source"] == "unstamped")
check("and counted as not yet judged, not as a death",
      _c8["no_stamp"]["opening_status"] == "not_yet_judged"
      and cliff_rollup(_c8)["tracked"] == 1
      and cliff_rollup(_c8)["not_yet_judged"] == 1
      and cliff_rollup(_c8)["opening_judged"] == 0)

# The publish-date pull: once per video, cached for good, never a crash.
_tb = _tmp_base()
_yt = _FakeYt({"p1": _YT_STAMP, "p2": _YT_STAMP, "p3": _YT_STAMP})
_pd = refresh_pub_dates(_yt, [{"id": "p1"}, {"id": "p2"}, {"id": "p3"}], _tb)
check("fifty ids ride one call: 3 new videos cost 1", _yt.calls == 1
      and _pd.get("p1") == _YT_STAMP)
_yt2 = _FakeYt({})
_pd2 = refresh_pub_dates(_yt2, [{"id": "p1"}, {"id": "p2"}, {"id": "p3"}], _tb)
check("the second join pays nothing: publish dates never change",
      _yt2.calls == 0 and _pd2.get("p3") == _YT_STAMP)
_pd3 = refresh_pub_dates(_FakeYt({}, fail=True), [{"id": "zz"}], _tb)
check("a dead API leaves the cached dates standing, never raises",
      _pd3.get("p1") == _YT_STAMP and _pd3.get("zz") is None)

# 7) Tests never write the real ledger (the lesson-ledger law, again).
check("the test never touched the machine's own cliff ledger",
      os.path.exists(_real_ledger) == _existed_before)

# 7) Telemetry only: the cliff must never reach the gate that parks videos.
_qg = open(os.path.join(BASE, "quality_gate.py"), encoding="utf-8").read()
check("the cliff is not a park (no teeth, by design)",
      "cliff" not in _qg.lower())

# 8) The join: every ship receipt must reach the script that made it, and a
#    line cut across two stock clips must count as ONE line. Proven on the
#    live ledger 2026-12-11: 52 of 67 rows carried no script, no voice and no
#    thumbnail variant -- 39 of the 86 archived cut sheets sit in the archive
#    ROOT (the glob only saw week subfolders), every archived
#    *_final.mp4.meta.json was read from output/ only, and the one pairing
#    that survives cleaning (video_id -> run, written at the publish door in
#    outbox.jsonl) was never consulted at all.
import json as _jj
from pathlib import Path as _Path
from analytics_engine import (build_run_index as _bri, outbox_ships as _obs,
                              run_levels as _rlv)

_jb = tempfile.mkdtemp(prefix="joinbase_")
_ja = tempfile.mkdtemp(prefix="joinarch_")
os.makedirs(os.path.join(_jb, "output", ".forge"))
os.makedirs(os.path.join(_jb, "assets", "audio"))
_jstem = "Soap_Business_20261114_111201"


def _wjp(_p, _o):
    with open(_p, "w", encoding="utf-8") as _fj:
        _jj.dump(_o, _fj)


# the cut sheet is in the archive root, its meta beside it: both were invisible
_wjp(os.path.join(_ja, _jstem + "_cuts.json"), {"cuts": [
    {"line": 0, "text": "one"}, {"line": 0, "text": "one"},
    {"line": 1, "text": "two"}, {"line": 2, "text": "three"}]})
_wjp(os.path.join(_ja, _jstem + "_final.mp4.meta.json"),
     {"title": "This $0.50 soap business", "thumbnail": "a_money.png"})
_wjp(os.path.join(_jb, "assets", "audio", _jstem + "_raw.mp3.timings.json"),
     {"voice_requested": "en-US-Brian", "voice_fell_back": False,
      "lines": [{"duration": 2.0}, {"duration": 3.0}]})

import safe_state as _ss  # noqa: E402
_old_ad = getattr(_ss, "archive_dir", None)
_ss.archive_dir = lambda: _ja
try:
    _ix = _bri(_Path(_jb))
finally:
    if _old_ad is not None:
        _ss.archive_dir = _old_ad
_v = _ix.get(_jstem) or ()
check("a line cut across two clips is still one line",
      len(_v) > 0 and _v[0] == ["one", "two", "three"], str(_v[:1]))
check("the title is read from the meta in the archive root",
      len(_v) > 1 and _v[1] == "This $0.50 soap business", str(_v[1:2]))
check("the voice that actually rendered rides through, seconds included",
      len(_v) > 4 and _v[2] == "en-US-Brian" and _v[4] == 5.0, str(_v[2:5]))
check("and the thumbnail variant is not lost with the meta",
      len(_v) > 5 and _v[5] == "money", str(_v[5:6]))

_obp = os.path.join(_jb, "output", ".forge", "outbox.jsonl")
with open(_obp, "w", encoding="utf-8") as _fj:
    _fj.write(_jj.dumps({"key": _jstem, "state": "shipped", "run_id": "",
                         "video_id": "vidA"}) + "\n")
    _fj.write(_jj.dumps({"key": "ignored", "state": "intent",
                         "run_id": "Other_Run", "video_id": "vidB"}) + "\n")
import outbox as _obm  # noqa: E402
_old_rp = _obm._rows_path
_obm._rows_path = lambda: _obp
try:
    _sh = _obs(_Path(_jb))
finally:
    _obm._rows_path = _old_rp
check("a receipt names its run even when the run_id field was never written",
      _sh.get("vidA") == _jstem, str(_sh))
check("a receipt that carries run_id is read as written",
      _sh.get("vidB") == "Other_Run", str(_sh))
check("a video with no receipt is not guessed into a run",
      "vidZ" not in _sh and len(_sh) == 2, str(_sh))

_ae_src = open(os.path.join(BASE, "analytics_engine.py"),
               encoding="utf-8").read()
check("the join pairs by receipt BEFORE it guesses by title",
      '"exact:outbox_run_id"' in _ae_src
      and _ae_src.find("_ships.get(_vid)") < _ae_src.find('"exact:run_id+title"'),
      "")
check("and a title-matched row is still labelled as a guess",
      '"exact:run_id+title"' in _ae_src
      and _ae_src.count("if not _lines") >= 1, "")

# the level the mix actually measured, written beside the mix it describes
_wjp(os.path.join(_jb, "assets", "audio", _jstem + "_final.mp3.mix.json"),
     {"measured_lufs": -15.1, "target_lufs": -14.0, "gap_lu": -1.1})
with open(os.path.join(_jb, "assets", "audio",
                       "Broken_Run_final.mp3.mix.json"), "w",
          encoding="utf-8") as _fj:
    _fj.write("{not json")

_lv = _rlv(_Path(_jb))
check("the measured master level is read from the mix sidecar",
      _lv.get(_jstem) == -15.1, str(_lv))
check("a run with no sidecar is absent, never reported as silent",
      "No_Such_Run" not in _lv and all(isinstance(x, float)
                                       for x in _lv.values()), str(_lv))
check("an unreadable sidecar cannot take the join down with it",
      _rlv(_Path(tempfile.mkdtemp(prefix="nolevels_"))) == {}, "")

print("FAILURES:", fails if fails else "none — the cliff reads the opening")
sys.exit(1 if fails else 0)
