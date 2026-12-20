"""Canned copy may not claim evidence the machine never read.

Why this file exists (measured 2026-12-16): the story proof pool shipped
"Two accounts written that same year agree on the number." and "He says it
himself in an interview that is still online." -- on a short about an octopus.
The money templates shipped "A friend documented ninety days in public and got
hired from a reply guy." and "Eighteen kilos in five months." as proof. None of
it was read, none of it happened. A canned line is by definition not written
from research, so a canned line that swears to a document, a witness, an
interview, a dig or a personal result is the channel inventing a source, which
is the one failure wide lanes make expensive: talking about named people moves
a weak video into a false statement about a person.

The rule this file enforces is narrow and checkable:

1. no pool string asserts that a corpus exists ("three documents",
   "two accounts", "written that same year");
2. no pool string asserts that a named holder of evidence says, holds, keeps,
   survives or proves anything ("the archive holds", "the footage exists",
   "excavations moved that date");
3. no pool string invents a testimony ("a friend documented", "my cousin",
   "he says it himself") or a channel result ("eighteen kilos in five months");
4. no pool string promises a source the ship path does not attach ("source
   named at the end", "with the receipt attached");
5. and the story, news and action scripts the templates actually render carry
   none of those lines either -- a clean pool that the builder bypasses is a
   clean file, not a clean machine.

Every check has a plant: the known-bad sentences are fed to the same detector,
so removing a regex cannot turn this suite green.

Offline: no network, no state dir (JOJO_TEST), no render.
"""
import os
import pathlib
import re
import sys

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


# --- the detector -----------------------------------------------------------
BAD = [
    ("testimony", r"\b(my friend|a friend of mine|my cousin|my uncle|a buddy"
                  r"|my neighbo(u)?r|he says it himself|she says it herself)\b"),
    ("testimony", r"\ba friend\b[^.]{0,34}\b(documented|dropped|tripled|made"
                  r"|told me|says|swore|lost|quit)\b"),
    ("invented result", r"\b(eighteen|twelve|nine|twenty)[- ](kilos|kg|pounds"
                        r"|lb)\b[^.]{0,40}\b(in|lost|down)\b"),
    ("claimed corpus", r"\b(one|two|three|four|several|both)\s+(accounts?"
                       r"|witness(es|es)?|documents|records|reports|sources"
                       r"|interviews|tapes)\b[^.]{0,40}\b(agree|say|says|show"
                       r"|showed|prove|proves|confirm|write|wrote|listed"
                       r"|lists|trace|traces|date|dates)\b"),
    ("claimed corpus", r"written that same (year|decade|week|month)"),
    ("evidence holder", r"\b(the |town |city |national )?(archive|archives"
                        r"|record|records|footage|tape|manuscript|ledger"
                        r"|excavations?|digs?)\b[^.]{0,40}\b(holds|hold|kept"
                        r"|keeps|exists|exist|survive|survives|say|says|prove"
                        r"|proves|moved|listed|lists)\b"),
    ("evidence holder", r"\bin (the|an) (archive|footage|record|tape|ledger"
                        r"|manuscript)\b"),
    ("testimony", r"\ba friend'?s?\b.{0,80}\b(tripled|documented|dropped"
                  r"|quit|got hired|made it)\b"),

    ("broken promise", r"source named|named at the end|receipt attached"
                       r"|link in the description"),
    ("online claim", r"\b(interview|video|post)\b[^.]{0,24}\bthat is still"
                     r" online\b"),
]
_RX = [(tag, re.compile(rx, re.I)) for tag, rx in BAD]

KNOWN_BAD = [
    "Two accounts written that same year agree on the number.",
    "He says it himself in an interview that is still online.",
    "The record survives in a document anybody can request.",
    "The footage exists; the broadcast was simply never re-run.",
    "Excavations moved that date by decades, not months.",
    "The date is in the archive, not in a headline.",
    "A friend documented ninety days in public and got hired from a reply guy.",
    "A friend dropped two belt sizes just from the walking rung alone.",
    "A friend's only change was her rooms. Her revenue tripled in a year.",
    "Eighteen kilos in five months. Pizza stayed on the menu the whole time.",
    "Three documents trace the idea from the workshop to the classroom.",
    "Town archives hold market licences. The festival is often in them.",
    "How to start a candle business: 3 moments, in order, source named at the end.",
    "One story a day, with the receipt attached. Follow to keep up.",
]


