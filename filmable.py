"""Every script line must name a thing a camera can point at.

The complaint "the visuals don't match the words" traces to one function.
content_gen._map_keyword is an 18-entry substring map whose fallback is a NICHE
DEFAULT: a line that misses all 18 keys returns "luxury modern office finance" or
"modern professional workspace" -- the same phrase for every line of the video.
Measured 2026-12-14 on the 112 distinct spoken lines of 14 videos whose cut sheets
were verified against their own mp4s: 109 of 112 (97%) missed the map. The pool
shows the cost -- 821 of 5174 clips (16%) are generic fallback footage, and an
Arabic line about pulling staples out of a dresser with a staple remover aired
office footage while the pool holds 10 clips named "staple remover".

The lines themselves are not the problem. They are full of referents: "abandoned
storage units", "floor plan PDF", "gutter edge", "nozzle", "hand-crank screen",
"30 cm plate", "خلاع دبابيس". Nothing downstream ever looked for them.

This module turns a line into a SHOOTABLE SUBJECT. It does not invent one:

  * Candidates are the pool's own query stems, so a returned subject is one this
    studio can actually air, not a wish.
  * A stem only wins if a word in it appears in the line AND that word is a
    concrete noun -- "business", "strategy", "growth" are refused as subjects.
  * Arabic lines are bridged through a term table built from the shipped Arabic
    scripts, because the pool's names are English and 3 of these 14 videos are
    Arabic.
  * When nothing concrete is found, it says so. That is the whole point: an empty
    subject is a signal to repair the line, while a generic fallback is a lie that
    lets a mismatched picture ship quietly.

Nothing here chooses footage. It states what the sentence is about.
"""
import math
import os
import re
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

POOL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "assets", "videos")

# Words that name a state, an idea or a metric. None of them can be filmed, so a
# stem whose only overlap with the line is one of these is not a subject.
ABSTRACT = {
    "business", "start", "step", "side", "hustle", "money", "profit", "revenue",
    "growth", "scale", "strategy", "plan", "idea", "way", "time", "work", "job",
    "market", "trend", "result", "report", "check", "cost", "price", "value",
    "margin", "demand", "supply", "client", "customer", "audience", "viewer",
    "success", "future", "opportunity", "model", "system", "process", "method",
    "service", "income", "cash", "deal", "offer", "choice", "decision", "problem",
    "solution", "risk", "goal", "target", "level", "rate", "percentage", "month",
    "week", "day", "hour", "minute", "second", "year", "note", "tip", "trick",
    "guide", "list", "line", "story", "case", "example", "fact", "reason",
    "question", "answer", "review", "update", "change", "improvement", "problem",
    "free", "paid", "cheap", "easy", "fast", "slow", "best", "worst", "new", "old",
    "real", "true", "same", "different", "first", "last", "next", "then", "after",
    "make", "makes", "using", "used", "use", "get", "got", "take", "takes", "took",
    "sell", "sells", "buy", "buys", "bought", "show", "shows", "shown", "keep",
    "start", "starts", "launch", "launches", "run", "runs", "working", "works",
    # Each of these won a subject on the 2026-12-14 contact sheets and the frame was
    # wrong: "Follow for more gutter fixes" -> restoring old tools CASH FIX (an oil
    # pour), "the free tier stops you" -> STOP LOSS setting (a trading clip), "start
    # with $0 and one weekend" -> WEEKEND TRANSFER (a cocktail glass), "$0 setup
    # costs" -> WORKFLOW SETUP, "every Saturday" -> saturday mowing SCHEDULE. A fix,
    # a loss, a weekend, a rent, a setup and a schedule are transactions or calendar
    # words -- none of them is a thing a camera can point at.
    "fix", "fixes", "loss", "transfer", "setup", "schedule", "weekend", "rent",
    "attempt", "cost", "costs", "hack", "hacks", "instant", "window",
}

