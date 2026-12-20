# -*- coding: utf-8 -*-
"""The arithmetic tooth must hear a magnitude word as the zeroes.

Proven 2026-11-03 on the GoDaddy Arabic run: the hook said "among 62
million GoDaddy users" and the arithmetic check reported "no
promise-figures", because claim_figures counted PRINTED digits — "62" is
two, under its own three-digit bar. So a line making an industry-scale
claim about the world walked out of the only tooth that exists to stop
invented numbers, while a page about 400 things got stopped. The bar is
the number the viewer HEARS: 62 million is 62000000.
"""
import sys

from quality_gate import claim_figures, receipt_match, _fig_digits

FAILED = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if (detail and not cond) else ""))
    if not cond:
        FAILED.append(name)


print("[1] a magnitude word is part of the figure")
check("62 million reads as 62000000",
      _fig_digits("62 million") == "62000000", _fig_digits("62 million"))
check("1.5k reads as 1500", _fig_digits("1.5k") == "1500",
      _fig_digits("1.5k"))
check("62,000,000 and 62 million are the same number",
      _fig_digits("62,000,000") == _fig_digits("62 million"))
check("the shipped hook is now a claim",
      claim_figures("Need 24/7 help for your site among 62 million "
                    "GoDaddy users?") == ["62 million"],
      str(claim_figures("Need 24/7 help for your site among 62 million "
                        "GoDaddy users?")))

print("\n[2] the viewer's own spend stays out of the tooth")
for _line in ("Wait 2 coats before the next pass.",
              "Give it 10 minutes and check again.",
              "You get a free ticket in 5 seconds, no phone wait."):
    check(f"untouched: {_line[:42]}",
          [c for c in claim_figures(_line)
           if _fig_digits(c) and len(_fig_digits(c)) >= 3
           and "million" in str(c).lower()] == [],
          str(claim_figures(_line)))

print("\n[3] a receipt may say the figure a different way")
check("62 million matches a page that wrote 62,000,000",
      receipt_match("62 million", ["62,000,000"]))
check("62 million matches a page that wrote 62 million",
      receipt_match("62 million", ["62 million"]))
check("over 200 still matches 200+", receipt_match("200+", ["over 200"]))

print("\n[4] and must not match a DIFFERENT magnitude")
check("a million claim is not covered by a thousand page",
      not receipt_match("62 million", ["62 thousand"]),
      "false pass")
check("a million claim is not covered by a bare 62",
      not receipt_match("62 million", ["62"]), "false pass")
check("an unreceipted industry figure is refused outright",
      not receipt_match("3 billion", ["2023", "62 million"]))

print("\n[5] the loose tolerance for plain numbers is still loose")
check("1200 rides a page that says 12000 (house tolerance)",
      receipt_match("1200", ["12000"]))

print("\n[6] a price somebody CHARGES is a claim, at any size")
# The shipped GoDaddy Arabic method line promised "$0.20 per request" and
# no page the research step read ever named it. promise_figures only hunts
# income promises and the money exits in claim_figures assumed it had
# judged the figure, so a fabricated vendor price cleared both teeth.
check("the invented price the machine actually shipped is caught",
      claim_figures("Their support ticket costs just $0.20 per request, "
                    "billed monthly.") != [],
      "the invented price walked out of the tooth")
check("GoDaddy charges $9.99 a month is a claim",
      claim_figures("GoDaddy charges $9.99 a month for it.") != [])
check("the pricing page says the fee is $120 is a claim",
      claim_figures("The pricing page says the fee is $120.") != [])
check("a caught price is judged against the receipts",
      not receipt_match("0.20", ["2023", "62 million"]),
      "an invented price found a receipt it should not have")
check("and a researched price is honored",
      receipt_match("0.20", ["$0.20"]))

print("\n[7] the viewer's own outlay is still free")
for _line in ("Spend $20 on ads and watch what comes back.",
              "Sell prints for $10 each and keep the change.",
              "You get a domain for $12 at checkout.",
              "Start 24 7 online business with $0 and 2 hours a night."):
    check(f"untouched: {_line[:44]}",
          [h for h in claim_figures(_line) if "$" in str(h)] == [],
          str(claim_figures(_line)))