# A line that sends the viewer to look is not a line that swears the machine
# looked. "Find the record that lists the digit, not the round-up." is an
# instruction; "The record survives in a document anybody can request." is a
# fabricated receipt. Only the assertion tags are gated on this.
_ASSERT_TAGS = ("claimed corpus", "evidence holder")
_IMPERATIVE = re.compile(
    r"^\s*(find|ask|check|read|count|compare|look|notice|say|hold|write|name"
    r"|follow|trace|pick|try|do|run|start|send|comment|watch|note|keep|grab"
    r"|open|hunt|test|measure|before|when|if|don'?t)\b", re.I)


def offenders(text):
    t = str(text or "")
    imperative = bool(_IMPERATIVE.match(t))
    return [tag for tag, rx in _RX
            if rx.search(t) and not (imperative and tag in _ASSERT_TAGS)]


def pool_strings(cg):
    """Every canned string the writer can put on screen: module literals and
    the uppercase pools on ContentGenerator, walked recursively."""
    out = []

    def walk(obj, depth=0):
        if depth > 6:
            return
        if isinstance(obj, str):
            out.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                walk(v, depth + 1)
        elif isinstance(obj, (list, tuple, set, frozenset)):
            for v in obj:
                walk(v, depth + 1)

    for name, val in vars(cg).items():
        if name.startswith("__"):
            continue
        walk(val)
    for name in dir(cg.ContentGenerator):
        if name.isupper():
            try:
                walk(getattr(cg.ContentGenerator, name))
            except Exception:  # noqa: BLE001
                pass
    return out


def main():
    root = pathlib.Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    os.environ["JOJO_TEST"] = "1"
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    import content_gen as cg  # noqa: E402

    print("[1] the detector bites (plants)")
    missed = [s for s in KNOWN_BAD if not offenders(s)]
    check("PLANTED: every removed lie still trips the detector",
          not missed, "; ".join(m[:48] for m in missed))
    check("PLANTED: honest copy does not trip it",
          not offenders("Say the number out loud before you repeat any of it.")
          and not offenders("Ninety days of showing up beats any perfect plan.")
          and not offenders("Step 1: photo of every document and the bag, "
                            "before you leave home."),
          "a false positive was measured")

    print("\n[2] the pools themselves")
    strings = pool_strings(cg)
    sentences = [s for s in strings if len(s) > 16 and s.strip()[:1].isupper()]
    bad = sorted({s for s in sentences for _ in offenders(s)})
    check(f"{len(sentences)} canned lines carry no claimed evidence",
          not bad, " || ".join(b[:70] for b in bad[:4]))
    check("and the sweep is not empty", len(sentences) > 600,
          f"{len(sentences)} strings")

    print("\n[3] the rendered scripts")
    FIXTURES = [
        ("Scary story about the seafloor", "Movies"),
        ("The night Messi left Barcelona", "Sports"),
        ("How Carthage lost its harbour", "History"),
        ("The lioness that ruled the delta", "Animals"),
        ("5 side hustles that pay $1,250 a month", "Finance"),
        ("how to start a candle business from home", "Business"),
        ("Nvidia unveils its most powerful AI chip", "Tech"),
        ("what to pack for a 3-day hike in Norway", "Travel"),
    ]
    dirty = []
    for topic, lane in FIXTURES:
        script = cg.ContentGenerator(lane).build_universal(topic, lane)
        for entry in script:
            txt = str(entry.get("text", ""))
            for tag in offenders(txt):
                dirty.append(f"{lane}/{tag}: {txt[:58]}")
    check("PLANTED: no shipped line swears to a source the run does not hold",
          not dirty, " || ".join(sorted(set(dirty))[:4]))

    print("\n[4] no fabricated proof survives in the story pool by name")
    for pool in ("NARR_PROOFS", "NARR_METHODS", "NARR_CTAS"):
        rows = getattr(cg.ContentGenerator, pool, [])
        hits = [r for r in rows if offenders(r)]
        check(f"{pool} is clean", not hits, " || ".join(h[:60] for h in hits))

    if FAILS:
        print(f"\nPOOL HONESTY LAW: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\npool honesty: canned copy claims nothing it did not read.")
    sys.exit(0)


if __name__ == "__main__":
    main()
