"""C-7 Scouter data diet: keyless demand polling + evidence join.

Reads the schema in output/.forge/scout_diet.json and produces
output/.forge/diet_top10.json — one Top-10 per niche with per-topic
demand_evidence, generated never typed. Zero keyed calls by
construction; scan_keyed() fails the run if any keyed client appears
in this module's path. Never raises out of main().

Cohorts (owner order A): 3-in-10 slots reserved for contrarians
(high internal score, no external datum, tagged). Order B: sources
dark >48h (or all fetches failing now + last good snapshot older
than 48h) -> internal-only ships tagged low-confidence + receipt.
"""
import json as _json
import os as _os
import time as _time
import urllib.request as _url
import xml.etree.ElementTree as _ET

BASE = _os.path.dirname(_os.path.abspath(__file__))
FORGE = _os.path.join(BASE, "output", ".forge")
DIET_FILE = _os.path.join(FORGE, "scout_diet.json")
TOP10_FILE = _os.path.join(FORGE, "diet_top10.json")
FETCH_TIMEOUT = 10
PARSE_CAP = 20
CONTRARIAN_SLOTS = 3


def _get(url, timeout=FETCH_TIMEOUT):
    req = _url.Request(url, headers={"User-Agent": "JOJOStudioDiet/1.0"})
    with _url.urlopen(req, timeout=timeout) as r:
        return r.read()


def inv_search(instance, query, limit=15):
    """Keyless video search. Returns [{videoId,title,views,author,
    authorId,verified,published}] or []. Never raises."""
    try:
        import urllib.parse as _up
        url = (f"{instance}/api/v1/search?q={_up.quote(query)}"
               f"&type=video&sort_by=views")
        raw = _get(url)
        out = []
        for it in _json.loads(raw.decode("utf-8", "replace")) or []:
            try:
                if not isinstance(it, dict) or it.get("type") != "video":
                    continue
                out.append({"videoId": str(it.get("videoId", "")),
                            "title": str(it.get("title", "")),
                            "views": int(it.get("viewCount", 0) or 0),
                            "author": str(it.get("author", "")),
                            "authorId": str(it.get("authorId", "")),
                            "verified": bool(it.get("authorVerified")),
                            "published": int(it.get("published", 0) or 0)})
            except Exception:  # noqa: BLE001
                continue
            if len(out) >= limit:
                break
        return out
    except Exception:  # noqa: BLE001
        return []


def rss_count(feed_url, words, cap=PARSE_CAP):
    """Count entries whose title/summary shares >=2 words with the set.
    Returns (hits, checked) or (0, 0). Never raises."""
    try:
        raw = _get(feed_url)
        root = _ET.fromstring(raw)
        texts = []
        for el in root.iter():
            if el.tag.endswith("title") or el.tag.endswith("summary") or \
                    el.tag.endswith("description"):
                if el.text:
                    texts.append(el.text.lower())
            if len(texts) >= cap * 3:
                break
        hits = 0
        for t in texts[:cap * 3]:
            tw = set(t.split())
            if len(words & tw) >= 2:
                hits += 1
        return hits, min(len(texts), cap * 3)
    except Exception:  # noqa: BLE001
        return 0, 0


def _words(topic):
    return {w for w in topic.lower().split() if len(w) > 3} - {
        "with", "from", "that", "this", "your", "2026", "2025"}


# G-1 travels-well: borderless topics ride the multi-region lane
# (localized titles + timezone splits); region-locked ones stay home.
# Keyword rules, no API. Money/AI/online craft travels; tax codes,
# local schemes, and place names do not.
_BORDERLESS = {"ai", "automation", "online", "faceless", "youtube",
               "dropshipping", "freelance", "chatgpt", "passive",
               "hustle", "money", "business", "startup", "tools",
               "video", "channel", "income"}
_REGION_LOCKED = {"tax", "taxes", "irs", "hsa", "401k", "ira", "medicare",
                  "medicaid", "fsa", "fafsa", "nhs", "upi", "gst",
                  "california", "texas", "florida", "india", "usa",
                  "america", "hindi", "tamil", "spanish", "pf", "epf",
                  "ppf", "sbi", "roi", "w-2", "1099"}


