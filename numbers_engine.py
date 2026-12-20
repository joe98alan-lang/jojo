"""Per video, per day, for both platforms -- exactly as each vendor reports it.

Why this exists, measured 2026-12-17 23:5x: the owner's Studio screen said
473 views in 48 hours. The machine's own analytics path (`analytics_engine
.fetch_stats`) said 42 views in 7 days, returned no rows at all for the last
two days, and answered `averageViewPercentage = 0.0` on every row it did
return. The live per-video counters said 447. So every number the app showed
about its own films came from a report that is roughly two days late, and the
one truth available on the day -- the counter on the video -- was never read.

This file reads both, keeps them apart, and never merges them:

  * `live` -- the YouTube Data API statistics on the video itself. Near real
    time, and the only thing that can see a spike while it is happening.
  * `days` -- the Analytics *report*, one request per video for a per-day
    series (bulk day+video queries are rejected by Google, so cost is one
    call per film). This is the source that lags, and it is labelled as such.
  * Instagram has no per-media per-day series at all: Meta hands back lifetime
    numbers per media and a per-day series only at account level. Both are
    fetched, and the gap is written into the row instead of being papered over
    with a zero.

Nothing is invented, averaged or filled. A missing day stays missing and a
refusal keeps Meta's or Google's own words (`reels_engine.vendor_failure`
scrubs the token out of the message before it can reach a log).
"""
import json
import os
import re
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
#: The snapshot the app reads. Written whole, never appended: the board shows
#: one consistent moment rather than a merge of two fetch generations.
SNAPSHOT = BASE / "output" / ".forge" / "numbers.json"


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _int(v):
    try:
        return int(str(v).replace(",", ""))
    except Exception:  # noqa: BLE001
        return None


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")


def _stamp(stem):
    """The run time baked into a receipt name, as a sortable string.

    A receipt is named <topic>_<YYYYMMDD>_<HHMMSS>_final, so the run that made
    it is in the file name. Sorting on that beats sorting on mtime, which moves
    when a parked film is re-measured and would otherwise hand the answer key an
    older verdict for a newer film.
    """
    m = re.search(r"(\d{8}_\d{6})", str(stem or ""))
    return m.group(1) if m else ""


def gate_for(video_id: str) -> dict:
    """The gate receipt for a film that is now public, or {}.

    output/.served.jsonl knows the YouTube id and the topic it was cut from;
    the receipt is named after that topic. Nothing joined them: 118 verdicts
    and 163 served rows sat in the same folder and never spoke, so the gate has
    been refusing films for 28 days without one check of whether its reasons
    predict views. This is that check, and it costs no API call.
    """
    try:
        rows = [json.loads(l) for l in (BASE / "output" / ".served.jsonl")
                .read_text(encoding="utf-8", errors="replace")
                .splitlines() if l.strip()]
    except Exception:  # noqa: BLE001
        return {}
    topic = ""
    for r in reversed(rows):
        if str(r.get("video") or "") == str(video_id or ""):
            topic = str(r.get("topic") or "")
            break
    _key = _norm(topic)[:24]
    if not _key or _key in ("upload", "none"):
        return {}
    if _key not in _GATE_CACHE:
        best = None
        try:
            for f in (BASE / "output").glob("*.gate.json"):
                if _norm(f.stem).startswith(_key) and (
                        best is None
                        or (_stamp(f.stem), f.stat().st_mtime)
                        > (_stamp(best.stem), best.stat().st_mtime)):
                    best = f
        except Exception:  # noqa: BLE001
            best = None
        _GATE_CACHE[_key] = best
    f = _GATE_CACHE[_key]
    if not f:
        return {}
    try:
        g = json.loads(f.read_text(encoding="utf-8", errors="replace") or "{}")
    except Exception:  # noqa: BLE001
        return {}
    return {"verdict": str(g.get("verdict") or ""),
            "score": g.get("score"), "bar": g.get("bar"),
            "hook_score": g.get("hook_score"),
            "failed": [str(x) for x in (g.get("failed") or [])][:6],
            "receipt": f.name}


_GATE_CACHE = {}


