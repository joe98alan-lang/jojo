"""P6: the facts -> script lane has to be honest AND satisfiable.

Written against the park pile measured 2026-11-03: 53 script parks, 22 of
the 29 action_floor failures decided by the digit fallback rather than by
the critic, arithmetic biting "45 seconds" and "$60", and one topic parked
nine times in a row by runs that never read the eight rejections before
them. Each check here is a line that had to stop being true, or a line that
had to become possible.

Run: python test_facts_to_script.py (exit 0 = pass).
"""
import ast
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"

TMP = Path(tempfile.mkdtemp(prefix="jojo_facts_"))
FAILS = []
N_OK = 0


def check(name, cond, detail=""):
    global N_OK
    if cond:
        N_OK += 1
        print(f"  ok   {name}")
        return True
    print(f"  FAIL {name}\n       {detail}")
    FAILS.append(name)
    return False


try:
    import research_engine as _re_mod
    import quality_gate as _qg

    # A shelf of our own: nothing here reads or writes the real cache.
    _re_mod.CACHE_DIR = TMP / ".topicfacts"
    _re_mod.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _re_mod.BASE = TMP

    _TOPIC = "Sell prints on Etsy for pocket money"
    _FACTS = [
        {"text": "For support, chat with a Guide at (480) 505-8877.",
         "url": "https://example.com/contact", "site": "example.com",
         "kind": "web"},
        {"text": "The starter plan costs $12.50 per month.",
         "url": "https://example.com/pricing", "site": "example.com",
         "kind": "web"},
        {"text": "Free trial: get full access for 7 days.",
         "url": "https://example.com/pricing", "site": "example.com",
         "kind": "web"},
        {"text": " sellers call it the \"Add to cart\" button.",
         "url": "https://example.com/help", "site": "example.com",
         "kind": "web"},
    ]
    _re_mod.save(_TOPIC, _FACTS, "test brief", "vendor-pages")

    # ============ 1. a phone number is an address, not a receipt ==========
    # Proven on the live GoDaddy shelf: read_figures cut "(480) 505-8877"
    # into three receipts, so a draft that invented "charge $480" passed the
    # arithmetic tooth wearing a vendor's area code as its proof.
    _rs = _re_mod.read_figures(_TOPIC)
    check("a phone number contributes no receipt",
          not ({"480", "505", "8877"} & set(_rs)), sorted(_rs))
    check("and the real price still counts as one",
          any("12.50" in _k for _k in _rs), sorted(_rs))
    check("and so does the duration the page offers",
          "7 days" in _rs, sorted(_rs))
    check("so an invented $480 has nowhere to hide",
          _qg.receipt_match("$480", set(_rs)) is False, sorted(_rs))
    check("while the price the page named is receivable",
          _qg.receipt_match("$12.50", set(_rs)) is True, sorted(_rs))

    # ============ 2. the no-facts rule cannot be a dead end ===============
    # NO_FACTS_BLOCK banned every number; the floor it feeds counted
    # numbers. An unresearched topic therefore could not pass its own gate,
    # which is why the thrift-flip topic parked on four teeth at once.
    _nfb = _re_mod.NO_FACTS_BLOCK
    # The route these checks used to police is gone on purpose. Before the
    # 2026-12-08 cut the no-facts block still taught a number-free way to
    # fill eight slots ("submit a ticket", a named product, a stake for the
    # hook), because the lane it fed accepted a draft with no source behind
    # it. The evidence lane does not: a topic with no excerpt has no legal
    # draft, so the block's job is now to refuse completely and say what to
    # hand back instead. Same invariant -- the drafter is never left holding
    # an impossible order -- new body.
    check("the no-facts block refuses every shape a model invents",
          all(_w in _nfb for _w in ("interface label", "price", "duration",
                                    "mechanism", "result")), _nfb[:120])
    check("and it carries the life law, not only the number law",
          "performed work that did not happen" in _nfb
          and "read pages" in _nfb, _nfb[-200:])
    check("and the legal move is named, not left to be guessed",
          "Return an empty" in _nfb and "identify the missing evidence" in _nfb
          and "filling eight slots" in _nfb, _nfb[80:230])
    _plain = ['The site asks you to press "Add a listing".',
              'Type the title inside "Name your product".',
              'Upload the photo where it says "Cover image".',
              'Set the price in the field labelled "Your price".',
              'Press "Publish" and the page shows your listing.',
              'Share the link the shop calls "Listing URL".',
              'Come back tomorrow and read "Orders so far".',
              'Follow for the next move.']
    _n = _qg.concrete_lines(_plain, "a topic nobody researched")
    check("a draft with no numbers at all can still clear the floor",
          _n >= 6, f"concrete {_n}/8, need 6")
    # hook_30s was the second biggest killer in the pile (19 parks) and the
    # block used to answer it with a number-free hook recipe. That recipe
    # went with the draft it served -- an unresearched topic now raises
    # before a hook exists -- so what is policed here is that the refusal
    # covers the tutorial SHAPE, and the next check keeps the hook tooth's
    # own willingness to accept a numberless hook.
    check("the block refuses the tutorial a hook would have opened with",
          "Do not invent" in _nfb and "request to investigate" in _nfb,
          _nfb[:120])
    from content_gen import hook_judge as _hj
    _hk, _hwhy = _hj("Most thrift flips fail because the board is a "
                     "particle core.",
                     "Thrift store furniture flipping for cash")
    check("and a numberless hook with a named mistake really passes it",
          _hk is True, _hwhy)

    # ============ 3. the park pile teaches the next draft =================
    _pdir = TMP / "output" / ".parked"
    _pdir.mkdir(parents=True, exist_ok=True)
    def _park(_name, _obj):
        (_pdir / _name).write_text(json.dumps(_obj), encoding="utf-8")

    _park("run_a.json", {
        "topic": _TOPIC, "time": "2026-11-03T10:00", "pre_render": True,
        "failed": ["lived_claim", "arithmetic"],
        "script": [{"section": "hook",
                    "text": "I turned a $12 sofa into cash in 85 minutes."},
                   {"section": "method", "text": "Two coats, one hour."}]})
    _park("run_b.json", {
        "topic": _TOPIC, "time": "2026-11-03T11:00", "pre_render": True,
        "failed": ["hook_30s"],
        "script": [{"section": "hook",
                    "text": "Ever thought about selling prints?"}]})
    _park("other.json",
          {"topic": "Something else entirely", "time": "2026-11-03T12:00",
           "pre_render": True, "failed": ["twist"],
           "script": [{"section": "hook", "text": "Another hook."}]})
    _ls = _re_mod.park_lessons(_TOPIC)
    check("the next draft is told what the gate already rejected",
          "lived_claim" in _ls and "hook_30s" in _ls, _ls[:200])
    check("with the offending line quoted so the shape is unmistakable",
          "$12 sofa" in _ls, _ls[:200])
    check("and only this topic's parks are read",
          "Another hook" not in _ls, _ls[:200])
    check("newest rejection first",
          _ls.index("hook_30s") < _ls.index("lived_claim"), _ls[:220])
    check("a topic never parked gets no lecture",
          _re_mod.park_lessons("brand new topic") == "",
          repr(_re_mod.park_lessons("brand new topic"))[:80])
    check("and an empty topic asks for nothing",
          _re_mod.park_lessons("") == "")

    # Both draft paths read it, or the pile keeps growing on the other one.
    _msrc = (BASE / "main.py").read_text(encoding="utf-8")
    _ssrc = (BASE / "studio_agents.py").read_text(encoding="utf-8")
    check("the single-run draft attaches the lessons",
          "park_lessons" in _msrc and "_facts_block}{_lessons" in _msrc)
    check("and the crew's draft does too",
          "park_lessons as _plL" in _ssrc and "_hint}{_lsn" in _ssrc)

    # ============ 4. no brain + no facts is said out loud =================
    # Measured 2026-11-03: 21 Gemini hits and 17 Groq hits in one day, both
    # 429-capped, the run silently dropping to a template that could not
    # research, could not repair and was judged by the digit floor. That run
    # costs the day and parks; now it says so in seconds.
    _tree = ast.parse(_msrc)
    _stage = next(n for n in _tree.body
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                  and n.name == "stage_script")
    # The two-vendor cage query (`_bsA("gemini")`, `_bsA("groq")`) is gone, so
    # asking for it by name would test a shape that no longer exists. The
    # invariant it guarded -- an unreachable brain never quietly ships a
    # hand-written template -- is now enforced one level up and for every
    # niche: a draft that cannot be produced raises. These checks therefore
    # read the RAISES and every assignment that can put a script in hand.
    _bans = [ast.unparse(n) for n in _stage.body
             if isinstance(n, ast.If) and isinstance(n.test, ast.UnaryOp)
             and isinstance(n.test.op, ast.Not)
             and any(isinstance(c, ast.Raise) for c in ast.walk(n))]
    check("no supported draft means the run stops, out loud",
          any("no supported draft returned" in _t
              and "template substitution is disabled" in _t for _t in _bans),
          str(_bans)[:180])
    check("and an empty shelf is refused before any drafting is asked for",
          any("no supporting excerpts retrieved" in ast.unparse(n)
              for n in _stage.body if isinstance(n, ast.If)
              for c in ast.walk(n) if isinstance(c, ast.Raise)), "")
    _gives = sorted(ast.unparse(n.value) for n in ast.walk(_stage)
                    if isinstance(n, ast.Assign)
                    and any(getattr(t, "id", "") == "script"
                            for t in n.targets))
    # Measured 2026-12-15: six expressions can put a script in hand, and one of
    # them is a bare name -- the character guard commits its redraft in two steps
    # (`_redraftA = generate_ai_script(...)`, then `script = _redraftA` only after
    # the replacement passes) so a bad draft never overwrites a good one on the
    # way. A textual allow-list would have to either refuse that shape or accept a
    # literal template, so follow the name instead: a temporary is legal only when
    # EVERY assignment that feeds it is legal, and a name the stage never feeds
    # (a parameter, an import) stays illegal.
    _fed = {}
    for _n in ast.walk(_stage):
        if isinstance(_n, ast.Assign):
            for _t in _n.targets:
                if isinstance(_t, ast.Name):
                    _fed.setdefault(_t.id, set()).add(ast.unparse(_n.value))
    _LEGAL_SRC = ("generate_ai_script", "critic_pass", "dict(_l)",
                  "storyboard_script", "None",
                  # 2026-12-16: the origin stamp. It takes the draft the brain
                  # wrote and inserts the one sentence naming what the shelf is
                  # (a creepypasta page); it can neither replace a line nor
                  # invent a lane, so it is a transform of a legal source and
                  # not a template bank wearing one.
                  "ensure_fiction_label")

    def _from_a_brain(_txt, _seen=(), _feeds=None):
        if any(_k in _txt for _k in _LEGAL_SRC):
            return True
        _only = _txt.strip()
        if not (_only.isidentifier() and _only not in _seen):
            return False
        _in = (_fed if _feeds is None else _feeds).get(_only, set())
        return bool(_in) and all(_from_a_brain(_v, _seen + (_only,), _feeds)
                                 for _v in _in)

    check("nothing in the stage can hand `script` a template",
          bool(_gives) and all(_from_a_brain(_v) for _v in _gives),
          [g[:70] for g in _gives if not _from_a_brain(g)])
    check("planted: a template handed straight to script is still refused",
          not _from_a_brain("TEMPLATE_BANK[niche]"), "accepted a template")
    check("planted: a name the stage never feeds is not a source",
          not _from_a_brain("_never_assigned_anywhere"), "accepted a free name")
    _poison = {k: set(v) for k, v in _fed.items()}
    _poison.setdefault("_redraftA", set()).add("TEMPLATE_BANK[niche]")
    check("planted: a temporary fed by a template is refused through the name",
          not _from_a_brain("_redraftA", (), _poison),
          "the follow passed a fed template")
    check("the guard cannot silently fall back through an undefined config",
          not any(isinstance(n, ast.Name) and n.id == "CFG"
                  for n in ast.walk(_stage)))
    def _refusal_name(_t):
        """The first words of the message this raise hands the park record.

        ast.unparse keeps the f-prefix, so `f'EVIDENCE REQUIRED: ...'` and
        `'EVIDENCE REQUIRED: ...'` are both normalised to their text here --
        the machine review refusal is an f-string and was read as "f'EVIDENCE".
    """
        _m = _t.split("RuntimeError(")[1] if "RuntimeError(" in _t else ""
        return _m[1:].lstrip("'\"") if _m[:1] == "f" else _m.lstrip("'\"")

    check("every refusal this stage can raise is named as an evidence refusal, "
          "so a park reads as a review queue and not a crash",
          len(_bans) >= 2 and all(
              _refusal_name(_t).startswith("EVIDENCE REQUIRED") for _t in _bans),
          [str(_refusal_name(_t))[:26] for _t in _bans])
    check("planted: a bare crash where a refusal belongs still fails that check",
          not all(_refusal_name(_t).startswith("EVIDENCE REQUIRED")
                  for _t in _bans + ["if not x:\n    raise RuntimeError('it broke')"]),
          "a raise with no evidence wording was accepted")
    # The rule that taught this one -- "Movies needs a researched AI draft" --
    # was a per-niche carve-out. The evidence lane made the ban universal, so
    # the niche string is gone; what stays true, and is checked here, is that
    # the refusal does not depend on which niche is running.
    check("the template ban is not niche-conditional",
          sum(1 for _t in _bans
              if "template substitution is disabled" in _t) == 1
          and all("niche" not in _t.split("raise")[0].lower() for _t in _bans),
          str(_bans)[:180])

    # ============ 5. both sides of the join agree about addresses ========
    # Fixing only the shelf parked a TRUE line: the proof that quoted
    # GoDaddy's own phone number off its contact page died on arithmetic,
    # because the tooth still read "(480) 505-8877" as three world-claims.
    _phone_line = ("Check the Guide page and note the phone fallback "
                   "(480) 505-8877 listed.")
    _cf = _qg.claim_figures(_phone_line)
    check("a phone number in a script line is not a claim to receipt",
          not any(x in " ".join(_cf) for x in ("480", "505", "8877")), _cf)
    _solved = ("See how GoDaddy's 24/7 support solves a seller's issue "
               "in under 5 minutes.")
    check("but a duration the vendor's staff is credited with is",
          any("minute" in x for x in _qg.claim_figures(_solved)),
          _qg.claim_figures(_solved))
    check("while the viewer's own 5 minutes stays theirs",
          _qg.claim_figures("Sand it, then fix your own chair in "
                            "5 minutes.") == [],
          _qg.claim_figures("Sand it, then fix your own chair in "
                            "5 minutes."))

    # ============ 6. a repair may not be a fresher lie than the line =====
    # Live 2026-11-04: the critic scored a line 2, "sharpened" it into "wait
    # up to 5 minutes for the guide's reply", the flatness guard accepted it
    # because it was sharper, and arithmetic parked the video on a number the
    # REPAIR invented.
    import main as _mn
    _okA, _whyA = _mn._repair_better(
        "Send your issue and the Guide logs it on the ticket page.",
        "Send your issue and wait up to 5 minutes for the guide's reply.",
        "step", _TOPIC, "Finance")
    check("a rewrite that invents a figure the shelf has no receipt for "
          "is refused", _okA is False and "invents" in _whyA, _whyA)
    _okB, _whyB = _mn._repair_better(
        "Send your issue and the Guide logs it on the ticket page.",
        "Send your issue inside the 7 days the free trial runs for.",
        "step", _TOPIC, "Finance")
    check("while a rewrite that uses the figure the page gave is taken",
          _okB is True, _whyB)
    _okC, _whyC = _mn._repair_better(
        "Wait 5 minutes for the agent to reply to your chat.",
        "The agent replies in 5 minutes after you open the ticket.",
        "step", _TOPIC, "Finance")
    check("and a repair carrying the same unsourced number is no new lie",
          "invents" not in _whyC, _whyC)

    # That swap order is retired, and for the reason this file exists: "PUT
    # IN ONE of the figures the block names" is what produced "wait up to 5
    # minutes" five checks ago -- a receipted figure from another sentence,
    # forced into a slot to look concrete. The critic is now told to take the
    # unsupported claim out and, when the excerpts support a change, to say
    # what changes. Same invariant -- the instruction must be obeyable -- so
    # the wording below is the new one, checked where it is actually read.
    _psrc = (BASE / "script_ai.py").read_text(encoding="utf-8")
    check("the critic is told to drop the figure, never to swap an unrelated "
          "one in", "PUT IN ONE of" not in _psrc
          and "do not force an unrelated figure into the slot" in _psrc)

    # ============ 7. a page-read topic with NO figures is not an unsearched
    # topic. Live 2026-11-06, the plastic-waste park: research returned 4
    # facts and not one digit among them, the script invented "melt the
    # flakes at 180C", and the arithmetic tooth parked it -- while
    # unreceipted_figures handed the critic an empty repair list, because it
    # read an empty receipt set as "nobody searched". So the one number the
    # healer could have healed was never offered to the healer, and the run
    # died in the state the repair lane was built to prevent.
    from script_ai import _audit_prompt as _apP
    _NUMB = "From Plastic Waste To Multicrore Brand"
    _re_mod.save(_NUMB, [{"text": "The label turns discarded bottles into "
                                  "shoe uppers.",
                          "url": "https://example.com/a",
                          "site": "example.com", "kind": "web"}],
                 "a brief that names no numbers at all",
                 "wikipedia+vendor-pages")
    _bare_line = [{"section": "step",
                   "text": "After shredding, melt the flakes at 180C for "
                           "5 minutes to form polymer pellets."}]
    check("a researched topic whose pages said no numbers still puts its "
          "invented figure in the repair queue",
          _qg.unreceipted_figures(_bare_line, _NUMB) == [(0, "180")],
          str(_qg.unreceipted_figures(_bare_line, _NUMB)))
    check("and a topic nobody searched keeps the queue empty (the "
          "credibility tooth owns that run)",
          _qg.unreceipted_figures(_bare_line,
                                  "Nobody searched this topic at all") == [],
          str(_qg.unreceipted_figures(_bare_line,
                                      "Nobody searched this topic at all")))
    check("the two cases stay tellable apart",
          _qg.research_read(_NUMB) is True
          and _qg.research_read("Nobody searched this topic at all") is False,
          "")
    # The other half: the queue reaching the critic is worthless if the
    # instruction it is handed cannot be obeyed. This topic's receipt block
    # DOES print (4 facts quoted verbatim) and names zero figures, so "put
    # in one of the figures the block above names" is an order with no
    # answer -- and a model given an impossible order guesses, which is a
    # second lie on top of the first.
    _p_numb = _apP(_bare_line, _NUMB, force=[0])
    _p_rcpt = _apP(_bare_line, _TOPIC, force=[0])
    _p_none = _apP(_bare_line, "Nobody searched this topic at all", force=[0])
    # Three receipt states, one law now. The ask used to change with the
    # shelf -- a topic with receipts was told to swap its figure for one of
    # the named ones, a topic without was told to name none -- and the first
    # of those two orders is what manufactured the unrelated number. The
    # force branch is now state-independent, so the checks below prove the
    # same sentence reaches the critic in every state and that none of the
    # three can be answered only by lying.
    check("a researched topic that named no figure is not ordered to swap "
          "one in", "PUT IN ONE of" not in _p_numb
          and "SAY WHAT CHANGES IT" in _p_numb
          and "do not invent a replacement tutorial" in _p_numb,
          _p_numb[-320:])
    check("and a topic that does have receipts is given no looser rule",
          _p_rcpt.split("THESE LINES CARRY")[-1]
          == _p_numb.split("THESE LINES CARRY")[-1],
          (_p_rcpt[-140:], _p_numb[-140:]))
    check("an unsearched topic gets the same legal move",
          "PUT IN ONE of" not in _p_none
          and "DO NOT MAKE A NUMBER UP" in _p_none
          and _p_none.split("THESE LINES CARRY")[-1]
          == _p_numb.split("THESE LINES CARRY")[-1], _p_none[-140:])
    # What the fix has to land on: a line that drops the invented count and
    # keeps teaching with the viewer's own time clears the tooth that parked
    # it, and a fresh number straight from the same hole still does not.
    _healed = [{"section": "step",
                "text": "Warm the flakes in a home oven on its lowest "
                        "setting for 5 minutes until they string together."}]
    _ars_n = _qg._research_receipts(_NUMB)
    check("the line the new instruction asks for clears the tooth",
          [f for f in _qg.claim_figures(_healed[0]["text"])
           if not _qg.receipt_match(str(f), _ars_n)] == [],
          str(_qg.claim_figures(_healed[0]["text"])))
    check("and a repair that only changes the invented number is still "
          "caught",
          [f for f in _qg.claim_figures("Melt the flakes at 220C for 5 "
                                        "minutes.")
           if not _qg.receipt_match(str(f), _ars_n)] != [], "")

    # ------------------------------------------------------------------
    # The gap loop, measured 2026-12-15: a refusal that NAMES its missing
    # subjects used to be searched as one long sentence, which reads an arxiv
    # abstract about function calling. Five laws came out of that night, and
    # each one is checked against the sentence that produced it.
    # ------------------------------------------------------------------
    _GAP_LIST = ("No source provides specific mechanisms, numbers, or "
                 "interface details for the five AI tools: ChatGPT, "
                 "Perplexity, Grammarly, Notion AI, Wolfram Alpha")
    _GAP_DEMO = ("Specific excerpts detailing mechanisms, interface labels, "
                 "or quantitative results for each of the five AI tools "
                 "listed in the sources")
    _GAP_NARR = ("Specific UI step-by-step instructions (click locations, "
                 "button labels) for using the AI interview assistants; "
                 "Quantitative data (e.g., response time, accuracy) to "
                 "support concrete performance claims")
    _GAP_NARR2 = ("No source provides a concrete step-by-step instruction or "
                  "interface label for enabling or using the AI interview "
                  "assistant, nor does any source give a specific mechanism, "
                  "number, or named technique beyond the generic description "
                  "of real-time answers.")
    _NARR_CTX = ("This AI tool will assist you during live interviews! "
                 "During the call Invisible AI listens. Real-time answers "
                 "appear in an overlay. Walk in confident.")

    _q_list = _mn._gap_queries([_GAP_LIST, _GAP_DEMO], 5,
                               "5 AI Tools Every Student MUST-TRY")
    check("a refusal that lists its subjects becomes those subjects",
          sorted(_q_list) == ["ChatGPT", "Grammarly", "Notion AI",
                              "Perplexity", "Wolfram Alpha"], str(_q_list))
    # Planted failure: the matcher that only looks for capitalised runs returns
    # the first words of the refusal's sentences as its search terms.
    _naive = re.findall(r"[A-Z][A-Za-z0-9]*(?:[ -][A-Z][A-Za-z0-9]*)?",
                        _GAP_NARR)[:3]
    check("planted: capitalised runs alone really do read like subjects",
          _naive[:2] == ["Specific UI", "AI"], str(_naive))
    _q_narr = _mn._gap_queries([_GAP_NARR, _GAP_NARR2], 5, _NARR_CTX)
    check("narrative capitals are not subjects, and the loop says so",
          _q_narr == [], str(_q_narr))
    check("a brand named once inside a list still earns a lookup",
          sorted(_mn._gap_queries(["No excerpt supports Sora, Runway, Pika "
                                   "output lengths"], 5, ""))
          == ["Pika", "Runway", "Sora"], "")
    _q_echo = _mn._gap_queries(["Exact excerpts are missing for the claim"],
                               5, "")
    check("an instruction echoed back is not a thing to search",
          _q_echo == [], str(_q_echo))

    # Measured 2026-12-16 on the live ship shift (output/_ship_try7.log,
    # attempt 2): the loop printed "reading for: Closing, Compare, Down, First,
    # Home" -- five lookups, 44 seconds, and every one of them a word the scraped
    # page uses (nav labels, breadcrumb items). A subject found only in the
    # corpus is prose unless content_gen already knows it as a brand.
    _PAGE = ("15 Ways to Make Money Without a Job. Home, Money, Careers, "
             "Closing, Compare, Down. First, sign up for the program. Apply "
             "to the Shopify Affiliate Program. PayPal pays affiliates up to "
             "$150 per qualified referral when a new merchant signs up.")
    _GAP_PAGE = ("Specific, verifiable details about a low-cost method to earn "
                 "money (platform name, payout rates, step-by-step interface "
                 "actions, concrete earnings figures) are not present in the "
                 "provided excerpts.")
    _q_page = _mn._gap_queries([_GAP_PAGE], 5, _PAGE)
    check("the page's own nav and button words earn no lookup slot",
          not [q for q in _q_page if str(q).lower() in
               {"closing", "compare", "down", "first", "home", "apply",
                "install", "sign", "save", "advanced"}], str(_q_page))
    check("planted: the same corpus still gives up the brand it names",
          "PayPal" in _q_page, str(_q_page))

    # A qualified lookup reads a different page than a bare name. Measured the
    # same minute: gather("Perplexity") leads with the information-theory
    # measure, gather("Perplexity how to use") leads with "Learn to use
    # Perplexity AI's source selector, Projects, and Pro features".
    check("a refusal about interface labels asks the 'how to use' page",
          _mn._gap_qualifier([_GAP_LIST, _GAP_DEMO]) == "how to use",
          _mn._gap_qualifier([_GAP_LIST, _GAP_DEMO]))
    check("one about numbers asks the pricing page instead",
          _mn._gap_qualifier(["No quantitative figures support the claims"])
          == "pricing", _mn._gap_qualifier(["No quantitative figures "
                                            "support the claims"]))
    check("and a refusal that asks for nothing classifiable asks for nothing",
          _mn._gap_qualifier(["The sources are about a different product"])
          == "", _mn._gap_qualifier(["The sources are about a different "
                                     "product"]))

    # Measured 2026-12-17 on run 13 attempt 3 ("Hello Around the World"): the
    # refusal asked for greeting words, its sentence also contained "step-by-step
    # beats", and first-match-wins hung "how to use" on every entity. The live
    # keyless lane then answered "Hungary how to use" with a page about post-war
    # squatters; "Hungary greetings" and "Mexico greetings" returned the greeting
    # page the script needed. A language gap has to ask for the language.
    _GAP_HELLO = ("Need specific greetings or procedural details from sources "
                  "to construct step-by-step beats.")
    check("a gap that wants greetings asks for greetings, not a manual",
          _mn._gap_qualifier([_GAP_HELLO]) == "greetings",
          _mn._gap_qualifier([_GAP_HELLO]))
    check("planted: the same sentence cannot fall back to the old suffix",
          "step" in _GAP_HELLO.lower()
          and _mn._gap_qualifier([_GAP_HELLO]) != "how to use",
          _mn._gap_qualifier([_GAP_HELLO]))
    check("planted: a real interface gap still gets its 'how to use'",
          _mn._gap_qualifier([_GAP_NARR]) == "how to use",
          _mn._gap_qualifier([_GAP_NARR]))

    # Measured 2026-12-17 on the shelf this topic actually filed
    # (output/.topicfacts/whats-the-most-popular-foods-around-the-world-*):
    # _entities cut sliding pairs out of the title -- "Popular Foods", "Foods
    # Around", "Whats" -- and the tier kept any page sharing ANY word, so the
    # food film carried a woodworking magazine ("popular"), a 1979 album
    # ("around") and WhatsApp ("whats", whose summary really says "most popular
    # messenger app"). 5 of 14 facts about nothing to do with eating, and
    # read_terms returned whatsapp/woodworking/cruz/stiff as the proper nouns
    # the script should name. A grade word ranks a subject, it is not one.
    _FOOD_T = "Whats The Most Popular Foods Around The World"
    check("a ranking word cannot be the word that says a page is the topic",
          _re_mod._anchors("Popular Foods") == ["foods"]
          and _re_mod._anchors("Whats") == [],
          str(_re_mod._anchors("Popular Foods")))
    check("planted: the magazine, the album and the messenger all lose their anchor",
          not [d for e in _re_mod._entities(_FOOD_T)
               for d in _re_mod._anchors(e)
               if any(d in t.lower() for t in ("Popular Woodworking",
                                               "Fool Around", "WhatsApp"))],
          str([(e, _re_mod._anchors(e))
               for e in _re_mod._entities(_FOOD_T)]))
    check("planted: a brand topic keeps its anchor through the same law",
          _re_mod._anchors("Wolfram Alpha") == ["wolfram", "alpha"]
          and _re_mod._anchors("Top Perplexity Features") == ["perplexity",
                                                              "features"],
          str(_re_mod._anchors("Top Perplexity Features")))

    _F1 = {"text": "Perplexity is a search engine founded in 2022.",
           "url": "https://u1"}
    _F2 = {"text": "Learn to use the source selector, Projects and Pro "
                   "features before the answer is cited.", "url": "https://u2"}
    _picked = _mn._gap_pick("Perplexity", [_F2, _F1], 1)
    check("the excerpt that spells the subject is the one carried",
          _picked == [_F1], str(_picked))
    check("planted: an excerpt that never names it is still second choice",
          _mn._gap_pick("Perplexity", [_F2], 1) == [_F2], "")
    check("and an empty read stays empty rather than raising",
          _mn._gap_pick("Perplexity", [], 2) == [], "")

    # The second half of the same night: the window filled with buttons. "Try
    # ChatGPT (opens in a new window) Login" and "Get Grammarly It's free" were
    # carried as evidence beside two article titles, and the refusal was right.
    _STUB = {"text": "Try ChatGPT (opens in a new window) Login", "url": "s1"}
    _DEF = {"text": "ChatGPT is a generative artificial intelligence (AI) "
                    "chatbot developed by OpenAI and released in 2022.",
            "url": "s2"}
    _MECH = {"text": "Open a project in ChatGPT, attach the PDF in the "
                     "composer, then pick Browse with context so the answer "
                     "is grounded in your own file.", "url": "s3"}
    check("a nav label is never carried while a sentence is available",
          [f["url"] for f in _mn._gap_pick("ChatGPT", [_STUB, _DEF, _MECH],
                                           2)] == ["s2", "s3"],
          str([f["url"] for f in _mn._gap_pick("ChatGPT", [_STUB, _DEF, _MECH],
                                               2)]))
    check("planted: the stub really is the shape a scraper returns",
          _mn._gap_usable(_STUB) is False and _mn._gap_usable(_MECH) is True,
          "")
    check("and a lookup that returned only furniture still contributes",
          [f["url"] for f in _mn._gap_pick("ChatGPT", [_STUB], 2)] == ["s1"],
          "")
    check("a headline is refused on length, not on luck",
          _mn._gap_usable({"text": "What is Notion AI? And how to use it",
                           "url": "t1"}) is False, "")
    check("and a broken record is unusable rather than an exception",
          _mn._gap_usable(None) is False and _mn._gap_usable({}) is False, "")

    # The widening has to survive the drafting call: widened excerpts first,
    # the qualifier on the lookup, the redraft told what changed.
    check("the stage asks the qualified page, not the bare name",
          '_gather((f"{_q} {_sfx}" if _sfx else _q)' in _msrc, _msrc[:0])
    check("the stage selects excerpts through the name preference",
          "_gap_pick(_q, _read" in _msrc, "")
    check("the redraft is told which sources are new",
          "are new since" in _msrc and "widened with" in _msrc, "")
    check("and a redraft is asked exactly once",
          _msrc.count("Evidence widened with") == 1
          and _msrc.count("redrafting once") == 1, "")

    # The capitalisation matcher reads a refusal's HEADINGS as subjects. Same
    # live run, verbatim output: "reading for: During, Invisible AI, Real,
    # Real-Time Interview Assistant, Walk [how to use]" -- three of five lookup
    # slots spent reading pages about walking, inside the widened window that
    # the render then had to draft from.
    _CTX_FX = ("Best AI interview helpers\n"
               "During class the assistant whispers an answer.\n"
               "Walk into the room with the tool open.\n"
               "During an exam the tool pauses itself.\n"
               "Real-time answers arrive in one second.\n"
               "Real help appears when the question is long.\n"
               "Try the Invisible AI assistant before your next call.")
    _GAPS_FX = ["Specific UI element names and exact interaction steps are not "
                "present in the supplied excerpts.",
                "No excerpts provide a mechanism, interface label, or "
                "measurable outcome. The available texts only describe "
                "real-time answers or invisible assistant without evidence."]
    check("a word that only ever opens a heading is not a subject",
          _mn._gap_queries(_GAPS_FX, 5, _CTX_FX) == [],
          str(_mn._gap_queries(_GAPS_FX, 5, _CTX_FX)))
    check("planted: a name the sources use inside a sentence still earns "
          "its lookup", _mn._gap_queries(
              _GAPS_FX, 5, _CTX_FX + " the Invisible AI overlay stays hidden "
              "because the Invisible AI feed runs offline") == ["Invisible AI"],
          str(_mn._gap_queries(
              _GAPS_FX, 5, _CTX_FX + " the Invisible AI overlay stays hidden "
              "because the Invisible AI feed runs offline")))
    check("and a refusal that lists its names still yields all of them",
          _mn._gap_queries(
              ["Specific mechanism, interface labels, or quantitative claims "
               "for each AI tool cannot be supported: ChatGPT, Perplexity, "
               "Grammarly, Notion AI, Wolfram Alpha"], 5, "")
          == ["ChatGPT", "Grammarly", "Notion AI", "Perplexity",
              "Wolfram Alpha"], "")
    check("the frequency law counts mid-sentence use, not bare repetition",
          "_mid.get(_key, 0) >= 1" in _msrc
          and '"\\n" not in _pre[len(_before):]' in _msrc, "")

    # ------------------------------------------------------------------
    # THE REFUSAL IS NOT A SHOPPING LIST (measured 2026-12-16, the ship shift
    # that ran "Earning money with Ai !" and died holding 14 facts about
    # German cinema). Verbatim from output/_ship_try9.log:
    #   "reading for: Gisela Schmidting, Gustav Knuth, YouTube,
    #    Earn Extra Money, Fritz L."
    #   "Retrieved excerpts consist primarily of unrelated biographical
    #    entries (Gisela Schmidting, Fritz L'Allemand) and high-level
    #    summaries without concrete execution steps."
    # The gap lane read the second sentence as a work order. Three of five
    # lookup slots and two brain calls went to wikipedia.de articles about
    # actors, and the payout-rate gap the refusal actually had stayed open.
    # ------------------------------------------------------------------
    _FILM_TOPIC = "Earning money with Ai !"
    _FILM_GAPS = [
        "No excerpt supports earning over 10 Lakhs a month or any side "
        "hustle generating that specific income level",
        "Retrieved excerpts consist primarily of unrelated biographical "
        "entries (Gisela Schmidting, Fritz L'Allemand) and high-level "
        "summaries without concrete execution steps."]
    _FILM_CTX = (
        _FILM_TOPIC + " The cast included Romy Schneider, Karlheinz Martin, "
        "Toni Sailer, Gisela Schmidting and Gustav Knuth. Fritz L'Allemand "
        "directed the 1955 picture; Ludwig II was a biopic. Ways to earn: "
        "ChatGPT, Fiverr, Upwork, YouTube, Stripe. Midjourney was founded in "
        "2021 by David Holz. Open Midjourney, pick a style, then paste the "
        "prompt into the box. Closing, Compare, Down, First, Home, Sign Up, "
        "Read More, Terms of Service are links on the page.")
    _q_film = _mn._gap_queries(_FILM_GAPS, 5, _FILM_CTX, _FILM_TOPIC)
    _ACTORS = ("schmidting", "knuth", "fritz", "schneider", "sailer",
               "martin", "ludwig")
    check("planted: a money run stops buying German film biographies",
          not [q for q in _q_film if any(a in q.lower() for a in _ACTORS)],
          str(_q_film))
    check("and the names the topic is really about stay readable",
          "ChatGPT" in _q_film and "YouTube" in _q_film, str(_q_film))
    check("page chrome is never a lookup",
          not [q for q in _q_film
               if q.strip().lower() in ("closing", "compare", "down",
                                        "first", "home")], str(_q_film))
    _noTopic = _mn._gap_queries(_FILM_GAPS, 9, _FILM_CTX)
    _CHROME = ("closing", "compare", "down", "first", "home", "sign up",
               "read more", "log in", "get started")
    check("planted: page chrome is blocked even with no topic to match",
          not [q for q in _noTopic if q.strip().lower() in _CHROME],
          str(_noTopic))
    _bioF = _mn._gap_bionames(_FILM_CTX)
    check("planted: the corpus really does offer the actors as subjects",
          "gisela schmidting" in _bioF and "romy schneider" in _bioF,
          str(sorted(_bioF))[:90])
    check("the biography law drops the actors the refusal never named",
          not [q for q in _noTopic if any(a in q.lower() for a in _ACTORS)],
          str(_noTopic))
    check("and a name that also sits in a how-to sentence is not a biography",
          "midjourney" not in _bioF,
          f"bio={sorted(_bioF)}")
    check("the gate costs no real brand its slot",
          "Fiverr" in _noTopic and "Upwork" in _noTopic, str(_noTopic))
    check("the dismissal alone already drops the ones it named",
          not [q for q in _noTopic if "schmidting" in q.lower()],
          str(_noTopic))
    _dF, _mF = _mn._gap_verdicts(_FILM_GAPS)
    check("the refusal's own examples are filed as verdicts, not demands",
          "gisela schmidting" in _dF and "gisela schmidting" not in _mF,
          str(sorted(_dF))[:80])
    check("a name the refusal both dismisses and demands is demanded",
          "Perplexity" not in _mn._gap_verdicts(
              ["The excerpts about Perplexity are unrelated biographical "
               "noise", "Add the interface steps for Perplexity"])[0],
          str(_mn._gap_verdicts(["The excerpts about Perplexity are "
                                 "unrelated biographical noise",
                                 "Add the interface steps for Perplexity"])))
    check("a dismissal never reads as a demand for an unnamed set",
          _mn._gap_set_demand(_FILM_GAPS) is False,
          str(_mn._gap_set_demand(_FILM_GAPS)))
    check("and a refusal that does ask for a set opens the corpus lists",
          _mn._gap_set_demand([
              "No source gives interface details for the five AI tools "
              "listed in the sources."]) is True, "")
    # The 2026-12-15 law must survive the new gate: when the refusal demands
    # the members of a set, the names come out of the sources, and no source
    # name ever appears in the topic's own words.
    _q_set = _mn._gap_queries(
        ["No source provides specific mechanisms, numbers, or interface "
         "details for the five AI tools listed in the sources."], 5,
        "Best AI tools: ChatGPT, Perplexity, Grammarly, Notion AI, "
        "Wolfram Alpha.", "How to Make Monetizable Faceless Youtube Videos")
    check("planted: a set the refusal demands is still read out of the corpus",
          "Grammarly" in _q_set and "Perplexity" in _q_set, str(_q_set))
    check("the stage hands the gap lane the topic it must stay inside",
          "_gap_queries(_gaps, GAP_LOOKUPS, _ctx, topic)" in _msrc, "")
    check("and the lane marks the biographies before it trusts any name",
          "_bio = _gap_bionames(_all)" in _msrc, "")

    # ------------------------------------------------------------------
    # THE PRE-FLIGHT ASKS WHOSE STORY IT IS (2026-12-16)
    # The autopilot's own gate, launcher._researchable, decided a money topic was
    # researchable from nine usable sentences about German actors. The count was
    # true and the corpus was elsewhere, and a pick spent itself on the shift.
    # ------------------------------------------------------------------
    _BIO_FACTS = [
        {"text": "Gisela Schmidting (born 1922) was a German film actress.",
         "site": "de.wikipedia.org"},
        {"text": "Romy Schneider starred in the 1955 picture.",
         "site": "de.wikipedia.org"},
        {"text": "The film was directed in Munich after the war.",
         "site": "de.wikipedia.org"}]
    _MONEY_TOPIC = "Side Hustles That Can Earn More Than 10 Lakhs a Month"
    check("planted: a shelf of biographies is not evidence for a money topic",
          not any(_mn._on_topic(_f, _MONEY_TOPIC) for _f in _BIO_FACTS),
          str([_mn._on_topic(_f, _MONEY_TOPIC) for _f in _BIO_FACTS]))
    _MONEY_FACTS = [
        {"text": "Freelancers can earn more when they invoice in dollars.",
         "site": "forbes.com"},
        {"text": "A side hustle that pays monthly still needs a payout method.",
         "site": "businessinsider.com"}]
    check("and the sentences that really are about the topic still count",
          all(_mn._on_topic(_f, _MONEY_TOPIC) for _f in _MONEY_FACTS),
          str([_mn._on_topic(_f, _MONEY_TOPIC) for _f in _MONEY_FACTS]))
    check("a brand's own page counts even where the copy never spells itself",
          _mn._on_topic({"text": "Your first order carries a service fee.",
                         "site": "www.fiverr.com"}, "Fiverr fees for starters"),
          "")
    _LEARN = {"text": "Students learn to budget.", "site": "x.com"}
    check("learning never answers for earn, and hustles still meets hustle",
          not _mn._on_topic(_LEARN, "how to earn money")
          and _mn._on_topic({"text": "Hustling takes a whole weekend.",
                             "site": "x.com"}, "Side Hustles"),
          f"learn={_mn._on_topic(_LEARN, 'how to earn money')}")
    check("a topic with no words to match is unmeasured, not refused",
          _mn._on_topic({"text": "anything at all about the thing",
                         "site": ""}, "?! \U0001f916 !!"), "")
    # ------------------------------------------------------------------
    # A HEADLINE NEEDS A SUBJECT BEFORE IT NEEDS A SEARCH (2026-12-16)
    # The same shift, one stage earlier: "DO THIS To Make Money Online" cleared
    # the count, spent a crew run, and parked on a hook demand no source can
    # answer. The words in that title are all words a page says AT the reader.
    # ------------------------------------------------------------------
    _GAP_TITLE = "DO THIS To Make Money Online \U0001F4B0"
    check("planted: a call-to-action headline names nothing a lookup can answer for",
          _mn.headline_subjects(_GAP_TITLE) == [],
          str(_mn.headline_subjects(_GAP_TITLE)))
    check("and a nav-verb headline is the same hole",
          _mn.headline_subjects("Watch This Video: How To Make Money") == [],
          str(_mn.headline_subjects("Watch This Video: How To Make Money")))
    _SHIP_TITLE = "RTX 5090 GPUs can earn $0.30 per hour on rental platforms"
    check("the headline this machine shipped with does carry its subjects",
          {"rental", "gpus", "platforms"} <= set(_mn.headline_subjects(_SHIP_TITLE)),
          str(_mn.headline_subjects(_SHIP_TITLE)))
    check("a curiosity gap about a named thing keeps the named thing",
          "youtube" in _mn.headline_subjects(
              "The easiest way to make money on YouTube!"),
          str(_mn.headline_subjects("The easiest way to make money on YouTube!")))
    check("every subject it returns is a word the gap lane would also read",
          all(_re_mod._distinctive(w) and w not in _mn._GAP_NAV
              for w in _mn.headline_subjects(_SHIP_TITLE)), "")
    _lpre2 = (BASE / "launcher.py").read_text(encoding="utf-8")
    _subj = _lpre2.find("if not headline_subjects(topic):")
    _got = _lpre2.find("gather(topic, niche or \"\", budget=45.0)")
    check("planted: the pre-flight refuses a subject-free pick before it searches",
          0 < _subj < _got, (_subj, _got))
    try:
        import launcher as _lau
        _keepG = _re_mod.gather
        _re_mod.gather = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("a subject-free pick spent a search"))
        try:
            _vG = _lau._researchable(_GAP_TITLE, "Finance")
        finally:
            _re_mod.gather = _keepG
        check("so the pick is refused with a reason and no lookup spent",
              _vG[0] is False and "names nothing" in _vG[1], str(_vG)[:120])
        _keepG2 = _re_mod.gather
        _re_mod.gather = lambda *a, **k: {"facts": [], "engine": "stub"}
        try:
            _vH = _lau._researchable(_SHIP_TITLE, "Tech")
        finally:
            _re_mod.gather = _keepG2
        check("a pick with a subject still reaches the evidence lanes",
              _vH[0] is False and "stub" in _vH[1], str(_vH)[:120])
    except AssertionError as _eLA:
        check("planted: a subject-free pick must not spend a search", False,
              str(_eLA))
    _lpre = (BASE / "launcher.py").read_text(encoding="utf-8")
    check("the shift's own pre-flight reads the subject, not the shelf length",
          "_on = [f for f in _us if _on_topic(f, topic)]" in _lpre
          and "len(_on) < SHIP_EVIDENCE_MIN" in _lpre, "")
    _twF = _mn.topic_words("That Side Hustle Can Earn More")
    check("furniture is filtered whatever the title's case",
          not ({"that", "more"} & _twF) and {"side", "hustle", "earn"} <= _twF,
          str(sorted(_twF)))
    check("a short word still meets itself through its punctuation",
          _mn._on_topic({"text": "There was a war.", "site": ""}, "the war"),
          "")

    # ------------------------------------------------------------------
    # THE ANCHOR LAW (same night, upstream). The actors were not in the corpus
    # by accident: research_engine._entities() glued the Title-Cased demand
    # "Side Hustles That Can Earn More Than 10 Lakhs a Month" into the pair
    # "Hustles That", Wikipedia's opensearch answered the 1952 film "That Can
    # Happen to Anyone", and the anchor guard passed it -- because "that"
    # counted as a distinctive word. A demonstrative is not a subject.
    # ------------------------------------------------------------------
    _DEMAND = "Side Hustles That Can Earn More Than \u20b910 Lakhs a Month"
    _res_src = (BASE / "research_engine.py").read_text(encoding="utf-8")
    check("planted: 'that' can never anchor an encyclopedia page",
          "that" not in _re_mod._anchors("Hustles That")
          and _re_mod._anchors("That Can") == [], str(_re_mod._anchors("That Can")))
    check("the film page is refused for a money demand",
          not [e for e in _re_mod._entities(_DEMAND)
               if any(a in "that can happen to anyone"
                      for a in _re_mod._anchors(e))],
          str(_re_mod._entities(_DEMAND)))
    check("a real brand still anchors its own page",
          _re_mod._anchors("Perplexity AI") == ["perplexity"],
          str(_re_mod._anchors("Perplexity AI")))
    check("and a compound subject is still one lookup",
          "Canva Templates" in _re_mod._entities(
              "Best Canva Templates For Etsy Listings"),
          str(_re_mod._entities("Best Canva Templates For Etsy Listings")))
    check("the pair builder drops furniture instead of asking it",
          "in _FURNITURE or _p[1].lower() in _FURNITURE" in _res_src, "")
    check("the wiki lane refuses an entity that names no subject",
          "named no subject to match" in _res_src, "")

    # ------------------------------------------------------------------
    # THE PAGE LANE HAS TO READ THE PAGE (measured 2026-12-15).
    # A single-subject topic parked on "interface labels, or quantitative
    # claims cannot be supported by the provided excerpts" while the page it
    # had fetched offered 77 candidate lines including 'Click "Choose sources"
    # in the search bar' and "$17/month when billed annually". The lane kept
    # the first two sentences of each page -- the intro -- and threw the rest
    # away, so the window was six scraps and the refusal was true of them.
    _rsrc = (BASE / "research_engine.py").read_text(encoding="utf-8")
    _LABEL = 'Click "Choose sources" in the search bar and pick Academic.'
    _PRICE = "Perplexity Pro costs $17/month when billed annually."
    _VAGUE = "Perplexity is an AI search engine that students open first."
    _PROMO = ("For a detailed side-by-side, our full Perplexity AI review "
              "covers the plans.")
    _CRUMB = "Home / Learn / How to Use Perplexity AI: A Complete Guide (2026)"
    _HEAD = "How to Use Perplexity AI: 5 Steps"
    check("a quoted label and a number both beat a vague sentence",
          min(_re_mod._web_score(_LABEL), _re_mod._web_score(_PRICE))
          > _re_mod._web_score(_VAGUE),
          f"label={_re_mod._web_score(_LABEL)} price="
          f"{_re_mod._web_score(_PRICE)} vague={_re_mod._web_score(_VAGUE)}")
    check("a link to the publisher's own other article is not evidence",
          _re_mod._web_score(_PROMO) < _re_mod._web_score(_VAGUE),
          f"promo={_re_mod._web_score(_PROMO)} vague={_re_mod._web_score(_VAGUE)}")
    check("breadcrumb furniture and bare headings score under zero",
          _re_mod._web_score(_CRUMB) < 0 and _re_mod._web_score(_HEAD) < 0,
          f"crumb={_re_mod._web_score(_CRUMB)} head={_re_mod._web_score(_HEAD)}")
    check("planted: the scorer cannot be won by noise",
          _re_mod._web_score(None) == 0 and _re_mod._web_score("") == 0
          and isinstance(_re_mod._web_score(12345), int)
          and isinstance(_re_mod._web_score({"text": "a dict"}), int), "")
    check("the page lane keeps more than the first two lines it sees",
          int(_re_mod._WEB_PAGE_FACTS) >= 4
          and "_keep[:2]" not in _rsrc, str(_re_mod._WEB_PAGE_FACTS))
    check("and ranks them, so the window holds the step not the intro",
          "_keep.sort(key=_web_score" in _rsrc, "")
    _DUP_A = ('Use the source selector to target source types - Click '
              '"Choose sources" in the search bar and pick where Perplexity '
              "looks, such as Web or Academic.")
    _DUP_B = ('What are Perplexity Focus Modes? Focus modes are now the source '
              'selector. Click "Choose sources" in the search bar to pick '
              "where Perplexity looks: Web for the open internet.")
    check("the same step rewritten as an FAQ collapses to one excerpt",
          _re_mod._web_overlap(_DUP_A, _DUP_B) is True
          and _re_mod._web_overlap(_DUP_B, _DUP_A) is True, "")
    check("planted: a different fact is never called a duplicate",
          _re_mod._web_overlap(_PRICE, _DUP_A) is False
          and _re_mod._web_overlap(_LABEL, "Click submit and the research "
              "mode begins processing while the interface shows progress.")
          is False, "")
    check("page-read excerpts are woven into the window, not queued behind it",
          "_mix.extend(_src[:2])" in _rsrc
          and "facts = list(facts) + _added" not in _rsrc, "")

    # A quotation is checked against the page that carries it. Measured the same
    # day: a finished eight-line script parked because the brain wrote a plain
    # hyphen for the page's non-breaking one, and because a truncated quote was
    # written with an ellipsis -- the words were in the source both times.
    _SRC = ("Perplexity uses a \u2011hyphen and \u201ccurly\u201d quotes "
            "\u2014 plus a long second half of the sentence here.")
    check("typography alone never voids a quotation",
          _re_mod._quote_matches(
              'Perplexity uses a -hyphen and "curly" quotes - plus a long '
              "second half of the sentence here.", _SRC) is True, "")
    check("an ordered splice cites both halves verbatim",
          _re_mod._quote_matches("Perplexity uses a \u2011hyphen ... "
                                 "second half of the sentence here.",
                                 _SRC) is True, "")
    check("planted: a changed word still fails",
          _re_mod._quote_matches(
              "Perplexity uses a hyphen and curly quotes only.", _SRC) is False
          and _re_mod._quote_matches(
              "Perplexity invents a sentence the page never printed.",
              _SRC) is False, "")
    check("planted: a reversed or fragmentary splice fails too",
          _re_mod._quote_matches("second half of the sentence here. ... "
                                 "Perplexity uses a \u2011hyphen",
                                 _SRC) is False
          and _re_mod._quote_matches("here ... second half of the sentence",
                                     _SRC) is False, "")
    check("and an empty quote matches nothing, on either side",
          _re_mod._quote_matches("", _SRC) is False
          and _re_mod._quote_matches("Perplexity", "") is False
          and _re_mod._quote_matches(None, _SRC) is False, "")

    # A mistyped source ID is a credit error, not a fabricated claim. The first
    # draft the widened window produced had six quotes and one of them named the
    # neighbouring excerpt; the script died for a copy-paste slip.
    _S1 = {"text": "Click submit and research mode begins processing.",
           "url": "https://example.com/a", "site": "example.com", "kind": "web"}
    _S2 = {"text": "Research mode performs a wide sweep of hundreds of sources.",
           "url": "https://example.com/b", "site": "example.com", "kind": "web"}
    _S3 = {"text": "Research mode performs a wide sweep of hundreds of sources.",
           "url": "https://example.com/c", "site": "example.com", "kind": "web"}

    def _res(*facts):
        return {"facts": list(facts), "window": 8}

    def _line(_quote, _sid, _src):
        _ids = {s["url"]: s["id"] for s in _re_mod.evidence_sources(_src)}
        _ln = {"text": "It reads hundreds of pages before it answers.",
               "section": "step", "claim_type": "factual",
               "support": [{"source_id": _ids[_sid], "quote": _quote}],
               "support_note": "same page, same sentence",
               "demonstration_required": {
                   "starting_state": "a closed browser window",
                   "action": "open the app and submit one question",
                   "observable_result": "an answer with numbered citations"}}
        _ln["_draft_binding"] = _re_mod.draft_line(dict(_ln))["_draft_binding"]
        return _ln

    _wrong = _line("Research mode performs a wide sweep of hundreds of sources.",
                   _S1["url"], _res(_S1, _S2))
    try:
        _re_mod.validate_draft_evidence([_wrong], _res(_S1, _S2))
        _moved = True
        _err = ""
    except Exception as _e:  # noqa: BLE001
        _moved = False
        _err = f"{_e.__class__.__name__}: {_e}"
    check("a quote credited to the wrong excerpt is re-pointed, not parked",
          _moved is True, _err)
    check("planted: the re-point never invents a holder",
          _re_mod.repoint_citations(
              [_line("Perplexity never wrote this sentence at all.",
                     _S1["url"], _res(_S1, _S2))], _res(_S1, _S2)) == [], "")
    # Measured 2026-12-16 on the live topic "Space Shuttle Atlantis": the draft
    # quoted a sentence that sat on the shelf word for word (verified against
    # output/.topicfacts) and credited it to an id this run never issued. The
    # door checked the LABEL before the BYTES, so it reported "quote is absent
    # from the current source snapshot" and the whole 8-line draft parked. The
    # forgery is the quote, not the citation key.
    _ids2 = {s["url"]: s["id"] for s in _re_mod.evidence_sources(_res(_S1, _S2))}
    _ghost = {"text": "It reads hundreds of pages before it answers.",
              "section": "step", "claim_type": "factual",
              "support": [{"source_id": "source-never-issued",
                           "quote": _S2["text"]}],
              "support_note": "real bytes, invented key",
              "demonstration_required": {
                  "starting_state": "a closed browser window",
                  "action": "open the app and submit one question",
                  "observable_result": "an answer with numbered citations"}}
    _ghost["_draft_binding"] = _re_mod.draft_line(dict(_ghost))["_draft_binding"]
    try:
        _re_mod.validate_draft_evidence([_ghost], _res(_S1, _S2))
        _ghost_moved = True
        _ghost_err = ""
    except Exception as _e:  # noqa: BLE001
        _ghost_moved = False
        _ghost_err = f"{_e.__class__.__name__}: {_e}"
    check("planted: real bytes under an invented source id survive the door",
          _ghost_moved is True, _ghost_err)
    check("and their credit is rewritten to the excerpt that holds them",
          _ghost["support"][0]["source_id"] == _ids2[_S2["url"]],
          _ghost["support"][0]["source_id"])
    _nowhere = {"text": "It reads hundreds of pages before it answers.",
                "section": "step", "claim_type": "factual",
                "support": [{"source_id": "source-never-issued",
                             "quote": "Perplexity never wrote this sentence."}],
                "support_note": "invented bytes, invented key",
                "demonstration_required": {
                    "starting_state": "a closed browser window",
                    "action": "open the app and submit one question",
                    "observable_result": "an answer with numbered citations"}}
    _nowhere["_draft_binding"] = _re_mod.draft_line(dict(_nowhere))["_draft_binding"]
    try:
        _re_mod.validate_draft_evidence([_nowhere], _res(_S1, _S2))
        _nw_err = "did not raise"
    except Exception as _e:  # noqa: BLE001
        _nw_err = str(_e)
    check("a quote no page this run read still refuses, and says so plainly",
          "on no page this run read" in _nw_err, _nw_err[:90])
    _ambiguous = _line("Research mode performs a wide sweep of hundreds of "
                       "sources.", _S1["url"], _res(_S1, _S2, _S3))
    check("planted: a quote held by two excerpts is left for the gate",
          _re_mod.repoint_citations([_ambiguous], _res(_S1, _S2, _S3)) == [],
          "")
    # Third Atlantis park the same afternoon, on a different cause: the page
    # printed "The crew were instructed to use the remote manipulator system..."
    # and the brain cited it as "...the crew were instructed...", because a
    # quotation embedded mid-sentence loses its capital. Every letter matched;
    # only the case did, and eight honest lines died for it. Case is presentation.
    _CAP = {"text": "During the launch a piece of insulation struck the "
                    "underside. The crew were instructed to use the remote "
                    "manipulator system to survey the condition of the right "
                    "wing.",
            "url": "https://en.wikipedia.org/wiki/STS-27",
            "site": "en.wikipedia.org", "kind": "web"}
    _ids4 = {s["url"]: s["id"] for s in _re_mod.evidence_sources(_res(_CAP))}

    def _cl(_q):
        _l = {"text": "The arm checked the wing from orbit.",
              "section": "step", "claim_type": "factual",
              "support": [{"source_id": _ids4[_CAP["url"]], "quote": _q}],
              "support_note": "planted case check",
              "demonstration_required": {
                  "starting_state": "a wing with damaged tiles",
                  "action": "the crew point the arm at it",
                  "observable_result": "the damage is photographed"}}
        _l["_draft_binding"] = _re_mod.draft_line(dict(_l))["_draft_binding"]
        return _l
    _low = _cl("the crew were instructed to use the remote manipulator system")
    try:
        _re_mod.validate_draft_evidence([_low], _res(_CAP))
        _case_err = ""
    except Exception as _e:  # noqa: BLE001
        _case_err = str(_e)
    check("a capital the sentence lost is not a changed claim",
          _case_err == "", _case_err[:110])
    for _lbl, _bad in (
            ("a word swapped",
             "the crew were instructed to use the robotic manipulator system"),
            ("a word dropped",
             "the crew were instructed to use the remote system"),
            ("a word added",
             "the crew were never instructed to use the remote manipulator"),
            ("interior punctuation deleted",
             'during the launch, a piece of insulation struck the underside')):
        _pl2 = _cl(_bad)
        try:
            _re_mod.validate_draft_evidence([_pl2], _res(_CAP))
            _r2 = "did not raise"
        except Exception as _e:  # noqa: BLE001
            _r2 = str(_e)
        check(f"planted: {_lbl} still voids the quotation",
              "no page this run read" in _r2, _r2[:110])
    # The door used to stop at the first bad line, so a draft with three of them
    # cost three full runs to diagnose (measured 2026-12-16, Atlantis).
    _two = [_cl("the crew were told to pilot the shuttle home"),
            _cl("the arm was used to repaint the exterior tiles")]
    try:
        _re_mod.validate_draft_evidence(_two, _res(_CAP))
        _both = "did not raise"
    except Exception as _e:  # noqa: BLE001
        _both = str(_e)
    check("one refusal names every line it could not verify",
          "line 0" in _both and "line 1" in _both, _both[:140])
    # The figure demand, measured 2026-12-16 on the same topic's third park:
    # the shelf printed "over 700 tiles" and "135 shuttle missions" and the
    # draft spoke one number in eight lines.
    _FIG = {"text": "During the launch a piece of insulation shed, severely "
                    "damaging over 700 tiles and removing one tile altogether.",
            "url": "https://en.wikipedia.org/wiki/STS-27",
            "site": "en.wikipedia.org", "kind": "web"}
    _FIG2 = {"text": "Interactive touch screens let visitors explore all 135 "
                     "shuttle missions; the Astrovan served for 27 years.",
             "url": "https://www.kennedyspacecenter.com/tour/atlantis.html",
             "site": "www.kennedyspacecenter.com", "kind": "web"}
    _figs = _re_mod.shelf_figures(_res(_FIG, _FIG2))
    check("the shelf's own numbers are readable as figures",
          any("700" in f for f in _figs) and any("135" in f for f in _figs),
          str(_figs[:6]))
    check("a figure arrives with the words beside it, not alone",
          any("tiles" in f for f in _figs), str(_figs[:6]))
    _dm = _re_mod.figure_demand(_res(_FIG, _FIG2))
    check("the demand tells the draft what to say and how to prove it",
          "700" in _dm and "byte for byte" in _dm, _dm[:120])
    check("planted: a figure the draft already speaks is not demanded twice",
          "700" not in _re_mod.figure_demand(
              _res(_FIG, _FIG2),
              [{"text": "Atlantis lost over 700 tiles in 1988."}]),
          _re_mod.figure_demand(_res(_FIG, _FIG2),
                                [{"text": "Atlantis lost over 700 tiles."}])[:120])
    check("and a shelf with no numbers demands nothing",
          _re_mod.figure_demand(_res(_S1)) == "",
          _re_mod.figure_demand(_res(_S1))[:90])
    _msrc = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("the draft ask is handed that demand",
          "figure_demand as _fdQ" in _msrc
          and "_facts_block = f\"{_facts_block}{_fign}\"" in _msrc,
          "the writer is still asked blind")
    check("and a filler park names the numbers the next draft must say",
          "lines concrete; the shelf" in _msrc
          and "shelf_figures as _sfQ" in _msrc,
          "the park record still says only 1/8")
    # Measured 2026-12-16 on the live Atlantis shelf: the first pass of this
    # instrument answered "in April 1985 .", "was STS- 51 -J made" and
    # ". [ 45 ]" -- prose and citation furniture handed to the writer as
    # numbers, while "over 700 tiles" went missing. Four laws came out of it.
    _FIG3 = {"text": "Its maiden flight was STS-51-J made from October 3 to 7, "
                     "1985. It was delivered to the Kennedy Space Center in "
                     "April 1985. [ 11 ]",
             "url": "https://en.wikipedia.org/wiki/Space_Shuttle_Atlantis",
             "site": "en.wikipedia.org", "kind": "web"}
    _f3 = _re_mod.shelf_figures(_res(_FIG3))
    check("a date range arrives as one figure, not three fragments",
          "October 3 to 7" in _f3, str(_f3))
    check("the month or the quantifier that names a number stays with it",
          "April 1985" in _f3 and "over 700 tiles"
          in _re_mod.shelf_figures(_res(_FIG)), str(_f3))
    check("planted: a wiki reference marker is never sold to the writer as a fact",
          not any(f.strip("[] ") == "11" for f in _f3), str(_f3))
    _res3 = _res(_FIG, _FIG2, _FIG3)
    _all = _re_mod.shelf_figures(_res3, 20)
    _blob = " ".join(" ".join(str(_s.get("text") or "").split())
                     for _s in _re_mod.evidence_sources(_res3))
    check("every figure the demand offers is a byte-slice of a page it read",
          all(f in _blob for f in _all),
          str([f for f in _all if f not in _blob]))
    check("planted: a bigger number that merely contains it is not the same figure",
          "700" in _re_mod.figure_demand(
              _res(_FIG), [{"text": "The repair bill was 1,700 dollars."}]),
          _re_mod.figure_demand(
              _res(_FIG), [{"text": "The repair bill was 1,700 dollars."}])[:120])
    # Measured 2026-12-16, second Atlantis attempt: the draft cited TWO spans of
    # one excerpt -- verbatim both -- in the reverse of the order that page
    # prints them, with a full stop the page put after a bracket. The matcher is
    # right to refuse a receipt that runs backwards (an inverted sequence is a
    # different claim), but the aired line is not the receipt, so the door now
    # restates the spans in page order instead of parking eight honest lines.
    _SP = {"text": "International Space Station assembly mission (carried and "
                   "assembled the Quest Joint Airlock ). The crew conducted "
                   "three space walks. STS-104 was the first shuttle mission "
                   "to fly with a Block II SSME .",
           "url": "https://en.wikipedia.org/wiki/Space_Shuttle_Atlantis",
           "site": "en.wikipedia.org", "kind": "web"}
    _SQ = ('STS-104 was the first shuttle mission to fly with a Block II SSME . '
           '... carried and assembled the Quest Joint Airlock.')
    _ids3 = {s["url"]: s["id"] for s in _re_mod.evidence_sources(_res(_SP))}
    _rv = {"text": "Atlantis carried and assembled the Quest airlock on STS-104.",
           "section": "step", "claim_type": "factual",
           "support": [{"source_id": _ids3[_SP["url"]], "quote": _SQ}],
           "support_note": "two spans, written backwards",
           "demonstration_required": {
               "starting_state": "a pad with a shuttle",
               "action": "the mission flies",
               "observable_result": "an airlock is installed"}}
    _rv["_draft_binding"] = _re_mod.draft_line(dict(_rv))["_draft_binding"]
    check("planted: the matcher itself still refuses a receipt that runs back",
          _re_mod._quote_matches(_SQ, _SP["text"]) is False, "")
    try:
        _re_mod.validate_draft_evidence([_rv], _res(_SP))
        _rv_err = ""
    except Exception as _e:  # noqa: BLE001
        _rv_err = f"{_e.__class__.__name__}: {_e}"
    check("a backwards splice is restated in page order, not parked",
          _rv_err == "", _rv_err[:120])
    check("and the restated receipt holds only words the page prints",
          _rv["support"][0]["quote"].index("carried and assembled")
          < _rv["support"][0]["quote"].index("STS-104")
          and _rv["text"] == "Atlantis carried and assembled the Quest airlock "
                             "on STS-104.",
          _rv["support"][0]["quote"][:120])
    for _lbl, _bad_q in (
            ("an invented word inside a span",
             _SQ.replace("Quest Joint Airlock", "Quest Joint Dock")),
            ("two fragments too short to prove anything",
             'Quest ... fly with a Block II'),
            ("a span no page carries",
             'STS-104 was the first shuttle mission to land in the Atlantic '
             '... carried and assembled the Quest Joint Airlock.')):
        _pl = {"text": _rv["text"], "section": "step", "claim_type": "factual",
               "support": [{"source_id": _ids3[_SP["url"]], "quote": _bad_q}],
               "support_note": "planted leak",
               "demonstration_required": _rv["demonstration_required"]}
        _pl["_draft_binding"] = _re_mod.draft_line(dict(_pl))["_draft_binding"]
        try:
            _re_mod.validate_draft_evidence([_pl], _res(_SP))
            _leak = "did not raise"
        except Exception as _e:  # noqa: BLE001
            _leak = str(_e) if "no page this run read" in str(_e) else f"LEAK: {_e}"
        check(f"planted: {_lbl} never buys a pass",
              "no page this run read" in _leak, _leak[:100])
    _xpage = {"text": _rv["text"], "section": "step", "claim_type": "factual",
              "support": [{"source_id": _ids3[_SP["url"]],
                           "quote": "Research mode performs a wide sweep of "
                                    "hundreds of sources. ... carried and "
                                    "assembled the Quest Joint Airlock"}],
              "support_note": "planted cross-page splice",
              "demonstration_required": _rv["demonstration_required"]}
    _xpage["_draft_binding"] = _re_mod.draft_line(dict(_xpage))["_draft_binding"]
    try:
        _re_mod.validate_draft_evidence([_xpage], _res(_SP, _S2))
        _xp = "did not raise"
    except Exception as _e:  # noqa: BLE001
        _xp = str(_e)
    check("planted: a splice across two pages cannot be laundered by one credit",
          "no page this run read" in _xp, _xp[:110])
    _tampered = _line("Research mode performs a wide sweep of hundreds of sources.",
                      _S2["url"], _res(_S1, _S2))
    _tampered["text"] = "It invents a claim about the product instead."
    try:
        _re_mod.validate_draft_evidence([_tampered], _res(_S1, _S2))
        _held = False
    except Exception:  # noqa: BLE001
        _held = True
    check("and words changed after drafting still refuse the whole script",
          _held is True, "")

    # ------------------------------------------------------------------
    # A REJECTED QUOTE IS A WORK ORDER, NOT A GRAVE (measured 2026-12-15 21:43).
    # groq returned a full 8-line draft on "This AI tool will assist you during
    # live interviews!" and `validate_draft_evidence` refused one quote the
    # snapshot did not carry. The brain's OWN refusal (`missing_evidence`) feeds
    # the read-and-redraft lane; the validator's refusal fed nothing, so the run
    # printed "no supported draft returned" with zero lookups, zero redrafts and
    # an empty park line. The lane existed and the defect was that only one of
    # the two ways a draft can fail knew about it.
    import script_ai as _sa
    _ghost_src = _res(_S1, _S2)
    _ghost = _line("Perplexity never wrote this sentence at all.",
                   _S1["url"], _res(_S1, _S2))
    try:
        _re_mod.validate_draft_evidence([_ghost], _ghost_src)
        _refused, _ghost_err = False, "(the quote passed the validator)"
    except Exception as _e:  # noqa: BLE001
        _refused, _ghost_err = True, str(_e)
    check("planted: the validator really refuses that draft", _refused,
          _ghost_err)
    check("the refused quote comes back as the thing to read for",
          _mn._unverified_demand([_ghost], _ghost_err, _ghost_src)
          == "Perplexity never wrote this sentence at all.", _ghost_err)
    check("planted: a changed binding files no demand -- the park keeps its "
          "old shape", _mn._unverified_demand(
              [_ghost], "line 0: narration or evidence changed after drafting",
              _ghost_src) == "", "an unquoted refusal must not search")
    check("planted: an error that names no line files no demand either",
          _mn._unverified_demand([_ghost], "no evidence-linked draft lines",
                                 _ghost_src) == "", "")
    _sa._GAPS["v"] = []
    _sa.record_evidence_gap("  Perplexity   never wrote this sentence at all. ")
    check("it lands at the head of the gap list, whitespace collapsed",
          _sa.evidence_gaps() == ["Perplexity never wrote this sentence at "
                                  "all."], str(_sa.evidence_gaps()))
    _sa.record_evidence_gap("Perplexity never wrote this sentence at all.")
    check("planted: filing the same demand twice is one demand",
          len(_sa.evidence_gaps()) == 1, str(_sa.evidence_gaps()))
    check("and the widened-window lane is what receives it",
          "_filegap(_demand)" in _msrc and "_unverified_demand(script, e, "
          "_research)" in _msrc, "")
    _sa._GAPS["v"] = [f"demand {i}" for i in range(9)]
    _sa.record_evidence_gap("one more demand")
    check("the list stays capped at six like the refusal's",
          len(_sa.evidence_gaps()) == 6
          and _sa.evidence_gaps()[0] == "one more demand",
          str(_sa.evidence_gaps()))
    _sa._GAPS["v"] = []

    # ---- topic hygiene -----------------------------------------------------
    # A scout shelf is scraped from YouTube titles, and a title is allowed to
    # be "I Will Make ₹10 Lakhs a Month 🤯". Measured 2026-12-16 on the live
    # shift: that emoji went into the research query verbatim, the encyclopaedia
    # and the keyless search both answered nothing to it, and the topic parked
    # as "no supported draft" — a hype glyph costing a video. The clean subject
    # must reach the query AND the cache key, or the same video asked twice
    # (once with the emoji, once without) researches twice.
    from research_engine import subject as _subj

    check("a scraped headline loses its glyphs, keeps its words",
          _subj("How To Earn Money Without Working? 🤔")
          == "How To Earn Money Without Working",
          repr(_subj("How To Earn Money Without Working? 🤔")))
    check("planted: money and units are not decoration",
          _subj("I Will Make ₹10 Lakhs a Month 🤯").endswith(
              "₹10 Lakhs a Month"),
          repr(_subj("I Will Make ₹10 Lakhs a Month 🤯")))
    check("a title that is nothing but glyphs has no subject",
          _subj("🤯🤯") == "", repr(_subj("🤯🤯")))
    check("a clean title is not touched",
          _subj("Best Budget Smart Home Hubs In 2026")
          == "Best Budget Smart Home Hubs In 2026")
    check("the cache key follows the subject, so one video researches once",
          _re_mod._slug("How To Earn Money Without Working? 🤔")
          == _re_mod._slug("How To Earn Money Without Working?"),
          "slug mismatch means a re-scrape on every re-pick")
    check("planted: an all-glyph topic still gets a real key",
          _re_mod._slug("🤯🤯").startswith("topic-")
          and len(_re_mod._slug("🤯🤯")) > len("topic-"),
          _re_mod._slug("🤯🤯"))
    _rsrc = open(os.path.join(os.path.dirname(os.path.abspath(_re_mod.__file__)),
                              "research_engine.py"), encoding="utf-8").read()
    check("gather() cleans the topic before any lane reads it",
          "topic = subject(topic) or topic" in _rsrc,
          "one clean above every lane, not four")

    # --- an audit line must survive its own character limit ------------------
    # Measured 2026-12-17 on the live ship shift: the autopilot printed
    # "could not open the source (ClipError: Could not fetch this public video.
    # The site may be unsupported, require a login, or block automated access. P)"
    # -- a cut taken from the FRONT of a message that puts its boilerplate first
    # and the real fault after "Details:". The owner read a truncated policy
    # paragraph instead of the one number that named the wall.
    import launcher as _lau17
    _boiler = ("Could not fetch this public video. The site may be unsupported, "
               "require a login, or block automated access. Private links, "
               "playlists and livestreams are not imported. ")
    _long17 = _boiler + "Details: ERROR: unable to download video data: HTTP 403"
    check("a truncated vendor error keeps the fault, not the policy paragraph",
          "403" in _lau17._short_reason(_long17, 120),
          _lau17._short_reason(_long17, 120))
    check("PLANTED: cutting from the front deleted the only useful word",
          "403" not in str(_long17)[:120], str(_long17)[:120][-40:])
    check("PLANTED: a short reason is left exactly as the vendor wrote it",
          _lau17._short_reason("ERROR: Private video", 120)
          == "ERROR: Private video", _lau17._short_reason("ERROR: Private video", 120))
    check("no reason at all still says what is missing",
          _lau17._short_reason("", 120) == "no address to open",
          _lau17._short_reason("", 120))
    check("and the limit is a limit",
          len(_lau17._short_reason(_long17 * 2, 120)) <= 120,
          len(_lau17._short_reason(_long17 * 2, 120)))

    print()
    if FAILS:
        print(f"FAIL {len(FAILS)} | " + "; ".join(FAILS))
        sys.exit(1)
    print(f"PASS {N_OK} | SKIP 0 | FAIL 0")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
