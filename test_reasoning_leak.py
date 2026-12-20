"""B36 guard: a draft is what the voice READS, never the brain's own thinking.

The failure this pins shut is measured, not imagined. On 2026-11-06 the
fourteen-click proof was opened line by line and 12 of its 552 spoken lines
turned out to be qwen3:4b's inner monologue sent to the viewer as a step:
"Step 1: Hmm, the user is asking for 4 short concrete beginner steps for
organizing garages specifically for finance pu", "Maybe it's a typo?",
"*Checks my knowledge". They enter through script_ai._ollama_ideas, a plain-
text ask with no output shape, where any 4-word string counts as a step, and
think=off did not stop it -- that switch hides the reasoning CHANNEL and the
model wrote its thinking into the ANSWER instead.

Worse, nothing downstream objected: a leaked line repeats the subject, so the
about-nothing alarm read click 4 as a perfect 8/8 while four of its eight
lines were notes-to-self.

Re-measured the same archives for section [7b]: 69 spotcheck files, 552
spoken lines, 12 leaks, and all 12 sit in 4 videos -- which is why the guard
now also sits at the seam inside build_universal, where a model's idea turns
into a "Step N:" line, so a leak is dropped instead of shipped or parked.

Re-measured 2026-12-17 for section [7c]: the same lane also ships a line that is
true about the WRONG thing. "This YouTube short runs 552.1 seconds covering
startup plans." was spoken over a water-bottle video, and no existing tooth
objected, because the sentence is accurate, sourced and about the subject -- of
the SOURCE, not of the video. `source_echo` is that guard, and its negative
controls are the lines a business channel says about the video business.

Section [7d] chases where that sentence came from. It was handed over: the
source graft described the watched film as "This YouTube short (<url>, 1,736,592
views) runs 264.3 seconds and says, verbatim: ...", and the evidence contract
orders the writer to copy the excerpt it is given. And a fatal tooth with no
repair lane is a dark night, not a fixed line -- measured the same morning, ship
shift 8 parked twice on exactly this sentence and ended with no video -- so the
section also runs the real critic lane over a stubbed brain and reads back the
line numbers it was made to ask about.

Offline, no network, no state writes.
"""
import ast
import copy
import hashlib
import pathlib
import sys
import types

FAILS = []
HERE = pathlib.Path(__file__).resolve().parent


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


# The 12 lines exactly as they were spoken, copied out of
# output/*_spotcheck/lines.txt for the four videos that carried them
# (Dog walking, Flipping free furniture, Organising garages, Turning old
# t-shirts), each with the marker that names it.
LEAKED = [
    ('Step 1: The context is "Finance" but the task is about dog walking? '
     'This seems odd. However, the user says: "Dog walki', "the user"),
    ('Step 4: I think the "(Finance)" might be a mistake or a specific '
     'context? But the instruction says: "Dog walking in yo', "i think"),
    ("Step 1: Hmm, the user wants me to list 4 short concrete beginner "
     "steps for flipping free furniture from Faceb", "the user"),
    ("Step 3: I recall that in finance, flipping involves margins and "
     "costs. So for step 1, I'll suggest checking l", "i recall"),
    ("Step 1: Hmm, the user is asking for 4 short concrete beginner steps "
     "for organizing garages specifically for finance pu", "the user"),
    ('Step 2: Another thought: in some regions, "garage" might refer to a '
     'type of financial product? But I doubt it.', "i doubt"),
    ("Step 3: Wait, this is tricky. In finance context, \"garages\" "
     "doesn't make sense. Maybe it's a typo? I recall t", "i recall"),
    ("Step 4: I need to focus on finance aspects of garage organization. "
     'The user probably means garage spaces as i', "the user"),
    ('Step 1: Hmm, let me unpack this. They specified "finance" in '
     "parentheses, so they're probably looking for cos", "hmm"),
    ("Step 2: First, I need to think about real finance angles for this "
     "project. T-shirts are cheap, so steps shoul", "i need to think"),
    ("Step 3: Okay, the user wants me to list 4 short concrete beginner "
     "steps for turning old t-shirts into tote ba", "the user"),
    ("Step 4: *Checks my knowledge*: Common tote bag DIY steps involve "
     "cutting fabric, sewing, etc. But for finance", "checks my"),
]