# Arabic -> English. Derived from the shipped Arabic scripts, not invented: these
# are the nouns that actually appear in the lines this channel airs, and each
# target was checked against the pool before it was listed. That last part is the
# rule: a term maps to footage that EXISTS (خلاع دبابيس -> "staple remover", 10
# clips; اكياس -> "plastic bag", 4; مكواة -> "clothes iron", 2; نعل -> "shoe
# sole", 2). Where the pool has nothing -- خيط / sewing -- the term is deliberately
# absent, so the line comes back with no subject and gets repaired, instead of
# being pointed at the nearest office shot.
ARABIC_TERMS = {
    "ترابيزة": "wooden table", "ترابيزه": "wooden table", "الترابيزة": "wooden table",
    "كمودينو": "wooden dresser drawer", "دربيزة": "wooden table",
    "كرسي": "chair", "كراسي": "chairs", "خزانه": "wooden cabinet",
    "دبوس": "staple remover nails", "دبابيس": "staple remover nails",
    "خلاعة": "staple remover", "خلاع": "staple remover", "مزيل": "remover tool",
    "صنفرة": "sandpaper", "صنفّر": "sandpaper", "صَنْفَر": "sandpaper",
    "صنفاره": "sandpaper", "جريت": "sandpaper grit",
    "برايمر": "paint primer can",
    "وش": "paint brush wall", "وطليه": "paint brush wall", "اطلي": "paint brush wall",
    "بأطلي": "paint brush wall", "مط": "paint", "ماط": "matte paint",
    # Pool-checked 2026-12-15: "ماط" is the matte FINISH, not paint in general, and
    # the pool holds 15 matte_* clips (matte_paint_can x2, matte_spray_coat x6) that
    # a bare "paint" query could never reach. "وشين" (two coats) and "خيط" (the shoe
    # thread) had no key at all, so those lines fell through to no subject; they now
    # resolve to paint_coat x3 and stitching_shoe_upper x1.
    # "رش" (to spray) was tried and taken back out: bridge_arabic matches with `ar
    # in folded`, so the two letters fire inside "فرشه" (a brush) and handed every
    # brush line a spray can. Fixing that needs word boundaries in the bridge itself,
    # which would change matching for all 87 other keys -- a separate, deliberate job.
    "وشين": "paint coat", "خيط": "shoe stitching",
    "زيتي": "oil based", "خشب": "wood grain",
    "قماش": "cleaning cloth", "غبار": "dust cloth", "نظّف": "cleaning cloth",
    "ونظّف": "cleaning cloth", "سحبه": "hand tool", "بيدرو": "paint roller",
    "رول": "paint roller", "فرشه": "paint brush", "نشاره": "saw wood",
    "منشار": "saw wood", "مفك": "screwdriver", "زراديع": "hand tools",
    "عداد": "power drill", "شنيور": "power drill", "برغي": "screw wood",
    "مسامير": "nails hammer", "مطرقه": "hammer", "سكه": "hammer",
    "سلع": "market stall goods", "بضاعه": "market stall goods",
    "فلِب": "used furniture flip", "فليب": "used furniture flip",
    "ثريفت": "thrift store furniture", "مستعمل": "thrift store furniture",
    "السوق": "flea market", "سوق": "flea market",
    "سياره": "used car", "عربيه": "used car", "موبيليا": "furniture",
    "القطعة": "workpiece", "القطعه": "workpiece", "دلو": "bucket",
    "زجاجة": "bottle", "علبه": "container box", "كرتون": "cardboard box",
    # from the lines the first pass could not read (measured 2026-12-14)
    "كوتشي": "sneaker", "كوتش": "sneaker", "نعل": "shoe sole",
    "كيس": "plastic bag", "اكياس": "plastic bag", "أكياس": "plastic bag",
    "إزازات": "plastic bottle", "ازازات": "plastic bottle",
    "زبالة": "trash bin", "زباله": "trash bin",
    "مكواة": "clothes iron", "مكواه": "clothes iron", "مكوة": "clothes iron",
    "شريحة": "plastic sheet", "شرائح": "plastic sheet",
    "قص": "cutting", "قصّ": "cutting", "قصص": "cutting", "قصّص": "cutting",
    "كومنتات": "youtube comment section", "تعليقات": "youtube comment section",
    "حرر": "open flame", "لوح": "board panel",
}

