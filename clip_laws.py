"""The standalone-viewer laws: a cut has to survive with nothing in front of it.

Measured 2026-12-17: the clip lane has exactly one export in its whole history
(output/clips/exports/c45afb.../5ee88b7d37e44bd2aa68b319a968c832.mp4, 2026-12-06)
and the headless machine has never once called it. It was never blind to what was
*interesting* in a source -- ``clip_ranker.discover_highlights`` maps events with
schema-forced line numbers and refuses an invented outcome. What it has no way to
ask is whether the chosen span still makes sense to a person who taps in at
second zero and swipes away at second four. A Short carries no context from
before the cut, so three things have to be true of the bytes at the edges, and
each one is checkable against a transcript this machine already has:

  OPEN   the first words do not lean on a sentence that is not in the clip.
  CLOSE  the last words pay the debt the first words opened, at a real breath.
  HOOK   the first line would work as the whole pitch, judged by its WEAKEST
         property, not its average -- an average hides the one dead thing a
         viewer actually leaves on.

Plus two structural laws: the span fits the format it is cut for, and picks in
one set never overlap, because two clips of one moment is one clip wearing two
names.

Honesty about the numbers: the property weights and the 20-55s window are
hand-set heuristics, not a fitted model, and no published dataset stands behind
them. A low score means look again; a high score is not a promise of views. The
laws are here to refuse an unwatchable cut cheaply, not to predict a hit.
"""
import math
import re

#: Connectives that cannot start a sentence a stranger can read alone. ``and
#: then`` is not an opening, it is the second half of something unheard.
DANGLING = frozenset(
    "and but so because which also then plus or anyway now as like same".split())
#: Pronouns are a softer crime. "It costs nine dollars" is a real sentence, but
#: the viewer has to work out what "it" is; "They never tell you this about the
#: warranty" needs nothing. Refusing every pronoun opener would kill some of the
#: best hooks this channel owns, so anaphora costs credit instead of the clip.
ANAPHORA = frozenset(
    "that this these those it they he she them his her its".split())
#: This channel ships Arabic and Hindi too, and the same law has to hold there.
#: Arabic writes "and" as a bound prefix (و), so a bare token test would miss it.
AR_DANGLING = frozenset(
    "لكن لذا لأن الذي التي هذا هذه هو هي أيضا ثم أو الآن كما نفس".split())
AR_PREFIX = ("و", "ف", "ب", "ل")

#: Sentence-final marks across the tongues this channel writes, plus the quotes
#: and brackets that legitimately sit after them.
_END = ".!?؟۔।…\"'”’)]"
_SENT_END = re.compile(r"[.!?؟۔।…][\"'”’)\]]*\s*$")
_INTERROGATIVE = re.compile(
    r"^(who|what|why|how|when|where|which|whose|whom|is|are|was|were|do|does|"
    r"did|can|could|should|would|will)\b", re.I)
_AR_INTERROGATIVE = re.compile(
    r"^(من|ما|ماذا|لماذا|كيف|متى|أين|أي|هل|هل\u0640)")
#: A hook that answers itself is a closed question: the viewer has nothing left
#: to stay for. Measured against our own 2026-12 drafts, the pattern is real.
_SELF_RESOLVING = re.compile(r"\b(because|so that|which means|the reason is|"
                             r"here'?s why|that'?s why|turns out)\b", re.I)
_VAGUE = re.compile(r"\b(very|really|some|many|things|stuff|lot|bit|kind|"
                    r"sort|actually|basically|literally|just)\b", re.I)
_FILLER = re.compile(r"\b(um+|uh+|like|you know|so yeah|ok(?:ay)?)\b", re.I)
_STAKE = re.compile(
    r"\b(fails?|failed|wrong|mistake|loses?|losing|lost|wastes?|wasting|trap|"
    r"never|stop|avoid|overlook|ruins?|ruined|breaks?|broken|costly|worst|"
    r"expensive|scam|quits?|quitting|stuck|burned|stolen|secret|truth|lies?"
    r"|finally|last chance|deadline|before it|gone|finished|over)\b", re.I)
