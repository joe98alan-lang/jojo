"""Competitor-view demand: what OTHER channels earn in views per topic.
Replaces autocomplete-depth as the ranking king (depth stays a whisper).

Quota math (official YouTube Data API, 10k units/day shared with uploads):
one search (100) + one videos.list (1) + one channels.list (1) per
uncached niche. Only the first seed is used so repeated cache keys cannot
multiply the documented search quota. Cached 7 days. Never raises; empty on failure (scout degrades to old
signals, never dies).
"""
import hashlib as _hashlib
import json as _json
import os as _os
import time as _time
from contextlib import contextmanager
from pathlib import Path as _P
from typing import Dict, List

BASE = _P(__file__).resolve().parent

# Minimal fetch queries per niche (3 each — autocomplete farms are dead;
# these only seed the viewCount-ranked fetch, 100 quota units each).
_FETCH_QUERIES = {
    "finance": ["make money online", "passive income", "side hustle"],
    "business": ["small business ideas", "online business", "startup"],
    "tech": ["ai tools", "ai automation", "future tech"],
    "motivation": ["discipline tips", "morning routine", "success mindset"],
    # The four lanes below already had script copy, tags, descriptions, a
    # category and a voice in content_gen, and were unreachable because this
    # dict was the door: fetch_niche_views returns [] for any niche missing
    # here, so the scout shelf was empty, so the diet lane was empty, so the
    # pick walked back to Finance every single night. Wide means the picker
    # knows the lane, not that the writer does.
    "fitness": ["home workout no equipment", "weight loss tips",
                "beginner gym routine"],
    "food": ["cheap meals cooking", "meal prep for the week",
             "kitchen tricks"],
    "movies": ["movie facts you missed", "behind the scenes film",
               "ending explained"],
    "stories": ["scary stories reddit", "unsolved mystery",
                "myths and legends"],
    "auto": ["car maintenance tips", "buying a used car",
             "driving hacks"],
    "travel": ["cheap travel tips", "solo travel first time",
               "airport hacks"],
    "psychology": ["psychology facts behaviour", "how to remember anything",
                   "body language reading"],
    "history": ["history facts you were not taught", "ancient civilisations",
                "how people survived"],
    "sports": ["football skills", "soccer player story", "match analysis"],
    "people": ["celebrity interview", "rise to fame story", "biography"],
    "animals": ["animal facts", "wildlife documentary", "ocean creatures"],
    "facts": ["fun facts you did not know", "how things work",
              "did you know"],
    "culture": ["traditions around the world", "ancient manuscripts",
                "festival explained"],
}


def _cache_path() -> str:
    root = _os.environ.get("JOJO_STATE_DIR", "").strip()
    return str(_P(root) / ".niche_views.json" if root else
               BASE / "output" / ".niche_views.json")


@contextmanager
def _locked():
    from safe_state import _file_locked
    path = _cache_path()
    with _file_locked(path) as held:
        if not held:
            raise OSError("niche-view cache lock unavailable")
        yield


def _js_dumps(d) -> bytes:
    return _json.dumps(d, sort_keys=True).encode("utf-8")


def _read_verified() -> Dict:
    path = _cache_path()
    if not _os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = _json.load(f)
        with open(path + ".sha", encoding="utf-8") as f:
            wanted = f.read().strip()
        got = _hashlib.sha256(_js_dumps(data)).hexdigest()[:16]
        if not wanted or got != wanted or not isinstance(data, dict):
            return {}
        return data
    except (OSError, ValueError, TypeError):
        return {}


def _load() -> Dict:
    try:
        with _locked():
            return _read_verified()
    except Exception:  # noqa: BLE001
        return {}


def _save(data: Dict) -> bool:
    """Write sidecar before data; readers reject any mismatched pair."""
    try:
        from safe_state import write_json
        with _locked():
            if not write_json(_cache_path() + ".sha",
                              _hashlib.sha256(_js_dumps(data)).hexdigest()[:16]):
                return False
            return bool(write_json(_cache_path(), data))
    except Exception:  # noqa: BLE001
        return False


def _update_niche(niche: str, items: List[Dict]) -> None:
    try:
        with _locked():
            cache = _read_verified()
            cache[niche] = {"time": _time.time(), "items": items[:30]}
            from safe_state import write_json
            digest = _hashlib.sha256(_js_dumps(cache)).hexdigest()[:16]
            if not write_json(_cache_path() + ".sha", digest):
                return
            write_json(_cache_path(), cache)
    except Exception:  # noqa: BLE001
        pass


