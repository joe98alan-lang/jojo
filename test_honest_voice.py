"""The honest-voice law, tested (2026-11-03).

Why this file exists: until today the channel's whole writing layer was
tuned to sound like a person describing what he did. Nobody on this channel
did any of it. These checks are the law the machine now obeys -- read
pages, report pages, invent nothing -- and they run offline so a buyer's
copy can re-prove them without a key.

Run: python test_honest_voice.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        FAILS.append(name)


def main():
    from quality_gate import (checks_first_person, script_teeth,
                               teach_floor)
    from script_ai import _audit_prompt
    from research_engine import NO_FACTS_BLOCK, as_prompt_block
    from script_ai import _prompt

    print("[1] the reading voice is allowed, the lived voice is not")
    ok, _ = checks_first_person([{"section": "method",
                                  "text": "I read the fee page: 20 cents."}])
    check("reading first person passes", ok)
    ok, det = checks_first_person([{"section": "hook",
                                    "text": "I refinished a $15 sofa "
                                            "in 90 minutes."}])
    check("lived first person fails", not ok, det)
    ok, _ = checks_first_person([{"section": "step",
                                  "text": "You sand it, then you list it."}])
    check("the viewer's own work passes", ok)
    ok, _ = checks_first_person([{"section": "cta",
                                  "text": "Comment GO and I will send "
                                          "the checklist."}])
    check("the CTA offer is not a biography", ok)

    print("[2] no canned line claims a life")
    import ast
    import re
    _person = re.compile(r"\b(I|my|me|we|our|ours|mine)\b")
    src = open(os.path.join(BASE, "content_gen.py"), encoding="utf-8").read()
    dirty = []
    for _ln in src.splitlines():
        s = _ln.strip().rstrip(",")
        if not (s.startswith('"') and s.endswith('"')):
            continue
        try:
            t = ast.literal_eval(s)
        except Exception:
            continue
        if not isinstance(t, str) or not _person.search(t):
            continue
        for sec in ("hook", "method", "step", "proof"):
            o, _d = checks_first_person([{"section": sec, "text": t}])
            if not o:
                dirty.append(t[:60])
                break
    check("every shipped template line is honest", not dirty, str(dirty[:3]))

    print("[3] the draft prompt carries the law and the receipts")
    p = _prompt("any topic", "Business", [], [],
                hint=as_prompt_block({"facts": [
                    {"text": "Etsy charges US$0.20 to list one item.",
                     "url": "https://example.com/fees"}]}))
    check("rule 13 present", "YOU ARE NOT THE GUY WHO DID THE THING" in p)
    check("no invented-expertise example",
          "I refinished a $15 sofa" not in p)
    check("researched fact reaches the prompt", "US$0.20" in p)
    p2 = _prompt("any topic", "Business", [], [],
                 hint=as_prompt_block({"facts": []}))
    check("no facts means no numbers", "write NO numbers at all" in p2,
          NO_FACTS_BLOCK[:40])

    print("[4] the teeth park the lie before any render burns")
    lied = [{"section": "hook",
             "text": "I set up 24/7 support for my site in 3 days."},
            {"section": "method", "text": "Open the Help Center, 2 minutes."},
            {"section": "step", "text": "Fill the domain field."},
            {"section": "step", "text": "Set priority to Urgent."},
            {"section": "step", "text": "Submit and note the ticket ID."},
            {"section": "step", "text": "A chat link prints after."},
            {"section": "proof", "text": "The agent fixed my DNS error."},
            {"section": "cta", "text": "Follow for more."}]
    r = script_teeth(lied, "Business", "24:7 Online Business Support",
                     "GoDaddy Support, Read Line by Line")
    check("lived_claim is in the pre-render subset",
          "lived_claim" in r.get("failed", []), str(r.get("failed")))

    print("[5] the floor wants specifics, not digits")
    # 26 of the 68 parked runs died on action_floor and the details were
    # "teach 8/8, concrete 5/8": the draft taught every step and the tooth
    # punished it for not stuffing a number into a line like "note the
    # ticket ID". The concrete half now credits a quoted label, a named
    # product or a term the research step read -- the draft below is the
    # archived one (output/.parked/..._053631) with its opening lie
    # replaced by something the channel is allowed to say.
    _god = "24:7 Online Business Support With GoDaddy"
    learned = [
        {"section": "hook",
         "text": "GoDaddy's 24/7 support has one route most people skip."},
        {"section": "method",
         "text": "Create a ticket in under 2 minutes and select "
                 "'24/7 Support'."},
        {"section": "step",
         "text": "Fill the form with your domain name and issue "
                 "description."},
        {"section": "step",
         "text": "Add the support plan tag and set priority to "
                 "'Urgent'."},
        {"section": "step",
         "text": "Submit and note the ticket ID; it auto-generates a live "
                 "chat link."},
        {"section": "step",
         "text": "Within 5 minutes, a GoDaddy agent joins the chat and "
                 "starts troubleshooting."},
        {"section": "proof",
         "text": "After 12 minutes, the agent fixed a DNS error that had "
                 "blocked traffic."},
        {"section": "cta", "text": "Follow for more GoDaddy hacks that "
                                   "save you hours."}]
    _ltx = [l["text"] for l in learned]
    # Both halves of this check read the page receipts the research step
    # left behind, and those live in output/.topicfacts -- a folder the
    # factory has and a fresh copy does not. Measured 2026-11-04 in the sale
    # copy: concrete 5/8 here, 6/8 in the factory, same code, same line. The
    # fixture below is that machine's cache entry copied verbatim off the
    # live file, pinned inside the test, so a buyer's copy judges the tooth
    # and not the folder it happens to sit in. Anything else -- the kayak
    # topic two lines down -- gets an empty cache, exactly as the factory
    # returns it.
    import research_engine as _RE5
    from research_engine import load_cached as _lc5
    _FIVE = [("We're here to help 24/7", "https://www.godaddy.com/help/contact-us",
              "www.godaddy.com"),
             ("Hosting for WordPress Free Trial Get full access for 7 days.",
              "https://www.godaddy.com/help/contact-us", "www.godaddy.com"),
             ("For support, chat with a friendly GoDaddy Guide at (480) 505-8877.",
              "https://aboutus.godaddy.net/about-us/contact/default.aspx",
              "aboutus.godaddy.net"),
             ("Help by GoDaddy Guides",
              "https://aboutus.godaddy.net/about-us/contact/default.aspx",
              "aboutus.godaddy.net"),
             ("24/7 (English — via GoDaddy.com)",
              "https://www.hostingseekers.com/blog/ways-to-contact-godaddy-customer-service/",
              "www.hostingseekers.com"),
             ("Step 1: Go to the GoDaddy website.",
              "https://www.hostingseekers.com/blog/ways-to-contact-godaddy-customer-service/",
              "www.hostingseekers.com")]
    _RE5.load_cached = lambda _t: (
        {"topic": _t, "facts": [{"text": _tx, "url": _u, "site": _s,
                                 "kind": "web"} for _tx, _u, _s in _FIVE]}
        if _t == _god else {})
    _okf, _df = teach_floor(learned, _ltx, _god)
    check("the draft that died on digits now clears", _okf, str(_df))
    # But the specifics still have to come from somewhere. Same steps, a
    # topic nobody researched: the tooth has nothing to check the lines
    # against and parks. Read-before-write is what the floor is for.
    _ok3, _d3 = teach_floor(learned, _ltx, "Kayak Fishing In Cold Water")
    check("an unresearched topic still needs receipts", not _ok3, str(_d3))
    slog = [{"section": "step", "text": t} for t in [
        "Dream big and trust the process.",
        "Your mindset is your net worth.",
        "Success leaves clues if you look.",
        "Work smarter not harder each day.",
        "Believe first, the rest follows.",
        "Greatness is a choice you make.",
        "Small steps lead to big wins.",
        "Follow for more mindset shifts."]]
    _ok2, _d2 = teach_floor(slog, [l["text"] for l in slog], "")
    check("slogans still park", not _ok2, str(_d2))

    # ---- a story is not allowed to hand the viewer an errand -----------
    # The swing run's beats ("Find a large oak tree with a swing and watch it
    # for 30 seconds at dusk") reached a rendered file because nothing named
    # the shape. The prompt now forbids it; this is the detector, which has to
    # be able to fire on the real line and stay shut on the channel's own
    # story voice -- all 28 hooks, methods and beat-closers in content_gen.
    from quality_gate import story_homework_floor
    _hw = [{"section": "hook", "text": "Why was the kid still swinging when "
                                       "the party started?"},
           {"section": "step", "text": "Find a large oak tree with a swing "
                                       "and watch it for 30 seconds at "
                                       "dusk."},
           {"section": "step", "text": "It stopped in midair for seconds, "
                                       "then kept going."},
           {"section": "cta", "text": "Follow for the rest of the night."}]
    _hwt = [l["text"] for l in _hw]
    _okh, _dh = story_homework_floor(_hw, _hwt, "Stories")
    check("the beat that assigns a task is caught", not _okh, str(_dh))
    check("and it is named, not counted",
          "Find a large oak tree" in str(_dh) and "beat 2" in str(_dh),
          str(_dh))
    _clean = [dict(l) for l in _hw]
    _clean[1]["text"] = "The caretaker said nobody had touched it since " \
                        "the 1970s."
    _okh2, _dh2 = story_homework_floor(_clean, [l["text"] for l in _clean],
                                       "Stories")
    check("the same story told as beats passes", _okh2, str(_dh2))
    check("and the cta may still ask for the follow",
          "Follow for the rest" in _clean[3]["text"], str(_dh2))
    _okh3, _dh3 = story_homework_floor(_hw, _hwt, "Finance")
    check("a money lane is not judged by it", _okh3, str(_dh3))
    _okh4, _dh4 = story_homework_floor(_hw, _hwt, "")
    check("no lane named abstains out loud instead of silently",
          _okh4 and "does not apply" in str(_dh4), str(_dh4))
    check("a broken script is held, not waved through",
          story_homework_floor(None, None, "Stories")[0] is False
          or "not a story" in str(story_homework_floor(None, None,
                                                       "Stories")[1]),
          str(story_homework_floor(None, None, "Stories")))
    _ship = script_teeth(_hw, niche="Stories", topic="Scary Story About The "
                                                     "Swing", final_title="x")
    check("the ship gate carries the lane to the errand tooth",
          "story_homework" in (_ship.get("failed") or []),
          str(_ship.get("failed")))
    _shipm = script_teeth(_hw, niche="Finance",
                          topic="Scary Story About The Swing",
                          final_title="x")
    check("and a money script never trips it",
          "story_homework" not in (_shipm.get("failed") or []),
          str(_shipm.get("failed")))
    _pools = []
    from content_gen import ContentGenerator as _CGP
    for _pool in (_CGP.NARR_HOOKS, getattr(_CGP, "NARR_METHODS", [])):
        for _t in _pool:
            _pools.append(re.sub(r"\{[a-z_]+\}", "the club", str(_t)))
    _pools += [" Remember that part.", " That sets up the turn.",
               " The next part is the expensive one.",
               " Hold that for a second.", " That is where it changes.",
               " Keep that number in mind.", " Say it back before you "
               "forget it.", " It lands differently in hindsight.",
               " Small moment, big consequence.",
               " That decision aged badly.",
               " Everything after follows from it.",
               " That is the part people skip."]
    _fired = [x for x in _pools if not story_homework_floor(
        [{"section": "step", "text": x}], [x], "Stories")[0]]
    check("the channel's own story voice clears its own tooth",
          not _fired, f"{len(_fired)} of {len(_pools)} fired: {_fired[:3]}")
    _pb = _prompt("The Swing", "Stories", [], [], _no_live=True)
    _pfm = _prompt("Print On Demand", "Finance", [], [], _no_live=True)
    check("the story writer is told a step slot is a beat",
          "NARRATIVE SLOTS" in _pb and "BEATS of what happened" in _pb,
          _pb[:120])
    check("and the money writer is not", "NARRATIVE SLOTS" not in _pfm,
          "the block leaked onto the money prompt")
    check("a broken script is held, not waved through",
          story_homework_floor(None, None, "Stories")[0] is False,
          str(story_homework_floor(None, None, "Stories")))
    # The sentence that opens the draft prompt is the one thing the model reads
    # before it knows anything else, and until 2026-12-16 it said
    # "(fitness/money/tech)" -- the identity the channel outgrew when the owner
    # widened it. Measured on the swing run: the writer was told it writes money
    # and fitness scripts, and it handed a horror short a step that reads "Find a
    # large oak tree with a swing and watch it for 30 seconds at dusk". The lane
    # is stated by the NICHE line, so the opening sentence must not name one.
    check("the writer is not told the channel has a narrow subject",
          not any(_w in _pb.lower() for _w in
                  ("fitness", "money/tech", "(fitness")),
          _pb.splitlines()[0][:90])
    check("and it is told the lane, not the opener, owns the grammar",
          "NICHE line below owns the grammar" in _pb
          and "wide research" in _pb.lower(), _pb.splitlines()[0][:90])
    check("the lane still reaches it as a word the model can read",
          "NICHE: Stories" in _pb and "NICHE: Finance" in _pfm, "niche line")

    # ---- the teaching floor cannot judge a story -----------------------
    # Measured 2026-12-16 on the swing run (output/Scary_Story_About_The_
    # Swing_20261216_075644_final.gate.json): the critic stamped all eight
    # horror lines teach 1-2, so the ship gate wrote "action_floor: critic
    # taught 0/7 teaching lines at 4+" and scored the video 62 against a bar
    # of 70. True of a bedtime story in exactly the way it is true of a
    # bedtime. The owner opened this channel wide -- sports, people, animals,
    # history, films, facts, culture -- and nothing in a story is a move an
    # unknown human can do blind. So on a story lane the floor keeps the half
    # it can honestly ask (does the line carry a thing a viewer could check)
    # and drops the half it cannot.
    _tower = [
        {"section": "hook", "teach": 1,
         "text": "Why did Gustave Eiffel climb 1665 steps instead of "
                 "riding the lift he just built?"},
        {"section": "setup", "teach": 1,
         "text": "The lift cables were brand new and had never carried "
                 "a person."},
        {"section": "turn", "teach": 1,
         "text": "He stopped twice, at the first platform and again at "
                 "the second, 115 metres up."},
        {"section": "proof", "teach": 2,
         "text": "At the top he unrolled a 7.5 metre tricolor and "
                 "shouted 'Vive la Republique!'"},
        {"section": "detail", "teach": 1,
         "text": "Three hundred workers had raised the 300 metre frame "
                 "in two years and one month."},
        {"section": "detail", "teach": 1,
         "text": "The ticket for that day cost 2 francs for the lower "
                 "deck and 5 for the top."},
        {"section": "peak", "teach": 2,
         "text": "Newspapers printed the crowd at 30000; the police "
                 "report said 21362."},
        {"section": "cta", "teach": 1,
         "text": "Follow for the rest of the night."}]
    _ttx = [l["text"] for l in _tower]
    _tt = "The Night Eiffel Climbed His Own Tower"  # no receipts, by design
    _oks, _ds = teach_floor(_tower, _ttx, _tt, "Stories")
    check("a story with six checkable lines clears the floor", _oks, str(_ds))
    check("and it is held for specifics, never for teaching",
          "critic taught" not in str(_ds) and "6/8" in str(_ds), str(_ds))
    _okm, _dm = teach_floor(_tower, _ttx, _tt, "Finance")
    check("the same lines still fail a money lane", not _okm, str(_dm))
    check("and the money verdict is the critic's, word for word",
          "critic taught 0/7" in str(_dm), str(_dm))
    _okb, _db = teach_floor(_tower, _ttx, _tt)
    check("no lane named still means the teaching floor",
          (_okb, str(_db)) == (_okm, str(_dm)), str(_db))
    # The other half: this is a changed question, not a disabled one. The
    # swing's own eight lines, copied verbatim off the run, carry a number or
    # a quote in five of them, so the story floor still holds that script.
    _swing = [
        "Why was the kid still swinging when the party started?",
        "The kid was swinging when they first got there, too.",
        "Find a large oak tree with a swing and watch it for 30 seconds "
        "at dusk.",
        "Check the child's outfit: note a hoodie and gloves even on a "
        "warm summer night.",
        "At night, the swing started creaking and squeaking.",
        "It stopped in midair for seconds, then kept going.",
        "The swing swung without a breeze and without anyone on it.",
        "Save this story to check your own backyard tonight."]
    _okw, _dw = teach_floor(_swing, _swing, "Scary Story About The Swing",
                            "Stories")
    check("a thin story is still held on the story floor", not _okw, str(_dw))
    from content_gen import ContentGenerator as _CGL
    _lanes = [l for l in _CGL.STORY_LANES
              if teach_floor(_tower, _ttx, _tt, l.upper()) == (_oks, _ds)]
    check("every story lane reads the same way",
          list(_lanes) == list(_CGL.STORY_LANES), f"only {list(_lanes)}")
    check("the floor answers for an empty script instead of raising",
          teach_floor([], [], _tt, "Stories")[0] is False,
          str(teach_floor([], [], _tt, "Stories")))
    # And the lane must actually reach the floor from the ship gate. Reverted
    # at the call site, every check above stays green.
    _af = ((script_teeth(_tower, niche="Stories", topic=_tt,
                         final_title="x").get("checks")
            or {}).get("action_floor") or {})
    check("the ship gate carries the lane down to the floor",
          _af.get("ok") is True and "story lane" in str(_af.get("detail")),
          str(_af))
    _afm = ((script_teeth(_tower, niche="Finance", topic=_tt,
                          final_title="x").get("checks")
             or {}).get("action_floor") or {})
    check("the money gate still asks the critic",
          "critic taught" in str(_afm.get("detail")), str(_afm))
    # The writer and the critic are two different prompts and both had to
    # learn the lane; a fix to one leaves the other writing tutorials.
    _lanes_ok = [l for l in _CGL.STORY_LANES
                 if "NARRATIVE SLOTS" in _prompt("t", l, [], [],
                                                 _no_live=True)]
    check("every story lane gets the writer rule, not just stories",
          _lanes_ok == list(_CGL.STORY_LANES), f"{_lanes_ok}")
    _ab = _audit_prompt(_tower, _tt, (), (), None, "", "Stories")
    _am = _audit_prompt(_tower, _tt, (), (), None, "", "Finance")
    check("the critic is told to judge a story by its beats",
          "BEATS of something that happened" in _ab
          and "must NOT tell the viewer" in _ab, _ab[:140])
    check("and the money critic keeps its teaching rubric untouched",
          "Judge teaching, not" in _am
          and "BEATS of something that happened" not in _am, _am[:160])

    print("[6] the figure tooth reads the page, not the digit")
    # Run 15's accepted draft invented "over 200 ready-made Etsy listing
    # designs" and "1200x1200" on a topic whose only receipts were 2013 and
    # US$0.20 (output/.topicfacts, measured 2026-11-03). Money had a tooth
    # since 10/31; three-digit counts had none, so the no-invention law was
    # prompt text with no checker.
    from quality_gate import claim_figures, receipt_match, unreceipted_figures
    check("a world-count needs a page", claim_figures(
        "Canva offers over 200 Etsy listing designs.") != [],
          str(claim_figures("Canva offers over 200 Etsy listing designs.")))
    check("a launch year is a claim too",
          claim_figures("Airbnb started in 2008.") != [],
          str(claim_figures("Airbnb started in 2008.")))
    _own = claim_figures("Spend $30 on a $1,200 sign, 2 coats, 10 minutes.")
    check("his own spend and time are not claims", _own == [], str(_own))
    # Run 16 parked a render on "150-word description": the unit test tripped
    # because the hyphen sat between the number and the word.
    check("a hyphenated unit is still his own work",
          claim_figures("Write a 150-word description in 20 minutes.") == [],
          str(claim_figures("Write a 150-word description in 20 minutes.")))
    check("a page that says 200+ backs a line saying over 200",
          receipt_match("over 200", ["200+ listings"]))
    check("a figure nobody read is named, not silently accepted",
          unreceipted_figures([{"section": "proof",
                                "text": "Canva offers over 200 designs."}],
                              _god) == [(0, "200")],
          str(unreceipted_figures(
              [{"section": "proof", "text": "Canva offers over 200 designs."}],
              _god)))

    _RE5.load_cached = _lc5

    print("[7] the Arabic voice asks for a bitrate the music bed cannot swallow")
    # The engine used to post no output_format at all, which is ElevenLabs'
    # silent 96 kbps -- measured against the owner's "they sound terrible"
    # complaint on 2026-11-03. His plan allows 128 and refuses 192, so the
    # request must name 128 and keep naming it. Offline: the POST is faked,
    # the key is faked, and the quota ledger is pointed at scratch/ so the
    # test cannot charge him characters or pollute his real accounting.
    import requests as _rq7
    import tts_engine as _T7
    _seen = {}

    class _R7:
        status_code = 200
        content = b"\xff" * 4096
        text = ""

    def _post7(url, headers=None, json=None, timeout=None, **_kw):
        _seen["url"] = str(url)
        _seen["body"] = json or {}
        return _R7()

    _os7 = os.path.join(BASE, "scratch")
    _ledger7 = os.path.join(_os7, "_fmt_ledger.json")
    _mp37 = os.path.join(_os7, "_fmt_probe.mp3")
    _keep7 = (_T7._eleven_key, _T7._eleven_pool, _T7._eleven_usage_file,
              _rq7.post, _T7._voice_cache_get, _T7._voice_cache_put)
    try:
        _T7._eleven_key = lambda: "offline-test-key"
        _T7._eleven_pool = lambda: [_T7.ELEVEN_AR_VOICE_ID]
        _T7._eleven_usage_file = lambda: _ledger7
        _rq7.post = _post7
        # A cached take is a legitimate way to skip the request, and this
        # check is about the request. Since real Arabic lines now sit in
        # output/.voicecache, the honest reading of these four failures is
        # "the audio was already on disk", not "the format is missing" --
        # so the cache is stepped around, and the POST is forced.
        _T7._voice_cache_get = lambda *a, **k: False
        _T7._voice_cache_put = lambda *a, **k: None
        _T7._eleven_sticky_reset()
        _T7.synth_eleven_line("تقدر تكسب فلوس من أوضة فاضية؟", _mp37, 0, 0)
        _u7 = _seen.get("url", "")
        check("the request names an output format", "output_format=" in _u7,
              _u7)
        check("and it is the 128 kbps his plan allows",
              "mp3_44100_128" in _u7, _u7)
        check("96 kbps does not come back", "mp3_44100_96" not in _u7, _u7)
        check("the words still go to the multilingual model",
              _seen.get("body", {}).get("model_id") == _T7.ELEVEN_MODEL,
              str(_seen.get("body", {}).get("model_id")))
        check("and to the Arabic arm he chose",
              _T7.ELEVEN_AR_VOICE_ID in _u7, _u7)
    except Exception as _e7:  # noqa: BLE001
        check("the Arabic lane answers offline", False,
              f"{type(_e7).__name__}: {str(_e7)[:90]}")
    finally:
        (_T7._eleven_key, _T7._eleven_pool, _T7._eleven_usage_file,
         _rq7.post, _T7._voice_cache_get, _T7._voice_cache_put) = _keep7
        for _f in (_ledger7, _mp37):
            try:
                if os.path.exists(_f):
                    os.remove(_f)
            except OSError:
                pass

    print("\n== the shipped template bank carries no biography ==")
    # 2026-11-03 (owner decision): jojo is not the "guy who did the thing".
    # The slots stay -- hook, method, proof, CTA -- but a template can no
    # longer hand a render an invented life, because the template bank IS
    # what an offline or quota-blocked run ships.
    try:
        import content_gen as _T8
        _bad = []

        def _walk(_o, _slot):
            if isinstance(_o, str):
                _ok, _det = checks_first_person(
                    [{"text": _o, "section": _slot}])
                if not _ok:
                    _bad.append(f"{_slot}: {_o[:48]}")
            elif isinstance(_o, dict):
                for _k, _v in _o.items():
                    _walk(_v, str(_k))
            elif isinstance(_o, (list, tuple)):
                for _v in _o:
                    _walk(_v, _slot)

        _walk(getattr(_T8, "SCRIPT_TEMPLATES", {}), "")
        _walk(getattr(_T8, "UNI_HOOKS", []), "hook")
        check("not one template line claims a life the channel never lived",
              not _bad, str(_bad)[:120])
    except Exception as _e8:  # noqa: BLE001
        check("the template bank could be read", False,
              f"{type(_e8).__name__}: {str(_e8)[:90]}")

    print("\n== the verb gap that let those templates through ==")
    for _lie in ("I call it the Two-Hour Hustle.",
                 "I went from zero reviews to a full client roster.",
                 "I lost eighteen kilos without giving up a single food.",
                 "This exact loop earns while I sleep.",
                 "I eat like royalty on forty bucks a week.",
                 "I prepped five days of food people fight over."):
        _ok, _det = checks_first_person([_lie])
        check(f"the tooth catches: {_lie[:36]}", not _ok, _det[:60])
    for _report in ("I checked GoDaddy's support page twice.",
                    "We compared four pricing pages before this.",
                    "I'll send you the list if you comment LIST.",
                    "I take you through the fee table line by line.",
                    "Want my one-page template? Comment PAGE.",
                    "I found the number on their own pricing page."):
        _ok, _det = checks_first_person([_report])
        check(f"and lets the honest line through: {_report[:34]}", _ok,
              _det[:60])

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("honest voice law holds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
