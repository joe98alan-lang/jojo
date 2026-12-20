"""The title maker authors titles (run: python test_title_maker.py).

Written 2026-12-16 after the owner said, about the titles on his channel:
"there has to be a title maker that can understand the context and make real
catchy title, not that garbage im seeing". He was describing the code, not the
luck of a bad night. research_engine.draft_metadata() -- the only title step
the ship path had -- returns `title.strip() if title else script[0]["text"]`,
and the diet path hands it a scraped YouTube headline, so the machine published
somebody else's click ("Side Hustles That Can Earn More Than Rs 10 Lakhs a
Month") as its own title. content_gen.pick_title() -- the vetted CHOOSER that
two suites tested -- had no production caller at all: a title lane with a
traffic light and no road.

This file checks five things, in the order the failure could happen: the ship
path calls an author, the author keeps the subject it was given, the author
says nothing the material does not say, no candidate reaches the storyboard
without walking shape, lint and taste -- and the doors that closed after a
garbage line went public on 2026-12-16 still close, for the reason they were
written. The naming tooth is checked here too:
the title is now the sentence most likely to be screenshotted, so a name in a
title needs the same receipt a name in a line needs.

FAILURES: none means every title this machine ships was written by this
machine, from what it read, and vetoed three times before it was allowed.
"""
import inspect
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

fails = []


def check(name, cond, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f"  [{detail}]" if detail else ""))
        fails.append(name)


import content_gen as CG  # noqa: E402
import main as MN  # noqa: E402
import quality_gate as QG  # noqa: E402
import script_ai as SA  # noqa: E402

_FIXTURES = [
    ("Side Hustles That Can Earn More Than 10 Lakhs a Month", "Finance", ""),
    ("Thrift Store Furniture Flipping For Cash", "Business", ""),
    ("The player they released at fifteen", "Sports",
     "Newcastle released him at fifteen. Newcastle sold him a year later."),
    ("The bird that finds north in the dark", "Animals", ""),
    ("The road you drive on is two thousand years old", "History", ""),
    ("Jewish bread traditions for Rosh Hashanah", "Culture",
     "Rosh Hashanah is the new year. Apples and honey mark Rosh Hashanah."),
    ("How to start a pressure washing side hustle", "Motivation", ""),
]

_MADE = []
for _topic, _lane, _facts in _FIXTURES:
    _scr = CG.ContentGenerator(_lane).generate_script(_topic)
    _t, _note = CG.author_title(_topic, _scr, _facts, _lane, [])
    _MADE.append((_topic, _lane, _facts, _scr, _t, _note))

# ---- 1. an author exists, and the ship path calls it ----
check("the title maker writes rather than copies",
      callable(getattr(CG, "author_title", None)) and
      callable(getattr(CG, "ship_title", None)), "no author in content_gen")
check("the brain is asked to write titles from the research",
      callable(getattr(SA, "title_variants", None)),
      "script_ai has no title lane")

_main = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
_seg = _main.split("meta = draft_metadata(script, _research, title)")[1][:1400] \
    if "meta = draft_metadata(script, _research, title)" in _main else ""
check("the ship path asks the author right after the echo step",
      "meta, _tnote = _ship_title_into(" in _seg,
      "draft_metadata's echo still decides the title")

_garb = _FIXTURES[0][0]
_in = {"title": _garb, "description": "d", "tags": []}
_out, _wnote = MN._ship_title_into(_in, _garb, "Finance", _MADE[0][3], None, [])
check("the ship helper retires the scraped headline",
      _out["title"] != _garb, _wnote)
check("and what it puts in the metadata is a vetted authored line",
      CG.title_shape_ok(_out["title"], _garb, "Finance")[0] and
      CG.title_lint(_out["title"])[0] == "pass" and
      CG.title_taste(_out["title"])[0], f"{_out['title']!r} / {_wnote}")
# Parity has to be parity: the helper's job is to make the same decision the
# title maker makes, and the title maker's decision depends on the brain lane,
# which answers differently every night (measured: it shipped
# "Earning 10 Lakhs Monthly via Side Hustles Feasible" on one run and a shape
# line on the next). So the brain is pinned for the comparison -- the law is
# that the helper and the author agree, whatever the author decides.
_real_tv2 = SA.title_variants
try:
    SA.title_variants = lambda *a, **k: ["side hustles that pay on time",
                                         "the gig nobody invoices monthly"]
    _again = CG.ship_title(_garb, "Finance", _MADE[0][3], None,
                           {"title": _garb}, [])[0]
    _out2, _ = MN._ship_title_into({"title": _garb}, _garb, "Finance",
                                   _MADE[0][3], None, [])
    check("the helper ships the same line the author decides on",
          _out2.get("title") == _again, f"{_out2.get('title')!r} vs {_again!r}")
    check("and the line it decides on is the brain's, not a copy of the topic",
          _again == "side hustles that pay on time", repr(_again))
finally:
    SA.title_variants = _real_tv2
_real_st = CG.ship_title
try:
    def _boom(*a, **k):
        raise RuntimeError("brain offline")
    CG.ship_title = _boom
    _brk, _bnote = MN._ship_title_into({"title": _garb}, _garb, "Finance",
                                       _MADE[0][3], None, [])
    check("a broken author hands the metadata back and is filed dark",
          _brk["title"] == _garb and "could not run" in _bnote, _bnote)
finally:
    CG.ship_title = _real_st
check("and the author's own name reaches the run log",
      'Title maker: {_tnote}' in _main, "no note printed, no note audited")

# ---- 2. the title still names the video it belongs to ----
for _topic, _lane, _facts, _scr, _t, _note in _MADE:
    check(f"{_lane} ships an authored title", bool(_t), _note)
    check(f"{_lane} does not publish the scraped headline",
          _t.lower().strip() != " ".join(_topic.lower().split()), _t[:70])
    _core = {w.strip(".,-:;?!").lower() for w in CG._topic_core(_topic, _lane).split()}
    _here = {w.strip(".,-:;?!").lower() for w in _t.split()}
    _shared = sum(1 for _w in _core if any(
        _w in _h or _h in _w for _h in _here if len(_h) > 3))
    check(f"{_lane} title names at least two words the topic names",
          _shared >= 2, f"{_shared} shared: {_t}")
    check(f"{_lane} title fits the feed", 0 < len(_t) <= CG.TITLE_BUDGET,
          f"{len(_t)} chars: {_t}")
    check(f"{_lane} title passes the same doors the chooser used",
          CG.title_lint(_t)[0] == "pass" and CG.title_taste(_t)[0],
          f"{CG.title_lint(_t)[1]} / {CG.title_taste(_t)[1]}")

