"""The loop chain: does each beat break an expectation, and does the next one pay for it?

A 2026-12-15 explainer claimed a Short can be made "scientifically impossible to
scroll past" by opening and closing loops: say something that makes the viewer go
"wait, what", answer it, and let the answer raise a new "wait, what". Its worked
example was four beats -- a brother goes missing, the car is found at the airport,
the ticket is one-way to Vegas, he flew to marry a girl -- and every beat after the
first both CLOSED the previous question and RAISED the next one.

WHAT THAT CLAIM GETS RIGHT, and what it does not.

  Supported. An information gap is a real aversive state that motivates closure
  (Loewenstein 1994, Psych. Bulletin 116:75). Curiosity is a measurable brain state
  that improves encoding while it is up (Gruber, Gelman & Ranganath 2014, Neuron
  84:486). And a chain where beat N+1 depends on beat N is the oldest structural
  advice in narrative craft -- Parker and Stone's "but / therefore" rule, whose
  opposite, "and then", is the shape of a list.

  Not supported. "Physically can't leave" is not a finding. The pop-science
  backbone of open loops is the Zeigarnik effect, and a 2025 meta-analysis of 59
  studies found NO memory advantage for unfinished tasks, only a general tendency
  to resume them (Ghibellini 2025, npj Science of Learning). Curiosity gaps
  measured on real headlines produce an inverted U and BACKFIRE when the answer is
  vaguer than the promise (Aubin Le Quere et al. 2025, Sci. Reports 15:354), and
  clickbait did not out-curiou non-clickbait across three CHI-2021 studies (Molina
  et al. 2021). So this module does not reward a big withheld promise. It measures
  the chain, and separately reports the one failure the literature does confirm:
  an answer less concrete than the question it closes.

HOW IT LOOKS FOR A LOOP, and the measurement that decided it. The first version of
this file keyed on gap vocabulary -- "?", "the reason", "one thing", "why". Run
against the video's own four beats, it scored them 0 loops opened and 4 stacked
lines: the identical signature of "Make content every day / Post on all platforms".
The example does not announce a question. Its gap comes from the world: a brother
who is missing, a car left at an airport, a ticket with no return, a girl nobody
has named. So the detectable unit is not a question -- it is an EXPECTATION
VIOLATION, the mismatch a viewer has to resolve. Measured, it separates the video's
four beats, a numbered-step list and a slogan list at 4/4, 1/4 and 0/4 beats --
the vocabulary version scored all three at 0/4 and could not tell them apart.

This is why the module sits beside `story_chain` instead of replacing it.
`chain_score` proves lines share NOUNS. Eight lines can be noun-linked and still be
a flat list. Noun-linkage is not dependency; a violation is.

TELEMETRY, NOT A TOOTH. It reports; it never parks a ship. quality_gate.py's own
doctrine is that an unproven threshold is telemetry until the retention
correlation proves it -- and this channel has ~1,700 lifetime views across 16
uploads, a sample that cannot separate a loop chain from a lucky topic. The numbers
land in the .gate.json sidecar so that when the views exist, the answer does too.

Never raises. A script it cannot read comes back measured=False, never a pass.
"""
import re

# ---------------------------------------------------- expectation violations
# Each kind is a different way a sentence makes the reader hold an open
# resolution. Kept as word-boundary patterns, not substrings: the house learned
# the hard way that a substring match reads "cost" inside "most" (see
# content_gen.chain_score's rewrite note).

_ANOMALY = re.compile(
    r"\b(missing|vanished|went dark|went quiet|found|abandoned|left behind|"
    r"broke|broken|lost|stuck|empty|wrong|never|nobody|nothing|instead|"
    r"turned out|ended up|hidden|buried|skipped|missed|forgot|refused|"
    r"denied|failed|crashed|collapsed|shut down|got cut|got banned)\b")
_VIOLATION = re.compile(
    r"\b(one-way|one-time|only|still|again|even|without|despite|barely|"
    r"almost|just|free|instantly|overnight|same-day|twice|half|never|"
    r"instead|not|rather than|at most|under|over)\b")