def fetch_niche_views(niche: str, seeds: List[str] | None = None) -> List[Dict]:
    """[{title, views, subs, virality, fresh, channel, vid, url}] — 7d cached."""
    niche = str(niche or "").strip().lower()
    if niche not in _FETCH_QUERIES:
        return []
    if not seeds:
        seeds = _FETCH_QUERIES[niche]
    # The unit budget covers one search, regardless of cache-key variants.
    seeds = list(seeds)[:1]
    cache = _load()
    ent = cache.get(niche, {})
    if ent and _time.time() - ent.get("time", 0) < 7 * 86400:
        items = ent.get("items", [])
        if isinstance(items, list) and items and all(
                str(r.get("vid") or "") for r in items if isinstance(r, dict)):
            return items
        # A shelf cached before the row carried the video's own address is
        # useless to the lanes that now read it: a title with no address can
        # never be watched. Refetch rather than serve a blind pick.
    out: List[Dict] = []
    try:
        from upload_engine import get_credentials
        from proc import build_google as _bgN
        creds = get_credentials()
        yt = _bgN("youtube", "v3", creds)
        seen_vids: dict = {}
        for q in (seeds or [])[:3]:
            try:
                res = yt.search().list(
                    q=q, part="id", type="video", videoDuration="short",
                    order="viewCount", maxResults=10,
                    relevanceLanguage="en").execute()
                for it in res.get("items", []):
                    vid = (it.get("id") or {}).get("videoId", "")
                    if vid and vid not in seen_vids:
                        seen_vids[vid] = q
            except Exception:  # noqa: BLE001
                continue
        if not seen_vids:
            return []
        vids = list(seen_vids)
        meta: dict = {}
        for i in range(0, len(vids), 50):
            try:
                chunk = ",".join(vids[i:i + 50])
                for it in yt.videos().list(
                        part="statistics,snippet,contentDetails",
                        id=chunk).execute().get("items", []):
                    st = it.get("statistics", {})
                    meta[it["id"]] = {
                        "title": (it.get("snippet") or {}).get("title", ""),
                        "views": int(st.get("viewCount", 0) or 0),
                        "channel": (it.get("snippet") or {}).get(
                            "channelId", ""),
                        "published": (it.get("snippet") or {}).get(
                            "publishedAt", "")[:10],
                    }
            except Exception:  # noqa: BLE001
                continue
        chan_ids = sorted({m["channel"] for m in meta.values() if m["channel"]})
        subs: dict = {}
        for i in range(0, len(chan_ids), 50):
            try:
                chunk = ",".join(chan_ids[i:i + 50])
                for it in yt.channels().list(
                        part="statistics", id=chunk).execute().get("items", []):
                    subs[it["id"]] = (int(
                        (it.get("statistics") or {}).get("subscriberCount"))
                        if (it.get("statistics") or {}).get(
                            "subscriberCount") is not None else None)
            except Exception:  # noqa: BLE001
                continue
        import datetime as _dt
        today = _dt.date.today()
        for vid, m in meta.items():
            s = subs.get(m["channel"])
            try:
                age = (today - _dt.date.fromisoformat(m["published"])).days
            except Exception:  # noqa: BLE001
                age = 9999
            out.append({"title": m["title"], "views": m["views"],
                        "subs": s,
                        "virality": round(m["views"] / max(s, 1), 1),
                        "fresh": age <= 90,
                        "channel": m["channel"],
                        # The video's own address. The API hands this id over and
                        # the row used to drop it, so every downstream lane --
                        # scout, director, crew, script -- could read a viral
                        # TITLE and nothing else: no transcript, no cut rate, no
                        # idea why 23M people watched it. Measured 2026-12-17 on
                        # the live shift, which cited an article about mechanics
                        # for a pick sourced from a video it never opened.
                        "vid": vid,
                        "url": "https://www.youtube.com/watch?v=" + vid,
                        "published": m["published"],
                        "qid": seen_vids.get(vid, "")})
        out.sort(key=lambda x: -x["views"])
        cache[niche] = {"time": _time.time(), "items": out[:30]}
        _save(cache)
    except Exception:  # noqa: BLE001
        pass
    return out


def match_views(topic: str, items: List[Dict]):
    """Best viral-video match for a candidate topic: (views, virality,
    fresh, title). Word-overlap, zero quota. None when nothing overlaps."""
    try:
        words = {w for w in topic.lower().split() if len(w) > 3}
        words -= {"with", "from", "that", "this", "your", "2026", "2025"}
        if not words:
            return None
        best, best_key = None, (-1, -1)
        for it in (items or []):
            tw = set((it.get("title") or "").lower().split())
            overlap = len(words & tw)
            if overlap >= 2:
                key = (overlap, it.get("views", 0))
                if key > best_key:
                    best_key, best = key, it
        if best is None:
            return None
        return (best.get("views", 0), best.get("virality", 0),
                bool(best.get("fresh")), best.get("title", ""))
    except Exception:  # noqa: BLE001
        return None