_AR_DIACRITICS = re.compile(r"[\u064B-\u0652\u0653\u0670\u0640\u06D6-\u06ED]")
_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
                          "ى": "ي", "ؤ": "و", "ئ": "ي"})


def norm_arabic(text: str) -> str:
    """Strip the vowel marks a spoken-script writer puts on a word.

    The shipped Arabic lines are written with tashkeel -- "خَلاَّعَة دَبَابِيس" --
    and a table keyed on "خلاعة" cannot see inside that. Measured on the 112
    shipped lines: without this fold, the 14 lines with no subject were all
    diacritized Arabic, and the pool turned out to hold the exact footage they
    needed (staple remover x10, discarded plastic bags x3, oil based primer x2).
    So the misses were not a missing concept, they were an unaccented lookup.
    """
    t = _AR_DIACRITICS.sub("", str(text or ""))
    # ة -> ه as well. Two callers found this the hard way on 2026-12-15: the shipped
    # Arabic lines use both spellings for one word ("التكلفة" and "التكلفه"), so a
    # table keyed on one is blind to the other, and a gate built on top of it silently
    # under-counted real amounts. Measured first: folding ة->ه collapses 87
    # ARABIC_TERMS keys to 78 distinct and NOT ONE collision changes a target, so the
    # pool bridge cannot regress from this. If a future key pair ever disagrees, the
    # later key wins, exactly as it did before.
    return t.translate(_AR_FOLD).replace("\u0629", "\u0647")


_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_AR_LOOKUP = {norm_arabic(k): v for k, v in ARABIC_TERMS.items()}


def is_arabic(text: str) -> bool:
    return bool(_ARABIC_RE.search(str(text or "")))


_STOP = {"the", "a", "an", "of", "to", "and", "or", "in", "on", "for", "with",
         "from", "by", "at", "is", "are", "be", "it", "this", "that", "your",
         "you", "i", "we", "my", "our", "each", "every", "just", "so", "if",
         "as", "not", "no", "all", "one", "two", "per", "than", "then", "when",
         "own", "into", "over", "onto", "away", "back", "still", "also", "only",
         # measured 2026-12-14: "under" was the winning subject for 'check the
         # auction site for a unit under $200' -- 2 clips of a stem called "under".
         # These are the rest of that class: a relation, not a thing.
         "under", "above", "below", "near", "inside", "outside", "between",
         "during", "before", "within", "without", "toward", "towards",
         "through", "across", "along", "about", "against", "would", "could",
         "should", "shall", "there", "here", "where", "whose", "whom", "which",
         "what", "while", "because", "since", "until", "them", "they", "their",
         "some", "such", "most", "more", "much", "many", "very", "really",
         "actually", "thing", "things", "some", "any", "than",
         # closed-class English, added after measuring it: 'bookmark this guide so
         # you can follow' was filmed as "matte paint can" because "can" -- an
         # auxiliary here -- is a noun in the pool. Modals, pronouns and auxiliaries
         # name nothing, so no line may reach a clip through one of them.
         "can", "will", "may", "might", "must", "has", "have", "had", "was",
         "were", "been", "being", "does", "did", "done", "his", "hers", "him",
         "she", "yours", "ours", "mine", "lets", "let", "got", "put", "got",
         "too", "also", "well", "even", "now", "yet", "up", "out", "off", "due"}

# Verbs addressed to the viewer. They name no object in the scene, so they cannot
# be a subject -- but a line whose ONLY content word is one of these is a call to
# action, and CTA footage (save reminder, follow button) is correct for it. That
# is why they are a tier of their own rather than just another banned word.
CTA = {"follow", "save", "like", "comment", "subscribe", "bookmark", "share",
       "tap", "hit", "post", "notify", "turn", "dm", "watch", "check", "send",
       "write", "try", "test", "click", "press", "open", "copy", "paste"}


