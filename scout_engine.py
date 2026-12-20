"""Topic scout: every suggestion earned views first.

Sources per candidate:
- Proven-viral titles (competitor views + virality, 7d cached)
- Supply check (Pexels total_results — can we render it uniquely?)
- Studio memory (used titles/lines — never suggest shipped topics twice)
- Intent signals (how/best/tutorial/questions = searchable, not vlogs)

Each topic ships with evidence so the list is convincing, and results
cache 24h. scout() keeps its signature.
"""
from typing import Dict, List, Tuple
import json as _json
import os as _os
import re as _re
import time as _time
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from dotenv import load_dotenv as _ld
    _ld()
except Exception:  # noqa: BLE001
    pass

# Game-gold titles slip into viral lists too: game footage under a Finance
# script renders unrenderable (proven: 0.16-0.18 semantic scores).
_GAME_JUNK = ("albion", "runescape", "fortnite", "minecraft", "roblox",
              "gta v", "gta 5", "valorant", "genshin", "hypixel",
              "old school runescape", "osrs", "wow gold", "fifa coins")

def _is_game_junk(topic: str, niche: str) -> bool:
    if (niche or "").lower() not in ("finance", "business", "money"):
        return False
    low = (topic or "").lower()
    return any(g in low for g in _GAME_JUNK)


# IG scoring stays reels-native (hooks, brevity) — but candidates now come
# from the same proven-viral titles, not a separate autocomplete farm.

# Reels-native hook fuel: emotion + POV + shareability signals.
IG_HOOKS = ("pov", "relatable", "aesthetic", "viral", "satisfying",
            "transformation", "glowup", "glow up", "before", "after",
            "storytime", "grwm", "day in", "rating", "asmr", "comeback")

# Game titles, regions we don't serve, and pirated-app junk: never topics.
JUNK_PATTERNS = ("gta", "minecraft", "fortnite", "roblox", "fifa", "efootball",
                 "pakistan", "bangladesh", "mod apk", "free download",
                 "crack", "torrent")

# NICHE-FIT GATE (gift bug 2026-09-26): Business scout crowned
# "Best Gifts For Girls & Women" (17.5M views) because views alone won.
# A topic must name its niche or it is off-channel — no matter how viral.
# Never raises.
_NICHE_FIT = {
    "finance": ("money", "income", "profit", "pay", "dollar", "$", "wealth",
                "finance", "hustle", "passive", "invest", "rich", "salary",
                "cash", "earn", "revenue", "side", "gig", "freelance",
                "business", "client", "store"),
    "business": ("business", "startup", "store", "shop", "brand", "entrepreneur",
                 "client", "sell", "money", "income", "startup", "agency",
                 "ecommerce", "saas", "freelance", "hustle", "company",
                 "founder", "revenue", "profit", "shopify",
                 "$", "make", "earn", "cash", "pay", "k per", "100k"),
    "tech": ("ai", "tech", "tool", "automation", "software", "app", "robot",
             "agent", "prompt", "chatgpt", "coding", "no-code", "saas"),
    "motivation": ("discipline", "mindset", "motivation", "habit", "morning",
                   "success", "focus", "routine", "procrastinat", "lazy",
                   "millionaire", "grit", "goal"),
    # A lane with no entry here is not "unfiltered" for long: the diet shelf is
    # scraped headlines, and a Food shelf full of car videos ships a car video.
    # These are the words that prove the headline belongs to the lane.
    "fitness": ("workout", "exercise", "gym", "muscle", "weight", "fat",
                "calorie", "protein", "cardio", "stretch", "sleep", "fit",
                "body", "training", "walk", "steps", "diet", "health"),
    "food": ("food", "meal", "recipe", "cook", "cooking", "kitchen", "eat",
             "grocery", "ingredients", "dinner", "breakfast", "lunch",
             "prep", "cheap", "budget", "pantry", "bake", "soup", "rice"),
    "movies": ("movie", "film", "cinema", "hollywood", "actor", "actress",
               "scene", "ending", "oscar", "trailer", "director", "cast",
               "series", "anime", "stunt", "box office"),
    "stories": ("story", "stories", "mystery", "haunted", "ghost", "scary",
                "horror", "legend", "myth", "unsolved", "creepy", "tale",
                "dark", "disappear", "strange", "ancient"),
    "auto": ("car", "cars", "engine", "vehicle", "truck", "driving", "drive",
             "repair", "maintenance", "oil", "brake", "tyre", "tire",
             "battery", "used car", "mileage", "mechanic", "dashboard"),
    "travel": ("travel", "trip", "flight", "airport", "hotel", "country",
               "city", "visa", "backpack", "abroad", "beach", "tourist",
               "itinerary", "passport", "train", "budget travel"),
    "psychology": ("psychology", "brain", "mind", "behaviour", "behavior",
                   "memory", "habits", "body language", "thinking",
                   "attention", "focus", "persuasion", "dreams", "iq",
                   "motivation", "stress"),
    "history": ("history", "historical", "ancient", "empire", "war",
                "civilization", "civilisation", "king", "queen", "pharaoh",
                "roman", "medieval", "century", "archaeolog", "forgotten"),
    "sports": ("football", "soccer", "match", "goal", "player", "team",
               "coach", "transfer", "stadium", "league", "cup", "athlete",
               "olympic", "basketball", "cricket", "training", "record"),
    "people": ("actor", "actress", "singer", "celebrity", "star", "life",
               "career", "famous", "biography", "interview", "director",
               "royal", "founder", "hero", "icon", "childhood", "married",
               "died", "born", "story of", "who is"),
    "animals": ("animal", "dog", "cat", "bird", "shark", "lion", "whale",
                "insect", "snake", "species", "wildlife", "zoo", "ocean",
                "pet", "habitat", "predator", "extinct", "dinosaur",
                "creature", "nature"),
    # "why" and "how" are deliberately absent: every money headline carries
    # them, and a fit list that matches money headlines lets the Facts lane
    # crown a side-hustle video. The words below name the lane, not a mood.
    "facts": ("fact", "facts", "did you know", "hidden", "secret",
              "strange", "weird", "truth", "explained", "nobody tells",
              "what happens", "what if", "the real", "invented", "origin"),
    "culture": ("culture", "tradition", "festival", "custom", "country",
                "religion", "language", "people of", "history", "heritage",
                "wedding", "food of", "world", "ancient", "society"),
}