# What the channel's OWN voice says out loud. The first pass at this sensor
# looked for a bare "I'll ", "let me" and "make sense" and lit up on every
# one of these -- 10 shipped call-to-actions and the opening line of a
# published video. A guard that parks real videos is worse than no guard, so
# these are the negative controls, copied from the shipped template bank.
HOUSE = [
    "Want my pitch template? Comment CLIENTS and it's yours.",
    "Want my call script? Comment CLOSE and I'll DM it to you.",
    "Want my tool stack? Comment TOOLS and I'll send it.",
    "Want my one-page offer template? Comment HUSTLE and it's yours.",
    "Want my deficit calculator? Comment LEAN and I'll send it.",
    "Want my prep timetable? Comment PREP and I'll send it.",
    "Want my streak tracker? Comment CHAIN and I'll send it.",
    "Want the full home workout sheet? Comment STACK and it's yours.",
    "Want my identity worksheet? Comment MINDSET and it's yours.",
    "Want my exact tools and templates? Comment SYSTEM and I'll send them "
    "over.",
    "Comment GO and I will send the starter checklist.",
    "Comment SYSTEM below for my exact tools.",
    "I'll walk you through it in 60 seconds, step by step.",
    "Step 1: go where people complain. Reddit, comments, forums. Then steal "
    "their pain.",
]


def _state_hashes():
    d = HERE / "output" / ".forge"
    out = {}
    if not d.is_dir():
        return out
    for p in sorted(d.rglob("*")):
        if p.is_file():
            out[str(p)] = hashlib.md5(p.read_bytes()).hexdigest()
    return out


def _draft(texts):
    """An 8-line brain answer in the skeleton order _validate expects.

    Complete against the evidence contract on purpose. `draft_line` demands a
    claim type, a support note and a demonstration for every line, and this
    fixture stopped supplying them: the file died on
    "draft line needs support_note" INSIDE check [5], so [5] and everything after
    it retired themselves with a traceback instead of a red. Editorial lines carry
    no source excerpts, which keeps the fixture about the words being tested.
    """
    from script_ai import draft_skeleton
    return {"lines": [{"section": s, "text": t, "keyword": t.split()[0],
                       "claim_type": "editorial", "support": [],
                       "support_note": "The channel's own plan, no figure.",
                       "demonstration_required": {
                           "starting_state": "the state before the move",
                           "action": "the move the line names",
                           "observable_result": "what a viewer can see after"}}
                      for s, t in zip(draft_skeleton(), texts)]}