def line_nouns(text: str) -> List[str]:
    """The content nouns a line names, English or bridged. What a camera points at.

    Kept separate from subject_for because the two failures are different and the
    script step has to fix them differently: a line with no nouns was written as a
    topic and must be rewritten, while a line with nouns the pool cannot serve only
    needs a different query. Reporting both as "no keyword" would send the second
    one to the same generic footage the first one deserves.
    """
    line = str(text or "").strip()
    out = _tokens(norm_arabic(line))
    for t in _tokens(bridge_arabic(line)):
        if t not in out:
            out.append(t)
    return out


def _fold(w: str) -> str:
    """Singular form of a word, for the purpose of calling two words the same noun."""
    w = str(w or "").lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def _number(w: str) -> set:
    """A word and its singular form -- the SAME noun, written differently."""
    w = _fold(w)
    out = {w}
    if w.endswith("y") and len(w) > 3:
        out.add(w + "s")
    if len(w) > 2:
        out.add(w + "s")
        out.add(w + "es")
    return out


def _infl(w: str) -> set:
    """A word and its verb forms -- the same LEXEME, a different part of speech."""
    out = set(_number(w))
    for cand in (w + "ing", w + "ed", w + "d", w[:-1] + "ing" if w.endswith("e") else ""):
        if len(cand) > 3:
            out.add(cand)
    if w.endswith("ing") and len(w) > 5:
        out.add(w[:-3])
        out.add(w[:-3] + "e")
        if len(w) > 6 and w[-4] == w[-5]:
            out.add(w[:-4])
    if w.endswith("ed") and len(w) > 4:
        out.add(w[:-2])
        out.add(w[:-1])
        if w[-3] == w[-4]:
            out.add(w[:-3])
    return out


def _match(tok: str, haynum, hayinfl) -> int:
    """How strongly a stem's noun is present in the line: 2 named, 1 same word, 0 no.

    The two levels fail differently, and both failures were measured on the 112
    shipped lines 2026-12-14. Treating them alike let 'Selling used books' take
    "calendly booking" -- booking is book+ing, and a booking is not a book. Going
    the other way and allowing only identical spellings lost "candle curing time"
    for 'let candles cure', so verb forms are kept, ranked below the exact noun.

    Prefix matching is gone entirely. It was bought for recall ('scan' reaching
    "scanner") and paid for with 'then hit save' taking "hand timer" because
    "handy" starts with "hand" -- a wrong subject is the exact defect this module
    exists to remove, and both lines that needed the prefix already matched on
    another noun ("barcode", "water").
    """
    if not tok or not haynum:
        return 0
    if _number(tok) & haynum:
        return 2
    if _infl(tok) & hayinfl:
        return 1
    return 0


def _junk(w: str) -> bool:
    """Is this word too generic to be a subject? Checked on the singular too.

    The sets are written in singular ("note", "client", "hour"), the lines are
    written in plural, and 'notes' was scoring as a concrete noun -- it bought
    "study notes laptop" for a line about an eBay listing. Same for "clients",
    "hours", "prices", "tips".
    """
    return w in _STOP or w in ABSTRACT or _fold(w) in _STOP or _fold(w) in ABSTRACT


def _raw_words(text: str) -> List[str]:
    """Content words of a line, call-to-action verbs included.

    These are the haystack for stem matching. CTA verbs stay in because a CTA line
    has to be able to find CTA footage -- see subject_for's second tier.
    """
    out = []
    for w in re.findall(r"[a-zA-Z]{3,}", str(text or "").lower()):
        if _junk(w):
            continue
        if w not in out:
            out.append(w)
    return out


def _tokens(text: str) -> List[str]:
    """The content nouns of a line, once each, without inflection or CTA verbs."""
    return [w for w in _raw_words(text)
            if w not in CTA and w.rstrip("s") not in CTA]


