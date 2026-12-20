# -*- coding: utf-8 -*-
"""A receipt has to be about the thing the line claims.

Proven 2026-11-06 on the shipped run Testing_the_Cheeto_x_eBay_side_hustle_
20261106_141554. The step line says "Then, set the shipping cost to $0, as
shown in eBay's 1965 fee guide" and the proof line says "Our check of eBay's
1965 fee schedule shows no charge for a $0 sale". eBay opened in 1995, so no
such guide can exist -- and the arithmetic tooth wrote "1 figures receipted
(1 read by research)" anyway, because it was telling the truth: 1965 IS on
that topic's research shelf, in the sentence "In 1965 Frito-Lay merged with
The Pepsi-Cola Company". The number was real; the company under it was not.

The join was a bag of digits. `read_figures` keeps {figure: url} and throws
the sentence away, and `_research_receipts` throws the url away too, so the
only question the tooth could ask was "were these bytes ever printed", which
every invented statistic either passes (steal a neighbour's number) or fails
for the honest reason (no page had it). Measured the same day across the 26
finished videos: 1 mis-attributed and 9 shipping a percentage no page of
their own ever stated -- "78% of markets have $0 entry fees", "73% of units
hit $135k/year", "90% of 0.5 mm gold particles".

So a statistic is now receipted by a SENTENCE, and that sentence has to share
a content word with the line that quotes it. Money and time promises keep the
digit receipt they have always had, so the click rate is untouched wherever a
line is not actually inventing a statistic.
"""
import sys

import research_engine as _RE

FAILED = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if (detail and not cond) else ""))
    if not cond:
        FAILED.append(name)


# The shelf is supplied here, never read from the live .topicfacts folder.
_CHEETO = "Testing the Cheeto x eBay side hustle"
_MARKET = "Selling home-grown vegetables at a farmers market"
_ASSEMBLY = "Assembling flat-pack furniture for other people"
_SHELF = {
    _CHEETO: [
        ("In 1965 Frito-Lay merged with The Pepsi-Cola Company, forming "
         "PepsiCo, the current owner of the Cheetos brand.",
         "https://en.wikipedia.org/wiki/Cheetos"),
        ("Testing The Cheeto X Ebay Side Hustle: $0 to $3k Beside a Job",
         "https://www.youtube.com/watch?v=OuvENH7rm5g"),
    ],
    _MARKET: [
        ("Most farmers markets charge a stall fee between $10 and $50 per "
         "weekend.", "https://www.thespruce.com/farmers-market-fees-1"),
    ],
    _ASSEMBLY: [
        ("Reassembly at your new location follows the same process as "
         "initial assembly, and most people reassemble 40-50% faster the "
         "second time.", "https://www.thespruce.com/flat-pack-reassembly"),
    ],
}
_RE.load_cached = lambda _t: {
    "topic": _t, "facts": [{"text": _tx, "url": _u}
                           for _tx, _u in _SHELF.get(_t, [])]}

from quality_gate import (attribution_bare, arithmetic_verdict,  # noqa: E402
                          content_words, line_figures_bare,
                          unreceipted_figures)


def _s(sec, text):
    return [{"section": sec, "text": text}]


print("\n[1] a true figure credited to the wrong company is not a receipt")
_moved = "Then, set the shipping cost to $0, as shown in eBay's 1965 fee guide."
_bare = attribution_bare(_s("step", _moved), _CHEETO)
check("the moved year is named", len(_bare) == 1, str(_bare))
check("and the receipt says what it was really about",
      _bare and "talking about" in _bare[0][2], str(_bare))
_ok, _det = arithmetic_verdict(_s("step", _moved), _CHEETO)
check("the tooth now fails on it", not _ok, _det)
check("and the paperwork says attribution, not absence",
      "attributed wrong" in _det, _det)
_ok2, _det2 = arithmetic_verdict(
    _s("proof", "Our check of eBay's 1965 fee schedule shows no charge "
                "for a $0 sale."), _CHEETO)
check("the proof line the same video shipped fails too", not _ok2, _det2)