def main():
    sys.path.insert(0, str(HERE))
    before = _state_hashes()
    from content_gen import reasoning_leak, topic_coverage, _LEAK_MARKERS

    print("\n[1] the 12 lines that reached a viewer are deliberation, "
          "and each is named")
    for text, want in LEAKED:
        got = reasoning_leak(text)
        check(f"caught ({want})", got == want, f"got {got!r}")

    print("\n[2] the house voice is not thinking: measured shipped copy "
          "must stay clean")
    for text in HOUSE:
        check(f"clean :: {text[:58]}", reasoning_leak(text) == "",
              f"flagged by {reasoning_leak(text)!r}")

    print("\n[3] every line the factory itself can speak is clean")
    # Not a sample: every string literal in content_gen.py long enough to be
    # a spoken line, minus the marker list itself. 594 strings, measured
    # 2026-11-06, none flagged. This is what stops the next CTA from being
    # written past this guard.
    src = (HERE / "content_gen.py").read_text(encoding="utf-8",
                                              errors="ignore")
    mk = {m.lower() for m in _LEAK_MARKERS}
    bank = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            s = n.value.strip()
            if (len(s.split()) >= 4 and "{" not in s and "http" not in s
                    and s.lower() not in mk):
                bank.append(s)
    lit = [s for s in bank if reasoning_leak(s)]
    check("template bank scanned", len(bank) >= 400, f"only {len(bank)}")
    check(f"0 of {len(bank)} house strings flagged", not lit,
          "; ".join(x[:60] for x in lit[:3]))

    print("\n[4] the coverage law cannot credit a leaked line")
    garages = "Organising garages for other people"
    leaked4 = [t for t, w in LEAKED if "garage" in t.lower()]
    check("the four self-notes name no subject",
          topic_coverage(leaked4, garages) == 0,
          f"{topic_coverage(leaked4, garages)}/4")
    check("a real line about garages still counts",
          topic_coverage(["Clear the garage floor before you sort "
                          "anything."], garages) == 1)
    # B35 must not regress: click 9's flat-pack draft scores on word
    # families, none of its lines are deliberation.
    click9 = "Assembling flat-pack furniture for other people"
    check("the click-9 family draft still reads topical",
          topic_coverage([
              "flat-pack furniture reassembly fails at 40% speed.",
              "SwayEven shows 40-50% faster reassembly.",
              "check for loose panels with finger pressure.",
              "use 10 minutes to clean frame with vinegar.",
              "locate 2 essential tools: hammer and staple remover.",
              "avoid weight limits by listing frame size.",
              "40-50% faster reassembly in 10 minutes.",
              "save this for your next reassembly.",
          ], click9) >= 2)

    print("\n[5] the drafting ladder refuses a leaked draft")
    from script_ai import _validate
    clean = ["Turn one driveway into a weekend income.",
             "Start with the two tools you already own.",
             "Clear the first metre in ten minutes.",
             "Take before photos with your phone.",
             "List the space on the local group.",
             "Charge by the shelf, not the hour.",
             "Two neighbours paid 40 dollars last week.",
             "Comment PLAN and I'll send the sheet."]
    try:
        _clean_got = _validate(_draft(clean))
        check("a clean 8-line draft is accepted", len(_clean_got) == 8,
              len(_clean_got))
    except ValueError as e:
        # A refusal here is the contract moving under the fixture, which is a RED
        # with a name, not a traceback that retires the rest of the file.
        check("a clean 8-line draft is accepted", False,
              f"draft_line refused the fixture: {str(e)[:70]}")
    leaked_draft = list(clean)
    # A leaked line that is ALSO too long proves the 110-character rule, which is
    # checked ahead of the leak rule, and the file then reports "the leak refused
    # it" on the wrong evidence (measured: LEAKED[4] is 118 characters). Take a
    # leaked line short enough that only the leak can stop it.
    _short_leak = next((t for t, _w in LEAKED if len(t) <= 110), None)
    check("at least one leaked line fits the length law, so the leak is the "
          "first thing to refuse it", _short_leak is not None, "all too long")
    leaked_draft[2] = _short_leak or LEAKED[4][0]
    try:
        _validate(_draft(leaked_draft))
        check("the leak line refuses the whole draft", False,
              "accepted a thinking line")
    except ValueError as e:
        check("the leak line refuses the whole draft",
              "brain's own thinking" in str(e), str(e)[:90])

    print("\n[6] the gate tooth fails a leaked script and passes a clean one")
    from quality_gate import reasoning_leak_floor
    script = ([{"text": clean[0]}] + [{"text": t} for t in clean[1:3]]
              + [{"text": LEAKED[6][0]}] + [{"text": t} for t in clean[4:]])
    ok, det = reasoning_leak_floor(script)
    check("a leaked script is not ok", ok is False, str(det)[:90])
    check("the tooth says which line and why", "[3]" in det
          and "i recall" in det, str(det)[:90])
    ok2, det2 = reasoning_leak_floor([{"text": t} for t in clean])
    check("the same script with real lines passes", ok2 is True,
          str(det2)[:90])
    ok3, _ = reasoning_leak_floor([])
    check("an empty script is not a crash", ok3 is True)

    print("\n[7] the guard is wired where the leak entered")
    sg = (HERE / "script_ai.py").read_text(encoding="utf-8", errors="ignore")
    qg = (HERE / "quality_gate.py").read_text(encoding="utf-8", errors="ignore")
    mj = (HERE / "main.py").read_text(encoding="utf-8", errors="ignore")
    check("the ideas ask is told to write output, not thinking",
          "never your own thinking" in sg)
    check("the ideas lane drops a leaked line",
          "_leaky(ln)" in sg)
    check("a leaked draft is never cached", "_wL(str((l or {})" in sg)
    _calls = qg.count("reasoning_leak_floor(script, texts)")
    _keys = qg.count('checks["reasoning_leak"]')
    check("both gates carry the reasoning_leak check",
          _calls == 2 and _keys == 4, f"calls {_calls}, keys {_keys}")
    def _block(_marker):
        """The whole bracketed list, not a fixed char window.

        Measured 2026-12-16: a 400-char window read as "is the tooth wired",
        and every tooth added to the list pushed the next name out of the
        window -- the same assertion that had passed for months went red on a
        list that still named the tooth.
        """
        _b = qg.split(_marker)[1]
        return _b[:_b.index("]") + 1]
    check("the tooth is in the teeth list",
          '"reasoning_leak"' in _block("teeth = ["),
          _block("teeth = [")[-70:])
    check("the tooth decides the verdict",
          '"reasoning_leak"' in _block("_subset = ["),
          _block("_subset = [")[-70:])
    check("the critic is forced to replace a leaked line",
          "are the brain's own" in mj and "reasoning_leak as _rlM" in mj)

    print("\n[7b] the seam: an AI idea cannot become a spoken step")
    from content_gen import ContentGenerator as _CG
    _mixed = [("Hmm, the user wants me to list 4 short concrete beginner "
               "steps for flipping furniture.", "thrift store"),
              ("I recall that in finance, flipping involves margins.",
               "warehouse"),
              ("Take one shelf apart and film the label.", "flat pack shelf"),
              ("List your tools on a card before you start.", "workbench")]
    _sp = _CG("finance").build_universal(
        "Flipping free furniture from Facebook Marketplace", [],
        ideas_override=_mixed)
    check("deliberation is dropped where model text becomes a spoken line",
          sum(1 for _l in _sp if reasoning_leak(_l["text"])) == 0,
          str([_l["text"][:60] for _l in _sp if reasoning_leak(_l["text"])]))
    check("and the drop costs the video no step",
          sum(1 for _l in _sp if _l["section"] == "step") == 4,
          str([_l["section"] for _l in _sp]))
    check("and every line it does ship reads as output",
          all(not reasoning_leak(_l["text"]) for _l in _sp), "")
    _clean = _CG("finance").build_universal(
        "Flipping free furniture from Facebook Marketplace", [],
        ideas_override=_mixed[2:])
    check("with a clean override the seam keeps every idea it was given",
          sum(1 for _l in _sp if _l["section"] == "step"
              and "shelf apart" in _l["text"]) == 1
          and sum(1 for _l in _clean if _l["section"] == "step") == 4,
          str([_l["text"][:40] for _l in _clean if _l["section"] == "step"]))

    print("\n[7c] the source echo: a line about the film the machine watched")
    from content_gen import source_echo as _se1
    from quality_gate import source_echo_floor as _sef
    # Measured 2026-12-17 on the bytes that queued at 05:45 while their siblings
    # drained at 05:06: line 1 of that script told the viewer the runtime of the
    # film the machine had just watched. Coverage liked that it named the subject,
    # the entity alarm found nothing false in it, the evidence seal had a page for
    # the number, and the gate passed the file.
    _ECHOED = [
        "This YouTube short runs 552.1 seconds covering startup plans.",
        "The clip is 40 seconds long.",
        "The film lasts 12 minutes.",
        "This reel clocks 22 seconds.",
        "This short has 12 parts.",
        "That video was 3 minutes of nothing.",
        "The upload is two hours long.",
        "The segment spans 900 words.",
    ]
    check("a line that measures the source is caught in its own words",
          all(_se1(t) for t in _ECHOED),
          [f"{t[:34]} -> {_se1(t)!r}" for t in _ECHOED if not _se1(t)])
    check("PLANTED: and the phrase it names is the measurement, not the medium word",
          _se1(_ECHOED[0]).endswith("552.1 seconds"), _se1(_ECHOED[0]))
    # What a business channel says about the video BUSINESS. The first draft of
    # this law matched a medium word plus any verb and lit up on every one of
    # these, which would have parked live scripts to catch one bad line.
    _INDUSTRY = [
        "The source list is in the pinned comment.",
        "The cost of the kiln is the whole barrier.",
        "This tool cuts the time in half.",
        "The video editor charges 40 dollars an hour.",
        "That cut costs less than a coffee.",
        "The film industry pays extras 180 dollars a day.",
        "One clip from the shoot paid for the whole trip.",
        "The footage from the drone is owned by the city.",
        "This clip shows the exact weld a factory would charge for.",
        "The source material is a quarry in Vermont.",
        "The reels business booked 300 dollars in a week.",
        "This video took four hours to render and the client paid anyway.",
        "The video game market is worth 200 billion.",
        "A clip-on tool costs 12 dollars at the hardware shop.",
        "The whole film business changed after 1995.",
        "Comment VIDEO and I will send the 3-part sheet.",
        "The cut of beef costs 9 dollars a kilo.",
        "Her clip of a 4 minute drill earned 200 dollars.",
        "The video is longer than the last one.",
        "The clip counter rolls over at 60 frames.",
    ]
    check("PLANTED: the guard stays off the lines about the industry itself",
          [f"{t[:32]} -> {_se1(t)!r}" for t in _INDUSTRY if _se1(t)] == [],
          [(t[:34], _se1(t)) for t in _INDUSTRY if _se1(t)][:3])
    _se_ok, _se_det = _sef([{"text": _ECHOED[0]}] + [{"text": t}
                                                     for t in _INDUSTRY[:3]])
    check("the gate tooth fails a script that reports on its source",
          _se_ok is False and "[0]" in _se_det and "552.1" in _se_det,
          str(_se_det)[:110])
    check("and passes the same script with the line taken out",
          _sef([{"text": t} for t in _INDUSTRY])[0] is True,
          str(_sef([{"text": t} for t in _INDUSTRY])[1])[:90])
    check("an empty script is not a crash", _sef([])[0] is True, str(_sef([]))[:80])
    check("the researched texts are read too, not only the draft",
          _sef([], texts=[{"text": _ECHOED[2]}])[0] is False, str(_sef([]))[:80])
    _three = _sef([{"text": t} for t in _INDUSTRY[:2]] + [{"text": _ECHOED[4]}])
    check("the refusal names WHICH line and quotes what it says",
          _three[0] is False and "[2]" in _three[1]
          and "12 parts" in _three[1], str(_three[1])[:110])
    _se_calls = qg.count("source_echo_floor(script, texts)")
    _se_keys = qg.count('checks["source_echo"]')
    check("both gates carry the source_echo check",
          _se_calls == 2 and _se_keys == 4, f"calls {_se_calls}, keys {_se_keys}")
    check("the tooth is in the teeth list",
          '"source_echo"' in _block("teeth = ["), _block("teeth = [")[-70:])
    check("the tooth decides the verdict",
          '"source_echo"' in _block("_subset = ["), _block("_subset = [")[-70:])
    _tt = mj[mj.index("SCRIPT_TRUTH_TEETH = ("):mj.index("MERGE_TRUTH_TEETH =")]
    check("it holds a veto at the script stage",
          '"source_echo"' in _tt and _tt.index('"source_echo"')
          > _tt.index('"reasoning_leak"'), _tt[-90:])

    print("\n[7d] where the sentence came from, and who repairs it")
    # The writer was handed the sentence. source_watch.as_excerpt used to open
    # its excerpt with "This YouTube short (<url>, 1,736,592 views) runs 264.3
    # seconds and says, verbatim: ...", and an excerpt is material the script is
    # required to quote. These shapes are the eight states the graft can be in.
    import source_watch as _SW

    def _dossier(pairing="own", speech=True, measured=True):
        return {"status": "watched",
                "url": "https://youtu.be/G0dzLanYW1E",
                "source_title": "How to start Water Bottle Business",
                "duration": 264.3, "views": 1736592, "words": 1900,
                "speech": speech, "pairing": pairing,
                "transcript": [{"text": "Press a bottle for two hours a night "
                                        "and the crate pays the licence."}],
                "pace": ({"measured": True, "cuts_per_minute": 14,
                          "longest_take_s": 6.2} if measured
                         else {"measured": False, "note": "no signal"}),
                "structure": {"hook_seconds": 4.1, "rules": [], "unknown": []}}
    _shapes = [(p, s, m) for p in ("own", "neighbour")
               for s in (True, False) for m in (True, False)]
    _exs = {k: _SW.as_excerpt(_dossier(*k)) for k in _shapes}
    check("PLANTED: the graft hands the writer no sentence about a film",
          [f"{k} -> {_se1(_exs[k])!r}" for k in _shapes if _se1(_exs[k])] == [],
          [f"{k} -> {_se1(_exs[k])!r}" for k in _shapes if _se1(_exs[k])][:2])
    check("PLANTED: the same numbers written as narration are still refused",
          _se1("This YouTube short runs 264.3 seconds and says, verbatim:")
          != "", repr(_se1("This YouTube short runs 264.3 seconds")))
    check("the measurements are labelled fields, not prose",
          all(_exs[k].startswith("[MEASUREMENTS") for k in _shapes)
          and all("runs 264.3" not in _exs[k] for k in _shapes),
          _exs[("own", True, True)][:70])
    check("and nothing a script may legitimately cite was thrown away",
          all("264.3" in _exs[k] and "1,736,592" in _exs[k] for k in _shapes)
          and "two hours a night" in _exs[("own", True, True)],
          _exs[("own", True, False)][:120])
    check("a silent film is reported without a speakable sentence about it",
          "SPOKEN WORDS: none" in _exs[("own", False, True)]
          and _se1(_exs[("own", False, True)]) == "",
          _exs[("own", False, True)][:90])
    check("the substitute warning still travels with the excerpt",
          "shares no subject word" in _exs[("neighbour", True, True)],
          _exs[("neighbour", True, True)][-90:])
    _sw = (HERE / "source_watch.py").read_text(encoding="utf-8", errors="ignore")
    check("the writer is told the source's own numbers are not content",
          "NEVER NARRATE THE SOURCE" in _sw and "COPY THE SHAPE ONLY" in _sw)
    # A tooth that only parks is a shift spent. Run the real critic_pass with a
    # stub brain that records what it is asked to rewrite: the echo line has to
    # be named by number, the way a thinking-out-loud line already is.
    _asked = {}
    _reStub = types.ModuleType("research_engine")
    _reStub.teach_of = lambda ln: None
    _reStub.validate_draft_evidence = lambda s, r: None
    _siStub = types.ModuleType("script_ai")
    _siStub.audit_script = lambda script, topic, niche, force=None, weak=None, \
        **kw: _asked.update(force=list(force or []), weak=list(weak or [])) \
        or {"rejected": {}, "scores": []}
    _keep = (sys.modules.get("research_engine"), sys.modules.get("script_ai"))
    sys.modules["research_engine"], sys.modules["script_ai"] = _reStub, _siStub
    try:
        _fn = next(n for n in ast.parse(mj).body
                   if isinstance(n, ast.FunctionDef) and n.name == "critic_pass")
        _ns = {"_apply_audit_fixes": lambda *a, **k: [],
               "_note_dark": lambda *a, **k: None}
        exec(compile(ast.Module(body=[copy.deepcopy(_fn)], type_ignores=[]),
                     str(HERE / "main.py"), "exec"), _ns)
        _lines = [{"section": "hook", "text": "Press a bottle for two hours a "
                                             "night."},
                  {"section": "proof", "text": "This YouTube short runs 264.3 "
                                               "seconds covering startup plans."},
                  {"section": "cta", "text": "Save this for the day you start."}]
        _got = {}
        for _tag, _mid in (("echo", _lines[1]["text"]),
                           ("clean", "A crate of 24 bottles costs 9 dollars in "
                                     "pressing.")):
            _asked.clear()
            _cpDraft = [dict(d) for d in _lines]
            _cpDraft[1]["text"] = _mid
            _ns["critic_pass"](_cpDraft, "water bottle business", "business",
                               research={"facts": [{"url": "u", "text": "t"}]})
            _got[_tag] = set(_asked.get("force") or [])
    finally:
        sys.modules["research_engine"], sys.modules["script_ai"] = _keep
    check("the critic is told which line reports on the film",
          1 in _got["echo"], str(_got)[:140])
    check("PLANTED: and the ask is about the echo, not about every line",
          1 not in _got["clean"], str(_got)[:140])

    print("\n[8] nothing was written")
    check("output/.forge byte-identical", _state_hashes() == before,
          "a ledger changed")

    print()
    if FAILS:
        print(f"{len(FAILS)} FAIL(S): {', '.join(FAILS)}")
        return 1
    print("reasoning leak guard: all checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