# Spoken quantity, and why it is here. ig-agent-skill's hookscore.py counts
# "eighteen thousand dollars" as concrete; its own detect.py, written by the same
# hand, still matches `\d` only -- so the repo punishes the spoken style it claims
# to reward. loops.py had that second bug on the day it shipped: a debt owed in
# numbers was never paid by a line that said "two days", and `_specificity` read
# "went missing for two days" as vaguer than the question it answered. Narration
# is SPEAKEN on this channel -- a voice engine never says "$40", it says "forty
# dollars" -- so a digits-only measure was measuring the script wrong.
# "one" is deliberately absent, as it is in the source: it is an article almost
# everywhere it appears, and counting it would call any sentence concrete.
# "grand" and "pounds" are absent too, for the opposite reason -- both are money in
# "eight grand" and weight in "two pounds of resin", and this channel ships EGP as
# "جنيه" and USD in digits, so the ambiguity buys nothing. "few"/"several" are
# hedges, not amounts: a line that answers "how much" with "a few" owes a number.
# Two lists, not one, and one definition of each. The study in 12111.md found the
# source repo carrying the spoken-number fix in hookscore.py while detect.py kept a
# digits-only regex written by the same hand -- a second copy of a list that drifted.
# So every numeral below comes from this one string.
_NUM_WORDS = (
    r"zero|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|"
    r"thousand|million|billion|dozen|half|twice|triple|couple"
)
_CURRENCY = r"dollars|dollar|bucks|cents|percent|euros"
_SPOKEN_QTY = _NUM_WORDS + r"|" + _CURRENCY
# A bare amount for patterns that need one inline: digits, or a numeral in words.
_QTY = r"(?:\d+|" + _NUM_WORDS + r")"
_DEADLINE = re.compile(
    r"\b(that (day|week|night|hour|minute|month)|in " + _QTY + r"\s?(days?|hours?|"
    r"minutes?|weeks?|months?)|for " + _QTY + r"\s?(days?|hours?|minutes?|weeks?|"
    r"months?)|same (day|week|night)|by (monday|tuesday|"
    r"wednesday|thursday|friday|saturday|sunday|morning|night|dinner)|"
    r"overnight|within " + _QTY + r")\b", re.I)
_UNNAMED = re.compile(
    r"\b(a|an|the) (girl|guy|man|woman|kid|child|stranger|buyer|client|"
    r"customer|neighbor|neighbour|doctor|wife|husband|partner|boss|owner|"
    r"someone|somebody)\b|\bsomeone\b|\bsomebody\b|\ba (?:lot|few|handful|"
    r"couple) of\b")
# "to <verb>" is a purpose clause: it names the goal and withholds the how.
# Matched against the ORIGINAL text and rejected when the next token starts
# with a capital, which is a place or a name, not an action ("a ticket to
# Vegas" proved this: the naive pattern read it as a purpose).
_PURPOSE = re.compile(r"\bto ([A-Za-z]+)\b")
_PURPOSE_VERBS = re.compile(
    r"^(marry|buy|sell|flip|fix|build|make|earn|save|avoid|start|open|close|"
    r"test|try|check|find|get|take|send|call|ask|hire|rent|return|pay|quit|"
    r"catch|beat|win|lose|prove|show|hide|ship|launch|resell|clean|paint|sand|"
    r"store|list|price|book|claim|refund|cancel|negotiate|inspect|compare)$",
    re.I)

# ------------------------------------------------------- instructional gaps
# The vocabulary version still earns its place: on a how-to channel most lines
# are instructions, not events, and an instruction opens a loop by pointing
# forward at a thing it refuses to name yet.
_GAP_PHRASES = (
    "one thing", "the part", "the reason", "the catch", "the mistake",
    "the trick", "the problem", "the detail", "the step", "the difference",
    "the cost", "the price", "what breaks", "what happens", "what actually",
    "why most", "how most", "the real", "before you", "here is", "heres",
    "most people", "nobody checks", "nobody says", "nobody tells",
)
_INTERROGATIVE = ("what", "why", "how", "which", "who", "where", "when")
_CONTRAST = ("but", "however", "yet", "instead", "although", "though",
             "despite", "whereas", "actually", "surprisingly", "still")
