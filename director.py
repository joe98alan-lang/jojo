"""JOJO Director: the brother replica that decides what gets made.

Every day: studies the YT channel FRESH (live Analytics pull, never
stale cache — mandatory updated data), debates its own findings
(bull vs bear, on the record), then issues a directive: niche + topic
+ voice + title + reasoning. The Foreman executes; the brother (owner)
overrules. IQ-190 YouTube director energy: numbers, retention, demand —
never vibes.

Outputs (output/): .directive.json (machine), .directive.txt (human),
.director_log.jsonl (daily study archive). Never raises out of CLI.
Run: python director.py --study | --issue | --show
"""
import argparse
import datetime as _dt
import json as _json
import os as _os
import re as _re
from pathlib import Path as _P

BASE = _P(__file__).resolve().parent
DIRECTIVE_JSON = BASE / "output" / ".directive.json"
DIRECTIVE_TXT = BASE / "output" / ".directive.txt"
DIRECTOR_LOG = BASE / "output" / ".director_log.jsonl"

# The lanes this channel ships. Four money-adjacent names made "wide" a lie:
# the writer, the tags, the descriptions, the categories and the voices already
# covered fitness, food and story lanes (content_gen.SCRIPT_TEMPLATES had eight
# niches while the picker had four), and nothing but this tuple kept them out.
# Twelve lanes means one lane leads every twelfth night and the channel stops
# reading like a spreadsheet. Quality gate, scout fit lists and the UI menus
# all key off this tuple now -- a lane must be wired end to end to be listed.
NICHES = ("Finance", "Business", "Tech", "Motivation",
          "Fitness", "Food", "Movies", "Stories",
          "Auto", "Travel", "Psychology", "History",
          "Sports", "People", "Animals", "Facts", "Culture")


def _today():
    try:
        return _dt.date.today().isoformat()
    except Exception:  # noqa: BLE001
        return "unknown-date"


def _api_error_text(exc) -> str:
    """Keep the one word of a Google error that says what to DO.

    str(HttpError) is the REQUEST url, so the reason Google actually returned
    ("accessNotConfigured") never reached the note -- the same line looked like a
    network fault whatever was wrong.
    """
    try:
        content = getattr(exc, "content", None)
        resp = getattr(exc, "resp", None)
        if content and resp is not None:
            import json as _j
            body = _j.loads(content.decode("utf-8", "ignore"))
            errs = (body.get("error") or {}).get("errors") or []
            reason = str(errs[0].get("reason") or "") if errs else ""
            if reason:
                return f"HttpError {getattr(resp, 'status', '?')} {reason}"
    except Exception:  # noqa: BLE001
        pass
    return str(exc)[:160]


def _unreachable_why(err: str) -> str:
    """Turn a dead channel pull into the fix, because a HOLD needs a next step."""
    low = err.lower()
    if "accessnotconfigured" in low or "has not been used in project" in low:
        return ("YouTube Analytics API is not enabled on the OAuth project "
                "(APIs & Services > Library > YouTube Analytics API > Enable)")
    if any(k in low for k in ("401", "unauthorized", "invalid_grant",
                              "invalidauthentication")):
        return "the Google grant is dead - reconnect in the Connections panel"
    if "403" in low or "permissiondenied" in low:
        return "Google refused this grant for channel data - reconnect it"
    return err[:160]


