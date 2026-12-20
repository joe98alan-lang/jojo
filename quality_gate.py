"""Q-1 retention-proxy gate. Post-render, pre-upload: FAIL parks,
PASS ships with telemetry. Additive only (.gate.json sibling).

TEETH (fail -> the SHIP parks, in the words the code keeps -- the four
this file started with, plus everything the pipeline grew onto it):
  hook_30s  hook+method carry number/promise (existing _hook_ok/_payoff_ok)
  no_repeat no clip reused across videos (dhash+path ledger, existing)
  audio     check_final_audio passes (existing; bare pipeline only warned)
  silence   no gap >1.0s (max constructed is 0.50s hook trailer, so
            anything above is an anomaly, not a style)
  title_taste, title_lint, handshake, story_chain, twist, purple,
  readability, credibility, niche, promise, cta, arithmetic, action_floor,
  story_homework, fiction_label, source_authority, lived_claim, reasoning_leak,
  source_echo,
  and conditionally kids, temporal_relevance, arabic_* and (only once the
  exists) cadence/graphics/commodity.
  Which of these may kill a video is not decided here. main.py keeps two
  veto lists: teeth_split for the pre-render park (SCRIPT_TRUTH_TEETH) and
  merge_teeth_split for the post-render one (MERGE_TRUTH_TEETH). A tooth in
  neither ranks and reports, it does not park -- and a tooth that is measured,
  written to the receipt and in neither list is decoration. Measured
  2026-12-16: the swing short went PUBLIC on a PASS receipt with four red
  teeth, because story_homework had never been given a veto.
TELEMETRY (reported, never fails -- thresholds unproven until the
2026-10-07 retention correlation):
  cadence   cuts/zooms/overlays per 30s (counted, no quota yet)
  graphics  custom visual id or null (no builder exists; demand waits)
  voice     rendered voice + fell_back (rotation is policy, not a bug)
  commodity named_source / voice / no_repeat / custom_visual checklist
  display_fit, first_frame, first_2s, hook_gap, title_shape, search_door
FAILURE DIRECTION (B54): a check that could not run is never written down as
a pass. The artifact teeth (no_repeat, audio, silence) already refuse the
ship when their probe crashes; they now say "NOT MEASURED" in the park
record and file a STOP unknown on the guard ledger, so a dark instrument
cannot be mistaken for a clean file. A title-shape FAIL parks pre-render as
one of main.py's truth teeth and also fails the post-merge gate. Only a dark
lint is a NOTE here and a STOP at the upload muzzle, the one step nobody can
undo. Read the ledger: python main.py --guards
Never raises out of evaluate(). Never touches vote/training/voice logic --
it returns the verdict and the caller records any park.
"""
import os as _os
import re as _re_mod

BASE = _os.path.dirname(_os.path.abspath(__file__))
SILENCE_ANOMALY_S = 1.0


def _gate_dark(name: str, why) -> None:
    """File a gate probe that could not run. STOP: the tooth it belongs to
    has already answered False, so the ship is parked -- this row is what
    lets --guards tell a measured defect from a missing instrument.
    Never raises."""
    try:
        from safe_state import guard_unknown as _gu
        _gu(str(name)[:60], "stop", str(why)[:160])
    except Exception:  # noqa: BLE001
        pass

# Listing earnings verbs next to a dollar sign failed: 7 of 12 planted
# promises slipped through because the money word and the deadline sat on
# opposite sides of the sentence ("Paid monthly within 90 days", "$500 gap
# in 14 days", "clear real money every month"). Inverted instead: a money
# figure is a promise by default, and the only exemption is a word right
# beside it that makes it an OUTLAY -- something the viewer pays and can
# check against their own bank account.
# The magnitude word travels with the sign. Measured 2026-12-17 on run 12's
# parked Culture script: the page said "$145 billion", the proof line quoted
# it exactly, and this pattern handed the receipt lookup "$145" -- nine orders
# of magnitude short of the key on the shelf, so the tooth that exists to
# catch invented money refused the one figure the machine had actually read
# ("proof promises pay without a source: $145"). `_CLAIM_FIG_RE` already
# carries thousand/million/billion for plain numbers; money was the half that
# never got it, and every market-size topic parked on it.
_MONEY_RE = _re_mod.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?[kKmM]?"
    r"(?:\s?(?:thousand|million|billion|trillion|bn|k))?\b", _re_mod.I)
_OUTLAY = ("gift", "card", "order", "tool", "tools", "supplies", "supply",
           "delivery", "shipping", "fee", "fees", "cost", "costs", "spend",
           "spent", "budget", "price", "prices", "buy", "buys", "bought",
           "purchase", "rent", "bill", "bills", "subscription", "deposit",
           "start", "down", "charge", "charges", "ticket", "lunch", "coffee",
           "sell", "sells", "selling", "list", "lists", "listing")
# Only money words may trigger the no-figure rule. "the mistake almost
# everyone makes in week 1" has a verb and a cadence and says nothing about
# pay, so pairing verbs with cadence flagged honest lines. Nouns alone:
# "clear real money every month", "turn into paychecks in 14 days",
# "this still pays. 3 steps in 7 days".
_PAY_WORDS = ("pay", "pays", "paid", "paycheck", "paychecks", "payout",
              "earn", "earning", "earned", "net", "nets", "netted",
              "clear", "clears", "cleared", "turn into", "quit",
              "salary", "wage", "wages")
# Beside a dollar figure even the loose words count: "$500 of income",
# "money you make", "cash you clear". "profit", "income", "bank it" and
# "doubles" stay OUT of the no-figure list on purpose: they are how topics
# are named ("flipping for profit") and how normal sentences read ("a $5
# card doubles perceived value"), and pairing them with a deadline parked
# honest videos.
_ALL_PAY = _PAY_WORDS + ("clear", "clears", "cleared", "net", "nets", "bank",
                         "banks", "banked", "double", "doubles", "make",
                         "makes", "made", "earn", "earned", "turn", "turns",
                         "turn into", "quit", "hustle", "side income")
_CADENCE = ("day", "days", "week", "weeks", "month", "months", "year",
            "years", "night", "nights", "daily", "monthly", "weekly",
            "weekend", "saturday", "sunday", "monday", "mo")
# Money the creator says came IN. This is the one that got missed for
# weeks: "sold" sat in _OUTLAY next to "sell", so "I sanded a $15 sofa and
# sold it for $60 in one weekend" read as a price the viewer controls --
# the exact sentence shape the channel must never ship without a receipt.
# "sell/list/price" stay outlay words (imperative, the viewer's lever);
# the past-tense result never is.
_RECEIVED = ("sold", "resold", "netted", "pocketed",
             "cleared", "collected", "cash in hand", "went for",
             "brought in", "took in", "took home", "made back")


def _word_hits(vocab, text):
    """Positions of every whole-word hit.

    Word-boundary, not substring: "net" would otherwise match inside
    "newsletter", "clear" inside "clearly", and "mo" inside "money" -- three
    honest lines flagged as money claims because a substring happened to
    look like a payoff verb.
    """
    try:
        _alt = "|".join(_re_mod.escape(_w)
                        for _w in sorted(vocab, key=len, reverse=True))
        _rx = _re_mod.compile(r"(?<![A-Za-z0-9])(?:" + _alt +
                              r")(?![A-Za-z0-9])", _re_mod.IGNORECASE)
        return [_m.start() for _m in _rx.finditer(text)]
    except Exception:  # noqa: BLE001
        return []


def _clause(low, start, end):
    """The punctuation-delimited run of words a figure actually sits in.

    A character window got this wrong: in "$0 start, first $100 by day 7"
    the honest half laundered the claim, because "start" sat within 14
    characters of "$100". Splitting on clause punctuation makes each figure
    responsible for its own wording.
    """
    _sep = ",;:.!?()—-\n"
    _a = start
    while _a > 0 and low[_a - 1] not in _sep:
        _a -= 1
    _b = end
    while _b < len(low) and low[_b] not in _sep:
        _b += 1
    return low[_a:_b]


def promise_figures(text: str):
    """Money claims in one script line that need a receipt.

    A dollar figure is a promise unless the words in its own clause make it
    an outlay the viewer controls ("the $25 gift", "spend $20", "$0 to
    start", "sell prints for $10"). $0 never counts: it claims no cost,
    which anyone can check.

    A figure with no outlay word in its clause is then judged on context --
    a payoff word nearby or a deadline in the same clause means it is being
    sold as an outcome ("$500 in 14 days", "$200 play works in a weekend",
    "$10k/Month").

    Finally, a payoff verb near a deadline is a promise even with no figure
    at all: "clear real money every month", "turn into paychecks in 14
    days", "Day 7 pays for the month". Those were the lines the old
    digit-based credibility rule was *rewarding*. Never raises.
    """
    t = str(text or "")
    low = t.lower()
    hits = []
    try:
        for _m in _MONEY_RE.finditer(t):
            _raw = _m.group(0)
            if not _raw.lstrip("$").strip().strip("0.,/"):
                continue  # $0 -- claims no cost, checkable by anyone
            _own = _clause(low, _m.start(), _m.end())
            # Past-tense result BEFORE the outlay pass. "sell your prints
            # for $10" is a lever the viewer controls; "sold it for $60 in
            # one weekend" is a receipt the channel does not have, and it
            # used to slip through because one word ("sold") shared the
            # outlay list with its present-tense sibling.
            if _word_hits(_RECEIVED, _own):
                hits.append(_raw[:24])
                continue
            if _word_hits(_OUTLAY, _own):
                continue  # an outlay the viewer controls
            _win = low[max(0, _m.start() - 34):_m.end() + 34]
            if _word_hits(_ALL_PAY, _win) or _word_hits(_CADENCE, _own):
                hits.append(_raw[:24])
        _pl = _word_hits(_PAY_WORDS + _RECEIVED, low)
        _cl = _word_hits(_CADENCE, low)
        _pair = [(_p, _c) for _p in _pl for _c in _cl if abs(_p - _c) <= 64]
        if _pair:
            _at = min(min(_p, _c) for _p, _c in _pair)
            hits.append(low[_at:_at + 42].strip()[:40])
    except Exception:  # noqa: BLE001
        return []
    return [h for h in dict.fromkeys(hits) if h]


def _digits_only(s: str) -> str:
    """'over 200' / '1,000' / '200+' -> '200' / '1000' / '200'. Never raises."""
    try:
        return _re_mod.sub(r"\D", "", str(s or ""))
    except Exception:  # noqa: BLE001
        return ""


# A magnitude word IS the zeroes. Written out, they are the difference
# between a viewer's own spend and a claim about the whole industry.
_MAG_ZEROS = {"k": 3, "thousand": 3, "million": 6, "billion": 9, "bn": 9}
_MAG_RE = _re_mod.compile(r"(?:\bk|thousand|million|billion|\bbn)\b",
                          _re_mod.I)


def _fig_digits(s: str) -> str:
    """Digits a figure states, with its magnitude word folded in:
    "62 million" -> "62000000", "1.5k" -> "1500", "1,200" -> "1200".

    Both sides of the receipt comparison go through here, so a page that
    says "62,000,000" and a line that says "62 million" meet instead of
    arguing. Never raises."""
    _t = str(s or "").lower()
    try:
        _m = _re_mod.search(
            r"(\d[\d.,]*)\s*(k|thousand|million|billion|bn)\b", _t)
        if _m:
            _z = _MAG_ZEROS.get(_m.group(2), 0)
            _num = _m.group(1).replace(",", "").rstrip(".")
            if "." in _num:
                try:
                    return str(int(round(float(_num) * (10 ** _z))))
                except Exception:  # noqa: BLE001
                    pass
            return _digits_only(_num) + ("0" * _z)
    except Exception:  # noqa: BLE001
        pass
    return _digits_only(_t)


# A figure the viewer can be told to go and check: three digits or more, so
# "2 coats", "10 minutes" and "5 tries" (the viewer's own spend, which needs
# no source) stay out, and "over 200 designs", "1200x1200", "65,000
# subscribers" (claims about the outside world) come in.
_CLAIM_FIG_RE = _re_mod.compile(
    r"\b\d[\d.,]*\s*(?:k\b|bn\b|million\b|billion\b|thousand\b)?", _re_mod.I)
# Measured 2026-11-04: the ship run parked on "120" from "sand the frame for
# 30 minutes using 120-grit paper" -- the same class of false stop a quoted
# phone number died on (see the address_spans exit in claim_figures). Grit is
# the thing the viewer holds in their hand, like "2 coats", and no page about
# furniture flipping is going to receipt it.
_CLAIM_UNITS = (
    "minute", "min", "hour", "second", "day", "week", "month", "year",
    "step", "coat", "trip", "try", "attempt", "piece", "item", "photo",
    "picture", "clip", "cut", "line", "word", "page", "slot", "cam",
    "grit",
)

# A price someone CHARGES is a claim about the world, exactly like a
# subscriber count, and it is the most checkable kind of lie a video can
# tell. Until 2026-11-03 every $ figure was waved out of claim_figures on
# the promise that promise_figures had judged it -- but that function asks
# one narrower question ("is this money sold as a payoff?"), so a stated
# vendor price fell between the two teeth and nothing read it. Measured on
# the GoDaddy Arabic run: the shipped method line says "Their support
# ticket costs just $0.20 per request, billed monthly" while the topic's
# three receipts are 2023, 62 million and 20 million -- and the arithmetic
# check reported "no promise-figures". No page ever said $0.20.
#
# The viewer's own outlay stays free ("spend $20 on ads", "sell prints for
# $10", "$0 to start"): those are the drafter's instructions to the viewer,
# not a company's price list, and the clause usually says who pays.
_VENDOR_PRICE_RE = _re_mod.compile(
    r"\b(costs?|charges?|charging|priced|pricing|prices|fee|fees|billed|"
    r"subscription|retail|list price|per\s+(?:request|user|seat|domain|"
    r"hosting|item|order|ticket|month|year))\b", _re_mod.I)

# A promise a COMPANY makes is a claim about the world even when the number
# is two digits long, and until 2026-11-03 it was policed by neither rule:
# figures under 100 are read as the viewer's own spend, so the GoDaddy
# Arabic run shipped "Checked GoDaddy FAQ, SLA guaranteed 24-hour response"
# and "Wait 24-hour SLA; you'll receive email" against a vendor page whose
# only promise is "we're here to help 24/7". The receipt named an
# availability; the script sold a deadline nobody gave. Small numbers stop
# being free the moment a company guarantees one.
_COMMIT_RE = _re_mod.compile(
    r"\b(guarante\w*|sla|promis\w*|assur\w*|ensur\w*|certif\w*|within\s+\d"
    r"|no\s+more\s+than|less\s+than|as\s+fast\s+as|turnaround|respond\w*\s+"
    r"(?:in|within)|repl\w*\s+(?:in|within))\b", _re_mod.I)
_SERVICE_RE = _re_mod.compile(
    r"\b(support|help\s*desk|customer\s+servic\w*|agent\w*|guide\w*|team"
    r"|ticket|chat|servic\w*|sla|warrant\w*|refund\w*|deliver\w*|ship\w*"
    r"|respons\w*|repl\w*)\b", _re_mod.I)
# A reply verb does the same work as "guaranteed" when the sentence is
# already about somebody else's staff: measured 2026-11-03 on the second
# Arabic attempt, "When the agent replies (usually 5-7 minutes)" promises a
# response time no page ever named, and the promise-word list alone let it
# through because "usually" is not a guarantee word.
_REPLY_VERB_RE = _re_mod.compile(
    r"\b(respon\w*|repl\w*|answer\w*|get(?:s|ting)? back|call\w* back"
    r"|follow[- ]up"
    # 2026-11-04, live on the GoDaddy run: the critic's own repair wrote
    # "GoDaddy's 24/7 support solves a seller's issue in under 5 minutes",
    # and no reply verb is in that sentence -- the promise rode on "solves".
    # Any verb that puts the work on somebody else's staff carries the same
    # deadline, so that duration is the vendor's to receipt, not the
    # viewer's. "You sand and fix your own chair in 5 minutes" stays free:
    # the sentence has no service word in it, and the test needs both.
    r"|solv\w*|resolv\w*|handl\w*)"
    r"\b", _re_mod.I)
_DURATION_TAIL_RE = _re_mod.compile(
    r"(?:\d+\s*[-–]\s*)?(?:hour\w*|hr\w*|minute\w*|min\w*|second\w*|sec\w*"
    r"|day\w*|week\w*)\b")


def _seller_promise(low: str, start: int, end: int) -> bool:
    """Is this number a deadline a company commits to, not a wait the
    viewer chooses? The test needs the whole sentence, not the clause:
    `_clause` splits on the hyphen in "24-hour", which cuts the promise
    word off the very figure it is attached to. Never raises -- a broken
    check keeps the old, more forgiving behaviour."""
    try:
        _tail = low[end:end + 18].lstrip(" \t-–—_/")
        if not _DURATION_TAIL_RE.match(_tail):
            return False
        _sep = ".;!?\n"
        _a = start
        while _a > 0 and low[_a - 1] not in _sep:
            _a -= 1
        _b = end
        while _b < len(low) and low[_b] not in _sep:
            _b += 1
        _w = low[_a:_b]
        return bool(_SERVICE_RE.search(_w)
                    and (_COMMIT_RE.search(_w) or _REPLY_VERB_RE.search(_w)))
    except Exception:  # noqa: BLE001
        return False


def claim_figures(text: str):
    """Every figure in one line that describes the world, money included.

    promise_figures asks a narrower question -- is this $ being sold as a
    payoff? -- and that is the only money rule the machine ever had. So a
    draft could invent anything with three digits and no dollar sign and no
    tooth noticed (proven 2026-11-03, run 15 accepted "Canva... now offers
    over 200 ready-made Etsy listing designs" and "resize to 1200x1200" for a
    topic whose four research receipts said 2013 and US$0.20 and nothing
    else). The no-invention law was prompt text for the drafter with no
    checker behind it.

    Figures under 100 are the viewer's own spend or time -- "2 coats",
    "10 minutes" -- which the drafter is told it may set freely, so this
    function does not police them, UNLESS the same sentence has a company
    guaranteeing that number ("SLA guaranteed 24-hour response"), which is a
    promise the viewer can hold the seller to. Small money is still caught:
    a $ figure comes back through promise_figures, whose own clause logic
    decides outlay versus promise. Never raises.
    """
    t = str(text or "")
    hits = list(promise_figures(t))
    try:
        low = t.lower()
        try:
            from research_engine import address_spans as _asp
            _addr = _asp(t)
        except Exception:  # noqa: BLE001
            _addr = []
        for _m in _CLAIM_FIG_RE.finditer(t):
            _raw = _re_mod.sub(r"\s+", " ", _m.group(0)).strip()
            # A phone number is an address, not a claim about the world --
            # the same shape read_figures refuses to file as a receipt, so
            # both sides of the join agree. Measured 2026-11-04: with the
            # shelf fixed and this line missing, the draft that quoted
            # GoDaddy's own "(480) 505-8877" off its contact page parked on
            # arithmetic. A true line stopped by a rule written for money is
            # the worse failure of the two.
            if any(_m.start() < _b and _a < _m.end() for _a, _b in _addr):
                continue
            # A price somebody CHARGES is a world-claim whatever its size,
            # so this test runs before the two money exits below (both of
            # which assume promise_figures already judged the figure -- and
            # it never does, because a price is not an income promise).
            # Measured 2026-11-03 on the shipped GoDaddy Arabic run:
            # "Their support ticket costs just $0.20 per request" left the
            # arithmetic tooth reporting "no promise-figures" while no page
            # the research step read ever named $0.20.
            if any(_s in t[max(0, _m.start() - 2):_m.start()]
                   for _s in "$€£") or "$" in _raw:
                if _digits_only(_raw).strip("0.") and _VENDOR_PRICE_RE.search(
                        _clause(low, _m.start(), _m.end())):
                    hits.append(_raw[:24])
                    continue
            # The bar counts the figure the VIEWER hears, so "62 million"
            # is 62000000 here, not 62. Counting only the printed digits
            # let every "N million / N billion" sentence walk untouched
            # out of this tooth while a page about 400 things got stopped
            # (measured 2026-11-03: the GoDaddy hook's "62 million GoDaddy
            # users" reported "no promise-figures" to the arithmetic
            # check — and the run that shipped it was the one parked five
            # times for thinner facts).
            _d = _fig_digits(_raw)
            # A deadline the seller guarantees is a world-claim at any
            # size; see _seller_promise.
            _promised = _seller_promise(low, _m.start(), _m.end())
            if len(_d) < 3 and not _promised:
                continue
            # The unit travels with the figure, so a page offering "7 days"
            # cannot receipt a "7 minutes" reply time.
            if _promised:
                _du = _DURATION_TAIL_RE.match(
                    low[_m.end():_m.end() + 18].lstrip(" \t-–—_/"))
                if _du:
                    _raw = (_raw + " " + _du.group(0)).strip()
            # a unit the viewer controls right after the number is their own
            # spend, not a claim about the world ("wait 24 hours", "3 x 1200"
            # stays a claim). The unit can arrive hyphenated inside a compound
            # adjective -- "write a 150-word description" is the viewer's own
            # typing, and the first version of this test parked it because the
            # hyphen came before the word (run 16, measured 2026-11-03).
            _tail = low[_m.end():_m.end() + 16].lstrip(" \t-–—_/,")
            if (_tail and not _promised
                    and any(_tail.startswith(_u) for _u in _CLAIM_UNITS)):
                continue
            if "$" in _raw:
                continue  # promise_figures already judged this money
            # The match starts on the digit, so the sign sits one step back:
            # "a $1,200 sign" is an outlay the drafter is allowed to state,
            # and promise_figures already decided that with its clause
            # logic. Reading it again here would tax a legitimate cost.
            _pre = t[max(0, _m.start() - 2):_m.start()]
            if any(_s in _pre for _s in "$€£"):
                continue
            hits.append(_raw[:24])
    except Exception:  # noqa: BLE001
        pass
    return [h for h in dict.fromkeys(hits) if h]


_UNIT_ALIAS = {"hrs": "hour", "hr": "hour", "hours": "hour",
               "mins": "minute", "min": "minute", "minutes": "minute",
               "secs": "second", "sec": "second", "seconds": "second",
               "days": "day", "day": "day", "weeks": "week", "week": "week"}


_DUR_PAIR_RE = _re_mod.compile(
    r"(\d[\d.,]*)[\s\-–—./]*(hour|hours|hr|hrs|minute|minutes|min|mins"
    r"|second|seconds|sec|secs|day|days|week|weeks)\b", _re_mod.I)


def _dur_pairs(s: str) -> set:
    """{(digits, unit)} for every duration a string states, with the unit
    singularised and spaced spellings folded in: a page writes "within 24
    hours", the script writes "24-hour", and both mean the same deadline
    (added 2026-11-03 with the seller-promise rule, which polices figures
    the receipt matcher had never been asked to compare)."""
    out = set()
    try:
        for _m in _DUR_PAIR_RE.finditer(str(s or "")):
            _u = _m.group(2).lower()
            out.add((_m.group(1).replace(",", "").rstrip("."),
                     _UNIT_ALIAS.get(_u, _u)))
    except Exception:  # noqa: BLE001
        return set()
    return out


def _is_money_key(fig: str) -> bool:
    """Did this figure get written as money?

    A shelf key keeps the sign the page used ("$145 billion", "US$0.20",
    "Rs 500"), so a dollar claim can only be receipted by a figure that also
    carries a currency mark. Counts and dollars share their digits: measured
    2026-12-17 on run 12's topic shelf, the page that said "over 500 dishes"
    sat there with the same digits as a proof line saying "you will clear $500
    a month" -- the exact lie the credibility tooth exists to kill, which the
    tolerant substring join was about to bless.
    """
    _k = str(fig or "").lower()
    return any(_s in _k for _s in ("$", "€", "£", "₹", "us$", "rs.", "rs "))