# ---------------------------------------------------------------- YouTube ---
def youtube(days: int = 7, limit: int = 12, log=None) -> dict:
    """Live counters plus the per-day report, for the newest uploads.

    Returns {"rows": [...], "state": str, "days": n}. Never raises: a missing
    credential or a dead network is a row of nothing with the reason attached,
    which the board prints as the reason.
    """
    out = {"platform": "youtube", "rows": [], "days": int(days),
           "state": "", "fetched": _now_iso()}
    say = log if callable(log) else (lambda m: None)
    try:
        from upload_engine import get_credentials
        from proc import build_google as _bg
        cr = get_credentials()
        if not cr:
            out["state"] = "no YouTube credential on this machine"
            return out
        yt = _bg("youtube", "v3", cr)
        an = _bg("youtubeAnalytics", "v2", cr)
        ch = yt.channels().list(
            part="snippet,statistics,contentDetails", mine=True).execute()
        items = ch.get("items") or []
        if not items:
            out["state"] = "the credential answers for no channel"
            return out
        out["channel"] = "%s (%s)" % (
            items[0].get("snippet", {}).get("title", "?"), items[0].get("id", ""))
        pl = (items[0].get("contentDetails", {})
              .get("relatedPlaylists", {}).get("uploads", ""))
        lst = yt.playlistItems().list(
            part="contentDetails", playlistId=pl,
            maxResults=max(1, min(50, int(limit)))).execute()
        vids = [i["contentDetails"]["videoId"]
                for i in lst.get("items", []) if i.get("contentDetails")]
        out["state"] = "%d uploads named" % len(vids)
        if not vids:
            return out
        # Statistics in one call for all of them: this is the half that is
        # current, and it must not cost one request per film.
        meta = yt.videos().list(part="snippet,statistics,status",
                                id=",".join(vids)).execute()
        end = time.strftime("%Y-%m-%d", time.gmtime())
        start = time.strftime("%Y-%m-%d",
                              time.gmtime(time.time() - 86400 * max(1, days)))
        for it in meta.get("items", []):
            vid = it.get("id", "")
            st = it.get("statistics", {}) or {}
            row = {"video_id": vid,
                   "title": str(it.get("snippet", {}).get("title", ""))[:90],
                   "published": str(it.get("snippet", {}).get("publishedAt", "")),
                   "privacy": str((it.get("status") or {})
                                  .get("privacyStatus", "")),
                   "url": "https://youtu.be/" + vid,
                   "live": {"views": _int(st.get("viewCount")),
                            "likes": _int(st.get("likeCount"))},
                   "days": [], "report_state": "",
                   "gate": gate_for(vid)}
            try:
                q = an.reports().query(
                    ids="channel==MINE", startDate=start, endDate=end,
                    metrics="views,averageViewPercentage",
                    dimensions="day", filters="video==%s" % vid).execute()
                hdr = [h.get("name") for h in (q.get("columnHeaders") or [])]
                for r in (q.get("rows") or []):
                    d = dict(zip(hdr, r))
                    # The dimension is asked as `day`, and Google answers with a
                    # column literally named "day". Reading only "date" here
                    # produced rows with an empty stamp -- a number the board
                    # cannot place on a calendar is a number it cannot show.
                    _stamp = str(d.get("date") or d.get("day") or "")
                    row["days"].append({"date": _stamp,
                                        "views": _int(d.get("views")),
                                        "avg_view_pct": d.get(
                                            "averageViewPercentage")})
                row["days"] = [x for x in row["days"] if x["date"]]
                row["report_state"] = ("%d day rows" % len(row["days"])
                                       if row["days"] else
                                       "no day rows yet (reports lag ~24-48h)")
            except Exception as e:  # noqa: BLE001
                row["report_state"] = "report refused: %s" % str(e)[:110]
            out["rows"].append(row)
        say(f"[numbers] youtube: {len(out['rows'])} videos, "
            f"{sum(len(r['days']) for r in out['rows'])} day rows")
        try:
            _p = sum(1 for r in out["rows"]
                     if (r.get("gate") or {}).get("verdict"))
            if out["rows"]:
                say(f"[numbers] gate receipts on {_p} of {len(out['rows'])} "
                    "films -- the outcomes ledger carries them")
        except Exception as e:  # noqa: BLE001
            say(f"[numbers] gate join died: {str(e)[:90]}")
    except Exception as e:  # noqa: BLE001
        out["state"] = f"youtube lane failed: {type(e).__name__} {str(e)[:140]}"
    return out