@lru_cache(maxsize=1)
def _IDF() -> Dict[str, float]:
    """How much each of the pool's own tokens identifies the thing on screen.

    Counting matched tokens let a stem of filler beat the noun the line actually
    named, measured 2026-12-14 on the 112 shipped lines: "atm app" outran
    "smartphone barcode scanner" for a line about scanning an ISBN barcode,
    "site launch" outran "auction listing" for a line about an auction site, and
    "cleaning supplies" outran "120 grit sandpaper" for a line about sanding a
    frame with 120-grit. Each loss was the same shape: the generic stem is SHORT,
    so its one common word is 100% coverage, while the specific stem is longer and
    its one rare word looks like a partial match. Length and coverage cannot tell
    those apart; document frequency can. "app" is in dozens of stems, "barcode" is
    in a couple. So weight a match by log(stems / stems holding that token).
    """
    stems = _stems()
    n = max(len(stems), 1)
    df: Dict[str, int] = {}
    for st in stems:
        for tok in {_fold(t) for t in st["units"] + st.get("weak", [])}:
            df[tok] = df.get(tok, 0) + 1
    return {tok: math.log(n / c) for tok, c in df.items()}


def _w(tok: str) -> float:
    return _IDF().get(_fold(tok), 0.0)


@lru_cache(maxsize=1)
def _stems() -> List[Dict]:
    """The pool's own query stems, with how many clips each can deliver.

    "units" keeps the stem's OWN tokens separate from their inflections. Without
    that, "staple removers" contributes two words to the length of a stem and a
    line that says "staple remover" matches 1 of 3, so a precise 2-word stem and a
    loose 6-word one look interchangeable. Specificity is the whole point.
    """
    if not os.path.isdir(POOL_DIR):
        return []
    counts: Dict[str, int] = {}
    files: Dict[str, List[str]] = {}
    for f in os.listdir(POOL_DIR):
        if not f.lower().endswith(".mp4"):
            continue
        s = os.path.splitext(f)[0]
        s = re.sub(r"_(px)?\d{3,}$", "", s)
        s = re.sub(r"_(wide|tight|detail|macro|slow|fast|clip|footage|scene|"
                   r"b|c|d|e)$", "", s, flags=re.I)
        key = s.replace("_", " ").strip().lower()
        counts.setdefault(key, 0)
        counts[key] += 1
        files.setdefault(key, []).append(f)
    out = []
    for key, n in counts.items():
        units, weak, cta = [], [], []
        for tok in re.findall(r"[a-zA-Z]{3,}", key):
            if tok in _STOP or _fold(tok) in _STOP:
                continue
            if tok in CTA or tok.rstrip("s") in CTA:
                cta.append(tok)
            elif _junk(tok):
                # Kept, not dropped: an abstract token in a stem is corroboration
                # ("used books pile" is about books AND used ones), never the reason
                # a stem wins. See _best_stem's weights.
                weak.append(tok)
            else:
                units.append(tok)
        if not units and not cta:
            continue
        out.append({"query": key, "n": n, "units": units, "weak": weak, "cta": cta,
                    "files": files[key][:12]})
    return out


def bridge_arabic(text: str) -> str:
    """Rewrite an Arabic line with the English names of its concrete nouns.

    The pool is indexed under English queries, so an Arabic script can only reach
    footage through a translation table. This one is bounded and visible on
    purpose: a term not listed here yields no match, which the caller sees as a
    missing subject, rather than silently returning office footage. Returns "" for
    a line with no Arabic in it -- that is not a miss, it is nothing to bridge.
    """
    t = str(text or "")
    if not is_arabic(t):
        return ""
    folded = norm_arabic(t)
    hits = [en for ar, en in _AR_LOOKUP.items() if ar and ar in folded]
    return " ".join(dict.fromkeys(hits))


def _quoted_label(text: str) -> str:
    m = re.search(r'["“]([^"”]{2,40})["”]', str(text or ""))
    if not m:
        return ""
    label = re.sub(r"\s+", " ", m.group(1)).strip()
    return "" if len(label.split()) > 5 else label


def screen_subject(text: str) -> Optional[str]:
    """A quoted UI literal IS the thing to film: a screen showing that control."""
    label = _quoted_label(text)
    return f"software interface {label} button screen" if label else None