def receipt_match(fig: str, receipts) -> bool:
    """Does a source actually say this figure? Tolerant on purpose: the
    research pulls "US$0.20" and the script writes "$0.20", the page says
    "1,000" and the line says "1000". Never raises.
    """
    _f = str(fig or "").strip().lower()
    if not _f:
        return False
    _fd = _fig_digits(_f)
    _fm = bool(_MAG_RE.search(_f))
    _fmoney = _is_money_key(_f)
    try:
        for _r in (receipts or []):
            _rs = str(_r or "").strip().lower()
            if not _rs:
                continue
            # A dollar claim needs a dollar receipt, before any of the
            # tolerance below runs.
            if _fmoney and not _is_money_key(_rs):
                continue
            _rd = _fig_digits(_rs)
            _rm = bool(_MAG_RE.search(_rs))
            # A duration is not interchangeable with the bare digit inside
            # it: the page's "7 days" free trial must not receipt a script's
            # "7 minutes" reply time (measured 2026-11-03 -- attempt 2's
            # invented "usually 5-7 minutes" walked out of this tooth
            # wearing a "7 days" receipt).
            _fc = _dur_pairs(_f)
            _rc = _dur_pairs(_rs)
            if _fc and _rc and not (_fc & _rc):
                continue
            if len(_fd) >= 3 and len(_rd) >= 3 and _fd == _rd:
                return True
            # One side names a magnitude and the other does not, and the
            # expanded digits above already failed to agree: this page is
            # not where that number came from. Without this clause the
            # substring tolerance below let a receipt that says "62" bless
            # a line that says "62 million" (measured 2026-11-03).
            if _fm != _rm:
                continue
            if _f in _rs or _rs in _f:
                return True
            # Same deadline, spelled two ways: the page's "within 24 hours"
            # receipts the script's "24-hour".
            if _dur_pairs(_f) & _dur_pairs(_rs):
                return True
            # The loose "one digit run contains the other" tolerance stays
            # for plain numbers only. Once either side names a magnitude,
            # "62 million" (62000000) used to sit inside "62 thousand"
            # (62000) and a thousand-claim would bless a million-claim —
            # the same direction of error the whole tooth exists to stop.
            if not _fm and not _rm:
                if len(_fd) >= 3 and len(_rd) >= 3 and (_fd in _rd
                                                        or _rd in _fd):
                    return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _is_money_key(fig: str) -> bool:
    """Did the page write this figure as money?

    A shelf key keeps the sign the page used ("$145 billion", "US$0.20",
    "Rs 500"), so a dollar claim can only be receipted by a key that carries a
    currency mark. Counts and dollars share their digits otherwise.
    """
    _k = str(fig or "").lower()
    return any(_s in _k for _s in ("$", "us$", "€", "£", "₹", "rs.", "rs "))


def research_read(topic: str) -> bool:
    """Did the research step actually look, whatever it found?

    An empty receipt set cannot answer that, and the two answers it hides
    need opposite handling: "never searched" means the credibility tooth
    owns the run, while "searched, and the pages carry no numbers" means
    every figure in the script came from the model. Measured live
    2026-11-06 on the plastic-waste run: 4 facts, zero figures among them,
    and a line invented "melt the flakes at 180C". The arithmetic tooth
    parked the script and unreceipted_figures handed the critic an empty
    repair list, because it read the receipts as its only signal and empty
    receipts looked like an unsearched topic. The one number that could
    have been healed before the gate was never offered to the healer.
    Cache-only, like everything here. Never raises.
    """
    try:
        from research_engine import load_cached as _lcQ
        _d = _lcQ(str(topic or "").strip()) or {}
        return bool(_d.get("cached") or _d.get("facts") or _d.get("brief"))
    except Exception:  # noqa: BLE001
        return False


_ATTR_PCT = _re_mod.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|percent\b)")
# A ratio needs two numbers joined by "of" or "in". The numerator may not be the
# tail of a hyphenated designation, and "in" may not be followed by a year: the
# page line "During the launch of STS-27 in 1988" is a mission code and a date,
# and the tooth used to report it as the statistic "27 of 1988".
_ATTR_RATIO_OF = _re_mod.compile(r"(?<![-A-Za-z\d.])(\d[\d,]*)\s+of\s+(\d[\d,]*)\b")
_ATTR_RATIO_IN = _re_mod.compile(
    r"(?<![-A-Za-z\d.])(\d[\d,]*)\s+in\s+(?!1[89]\d\d\b|20\d\d\b)(\d[\d,]*)\b")
_ATTR_YEAR = _re_mod.compile(r"\b(?:1[89]\d\d|20[0-5]\d)\b")
# A figure is the digits, not the digits plus the sentence's full stop. Measured
# 2026-12-16: the page "Its maiden flight was STS-51-J made from October 3 to 7,
# 1985." handed this comparison the token "1985." while the line said "1985", so
# a year the run had read was refused as a year no page said. One tokenizer,
# punctuation-free, on both sides.
_ATTR_DIG = _re_mod.compile(r"\d[\d,]*(?:\.\d+)?")


def _attr_digits(text) -> set:
    """Numbers a page or a line speaks, comma-free and punctuation-free, so
    "1,700" and "1985." compare as the figures they are."""
    return {t.replace(",", "") for t in _ATTR_DIG.findall(str(text or ""))}
# Words that carry no subject, so a receipt sentence matching only these
# has not receipted anything: "78% of the" appears everywhere on the web.
_ATTR_STOP = frozenset("""a an the and or but of to in for on with at by from as is are
was were be been being it its this that these those you your yours we our ours they
their them he she his her who whom which what when where how not no nor so if then
than there here into onto over under up down out off more most some any all each
every per cent percent about after before during within without have has had having
do does did doing will would shall should can could may might must keep keeps
""".split())


def content_words(text) -> set:
    """Words a claim and a receipt can agree on. Four letters minimum, so
    "fee", "sell" and noise cannot bridge two unrelated sentences; the
    Arabic range is kept because an edition credits a source in Arabic."""
    try:
        return {w for w in _re_mod.findall(r"[A-Za-z\u0600-\u06FF]{4,}",
                                      str(text or "").lower())
                if w not in _ATTR_STOP}
    except Exception:  # noqa: BLE001
        return set()


def attribution_bare(script, topic: str) -> list:
    """[(line index, figure, why)] for a statistic the pages never said
    about the thing the line names.

    B39. The arithmetic tooth already asked "did the research ever see this
    number", and that question has no way to fail a lie, because
    `read_figures` hands it a bag of digits with the sentences cut off. So a
    run shipped "set the shipping cost to $0, as shown in eBay's 1965 fee
    guide" on the strength of a Wikipedia line that says "In 1965 Frito-Lay
    merged with The Pepsi-Cola Company" (measured 2026-11-06: that receipt
    printed in the gate as "1 figures receipted (1 read by research)", and
    9 of the 26 finished videos of the day carried a percentage no page of
    theirs ever stated -- "78% of markets have $0 entry fees", "73% of units
    hit $135k/year", "90% of 0.5 mm gold particles").

    The rule: a statistic -- a percentage, a ratio, or a year a line credits
    to a named source -- is receipted only by a research SENTENCE that
    carries the figure AND shares at least one content word with the line
    claiming it. Money and time promises keep their existing digit receipt;
    this function does not police them, so the click rate the owner is
    measuring is untouched except where a line really is inventing a
    statistic. Never raises; empty list when the topic was never researched
    (the credibility tooth owns that run, same as unreceipted_figures).
    """
    out = []
    try:
        from research_engine import read_sentences as _rsA
        _sents = [str(s) for s in (_rsA(str(topic or "").strip()) or [])]
    except Exception:  # noqa: BLE001
        return []
    if not _sents:
        return []
    try:
        for _i, _l in enumerate(script or []):
            try:
                if str((_l or {}).get("section", "")) not in (
                        "hook", "method", "step", "proof"):
                    continue
                _tx = str((_l or {}).get("text", ""))
                if not _tx.strip():
                    continue
                _cw = content_words(_tx)
                _figs = [f"{p}%" for p in dict.fromkeys(_ATTR_PCT.findall(_tx))]
                _figs += [f"{a} of {b}" for a, b
                          in dict.fromkeys(_ATTR_RATIO_OF.findall(_tx))]
                _figs += [f"{a} in {b}" for a, b
                          in dict.fromkeys(_ATTR_RATIO_IN.findall(_tx))]
                _credited = bool(_ATTR_YEAR.search(_tx)) and bool(_cw)
                if _credited:
                    _figs.append(_ATTR_YEAR.search(_tx).group(0))
                for _f in _figs:
                    _dig = _attr_digits(_f)
                    if not _dig:
                        continue
                    _has = [s for s in _sents
                            if _dig <= _attr_digits(s)]
                    if not _has:
                        out.append((_i, _f[:24], "no page said it"))
                    elif not any(content_words(s) & _cw for s in _has):
                        # Quote the page rather than list its words: the
                        # critic that gets this string in its repair queue
                        # can only cut or fix the line if it can see what
                        # the receipt actually said.
                        out.append((_i, _f[:24],
                                    "the page that said it was talking "
                                    'about: "' + _has[0][:56] + '"'))
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        return []
    return out


def unreceipted_figures(script, topic: str, covered=None) -> list:
    """[(line index, figure)] for world-claims no page backs up.

    The critic's repair list and the arithmetic tooth read this, so the
    drafter gets one honest chance to cut the number before the script
    parks. Cache-only (through _research_receipts): a gate never wakes the
    network. Empty list when the topic was never researched -- that run is
    NO_FACTS territory and the credibility tooth already owns it. A topic
    that WAS researched and whose pages named no figure is not that case:
    there the empty shelf means every figure is bare, which is exactly what
    the tooth is about to park on (see research_read).

    Since B39 this list also carries the statistics whose number reached the
    page but not the paragraph (`attribution_bare`), so the drafter is offered
    the invented "78% of markets" for a rewrite instead of just being parked on
    it later, and the arithmetic tooth and this repair list cannot drift into
    two different definitions of evidence again -- which is how a true 1965
    receipted a false eBay citation.
    """
    out = []
    try:
        _ars = _research_receipts(topic)
        if not _ars and not research_read(topic):
            return []
        for _i, _l in enumerate(script or []):
            try:
                if str((_l or {}).get("section", "")) not in (
                        "hook", "method", "step", "proof"):
                    continue
                _tx = str((_l or {}).get("text", ""))
                for _f in claim_figures(_tx):
                    if not receipt_match(str(_f), _ars):
                        out.append((_i, str(_f)[:24]))
            except Exception:  # noqa: BLE001
                continue
        for _i, _f, _why in attribution_bare(script, topic):
            if (_i, _f) not in out:
                out.append((_i, _f))
        if covered:
            out = [(_i, _f) for (_i, _f) in out
                   if not receipt_match(_f, covered)]
    except Exception:  # noqa: BLE001
        return []
    return out


def line_figures_bare(line, topic: str) -> list:
    """Figures in ONE spoken line that no page said, or that a page said
    about something else.

    The flattening guard asks this before it defends a number. It used to
    defend any digit the research had merely printed, which meant it protected
    "eBay's 1965 fee guide" on the strength of a Frito-Lay sentence -- a
    fabricated figure that a rewrite is forbidden to drop is the trash-video
    disease with a bodyguard (measured 2026-11-06). Never raises; a broken
    check returns [] and the line keeps its old protection, which is the safe
    half.
    """
    try:
        _tx = str(line or "")
        _ars = _research_receipts(topic)
        out = [str(_f)[:24] for _f in claim_figures(_tx)
               if not receipt_match(str(_f), _ars)]
        for _i, _f, _why in attribution_bare(
                [{"section": "proof", "text": _tx}], topic):
            if _f not in out:
                out.append(_f)
        return out
    except Exception:  # noqa: BLE001
        return []


def arithmetic_verdict(script, topic: str = "", final_path=None) -> tuple:
    """(ok, detail) for the arithmetic tooth -- ONE implementation.

    Both gates used to carry their own copy of this test, and the copies
    drifted: the post-merge one compared digits against a bag of figures with
    the sentences cut off, which is how a real 1965 receipted a fake eBay fee
    guide (B39). Measured 2026-11-06 on
    Testing_the_Cheeto_x_eBay_side_hustle_20261106_141554: the gate wrote "1
    figures receipted (1 read by research)" and the figure it receipted was
    the year, whose only occurrence on the topic's pages is "In 1965
    Frito-Lay merged with The Pepsi-Cola Company".

    A figure is therefore bare two ways: never said at all (the old digit
    test), or said by a page that was not talking about the thing the line
    names (`attribution_bare`). Never raises.
    """
    try:
        _figs = []
        for _l in (script or []):
            try:
                # Hooks included: an income promise in the hook is the
                # first lie the viewer hears (proven 10/10: shipped hook
                # promised "$500 a month" while method/step/proof were
                # clean). Lab-style hooks ("$500 in 14 days") carry no
                # income word and pass untouched.
                if str((_l or {}).get("section", "")) not in (
                        "hook", "method", "step", "proof"):
                    continue
                for _f in claim_figures(str((_l or {}).get("text", ""))):
                    _figs.append(str(_f).strip()[:40])
            except Exception:  # noqa: BLE001
                continue
        _figs = sorted(set(_figs))
        _moved = {}
        for _i, _f, _why in attribution_bare(script, topic):
            _moved.setdefault(str(_f).strip()[:40], _why)
        if not _figs and not _moved:
            return True, "no promise-figures"
        _covered = set()
        try:
            import json as _jsC2
            import os as _oC2
            _cf = _oC2.path.splitext(str(final_path or ""))[0] + \
                ".claim.json"
            if not _oC2.path.exists(_cf):
                _stemC = _oC2.path.splitext(str(final_path or ""))[0]
                if _stemC.endswith("_final"):
                    _cf = _stemC[:-len("_final")] + ".claim.json"
            if _oC2.path.exists(_cf):
                _cd = _jsC2.loads(open(_cf, encoding="utf-8").read()) or {}
                for _c in (_cd.get("claims", []) or []):
                    try:
                        _covered.add(str((_c or {}).get(
                            "number", "")).strip().lower())
                    except Exception:  # noqa: BLE001
                        continue
        except Exception:  # noqa: BLE001
            pass
        _rs = _research_receipts(topic)
        _covered |= _rs
        _from_rs = sum(1 for _f in _figs if receipt_match(_f, _rs))
        _bare = [_f for _f in _figs if not receipt_match(_f, _covered)]
        _why = "; ".join(f"{_f} ({_moved[_f]})" for _f in sorted(_moved))[:140]
        _all = sorted(set(_bare) | set(_moved))
        if not _all:
            return True, (f"{len(_figs)} figures receipted"
                          + (f" ({_from_rs} read by research)"
                             if _from_rs else ""))
        _clauses = []
        if _bare:
            _clauses.append("unsourced figures (file .claim.json or cut): "
                            + "; ".join(_bare)[:120])
        if _moved:
            _clauses.append(f"attributed wrong: {_why}")
        return False, " | ".join(_clauses)
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def _ar_fold(_s) -> str:
    """Arabic without its vowels or hamza spelling variants, so one word is
    one word whether or not the page wrote tashkeel. The marks are addressed
    by codepoint on purpose: written as literal Arabic marks in a regex range
    they come out reversed on a Windows console and the class deletes letters
    instead of vowels."""
    try:
        import re as _rF
        _t = _rF.sub("[\\u064b-\\u0652\\u0670\\u0640\\u06d6-\\u06ed]", "",
                     str(_s or ""))
        for _a, _b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"),
                       ("ئ", "ي"), ("ؤ", "و"), ("ة", "ه")):
            _t = _t.replace(_a, _b)
        return _t
    except Exception:  # noqa: BLE001
        return str(_s or "")


CAPTION_BUDGET = 120  # letters a single spoken line may carry


def spoken_len(text) -> int:
    """How much mouth a line takes -- letters, not codepoints.

    Tashkeel hangs a mark on nearly every Arabic word, so a line of 60
    letters arrives as 90 codepoints, and the length guards that counted
    `len(text)` were refusing lines perfectly speakable while waving through
    short ones. script_ai's translator learned this on 2026-11-03 and counts
    letters against 120; the Voice agent still counted codepoints against
    110, so a translated edition could pass the validator and immediately be
    reported "lines [3] too long" -- which the run logged, blamed itself for
    ("accepted unspeakable lines") and shipped anyway. One measure, one bar.
    """
    return len(_ar_fold(text))


def overlong_lines(lines, budget: int = CAPTION_BUDGET) -> list:
    """Indexes of the lines a voice cannot say in one breath. Never raises."""
    try:
        out = []
        for _i, _l in enumerate(lines or []):
            _t = _l.get("text", "") if isinstance(_l, dict) else str(_l)
            if spoken_len(_t) > budget:
                out.append(_i)
        return out
    except Exception:  # noqa: BLE001
        return []


# Whole words that belong to one tongue and not the others. Kept disjoint on
# purpose: a word two dialects share tells you nothing about which one airred.
_AR_TONGUE_WORDS = {
    "Egyptian": ["عايز", "عاوز", "ده", "دي", "دول", "اللي", "مش", "دلوقتي",
                 "ازاي", "أوي", "كده", "فيه", "معندناش", "هيعمل", "بيخلص"],
    "Levantine": ["بدك", "شو", "هلق", "بكرا", "هيك", "عنجد", "فيك", "مشان"],
    "Gulf": ["تبغى", "أبغى", "وش", "ايش", "الحين", "مو", "مهو", "وشوو"],
    "MSA": ["هل", "هذا", "هذه", "الذي", "التي", "الذين", "انما", "لذلك",
            "كما", "سوف", "حيث", "بينما"],
}


def _dialect_tooth(texts):
    """(ok, detail): is the Arabic the tongue the machine was told to speak?

    The first version of this check could not answer. Its MSA column was
    هل/هذا/التي plus على/في/من -- three prepositions that stand in almost
    every Arabic sentence, Egyptian included -- so a real Egyptian script
    lit both columns and was parked as "mixed dialects", while a flat MSA
    script lit one column and was praised. It also never asked what the run
    requested, and the Egyptian register is the product: measured 2026-11-03
    on the first Arabic edition, the gate reported "arabic_dialect :: MSA"
    with ok=True and the video shipped in a tongue nobody asked for.

    So: count whole words per tongue, compare them, and require the
    requested register to be the one that actually won. Never raises; if it
    cannot decide it says so, which parks -- an Arabic channel cannot afford
    to guess its own language.
    """
    try:
        import re as _rT
        try:
            from script_ai import _arabic_register as _reg
            _wanted = str(_reg() or "").split(" ")[0]
        except Exception:  # noqa: BLE001
            _wanted = "Egyptian"
        if _wanted == "Modern":  # "Modern Standard Arabic (MSA)"
            _wanted = "MSA"
        if _wanted not in _AR_TONGUE_WORDS:
            _wanted = "Egyptian"
        _counts = {d: 0 for d in _AR_TONGUE_WORDS}
        for _ln in (texts or []):
            _folded = _ar_fold(_ln)
            for _w in _rT.findall("[\\u0621-\\u064a]+", _folded):
                for _d, _set in _AR_TONGUE_WORDS.items():
                    if _w in _set:
                        _counts[_d] += 1
        _mine = _counts.get(_wanted, 0)
        _other = max([(v, k) for k, v in _counts.items()
                      if k != _wanted and k != "MSA"] + [(0, "")])
        _msa = _counts.get("MSA", 0)
        if _wanted == "MSA":
            if _msa or not _mine:
                return True, "MSA as asked"
            return False, "asked for MSA, found colloquial markers"
        if _mine >= 2 and _mine > _msa:
            return True, f"{_wanted} ({_mine} markers)"
        if _other[1] and _other[0] > _mine:
            return False, (f"reads as {_other[1]} ({_other[0]}), owner asked "
                           f"for {_wanted} ({_mine})")
        return False, (f"reads as MSA ({_msa} formal words, {_mine} "
                       f"{_wanted} markers) -- owner asked for {_wanted}")
    except Exception as e:  # noqa: BLE001
        return False, f"dialect tooth cannot decide: {str(e)[:80]}"


def _names_a_read_page(text: str, topic: str) -> str:
    """The label of a page the research step opened for THIS topic, if this
    line names it -- "" when it does not.

    sources_read() hands back the hosts ("www.sharetown.com") and
    read_figures() the URLs behind every money figure, both cache-only. A
    proof that points at one of those is checkable in the strongest sense the
    machine has: the viewer can open the same page. Until 2026-11-04 no tooth
    ever compared a script line to the host list, so "The channel read the
    ShareTown guide that shows this exact process." -- a line naming the exact
    page the research read -- was refused as "proof asserts without number or
    named source", because 'named source' still meant one of the 17 canned
    product names. Never raises.
    """
    try:
        _low = " " + str(text or "").lower() + " "
        _hosts = []
        try:
            from research_engine import sources_read as _srP
            _hosts += [h.strip() for h in
                       str(_srP(topic or "") or "").split(",")]
        except Exception:  # noqa: BLE001
            pass
        try:
            from research_engine import read_figures as _rfP
            from urllib.parse import urlparse as _upP
            _hosts += [str(_upP(str(_u)).netloc)
                       for _u in dict(_rfP(topic or "") or {}).values()]
        except Exception:  # noqa: BLE001
            pass
        for _h in _hosts:
            _h = str(_h or "").strip().lower()
            if _h.startswith("www."):
                _h = _h[4:]
            _parts = [p for p in _h.split(".") if p]
            if len(_parts) < 2:
                continue
            _lab = _parts[-2]
            # A three-letter label is a substring of half the English language;
            # it has no business vouching for a proof line.
            if len(_lab) < 4 or _lab in ("blog", "news", "home", "page",
                                         "store", "wiki", "help"):
                continue
            if _lab in _re_mod.findall(r"[a-z0-9][a-z0-9._-]{2,}", _low):
                return _lab
        return ""
    except Exception:  # noqa: BLE001
        return ""


def proof_credibility(proof_text: str, topic: str = ""):
    """(ok, detail) for a script's proof line.

    A number counts as evidence only when it describes something the viewer
    can check for themselves -- a cost, a duration, a count. An earnings
    figure is a promise, not proof. The old rule was "the line contains any
    digit", which rewarded writing "Paid monthly within 90 days" and
    punished writing the truth in minutes, so the template pool learned to
    invent money. A named source still clears it, because that is citable.

    "Named source" used to mean one of 17 canned product names, so a proof
    line about the actual topic -- "the agent fixed a DNS error that had
    blocked traffic" -- had no way to be believed (8 parks on 2026-11-03
    read "proof asserts without number or named source"). Since the research
    step runs before the draft, the honest source is now the page it read:
    a proof that names a term or figure from that page is checkable, because
    the viewer can open the same URL. Never raises.
    """
    t = str(proof_text or "")
    try:
        from content_gen import KNOWN_ENTITIES as _KE
        _low = t.lower()
        if any(str(_e).lower() in _low for _e in (_KE or [])):
            return True, "proof names a source"
    except Exception:  # noqa: BLE001
        pass
    try:
        _claims = list(promise_figures(t))
    except Exception:  # noqa: BLE001
        _claims = []
    if _claims:
        # The join research_engine built for exactly this and this tooth
        # never read. read_figures() returns {figure: url} for every money
        # figure the machine pulled off a page it visited for THIS topic --
        # cache-only, so an unresearched topic contributes nothing and the
        # park still lands. Proven on the 2026-11-04 thrift run: the proof
        # line "a $20 thrift dresser flips to a $250 piece" was parked as an
        # unsourced promise while both numbers sat on the shelf with the
        # blog's URL beside them. The arithmetic tooth already accepts that
        # shelf; credibility demanded a name from a 17-item list instead.
        # An invented figure is still refused -- it is simply not on the
        # page.
        _figs = {}
        try:
            from research_engine import read_figures as _rfC
            _figs = dict(_rfC(topic or "") or {})
        except Exception:  # noqa: BLE001
            _figs = {}
        if _figs:
            # The same join the arithmetic tooth uses, not a second copy of it.
            # This tooth compared the claim to the shelf key with a literal
            # string test, so the page that wrote "US$0.20" could not receipt
            # the line that said "$0.20", and "145,000,000,000" could not
            # receipt "$145 billion" -- both parked as invented money while
            # sitting on the shelf with their URL beside them (measured
            # 2026-12-17, run 12). `receipt_match` is tolerant on purpose and
            # refuses the opposite error: a receipt naming "62" still cannot
            # bless a line saying "62 million".
            #
            # Tolerance has one boundary this join needs and the plain
            # arithmetic list does not: `read_figures` is a bag of EVERY figure
            # the pages printed, so a count can sit next to a price. That is
            # held inside `receipt_match`, which now refuses to let a
            # non-money key receipt a dollar claim.
            _backed, _bare = [], []
            for _c in _claims:
                _url = ""
                for _k, _v in _figs.items():
                    if receipt_match(str(_c), [_k]):
                        _url = _v
                        break
                if _url:
                    _backed.append((_c, _url))
                else:
                    _bare.append(_c)
            if _backed and not _bare:
                return True, (f"proof quotes the page it read "
                              f"({_backed[0][0]} <- "
                              f"{str(_backed[0][1])[:52]})")
            if _backed:
                return False, ("proof promises pay the page never showed: "
                               + "; ".join(_bare))[:150]
        return False, ("proof promises pay without a source: "
                       + "; ".join(_claims))[:150]
    try:
        if _re_mod.search(r"[\d$%]", t):
            return True, "proof carries checkable quantity"
    except Exception:  # noqa: BLE001
        pass
    try:
        _low = t.lower()
        if _QUOTED_LABEL_RE.search(t):
            return True, "proof quotes a real label"
        from research_engine import read_terms
        _tr = read_terms(topic or "") if topic else set()
        _hit = line_names_a_term(_low, _tr)
        if _hit:
            return True, (f"proof names what the research read "
                          f"({_hit})")
        _lab = _names_a_read_page(t, topic or "")
        if _lab:
            return True, f"proof names the page it read ({_lab})"
    except Exception:  # noqa: BLE001
        pass
    return False, "proof asserts without number or named source"