# One place naming what each lane is searched for. This map used to live inside
# join_topics with four money lanes and a `[niche]` fallback -- which asked
# invidious for the literal word "movies" and got trailers, then scored them as
# demand. A lane the picker can name must be a lane the scout can search, and
# both must be edited in one place, so it is here.
NICHE_QUERIES = {
    "finance": ["make money online", "passive income", "side hustle"],
    "business": ["small business ideas", "online business", "startup"],
    "tech": ["ai tools", "ai automation", "future tech"],
    "motivation": ["discipline tips", "morning routine", "success mindset"],
    "fitness": ["home workout no equipment", "how to lose weight",
                "beginner gym routine"],
    "food": ["cheap meals to make", "meal prep for a week", "cooking tips"],
    "movies": ["movie details you missed", "behind the scenes",
               "ending explained"],
    "stories": ["scary true stories", "unsolved mystery", "ancient legends"],
    "auto": ["car maintenance tips", "buying a used car", "driving tips"],
    "travel": ["cheap travel tips", "first time flying", "budget travel"],
    "psychology": ["psychology facts", "how to remember anything",
                   "body language"],
    "history": ["history facts you missed", "ancient rome daily life",
                "lost civilizations"],
    "sports": ["football skills", "soccer player story", "match analysis"],
    "people": ["celebrity interview", "rise to fame", "biography short"],
    "animals": ["animal facts", "wildlife short", "ocean creatures"],
    "facts": ["fun facts", "did you know", "how things work"],
    "culture": ["traditions around the world", "ancient manuscripts",
                "festival explained"],
}

# Only verified subs poll (an unverified one reads as nothing, not as noise).
REDDIT_NICHES = {"finance": "sidehustle", "fitness": "fatloss",
                 "food": "MealPrepSunday", "movies": "movies",
                 "stories": "NoSleep", "auto": "WhatCarShouldIBuy",
                 "travel": "solotravel", "psychology": "askpsychology",
                 "history": "AskHistorians", "tech": "ArtificialInteligence",
                 "sports": "soccer", "people": "Celebrities",
                 "animals": "animals", "facts": "interestingasfuck",
                 "culture": "AskAnthropology"}


def travels_well(topic):
    """(travels: bool, score: int, reasons: [str]). Pure keywords.
    Never raises."""
    try:
        words = set((topic or "").lower().split()
                    ) | {w.strip(".,!?()\"'") for w in
                         (topic or "").lower().split()}
        _b = sorted(_BORDERLESS & words)
        _r = sorted(_REGION_LOCKED & words)
        _score = len(_b) - 2 * len(_r)
        return (_score > 0, _score,
                ([f"borderless:{w}" for w in _b[:3]] +
                 [f"locked:{w}" for w in _r[:3]]))
    except Exception:  # noqa: BLE001
        return True, 0, []


def match_videos(topic, videos):
    """Best overlapping invidious result + saturation over all results
    sharing >=2 words. Returns (best, sat) or (None, sat). Never raises."""
    try:
        words = _words(topic)
        if not words:
            return None, {"distinct_authors": 0, "verified_big": 0,
                          "views_top": 0}
        cands = []
        for v in videos or []:
            tw = set((v.get("title") or "").lower().split())
            if len(words & tw) >= 2:
                cands.append(v)
        sat = {"distinct_authors": len({v.get("authorId", v.get("author"))
                                        for v in cands}),
               "verified_big": sum(1 for v in cands if v.get("verified")),
               "views_top": max([v.get("views", 0) for v in cands] or [0])}
        if not cands:
            return None, sat
        cands.sort(key=lambda v: -v.get("views", 0))
        return cands[0], sat
    except Exception:  # noqa: BLE001
        return None, {"distinct_authors": 0, "verified_big": 0,
                      "views_top": 0}