def _hit(tok: str, pnum: Dict[str, int], pinf: Dict[str, int]) -> Tuple[int, int]:
    """(level, where in the line) for one stem token: 2 named, 1 same word, 0 no.

    Same two levels as _match, plus the position, which the frames proved necessary.
    Checked 2026-12-14 on the contact sheets: 'check the auction site for a unit
    under $200' has "auction" and "site" in the pool at the SAME rarity (each in 2
    stems), so rarity tied them and the pixel tie-break chose "site launch" -- a
    storage-yard sign -- over "auction listing". Position separates them: the noun a
    line names first is the one it is about.
    """
    best = (0, 99)
    for w in _number(tok):
        if w in pnum and pnum[w] < best[1]:
            best = (2, pnum[w])
    if best[0] != 2:
        for w in _infl(tok):
            if w in pinf and pinf[w] < best[1]:
                best = (1, pinf[w])
    return best


def _best_stem(heads: List[str], cta: List[str]) -> Tuple[Optional[Dict], List[Dict]]:
    """The pool stem the line is about, plus the stems that tied with it.

    Two tiers, and the order is the whole rule:

      1. a stem is chosen for the CONCRETE nouns the line names, ranked by how many
         it names exactly, then by which of them the line says first, then by how
         specific those nouns are (see _IDF), then by coverage and clip depth.
         Abstract tokens ("fix", "weekend", "rent", "loss") count as corroboration
         only, at a quarter weight: they cannot lead a stem to the top because a
         repair, a day and a transaction are not things a camera can point at, and
         every one of those four words produced a wrong subject on the sheets.
         Inflected forms ("cure" reaching "curing") count at 0.6, and an inflection
         of an abstract word barely counts -- 'the free tier stops you' must not
         become "stop loss setting", which is what it did when both rules were off.
      2. a line whose content nouns reach nothing may be served by a
         call-to-action stem. "Tap save and follow" deserves save-reminder footage;
         "our check of 12 auctions shows 73% ... when followed" does not, and the
         single-tier score handed it "follow" -- 9 clips, one token, so 100%
         coverage -- over "auction listing". CTA verbs are excluded from tier 1 so
         "save" cannot buy "time saved".

    The tie list is returned because a tie is real information: two stems can name
    the same noun at the same rarity and position, and filenames cannot separate
    them. Frames can -- see _pixel_order -- and pretending the first sort key picked
    correctly would be the same lie this module exists to stop.
    """
    seen = []
    for h in heads:
        w = str(h).lower()
        if w and w not in CTA and w.rstrip("s") not in CTA and w not in seen:
            seen.append(w)
    if not seen and not cta:
        return None, []
    pnum: Dict[str, int] = {}
    pinf: Dict[str, int] = {}
    for i, h in enumerate(seen):
        for f in _number(h):
            pnum.setdefault(f, i)
        for f in _infl(h):
            pinf.setdefault(f, i)
    want_cta = {_fold(str(c).lower()) for c in cta if c} & CTA
    # A verb addressed to the viewer is evidence of a call to action, never of the
    # object on screen: "then hit save" must not reach "time saved" through the
    # inflection of save -> saved. Removing the verb's own forms from the haystack
    # sends such a line to the CTA tier instead, which is the footage it asks for.
    if want_cta:
        drop = set().union(*[_infl(c) for c in want_cta])
        pnum = {k: v for k, v in pnum.items() if k not in drop}
        pinf = {k: v for k, v in pinf.items() if k not in drop}
    tier1, tier2 = [], []
    for st in _stems():
        ex, inf = [], []
        for t in st["units"]:
            lv, p = _hit(t, pnum, pinf)
            if lv == 2:
                ex.append((p, t))
            elif lv == 1:
                inf.append((p, t))
        if ex or inf:
            ax = [t for t in st.get("weak", []) if _hit(t, pnum, pinf)[0] == 2]
            ai = [t for t in st.get("weak", []) if _hit(t, pnum, pinf)[0] == 1]
            score = (sum(_w(t) for _, t in ex) + 0.6 * sum(_w(t) for _, t in inf)
                     + 0.25 * sum(_w(t) for t in ax) + 0.15 * sum(_w(t) for t in ai))
            cov = (len(ex) + len(inf)) / max(len(st["units"]), 2)
            tier1.append((len(ex), min([p for p, _ in ex], default=99),
                          round(score, 3), round(cov, 3), min(st["n"], 40), st,
                          [t for _, t in sorted(ex)]))
        if want_cta and any(_fold(t) in want_cta
                            for t in st["cta"] + st["units"]):
            tier2.append((0, 99, 0.0, 0.0, min(st["n"], 40), st,
                          [t for t in st["cta"] + st["units"]
                           if _fold(t) in want_cta]))
    pool = tier1 or tier2
    if not pool:
        return None, []
    pool.sort(key=lambda x: (-x[0], x[1], -x[2], -x[3], -x[4], x[5]["query"]))
    top = pool[0]
    # A tie is (same number of concrete nouns named exactly, same place in the line,
    # same specificity). Clip depth is deliberately NOT part of it: 3 clips of the
    # right thing do not beat 2 clips of the wrong thing, and leaving n in the key is
    # what let "cheeto box" (3) outrank "amazon fba" (2) for a sentence about the
    # Amazon buy-box. Stems that tie are handed to the frames. Capped at 8 because
    # the tie group is scored by CLIP, and 8 candidates is more than a shot needs.
    tied = [dict(p[5], hits=p[6], exact=bool(p[0]), score=p[2])
            for p in pool if p[:3] == top[:3]][:8]
    best = dict(top[5])
    best["hits"] = top[6]
    best["exact"] = bool(top[0])
    best["score"] = top[2]
    best["pos"] = top[1]
    return best, tied