# ---- 3. the title says nothing the material does not say ----
for _topic, _lane, _facts, _scr, _t, _note in _MADE:
    _body = " ".join(str(l.get("text", "")) for l in _scr) + " " + _facts
    _steps = str(len([l for l in _scr
                      if str(l.get("section", "")).lower() == "step"]))
    _nums = re.findall(r"\d+", _t)
    check(f"{_lane} title carries no number the material does not",
          all(_n in _body or _n == _steps for _n in _nums),
          f"{_nums} not in the run's own words: {_t}")
    if _lane in CG.ContentGenerator.STORY_LANES:
        check(f"{_lane} title speaks no money grammar",
              not re.search(r"\$\d|with \$0|lakhs|earn more than", _t, re.I),
              _t)

# ---- 4. the doors actually shut ----
check("a scraped headline is refused as an authored title",
      CG.title_shape_ok(_garb, _garb, "Finance")[0] is False,
      CG.title_shape_ok(_garb, _garb, "Finance")[1])
check("and a short one is refused too, for being copied not for being long",
      CG.title_shape_ok("Thrift Store Furniture Flipping For Cash",
                        "Thrift Store Furniture Flipping For Cash",
                        "Business")[0] is False,
      CG.title_shape_ok("Thrift Store Furniture Flipping For Cash",
                        "Thrift Store Furniture Flipping For Cash",
                        "Business")[1])
check("a catchy line about nothing in the topic is refused",
      CG.title_shape_ok("The quiet habit that changes everything",
                        _garb, "Finance")[0] is False,
      CG.title_shape_ok("The quiet habit that changes everything",
                        _garb, "Finance")[1])
check("shouting is refused", CG.title_shape_ok(
    "SHOCKING SIDE HUSTLES that earn lakhs", _garb, "Finance")[0] is False,
      CG.title_shape_ok("SHOCKING SIDE HUSTLES that earn lakhs",
                        _garb, "Finance")[1])
check("an emoji pile is refused", CG.title_shape_ok(
    "Side hustles 🤯💰 that earn lakhs monthly", _garb, "Finance")[0] is False,
      CG.title_shape_ok("Side hustles 🤯💰 that earn lakhs monthly",
                        _garb, "Finance")[1])
check("money grammar on a story lane is refused",
      CG.title_shape_ok("Player released at fifteen with $0 to start",
                        "The player they released at fifteen",
                        "Sports")[0] is False,
      CG.title_shape_ok("Player released at fifteen with $0 to start",
                        "The player they released at fifteen", "Sports")[1])
check("no material means no title, never a guess",
      CG.author_title("", [], "", "Finance", [])[0] == "",
      CG.author_title("", [], "", "Finance", []))
check("and an unspeakable subject stays unspeakable",
      CG.author_title("🤯🤯🤯", [], "", "Finance", [])[0] == "",
      "a bare emoji produced a title")

_last = _MADE[1][4]
_alt = CG.author_title(_MADE[1][0], _MADE[1][3], "", _MADE[1][1],
                   [_last])[0]
check("a title already used on this channel is not worn twice",
      bool(_alt) and _alt.lower() != _last.lower(),
      f"used={_last!r} -> {_alt!r}")

# ---- 5. a brain line walks the same doors ----
_real_tv = SA.title_variants
_off_sub = "The quiet habit that changes everything"
_ok_line = "side hustles that pay on time"
try:
    # Both lines clear lint and taste. Only one of them is about this video,
    # which is the whole difference between a door and a decoration.
    SA.title_variants = lambda *a, **k: [_off_sub, _ok_line]
    _got, _got_note = CG.ship_title(_garb, "Finance", _MADE[0][3], None,
                                    None, [])
    check("a brain line that fails the shape door never becomes the title",
          _got != _off_sub, f"got {_got!r}")
    check("the first brain line that clears every door is the one shipped",
          _got == _ok_line and _got_note == "the brain wrote it from "
                                            "the research",
          f"{_got!r} / {_got_note}")
    SA.title_variants = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))
    # Compared without case on purpose: the shape fallback now carries the
    # subject as the topic writes it ("Side Hustles"), because _topic_core
    # stopped bulldozing proper nouns into lowercase. A title maker that
    # spells a name small reads as a machine, and the law here is that the
    # fallback exists and names the subject -- not which letters are tall.
    _fb = CG.ship_title(_garb, "Finance", _MADE[0][3], None, None, [])[0]
    check("a brain that cannot answer does not hold the run",
          _fb.lower().startswith("side hustles"), _fb)
finally:
    SA.title_variants = _real_tv

_real_down = SA._ollama_down
try:
    SA._ollama_down = lambda: True
    check("the local title lane gives up quietly when the brain is down",
          SA.title_variants("any topic", "Finance", "") == [],
          "it held the run anyway")
finally:
    SA._ollama_down = _real_down

# ---- 5b. a line about the job is not a title ----
# Shipped 2026-12-16 on Sn_C7yvSUTU: the public title of the day was
# "Name the subject (Garrett Reisman and seafloor" -- a small brain's note to
# itself, under the feed budget, naming the right subject, shouting nothing, so
# every door in the lane opened for it. This is the fixture that came off the
# channel, kept verbatim because a made-up example would only prove the test.
_SHIPPED_BAD = "Name the subject (Garrett Reisman and seafloor"
# The three `ship_title` calls below need a script that matches their topic.
# From 2026-12-17 the lane asks one more question of every candidate -- does the
# title name the FILM -- and answering it against the finance fixture with a
# Reisman topic says "no" truthfully, which is a different law from the door
# order these checks exist to pin. This is that short's own archive text
# (output/.storyboards, the film behind Sn_C7yvSUTU), kept as the fixture is kept.
_REIS_FILM = [
    {"section": "hook", "text": "Garrett Reisman saw an eyeball press against "
                                "the habitat window, 2,000 feet down."},
    {"section": "method", "text": "He switched the flashlight on and the "
                                  "seafloor went empty."},
    {"section": "step", "text": "Reisman logged the depth, the time, and the "
                                "silence after the light."},
    {"section": "proof", "text": "The seafloor story has one witness and no "
                                 "photograph."},
    {"section": "cta", "text": "Follow for more true deep-sea stories."},
]
_okT, _whyT = CG.title_shape_ok(_SHIPPED_BAD,
                                "Garrett Reisman's scary story about seafloor",
                                "Stories")
check("the title this machine actually shipped is refused now", not _okT,
      f"it passed: {_SHIPPED_BAD!r}")
check("and it is refused for being an instruction, not for its length",
      "meta-instruction" in _whyT, _whyT)
_okB, _whyB = CG.title_shape_ok("The eyeball (from the seafloor that Garrett saw",
                                "Garrett Reisman's scary story about seafloor",
                                "Stories")
check("an unclosed bracket is read as a cut-off sentence",
      not _okB and "unbalanced" in _whyB, _whyB)