print("\n[8] the repair loop stops defending a number it cannot prove")
# The critic's rewrite is only taken when it keeps the original's checkable
# quantity -- and that rule, as written, kept ANY digit. Measured 2026-11-03:
# it rode to the finish line for "Their support ticket costs just $0.20 per
# request", a price nothing in the research named, beating the honest prose
# the critic offered in its place. Sandbox note: the receipts are supplied by
# the test, so this never reads the live .topicfacts cache.
import quality_gate as _qg
import main as _m
_qg._research_receipts = lambda topic: {"2023", "62 million"}
_T = "24:7 Online Business Support With GoDaddy"
check("an unreceipted price loses its protection",
      not _m._quantity_is_honest("Their support ticket costs just $0.20 "
                                 "per request, billed monthly.", _T))
check("a receipted world figure keeps it",
      _m._quantity_is_honest("Over 62 million GoDaddy users call in.", _T))
check("the viewer's own time is not a claim, so it stays protected",
      _m._quantity_is_honest("Finish 1 piece in 45 min, list it for $50.", _T))
_invented = ("Their support ticket costs just $0.20 per request, "
             "billed monthly.")
_honest_prose = "Their support ticket is the only thing they charge for."
check("and the critic's honest prose wins over the invented price",
      _m._repair_better(_invented, _honest_prose, "step", _T, "Business")[0],
      str(_m._repair_better(_invented, _honest_prose, "step", _T, "Business")))
check("while a proven quantity is still defended from flattening",
      not _m._repair_better("Over 62 million GoDaddy users call in.",
                            "Lots of people call GoDaddy for help.",
                            "proof", _T, "Business")[0],
      str(_m._repair_better("Over 62 million GoDaddy users call in.",
                            "Lots of people call GoDaddy for help.",
                            "proof", _T, "Business")))

print("\n[9] a deadline the seller guarantees is a claim at any size")
# Same run, same sentence family: the parked GoDaddy draft promised a
# "24-hour SLA" and an "SLA guaranteed 24-hour response". Both are two-digit
# figures followed by a time unit, so the viewer-spend exemption covered them
# and no receipt was ever asked for a promise the vendor never made -- its
# page says only "we're here to help 24/7".
check("the invented SLA the draft actually wrote is a claim",
      claim_figures("Wait 24-hour SLA; you'll receive email with updates.")
      != [], str(claim_figures("Wait 24-hour SLA; you'll receive email "
                               "with updates.")))
check("a guaranteed response time is a claim",
      claim_figures("Checked GoDaddy FAQ, SLA guaranteed 24-hour response.")
      != [])
check("and so is a support team that answers in two hours",
      claim_figures("Their support team responds within 2 hours.") != [])
check("but a true availability line stays free of the tooth",
      claim_figures("GoDaddy support is there 24/7 when you get stuck.")
      == [])
check("and the viewer's own wait is still not a claim",
      claim_figures("You'll wait 24 hours before the print dries.") == [])
check("a 24-hour promise IS receipted by a page that says within 24 hours",
      receipt_match("24-hour", ["within 24 hours"]))
check("and by a page that fuses the unit: 24hr",
      receipt_match("24-hour", ["24hr"]))
check("but a page that only says 24/7 does not bless a 24-hour deadline",
      not receipt_match("24-hour", ["24/7"]),
      "an availability laundered a deadline")
# The next attempt in the same series invented a reply time and this tooth
# let it through wearing a receipt: the line said "usually 5-7 minutes" and
# the page's only nearby figure was its "7 days" free trial (measured
# 2026-11-03). The digit agreed; the unit did not, and nothing compared them.
check("the promised figure carries its unit into the claim list",
      any("minute" in c for c in claim_figures(
          "When the agent replies (usually 5-7 minutes), type "
          "\"Thanks, issue resolved\" to close chat.")),
      str(claim_figures("When the agent replies (usually 5-7 minutes), "
                        "type \"Thanks, issue resolved\" to close chat.")))
check("a 7-days trial does not receipt a 7-minutes reply time",
      not receipt_match("7 minutes", ["7 days"]),
      "the digit agreed and the unit was ignored")
check("and a 24-hour wait is not receipted by a 7-day trial",
      not receipt_match("24 hours", ["free for 7 days"]))
check("but the same deadline in the same unit still receipts",
      receipt_match("7 minutes", ["replies within 7 minutes"]))