_QUOTED_LABEL_RE = _re_mod.compile(
    r"['\"\u2018\u201c\u00ab]([^'\"\u2019\u201d\u00bb]{2,40})['\"\u2019\u201d\u00bb]")

# A named thing a line can be believed for, in either script this channel
# speaks. The Latin half is the pattern that has always been here; the Arabic
# half is a run of Arabic script, which no Latin class can ever match.
_NAMEABLE_RE = _re_mod.compile(
    r"[a-z0-9][a-z0-9._&+-]{2,}|[\u0600-\u06FF]{3,}")


def _nameable_tokens(text):
    """Tokens from a line that could name something a viewer can go check."""
    out = []
    for _w in _NAMEABLE_RE.findall(str(text or "").lower()):
        out.append(_w)
        _f = _ar_fold(_w)
        if _f != _w:
            out.append(_f)
    return out


def line_names_a_term(text, terms):
    """The first researched term this line names, or "".

    Measured 2026-12-15: `proof_credibility` and `concrete_lines` matched a
    line's tokens against the research terms with a Latin-only pattern, so an
    Arabic draft could only ever be believed by carrying a number. That is the
    inverted reward this file already names once (parked for honest procedure,
    credited for stuffed digits) standing on the other script: the same sentence
    that earns credit in English -- "open the invoice register and read the
    serial" -- is refused in Arabic unless it also names a digit. Folding both
    sides with _ar_fold keeps one Arabic word one word, vowels or not. Adding
    this grants Arabic what Latin already had; no Latin line changes verdict."""
    try:
        if not terms:
            return ""
        _fold = set()
        for _t in terms:
            _s = str(_t or "").strip().lower()
            if _s:
                _fold.add(_s)
                _fold.add(_ar_fold(_s))
        for _w in _nameable_tokens(text):
            if _w in _fold:
                return _w
    except Exception:  # noqa: BLE001
        return ""
    return ""


def concrete_lines(texts, topic=""):
    """How many script lines point at something a viewer can go check.

    teach_floor's fallback used content_gen.specificity_scores, which only
    credits digits, units and number-words. Read across the 68 parked runs
    on 2026-11-03: action_floor was the single biggest killer (26 parks)
    and its details said "teach 8/8, concrete 5/8", "teach 7/8,
    concrete 5/8" -- the draft taught every step and died because a step
    like "submit the ticket and note the ID" carries no number. That is
    the exact inverted reward the critic rewrite of 2026-10-31 removed from
    the top of teach_floor and left standing in its fallback: buy the tooth
    with stuffed digits, get parked for honest procedure.

    A line counts when it carries a number (unchanged), a label quoted off
    a screen, a product the channel is allowed to name, or a term the
    research step read for THIS topic. That last route is the new law
    talking: an unresearched topic contributes no terms, so it still has to
    bring numbers or quotes. The anti-slogan property is unchanged -- the
    teach half of the floor is what rejects "trust the process", and it
    still applies. Never raises.
    """
    rows = [str(t or "") for t in (texts or [])]
    try:
        from content_gen import specificity_scores as _spe
        _nums = _spe([{"text": _t} for _t in rows]) or []
    except Exception:  # noqa: BLE001
        _nums = []
    _terms = set()
    try:
        from research_engine import read_terms
        _terms = read_terms(topic or "") or set()
    except Exception:  # noqa: BLE001
        _terms = set()
    try:
        from content_gen import KNOWN_ENTITIES as _KE
        _prod = {str(_k).lower() for _k in (_KE or set()) if len(str(_k)) >= 4}
    except Exception:  # noqa: BLE001
        _prod = set()
    _n = 0
    for _i, _t in enumerate(rows):
        _low = _t.lower()
        _hit = False
        try:
            if float((_nums[_i] if _i < len(_nums) else 0) or 0) >= 1:
                _hit = True
        except Exception:  # noqa: BLE001
            pass
        if not _hit and _QUOTED_LABEL_RE.search(_t):
            _hit = True
        if not _hit and any(_p in _low for _p in _prod):
            _hit = True
        if not _hit and _terms and line_names_a_term(_low, _terms):
            _hit = True
        if _hit:
            _n += 1
    return _n


def teach_floor(script, texts, topic="", niche=""):
    """(ok, detail) for action_floor -- one rule, both gates call it.

    The old floor counted digits: "concrete" meant the line carried a
    number, so a script could only pass by stuffing figures into it, and
    the honest ones got parked for it. Measured live 2026-10-31: a real
    furniture-flipping draft ("dovetail joints", "120 grit", "mineral
    spirits", "matte black paint") scored concrete 3/8 and FAILED, while
    the mad-libs templates that say nothing about the topic scored 7/8 and
    PASSED. The gate had an inverted reward.

    So when the critic (script_ai.audit_script) has actually read the draft
    and left a 1-5 teach score on each line, that judgement decides: at
    least 4 lines must score 4+ ("teaches one doable move with a real tool,
    time or number"). A slogan with a number in it scores 1 there, so this
    cannot be bought with digits. With no critic scores (offline, template
    run) the numeric floor still applies, and since 2026-11-03 its concrete
    half counts any checkable specific -- number, quoted label, named
    product or a term the research read -- not digits alone.

    Since 2026-12-16 the floor is grammar-aware: for a story it cannot ask for
    a doable step, because a story has no steps. The grammar is the writer's
    (content_gen.script_grammar), so a Tech run whose headline only reports is
    judged the same way it was written. See the branch.
    Never raises.
    """
    try:
        from content_gen import ContentGenerator as _CG
        from content_gen import script_grammar as _sgF
        _grammar = _sgF(topic or "", niche or "")
        # Story abstention belongs to the LANE, not the headline. A biography
        # filed in the Finance lane does not get to dodge the teaching floor by
        # reading like a story: the lane is the promise the owner chose
        # (pinned by test_honest_voice: "the same lines still fail a money
        # lane"). The grammar still decides the report branch below, because a
        # launch has no step for anyone to perform whatever the lane says.
        _story = str(niche or "").strip().lower() in _CG.STORY_LANES
    except Exception:  # noqa: BLE001
        _grammar = "action"
        _story = False
    if _grammar == "news":
        # A launch report is not a tutorial either. "NVIDIA unveils its most
        # affordable tiny AI supercomputer" has no step the viewer performs
        # tonight, so the teaching bar cannot be the one that decides it; the
        # line still has to carry a checkable specific (a price, a figure, a
        # quoted label from the post) or the report is an adjective pile.
        _nc = concrete_lines(texts, topic)
        return (_nc >= 6,
                f"report grammar: {_nc}/8 lines carry a checkable specific "
                f"(need 6; a launch has no step to perform)")
    if _story:
        # A scary story is not a tutorial. This floor asks whether an unknown
        # human could do step one blind from these lines, which is the right
        # bar for money and how-to and the wrong one for the lanes the owner
        # opened the channel to (sports, people, animals, history, films):
        # nothing in a story is a step to do. The line still has to carry a
        # thing a viewer could check -- a name, a place, a number, a quoted
        # word -- so the lane keeps teeth and stops being parked for a crime
        # it was never accused of. Measured 2026-12-16 on the swing run: the
        # critic stamped the eight story lines teach 1-2 and the gate wrote
        # "action_floor: critic taught 0/7 teaching lines at 4+" -- true of a
        # horror story in exactly the way it is true of a bedtime.
        _nc = concrete_lines(texts, topic)
        # Reported, not required -- measured 2026-12-16 on the two story runs
        # that shipped: the swing scored 5 concrete lines and one of them was
        # "Save this story to check your own backyard tonight", the CTA, plus two
        # homework lines ("Find a large oak tree ... watch it for 30 seconds at
        # dusk"). Digits and instructions both read as checkable to the count
        # above, which is why the number says nothing about whether the video
        # showed a scene. The beat count next to it does, and the repair lane can
        # read the difference off the receipt without a new threshold being
        # invented on the spot.
        try:
            from content_gen import story_beat_shows as _sbsF
            _nb = sum(1 for _x in (texts or []) if _sbsF(str(_x), topic))
        except Exception:  # noqa: BLE001
            _nb = -1
        _nc_cta = sum(1 for _i, _l in enumerate(script or [])
                      if isinstance(_l, dict)
                      and str(_l.get("section", "")).lower() == "cta"
                      and concrete_lines([str(_l.get("text") or "")], topic))
        return (_nc >= 6,
                f"story lane: {_nc}/8 lines carry something checkable "
                f"(need 6; {_nc_cta} of them is the cta ask), "
                f"{_nb}/8 of them are scenes a viewer could have seen")
    try:
        _ts = []
        _stamped = 0
        for _l in (script or []):
            try:
                if isinstance(_l, dict) and _l.get("teach") is not None:
                    _stamped += 1
                    # The CTA asks for the follow; it is not meant to teach
                    # a technique, so its 1-2 is the slot doing its job.
                    # Counting it made the report read "taught 3/8" when the
                    # video had 7 teachable lines. The bar stays an absolute
                    # four lines at 4+, so excluding it buys nothing.
                    if str(_l.get("section", "")).lower() == "cta":
                        continue
                    _ts.append(max(1, min(5, int(_l["teach"]))))
            except Exception:  # noqa: BLE001
                continue
        if _stamped >= 6 and _ts:
            _strong = sum(1 for _x in _ts if _x >= 4)
            return (_strong >= 4,
                    f"critic taught {_strong}/{len(_ts)} teaching lines "
                    f"at 4+ (scores {_ts})")
        from content_gen import action_scores as _act
        _rows = [{"text": str(t or ""), "section": "step"}
                 for t in (texts or [])]
        _nt = sum(1 for _x in (_act(_rows) or []) if float(_x or 0) >= 1)
        _nc = concrete_lines(texts, topic)
        return (_nt >= 6 and _nc >= 6,
                f"teach {_nt}/8, concrete {_nc}/8 (need 6 and 6)")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


_STORY_ERRAND_RX = _re_mod.compile(
    r"(?:^\s*(?:find|check|watch|try|note|count|measure|visit|mark|record|"
    r"write down|keep (?:a|an|track)|look for|save this|comment|subscribe|"
    r"follow for|share this|drop a|next time|observe|observation|"
    r"listen (?:for|to)|pay attention|keep an eye|keep track|screenshot|"
    r"pause (?:this|here)|rewatch|rewind|stick around|go looking|"
    r"take note|notice (?:how|whether|what))\b"
    r"|\b(?:you should|you can (?:try|watch|check|save|comment)"
    r"|you need to|in the comments|let me know|tell me (?:in|below)))",
    _re_mod.I)

#: The half of a call to action that stops being about the channel. A CTA may
#: say "save this"; it may not put the viewer in a yard at dusk. Measured
#: 2026-12-16 on the shipped public short TVzZoRBNY9Q, whose CTA was "Save this
#: story to check your own backyard tonight".
_CTA_REALWORLD_RX = _re_mod.compile(
    r"\b(?:your own\b|in your (?:backyard|house|home|yard|town|street|car|"
    r"kitchen|room)|go (?:outside|look|check|try|walk)|tonight|at dusk|"
    r"at night|after dark|try this|do this (?:at|in|tonight)|look for|"
    r"stay up|head out|walk (?:outside|out)|outdoors?|in the wild|"
    r"next time you(?:'|’)?re|when you(?:'|’)?re (?:out|near|at|walking|hiking)|"
    r"on your next (?:walk|drive|trip|hike)|spot (?:one|it|them) yourself)",
    _re_mod.I)


def story_homework_floor(script, texts=None, niche="", topic=""):
    """(ok, detail) for story_homework -- a story that sends the viewer out on
    an errand is a course upsell wearing a story.

    Measured 2026-12-16 on the swing run (output/Scary_Story_About_The_Swing_
    20261216_075644_cuts.json): two of its eight beats were tasks -- "Find a
    large oak tree with a swing and watch it for 30 seconds at dusk", "Check
    the child's outfit" -- because the writer's rule 1 demands a specific and
    its rule 2c calls the viewer's own move a step. Nothing in the gate named
    that, so the short shipped as a haunted tutorial.

    Descriptive grammar only (content_gen.script_grammar): a story lane, and a
    doing lane whose headline only reports. On a how-to the same sentence is the
    whole point of the video, so the tooth abstains rather than pretending to
    judge. Checked against the machine's own 28 story hooks, methods and
    beat-closers: none of them fire. Never pass on a dark run.
    """
    try:
        from content_gen import ContentGenerator as _CGh
        from content_gen import script_grammar as _sgH
        # The errand test belongs to the LANE, exactly like the teaching floor's
        # abstention: a Finance script is never a "haunted tutorial", and a
        # report about a product is allowed to tell the viewer to compare it
        # before buying (the news echo pool says exactly that). Pinned by
        # test_honest_voice: "and a money script never trips it".
        if (str(niche or "").strip().lower() not in _CGh.STORY_LANES
                or _sgH(topic or "", niche or "") == "action"):
            return True, "action grammar: the errand test does not apply"
        _rows = list(script or [])
        if texts is None:
            texts = [str(_r.get("text", "") if isinstance(_r, dict) else _r)
                     for _r in _rows]
        _bad = []
        for _i, _t in enumerate(texts or []):
            _sec = ""
            try:
                if isinstance(_rows[_i], dict):
                    _sec = str(_rows[_i].get("section", "")).lower()
            except Exception:  # noqa: BLE001
                _sec = ""
            _s = str(_t or "")
            if _sec == "cta":
                # The call to action is allowed to ask for a channel move
                # (save, subscribe, comment). It is not allowed to send a
                # person outside. Measured 2026-12-16 on the shipped swing
                # short: its CTA was "Save this story to check your own
                # backyard tonight" -- the errand wearing the one hat the
                # tooth had agreed not to look at.
                if _CTA_REALWORLD_RX.search(_s):
                    _bad.append(f"cta {_i + 1} \"{_s.strip()[:44]}\"")
                continue
            if _s.strip() and _STORY_ERRAND_RX.search(_s):
                _bad.append(f"beat {_i + 1} \"{_s.strip()[:44]}\"")
        if _bad:
            return False, ("the story gives the viewer a task: "
                           + "; ".join(_bad[:2]))
        _live = len([x for x in (texts or []) if str(x or "").strip()])
        if not _live:
            # Nothing to read is not a clean story. The other teeth would
            # fail on an empty script too; this one refuses to vote ok.
            return False, "no beats on a story lane: nothing to judge"
        return True, f"{_live} beats, none of them the viewer's errand"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def fiction_label_floor(script, texts=None, topic=""):
    """(ok, detail) for fiction_label -- a story read off a fiction page has to
    say it was written by somebody.

    Measured 2026-12-16 on the public short TVzZoRBNY9Q ("Why the Swing Stops
    Moving"): its shelf held creepypasta.com and storymirror.com and nothing
    else, the short was cut, titled and tagged as an event, and the owner
    watched an invented ghost story arrive on his channel as reportage. Every
    truth tooth passed it, because every truth tooth asks "does the page say
    this?" and a story page says whatever its author wrote. This tooth asks the
    one question the others cannot: does the viewer get told, in the words
    being spoken, that this was made up?

    Judges the spoken copy only. Genre words in the tags do not count --
    research_engine.FICTION_LABEL_RX says which sentences do. Abstains (ok)
    when the shelf holds no fiction host, so a biography or a product report
    is never policed for being untrue to a page it did not read.
    """
    try:
        from research_engine import (FICTION_LABEL_RX, fiction_hosts,
                                     load_cached)
        _hosts = fiction_hosts(load_cached(topic or "") or {})
        if not _hosts:
            return True, "no fiction page on this shelf"
        _rows = list(script or [])
        if texts is None:
            texts = [str(_r.get("text", "") if isinstance(_r, dict) else _r)
                     for _r in _rows]
        _said = [str(t or "") for t in (texts or []) if str(t or "").strip()]
        for _t in _said:
            _m = FICTION_LABEL_RX.search(_t)
            if _m:
                return True, (f"named its origin ({_m.group(0)[:18]!r}) against "
                              f"{'/'.join(_hosts)[:60]}")
        return False, (f"aired as an event, read from "
                       f"{'/'.join(_hosts)[:70]}: no spoken line says "
                       f"somebody wrote it")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


#: Outlets whose business is reprinting a story somebody else saw, and the
#: kinds of page a claim can be trusted to. Measured 2026-12-16 across this
#: machine's 108 research caches: 214 read pages are wikipedia / .gov / .edu /
#: Britannica-BBC class, 10 are content farms, and one whole shelf -- "man
#: visits scary inbred family" -- had no authority page in it at all.
_FARM_HOST_RX = _re_mod.compile(
    r"^(?:.*\.)?(?:vt\.co|ladbible\.com|buzzfeed\.com|boredpanda\.com|"
    r"oddcentral\.com|unilad\.com|nypost\.com|dailymail\.co\.uk|"
    r"mirror\.co\.uk|timesofindia\.indiatimes\.com|ndtv\.com|aol\.com)$",
    _re_mod.I)
_AUTHORITY_HOSTS = ("wikipedia.org", "wikimedia.org", "britannica.com",
                    "bbc.com", "bbc.co.uk", "reuters.com", "apnews.com",
                    "nature.com", "smithsonianmag.com", "nytimes.com",
                    "theguardian.com")


def _authority_host(host: str) -> bool:
    """True for a page that can be treated as a witness: an official, academic
    or wire/government domain, or a named reference outlet. Deliberately
    narrow -- .com is not an authority, and neither is a site that only hosts
    other people's interviews."""
    h = str(host or "").strip().lower()
    # A caller that hands this a whole URL gets the host out of it, never a
    # suffix match on somebody's path: "evil.com/x.gov" is not a witness.
    h = h.split("://", 1)[-1].split("/", 1)[0].split("?", 1)[0]
    if h.startswith("www."):
        h = h[4:]
    if not h:
        return False
    if h.endswith(".gov") or h.endswith(".edu") or h.endswith(".gov.uk"):
        return True
    return any(h == a or h.endswith("." + a) for a in _AUTHORITY_HOSTS)


#: Sentences a shelf is only good for if the shelf watched them happen: what a
#: person saw, what came out of the dark, who died. A product spec sheet cannot
#: trip this, which is why the tooth stays quiet on the ordinary shelves.
_SPECTACULAR_RX = _re_mod.compile(
    r"\b(?:saw|seen|eyewitness|witnessed|ghost|apparition|demonic|possessed|"
    r"terror|horrific|vanished|disappeared|creature|monster|eyeball|"
    r"murdered|strangled|body|bodies|poltergeist|haunted|paranormal)\b",
    _re_mod.I)

#: A closing invitation to the viewer is not a claim about the world, so there is
#: no page that could vouch for it. Measured 2026-12-17: an Auto draft parked on
#: `spectacular claim, no authority page: beat 8 "Comment the worst sign you've
#: seen from "` -- "seen" is a spectacular word and the shelf holding the line was
#: psychologytoday/rodsshop, so the tooth demanded a witness page for the
#: audience's own memory. Narrow exemption: the line opens as an ask, speaks to
#: "you", and reports nobody else. "He saw a shape in the dark", "Reisman reported
#: an eyeball" and "witnesses said" still meet the test.
_ASK_RX = _re_mod.compile(
    r"^(?:comment|comments?|tell|share|drop|type|write|let\s+me\s+know|what|"
    r"which|who|when|have\s+you|did\s+you|ever|anyone)\b", _re_mod.I)
_YOU_RX = _re_mod.compile(r"\b(?:you|your|yours|you're|you've|you'll|you'd)\b",
                          _re_mod.I)
_OTHER_WITNESS_RX = _re_mod.compile(
    r"\b(?:he|she|they|someone|somebody|nobody|everybody|witness|witnesses|"
    r"reported?|said|claims?|claimed|according\s+to|told)\b", _re_mod.I)


def _viewer_prompt(line):
    """True when the line only asks the audience what it saw."""
    _s = str(line or "").strip()
    return bool(_ASK_RX.match(_s)) and bool(_YOU_RX.search(_s)) \
        and not _OTHER_WITNESS_RX.search(_s)