print("\n[2] a year a page really did say about that subject passes")
_honest = ("eBay's 2015 fee guide charges nothing on a sale that never "
           "ships.")
_RE.load_cached = lambda _t: {
    "topic": _t,
    "facts": [{"text": "eBay's 2015 fee guide lists no final value fee for "
                       "an item that never ships.",
               "url": "https://www.ebay.com/help/selling/fees-credits-"
                      "incentives/fees-basic"}]}
check("the rule is not a ban on years",
      attribution_bare(_s("step", _honest), "Any Topic") == [],
      str(attribution_bare(_s("step", _honest), "Any Topic")))
_RE.load_cached = lambda _t: {
    "topic": _t, "facts": [{"text": _tx, "url": _u}
                           for _tx, _u in _SHELF.get(_t, [])]}
check("and on the real shelf, where no page mentions eBay's fees, it still "
      "fails", attribution_bare(_s("step", _honest), _CHEETO) != [],
      "the fixture above was the only receipt")

print("\n[3] an invented statistic is caught by the same rule")
_pct = "78% of markets have $0 entry fees."
_bare3 = attribution_bare(_s("proof", _pct), _MARKET)
check("the percentage nobody published is named", len(_bare3) == 1, str(_bare3))
check("with the honest reason: no page said it",
      _bare3 and _bare3[0][2] == "no page said it", str(_bare3))
_ok3, _det3 = arithmetic_verdict(_s("proof", _pct), _MARKET)
check("and the tooth parks the script on it", not _ok3, _det3)

print("\n[4] a statistic the page did publish sails through")
_real = "Reassembly uses 40-50% faster steps than initial assembly."
check("receipted, same subject, no veto",
      attribution_bare(_s("method", _real), _ASSEMBLY) == [],
      str(attribution_bare(_s("method", _real), _ASSEMBLY)))
_ok4, _det4 = arithmetic_verdict(_s("method", _real), _ASSEMBLY)
check("the tooth agrees", _ok4, _det4)

print("\n[5] what the rule deliberately leaves alone")
for _line in ("Use 10 minutes to scan each page for fees.",
              "Cure the candles for 24 hours before you light one.",
              "List it for $20 and let the buyer collect."):
    check(f"untouched: {_line[:40]}",
          attribution_bare(_s("step", _line), _ASSEMBLY) == [],
          str(attribution_bare(_s("step", _line), _ASSEMBLY)))
check("a topic nobody researched gets no invented veto",
      attribution_bare(_s("proof", _pct), "Kayak Fishing In Cold Water") == [],
      "unresearched means the credibility tooth owns the run")

print("\n[6] the drafter is offered the cut before the gate parks")
_lst = unreceipted_figures(_s("step", _moved), _CHEETO)
check("the repair queue carries the moved year",
      any(_i == 0 for _i, _f in _lst), str(_lst))
_lst4 = unreceipted_figures(_s("method", _real), _ASSEMBLY)
check("and an honest line is never handed to the critic as a defect",
      _lst4 == [], str(_lst4))

print("\n[7] the flattening guard may not defend a number it cannot place")
import main as _m  # noqa: E402
check("the moved citation loses its protection",
      not _m._quantity_is_honest(_moved, _CHEETO))
check("the receipted statistic keeps its protection",
      _m._quantity_is_honest(_real, _ASSEMBLY))
check("and the viewer's own time is not a claim at all",
      _m._quantity_is_honest("Finish 1 piece in 45 min, list it for $50.",
                             _ASSEMBLY))

print("\n[8] one implementation, so the two gates cannot drift again")
import inspect  # noqa: E402
import quality_gate as _qg  # noqa: E402
_src = inspect.getsource(_qg)
check("both arithmetic sites call the shared verdict",
      _src.count("= arithmetic_verdict(") == 2,
      str(_src.count("= arithmetic_verdict(")))
check("and neither keeps its own copy of the figure loop",
      _src.count('for _f in claim_figures(str((_l or {}).get("text", "")))')
      == 1, "the verdict function's own loop")
check("the veto still holds: arithmetic is a truth tooth",
      "arithmetic" in _m.SCRIPT_TRUTH_TEETH, str(_m.SCRIPT_TRUTH_TEETH))

