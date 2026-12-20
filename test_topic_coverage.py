"""Coverage law guard: a script that names its subject in plain English is
not "about nothing".

The failure this pins shut is measured, not imagined. On 2026-11-06 the
ten-click proof parked click 9 ("Assembling flat-pack furniture for other
people") at off_subject 1/8 while its own lines said "spend one Saturday
assembling", "faster reassembly" and "assemble a bookcase". The law looked
for the topic's literal letters only, so a verb used in a different form
was invisible. Measured on the shipped archive the same day: "Thrift Store
Furniture Flipping For Cash" -- approved and published -- scores 1/8.

Offline, no network, no state writes.

Section [7] is the same law, one layer deeper, from 2026-12-17 bytes: the first
draft the repaired reader ever returned from a watched source parked at 0/8
because it said "cabin air filter", "glove box", "engine", "dash", "miles" and
never spelled "car". Naming a part of a subject names the subject — and only a
part that nothing else owns, which is the same rule that makes the footage lane
refuse a frying pan under an oil-change line.
"""
import pathlib
import sys

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from content_gen import topic_coverage, family_roots

    print("\n[1] the parked click-9 draft is topical, and the law now sees it")
    click9 = "Assembling flat-pack furniture for other people"
    draft = [
        "flat-pack furniture reassembly fails at 40% speed.",
        "SwayEven shows 40-50% faster reassembly.",
        "check for loose panels with finger pressure.",
        "use 10 minutes to clean frame with vinegar.",
        "locate 2 essential tools: hammer and staple remover.",
        "avoid weight limits by listing frame size.",
        "40-50% faster reassembly in 10 minutes.",
        "save this for your next reassembly.",
    ]
    _c = topic_coverage(draft, click9)
    check("click-9 draft scores at least 2 (was 1/8 -> PARK)", _c >= 2,
          f"{_c}/8")
    check("a verb in another form names the subject",
          topic_coverage(["spend one Saturday assembling a bookcase"],
                         click9) == 1)
    check("the noun form names it too",
          topic_coverage(["assembly is the slow part"], click9) == 1)

    print("\n[2] roots, kept honest")
    check("assembling -> assembl", family_roots("assembling") == ["assembl"],
          str(family_roots("assembling")))
    check("prospecting -> prospect",
          "prospect" in family_roots("prospecting"),
          str(family_roots("prospecting")))
    check("walkers -> walk (doubled consonant folded)",
          "walk" in family_roots("walkers"), str(family_roots("walkers")))
    check("short words get no root (harry stays harry)",
          family_roots("harry") == [], str(family_roots("harry")))

    print("\n[3] a short root may only be the whole word it came from")
    # "test" is a 4-letter root, so it counts as test/tests/tested/testing
    # and nothing else -- "latest" and "testimony" are not the subject.
    check("latest does not name a 'testing' topic",
          topic_coverage(["this is the latest news"],
                         "Testing the Cheeto side hustle") == 0,
          str(topic_coverage(["this is the latest news"],
                             "Testing the Cheeto side hustle")))
    check("a real test does name it",
          topic_coverage(["run a test on ten listings"],
                         "Testing the Cheeto side hustle") == 1)
    check("walkway is not a walk",
          topic_coverage(["paint the walkway"], "Dog walking in your "
                         "neighbourhood after work") <= 1)

    print("\n[4] the alarm's reason for existing still fires")
    harry = [
        "The actor started working as a child and kept going.",
        "Filming took place on a set built for the purpose.",
        "Sales of the book went up every year after that.",
        "People lined up overnight for the last release.",
        "The studio announced a new version later.",
        "Reviews called it a success at the box office.",
        "Fans argued about which version was better.",
        "A sequel was expected within two years.",
    ]
    _h = topic_coverage(harry, "Harry Potter")
    check("an about-nothing Harry Potter script still scores 0", _h == 0,
          f"{_h}/8")

    print("\n[5] shipped work must never be called about nothing")
    thrift = "Thrift Store Furniture Flipping For Cash"
    shipped = [
        "That $20 thrift store dresser hides loose joints-tap each drawer "
        "with a coin to hear hollow sounds.",
        "ShareTown logs refinishing that $20 dresser in a weekend.",
        "Knock on each drawer with a wooden mallet to hear solid timber.",
        "Pull old rusty screws from the drawer slides next.",
        "Sand those timber panels using 120-grit paper.",
        "Wipe away dust before brushing on 2 coats of primer.",
        "Sammy D Vintage shares one of the 21 hacks: use a handheld sander "
        "for quick surface prep.",
        "Bookmark this guide before your next Goodwill run and note the 3 "
        "tools you'll need.",
    ]
    _t = topic_coverage(shipped, thrift)
    check("the shipped thrift-flipping script is not worse than it was",
          _t >= 1, f"{_t}/8")
    # Honest limit: that script still reads 1/8, because it names the
    # DRESSER, the DRAWERS and the SANDER instead of the topic words. The
    # park needs teach<4 as well (main.py), and it teaches six lines, so it
    # shipped and ships again. Loosening coverage further would stop the
    # alarm catching the about-nothing drafts it was built for.

    print("\n[7] naming a part names the whole (2026-12-17 bytes)")
    # The first draft the repaired reader ever returned from a watched source,
    # logged at 02:19 in output/_ship_run3.log and parked at 0/8: eight lines
    # about a car that never spelled the word "car". The gate could match a word
    # and a synonym of a word, and had no way to know a glove box is a car.
    _car = "Car Tricks and Clever Ideas for Easier Maintenance and Repairs"
    _carb = [
        "Skip the $30 mechanic fee-replace your cabin air filter yourself.",
        "A clogged cabin air filter makes your AC run longer and harder in the "
        "summer.",
        "Access the air ducts behind the glove box and remove the access cover.",
        "Note the airflow arrow direction before sliding out the old filter.",
        "Insert the new filter, match the arrows, and snap the cover back.",
        "Check the engine air filter light-if it blocks >50% light, replace it.",
        "Use Trip B on your dash to log miles between each filter change.",
        "Comment the cost you saved the first time you swapped a filter.",
    ]
    _cb = topic_coverage(_carb, _car)
    check("the parked car draft clears the abort bar (was 0/8 -> PARK)", _cb >= 2,
          f"{_cb}/8")
    check("...because a glove box and an engine are the car, not a synonym of it",
          topic_coverage(["replace the glove box latch"], _car) == 1
          and topic_coverage(["check the coolant"], _car) == 1)
    check("...and it takes the parts from the topic's own head noun, not the "
          "draft's", topic_coverage(["replace the glove box latch"],
                                    "Why bread dough collapses") == 0,
          "a part table leaked across subjects")
    # A part only counts if nothing else owns it. "filter" and "oil" belong to a
    # furnace and a kitchen too, so a home-improvement draft must not read as a
    # car script -- the same law that refuses a frying pan under an oil-change
    # line in the footage lane.
    check("a shared word is not a part of this subject",
          topic_coverage(["change the furnace oil filter in the kitchen"],
                         _car) == 0, "a non-exclusive entry got into the table")
    from content_gen import _PART_OF as _PO
    _short = [(k, v) for k, g in _PO.items() for v in g if len(v) < 4]
    check("no part entry is a substring wildcard (coverage matches are substrings)",
          not _short, str(_short)[:80])
    _dupes = [k for k, g in _PO.items()
              if len(set(x.lower() for x in g)) != len(g)]
    check("a part table with a duplicated entry is a table nobody reads",
          not _dupes, str(_dupes)[:60])
    check("the alarm's reason for existing survives the rescue",
          topic_coverage(["The actor started working as a child and kept going.",
                          "Filming took place on a set built for the purpose."],
                         "Harry Potter") == 0)


    print("\n[8] hyphens and plurals are still blind (no regression)")
    check("t-shirt == tshirt",
          topic_coverage(["fold each t shirt before the listing"],
                         "Selling t-shirts online") == 1)
    check("gift names gifts",
          topic_coverage(["wrap one gift per order"],
                         "Gifts for women who have everything") == 1)

    print()
    if FAILS:
        print(f"{len(FAILS)} FAIL(S): {', '.join(FAILS)}")
        return 1
    print("coverage law guard: all checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
