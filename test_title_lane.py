"""Title lane: what the machine puts on the channel when the metadata step
hands it nothing but the search phrase it was given. Offline, sandboxed.
Run: python test_title_lane.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


from content_gen import (title_taste, shorten_for_feed, pick_title,  # noqa
                         _TITLE_DANGLE, _TAIL_AUX, _TAIL_OBJECT_VERBS)
from quality_gate import claim_figures  # noqa

# Measured 2026-11-04, run 020308: the ship run parked on arithmetic and the
# title lane, starved of any line that fit the feed, borrowed the script's
# first step. These eight lines are that script, verbatim.
_STEP = "First, sand the frame for 30 minutes using 120-grit paper."
_HOOK = "How a $20 thrift dresser can turn into a $250 show-stopper in two hours."
_TOPIC = "Thrift Store Furniture Flipping For Cash"
_SCRIPT = [
    {"section": "hook", "text": _HOOK},
    {"section": "method", "text": "Grab a $20 dresser, sand for 30 minutes, "
                                  "prime, then apply 2 matte coats."},
    {"section": "step", "text": _STEP},
    {"section": "step", "text": "Then prime the wood with a single coat of "
                                "acrylic primer, wait 15 minutes."},
    {"section": "step", "text": "Next apply the first matte coat, let cure "
                                "15 minutes before the second."},
    {"section": "step", "text": "Finally, buff the surface with a microfiber "
                                "cloth for a smooth finish."},
    {"section": "proof", "text": "The channel checked a before-after photo "
                                "that shows the $20 piece gleaming."},
    {"section": "cta", "text": "Save this for your next thrift flip weekend."},
]

print("\n[T1] a step instruction never rides into the title slot")
_ok, _why = title_taste(_STEP)
check("taste refuses a line that opens on a sequence marker", _ok is False, _why)
check("and says which shape it saw",
      any("step-instruction" in str(w) for w in (_why or [])), _why)
check("every one of the parked steps is refused",
      all(title_taste(str(l["text"]))[0] is False
          for l in _SCRIPT if l["section"] == "step"))
check("a real title that merely starts with First still passes",
      title_taste("First Year Selling on Etsy: What Actually Sold")[0] is True,
      title_taste("First Year Selling on Etsy: What Actually Sold"))
check("and a headline called a step is not mistaken for one",
      title_taste("The 3 Steps That Flip a Dresser")[0] is True)

print("\n[T2] a caption-length line, cut to feed length, keeps its sense")
check("the hook is over the 70-character feed budget", len(_HOOK) > 70,
      len(_HOOK))
_trim = shorten_for_feed(_HOOK)
check("the trim fits the feed", 0 < len(_trim) <= 70, f"{_trim!r} {len(_trim)}")
check("it cuts whole words, never mid-word", _HOOK.startswith(_trim), _trim)
check("and it does not leave the tail on a connective",
      _trim.split()[-1].strip(",;:.!?").lower() not in
      ("in", "two", "the", "for", "and", "of"), _trim)
check("the two receipted figures survive the cut",
      "$20" in _trim and "$250" in _trim, _trim)
check("a line already short is left alone",
      shorten_for_feed("Six coats of poly") == "Six coats of poly")
check("a cut stops at the clause, not mid-phrase",
      shorten_for_feed("Thrift store furniture flipping: the $0 start I "
                       "would use, step by step.")
      == "Thrift store furniture flipping: the $0 start I would use",
      repr(shorten_for_feed("Thrift store furniture flipping: the $0 start "
                            "I would use, step by step.")))
check("the idiom is never left in halves",
      " step" not in shorten_for_feed("Thrift store furniture flipping: the "
                                      "$0 start I would use, step by step."))
check("a tight budget gives up whole phrases, not letters",
      shorten_for_feed("The one trick that works in", 25)
      == "The one trick that works",
      repr(shorten_for_feed("The one trick that works in", 25)))

# Measured 2026-12-17 on the queued Auto ship: the authored line was a pair of
# sentences, the budget is 62, and the trimmer chopped the object off the
# second one. "Mechanic bills 2 hrs for a 30-min fix. Skip that shop and keep"
# is what would have gone public. A verb with no object is not a short title;
# it is a broken one, and every door downstream opened for it.
_MECH = ("Mechanic bills 2 hrs for a 30-min fix. Skip that shop and keep "
         "your afternoon.")
_trim2 = shorten_for_feed(_MECH, 62)
print("\n[T2b] a cut never leaves a verb holding nothing")
check("the shipped shape is reproduced over budget", len(_MECH) > 62,
      len(_MECH))
check("it stops on a whole sentence", _trim2 == "Mechanic bills 2 hrs for a "
      "30-min fix.", repr(_trim2))
check("and never on an object verb", _trim2.split()[-1].strip(",;:.!?")
      .lower() not in ("keep", "get", "make", "find", "skip"), _trim2)
check("a line with no whole option is refused, not amputated",
      shorten_for_feed("Nothing here will get you paid", 22) == "",
      repr(shorten_for_feed("Nothing here will get you paid", 22)))
check("an auxiliary is never left holding the door",
      not shorten_for_feed(_MECH, 45).endswith(" will"),
      repr(shorten_for_feed(_MECH, 45)))
check("every budget returns a whole tail or nothing",
      all((not _o) or (_o.split()[-1].strip(",;:.!?").lower()
                       not in _TAIL_AUX | _TAIL_OBJECT_VERBS
                       | set(_TITLE_DANGLE))
          for _o in (shorten_for_feed(_MECH, _n) for _n in
                     range(10, 79))), "a budget still cuts a verb loose")

check("a colon boundary does not survive as the tail",
      not shorten_for_feed("How to find an honest mechanic: nine questions "
                           "worth asking before you pay the bill", 62)
      .endswith(":"),
      repr(shorten_for_feed("How to find an honest mechanic: nine questions "
                            "worth asking before you pay the bill", 62)))
check("the refusal is usable by the caller", shorten_for_feed(_MECH, 62)
      .endswith("."))

print("\n[T3] the picker: what it offers, in what order")
_picked, _note = pick_title(_SCRIPT, _TOPIC, _TOPIC, "", [])
check("the search phrase it was handed is not what ships",
      _picked != _TOPIC, _note)
check("the title is not a step instruction",
      not _picked.startswith("First"), _picked)
check("it fits the feed", len(_picked) <= 70, f"{_picked!r} {len(_picked)}")
check("and passes the taste tooth", title_taste(_picked)[0] is True,
      title_taste(_picked))
check("the note says which lane it took", "trim" in _note or "tested" in _note,
      _note)
_lab = "A $20 dresser, a weekend, one show-stopper."
check("a hook-lab winner is offered before the script's own lines",
      pick_title(_SCRIPT, _TOPIC, _TOPIC, _lab, [])[0] == _lab)
check("a title this channel already used is not picked twice",
      pick_title(_SCRIPT, _TOPIC, _TOPIC, _lab,
                 [_lab.lower()])[0] != _lab)
check("a metadata title that is NOT the topic restated is left alone",
      pick_title(_SCRIPT, _TOPIC, "How I Flipped 6 Dressers for $250",
                 "", [])[0] == "How I Flipped 6 Dressers for $250")
check("nothing to borrow returns no title, never an unvetted fallback",
      pick_title([], _TOPIC, _TOPIC, "", [])[0] == "")
check("no line at all is not an exception either",
      pick_title(None, None, "", None, None)[0] == "")

print("\n[T4] the arithmetic tooth: a spec the viewer holds is not a claim")
check("120-grit paper needs no receipt", claim_figures(_STEP) == [],
      claim_figures(_STEP))
check("a vendor price is still a claim about the world",
      claim_figures("Their support ticket costs just $0.20 per request, "
                    "billed monthly.") != [])
check("an invented count is still caught",
      claim_figures("Canva now offers over 200 ready-made designs") == ["200"],
      claim_figures("Canva now offers over 200 ready-made designs"))
check("and so is an invented pixel size",
      claim_figures("resize every print to 1200x1200") != [],
      claim_figures("resize every print to 1200x1200"))

print("\n[T5] a feed cut may not stop on a number that lost its unit")
# The title that went public on the first Arabic video, measured 2026-11-04:
# "Inspect a $20 thrift-store dresser and locate any loose panel in 10" --
# 67 characters, cut from a 76-character hook line, ending on a bare 10
# because the word "seconds" fell outside the budget. Spelled-out numbers
# were already refused at the tail; numerals were not.
_LIVE = ("Inspect a $20 thrift-store dresser and locate any loose panel "
         "in 10 seconds")
_short5 = shorten_for_feed(_LIVE)
check("the amputated quantity is gone from the tail",
      not _short5.rstrip().endswith(tuple("0123456789")), _short5)
check("and the cut still carries the whole ask",
      _short5 == "Inspect a $20 thrift-store dresser and locate any "
      "loose panel", _short5)
check("inside the 70-character feed budget",
      len(_short5) <= 70, str(len(_short5)))
check("a title that already fits is untouched",
      shorten_for_feed("Flip a $20 dresser into $250 with a 30-second pull")
      == "Flip a $20 dresser into $250 with a 30-second pull")
check("a number in the middle is no problem, only at the tail",
      "$20" in _short5 and "$" in _short5, _short5)

# ---- 2026-12-16: a brain line that dropped its articles loses the slot -------
# Measured on the shipped cat short: the run's own hook was "Why do cats always
# land on their feet?" and the title that reached YouTube was "Why cats land on feet
# during fall", written by the brain lane from the research. The machine had the
# correct sentence and shipped the keyword string instead, because a title containing
# "why" counts as a promise and nothing compared the two candidates.
import content_gen as _CG
import script_ai as _SA

check("PLANTED: the shipped cat title is a keyword string, not English",
      _CG._title_is_bare_q("Why cats land on feet during fall"), "")
check("PLANTED: an indirect question keeps its seat",
      not _CG._title_is_bare_q("Why the Swing Stops Moving"), "")
check("a punctuated question is never in question",
      not _CG._title_is_bare_q("Why do cats always land on their feet?"), "")
check("PLANTED: the hook the script already wrote is findable",
      _CG._script_hook_question([{"text": "Why do cats always land on their feet?",
                                  "section": "hook"}]) ==
      "Why do cats always land on their feet?", "")
check("and a hook that is not a question is never offered as a title",
      _CG._script_hook_question([{"text": "Spend the first week on the phone.",
                                  "section": "hook"}]) == "", "")
check("PLANTED: a body line is not mistaken for the hook",
      _CG._script_hook_question(
          [{"text": "A cat twists its body in mid air.", "section": "body"}]) == "",
      "")

_HOOKS = [{"text": "Why do cats always land on their feet?", "section": "hook"},
          {"text": "A cat twists its body in mid air.", "section": "body"}]
_v_real = _SA.title_variants
_SA.title_variants = lambda t, n, f=None: [
    "Why cats land on feet during fall", "Cat righting reflex explained"]
try:
    _t1, _n1 = _CG.ship_title("Why a cat always lands on its feet", "Animals",
                              script=_HOOKS, research={"sources": []},
                              meta={"title": "Why cats land on feet during fall"},
                              used=[], lab_winner="")
    _t2, _n2 = _CG.ship_title("Why a cat always lands on its feet", "Animals",
                             script=[{"text": "A cat twists in mid air.",
                                      "section": "body"}],
                             research={"sources": []},
                             meta={"title": "x"}, used=[], lab_winner="")
finally:
    _SA.title_variants = _v_real
check("PLANTED: the article-less brain line does not become the title",
      _t1 != "Why cats land on feet during fall", (_t1, _n1))
check("and the grammatical hook the run already wrote takes the slot",
      _t1 == "Why do cats always land on their feet?", (_t1, _n1))
check("PLANTED: with no hook to promote the brain line still ships, so this "
      "rule ranks and does not veto",
      _t2 == "Why cats land on feet during fall", (_t2, _n2))

print("\n" + ("TITLE LANE GREEN" if not fails
               else f"TITLE LANE RED: {len(fails)} -> {fails[:6]}"))
sys.exit(1 if fails else 0)
