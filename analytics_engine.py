"""Retention dashboard: per-Short views + watch time, ranked, with verdicts.

Requires the YouTube Analytics API enabled in Cloud Console
(APIs & Services -> Library -> YouTube Analytics API -> Enable)
and one fresh Connect (adds the read-only scope).
"""
from datetime import date, timedelta
from typing import Dict, List


def fetch_stats(youtube, analytics, days: int = 28) -> List[Dict]:
    end = date.today().isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    # CTR on the SAME query (zero extra calls): impressions +
    # impressionClickThroughRate ride dimensions=video. Shorts feed
    # rows usually return none — recorded as None, never 0-filled
    # (a faked 0% would punish feed videos for being feed videos).
    # Falls back to the CTR-less metrics if the account rejects them.
    _metrics_full = ("views,likes,comments,averageViewDuration,"
                     "shares,subscribersGained,subscribersLost,"
                     "estimatedMinutesWatched,averageViewPercentage,"
                     "impressions,impressionClickThroughRate")
    _metrics_base = ("views,likes,comments,averageViewDuration,"
                     "shares,subscribersGained,subscribersLost,"
                     "estimatedMinutesWatched,averageViewPercentage")
    _has_ctr = True
    try:
        rep = analytics.reports().query(
            ids="channel==MINE", startDate=start, endDate=end,
            metrics=_metrics_full,
            dimensions="video", sort="-views", maxResults=30).execute()
    except Exception:  # noqa: BLE001
        rep = analytics.reports().query(
            ids="channel==MINE", startDate=start, endDate=end,
            metrics=_metrics_base,
            dimensions="video", sort="-views", maxResults=30).execute()
        _has_ctr = False
    rows = rep.get("rows", []) or []
    if not rows:
        return []
    ids = [r[0] for r in rows]
    titles, durations = {}, {}
    for i in range(0, len(ids), 50):
        vids = ",".join(ids[i:i + 50])
        for item in youtube.videos().list(
                part="snippet,contentDetails", id=vids).execute().get("items", []):
            titles[item["id"]] = item["snippet"]["title"]
            dur = item["contentDetails"].get("duration", "PT0S")
            titles[item["id"]] = item["snippet"]["title"]
            import re as _re
            m = _re.match(r"PT(?:(\d+)M)?(?:(\d+)S)?", dur)
            durations[item["id"]] = (int(m.group(1) or 0) * 60
                                     + int(m.group(2) or 0)) if m else 0
    out = []
    for r in rows:
        (vid, views, likes, comments, avg, shares, sub_g, sub_l,
         minutes, avg_pct) = (r + [0] * 10)[:10]
        # CTR columns ride only when the account served them; Shorts
        # rows come back empty and stay None (never 0-filled).
        _imp, _ctr = None, None
        if _has_ctr:
            try:
                _imp = r[10] if len(r) > 10 and r[10] is not None else None
                _ctr = r[11] if len(r) > 11 and r[11] is not None else None
            except Exception:  # noqa: BLE001
                _imp, _ctr = None, None
        total = durations.get(vid, 0)
        # Retention is a MEASUREMENT, not a subtraction that is allowed to fail
        # into zero. The old line read `round(100*avg/total,1) if total else 0.0`
        # and then handed that 0.0 to the verdict ladder, so every video whose
        # duration was unknown was sentenced "HOOK ISSUE - viewers swipe early"
        # for reasons of arithmetic. Measured 2026-12-15: median retention_pct was
        # 0.0 across all 72 outcome rows, which was never a fact about the videos.
        # averageViewPercentage is the same quantity from YouTube's own mouth and
        # is used when the duration is missing; when neither exists the row says
        # None and no opinion is filed.
        _pct_src = "duration"
        if total:
            pct = round(100 * (avg or 0) / total, 1)
        elif avg_pct:
            pct = round(float(avg_pct), 1)
            _pct_src = "averageViewPercentage"
        else:
            pct, _pct_src = None, "unmeasured"
        if pct is None:
            verdict = "NOT MEASURED - no duration and no view-percentage; no verdict"
        elif pct >= 70:
            verdict = "PUSHING - feed loves it, make more like this"
        elif pct >= 40:
            verdict = "OK - solid, tighten the mid-video payoff"
        else:
            verdict = "HOOK ISSUE - viewers swipe early, rework first 2s"
        out.append({"id": vid, "title": titles.get(vid, vid), "views": views,
                    "likes": likes, "comments": comments,
                    "avg_watch_s": round(avg or 0, 1),
                    "retention_pct": pct, "retention_source": _pct_src,
                    "verdict": verdict,
                    "shares": shares or 0,
                    "subs_net": (sub_g or 0) - (sub_l or 0),
                    "minutes_watched": round(minutes or 0, 1),
                    "avg_view_pct": (round(float(avg_pct), 1) if avg_pct
                                     else None),
                    "impressions": _imp, "ctr": _ctr})
    return out


def head_to_head(rival: dict = None) -> dict:
    """COMPARE head-to-head program (ordered, post-10/07): same topics,
    gated-vs-template — and vs one named rival's public numbers where
    comparable. Metrics: avg_pct + shares + saves-proxy + lane
    conversion, filed as output/.forge/head_to_head.md. Before 10/07
    it returns waiting (no slogan survives contact with the
    spreadsheet; neither does a premature one). The split: rows WITH
    script_lines (AI/forged drafts) vs rows WITHOUT (template). Rival
    numbers are owner-pasted public data, never scraped. Never raises.
    """
    import datetime as _dtC
    import json as _jC
    import os as _oC
    _out = {"status": "waiting", "rows": [], "note": ""}
    try:
        _base = _oC.path.dirname(_oC.path.abspath(__file__))
        try:
            _live = _dtC.date.today() >= _dtC.date(2026, 10, 7)
        except Exception:  # noqa: BLE001
            _live = False
        if not _live:
            _out["note"] = ("head-to-head fires post-10/07 calibration — "
                            "program filed, not run")
            return _out
        _gated, _templ = [], []
        try:
            for _ln in open(_oC.path.join(
                    _base, "output", ".forge", "outcomes.jsonl"),
                    encoding="utf-8"):
                try:
                    _r = _jC.loads(_ln)
                    if int(_r.get("views", 0) or 0) <= 0:
                        continue
                    (_gated if (_r.get("script_lines") or [])
                     else _templ).append(_r)
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        def _avg(_rs, _k, _d=0.0):
            # A missing measurement is MISSING, not zero. avg_view_pct used to be
            # 0-filled straight from the API row, so a lane's mean was dragged to
            # the floor by every video the API declined to describe, and the
            # lanes were compared on arithmetic instead of on footage.
            try:
                _vs = [float(_r[_k]) for _r in _rs
                       if isinstance(_r.get(_k), (int, float))]
                return round(sum(_vs) / len(_vs), 1) if _vs else _d
            except Exception:  # noqa: BLE001
                return _d
        _out["rows"] = [
            {"lane": "gated (AI/forged drafts)", "n": len(_gated),
             "avg_pct": _avg(_gated, "avg_view_pct"),
             "shares": sum(int(_r.get("shares", 0) or 0)
                           for _r in _gated)},
            {"lane": "template", "n": len(_templ),
             "avg_pct": _avg(_templ, "avg_view_pct"),
             "shares": sum(int(_r.get("shares", 0) or 0)
                           for _r in _templ)}]
        if isinstance(rival, dict) and rival:
            _out["rows"].append({"lane": "rival:" + str(
                rival.get("name", "?"))[:40],
                "n": int(rival.get("n", 0) or 0),
                "avg_pct": rival.get("avg_pct", "?"),
                "note": "owner-pasted public numbers"})
        _out["status"] = "run"
        try:
            _lines = ["# Head-to-head — gated vs template"
                      + ((" vs " + str((rival or {}).get("name", "")))
                         if rival else ""),
                      ""]
            for _rw in _out["rows"]:
                _lines.append(f"- {_rw.get('lane')}: n={_rw.get('n')}, "
                              f"avg_pct={_rw.get('avg_pct')}, "
                              f"shares={_rw.get('shares', '?')}")
            _lines += ["",
                       "USP stops being process-promise the day it beats "
                       "product-proof — or the promise gets rewritten to "
                       "what the numbers say."]
            with open(_oC.path.join(_base, "output", ".forge",
                                   "head_to_head.md"), "w",
                      encoding="utf-8") as _f:
                _f.write("\n".join(_lines) + "\n")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def bleed_check() -> dict:
    """LISTEN P1 whispers: sub-bleed HOLD + postmortem. Reads cached
    outcomes: any video with views>0 and subs_net<0 bleeds — its topic
    core joins .forge/bleed.json (pipeline HOLDs twins, postmortem on
    file). Zero-data days file nothing (no data, no HOLD — the API
    currently returns zeros; the check fires on real numbers only).
    Save/share floors ride as telemetry (shares per 1k views, subs per
    1k views) — tooth lands post-10/07. Never raises."""
    import json as _jB
    import os as _oB
    _out = {"bled": [], "floors": [], "note": ""}
    try:
        _base = _oB.path.dirname(_oB.path.abspath(__file__))
        _rows = []
        try:
            for _ln in open(_oB.path.join(
                    _base, "output", ".forge", "outcomes.jsonl"),
                    encoding="utf-8"):
                try:
                    _rows.append(_jB.loads(_ln))
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        try:
            from content_gen import topic_core as _tcB
        except Exception:  # noqa: BLE001
            _tcB = None
        for _r in _rows:
            try:
                if int(_r.get("views", 0) or 0) <= 0:
                    continue
                _subs = int(_r.get("subs_net", 0) or 0)
                _sh = int(_r.get("shares", 0) or 0)
                _vw = int(_r.get("views", 0) or 1)
                # Floors (telemetry): <1 share and <1 net sub per 1k views.
                if _sh * 1000 / _vw < 1 or _subs * 1000 / _vw < 1:
                    _out["floors"].append({
                        "title": str(_r.get("title", ""))[:60],
                        "shares_per_1k": round(_sh * 1000 / _vw, 2),
                        "subs_per_1k": round(_subs * 1000 / _vw, 2)})
                if _subs < 0 and _tcB is not None:
                    _core = _tcB(str(_r.get("title", "")))
                    if _core and _core not in _out["bled"]:
                        _out["bled"].append(_core)
                        try:
                            _pm = _oB.path.join(
                                _base, "output", ".forge",
                                "postmortem_" + "".join(
                                    c if c.isalnum() else "_"
                                    for c in _core[:40]) + ".md")
                            with open(_pm, "w",
                                      encoding="utf-8") as _f:
                                _f.write(
                                    f"# Postmortem: {_core}\n\nBled "
                                    f"{_subs} subs on "
                                    f"{_vw} views "
                                    f"('{str(_r.get('title', ''))[:60]}').\n"
                                    f"Retention "
                                    f"{_r.get('retention_pct', '?')}%. "
                                    f"Twins HOLD until a rematch PASS.\n")
                        except Exception:  # noqa: BLE001
                            pass
            except Exception:  # noqa: BLE001
                continue
        try:
            with open(_oB.path.join(_base, "output", ".forge",
                                   "bleed.json"), "w",
                      encoding="utf-8") as _f:
                _f.write(_jB.dumps(_out, indent=1))
        except Exception:  # noqa: BLE001
            pass
        if not _out["bled"] and not _out["floors"]:
            _out["note"] = ("no nonzero subs/shares data — API returns "
                            "zeros; nothing held on empty evidence")
    except Exception:  # noqa: BLE001
        pass
    return _out


