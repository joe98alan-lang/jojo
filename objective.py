"""The one scoreboard: views on YouTube and Instagram, and nothing else.

JOJO had eleven proxies for a good night -- gate verdicts, coverage counts,
credibility scores, tidy folders -- and no single number the crew could be held
to. The owner named one path instead: views on those two platforms. This module
is that path made mechanical. A choice that hopes for views states the bet it is
making BEFORE the outcome exists, the bet is written to disk, and when the
outcome arrives the bet is scored rather than retold.

It also refuses, in code, to pretend it has learned anything. The measured feed
is ~1,700 lifetime views across 16 uploads, and most of those rows carried no
platform field at all. Two things were done about that on 2026-12-15: new rows
are written with `platform` by `analytics_engine.join_outcomes`, and old rows
are attributed from the writer's own forensics (`infer_platform`) and counted
separately as inferred, never blended into measured attribution. Instagram is
still at zero attributed uploads, so at that size a ranking is noise wearing a
tie, and `rank()` reports the ordering it used plus its own basis while
`claim()` says in plain words why no "this works" sentence is authorised yet.
Never raises out.
"""
import json
import os
import statistics
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
ON_PATH = ("youtube", "instagram")
# Per-platform upload count needed before a ranking says anything about reality.
# Chosen against the measured feed (16 uploads lifetime), not against a hope.
FLOOR = 20


def state_dir() -> Path:
    """Ledgers live where the crew's other memory lives."""
    _d = (os.environ.get("JOJO_STATE_DIR", "") or "").strip()
    return Path(_d) if _d else BASE / "output"


def bets_path() -> Path:
    return state_dir() / "objective" / "bets.jsonl"


def outcomes_path() -> Path:
    _d = (os.environ.get("JOJO_STATE_DIR", "") or "").strip()
    if _d:
        return Path(_d) / ".forge" / "outcomes.jsonl"
    return BASE / "output" / ".forge" / "outcomes.jsonl"


def off_path(destination: str) -> str:
    """A reason string when a destination is not on the path, else "".

    TikTok, X, a second blog, "all platforms" -- none of them are the path. The
    crew is allowed to do the work; it is not allowed to count it, or to trade
    a YouTube/Instagram decision away for one.
    """
    name = str(destination or "").strip().lower()
    if not name:
        return "no destination named"
    if any(where in name for where in ON_PATH):
        return ""
    return f"'{name}' is not the path: only views on YouTube and Instagram count"


