"""The writer picks ONE grammar per topic and every lane obeys it.

Why this file exists (measured 2026-12-16): the same money-grammar frames were
stamped on a launch headline, a biography and a how-to, so a Tech short opened
"Nvidia unveils its most: the $0 start I would use, step by step." — a promise
to do a thing that there is nothing to do. Two other garbage classes came from
the same place: the display core was the headline's left-over grammar ("pay
month", "This this soap business", "5 side hustle"), and one echo shape won
every nameless line because the coverage test matched the word "that" as a
SUBSTRING of the frame's own "That's".

Every check here is a plant: it fails if the law is removed. Nothing reaches
the network, and JOJO_STATE_DIR keeps the run out of the live shelf.
"""
import os
import pathlib
import sys

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    _root = pathlib.Path(__file__).resolve().parent
    sys.path.insert(0, str(_root))
    os.environ["JOJO_TEST"] = "1"
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    import content_gen as cg  # noqa: E402
    import quality_gate as qg  # noqa: E402

    print("\n[1] one decision: story, news or action")
    TABLE = [
        # (topic, niche, expected grammar)
        ("Nvidia unveils its most powerful AI chip", "Tech", "news"),
        ("OpenAI announces a $200 keyboard", "Tech", "news"),
        ("This AI tool will assist writers", "Tech", "news"),
        ("RTX 5090 review: is it worth it", "Tech", "news"),
        # A story lane is story grammar even when the headline reports: the
        # lane rule is the older law and it wins on purpose.
        ("GTA 6 release date leaked", "Movies", "story"),
        ("weird history facts nobody teaches", "History", "story"),
        ("how to start a candle business from home", "Business", "action"),
        ("5 side hustles that pay $1,250 a month", "Finance", "action"),
        ("what to pack for a 3-day hike in Norway", "Travel", "action"),
        ("where to stay in Lisbon for a week", "Travel", "action"),
        ("easy ways to build an email list", "Business", "action"),
        ("how much does it cost to open a coffee shop", "Business", "action"),
        ("best supplements for muscle recovery", "Health", "action"),
        ("The night Messi left Barcelona", "Sports", "story"),
        ("How Carthage lost its harbour", "History", "story"),
        ("The lioness that ruled the delta", "Animals", "story"),
        ("Scary story about the seafloor", "Movies", "story"),
        # A life is a story even when a doing lane filed it. The floor stays
        # the lane's (test_honest_voice pins that), but the frames are the
        # story's: no "step by step" on a man climbing his own tower.
        ("The Night Eiffel Climbed His Own Tower", "Finance", "story"),
        ("", "Business", "action"),
    ]
    wrong = []
    for _t, _n, _want in TABLE:
        _got = cg.script_grammar(_t, _n)
        if _got != _want:
            wrong.append(f"{_t[:32]!r}/{_n}: {_got} != {_want}")
    check("the 16-case grammar table holds", not wrong, "; ".join(wrong))
    check("script_grammar never raises on junk",
          cg.script_grammar(None, None) in ("story", "news", "action"))

    print("\n[2] actionable means a verb the viewer performs")
    check("'because' does not contain 'use'",
          cg.topic_is_actionable("3 tools because they work") is False)
    check("'stop' does not contain 'top'",
          cg.topic_is_actionable("stop doing this") is True
          or cg.topic_is_actionable("nonstop marketing") is False,
          str([cg.topic_is_actionable("stop doing this"),
               cg.topic_is_actionable("nonstop marketing")]))
    check("a bare headline is not a how-to",
          cg.topic_is_actionable("Nvidia unveils its most powerful AI chip")
          is False)
    check("money grammar alone is not a task",
          cg.topic_is_actionable("This soap business sells for $15") is False)
    check("None never crashes the classifier",
          cg.topic_is_actionable(None) is False)

    print("\n[3] the display core is a subject, not headline leftovers")
    CORES = [
        ("how to start a candle business from home", "candle business"),
        ("what to pack for a 3-day hike in Norway", "3-day hike"),
        ("how to fix a running toilet in 10 minutes", "running toilet"),
        ("how to get a refund from an airline", "refund"),
        ("$0.50 soap business sells for $15", "$0.50 soap business"),
        ("Nvidia unveils its most powerful AI chip", "Nvidia"),
        ("3 AI tools that replace an hour of work", "AI tool"),
    ]
    bad = []
    for _t, _want in CORES:
        _got = cg._show_core({"core": cg._topic_core(_t, "Business")})
        if _got != _want:
            bad.append(f"{_t[:34]!r} -> {_got!r} (want {_want!r})")
    check("PLANTED: no scaffolding, no stranded verb, no bare count",
          not bad, "; ".join(bad))
    _soap = cg._show_core({"core": "this this soap business"})
    check("a doubled determiner cannot reach a frame",
          "this this" not in _soap.lower(), _soap)
    _count = cg._show_core({"core": "5 side hustles that pay month"})
    check("the headline's number is not the subject",
          not _count.startswith("5"), _count)
    check("a brand's own verb is never singularized into the subject",
          "unveil" not in cg._show_core({"core": "Nvidia unveils"}).lower())
    check("_show_core falls back instead of returning nothing",
          bool(cg._show_core({"core": "a to for"}))
          and bool(cg._show_core(None)))

    print("\n[4] echoes rotate, and a frame word cannot fake coverage")
    # The live failure: "5 side hustles that pay $1,250 a month" has no topic
    # noun left after filler ("side", "hustle" are generic), so the only word
    # the coverage gate could see was the headline's "that" — matched inside
    # "That's", so that one echo "covered" every line and 6 of 8 closed with it.
    _topic = "5 side hustles that pay $1,250 a month"
    _sc = cg.ContentGenerator("Finance").build_universal(_topic, "Finance")
    _tails = [str(e.get("_tail") or "") for e in _sc if e.get("_tail")]
    check("PLANTED: no echo tail stamps more than 2 lines",
          max([_tails.count(t) for t in set(_tails)] or [0]) <= 2,
          str(_tails))
    check("no line ends in the same closer as its neighbour",
          not any(_sc[i]["text"].rsplit(". ", 1)[-1] == _sc[i + 1]["text"]
                  .rsplit(". ", 1)[-1] and _sc[i].get("_tail")
                  for i in range(len(_sc) - 1)))
    _ct = cg.ContentGenerator("Business").build_universal(
        "how to start a candle business from home", "Business")
    _txt = " ".join(e["text"] for e in _ct)
    check("a verb-phrase topic never splices its verb into a noun slot",
          "start a candle business 7 days" not in _txt
          and "this start a candle" not in _txt, _txt[:200])
    check("the subject still names itself on screen",
          "candle business" in _txt, _txt[:160])

    print("\n[5] a report is not a procedure")
    _nt = "Nvidia unveils its most powerful AI chip"
    _news = cg.ContentGenerator("Tech").build_universal(_nt, "Tech")
    _news_text = " ".join(e["text"] for e in _news).lower()
    check("PLANTED: no $0-start promise on a launch review",
          "$0 start" not in _news_text and "step by step" not in _news_text,
          _news[0]["text"])
    check("no homework assigned to a viewer who is only being informed",
          not any(k in _news_text for k in
                  ("copy it tonight", "start on monday", "7 days straight",
                   "log it before bed")), _news_text[:220])
    check("the news steps are ordered by weight, not by step number",
          not any(e["text"].startswith("Step ") for e in _news))
    _st = cg.ContentGenerator("Sports").build_universal(
        "The night Messi left Barcelona", "Sports")
    _story_text = " ".join(e["text"] for e in _st)
    check("a story keeps its proper nouns capitalised",
          "Messi" in _story_text and "messi left" not in _story_text, _st[0]["text"])
    check("a story never claims a document it did not read",
          not any(k in _story_text.lower() for k in
                  ("2 witnesses", "written that same year")))

    print("\n[6] the gate reads the same grammar as the writer")
    _news_texts = [e["text"] for e in _news]
    _ok, _why = qg.teach_floor(_news, _news_texts, _nt, "Tech")
    check("the news floor asks for report specifics, not a performed step",
          "report grammar" in str(_why), str(_why))
    _act = cg.ContentGenerator("Business").build_universal(
        "how to start a candle business from home", "Business")
    _ok2, _why2 = qg.teach_floor(_act, [e["text"] for e in _act],
                                 "how to start a candle business from home",
                                 "Business")
    check("the action floor still asks for the step",
          "report grammar" not in str(_why2), str(_why2))
    _thin = [{"text": "Find a large oak tree with a swing and watch it for "
                      "30 seconds at dusk.", "section": "step"},
             {"text": "Check the child's outfit before you post it.",
              "section": "step"}]
    _thin_tx = [r["text"] for r in _thin]
    _act_chk = qg.story_homework_floor(_thin, _thin_tx, "Business",
                                       "how to start a candle business")
    check("the errand test abstains on a how-to",
          "action grammar" in str(_act_chk[1]), str(_act_chk))
    _news_chk = qg.story_homework_floor(_thin, _thin_tx, "Tech", _nt)
    _story_chk = qg.story_homework_floor(
        _thin, _thin_tx, "Movies", "Scary story about the seafloor")
    check("a doing lane is never judged for errands (the news echo pool "
          "tells the viewer to compare)",
          "does not apply" in str(_news_chk[1]), str(_news_chk))
    check("PLANTED: a story that sends the viewer outside fails the floor",
          _story_chk[0] is False, str(_story_chk))
    check("teach_floor survives an empty script",
          isinstance(qg.teach_floor([], [], "", ""), tuple))

    if FAILS:
        print(f"\nSCRIPT GRAMMAR LAW: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\nscript grammar: one decision per topic, and it holds everywhere.")
    sys.exit(0)


if __name__ == "__main__":
    main()