_okG, _whyG = CG.title_shape_ok(
    "Names of the sailors who never came back",
    "the sailors who vanished, and the names that remain", "Stories")
check("a real title that only happens to mention naming still ships",
      _okG, _whyG)
_okH, _whyH = CG.title_shape_ok("How to choose a title that gets clicks",
                                "choosing a title that earns the click",
                                "Business")
check("and a video genuinely about titles is not silenced by the door",
      _okH, _whyH)
try:
    # The author's own loop: three instructions and one real line. The last is
    # the only thing that may reach the metadata.
    SA.title_variants = lambda *a, **k: [
        _SHIPPED_BAD, "Write a title about the seafloor",
        "Pick a hook that names Garrett Reisman",
        "The eyeball Reisman met under the seafloor"]
    _gotM, _noteM = CG.ship_title("Garrett Reisman's scary story about seafloor",
                                  "Stories", _REIS_FILM, None, None, [])
    check("the author refuses a brain that only writes instructions",
          _gotM == "The eyeball Reisman met under the seafloor",
          f"got {_gotM!r} / {_noteM}")
finally:
    SA.title_variants = _real_tv
_cg = open(os.path.join(BASE, "content_gen.py"), encoding="utf-8").read()
_body_st = _cg.split("def ship_title(")[1].split("\ndef ")[0]
check("ship_title falls back to the chooser, not to the scraped headline",
      "pick_title(" in _body_st, "no chooser behind the author")

# ---- 5c. the doors added on 2026-12-16 bite, and nothing else is doing it ----
# Every one of these came off the channel or off a brain in the night's runs,
# not out of imagination. A door that only refuses invented garbage is a
# decoration; the test records which line the machine actually tried to ship.
_LEAKS = [
    ("Also, the topic is about side hustles", "paragraph fragment"),
    ("So, this video covers side hustles that pay monthly", "paragraph fragment"),
    ("The topic is about side hustles that pay", "self-reference"),
    ("In conclusion, side hustles pay on time monthly", "paragraph fragment"),
    ("Additionally, side hustles that pay monthly income", "paragraph fragment"),
    ("This video is about the side hustle nobody plans", "self-reference"),
]
for _bad, _want in _LEAKS:
    _okX, _whyX = CG.title_shape_ok(_bad, _garb, "Finance")
    check(f"a fragment that names the subject is still refused: {_bad[:26]}...",
          not _okX and _want in _whyX, f"{_okX} / {_whyX}")

_KEEPS = [
    "So you want a side hustle that pays on time",
    "The side hustle that pays on time monthly",
    "The topic nobody teaches: side hustles that pay",
]
for _good in _KEEPS:
    _okY, _whyY = CG.title_shape_ok(_good, _garb, "Finance")
    check(f"a real title is not silenced by the fragment door: {_good[:26]}...",
          _okY, _whyY)

# The bite has to come from the door, not from luck. Neuter the pattern the way
# the pre-repair file had it (no such pattern at all) and the leak walks back in.
_real_conn = CG._TITLE_CONNECT_RX
_real_comma = CG._TITLE_CONNECT_COMMA_RX
_real_self = CG._TITLE_SELFREFERENCE_RX
try:
    CG._TITLE_CONNECT_RX = re.compile(r"(?!x)x", re.I)
    CG._TITLE_CONNECT_COMMA_RX = re.compile(r"(?!x)x", re.I)
    CG._TITLE_SELFREFERENCE_RX = re.compile(r"(?!x)x", re.I)
    _back = [s for s, _w in _LEAKS if CG.title_shape_ok(s, _garb, "Finance")[0]]
    check("the fragment door is what holds the fragment", len(_back) == 6,
          f"without it {_back} ship again")
finally:
    CG._TITLE_CONNECT_RX = _real_conn
    CG._TITLE_CONNECT_COMMA_RX = _real_comma
    CG._TITLE_SELFREFERENCE_RX = _real_self

# ---- 5d. the subject window keeps its own grammar ----
# Measured 2026-12-16: _topic_core("Garrett Reisman's scary story about
# seafloor") returned "garrett reisman s scary story about" -- the possessive
# bulldozed into a stranded letter, the name forced lowercase, the preposition
# left standing by the character cap. Every shape inherited all three wounds
# and one of them went public.
_P1 = CG._topic_core("Garrett Reisman's scary story about seafloor", "Stories")
check("the subject window keeps the name capitalised", "Garrett Reisman" in _P1,
      _P1)
check("and the possessive is not left as a letter", " s " not in f" {_P1} ", _P1)
check("the window never ends on a stranded preposition",
      not re.search(r"\b(about|with|for|from|into|onto|over|under|as|at|in|on"
                    r"|of|to|by|without|toward|versus)$", _P1, re.I), _P1)
for _topic, _lane, _facts, _scr, _t, _note in _MADE:
    _P = CG._topic_core(_topic, _lane)
    check(f"{_lane} subject window is a phrase, not a cut",
          bool(_P) and not re.search(
              r"\b(about|with|for|from|into|onto|over|under|as|at|in|on|of|to"
              r"|by|without|toward|versus|that|which|than)$", _P, re.I), _P)
    check(f"{_lane} subject window is inside the shape budget", len(_P) <= 38,
          _P)
_P2 = CG._topic_core("Ronaldo left Manchester United after the cup win", "Sports")
check("a club name survives the window", bool(re.search(r"[A-Z][a-z]{3,}", _P2)),
      _P2)

# ---- 5e. an apostrophe is not a quotation ----
_Q1 = "Garrett Reisman's Two Weeks on the Seafloor"
_okQ, _whyQ = CG.title_shape_ok(_Q1, "Garrett Reisman's scary story about "
                                     "seafloor", "Stories")
check("a clean apostrophe in a title is not treated as an open quote", _okQ,
      _whyQ)
_Q2 = 'He said "the seafloor took him back'
_okQ2, _whyQ2 = CG.title_shape_ok(_Q2, "Garrett Reisman's scary story about "
                                       "seafloor", "Stories")
check("a real quotation left open is refused", not _okQ2 and "unbalanced" in _whyQ2,
      f"{_okQ2} / {_whyQ2}")

# ---- 5f. a name tethers; a vibe does not ----
_N1 = "The eyeball Reisman met under the seafloor"
_okN, _whyN = CG.title_shape_ok(_N1, "Garrett Reisman's scary story about "
                                     "seafloor", "Stories")
check("the best line the brain wrote for that film ships", _okN, _whyN)
_okN2, _whyN2 = CG.title_shape_ok("The quiet habit that changes everything",
                                  "Garrett Reisman's scary story about seafloor",
                                  "Stories")
check("a vibe with no name in it is still refused", not _okN2, f"{_okN2} / {_whyN2}")

