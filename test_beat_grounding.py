"""A story may not be built out of the writer's imagination.

Why this file exists (measured 2026-12-16): a short about an octopus recited
the animals lane's pigeon anecdote -- "It navigates by the planet's magnetic
field", "Blindfolded, the birds still came home" -- because the lane pool is
written for every animal at once and nothing compared its lines to the pages
this topic had been researched from. The same run, with no shelf at all, filled
all four steps with its own framing ("one detail in X carries the weight, not
the famous one") and every existing tooth passed it, because a sentence that
claims nothing about the world cannot be checked. A Khabib short opened "First,
the club dropped him at fifteen" -- a biography nobody read.

Six laws, all checkable without a network:

1. a pool line that ASSERTS something (a pronoun, an auxiliary, a past-tense
   verb) is only usable in a factual lane when the shelf for this topic says it;
2. when the lane has nothing supported, the writer falls back to synthesised
   frames that assert nothing and assign the viewer no errand;
3. a topic core keeps the count grammar it was written with -- "Lisbon in three
   days" never sings as "Lisbon in three day";
4. an excerpt may be spoken only as one whole sentence that stands alone: no
   dangling pronoun, no listicle address, no cut abbreviation, no breadcrumb;
5. every row carries its provenance (`_src`, `_src_url`) so the gate judges
   machine frames separately from received text instead of guessing from prose;
6. quality_gate.unsourced_beats holds a veto: an unresearched story run, or one
   whose every step is framing, parks instead of airing.

Every check has a plant: the exact known-bad strings are fed to the same
detectors, so deleting a rule cannot turn this suite green.

Offline: a private JOJO_STATE_DIR, no network, no render.
"""
import os
import pathlib
import random
import re
import shutil
import sys
import tempfile

_TMP = tempfile.mkdtemp(prefix="jojo_beat_")
os.environ["JOJO_STATE_DIR"] = str(_TMP)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def plant(topic, sentences, url="https://example.org/page"):
    """A shelf the machine 'read', shaped exactly like research_engine's own."""
    import research_engine as RE
    facts = [{"text": " ".join(sentences), "url": url, "kind": "web"}]
    RE.save(topic, facts, sentences[0][:120], "beat-test")
    return RE._cache_path(topic)


OCTOPUS = [
    "An octopus has three hearts, two of which pump blood to the gills.",
    "Octopus blood is blue because it carries hemocyanin with copper.",
    "The octopus can change colour with skin cells called chromatophores.",
]
PIGEON_LINE = "First, It navigates by the planet's magnetic field."
KHABIB_LINE = "First, the club dropped him at fifteen."