check("and the repair loop will not defend the unproven SLA either",
      not _m._quantity_is_honest("Checked GoDaddy FAQ, SLA guaranteed "
                                 "24-hour response.", _T))

print("\n[7] credibility reads the shelf the research step wrote")
# Proven 2026-11-04 on the thrift-flip run: the proof line "a $20 thrift
# dresser can flip to a $250 statement piece" was parked as an unsourced
# promise while read_figures() held BOTH numbers with the blog's URL next
# to them. The arithmetic tooth already accepts that shelf; credibility
# demanded a name from the 17-item entity list instead, so a sourced
# figure and an invented one looked identical. The shelf is patched here
# rather than read from the live cache -- the same lesson P8f learned, a
# check that reads an ambient file flips green/red with what ran last.
import research_engine as _RE
import quality_gate as _QG

_PROOF = ("A $20 thrift dresser can flip to a $250 statement piece "
          "after a weekend's work.")
_URL = "https://www.sharetown.com/blog/how-to-flip-furniture-for-profit"
_keep_rf = _RE.read_figures
try:
    _RE.read_figures = lambda topic="": {"$20": _URL, "$250": _URL}
    _ok, _det = _QG.proof_credibility(_PROOF, "Thrift Store Furniture")
    check("a figure the page showed is believed", _ok is True, str(_det))
    check("and the detail names the page, not just 'ok'",
          "sharetown" in str(_det), str(_det))

    _inv = ("A $20 thrift dresser can flip to a $9,400 statement piece "
            "after a weekend's work.")
    _ok2, _det2 = _QG.proof_credibility(_inv, "Thrift Store Furniture")
    check("a figure the page never showed is still refused",
          _ok2 is False, str(_det2))
    check("and it names only the invented one",
          "$9,400" in str(_det2) and "$20" not in str(_det2), str(_det2))

    _RE.read_figures = lambda topic="": {}
    _ok3, _det3 = _QG.proof_credibility(_PROOF, "Never Researched Topic")
    check("an unresearched topic keeps the old refusal",
          _ok3 is False and "without a source" in str(_det3), str(_det3))
finally:
    _RE.read_figures = _keep_rf

print("\n[7b] the host list is a named source, and the twist tooth reads it")
# Same run, one draft later: the drafter, taught by the arithmetic parks not
# to write a number it cannot prove, rewrote the proof to name the page --
# "The channel read the ShareTown guide that shows this exact process." --
# and BOTH credibility and twist parked it, because 'named source' still
# meant the 17-item entity list and the hosts the research step actually
# opened (research_engine.sources_read) had never been shown to either tooth.
_NAMED = "The channel read the ShareTown guide that shows this exact process."
_KEEP_SR = _RE.sources_read
try:
    _RE.sources_read = lambda topic="", limit=3: "www.sharetown.com, ebay.com"
    _ok4, _det4 = _QG.proof_credibility(_NAMED, "Thrift Store Furniture")
    check("a proof that names the page it read is believed",
          _ok4 is True, str(_det4))
    check("and the detail says which page", "sharetown" in str(_det4),
          str(_det4))
    check("the twist tooth accepts the same evidence",
          _QG._twist_payoff(["a step line", _NAMED],
                            "Thrift Store Furniture")[0] is True,
          _QG._twist_payoff(["a step line", _NAMED],
                            "Thrift Store Furniture"))
    _fake = "The channel read the ZiffDavis guide that shows this process."
    check("a site the research never opened vouches for nothing",
          _QG.proof_credibility(_fake, "Thrift Store Furniture")[0] is False,
          str(_QG.proof_credibility(_fake, "Thrift Store Furniture")))
    check("and the twist tooth still calls it twistless",
          _QG._twist_payoff(["a step line", _fake],
                            "Thrift Store Furniture")[0] is False)
    # The mention has to be the whole word a viewer could search for: the
    # host label "ebay" is not in the line just because "ebayish" is.
    check("a substring of the line is not a mention",
          _QG._names_a_read_page("The ebayish guide costs nothing.",
                                 "Thrift Store Furniture") == "",
          _QG._names_a_read_page("The ebayish guide costs nothing.",
                                 "Thrift Store Furniture"))
    check("and the bare host label is",
          _QG._names_a_read_page("List it on ebay for cash.",
                                 "Thrift Store Furniture") == "ebay")
    _RE.sources_read = lambda topic="", limit=3: ""
    check("with no page read, the old refusal still stands",
          _QG.proof_credibility(_NAMED, "Never Researched Topic")[0] is False)
