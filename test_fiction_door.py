"""A story the machine read off a made-up page has to say it was made up.

Why this file exists (measured 2026-12-16, after the owner watched what the
machine had published): two shorts went PUBLIC that day.

  * TVzZoRBNY9Q "Why the Swing Stops Moving" -- every fact on its shelf came
    from creepypasta.com and storymirror.com. It was cut, titled and tagged as
    an event that happened, two of its eight beats were errands ("Find a large
    oak tree with a swing and watch it for 30 seconds at dusk"), and its CTA
    sent people into their own backyard at night.
  * Sn_C7yvSUTU (Garrett Reisman) -- an astronaut's page from wikipedia and
    nasa.gov, and the one sentence nobody could repeat ("That flashlight beam
    revealed a huge eyeball in front") cited to vt.co.

Every existing truth tooth passed both, because each one asks "does the read
page say this?" and a fiction page says whatever its author wrote. Six laws:

1. fiction origin is decidable from the shelf alone (host, not vibes);
2. a fiction-origin run must name its origin in the spoken copy, and the writer
   can satisfy the law, so the veto is a rule and not a lane nobody can air;
3. a story may not hand the viewer an errand -- including in the CTA, which is
   where the last one hid;
4. a spectacular claim is only as good as the page that holds THAT line, so the
   authority test runs per citation, not per shelf;
5. the description is a pitch with receipts, not the script in another font;
6. all three teeth hold a veto, pre-render and past the merge.

Every check has a plant: the exact shipped strings are fed to the same
detectors, so deleting a rule cannot turn this suite green.

Offline: a private JOJO_STATE_DIR, no network, no render.
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile

_TMP = tempfile.mkdtemp(prefix="jojo_fiction_")
os.environ["JOJO_STATE_DIR"] = str(_TMP)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def plant(topic, urls, sentences, name="fiction-test"):
    """A shelf the machine 'read', with the hosts this law is about."""
    import research_engine as RE
    facts = [{"text": s, "url": u, "kind": "web"}
             for s, u in zip(sentences, urls)]
    RE.save(topic, facts, sentences[0][:120], name)
    return topic


CREEP = "https://www.creepypasta.com/the-swing/"
MIRROR = "https://storymirror.com/read/english/story/the-swing/mwsyrul4"
WIKI = "https://en.wikipedia.org/wiki/Garrett_Reisman"
NASA = "https://www.nasa.gov/international-space-station/"
VT = "https://vt.co/sci-tech/innovation/man-who-lived-at-the-bottom-of-the-sea"
SWING = "Scary Story About The Swing"
REIS = "Garrett Reisman eyeball habitat"

SWING_BEATS = [
    "Why was the kid still swinging when the party started?",
    "The kid was swinging when they first got there, too.",
    "Find a large oak tree with a swing and watch it for 30 seconds at dusk.",
    "Check the child's outfit: note a hoodie and gloves even on a warm "
    "summer night.",
    "At night, the swing started creaking and squeaking.",
    "It stopped in midair for seconds, then kept going.",
    "The swing swung without a breeze and without anyone on it.",
    "Save this story to check your own backyard tonight.",
]
SECTIONS = ["hook", "proof", "step", "step", "step", "step", "method", "cta"]


def as_script(texts, sections=None):
    return [{"section": (sections or SECTIONS)[i] if sections else "step",
             "text": t} for i, t in enumerate(texts)]


def main():
    import content_gen as cg
    import quality_gate as QG
    import research_engine as RE

    print("[1] fiction origin is a fact about the shelf, not the topic")
    plant(SWING, [CREEP, MIRROR],
          ["The swing swung on its own without a breeze.",
           "Weird, that kid was swinging when we first got here too."])
    check("PLANTED: a creepypasta shelf is fiction",
          RE.is_fiction_origin(SWING),
          str(RE.fiction_hosts(RE.load_cached(SWING))))
    plant("Canva pricing", [WIKI], ["Canva was founded in Sydney in 2013."])
    check("a biography shelf is not fiction", not RE.is_fiction_origin("Canva pricing"))
    plant("R/nosleep tale", ["https://reddit.com/r/nosleep/comments/xx"],
          ["I found a house key on the trail and something followed me home."])
    check("r/nosleep counts as invented prose",
          RE.is_fiction_origin("R/nosleep tale"))
    plant("R/AskHistorians", ["https://reddit.com/r/AskHistorians/comments/yy"],
          ["Salt was taxed at every oasis town along the road."])
    check("a reddit thread is not automatically fiction",
          not RE.is_fiction_origin("R/AskHistorians"))
    check("an unknown topic is not fiction", not RE.is_fiction_origin("Zzyzx"))

    print("[2] the door: air it as an event and it parks")
    _rows = as_script(SWING_BEATS)
    ok, det = QG.fiction_label_floor(_rows, list(SWING_BEATS), SWING)
    check("PLANTED: the shipped swing script refused", not ok, det)
    check("the refusal names the page", "creepypasta.com" in det, det)
    _labelled = cg.ensure_fiction_label(_rows, SWING, "stories")
    check("the writer answers it", len(_labelled) == len(_rows) + 1,
          str(len(_labelled)))
    ok, det = QG.fiction_label_floor(_labelled, [l["text"] for l in _labelled],
                                     SWING)
    check("a labelled run passes", ok, det)
    check("the label is on the air, in a spoken row",
          any("creepypasta" in str(l["text"]).lower()
              for l in _labelled if l.get("section") in ("hook", "step",
                                                          "method", "proof")),
          str([l["section"] for l in _labelled]))
    check("the label row says where it came from",
          any(l.get("_src") == "label" for l in _labelled),
          str([l.get("_src") for l in _labelled]))
    check("PLANTED: genre words alone do not label it",
          not QG.fiction_label_floor(
              as_script(["A scary story about a swing.",
                         "Storytime: the kid never stopped."]),
              ["A scary story about a swing.", "Storytime: the kid never stopped."],
              SWING)[0],
          "horror/storytime tags would have shipped the swing again")
    ok, det = QG.fiction_label_floor(_rows, list(SWING_BEATS), "Canva pricing")
    check("a non-fiction shelf abstains", ok, det)

    print("[3] the writer cannot invent a fiction problem where there is none")
    _plain = cg.ensure_fiction_label(as_script(["Canva launched in 2013."],
                                               ["step"]), "Canva pricing", "tech")
    check("an unfiction run is not rewritten", len(_plain) == 1, str(_plain))
    check("idempotent: a second call adds nothing",
          len(cg.ensure_fiction_label(_labelled, SWING, "stories"))
          == len(_labelled))
    check("fiction_line is empty when the shelf is clean",
          cg.fiction_line("Canva pricing") == "")
    check("an unreadable shelf is not called fiction",
          cg.fiction_line("A topic never read") == "")

    print("[4] no story hands the viewer an errand -- not even the CTA")
    ok, det = QG.story_homework_floor(_rows, list(SWING_BEATS), "Stories", SWING)
    check("PLANTED: the two task beats caught", not ok, det)
    _cta_only = as_script([SWING_BEATS[7]], ["cta"])
    ok2, det2 = QG.story_homework_floor(_cta_only, [SWING_BEATS[7]], "Stories",
                                       SWING)
    check("PLANTED: the backyard CTA caught on its own",
          (not ok2) and "cta 1" in det2, det2)
    # Measured 2026-12-16 on the next shift's draft (output/.parked/
    # World_s_Most_Chill_Animal___20261216_145935.json): the writer's errands
    # moved from "find a tree" to a scientist's vocabulary -- "Observe a herd
    # of at least five capybaras for 15 seconds" twice, and a CTA that posted
    # the viewer outdoors. The rule was right; the verb list was a word list,
    # and every line was in `section: step/method/cta`, where the beat shapes
    # carry the task verb first. A 272-line sweep of the shipped corpus fired
    # on nothing but these six garbage lines.
    _CHILL = ["World's most chill animal: the capybara that never panics",
              "Observe a herd of at least five capybaras for 15 seconds; "
              "note no fights as there is no rival in the group",
              "Observe a capybara group for 30 seconds; note lack of flight "
              "response",
              "Save this tip to spot the world's chillest creature next time "
              "you're outdoors"]
    ok3, det3 = QG.story_homework_floor(
        as_script(_CHILL, ["hook", "step", "method", "cta"]), _CHILL,
        "Animals", "World's Most Chill Animal")
    check("PLANTED: an errand in a scientist's clothes is still an errand",
          (not ok3) and "beat 2" in det3, det3)
    # The detail names two offenders at most, so the CTA is judged on its own.
    ok3b, det3b = QG.story_homework_floor(
        as_script([_CHILL[3]], ["cta"]), [_CHILL[3]], "Animals",
        "World's Most Chill Animal")
    check("PLANTED: and the outdoors CTA is caught on its own",
          (not ok3b) and "cta 1" in det3b, det3b)
    _observed = ["Researchers observed the herd for 15 seconds and wrote down "
                 "no fights.",
                 "In the wild, capybaras graze at dawn."]
    ok4, det4 = QG.story_homework_floor(
        as_script(_observed, ["proof", "step"]), _observed, "Animals",
        "World's Most Chill Animal")
    check("a line ABOUT somebody else observing is a beat, not a task",
          ok4, det4)
    _clean = ["Why was the kid still swinging when the party started?",
              "The kid was swinging when they first got there, too.",
              "At night the swing started creaking on its own.",
              "Subscribe for one scary story a day."]
    ok, det = QG.story_homework_floor(as_script(
        _clean, ["hook", "proof", "step", "cta"]), _clean, "Stories", SWING)
    check("a channel-only CTA is still allowed", ok, det)
    ok, det = QG.story_homework_floor(_rows, list(SWING_BEATS), "finance", SWING)
    check("an action lane is not policed for homework", ok, det)

    print("[5] a spectacular claim needs a page that could have seen it")
    check("PLANTED: nasa.gov is a witness, vt.co is not",
          QG._authority_host("www.nasa.gov")
          and QG._authority_host("en.wikipedia.org")
          and QG._authority_host("history.engineering.upenn.edu")
          and not QG._authority_host("vt.co")
          and not QG._authority_host("ladbible.com")
          and not QG._authority_host("evil.com/x.gov"),
          "host classification drifted")
    check("a lookalike host does not inherit the authority",
          not QG._authority_host("wikipedia.org.evil.com"))
    plant(REIS, [WIKI, VT],
          ["Garrett Reisman lived in an underwater habitat for two weeks.",
           "Reisman said a flashlight beam found a huge eyeball outside the "
          "window."])

    def cited(text, sid):
        return {"section": "step", "text": text, "claim_type": "factual",
                "support": [{"source_id": sid, "quote": text[:20]}],
                "support_note": "quote",
                "demonstration_required": {"starting_state": "a",
                                           "action": "b",
                                           "observable_result": "c"}}

    _srcs = RE.evidence_sources(RE.load_cached(REIS))
    _farm = [s["id"] for s in _srcs if "vt.co" in s["url"]]
    _auth = [s["id"] for s in _srcs if "wikipedia" in s["url"]]
    _eyeball = "That flashlight beam revealed a huge eyeball in front."
    ok, det = QG.source_authority_floor(
        [cited(_eyeball, _farm[0])], [_eyeball], REIS, "Stories")
    check("PLANTED: the eyeball line on its vt.co receipt parks", not ok, det)
    ok, det = QG.source_authority_floor(
        [cited(_eyeball, _auth[0])], [_eyeball], REIS, "Stories")
    check("the same line on a witness page ships", ok, det)
    _quiet = ["The habitat held six crew and ran on umbilical power."]
    ok, det = QG.source_authority_floor(
        as_script(_quiet, ["step"]), _quiet, REIS, "Stories")
    check("an unspectacular line does not meet the test", ok, det)
    # Measured 2026-12-17, ship attempt 3: a reviewed Auto draft parked on
    # `spectacular claim, no authority page: beat 8 "Comment the worst sign you've
    # seen from "`. The line asked the audience what IT saw; no page owns that, and
    # the tooth was demanding a witness for an invitation.
    _cta = "Comment the worst sign you've seen from a mechanic."
    ok, det = QG.source_authority_floor(
        [cited(_cta, _farm[0])], [_cta], REIS, "Auto")
    check("PLANTED: an ask aimed at the viewer needs no witness page", ok, det)
    check("and the card says the tooth skipped it on purpose",
          "viewer prompts" in det, det[:90])
    for _third in ("He saw a shape move behind the truck.",
                   "They said a body was found under the hood."):
        ok, det = QG.source_authority_floor(
            [cited(_third, _farm[0])], [_third], REIS, "Stories")
        check(f"PLANTED: a third-person claim still pays for a page ({_third[:12]})",
              not ok, det)
    ok, det = QG.source_authority_floor(_rows, list(SWING_BEATS), "Zzyzx",
                                        "Stories")
    check("no shelf means no opinion", ok, det)

    print("[6] the description is a pitch with receipts, not the script")
    _srcs = RE.evidence_sources(RE.load_cached(SWING))
    _draft = []
    for _i, (_sec, _txt, _q) in enumerate([
            ("hook", "That kid was still swinging when the party started.",
             "Weird, that kid was swinging when we first got here too."),
            ("step", "The swing moved with no breeze at all.",
             "The swing swung on its own without a breeze."),
            ("cta", "Follow for one creepypasta a day.", "")]):
        _row = {"section": _sec, "text": _txt,
                "claim_type": "factual" if _q else "editorial",
                "support": ([{"source_id": next(
                    s["id"] for s in _srcs if _q in s["text"]),
                    "quote": _q}] if _q else []),
                "support_note": "restates the excerpt" if _q else "channel ask",
                "demonstration_required": {"starting_state": "a yard at dusk",
                                          "action": "the card holds",
                                          "observable_result": "the swing moves"}}
        _row["_draft_binding"] = RE.draft_line(dict(_row))["_draft_binding"]
        _draft.append(_row)
    _meta = RE.draft_metadata(_draft, RE.load_cached(SWING),
                              "Why the Swing Stops Moving")
    check("the hook survives into the description",
          _draft[0]["text"] in _meta["description"], _meta["description"][:200])
    check("the sources are still listed", "creepypasta.com"
          in _meta["description"], _meta["description"])
    check("the origin is stated before the story",
          "creepypasta" in _meta["description"].split("Sources:")[0],
          _meta["description"])
    check("PLANTED: the later beats are not pasted underneath",
          _draft[1]["text"] not in _meta["description"]
          and _draft[2]["text"] not in _meta["description"],
          _meta["description"])

    print("[7] the doors reach the ship")
    import main as _m
    for _k in ("fiction_label", "story_homework", "source_authority"):
        check(f"{_k} is a truth tooth", _k in _m.SCRIPT_TRUTH_TEETH,
              str(_m.SCRIPT_TRUTH_TEETH))
        check(f"{_k} holds past the merge", _k in _m.MERGE_TRUTH_TEETH)
    _res = QG.script_teeth(_rows, "Stories", SWING, "")
    _bad = [k for k, v in (_res.get("checks") or {}).items() if not v.get("ok")]
    check("PLANTED: script_teeth parks the swing before the render",
          {"story_homework", "fiction_label"} <= set(_bad), str(_bad))
    _res2 = QG.script_teeth(_labelled, "Stories", SWING, "")
    _bad2 = [k for k, v in (_res2.get("checks") or {}).items()
             if not v.get("ok")]
    check("a labelled run loses the fiction veto",
          "fiction_label" not in _bad2, str(_bad2))
    check("the shipped words carry the label row",
          cg.fiction_line(SWING) in str([l.get("text") for l in
                                         cg.ensure_fiction_label(
                                             as_script(SWING_BEATS), SWING)]))

    shutil.rmtree(_TMP, ignore_errors=True)
    if FAILS:
        print(f"\nFICTION DOOR: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\nfiction door: no invented story airs as an event, and no story "
          "sends anybody outside to check.")
    sys.exit(0)


if __name__ == "__main__":
    main()