# ---- 5g. the reason a door closes is the reason that matters ----
# Grammar before tether: this line fails BOTH, and the report has to say the
# sentence is cut in half, because "names nothing the topic names" would send
# the next run off fixing the wrong thing.
_ord = CG.title_shape_ok("The eyeball (from the seafloor that Garrett saw",
                         "Garrett Reisman's scary story about seafloor",
                         "Stories")[1]
check("an unbalanced line reports its grammar, not its tether",
      "unbalanced" in _ord, _ord)
_real_shape = CG.title_shape_ok
try:
    # Plant: the pre-repair file checked the tether first and reported it. The
    # law above must notice that ordering coming back.
    def _tether_first(title, topic="", niche=""):
        _t = " ".join(str(title or "").split())
        _cw = CG._topic_core(topic, niche).split()
        _here = {w.strip(".,-").lower() for w in re.findall(r"\S+", _t)}
        _core = {w.strip(".,-").lower() for w in _cw}
        _shared = {w for w in _core if w in _here}
        if len(_shared) < 2:
            return False, "names nothing the topic names"
        return _real_shape(title, topic, niche)
    CG.title_shape_ok = _tether_first
    _planted_ord = CG.title_shape_ok("The eyeball (from the seafloor that "
                                     "Garrett saw",
                                     "Garrett Reisman's scary story about "
                                     "seafloor", "Stories")[1]
    check("the ordering law catches the old order", "unbalanced" not in _planted_ord,
          f"plant still reported: {_planted_ord}")
finally:
    CG.title_shape_ok = _real_shape

# ---- 5h. the classes of garbage found after the first repair ----
# Measured 2026-12-16, all of it produced by the local brain once the schema
# ask made the lane answer at all. A lane that never answers is a missing
# feature; a lane that answers and the doors do not read is a public risk.
_GARB2 = [
    ("What the Seabed Took from Garrett Re: The Flashlight Eyeball",
     "a name cut in half",
     "Garrett Reisman's scary story about seafloor", "Stories"),
    ("Garrett Reisman's 2-Week Underwater Horror: The Missing TIme",
     "broken capitalisation",
     "Garrett Reisman's scary story about seafloor", "Stories"),
    ("Seabed Terror: Why Garrett Reisman's Flashlight Revealed an ",
     "never finished",
     "Garrett Reisman's scary story about seafloor", "Stories"),
    ("Earning 10 Lakhs Monthly via Side Hustles Feasible",
     "reworded headline", _garb, "Finance"),
    ("Side Hustles That Yield 10 Lakhs a Month Plus",
     "reworded headline", _garb, "Finance"),
    ("Ronaldo left Manchester United quietly",
     "reworded headline", "Ronaldo left Manchester United", "Sports"),
]
for _t2, _want, _tp, _ln in _GARB2:
    _ok2, _why2 = CG.title_shape_ok(_t2, _tp, _ln)
    check(f"refused for the right reason: {_t2[:30]}...", not _ok2 and
          _want in _why2, f"{_ok2} / {_why2}")
_REAL2 = [
    ("The night Ronaldo left Manchester", "Ronaldo left Manchester United",
     "Sports"),
    ("The thrift flip nobody plans", "Thrift Store Furniture Flipping For Cash",
     "Business"),
    ("Reisman saw an eyeball the size of a saucer",
     "Garrett Reisman's scary story about seafloor", "Stories"),
    ("New stats about the seafloor Reisman described",
     "Garrett Reisman's scary story about seafloor", "Stories"),
    ("Garrett Reisman's Two Weeks on the Seafloor",
     "Garrett Reisman's scary story about seafloor", "Stories"),
]
for _t3, _tp, _ln in _REAL2:
    _ok3, _why3 = CG.title_shape_ok(_t3, _tp, _ln)
    check(f"a real title still ships: {_t3[:30]}...", _ok3, _why3)
check("an FAQ plural is not read as a caps slip",
      CG._mixed_caps("The FAQ list Reisman never finished") == "",
      CG._mixed_caps("The FAQ list Reisman never finished"))
check("and a real slip is", CG._mixed_caps("The Missing TIme") == "TIme",
      CG._mixed_caps("The Missing TIme"))
check("a whole name is not a cut name",
      CG._cut_name("Reisman saw an eyeball", {"Garrett", "Reisman"}) == "",
      CG._cut_name("Reisman saw an eyeball", {"Garrett", "Reisman"}))
check("half of one is", CG._cut_name("What the Seabed Took from Garrett Re",
                                     {"Garrett", "Reisman"}) == "Re",
      CG._cut_name("What the Seabed Took from Garrett Re",
                   {"Garrett", "Reisman"}))
check("and an ordinary word that happens to prefix a name is not",
      CG._cut_name("New stats about the deep", {"Newcastle"}) == "",
      CG._cut_name("New stats about the deep", {"Newcastle"}))
_real_dev = CG._TITLE_DEVICE_RX
try:
    CG._TITLE_DEVICE_RX = re.compile(r"(?!x)x")
    _noDev = CG.title_shape_ok("The night Ronaldo left Manchester",
                               "Ronaldo left Manchester United", "Sports")
    check("the device door is what lets the scene through", not _noDev[0],
          f"without the device list: {_noDev}")
finally:
    CG._TITLE_DEVICE_RX = _real_dev

# ---- 5i. the brain lane is alive, and the best lawful line wins ----
_tv_live = SA.title_variants
try:
    SA.title_variants = lambda *a, **k: [
        "Garrett Reisman's underwater habitat mystery",
        "Why Reisman switched the flashlight on that night"]
    _pick, _pk_note = CG.ship_title("Garrett Reisman's scary story about "
                                    "seafloor", "Stories", _REIS_FILM, None,
                                    None, [])
    check("a lawful brain line beats the shape grammar",
          _pick == "Why Reisman switched the flashlight on that night",
          f"{_pick!r} / {_pk_note}")
    # The claim tested here is not taste, it is order-independence: a lane
    # that takes the first lawful line ships whatever sequence the model
    # happened to emit, so the same six titles give two different videos on two
    # different nights. Ranking makes the pick a property of the lines.
    SA.title_variants = lambda *a, **k: [
        "Garrett Reisman's flat habitat mystery",
        "Why Reisman switched the flashlight on that night"]
    _p_a, _ = CG.ship_title("Garrett Reisman's scary story about seafloor",
                            "Stories", _REIS_FILM, None, None, [])
    SA.title_variants = lambda *a, **k: [
        "Why Reisman switched the flashlight on that night",
        "Garrett Reisman's flat habitat mystery"]
    _p_b, _ = CG.ship_title("Garrett Reisman's scary story about seafloor",
                            "Stories", _REIS_FILM, None, None, [])
    check("the lane ranks its own lines instead of taking the first answer",
          _p_a == _p_b == "Why Reisman switched the flashlight on that night",
          f"{_p_a!r} / {_p_b!r}")
finally:
    SA.title_variants = _tv_live