finally:
    _RE.sources_read = _KEEP_SR

print("\n[7c] the named-source half of that law speaks Arabic too")
# Measured 2026-12-15 on this machine, before the fix: three Arabic proof lines,
# the same argument each one, not a digit among them -- all three came back
# 'proof asserts without number or named source', and the identical English
# sentence was believed by naming the read term. Not because Arabic holds less
# evidence: read_terms pulled terms out of pages with a Latin-only token class,
# and proof_credibility matched lines against that set the same way, so an
# Arabic word could not enter the term set and could not be found in a line.
# The channel's audience watches Arabic, so this tooth was steering Arabic
# drafts toward digits -- the one reward this file spends pages refusing.
# Patched like [7] and [7b]: the shelf is a fixture, never whatever ran last.
# HOW FAR THIS REACHES, measured the same day rather than assumed: of the 186
# facts sitting in this machine's research cache (output/.topicfacts, 38 topics),
# NONE carries a single Arabic character -- the research step reads English pages
# and the narrator speaks Arabic. So the term route below is the LAW becoming
# reachable for a draft researched in Arabic, not a verdict that moves on today's
# shelf: the same scan across the whole real cache added 4 terms, all of them
# English labels in typographic quotes ("flat-pack") that the straight-quote
# pattern had been silently dropping, and zero Arabic ones. What an Arabic draft
# can be believed for on THIS cache is a page it opened or a label it quoted, and
# those two routes are pinned below too -- because a gate that only speaks one
# script is not a gate, it is a coin flip on the language of the source.
_AR_TERM = "الفواتير"
_AR_PROOF = "افتح الفواتير واقرأ الرقم المرجعي بصوتك"
_KEEP_RT = _RE.read_terms
_KEEP_LC = _RE.load_cached
_KEEP_SR2 = _RE.sources_read
try:
    _RE.read_terms = lambda topic="": {_AR_TERM}
    _ok5, _det5 = _QG.proof_credibility(_AR_PROOF, "Thrift Store Furniture")
    check("an Arabic proof that names a term the research read is believed",
          _ok5 is True, str(_det5))
    check("and it is the named term doing it, not a digit in the line",
          "research read" in str(_det5) and not any(c.isdigit()
                                                    for c in _AR_PROOF),
          str(_det5))
    # One word with its vowels written and without them is the same word a
    # viewer hears; _ar_fold is what makes that one comparison, not two.
    check("diacritics on that word do not lose the credit",
          _QG.proof_credibility("افتح الفَواتير واقرأ السطر",
                                "Thrift Store Furniture")[0] is True
          and "research read" in str(_QG.proof_credibility(
              "افتح الفَواتير واقرأ السطر", "Thrift Store Furniture")[1]),
          str(_QG.proof_credibility("افتح الفَواتير واقرأ السطر",
                                    "Thrift Store Furniture")))
    _RE.read_terms = lambda topic="": set()
    check("planted: name nothing the research read and Arabic is still refused",
          _QG.proof_credibility(_AR_PROOF, "Thrift Store Furniture")[0]
          is False, str(_QG.proof_credibility(_AR_PROOF,
                                              "Thrift Store Furniture")))
    _RE.read_terms = lambda topic="": {_AR_TERM}
    # Folding is not fuzzy guessing: a letter dropped is a different word, and a
    # gate that believed it would be believing the drafter's typing.
    check("planted: a misspelling of the term is not the term",
          _QG.proof_credibility("افتح الفواتر واقرأ الرقم المرجعي",
                                "Thrift Store Furniture")[0] is False,
          str(_QG.proof_credibility("افتح الفواتر واقرأ الرقم المرجعي",
                                    "Thrift Store Furniture")))
    _EN = "open the register and read the serial"
    _RE.read_terms = lambda topic="": {"register"}
    check("the English line is believed by the same call that was just widened",
          _QG.proof_credibility(_EN, "Thrift Store Furniture")[0] is True,
          str(_QG.proof_credibility(_EN, "Thrift Store Furniture")))
    check("and it is the term route, not a leftover from the shelf",
          _RE.read_terms("x") == {"register"}
          and _QG.proof_credibility(_EN, "Thrift Store Furniture")[1].startswith(
              "proof names what the research read"),
          str(_QG.proof_credibility(_EN, "Thrift Store Furniture")[1]))
    _RE.read_terms = lambda topic="": set()
    check("planted: take the term away and the English line is refused too",
          _QG.proof_credibility(_EN, "Thrift Store Furniture")[0] is False,
          str(_QG.proof_credibility(_EN, "Thrift Store Furniture")))
    _RE.read_terms = lambda topic="": {_AR_TERM}
    check("a label in angle quotes is a label",
          "quotes a real label" in str(_QG.proof_credibility(
              "اقرأ «الفواتير» من الدفتر", "Thrift Store Furniture")),
          str(_QG.proof_credibility("اقرأ «الفواتير» من الدفتر",
                                    "Thrift Store Furniture")))
    check("the teach floor counts the Arabic line that names a read term",
          _QG.concrete_lines([_AR_PROOF, "افتح الدفتر واقرأ السطر"],
                             "Thrift Store Furniture") == 1,
          _QG.concrete_lines([_AR_PROOF, "افتح الدفتر واقرأ السطر"],
                             "Thrift Store Furniture"))

    # And the half the term set comes from: extraction has to see Arabic too, or
    # the route above exists only as a hand-written fixture and no research run
    # could ever fill it.
    _RE.read_terms = _KEEP_RT
    _RE.load_cached = lambda topic="": {"facts": [
        {"text": "قال الدليل: «الفواتير» تُفتح من القائمة"},
        {"text": 'the guide calls it the "invoice register"'},
        {"text": "قال الدليل: اقرأ السطر ولا تفتح شيئاً"},
    ]}
    _got = _RE.read_terms("Thrift Store Furniture")
    check("read_terms finds a quoted Arabic label on the shelf",
          _AR_TERM in _got, sorted(_got)[:6])
    check("and the same scan finds the curly-quoted English label it used to miss",
          "register" in _got, sorted(_got)[:6])
    check("planted: an Arabic word nobody quoted is not a term",
          "تفتح" not in _got and "السطر" not in _got, sorted(_got)[:6])

    # The route an Arabic draft can take against a shelf researched in English:
    # name the page it opened, inside an Arabic sentence. Measured 2026-12-15, and
    # the measurement corrected this file: _names_a_read_page wants the bare
    # searchable label ("sharetown"), so "sharetown.com" is refused in Arabic AND
    # in English -- the law is about whole searchable words, not about script.
    # Both halves are pinned so nobody "fixes" one of them on a hunch and quietly
    # closes the only door an Arabic draft has on a shelf like this one.
    _RE.sources_read = lambda topic="", limit=3: "www.sharetown.com, ebay.com"
    _AR_HOST = "ادخل على sharetown واقرأ الدليل"
    check("an Arabic line that names the page it opened is believed",
          _QG.proof_credibility(_AR_HOST, "Thrift Store Furniture")[0] is True
          and "sharetown" in str(_QG.proof_credibility(
              _AR_HOST, "Thrift Store Furniture")[1]),
          str(_QG.proof_credibility(_AR_HOST, "Thrift Store Furniture")))
    check("planted: an Arabic line that invents a page is refused",
          _QG.proof_credibility("ادخل على ziffdavis واقرأ الدليل",
                                "Thrift Store Furniture")[0] is False,
          str(_QG.proof_credibility("ادخل على ziffdavis واقرأ الدليل",
                                    "Thrift Store Furniture")))
    check("planted: the same page named with its extension is refused in Arabic",
          _QG._names_a_read_page("ادخل على sharetown.com واقرأ الدليل", "x") == "",
          _QG._names_a_read_page("ادخل على sharetown.com واقرأ الدليل", "x"))
    check("and in English, so that is the word rule and not a script rule",
          _QG._names_a_read_page("open sharetown.com and read the guide",
                                 "x") == "",
          _QG._names_a_read_page("open sharetown.com and read the guide", "x"))
    # The one claim above that would be embarrassing to assert in prose: that
    # giving Arabic a route did not move a Latin verdict. It holds because
    # _ar_fold is the identity on ASCII, so the fold set adds no Latin string and
    # the widened token class matches Latin exactly as it did. Measured, not
    # promised -- an edit to _ar_fold that made it touch Latin lands here first.
    check("planted: the fold is the identity on every Latin token this gate uses",
          all(_QG._ar_fold(_w) == _w for _w in
              ("register", "invoice", "sharetown", "flat-pack", "24/7",
               "d3e")),
          [_w for _w in ("register", "invoice", "sharetown", "flat-pack",
                         "24/7", "d3e") if _QG._ar_fold(_w) != _w])
    check("Latin tokens still reach the term set unchanged through it",
          _QG.line_names_a_term("open the register and read the serial",
                                {"register"}) == "register",
          repr(_QG.line_names_a_term("open the register and read the serial",
                                     {"register"})))