_QVEC: Dict[str, object] = {}


def _qvec(line: str):
    """CLIP text vector for a line, once per line per index build.

    subject_for is called per line and a video has ~15 of them, so without this the
    same sentence is re-embedded every time a tie is broken. Keyed on the index
    mtime: a rebuilt index is a different measurement, and a cache that hides that
    is how a stale number survives a fix.
    """
    import clip_index as ci
    key = f"{ci.INDEX_PATH}|{os.path.getmtime(ci.INDEX_PATH)}|{line[:400]}"
    hit = _QVEC.get(key)
    if hit is None:
        q = ci.embed_texts([line[:400]])
        hit = _QVEC[key] = (q[0] if q.shape[1] and float(abs(q).sum()) else None)
        if len(_QVEC) > 4000:
            _QVEC.clear()
            _QVEC[key] = hit
    return hit


def _pixel_order(line: str, cands: List[Dict]) -> List[Dict]:
    """Order tied stems by what their frames show, when the pixel index exists.

    Filename matching has a floor, and a tie is where it appears: 'compare the
    listed price to the Amazon buy-box' shares exactly one noun with "cheeto box",
    "amazon fba" and "sluice box", and no sorting on filenames can say which of
    those the sentence means. The tie therefore goes to CLIP over the actual frames
    (clip_index, 5174 clips already encoded), the only instrument in this repo that
    looks at the picture.

    It RANKS and never rejects: measured 2026-12-14 on 112 shipped (line, clip)
    pairs against 560 unrelated ones, the cosine distributions overlap
    (correct p5 0.178 vs unrelated p90 0.252), so a bar would delete right footage.
    Returns the input untouched when the index is absent -- no index is no
    opinion, not a score of zero.
    """
    if len(cands) < 2 or not line:
        return cands
    try:
        import numpy as np
        import clip_index as ci
        idx = ci.load()
        if not idx or not float(np.abs(idx["emb"]).sum()):
            return cands
        q = _qvec(line)
        if q is None:
            return cands
        pos = {n: i for i, n in enumerate(idx["names"])}
        rows = []
        for i, st in enumerate(cands):
            sims = [float(idx["emb"][pos[f]] @ q)
                    for f in st.get("files", [])
                    if f in pos and not bool(idx["blank"][pos[f]])]
            rows.append((bool(sims), max(sims) if sims else 0.0, i, st))
        if not any(r[0] for r in rows):
            return cands   # the frames had nothing to say about ANY of them
        # Measured candidates first, then by cosine; unmeasured keep the order the
        # filenames gave them. A missing clip is no opinion, and a sentinel score of
        # -1.0 in the same sort is an opinion -- it re-ranked ties alphabetically.
        rows.sort(key=lambda r: (-r[0], -r[1], r[2]))
        for has, s, _i, st in rows:
            st["pixel"] = round(s, 3) if has else None
        return [r[3] for r in rows]
    except Exception:  # noqa: BLE001  (no index, no pixel opinion)
        return cands