_CONSEQUENCE = ("so", "because", "since", "therefore", "hence", "means",
                "meaning", "thats why", "that is why", "which is why",
                "as a result", "causes", "forcing")

_NUM = re.compile(r"\$?\d[\d,.]*|\b\d+\s?(?:percent|%|x|k|m|bn)\b|"
                  r"\b(?:" + _SPOKEN_QTY + r")\b", re.I)
_WORD = re.compile(r"[A-Za-z][A-Za-z']{3,}")
_AR = re.compile(r"[\u0600-\u06FF]")
_HI = re.compile(r"[\u0900-\u097F]")

# Egyptian Arabic, the tongue this channel ships (AR_DIALECT=egyptian). Folded
# through filmable.norm_arabic, which already strips tashkeel and أ/إ/ى variants.
_AR_VIOLATION = ("حدش", "مفيش", "بس", "لكن", "بدل", "تاني", "لاول مرة",
                 "من غير", "برضه", "فعلا", "وحده")
_AR_ANOMALY = ("اختفى", "مفقود", "اتكسرت", "اتسرقت", "اتلغت", "اترفضت",
               "اتكتشف", "اتنسي", "ضاعت", "وقعت")
_AR_GAP = ("الحاجه الوحيده", "السبب", "الجزء", "الغلطه", "الفخ", "قبل ما",
           "معظم الناس", "الفرق", "التكلفه", "الخطوه", "المشكله", "الحيله")
_AR_INTERROGATIVE = ("ايه", "ليه", "ازاي", "امتى", "فين", "مين", "كام")
_AR_CONSEQUENCE = ("علشان", "لانه", "لذلك", "وبالتالي", "فسبب")
_AR_ACTION = ("دوس", "اكتب", "افتح", "ابعت", "اسال", "حط", "نضف", "قص",
              "قيس", "راجع", "كلم", "اطلب", "جرب", "اعمل", "اختار", "حدد")

# Egyptian spoken amounts come from content_gen._AR_QTY_RE -- one owner, because the
# same words decide whether main.py:3154 aborts a draft as filler. 12111.md measured
# instagram-agent-skill fixing spoken numbers in hookscore.py while detect.py kept a
# second, drifted digits-only regex, so the two tools disagreed about "eighteen
# thousand dollars"; a duplicated literal here would re-open exactly that. English
# spoken amounts are _SPOKEN_QTY above (loops asks narrower questions there: "one" is
# an article, "a few" is a hedge, so neither pays a numeric debt).
# If the import fails, Arabic is REFUSED, not scored: _AR_QTY goes None, loop_map
# returns measured=False with the reason, and the receipt prints NOT MEASURED instead
# of reporting zero loops. The Hindi rule, same direction.
try:
    from content_gen import _AR_QTY_RE as _AR_QTY
    from content_gen import ONE_AS_COUNT as _ONE_AS_COUNT
except Exception:  # noqa: BLE001
    _AR_QTY = None
    # English loses only the "one + unit" credit it never had before this file
    # existed, which is the pre-2026-12-15 reading -- a smaller loss than the
    # Arabic one, so it degrades instead of refusing.
    _ONE_AS_COUNT = None
# Arabic has no separate "withheld promise" idiom worth a second table.
_AR_WITHHELD_GAP = _AR_GAP


def _fold_ar(t):
    """Reuse filmable's Arabic fold rather than writing a second one.

    norm_arabic strips tashkeel and maps أ/إ/آ/ٱ->ا, ى->ي, ؤ->و, ئ->ي and, since
    2026-12-15, ة->ه too -- without that last one "سبعة" and "سبعه" were different
    strings, so every Arabic table here was blind to half the shipped spellings
    (measured on output/.used_lines.json). The replace below only covers a copy
    where filmable cannot load, so the fallback folds the same way.
    """
    try:
        from filmable import norm_arabic
        return norm_arabic(t)
    except Exception:  # noqa: BLE001
        return str(t or "").replace("\u0629", "\u0647")