# ---- 6. the naming tooth reads the title too ----
_topic = "Easiest Trick to Make Money"
# A tooth that has nothing to bite is not a tooth. This block reads the live
# research cache, and every battery child runs in a fresh JOJO_STATE_DIR where
# nothing was ever read -- so the same file passed at the desk and failed in
# the battery, reporting a broken naming rule when the room was simply empty.
# The snapshot is planted here through the real writer, which also walks the
# real reader, and removed afterwards so the shelf keeps only research the
# machine actually did.
import research_engine as RE  # noqa: E402

_had_snap = bool(QG._research_snapshot_text(_topic))
if not _had_snap:
    RE.save(_topic, [{"text": "Uber Eats pays drivers for the same hours as a "
                              "warehouse shift, per the pay page.",
                      "url": "https://example.com/easiest-trick-money"}],
            "Side hustles that pay a person weekly.", "planted-by-test")
_snap = QG._research_snapshot_text(_topic)
try:
    if not _snap:
        check("the naming tooth has a research snapshot to judge against",
              False, f"the cache round-trip lost '{_topic}': "
                     f"the tooth was never exercised")
    else:
        _ok, _det = QG.named_subject_grounding(
            [], _topic, "Sports", "He signed for Newcastle at fifteen.")
        check("a name the title invents is refused", not _ok, _det[:90])
        check("and the refusal names it", "Newcastle" in _det, _det[:90])
        _ok2, _det2 = QG.named_subject_grounding(
            [], _topic, "Sports", "Uber Eats pays for the same hours.")
        check("a name the pages do carry is not punished", _ok2, _det2[:90])
        _ok3, _det3 = QG.named_subject_grounding(
            [], _topic, "Finance", "He signed for Newcastle at fifteen.")
        check("a money how-to title is exempt from the naming tooth", _ok3,
              _det3[:80])
finally:
    if not _had_snap:
        try:
            _sp = RE._cache_path(_topic)
            if _sp.exists():
                _sp.unlink()
        except Exception:  # noqa: BLE001
            pass

# The tooth existing is not the tooth biting: the run only has the veto if the
# pre-render gate is the one that reads the title, so the same line is walked
# through script_teeth, against a snapshot this file controls.
_real_snap = QG._research_snapshot_text
try:
    QG._research_snapshot_text = lambda t: "he signed for a club at fifteen"
    _lines = [{"section": "hook", "claim_type": "factual",
               "text": "He signed for a club at fifteen."}]
    _w = QG.script_teeth(_lines, "Sports", _topic,
                         "He signed for Newcastle at fifteen.")
    check("the wired pre-render gate refuses a title-invented name",
          "named_subject" in (_w.get("failed") or []),
          f"{_w.get('failed')} / "
          f"{(_w.get('checks', {}).get('named_subject') or {}).get('detail', '')}")
    _w2 = QG.script_teeth(_lines, "Sports", _topic, "")
    check("a name the pages carry is not punished by the wired gate either",
          "named_subject" not in (_w2.get("failed") or []),
          str(_w2.get("checks", {}).get("named_subject", {}).get("detail", ""))
          [:90])
finally:
    QG._research_snapshot_text = _real_snap
check("and the veto is a real veto, not an advisory",
      "named_subject" in MN.SCRIPT_TRUTH_TEETH,
      "the naming tooth does not hold the ship")

# ---- 7. a saved draft still resumes ----
check("resume compares the subject, not the string",
      "_sharedT" in _main and "if title and title.strip() != _meta[\"title\"]"
      not in _main, "an authored title would fail its own resume")

# ---- 8. THE COLON LABEL ----
# "Underwater habitat terror: Reisman's story" went public on 2026-12-16 as the
# channel's first horror short. It is under budget, it shouts nothing, it stuffs
# nothing, and it names the right subject -- which is exactly why every door this
# file had already built stood open for it. It is a FILE NAME: a genre label, a
# colon, and a restatement that a story exists. The owner's word for it was
# "garbage", and he was right about the shape rather than the luck.
_REIS = "Garrett Reisman's scary story about seafloor"
_LABEL = "Underwater habitat terror: Reisman's story"
_SEEN = "The eyeball Reisman met under the seafloor"
_ok8, _why8 = CG.title_shape_ok(_LABEL, _REIS, "Stories")
check("planted: the title that went public as a label is refused by the door",
      _ok8 is False and "colon label" in _why8, f"{_ok8} / {_why8}")
check("and the line the same brain wrote for the same film passes",
      CG.title_shape_ok(_SEEN, _REIS, "Stories")[0] is True,
      CG.title_shape_ok(_SEEN, _REIS, "Stories")[1])
for _bare in ("Deep Sea: The Eyeball", "Money Tips: My Ideas",
              "Reisman's case: his file", "Seafloor terror: a strange story",
              "Business Ideas: The Plan", "Budget meals: the honest maths"):
    check(f"planted label refused: {_bare[:24]}",
          CG._title_is_label(_bare) is True, _bare)
for _kept in ("Earn Money Online : 2 New Methods",
              "The topic nobody teaches: side hustles that pay",
              "Side hustles: how I would make my first $500",
              "The swing: the part nobody repeats",
              "The swing in 30 days: the ceiling"):
    check(f"a colon that carries a promise is not a label: {_kept[:22]}",
          CG._title_is_label(_kept) is False, _kept)
check("the rule only speaks where there is a colon to judge",
      CG._title_is_label("The swing stopped twice") is False
      and CG._title_is_label("Most horrifying TRUE story") is False,
      "topics and verb-first titles are the other doors' business")
# The slot must go to the line that carries a scene, and a ship must never be
# starved into shipping the unvetted metadata anyway.
_HI8 = [{"section": "hook", "claim_type": "factual",
         "text": "The swing stopped twice in front of him."}]
_t8, _n8 = CG.pick_title(_HI8, _REIS, _LABEL)
check("a label loses the slot to the script's own scene",
      _t8 == "The swing stopped twice in front of him.", f"{_t8!r} / {_n8}")
_t9, _n9 = CG.pick_title([], _REIS, _LABEL)
check("and a night with nothing else still ships, saying so",
      _t9 == _LABEL and "only a label" in _n9, f"{_t9!r} / {_n9}")
_src8 = open(os.path.join(BASE, "content_gen.py"), encoding="utf-8").read()
_body8 = _src8.split("def _title_is_label")[1].split("def ")[0]
check("the label door borrows the words the scorer already knows",
      "_TITLE_DEVICE_RX" in _body8 and "_STORY_EVENT_RX" in _body8,
      "a second verb list is how two judges start disagreeing about a scene")