def subject_for(text: str) -> Dict:
    """What this sentence is about, in a form the footage pool can answer.

    Returns subject/query/clips/nouns/basis, plus hits, pixel and alternates when
    more than one stem tied. query is "" only when the line names nothing filmable,
    and basis then says which kind of nothing: "no-filmable-noun" (a topic sentence
    the script step must rewrite) or "noun-not-in-pool" (a real object the archive
    has no shot of, so the downloader should go get one). Never a generic scene.
    """
    line = str(text or "").strip()
    if not line:
        return {"subject": "", "query": "", "clips": 0, "nouns": [],
                "basis": "empty"}

    arab = is_arabic(line)
    bridged = bridge_arabic(line)
    nouns = line_nouns(line)
    spoken = _raw_words(norm_arabic(line)) + _raw_words(bridged)
    heads = [w for w in spoken if w not in CTA and w.rstrip("s") not in CTA]
    ctas = [w for w in spoken if w in CTA or w.rstrip("s") in CTA]
    # Nothing the line says is a thing. This is the case the old code answered with
    # "luxury modern office finance" -- 97% of the time, for every line at once.
    own = " ".join((bridged or " ".join(nouns)).split()[:6])

    # A quoted button is a screen to record, but the pool may already own the
    # shot -- "Start free trial" is a clip name, not only a wish. The label leads
    # and the sentence around it disambiguates: "Click the ... button" is what
    # tells "start free trial button" apart from any other screen with "trial".
    label = _quoted_label(line)
    scr = screen_subject(line)
    if scr:
        lead, tied = _best_stem(_raw_words(f"{label} {line}"), ctas)
        if lead:
            tied = _pixel_order(line, tied)
            return {"subject": tied[0]["query"], "query": tied[0]["query"],
                    "clips": tied[0]["n"], "nouns": nouns, "screen": scr,
                    "hits": tied[0].get("hits", lead["hits"]),
                    "pixel": tied[0].get("pixel"),
                    "alternates": [t["query"] for t in tied[1:4]],
                    "basis": "ui-label" if len(tied) == 1 else "ui-label+pixel"}
        return {"subject": scr, "query": scr, "clips": 0, "nouns": nouns,
                "basis": "ui-label"}

    best, tied = _best_stem(heads, ctas)
    if best:
        tied = _pixel_order(line, tied)
        win = tied[0]
        return {"subject": win["query"], "query": win["query"],
                "clips": win["n"], "nouns": nouns, "hits": win.get("hits", []),
                "pixel": win.get("pixel"),
                "alternates": [t["query"] for t in tied[1:4]],
                "basis": ("arabic-bridge" if (arab and bridged) else "line-words")
                         + ("" if len(tied) == 1 else "+pixel")}
    if own:
        # The line names a real thing the pool has no clip for. Hand the noun
        # phrase to the searcher; do not pretend the archive covers it.
        return {"subject": own, "query": own, "clips": 0, "nouns": nouns,
                "basis": "noun-not-in-pool"}
    return {"subject": "", "query": "", "clips": 0, "nouns": [],
            "basis": "no-filmable-noun"}


def audit(lines: List[str]) -> Dict:
    """How many lines actually carry a subject. The number the script step needs."""
    got = [l for l in lines if subject_for(l)["query"]]
    return {"lines": len(lines), "with_subject": len(got),
            "missing": [l for l in lines if not subject_for(l)["query"]]}


if __name__ == "__main__":
    import json
    import sys
    for t in sys.stdin.read().splitlines():
        if t.strip():
            print(json.dumps(subject_for(t), ensure_ascii=False))