def place(agent: str, action: str, hoped_views: float, why: str,
          ref: str = "") -> dict:
    """File one bet before the fact. Returns the row written (or attempted).

    `hoped_views` is the number this decision is betting on -- not a measurement.
    Recording it while the outcome is still unknown is the only way a crew can
    ever be graded on judgement instead of on how well it explains yesterday.
    """
    row = {"ts": round(time.time(), 3),
           "agent": str(agent or "crew")[:40],
           "action": str(action or "")[:160],
           "hoped_views": max(0, int(hoped_views or 0)),
           "why": str(why or "")[:240],
           "ref": str(ref or "")[:80]}
    try:
        bets_path().parent.mkdir(parents=True, exist_ok=True)
        with open(bets_path(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return row


#: Fields that only YouTube's videoId-keyed analytics API writes.
_YT_MARKERS = ("impressions", "ctr")


def infer_platform(row: dict) -> str:
    """The platform for a row written before the feed carried attribution.

    Not a guess. `outcomes.jsonl` has exactly one writer that emits the full
    forensic row -- `analytics_engine.join_outcomes` -- and that row is built
    from YouTube's analytics API: `impressions` and `ctr` are that API's
    fields, and Instagram reports plays and reach, never a click-through on an
    impression. A row carrying neither marker stays unattributed, because an
    inference with no evidence behind it is a fabrication. Every inferred row
    is counted separately on the scoreboard so the owner can see how much of
    the board is writer-forensics rather than measured attribution.
    """
    try:
        if str(row.get("platform") or "").strip():
            return ""
        if not str(row.get("video_id") or "").strip():
            return ""
        return "youtube" if any(m in row for m in _YT_MARKERS) else ""
    except Exception:  # noqa: BLE001
        return ""


def read_bets(limit: int = 400) -> list:
    out = []
    try:
        for line in bets_path().read_text(encoding="utf-8",
                                          errors="ignore").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                out.append(row)
    except OSError:
        return []
    return out[-limit:] if limit else out


def read_outcomes(limit: int = 0) -> list:
    rows = []
    try:
        with open(outcomes_path(), encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    if not str(row.get("platform") or "").strip():
                        _inferred = infer_platform(row)
                        if _inferred:
                            row["platform"] = _inferred
                            row["platform_inferred"] = True
                    rows.append(row)
    except OSError:
        return []
    return rows[-limit:] if limit else rows


def scoreboard(rows=None) -> dict:
    """Views by platform and surface, plus what the feed cannot answer yet."""
    rows = read_outcomes() if rows is None else rows
    book = {where: {"uploads": 0, "views": 0, "median": 0, "inferred": 0}
            for where in ON_PATH}
    unattributed = 0
    for row in rows:
        where = str(row.get("platform") or "").strip().lower()
        views = row.get("views")
        if not isinstance(views, (int, float)):
            views = 0
        if where not in book:
            unattributed += 1
            continue
        book[where]["uploads"] += 1
        book[where]["views"] += int(views)
        if row.get("platform_inferred"):
            book[where]["inferred"] += 1
    for where, cells in book.items():
        values = [int(row.get("views") or 0) for row in rows
                  if str(row.get("platform") or "").lower() == where]
        cells["median"] = int(statistics.median(values)) if values else 0
    surfaces = {}
    for row in rows:
        key = (str(row.get("platform") or "unattributed").lower(),
               str(row.get("surface") or "unknown"))
        cell = surfaces.setdefault(key, {"uploads": 0, "views": 0})
        cell["uploads"] += 1
        cell["views"] += int(row.get("views") or 0)
    return {"platforms": book, "surfaces": surfaces,
            "unattributed": unattributed, "rows": len(rows)}


def claim(board=None) -> tuple:
    """(authorised, reason) -- whether any ranking claim may be written down."""
    board = scoreboard() if board is None else board
    thin = [f"{where} has {cells['uploads']} attributed upload"
            f"{'s' if cells['uploads'] != 1 else ''}, {FLOOR} needed"
            for where, cells in board["platforms"].items()
            if cells["uploads"] < FLOOR]
    if thin:
        return False, ("no ranking claim yet: " + "; ".join(thin)
                       + " -- below that, order is noise, not evidence")
    return True, (f"{board['platforms']['youtube']['uploads']} YouTube and "
                  f"{board['platforms']['instagram']['uploads']} Instagram "
                  f"uploads scored")


def rank(candidates, board=None) -> dict:
    """Order what the crew could do next by the views each one bets on.

    `candidates` is a list of {"name": ..., "hoped_views": int, "why": ...}.
    The basis is always reported: until `claim()` is green this is a stated
    prior being tested, never a result.
    """
    board = scoreboard() if board is None else board
    ordered = sorted([c for c in (candidates or [])
                      if isinstance(c, dict) and c.get("name")],
                     key=lambda c: (-int(c.get("hoped_views") or 0),
                                    str(c.get("name"))))
    authorised, why = claim(board)
    return {"order": [c["name"] for c in ordered],
            "bets": {str(c["name"]): int(c.get("hoped_views") or 0)
                     for c in ordered},
            "leader": (ordered[0]["name"] if ordered and authorised else None),
            "basis": "measured history" if authorised else "stated prior",
            "claim": why}


def audit(limit: int = 12, rows=None) -> list:
    """Newest bets against what actually happened, for the owner to read after.

    Realised views are matched by `ref` (the video id the bet named). A bet with
    no matching outcome is reported as `pending`, not as zero -- a video that has
    not been measured yet is not a lost argument.
    """
    rows = read_outcomes() if rows is None else rows
    by_ref = {}
    for row in rows:
        ref = str(row.get("video_id") or "")
        if ref:
            by_ref[ref] = row
    out = []
    for bet in read_bets(limit * 4)[-limit:][::-1]:
        got = by_ref.get(str(bet.get("ref") or ""))
        realised = (int(got.get("views") or 0) if got else None)
        out.append({"when": bet.get("ts"), "agent": bet.get("agent"),
                    "action": bet.get("action"),
                    "hoped": bet.get("hoped_views"), "realised": realised,
                    "gap": (None if realised is None
                            else realised - int(bet.get("hoped_views") or 0)),
                    "platform": (got or {}).get("platform", ""),
                    "why": bet.get("why")})
    return out


def note(agent: str, action: str, hoped_views: float, why: str,
         ref: str = "") -> str:
    """File a bet and answer in one human line, for the bus."""
    row = place(agent, action, hoped_views, why, ref)
    return (f"{agent} bets {row['hoped_views']} views on: "
            f"{row['action'][:70]} -- {row['why'][:90]}")


def _str_short(value, width: int = 58) -> str:
    text = " ".join(str(value or "").split())
    return text[:width] + ("…" if len(text) > width else "")


def report(board=None, limit: int = 12) -> str:
    """The page the owner reads AFTER: scoreboard, then bets against facts.

    He reviews decisions; he does not authorise them. So this is written to be
    read in one sitting: what the two platforms did, what the crew bet and
    whether it hit, and -- in its own words -- whether the feed is allowed to
    support a "this works" sentence yet. Never raises: an unreadable ledger
    prints as an empty page, not as a crash.
    """
    try:
        board = scoreboard() if board is None else board
        authorised, why = claim(board)
        lines = ["THE ONE SCOREBOARD -- views on YouTube and Instagram"]
        for where, cells in board["platforms"].items():
            _tag = (f"  [{cells['inferred']} attributed by writer-forensics]"
                    if cells.get("inferred") else "")
            lines.append(f"  {where:9s} {cells['uploads']:>3} uploads  "
                         f"{cells['views']:>7} views  "
                         f"median {cells['median']}{_tag}")
        lines.append(f"  {board['unattributed']} outcome row(s) with no "
                     f"platform on them (not counted, not forgiven)")
        lines.append(f"  claim: {'AUTHORISED' if authorised else 'REFUSED'} -- "
                     f"{why}")
        lines.append("")
        lines.append("THE CREW'S BETS, AGAINST WHAT HAPPENED")
        _rows = audit(limit=limit, rows=None)
        if not _rows:
            lines.append("  no bets filed yet -- the crew has not committed to a "
                         "number it can be graded on")
        for _r in _rows:
            _got = _r["realised"]
            _verdict = ("pending" if _got is None else
                        ("hit" if _r["gap"] >= 0 else "miss") )
            lines.append(f"  {_verdict:7s} bet {_r['hoped']:>6} -> "
                         f"{('?' if _got is None else f'{_got:>6}')}  "
                         f"({str(_r['agent'])[:10]}) {_str_short(_r['action'])}")
        return "\n".join(lines)
    except Exception:  # noqa: BLE001
        return "scoreboard unreadable: nothing to review"