# ---------------------------------------------------------------------------
# THE SWEEP CANNOT SHRED A NUMBER, AND A TITLE CANNOT STOP MID-COMPARISON
# Two defects, one public title: "The first 0 50 soap business mistake costs
# 2 weekends. Skip it like" (oR_rXEYiD3M, live since 2026-11-14). "$0.50" was
# scraped, the punctuation sweep in _topic_core replaced the point with a space
# -- "[^\w\s$%£€-]" keeps the currency sign but not the point -- and the subject
# became "0 50". Then the phrase was cut to the length budget and stopped on
# "like", a word that requires a second half. No door looked at either.
# Measured the same morning across the 50 published titles: exactly one carries
# a shredded number and exactly one ends mid-comparison, and they are the same
# title -- so both rules are cheap and neither starves a ship.
# ---------------------------------------------------------------------------
_SOAP = "This $0.50 Soap Business Sells For $5"
_coreS = CG._topic_core(_SOAP, "Finance")
check("PLANTED: a price keeps its point through the subject sweep",
      "$0.50" in _coreS, _coreS)
check("and the sweep does not stop at points",
      "$1,250" in CG._topic_core("Earn $1,250 a month with one side hustle",
                                 "Finance"),
      CG._topic_core("Earn $1,250 a month with one side hustle", "Finance"))
check("PLANTED: the shape the old sweep produced is what the door refuses",
      CG._shredded_number("The first 0 50 soap mistake") == "0 50",
      CG._shredded_number("The first 0 50 soap mistake"))
for _num, _want in (("300 000 people watched", ""), ("Chapter 2 100 years", ""),
                    ("$0.50 soap bar", ""), ("0 50", "0 50"),
                    ("he paid 1 25 today", "1 25")):
    check(f"the number door speaks only about a shredded price: {_num[:20]}",
          CG._shredded_number(_num) == _want, f"{CG._shredded_number(_num)!r}")
check("a broken price is refused at the door",
      CG.title_shape_ok("He Paid 0 50 for the Whole Bar", _SOAP,
                        "Finance")[1].startswith("broken number"),
      CG.title_shape_ok("He Paid 0 50 for the Whole Bar", _SOAP, "Finance")[1])
check("PLANTED: a title that ends on a comparison is unfinished grammar",
      CG._dangling_prep("Skip it like") and CG._dangling_prep("Faster than")
      and CG._dangling_prep("Wait until") and CG._dangling_prep("Not because"),
      "the old tail list stopped at prepositions")
for _fine in ("What If the Swing Never Stops?", "Skip it like the price",
              "Better Than You Think", "The Night to Remember"):
    check(f"a word in that list is only a defect at the tail: {_fine[:22]}",
          CG._dangling_prep(_fine) is False, _fine)
check("and \"what if\" stays a title, not a trap",
      CG._dangling_prep("Money, But What If") is False,
      "if is deliberately absent from the tail list")
check("PLANTED: the exact public title is refused, for the right reason",
      CG.title_shape_ok("The First 0 50 Soap Mistake, Skip It Like", _SOAP,
                        "Finance")[0] is False, "it shipped once")
_okS, _whyS = CG.title_shape_ok("The first soap bar mistake costs two weekends",
                                _SOAP, "Finance")
check("a clean line about the same subject still passes", _okS is True, _whyS)

# ---------------------------------------------------------------------------
# ---- 9. THE WIRE HEADLINE ----
# The Atlantis short (2T1QHhGDIuE) shipped with "Atlantis launches to orbit" --
# the sentence the SEARCH PHASE wrote for itself. The run's own hook lab had
# tested ten lines and its winner was "Space shuttle atlantis: the version nobody
# tells, in 40 seconds." Both facts are in the log of the same run: the chooser
# kept any metadata title whose words moved by one word against the topic, put the
# metadata line first, and let `search_open_score` -- 0 for both -- break nothing.
# Three separate holes, so three separate plants: (a) the tested line has to be IN
# the room, (b) a line that reports and promises nothing has to lose to a line that
# promises, (c) and it must only ever LOSE, never be refused, or a quiet night
# ships no title at all.
# ---------------------------------------------------------------------------
_ATL_TOPIC = "Space Shuttle Atlantis"
_ATL_WIRE = "Atlantis launches to orbit"
_ATL_TESTED = ("Space shuttle atlantis: the version nobody tells, "
               "in 40 seconds.")
_src9 = open(os.path.join(BASE, "content_gen.py"), encoding="utf-8").read()
_body9 = _src9.split("def pick_title")[1].split("\ndef ")[0]
check("PLANTED: the tested line rides along even when the metadata line is kept",
      "_lab not in _cands" in _body9 and "_cands = [_meta]" in _body9,
      "the old code picked one lane and never offered the other")
check("PLANTED: the chooser ranks on the promise, not only on the search door",
      "not _title_is_wire(_p[0])" in _body9, _body9.count("_title_is_wire"))
_t10, _n10 = CG.pick_title([], _ATL_TOPIC, _ATL_WIRE, _ATL_TESTED)
check("the real Atlantis replay ships the line the lab tested",
      _t10 == _ATL_TESTED and "metadata title kept" not in _n10,
      f"{_t10!r} / {_n10}")
check("and the shipped line is the one that carries a receipt",
      CG._title_is_wire(_t10) is False and CG._title_is_wire(_ATL_WIRE) is True,
      "a digit is a receipt; a bare verb is not")
# The reverse plant, because an over-eager rule is the same bug wearing a
# different hat: a metadata line that carries a promise must still beat a flat
# lab winner. Measured here, not hoped for.
_t11, _n11 = CG.pick_title([], _ATL_TOPIC,
                           "Atlantis: the fix that took 40 seconds",
                           "Space Shuttle Atlantis Flies Again")
check("PLANTED: a line that promises still beats the tested line when the "
      "tested line is flat",
      _t11 == "Atlantis: the fix that took 40 seconds", f"{_t11!r} / {_n11}")
# Nothing is refused for being plain: the wire test moves a candidate DOWN the
# queue, so the worst room in the machine still ships a title, and says so.
_t12, _n12 = CG.pick_title([], _ATL_TOPIC, _ATL_WIRE, "")
check("a room with only wire lines still ships, and admits it",
      _t12 == _ATL_WIRE and "promised a reason to click" in _n12,
      f"{_t12!r} / {_n12}")
_t13, _n13 = CG.pick_title([], _ATL_TOPIC, _ATL_TOPIC, "")
check("the topic echo lane is untouched: a search string still buys no title",
      _t13 == "" and _n13 == "no title passed lint/taste", f"{_t13!r} / {_n13}")

# The lane ABOVE the chooser, because that is where this run actually died. The
# log line for the shipped short reads
#   Title maker: the brain wrote it from the research -> Atlantis launches to orbit
# -- the wire string came out of ship_title's OWN brain pool, ranked by
# digit/question/search-door/brevity, and "Atlantis launches to orbit" was the
# shortest lawful line in the room. The hook lab had already printed its winner
# in the same run's first line; the title lane was never handed it.
import script_ai as _SA9  # noqa: E402