def _niche_fit(topic: str, niche: str) -> bool:
    try:
        words = (niche or "").lower()
        needs = _NICHE_FIT.get(words)
        if not needs:
            return True
        low = (topic or "").lower()
        return any(w in low for w in needs)
    except Exception:  # noqa: BLE001
        return True

def _held_lanes() -> dict:
    """config/scout.json -> "held_lanes". Read live and tiny: the owner
    reverses a hold by editing one word ("hold": false), not by waiting for a
    release. Missing or broken config means no holds — a lane guard must never
    be able to empty the shelf on its own."""
    import json as _jH
    from pathlib import Path as _PH
    try:
        _cfg = _jH.loads((_PH(__file__).resolve().parent / "config" /
                          "scout.json").read_text(encoding="utf-8")) or {}
        _lanes = _cfg.get("held_lanes") or {}
        return _lanes if isinstance(_lanes, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def lane_hold(topic: str) -> str:
    """Why this topic is being held; "" when it is not. Never raises.

    The lane, measured 2026-11-05 (scratch/day01_lived.json, 56 shipped
    videos): 7 videos never got a single viewer on their shipping day, and 5
    of them were a business talking to another business — "AI Agency in 2026:
    $0 to $10k/Month Blueprint", "Ai Agency Blueprint", "Closing $5k Deals:
    The Gap Framework" (both cuts), "Automation Solution For Machine Design".
    Per-word, the seller words are the empty ones: agency cleared the 4-view
    opening cliff 0 of 2, deals 0 of 2, solution 0 of 1. The held word for the
    deals pair is "closing", not "deals", so a consumer title about good deals
    stays servable.

    The boundary is drawn where the numbers say, not where the theme says:
    "business" (8 of 12 cleared) and "saas" (3 of 4) stay OPEN. A viewer who
    wants to earn money is a different animal from a viewer who sells services,
    and the shelf keeps the first. This is a hold, not a deletion: the scout
    still sees the topic, prints the reason, and moves on."""
    try:
        low = (topic or "").lower()
        for _name, _lane in (_held_lanes() or {}).items():
            try:
                if not isinstance(_lane, dict) or not _lane.get("hold", True):
                    continue
                for _w in (_lane.get("words") or []):
                    if _w and _w in low:
                        return f"[{_name}] {_lane.get('reason', 'held lane')}"
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    return ""


# A shelf row is a SUBJECT, not a comment section. These are the shapes a
# scraped headline takes when it was aimed at an audience instead of at a
# topic: a poll ("do we want more storytimes??"), a schedule ("coming tomorrow
# at 12pm"), a character the scraper never recovered ("Fun facts about
# Australia \ufffc").
# None of them can be rendered into a video, and the machine proved it: it
# spent a full attempt on the poll and parked it as "Script is filler (0/8
# lines concrete)". The shelf refuses them where the row is born.
_ASK_RX = None


def is_audience_ask(topic) -> str:
    """Reason string when a headline is chatter rather than a topic, else "".

    Never raises: an unreadable row is kept, because the scout is the only
    thing standing between the channel and an empty shelf.
    """
    global _ASK_RX
    try:
        import re as _rAsk
        if _ASK_RX is None:
            _ASK_RX = _rAsk.compile(
                r"(?:\b(?:do|should|can|will|would) (?:we|i|you) "
                r"(?:want|need|think|like|prefer|guess|choose|say)\b"
                r"|\b(?:want|need) more\b|\bmore storytimes?\b"
                r"|\bcomment (?:below|and let me know)\b|\bsubscribe\b"
                r"|\blink in (?:the )?bio\b|\brate (?:this|me)\b"
                r"|\bcoming (?:tomorrow|soon|tonight)\b"
                r"|\bpremieres? (?:at|today|tonight)\b"
                r"|\blive (?:at|today|tonight)\b"
                r"|\?\?\s*$)", _rAsk.I)
        t = str(topic or "")
        m = _ASK_RX.search(t)
        if m:
            return f"talks to the audience ({m.group(0).strip()[:28]!r})"
        if any(ch in t for ch in ("\ufffc", "\ufffd", "\u200b")):
            return "carries an unrenderable character"
        return ""
    except Exception:  # noqa: BLE001
        return ""


def _clean(s: str) -> bool:
    low = s.lower()
    if not 15 < len(s) < 90:
        return False
    # SIEGE poison replay: test waste never becomes a topic, even
    # scout-fresh. The muzzle is downstream; the shelf refuses first.
    try:
        from content_gen import is_test_waste as _wC
        if _wC(s):
            return False
    except Exception:  # noqa: BLE001
        pass
    # Word-salad never becomes a topic either (keyboard walks are not
    # demand). Hype words stay welcome here: demand signals flow,
    # gibberish does not. The muzzle judges the rest.
    try:
        from content_gen import title_taste as _ttC
        _ok, _rs = _ttC(s)
        if not _ok and any("salad" in str(_r) for _r in _rs):
            return False
    except Exception:  # noqa: BLE001
        pass
    if is_audience_ask(s):
        return False
    return not any(j in low for j in JUNK_PATTERNS)


def scout(niche: str = "finance", limit: int = 30,
          platform: str = "youtube") -> List[str]:
    """Ranked topic ideas with proven demand. Same signature as v1."""
    return [t for t, _ in scout_with_evidence(niche, limit, platform)]


def _cache_path() -> str:
    from pathlib import Path as _P
    return str(_P(__file__).resolve().parent / "output" / ".scout_cache.json")


def _load_cache(max_age_h: int = 24) -> Dict:
    try:
        p = _cache_path()
        if _os.path.exists(p) and _time.time() - _os.path.getmtime(p) < max_age_h * 3600:
            with open(p, encoding="utf-8") as f:
                _d = _json.load(f)
            # SHA sidecar: corrupt cache refetches instead of poisoning.
            try:
                import hashlib as _hhC
                _sp = p + ".sha"
                if _os.path.exists(_sp) and _d:
                    _want = open(_sp, encoding="utf-8").read().strip()
                    _got = _hhC.sha256(_json.dumps(
                        _d, sort_keys=True).encode("utf-8")).hexdigest()[:16]
                    if _want and _got != _want:
                        return {}
            except Exception:  # noqa: BLE001
                pass
            return _d
    except Exception:  # noqa: BLE001
        pass
    return {}


def _save_cache(data: Dict) -> None:
    try:
        _os.makedirs(_os.path.dirname(_cache_path()), exist_ok=True)
        with open(_cache_path(), "w", encoding="utf-8") as f:
            _json.dump(data, f)
        try:
            import hashlib as _hhC2
            with open(_cache_path() + ".sha", "w",
                      encoding="utf-8") as f:
                f.write(_hhC2.sha256(_json.dumps(
                    data, sort_keys=True).encode("utf-8")).hexdigest()[:16])
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _snap_path() -> str:
    from pathlib import Path as _P
    return str(_P(__file__).resolve().parent / "output" / ".scout_snaps.json")


def _rising_flags(today_keys) -> set:
    """Topics visible today that weren't in the last snapshot: rising demand,
    low competition. Day 1 has no yesterday — returns empty honestly, and
    today's run BECOMES the baseline. Never raises."""
    try:
        import datetime as _dt
        today = _dt.date.today().isoformat()
        p = _snap_path()
        snaps = {}
        if _os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                snaps = _json.load(f) or {}
        past = set()
        for day in sorted(snaps):
            if day < today:
                past |= set(snaps[day])
        snaps[today] = sorted(set(today_keys))[:80]
        _os.makedirs(_os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            _json.dump(snaps, f)
        if not past:
            return set()
        return set(today_keys) - past
    except Exception:  # noqa: BLE001
        return set()


def _used_topics() -> set:
    """Titles + lines this studio already shipped — never suggest twice."""
    used: set = set()
    try:
        from pathlib import Path as _P
        out = _P(__file__).resolve().parent / "output"
        for fn in (".used_titles.json", ".used_lines.json"):
            p = out / fn
            if p.exists():
                with open(p, encoding="utf-8") as f:
                    data = _json.load(f)
                for t in (data if isinstance(data, list) else []):
                    used.add(str(t).strip().lower()[:60])
    except Exception:  # noqa: BLE001
        pass
    return used


def _supply_count(query: str) -> int:
    """Pexels total_results for the topic core — proves renderability.

    A topic with 0 supply would abort before rendering; scout prefers
    topics with deep pools so every video stays unique. Cached API key
    path, 10s bound, never raises.
    """
    try:
        key = _os.getenv("PEXELS_API_KEY", "")
        if not key:
            return -1
        core = " ".join(query.lower().split()[:4])
        r = requests.get("https://api.pexels.com/videos/search",
                         headers={"Authorization": key},
                         params={"query": core, "per_page": 3, "page": 1},
                         timeout=10)
        r.raise_for_status()
        return int(r.json().get("total_results", 0))
    except Exception:  # noqa: BLE001
        return -1


_TOPIC_CUT = (
    r"\s+(?:that|which|who)\s+(?:will|would|could|can|actually|really|never"
    r"|not|doesn'?t|don'?t)\b"
    r"|\s+(?:will|would|could|might)\s+(?:make|break|change|shock|blow|hurt"
    r"|surprise|ruin)\b"
    r"|\s+(?:you|u|we|i|your|our)\s+(?:'ll|'d|'ve|will|would|never|need"
    r"|want|did|do|don'?t|didn'?t|won'?t|can'?t|have|has|are)\b"
    r"|\s+(?:that|this)\s+(?:one|video|clip|story)\b"
    r"|\s+minds?\s+(?:blown|blowing)\b|\s+gone\s+(?:wrong|viral)\b"
    r"|\s+(?:watch|wait)\s+(?:till|until|for)\b|\s+\d+\s+(?:seconds?|mins?)\s+in\b"
)
# Words that name a FORMAT, not a subject: "3 Facts", "Top 10 Things", "Crazy
# Moments". Left alone after a cut they become a topic no research can answer.
_TOPIC_HOLLOW = {
    "facts", "fact", "things", "stuff", "moments", "videos", "clips", "tips",
    "reasons", "ways", "ideas", "questions", "answers", "people", "ones",
    "story", "stories", "part", "epilogue", "update", "intro", "outro",
    # Adjectives that describe the packaging, not the subject: with the number
    # and the format word gone, "4 Interesting Facts" names nothing a research
    # lane can answer for.
    "interesting", "random", "weird", "strange", "unknown", "secret", "hidden",
    "scary", "creepy", "amazing", "insane", "crazy", "wild", "simple", "quick",
    "easy", "best", "worst", "top", "new", "more", "full", "real", "true",
    "just", "only", "every", "any", "all", "with", "for", "and", "that",
    "this", "there", "here", "what", "why", "how", "did", "do", "you", "your",
}
_TOPIC_LEAD = _re.compile(r"^(?:pov:?|this\s+is|that\s+time|here'?s|here\s+is"
                         r"|when|so\s+i)\s+", _re.I)


def _words_of(text) -> list:
    return [w.strip(".,!?':-").lower() for w in str(text or "").split() if w.strip()]


def _title_to_topic(title: str) -> str:
    """Viral title -> renderable topic: the SUBJECT the headline stands on, not
    the headline. 3-72 chars, or "" when there is no subject under it.

    The old door cut hashtags, channel tails and length only, so the competitor's
    click-machinery survived and became our topic -- which became our title, which
    became our script. Measured 2026-12-17 on the live shelf: "Candy Facts That
    Will BLOW Your Mind", "3 Facts You Didn't Want To Know", "best mechanic
    seriously". A topic that names a reaction cannot be researched, cannot be
    titled, and tethers every door downstream to nonsense -- the shape door
    refused the good title "Mechanic bills 2 hrs for a 30-min fix." because the
    topic it was checked against was a stranger's headline fragment.

    A cut is a CUT, never a deletion from the middle: the sentence keeps its
    prefix and its grammar, and a headline whose whole content was the promise
    yields nothing and is refused. Never raises.
    """
    try:
        t = str(title or "")
        t = _re.sub(r"#\w+", " ", t)
        t = _re.split(r"\s+[|\-–—]\s+", t)[0]
        t = _re.sub(r"\([^()]{0,48}\)", " ", t)      # "(not sorry)", "(part 2)"
        # Emoji and the object-replacement box a scraped page leaves behind: a
        # topic is words. Everything outside the allowed set goes to a space.
        t = _re.sub(r"[^0-9A-Za-z$%.,'!?&:\-–—\s]", " ", t)
        t = _re.sub(r"\s+", " ", t).strip(" -–—|,:;.!?()'\"")
        _m = _re.search(_TOPIC_CUT, t, _re.I)
        if _m:
            _head = t[:_m.start()]
            # The cut is a prefix rule, and a prefix can throw the subject away
            # with the promise: "3 Facts You Didn't Know ABOUT BEES" is a bee
            # video, and cutting at "You Didn't" would leave a hollow "3 Facts".
            # So a qualifier that names a thing is carried across the cut; the
            # reaction still dies, the subject does not.
            _q = None
            for _mm in _re.finditer(
                    r"\b((?:about|of|in|for|on|behind)\s+[A-Za-z][A-Za-z0-9'\- ]{2,28})",
                    t[_m.start():], _re.I):
                _q = _mm.group(1)
            if _q and all(_h in _TOPIC_HOLLOW or _h.isdigit()
                          for _h in _words_of(_head)):
                t = _head + " " + _q.strip(" ,.;:!?")
            else:
                t = _head
        t = _TOPIC_LEAD.sub("", t.strip())
        # "seriously", "no joke", "insane" as a tail: the reaction, after the fact.
        t = _re.sub(r"\s+(?:seriously|literally|honestly|no\s+joke|for\s+real"
                   r"|not\s+kidding|insane|crazy|wild|shocking|unbelievable)$",
                   "", t, flags=_re.I)
        t = _re.sub(r"\s+", " ", t).strip(" -–—|,:;.!?()'\"")
        _words = [w for w in t.split() if any(c.isalpha() for c in w)]
        # Two words minimum, and at least one of them must name a thing.
        if len(_words) < 2 or len(t) < 3 or len(t) > 72:
            return ""
        _core = [w.strip(".,!?':-").lower() for w in _words]
        _count = _re.compile(r"^\d+$")
        if all(w in _TOPIC_HOLLOW or _count.match(w) or w in (
                "top", "best", "worst", "new", "more", "full", "real", "true",
                "just", "only", "every", "any", "all", "with", "for", "and")
                for w in _core):
            return ""
        # The text was cut, never lower-cased, so a name keeps its capitals:
        # flattening "Garrett Reisman" would lose the strongest subject mark the
        # doors downstream count.
        return t
    except Exception:  # noqa: BLE001
        return ""


def _demand_score(topic: str, depth: int, supply: int,
                    signals: Dict | None = None,
                    platform: str = "youtube",
                    view_hit=None) -> Tuple[int, str]:
    """Demand math, explained in the evidence string.

    view_hit = (views, virality, fresh, title) from competitor-view data —
    the ranking king. depth (autocomplete breadth) is a whisper now.
    signals = flywheel winner-word weights from YOUR channel (None = off).
    platform = "youtube" (search intent wins) | "instagram" (reels hooks win).
    """
    low = topic.lower()
    words = low.split()
    score = 0
    why = []
    # COMPETITOR VIEWS FIRST: real views beat typed guesses.
    if view_hit:
        _views, _vir, _fresh, _wtitle = view_hit
        if _views >= 1000000:
            score += 6
            why.append(f"{_views // 1000000}.{_views % 1000000 // 100000}M views")
        elif _views >= 100000:
            score += 4
            why.append(f"{_views // 1000}K views")
        elif _views >= 10000:
            score += 2
            why.append(f"{_views // 1000}K views")
        if _vir >= 10:
            score += 6
            why.append(f"{_vir:.0f}x subs (viral)")
        elif _vir >= 3:
            score += 3
            why.append(f"{_vir:.0f}x subs")
        if _fresh:
            score += 2
            why.append("hot now")
    # catalog weight: higher-view sources outrank smaller ones.
    score += min(depth, 5) * 1
    if depth >= 4:
        why.append("top-view source")
    # searchable intent beats vlogs
    intent = [w for w in ("how", "best", "beginner", "tutorial", "ideas",
                          "tips", "guide", "vs") if w in low]
    score += len(intent) * 2
    if intent:
        why.append("intent:" + "/".join(intent[:2]))
    # Measured 2026-12-20 across 714 Shorts views on this channel: the two
    # "why does this happen" films held 27.5% of viewers, took 6 of the 7
    # likes and the only subscriber; the two money-template films held 15-21%
    # and took nothing at all. The math above pays for "how/tips/guide" and
    # pays nothing for a question, so the shelf kept feeding the shape that
    # loses. A real open question now buys what the intent words buy.
    _ask = [w for w in ("why", "what", "when", "who", "which", "really",
                        "actually", "secret", "nobody", "stop") if w in low]
    if _ask and "?" in topic:
        score += 3
        why.append("curiosity question")
    elif _ask:
        score += 1
    # rankable length: 3-8 words (youtube), 2-6 punchy (instagram reels)
    if platform == "instagram":
        if 2 <= len(words) <= 6:
            score += 3
        elif len(words) > 9:
            score -= 2
            why.append("too long for reels")
        hooks = [w for w in IG_HOOKS if w in low]
        score += min(6, 2 * len(hooks))
        if hooks:
            why.append("reels-hook:" + "/".join(hooks[:2]))
    else:
        if 3 <= len(words) <= 8:
            score += 3
        elif len(words) < 3:
            score -= 2
    # freshness
    if "2026" in low:
        score += 3
        why.append("2026-fresh")
    elif "2025" in low:
        score += 1
    # questions = real searches
    if "?" in topic or low.startswith(("how", "what", "why", "which")):
        score += 2
        why.append("question")
    # supply proves we can render it uniquely
    if supply >= 1000:
        score += 3
        why.append(f"supply {supply}")
    elif supply >= 100:
        score += 1
    elif supply == 0:
        score -= 6
        why.append("no b-roll")
    # flywheel: YOUR winners vote. +2 per matching winner-word, cap +6 —
    # the scout compounds on your channel instead of the generic internet.
    if signals:
        hit = sorted({w for w in words if w in signals})[:3]
        if hit:
            bonus = min(6, 2 * len(hit))
            score += bonus
            why.append("channel-fit:" + "/".join(hit))
    return score, "; ".join(why) or "viral-title match"


def scout_with_evidence(niche: str = "finance", limit: int = 15,
                          platform: str = "youtube") -> List[Tuple[str, Dict]]:
    """[(topic, evidence)] — evidence explains WHY demand is real.

    evidence = {score, depth, supply, why}. Sorted best-first, used-topics
    excluded, junk filtered. Cached 24h per niche per platform.
    """
    niche = (niche or "finance").lower()
    platform = (platform or "youtube").lower()
    if platform not in ("youtube", "instagram"):
        platform = "youtube"
    cache = _load_cache()
    ckey = f"{niche}:{limit}:{platform}:v9"  # v9: topics are the subject under the headline, not the headline
    # (v8 rows carried stranger-built click-machinery as the topic itself)
    if ckey in cache and cache[ckey]:
        return [(t, e) for t, e in cache[ckey]]
    # Candidates come from PROVEN-VIRAL TITLES (niche_views, 7d cached),
    # not autocomplete guesses. The old suggest()/seeds autocomplete
    # machinery is deleted — every suggestion below earned views first.
    views_first: Dict[str, dict] = {}
    try:
        from niche_views import fetch_niche_views as _fetch
        for _it in _fetch(niche, None):
            _t = _title_to_topic(_it.get("title", ""))
            if _t and _clean(_t):
                _k = _t.strip().lower()
                if _k not in views_first:
                    views_first[_k] = (_t.strip(), _it)
    except Exception:  # noqa: BLE001
        pass
    depth: Dict[str, int] = {}
    original: Dict[str, str] = {}
    _src_of: Dict[str, dict] = {}
    for _k, (_t, _it) in views_first.items():
        depth[_k] = 1 + min(4, (_it.get("views", 0) // 500000))
        original[_k] = _t
        _src_of[_k] = _it
    used = _used_topics()
    candidates = [(k, d) for k, d in depth.items() if k[:60] not in used]
    # Twin-topic exclusion: exact-title match misses "Part 2" sequels of
    # shipped videos (proven: 3 Gap Frameworks). Cores match instead.
    try:
        from content_gen import topic_core as _core
        _shipped_cores = set()
        for _u in used:
            try:
                _shipped_cores.add(_core(_u))
            except Exception:  # noqa: BLE001
                pass
        _shipped_cores.discard("")
        if _shipped_cores:
            candidates = [(k, d) for k, d in candidates
                          if _core(original[k]) not in _shipped_cores]
    except Exception:  # noqa: BLE001
        pass
    # rising radar: today's new faces vs every past snapshot
    rising = _rising_flags([k for k, _ in
                            sorted(candidates, key=lambda kv: -kv[1])[:60]])
    # supply check only for the promising head (API budget, speed)
    candidates.sort(key=lambda kv: -kv[1])
    head = candidates[: max(limit * 3, 20)]
    ranked: List[Tuple[str, Dict]] = []
    _held_notes: List[str] = []
    # flywheel: winner-words from YOUR channel (cached, {} when no data —
    # scoring then behaves byte-identically to before).
    try:
        from analytics_engine import load_signals
        _signals = load_signals()
    except Exception:  # noqa: BLE001
        _signals = {}
    # The candidate IS its source video: title, views, virality travel
    # together from the fetch above — no separate matching step.
    with ThreadPoolExecutor(max_workers=6) as ex:
        sup = {ex.submit(_supply_count, original[k]): k for k, _ in head}
        supply_of: Dict[str, int] = {}
        for fut in as_completed(sup):
            try:
                supply_of[sup[fut]] = fut.result()
            except Exception:  # noqa: BLE001
                supply_of[sup[fut]] = -1
    for k, d in head:
        topic = original[k]
        if _is_game_junk(topic, niche):
            continue  # game-gold autocomplete, not a money video
        if not _niche_fit(topic, niche):
            continue  # off-channel viral (gift in Business) — never suggest
        _held = lane_hold(topic)
        if _held:
            _held_notes.append(f"{topic[:46]} -> {_held}")
            continue  # held lane: seen, receipted, not served
        supply = supply_of.get(k, -1)
        if supply == 0:
            continue  # unrenderable — never suggest trash
        # Direct evidence: this topic came from this viral video.
        _it = _src_of.get(k, {})
        _hit = (_it.get("views", 0), _it.get("virality", 0),
                bool(_it.get("fresh")), _it.get("title", "")) if _it else None
        score, why = _demand_score(topic, d, supply, _signals, platform,
                                   _hit)
        if k in rising:
            score += 2
            why += "; rising" if why else "rising"
        ranked.append((topic, {"score": score, "depth": d,
                               "supply": supply, "why": why,
                               # The viral video this topic came from, by address
                               # and not just by name. Without it the crew writes a
                               # script about a headline it never watched; with it
                               # the source lane can open the thing, read its hook,
                               # its cut rate and its reveal, and learn from them.
                               "src": ({"vid": str(_it.get("vid") or ""),
                                        "url": str(_it.get("url") or ""),
                                        "title": str(_it.get("title") or ""),
                                        "views": int(_it.get("views") or 0),
                                        "channel": str(_it.get("channel") or ""),
                                        "published": str(_it.get("published") or "")}
                                       if _it else {})
                               }))
    ranked.sort(key=lambda te: (-te[1]["score"], te[0]))
    if _held_notes:
        # Loud, but only as loud as the shelf needs: the owner sees that the
        # lane was offered and refused, not that the scout found nothing.
        # Topic text is external data — control characters never reach a
        # terminal.
        import re as _rH
        print(f"   Held lane: {len(_held_notes)} topic(s) seen and refused")
        for _hn in _held_notes[:3]:
            print("     " + _rH.sub(r"[\x00-\x1f\x7f]", "", _hn)[:120])
    # G-3 query dedupe: canonical once, expand at call. Candidates from
    # different viral titles sharing one core ("Save $500..." x4) used to
    # triple-store the same query — collapse by core, best depth wins.
    # Typo filter: cores differing by ≤1 char merge (paraphrase twins,
    # not two ideas).
    try:
        from content_gen import topic_core as _coreQ
        _seen_cores: dict = {}
        for t, e in ranked:
            try:
                _c = _coreQ(t)
            except Exception:  # noqa: BLE001
                _c = t.strip().lower()
            _hit_key = ""
            for _sc in _seen_cores:
                if _sc == _c or (abs(len(_sc) - len(_c)) <= 1 and sum(
                        1 for _a, _b in zip(_sc, _c)
                        if _a != _b) <= 1):
                    _hit_key = _sc
                    break
            if _hit_key:
                _old_t, _old_e = _seen_cores[_hit_key]
                if e.get("score", 0) > _old_e.get("score", 0):
                    _seen_cores[_hit_key] = (t, e)
                continue
            _seen_cores[_c or t.strip().lower()] = (t, e)
        ranked = sorted([v for v in _seen_cores.values()],
                        key=lambda te: (-te[1]["score"], te[0]))
    except Exception:  # noqa: BLE001
        pass
    # Cross-platform exclusion: topics the OTHER scout suggested recently
    # get demoted here, so YT and IG lists stop parroting each other (40%
    # identical in the wild). Different platforms, different shortlists.
    try:
        other = "youtube" if platform == "instagram" else "instagram"
        # v8 is the current key; v7 rows stay readable so a shelf built before
        # this bump still cross-demotes instead of silently going blind.
        sib = (cache.get(f"{niche}:{limit}:{other}:v9")
               or cache.get(f"{niche}:{limit}:{other}:v7", []))
        sib_topics = {t for t, _ in sib}
        if sib_topics:
            demoted = []
            for t, e in ranked:
                if t in sib_topics:
                    e = dict(e, score=e["score"] - 4,
                             why=(e["why"] + "; also-on-" +
                                   ("YT" if platform == "instagram" else "IG"))
                             if e["why"] else "also-there")
                demoted.append((t, e))
            ranked = sorted(demoted, key=lambda te: (-te[1]["score"], te[0]))
    except Exception:  # noqa: BLE001
        pass
    # Suggestion memory: shipped topics are excluded upstream, but
    # shown-but-ignored topics repeated forever (the "same ideas for
    # 4 days" complaint). Demote anything suggested in the last 3 days
    # unless it's rising now — the list rotates even between uploads.
    try:
        import datetime as _dt2
        from pathlib import Path as _P2
        _sp = _P2(__file__).resolve().parent / "output" / ".scout_suggested.json"
        _hist = {}
        if _sp.exists():
            try:
                _hist = _json.loads(_sp.read_text(encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                _hist = {}
        _today = _dt2.date.today()
        _cutoff = (_today - _dt2.timedelta(days=3)).isoformat()
        _fresh = []
        for t, e in ranked:
            _k = t.strip().lower()
            _last = _hist.get(_k, "")
            if _last >= _cutoff and "rising" not in e.get("why", ""):
                e = dict(e, score=e["score"] - 3,
                         why=(e["why"] + "; shown-recently") if e.get("why")
                         else "shown-recently")
            _fresh.append((t, e))
        ranked = sorted(_fresh, key=lambda te: (-te[1]["score"], te[0]))
        for t, _e in ranked[:limit]:
            _hist[t.strip().lower()] = _today.isoformat()
        # bound the ledger: 60 days of memory is plenty
        _hist = {k: v for k, v in _hist.items() if v >= "2020-01-01"}
        _keys = sorted(_hist, key=lambda k: _hist[k])[-1500:]
        _hist = {k: _hist[k] for k in _keys}
        _sp.parent.mkdir(parents=True, exist_ok=True)
        _sp.write_text(_json.dumps(_hist), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    out = ranked[:limit]
    # An empty shelf is never frozen for a day. Measured 2026-12-17: one probe
    # call returned nothing (every auto topic was already used), and the empty
    # list was cached, so the next scout inside 24h reported the same blindness
    # without ever looking again. A real shelf caches; an empty one is retried,
    # and any stale empty entry for this niche is dropped.
    if out:
        cache[ckey] = out
        _save_cache(cache)
    else:
        for _stale in [k for k, v in cache.items()
                       if str(k).startswith(f"{niche}:") and not v]:
            cache.pop(_stale, None)
        try:
            _save_cache(cache)
        except Exception:  # noqa: BLE001
            pass
        print(f"   Scout found nothing servable in {niche} right now; "
              "the next call looks again instead of trusting an empty shelf.")
    # G-3 quota per scout, in receipts: every uncached run logs its
    # API burn (niche_views fetch + per-head supply checks) so quota
    # has a per-scout paper trail, not a monthly surprise.
    try:
        from safe_state import append_jsonl as _ajQ
        from pathlib import Path as _PQ
        _ajQ(str(_PQ(__file__).resolve().parent / "output" /
                 ".scout_quota.jsonl"),
             {"niche": niche, "platform": platform,
              "candidates": len(head), "kept": len(out),
              "supply_calls": len(supply_of)}, bound=500)
    except Exception:  # noqa: BLE001
        pass
    return out


if __name__ == "__main__":
    for t in scout("finance")[:20]:
        print("-", t)