def source_authority_floor(script, texts=None, topic="", niche=""):
    """(ok, detail) for source_authority -- spectacular claims with no
    qualified page behind them.

    The twin of fiction_label. That tooth asks whether the page invented the
    prose on purpose; this one asks whether the page that holds THIS sentence
    could have witnessed it. Measured 2026-12-16: the Garrett Reisman short went
    PUBLIC on a receipt that named wikipedia, nasa.gov and a university history
    page for the astronaut, while the one sentence nobody could repeat -- "That
    flashlight beam revealed a huge eyeball in front" -- was cited to vt.co, and
    the closing "Reisman reported that eyeball was the size of a saucer" to
    ladbible.com. A shelf can be respectable overall and still be holding the
    only page for the claim that matters, so the judgement runs line by line
    where the draft carries its citations (storyboard rows have source_id per
    line) and falls back to the whole shelf where it does not.

    Only spectacular copy is judged: what a person saw, what came out of the
    dark, who died. A graphics-card report cannot trip it, which is why this
    tooth is silent on 106 of the machine's 108 shelves.
    """
    try:
        from urllib.parse import urlsplit
        from research_engine import evidence_sources, load_cached
        _res = load_cached(topic or "") or {}
        _by_id, _hosts = {}, []
        for _s in (evidence_sources(_res) or []):
            _h = (urlsplit(str(_s.get("url") or "")).hostname or "").lower()
            _h = _h[4:] if _h.startswith("www.") else _h
            _by_id[str(_s.get("id") or "")] = _h
            if _h:
                _hosts.append(_h)
        if not _hosts:
            return True, "no shelf to grade"
        _rows = list(script or [])
        if texts is None:
            texts = [str(_r.get("text", "") if isinstance(_r, dict) else _r)
                     for _r in _rows]

        def _grade(_line):
            """(farm_only, cited) for one row: are all its receipts farms?"""
            _cited = []
            try:
                for _ref in (_line.get("support") or []):
                    _h = _by_id.get(str(_ref.get("source_id") or ""))
                    if _h:
                        _cited.append(_h)
            except Exception:  # noqa: BLE001
                _cited = []
            _pool = _cited or _hosts
            if any(_authority_host(h) for h in _pool):
                return False, _pool
            return bool([h for h in _pool if _FARM_HOST_RX.match(h)]
                        or not _cited), _pool

        _bad = []
        _asks = []
        for _i, _t in enumerate(texts or []):
            _s = str(_t or "")
            if not _s.strip() or not _SPECTACULAR_RX.search(_s):
                continue
            if _viewer_prompt(_s):
                # Named in the detail so an owner reading the card can see the
                # tooth skipped this line on purpose, and why.
                _asks.append(_i + 1)
                continue
            _line = _rows[_i] if isinstance(_rows[_i], dict) else {}
            _farm, _pool = _grade(_line)
            if _farm:
                _bad.append(f"beat {_i + 1} \"{_s.strip()[:40]}\" "
                            f"({'/'.join(sorted(set(_pool)))[:38]})")
        if _bad:
            return False, ("spectacular claim, no authority page: "
                           + "; ".join(_bad[:2])[:150])
        if _asks:
            return True, ("viewer prompts asked no page for themselves "
                          f"(beats {_asks})")
        if any(_authority_host(h) for h in _hosts):
            return True, "an authority page is on this shelf"
        if not any(_FARM_HOST_RX.match(h) for h in _hosts):
            return True, f"no content farm here ({len(_hosts)} pages)"
        return True, ("nothing spectacular claimed on "
                      + "/".join(sorted(set(_hosts)))[:44])
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def reasoning_leak_floor(script, texts=None):
    """(ok, detail) for reasoning_leak -- one rule, both gates call it.

    The last wall for B36. Measured 2026-11-06 on the 14 videos clicked that
    day: 4 of them spoke the brain's own deliberation to the viewer --
    "Step 1: Hmm, the user is asking for 4 short concrete beginner steps for
    organizing garages specifically for finance", "Maybe it's a typo?",
    "*Checks my knowledge". Nothing in the machine looked for that shape, so
    the lines passed every taste tooth, scored a coverage 8/8 (a leaked line
    still names the subject) and reached the voice.

    This is not a style judgement: a line about the model's task cannot be
    repaired by making it punchier, it has to be replaced. It is also the
    only leak guard that still stands when the writer changes, so it stays
    cheap and it never asks a brain. Never raises.
    """
    try:
        from content_gen import reasoning_leak as _rl
        _bad = []
        for _i, _l in enumerate(list(script or [])):
            _t = str(_l.get("text", "") if isinstance(_l, dict) else _l)
            _m = _rl(_t)
            if _m:
                _bad.append(f"[{_i}] says '{_m}'")
        if _bad:
            return (False, "the draft is the brain thinking out loud, not a "
                    "line: " + ", ".join(_bad[:4]))
        return True, "no line is the model's own deliberation"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def source_echo_floor(script, texts=None):
    """(ok, detail) for source_echo -- one rule, both gates call it.

    Measured 2026-12-17 on the bytes that aired: the water-bottle script's line
    1 was "This YouTube short runs 552.1 seconds covering startup plans." The
    machine had watched that film (1,113 spoken words, 552s) and wrote its
    runtime into the narration instead of anything about the subject. Coverage
    scored the line, the entity alarm found nothing false in it, the evidence
    seal had a page for the number, and the gate passed the file. A line whose
    subject is the source is not weak writing; it is a note from the workshop.
    Against 1,053 persisted lines from this machine's own runs the pattern flags
    that one line, and it stays off the lines a business channel says about its
    industry -- "the video editor charges 40 dollars an hour", "the film
    industry pays extras 180 dollars a day", "this clip shows the exact weld a
    factory would charge for". Never raises.
    """
    try:
        from content_gen import source_echo_lines as _se
        _bad = list(_se(script or []))
        if texts:
            _bad += [b for b in _se(list(texts))
                     if b[2] not in {x[2] for x in _bad}]
        if _bad:
            return (False, "the draft is describing the film it read, not the "
                    "thing the viewer came for: "
                    + ", ".join(f"[{i}] {m!r}" for i, _t, m in _bad[:3]))
        return True, "no line is about the source video"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


# The channel has no life. Nobody here sanded a couch, opened a store or
# waited on a support chat, yet every shipped video before 2026-11-03 was
# written in the voice of the guy who did -- because the draft prompt told
# the model that first-person past tense was the measured winner
# ("I refinished a $15 sofa in 90 minutes"). That is the single line that
# made the archive unreadable: not weak writing, a fabricated biography.
# The only first person this channel truly owns is READING: the search step
# really did open those pages, so "I checked GoDaddy's support page" is a
# report, and "I set up 24/7 support in 3 days" is a lie.
_PERSON_RE = _re_mod.compile(
    r"\b(I|my|me|we|our|ours|mine)\b")
# Guilt by grammar: a past-tense work verb anywhere in a line that already
# carries this channel's pronoun. Reading verbs are deliberately absent --
# they are the allowed ones.
_LIVED_RE = _re_mod.compile(
    r"\b(set\s?up|setup|built|made|did|done|turned|flipped|refinished|"
    r"sanded|painted|stained|sold|bought|purchased|earned|started|launched|"
    r"tested|tried|used|paid|fixed|repaired|waited|opened|created|listed|"
    r"shipped|hit|reached|quit|saved|grew|scaled|installed|wired|rented|"
    r"got|gave|ran|took|spent|finished|walked|talked|called|messaged|"
    r"asked|applied|signed|joined|ordered|sent|posted|published)\b",
    _re_mod.I)
# 2026-11-03: the first pass had only past forms, so the shipped template
# bank -- "I call it the Two-Hour Hustle", "I lost eighteen kilos", "I eat
# like royalty on forty bucks a week" -- walked past this tooth into renders.
# The present tense is here now, but ONLY in adjacency to the pronoun, and
# that is not a style choice: the flat list I tried first also flagged
# "Comment BUILD and it's yours" and "the $0 start I would use", because a
# bare verb standing anywhere in a sentence is a noun, an instruction to the
# viewer, or part of an offer. "I" four words ahead of "call" is a
# biography; "BUILD" inside a comment-the-keyword CTA is a keyword.
# Adjacency is the whole difference between a lie and a line of sales copy.
# "open/go/come/take" stay out on purpose: "I open the pricing page" and "I
# take you through it" are reports and narration, not a biography, and a
# tooth that parks honest videos is worse than one that misses a lie.
_LIVED_ADJACENT_RE = _re_mod.compile(
    r"\b(I|we)\b[^.!?\n]{0,22}?\b("
    r"build|builds|make|makes|do|does|sell|sells|buy|buys|earn|earns|"
    r"start|starts|launch|launches|test|tests|try|tries|use|uses|"
    r"pay|pays|fix|fixes|repair|repairs|wait|waits|list|lists|create|creates|"
    r"ship|ships|reach|reaches|quit|quits|save|saves|grow|grows|scale|scales|"
    r"install|installs|wire|wires|rent|rents|get|gets|give|gives|run|runs|"
    r"spend|spends|hit|hits|finish|finishes|walk|walks|talk|talks|"
    r"call|calls|message|messages|ask|asks|apply|applies|sign|signs|"
    r"join|joins|order|orders|send|sends|post|posts|publish|publishes|"
    r"close|closes|flip|flips|turn|turns|refinish|refinishes|"
    r"sand|sands|paint|paints|stain|stains|cook|cooks|prep|preps|prepped|"
    r"went|lose|loses|lost|stop|stops|stopped|eat|eats|ate|"
    r"sleep|sleeps|slept)\b", _re_mod.I)
_READ_RE = _re_mod.compile(
    r"\b(read|reads|reading|checked|checks|check|compar(?:e|ed|es)|"
    r"found|finds|noted|notices?d?|confirm(?:s|ed)?|verif(?:y|ied|ies)|"
    r"looked|looks|pulled|pulls|saw|seen|"
    r"went through|browsed|searched)\b", _re_mod.I)
# An offer about tomorrow is not a claim about yesterday. "Want my call
# script? Comment CLOSE and I'll DM it" is the CTA doing its job; the lie
# this tooth hunts is always a fact about a life already lived. "I would
# start this with $0" is a hypothetical about the viewer, not a diary.
_FUTURE_RE = _re_mod.compile(r"\b(I'?ll|we'?ll|I will|we will|I would|"
                             r"we would|I'd|we'd)\b"
                             r".{0,44}", _re_mod.I)


# The one place a title gets rewritten instead of killed. "I Tried 5 Side
# Hustles In 1 Year" is the channel's own best title SHAPE -- a number and a
# deadline -- and the shape is not the problem. The "I" is: this channel has
# no five side hustles it personally tried, so the title is a biography it
# does not have. Drop the claimant, keep the claim, and the same words read
# as an offer to the viewer -- which is exactly what the video delivers.
# The result goes back through checks_first_person: nothing this function
# returns is trusted to be honest, it is required to pass.
_TITLE_CLAIM_RE = _re_mod.compile(
    r"^\s*(How|Why|When)?\s*(?:I|We)\s+"
    r"(?:'ll\s+)?(?:have\s+|had\s+|never\s+)?"
    r"(tested\s+out|tried|tested|used|built|made|earn(?:ed|s)?|start(?:ed|s)?"
    r"|flipp(?:ed|s)|did|ran|got|sav(?:ed|es)|turn(?:ed|s)|quit|los(?:t|es)"
    r"|went|spent|fix(?:ed|es)|flip(?:ped|s)?)\s+", _re_mod.I)
# Past tense has to become an instruction, not disappear: "How I Made $500"
# is "How To Make $500", not "How To $500".
_TITLE_VERB_BASE = {
    "tested out": "test", "tried": "try", "tested": "test", "used": "use",
    "built": "build", "made": "make", "earned": "earn", "earns": "earn",
    "started": "start", "starts": "start", "flipped": "flip",
    "flips": "flip", "did": "do", "ran": "run", "got": "get",
    "saved": "save", "saves": "save", "turned": "turn", "turns": "turn",
    "quit": "quit", "lost": "lose", "loses": "lose", "went": "go",
    "spent": "spend", "fixed": "fix", "fixes": "fix", "flip": "flip",
    "earn": "earn", "start": "start", "save": "save", "turn": "turn",
    "lose": "lose", "fix": "fix",
}


def honest_title(title: str) -> str:
    """The same title with its first-person claim removed, or "" when no
    known claim opening matches (so the caller can tell "reframed" from
    "nothing to do here"). Never raises."""
    try:
        _t = str(title or "").strip()
        _m = _TITLE_CLAIM_RE.match(_t)
        if not _m:
            return ""
        # "I Tried 5 Side Hustles In 1 Year" -> "5 Side Hustles In 1 Year".
        # The number, the deadline and the money keep their places; only the
        # claimant leaves. A "How I Made" keeps its opening word and hands
        # the verb to the viewer, because "how I made" and "how to make"
        # are the same promise to anyone who has not lived it.
        _how = str(_m.group(1) or "").strip()
        _verb = _TITLE_VERB_BASE.get(
            _re_mod.sub(r"\s+", " ", str(_m.group(2) or "")).lower(), "")
        _rest = _t[_m.end():]
        _out = (f"{_how} To {_verb[:1].upper()}{_verb[1:]} {_rest}"
                if _how.lower() == "how" and _verb else _rest)
        _out = _re_mod.sub(r"\s+", " ", _out).strip()
        if _out and len(_out) <= 100 and checks_first_person(
                [{"section": "title", "text": _out}])[0]:
            return _out
        return ""
    except Exception:  # noqa: BLE001
        return ""


def checks_first_person(script, texts=None):
    """(ok, detail): does any line claim a life the channel never lived?

    A line is guilty only when it puts THIS channel's pronoun on a
    do-the-work verb. Second person is untouched ("you sand it", "you list
    it") -- that work belongs to the viewer and saying it is the whole
    point. The CTA slot is skipped entirely: its first person is an offer
    ("I'll send you the list"), not a biography, and policing it parked
    every template run on day one. A line whose first person rides a
    reading verb is a report of what the search step actually did, so it
    passes even when another verb in the sentence is on the list; that
    trade is deliberate -- the false positive this catches is a lie and
    the false negative it allows is a figure research can still receipt.

    Never raises; an empty script passes (other teeth own emptiness).
    """
    try:
        rows = []
        for _l in (script or []):
            if isinstance(_l, dict):
                rows.append((str(_l.get("section", "") or ""),
                             str(_l.get("text", "") or "")))
            else:
                rows.append(("", str(_l or "")))
        if not rows and texts:
            rows = [("", str(t or "")) for t in texts]
        hits = []
        for _i, (_sec, _t) in enumerate(rows):
            if not _t.strip() or _sec.strip().lower() == "cta":
                continue
            _scan = _FUTURE_RE.sub(" ", _t)
            if not _PERSON_RE.search(_scan):
                continue
            _lived = [m.group(0) for m in _LIVED_RE.finditer(_scan)]
            _lived += [m.group(2) for m in _LIVED_ADJACENT_RE.finditer(_scan)]
            if not _lived:
                continue
            _reads = [m.group(0) for m in _READ_RE.finditer(_scan)]
            if _reads and len(_lived) <= 1:
                continue
            hits.append(f"{_i}.[{_sec or 'line'}] "
                        f"'{' '.join(_lived)[:30]}'")
        if not hits:
            return True, "no lived-experience claims"
        return False, ("claims a life the channel never lived "
                       f"(rewrite as what the pages say): "
                       f"{'; '.join(hits)[:150]}")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def _research_snapshot_text(topic: str) -> str:
    """Everything the research step actually holds for this topic, as one
    lowercase string: cached excerpts, brief, sources, figure URLs. Cache-only,
    never a network call. "" when nothing was read (the evidence teeth own that).
    Never raises."""
    try:
        from research_engine import load_cached as _lcN
        res = _lcN(topic or "") or {}
        bits = [str(res.get("brief", "") or "")]
        try:
            from research_engine import evidence_sources as _esN
            for s in (_esN(res) or []):
                bits.append(str(s.get("text", "") or ""))
                bits.append(str(s.get("title", "") or ""))
                bits.append(str(s.get("url", "") or ""))
        except Exception:  # noqa: BLE001
            bits.append(str(res.get("facts", "") or ""))
        return " ".join(bits).lower()
    except Exception:  # noqa: BLE001
        return ""


# Words that appear inside a real entity name so often that their presence in a
# capitalised run means the run is a sentence start, not a name.
_ENTITY_STOP = {
    "the", "a", "an", "and", "of", "to", "in", "on", "for", "with", "his",
    "her", "he", "she", "they", "this", "that", "every", "one", "two", "what",
    "why", "how", "who", "step", "here", "nobody", "people", "years", "year",
    "day", "old", "new", "first", "last", "most", "more", "all", "you", "your",
    "it", "its", "but", "not", "no", "when", "then", "after", "before", "than",
}


# Verbs that turn a name into a claim about a life. "Watch it on YouTube" is a
# direction; "he signed for Newcastle" is a statement somebody can sue over.
_BIO_VERBS = (
    "signed", "sold", "bought", "released", "won", "lost", "born", "died",
    "founded", "married", "divorced", "arrested", "charged", "convicted",
    "jailed", "hired", "fired", "sacked", "retired", "debuted", "starred",
    "directed", "produced", "opened", "closed", "built", "painted", "wrote",
    "discovered", "invented", "defeated", "beat", "promoted", "relegated",
    "banned", "acquitted", "indicted", "crowned", "defeated", "appointed",
    "executed", "exiled", "escaped", "recorded", "released", "announced",
)

_ASSERT_RX = _re_mod.compile(
    r"\b\d|(" + "|".join(_BIO_VERBS) + r")\b", _re_mod.I)


def _entity_hits(text: str) -> set:
    """Capitalised runs that read as names, not as sentence starts.

    A multi-word run ("Newcastle United") or a single capitalised word standing
    mid-clause after a lowercase one ("signed for Newcastle"). Leading words
    made of function words are dropped: the run "The Real Story" opening a
    sentence is not an entity. Never raises."""
    try:
        out = set()
        for _m in _re_mod.finditer(
                r"\b([A-Z][\w'\-]+(?:[ \-][A-Z][\w'\-]+)+)\b", text):
            out.add(_m.group(1))
        for _m in _re_mod.finditer(
                r"(?<=[a-z] )[A-Z][a-z]{2,}(?=[ ,.;:]|$)", text):
            out.add(_m.group(0))
        return out
    except Exception:  # noqa: BLE001
        return set()


def named_subject_grounding(script, topic: str = "", niche: str = "",
                            title: str = ""):
    """(ok, detail): is every entity the script makes a CLAIM about something
    the channel read about?

    Widening the channel to real people -- footballers, actors, dynasties --
    moves the worst possible failure from "a weak video" to "a false statement
    about a living person". Figure claims already needed a receipt; a NAME did
    not, so a draft could assert anything about anybody as long as it kept the
    numbers out. Only lines that assert are judged: a line with a number or a
    biographical verb ("signed for", "was born in"), because "Follow for
    tomorrow's story" and "watch it on YouTube" carry no claim about a person
    and parking on them would park everything.

    An entity is grounded when it, or its final word, appears in the research
    snapshot for this topic. A lane with nothing read for it reports unmeasured
    rather than passing, because an unverified biography is the one defect this
    channel cannot publish. Runs on the naming lanes only, never on a money
    how-to. Never raises."""
    try:
        _lanes = {"people", "sports", "culture", "history", "movies",
                  "stories", "animals"}
        _nl = str(niche or "").strip().lower()
        if _nl and _nl not in _lanes:
            return True, f"not a naming lane ({_nl})"
        _body = _research_snapshot_text(topic)
        if not _body.strip():
            return True, ("unmeasured: no research snapshot for this topic "
                          "(evidence teeth park an unresearched run)")
        rows = []
        for _l in (script or []):
            rows.append(str(_l.get("text", "") if isinstance(_l, dict)
                            else (_l or "")))
        rows.append(str(topic or ""))
        if str(title or "").strip():
            # The title is the sentence most likely to be screenshotted, and
            # the title maker can name a person the lines never mention.
            rows.append(str(title))
        _cand = set()
        for _t in rows:
            if not _ASSERT_RX.search(_t):
                continue
            _cand |= _entity_hits(_t)
        _ungrounded = []
        for _c in sorted(_cand, key=len, reverse=True):
            _words = [w for w in _re_mod.split(r"[ \-]+", _c) if w]
            if any(w.lower() in _ENTITY_STOP for w in _words):
                continue
            if len(_words) > 4:
                continue  # a long capitalised run is a shouting line, not a name
            if any(_c.lower() in u.lower() for u in _ungrounded):
                continue  # "Jude Bellingham" already reported as Bellingham
            _key = _c.lower()
            _short = _words[-1].lower() if len(_words) > 1 else _key
            if _key in _body or (_short and _short in _body):
                continue
            _ungrounded.append(_c[:28])
        if not _ungrounded:
            return True, "every claimed subject is in the read pages"
        return False, ("names what no read page names: "
                       + "; ".join(_ungrounded[:4])[:150])
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def unsourced_beats(script, topic: str = "", niche: str = ""):
    """(ok, detail): does this story actually say something it was told?

    A wide-lane step can be written two honest ways: an excerpt from a page this
    topic was researched from, or the writer's own framing, which claims nothing
    about the world. What must not air is the third thing the writer used to
    produce -- a football pool anecdote read out over an octopus, or four
    sentences about "the version nobody tells" with nothing underneath them.
    Measured 2026-12-16: an unresearched Khabib short opened "First, the club
    dropped him at fifteen", and the same writer on an empty shelf filled all
    four steps with retelling frames and no event. The first is false, the
    second is empty, and both are the machine talking to itself.

    Only factual lanes under story/news grammar are judged: a money how-to has no
    biography to falsify, and its steps are supposed to be procedure. Never
    raises; an unreadable shelf is a miss, so the tooth fails closed like the
    naming tooth beside it."""
    try:
        from content_gen import (_BEAT_STOP, _FACTUAL_LANES, _beat_asserts,
                                script_grammar)
    except Exception as e:  # noqa: BLE001
        return False, f"writer module unreadable: {str(e)[:80]}"
    try:
        _nl = str(niche or "").strip().lower()
        if _nl not in _FACTUAL_LANES:
            return True, f"not a factual lane ({_nl or 'unset'})"
        try:
            _g = str(script_grammar(topic or "", _nl) or "")
        except Exception:  # noqa: BLE001
            _g = "story"
        if _g not in ("story", "news"):
            return True, f"{_g or 'unset'} grammar: procedure, not biography"
        _steps = [_l for _l in (script or [])
                  if isinstance(_l, dict)
                  and str(_l.get("section", "") or "") == "step"]
        if not _steps:
            return True, "no step lines to weigh"
        _snap = str(_research_snapshot_text(topic or "") or "")
        if not _snap.strip():
            return False, (f"story run with no research shelf: all "
                           f"{len(_steps)} steps are the writer's own words")
        received, bare = 0, []
        for _l in _steps:
            _t = str(_l.get("text", "") or "")
            _s = str(_l.get("_src", "") or "")
            if _s in ("fact", "idea"):
                received += 1      # an excerpt, or another model's bound draft
                continue
            if _s == "synth":
                continue     # the writer's own admission it claims nothing;
                             # no lexical coincidence repairs an empty step
            # The receipt test runs before the mood test. Measured 2026-12-16 on
            # a live Atlantis run whose step lines carry no provenance stamp at
            # all: "During STS-27 in 1988, a booster shed insulation, ripping
            # over 700 tiles" and three like it were counted as framing, and the
            # run parked at "zero of subject" with every number in it copied off
            # its own pages. Mood is judged from a closed list of past-tense
            # forms (came|ran|dropped|...), and no list holds every verb history
            # uses. A step whose weight-bearing words are on the pages was
            # sourced whatever its grammar; the mood test now only decides what
            # an untraceable line IS -- the writer declining to claim, or a
            # claim with nothing under it.
            _w = {w for w in _re_mod.findall(r"[a-z]{5,}", _t.lower())
                  if w not in _BEAT_STOP}
            _hit = sum(1 for w in _w
                       if w in _snap or w in str(topic or "").lower())
            if _hit >= 2:
                received += 1
            elif not _beat_asserts(_t):
                continue
            else:
                bare.append(_t[:44])
        if bare:
            return False, ("asserts what no read page says: "
                           + "; ".join(bare[:2])[:150])
        if not received:
            return False, (f"nothing was said about {str(topic or '')[:28]}: "
                           f"{len(_steps)} steps of framing, zero of subject")
        return True, (f"{received}/{len(_steps)} steps trace to the read "
                      "pages or assert nothing")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def _research_receipts(topic: str) -> set:
    """Figures the research step read off a real page for this topic.

    The arithmetic tooth polices money-shaped claims. Until 2026-11-03 its
    only accepted proof was a hand-filed .claim.json, and exactly one exists
    in the archive -- so the tooth could not tell a number the machine looked
    up from a number the model dreamed up. This is that join.
    """
    try:
        from research_engine import read_figures
        return {str(k).strip().lower()
                for k in (read_figures(topic or "") or {})}
    except Exception:  # noqa: BLE001
        return set()


def _method_line(script, lines) -> tuple:
    """(the promise line, the slot it sits in) -- found by its LABEL.

    UNSTOCK-1 rotates three skeletons so the channel stops opening every
    video the same way: "proof-first" puts the proof second and the method
    seventh. The hook tooth read index 1 and called it the method, so the
    rotation and the tooth never met -- measured live 2026-11-06 on the
    plastic-waste run, whose real method line ("...set auto-fulfill to ship
    within 24 hours") carries a number and a result, while the line the park
    quoted back was its proof. script_ai's own comment claims the teeth read
    labels; this is the copy of that promise kept. An unlabelled script
    (template drafts, old caches) keeps the positional read.
    """
    try:
        for _i, _l in enumerate(script or []):
            if str((_l or {}).get("section", "")).lower() == "method":
                _t = str((_l or {}).get("text", "")).strip()
                if _t:
                    return _t, _i
    except Exception:  # noqa: BLE001
        pass
    return (str(lines[1]) if len(lines or []) > 1 else ""), 1