_ADDRESS = re.compile(r"\b(you|your|yours|you're|you've|we)\b", re.I)
_AR_ADDRESS = re.compile(r"(انت|أنت|انتم|أنتم|كي|كم|لهذا الفيديو)")
_HI_ADDRESS = re.compile(r"\b(आप|तुम|आपका|आपकी|तुम्हारा)")
_AR_STAKE = re.compile(r"(خطأ|يفشل|خسارة|ينفق|خداع|سر|الحقيقة|لا أحد|قبل فوات)")
_NUM = re.compile(r"\b\d[\d.,]*\s*(%|percent|x|k|m|b|s|seconds?|minutes?|"
                  r"hours?|days?|weeks?|years?|dollars?|\$)?", re.I)
_DOLLAR = re.compile(r"[\$€£]\s?\d")

#: A Short accepts up to 180s. This window is not the platform ceiling, it is the
#: range where one spoken beat can still hold a stranger: 2026-12-17 measurement
#: of our own proven shapes put the shipped source at 58s. Past 60s a re-used
#: source also walks into Content ID, which is a second, separate reason.
SPAN_MIN = 20.0
SPAN_MAX = 55.0
CONTENT_ID_S = 60.0
#: A pause the ear hears as "a new thought starts here".
OPEN_GAP_S = 0.30
CLOSE_GAP_S = 0.40


def tokens(text):
    return re.findall(r"[0-9A-Za-z\u00c0-\u06ff']+", str(text or ""))


def sentence_end(text):
    """True when the line lands on punctuation that closes the thought."""
    t = str(text or "").strip()
    return bool(t) and (bool(_SENT_END.search(t)) or t[-1] in _END
                        and bool(_SENT_END.search(t[:-1] + " ")))


def _first_word(text):
    tk = tokens(text)
    return tk[0].lower() if tk else ""


def dangling_open(text):
    """The word a cut cannot legally start on, or "" when it opens clean."""
    tk = tokens(text)
    if not tk:
        return ""
    head = tk[0]
    low = head.lower()
    if low in DANGLING or low in AR_DANGLING:
        return head
    # "وابن" is "and the son": the conjunction is glued to the noun, so the
    # token is not in any list until the prefix is taken off.
    if head[:1] in AR_PREFIX and len(head) > 2:
        bare = head[1:].lower()
        if bare in AR_DANGLING or bare.startswith("ال"):
            return head
    return ""


def anaphor_open(text):
    """A pointer word that opens the clip: legal, but the viewer pays for it."""
    tk = tokens(text)
    low = tk[0].lower() if tk else ""
    if low in ANAPHORA:
        return tk[0]
    if tk and tk[0][:1] in AR_PREFIX and len(tk[0]) > 2:
        bare = tk[0][1:].lower()
        if bare in ANAPHORA or bare in ("هو", "هي", "هذا", "هذه", "ذلك"):
            return tk[0]
    return ""


def open_check(rows, i):
    """Can line ``i`` be the first line a stranger hears? (score 0..1, why)"""
    if i >= len(rows):
        return 0.0, "no line at this start"
    head = dangling_open(rows[i].get("speech", ""))
    if head:
        return 0.0, f"opens on '{head}', which needs a sentence before it"
    prev = rows[i - 1] if i > 0 else None
    gap = float(rows[i]["start"]) - float(prev["end"]) if prev else 1e9
    anaphor = anaphor_open(rows[i].get("speech", ""))
    if anaphor:
        # "'It costs nine dollars' is a sentence; the viewer still has to guess
        # what 'it' is. Charged, not banned -- "They never tell you this about
        # the warranty" is one of the best openers this channel owns.
        return 0.6, (f"opens on the pointer '{anaphor}': the viewer has to "
                     "supply what it points at")
    clean_start = prev is None or gap >= OPEN_GAP_S or sentence_end(
        prev.get("speech", ""))
    if clean_start:
        return 1.0, ("nothing before it" if prev is None else
                     (f"starts after a {gap:.1f}s breath" if gap < 1e8
                      else "previous line ends a sentence"))
    return 0.45, ("starts "
                  f"{abs(gap):.1f}s inside a sentence that is not in the clip")


def close_check(rows, j, duration=0.0):
    """Does line ``j`` end the clip on a paid debt? (score 0..1, why)"""
    if j >= len(rows):
        return 0.0, "no line at this end"
    if sentence_end(rows[j].get("speech", "")):
        return 1.0, "ends on a sentence the viewer can hear as finished"
    nxt = rows[j + 1] if j + 1 < len(rows) else None
    gap = (float(nxt["start"]) - float(rows[j]["end"]) if nxt
           else max(0.0, float(duration) - float(rows[j]["end"])) if duration
           else 1e9)
    if gap >= CLOSE_GAP_S:
        return 0.5, f"ends unpunctuated but holds a {gap:.1f}s breath"
    return 0.0, "cuts off mid-sentence with no breath to close on"