def study_channel():
    """Live channel study. Returns {'fresh': bool, 'stats': [...],
    'signals': {...}, 'note': str}. fresh=False ONLY when Google is
    unreachable — then scout-side demand carries the day, marked
    honestly. The live pull runs under a 25s leash: a stalled Google
    call used to hang a whole working day with zero visible progress.
    Never raises."""
    _out = {"fresh": False, "stats": [], "signals": {}, "note": "",
            "timed_out": False}
    try:
        import threading as _th
        import time as _tS
        _res: dict = {}
        _cancel = _th.Event()
        _t0 = _tS.time()

        def _pull():
            # Cancel token: a timed-out pull writes NOTHING. The daemon
            # may keep burning until Google answers, but its answer is
            # discarded — stale data never lands in a directive.
            try:
                import googleapiclient.discovery
                from upload_engine import get_credentials
                from analytics_engine import fetch_stats
                from proc import build_google as _bgD
                _creds = get_credentials()
                _yt = _bgD("youtube", "v3", _creds)
                _an = _bgD("youtubeAnalytics", "v2", _creds)
                _stats = fetch_stats(_yt, _an) or []
                if _cancel.is_set():
                    return  # timed out: discard, write nothing
                _res["stats"] = _stats
            except Exception as e:  # noqa: BLE001
                if not _cancel.is_set():
                    _res["error"] = _api_error_text(e)
        _t = _th.Thread(target=_pull, daemon=True)
        _t.start()
        _t.join(timeout=25)
        if _t.is_alive():
            # Timeout: cancel the token, log the orphan's death sentence.
            _cancel.set()
            _out["timed_out"] = True
            _out["note"] = ("channel pull timed out after 25s — "
                            "demand-side study only")
            try:
                from failreceipt import emit as _emitT
                _emitT("director",
                       "channel pull orphaned after 25s (token cancelled, "
                       "late result discarded)",
                       "demand-side study only", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
        elif _res.get("error"):
            _why = _unreachable_why(_res["error"])
            _out["note"] = (f"channel unreachable ({_why}) "
                            f"— demand-side study only")
            try:
                from failreceipt import emit as _emitU
                _emitU("director", f"channel pull refused: {_res['error']}",
                       "every pick will HOLD on the fresh leg", -1.0, _why)
            except Exception:  # noqa: BLE001
                pass
        else:
            _out["stats"] = _res.get("stats", [])
            _out["fresh"] = True
            _out["note"] = (f"live pull: {len(_out['stats'])} videos, "
                            f"{_today()}")
        try:
            from analytics_engine import load_signals
            _out["signals"] = load_signals() or {}
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        _out["note"] = (f"channel study failed ({str(e)[:100]}) — "
                        f"demand-side study only")
        try:
            from analytics_engine import load_signals
            _out["signals"] = load_signals() or {}
        except Exception:  # noqa: BLE001
            pass
    return _out


#: A directive that never became a video is not "served". It gets a same-day
#: anti-spin so one shift cannot re-chew the same pick, and the topic is back
#: on the shelf tomorrow. Measured 2026-12-16 on the live served log: all 9
#: cores inside the seven-day window were buried by issues that produced
#: nothing, against a diet shelf of ten rows — the window was eating the shelf
#: faster than the machine could empty it, which is how a two-day drought ends
#: with "every pick held". Cross-day retry of a topic that actually failed is
#: the failure board's job (failure_cores), and that one reads the CAUSE.
ISSUE_COOLDOWN_DAYS = 0

#: How many times ONE CALENDAR DAY may point at the same subject before the
#: clock calls it spun. Measured 2026-12-16 03:25, shift 14: the forced re-cut
#: DID run ("Diet shelf re-cut: 9 live rows") and came back with the SAME nine
#: topics, and `date >= today` held every one of them because shift 12 had
#: issued them hours earlier. A pick that died at the script door buried its own
#: subject for the rest of the night, so the machine could not run twice in a
#: day: nine dead picks, zero videos, and "needs fresh research" aimed at a
#: source that only ever returns those nine. The anti-spin the comment above
#: asks for is per RUN, not per DAY — this run may never re-chew its own pick,
#: and the day may try a subject `ISSUE_RETRY_CAP` times before it counts as
#: spun. A topic that actually SHIPPED keeps the full seven-day window no
#: matter who ran.
ISSUE_RETRY_CAP = 2

#: One identity for this process. Three attempts inside one shift are one run;
#: tonight's next shift is a different run.
RUN_ID = f"{int(_dt.datetime.now().timestamp())}-{_os.getpid()}"


def served_state(topic: str, days: int = 7) -> dict:
    """Everything the variety clock knows about this core. Never raises.

    {"delivered": bool, "issues_today": int, "issues_this_run": int,
     "last": str} — and {} when the question cannot be answered (no core, no
    clock file). `served_recently` is the yes/no face of this; the pick lane
    needs the COUNTS, because "held by the clock" and "already shipped this
    week" are different decisions with different fixes.
    """
    try:
        import json as _js3
        from content_gen import topic_core as _tc3
        _core = _tc3(topic or "")
        if not _core:
            return {}
        _p = _served_path()
        if not _os.path.exists(_p):
            return {}
        _today = (_dt.date.today()
                  - _dt.timedelta(days=max(0, ISSUE_COOLDOWN_DAYS))
                  ).isoformat()
        _ship_cut = (_dt.date.today()
                     - _dt.timedelta(days=max(1, days))).isoformat()
        _st = {"delivered": False, "issues_today": 0,
               "issues_this_run": 0, "holds_this_run": 0, "last": ""}
        for _ln in open(_p, encoding="utf-8"):
            try:
                _r = _js3.loads(_ln)
                if str(_r.get("core", "")) != _core:
                    continue
                _d = str(_r.get("date", ""))
                if _d > _st["last"]:
                    _st["last"] = _d
                if _r.get("delivered"):
                    if _d >= _ship_cut:
                        _st["delivered"] = True
                elif _d >= _today:
                    if _r.get("hold"):
                        # A door-hold is this RUN failing to look further, and
                        # nothing else. It must not spend the day's two tries:
                        # measured 2026-12-16 11:14, the strongest-evidence row
                        # on the stories shelf was held three times in one
                        # shift by a broken source count, and had it also eaten
                        # the day budget the shelf would have been silent for
                        # the rest of the night for a reason that was the
                        # machine's own arithmetic.
                        if str(_r.get("run", "")) == RUN_ID:
                            _st["holds_this_run"] += 1
                            _st["issues_this_run"] += 1
                        continue
                    _st["issues_today"] += 1
                    if str(_r.get("run", "")) == RUN_ID:
                        _st["issues_this_run"] += 1
            except Exception:  # noqa: BLE001
                continue
        return _st
    except Exception:  # noqa: BLE001
        return {}


def served_recently(topic: str, days: int = 7) -> bool:
    """HONESTY-3 variety bite: is this core unofferable right now?
    A video that shipped holds the window. A directive that produced nothing
    holds THIS run always and the day up to ISSUE_RETRY_CAP times. Never
    raises."""
    try:
        _st = served_state(topic, days)
        if not _st:
            return False
        if _st.get("delivered") or _st.get("issues_this_run"):
            return True
        return int(_st.get("issues_today", 0)) >= ISSUE_RETRY_CAP
    except Exception:  # noqa: BLE001
        return False


def _served_path() -> str:
    """Where the variety clock lives.

    JOJO_STATE_DIR is the one sandbox pointer the house already uses
    (image_engine._state_dir, studio_agents._state_dir, reels_engine). The
    clock used to be pinned to `dirname(__file__)/output`, so any suite that
    IMPORTED director -- instead of copying it -- filed its fixtures into the
    live channel's memory: measured 2026-12-16, output/.served.jsonl carried
    79 rows for the same invented core, each marked delivered, and
    served_recently then buried that topic for a week of real shifts. Resolved
    per call, never cached in a module constant.
    """
    import os as _oS2
    _d = (_oS2.environ.get("JOJO_STATE_DIR", "") or "").strip()
    if _d:
        return _oS2.path.join(_oS2.path.expanduser(_d), ".served.jsonl")
    return _oS2.path.join(_oS2.path.dirname(_oS2.path.abspath(__file__)),
                          "output", ".served.jsonl")


def mark_served(topic: str, delivered: bool = False,
                video_id: str = "", hold: bool = False) -> None:
    """Record a served topic core + date. Never raises.

    delivered=False means "the director pointed at this topic"; True means a
    video of it reached the channel. served_recently gives those two different
    windows, so a failed night cannot bury a subject for a week.

    hold=True is a third thing: the pick reached the quorum door and the door
    said no. It is written so THIS SHIFT stops being offered the same row
    three times (measured 2026-12-16: `SHIP_ATTEMPTS` collapsed into one pick
    tried thrice, and the verdict reported three held picks to a man who had
    been shown one), and it is deliberately invisible to the day's retry
    budget, because a hold that produced no video is not a subject the channel
    has spent.
    """
    try:
        import datetime as _dtM
        import json as _jsM
        from content_gen import topic_core as _tcM
        _core = _tcM(topic or "")
        if not _core:
            return
        _row = {"core": _core, "topic": str(topic or "")[:80],
                "date": _dtM.date.today().isoformat(),
                "run": RUN_ID, "delivered": bool(delivered)}
        if hold:
            _row["hold"] = True
        if delivered and str(video_id or "").strip():
            # A delivery claim has to name the video it is about. The only
            # alternative is fuzzy-matching the clock's topic against the
            # upload ledger's YouTube title, and those are different
            # sentences: measured 2026-12-16 the ledger row for the one public
            # video reads "How do 33 million people earn money online from
            # home?" while the clock row reads "Earn Money Online : 2 New
            # Methods" -- so the quarantine that moves "delivered rows with no
            # upload behind them" would have buried the real delivery and kept
            # two invented fixtures beside it.
            _row["video"] = str(video_id).strip()
        with open(_served_path(), "a", encoding="utf-8") as _f:
            _f.write(_jsM.dumps(_row) + "\n")
    except Exception:  # noqa: BLE001
        pass


def mark_delivered(topic: str, video_id: str = "") -> None:
    """A video of this topic is public. Opens the full variety window for its
    core. Called from the upload lane only, never from the pick lane."""
    mark_served(topic, delivered=True, video_id=video_id)


#: The diet shelf is a snapshot of the keyless sources, and a snapshot stops
#: describing demand at some point. Measured 2026-12-16: the shelf in
#: output/.forge/diet_top10.json was cut 2026-10-07 and nothing in production
#: ever re-cut it, so the fallback lane served 70-day-old cohorts for two
#: nights. A live join_topics for finance takes ~16s and returns 9 rows with
#: real author counts; one day is the most the machine may run on fumes.
DIET_MAX_AGE_H = 20

#: Niches whose fresh-but-addressless snapshot already earned a re-cut in THIS
#: process. A stale-by-age shelf re-cuts itself out of trouble, because a
#: successful re-cut rewrites the file and resets the clock. An addressless one
#: does not: when the demand lane can only offer keyless rows the new snapshot is
#: addressless too, so the test stays true forever and every call spends 16+
#: seconds on the network. Measured 2026-12-17: that loop alone pushed the
#: front-door suite past its 900-second budget. One attempt per niche per run,
#: then the stale shelf and a printed line about it.
_ADDR_RECUT_TRIED: set = set()


def diet_shelf(niche: str, force: bool = False) -> list:
    """Rows for `niche` from output/.forge/diet_top10.json, re-cut when the
    snapshot is stale or the niche has no rows.

    `force` skips the age test: exhaustion of the ROWS is a different fact from
    exhaustion of the SNAPSHOT, and only the second one justifies a re-cut.

    A refresh that cannot run leaves the old rows on the table with one printed
    line saying they are stale — an unrefreshable shelf is still better than a
    silent exhaustion, and worse than a fresh one, and the log says which.
    Never raises, never invents a topic.
    """
    _nk = str(niche or "finance").lower()
    _out = {}
    try:
        import json as _jsA
        _p = BASE / "output" / ".forge" / "diet_top10.json"
        if _p.exists():
            _out = _jsA.loads(_p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        _out = {}

    def _rows(_d):
        try:
            return list((_d.get("rows") or {}).get(_nk) or [])
        except Exception:  # noqa: BLE001
            return []

    def _age_h(_d):
        try:
            import datetime as _dtA
            _at = str(((_d.get("meta") or {}).get(_nk) or {})
                      .get("at", ""))
            if not _at:
                return 1e9
            return (_dtA.datetime.now() -
                    _dtA.datetime.fromisoformat(_at)).total_seconds() / 3600.0
        except Exception:  # noqa: BLE001
            return 1e9

    def _has_addr(_d):
        """Whether the rows on this snapshot still name the video they came from.

        The address law landed 2026-12-17: a row cut before it carries a view
        count and no id, so no pick from it can ever watch its own source -- the
        ship path watches whatever a word-ranked shelf offers instead, which is
        how a silent notebook-making film became "the source" behind a
        plastic-recycling short at 03:37. Age is not the only thing that makes a
        shelf unusable, so it is not the only thing that justifies a re-cut.
        """
        try:
            return any((isinstance(_r, dict)
                        and ((_r.get("demand") or {}).get("src") or {})
                        .get("vid")) for _r in (_rows(_d) or []))
        except Exception:  # noqa: BLE001
            return False

    _why_recut = ""
    if _rows(_out) and not force and _age_h(_out) <= DIET_MAX_AGE_H:
        if _has_addr(_out):
            return _rows(_out)
        if _nk in _ADDR_RECUT_TRIED:
            print(f"   Diet shelf for '{_nk}' is addressless and was already "
                  "re-cut this run — using it for the words it has; a pick "
                  "still gets a watched source from the niche shelf, just not "
                  "its own film.")
            return _rows(_out)
        _ADDR_RECUT_TRIED.add(_nk)
        _why_recut = "because no row on it carries the video it was cut from"
    _stale = _rows(_out)
    try:
        from scout_diet import main as _diet_main
        if _why_recut:
            print(f"   Diet shelf for '{_nk}' is fresh but addressless -- "
                  "re-cutting it now (keyless sources, ~16s), "
                  + _why_recut + ".")
        else:
            print(f"   Diet shelf is {int(_age_h(_out))}h old for '{_nk}' -- "
                  f"re-cutting it now (keyless sources, ~16s)"
                  + (" because every row on it is spent." if force else "."))
        _fresh = _diet_main((_nk,)) or {}
        _new = _rows(_fresh)
        if _new:
            print(f"   Diet shelf re-cut: {len(_new)} live rows.")
            return _new
        print("   Diet re-cut returned no rows — using the stale shelf, "
              "receipted as stale, not as fresh demand.")
    except Exception as _eR:  # noqa: BLE001
        print(f"   Diet shelf could not be re-cut ({str(_eR)[:70]}) — using "
              f"the stale shelf and saying so.")
    return _stale


def _veto(where: str, topic: str, why: str, kind: str = "VETO") -> None:
    """One sanitized line naming why a shelf row was not picked — or why it is
    being picked AGAIN.

    Measured 2026-12-16 03:06: the shift printed "no demand found" and
    "HOLD — shelf exhausted" over a shelf of nine rows, because every veto in
    the loop except the lane hold was a bare `continue`. A refusal the log
    cannot name is indistinguishable from a bug, and the owner audits by
    reading. Never raises.
    """
    try:
        print("   " + kind + " " + where + ": " + "".join(
            _c for _c in f"{str(topic)[:46]} -> {why}"
            if _c >= " " or _c == "\t")[:150])
    except Exception:  # noqa: BLE001
        pass


def _lead_niche(best: str = "") -> str:
    """Which niche leads this shift's pick. The channel is not a money channel.

    Measured 2026-12-16: NICHES names four lanes, the diet shelf carried rows
    for finance only (9), and every night sent those same scraped money
    headlines through the same gate -- 7 "shelf exhausted" decisions across two
    nights, and the one public video titled after somebody else's headline.
    Demand data still gets a vote: the scout's best niche wins only when it is
    clearly richer than the day's rotation.
    """
    try:
        import datetime as _dtN
        _pool = [n for n in NICHES if diet_shelf(n)]
        if not _pool:
            return str(best or NICHES[0])
        _lead = _pool[_dtN.date.today().toordinal() % len(_pool)]
        # No demand boost: with nine finance rows against three motivation
        # rows, any "clearly richer" tie-break hands every night back to
        # money, which is the exact failure being repaired here. The scout's
        # best niche still leads when it is the only lane with rows on disk.
        return _lead
    except Exception:  # noqa: BLE001
        return str(best or NICHES[0])


def diet_pick(niche: str) -> tuple:
    """(topic, why, evidence, rows_seen) from the keyless diet shelf.

    Demand-led and contrarian rows first, low-confidence rows as the tagged
    last resort, nothing last. Never defaults to a shipped title, never invents
    a topic, never raises.

    EXHAUSTION IS THE TRIGGER TO RE-CUT, NOT THE TRIGGER TO QUIT. The shelf is
    a snapshot of research, and its cooldowns are real: a topic the machine
    pointed at today cannot be pointed at again today. Measured 2026-12-16 at
    03:06, the 01:40 snapshot was 5.5h old -- inside DIET_MAX_AGE_H, so
    diet_shelf() handed back the same nine rows shift 12 had already burned --
    every one held by the variety clock, and the machine printed "needs fresh
    research, not a rerun" and then did no research. When the rows on disk are
    spent, this asks the shelf for new ones once before calling the night
    exhausted.
    """
    from scout_engine import lane_hold
    try:
        from main import is_shipped_to_youtube as _shipped
    except Exception:  # noqa: BLE001
        _shipped = lambda _t: False  # noqa: E731
    try:
        # A headline with no nameable subject cannot be sourced at any depth.
        # The ship attempt already knows this and refuses it -- after the pick
        # has been marked served and one of three attempts has been spent
        # (measured 2026-12-16, shift 17: "Easy way to make $$$ without much
        # money" died on exactly that line). Saying it at the shelf instead
        # costs a text call and no attempt, and it is free because main is
        # imported here anyway.
        from main import headline_subjects as _hs
    except Exception:  # noqa: BLE001
        _hs = lambda _t: ["unmeasured"]  # noqa: E731
    try:
        from content_gen import is_test_waste as _wst
    except Exception:  # noqa: BLE001
        _wst = lambda _t: False  # noqa: E731
    try:
        from content_gen import mocks_subject as _knd
    except Exception:  # noqa: BLE001
        _knd = lambda _t: False  # noqa: E731
    try:
        from content_gen import headline_language as _lang
    except Exception:  # noqa: BLE001
        _lang = lambda _t: (True, "unmeasured")  # noqa: E731

    def _scan(_rows, _tag, _ok):
        _cands = []
        for _row in _rows or []:
            try:
                _dt = str(_row.get("topic", ""))
                _co = str((_row.get("demand") or {}).get("cohort", ""))
                if not _dt:
                    continue
                if not _hs(_dt):
                    _veto(_tag, _dt, "headline is page chrome, not a subject")
                    continue
                if _knd(_dt):
                    # A subject whose hook is a person's humiliation is not a
                    # wide lane, it is a cheap one. Vetoed at the shelf so it
                    # costs a pick and never an attempt.
                    _veto(_tag, _dt, "the click is somebody being the joke")
                    continue
                if not _lang(_dt)[0]:
                    # A transliterated headline cannot be spoken to this
                    # channel's viewers. Measured 2026-12-17 03:37: the pick
                    # "recycle Dana marking plastic ki small business ideas"
                    # (5.4M views) cost a whole attempt and came out titled
                    # "How to recycle Dana marking plastic". One row in 88 on
                    # tonight's shelf was this shape, so the lane loses nothing.
                    _veto(_tag, _dt, _lang(_dt)[1])
                    continue
                try:
                    _hl = lane_hold(_dt)
                except Exception:  # noqa: BLE001
                    _hl = ""
                if _hl:
                    _veto(_tag, _dt, "held lane: " + str(_hl)[:70])
                    continue
                if _wst(_dt):
                    _veto(_tag, _dt, "test waste is never a directive")
                    continue
                try:
                    if _shipped(_dt):
                        _veto(_tag, _dt, "already on the channel")
                        continue
                except Exception as _eS:  # noqa: BLE001
                    _veto(_tag, _dt, f"shipped check DARK: {_eS!r}"[:70])
                    continue
                if _co not in _ok:
                    _veto(_tag, _dt, f"cohort {_co!r} not in this pass")
                    continue
                try:
                    _st = served_state(_dt, 7)
                    if int(_st.get("holds_this_run", 0) or 0) >= 1:
                        # THIS shift already stood this row in front of the
                        # door and the door said no. Offering it a second time
                        # is not a new attempt: measured 2026-12-16 11:14 the
                        # shift reported three held picks and had been shown one
                        # topic, and the number that condemned it (a source
                        # count that could not add up six articles) was the
                        # machine's own arithmetic, not the shelf's fault.
                        _veto(_tag, _dt, "held at the door earlier this shift "
                                    "-- asking the shelf for something else")
                        continue
                    if served_recently(_dt, 7):
                        _veto(_tag, _dt, "issued this run, shipped this week, "
                                    "or tried twice today")
                        continue
                    if int(_st.get("issues_today", 0) or 0) >= 1:
                        # A pick an EARLIER shift made today that produced no
                        # video. Saying so in the log is the difference between
                        # a retry and a repeat.
                        _veto(_tag, _dt, "retry: tried today by an earlier "
                                         "shift, never delivered", "RETRY")
                except Exception as _eC:  # noqa: BLE001
                    _veto(_tag, _dt, f"variety clock DARK: {_eC!r}"[:70])
                    continue
                # The quorum reads numbers, and a diet row carries its numbers
                # in a shape the scout lane does not: authors that published the
                # topic plus the rss hits. Translating them here is what lets a
                # diet pick be judged on evidence instead of on an empty dict
                # that always says "sources" missing.
                _ev = {}
                try:
                    from scout_diet import demand_depth as _dd
                    _ev = {"depth": _dd(_row),
                           "supply": int(_row.get("supply") or -1),
                           # The address rides up to `decide()`, which puts it in
                           # the directive as `source`. Dropped here, the ship
                           # path has a headline and a view count and nothing to
                           # open -- see `diet_shelf`.
                           "src": dict(((_row.get("demand") or {})
                                        .get("src") or {}))}
                except Exception:  # noqa: BLE001
                    _ev = {}
                _cands.append((_dt, f"diet shelf [{_co}]: "
                               f"{(_row.get('demand') or {}).get('why', '')[:100]}",
                               _ev))
            except Exception:  # noqa: BLE001
                continue
        # PICK WHAT CAN LEAVE THE SHELF. The rows arrive in the shelf's own
        # order (strongest internal score first) and this used to hand back the
        # first survivor, which means one thin row at the top of the list spent
        # the shift: at 11:14 the stories shelf had "Most horrifying TRUE story"
        # ahead of rows that carried more demand, and the shift held on it three
        # times while the shelf still had candidates behind it. Order still
        # decides WITHIN the group that can clear the door; a row that cannot
        # clear it is only ever picked when nothing else on the shelf can, and
        # then the HOLD names the reason honestly. The door itself is untouched.
        _strong = [c for c in _cands
                   if int((c[2] or {}).get("depth", 0) or 0) >= QUORUM_SOURCES]
        if _strong:
            # A row whose viral video can actually be opened beats a row one
            # place earlier in the shelf's order: the shift then learns the shape
            # of a film it watched, instead of writing about a headline and
            # borrowing a stranger's cut rhythm. Sort is stable, so the shelf
            # still decides every tie.
            _strong.sort(key=lambda c: 0 if str(((c[2] or {}).get("src")
                                                or {}).get("vid") or "") else 1)
            return _strong[0]
        if _cands:
            # Nothing on this lane can clear the door. Say so IN THE ROW, because
            # the caller is about to spend a ship attempt on it: measured
            # 2026-12-17, two of three attempts took depth-0 rows from a spent
            # Auto shelf, held at the quorum, and the shift never looked at the
            # depth-7 rows sitting on five other lanes. The row is still handed
            # up — a lane with a weak row is still a lane — but it goes up
            # labelled, so the attempt is only spent after the other lanes are
            # asked. The door and its bar are untouched.
            _ev0 = dict(_cands[0][2] or {})
            _ev0["clearable"] = False
            return (_cands[0][0], _cands[0][1], _ev0)
        return ("", "", {})

    _rows = diet_shelf(niche)
    _t, _w, _ev = _scan(_rows, "diet shelf", ("demand-led", "contrarian"))
    if not _t:
        _t, _w, _ev = _scan(_rows, "diet shelf (last resort)",
                            ("low-confidence",))
        if _t:
            try:
                from failreceipt import emit_note as _emitD
                _emitD("scout-diet",
                       "low-confidence fallback used",
                       _t[:80], -1.0, niche)
            except Exception:  # noqa: BLE001
                pass
    if _t:
        return _t, _w, _ev, len(_rows or [])
    print("   Diet shelf spent (every row vetoed above) -- re-cutting it "
          "now instead of holding the night.")
    _fresh = diet_shelf(niche, force=True)
    if _fresh and _fresh != _rows:
        _t, _w, _ev = _scan(_fresh, "diet re-cut",
                            ("demand-led", "contrarian"))
        if not _t:
            _t, _w, _ev = _scan(_fresh, "diet re-cut (last resort)",
                                ("low-confidence",))
            if _t:
                try:
                    from failreceipt import emit_note as _emitF
                    _emitF("scout-diet",
                           "low-confidence fallback used "
                                         "(after re-cut)", _t[:80], -1.0, niche)
                except Exception:  # noqa: BLE001
                    pass
    return _t, _w, _ev, len(_fresh or []) or len(_rows or [])


#: How many independent demand signals a pick must carry to leave the shelf.
#: Named here because two places need the same number: the door (fresh_quorum)
#: and the picker (diet_pick._scan), which must not spend a shift's three
#: attempts on a row it can see cannot pass. One number, one place to change it.
QUORUM_SOURCES = 3


def _shelf_rows_on_disk(niche: str) -> list:
    """Rows already written for `niche`, with no refresh and no network.

    `diet_shelf` is the right reader for a pick, and the wrong one for a survey:
    it re-cuts a stale lane (~16s of keyless fetching each), so asking seventeen
    lanes "do you have anything strong?" would spend the shift fetching before it
    shipped. This only answers what is already on the table. Never raises.
    """
    try:
        import json as _jsD
        _p = BASE / "output" / ".forge" / "diet_top10.json"
        if not _p.exists():
            return []
        _d = _jsD.loads(_p.read_text(encoding="utf-8")) or {}
        return list((_d.get("rows") or {}).get(str(niche or "").lower()) or [])
    except Exception:  # noqa: BLE001
        return []


def clearable_elsewhere(niche: str, try_limit: int = 4):
    """A pick from ANOTHER diet lane that clears the door, or None.

    Called when this lane's only survivor cannot. Measured 2026-12-17 02:19-02:31,
    one shift: attempt 1 parked on a coverage blind spot, then attempts 2 and 3
    each took a depth-0 row off the spent Auto shelf -- "why mechanics are leaving
    the business" and "How to Restore Dents and Dings in Your Car", both
    `rss r:0/g:0`, zero distinct authors -- and held at the quorum, while the same
    snapshot on disk carried depth-7 demand-led rows in culture, history,
    psychology, sports and animals. The cross-lane escape existed only for a lane
    that returned NO topic at all, so a lane returning a doomed topic spent the
    attempt instead of the lane.

    This never lowers the bar: the crossing row must clear QUORUM_SOURCES on
    today's arithmetic, and it still faces `fresh_quorum` (twin, muzzle, supply,
    fresh channel data) afterwards exactly like any other pick. Which lanes are
    WORTH ASKING is decided from rows already on disk, so a starved channel costs
    reads; the lane that turns out to have a strong row is then scanned by
    `diet_pick`, with its normal vetoes and its normal stale-shelf re-cut, and at
    most `try_limit` lanes are asked. None means the HOLD stands.
    """
    try:
        from scout_diet import demand_depth as _ddX
    except Exception:  # noqa: BLE001
        return None
    try:
        _lanes = [n for n in NICHES
                  if str(n).lower() != str(niche or "").lower()
                  and any(int(_ddX(r) or 0) >= QUORUM_SOURCES
                          for r in _shelf_rows_on_disk(n))]
    except Exception:  # noqa: BLE001
        return None
    for _alt in sorted(_lanes, key=lambda n: str(n))[:max(0, int(try_limit))]:
        try:
            _t, _w, _ev, _seen = diet_pick(_alt)
        except Exception:  # noqa: BLE001
            continue
        if _t and (_ev or {}).get("clearable", True) and int(
                (_ev or {}).get("depth", 0) or 0) >= QUORUM_SOURCES:
            return _t, _w, _ev, _alt
    return None


def fresh_quorum(topic: str, niche: str, study: dict,
                 evidence: dict = None) -> dict:
    """Fresh-quorum rule: a pick ships only quoromed — fresh channel
    data + 3+ demand sources + renderable supply + twin/muzzle PASS.
    Voice rank joins 10/07 (frozen till then, noted not skipped).
    Unquoromed = lab lane or HOLD, never ship. Returns
    {quoromed, checks}. Never raises."""
    _c = {"fresh": False, "sources": False, "supply": False,
          "twin": False, "muzzle": False, "voice": "pending-10/07"}
    try:
        _c["fresh"] = bool((study or {}).get("fresh"))
    except Exception:  # noqa: BLE001
        pass
    try:
        _e = evidence or {}
        _c["sources"] = int(_e.get("depth", 0) or 0) >= QUORUM_SOURCES
    except Exception:  # noqa: BLE001
        pass
    try:
        _c["supply"] = int((_e or {}).get("supply", -1) or -1) != 0
    except Exception:  # noqa: BLE001
        pass
    try:
        from content_gen import topic_twins as _twQ
        from main import load_youtube_titles as _lytQ
        _c["twin"] = not _twQ(topic or "", _lytQ())
    except Exception:  # noqa: BLE001
        pass
    try:
        from content_gen import title_taste as _ttQ
        _ok, _ = _ttQ(topic or "")
        _c["muzzle"] = bool(_ok)
    except Exception:  # noqa: BLE001
        pass
    _c["quoromed"] = bool(_c["fresh"] and _c["sources"] and
                          _c["supply"] and _c["twin"] and _c["muzzle"])
    return _c


def deshouted_pick(topic: str) -> str:
    """A pick the taste gate refuses for SHOUTING is a title problem, not a
    topic problem: the claim is intact, the casing is not.

    Measured 2026-12-16 01:40 on the live shift: three picks, three HOLDs, no
    media, and the only failed quorum check was "muzzle" -- on "The EASIEST WAY
    to make MONEY on YouTube!". The machine threw away the night over three
    capital letters it was fully able to lower. Returns the repaired title only
    when the SAME gate passes it, so a title that still shouts, still stuffs
    keywords, or opens like a step instruction comes back untouched and the HOLD
    stands with its reason. This never relaxes the tooth; it answers it.
    Pure, never raises."""
    try:
        from content_gen import deshout as _dsP, title_taste as _ttP
        _ok, _ = _ttP(topic or "")
        if _ok:
            return topic
        _fx = _dsP(topic or "")
        _ok2, _ = _ttP(_fx)
        return _fx if _fx and _ok2 else topic
    except Exception:  # noqa: BLE001
        return topic


def findings(study: dict) -> dict:
    """Bull-vs-bear material: winners, losers, cadence. Never raises."""
    _f = {"winners": [], "losers": [], "best_niche": "Finance",
          "lines": []}
    try:
        _stats = study.get("stats") or []
        for _s in _stats:
            _r = float(_s.get("retention_pct") or 0)
            (_f["winners"] if _r >= 40 else _f["losers"]).append(
                (_s.get("title", "?"), _r, _s.get("views", 0)))
        _f["winners"].sort(key=lambda x: -x[1])
        _f["losers"].sort(key=lambda x: x[1])
        # Niche of the top winner (title keywords → niche).
        try:
            from content_gen import NICHE_KEYWORDS as _NK
        except Exception:  # noqa: BLE001
            _NK = {}
        if _f["winners"]:
            _top = (_f["winners"][0][0] or "").lower().split()
            _best, _bestn = "Finance", -1
            for _n, _kws in (_NK or {}).items():
                _n2 = sum(1 for w in _top if w in [k.lower() for k in
                                                   _kws])
                if _n2 > _bestn:
                    _best, _bestn = _n, _n2
            _f["best_niche"] = _best.capitalize()
        _f["lines"].append(
            f"{len(_f['winners'])} winner(s) ≥40% retention, "
            f"{len(_f['losers'])} need hook surgery")
    except Exception:  # noqa: BLE001
        pass
    return _f


def _topic_shipped_file(topic: str) -> str:
    """Final filename this topic already produced, or ''. File-level twin
    guard: title-twins miss same-topic reruns when shipped titles differ
    from topics — then template scripts recycle lines and die at the
    script gate AFTER burning a minute and filing failure lessons.
    Never raises."""
    try:
        import re as _re2
        _core = _re2.sub(r"[^a-z0-9]", "", str(topic or "").lower())
        if not _core:
            return ""
        _out = BASE / "output"
        if not _out.exists():
            return ""
        for _p in sorted(_out.glob("*_final.mp4"),
                         key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                _stem = _re2.sub(r"[^a-z0-9]", "", _p.stem.lower())
            except Exception:  # noqa: BLE001
                continue
            if _core and _core in _stem:
                return _p.name
    except Exception:  # noqa: BLE001
        pass
    return ""


#: How long a failed run keeps its topic off the shelf, by the reason it
#: failed for. Measured 2026-12-16: five topics sat on the failure board and
#: every one of them died inside the factory, not on its subject -- one had a
#: fully sourced 8-line script killed by a regex that swallowed a sentence's
#: full stop (fixed that same night), and another burned five lookup reads on
#: the words "Closing" and "Home". A week-long ban for a fault this side of the
#: topic's fault forever. So only one class keeps its week: an evidence drought,
#: where the pages hold nothing at all on the subject -- a fact about the topic
#: that a night of code changes cannot fix. A teeth refusal, an upload park, a
#: render that died, or a failure nobody explained are the machine's fault and
#: keep one day: long enough that a night cannot spin on the same dead end, short
#: enough that a fixed bug reopens the topic it wrongly buried.
FAIL_TOPIC_DAYS = 7
FAIL_MACHINE_DAYS = 1
_TOPIC_CAUSES = ("evidence-drought",)
_FAIL_RE = _re.compile(r"pipeline failed on '(?P<t>.*?)'"
                       r"(?:\s*::\s*(?P<c>.*))?$", _re.S)


def failure_cores(lessons, today=None) -> set:
    """Topic cores the pick lane must not re-serve right now. Never raises.

    `lessons` is studio_agents.load_lessons(); each entry needs a `lesson`
    ("pipeline failed on 'X' :: cause") and the `time` the crew wrote it.
    Lessons the older code filed without a cause are machine-caused: an
    unexplained failure is not evidence that the SUBJECT is bad.
    """
    try:
        from content_gen import topic_core as _tc
    except Exception:  # noqa: BLE001
        return set()
    _out = set()
    _today = today or _dt.date.today()
    for _e in list(lessons or []):
        try:
            _m = _FAIL_RE.search(" ".join(str((_e or {}).get("lesson")
                                              or "").split()).strip())
            if not _m:
                continue
            _cause = str(_m.group("c") or "").strip().lower()
            _days = (FAIL_TOPIC_DAYS
                     if any(_k in _cause for _k in _TOPIC_CAUSES)
                     else FAIL_MACHINE_DAYS)
            _age = (_today - _dt.date.fromisoformat(
                str(_e.get("time") or "")[:10])).days
        except Exception:  # noqa: BLE001
            continue
        if 0 <= _age < _days:
            _out.add(_tc(str(_m.group("t"))[:80]))
    return _out


def debate_findings(study: dict, found: dict) -> dict:
    """Bull vs bear, on the record. Returns {'verdict', 'bull', 'bear'}.
    Never raises."""
    try:
        _w = found.get("winners")[:3]
        _l = found.get("losers")[:3]
        _bull = ("Double down: " +
                 (", ".join(f"{t[:40]} ({r:.0f}%)" for t, r, _ in _w)
                  if _w else "no proven winners yet — scout decides"))
        _bear = ("Fix or rotate: " +
                 (", ".join(f"{t[:40]} ({r:.0f}%)" for t, r, _ in _l)
                  if _l else "no losers on the board"))
        if _w and _l and _w[0][1] >= 55:
            _verdict = (f"ride the winner ({_w[0][0][:50]}); park losers "
                        f"until hooks are rewritten")
        elif _w:
            _verdict = "lean winners, test one fresh angle beside them"
        else:
            _verdict = ("no channel proof yet — fresh scouted demand "
                        "picks, retention judges in 48h")
        if not study.get("fresh"):
            _verdict += " [caution: channel data stale/unreachable]"
        print("\n--- DIRECTOR DEBATE ---")
        print(f"   BULL: {_bull}")
        print(f"   BEAR: {_bear}")
        print(f"   RULING: {_verdict}")
        return {"verdict": _verdict, "bull": _bull, "bear": _bear}
    except Exception:  # noqa: BLE001
        return {"verdict": "scout decides", "bull": "", "bear": ""}


def decide() -> dict:
    """Study → findings → debate → directive dict. Never raises out
    (returns a scout-only directive when Google is down)."""
    try:
        _study = study_channel()
        _found = findings(_study)
        _deb = debate_findings(_study, _found)
        # R-2 fresh math: hash the study inputs. A duplicate verdict on
        # identical inputs is stale math with a new date — HOLD +
        # re-study instead of shipping yesterday's ruling again.
        try:
            import hashlib as _hhR
            _sig = _hhR.sha256(_json.dumps({
                "stats": [(str(_s.get("title", "")),
                           str(_s.get("views", 0)))
                          for _s in (_study.get("stats", []) or [])],
                "fresh": bool(_study.get("fresh"))}).encode(
                    "utf-8")).hexdigest()[:16]
        except Exception:  # noqa: BLE001
            _sig = ""
        _dupe = False
        _prev_topic = ""
        _hash_match = False
        try:
            if DIRECTIVE_JSON.exists() and _sig:
                _prev = _json.loads(DIRECTIVE_JSON.read_text(
                    encoding="utf-8")) or {}
                if _prev.get("study_hash") == _sig and \
                        _prev.get("topic"):
                    # Same inputs is only half the crime: HOLD needs the
                    # same verdict too (identical math shipping an
                    # identical topic). A fresh scout pick on stale
                    # inputs still works — flagged, not held.
                    _prev_topic = str(_prev.get("topic", ""))
                    _hash_match = True
        except Exception:  # noqa: BLE001
            pass
        _niche = _lead_niche(_found.get("best_niche", ""))
        # Demand side: top niche-fit scout pick for the winning niche.
        # Twin law: only the YOUTUBE channel blocks — local-only finals
        # are drafts, free to re-shoot. Failure memory: topics that died
        # in the last 7 days don't get re-picked to burn quota again.
        _topic, _why = "", ""
        _qev = {}
        try:
            from scout_engine import (scout_with_evidence, _niche_fit,
                                      lane_hold)
            from main import is_shipped_to_youtube
            _failed = set()
            try:
                from studio_agents import load_lessons as _ll
                _failed = failure_cores(_ll(200) or [])
            except Exception:  # noqa: BLE001
                pass
            for _t, _e in scout_with_evidence(_niche, 5, "youtube"):
                try:
                    if is_shipped_to_youtube(_t):
                        continue
                except Exception:  # noqa: BLE001
                    pass
                try:
                    # G-1: tombstoned topics are never picked, even
                    # scout-fresh. Tests don't get directives.
                    from content_gen import is_test_waste as _wS
                    if _wS(_t):
                        continue
                except Exception:  # noqa: BLE001
                    pass
                try:
                    # The same word the diet shelf refuses, this loop refuses.
                    # Measured 2026-12-16 07:52: diet_pick() vetoes a subject
                    # whose hook is a person's degradation, and the scout loop
                    # did not -- so "Man Visits Scary Inbred Family!" reached
                    # the crew as a directive, and a video whose premise is a
                    # family being the joke nearly got rendered. One door was
                    # locked and the other was a hole in the wall.
                    from content_gen import mocks_subject as _mkS
                    if _mkS(_t):
                        print("   VETO scout: " + "".join(
                            _c for _c in f"{_t[:46]} -> the click is "
                            "somebody being the joke"
                            if _c >= " " or _c == "\t")[:120])
                        continue
                except ImportError:
                    print("   WARNING: harm veto could not load; the scout "
                          "lane is UNFILTERED tonight")
                except Exception:  # noqa: BLE001
                    pass
                try:
                    from content_gen import topic_core as _tcF2
                    if _tcF2(_t) and _tcF2(_t) in _failed:
                        continue
                except Exception:  # noqa: BLE001
                    pass
                # HONESTY-3: served in the last 7d means re-polled, not
                # re-served. A shelf with one dish gets fresh research.
                try:
                    if served_recently(_t, 7):
                        continue
                except Exception:  # noqa: BLE001
                    pass
                try:
                    if not _niche_fit(_t, _niche):
                        continue
                except Exception:  # noqa: BLE001
                    pass
                try:
                    # B3 (owner order 2026-11-05): the seller-to-business
                    # lane is held, not deleted. A held topic is printed with
                    # its reason and skipped; the shelf keeps everything else.
                    _hl = lane_hold(_t)
                    if _hl:
                        print("   Held lane: " + "".join(
                            _c for _c in f"{_t[:46]} -> {_hl}"
                            if _c >= " " or _c == "\t")[:120])
                        continue
                except Exception:  # noqa: BLE001
                    pass
                _topic, _why = _t, _e.get("why", "")
                try:
                    _qev = dict(_e or {})
                except Exception:  # noqa: BLE001
                    _qev = {}
                break
        except Exception:  # noqa: BLE001
            pass
        if not _topic:
            # Shelf exhausted (scout found only shipped topics): consult
            # the keyless diet shelf before falling back. The old hardcoded
            # fallback ("AI Agency Blueprint") is itself shipped -- it
            # aborted every video before work (proven 2026-10-04 05:23,
            # 0/2 shipped). Demand-led first, contrarian second, loud
            # exhaustion last. Never defaults to a shipped title again.
            _dp_seen = 0
            try:
                _topic, _why, _qev, _dp_seen = diet_pick(_niche)
            except Exception as _eD:  # noqa: BLE001
                print(f"   Diet shelf could not be scanned for a pick "
                      f"({_eD.__class__.__name__}: {str(_eD)[:70]}) -- "
                      f"falling through to loud exhaustion, not a "
                      f"shipped default.")
            if not _topic:
                # One lane spent is not the channel spent. The diet shelves for
                # the other niches get the same chance before the night calls
                # itself exhausted -- the wide-content promise dies when the
                # fallback lane is a single niche with nine stale rows.
                #
                # Ordered by what is already on the table and capped: a
                # seventeen-lane channel would otherwise spend the night
                # re-cutting shelves (~16s of keyless fetching per lane) after
                # already failing to find a topic. Rows that exist get read
                # without a re-cut; only an empty shelf buys a refresh, and at
                # most three refreshes per shift.
                _alts = [n for n in NICHES
                         if n.lower() != str(_niche or "").lower()]
                _recuts = {"budget": 3}

                def _has_rows(_n):
                    try:
                        return bool(diet_shelf(_n, force=False))
                    except Exception:  # noqa: BLE001
                        return False

                for _alt in sorted(_alts, key=lambda _n: (not _has_rows(_n),
                                                          str(_n))):
                    if _has_rows(_alt):
                        pass
                    elif _recuts["budget"] <= 0:
                        continue
                    else:
                        _recuts["budget"] -= 1
                    try:
                        _topic, _why, _qev, _dp_seen = diet_pick(_alt)
                    except Exception:  # noqa: BLE001
                        continue
                    if _topic:
                        print(f"   Diet lane '{_niche}' is spent -- crossing to "
                              f"'{_alt}' for the pick.")
                        _niche = _alt
                        break
        if not _topic:
            _topic = ""
            _why = ("shelf exhausted: scout + diet shelves hold only "
                    "shipped topics -- needs fresh research, not a rerun"
                    + ("" if _dp_seen else " (diet shelf empty)"))
            _hold_verdict = "HOLD"
        else:
            _hold_verdict = ""
        # R-2 verdict: duplicate math + duplicate topic = HOLD.
        try:
            _dupe = bool(_hash_match and _topic and
                         _topic.strip() == _prev_topic.strip() and
                         _prev_topic)
        except Exception:  # noqa: BLE001
            _dupe = False
        # FRESH-MAP quorum: unquoromed picks HOLD (lab lane when it
        # lands — tonight, HOLD with the missing checks named).
        try:
            _q = fresh_quorum(_topic, _niche, _study,
                              _qev)
        except Exception:  # noqa: BLE001
            _q = {}
        try:
            if _topic and not (_q or {}).get("quoromed", True):
                _missing = [k for k, v in (_q or {}).items()
                            if v is False]
                # Shape-only refusal: the pick is worth researching and only its
                # casing is wrong, so fix the casing and ask the same tooth
                # again. A data-shaped refusal (fresh/sources/supply/twin) is not
                # repairable here and stays a HOLD.
                if _missing and set(_missing) <= {"muzzle", "quoromed"}:
                    _fxQ = deshouted_pick(_topic)
                    if _fxQ and _fxQ != _topic:
                        print(f"   Pick repaired (shouting only): {_topic!r} -> "
                              f"{_fxQ!r}; the taste gate re-read it and passed.")
                        _topic = _fxQ
                        _q = fresh_quorum(_topic, _niche, _study,
                                          _qev)
                if _topic and not (_q or {}).get("quoromed", True):
                    _missing = [k for k, v in (_q or {}).items()
                                if v is False]
                    # A row that cannot clear the DEMAND checks is the lane's
                    # limit, not the topic's. Before an attempt dies on it, ask
                    # the lanes that already have a stronger row on disk — the
                    # case the empty-shelf crossing below cannot see, because a
                    # doomed topic is still a topic.
                    if (set(_missing) & {"sources", "supply"}) and not (
                            _qev or {}).get("clearable", True):
                        _x = clearable_elsewhere(_niche)
                        if _x:
                            print(f"   Diet lane '{_niche}' only had a row that "
                                  f"fails the door ({','.join(_missing)}) — "
                                  f"crossing to '{_x[3]}' for a row that clears it.")
                            _topic, _why, _qev, _niche = _x
                            _q = fresh_quorum(_topic, _niche, _study,
                                              _qev)
                if _topic and not (_q or {}).get("quoromed", True):
                    _missing = [k for k, v in (_q or {}).items()
                                if v is False]
                    _hold_verdict = "HOLD"
                    _why = (f"unquoromed ({','.join(_missing) or 'no checks'}) "
                            f"-- lab lane or HOLD, never ship. {_why}")
        except Exception:  # noqa: BLE001
            pass
        # S-1 graduation: log student eligibility, change NO routing.
        # Crew leads until the owner wires + orders the switch.
        try:
            from eval_gate import lead_status as _lead
            _ls = _lead() or {}
            if _ls.get("eligible"):
                print("   Student ELIGIBLE to propose (gate SHIP + owner "
                      "order) — crew still leads (switch unwired).")
        except Exception:  # noqa: BLE001
            pass
        try:
            from tts_engine import ROTATABLE_EN as _RT
        except Exception:  # noqa: BLE001
            _RT = ("kokoro-heart", "kokoro-michael")
        try:
            from tts_engine import VOICE_PROFILES as _VP
            from tts_engine import alternate_voice as _altD
            _primary = _VP.get(_niche.lower(),
                               _VP["finance"])["primary"]
            # Cross-day alternation: the niche primary repeats forever
            # on single-video days (Tech weeks sounded cloned). The
            # director alternates the English picks; explicit and language
            # needs bypass downstream.
            try:
                _voice = _altD() if _primary in _RT else _primary
            except Exception:  # noqa: BLE001
                _voice = _primary
        except Exception:  # noqa: BLE001
            _voice = "kokoro-heart"
        return {"date": _today(), "niche": _niche, "topic": _topic,
                "voice": _voice, "title": None,
                # The viral video this pick came from, address included, so the
                # crew can watch the thing that earned the views instead of
                # writing about a headline nobody opened. Empty url means the
                # lane found no address, and the source-watch stage says so out
                # loud rather than pretending.
                "source": dict((_qev or {}).get("src") or {}),
                "demand_why": _why, "channel_fresh": _study.get("fresh"),
                "channel_timed_out": bool(_study.get("timed_out")),
                "study_hash": _sig,
                "winners": _found.get("winners")[:3],
                "losers": _found.get("losers")[:3],
                "ruling": _deb.get("verdict", "") + (
                    " [DUPLICATE MATH — re-study]" if _dupe else ""),
                # W-1: fresh-false + timeout = HOLD per sequencing rule.
                # Stale data + a dead Google is not a morning to ship on;
                # the topic waits, nothing burns.
                "verdict": ("HOLD" if (not _study.get("fresh") and
                                       _study.get("timed_out")) or _dupe
                            else (_hold_verdict or "SHIP"))}
    except Exception as e:  # noqa: BLE001
        return {"date": _today(), "niche": "Finance",
                "topic": "",
                "voice": "kokoro-heart",
                "title": None, "demand_why": f"director fell back ({e}) "
                "with no topic -- shelf check first",
                "channel_fresh": False, "winners": [], "losers": [],
                "ruling": "fallback directive", "verdict": "HOLD"}


def issue(directive: dict = None) -> dict:
    """Write the directive (machine + human) + archive the study.
    Returns the directive. Never raises."""
    try:
        _d = directive or decide()
        DIRECTIVE_JSON.parent.mkdir(parents=True, exist_ok=True)
        DIRECTIVE_JSON.write_text(_json.dumps(_d, indent=2),
                                  encoding="utf-8")
        # HONESTY-3: every topic this machine actually put on the conveyor
        # joins the served log. A HOLD is not a service: it produced nothing,
        # so it must not cost the shelf a week of that subject.
        try:
            if _d.get("topic") and str(_d.get("verdict", "")).upper() != "HOLD":
                mark_served(str(_d.get("topic")))
        except Exception:  # noqa: BLE001
            pass
        _w = "; ".join(str(x) for x in _d.get("winners", [])[:3]) or "none yet"
        _l = "; ".join(str(x) for x in _d.get("losers", [])[:3]) or "none"
        DIRECTIVE_TXT.write_text(
            f"JOJO DIRECTIVE — {_d.get('date')}\n"
            f"Niche: {_d.get('niche')}\nTopic: {_d.get('topic')}\n"
            f"Voice: {_d.get('voice')}\nTitle: auto\n"
            f"Why: {_d.get('demand_why')}\n"
            f"Winners: {_w}\nLosers: {_l}\n"
            f"Channel data: {'FRESH' if _d.get('channel_fresh') else 'STALE/OFFLINE'}\n"
            f"Ruling: {_d.get('ruling')}\n",
            encoding="utf-8")
        try:
            with open(DIRECTOR_LOG, "a", encoding="utf-8") as _f:
                _f.write(_json.dumps(_d) + "\n")
        except Exception:  # noqa: BLE001
            pass
        print(f"\nDIRECTIVE ISSUED: [{_d.get('niche')}] {_d.get('topic')}\n"
              if _d.get("topic") else
              f"\nNO TOPIC ISSUED [{str(_d.get('verdict') or 'empty').upper()}]: "
              f"{str(_d.get('why') or _d.get('demand_why') or '')[:180]}\n")
        return _d
    except Exception:  # noqa: BLE001
        return directive or {}


def show() -> dict:
    """Current directive + age. Never raises."""
    try:
        if not DIRECTIVE_JSON.exists():
            print("No directive yet — run: python director.py --issue")
            return {}
        _d = _json.loads(DIRECTIVE_JSON.read_text(encoding="utf-8"))
        print(f"DIRECTIVE [{_d.get('date')}] [{_d.get('niche')}] "
              f"{_d.get('topic')} (voice {_d.get('voice')})")
        return _d
    except Exception:  # noqa: BLE001
        return {}


if __name__ == "__main__":
    _ap = argparse.ArgumentParser(description="JOJO Director")
    _ap.add_argument("--study", action="store_true",
                     help="Study + debate, no directive")
    _ap.add_argument("--issue", action="store_true",
                     help="Study + write today's directive")
    _ap.add_argument("--show", action="store_true",
                     help="Show current directive")
    _a = _ap.parse_args()
    if _a.show:
        show()
    elif _a.issue:
        issue()
    else:
        _s = study_channel()
        _f = findings(_s)
        debate_findings(_s, _f)