def _hook_ok(lines, niche="Finance", topic="", script=None):
    """Hook + method gates live in content_gen."""
    try:
        from content_gen import ContentGenerator as _CG
        _cg = _CG(niche or "Finance")
        if not lines or len(lines) < 2:
            return False, "fewer than 2 lines"
        from content_gen import hook_judge as _hj
        ok_h, _hwhy = _hj(lines[0], topic or "", niche or "")
        _meth, _mi = _method_line(script, lines)
        ok_p = bool(_cg._payoff_ok(_meth, topic or ""))
        if ok_h and ok_p:
            return True, "hook grabs, method promises (numbered)"
        if not ok_h:
            return False, f"hook: {_hwhy} | line: {str(lines[0])[:48]}"
        if not ok_p:
            return False, (f"method line (slot {_mi + 1}) has no payoff "
                           f"(number + result): {str(_meth)[:48]}")
        return False, f"hook_ok={ok_h} payoff_ok={ok_p}"
    except Exception as e:  # noqa: BLE001
        return False, f"check crashed: {e}"


def visual_handshake(cuts, script, final_path=""):
    """Do the first two seconds show what the hook line says?

    The hook is the only part of the video the viewer is guaranteed to hear,
    and the picture under it is chosen from that line's own keywords by the
    sourcing stage -- which then scores the clip it picked and writes both
    into the cut sheet. Nobody ever read the score back for line 0, so a run
    could open on a picture its own matcher called weak and the only witness
    was a console line about "hook clip". This measures it: the clip on screen
    at t=0, how long it holds, the query that fetched it, the words it shares
    with the spoken line, and the score the matcher gave.

    Telemetry only. Shorts guidance says swipe-away in the first seconds is
    the dominant signal, but our join has not proved a threshold yet, and a
    number nobody has calibrated has no business parking a cut. Never
    raises."""
    out = {"clip": "", "on_screen_s": None, "covers_2s": None,
           "clips_in_2s": 0, "query": "", "shared_words": [],
           "clip_score": "", "hook_words": 0, "note": ""}
    try:
        _cs = [c for c in (cuts or []) if isinstance(c, dict)]
        if not _cs:
            out["note"] = "no cut sheet on this run"
            return out
        _first = min(_cs, key=lambda c: float(c.get("t", 0) or 0))
        out["clip"] = str(_first.get("src", "")).split("/")[-1]
        _dur = float(_first.get("dur", 0) or 0)
        out["on_screen_s"] = round(_dur, 2)
        _hook = ""
        for _l in (script or []):
            if isinstance(_l, dict) and str(_l.get("section", "")) == "hook":
                _hook = str(_l.get("text", ""))
                break
        if not _hook:
            _hook = str(_first.get("text", ""))
        from content_gen import hook_words as _hwS
        _hook_set = _hwS(_hook)
        out["hook_words"] = len(_hook_set)
        out["covers_2s"] = _dur >= 2.0
        out["clips_in_2s"] = sum(1 for c in _cs
                                 if float(c.get("t", 0) or 0) < 2.0)
        _mr = {}
        try:
            import json as _jV
            import os as _oV
            _side = (str(final_path or "").replace("_final.mp4", "")
                     + "_cuts.json")
            if not _oV.path.exists(_side):
                _side = str(final_path or "").rsplit(
                    "_final.mp4", 1)[0] + "_cuts.json"
            if _oV.path.exists(_side):
                with open(_side, encoding="utf-8") as _fV:
                    _sd = _jV.load(_fV)
                for _m in (_sd.get("match") or []):
                    if int(_m.get("line", -1)) == 0:
                        _mr = _m
                        break
        except Exception:  # noqa: BLE001
            _mr = {}
        out["query"] = str(_mr.get("query", "") or
                           _first.get("query", ""))[:60]
        out["clip_score"] = str(_mr.get("clip_score", ""))[:40]
        out["shared_words"] = sorted(_hwS(out["query"]) & _hook_set)[:6]
        if not out["query"]:
            out["note"] = ("the line-0 picture was never queried -- "
                           "handshake unknown")
        elif not out["shared_words"]:
            out["note"] = ("the line-0 picture was fetched for words the "
                           "hook never says")
        return out
    except Exception as e:  # noqa: BLE001
        out["note"] = f"handshake skipped: {str(e)[:80]}"
        return out


# The score_basis values that mean "somebody compared THIS picture with THIS
# sentence". "measured" is image_engine's line-scoped ledger hit from candidate
# selection; "measured-air" and "measured-self-report" are written by the render
# against the segment that actually airs (video_engine.render_cut); "explicit" is
# a caller handing over a number it measured. Everything else -- "unjudged",
# "abstained", "unavailable", "other-line", or a word added next year -- is an
# abstention, and pairing_floor fails closed on the unknown.
_JUDGED_BASES = ("measured", "measured-air", "measured-self-report", "explicit")


def pairing_floor(final_path="", rows=None, script=None):
    """(ok, detail): was every picture judged against the sentence it wears?

    Measured 2026-12-17 on the only gate-clean final on disk
    (How_to_start_Water_Bottle_Business_Like_Bisleri_20261217_054532): its
    receipt said PASS with fatal [], and all 8 rows of its own cut sheet said
    clip_score "not-measured", score_basis "unjudged". The owner watched the
    file and named the defect -- a gift bag and two mugs under a sentence about
    water bottles -- and the machine had no number for any of the 8 pairings,
    while the same rows carried a visual_gap that nobody read. So the tooth is
    not "is the cosine high enough". It is: if the judge exists on this machine
    and did not run on the bytes that aired, the film cannot claim the picture
    matches the words, and it does not get to go PUBLIC saying that.

    A score floor is deliberately NOT the veto. image_engine's own correction
    (112 shipped (line, clip) pairs against 560 strangers) says correct footage
    scores median 0.220 and a random clip 0.204 -- the distributions sit on top
    of each other, and the only cut cosine has earned is CLIP_VOID_BAR 0.14,
    which kills 0.0% of correct footage and catches 0.9% of unrelated. That bar
    is kept, for the flat/black frame it actually detects; the gift bag is not
    its case, and pretending otherwise would park the channel on a number that
    cannot see the thing it is accused of missing.

    Never raises. An abstention is reported as an abstention, not a pass."""
    out = {"ok": True, "detail": "", "rows": 0, "unjudged": 0, "drift": 0}
    try:
        if rows is None:
            import json as _jP
            _side = str(final_path or "").replace("_final.mp4", "") + "_cuts.json"
            if not _os.path.exists(_side):
                _side = str(final_path or "").rsplit(
                    "_final.mp4", 1)[0] + "_cuts.json"
            if not _os.path.exists(_side):
                out["detail"] = ("no cut sheet beside the file -- pairing "
                                 "unjudged, and the render cannot be audited")
                out["ok"] = False
                return out
            with open(_side, encoding="utf-8") as _fP:
                rows = ((_jP.load(_fP) or {}).get("match")) or []
        out["rows"] = len(rows)
        if not rows:
            out["detail"] = "the cut sheet carries no pairing rows at all"
            out["ok"] = False
            return out
        try:
            from visual_matcher import available as _avP
            _can = bool(_avP())
        except Exception:  # noqa: BLE001
            _can = False
        if not _can:
            # The instrument is dark on this machine. Saying so beats both
            # alternatives: failing every film, and passing one never judged.
            out["detail"] = ("visual matcher unavailable -- pairings cannot "
                             "be measured here (RECORDED, not a verdict)")
            return out
        from image_engine import CLIP_VOID_BAR as _VOID
        _dark, _void, _drift = [], [], []
        for _r in rows:
            _b = str(_r.get("score_basis") or "").strip()
            _s = str(_r.get("clip_score") or "").strip()
            # An ALLOW-LIST, so a basis this file has never heard of cannot
            # pass as judged. "other-line" is excluded on purpose: it is a real
            # number for the wrong sentence, and borrowing a number across lines
            # is the fabrication this ledger exists to prevent
            # (image_engine.clip_match_for: the same clip airs twice, last write
            # wins).
            if _b not in _JUDGED_BASES or _s in ("", "not-measured"):
                _dark.append(int(_r.get("line", -1)))
                continue
            try:
                if float(_s) < _VOID:
                    _void.append((int(_r.get("line", -1)), float(_s)))
            except ValueError:
                _dark.append(int(_r.get("line", -1)))
            # RECORDED, never vetoed: the picture was fetched for words the
            # spoken line never says. Measured on the same Bisleri sheet --
            # query "home office laptop" under a water-bottle line -- and every
            # existing tooth liked it. No threshold has earned a veto, so the
            # count goes into the receipt and the next judgment has a number.
            try:
                _li = int(_r.get("line", -1))
                _lw = content_words(str(((script or [])[
                    _li] if 0 <= _li < len(script or []) else {})
                    .get("text") or _r.get("line_text") or ""))
                _qw = content_words(str(_r.get("query") or ""))
                if _lw and _qw and not (_lw & _qw):
                    _drift.append(_li)
            except Exception:  # noqa: BLE001
                pass
        out["unjudged"], out["drift"] = len(_dark), len(_drift)
        if _dark:
            out["ok"] = False
            out["detail"] = (f"{len(_dark)}/{out['rows']} aired lines have no "
                             f"pairing measurement (lines {_dark[:6]}) -- the "
                             f"judge ran on this machine and not on these bytes")
            return out
        if _void:
            out["ok"] = False
            out["detail"] = (f"{len(_void)} picture(s) under the flat-frame bar "
                             f"{_VOID}: {[(l, round(s, 3)) for l, s in _void[:4]]}")
            return out
        out["detail"] = (f"{out['rows']} pairings judged against their lines"
                         + (f", {len(_drift)} fetched for words the line never "
                            f"says (recorded)" if _drift else ""))
        return out
    except Exception as _eP:  # noqa: BLE001
        out["ok"] = False
        out["detail"] = f"pairing audit unreadable: {str(_eP)[:90]}"
        return out


def eyes_floor(final_path="", script=None, review=None):
    """(ok, detail): did somebody LOOK at the frames, line by line?

    pairing_floor proves a number exists; it cannot prove the number means
    anything, because CLIP reads a yoga silk and an airplane wing as the same
    "flexible thing" (0.273 against a correct-clip median of 0.220). Measured
    2026-12-17 on output/Why_airplane_wings_bend_in_turbulence_20261216_223605:
    gate PASS 91, fatal [], public since, 69 views -- and the frame at 19.2 s is
    a woman hanging from aerial silks under the sentence about wing geometry.
    The only instrument on this machine that can see that is the cached
    SmolVLM-500M, which the clip lane already uses and the film lane never did.

    Two nouns must both be answered "no" before this vetoes, and a line whose
    clip name agrees with the sentence gets the second question too: one hedge,
    one unphotographable word, or one frame the model cannot read is recorded,
    never vetoed -- a tooth that parks films on hesitation costs the owner the
    ships he eats from. Cards and CTA plates are exempt because their job is to
    show words, not footage. No eyes on the machine is an abstention written
    down, not a pass and not a verdict."""
    out = {"ok": True, "detail": "", "judged": 0, "vetoes": [], "recorded": []}
    try:
        if review is None:
            import visual_matcher as _vmE
            if not _vmE.eyes_available():
                out["detail"] = ("eyes (SmolVLM) not cached on this machine -- "
                                 "frames unseen (RECORDED, not a verdict)")
                return out
            _cuts, _topic = [], ""
            try:
                import json as _jE
                _side = str(final_path or "").replace("_final.mp4", "") \
                    + "_cuts.json"
                if not _os.path.exists(_side):
                    _side = str(final_path or "").rsplit(
                        "_final.mp4", 1)[0] + "_cuts.json"
                if _os.path.exists(_side):
                    with open(_side, encoding="utf-8") as _fE:
                        _d = _jE.load(_fE) or {}
                    _cuts = [_c for _c in (_d.get("cuts") or [])
                             if str(_c.get("text") or "").strip()]
                    _sb = _d.get("storyboard") or {}
                    _topic = str(_sb.get("topic") or "") or str(
                        (_sb.get("metadata") or {}).get("title") or "") or str(
                        (_d.get("review") or {}).get("topic") or "")
            except Exception:  # noqa: BLE001
                _cuts, _topic = [], ""
            _spans = None
            if not _cuts:
                _spans = [(float(_l.get("t") or 0.0),
                           float(_l.get("dur") or 0.0))
                          for _l in (script if isinstance(script, list) else [])
                          if isinstance(_l, dict)] or None
            review = _vmE.eyes_review(final_path, script, _spans,
                                      cuts=_cuts or None, topic=_topic)
            try:
                _vmE.eyes_release()
            except Exception:  # noqa: BLE001
                pass
        out["judged"] = int(review.get("judged") or 0)
        out["vetoes"] = list(review.get("vetoes") or [])
        out["recorded"] = list(review.get("recorded") or [])
        _want = len([1 for r in (review.get("rows") or [])
                     if str(r.get("text") or "").strip()]) or len(
            [1 for l in (script or []) if str(
                (l.get("text") if isinstance(l, dict) else l) or "").strip()])
        if review.get("unavailable"):
            out["detail"] = ("eyes could not run on these bytes (no frames read) "
                             "-- RECORDED, not a verdict")
            return out
        if out["vetoes"]:
            _bad = [f"{r.get('line')}:{str(r.get('text'))[:34]!r} over "
                    f"{r.get('src')} [{r.get('verdict')}]"
                    for r in (review.get("rows") or [])
                    if str(r.get("verdict") or "").startswith(("off-topic",
                                                               "frame contra"))]
            out["ok"] = False
            out["detail"] = (f"the eyes saw the wrong thing on "
                             f"{len(out['vetoes'])}/{_want} line(s): {_bad[:3]}")
            return out
        out["detail"] = (f"{len(review.get('rows') or [])}/{_want} lines looked "
                         f"at, {out['judged']} answers given"
                         + (f", {len(out['recorded'])} recorded not vetoed"
                            f" ({[str(r.get('verdict')) for r in (review.get('rows') or []) if r.get('line') in out['recorded']][:3]})"
                            if out["recorded"] else "")
                         + (", frames spread by guess, not by the cut sheet"
                            if review.get("spread") else ""))
        return out
    except Exception as _eE:  # noqa: BLE001
        out["ok"] = False
        out["detail"] = f"eyes audit unreadable: {str(_eE)[:90]}"
        return out


def text_floor(final_path="", review=None):
    """(ok, detail): are the words on the frame the words being spoken?

    Every other tooth reads the script. Nothing read the pixels' text, so a film
    could air a caption that disagreed with its own voice, or print two of our
    own layers on the same pixels, and the receipt stayed green. Measured
    2026-12-17 across the 22 cut sheets on disk with the 13.8 MB PP-OCRv3 reader
    (4.6-12.7 s a film, no weights loaded): 20 films clean, and
    Why_airplane_wings_bend_in_turbulence_20261216_223605 line 6 vetoed -- the
    reader returned 'StaySTHUSTHE FLEK YOU' because the fact card and the caption
    occupy the same pixels. That film is PUBLIC with 69 views.

    A frame with no readable text, a script the reader cannot read (the Arabic
    editions: PP-OCRv3 is Chinese+Latin, and all 17 Arabic lines vetoed at
    coverage 0.0 until the reader learned to say so), and foreign words inside
    legitimate footage -- a shop sign, a bottle label, a marker brand -- are
    recorded, never vetoed. No reader installed is an abstention written down."""
    out = {"ok": True, "detail": "", "vetoes": [], "recorded": []}
    try:
        if review is None:
            import visual_matcher as _vmT
            if not _vmT.ocr_available():
                out["detail"] = ("text reader (rapidocr PP-OCRv3) not installed "
                                 "-- frame text unread (RECORDED, not a verdict)")
                return out
            _cuts = []
            try:
                import json as _jT
                _side = str(final_path or "").replace("_final.mp4", "") \
                    + "_cuts.json"
                if not _os.path.exists(_side):
                    _side = str(final_path or "").rsplit(
                        "_final.mp4", 1)[0] + "_cuts.json"
                if _os.path.exists(_side):
                    with open(_side, encoding="utf-8") as _fT:
                        _cuts = [c for c in ((_jT.load(_fT) or {}).get("cuts")
                                             or [])
                                 if str(c.get("text") or "").strip()]
            except Exception:  # noqa: BLE001
                _cuts = []
            if not _cuts:
                out["detail"] = ("no cut sheet beside these bytes -- the frames "
                                 "have no lines to read against (RECORDED)")
                return out
            review = _vmT.text_review(final_path, _cuts)
        out["vetoes"] = list(review.get("vetoes") or [])
        out["recorded"] = list(review.get("recorded") or [])
        if review.get("unavailable"):
            out["detail"] = ("the reader could not run on these bytes (no frames "
                             "read) -- RECORDED, not a verdict")
            return out
        _rows = review.get("rows") or []
        if out["vetoes"]:
            _bad = [f"{r.get('line')}:{str(r.get('verdict'))[:44]}"
                    for r in _rows if r.get("line") in out["vetoes"]]
            out["ok"] = False
            out["detail"] = (f"the frame says something the voice does not on "
                             f"{len(out['vetoes'])}/{len(_rows)} line(s): "
                             f"{_bad[:3]}")
            return out
        out["detail"] = (f"{len(_rows)} frames read, captions match the voice"
                         + (f", {len(out['recorded'])} recorded (not vetoes): "
                            f"{[str(r.get('verdict'))[:26] for r in _rows
                               if r.get('line') in out['recorded']][:2]}"
                            if out["recorded"] else ""))
        return out
    except Exception as _eT:  # noqa: BLE001
        out["ok"] = False
        out["detail"] = f"frame-text audit unreadable: {str(_eT)[:90]}"
        return out


def _repeat_scan(cuts):
    """Any src basename already shipped in another video? Returns
    (clean_bool, hits). Ledger is the same dhash+path history the
    pipeline enforces; this is the post-render backstop.
    Ordering note: the pipeline marks clips shipped AFTER stage_merge,
    so live runs never self-match. Post-hoc re-runs WILL match the
    video's own rows -- that is the ledger working, not the gate
    failing; check hit timestamps to tell them apart.

    Raises when the scan could not run. It used to return True with the
    words "fail-open honestly" in the detail, which is a contradiction: the
    caller turned that into checks["no_repeat"] = {ok: true, detail: "clean"},
    so a broken tooth wrote itself down as a pass -- the exact thing this
    file's own law forbids. A dark scan reaches the caller as NOT MEASURED
    and stays fatal."""
    from safe_state import read_json as _rj
    try:
        from image_engine import _state_dir as _sd
        _ledger = str(_sd() / ".clip_history.json")
    except Exception:  # noqa: BLE001
        _ledger = _os.path.join(BASE, "output", ".clip_history.json")
    # Both facts are read BEFORE the ledger is opened: safe_state.read_json
    # rotates a corrupt file to .corrupt.1 as its self-heal, so an existence
    # check afterwards reports "no ledger" for a torn one and the tooth would
    # grade itself clean off a file it failed to read.
    _there = _os.path.exists(_ledger)
    _size = _os.path.getsize(_ledger) if _there else 0
    hist = _rj(_ledger, {}) or {}
    if not _there:
        # No ledger at all means nothing has aired yet -- which is genuinely
        # clean, and is a different fact from "the ledger is there and we
        # cannot read it".
        return True, []
    if not hist and _size > 2:
        # Present-but-unreadable under render contention: the same law the
        # sourcing side already applies. Returning the empty dict here would
        # re-arm the fail-open this function used to have.
        raise RuntimeError(f"clip ledger is present but unreadable: {_ledger}")
    shipped = {k for k, v in hist.items()
               if isinstance(v, dict) and v.get("shipped")}
    hits = []
    for c in cuts or []:
        s = str(c.get("src", ""))
        if not s:
            continue
        base = _os.path.basename(s)
        for k in shipped:
            if base == _os.path.basename(k):
                hits.append(base)
                break
    return (len(hits) == 0, hits[:5])