def hook_props(line):
    """Five properties of a first line, each 0-100. Nothing else is consulted."""
    t = str(line or "").strip()
    words = tokens(t)
    n = len(words)
    if not n:
        return dict.fromkeys(("specificity", "address", "stakes",
                              "curiosity", "brevity"), 0)
    nums = len(_NUM.findall(t.replace(",", ""))) + len(_DOLLAR.findall(t))
    caps = sum(1 for k, w in enumerate(words)
               if w[:1].isupper() and w.isalpha() and k > 0)
    specificity = max(0, min(100, round(
        34 + nums * 22 - len(_VAGUE.findall(t)) * 16
        - len(_FILLER.findall(t)) * 5 + min(18, caps * 6))))
    address = (70 if _ADDRESS.search(t) else 0) or (
        70 if _AR_ADDRESS.search(t) or _HI_ADDRESS.search(t) else 0)
    if address:
        address = min(100, address + (30 if n <= 24 else 0))
    else:
        address = 12 if re.search(r"\b(people|everyone|most|nobody)\b", t, re.I) else 0
    stakes = min(100, 30 * len(_STAKE.findall(t))
                 + 25 * len(_AR_STAKE.findall(t))
                 + (20 if _NUM.search(t) else 0))
    curiosity = 55
    if t.rstrip().endswith("?") or t.rstrip().endswith("؟") or _INTERROGATIVE.match(t) \
            or _AR_INTERROGATIVE.match(t.strip()):
        curiosity = 90
    if _SELF_RESOLVING.search(t):
        curiosity -= 18
    if not _VAGUE.search(t) and nums:
        curiosity = min(100, curiosity + 10)
    curiosity = max(0, curiosity)
    if 9 <= n <= 24:
        brevity = 100
    elif n < 9:
        brevity = max(30, 100 - (9 - n) * 11)
    else:
        brevity = max(10, 100 - (n - 24) * 7)
    return {"specificity": specificity, "address": address, "stakes": stakes,
            "curiosity": curiosity, "brevity": brevity}


def hook_score(line):
    """(verdict 0-100, props, weakest) -- the weakest property is the verdict.

    One dead property is where people leave, and an average would hide it, so
    the score leans on the minimum: 0.6 of the mean plus 0.4 of the worst.
    """
    p = hook_props(line)
    vals = [v for v in p.values() if isinstance(v, int)]
    if not vals:
        return 0, p, ""
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    weakest = min(p, key=lambda k: p[k])
    return max(0, min(100, verdict)), p, weakest


def score_span(rows, i, j, duration=0.0, untrusted=False):
    """One candidate cut, judged as the only thing a viewer will see."""
    i, j = int(i), int(j)
    bad = {"start": 0.0, "why": "invalid bounds"}
    if not (0 <= i <= j < len(rows)):
        return {"ok": False, "open": 0.0, "close": 0.0, "hook": 0,
                "total": 0, "seconds": 0.0, "flags": ["invalid bounds"],
                "why": "invalid bounds", "spoken_open": ""}
    o_score, o_why = open_check(rows, i)
    c_score, c_why = close_check(rows, j, duration)
    opener = str(rows[i].get("speech", ""))
    h_verdict, h_props, weakest = hook_score(opener)
    seconds = max(0.0, float(rows[j]["end"]) - float(rows[i]["start"]))
    flags = []
    if seconds < SPAN_MIN:
        flags.append(f"shorter than {SPAN_MIN:.0f}s of one beat")
    if seconds > SPAN_MAX:
        flags.append(f"runs {seconds:.0f}s, past the {SPAN_MAX:.0f}s window")
    if seconds > CONTENT_ID_S:
        flags.append("over 60s of borrowed picture: Content ID exposure")
    if untrusted:
        flags.append("auto-captions: punctuation is a guess, so the cut is a guess")
    total = round(100 * (0.45 * h_verdict / 100.0
                         + 0.30 * o_score + 0.25 * min(c_score, 1.0)))
    return {"ok": o_score > 0 and c_score > 0 and seconds > 0,
            "start": round(float(rows[i]["start"]), 2),
            "end": round(float(rows[j]["end"]), 2),
            "seconds": round(seconds, 2),
            "open": round(o_score, 2), "open_why": o_why,
            "close": round(c_score, 2), "close_why": c_why,
            "hook": h_verdict, "hook_props": h_props, "hook_weak": weakest,
            "spoken_open": opener[:240], "total": total, "flags": flags,
            "first_line": i, "last_line": j,
            "why": f"{o_why}; {c_why}; hook {h_verdict} (weakest: {weakest})"}