def _stems(text):
    """Content stems, via the house stemmer so this and chain_score agree."""
    try:
        from content_gen import _CHAIN_STOP, _stem
    except Exception:  # noqa: BLE001
        _CHAIN_STOP, _stem = set(), (lambda w: w.rstrip("s"))
    out = set()
    for w in _WORD.findall(str(text or "").lower()):
        if w not in _CHAIN_STOP:
            out.add(_stem(w))
    for w in re.findall(r"[\u0600-\u06FF]{3,}", _fold_ar(str(text or ""))):
        out.add(w)
    return out


def _has(seq, low):
    """Word-boundary presence for any of `seq`; returns the match or ''."""
    for m in seq:
        if re.search(r"(?<![a-z\u0600-\u06FF])" + re.escape(m)
                     + r"(?![a-z\u0600-\u06FF])", low):
            return m
    return ""


def _qty(low, fold=None):
    """How many quantity markers a line carries, spoken or written.

    One place decides what counts as a number, because three checks used to each
    carry their own digits-only regex and disagree about the same line.
    `content_gen.ONE_AS_COUNT` is borrowed, not restated: "_one" is an article in
    "follow for one money system" and a measurement in "one coat, not two", and a
    second definition here would put loops.py and the filler abort back in
    disagreement about the same script.
    """
    if fold is None:
        fold = _fold_ar(low)
    n = len(_NUM.findall(low)) + (len(_ONE_AS_COUNT.findall(low))
                                  if _ONE_AS_COUNT else 0)
    if _AR_QTY is None:
        return n
    return n + len(_AR_QTY.findall(fold))


def _specificity(text):
    """How concrete a line is: numbers and quoted labels count double."""
    low = str(text or "").lower()
    n = _qty(low)
    quoted = len(re.findall(r"['\"\u2018\u2019\u201c\u201d][^'\"\u2018\u2019"
                            r"\u201c\u201d]{2,40}['\"\u2018\u2019\u201c\u201d]",
                            low))
    marks = sum(1 for m in ("because", "so", "which is why", "that means",
                            "per", "only", "exactly", "called", "named",
                            "says", "shows") if m in low)
    return n * 2 + quoted * 2 + marks


def violations(text, ar=False):
    """Which expectations this beat breaks. Returns a list of 'kind:token'.

    The list is returned, not just a count, because the number is uninterpretable
    without the words that produced it -- and an owner who can read the receipts
    can argue with them.
    """
    raw = str(text or "")
    low = raw.lower()
    out = []
    for kind, pat in (("anomaly", _ANOMALY), ("violation", _VIOLATION),
                      ("deadline", _DEADLINE)):
        m = pat.search(low)
        if m:
            out.append(kind + ":" + m.group(0).strip())
    m = _UNNAMED.search(low)
    if m:
        out.append("unnamed-person:" + m.group(0).strip())
    for m in _PURPOSE.finditer(raw):
        nxt = m.group(1)
        if nxt[:1].isupper():
            continue                      # a destination or a name, not a goal
        if _PURPOSE_VERBS.match(nxt):
            out.append("purpose:to " + nxt.lower())
            break
    if ar:
        fold = _fold_ar(low)
        for kind, seq in (("ar-anomaly", _AR_ANOMALY),
                          ("ar-violation", _AR_VIOLATION),
                          ("ar-gap", _AR_GAP)):
            h = _has(seq, fold)
            if h:
                out.append(kind + ":" + h)
                break
    return out