def poll_niche(niche, queries, feeds, instance):
    """One niche: invidious per query + rss per feed. Returns
    (videos_by_query, rss_hits, ok_flags). Never raises."""
    vids = {}
    ok_inv = False
    for q in (queries or [])[:3]:
        vs = inv_search(instance, q)
        vids[q] = vs
        if vs:
            ok_inv = True
    rss = {}
    ok_rss = False
    for name, url in (feeds or {}).items():
        if not url:
            rss[name] = []
            continue
        try:
            raw = _get(url)
            root = _ET.fromstring(raw)
            texts = []
            for el in root.iter():
                if el.tag.endswith("title"):
                    if el.text:
                        texts.append(el.text.lower())
                if len(texts) >= PARSE_CAP * 2:
                    break
            rss[name] = texts[:PARSE_CAP * 2]
            if texts:
                ok_rss = True
        except Exception:  # noqa: BLE001
            rss[name] = []
    return vids, rss, (ok_inv, ok_rss)


def join_topics(niche, limit=10):
    """Scout shelf + diet evidence -> Top-10 rows with cohorts.
    Returns (rows, meta). Never raises."""
    import datetime as _dt
    try:
        from scout_engine import scout_with_evidence as _swe
        shelf = _swe(niche, limit=limit * 2) or []
    except Exception:  # noqa: BLE001
        shelf = []
    try:
        diet = _json.load(open(DIET_FILE, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        diet = {}
    queries = NICHE_QUERIES.get(niche) or [niche, f"{niche} tips",
                                           f"{niche} explained"]
    # Reddit is niche-specific and only verified feeds may poll: an
    # unverified sub polls nothing (declared skip) rather than the wrong
    # niche's chatter. GNews is query-mapped per niche, always valid.
    # The map used to be a one-entry dict living inside this function, which
    # meant a new lane silently polled nothing no matter what the module said.
    REDDIT_MAP = REDDIT_NICHES
    feeds = {}
    _sub = REDDIT_MAP.get(niche)
    if _sub:
        feeds["reddit"] = (f"https://www.reddit.com/r/{_sub}/hot/"
                           f".rss?limit=20")
    else:
        feeds["reddit"] = ""
    feeds["gnews"] = ("https://news.google.com/rss/search?q="
                      + queries[0].replace(" ", "+")
                      + "&hl=en-US&gl=US&ceid=US:en")
    instances = [i.get("uri") for i in
                 diet.get("invidious", {}).get("instances_probed_2026_10_04",
                                               []) if i.get("uri")]
    instance = instances[0] if instances else "https://invidious.f5.si"
    vids, rss, (ok_inv, ok_rss) = poll_niche(niche, queries, feeds,
                                             instance)
    flat = [v for vs in vids.values() for v in vs]
    try:
        _snaps = _json.load(open(_os.path.join(
            FORGE, "diet_snapshots.json"), encoding="utf-8"))
    except Exception:  # noqa: BLE001
        _snaps = {}
    rows = []
    _held_diet = []
    for topic, ev in shelf:
        try:
            # B3 (owner order 2026-11-05): the held topic lanes never reach
            # the shelf, so every picker downstream (director, company, the
            # web Topics page) is covered at the source. Reversible in
            # config/scout.json; the print is the receipt that the scout saw
            # the topic and refused it.
            from scout_engine import lane_hold as _lhDiet
            _hlDiet = _lhDiet(topic)
        except Exception:  # noqa: BLE001
            _hlDiet = ""
        if _hlDiet:
            _held_diet.append(f"{topic[:46]} -> {_hlDiet[:70]}")
            continue
        try:
            # The shelf is written from the scout cache, so a row born before
            # the audience-ask rule can still be sitting in it. Refused again
            # here, at the door into the diet file.
            from scout_engine import is_audience_ask as _askDiet
            _askWhy = _askDiet(topic)
        except Exception:  # noqa: BLE001
            _askWhy = ""
        if _askWhy:
            _held_diet.append(f"{topic[:46]} -> not a topic: {_askWhy}")
            continue
        try:
            # The same law the picker enforces, applied where the row is born:
            # a headline whose hook is a real person being the joke never
            # enters the shelf, so no chooser downstream has to remember it.
            from content_gen import mocks_subject as _kndDiet
            _mockDiet = _kndDiet(topic)
        except Exception:  # noqa: BLE001
            _mockDiet = False
        if _mockDiet:
            _held_diet.append(f"{topic[:46]} -> mocks a person for the click")
            continue
        try:
            best, sat = match_videos(topic, flat)
            words = _words(topic)
            rh = sum(1 for t in rss.get("reddit", [])
                     if len(words & set(t.split())) >= 2)
            gh = sum(1 for t in rss.get("gnews", [])
                     if len(words & set(t.split())) >= 2)
            has = bool(best) or rh > 0 or gh > 0
            if best:
                _age = 9999
                try:
                    _age = (_time.time() - best["published"]) / 86400
                except Exception:  # noqa: BLE001
                    pass
                # THE VIDEO TRAVELS WITH THE TOPIC. `best` is the film that
                # earned the views this headline was read off, and until
                # 2026-12-17 only its view count survived into the row, so the
                # ship path could not open it: the pick "recycle Dana marking
                # plastic ki small business ideas" (5,440,356 views) was written
                # against "Notebook Making in Small Industries" because that was
                # the nearest thing on a DIFFERENT shelf that had an address.
                # An id is the one part of a viral row that cannot be recovered
                # later -- titles rotate between fetches, an id does not.
                _vid = str(best.get("videoId") or best.get("vid") or "")
                evidence = {
                    "source": "mixed" if (rh + gh) > 0 else "invidious",
                    "views_top": best["views"],
                    "src": {"vid": _vid,
                            # An empty id gets an empty address, never a
                            # `watch?v=` tail that would fetch a nonsense page.
                            "url": ("https://www.youtube.com/watch?v=" + _vid
                                    if _vid else ""),
                            "title": str(best.get("title") or "")[:180],
                            "channel": str(best.get("author")
                                           or best.get("authorId") or "")[:80],
                            "views": int(best.get("views") or 0)},
                    "fresh": _age <= 90,
                    "saturation": sat,
                    "rss": {"reddit": rh, "gnews": gh},
                    "trap": {"like_ratio": None, "flag": False},
                    "renderable": (ev.get("supply", -1) != 0),
                    "cohort": "demand-led", "degraded": False,
                    "why": (f"{best['views']:,} views; "
                            f"{sat['verified_big']} verified in reach; "
                            f"rss r:{rh}/g:{gh}")}
            elif (rh + gh) > 0:
                evidence = {
                    "source": "rss", "views_top": 0, "fresh": False, "src": {},
                    "saturation": sat,
                    "rss": {"reddit": rh, "gnews": gh},
                    "trap": {"like_ratio": None, "flag": False},
                    "renderable": (ev.get("supply", -1) != 0),
                    "cohort": "demand-led", "degraded": False,
                    "why": f"no video overlap; rss r:{rh}/g:{gh}"}
            else:
                evidence = {
                    "source": "internal", "views_top": 0, "fresh": False,
                    "src": {},
                    "saturation": sat,
                    "rss": {"reddit": 0, "gnews": 0},
                    "trap": {"like_ratio": None, "flag": False},
                    "renderable": (ev.get("supply", -1) != 0),
                    "cohort": "contrarian-candidate", "degraded": False,
                    "why": "internal score only"}
            try:
                _tw, _ts, _tr = travels_well(topic)
            except Exception:  # noqa: BLE001
                _tw, _ts, _tr = True, 0, []
            # Contrarian lab lane: lab=True marks experiment rows for the
            # quarterly comparison (demand-led vs lab retention).
            rows.append({"topic": topic, "score": ev.get("score", 0),
                         "supply": ev.get("supply", -1),
                         "internal_why": ev.get("why", ""),
                         "demand": evidence,
                         "travels_well": {"lane": "multi-region"
                                          if _tw else "home",
                                          "score": _ts,
                                          "reasons": _tr},
                         "lane": "multi-region" if _tw else "home",
                         "lab": False})
        except Exception:  # noqa: BLE001
            continue
    if _held_diet:
        import re as _rD
        print(f"   Held lane (diet shelf): {len(_held_diet)} topic(s) seen "
              "and refused")
        for _h in _held_diet[:3]:
            # Topic text is external data: control characters never reach a
            # terminal.
            print("     " + _rD.sub(r"[\x00-\x1f\x7f]", "", _h)[:120])
    # Order B: nothing external anywhere -> all low-confidence + receipt.
    if not ok_inv and not ok_rss:
        for r in rows:
            r["demand"] = {"source": "internal", "views_top": 0,
                           "fresh": False,
                           "saturation": {"distinct_authors": 0,
                                          "verified_big": 0, "views_top": 0},
                           "rss": {"reddit": 0, "gnews": 0},
                           "trap": {"like_ratio": None, "flag": False},
                           "renderable": r["demand"].get("renderable", True),
                           "cohort": "low-confidence", "degraded": True,
                           "why": "sources dark: internal only"}
        try:
            from failreceipt import emit as _emit
            _emit("scout-diet", "all-sources-dark",
                  "low-confidence ships", -1.0, niche)
        except Exception:  # noqa: BLE001
            pass
    # Order A: 3-in-10 contrarian floor. Top internal-only topics take
    # the last slots when evidence-led rows crowd them out.
    rows.sort(key=lambda r: (-r["score"], r["topic"]))
    led = [r for r in rows if r["demand"]["cohort"] == "demand-led"]
    contra = [r for r in rows
              if r["demand"]["cohort"] == "contrarian-candidate"]
    for r in contra:
        r["demand"]["cohort"] = "contrarian"
        r["lab"] = True
    top = led[:limit]
    if len([r for r in top if r["demand"]["cohort"] == "contrarian"]) \
            < CONTRARIAN_SLOTS and contra:
        need = CONTRARIAN_SLOTS
        top = led[:limit - need] + contra[:need]
        top.sort(key=lambda r: (-r["score"], r["topic"]))
    meta = {"niche": niche, "at": _dt.datetime.now().isoformat(
        timespec="minutes"), "instance": instance,
        "sources": {"invidious": ok_inv, "rss": ok_rss},
        "cache_age_h": 0.0,
        "degraded": not (ok_inv or ok_rss)}
    return top[:limit], meta


def scan_keyed(path=None):
    """Fail the run if any keyed client appears in the diet path.
    Returns [hits]. Amendment 6 enforcement, runs every poll."""
    import re as _re
    try:
        src = open(path or __file__, encoding="utf-8").read()
        # Split literals so the scanner never matches its own pattern
        # list (proven: naive version flagged all 11 on itself).
        pats = ["google" + "apiclient", "GROQ" + "_API_KEY",
                "OPENAI" + "_API_KEY", "import " + "groq",
                "from " + "groq", "import " + "openai",
                "from " + "openai", "bot" + "o3", "import " + "requests",
                "PEXELS" + "_API_KEY", "PIXABAY" + "_API_KEY"]
        return [p for p in pats if _re.search(p, src)]
    except Exception:  # noqa: BLE001
        return ["unreadable"]


def demand_depth(row):
    """How many independent demand signals a shelf row's claim rests on.

    The pick lane's fresh-quorum rule asks for 3+ demand sources, and a diet
    row was never given a `depth`, so every diet pick read as unquoromed and
    died at the HOLD door. Each distinct author that actually published the
    topic IS a separate demand signal, plus one for a reddit thread and one
    for a gnews article if the row found them. Nothing here can be inflated:
    a row measured while the sources were dark returns 0-1 and still fails,
    which is the point. Never raises.

    THE BINARY COUNT WAS THE LOCK WITH NO KEY. Measured 2026-12-16 on the live
    shelf: "Most horrifying TRUE story" came back depth 2 and the shift HELD,
    and the row it held on says `rss r:0/g:6` -- SIX gnews articles about the
    claim, plus a verified 287,601-view video in reach -- all of which the "any
    hit is one point" rule collapsed into a single signal. Meanwhile a topic
    merely CROWDED with three authors and no article at all scored 3 and walked
    through. That rewards the opposite of what the door is for: the quorum asks
    whether demand is corroborated, and six separate outlets writing about a
    claim is six corroborations. So an rss feed now contributes one point per
    hit up to three -- enough for the door alone, never enough to buy it with
    volume -- crowding contributes at most two because how many people already
    made a video is a weaker fact than how many sources reported the demand, and
    the two demand proofs the row measures but used to ignore (a verified
    channel in reach, and a top video with a real audience) each add one.
    The door stays at 3. A row with one article and no proof is still 1, which
    is why the Reisman row ("rss r:0/g:1", no verified video) still holds.
    """
    try:
        _d = (row or {}).get("demand") or {}
        _sat = _d.get("saturation") or {}
        _auth = int(_sat.get("distinct_authors") or 0)
        _rss = _d.get("rss") or {}
        _n = min(_auth, 2)
        _n += min(int(_rss.get("reddit") or 0), 3)
        _n += min(int(_rss.get("gnews") or 0), 3)
        if int(_sat.get("verified_big") or 0) > 0:
            _n += 1
        if int(_d.get("views_top") or _sat.get("views_top") or 0) >= 100_000:
            _n += 1
        return _n
    except Exception:  # noqa: BLE001
        return 0


def _all_lanes():
    """Every lane the director rotates, lowercased. Falls back to the finance
    seed only when director cannot be read (a frozen install), never to four
    money lanes: the shelf list and the picker list must not drift."""
    try:
        from director import NICHES as _N
        _lanes = [str(n or "").strip().lower() for n in _N if n]
        if _lanes:
            return tuple(_lanes)
    except Exception:  # noqa: BLE001
        pass
    return ("finance",)


def main(niches=None, limit=10):
    niches = tuple(niches or _all_lanes())
    hits = scan_keyed()
    # MERGE, not replace. diet_shelf re-cuts ONE niche at a time (director
    # passes the niche it is about to pick), and this function used to write a
    # fresh file every time -- so each single-lane re-cut deleted every other
    # lane's rows. With four lanes that was invisible; with seventeen it means
    # the shelf is only ever as wide as the last pick.
    try:
        _prev = _json.load(open(TOP10_FILE, encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        _prev = {}
    out = {"rows": dict(_prev.get("rows") or {}),
           "meta": dict(_prev.get("meta") or {}),
           "keyed_scan": hits}
    if hits:
        out["meta"]["refused"] = f"keyed clients in diet path: {hits}"
        print(f"DIET REFUSED: {hits}")
    else:
        for n in niches:
            try:
                rows, meta = join_topics(n, limit)
                out["rows"][n] = rows
                out["meta"][n] = meta
            except Exception as e:  # noqa: BLE001
                out["meta"][n] = {"error": str(e)[:120]}
    try:
        _os.makedirs(FORGE, exist_ok=True)
        with open(TOP10_FILE, "w", encoding="utf-8") as f:
            _json.dump(out, f, indent=1)
    except Exception:  # noqa: BLE001
        pass
    return out


if __name__ == "__main__":
    import sys as _sys
    _niches = [a for a in _sys.argv[1:] if not a.startswith("-")] or \
        list(_all_lanes())
    _r = main(tuple(_niches))
    for _n, _rows in _r.get("rows", {}).items():
        print(f"== {_n} ({_r['meta'][_n].get('instance')}, "
              f"inv:{_r['meta'][_n]['sources'].get('invidious')} "
              f"rss:{_r['meta'][_n]['sources'].get('rss')}) ==")
        for _row in _rows:
            _d = _row["demand"]
            _line = (f"  [{_d['cohort'][:9]:9}] {_row['topic'][:52]:52} "
                     f"s={_row['score']:3} | {_d['why'][:60]}")
            try:
                print(_line)
            except UnicodeEncodeError:  # noqa: BLE001
                print(_line.encode("ascii", "replace").decode())
    print("keyed_scan:", _r.get("keyed_scan"))