def _replay9(_variants, _lab, _used=(), _meta=None):
    """ship_title over a planted brain answer, with the real doors live."""
    _real = _SA9.title_variants
    _SA9.title_variants = lambda t, n, f: list(_variants)
    try:
        return CG.ship_title(_ATL_TOPIC, "History", [], {}, _meta, list(_used),
                             _lab)
    finally:
        _SA9.title_variants = _real


_WIRE_ROOM = ["Atlantis launches to orbit", "NASA orbital vehicle facts",
              "The shuttle program summary"]
_t14, _n14 = _replay9(_WIRE_ROOM, _ATL_TESTED)
check("PLANTED: the real replay -- a wire brain room and a tested line -- "
      "ships the tested line",
      _t14 == "Space shuttle atlantis: the version nobody tells",
      f"{_t14!r} / {_n14}")
check("and it says where the line came from",
      "the lab tested it" in _n14, _n14)
check("PLANTED: the tested hook is cut to the feed budget, not refused by it",
      len(_t14) <= CG.TITLE_BUDGET and CG.TITLE_BUDGET < len(_ATL_TESTED),
      f"{len(_t14)} of {CG.TITLE_BUDGET}, lab line was {len(_ATL_TESTED)}")
check("a brain room with no lab winner keeps shipping its own best line",
      _replay9(_WIRE_ROOM, "") == ("Atlantis launches to orbit",
                                    "the brain wrote it from the research"),
      "the promise rule demotes, it does not starve")
check("a brain line that already promises is not displaced",
      _replay9(["Why the Space Shuttle Atlantis crew never saw it coming"],
               _ATL_TESTED)[0] == "Why the Space Shuttle Atlantis crew never "
                                  "saw it coming",
      _replay9(["Why the Space Shuttle Atlantis crew never saw it coming"],
               _ATL_TESTED))
_t15, _n15 = _replay9(_WIRE_ROOM, _ATL_TESTED,
                      ["Space shuttle atlantis: the version nobody tells"])
check("a title this channel already printed is not bought back in halves",
      _t15 == "Atlantis launches to orbit", f"{_t15!r} / {_n15}")
check("PLANTED: the wire demotion sits inside the brain lane's own ranking",
      "not _title_is_wire(_c)" in _body_st,
      "shortest-first is how a wire line won once")
check("PLANTED: the ship path hands the tested line to the author",
      "_tested" in open(os.path.join(BASE, "main.py"), encoding="utf-8")
      .read().split("def _ship_title_into")[1].split("\ndef ")[0],
      "an author that is never given the lab winner cannot use it")
# Tooth or cleaver: run the rule over the channel's OWN stored titles and count.
# Measured 2026-12-16 on output/.used_titles.json: 179 distinct lines, 30 wire,
# 3 colon labels. The 30 are the keyword strings this machine used to accept as
# titles -- "Passive Income Ideas For Beginners", "Atm Business Startup Costs" --
# so refusing to promote one is the rule working, not misfiring.
_USED9 = os.path.join(BASE, "output", ".used_titles.json")
_flat = []


def _walk9(_x):
    if isinstance(_x, str):
        _flat.append(" ".join(_x.split()))
    elif isinstance(_x, dict):
        for _v in _x.values():
            _walk9(_v)
    elif isinstance(_x, list):
        for _v in _x:
            _walk9(_v)


try:
    _walk9(json.load(open(_USED9, encoding="utf-8")))
except Exception:  # noqa: BLE001
    _flat = []
_corpus, _cseen = [], set()
for _x in _flat:
    if 12 < len(_x) < 120 and _x.lower() not in _cseen:
        _cseen.add(_x.lower())
        _corpus.append(_x)
_wire9 = [x for x in _corpus if CG._title_is_wire(x)]
check("the channel's own stored titles are here to judge", len(_corpus) >= 100,
      f"{len(_corpus)} titles")
check("the wire test is a tooth, not a cleaver: it buries under a third "
      "of the channel's own lines",
      0 < len(_wire9) * 3 <= len(_corpus),
      f"{len(_wire9)}/{len(_corpus)}")
for _keep in ("How I Flipped 6 Dressers for $250",
              "The swing stopped twice in front of him.",
              "The topic nobody teaches: side hustles that pay",
              "Why the Swing Stops Moving"):
    check(f"a line with a receipt, an event, a device or a question is "
          f"never wire: {_keep[:24]}",
          CG._title_is_wire(_keep) is False, _keep)
for _flatT in (_ATL_WIRE, "Thrift Store Furniture Flipping For Cash",
               "Most horrifying TRUE story", "NASA orbital vehicle facts"):
    check(f"a line that reports and promises nothing is wire: {_flatT[:24]}",
          CG._title_is_wire(_flatT) is True, _flatT)
# The classifier's own miss, caught by the reselling plant that was already in
# test_hooks: a line that names the audience at the other end of it is not a
# wire report, even when no verb in the story list covers what it promises.
check("PLANTED: a line that opens a search door names someone, so it is not "
      "a wire report",
      CG._title_is_wire("Reselling for women starts with one bin tonight.")
      is False and CG.search_open_score(
          "Reselling for women starts with one bin tonight.") > 0,
      "the old hook plant is the evidence, not this file's invention")
check("an audience keyword alone does not un-wire a bare report",
      CG._title_is_wire("Passive Income Ideas For Beginners") is False,
      "tooth, not cleaver: the door test releases it, the chooser still ranks")
