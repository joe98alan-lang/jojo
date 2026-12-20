"""Every line asks for ITS OWN footage (2026-11-03, #12).

Why this file exists: qa_engine.cross_match measured it -- render 16 put
another line's words on screen for 5 of 8 lines, render 17 for 1 of 8. The
mechanism was in the query queue, not the model: a template line ships with
no "visual" key, so all eight lines searched the same audience visual first
("business professional office") and drew from one shared pool. The footage
was never asked to match the sentence it was covering.

These checks are offline and pure: they judge the ORDER of the search queue
and the phrase CLIP scores against, so the rule can be proven from Windows
before a single credit is spent on a render.

Run: python test_shot_queries.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name +
          (f" -- {str(detail)[:110]}" if detail else ""))
    if not cond:
        FAILS.append(name)


def main():
    from image_engine import VideoSourcingSystem, _judge_phrase

    print("[1] the picture is judged against the shot, never the caption")
    check("a supplied shot wins",
          _judge_phrase("sanded wood table legs", "furniture",
                        "Sand each leg before you paint it.")
          == "sanded wood table legs")
    check("no shot, a real keyword: the keyword judges",
          _judge_phrase("", "research laptop screen",
                        "Step 1: go where people complain.")
          == "research laptop screen")
    check("no shot, a one-word tag: the caption still speaks",
          _judge_phrase("", "office", "Trading hours for dollars is slow.")
          == "Trading hours for dollars is slow.")
    check("an empty line answers empty, not a crash",
          _judge_phrase("", "", "") == "", repr(_judge_phrase("", "", "")))
    check("None cannot break it", _judge_phrase(None, None, None) == "")

    vs = VideoSourcingSystem(assets_folder=os.path.join(BASE, "scratch",
                                                        "_shots_assets"))
    # Query memory sinks anything searched in the last 48h to the back of the
    # queue. That is the right behaviour for a render (it stops the same look
    # repeating) and the wrong one for a rule check, which must see the order
    # the code CHOOSES, not the order yesterday's run left behind.
    vs._recent_queries = lambda: set()
    from content_gen import parse_topic
    topic = "Digital Products That Sell Themselves"
    niche = "Finance"

    def _pool(_t):
        return vs._audience_visuals(
            vs._norm_audience(parse_topic(_t)["audience"]))

    # A topic whose audience HAS a visual pool, so "the shot outranks the
    # audience" is a claim being tested and not a branch being skipped.
    _teen = "Side Hustles for Teenagers"
    _aud_t = _pool(_teen)

    print("[2] a template line leads with its own words")
    # The step keyword is the shot the template author wrote ("research
    # laptop screen"). It must be searched BEFORE the audience pool, or
    # every line of the video draws from the same generic office results.
    check("this topic has an audience pool to outrank", bool(_aud_t),
          str(_aud_t[:2]))
    q, _g = vs.build_queries("research laptop screen", None, _teen, niche,
                             "step", visual_query="")
    check("the line's own shot is query number one",
          q[0] == "research laptop screen", str(q[:3]))
    if _aud_t:
        check("the audience pool survives, just sunk behind the shot",
              _aud_t[0] in q and q.index(_aud_t[0]) > 0, str(q[:4]))
    check("the queue has no repeats", len(q) == len(set(q)), str(q[:6]))

    print("[3] an abstract one-word keyword keeps the audience lead")
    # The teenager-topic law: a bare abstract tag returns superheroes, so
    # who the video is FOR has to lead until something concrete arrives.
    q2, _g2 = vs.build_queries("confidence", None, _teen, niche, "hook",
                               visual_query="")
    if _aud_t:
        check("audience visuals still lead an abstract tag",
              q2[0] == _aud_t[0], str(q2[:3]))

    print("[4] a real shot outranks everything but its own line")
    q3, _g3 = vs.build_queries("furniture flip", ["chair"], topic, niche,
                               "step", visual_query="sanded wood table legs")
    check("the shot phrase leads when the script supplies one",
          q3[0] == "sanded wood table legs", str(q3[:3]))
    check("and the shot + subject follow it",
          any("sanded wood table legs" in x and "digital" in x for x in q3[:3]),
          str(q3[:3]))

    print("[5] eight lines, eight different first queries")
    # This is the cross_match failure, stated as a rule the queue must obey:
    # if two lines ask for the same first thing, they drink from the same
    # pool and the footage stops being about either sentence.
    from content_gen import SCRIPT_TEMPLATES
    _tpl = SCRIPT_TEMPLATES["finance"]["digital_products"]
    _lines = ([("hook", None), ("method", None)]
              + [("step", kw) for (_t, kw) in _tpl["steps"]]
              + [("proof", None), ("cta", None)])
    _firsts, _dupe = [], []
    for _sec, _kw in _lines:
        if _kw is None:
            continue
        _qq, _ = vs.build_queries(_kw, None, topic, niche, _sec,
                                  visual_query="")
        if _qq[0] in _firsts:
            _dupe.append(_qq[0])
        _firsts.append(_qq[0])
    check("no two template steps open on the same query", not _dupe,
          str(_dupe[:3]))
    check("every step got its own first query", len(set(_firsts)) == len(_firsts),
          str(_firsts[:4]))

    print("[6] the CTA law is untouched")
    q5, _g5 = vs.build_queries("comment system", None, topic, niche, "cta",
                               visual_query="")
    _anchor = vs.NICHE_ANCHOR.get(niche.lower(), "")
    if _anchor:
        check("a CTA still leads with niche action footage, not its own words",
              _anchor in q5[0], str(q5[:2]))

    print("[7] a plural audience still gets its pool")
    # Found while writing [2]: the pool is keyed "teenager"/"mom"/"student"
    # and parse_topic hands back "Teenagers"/"Busy Moms", so the plain dict
    # lookup returned nothing and the audience lead silently never ran for
    # exactly the topics it was built for.
    check("Teenagers resolves to a real pool", bool(_aud_t), str(_aud_t[:2]))
    check("Busy Moms resolves too",
          bool(vs._audience_visuals("busy moms")),
          str(vs._audience_visuals("busy moms")[:2]))
    check("College Students resolves",
          bool(vs._audience_visuals("college students")))
    check("an audience with no pool is empty, not a crash",
          vs._audience_visuals("") == []
          and vs._audience_visuals("shift workers") == [],
          str(vs._audience_visuals("shift workers")))

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("shot-first sourcing law holds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