finally:
    _RE.read_terms = _KEEP_RT
    _RE.load_cached = _KEEP_LC
    _RE.sources_read = _KEEP_SR2

print("\n[7d] a dollar claim meets the shelf it came from")
# Measured 2026-12-17, run 12 (Culture, "Whats The Most Popular Foods Around
# The World"): the page said "$145 billion", the draft quoted exactly that, and
# the credibility tooth answered "proof promises pay without a source: $145".
# Two separate breaks behind one wrong verdict. (1) The money pattern stopped
# at the digits, so the claim reached the join nine orders of magnitude short of
# the key. (2) The join was a literal string compare -- a second copy of
# `receipt_match`, drifted, so "US$0.20" on the page could not receipt "$0.20"
# in a line either. And the reason not to simply make the join loose: the same
# shelf held "500" from "over 500 dishes", which a loose join hands to "you will
# clear $500 a month" -- the one lie this tooth was written to kill.
_FOOD_URL = "https://freshorahealth.com/most-popular-food-in-the-world/"
_keep_rf2 = _RE.read_figures
try:
    _RE.read_figures = lambda topic="": {"$145 billion": _FOOD_URL,
                                         "500": "https://www.mashed.com/x",
                                         "2025": "https://www.mashed.com/y"}
    _MKT = "Pizza earns $145 billion a year, so money crowns pizza."
    check("the magnitude word travels with the figure it qualifies",
          list(_QG.promise_figures(_MKT)) == ["$145 billion"],
          str(list(_QG.promise_figures(_MKT))))
    _ok7, _det7 = _QG.proof_credibility(_MKT, "Popular Foods")
    check("a market figure the page stated is believed, not called a payoff",
          _ok7 is True, str(_det7))
    check("and the receipt is named with its page",
          "freshorahealth" in str(_det7) and "$145 billion" in str(_det7),
          str(_det7))
    check("planted: a bigger number the page never printed is still refused",
          _QG.proof_credibility("Pizza earns $900 billion a year, money crowns "
                                "pizza.", "Popular Foods")[0] is False,
          str(_QG.proof_credibility("Pizza earns $900 billion a year, money "
                                    "crowns pizza.", "Popular Foods")))
    check("planted: a page that counted 500 things cannot receipt a $500 payoff",
          _QG.proof_credibility("You will clear $500 a month, rice aside.",
                                "Popular Foods")[0] is False,
          str(_QG.proof_credibility("You will clear $500 a month, rice aside.",
                                    "Popular Foods")))
    check("planted: the count still receipts the count, so that is a currency "
          "rule and not a digits rule",
          _QG.receipt_match("500", ["500"]) is True
          and _QG.receipt_match("$500", ["500"]) is False)
    _RE.read_figures = lambda topic="": {"US$0.20": "https://x.example/fees"}
    _ok8, _det8 = _QG.proof_credibility(
        "The ticket pays out at $0.20 per request, monthly.", "GoDaddy Fees")
    check("the page's own spelling of the sign meets the line's",
          _ok8 is True, str(_det8))
    check("planted: money the fee page never priced is refused by the same line",
          _QG.proof_credibility("The ticket pays out at $2.20 per request, "
                                "monthly.", "GoDaddy Fees")[0] is False)
    check("and a dollar receipt never blesses a bare count claim",
          _QG.receipt_match("145", ["$145 billion"]) is False,
          "false pass")
    check("while the same figure spelled with zeroes still meets",
          _QG.receipt_match("$145,000,000,000", ["$145 billion"]) is True)
finally:
    _RE.read_figures = _keep_rf2

print()
if FAILED:
    print(f"claim figures: {len(FAILED)} FAIL")
    sys.exit(1)
print("claim figures: the tooth hears what the viewer hears.")