def unpunctuated(rows):
    """Auto-generated captions have almost no sentence ends. Trusting them to
    place a cut is guessing: measured 2026-12 on our own ASR output, a real
    transcript closes a majority of lines and a machine track closes almost none.
    """
    n = len(rows or [])
    if not n:
        return False
    ends = sum(1 for r in rows if sentence_end(r.get("speech", "")))
    return ends < max(2, 0.05 * n)


def overlaps(a, b):
    return not (a["end"] <= b["start"] or b["end"] <= a["start"])


def pick(rows, duration=0.0, keep=3, min_s=SPAN_MIN, max_s=SPAN_MAX,
         spans=None):
    """The best cuts that are not the same moment twice.

    ``spans`` lets a caller score a set it already produced (an editorial event)
    instead of every i<=j pair, which is quadratic on a long source.
    """
    rows = list(rows or [])
    if not rows:
        return []
    untrusted = unpunctuated(rows)
    cands = spans if spans is not None else _grid(rows, min_s, max_s)
    scored = []
    for (i, j) in cands:
        s = score_span(rows, i, j, duration, untrusted=untrusted)
        if s["seconds"] < min_s or s["seconds"] > max_s:
            continue
        scored.append(s)
    scored.sort(key=lambda r: (-r["total"], r["start"]))
    chosen = []
    for s in scored:
        if any(overlaps(s, c) for c in chosen):
            continue
        chosen.append(s)
        if len(chosen) >= keep:
            break
    return chosen


def _grid(rows, min_s, max_s, step_lines=2):
    """Candidate (i, j) pairs whose length fits the window, opening on a breath."""
    out = []
    dur = float(rows[-1]["end"]) if rows else 0.0
    for i in range(len(rows)):
        if i % step_lines and dangling_open(rows[i].get("speech", "")):
            continue
        for j in range(i, len(rows), step_lines):
            seconds = float(rows[j]["end"]) - float(rows[i]["start"])
            if seconds < min_s:
                continue
            if seconds > max_s:
                break
            out.append((i, j))
    return out


def grade(total):
    return ("STRONG" if total >= 72 else
            "WORKABLE" if total >= 55 else "WEAK")


def law_block(project):
    """Rows of the project transcript in the shape every function here reads."""
    rows = []
    duration = float(project.get("duration") or 0.0)
    for index, seg in enumerate((project.get("transcript") or {}).get("segments") or []):
        try:
            st, en = float(seg["start"]), float(seg["end"])
        except (TypeError, ValueError, KeyError):
            continue
        if not (math.isfinite(st + en) and 0 <= st < en) or (duration and en > duration):
            continue
        speech = str(seg.get("text", "") or "").strip()
        if not speech:
            # A silent segment cannot be an edge: it carries no opening word and
            # no closing punctuation, so scoring it would score nothing at all.
            continue
        rows.append({"line": index, "start": st, "end": en, "speech": speech})
    return rows, duration


def study(source_rows, source_duration, keep=3):
    """Where the moments that survive alone actually sit in a viral source.

    This is the answer to "learn clipping from the videos that got the views":
    the dossier records the source's own standalone windows, with the reason each
    one passes, so the writer lane cuts for the same shape instead of guessing.
    """
    rows = list(source_rows or [])
    picks = pick(rows, source_duration, keep=keep)
    return [{"start": p["start"], "end": p["end"], "seconds": p["seconds"],
             "total": p["total"], "grade": grade(p["total"]),
             "hook": p["hook"], "hook_weak": p["hook_weak"],
             "open": p["open"], "close": p["close"],
             "spoken_open": p["spoken_open"], "flags": p["flags"],
             "why": p["why"]} for p in picks]