def map_join() -> dict:
    """LISTEN P1 drop-map join: retention aggregates x edit_map stamps.
    For videos with both (cuts edit_map + retention n>0): which map
    shapes hold (hook_t early, proof placed, loop point). Re-hooks get
    written by map, not by hope. Empty today (no edit_maps on disk
    yet) — fills as renders land. Never raises."""
    import glob as _gbM
    import json as _jM
    import os as _oM
    _out = {"rows": [], "note": ""}
    try:
        _base = _oM.path.dirname(_oM.path.abspath(__file__))
        _ret = {}
        try:
            for _ln in open(_oM.path.join(
                    _base, "output", ".forge", "outcomes.jsonl"),
                    encoding="utf-8"):
                try:
                    _r = _jM.loads(_ln)
                    if ((_r.get("retention") or {}).get("n", 0) or 0) > 0:
                        _ret[str(_r.get("video_id", ""))] = _r
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        _n = 0
        for _cf in _gbM.glob(_oM.path.join(_base, "output",
                                           "*_cuts.json")):
            try:
                _cd = _jM.loads(open(_cf, encoding="utf-8").read()) or {}
                _em = _cd.get("edit_map") or {}
                if not _em:
                    continue
                _stem = _oM.path.basename(_cf)[:-len("_cuts.json")]
                _match = ""
                for _vid, _r in _ret.items():
                    try:
                        if _vid and _vid in _stem:
                            _match = _vid
                            break
                    except Exception:  # noqa: BLE001
                        continue
                _rr = _ret.get(_match, {}) if _match else {}
                _rt = (_rr.get("retention") or {})
                _out["rows"].append({
                    "file": _oM.path.basename(_cf),
                    "video_id": _match,
                    "hook_t": _em.get("hook_t"),
                    "proof_t": _em.get("proof_t"),
                    "loop_t": _em.get("loop_t"),
                    "hook30": _rt.get("hook30"),
                    "avg": _rt.get("avg"),
                    "holds": bool((_rt.get("avg") or 0) >= 0.4)})
                _n += 1
            except Exception:  # noqa: BLE001
                continue
        if not _n:
            _out["note"] = ("no edit_maps joined yet (0 cuts files carry "
                            "edit_map) — fills as new renders land")
        try:
            with open(_oM.path.join(_base, "output", ".forge",
                                   "map_join.json"), "w",
                      encoding="utf-8") as _f:
                _f.write(_jM.dumps(_out, indent=1))
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def thumb_lab() -> dict:
    """
    B-2 PIXEL ROW: every Short gets a thumb_lab row (variant + face/bg
    placeholders + dimensions + safe-zone status + joined views/retention).
    Face detection: none available offline — recorded as unknown, never
    guessed. Safe-zone: PASS only with an explicit assert artifact, else
    unknown. Written to output/.forge/thumb_lab.jsonl. Never raises.
    """
    import glob as _gbT
    import json as _jT
    import os as _oT
    from pathlib import Path as _PT
    _out = {"rows": [], "note": ""}
    try:
        _base = _PT(__file__).resolve().parent
        _ov = {}
        try:
            for _ln in open(_base / "output" / ".forge" / "outcomes.jsonl",
                            encoding="utf-8"):
                try:
                    _r = _jT.loads(_ln)
                    _ov[str(_r.get("title", "")).strip().lower()] = _r
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        try:
            from main import load_uploads as _luT
            _titles = {str(_e.get("id", "")): str(_e.get("title", ""))
                       for _e in (_luT() or [])}
        except Exception:  # noqa: BLE001
            _titles = {}
        _n = 0
        for _tf in sorted(_gbT.glob(str(_base / "output" / "*_thumb_*.png"))):
            try:
                _bn = _oT.path.basename(_tf)
                _variant = "money" if "_money" in _bn else (
                    "clean" if "_clean" in _bn else "unknown")
                _w, _h, _kb = 0, 0, 0
                try:
                    from PIL import Image as _ImT
                    with _ImT.open(_tf) as _im:
                        _w, _h = _im.size
                    _kb = round(_oT.path.getsize(_tf) / 1024, 1)
                except Exception:  # noqa: BLE001
                    pass
                _stem = _bn.rsplit("_thumb_", 1)[0]
                _match, _views, _ret = "", 0, 0
                for _vid, _ti in _titles.items():
                    try:
                        if _stem and (_stem.lower() in _ti.lower()
                                     or _ti.lower() in _stem.lower()):
                            _match = _ti
                            break
                    except Exception:  # noqa: BLE001
                        continue
                if _match:
                    _or = _ov.get(_match.strip().lower(), {}) or {}
                    _views = int(_or.get("views", 0) or 0)
                    _ret = float(_or.get("retention_pct", 0) or 0)
                _out["rows"].append({
                    "file": _bn, "variant": _variant,
                    "w": _w, "h": _h, "kb": _kb,
                    "face": "unknown-no-offline-detector",
                    "safe_zone": "unknown-no-assert-artifact",
                    "title": _match, "views": _views,
                    "retention_pct": _ret})
                _n += 1
            except Exception:  # noqa: BLE001
                continue
        _out["note"] = f"{_n} thumb rows" if _n else "no thumbs found"
        try:
            with open(_base / "output" / ".forge" / "thumb_lab.jsonl",
                      "w", encoding="utf-8") as _f:
                for _r in _out["rows"]:
                    _f.write(_jT.dumps(_r, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def harvest_comments(youtube=None, limit_videos: int = 5) -> dict:
    """LISTEN P4 ears: top comments from recent converting videos.
    Questions (?-ending, <140 chars) become reply-to-idea rows; every
    question carries a 24h reply SLA (age-flagged, owner answers).
    Pinned-timestamp material rides the chapters already shipped.
    Cheap (commentThreads.list ~1 unit/video), best-effort, read-only.
    Never raises."""
    import datetime as _dtH
    import json as _jH
    import os as _oH
    _out = {"videos": 0, "comments": 0, "questions": [], "note": ""}
    try:
        _base = _oH.path.dirname(_oH.path.abspath(__file__))
        _vids = []
        try:
            for _ln in open(_oH.path.join(
                    _base, "output", ".forge", "outcomes.jsonl"),
                    encoding="utf-8"):
                try:
                    _r = _jH.loads(_ln)
                    if int(_r.get("views", 0) or 0) > 0 and _r.get(
                            "video_id"):
                        _vids.append((int(_r.get("views", 0)),
                                      str(_r.get("video_id")),
                                      str(_r.get("title", ""))[:60]))
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        _vids.sort(reverse=True)
        if youtube is None or not _vids:
            _out["note"] = "no client or no converting videos — ears idle"
            return _out
        _now = _dtH.datetime.now(_dtH.timezone.utc)
        for _, _vid, _title in _vids[:max(1, limit_videos)]:
            try:
                _rep = youtube.commentThreads().list(
                    part="snippet", videoId=_vid, order="relevance",
                    maxResults=20, textFormat="plainText").execute() or {}
                _out["videos"] += 1
                for _it in _rep.get("items", []):
                    try:
                        _sn = ((_it.get("snippet", {}) or {}).get(
                            "topLevelComment", {}) or {}).get(
                                "snippet", {}) or {}
                        _tx = str(_sn.get("textDisplay", "") or "").strip()
                        if not _tx:
                            continue
                        _out["comments"] += 1
                        _at = str(_sn.get("publishedAt", "") or "")
                        try:
                            _age_h = (_now - _dtH.datetime.fromisoformat(
                                _at.replace("Z", "+00:00"))
                                ).total_seconds() / 3600
                        except Exception:  # noqa: BLE001
                            _age_h = -1
                        if _tx.endswith("?") and len(_tx) <= 140:
                            _out["questions"].append({
                                "q": _tx[:140],
                                "video": _title,
                                "video_id": _vid,
                                "likes": int(_sn.get("likeCount", 0) or 0),
                                "age_h": round(_age_h, 1),
                                "sla": ("BREACHED" if 24 <= _age_h <= 72
                                        else ("fresh" if _age_h < 24
                                              else "stale"))})
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                continue
        try:
            with open(_oH.path.join(_base, "output", ".forge",
                                   "reply_ideas.jsonl"), "w",
                      encoding="utf-8") as _f:
                for _q in sorted(_out["questions"],
                                 key=lambda x: -x.get("likes", 0)):
                    _f.write(_jH.dumps(_q) + "\n")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def wallet_by_stamp() -> dict:
    """Measured brain cost per run, keyed by the run's 14-digit timestamp.

    Reads output/.forge/wallet.jsonl (written by main._wallet_note at the end
    of every run). A run that was parked and later resumed writes more than one
    row for the same id, and the LAST row is the cumulative one, so earlier
    rows for that run are replaced rather than added. Never raises; {} when the
    ledger has nothing to say."""
    import json as _jW
    import os as _oW
    out = {}
    try:
        _p = _oW.path.join(_oW.path.dirname(_oW.path.abspath(__file__)),
                           "output", ".forge", "wallet.jsonl")
        if not _oW.path.exists(_p):
            return out
        for _ln in open(_p, encoding="utf-8", errors="replace"):
            try:
                _r = _jW.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            _stamp = _stamp_of(str(_r.get("run_id", "")))
            if _stamp:
                out[_stamp] = _r
    except Exception:  # noqa: BLE001
        pass
    return out


def _stamp_of(run_id: str) -> str:
    """The 20261103_161334 tail of a run id, digits only; "" when absent.

    The video title carries the same tail (with a space instead of the
    underscore), which is the only join the shipped-outcomes ledger offers --
    those rows were written by a YouTube sync that never knew the run id.
    Never raises."""
    try:
        import re as _rS
        _m = _rS.search(r"(\d{8})[_\s-]?(\d{6})", str(run_id or ""))
        if _m:
            return _m.group(1) + _m.group(2)
    except Exception:  # noqa: BLE001
        pass
    return ""


def unit_economics() -> dict:
    """FLANK unit economics: what each shipped video actually cost the free
    tiers, joined to views, subs and saves. Kill losers, double winners:
    renders at 42 kept get priced here.

    The cost side used to be the literal 1600 -- "quota estimate at YouTube
    list price" -- stamped on every video and divided by views to make
    `u_per_view`, so the whole sheet was a fiction with two decimals of
    precision. It is now the measured token count from output/.forge/
    wallet.jsonl, and a video the ledger never saw reads None instead of an
    invented number. Cash is still 0.0 because nothing in this loop is paid.
    Writes unit_economics.json. Never raises."""
    import json as _jU
    import os as _oU
    _out = {"videos": [], "note": ""}
    try:
        _base = _oU.path.dirname(_oU.path.abspath(__file__))
        _wallet = wallet_by_stamp()
        _rows = []
        try:
            for _ln in open(_oU.path.join(
                    _base, "output", ".forge", "outcomes.jsonl"),
                    encoding="utf-8"):
                try:
                    _rows.append(_jU.loads(_ln))
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        _measured = 0
        for _r in _rows:
            try:
                _v = int(_r.get("views", 0) or 0)
                _s = int(_r.get("subs_net", 0) or 0)
                _vs = float(_r.get("vo_total_s", 0) or 0)
                _mins = round(_vs / 60, 1) if _vs else 0.0
                _w = _wallet.get(_stamp_of(str(_r.get("title", "")))) or {}
                _tok = None
                _calls = None
                if _w:
                    _tok = int(_w.get("tok_in", 0) or 0) + \
                        int(_w.get("tok_out", 0) or 0)
                    _calls = int(_w.get("calls", 0) or 0)
                    _measured += 1
                _out["videos"].append({
                    "title": str(_r.get("title", ""))[:60],
                    "tokens": _tok, "calls": _calls,
                    "refused": int(_w.get("refused", 0) or 0) if _w else None,
                    "render_min": _mins, "cash_usd": 0.0,
                    "views": _v, "subs": _s,
                    "tokens_per_view": round(_tok / _v, 2)
                    if (_tok is not None and _v) else None})
            except Exception:  # noqa: BLE001
                continue
        _out["note"] = (
            f"Measured from the run ledger for {_measured} of "
            f"{len(_out['videos'])} shipped videos; the rest predate it and "
            "carry no cost line (they are NOT zero -- nothing counted them). "
            "Tokens are what the vendors reported, not a price: every brain "
            "here is a free tier, so the cash line is genuinely 0.00."
            if _out["videos"] else
            "No shipped videos to price.")
        try:
            with open(_oU.path.join(_base, "output", ".forge",
                                   "unit_economics.json"), "w",
                      encoding="utf-8") as _f:
                _f.write(_jU.dumps(_out, indent=1))
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


def promotion_eligible() -> dict:
    """Retention-lift promotion rule: recent (30d) avg retention vs
    older baseline, lift >= +2pp AND gate SHIP makes a brain
    promotion-eligible. Logged here, NOT wired into the loop (the loop
    promotes on gate SHIP alone; this is the second opinion). Reads
    cached outcomes only. Never raises."""
    import json as _jsP
    import os as _oP
    try:
        _p = _oP.path.join(_oP.path.dirname(_oP.path.abspath(__file__)),
                           "output", ".forge", "outcomes.jsonl")
        _by_id = {}
        for _ln in open(_p, encoding="utf-8"):
            try:
                _r = _jsP.loads(_ln)
                if int(_r.get("views", 0) or 0) > 0:
                    _by_id[str(_r.get("video_id", ""))] = float(
                        _r.get("retention_pct", 0) or 0)
            except Exception:  # noqa: BLE001
                continue
        import datetime as _dtP
        _cut = _dtP.date.today() - _dtP.timedelta(days=30)
        _rec, _old = [], []
        try:
            _ups = _jsP.load(open(_oP.path.join(_oP.path.dirname(
                _oP.path.abspath(__file__)), "output", ".uploads.json"),
                encoding="utf-8")) or []
            for _e in _ups:
                _v = _by_id.get(str(_e.get("id", "")))
                if _v is None:
                    continue
                try:
                    _d = _dtP.date.fromisoformat(
                        str(_e.get("time", ""))[:10])
                except Exception:  # noqa: BLE001
                    _old.append(_v)
                    continue
                (_rec if _d >= _cut else _old).append(_v)
        except Exception:  # noqa: BLE001
            pass
        _avg = round(sum(_rec) / len(_rec), 1) if _rec else 0.0
        _base = round(sum(_old) / len(_old), 1) if _old else 40.0
        _lift = round(_avg - _base, 1)
        _n = {"recent": len(_rec), "older": len(_old)}
        _gate = "HOLD"
        try:
            _gate = str((_jsP.loads(open(_oP.path.join(
                _oP.path.dirname(_oP.path.abspath(__file__)), "output",
                ".forge", "gate.json"), encoding="utf-8")) or {}).get(
                    "verdict", "HOLD"))
        except Exception:  # noqa: BLE001
            pass
        _out = {"channel_avg": _avg, "baseline": _base, "lift_pp": _lift,
                # Reconciliation label (audit-ordered): this lift is the
                # TIME cut (recent-30d vs older — "is retention
                # slipping?"). usp.json's lift_vs_template is the COHORT
                # cut (template vs AI — still pending data). Two lifts,
                # two questions, no confusion.
                "lift_kind": "time-decay (recent-30d avg vs older avg)",
                "denominator": {"recent_avg": _avg, "recent_n": len(_rec),
                                "baseline_avg": _base,
                                "baseline_n": len(_old)},
                "n": _n, "gate": _gate,
                # Brain frozen till 200 wins: a handful of early videos
                # must never promote the fallback brain, lift or no lift.
                "wins": len(_by_id), "wins_floor": 200,
                "eligible": bool(_lift >= 2.0 and _gate == "SHIP"
                                 and len(_by_id) >= 200)}
        try:
            with open(_oP.path.join(_oP.path.dirname(
                    _oP.path.abspath(__file__)), "output", ".forge",
                    "promotion.json"), "w", encoding="utf-8") as _f:
                _jsP.dump(_out, _f, indent=1)
        except Exception:  # noqa: BLE001
            pass
        return _out
    except Exception:  # noqa: BLE001
        return {"eligible": False}


def fetch_geo(analytics, days: int = 90, video_ids=None) -> dict:
    """G-5 geography: top countries per video. The batched video+country
    combo is REJECTED by the API (400 unsupported -- proven 2026-10-05),
    so this loops per video (filters=video==id, dimensions=country).
    video_ids caps the loop (uploads with views only); empty/None means
    channel top-countries overall. Zero Data units. Returns
    {video_id: {top, share, top3}}. Never raises.
    """
    try:
        from datetime import date as _d, timedelta as _td
        _ids = [str(_v) for _v in (video_ids or []) if _v][:40]
        out = {}
        if not _ids:
            try:
                rep = analytics.reports().query(
                    ids="channel==MINE",
                    startDate=(_d.today() - _td(days=days)).isoformat(),
                    endDate=_d.today().isoformat(),
                    metrics="views", dimensions="country",
                    sort="-views", maxResults=10).execute()
                _cs = [(r[0], int(r[1] or 0))
                       for r in (rep.get("rows", []) or [])]
                _cs.sort(key=lambda _t: -_t[1])
                _tot = sum(_v for _, _v in _cs) or 1
                if _cs:
                    out["channel"] = {
                        "top": _cs[0][0],
                        "share": round(_cs[0][1] / _tot, 2),
                        "top3": [[_c, _v] for _c, _v in _cs[:3]]}
            except Exception:  # noqa: BLE001
                pass
            return out
        for _vid in _ids:
            try:
                rep = analytics.reports().query(
                    ids="channel==MINE",
                    startDate=(_d.today() - _td(days=days)).isoformat(),
                    endDate=_d.today().isoformat(),
                    metrics="views", dimensions="country",
                    filters=f"video=={_vid}",
                    sort="-views", maxResults=5).execute()
                _cs = [(r[0], int(r[1] or 0))
                       for r in (rep.get("rows", []) or [])]
                _cs.sort(key=lambda _t: -_t[1])
                _tot = sum(_v for _, _v in _cs) or 1
                if _cs:
                    out[_vid] = {"top": _cs[0][0],
                                 "share": round(_cs[0][1] / _tot, 2),
                                 "top3": [[_c, _v] for _c, _v in _cs[:3]]}
            except Exception:  # noqa: BLE001
                continue
        return out
    except Exception:  # noqa: BLE001
        return {}


def fetch_pulse(analytics) -> dict:
    """R-2 live pulse: channel views. ONE Analytics query, ZERO
    YouTube-Data units (hourly schedule approved). Day-dimension rows
    lag 24-72h (proven 2026-10-04: per-day empty while 7d total read
    214), so an empty breakdown FALLS BACK to the 7d total with
    lag:true -- a lying 0 is worse than a labeled 7d. Retention stays
    the daily truth; this is the pulse, not the verdict. Never raises.
    Returns {views, window, lag, days, ok}."""
    try:
        from datetime import date as _d, timedelta as _td
        _end = _d.today().isoformat()
        _rep = analytics.reports().query(
            ids="channel==MINE",
            startDate=(_d.today() - _td(days=1)).isoformat(),
            endDate=_end, metrics="views,estimatedMinutesWatched",
            dimensions="day", sort="day").execute()
        _days = [{"day": r[0], "views": r[1],
                  "minutes": round(r[2] if len(r) > 2 else 0, 1)}
                 for r in (_rep.get("rows", []) or [])]
        if _days:
            return {"views": sum(d["views"] for d in _days),
                    "window": "48h", "lag": False, "days": _days,
                    "ok": True}
        _tot = analytics.reports().query(
            ids="channel==MINE",
            startDate=(_d.today() - _td(days=6)).isoformat(),
            endDate=_end, metrics="views").execute()
        _rows = _tot.get("rows", []) or []
        return {"views": int(_rows[0][0]) if _rows else 0,
                "window": "7d", "lag": True, "days": _days, "ok": True}
    except Exception as e:  # noqa: BLE001
        return {"views": 0, "window": "48h", "lag": True, "days": [],
                "ok": False, "error": str(e)[:120]}


def write_pulse() -> dict:
    """Fetch + persist output/.views_pulse.json with timestamp. The
    JOJO Pulse hourly task calls this (python analytics_engine.py
    --pulse). Never raises."""
    import json as _j
    import os as _o
    out = {"at": "", "views": 0, "window": "48h", "lag": True,
           "days": [], "ok": False}
    try:
        # The hourly heartbeat. An empty pulse still ran, and "ran" is what
        # the owner's staleness budget measures -- not "ran and found data".
        from health import stamp as _hbP
        _hbP("pulse")
    except Exception:  # noqa: BLE001
        pass
    try:
        from upload_engine import get_credentials
        from proc import build_google as _bgA
        _an = _bgA(
            "youtubeAnalytics", "v2",
            get_credentials())
        out = fetch_pulse(_an)
        import datetime as _dt
        out["at"] = _dt.datetime.now().isoformat(timespec="minutes")
        _p = _o.path.join(_o.path.dirname(_o.path.abspath(__file__)),
                          "output", ".views_pulse.json")
        with open(_p, "w", encoding="utf-8") as _f:
            _j.dump(out, _f)
    except Exception as e:  # noqa: BLE001
        out = {"at": "", "views": 0, "window": "48h", "lag": True,
               "days": [], "ok": False, "error": str(e)[:120]}
    return out


def fetch_retention(analytics, video_id: str) -> dict:
    """Per-video retention curve (single-video query — the API allows no
    multi-value video filter here). Returns {hook30, avg, low, n}.
    Empty when the video is too fresh (<24-72h lag). Never raises."""
    try:
        rep = analytics.reports().query(
            ids="channel==MINE",
            startDate=(date.today() - timedelta(days=90)).isoformat(),
            endDate=date.today().isoformat(),
            metrics="audienceWatchRatio",
            dimensions="elapsedVideoTimeRatio",
            filters=f"video=={video_id}").execute()
        pts = []
        for r in rep.get("rows", []) or []:
            try:
                pts.append((float(r[0]), float(r[1])))
            except Exception:  # noqa: BLE001
                continue
        if not pts:
            return {}
        pts.sort()
        _watch = [p[1] for p in pts]
        _hook = [p[1] for p in pts if p[0] <= 0.30] or _watch
        return {"hook30": round(sum(_hook) / len(_hook), 3),
                "avg": round(sum(_watch) / len(_watch), 3),
                "low": round(min(_watch), 3),
                "n": len(pts)}
    except Exception:  # noqa: BLE001
        return {}


def freshness_file() -> dict:
    """HONESTY-2 freshness split, filed on demand and every join:
    channel-fresh (live pull, hashed, scored) beside niche-stale
    (diet shelf age, honest). Path: output/.forge/freshness.json
    (dotfile discipline: forge root). Never raises."""
    import json as _jF
    import os as _oF
    import time as _tF
    _fr = {"channel": {}, "niche_shelf": {}}
    try:
        _base = _oF.path.dirname(_oF.path.abspath(__file__))
        try:
            _d = _jF.loads(open(_oF.path.join(
                _base, "output", ".directive.json"),
                encoding="utf-8").read()) or {}
            _fr["channel"] = {
                "fresh": bool(_d.get("channel_fresh")),
                "study_hash": str(_d.get("study_hash", ""))[:16],
                "at": str(_d.get("date", ""))}
        except Exception:  # noqa: BLE001
            pass
        try:
            _dp = _oF.path.join(_base, "output", ".forge",
                               "diet_top10.json")
            _age_d = (_tF.time() - _oF.path.getmtime(_dp)) / 86400
            _fr["niche_shelf"] = {
                "age_d": round(_age_d, 1),
                "fresh": bool(_age_d < 1),
                "note": "stale shelf, quorum + care apply"
                if _age_d >= 1 else "fresh"}
        except Exception:  # noqa: BLE001
            pass
        with open(_oF.path.join(_base, "output", ".forge",
                               "freshness.json"), "w",
                  encoding="utf-8") as _f:
            _f.write(_jF.dumps(_fr, indent=1))
    except Exception:  # noqa: BLE001
        pass
    return _fr


def hook_norm(text) -> str:
    """Lowercase, one space between word characters, nothing else. The
    join's only comparison key — punctuation and case are what differ
    legitimately between a topic and the title it shipped as."""
    import re as _reN
    return _reN.sub(r"[^0-9a-z؀-ۿऀ-ॿ]+", " ",
                    str(text or "").lower()).strip()


def load_hook_ledger(path=None) -> dict:
    """topic -> the hook line the lab picked for it, newest wins.

    306 archive folders hold an mp4 and an info.txt; only the newest carry
    the cut sheet join_outcomes can read. For every other video the shipped
    opener survives only here. Missing file returns {} — never raises.
    """
    import json as _jL
    out: dict = {}
    try:
        if path is None:
            from pathlib import Path as _PL
            path = _PL(__file__).resolve().parent / "output" / \
                ".hook_choice.jsonl"
        for _ln in open(str(path), encoding="utf-8", errors="replace"):
            try:
                _hr = _jL.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            _k = hook_norm(_hr.get("topic", ""))
            _w = str(_hr.get("winner", "")).strip()
            if _k and _w:
                out[_k] = _w
    except Exception:  # noqa: BLE001
        return {}
    return out


def hook_for_title(title, index) -> str:
    """The recorded opener for this title, or "". Exact-normalised match
    only: a fuzzy hook would invent a line for a video and then grade the
    invention, which is the mistake this whole phase exists to stop."""
    try:
        _k = hook_norm(title)
        return str(index.get(_k, "")) if _k else ""
    except Exception:  # noqa: BLE001
        return ""


def grade_hook_families(rows, min_n: int = 5) -> dict:
    """Shape-to-attention table: hook family vs the early-watch number.

    hook30 is the mean audienceWatchRatio over the first 30% of each video's
    curve (see fetch_retention) — the closest free read on "did the open hold
    them" the Analytics API gives. Outcomes rows already carry it and the hook
    line; nobody ever put the two side by side, so the 48 shapes in the lab
    were ranked by the taste that wrote them. This ranks them by what happened.

    Nothing is enforced here, and that is the point: a family needs min_n
    graded videos before it earns an opinion, and until a family shows lift no
    hook rule gets a tooth. Rows with a missing hook or a missing curve are
    counted and named, not silently dropped — a table that hides its own holes
    is how the old hook lab kept believing itself. Never raises.
    """
    import statistics as _stG
    out = {"graded": 0, "rows": len(rows or []), "with_hook": 0,
           "with_hook30": 0, "min_n_for_opinion": min_n,
           "baseline": None, "families": {}, "table": [],
           "note": ""}
    try:
        _usable = [r for r in (rows or []) if isinstance(r, dict)
                   and str(r.get("hook_text", "")).strip()
                   and r.get("hook30") is not None]
        out["with_hook"] = sum(1 for r in (rows or []) if isinstance(r, dict)
                               and str(r.get("hook_text", "")).strip())
        out["with_hook30"] = sum(1 for r in (rows or []) if isinstance(r, dict)
                                 and r.get("hook30") is not None)
        out["graded"] = len(_usable)
        _all = [float(r["hook30"]) for r in _usable]
        if _all:
            out["baseline"] = round(_stG.mean(_all), 3)
        _by: dict = {}
        for r in _usable:
            _f = str(r.get("hook_family") or "plain") or "plain"
            _by.setdefault(_f, []).append(r)
        for _f, _rs in sorted(_by.items(), key=lambda x: -len(x[1])):
            _v = [float(x["hook30"]) for x in _rs]
            _av = [float(x.get("avg_view_pct") or 0) for x in _rs]
            _m = round(_stG.mean(_v), 3)
            _e = {
                "n": len(_rs), "hook30_mean": _m,
                "hook30_min": round(min(_v), 3),
                "hook30_max": round(max(_v), 3),
                "vs_baseline": (None if out["baseline"] is None
                                else round(_m - out["baseline"], 3)),
                "avg_view_pct_mean": (round(_stG.mean(_av), 1)
                                      if any(_av) else None),
                "enough_to_judge": len(_rs) >= min_n,
                "examples": [str(x.get("hook_text", ""))[:70]
                             for x in _rs[:3]],
            }
            out["families"][_f] = _e
            _vs = _e["vs_baseline"]
            out["table"].append(
                f"{_f:9s} n={_e['n']:<2d} early-watch {_m:.3f}"
                + (f" ({_vs:+.3f} vs channel mean)" if _vs is not None
                   else "")
                + ("" if _e["enough_to_judge"]
                   else f"  [<{min_n} videos: no opinion]"))
        if not _usable:
            out["note"] = ("no row has both a hook line and a curve — "
                           "the join is still blind; nothing to rank")
        elif not any(e["enough_to_judge"]
                     for e in out["families"].values()):
            out["note"] = (f"{len(_usable)} graded across "
                           f"{len(out['families'])} families, none reaching "
                           f"{min_n} — shapes reported, none judged")
        return out
    except Exception as e:  # noqa: BLE001
        out["note"] = f"grade skipped: {str(e)[:80]}"
        return out


# --- THE CLIFF (B1 + B5, owner order 2026-11-05) ----------------------------
# The scoreboard's success line was "did it earn on day 2". Measured on the 56
# videos whose day rows we could pull, that is the wrong axis: 84.3% of the
# channel's views land in days 0-1, and the day-2 staircase is one 4.76% coin
# per opening viewer. What separates living from dead is the opening. Videos
# that reach 4 views on the shipping day are alive the next day 94.3% of the
# time; below that line they survive 77.6% of the time, and 21 of 56 never got
# a first viewer at all. So every shipped video now carries two numbers beside
# the day-2 verdict it already keeps -- did it clear the cliff, was it alive
# tomorrow. Telemetry and ranking only: the cliff never parks a video, because
# an opening a machine cannot control cannot be a quality verdict.
#
# B5 is the rule that makes the first number mean anything. YouTube only
# answers for days that had a view (a missing day is a zero, proven by the
# continuity pull), so the only thing that makes a zero honest is the calendar:
# a day that has not finished is never a death. A video shipped this morning is
# "not yet judged" and cannot enter a rate.
CLIFF_OPENING_VIEWS = 4
# The measured baseline the rollup is read against. A baseline, not a target:
# a machine that farms 4 opening views would be farming noise.
CLIFF_BASELINE = {"cleared": 35, "shipped": 56, "cleared_pct": 62.5,
                  "day1_survival_pct": 77.6,
                  "day1_survival_above_cliff_pct": 94.3,
                  "source": "scratch/day01_lived.json, pulled 2026-11-05"}


def _cliff_dates(published, today=None):
    """(publish day, today) as dates, or (None, None) if the stamp is unreadable."""
    import datetime as _dtK
    try:
        pub = _dtK.date.fromisoformat(str(published or "")[:10])
    except Exception:  # noqa: BLE001
        return None, None
    tod = today if today is not None else _dtK.date.today()
    if isinstance(tod, str):
        try:
            tod = _dtK.date.fromisoformat(tod[:10])
        except Exception:  # noqa: BLE001
            return None, None
    return pub, tod


def cliff_from_rows(day_views, published, today=None,
                    cliff: int = CLIFF_OPENING_VIEWS) -> dict:
    """Pure arithmetic: one video's calendar rows in, its two cliff numbers
    out. No API and no clock (pass `today`), so a test can prove the age
    guard without waiting for a day to end. Never raises."""
    import datetime as _dtK
    out = {"cliff": cliff, "opening_views": None, "cleared_cliff": None,
           "day1_views": None, "alive_day1": None,
           "opening_status": "not_yet_judged", "day1_status": "not_yet_judged",
           "age_days": None, "view_days": 0, "rows_sum": 0, "note": ""}
    pub, tod = _cliff_dates(published, today)
    if pub is None:
        out["note"] = "no readable publish stamp — never judged, never guessed"
        return out
    _dv = {}
    for _k, _v in (day_views or {}).items():
        try:
            _dv[str(_k)[:10]] = int(_v or 0)
        except Exception:  # noqa: BLE001
            continue
    out["view_days"] = len([1 for _n in _dv.values() if _n > 0])
    out["rows_sum"] = sum(_dv.values())
    out["age_days"] = (tod - pub).days
    _d0 = _dv.get(pub.isoformat(), 0)
    _d1 = _dv.get((pub + _dtK.timedelta(days=1)).isoformat(), 0)
    if out["age_days"] >= 1:
        # The shipping day is fully behind us: the opening is a fact.
        out["opening_views"] = _d0
        out["cleared_cliff"] = _d0 >= cliff
        out["opening_status"] = "cleared" if _d0 >= cliff else "below_cliff"
    else:
        out["note"] = "day 0 is still running — not a death"
    if out["age_days"] >= 2:
        out["day1_views"] = _d1
        out["alive_day1"] = _d1 > 0
        out["day1_status"] = "survived" if _d1 > 0 else "died"
        if _d0 == 0 and _d1 > 0:
            out["note"] = ("no day-0 view but views on day 1 — found later "
                           "(search/re-discovery), not a day-0 survivor")
    elif out["age_days"] == 1:
        out["note"] = "day 1 is still running — not a death"
    return out


def cliff_cache_path(base) -> str:
    from pathlib import Path as _P
    return str(_P(base) / "output" / ".forge" / "day01.json")


def load_cliff_cache(base) -> dict:
    """{video_id: cliff row}. Missing or broken file is an empty cache, never
    a crash — the cliff is a ledger the machine can rebuild by asking."""
    import json as _jK
    import os as _oK
    try:
        _p = cliff_cache_path(base)
        if not _oK.path.exists(_p):
            return {}
        _d = _jK.loads(open(_p, encoding="utf-8").read()) or {}
        return _d if isinstance(_d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def save_cliff_cache(base, cache: dict) -> bool:
    try:
        from safe_state import write_json as _wjK
        return bool(_wjK(cliff_cache_path(base), cache or {}))
    except Exception:  # noqa: BLE001
        return False


def _cliff_seed_from_continuity(base) -> dict:
    """The day rows we already paid for, free again: scratch/continuity.json
    holds per-video calendar rows for the back catalogue pulled 2026-11-05.
    Reading them back is what puts 56 shipped videos on the new scoreboard
    tonight without asking YouTube once. A copy without that file simply
    starts its own ledger. {video_id: {day: views, ...}}."""
    import json as _jS
    import os as _oS
    out = {}
    try:
        _p = _oS.path.join(str(base), "scratch", "continuity.json")
        if not _oS.path.exists(_p):
            return {}
        _d = _jS.loads(open(_p, encoding="utf-8").read()) or {}
        for _v in (_d.get("videos", []) or []):
            _rows = {str(_x.get("day")): int(_x.get("views", 0) or 0)
                     for _x in (_v.get("daily") or []) if _x.get("day")}
            if _v.get("id") and _rows:
                out[str(_v["id"])] = _rows
    except Exception:  # noqa: BLE001
        return out
    return out


def pub_dates_path(base) -> str:
    from pathlib import Path as _P
    return str(_P(base) / "output" / ".forge" / "publish_dates.json")


def refresh_pub_dates(yt, uploads, base, max_batches: int = 4) -> dict:
    """{video_id: YouTube's own publish stamp (UTC)}.

    Why this exists: output/.uploads.json records the moment our own machine
    filed the upload, and for 7 of the first 50 videos that stamp is a calendar
    day BEFORE the video actually went live. A cliff read against that stamp
    finds no day-0 row and prints a zero — an instrument lie, not a real death.
    YouTube's snippet.publishedAt is the same stamp the 56-video baseline was
    measured with, so the scoreboard and the baseline finally speak the same
    language.

    Publish dates never change, so this is fetched once and cached for good:
    ~2 API calls for 67 videos (50 ids per call), zero on every later night.
    Never raises; a dead API returns whatever is already on paper."""
    import json as _jP
    import os as _oP
    out = {}
    try:
        _p = pub_dates_path(base)
        if _oP.path.exists(_p):
            _d = _jP.loads(open(_p, encoding="utf-8").read()) or {}
            if isinstance(_d, dict):
                out = {str(k): str(v) for k, v in _d.items()
                       if k and v and not str(k).startswith("_")}
    except Exception:  # noqa: BLE001
        out = {}
    try:
        _ids = []
        for _u in (uploads or []):
            _vid = str(_u.get("id", "") or "")
            if _vid and _vid not in out:
                _ids.append(_vid)
        _ids = list(dict.fromkeys(_ids))[:max(0, max_batches) * 50]
        _calls = 0
        for _i in range(0, len(_ids), 50):
            try:
                for _it in (yt.videos().list(
                        part="snippet", id=",".join(_ids[_i:_i + 50]))
                        .execute() or {}).get("items", []):
                    _sn = _it.get("snippet", {}) or {}
                    if _it.get("id") and _sn.get("publishedAt"):
                        out[str(_it["id"])] = str(_sn["publishedAt"])
                _calls += 1
            except Exception:  # noqa: BLE001
                continue
        if out:
            out["_calls"] = _calls
            try:
                from safe_state import write_json as _wjP
                _wjP(pub_dates_path(base),
                     {k: v for k, v in out.items() if k != "_calls"})
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    return out


def refresh_cliff(an, uploads, base, views_by_id=None, today=None,
                  max_calls: int = 12, pub_by_id=None) -> dict:
    """Read + extend the cliff ledger, then answer with it.

    Cheapest honest path first: a video whose opening AND day-1 are both judged
    is frozen and never queried again, so the whole back catalogue costs zero
    on any night after the first. A video still running its shipping day is not
    queried at all (nothing could be judged yet). Only the few videos in their
    first two days ever reach the API, and never more than `max_calls` of them
    in one join — the cliff cannot become a quota leak.

    `uploads`: [{"id", "time", ...}] straight from output/.uploads.json.
    `pub_by_id`: YouTube's own publish stamps (refresh_pub_dates). Preferred
    over the ledger's `time`, because the ledger records when our machine filed
    the upload — which for some videos is a day before it went live.
    `views_by_id`: lifetime views from the same join, used only to show where
    the Studio count and the day rows disagree (they do — 4 videos so far),
    never to fill in a missing day."""
    import datetime as _dtR
    import os as _oR
    cache = load_cliff_cache(base)
    _seed = _cliff_seed_from_continuity(base)
    _todo = []
    for _u in (uploads or []):
        try:
            _vid = str(_u.get("id", "") or "")
            if not _vid:
                continue
            _pub = str((pub_by_id or {}).get(_vid, "") or "")
            _stamp_src = "youtube:publishedAt" if _pub else ""
            if not _pub:
                _pub = str(_u.get("publishedAt", "") or "")
                _stamp_src = "ledger:publishedAt" if _pub else ""
            if not _pub:
                # Last resort, and it is known to be wrong for some videos:
                # the ledger's own filing time, which for 7 of the first 50
                # preceded the live date by a calendar day.
                _pub = str(_u.get("time", "") or "")
                _stamp_src = "ledger:time" if _pub else "none"
            if not _pub:
                _stamp_src = "none"
            _pubday, _today = _cliff_dates(_pub, today)
            if _pubday is None:
                # No readable publish day: keep an honest unstamped row so the
                # tracked count cannot quietly shrink. Nothing is judged.
                _row = cliff_from_rows({}, "", today)
                _row.update({"source": "unstamped", "video_id": _vid,
                             "title": str(_u.get("title", "") or "")[:60],
                             "pub_stamp_source": _stamp_src})
                cache.setdefault(_vid, _row)
                continue
            _age = (_today - _pubday).days
            _prev = cache.get(_vid) or {}
            _live = (_prev.get("opening_status") == "not_yet_judged"
                     or _prev.get("day1_status") == "not_yet_judged")
            # A row judged against a different publish day was judged against
            # the wrong calendar: it is not frozen, it is re-worked.
            _rework = bool(_prev) and str(_prev.get("pub_day") or "") != (
                _pubday.isoformat())
            if _prev and not _live and not _rework:
                continue  # frozen: this video's verdict is already on paper
            if _age >= 2 and _seed.get(_vid):
                # Back catalogue, free: rows already paid for.
                _row = cliff_from_rows(_seed[_vid], _pub, today)
                _row["source"] = "seed:scratch/continuity.json"
                _row["video_id"] = _vid
                _row["title"] = str(_u.get("title", "") or "")[:60]
                _row["pub_day"] = _pubday.isoformat()
                _row["pub_stamp_source"] = _stamp_src
                _row["frozen"] = (_row["opening_status"] != "not_yet_judged"
                                  and _row["day1_status"] != "not_yet_judged")
                cache[_vid] = _row
                continue
            if _age < 1:
                # Nothing is judgeable yet: keep the honest waiting row and
                # spend zero quota on it.
                _row = cliff_from_rows({}, _pub, today)
                _row["source"] = "waiting"
                _row["video_id"] = _vid
                _row["title"] = str(_u.get("title", "") or "")[:60]
                _row["pub_day"] = _pubday.isoformat()
                _row["pub_stamp_source"] = _stamp_src
                cache[_vid] = _row
                continue
            if len(_todo) >= max_calls:
                continue  # the cap: the rest wait for tomorrow, never guessed
            _todo.append((_vid, _pub, _prev,
                          str(_u.get("title", "") or "")[:60], _stamp_src))
        except Exception:  # noqa: BLE001
            continue
    _calls = 0
    for _vid, _pub, _prev, _title, _stamp_src in _todo:
        _rows = {}
        try:
            _rows = {str(_r[0])[:10]: int(_r[1] or 0) for _r in
                     (an.reports().query(
                         ids="channel==MINE",
                         startDate=_cliff_dates(_pub, today)[0].isoformat(),
                         endDate=_dtR.date.today().isoformat(),
                         metrics="views", dimensions="day",
                         filters="video==" + _vid).execute()
                      .get("rows", []) or []) if _r}
            _calls += 1
            _row = cliff_from_rows(_rows, _pub, today)
            _row["source"] = "analytics:day-rows"
            _row["fails"] = 0
        except Exception as _eC:  # noqa: BLE001
            _row = dict(_prev) if _prev else cliff_from_rows({}, _pub, today)
            if not _prev:
                # Nothing is known about this video, so NOTHING is claimed:
                # an unreadable ledger must not become a verdict of death.
                _row.update({"opening_views": None, "cleared_cliff": None,
                             "day1_views": None, "alive_day1": None,
                             "opening_status": "not_yet_judged",
                             "day1_status": "not_yet_judged",
                             "unreadable": True})
            _row["fails"] = int(_row.get("fails", 0) or 0) + 1
            _row["note"] = (f"day rows unavailable ({str(_eC)[:60]}); "
                            "last known state kept, never guessed")
            # A video that has aged out and still cannot be read is declared
            # unreadable and frozen, so a dead API does not re-ask nightly.
            _pubday, _today = _cliff_dates(_pub, today)
            if _pubday is not None and (_today - _pubday).days > 14:
                _row["frozen"] = True
        _row["frozen"] = bool(_row.get("frozen")) or (
            _row.get("opening_status") not in (None, "not_yet_judged")
            and _row.get("day1_status") not in (None, "not_yet_judged"))
        _row["video_id"] = _vid
        _row["title"] = _title
        _pd = _cliff_dates(_pub, today)[0]
        _row["pub_day"] = _pd.isoformat() if _pd else ""
        _row["pub_stamp_source"] = _stamp_src
        try:
            _lv = int((views_by_id or {}).get(_vid, 0) or 0)
            _row["lifetime_views"] = _lv
            # His eyes outrank the arithmetic: when the Studio count and the
            # day rows disagree, both are printed, neither is averaged.
            _row["studio_rows_disagree"] = bool(
                _lv and _row.get("rows_sum") is not None
                and abs(_lv - int(_row.get("rows_sum") or 0))
                > max(2, 0.10 * _lv))
            _row["studio_rows_delta"] = (_lv - int(_row.get("rows_sum") or 0))
        except Exception:  # noqa: BLE001
            pass
        cache[_vid] = _row
    if cache:
        try:
            save_cliff_cache(base, cache)
        except Exception:  # noqa: BLE001
            pass
    cache["_calls"] = _calls  # caller prints it; never a silent quota spend
    return cache


def cliff_rollup(cache: dict) -> dict:
    """The scoreboard, retargeted: how many shipped videos cleared the opening
    cliff and how many of the day-0 survivors were alive tomorrow — with the
    un-judged ones counted separately and loudly (B5), never folded into the
    denominator as deaths."""
    _rows = [v for k, v in (cache or {}).items()
             if k != "_calls" and isinstance(v, dict)]
    out = {"cliff": CLIFF_OPENING_VIEWS, "tracked": len(_rows),
           "opening_judged": 0, "cleared": 0, "below_cliff": 0,
           "cleared_pct": None, "day1_judged": 0, "alive_day1": 0,
           "alive_day1_pct": None, "alive_day1_above_cliff": 0,
           "above_cliff_judged": 0, "alive_day1_above_cliff_pct": None,
           "not_yet_judged": 0, "zero_opening": 0, "disagreements": 0,
           "stamp_counts": {}, "disagreement_ids": [], "baseline": CLIFF_BASELINE,
           "reads": []}
    for _r in _rows:
        _st = str(_r.get("pub_stamp_source") or "unknown")
        out["stamp_counts"][_st] = out["stamp_counts"].get(_st, 0) + 1
        if (_r.get("opening_status") == "not_yet_judged"
                or _r.get("day1_status") == "not_yet_judged"):
            out["not_yet_judged"] += 1
        if _r.get("opening_status") != "not_yet_judged":
            out["opening_judged"] += 1
            if _r.get("cleared_cliff"):
                out["cleared"] += 1
            else:
                out["below_cliff"] += 1
                if int(_r.get("opening_views") or 0) == 0:
                    out["zero_opening"] += 1
        if _r.get("day1_status") == "not_yet_judged":
            continue
        if _r.get("day1_status") in ("survived", "died"):
            # Survival is measured on the videos that got a first viewer;
            # one that never opened cannot survive, it just never started.
            if int(_r.get("opening_views") or 0) > 0:
                out["day1_judged"] += 1
                if _r.get("alive_day1"):
                    out["alive_day1"] += 1
        if _r.get("cleared_cliff") and _r.get("day1_status") in (
                "survived", "died"):
            out["above_cliff_judged"] += 1
            if _r.get("alive_day1"):
                out["alive_day1_above_cliff"] += 1
        if _r.get("studio_rows_disagree"):
            out["disagreements"] += 1
    out["cleared_pct"] = (round(100.0 * out["cleared"] / out["opening_judged"], 1)
                          if out["opening_judged"] else None)
    out["alive_day1_pct"] = (round(100.0 * out["alive_day1"] / out["day1_judged"], 1)
                             if out["day1_judged"] else None)
    out["alive_day1_above_cliff_pct"] = (
        round(100.0 * out["alive_day1_above_cliff"] / out["above_cliff_judged"], 1)
        if out["above_cliff_judged"] else None)
    for _r in sorted(_rows, key=lambda x: -int(x.get("opening_views") or 0))[:8]:
        out["reads"].append(f"{int(_r.get('opening_views') or 0):>4} open | "
                            f"day1={_r.get('day1_status')} | "
                            f"{str(_r.get('title') or _r.get('video_id') or '')[:44]}")
    _ids = [str(_r.get("video_id") or "") for _r in _rows
            if _r.get("studio_rows_disagree")]
    out["disagreement_ids"] = _ids[:10]
    return out


def cliff_report_lines(roll: dict) -> list:
    """Human-facing read of the retargeted scoreboard. Plain numbers, the
    baseline next to them, and the un-judged count where it cannot be missed."""
    try:
        _b = roll.get("baseline", {}) or {}
        out = ["--- THE CLIFF (opening views, not day-2 leftovers) ---",
               f"publish day read from: "
               + ", ".join(f"{k}={v}" for k, v in sorted(
                   (roll.get("stamp_counts") or {}).items())),
               f"tracked videos: {roll.get('tracked', 0)} | "
               f"opening judged: {roll.get('opening_judged', 0)} | "
               f"cleared {roll.get('cliff', CLIFF_OPENING_VIEWS)}+ views: "
               f"{roll.get('cleared', 0)}"
               + (f" ({roll.get('cleared_pct')}%)"
                  if roll.get("cleared_pct") is not None else "")
               + f"  [baseline {_b.get('cleared')}/{_b.get('shipped')} "
                 f"= {_b.get('cleared_pct')}%]"]
        if roll.get("not_yet_judged"):
            out.append(f"NOT YET JUDGED (a live day is never a death): "
                       f"{roll['not_yet_judged']} videos")
        if roll.get("day1_judged"):
            out.append(f"alive on day 1: {roll.get('alive_day1')}/"
                       f"{roll.get('day1_judged')} of the videos that got a "
                       f"first viewer = {roll.get('alive_day1_pct')}% "
                       f"[baseline {_b.get('day1_survival_pct')}%]")
        if roll.get("above_cliff_judged"):
            out.append(f"above the cliff: {roll.get('alive_day1_above_cliff')}/"
                       f"{roll.get('above_cliff_judged')} alive on day 1 = "
                       f"{roll.get('alive_day1_above_cliff_pct')}% "
                       f"[baseline {_b.get('day1_survival_above_cliff_pct')}%]")
        if roll.get("zero_opening"):
            out.append(f"never got a first viewer: {roll['zero_opening']} videos")
        if roll.get("disagreements"):
            out.append(f"Studio count vs day rows disagree: "
                       f"{roll['disagreements']} videos "
                       f"({', '.join(roll.get('disagreement_ids') or [])[:80]}) "
                       "— both kept, neither averaged")
        out.extend(roll.get("reads") or [])
        out.append("  -> output/.forge/day01.json + cliff.json "
                   "(telemetry only: the cliff never parks a video)")
        return out
    except Exception:  # noqa: BLE001
        return []


def build_run_index(base=None) -> dict:
    """run_id -> (script_lines, meta title, voice, fell_back, vo_seconds,
    thumb_variant, run_id), read from the three sidecars a render leaves.

    Why this is its own function instead of a loop inside join_outcomes: the
    join produced 52 of 67 rows with no script, no voice and no thumbnail
    variant, and every hook/voice comparison therefore compared nothing. The
    cause was not missing files -- they are on this disk. It was that each
    sidecar was looked for in exactly one place:

      * cuts:   output/ and the archive's SUBFOLDERS only. Measured
                2026-12-11: 39 archived cut sheets sit in the archive ROOT,
                47 in subfolders, 8 in output/. The glob saw 55 of 94.
      * meta:   output/ only. All 39 archived metas are in the archive root,
                and without the exact title the join cannot match a curve to
                the script that produced it -- so the cut sheets it did find
                were still unusable.
      * timings: assets/audio, which does hold 302 files -- but the voice was
                only ever read for runs whose cuts matched, so it went blank
                as a side effect of the two bugs above.

    Call it directly to test the join without touching YouTube.
    """
    import glob as _g
    import json as _js
    from pathlib import Path as _PP
    _b = _PP(base or _P(__file__).resolve().parent)
    homes = [_b / "output"]
    try:
        from safe_state import archive_dir as _adir
        _a = _adir()
        if _a:
            _ap = _PP(_a)
            if _ap not in homes:
                homes.append(_ap)
    except Exception:  # noqa: BLE001
        pass
    cut_files = []
    for _h in homes:
        try:
            cut_files += sorted(_g.glob(str(_h / "*_cuts.json")))
            cut_files += sorted(_g.glob(str(_h / "*/*_cuts.json")))
        except Exception:  # noqa: BLE001
            continue
    out: dict = {}
    for _cf in cut_files:
        try:
            _stem = _PP(_cf).stem
            if not _stem.endswith("_cuts"):
                continue
            _cd = _js.loads(open(_cf, encoding="utf-8").read())
            _texts = []
            _seen_line = set()
            for _c in _cd.get("cuts", []):
                try:
                    _li = int(_c.get("line", -1))
                    # One line is usually cut across two stock clips. Take the
                    # first cut per line index: the column is script_lines and
                    # a count that doubles whenever a line needed a second clip
                    # is a clip count, not a line count. Measured on the live
                    # ledger: 16 cuts, 7 lines.
                    if _li >= 0 and _c.get("text") and _li not in _seen_line:
                        _seen_line.add(_li)
                        _texts.append((_li, _c.get("text")))
                except Exception:  # noqa: BLE001
                    continue
            if not _texts:
                continue
            _run = _stem[:-len("_cuts")]
            _meta_t, _tvar = "", ""
            for _d in [_PP(_cf).parent] + homes:
                try:
                    _mp = _d / f"{_run}_final.mp4.meta.json"
                    if not _mp.exists():
                        continue
                    _md0 = _js.loads(_mp.read_text(encoding="utf-8")) or {}
                    _meta_t = str(_md0.get("title", "")) or _meta_t
                    _th = str(_md0.get("thumbnail", ""))
                    if not _tvar:
                        if "_money" in _th:
                            _tvar = "money"
                        elif "_clean" in _th:
                            _tvar = "clean"
                except Exception:  # noqa: BLE001
                    continue
                if _meta_t:
                    break
            _voice, _vfb, _vot = "", False, 0.0
            try:
                _tp = (_b / "assets" / "audio" /
                       f"{_run}_raw.mp3.timings.json")
                if _tp.exists():
                    _td = _js.loads(_tp.read_text(encoding="utf-8")) or {}
                    _voice = str(_td.get("voice_requested", ""))
                    _vfb = bool(_td.get("voice_fell_back", False))
                    _vot = round(sum(float(_l.get("duration", 0))
                                     for _l in _td.get("lines", [])), 3)
            except Exception:  # noqa: BLE001
                pass
            _prev = out.get(_run)
            _new = ([t for _, t in sorted(_texts)], _meta_t,
                    _voice, _vfb, _vot, _tvar, _run)
            # A run lives in two homes at once right after shipping. Keep the
            # copy that knows more, not whichever glob ran first.
            if _prev is None or sum(bool(x) for x in _new) > \
                    sum(bool(x) for x in _prev):
                out[_run] = _new
        except Exception:  # noqa: BLE001
            continue
    return out


def run_levels(base=None) -> dict:
    """run stem -> measured master loudness, from the mix sidecar.

    The level a viewer hears was never on the ledger: to ask "is our audio too
    quiet" this month the only option was to ffprobe the archive by hand, and
    that covered 8 of 72 rows. sound_engine now writes <run>_final.mp3.mix.json
    beside every mix it makes, so the number rides with the video that produced
    it. Runs the file predates are simply absent -- not zero. Never raises."""
    import glob as _gl
    import json as _js
    from pathlib import Path as _PP
    _b = _PP(base or _P(__file__).resolve().parent)
    out: dict = {}
    try:
        for _fp in _gl.glob(str(_b / "assets" / "audio"
                                / "*_final.mp3.mix.json")):
            try:
                _d = _js.loads(_PP(_fp).read_text(encoding="utf-8",
                                                  errors="replace"))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(_d, dict):
                continue
            _m = _d.get("measured_lufs")
            _stem = _PP(_fp).name[:-len("_final.mp3.mix.json")]
            if _stem and isinstance(_m, (int, float)):
                out[_stem[:120]] = float(_m)
    except Exception:  # noqa: BLE001
        return {}
    return out


def outbox_ships(base=None) -> dict:
    """video_id -> run stem, read from the durable publish receipts.

    This is the pairing the ledger never had. Title matching is a guess, and a
    guess only works while output/ still holds the sidecars -- output/ is
    cleaned weekly, YouTube needs days to report, so by the time a curve
    exists the script that made it is gone. 64 of 67 outcome rows read
    script_match="none" for that reason alone. The outbox is append-only,
    hash-chained, and written at the publish door, so video_id and the run
    that produced it are on the same line before either can be cleaned.
    Never raises; {} when there are no receipts yet.
    """
    import json as _js
    from pathlib import Path as _PP
    _b = _PP(base or _P(__file__).resolve().parent)
    _paths = []
    try:
        from outbox import _rows_path as _orp
        _paths.append(_PP(str(_orp())))
    except Exception:  # noqa: BLE001
        pass
    _paths.append(_b / "output" / ".forge" / "outbox.jsonl")
    out: dict = {}
    for _fp in _paths:
        try:
            if not _fp.exists():
                continue
            for _ln in _fp.read_text(encoding="utf-8",
                                      errors="replace").splitlines():
                try:
                    _r = _js.loads(_ln)
                except Exception:  # noqa: BLE001
                    continue
                if not isinstance(_r, dict):
                    continue
                _vid = str(_r.get("video_id") or "").strip()
                _stem = (str(_r.get("run_id") or "").strip()
                         or str(_r.get("key") or "").strip())
                if _vid and _stem:
                    out[_vid[:40]] = _stem[:120]
        except Exception:  # noqa: BLE001
            continue
    return out


def _pick_views(report, live):
    """Which number a film's outcome row carries, and the clock it came from.

    Neither clock over-counts the other: the Analytics report lands 24-48h late,
    and the counter on the video is a snapshot of one moment. So the larger is the
    best honest estimate of "how many people watched this", and the row says which
    instrument produced it -- measured 2026-12-18, the 90-day report still said 18
    for a film its own counter said was at 91.

    `live is None` means the snapshot never read this film. That is an absence,
    not a zero, and writing it as one is the fault this exists to stop: 7 of the
    12 newest films were recorded at 0 views while they were being watched.
    """
    rep = int(report or 0)
    if live is None:
        return rep, ("report" if rep else "no measurement")
    lv = int(live)
    if lv > rep:
        return lv, "live_counter"
    return rep, ("report" if rep else "live_counter")


def _keep_history(path, rows: list) -> list:
    """Films this batch never read keep their last known row.

    The join writes the whole ledger from the rows it just fetched, so any
    narrower run used to delete the rest of the channel's history on the way
    out: measured 2026-12-18, when `--join --limit 14` took 86 uploads down to
    14 rows. A film outside the batch is unread, not dead, so it is carried
    forward and named in the log, and the next full join refreshes it.
    """
    import json as _jH
    try:
        with open(path, encoding="utf-8", errors="replace") as _fH:
            prior = [_jH.loads(_l) for _l in _fH if _l.strip()]
    except Exception:  # noqa: BLE001
        return rows
    _fresh = {str(_r.get("video_id")) for _r in rows if _r.get("video_id")}
    _held = [_r for _r in prior
             if _r.get("video_id") and str(_r.get("video_id")) not in _fresh]
    if _held:
        print(f"   ledger kept {len(_held)} film(s) this batch did not read "
              f"-- a partial join must not delete history")
        return rows + _held
    return rows


def join_outcomes(limit: int = 0) -> list:
    """One row per upload: videoId → title, metrics, retention curve,
    script lines (fuzzy-matched cuts file, provenance noted), verdict.
    Written to output/.forge/outcomes.jsonl — the database the future
    agent trains on. Read-only APIs, never touches renders. Returns rows."""
    import json as _j
    import os as _o
    from pathlib import Path as _P
    _rows = []
    try:
        from health import stamp as _hbJ
        _hbJ("outcomes")
    except Exception:  # noqa: BLE001
        pass
    try:
        _base = _P(__file__).resolve().parent
        _ups = _j.loads((_base / "output" / ".uploads.json").read_text(
            encoding="utf-8")) or []
        if limit:
            _ups = _ups[-limit:]
        if not _ups:
            return []
        from upload_engine import get_credentials
        from proc import build_google as _bgJ
        _creds = get_credentials()
        _yt = _bgJ("youtube", "v3", _creds)
        _an = _bgJ("youtubeAnalytics", "v2", _creds)
        _stats = {s.get("id"): s for s in fetch_stats(_yt, _an, 90) or []}
        # The other clock, read off the snapshot the Numbers card already paid
        # for -- a disk read, no new quota. Measured 2026-12-18 across the 12
        # newest films: this join had recorded 0 views for 7 of them, including
        # the channel's best film at 104, because the report lands 24-48h late
        # and the join runs the same night. A row that files a zero for a film
        # people watched teaches the next script the opposite of what happened,
        # so the counter fills the hole and the row says which clock it came from.
        _live, _live_asof = {}, ""
        try:
            import numbers_engine as _NEdb
            _snapN = _NEdb.read() or {}
            for _rN in (_snapN.get("youtube") or {}).get("rows") or []:
                _vN = (_rN.get("live") or {}).get("views")
                if _rN.get("video_id") and _vN is not None:
                    _live[str(_rN["video_id"])] = int(_vN)
            _live_asof = str(_snapN.get("as_of") or "")
        except Exception:  # noqa: BLE001
            pass
        # THE CLIFF (B1/B5): the day-0/day-1 scoreboard rides the same join.
        # Local ledger + seeds first, so a normal night spends 0-3 API calls,
        # never more than 12. The publish day comes from YouTube's own stamp,
        # cached once (publish dates never change) — the same stamp the 56-video
        # baseline was measured with. The upload ledger's `time` is only a
        # fallback: it is the night OUR machine filed the video, which for 7 of
        # the first 50 was a calendar day before it went live, and a cliff read
        # against it prints a zero the channel never saw.
        _cliff = {}
        try:
            _pubs = refresh_pub_dates(_yt, _ups, _base)
            _cliff = refresh_cliff(
                _an, _ups, _base,
                {str(_k): int((_v or {}).get("views", 0) or 0)
                 for _k, _v in _stats.items()},
                pub_by_id={k: v for k, v in _pubs.items() if k != "_calls"})
            print(f"   publish stamps: "
                  f"{len([k for k in _pubs if k != '_calls'])} videos "
                  f"({int(_pubs.get('_calls', 0) or 0)} API call(s) this join)")
        except Exception as _eC:  # noqa: BLE001
            print(f"   cliff skipped honestly: {str(_eC)[:70]}")
        # G-5: per-video geography (filters loop; batched combo
        # rejected by the API). Only uploads with views earn queries --
        # counted in either clock now. Measured 2026-12-18: the report said 0 for
        # 7 films the counter said were watched, so the channel's best-performing
        # videos were the ones earning no geography at all. Costs up to one
        # extra query per young film, against a 10,000-unit day.
        try:
            _with_views = [str(_e.get("id", "")) for _e in _ups
                           if _stats.get(str(_e.get("id", "")), {}).get(
                               "views", 0) > 0
                           or int(_live.get(str(_e.get("id", "")), 0) or 0) > 0]
            _geo = fetch_geo(_an, 90, _with_views)
        except Exception:  # noqa: BLE001
            _geo = {}
        # Channel traffic mix: ONE query (dimensions=
        # insightTrafficSourceType), no per-video cost. Per-video
        # traffic would cost a query per video — channel mix answers
        # "where do viewers come from" honestly at 1 query. Stored
        # dated; rows reference the mix date, never fake per-video
        # splits.
        _traffic_mix, _traffic_date = {}, ""
        try:
            import datetime as _dtT
            _tr = _an.reports().query(
                ids="channel==MINE",
                startDate=(date.today() - timedelta(days=14)).isoformat(),
                endDate=date.today().isoformat(),
                metrics="views",
                dimensions="insightTrafficSourceType",
                sort="-views", maxResults=10).execute()
            _traffic_mix = {str(_rw[0]): int(_rw[1] or 0)
                            for _rw in (_tr.get("rows", []) or [])
                            if _rw}
            _traffic_date = date.today().isoformat()
            try:
                with open(_base / "output" / ".forge" / "traffic_mix.json",
                          "w", encoding="utf-8") as _tf:
                    _tf.write(_j.dumps({"date": _traffic_date,
                                        "mix": _traffic_mix,
                                        "window_days": 14}, indent=1))
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass
        # Backfill missing ledger titles from the channel itself: old
        # uploads recorded id-only, which starves every title join.
        # Read-only call, local ledger update, runs at most once per
        # missing title (persisted immediately).
        try:
            _missing = [str(_e.get("id", "")) for _e in _ups
                        if _e.get("id") and not str(_e.get("title", ""))]
            if _missing:
                from main import load_uploads as _lu0  # noqa
                _got: dict = {}
                for _i in range(0, len(_missing), 50):
                    for _it in _yt.videos().list(
                            part="snippet", id=",".join(
                                _missing[_i:_i + 50])).execute().get(
                                    "items", []):
                        _got[_it["id"]] = _it["snippet"]["title"]
                if _got:
                    import datetime as _dt0
                    for _e in _ups:
                        if _e.get("id") in _got and not _e.get("title"):
                            _e["title"] = _got[_e["id"]]
                            _e.setdefault(
                                "time",
                                _dt0.datetime.now().isoformat(
                                    timespec="minutes"))
                    from safe_state import write_json as _wjU
                    _wjU(str(_base / "output" / ".uploads.json"),
                         _ups[-500:])
        except Exception:  # noqa: BLE001
            pass
        try:
            from content_gen import topic_twins as _tw
        except Exception:  # noqa: BLE001
            _tw = None
        # REMATCH cohort: titles in output/.rematch.json ride tagged so
        # head-to-heads compare against baselines, not vibes.
        _rematch = []
        try:
            _rm = _j.loads((_base / "output" / ".rematch.json").read_text(
                encoding="utf-8")) or {}
            _rematch = [str(t) for t in (_rm.get("titles", []) or [])]
        except Exception:  # noqa: BLE001
            pass
        # Standing quota: retention-focus slot titles (workday 2+2).
        _focus = []
        try:
            _fc = _j.loads((_base / "output" / ".focus.json").read_text(
                encoding="utf-8")) or {}
            _focus = [str(t) for t in (_fc.get("titles", []) or [])]
        except Exception:  # noqa: BLE001
            pass
        # Deterministic join first: cuts + finals share the run_id stem
        # (topic + timestamp), and each final's .meta.json carries the
        # exact title that went to YouTube. Fuzzy twins only as fallback.
        # The sidecar lookup lives in build_run_index so it can be tested
        # without a YouTube grant. It used to miss 39 of 94 archived cut
        # sheets (they sit in the archive ROOT, not a week folder) and every
        # archived title (meta was read from output/ only) -- which is the
        # whole reason 52 of 67 outcome rows joined with no script, no voice
        # and no thumbnail variant, and every hook/voice comparison since has
        # been comparing rows that carry no information.
        _by_run = build_run_index(_base)
        # Hook fallback ledger: see load_hook_ledger. The join below reads a
        # cut sheet when the archived folder still has one; when it does not,
        # the topic's factory winner is the only surviving record of what
        # opened the video.
        _hooks_by_topic = load_hook_ledger(
            _base / "output" / ".hook_choice.jsonl")

        _ships = outbox_ships(_base)
        _levels = run_levels(_base)
        _skips = []
        for _e in _ups:
            try:
                _vid = str(_e.get("id", ""))
                _title = str(_e.get("title", ""))
                if not _vid:
                    continue
                _s = _stats.get(_vid, {})
                _ret = fetch_retention(_an, _vid)
                _lines, _match = [], "none"
                _voice, _vfb, _vot = "", False, 0.0
                _tvar, _runstem = "", ""
                _cohort = ""
                # Exact pairing before any title guessing: the receipt at the
                # publish door names the run that became this video.
                _ob = _ships.get(_vid) or ""
                if _ob and _ob in _by_run:
                    (_ls, _mt, _vv, _vf, _vt,
                     _tv, _rs) = _by_run[_ob]
                    _lines, _match = _ls[:8], "exact:outbox_run_id"
                    _voice, _vfb, _vot = _vv, _vf, _vt
                    _tvar, _runstem = _tv, _rs
                if _title:
                    try:
                        # REMATCH cohort: twinning a rematch base is not
                        # enough (the ORIGINAL twins itself). Only the
                        # 2nd+ upload twinning a base is the rematch.
                        _twin_bases = []
                        for _rt in _rematch:
                            try:
                                if _rt.strip().lower() == \
                                        _title.strip().lower():
                                    _twin_bases.append(_rt)
                                elif _tw is not None and (
                                        _tw(_title, [_rt]) or
                                        _tw(_rt, [_title])):
                                    _twin_bases.append(_rt)
                            except Exception:  # noqa: BLE001
                                continue
                        if _twin_bases:
                            _n = 0
                            for _e2 in _ups:
                                try:
                                    _ot = str(_e2.get("title", ""))
                                    if not _ot:
                                        continue
                                    for _b in _twin_bases:
                                        if _ot.strip().lower() == \
                                                _b.strip().lower():
                                            _n += 1
                                            break
                                        if _tw is not None and (
                                                _tw(_ot, [_b]) or
                                                _tw(_b, [_ot])):
                                            _n += 1
                                            break
                                except Exception:  # noqa: BLE001
                                    continue
                            if _n >= 2:
                                _cohort = "retention-rematch"
                        if not _cohort:
                            for _ft in _focus:
                                if _ft.strip().lower() == \
                                        _title.strip().lower() \
                                        or (_tw is not None and (
                                            _tw(_title, [_ft]) or
                                            _tw(_ft, [_title]))):
                                    _cohort = "retention-focus"
                                    break
                    except Exception:  # noqa: BLE001
                        pass
                    if not _lines:
                        for _run, (_ls, _mt, _vv, _vf, _vt,
                                     _tv, _rs) in _by_run.items():
                            try:
                                if _mt and (_mt.strip().lower()
                                            == _title.strip().lower()
                                            or (_tw is not None and (
                                                _tw(_title, [_mt]) or
                                                _tw(_mt, [_title])))):
                                    _lines, _match = (_ls[:8],
                                                      "exact:run_id+title")
                                    _voice, _vfb, _vot = _vv, _vf, _vt
                                    _tvar, _runstem = _tv, _rs
                                    break
                            except Exception:  # noqa: BLE001
                                continue
                if not _lines and _tw is not None and _title:
                    for _run, (_ls, _mt, _vv, _vf, _vt,
                               _tv, _rs) in _by_run.items():
                        try:
                            _probe = " ".join(_ls[:2])
                            if _tw(_title, [_probe]) or _tw(
                                    _probe, [_title]):
                                _lines, _match = _ls[:8], "fuzzy:topic_twins"
                                _voice, _vfb, _vot = _vv, _vf, _vt
                                _tvar, _runstem = _tv, _rs
                                break
                        except Exception:  # noqa: BLE001
                            continue
                _hook_src = "rendered line 0" if _lines else ""
                if not _lines and _title:
                    _hw = hook_for_title(_title, _hooks_by_topic)
                    if _hw:
                        _lines = [_hw]
                        _match = "hook:topic_exact"
                        _hook_src = ("factory winner for this topic "
                                     "(no cut sheet survived)")
                _hook_fam = ""
                if _lines:
                    try:
                        from content_gen import hook_family as _hfR
                        _hook_fam = _hfR(str(_lines[0]))
                    except Exception:  # noqa: BLE001
                        _hook_fam = ""
                _rep_views = int(_s.get("views", 0) or 0)
                _lvw = _live.get(_vid)
                _best_views, _views_src = _pick_views(_rep_views, _lvw)
                # The machine's own scorecard for this film. Measured
                # 2026-12-20: all 87 rows in this ledger carried an empty
                # "verdict" and no score, so 28 days of gate refusals were
                # never checked against what viewers did -- the gate was
                # grading a test with no answer key. Disk read, no API call.
                try:
                    import numbers_engine as _NEx
                    _gateN = _NEx.gate_for(_vid)
                except Exception:  # noqa: BLE001
                    _gateN = {}
                _row = {"video_id": _vid, "title": _title,
                        # Scoreboard first needs attribution. Measured
                        # 2026-12-15: 72 of 72 existing rows carried no platform
                        # at all, so "views on YouTube and Instagram" could not
                        # have been answered from this file even in principle.
                        # Shorts run to 180s, so that is the split.
                        "platform": "youtube",
                        "surface": ("shorts" if _vot and _vot <= 180
                                    else ("long" if _vot else "unknown")),
                        "views": _best_views,
                        # Which clock this number came from, so nothing down the
                        # line silently ranks a live counter against a report
                        # window as if they were the same measurement. Both raw
                        # numbers stay on the row: the disagreement is the data.
                        "views_src": _views_src,
                        "views_report": _rep_views,
                        "views_live": _lvw,
                        "views_live_at": _live_asof if _lvw is not None else "",
                        "gate_verdict": _gateN.get("verdict", ""),
                        "gate_score": _gateN.get("score"),
                        "gate_bar": _gateN.get("bar"),
                        "gate_failed": _gateN.get("failed") or [],
                        "gate_receipt": _gateN.get("receipt", ""),
                        "retention_pct": _s.get("retention_pct", 0),
                        "avg_view_pct": _s.get("avg_view_pct", 0),
                        "minutes_watched": _s.get("minutes_watched", 0),
                        "shares": _s.get("shares", 0),
                        "subs_net": _s.get("subs_net", 0),
                        "retention": _ret,
                        "script_lines": _lines[:8],
                        "script_match": _match,
                        "voice": _voice, "voice_fell_back": _vfb,
                        "vo_total_s": _vot,
                        "cohort": _cohort,
                        "geo": _geo.get(_vid, {}),
                        "traffic_mix_date": _traffic_date,
                        "curve_ok": bool((_ret or {}).get("n", 0) > 0),
                        "ctr": _s.get("ctr"),
                        "ctr_note": ("measured" if _s.get("ctr") is not None
                                     else "shorts rows carry no CTR — "
                                     "retention is the proxy until then"),
                        "impressions": _s.get("impressions"),
                        "thumb_variant": _tvar,
                        "hook_text": (_lines[0] if _lines else ""),
                        "hook_source": _hook_src,
                        "hook_family": _hook_fam,
                        "hook30": (_ret or {}).get("hook30"),
                        "cuts_ref": _runstem,
                        # None when the run predates the mix sidecar: an
                        # absent level is not a level of zero.
                        "master_lufs": (_levels.get(_runstem)
                                        if _runstem else None),
                        "subs_delta": _s.get("subs_net", 0),
                        "saves": None,
                        "saves_note": "no per-video saves metric in the "
                        "Analytics API; shares carry belief until then",
                        "publishedAt": _e.get("time") or None,
                        "cliff": {k: v for k, v in
                                  (_cliff.get(_vid) or {}).items()
                                  if k not in ("video_id", "title")},
                        "verdict": _s.get("verdict", "")}
                _rows.append(_row)
            except Exception as _eRw:  # noqa: BLE001
                # One broken upload must not stop the join, but it must not
                # disappear either: 48 of 72 rows once vanished into a bare
                # `continue` and the night printed a clean zero.
                _skips.append(f"{_vid or _title[:24]}: {str(_eRw)[:90]}")
                continue
        if _skips:
            print(f"   {len(_skips)} upload(s) failed to join, first: "
                  f"{_skips[0]}")
        if _rows:
            _dest = _base / "output" / ".forge" / "outcomes.jsonl"
            _dest.parent.mkdir(parents=True, exist_ok=True)
            _rows = _keep_history(_dest, _rows)
            with open(_dest, "w", encoding="utf-8") as _f:
                for _r in _rows:
                    _f.write(_j.dumps(_r) + "\n")
            # The retargeted scoreboard, filed beside the rows it reads and
            # printed where the owner will see it. Zero extra quota: pure
            # local arithmetic over the ledger the join just refreshed.
            try:
                _roll = cliff_rollup(_cliff)
                _roll["join_date"] = date.today().isoformat()
                _roll["api_calls_this_join"] = int(
                    (_cliff or {}).get("_calls", 0) or 0)
                if limit:
                    # The scoreboard covers the slice that was fetched, not the
                    # channel. Say so, or a partial run reads as a verdict.
                    _roll["partial_batch"] = int(limit)
                (_base / "output" / ".forge" / "cliff.json").write_text(
                    _j.dumps(_roll, indent=1, ensure_ascii=False),
                    encoding="utf-8")
                for _cl in cliff_report_lines(_roll):
                    print(_cl)
            except Exception as _eR:  # noqa: BLE001
                print(f"   cliff rollup skipped honestly: {str(_eR)[:70]}")
            # Shape vs early-watch, computed from the rows just written.
            # Zero quota, local arithmetic, and it prints its own holes.
            try:
                _gr = grade_hook_families(_rows)
                (_base / "output" / ".forge" /
                 "hook_grade.json").write_text(
                    _j.dumps(_gr, indent=1, ensure_ascii=False),
                    encoding="utf-8")
                print(f"Hook shapes graded: "
                      f"{_gr.get('graded')}/{_gr.get('rows')} rows")
                for _tl in (_gr.get("table") or []):
                    print("  " + _tl)
                if _gr.get("note"):
                    print("  note: " + _gr["note"])
                print("  -> output/.forge/hook_grade.json")
            except Exception:  # noqa: BLE001
                pass
            # Daily snapshot ledger: {date, views:{vid:n}} appended per
            # join (cap 90d). Velocity = slope across points, None with
            # <2 points — the "first 14 days" instrument the 414-view
            # mystery was missing. Zero quota: pure local arithmetic.
            try:
                import datetime as _dtV
                _vp = _base / "output" / ".forge" / "views_daily.jsonl"
                _pts = []
                try:
                    if _vp.exists():
                        for _ln in open(_vp, encoding="utf-8",
                                        errors="replace"):
                            try:
                                if _ln.strip():
                                    _pts.append(_j.loads(_ln))
                            except Exception:  # noqa: BLE001
                                continue
                except Exception:  # noqa: BLE001
                    pass
                _todayV = _dtV.date.today().isoformat()
                if not _pts or _pts[-1].get("date") != _todayV:
                    _pts.append({"date": _todayV,
                                 "views": {str(_r.get("video_id", "")):
                                           int(_r.get("views", 0) or 0)
                                           for _r in _rows
                                           if _r.get("video_id")}})
                    _pts = _pts[-90:]
                    with open(_vp, "w", encoding="utf-8") as _vf:
                        for _p in _pts:
                            _vf.write(_j.dumps(_p) + "\n")
                # Velocity per row from the ledger just written: slope
                # across dated points, None with <2 points. Rewritten
                # into outcomes below so rows carry it.
                try:
                    import datetime as _dtW
                    _series: dict = {}
                    for _p in _pts:
                        try:
                            _pd = _dtW.date.fromisoformat(
                                str(_p.get("date", "")))
                            for _vid2, _vv in (
                                    _p.get("views", {}) or {}).items():
                                _series.setdefault(
                                    str(_vid2), []).append(
                                        (_pd, int(_vv or 0)))
                        except Exception:  # noqa: BLE001
                            continue
                    for _r in _rows:
                        try:
                            _ss = sorted(_series.get(
                                str(_r.get("video_id", "")), []))
                            if len(_ss) >= 2:
                                _days = max(1, (_ss[-1][0] -
                                                _ss[0][0]).days)
                                _r["velocity_14d"] = round(
                                    (_ss[-1][1] - _ss[0][1]) / _days, 1)
                            else:
                                _r["velocity_14d"] = None
                        except Exception:  # noqa: BLE001
                            _r["velocity_14d"] = None
                    with open(_dest, "w", encoding="utf-8") as _f:
                        for _r in _rows:
                            _f.write(_j.dumps(_r) + "\n")
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
            # Nightly voice-retention join: per-voice retention aggregates
            # ride every join. FROZEN: descriptive only, zero enforcement —
            # no voice wins or loses until the join itself rules (lift).
            try:
                _vagg: dict = {}
                for _r in _rows:
                    try:
                        _ret = _r.get("retention") or {}
                        if not (_ret.get("n", 0) or 0) > 0:
                            continue
                        _v = str(_r.get("voice") or "unknown")
                        if _r.get("voice_fell_back"):
                            _v += " (fell-back)"
                        _a = _vagg.setdefault(
                            _v, {"n": 0, "ret_sum": 0.0})
                        _a["n"] += 1
                        _a["ret_sum"] += float(
                            _r.get("retention_pct", 0) or 0)
                    except Exception:  # noqa: BLE001
                        continue
                _vout = {"frozen": True,
                         "rules": "none until retention lift rules",
                         "voices": {
                             _v: {"n": _a["n"],
                                  "avg_retention_pct": round(
                                      _a["ret_sum"] / _a["n"], 1)}
                             for _v, _a in _vagg.items() if _a["n"]}}
                with open(_base / "output" / ".forge" /
                          "voice_retention.json", "w",
                          encoding="utf-8") as _vf:
                    _vf.write(_j.dumps(_vout, indent=1))
            except Exception:  # noqa: BLE001
                pass
            try:
                promotion_eligible()
            except Exception:  # noqa: BLE001
                pass
            # LISTEN whispers ride the nightly join: bleed list +
            # floors telemetry + drop-map join refresh every night.
            try:
                bleed_check()
            except Exception:  # noqa: BLE001
                pass
            try:
                map_join()
            except Exception:  # noqa: BLE001
                pass
            try:
                thumb_lab()
            except Exception:  # noqa: BLE001
                pass
            # P4 ears ride along when a client exists (read-only, ~5u).
            try:
                harvest_comments(_yt if "_yt" in dir() else None)
            except Exception:  # noqa: BLE001
                pass
            # HONESTY-2 freshness split, filed every join.
            try:
                freshness_file()
            except Exception:  # noqa: BLE001
                pass
            # MEASURE-3 auto-scrub rides the nightly join: test rows
            # purged into tombstones, live files stay clean.
            try:
                from content_gen import scrub_test_rows as _scrub
                _scrub()
            except Exception:  # noqa: BLE001
                pass
    except Exception as _eJ:  # noqa: BLE001
        # A revoked authorization used to end here as a silent `pass`, and the
        # nightly report printed "outcome rows: 0" — which reads as a channel
        # nobody watches, not as "the machine has not been allowed to look".
        # The reason is the only actionable thing the owner has, so it prints
        # and leaves a file beside the rows it replaced.
        import datetime as _dtJ
        print(f"   OUTCOMES JOIN FAILED: {str(_eJ)[:200]}")
        try:
            _fp = _P(__file__).resolve().parent / "output" / ".forge" / "join_failure.json"
            _fp.parent.mkdir(parents=True, exist_ok=True)
            _fp.write_text(_j.dumps(
                {"time": _dtJ.datetime.now().isoformat(timespec="minutes"),
                 "error": str(_eJ)[:500], "rows": len(_rows)}, indent=1),
                encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        try:
            # The nightly-brain heartbeat is stamped when the join STARTS, so a
            # job that dies on a revoked grant still looked fresh and healthy.
            # The failure now rides the same stamp the console reads.
            from health import FAILURE_NOTE, stamp as _hbF
            _hbF("outcomes", note=f"{FAILURE_NOTE}{str(_eJ)[:96]}")
        except Exception:  # noqa: BLE001
            pass
    return _rows


def report_text(stats: List[Dict]) -> str:
    if not stats:
        return "No watch data yet (videos need a few days to gather stats)."
    lines = ["\n--- RETENTION (last 28d, ranked) ---"]
    for s in stats:
        lines.append(
            f"{s['views']:>6} views | {s['avg_watch_s']:>5}s avg "
            f"({s['retention_pct']:>5}% watched) | {s['likes']:>4} likes | "
            f"{s['title'][:44]}\n  -> {s['verdict']}")
    return "\n".join(lines) + "\n"


# ---------------- Scout flywheel ----------------
# Winners teach the scout: words from YOUR high-retention titles boost
# candidate topics, so scouting compounds on your channel instead of the
# generic internet. Cached 24h in output/.channel_perf.json. Empty signals
# (new channel, API off) leave scoring byte-identical — never raises.
_PERF_FILE = "output/.channel_perf.json"
_PERF_TTL_H = 24

_STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "your",
              "you", "how", "what", "why", "when", "are", "was", "were",
              "has", "have", "had", "not", "but", "all", "any", "can",
              "will", "just", "into", "more", "most", "other", "some",
              "such", "only", "than", "then", "there", "their", "your",
              "day", "get", "got", "without"}


def _signal_words(title: str):
    """Title words worth learning: len>=3, no filler. Deliberately NOT the
    niche-keyword filter — that returned [] for real winner titles
    ('$47k Template', 'Micro-SaaS'), starving the flywheel with winners
    sitting right in front of it."""
    import re as _re
    return [w for w in _re.findall(r"[a-z0-9][a-z0-9-]*", (title or "").lower())
            if len(w) >= 3 and w not in _STOPWORDS]


def _perf_path() -> str:
    from pathlib import Path as _P
    return str(_P(__file__).resolve().parent / _PERF_FILE)


def load_signals() -> Dict[str, float]:
    """Cached winner-word weights. {} when no data — caller skips bonus."""
    import json as _j
    import os as _o
    import time as _t
    try:
        p = _perf_path()
        if _o.path.exists(p) and _t.time() - _o.path.getmtime(p) < _PERF_TTL_H * 3600:
            with open(p, encoding="utf-8") as f:
                data = _j.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        pass
    return {}


def channel_signals(stats: List[Dict]) -> Dict[str, float]:
    """Build + cache winner weights from a fetch_stats() result.

    Absolute winners = retention >= 40% (feed-tested). Fallback: when nothing
    clears 40% (young channels), the best 2 videos at >= 15% still teach the
    scout "more like your best" at halved weight — weak signals, honestly
    scaled, never zero learning. Needs views >= 5 either way.
    """
    import json as _j
    import os as _o
    signals: Dict[str, float] = {}
    try:
        pool = [s for s in stats if s.get("views", 0) >= 5]
        winners = [s for s in pool if s.get("retention_pct", 0) >= 40]
        divisor = 25
        if len(winners) < 2:
            pool.sort(key=lambda s: s.get("retention_pct", 0), reverse=True)
            winners = [s for s in pool[:2] if s.get("retention_pct", 0) >= 15]
            divisor = 50  # relative winners vote quietly
        if len(winners) < 2 and divisor == 25:
            return {}
        if not winners:
            return {}
        for s in winners:
            for w in _signal_words(s.get("title", "")):
                signals[w] = round(max(signals.get(w, 0.0),
                                       s["retention_pct"] / divisor), 2)
        _o.makedirs(_o.path.dirname(_perf_path()), exist_ok=True)
        with open(_perf_path(), "w", encoding="utf-8") as f:
            _j.dump(signals, f)
    except Exception:  # noqa: BLE001
        pass
    return signals


def suggest_clones(stats: List[Dict], n: int = 6) -> List[tuple]:
    """Second angles from retention winners: [(topic, reason)].

    Anti-sequel law (proven 10/10: "Part 11" ledger rot): NO "Part N"
    titles ever — only untold-side angles, max 1 per winner. Winners
    need views>=1000 AND retention>=40 (the old >=5 views / >=15%
    fallback cloned puddles). Below the bar returns [] with the
    truth, never consolation sequels. Sequels become scout topics
    (fresh titles get generated), never copies. The trend radar
    (500k/14d Shorts velocity) owns fresh discovery; this owns
    angles on proven keepers. Empty when there's nothing worth
    cloning. Never raises.
    """
    try:
        pool = [s for s in stats if s.get("views", 0) >= 1000]
        winners = [s for s in pool if s.get("retention_pct", 0) >= 40]
        winners.sort(key=lambda s: -s.get("retention_pct", 0))
        out: List[tuple] = []
        for s in winners:
            title = (s.get("title", "") or "").strip()
            if not title or len(out) >= n:
                break
            ret = s.get("retention_pct", 0)
            views = s.get("views", 0)
            short = title[:55].rstrip()
            core = short
            for cut in (" (2026)", " 2026", " (Part 2)"):
                core = core.replace(cut, "")
            out.append((f"The Untold Side of {core[:45].strip()}",
                        f"second angle on '{short[:40]}' "
                        f"({views:.0f} views, {ret:.0f}% watched)"))
        return out[:n]
    except Exception:  # noqa: BLE001
        return []


if __name__ == "__main__":
    import argparse
    _ap = argparse.ArgumentParser(description="Channel analytics + "
                                              "outcome join")
    _ap.add_argument("--join", action="store_true",
                     help="Write output/.forge/outcomes.jsonl "
                          "(one row per upload)")
    _ap.add_argument("--limit", type=int, default=0)
    _ap.add_argument("--pulse", action="store_true",
                     help="Write output/.views_pulse.json (48h views, "
                          "0 Data units, hourly schedule)")
    _a = _ap.parse_args()
    if _a.pulse:
        _p = write_pulse()
        print(f"pulse: {_p.get('views', 0)} views/{_p.get('window')} "
              f"(lag={_p.get('lag')}, ok={_p.get('ok')})")
    elif _a.join:
        try:
            _rows = join_outcomes(limit=_a.limit or 0)
        except Exception as _e:  # noqa: BLE001
            print(f"outcomes failed honestly: {_e}")
            raise SystemExit(1)
        print(f"outcome rows: {len(_rows)}")
        for _r in _rows[:5]:
            print(f"  {_r.get('views', 0):>6} views | "
                  f"{_r.get('retention_pct', 0):>5}% kept | "
                  f"match={_r.get('script_match')} | "
                  f"{str(_r.get('title', ''))[:50]}")
        # Lane analytics ride the join (local compute over fresh rows —
        # zero marginal quota): head-to-head + unit economics were defined
        # but never called, so the drill watched them rot past 36h. Each
        # failure is independent and loud; the join result stands regardless.
        try:
            _h2h = head_to_head()
            print(f"head-to-head: {_h2h.get('status', '?')}")
        except Exception as _eH:  # noqa: BLE001
            print(f"head-to-head skipped honestly: {_eH}")
        try:
            _ue = unit_economics()
            _vv = (_ue or {}).get("videos", [])
            _m = sum(1 for _v in _vv if _v.get("tokens") is not None)
            print(f"unit-economics: {_m} of {len(_vv)} shipped videos "
                  "carry a measured brain cost")
        except Exception as _eU:  # noqa: BLE001
            print(f"unit-economics skipped honestly: {_eU}")
        # The per-video, per-day snapshot the Numbers card and the front page's
        # live line read. This pass already holds credentials and is already on
        # the network, so the board is current by morning without a GUI ever
        # making a call. Measured 2026-12-17: the report said 42 while the films
        # themselves said 447, and nothing on this machine read the films.
        try:
            import numbers_engine as _NE
            _ns = _NE.refresh(days=7, limit=12, log=print)
            _ny = (_ns.get("youtube") or {}).get("rows") or []
            _ni = (_ns.get("instagram") or {})
            print("numbers: %d YouTube videos carrying %d day rows, "
                  "%d Instagram reels, %d account day points" % (
                      len(_ny), sum(len(r.get("days") or []) for r in _ny),
                      len(_ni.get("rows") or []),
                      len(_ni.get("account_days") or [])))
        except Exception as _eN:  # noqa: BLE001
            print(f"numbers snapshot skipped honestly: {_eN}")
    else:
        _ap.print_help()