def _slot(text, low, ar=False):
    """What kind of answer the next line owes, or '' when it owes nothing.

    A loop is not "a mystery", it is a SPECIFIC missing field: "how much" is owed
    a number, "why" is owed a cause, an unnamed person is owed a name. A line that
    pays a different slot than the one opened -- an enthusiasm where a number was
    owed -- is the gap the evidence says loses the viewer, and it counts as
    unclosed here rather than as a pass.
    """
    if ar:
        fold = _fold_ar(low)
        if _has(_AR_INTERROGATIVE, fold) or "?" in str(text or ""):
            if _has(("كام", "قد ايه", "التكلفه", "السعر", "فلوس"), fold):
                return "number"
            if _has(("ليه", "السبب"), fold):
                return "reason"
            if _has(("ازاي", "الطريقه", "الخطوه"), fold):
                return "how"
            return "name"
        if _has(_AR_GAP, fold):
            return ("number" if ("تكلف" in fold or "سعر" in fold)
                    else "reason" if "سبب" in fold else "name")
        return ""
    if "?" in str(text or "") or _has(_INTERROGATIVE, low):
        if re.search(r"\bhow much\b|\bhow many\b|\bwhat does\b|\bcost\b|"
                     r"\bprice\b|\bfee\b|\bpay\b|\bworth\b", low):
            return "number"
        if re.search(r"\bwhy\b|\breason\b|\bcuz\b|\bbecause\b", low):
            return "reason"
        if re.search(r"\bhow\b|\bway\b|\bstep\b|\bdo\b|\bget\b|\bset\b", low):
            return "how"
        return "name"
    g = _has(_GAP_PHRASES, low)
    if g:
        if "cost" in g or "price" in g:
            return "number"
        if "reason" in g:
            return "reason"
        return "name"
    # An unnamed person is a debt with a name at the end of it.
    if _UNNAMED.search(low):
        return "name"
    # A purpose clause withholds the method.
    if any(v.startswith("purpose:") for v in violations(text, ar)):
        return "how"
    if _NUM.search(low) and re.search(r"\bmore\b|\bfaster\b|\bcheaper\b|"
                                      r"\bbetter\b|\bhigher\b|\blower\b|"
                                      r"\bdouble\b|\btriple\b|\bhalf\b|"
                                      r"\b[2-9]x\b", low):
        return "number"
    return ""


def _pays(slot, text, low, owed, ar=False):
    """Did this line actually pay the debt `owed` describes?"""
    if not slot:
        return False
    fold = _fold_ar(low) if ar else low
    if slot == "number":
        return _qty(low, fold) > 0
    if slot == "reason":
        return bool(_has(("because", "since", "so", "thats why",
                          "which is why", "to avoid", "means"), low)
                    or (ar and _has(_AR_CONSEQUENCE, fold)))
    if slot == "how":
        return bool(_qty(low, fold)
                    or (ar and _has(_AR_ACTION, fold))
                    or (not ar and re.search(
                        r"\b(?:click|type|run|set|add|open|list|call|ask|send|"
                        r"put|use|take|check|sand|paint|wipe|price|write|"
                        r"search|sort|filter)\b", low)))
    fresh = _stems(text) - owed
    if not fresh:
        return False
    return not (_has(_AR_WITHHELD_GAP if ar else _GAP_PHRASES, fold)
                and not _qty(low, fold))