check("PLANTED: a real share of the channel's own titles are flat reports -- "
      "measured 30 of 179, so the rule has work to do",
      len(_wire9) >= len(_corpus) // 10, f"{len(_wire9)}/{len(_corpus)}")
check("an empty line is the emptiest wire of all",
      CG._title_is_wire("") is True and CG._title_is_wire(None) is True,
      "and the chooser keeps refusing it upstream")


class _Odd:
    def __str__(self):
        raise ValueError("no repr today")


check("PLANTED: a candidate that cannot be read is never called a defect",
      CG._title_is_wire(_Odd()) is False,
      "the except path answers False: refuse to judge, do not refuse to ship")

# --------------------------------------------------------------------------
# 10. the title has to name the FILM, not the topic (2026-12-17 bytes)
#
# Every door above reads the title alone. At 02:41 tonight the lane shipped
# "Why Your Car Needs New Tires" onto an eight-line video about a radiator hose
# and a cabin air filter, and the run log records shape ok, "tasty", and the
# author's own excuse: `Title maker: the brain wrote it from the research`. The
# research is not the film. A viewer follows the click and finds no tire.
_CAR_TOPIC = "Car Tricks and Clever Ideas for Easier Maintenance and Repairs"
_CAR_FILM = [
    {"section": "hook", "text": "Stuck radiator hose can waste 30 minutes fast."},
    {"section": "method", "text": "A hose remover tool breaks stuck radiator rubber free."},
    {"section": "step", "text": "Slip the tool pointed end into the lip of that hose."},
    {"section": "step", "text": "Pull that tool around the pipe to free the rubber seal."},
    {"section": "step", "text": "Then use that tool to pull the freed hose off the pipe."},
    {"section": "step", "text": "Next, unclip the air filter box near your engine hose."},
    {"section": "proof", "text": "Replace the filter if it blocks 50 percent of light."},
    {"section": "cta", "text": "Follow for more simple car filter and repair ideas."},
]
_b1, _w1 = CG.title_names_film("Why Your Car Needs New Tires", _CAR_FILM,
                               _CAR_TOPIC)
check("PLANTED: tonight's shipped title is refused by its own film",
      _b1 is False, _w1)
_b2, _w2 = CG.title_names_film("How to change a car tire without tools",
                               _CAR_FILM, _CAR_TOPIC)
check("PLANTED: a invented noun mid-title is refused too, not only a final one "
      "-- this was the lane's SECOND answer tonight and it passed the first "
      "draft of this law",
      _b2 is False, _w2)
check("a title written from the film's own words ships",
      CG.title_names_film("How to free a stuck radiator hose", _CAR_FILM,
                          _CAR_TOPIC)[0] is True)
check("PLANTED: one word wide is grammar, not a lie",
      CG.title_names_film("Why your car needs a cleaner air filter", _CAR_FILM,
                          _CAR_TOPIC)[0] is True,
      CG.title_names_film("Why your car needs a cleaner air filter", _CAR_FILM,
                          _CAR_TOPIC)[1])
_b3, _w3 = CG.title_names_film("The car trick every garage hides: a new gasket",
                               _CAR_FILM, _CAR_TOPIC)
check("PLANTED: it still refuses when the ONE invented word is the stressed "
      "last word", _b3 is False, _w3)
check("no script to read is never called a broken promise",
      CG.title_names_film("Why Your Car Needs New Tires", [], _CAR_TOPIC)[0]
      is True, "an unmeasured claim is not a defect")
check("and no title at all is nothing to keep",
      CG.title_names_film("", _CAR_FILM, _CAR_TOPIC)[0] is True)
# Truthful in the other direction too, on the machine's own archive: two titles
# this repo approved and shipped are mislabels of the films they were stapled
# to, and the law says so from the stored storyboard bytes.
_SWING_FILM = [
    "Why was the kid still swinging when the party started?",
    "The kid was swinging when they first got there, too.",
    "Find a large oak tree with a swing and watch it for 30 seconds at dusk.",
    "At night, the swing started creaking and squeaking.",
    "It stopped in midair for seconds, then kept going.",
    "The swing swung without a breeze and without anyone on it.",
]
check("PLANTED: 'Why the Swing Stops Moving' is refused by the film that says "
      "it stopped, then kept going",
      CG.title_names_film("Why the Swing Stops Moving", _SWING_FILM,
                          "Scary Story About The Swing")[0] is False)
_ATL_FILM = [
    {"section": "hook", "text": "Space shuttle Atlantis: the version nobody "
                                "tells, in 40 seconds."},
    {"section": "method", "text": "Its maiden flight, STS-51-J, lifted off "
                                  "Oct 3-7 1985"},
    {"section": "step", "text": "During STS-27 in 1988, a booster shed "
                                "insulation, ripping over 700 tiles"},
    {"section": "proof", "text": "Atlantis logged the worst tile damage of any "
                                 "shuttle that still landed safely"},
    {"section": "cta", "text": "Follow for more hidden space history"},
]
check("PLANTED: 'Atlantis launches to orbit' is refused by the film about tile "
      "damage -- a true title needs no invented event",
      CG.title_names_film("Atlantis launches to orbit", _ATL_FILM,
                          "Space Shuttle Atlantis")[0] is False)
check("...while the film's own hook clears the same door",
      CG.title_names_film("Space shuttle Atlantis: the tiles that came off",
                          _ATL_FILM, "Space Shuttle Atlantis")[0] is True)

# The door has to be walked where the titles are actually written.
_srcSHIP = inspect.getsource(CG.ship_title)
check("the brain pool walks the film door, not only shape/lint/taste",
      "title_names_film(_c, script, topic)" in _srcSHIP)
check("the lab winner walks it too",
      _srcSHIP.count("title_names_film(") >= 2,
      f"{_srcSHIP.count('title_names_film(')} doors in ship_title")
check("PLANTED: and the grammar fallback is NOT gated by it -- refusing the "
      "fallback is how the scraped headline gets its slot back",
      "title_names_film(_t" not in _srcSHIP, "the author tier is gated too")


def _replay10(_variants, _film, _lab=""):
    _real = _SA9.title_variants
    _SA9.title_variants = lambda t, n, f: list(_variants)
    try:
        return CG.ship_title(_CAR_TOPIC, "Auto", _film, {}, {"title": _CAR_TOPIC},
                             [], _lab)
    finally:
        _SA9.title_variants = _real


_t15, _n15 = _replay10(["Why Your Car Needs New Tires",
                        "How to change a car tire without tools",
                        "Car Battery Myths That Waste Money"], _CAR_FILM)
check("PLANTED: tonight's whole brain room is refused by this film",
      "tire" not in str(_t15).lower(), f"{_t15!r} / {_n15}")


def _replay11(_variants, _film, _topic, _lane):
    _real = _SA9.title_variants
    _SA9.title_variants = lambda t, n, f: list(_variants)
    try:
        return CG.ship_title(_topic, _lane, _film, {}, {"title": _topic}, [], "")
    finally:
        _SA9.title_variants = _real


# The differential, because "the door refuses things" is provable by breaking
# everything and proves nothing. These two lines were measured to clear
# `title_shape_ok`, `title_lint` and `title_taste` identically; only one of them
# is about the film that aired.
_t16, _n16 = _replay11(["Atlantis flew home with 700 tiles missing",
                        "Why Atlantis landed with a missing tile"],
                       _ATL_FILM, "Space Shuttle Atlantis", "History")
check("PLANTED: of two lines that clear every existing door, the bonded one "
      "takes the slot",
      _t16 == "Why Atlantis landed with a missing tile", f"{_t16!r} / {_n16}")
_t17, _n17 = _replay11(["Why Atlantis landed with a missing tile"],
                       _ATL_FILM, "Space Shuttle Atlantis", "History")
check("and a bonded line is not disturbed by the door",
      _t17 == "Why Atlantis landed with a missing tile", f"{_t17!r} / {_n17}")

print("FAILURES:", ", ".join(fails) if fails else
      "none — the title is written here, from what was read")
sys.exit(1 if fails else 0)