def _silence_scan(vo_timings, line_count, media_path=""):
    """Count the dead air the viewer actually swipes through.

    Used to return True from a comment about arithmetic it never did: the
    tooth scored 5 points for a check with no measurement behind it, so a VO
    padded with two seconds of nothing passed silence by construction.

    Two things can go quiet, and they are measured differently.

    (1) The delivered file runs longer than the speech inside it -- air at the
    head or tail the viewer sits through. Measured straight: probe the final
    video, subtract the sum of the line durations.

    (2) A hole between lines. silencedetect over the FINAL mix cannot see it:
    measured 2026-11-01 on the thrift render, the music bed holds the track
    above -40 dB for all 29.9 s, so the detector reported 0 gaps and would
    have reported 0 gaps through a four-second pause too. The music-free raw
    VO does show them (same file, at d=0.35: one real 0.50 s gap). So listen
    to the VO for holes and to the final for length, and name in the detail
    which of the two was actually measured.

    Never guesses when it cannot measure: a missing file or a failed probe
    says "NOT MEASURED" out loud instead of minting a silent pass.
    """
    try:
        # vo_timings arrives as a list of per-line durations (main.py reads
        # them straight out of the timings json); the dict-with-"lines" shape
        # shows up in older callers, so take either.
        _vt = vo_timings or []
        if isinstance(_vt, dict):
            _vt = list(_vt.get("lines") or [])
        _durs = []
        for _d in _vt:
            try:
                _durs.append(float(_d.get("duration", 0) or 0)
                             if isinstance(_d, dict) else float(_d or 0))
            except Exception:  # noqa: BLE001
                continue
        speech = sum(_durs)
        n = max(len(_durs) or int(line_count or 0), 0)
        if n <= 1:
            return True, f"{n} line(s), no inter-line gap possible"
        if not media_path or not _os.path.exists(str(media_path)):
            return True, (f"NOT MEASURED: no finished file at "
                          f"{media_path or '<none>'}; {n} lines, "
                          f"{speech:.1f}s of speech unverified")
        import subprocess as _sp
        import re as _reS
        _budget = SILENCE_ANOMALY_S * n

        def _probe(path):
            r = _sp.run(["ffprobe", "-v", "error", "-show_entries",
                         "format=duration", "-of", "default=nw=1:nk=1",
                         str(path)], capture_output=True, text=True,
                        timeout=30)
            try:
                return float((r.stdout or "").strip())
            except Exception:  # noqa: BLE001
                return 0.0

        # (1) length of what ships, against the speech it is supposed to hold
        real = _probe(media_path)
        if real <= 0:
            return True, "NOT MEASURED: ffprobe returned no duration"
        tail_air = max(real - speech, 0.0)
        if tail_air > _budget:
            return False, (f"NOT MEASURED holes: final runs {real:.2f}s with "
                           f"only {speech:.2f}s of speech -- {tail_air:.2f}s "
                           f"of unpadded air (budget {_budget:.2f}s)")

        # (2) holes between lines, listened for where no music covers them
        _vo = ""
        try:
            _stem = _os.path.splitext(_os.path.basename(str(media_path)))[0]
            if _stem.endswith("_final"):
                _stem = _stem[:-len("_final")]
            _aud = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                                 "assets", "audio")
            for _c in sorted(_os.listdir(_aud)) if _os.path.isdir(_aud) else []:
                if _c.startswith(_stem) and _c.endswith("_raw.mp3"):
                    _vo = _os.path.join(_aud, _c)
                    break
        except Exception:  # noqa: BLE001
            _vo = ""
        if not _vo:
            return True, (f"NOT MEASURED (holes): no raw VO track found for "
                          f"{_stem}; length side measured: {real:.2f}s file / "
                          f"{speech:.2f}s speech, {tail_air:.2f}s air")
        r = _sp.run(["ffmpeg", "-hide_banner", "-i", _vo, "-af",
                     "silencedetect=n=-40dB:d=0.35", "-f", "null", "-"],
                    capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            return True, (f"NOT MEASURED (holes): ffmpeg exit "
                          f"{r.returncode} on {_os.path.basename(_vo)}; "
                          f"length side: {tail_air:.2f}s air")
        _gaps = [float(x) for x in _reS.findall(r"silence_duration: ([0-9.]+)",
                                                r.stderr or "")]
        _worst = max(_gaps) if _gaps else 0.0
        _air = sum(_gaps)
        ok = _air <= _budget and _worst <= 2.5
        return ok, (f"VO {_os.path.basename(_vo)}: {_air:.2f}s air in "
                    f"{len(_gaps)} gap(s), longest {_worst:.2f}s; final "
                    f"{real:.2f}s vs {speech:.2f}s speech "
                    f"({n} lines, budget {_budget:.2f}s, hole cap 2.50s)")
    except Exception as e:  # noqa: BLE001
        return True, f"NOT MEASURED: scan crashed ({str(e)[:70]})"


_STORY_STOP = {"the", "a", "an", "and", "or", "but", "with", "from",
              "that", "this", "your", "you", "for", "how", "what",
              "when", "then", "than", "into", "onto", "they", "them",
              "their", "there", "here", "will", "would", "could",
              "should", "just", "like", "more", "most", "very", "much",
              "many", "such", "each", "also", "only", "even", "still",
              "back", "over", "under", "about", "after", "before"}
_TWIST_MARKS = {"but", "however", "until", "suddenly", "reveal",
                "reveals", "revealed", "secret", "truth", "twist",
                "turns", "unexpected", "nobody", "against", "despite",
                "instead", "while", "whereas"}
_PURPLE = {"breathtaking", "stunning", "mesmerizing", "mesmerising",
           "enchanting", "exquisite", "magnificent", "gorgeous",
           "astonishing", "incredible", "unbelievable", "miraculous",
           "majestic", "splendid", "radiant", "luminous", "ethereal",
           "whispers", "dance", "dancing", "symphony", "tapestry",
           "embark", "delve", "realm", "captivating", "spellbinding"}


def _content_words(text: str):
    import re as _reW
    return {w for w in _reW.findall(r"[a-z]{4,}", (text or "").lower())
            if w not in _STORY_STOP}


def _story_chain(texts):
    """MEGA-D cause→effect per beat: the house chain_score (linked-ness
    to any earlier line), now biting at the same <0.5 line that used to
    merely warn. The warning becomes a tooth; the math doesn't change.
    Returns (ok, detail)."""
    try:
        from content_gen import chain_score as _csH
        _lines = [{"text": str(t or "")} for t in (texts or [])]
        _s = float(_csH(_lines))
        if _s >= 0.5:
            return True, f"{_s} linked (house chain)"
        return False, (f"{_s} linked -- meandering, cause dies "
                       f"(house warns below 0.5)")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def _twist_payoff(texts, topic: str = ""):
    """MEGA-D twist/payoff presence: the last 2 lines (proof/cta) must
    carry a twist marker or a concrete number. Twistless endings drift.
    Returns (ok, detail)."""
    try:
        import re as _reT
        _tail = " ".join(str(t or "") for t in (texts or [])[-2:])
        _low = _tail.lower()
        _tw = sorted({w for w in _TWIST_MARKS if w in _low})
        _num = bool(_reT.search(r"[\d$%]", _tail))
        if _tw or _num:
            return True, ("twist: " + ",".join(_tw[:3]) if _tw else
                          "payoff numbered")
        # A page the research opened is as concrete as a digit, and the
        # viewer can go look at it (see _names_a_read_page). Measured
        # 2026-11-04: the ship run rewrote its proof to name ShareTown
        # instead of a number -- the number was the thing the arithmetic
        # tooth had punished it for -- and both teeth bit at once, because
        # neither had been introduced to the shelf the other one used.
        _lab = _names_a_read_page(_tail, topic or "")
        if _lab:
            return True, f"payoff names the page it read ({_lab})"
        return False, "twistless ending -- no turn, no number"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def _purple_cap(texts):
    """MEGA-D purple-prose cap: ≤3 purple tokens per line. Pretty
    nonsense that passes mechanics gets smoked here. List-based,
    documented heuristic (no POS tagger on board). Returns (ok, detail).
    """
    try:
        _worst, _wline = 0, ""
        for _t in (texts or []):
            _s = str(_t or "")
            _n = sum(1 for _w in _s.lower().split()
                     if _w.strip(".,!?\"'").rstrip("s") in _PURPLE
                     or _w.strip(".,!?\"'") in _PURPLE)
            if _n > _worst:
                _worst, _wline = _n, _s[:60]
        if _worst <= 3:
            return True, f"max {_worst} purple/line"
        return False, (f"purple overload ({_worst}): {_wline} -- "
                       f"adjectives are not story")
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


_ARABIZI_BRANDS = {"youtube", "ai", "chatgpt", "tiktok", "instagram",
                    "facebook", "google", "iphone", "android", "whatsapp",
                    "wifi", "online"}


# Arabizi (Latin chat-Arabic) to Arabic script auto-fix.
# Common chat numerals: 3=e, 7=h, 2=a/q, 5=kh, 6=t/ta, 9=s, '=a.
# Maps common Arabizi words to Arabic script for auto-correction.
_ARABIZI_MAP = {
    # Common words
    "3amla": "عمالة", "ezzayak": "إزيك", "7aga": "حاجة", "kefak": "كيفك",
    "shlonak": "شلونك", "wesh": "وش", "sah": "صح", "mabrouk": "مبروك",
    "yalla": "يلا", "habibi": "حبيبي", "wallah": "والله", "inshallah": "إن شاء الله",
    "mashallah": "ما شاء الله", "tayeb": "طيب", "tayyib": "طيب", "mashi": "ماشي",
    "mafish": "مفيش", "mesh": "مش", "la": "لا", "aiwa": "أيوة", "aywa": "أيوة",
    "namek": "نامك", "3am": "عم", "ba3d": "بعد", "abl": "قبل", "hala2": "هلق",
    "dah": "ده", "di": "دي", "inta": "إنت", "ente": "إنت", "ana": "أنا",
    "huwa": "هو", "hiya": "هي", "ehna": "إحنا", "ento": "إنتو",
    "shu": "شو", "leesh": "ليش", "wen": "وين", "keyf": "كيف", "kam": "كم",
    "wain": "وين", "wainek": "وينك", "ma3ak": "معاك", "ma3i": "معايا",
    "3ala": "على", "ta7t": "تحت", "faw2": "فوق", "yemin": "يمين", "shmal": "شمال",
    "kbira": "كبيرة", "sghira": "صغيرة", "jdid": "جديد", "2dim": "قديم",
    "7elw": "حلو", "mnl": "منل", "zaki": "زاكي", "ta3ban": "تعبان",
    "mabsout": "مبسوط", "za3lan": "زعelan", "ghadban": "غضبان",
    "khafif": "خفيف", "t3ab": "تعاب", "na2es": "ناقص", "daye3": "ضائع",
    # Numbers -> words
    "wahid": "واحد", "tnen": "تنين", "talata": "تلاتة", "arba3": "أربعة",
    "khamsa": "خمسة", "sitta": "ستة", "sab3a": "سبعة", "tamania": "تمنية",
    "tes3a": "تسعة", "3ashra": "عشرة",
    # Common phrases
    "ma3lesh": "معليش", "y3ni": "يعني", "bss": "بس", "walla": "والله",
    "ta3al": "تعال", "rouh": "روح", "ta3al": "تعال", "estanna": "استنى",
    "khlas": "خلاص", "tamam": "تمام", "zi": "زي", "kda": "كده",
    "fhemt": "فهمت", "msh fhemt": "مش فهمت", "afham": "أفهم",
    "ktir": "كثير", "shway": "شوي", "nos": "نص", "rb3": "ربع",
}


def _arabizi_to_arabic(text: str) -> str:
    """Convert Arabizi (Latin chat-Arabic) to Arabic script.
    Replaces known Arabizi words; leaves unknown words as-is for LLM cleanup.
    Returns corrected text."""
    import re as _re
    if not text or not text.strip():
        return text
    # Quick check: if already mostly Arabic, return as-is
    _ar_chars = len(_re.findall(r"[\u0600-\u06FF]", text))
    _total = len(_re.findall(r"[\u0600-\u06FFA-Za-z]", text))
    if _total > 0 and _ar_chars / _total > 0.6:
        return text
    _out = text
    # Sort by length desc to match longer phrases first
    for _ar, _arabic in sorted(_ARABIZI_MAP.items(), key=lambda x: -len(x[0])):
        _pattern = r"(?i)\b" + _re.escape(_ar) + r"\b"
        _out = _re.sub(_pattern, _arabic, _out)
    # Convert chat numerals in remaining words (3=e, 7=h, 2=a, 5=kh, 6=t, 9=s)
    # This is heuristic; real correction needs LLM but catches common cases.
    _num_map = {"3": "e", "7": "h", "2": "a", "5": "kh", "6": "t", "9": "s", "'": "a"}
    def _replace_num(m):
        w = m.group(0)
        return "".join(_num_map.get(c, c) for c in w)
    _out = _re.sub(r"\b[a-zA-Z]*[235679][a-zA-Z]*\b", _replace_num, _out)
    return _out


def _latin_ratio(text: str) -> float:
    try:
        import re as _reL
        _lat = len(_reL.findall(r"[A-Za-z]", text or ""))
        _all = len(_reL.findall(r"[A-Za-z\u0600-\u06FF\u0900-\u097F]",
                                text or ""))
        return _lat / max(1, _all)
    except Exception:  # noqa: BLE001
        return 0.0


def _script_lang(texts) -> str:
    """ar/hi/es/en by the tongue the lines are actually written in.

    Used to answer "ASCII letters, so English" — which is true of Spanish
    too, so a translated edition and an untranslated one looked identical
    here: both said "en". The handshake below then punished the good one
    ("EN text on es voice -- wrong tongue" on a real Spanish script) and
    waved through Spanish words given to an English voice. script_ai counts
    closed-class words instead, and this keeps the old letter-only answer
    as its fallback.

    B54: the fallback itself crashing answers "" and not "en". The letter
    count is an instrument and English-as-source is a documented answer for
    Latin text, but "no instrument ran at all" is a third thing, and it used
    to wear the second thing's clothes: both sides said "en", the handshake
    matched, and the tooth certified a tongue it had never looked at."""
    try:
        from script_ai import lang_of as _lang_of
        return _lang_of(texts)
    except Exception:  # noqa: BLE001
        try:
            import re as _reS
            _blob = " ".join(str(t or "") for t in (texts or []))
            if len(_reS.findall(r"[\u0600-\u06FF]", _blob)) >= 5:
                return "ar"
            if len(_reS.findall(r"[\u0900-\u097F]", _blob)) >= 2:
                return "hi"
            return "en"
        except Exception:  # noqa: BLE001
            return ""


def _voice_lang(voice: str) -> str:
    """The tongue a voice id owns; "" when no voice was stated — unknown
    is not the same as English, and guessing English would let a foreign
    script through the tooth unchecked (or blame a video nobody told the
    language of).

    The engine table answers first. Measured 2026-11-07: the free cloud lane
    ids ("gemini-es", "gemini-ar") matched none of the letter prefixes below,
    so the gate read a Spanish video as English and went quiet — the same
    disease B42 was filed for, in a fifth door. tts_engine.VOICE_LANG is the
    one instrument every door reads: validator, cache, render mouth, preview
    mouth, and this gate.

    B54 (2026-11-10) closes the last guess in this function. It already knew
    the rule -- "no voice stated" answers "" and not "en", because guessing
    English waves an unread mouth through. What it still did wrong was apply
    that rule only to an EMPTY id: an id that was stated and matched nothing
    fell through to "en" at the bottom, which is how a voice nobody signed
    off could satisfy the handshake by borrowing English's certificate. A
    stated-but-unread id is now "" too. Unknown is not English, in either
    direction."""
    try:
        _v = str(voice or "").lower().strip()
        if not _v:
            return ""
        from tts_engine import VOICE_LANG as _VL
        if _v in _VL:
            return _VL[_v]
        if "arabic" in _v or _v.startswith("ar"):
            return "ar"
        if _v.startswith("hi") or "swara" in _v or "hindi" in _v:
            return "hi"
        if _v.startswith("es") or "dalia" in _v or "spanish" in _v:
            return "es"
        if _v.startswith("en") or "english" in _v:
            return "en"
        return ""
    except Exception:  # noqa: BLE001
        return ""


def _arabizi_hits(texts):
    """Latin-script lines smuggling Arabic via chat numerals (3=e,
    7=h...). Brand-only lines (YouTube/AI/...) survive. Returns hits."""
    import re as _reA
    _hits = []
    try:
        for _t in (texts or []):
            _s = str(_t or "")
            if not _s.strip():
                continue
            _words = [w for w in _reA.findall(r"[A-Za-z0-9']+", _s)
                      if w.lower() not in _ARABIZI_BRANDS]
            if not _words:
                continue
            _chat = [w for w in _words if _reA.search(
                r"[a-zA-Z]{2,}[2378]|[2378][a-zA-Z]{2,}", w)]
            # 2+ letter runs only: model numbers (3D, 4K, 5G) and unit
            # shorthands (48h) are legit tech writing, not chat-Arabic.
            # Real Arabizi runs longer (3amla, ezzayak, 7aga).
            if _chat and _latin_ratio(_s) > 0.5:
                _hits.append(_s[:80])
    except Exception:  # noqa: BLE001
        pass
    return _hits[:3]


def _handshake(texts, voice: str):
    """Q-2 Tooth 4: voice follows text language — in BOTH directions and
    for every tongue the machine renders, not only Arabic.
    Arabizi (Latin chat-Arabic) is AUTO-FIXED to Arabic script before
    validation. Returns (ok, detail)."""
    try:
        _sl, _vl = _script_lang(texts), _voice_lang(voice)
        # B54, the STOP side of the tongue law. This tooth's whole job is to
        # sign a promise -- "the mouth speaks the tongue of the words" -- and
        # a signature needs two readings. Until now one of them could be
        # absent and the promise still got signed: an unread voice id answered
        # "en" and matched an English script, so the gate certified a mouth it
        # had never looked at. The unstated-voice case stays as it was (a
        # preview names no voice and must not be blamed for it); a voice that
        # IS named and cannot be read is now a refusal, not a pass.
        _stated = str(voice or "").strip()
        if _stated and not _vl:
            return False, (f"voice '{_stated[:40]}' speaks no tongue the "
                           "machine can read -- needs a VOICE_LANG entry; "
                           "unknown is not English")
        if not _sl:
            return False, ("the lines' own tongue is unread (no instrument "
                           "ran) -- cannot certify a voice against nothing")
        if _vl and _sl != _vl:
            # One law replaces the three per-language ifs that used to sit
            # here. They asked "is the text English, Arabic or Hindi?" and
            # `_script_lang` could not see Spanish at all, so a correctly
            # translated Spanish edition arrived as "EN text on es voice"
            # and was parked for being what it was supposed to be — while
            # a Spanish script handed an English voice matched "en" on both
            # sides and passed. The wording each family already used is
            # kept, because the log and the shipped tests read it.
            if _sl == "en":
                return False, f"EN text on {_vl} voice -- wrong tongue"
            if _sl in ("ar", "hi"):
                return False, (f"{_sl.upper()} text on {_vl} voice -- "
                               f"accent-reading lies; needs "
                               f"{_sl.upper()} voice")
            return False, (f"{_sl.upper()} text on {_vl} voice -- reads a "
                           f"language it does not own; needs {_sl} script")
        # Auto-fix Arabizi in Latin-script lines before validation
        _fixed = []
        for _t in (texts or []):
            _s = str(_t or "")
            if _s.strip():
                _fixed.append(_arabizi_to_arabic(_s))
            else:
                _fixed.append(_s)
        _hits = _arabizi_hits(_fixed) if _sl == "en" else []
        # Arabizi hides in Latin-script lines of AR-intended videos;
        # flag when chat numerals ride majority-Latin lines.
        if not _hits and _vl == "ar":
            _hits = _arabizi_hits(_fixed)
        if _hits:
            return False, ("arabizi auto-fix incomplete -- "
                           f"retranslate: {'; '.join(_hits)[:120]}")
        return True, f"{_sl} text on {_vl} voice -- tongues match (arabizi fixed)"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


# A translated edition is gated twice: once on the English intent (every
# English-calibrated tooth) and once on the tongue actually rendered. These
# are the teeth that can only be read off the rendered lines -- they ask "is
# this the Arabic the owner paid for", a question an English script cannot
# answer.
TONGUE_ONLY = ("evidence", "handshake", "audio", "silence", "no_repeat")


def merge_tongue_checks(en_checks, rendered_checks):
    """Intent teeth in English, tongue teeth in the language spoken.

    Measured 2026-11-04 on the first complete Arabic edition: the merge took
    arabic_dialect from the ENGLISH pass. Handed English lines, that tooth
    finds no Arabic at all, so it answered "reads as MSA (0 formal words, 0
    Egyptian markers)" and parked the video -- while the very same lines, in
    Arabic, handed to the same tooth read "Egyptian (2 markers)" and passed.
    The empty result was read as a defect in the script; it was a defect in
    which script the tooth was shown. arabic_tashkeel, arabic_pacing and
    arabic_vowel_quality were failing the same way in silence: with zero
    Arabic lines in front of them they report "ok" vacuously, so the gate
    praised a tongue it had never looked at.

    So: any tooth whose name says which mouth it reads is taken from the
    rendered pass; the rest of the teeth, and only those, come from the
    English pass. Never raises. A tongue tooth the rendered pass never
    computed keeps the English answer -- the caller decides whether an
    absent tooth is a skip or a park.
    """
    try:
        merged = dict(en_checks or {})
        _ren = rendered_checks or {}
        for _k, _v in _ren.items():
            _name = str(_k)
            if (_name.startswith(("arabic_", "hindi_")) or _name in TONGUE_ONLY):
                merged[_name] = _v
        return merged
    except Exception:  # noqa: BLE001
        return dict(en_checks or {})




def evidence_check(script, topic="", final_title=""):
    try:
        from research_engine import require_storyboard
        _, review = require_storyboard(script, topic or None, final_title or None)
        return {"ok": True, "detail": "Human-attested claims and source intervals; not an automated fact-check",
                "storyboard_sha256": review["storyboard_sha256"],
                "reviewer": review["reviewer"]}
    except Exception as exc:
        return {"ok": False, "detail": f"EVIDENCE REQUIRED: {exc}"[:240]}


def fatal_teeth(failed):
    """Which of a failed-tooth list may hold a ship back.

    The list is kept by main.py (its SCRIPT_TRUTH_TEETH plus the teeth that
    measure the FILE, not the writing) -- this file's own header says the veto
    list lives there, so it is read from there instead of copied and the two
    cannot drift. Lazy import, because main.py imports this module. An
    unreadable law fails CLOSED: every tooth stays fatal, which is exactly the
    behaviour before 2026-12-16, never a free pass.
    """
    try:
        from main import merge_teeth_split as _msFT
        _fatal, _ = _msFT(failed)
        return list(_fatal)
    except Exception:  # noqa: BLE001
        return [str(x) for x in (failed or [])]


def evaluate(script, cuts, vo_timings, final_path, voice="",
             fell_back=False, niche="Finance", topic="",
             final_title=""):
    """Full gate. Returns dict with verdict PASS|FAIL + checks + telemetry.
    Writes nothing (caller persists .gate.json). Never raises."""
    checks, tele = {"evidence": evidence_check(script, topic, final_title)}, {}
    try:
        texts = [str(l.get("text", "")) for l in (script or [])]
        ok, det = _hook_ok(texts, niche, topic, script=script)
        checks["hook_30s"] = {"ok": ok, "detail": det}
    except Exception as e:  # noqa: BLE001
        checks["hook_30s"] = {"ok": False, "detail": str(e)[:120]}
    # B59: deterministic shape runs before taste at the post-render gate too.
    _title_eval = final_title or topic or ""
    _sl2, _lw2 = ("unknown", [])
    try:
        from content_gen import title_lint as _lintT
        _sl2, _lw2 = _lintT(_title_eval)
    except Exception as e:  # noqa: BLE001
        _sl2, _lw2 = "unknown", [f"lint import failed: {e}"[:100]]
    checks["title_lint"] = {
        "ok": _sl2 != "fail",
        "detail": ("shape ok" if _sl2 == "pass" else
                   ("; ".join(_lw2)[:160] if _sl2 == "fail"
                    else f"lint dark: {'; '.join(_lw2)[:110]} "
                         f"(not counted as a defect)"))}
    if _sl2 == "unknown":
        try:
            from safe_state import guard_unknown as _guT
            _guT("gate.title_shape", "note", "; ".join(_lw2)[:120])
        except Exception:  # noqa: BLE001
            pass
    try:
        from content_gen import title_taste as _taste
        _tok, _treas = _taste(_title_eval)
        checks["title_taste"] = {
            "ok": bool(_tok),
            "detail": "tasty" if _tok else "; ".join(_treas)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["title_taste"] = {"ok": False, "detail": str(e)[:120]}
    # Q-2 Tooth 4: voice-text handshake. Wrong tongue or Arabizi FAILs.
    try:
        _hok, _hdet = _handshake(texts, voice)
        checks["handshake"] = {"ok": bool(_hok), "detail": _hdet[:160]}
    except Exception as e:  # noqa: BLE001
        checks["handshake"] = {"ok": False, "detail": str(e)[:120]}
    # Q-2 Arabic-specific gates (only for AR voice/text)
    try:
        _sl = _script_lang(texts)
        _vl = _voice_lang(voice)
        if _sl == "ar" or _vl == "ar":
            # Arabic mark presence only. This cannot judge vowel correctness
            # or prove Egyptian pronunciation to a listener.
            try:
                import re as _reAR
                _bare_ar = 0
                _total_ar = 0
                _tashkeel_total = 0
                for _ln in texts:
                    _ln_s = str(_ln or "")
                    if not _ln_s.strip():
                        continue
                    _has_ar = bool(_reAR.search(r"[\u0600-\u06FF]", _ln_s))
                    if _has_ar:
                        _total_ar += 1
                        _marks = sum(1 for c in _ln_s if "\u064b" <= c <= "\u0652")
                        _tashkeel_total += _marks
                        if _marks == 0:
                            _bare_ar += 1
                if _total_ar > 0 and _bare_ar > 0:
                    checks["arabic_tashkeel"] = {
                        "ok": False,
                        "detail": f"bare lines {_bare_ar}/{_total_ar} (every line needs a mark)"}
                elif _total_ar > 0 and _tashkeel_total < 5:
                    checks["arabic_tashkeel"] = {
                        "ok": False,
                        "detail": f"total marks {_tashkeel_total} (min 5)"}
                else:
                    checks["arabic_tashkeel"] = {
                        "ok": True,
                        "detail": "mark presence only; pronunciation unverified"}
            except Exception as e:  # noqa: BLE001
                checks["arabic_tashkeel"] = {"ok": False, "detail": str(e)[:120]}
            # Arabic Dialect Consistency: the tongue the owner asked for
            try:
                _okD, _detD = _dialect_tooth(texts)
                checks["arabic_dialect"] = {"ok": bool(_okD),
                                             "detail": str(_detD)[:160]}
            except Exception as e:  # noqa: BLE001
                checks["arabic_dialect"] = {"ok": False, "detail": str(e)[:120]}
            # Arabic Pacing: MSA ~130-140 WPM (not English 150-170)
            try:
                _ar_chars = sum(len(str(t or "").replace(" ", "")) for t in texts if _script_lang([t]) == "ar")
                _ar_words = _ar_chars / 5.0 if _ar_chars > 0 else 0
                _ar_dur = sum(float(c.get("dur", 0)) for c in (cuts or []) if c.get("dur"))
                if _ar_dur > 0 and _ar_words > 0:
                    _wpm = _ar_words / (_ar_dur / 60.0)
                    if _wpm > 150:
                        checks["arabic_pacing"] = {"ok": False, "detail": f"AR {_wpm:.0f} WPM > 150 (MSA target 130-140)"}
                    elif _wpm < 110:
                        checks["arabic_pacing"] = {"ok": False, "detail": f"AR {_wpm:.0f} WPM < 110 (too slow)"}
                    else:
                        checks["arabic_pacing"] = {"ok": True, "detail": f"{_wpm:.0f} WPM"}
                else:
                    checks["arabic_pacing"] = {"ok": True, "detail": "no AR duration"}
            except Exception as e:  # noqa: BLE001
                checks["arabic_pacing"] = {"ok": False, "detail": str(e)[:120]}
            # Arabic mark coverage only; not acoustic or vowel-quality proof.
            try:
                _bare_lines = 0
                _total_ar_lines = 0
                for _ln in texts:
                    if _script_lang([_ln]) == "ar":
                        _total_ar_lines += 1
                        _marks = sum(1 for c in str(_ln) if "\u064b" <= c <= "\u0652")
                        if _marks == 0:
                            _bare_lines += 1
                if _total_ar_lines > 0 and _bare_lines > 0:
                    checks["arabic_vowel_quality"] = {
                        "ok": False,
                        "detail": f"bare lines {_bare_lines}/{_total_ar_lines} (no tashkeel)"}
                else:
                    checks["arabic_vowel_quality"] = {
                        "ok": True,
                        "detail": "mark presence only; vowel correctness unverified"}
            except Exception as e:  # noqa: BLE001
                checks["arabic_vowel_quality"] = {"ok": False, "detail": str(e)[:120]}
            # Add Arabic checks to teeth
    except Exception as e:  # noqa: BLE001
        pass
    # H-3 niche allowlist. This was a hard-coded set of four money lanes, and
    # it silently PARKed every other lane the writer already supported (fitness,
    # food, movies, stories) -- a gate that disagrees with the picker does not
    # protect the channel, it shrinks it. The allowlist now rides director.NICHES,
    # the same tuple the pick rotates, so a lane either exists everywhere or
    # nowhere. Measured 2026-12-16: the gate was the last money-only lock.
    try:
        from director import NICHES as _LANES
        _allowed = {str(n or "").strip().lower() for n in _LANES if n}
    except Exception:  # noqa: BLE001
        _allowed = {"finance", "business", "tech", "motivation"}
    try:
        _nn = str(niche or "").strip().lower()
        if _nn in _allowed:
            checks["niche"] = {"ok": True,
                               "detail": f"{niche} on-channel"}
        else:
            checks["niche"] = {"ok": False, "detail":
                               f"'{niche}' not a lane the director rotates"
                               f" -- PARK"}
            try:
                from failreceipt import emit as _emitN
                _emitN("gate", f"off-niche PARK: {niche}",
                       "diet receipt filed", -1.0,
                       str(topic or "")[:60])
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        checks["niche"] = {"ok": False, "detail": str(e)[:120]}
    # P-4 readability: title + thumb + first line in 3s or rework. The
    # thumb audit already ran (sidecar); "type too small" fails the
    # tooth, the rest is telemetry. Title/first-line ride title/hook.
    try:
        import json as _jsT
        import os as _oT
        _rok, _rdet = True, "no thumb audit on file"
        _mpT = _oT.path.splitext(str(final_path or ""))[0] + ".meta.json"
        try:
            _ta = (_jsT.loads(open(_mpT, encoding="utf-8").read())
                   or {}).get("thumb_audit", {}) or {}
        except Exception:  # noqa: BLE001
            _ta = {}
        if _ta:
            _iss = [str(_i).lower() for _i in (_ta.get("issues", []) or [])]
            _bad = [i for i in _iss if "too small" in i or
                    "unreadable" in i]
            if _bad:
                _rok, _rdet = False, "rework: " + "; ".join(_bad)[:120]
            else:
                _rdet = f"thumb {_ta.get('score', '?')}/100, legible"
        checks["readability"] = {"ok": bool(_rok), "detail": _rdet[:160]}
    except Exception as e:  # noqa: BLE001
        checks["readability"] = {"ok": False, "detail": str(e)[:120]}
    # P-2 credibility beat (NOW, not gated): the proof line must carry
    # a number or a known entity. Slow, cheap, catches invented proof.
    # UNSTOCK-1: proof found by section label, not position (skeletons
    # rotate — texts[6] is not always proof anymore).
    try:
        import re as _reC
        _proof = ""
        try:
            _pls = [str((l or {}).get("text", "")) for l in (script or [])
                    if str((l or {}).get("section", "")) == "proof"]
            _proof = " ".join(_pls)
        except Exception:  # noqa: BLE001
            pass
        if not _proof:
            _proof = " ".join(str(t or "") for t in (texts or [])[6:7])
        _ck, _cdet = proof_credibility(_proof, topic)
        checks["credibility"] = {"ok": bool(_ck), "detail": str(_cdet)[:150]}
    except Exception as e:  # noqa: BLE001
        checks["credibility"] = {"ok": False, "detail": str(e)[:120]}
    # P-2 date gate: cadence quota, custom graphics, full commodity
    # activate 2026-10-07+ (retention correlation sets quotas). Before
    # that they stay telemetry -- teeth without data are doctrine.
    try:
        import datetime as _dtG
        _live = _dtG.date.today() >= _dtG.date(2026, 10, 7)
    except Exception:  # noqa: BLE001
        _live = False
    _durs, _cp30 = [], 0.0
    if _live:
        # Count the cuts BEFORE the tooth reads them. Measured 2026-12-16 on
        # the shipped swing short: its receipt said "0/30s off quota" about a
        # 29.03s video whose cut list was already in the argument, because the
        # block below filled tele["cadence"] twenty lines after this one read
        # it. Every receipt carried that zero, and every one of them was wrong.
        _durs = [float((c or {}).get("dur", 0) or 0) for c in (cuts or [])
                 if isinstance(c, dict)]
        _span = sum(_durs) or 1.0
        _cp30 = round(len(_durs) * 30.0 / _span, 1)
        if _durs:
            tele.setdefault("cadence", {})
            if not (tele.get("cadence", {}) or {}).get("cuts_per_30s"):
                tele["cadence"] = dict(tele.get("cadence", {}) or {},
                                       cuts=len(_durs), cuts_per_30s=_cp30)
        try:
            _cad = (tele.get("cadence", {}) or {}).get("cuts_per_30s", 0)
            if 6 <= float(_cad or 0) <= 14:
                checks["cadence"] = {"ok": True,
                                     "detail": f"{_cad}/30s in quota"}
            elif not float(_cad or 0):
                # No cut list is not a slow video; it is an unmeasured one.
                # Kept out of `failed` for the same reason the truth teeth
                # stay honest: a number the machine never read cannot be a
                # complaint about the file.
                checks["cadence"] = {"ok": True, "measured": False,
                                     "detail": "NOT MEASURED: no cut list"}
            else:
                checks["cadence"] = {"ok": False,
                                     "detail": f"{_cad}/30s off quota"}
        except Exception as e:  # noqa: BLE001
            checks["cadence"] = {"ok": False, "detail": str(e)[:120]}
        try:
            _gfx = ((tele.get("graphics", {}) or {}).get("custom_id")
                    or None)
            checks["graphics"] = {"ok": bool(_gfx), "detail":
                                  str(_gfx or "no custom visual")[:120]}
        except Exception as e:  # noqa: BLE001
            checks["graphics"] = {"ok": False, "detail": str(e)[:120]}
        try:
            _com = tele.get("commodity", {}) or {}
            _miss = [k for k, v in _com.items()
                     if v is False or v in ("unknown",)]
            # voice/rotation + named_source pending are known opens.
            _miss = [m for m in _miss if m not in (
                "voice", "named_source")]
            checks["commodity"] = {"ok": not _miss, "detail":
                                   "full" if not _miss
                                   else f"missing: {_miss}"[:120]}
        except Exception as e:  # noqa: BLE001
            checks["commodity"] = {"ok": False, "detail": str(e)[:120]}
    # MEGA-D story logic: chained beats, twist/payoff ending, purple
    # cap. Slop's last hiding place (pretty nonsense passing
    # mechanics) gets smoked here, pre-ship.
    try:
        _cok, _cdet = _story_chain(texts)
        checks["story_chain"] = {"ok": bool(_cok), "detail": _cdet[:160]}
    except Exception as e:  # noqa: BLE001
        checks["story_chain"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _twok, _twdet = _twist_payoff(texts, topic)
        checks["twist"] = {"ok": bool(_twok), "detail": _twdet[:160]}
    except Exception as e:  # noqa: BLE001
        checks["twist"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _pok, _pdet = _purple_cap(texts)
        checks["purple"] = {"ok": bool(_pok), "detail": _pdet[:160]}
    except Exception as e:  # noqa: BLE001
        checks["purple"] = {"ok": False, "detail": str(e)[:120]}
    try:
        ok, hits = _repeat_scan(cuts)
        checks["no_repeat"] = {"ok": ok, "detail":
                               "clean" if ok else f"reused: {hits}"}
    except Exception as e:  # noqa: BLE001
        checks["no_repeat"] = {"ok": False,
                               "detail": f"NOT MEASURED: {str(e)[:110]}"}
        _gate_dark("gate.no_repeat", e)
    try:
        from qa_engine import check_final_audio as _cfa
        ok, det = _cfa(str(final_path))
        checks["audio"] = {"ok": bool(ok), "detail": str(det)[:160]}
        if not ok and str(det).startswith("NOT MEASURED"):
            _gate_dark("gate.audio", det)
    except Exception as e:  # noqa: BLE001
        checks["audio"] = {"ok": False,
                           "detail": f"NOT MEASURED: {str(e)[:110]}"}
        _gate_dark("gate.audio", e)
    try:
        # The silence tooth listens to the file that ships: the pauses a
        # viewer swipes through are inserted at render time, so the raw VO
        # track can never show them.
        ok, det = _silence_scan(vo_timings, len(texts), final_path)
        checks["silence"] = {"ok": ok, "detail": det}
    except Exception as e:  # noqa: BLE001
        checks["silence"] = {"ok": False,
                             "detail": f"NOT MEASURED: {str(e)[:110]}"}
        _gate_dark("gate.silence", e)
    try:
        tele["cadence"] = dict(tele.get("cadence", {}) or {},
                               cuts=len(_durs), cuts_per_30s=_cp30,
                               overlays_per_30s=0.0,
                               note="cuts counted from the render; the "
                                    "machine has no zoom or overlay builder, "
                                    "so no motion is claimed that was not "
                                    "made")
        tele["graphics"] = {"custom_id": None,
                            "note": "no builder exists; demand waits"}
        tele["voice"] = {"rendered": voice, "fell_back": fell_back,
                         "note": "rotation is policy, not a bug"}
        _srcs = ""
        try:
            from research_engine import sources_read as _srC
            _srcs = str(_srC(topic or "") or "")
        except Exception:  # noqa: BLE001
            _srcs = ""
        tele["commodity"] = {
            "named_source": _srcs or "none read (topic unresearched)",
            "voice": voice or "unknown",
            "no_stock_repeat": checks["no_repeat"]["ok"],
            "one_custom_visual": False}
    except Exception as e:  # noqa: BLE001
        tele["error"] = str(e)[:120]
    teeth = ["hook_30s", "no_repeat", "audio", "silence",
             "title_taste", "title_lint", "handshake", "story_chain",
             "twist",
             "purple", "readability", "credibility", "niche", "promise",
             "cta", "arithmetic", "action_floor", "story_homework",
             "fiction_label", "source_authority", "lived_claim",
             "named_subject", "unsourced_beat", "reasoning_leak",
             # A line about the source film is the same class of note-to-self:
             # measured 2026-12-17, "This YouTube short runs 552.1 seconds"
             # aired, and every tooth above liked it -- it is accurate, sourced
             # and about a subject, just not the one the viewer came for.
             "source_echo",
             # The picture was judged against the sentence, or nothing says it
             # was. Post-render only -- the sheet exists after the cut.
             "pairing",
             # ...and a model that reads the picture, not the embedding, agrees
             # the frame belongs under this sentence. See eyes_floor.
             "eyes",
             # ...and the words burned into the frame are the words being spoken,
             # whole, and not printed over each other. See text_floor.
             "text"]
    # The four Arabic teeth are computed inside the block that reads the
    # script's own language, so only the checks that actually ran can count --
    # asking for a key that isn't there would park every English video. Until
    # 2026-11-03 that list was written to globals()["teeth"] while `teeth` here
    # is a local: the Arabic checks were measured, recorded in the receipt and
    # never read by the verdict.
    teeth = teeth + [k for k in ("arabic_tashkeel", "arabic_dialect",
                                 "arabic_pacing", "arabic_vowel_quality")
                     if k in checks]
    # The biography tooth, again post-merge: the English teeth ran before
    # the render, but an edition rewrites the lines, so the shipped file
    # gets judged on the words that actually air.
    try:
        _fok2, _fdet2 = checks_first_person(script, texts)
        checks["lived_claim"] = {"ok": bool(_fok2),
                                 "detail": str(_fdet2)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["lived_claim"] = {"ok": False, "detail": str(e)[:120]}
    # The naming tooth, again on the shipped words: an edition can rename a
    # person, and only the file that airs is what anybody can screenshot.
    try:
        _nok2, _ndet2 = named_subject_grounding(script, topic, niche,
                                          final_title)
        checks["named_subject"] = {"ok": bool(_nok2),
                                   "detail": str(_ndet2)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["named_subject"] = {"ok": False, "detail": str(e)[:120]}
    # The shelf tooth on the shipped words: an edition can drop the one line
    # that came from a page, and the file that airs is what anybody can check.
    try:
        _uok2, _udet2 = unsourced_beats(script, topic, niche)
        checks["unsourced_beat"] = {"ok": bool(_uok2),
                                    "detail": str(_udet2)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["unsourced_beat"] = {"ok": False, "detail": str(e)[:120]}
    # HELPFULNESS-2 actionability NOW (not 10/07), enforced at ship through
    # teach_floor: the critic's read of the draft when it has one, the
    # numeric floor otherwise. Stranger-do-test: an unknown human does step
    # 1 blind from the script or PARK.
    try:
        _ok, _det = teach_floor(script, texts, topic, niche)
        checks["action_floor"] = {"ok": bool(_ok), "detail": str(_det)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["action_floor"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _hwk, _hwd = story_homework_floor(script, texts, niche, topic)
        checks["story_homework"] = {"ok": bool(_hwk),
                                    "detail": str(_hwd)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["story_homework"] = {"ok": False, "detail": str(e)[:120]}
    # The fiction door, on the words that actually air: an edition can drop the
    # one sentence that said the thing was invented, and the file that airs is
    # the only copy anybody can be blamed for.
    try:
        _fok3, _fdet3 = fiction_label_floor(script, texts, topic)
        checks["fiction_label"] = {"ok": bool(_fok3),
                                   "detail": str(_fdet3)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["fiction_label"] = {"ok": False, "detail": str(e)[:120]}
    # The authority door on the shipped words: the file that airs is the one
    # somebody can screenshot, and a witness claim is only as good as the page.
    try:
        _aok3, _adet3 = source_authority_floor(script, texts, topic, niche)
        checks["source_authority"] = {"ok": bool(_aok3),
                                      "detail": str(_adet3)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["source_authority"] = {"ok": False, "detail": str(e)[:120]}
    # B36, on the words that actually air: an edition rewrites lines, and a
    # translation can carry the source's deliberation across with it.
    try:
        _lok2, _ldet2 = reasoning_leak_floor(script, texts)
        checks["reasoning_leak"] = {"ok": bool(_lok2),
                                    "detail": str(_ldet2)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["reasoning_leak"] = {"ok": False, "detail": str(e)[:120]}
    # A line about the source film is not a line about the subject, and an
    # edition or a translation can put one in after the first gate saw none.
    try:
        _eok2, _edet2 = source_echo_floor(script, texts)
        checks["source_echo"] = {"ok": bool(_eok2),
                                 "detail": str(_edet2)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["source_echo"] = {"ok": False, "detail": str(e)[:120]}
    # The pairing door. The film asserts, by airing, that this picture shows
    # this sentence; if nothing on this machine looked at the two together, the
    # assertion was never checked and the receipt may not say otherwise. See
    # pairing_floor for what the cut cosine can see and what it cannot.
    try:
        _pf = pairing_floor(final_path, script=script)
        checks["pairing"] = {"ok": bool(_pf["ok"]),
                             "detail": str(_pf["detail"])[:160],
                             "rows": _pf["rows"], "unjudged": _pf["unjudged"],
                             "query_drift": _pf["drift"]}
    except Exception as e:  # noqa: BLE001
        checks["pairing"] = {"ok": False, "detail": str(e)[:120]}
    # The eyes door, after the number door: pairing says a comparison happened,
    # this says the comparison was right. Bounded by EYES_BUDGET_S so a gate can
    # stall the ship but never the shift, and the model is released afterwards --
    # a GB of weights parked in the shift process is RAM the next render needs.
    try:
        _ey = eyes_floor(final_path, script=script)
        checks["eyes"] = {"ok": bool(_ey["ok"]), "detail": str(_ey["detail"])[:200],
                          "judged": _ey["judged"], "vetoes": _ey["vetoes"],
                          "recorded": _ey["recorded"]}
    except Exception as e:  # noqa: BLE001
        checks["eyes"] = {"ok": False, "detail": str(e)[:120]}
    # The text door. The eyes ask whether the picture matches the sentence; only
    # a reader can say whether the words burned on the frame ARE that sentence,
    # whole, and not printed over something else. 5.7 s a film, no model weights.
    try:
        _tx = text_floor(final_path)
        checks["text"] = {"ok": bool(_tx["ok"]), "detail": str(_tx["detail"])[:200],
                          "vetoes": _tx["vetoes"], "recorded": _tx["recorded"]}
    except Exception as e:  # noqa: BLE001
        checks["text"] = {"ok": False, "detail": str(e)[:120]}
    # UNSTOCK-2 arithmetic-proof: a figure needs a page that said it -- and
    # since B39, said it ABOUT the thing the line names. The rule lives in
    # one function now, read by both gates and by main.py's repair queue,
    # because two hand-kept copies of "is this number evidence" is exactly
    # how a real 1965 receipted a fake eBay fee guide.
    try:
        _aok, _adet = arithmetic_verdict(script, topic, final_path)
        checks["arithmetic"] = {"ok": bool(_aok), "detail": str(_adet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["arithmetic"] = {"ok": False, "detail": str(e)[:120]}
    # LISTEN P4 ask: one CTA per video. Zero CTAs convert nothing;
    # two CTAs convert half each. The cta section exists exactly once.
    try:
        _ctas = sum(1 for l in (script or [])
                    if str((l or {}).get("section", "")) == "cta")
        if _ctas == 1:
            checks["cta"] = {"ok": True, "detail": "one CTA"}
        else:
            checks["cta"] = {"ok": False, "detail":
                             f"{_ctas} cta sections (need exactly 1)"}
    except Exception as e:  # noqa: BLE001
        checks["cta"] = {"ok": False, "detail": str(e)[:120]}
    # LISTEN P2 promise: one doable move + proof + timestamps pre-ship.
    # A video that promises nothing teaches nothing — the move rides
    # the action tooth, proof rides its section, timestamps ride the
    # measured VO. All three or rework.
    try:
        _move, _proof_ok, _ts_ok = False, False, False
        try:
            from content_gen import action_scores as _actP
            _scores = _actP([{"text": t, "section": "step"}
                             for t in texts]) or []
            _move = any(float(_s or 0) >= 1 for _s in _scores)
        except Exception:  # noqa: BLE001
            pass
        try:
            _secs = [str((l or {}).get("section", "")) for l in
                     (script or [])]
            _proof_ok = "proof" in _secs
        except Exception:  # noqa: BLE001
            pass
        try:
            _ts_ok = bool(vo_timings) and sum(
                float(_d or 0) for _d in vo_timings) > 0
        except Exception:  # noqa: BLE001
            pass
        if _move and _proof_ok and _ts_ok:
            checks["promise"] = {"ok": True,
                                 "detail": "doable move + proof + "
                                           "timestamps"}
        else:
            _missing = [k for k, v in
                        (("move", _move), ("proof", _proof_ok),
                         ("timestamps", _ts_ok)) if not v]
            checks["promise"] = {"ok": False, "detail":
                                 "missing: " + ",".join(_missing)}
        # P3 display-fit telemetry (not a tooth): winners live past 55.
        try:
            from content_gen import display_fit as _dfP
            tele["display_fit"] = _dfP(final_title or topic or "")
        except Exception:  # noqa: BLE001
            pass
        # O-2 first-frame telemetry (never a tooth): faces vary by
        # niche; motion + method-6s ride for the 10/07 join.
        try:
            from thumbnail_engine import first_frame_audit as _ffa
            tele["first_frame"] = _ffa(final_path, cuts, script,
                                       vo_timings)
        except Exception:  # noqa: BLE001
            pass
        # P8f: does the picture under the first two seconds agree with the
        # sentence being spoken? Reported, never enforced -- see
        # visual_handshake.
        try:
            tele["first_2s"] = visual_handshake(cuts, script, final_path)
        except Exception as e:  # noqa: BLE001
            tele["first_2s"] = {"note": f"skipped: {str(e)[:80]}"}
        # P8c: same two research laws the pre-render teeth report, so the
        # join sees one row per video whether it shipped or parked.
        try:
            from content_gen import (hook_gap as _gapE, hook_family as _famE,
                                     title_shape as _tshE,
                                     search_open as _soE,
                                     search_open_score as _sosE,
                                     ContentGenerator as _CGE)
            _hk = texts[0] if texts else ""
            _mt, _ = _method_line(script, texts)
            try:
                _payE = bool(_CGE(niche or "Finance")._payoff_ok(
                    _mt, topic or ""))
            except Exception:  # noqa: BLE001
                _payE = False
            tele["hook_gap"] = {"family": _famE(_hk),
                                "opens_on": _gapE(_hk),
                                "method_pays_off": _payE,
                                "both": bool(_gapE(_hk)) and _payE,
                                "enforced": False}
            tele["title_shape"] = {
                "shape": _tshE(final_title or topic or ""),
                "research": "questions ~0.82x on millions of titles",
                "enforced": False}
            _tt = final_title or topic or ""
            tele["search_door"] = {
                "title_tags": _soE(_tt), "hook_tags": _soE(_hk),
                "doors": _sosE(_tt),
                "measured": "day-2 survival 28.6% vs 15.4% on openers "
                            "under 10 views (this channel, 2026-11-05)",
                "enforced": False}
        except Exception as e:  # noqa: BLE001
            tele.setdefault("error", str(e)[:120])
    except Exception as e:  # noqa: BLE001
        checks["promise"] = {"ok": False, "detail": str(e)[:120]}
    # Mirrors the loop_chain block in script_teeth: one row per video whether it
    # shipped or parked, so the retention join never has to guess which stage
    # produced the number. Deliberately outside the promise try above -- a
    # telemetry reading must not vanish because an unrelated check raised.
    # Telemetry, not a tooth: loop_chain joins no `teeth` list and never reaches
    # main.SCRIPT_TRUTH_TEETH, so it cannot park a ship.
    try:
        from loops import loop_map as _lmE, summary as _lpSummaryE
        _lvE = _lmE(list(script or []))
        tele["loop_chain"] = {
            k: _lvE.get(k) for k in
            ("measured", "tongue", "beats", "violation_ratio",
             "violating_beats", "loops_opened", "loops_closed", "unresolved",
             "unresolved_slots", "max_open", "chain_ratio", "first_gap_beat",
             "payoff_frac", "answers_less_concrete_than_question",
             # Carried through so a NOT MEASURED row says which table was missing,
             # in the receipt, not only in the prose below it.
             "reason")}
        tele["loop_chain"]["detail"] = _lpSummaryE(_lvE)
        tele["loop_chain"]["enforced"] = False
    except Exception as e:  # noqa: BLE001
        tele["loop_chain"] = {"measured": False,
                              "detail": "NOT MEASURED: " + str(e)[:110],
                              "enforced": False}
    # Temporal relevance gate: reject stale years (e.g., "2024" in 2026).
    # Viewers trust drops when content feels recycled/outdated.
    try:
        import re as _reTR
        import datetime as _dtTR
        _current_year = _dtTR.date.today().year
        _stale_threshold = _current_year - 1  # anything <= last year is stale
        _all_text = " ".join(str(t or "") for t in (texts or []) + [final_title or ""])
        _years = _reTR.findall(r"\b(20\d{2})\b", _all_text)
        _stale = [int(y) for y in _years if int(y) <= _stale_threshold]
        if _stale:
            _worst = min(_stale)
            checks["temporal_relevance"] = {
                "ok": False,
                "detail": f"stale year {_worst} (current {_current_year}) -- update or park"}
            teeth = teeth + ["temporal_relevance"]
        else:
            checks["temporal_relevance"] = {"ok": True, "detail": "years current"}
    except Exception as e:  # noqa: BLE001
        checks["temporal_relevance"] = {"ok": False, "detail": str(e)[:120]}
        teeth = teeth + ["temporal_relevance"]
    # Kids heuristic: animation/cat/kid signals trigger human-review
    # HOLD (parked, never auto-shipped). COPPA doesn't grade curves --
    # a kids-attractive video ships only after human eyes. Narrow list
    # (baby/toddler/kids/children/nursery/toys/cartoon-for-kids):
    # cats alone are not kids content.
    try:
        import re as _reK
        _kt = ((topic or "") + " " + (final_title or "")).lower()
        _kids = [w for w in
                 ("baby", "toddler", "kids", "children", "nursery",
                  "toys", "cartoon for kids", "for toddlers",
                  "nursery rhyme")
                 if w in _kt]
        if _kids:
            checks["kids"] = {"ok": False, "detail":
                              f"kid signals ({','.join(_kids)[:60]}) -- "
                              f"human-review HOLD, parked"}
            teeth = teeth + ["kids"]
        else:
            checks["kids"] = {"ok": True, "detail": "no kid signals"}
    except Exception as e:  # noqa: BLE001
        checks["kids"] = {"ok": False, "detail": str(e)[:120]}
        teeth = teeth + ["kids"]
    if _live:
        # HONESTY-1 lift-or-nothing: cadence, graphics and commodity
        # enforce only with join-proof (a calibration file the
        # correlation study writes). Tonight there is none: graphics
        # has no builder so every video would FAIL, one_custom_visual
        # is never true, quotas unproven. Teeth without join rows are
        # doctrine, so they stay telemetry. Proxies gate harm; only
        # lift proves help.
        try:
            from gates import P2_TEETH, read_p2_calibration
            _cal = _os.path.join(BASE, "output", ".forge",
                                 "p2_calibration.json")
            _p2 = read_p2_calibration(_cal)
            _calibrated = bool(_p2 and _p2.get("calibrated") is True)
        except Exception as exc:  # noqa: BLE001
            _calibrated = False
            checks["calibration_state"] = {
                "ok": False, "detail": f"P2 calibration invalid: {exc}"[:160]}
            teeth += ["calibration_state"]
            tele["p2_calibration_error"] = str(exc)[:160]
        # Uncalibrated: checks keep their real verdicts as telemetry
        # (visible, never counted). Nothing relabeled, nothing hidden.
        if _calibrated:
            teeth += list(P2_TEETH)
        tele["p2_calibrated"] = bool(_calibrated)
    failed = [k for k in ["evidence", *teeth] if not checks.get(k, {}).get("ok")]
    # MEGA-B living bar: score + hook sub-score against floor 70 and
    # the filed niche average (relative part activates fully on 10/07
    # retention calibration; floor rules today). Below-bar parks with
    # the reason named (hook fails = rework hook only).
    _sc, _hook, _bar_floor, _bar_niche = 0, 0, 70, 70
    _hook_parts = {}
    try:
        _bar = load_bar()
        _bar_floor = int(_bar.get("floor_live",
                                 _bar.get("floor", 70)) or 70)
        _nv = (_bar.get("niche_avg", {}) or {}).get(niche or "Finance",
                                                    _bar_floor)
        _bar_niche = float(_nv.get("mean", _bar_floor)
                           if isinstance(_nv, dict) else _nv)
        _sv = score_video(script, cuts, final_title, topic, niche,
                          voice, checks)
        _sc = int(_sv.get("score", 0))
        _hook = int(_sv.get("hook", 0))
        _hook_parts = _sv.get("hook_parts") or {}
    except Exception:  # noqa: BLE001
        pass
    _bar_hit = max(_bar_floor, _bar_niche if _bar_niche > 0 else 0)
    if _sc and _sc < _bar_hit:
        failed = failed + [f"bar:{_sc}<{round(_bar_hit)}"]
    _hook_floor = 70
    try:
        _hook_floor = int(load_bar().get("hook_floor", 70) or 70)
    except Exception:  # noqa: BLE001
        pass
    if _hook and _hook < _hook_floor:
        # Name the half that actually failed, because a repair pass that is
        # told "rework hook" rewrites the first line and the parked defect was
        # in the second one (measured 2026-12-15, NVIDIA run: hook_ok True,
        # payoff_ok False).
        _which = ("the hook line" if _hook_parts.get("hook_ok") is False and
                  _hook_parts.get("payoff_ok") is not False else
                  "the method line" if _hook_parts.get("payoff_ok") is False
                  else "hook and method")
        failed = failed + [f"hook:{_hook}<{_hook_floor} "
                           f"(rework {_which})"]
    # The verdict belongs to the truth teeth ALONE. Measured on the live ship
    # shift 2026-12-16: a whole video -- built in 179s, every figure tied to a
    # page, audio verified, thumbnail 100/100 -- was parked on
    # ['hook_30s','twist','action_floor','hook:50<70'], and that park is why
    # the channel had no video for 21 days. main.py's B59 block had already
    # decided a shape complaint "must not kill a click" and applied it before
    # the render; the door AFTER the render had no split at all, so the law
    # died exactly where the file was most expensive. Shape names stay in
    # `failed` -- the repair lane and the receipt read them -- but they report,
    # they do not decide. What still decides alone: a claim that cannot be
    # cited, arithmetic that does not tie, a dead or clipped mix, a caption out
    # of sync, a language edition spoken in the wrong dialect, a leak of the
    # machine's own notes, or a title the feed truncates.
    _fatal = fatal_teeth(failed)
    _shape = [str(_x) for _x in (failed or []) if str(_x) not in _fatal]
    _verdict = "FAIL" if _fatal else "PASS"
    return {"verdict": _verdict, "failed": failed, "checks": checks,
            "telemetry": tele, "score": _sc, "hook_score": _hook,
            "fatal": _fatal, "shape": _shape,
            "bar": round(_bar_hit, 1)}


def fatal_title_failure(checks) -> bool:
    """Only title defects the feed or lint can decide, never taste alone."""
    failed = checks.get("failed") or []
    detail = str(((checks.get("checks") or {}).get("title_taste") or {})
                 .get("detail") or "")
    return ("title_lint" in failed
            or ("title_taste" in failed and any(
                word in detail for word in ("feed", "long"))))


def script_teeth(script, niche="Finance", topic="", final_title=""):
    """Pre-render teeth: what evaluate() can be answered from the script
    and the title alone -- no audio, no clips, no thumbnail. The point is
    the money: those three cost quota and time, and 10/08 proved the need
    (4 evening renders, 4 post-merge parks, 0 ships).

    What this reads, in full (the old text of this docstring promised the
    opposite in two places, so here is what the code below actually does):
      hook_30s, title_taste, title_lint, story_chain, twist, credibility,
      action_floor, lived_claim, reasoning_leak AND arithmetic --
      arithmetic included. It was once "excluded by construction" because
      the .claim.json sidecars do not exist before a file does; the rule
      now runs on the research receipts, which do, and the same function
      evaluate() calls is called here, so one rule cannot tighten in one
      place and stay loose in the other (proven: two full renders parked on
      arithmetic 10/10).
    Genuinely excluded, because the artifact does not exist yet:
      no_repeat, audio, silence, purple, readability, promise, cta, niche,
      handshake, kids, temporal_relevance.

    A FAIL here is a prediction, not a verdict: main.py splits these names
    into the teeth that hold a veto (main.SCRIPT_TRUTH_TEETH -- the
    decidable ones: arithmetic, lived_claim, credibility, reasoning_leak,
    title_lint) and the ones that only complain (hook_30s, title_taste,
    story_chain, twist, action_floor), because eight advisory judges in
    series with a solo veto each turned half of all clicks into an error.
    Returns {"ok", "failed", "checks", "telemetry"}. Never raises."""
    import re as _reP
    checks = {"evidence": evidence_check(script, topic, final_title)}
    try:
        texts = [str(l.get("text", "")) for l in (script or [])]
        _ok, _det = _hook_ok(texts, niche, topic, script=script)
        checks["hook_30s"] = {"ok": bool(_ok), "detail": str(_det)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["hook_30s"] = {"ok": False, "detail": str(e)[:120]}
    # Deterministic title defects run before taste: a broken headline must
    # not be promoted because it is quiet. Draft ranking has no title yet,
    # so a search-phrase topic is not judged as one.
    _sl3, _lw3 = ("unknown", [])
    try:
        from content_gen import title_lint as _lintP
        if str(final_title or "").strip():
            _sl3, _lw3 = _lintP(final_title)
        else:
            _sl3, _lw3 = "pass", []
    except Exception as e:  # noqa: BLE001
        _sl3, _lw3 = "unknown", [f"lint import failed: {e}"[:100]]
    checks["title_lint"] = {
        "ok": _sl3 == "pass",
        "detail": ("shape ok" if _sl3 == "pass" else
                   ("; ".join(_lw3)[:160] if _sl3 == "fail"
                    else f"lint dark: {'; '.join(_lw3)[:110]}"))}
    if _sl3 == "unknown":
        try:
            from safe_state import guard_unknown as _guP
            _guP("gate.title_shape_prerender", "note",
                 "; ".join(_lw3)[:120])
        except Exception:  # noqa: BLE001
            pass
    try:
        from content_gen import title_taste as _tasteP
        if str(final_title or "").strip():
            _tok, _treas = _tasteP(final_title)
        else:
            _tok, _treas = True, []
        checks["title_taste"] = {
            "ok": bool(_tok),
            "detail": ("no final title yet" if not str(final_title or "").strip()
                       else ("tasty" if _tok else "; ".join(_treas)[:160]))}
    except Exception as e:  # noqa: BLE001
        checks["title_taste"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _cok, _cdet = _story_chain(texts)
        checks["story_chain"] = {"ok": bool(_cok), "detail": str(_cdet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["story_chain"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _twok, _twdet = _twist_payoff(texts, topic)
        checks["twist"] = {"ok": bool(_twok), "detail": str(_twdet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["twist"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _proof = ""
        try:
            _pls = [str((l or {}).get("text", "")) for l in (script or [])
                    if str((l or {}).get("section", "")) == "proof"]
            _proof = " ".join(_pls)
        except Exception:  # noqa: BLE001
            pass
        if not _proof:
            _proof = " ".join(str(t or "") for t in (texts or [])[6:7])
        _ck, _cdet = proof_credibility(_proof, topic)
        checks["credibility"] = {"ok": bool(_ck), "detail": str(_cdet)[:150]}
    except Exception as e:  # noqa: BLE001
        checks["credibility"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _ok, _det = teach_floor(script, texts, topic, niche)
        checks["action_floor"] = {"ok": bool(_ok), "detail": str(_det)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["action_floor"] = {"ok": False, "detail": str(e)[:120]}
    try:
        _hwk, _hwd = story_homework_floor(script, texts, niche, topic)
        checks["story_homework"] = {"ok": bool(_hwk),
                                    "detail": str(_hwd)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["story_homework"] = {"ok": False, "detail": str(e)[:120]}
    # The fiction door, pre-render: the cheapest place to learn that a topic was
    # read off a creepypasta page is before a frame is cut, and the repair is
    # one honest sentence, not a re-shoot.
    try:
        _fok3, _fdet3 = fiction_label_floor(script, texts, topic)
        checks["fiction_label"] = {"ok": bool(_fok3),
                                   "detail": str(_fdet3)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["fiction_label"] = {"ok": False, "detail": str(e)[:120]}
    # The authority door, pre-render: buying one more source page is cheap here
    # and impossible after the video is public.
    try:
        _aok3, _adet3 = source_authority_floor(script, texts, topic, niche)
        checks["source_authority"] = {"ok": bool(_aok3),
                                      "detail": str(_adet3)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["source_authority"] = {"ok": False, "detail": str(e)[:120]}
    # B36, pre-render: a line that is the model's own thinking has no
    # possible value to the viewer, so it is a defect and not a taste call.
    try:
        _lok, _ldet = reasoning_leak_floor(script, texts)
        checks["reasoning_leak"] = {"ok": bool(_lok),
                                    "detail": str(_ldet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["reasoning_leak"] = {"ok": False, "detail": str(e)[:120]}
    # Same law, pre-render: the viewer is told the length of a film he is
    # watching instead of a fact about the subject, and no repair makes that a
    # line. The draft buys another one.
    try:
        _eok, _edet = source_echo_floor(script, texts)
        checks["source_echo"] = {"ok": bool(_eok), "detail": str(_edet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["source_echo"] = {"ok": False, "detail": str(e)[:120]}
    # The biography tooth, pre-render: a lie about a life is fixed by
    # rewriting a line, and nothing downstream can.
    try:
        _fok, _fdet = checks_first_person(
            list(script or []) +
            [{"section": "title", "text": str(final_title or "")}])
        checks["lived_claim"] = {"ok": bool(_fok),
                                 "detail": str(_fdet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["lived_claim"] = {"ok": False, "detail": str(e)[:120]}
    # The naming tooth, pre-render: the wide lanes talk about real people,
    # clubs, dynasties and films. A number without a receipt is a weak video;
    # a biography without a source is a false statement about somebody.
    try:
        _nok, _ndet = named_subject_grounding(script, topic, niche,
                                       final_title)
        checks["named_subject"] = {"ok": bool(_nok),
                                   "detail": str(_ndet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["named_subject"] = {"ok": False, "detail": str(e)[:120]}
    # The shelf tooth, pre-render: the naming tooth catches a false name and
    # lets an empty run through. This one asks whether the video says anything
    # about its subject at all, and the answer is available before a frame is
    # rendered, which is the cheap place to learn it.
    try:
        _uok, _udet = unsourced_beats(script, topic, niche)
        checks["unsourced_beat"] = {"ok": bool(_uok),
                                    "detail": str(_udet)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["unsourced_beat"] = {"ok": False, "detail": str(e)[:120]}
    # Pre-render arithmetic: the same function the shipped gate calls, from
    # the same list main.py hands the critic as its repair queue, so a rule
    # cannot be tightened in one place and quietly stay loose in the other.
    # No .claim.json can exist before a file does, so the research receipts
    # are the only proof available here (proven: two full renders parked on
    # arithmetic 10/10). Park the SCRIPT, not the render.
    try:
        _aok2, _adet2 = arithmetic_verdict(script, topic, None)
        checks["arithmetic"] = {"ok": bool(_aok2), "detail": str(_adet2)[:160]}
    except Exception as e:  # noqa: BLE001
        checks["arithmetic"] = {"ok": False, "detail": str(e)[:120]}
    _subset = ["evidence", "hook_30s", "title_taste", "title_lint", "story_chain",
               "twist",
               "credibility", "action_floor", "story_homework", "fiction_label",
               "source_authority", "lived_claim",
               "arithmetic", "named_subject", "unsourced_beat",
               "reasoning_leak", "source_echo"]
    _failed = [k for k in _subset if not checks.get(k, {}).get("ok")]
    # P8c: the two research laws, reported and not enforced. They enter no
    # check and never reach _failed -- hook_30s already decides, and a rule
    # that has not been graded against real retention has no business
    # parking a video. See content_gen.hook_gap for why.
    _tele = {}
    try:
        from content_gen import (hook_gap as _gapP, hook_family as _famP,
                                 title_shape as _tshP,
                                 search_open as _soP,
                                 search_open_score as _sosP)
        _hook0 = texts[0] if texts else ""
        _meth0, _ = _method_line(script, texts)
        try:
            from content_gen import ContentGenerator as _CGP
            _pay = bool(_CGP(niche or "Finance")._payoff_ok(
                _meth0, topic or ""))
        except Exception:  # noqa: BLE001
            _pay = False
        _tele["hook_gap"] = {"family": _famP(_hook0),
                             "opens_on": _gapP(_hook0),
                             "method_pays_off": _pay,
                             "both": bool(_gapP(_hook0)) and _pay,
                             "enforced": False}
        _tele["title_shape"] = {"shape": _tshP(final_title or topic or ""),
                                "research": "questions ~0.82x on "
                                             "millions of titles",
                                "enforced": False}
        _ttP = final_title or topic or ""
        _tele["search_door"] = {
            "title_tags": _soP(_ttP), "hook_tags": _soP(_hook0),
            "doors": _sosP(_ttP),
            "measured": "day-2 survival 28.6% vs 15.4% on openers "
                        "under 10 views (this channel, 2026-11-05)",
            "enforced": False}
    except Exception as e:  # noqa: BLE001
        _tele["error"] = str(e)[:120]
    # The loop chain, reported and never enforced. story_chain above proves the
    # lines share NOUNS; eight noun-linked lines can still be a flat list. This
    # proves each beat OBLIGES the next one. It has no retention correlation yet
    # (1,725 lifetime views across 16 uploads cannot supply one), so it joins no
    # check and cannot reach _failed -- but it lands in the same sidecar that the
    # future correlation reads, which is the only reason to measure it now.
    try:
        from loops import loop_map as _lmP, summary as _lpSummary
        _lv = _lmP(list(script or []))
        _tele["loop_chain"] = {
            k: _lv.get(k) for k in
            ("measured", "tongue", "beats", "violation_ratio",
             "violating_beats", "loops_opened", "loops_closed", "unresolved",
             "unresolved_slots", "max_open", "chain_ratio", "first_gap_beat",
             "payoff_frac", "answers_less_concrete_than_question", "reason")}
        _tele["loop_chain"]["detail"] = _lpSummary(_lv)
        _tele["loop_chain"]["enforced"] = False
        _tele["loop_chain"]["why_unenforced"] = (
            "no retention correlation on this channel yet; unproven "
            "threshold is telemetry, per quality_gate doctrine")
    except Exception as e:  # noqa: BLE001
        _tele["loop_chain"] = {"measured": False,
                               "detail": "NOT MEASURED: " + str(e)[:110],
                               "enforced": False}
    return {"ok": not _failed, "failed": _failed, "checks": checks,
            "telemetry": _tele}


BAR_FILE = _os.path.join(BASE, "output", ".forge", "quality_bar.json")


def load_bar() -> dict:
    """Living QA bar: single source (quality_bar.json carries floor_live
    70, floor_backup 80, owner, effective date). Filed averages until
    10/07 calibrates score->retention. Never raises."""
    try:
        import json as _jsB
        _p = BAR_FILE
        import os as _oB
        if _oB.path.exists(_p):
            return _jsB.loads(open(_p, encoding="utf-8").read()) or {}
    except Exception:  # noqa: BLE001
        pass
    return {"floor": 70, "hook_floor": 70, "niche_avg": {}, "scored": 0}


def score_video(script, cuts, final_title="", topic="",
                niche="Finance", voice="", checks=None):
    """MEGA-B living score 0-100 + hook sub-score 0-100. Text parts
    (hook 25, title 15, rhythm 10, concrete 15, handshake 10 = 75) are
    always measured; check parts (repeat 10, audio 10, silence 5 = 25)
    come from evaluate() when provided, else 0 and noted. Floor 70 is
    reachable on text alone; checks lift the rest. Hook judged
    separately: hook fails = rework hook only. Pure, never raises."""
    import re as _reV
    _parts, _hook_parts = {}, {}
    try:
        texts = [str(l.get("text", "")) for l in (script or [])]
        try:
            from content_gen import ContentGenerator as _CGV
            _cg = _CGV(niche or "Finance")
            _hh = bool(_cg._hook_ok(texts[0], topic or "")) if texts else False
            _pp = bool(_cg._payoff_ok(_method_line(script, texts)[0],
                                 topic or ""))
        except Exception:  # noqa: BLE001
            _hh, _pp = False, False
        _hook_parts = {"hook_ok": _hh, "payoff_ok": _pp}
        _hook_score = (50 if _hh else 0) + (50 if _pp else 0)
        _parts["hook_30s"] = 25 if (_hh and _pp) else (12 if (_hh or _pp)
                                                      else 0)
        try:
            from content_gen import title_taste as _ttV
            _tok, _ = _ttV(final_title or topic or "")
        except Exception:  # noqa: BLE001
            _tok = True
        _parts["title"] = 15 if _tok else 0
        _parts["handshake"] = 10
        try:
            _sl = " ".join(texts).lower()
            _ar = len(_reV.findall(r"[\u0600-\u06FF]", _sl)) >= 5
            _hi = len(_reV.findall(r"[\u0900-\u097F]", _sl)) >= 5
            _v = str(voice or "").lower()
            if (_ar and "arabic" not in _v and not _v.startswith("ar")) or \
                    (_hi and "hi" not in _v and "swara" not in _v):
                _parts["handshake"] = 0
        except Exception:  # noqa: BLE001
            pass
        _parts["no_repeat"] = 0
        _parts["audio"] = 0
        _parts["silence"] = 0
        _note = "text-only"
        if isinstance(checks, dict):
            try:
                if (checks.get("no_repeat", {}) or {}).get("ok"):
                    _parts["no_repeat"] = 10
                if (checks.get("audio", {}) or {}).get("ok"):
                    _parts["audio"] = 10
                if (checks.get("silence", {}) or {}).get("ok"):
                    _parts["silence"] = 5
                _note = "full"
            except Exception:  # noqa: BLE001
                pass
        _sents = [s for t in texts
                  for s in _reV.split(r"[.!?]", t) if s.strip()]
        if _sents:
            _aws = sum(len(s.split()) for s in _sents) / len(_sents)
            _parts["rhythm"] = 10 if 6 <= _aws <= 13 else max(
                0, round(10 - abs(_aws - 9.5)))
        else:
            _parts["rhythm"] = 0
        # "concrete" was digits-only: `_dig` counted lines holding a `\d`. On the
        # 1,511 shipped lines in output/.used_lines.json that left 102 amounts
        # invisible -- "Four plays, zero fluff", "in fourteen days", "مئتين دولار
        # في سبعة أيام" -- because narration is SPOKEN: the voice engine says
        # "eighteen thousand dollars" and the caption file never sees a digit.
        # This is not a rounding detail. `concrete` is 15 of the 100 points, and
        # line 2586 turns the total into the run's own floor: score < max(floor_live,
        # niche_avg) writes `bar:NN<70` into `failed` and the verdict reads FAIL,
        # which is how the repair lane learns the file came in short. It is not a
        # veto at the door -- main.merge_teeth_split files `bar` with the shape
        # opinions, so a below-floor file still goes out (measured 2026-12-16: 11
        # finished videos once sat parked 21 days on exactly that name). The dock
        # bites where it can still be paid for cheap: `_draft_teeth` ranks the raw
        # drafts by these counts before one is chosen. So a script that was
        # in fact concrete got docked up to 15 points for spelling its numbers the
        # way they are read aloud, and lost the draft lottery for it.
        # One source of truth, deliberately: 12111.md found instagram-agent-skill
        # carrying the same fix in hookscore.py while detect.py kept a second,
        # drifted digits-only regex. So this calls loops._qty, it does not copy it.
        try:
            from loops import _qty as _qtyQG
            _dig = sum(1 for t in texts if _qtyQG(t.lower()) > 0)
        except Exception:  # noqa: BLE001
            # A copy without loops.py falls back to the old, harsher count. Kept
            # loud rather than silent: loops.py is in SYNC_FILES precisely because
            # quality_gate reads it, and sync_portable is what enforces that.
            _dig = sum(1 for t in texts if _reV.search(r"\d", t))
        _parts["concrete"] = min(15, _dig * 2)
        _total = sum(_parts.values())
        # `hook_parts` says WHICH half of the hook failed. It was computed and
        # dropped here, so a park could only ever say "rework hook" while the
        # defect sat in the second breath (measured 2026-12-15: hook_ok True,
        # payoff_ok False, park text "(rework hook)").
        return {"score": _total, "hook": _hook_score, "parts": _parts,
                "hook_parts": _hook_parts, "mode": _note}
    except Exception:  # noqa: BLE001
        return {"score": 0, "hook": 0, "parts": {}, "hook_parts": {},
                "mode": "error"}