def loop_map(lines):
    """Read a script as a chain of broken expectations and unpaid debts.

    Returns a plain dict; never raises. `lines` may be strings or line dicts;
    anything else is counted and refused, not scored.
    """
    texts = []
    if not isinstance(lines, (list, tuple)):
        # A bare string would otherwise iterate into one "beat" per character.
        return {"measured": False, "beats": 0, "reason": "lines is not a list"}
    skipped = 0
    for l in lines:
        if isinstance(l, dict):
            t = str(l.get("text", "") or "")
        elif isinstance(l, str):
            t = l
        else:
            skipped += 1
            continue
        texts.append(t)
    texts = [t for t in texts if t.strip()]
    if not texts:
        return {"measured": False, "beats": 0,
                "reason": ("%d unreadable lines, 0 usable" % skipped
                           if skipped else "no lines")}

    joined = " ".join(texts)
    ar = len(_AR.findall(joined)) >= 5
    if len(_HI.findall(joined)) >= 5:
        # Hindi ships on this channel too and there is no marker table for it.
        # Saying so is the whole point: a dark instrument is not a clean file.
        return {"measured": False, "beats": len(texts), "tongue": "hi",
                "reason": "no hindi marker table"}
    if ar and _AR_QTY is None:
        # The Arabic amount table lives in content_gen. If it cannot load, every
        # spoken amount in this script is invisible, so the honest reading is
        # "not measured" -- NOT a zero, which a receipt would read as
        # "this Arabic script has no loops" and ship. Same direction as Hindi.
        return {"measured": False, "beats": len(texts), "tongue": "ar",
                "reason": "content_gen._AR_QTY_RE unavailable: no arabic "
                          "amount table"}

    open_loops, rows = [], []
    opened = closed = and_then = vague_answers = violating = 0
    max_open = 0
    first_gap = last_close = -1

    for i, t in enumerate(texts):
        low = t.lower()
        stems = _stems(t)
        prev = _stems(texts[i - 1]) if i else set()
        vio = violations(t, ar)
        if vio:
            violating += 1
        contrast = bool(_has(_CONTRAST, low) or (
            ar and _has(_AR_VIOLATION, _fold_ar(low))))
        consequence = bool(_has(_CONSEQUENCE, low) or (
            ar and _has(_AR_CONSEQUENCE, _fold_ar(low))))

        paid = None
        # One debt paid per line, newest first. The worked example never resolves
        # two questions in one breath; a line claiming to have closed three is
        # usually three loops that were never real.
        for loop in reversed(open_loops):
            if _pays(loop["slot"], t, low, loop["topic"], ar):
                paid = loop
                break

        slot = _slot(t, low, ar)
        if slot or vio:
            opened += 1
            if first_gap < 0:
                first_gap = i
            open_loops.append({"idx": i, "slot": slot or "resolve",
                               "topic": stems | (paid["topic"] if paid
                                                 else set()),
                               "text": t})
        if paid is not None:
            open_loops.remove(paid)
            closed += 1
            last_close = i
            if _specificity(paid["text"]) > _specificity(t):
                vague_answers += 1

        relation = ("closes" if paid else
                    "but" if contrast else
                    "therefore" if consequence else
                    "opens" if (slot or vio) else
                    "and_then" if (stems & prev) else "stacked")
        if relation in ("and_then", "stacked"):
            and_then += 1
        rows.append({"i": i, "relation": relation, "signals": vio,
                     "owes": slot or "",
                     "closes": paid["idx"] if paid else None,
                     "open_now": len(open_loops)})
        max_open = max(max_open, len(open_loops))

    gaps = max(len(texts) - 1, 1)
    return {
        "measured": True,
        "tongue": "ar" if ar else "en",
        "beats": len(texts),
        # The headline number: the share of beats that make a viewer hold
        # something open. The video's own example scores 1.0, a slogan list 0.0.
        "violation_ratio": round(violating / float(len(texts)), 2),
        "violating_beats": violating,
        "loops_opened": opened,
        "loops_closed": closed,
        "unresolved": len(open_loops),
        "unresolved_slots": [l["slot"] for l in open_loops],
        "max_open": max_open,
        "and_then": and_then,
        "chain_ratio": round(1.0 - and_then / gaps, 2),
        "first_gap_beat": first_gap,
        "payoff_frac": (round(last_close / gaps, 2) if last_close >= 0
                        else None),
        # The failure mode the literature actually documents, reported rather
        # than scored: an answer vaguer than its question costs trust.
        "answers_less_concrete_than_question": vague_answers,
        "beats_detail": rows,
    }


def summary(verdict):
    """One plain line for a log or a receipt. Never raises."""
    try:
        if not verdict.get("measured"):
            return "loop chain: NOT MEASURED (%s)" % (
                verdict.get("reason", "unreadable script"))
        return ("loop chain: %d/%d beats break an expectation (%s), "
                "%d opened / %d closed, chain %s, %d stacked, %d unresolved, "
                "%d answered vaguer than asked" % (
                    verdict["violating_beats"], verdict["beats"],
                    verdict["violation_ratio"], verdict["loops_opened"],
                    verdict["loops_closed"], verdict["chain_ratio"],
                    verdict["and_then"], verdict["unresolved"],
                    verdict["answers_less_concrete_than_question"]))
    except Exception as e:  # noqa: BLE001
        return "loop chain: NOT MEASURED (%s)" % str(e)[:80]