# -------------------------------------------------------------- Instagram ---
#: Metric names this account answers for ONE reel, probed live 2026-12-17 on
#: media 18460312525122176: `views, reach, likes, comments, shares, saved,
#: total_interactions` return values. `impressions, plays, video_views,
#: watch_time, replies, forward_shares, engagement` are HTTP 400 refusals, and
#: one bad name kills the whole request -- which is why the first pass here
#: read nothing but a refusal where the real answer was 115 views.
_IG_METRICS = ("views,likes,comments,shares,saved,reach,total_interactions",
               "views,likes,comments,shares,reach")
#: Account grain, probed the same way: `period=day` is required (the same
#: metrics 400 without it) and `impressions` is not offered at account level.
_IG_ACCOUNT_METRICS = "reach,profile_views"


def _ig_sidecars(limit: int) -> list:
    """Finished films whose sidecar carries an Instagram media id, newest first."""
    found = []
    try:
        files = sorted(BASE.glob("output/*.meta.json"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
    except Exception:  # noqa: BLE001
        return found
    for p in files:
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        ig = isinstance(m, dict) and m.get("instagram")
        if isinstance(ig, dict) and str(ig.get("media_id") or "").strip():
            found.append({"file": p.name[:-len(".meta.json")],
                          "title": str(m.get("title", ""))[:90],
                          "media_id": str(ig["media_id"]).strip(),
                          "permalink": str(ig.get("permalink") or ""),
                          "posted": str(ig.get("time") or "")})
            if len(found) >= max(1, int(limit)):
                break
    return found


def instagram(days: int = 7, limit: int = 12, log=None) -> dict:
    """Lifetime insights per reel, plus the account's per-day series.

    There is no per-media per-day number on this API, so `per_day` on a row is
    always None and the reason is written on the row. The account series is a
    separate key because it is a different grain: one number per day for the
    whole account, not per film.
    """
    out = {"platform": "instagram", "rows": [], "days": int(days),
           "state": "", "account_days": [], "account_state": "",
           "fetched": _now_iso()}
    say = log if callable(log) else (lambda m: None)
    try:
        import reels_engine as R
        uid, tok = R.creds()
        if not tok:
            out["state"] = ("Instagram is not linked on this machine "
                            "(no IG_ACCESS_TOKEN)")
            return out
        side = _ig_sidecars(limit)
        out["state"] = ("%d posted reels have a media id on disk" % len(side)
                        if side else
                        "no reel sidecar carries an Instagram media id yet")
        for s in side:
            row = dict(s)
            row["lifetime"] = {}
            row["per_day"] = None
            row["per_day_note"] = ("Meta gives per-day numbers for the account, "
                                   "not for one reel")
            row["state"] = ""
            got = None
            for _mset in _IG_METRICS:
                try:
                    r = R._get(f"/{s['media_id']}/insights",
                               {"metric": _mset}, tok, timeout=20)
                    data = (r.json() or {}).get("data")
                    if isinstance(data, list) and data:
                        got = {str(d.get("name")): (d.get("values") or [{}])[0]
                               .get("value") for d in data
                               if isinstance(d, dict)}
                        break
                except Exception as e:  # noqa: BLE001
                    row["state"] = R.vendor_failure(e, tok)[:150]
            if got:
                row["lifetime"] = {k: _int(v) for k, v in got.items()}
                row["state"] = "ok"
            elif not row["state"]:
                row["state"] = "Meta returned no insight values for this reel"
            out["rows"].append(row)
        # Account grain: the one place Meta does hand out a day series.
        try:
            r = R._get(f"/{uid or 'me'}/insights",
                       {"metric": _IG_ACCOUNT_METRICS, "period": "day"},
                       tok, timeout=20)
            for blk in ((r.json() or {}).get("data") or []):
                if not isinstance(blk, dict):
                    continue
                for d in (blk.get("values") or []):
                    if not isinstance(d, dict):
                        continue
                    # A day bucket answers `end_time`; the docs shown to this
                    # account also carry `start_time`, and a missing stamp on a
                    # day row is a row the board cannot place, so it is skipped.
                    _st = str(d.get("end_time") or d.get("start_time") or "")
                    if not _st:
                        continue
                    out["account_days"].append({"date": _st[:10],
                                                "metric": str(blk.get("name",
                                                                      "")),
                                                "value": _int(d.get("value"))})
            out["account_state"] = (f"{len(out['account_days'])} day points"
                                    if out["account_days"] else
                                    "account insights empty or refused scope")
        except Exception as e:  # noqa: BLE001
            out["account_state"] = R.vendor_failure(e, tok)[:150]
        say(f"[numbers] instagram: {len(out['rows'])} reels read, "
            f"{len(out['account_days'])} account day points")
    except Exception as e:  # noqa: BLE001
        out["state"] = f"instagram lane failed: {type(e).__name__} {str(e)[:140]}"
    return out


# ---------------------------------------------------------------- ledger ---
def refresh(days: int = 7, limit: int = 12, log=None) -> dict:
    """Fetch both platforms and seal the snapshot the board reads."""
    snap = {"as_of": _now_iso(), "window_days": int(days),
            "youtube": youtube(days, limit, log),
            "instagram": instagram(days, limit, log)}
    write(snap)
    return snap


def write(snap: dict) -> bool:
    try:
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        tmp = SNAPSHOT.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(str(tmp), str(SNAPSHOT))
        return True
    except Exception:  # noqa: BLE001
        return False


def read() -> dict:
    """The last snapshot, or {} when there has never been one. Never network."""
    try:
        return json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def age_seconds(snap: dict = None) -> float:
    """How stale the snapshot is, for the line that admits it."""
    snap = snap or read()
    stamp = str(snap.get("as_of") or "")
    try:
        return max(0.0, time.time() - time.mktime(
            time.strptime(stamp, "%Y-%m-%dT%H:%M:%S")))
    except Exception:  # noqa: BLE001
        return -1.0


def table_lines(snap: dict = None, days: int = 7) -> list:
    """A plain per-video, per-day table for a log, a terminal or a receipt.

    The app renders the same rows as widgets; this exists so the numbers are
    checkable without opening the interface, and so a headless run can put the
    truth in its own log.
    """
    snap = snap or read()
    if not snap:
        return ["no numbers snapshot yet -- press Fetch numbers"]
    dates = []
    for r in (snap.get("youtube", {}).get("rows") or []):
        for d in (r.get("days") or []):
            if d.get("date") and d["date"] not in dates:
                dates.append(d["date"])
    dates = sorted(dates)[-days:]
    out = ["YOUTUBE  (as of %s)" % snap.get("as_of", "?")]
    _ys = (snap.get("youtube", {}) or {}).get("state", "")
    if _ys:
        out.append("  lane: %s" % _ys)
    if dates:
        out.append("  %-42s %7s | %s" % ("title", "live",
                                          " ".join(x[5:] for x in dates)))
    for r in (snap.get("youtube", {}).get("rows") or []):
        by = {d.get("date"): d.get("views") for d in (r.get("days") or [])}
        cells = " ".join(("%7s" % ("-" if by.get(x) is None else by[x]))
                         for x in dates)
        out.append("  %-42s %7s | %s" % (r.get("title", "")[:42],
                                         r.get("live", {}).get("views"), cells))
    ig = snap.get("instagram", {}) or {}
    out.append("INSTAGRAM  (%s)" % (ig.get("state") or "not read"))
    for r in (ig.get("rows") or []):
        lf = r.get("lifetime") or {}
        out.append("  %-42s %s" % (r.get("title") or r.get("file", "")[:42],
                                   " ".join("%s=%s" % (k, lf.get(k))
                                            for k in ("views", "likes",
                                                      "comments", "shares")
                                            if k in lf) or r.get("state", "")))
    if ig.get("account_days"):
        out.append("  account per day: " + ", ".join(
            "%s %s=%s" % (d["date"][5:], d["metric"], d["value"])
            for d in ig["account_days"][-days * 3:]))
    return out


if __name__ == "__main__":
    import sys
    _d = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    _s = refresh(days=_d, log=print)
    for _l in table_lines(_s, _d):
        print(_l)
    sys.exit(0)