print("\n[9] content words carry the attribution across scripts")
check("Arabic subject words count, so an edition is judged too",
      len(content_words("خُطوة بَيِّعة سلع مستعملة")) >= 2,
      str(content_words("خُطوة بَيِّعة سلع مستعملة")))
check("glue words are not evidence",
      content_words("the most of your") == set(),
      str(content_words("the most of your")))

print("\n[10] a receipt's punctuation is not part of its number")
# Measured 2026-12-16 on the Space Shuttle Atlantis run, which parked at the
# pre-render teeth with "attributed wrong: 1985 (no page said it); 1988 (no
# page said it); 27 of 1988 (no page said it)" -- three refusals about figures
# the topic's own pages print. Two separate faults: the digit token swallowed
# the sentence's full stop, so the page offered "1985." while the line said
# "1985"; and the ratio pattern read the mission designation "STS-27 in 1988"
# as the statistic "27 in 1988".
_ATL = "Space Shuttle Atlantis tile loss"
_RE.load_cached = lambda _t: {
    "topic": _t,
    "facts": [
        {"text": "Its maiden flight was STS-51-J made from October 3 to 7, "
                 "1985.",
         "url": "https://en.wikipedia.org/wiki/Space_Shuttle_Atlantis"},
        {"text": "During the launch of STS-27 in 1988, a piece of insulation "
                 "from the right solid rocket booster struck the orbiter and "
                 "broke more than 700 tiles.",
         "url": "https://en.wikipedia.org/wiki/STS-27"},
        {"text": "The refurbishment took 1,700 hours of labour on the wing "
                 "edges.",
         "url": "https://en.wikipedia.org/wiki/Space_Shuttle_Atlantis"},
    ]}
check("PLANTED: a year the page says before its full stop is not bare",
      attribution_bare(_s("method", "Its maiden flight, STS-51-J, lifted off "
                                    "for October 3 to 7, 1985."), _ATL) == [],
      str(attribution_bare(_s("method", "Its maiden flight, STS-51-J, lifted "
                                        "off for October 3 to 7, 1985."), _ATL)))
check("PLANTED: a mission code plus a date is not a ratio",
      attribution_bare(_s("step", "During STS-27 in 1988, a booster shed "
                                  "insulation, breaking over 700 tiles."),
                       _ATL) == [],
      str(attribution_bare(_s("step", "During STS-27 in 1988, a booster shed "
                                      "insulation, breaking over 700 tiles."),
                           _ATL)))
check("and thousands separators do not split a figure from its receipt",
      attribution_bare(_s("proof", "The wing edges took 1700 hours of labour."),
                       _ATL) == [],
      str(attribution_bare(_s("proof",
                              "The wing edges took 1700 hours of labour."),
                           _ATL)))
check("STILL LETHAL: a year no page prints on this shelf",
      any("1986" in _f for _i, _f, _w in
          attribution_bare(_s("step", "Its maiden flight lifted off in "
                                      "April 1986."), _ATL)),
      str(attribution_bare(_s("step", "Its maiden flight lifted off in "
                                      "April 1986."), _ATL)))
check("STILL LETHAL: a ratio nobody published is still named",
      any("1 in 4" in _f for _i, _f, _w in
          attribution_bare(_s("proof", "Only 1 in 4 tiles survived the next "
                                       "flight."), _ATL)),
      str(attribution_bare(_s("proof", "Only 1 in 4 tiles survived the next "
                                       "flight."), _ATL)))
_ok10, _det10 = arithmetic_verdict(
    _s("step", "During STS-27 in 1988, a booster shed insulation, breaking "
               "over 700 tiles."), _ATL)
check("so the tooth lets the researched line through", _ok10, _det10)
_RE.load_cached = lambda _t: {
    "topic": _t, "facts": [{"text": _tx, "url": _u}
                           for _tx, _u in _SHELF.get(_t, [])]}

print("\n" + ("ALL CHECKS PASS" if not FAILED else f"FAILED: {FAILED}"))
sys.exit(1 if FAILED else 0)