def main():
    import content_gen as cg
    import quality_gate as QG

    print("[1] assertion vs advice: only assertions need a receipt")
    check("PLANTED: a past-tense biography line asserts",
          cg._beat_asserts("She signed for the club in 2009."),
          "classified as advice")
    check("PLANTED: a pronoun + auxiliary asserts",
          cg._beat_asserts("It is the largest empire in the record."),
          "classified as advice")
    check("craft advice does not assert",
          not cg._beat_asserts("Read the last line out loud before you film."))
    check("PLANTED: a command verb is not a past tense",
          not cg._beat_asserts("Set the timer, then walk away from the desk."))
    check("a relative clause keeps its own pronoun visible",
          cg._beat_asserts("The sensor that finds north sits in its beak."),
          "read as advice, so the pigeon line would have shipped")

    print("[2] the grounding door cuts a lane line the shelf never said")
    plant("Octopus with three hearts", OCTOPUS)
    check("PLANTED: pigeon navigation refused on an octopus topic",
          not cg._beat_supported(PIGEON_LINE, "Octopus with three hearts",
                                 "animals"),
          "the fabricated particular was allowed through")
    check("PLANTED: an unsourced biography refused in the sports lane",
          not cg._beat_supported(KHABIB_LINE, "Octopus with three hearts",
                                 "sports"),
          "the fabricated particular was allowed through")
    check("PLANTED: craft phrasing does not smuggle an experiment in",
          not cg._beat_supported("Block one wavelength and the behaviour stops.",
                                 "Octopus with three hearts", "animals"),
          "a pigeon result survived on an octopus shelf")
    check("money lanes are not policed for biography",
          cg._beat_supported(PIGEON_LINE, "Octopus with three hearts",
                             "finance"))
    _kept = [r[0] for r in cg.NICHE_FALLBACK_IDEAS["animals"]
             if cg._beat_supported(r[0], "Octopus with three hearts",
                                   "animals")]
    check("the octopus shelf keeps no bird line",
          not any("magnetic" in k or "blindfold" in k.lower() for k in _kept),
          " || ".join(_kept[:3]))
    _pigeon = plant("Homing pigeon navigation",
                    ["A pigeon navigates by the planet's magnetic field.",
                     "Blindfolded pigeon experiments still found the loft."])
    check("the same line is usable when the topic IS the pigeon",
          cg._beat_supported(PIGEON_LINE, "Homing pigeon navigation",
                             "animals"))
    _pigeon.unlink(missing_ok=True)
    _saved = QG._research_snapshot_text
    QG._research_snapshot_text = lambda t: (_ for _ in ()).throw(
        RuntimeError("shelf unreadable"))
    try:
        check("an unreadable shelf fails closed, not open",
              not cg._beat_supported(PIGEON_LINE, "Octopus with three hearts",
                                     "animals"),
              "a crashed read was treated as grounding")
    finally:
        QG._research_snapshot_text = _saved

    print("[3] the fallback says nothing it cannot stand behind")
    beats = cg._synth_beats("Octopus with three hearts", (), 1, 4, "story")
    check("four beats when the shelf offered none", len(beats) == 4, str(beats))
    errands = ("teach one tiny piece", "reclaim one hour", "write down",
               "spend 20 minutes", "log one", "copy it tonight", "find a",
               "check one", "pick one", "note down")
    hit = [b for b in beats if any(e in b.lower() for e in errands)]
    check("PLANTED: no synthesised beat hands the viewer an errand",
          not hit, " || ".join(hit))
    _frame_words = set()
    for _f in list(cg._NARR_BEATS) + list(cg._NEWS_BEATS):
        _frame_words |= {w.strip(".,;:!?").lower()
                         for w in _f.replace("{core}", " ").split()}
    _core_words = {w.strip(".,;:!?").lower()
                   for w in "Octopus with three hearts".split()}

    def foreign(b):
        return [w for w in re.findall(r"[a-z]{4,}", b.lower())
                if w not in _frame_words and w not in _core_words]
    stray = [b for b in beats if foreign(b) or any(ch.isdigit() for ch in b)]
    check("no synthesised beat says a thing the frames did not say",
          not stray, " || ".join(f"{b} >> {foreign(b)}" for b in stray[:2]))
    check("every beat names the subject it is about",
          all("octopus" in b.lower() for b in beats), " || ".join(beats[:2]))
    other = cg._synth_beats("Khabib", (), 1, 4, "story")
    check("two subjects do not open on the same frame",
          beats[0] != other[0], f"{beats[0]} == {other[0]}")
    news = cg._synth_beats("Nvidia DGX Spark", (), 1, 4, "news")
    check("news grammar gets news frames, not retelling frames",
          all("version everyone repeats" not in n for n in news) and len(news) == 4,
          " || ".join(news[:2]))
    _cp = cg._synth_beats("Khabib Nurmagomedov", (), 1, 1, "story")
    check("PLANTED: a name keeps its capitalisation mid-sentence",
          all("Khabib Nurmagomedov" in b for b in _cp), " || ".join(_cp))
    _low = cg._synth_beats("the salt roads", (), 1, 1, "story")
    check("a lowercase subject is capitalised only where a sentence starts",
          all("salt roads" in b for b in _low), " || ".join(_low))

    print("[4] rendering copy: one seam, no shout, count grammar intact")
    line = cg._step_line("First,", "The club dropped him at fifteen. ", "")
    check("PLANTED: a lead-in comma is followed by lowercase",
          line.startswith("First, the club"), line)
    line = cg._step_line("First,", "Khabib trained at the same mat. ", "")
    check("a name after a lead-in keeps its capital",
          line.startswith("First, Khabib"), line)
    line = cg._step_line("Step 3", "A weekend service: charge per job.", "")
    check("PLANTED: a pool line with its own colon keeps one seam",
          line.count(":") <= 1, line)
    core = cg._show_core({"core": "Lisbon in three days on a budget"})
    check("PLANTED: a counted plural is not shaved", "three days" in core, core)
    core = cg._show_core({"core": "5 side hustles that pay monthly"})
    check("an enumerated topic still loses its bare count", "hustle" in core
          and not core.startswith("5"), core)

    print("[5] an excerpt is spoken whole or not at all")
    GOOD = [
        "Canva Pty Ltd is an Australian multinational software company "
        "launched in 2013.",
        "Hurley founded YouTube in 2005 with Steve Chen and Jawed Karim.",
        "Audrey Hepburn starred in Breakfast at Tiffany's in 1961.",
    ]
    BADFACT = [
        ("breadcrumb", "Skilr Blog > AI and Machine Learning > Best Tools"),
        ("listicle", "Target Audience 5 Best AI Tools 1) ChatGPT 2) Perplexity"),
        ("self-reference", "We're David & Marsden Kline, the owners of "
                           "SkillScouter, and we test every platform."),
        ("nav furniture", "Talk to us Try ChatGPT (opens in a new window) Login"),
        ("dictionary voice", "You can't compare the two cities - they're "
                             "totally different, said the reviewer."),
        ("legal boilerplate", "Amazon is an equal opportunity employer and "
                              "does not discriminate on any protected status."),
        ("title wearing a period", "How Much Does Coursera Cost in 2026?"),
        ("no subject", "Is a minority owner of the NBA 's Golden State Warriors "
                       "and the MLS ' Los Angeles Football Club."),
        ("cut coordination", "The twenty-first century are both standard "
                             "spellings, which matters for the record."),
        ("dangling pronoun", "In October 2006, he and Steve Chen sold the "
                             "company to Google for a very large sum indeed."),
        ("abbreviation end", "For over 25 years, NASA has supported a "
                             "continuous U.S."),
        ("shredded name", "The film's sets were designed by Hans Sohnle and "
                          "Fritz L ck of the Vienna studio."),
        ("imperative", "Set specific work hours and stick to them as much as "
                       "you possibly can each week."),
        ("too long", "Enterprise teams can use Canva when they need a governed "
                     "way for employees across departments to create on brand "
                     "content every single week of the quarter."),
    ]
    for g in GOOD:
        check(f"acceptable: {g[:44]}...",
              cg._fact_line(g, {"canva", "hurley", "audrey", "hepburn",
                                "breakfast", "tiffany", "youtube", "steve"},
                            site="en.wikipedia.org") != "",
              "refused a speakable encyclopedia sentence")
    for tag, b in BADFACT:
        got = cg._fact_line(b, {"canva", "hurley", "nasa", "film", "octopus",
                                "century", "youtube", "steve", "amazon"},
                            site="example.org")
        check(f"PLANTED: {tag} refused", got == "", f"kept as: {got}")
    check("PLANTED: an app-store listing is refused by host",
          cg._fact_line("Faircent offers lenders a unique opportunity to invest "
                        "in the alternative asset class of P2P lending today.",
                        {"faircent"}, site="play.google.com") == "")
    check("PLANTED: a dictionary page is refused by host",
          cg._fact_line("Cambridge Dictionary defines the term in three ways "
                        "that cover every register of speech today.",
                        {"dictionary"}, site="dictionary.cambridge.org") == "")

    print("[6] provenance travels with the line")
    random.seed(11)
    sc = cg.ContentGenerator("Animals").generate_script(
        "Octopus with three hearts")
    steps = [e for e in sc if e.get("section") == "step"]
    check("every step says where it came from",
          all(str(e.get("_src", "")) in ("pool", "synth", "fact", "idea")
              for e in steps), str([e.get("_src") for e in steps]))
    facts = [e for e in steps if e.get("_src") == "fact"]
    check("PLANTED: a researched step carries its URL",
          facts and all(str(e.get("_src_url", "")).startswith("http")
                        for e in facts),
          f"{len(facts)} fact rows of {len(steps)}")
    snap = QG._research_snapshot_text("Octopus with three hearts")
    check("a fact row is a sentence the shelf actually holds",
          all(f["text"].split(", ", 1)[-1].split(".")[0].lower() in snap
              for f in facts), " || ".join(f["text"][:60] for f in facts))
    random.seed(3)
    sc2 = cg.ContentGenerator("Animals").generate_script("A topic never read")
    check("an unresearched topic falls to synth, never to a lane anecdote",
          all(e.get("_src") == "synth"
              for e in sc2 if e.get("section") == "step"),
          str([e.get("_src") for e in sc2 if e.get("section") == "step"]))

    print("[7] the shelf tooth holds a veto")
    ok, det = QG.unsourced_beats(sc2, "A topic never read", "Animals")
    check("PLANTED: an unresearched story run parks", not ok, det)
    check("the tooth abstains outside the factual lanes",
          QG.unsourced_beats(sc2, "A topic never read", "finance")[0])
    check("the tooth abstains on procedure lanes",
          QG.unsourced_beats(sc2, "A topic never read", "fitness")[0])
    hostile = [{"section": "step", "_src": "pool", "text": PIGEON_LINE},
               {"section": "step", "_src": "pool", "text": KHABIB_LINE}]
    ok, det = QG.unsourced_beats(hostile, "Octopus with three hearts", "Animals")
    check("PLANTED: a pigeon anecdote over an octopus shelf parks", not ok, det)
    framing = [{"section": "step", "_src": "synth",
                "text": "First, one detail in the octopus carries the weight."},
               {"section": "step", "_src": "synth",
                "text": "Then, where the octopus began is not where memory puts it."}]
    ok, det = QG.unsourced_beats(framing, "Octopus with three hearts", "Animals")
    check("PLANTED: four sentences of framing with no subject parks", not ok, det)
    received = [{"section": "step", "_src": "fact",
                 "text": "First, octopus blood is blue because it carries "
                         "hemocyanin with copper.",
                 "_src_url": "https://example.org/page"}] + framing
    ok, det = QG.unsourced_beats(received, "Octopus with three hearts",
                                 "Animals")
    check("a run with one received line and honest framing ships", ok, det)

    # Measured 2026-12-16 on the Space Shuttle Atlantis run, which parked at
    # "nothing was said about Space Shuttle Atlantis: 4 steps of framing, zero
    # of subject" while every number in it had come off its own pages. Mood is
    # judged from a closed list of past-tense forms (came|ran|dropped|...), and
    # no list holds every verb history uses, so "a booster shed insulation" and
    # "Mission control called the damage" were read as framing. The receipt test
    # runs first now: a step whose weight-bearing words are on the pages was
    # sourced whatever its grammar, and a page-less step is still judged by it.
    plant("Atlantis insulation strike",
          ["During the launch of STS-27 in 1988, a piece of insulation from "
           "the right solid rocket booster struck the orbiter and broke more "
           "than 700 tiles.",
           "Mission control described the wing damage as lights and shadows "
           "and cleared the orbiter to land.",
           "A steel L-band antenna plate beneath the missing tile protected "
           "the crew during re-entry."])
    _atl_steps = [
        {"section": "step",
         "text": "During STS-27 in 1988, a booster shed insulation, ripping "
                 "over 700 tiles"},
        {"section": "step",
         "text": "Mission control called the damage lights and shadows and "
                 "cleared the flight"},
        {"section": "step",
         "text": "A steel antenna plate under the missing tile saved the "
                 "landing"},
    ]
    ok, det = QG.unsourced_beats(_atl_steps, "Atlantis insulation strike",
                                 "History")
    check("PLANTED: researched steps whose verbs are not on the past list ship",
          ok, det)
    ok, det = QG.unsourced_beats(
        [{"section": "step",
          "text": "The crew reported that the panel broke over the Pacific"}],
        "Atlantis insulation strike", "History")
    check("STILL LETHAL: the same event grammar with no page under it parks",
          not ok, det)
    check("and it is refused as a claim, not as framing",
          "asserts what no read page says" in det, det)
    plant("Audrey Hepburn before Breakfast",
          ["Audrey Hepburn starred in Breakfast at Tiffany's in 1961.",
           "She worked for UNICEF as a goodwill ambassador from 1988 onwards.",
           "Hepburn trained as a ballet dancer before any film cast her."])
    random.seed(5)
    sc3 = cg.ContentGenerator("People").generate_script(
        "Audrey Hepburn before Breakfast")
    ok, det = QG.unsourced_beats(sc3, "Audrey Hepburn before Breakfast", "People")
    check("a researched people run passes its own steps", ok, det)

    print("[8] the veto reaches the ship door")
    import main as _m
    check("unsourced_beat is a truth tooth", "unsourced_beat"
          in _m.SCRIPT_TRUTH_TEETH, str(_m.SCRIPT_TRUTH_TEETH))
    check("unsourced_beat holds past the merge",
          "unsourced_beat" in _m.MERGE_TRUTH_TEETH)
    keys = []
    for lane, topic in (("Animals", "A topic never read"),
                        ("Sports", "A topic never read")):
        random.seed(2)
        res = QG.script_teeth(cg.ContentGenerator(lane).generate_script(topic),
                              lane, topic, "")
        keys.append((lane, [k for k, v in (res.get("checks") or {}).items()
                            if not v.get("ok")]))
    check("PLANTED: script_teeth reports the failed tooth pre-render",
          all("unsourced_beat" in f for _, f in keys), str(keys))

    shutil.rmtree(_TMP, ignore_errors=True)
    if FAILS:
        print(f"\nBEAT GROUNDING LAW: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\nbeat grounding: no line airs that the machine invented or never read.")
    sys.exit(0)


if __name__ == "__main__":
    main()
