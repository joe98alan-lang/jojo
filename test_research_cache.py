"""Research-cache law: a cache written during an outage is not the last word.

Why this file exists (measured 2026-11-03): the GoDaddy topic was researched
while Gemini was banked, so tier 1 died and tier 2 (Wikipedia REST) filed two
encyclopedia facts about company SIZE into output/.topicfacts with a 7-day
shelf. Every run after it drafted from those two facts, parked on
action_floor five times, and never learned the search brain was back. The
cache made a three-hour outage permanent.

The second half of the same lesson, learned the hard way the same day: the
page lane used to run only when the encyclopedia had nothing to say, so a
topic with any wiki entry at all never got its vendor's own contact page
read -- and the draft invented a price and an SLA against receipts that
named neither. So the free lane now runs beside the others, and a brief that
never read the pages is not final even while every cloud brain is banked.

Sandboxed: CACHE_DIR points at scratch, all three lanes are faked (a test
that reaches the open web is a test that fails on someone else's flight
schedule), and the real .topicfacts folder must not gain probe files.
"""
import os
import pathlib
import sys
import tempfile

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
    _real_dir = _root / "output" / ".topicfacts"

    import script_ai as sa  # noqa: E402
    import research_engine as rs  # noqa: E402

    _scratch = pathlib.Path(tempfile.mkdtemp(prefix="research_cache_"))
    rs.CACHE_DIR = _scratch

    # What a page-read brief looks like when the lane read the page instead of
    # its own headline: each line names a number or a label on the screen, which
    # is what the script door asks for when it refuses.
    _RICH = [
        {"text": 'Click "Chat with us" in the help center and a Guide answers '
                 "in 2 minutes on weekdays.",
         "url": "https://www.godaddy.com/help/contact-us",
         "site": "godaddy.com", "kind": "web"},
        {"text": "The support line is open 24/7 at (480) 505-8877 for Pro "
                 "plan customers.",
         "url": "https://www.godaddy.com/help/contact-us",
         "site": "godaddy.com", "kind": "web"},
        {"text": 'Type "billing" in the search box, then pick the Refunds '
                 "article to read the 30-day policy.",
         "url": "https://www.godaddy.com/help/billing",
         "site": "godaddy.com", "kind": "web"},
        {"text": 'Every plan lists a "money-back guarantee" window of 30 days '
                 "on the pricing page.",
         "url": "https://www.godaddy.com/pricing",
         "site": "godaddy.com", "kind": "web"},
    ]
    _THIN = [{"text": "GoDaddy is a domain registrar that many small "
                      "businesses use for their first website.",
              "url": "https://www.godaddy.com", "site": "godaddy.com",
              "kind": "web"},
             {"text": "Welcome to the GoDaddy Help Center, where you can find "
                      "answers about your account.",
              "url": "https://www.godaddy.com/help", "site": "godaddy.com",
              "kind": "web"},
             {"text": "Our website offers many products for creators.",
              "url": "https://www.godaddy.com/products", "site": "godaddy.com",
              "kind": "web"}]

    print("\n[1] what counts as a final answer")
    # brain_spent is patched, never polled: live quota state belongs to
    # whatever the render in the next room is doing, and a guard that reads
    # it goes red for reasons that have nothing to do with the code.
    _orig_spent = sa.brain_spent
    sa.brain_spent = lambda b: False
    try:
        check("nothing cached is not final", rs._cache_is_final({}) is False)
        check("a search-tier brief is final (even a thin one)",
              rs._cache_is_final({"engine": "gemini-search",
                                  "facts": [{"text": "a"}]}))
        check("an encyclopedia-only brief is NOT final while the brain "
              "is free",
              rs._cache_is_final({"engine": "wikipedia",
                                  "facts": [{"text": "a"},
                                            {"text": "b"}]}) is False)
        check("an honest nothing from a dead tier is NOT final while free",
              rs._cache_is_final({"engine": "none", "facts": []}) is False)
        sa.brain_spent = lambda b: True
        check("a search-tier brief stays final while the brain is banked "
              "(no quota burned to learn the same silence)",
              rs._cache_is_final({"engine": "gemini-search",
                                  "facts": [{"text": "a"}]}))
        check("but a brief that never read the vendor's pages is NOT final "
              "even with every brain banked -- reading pages costs nothing",
              rs._cache_is_final({"engine": "wikipedia",
                                  "facts": [{"text": "a"}]}) is False)
        check("a brief whose pages were read richly is final at any quota "
              "state",
              rs._cache_is_final({"engine": "wikipedia+vendor-pages",
                                  "facts": _RICH}) is True)
        check("planted: a brief whose pages were read thin is re-read, not "
              "defended -- the shelf must not freeze an old reader's scraps",
              rs._cache_is_final({"engine": "wikipedia+vendor-pages",
                                  "facts": [{"text": "a"}]}) is False
              and rs._cache_is_final({"engine": "wikipedia+vendor-pages",
                                      "facts": _THIN}) is False,
              str([rs._web_score(f["text"]) for f in _THIN]))
        sa.brain_spent = lambda b: False
    finally:
        sa.brain_spent = _orig_spent

    print("\n[2] gather() re-asks a weak cache and merges the free lane")
    _calls = {"gemini": 0, "wiki": 0, "web": 0}

    def _fake_gemini(topic, niche="", budget=90.0):
        _calls["gemini"] += 1
        if sa.brain_spent("gemini"):
            return [], "banked for today"
        return ([{"text": "GoDaddy chat support answers in 2 minutes on "
                          "average.", "url": "https://www.godaddy.com/help",
                  "site": "godaddy.com", "kind": "web"}], "ok")

    def _fake_wiki(topic):
        _calls["wiki"] += 1
        return ([{"text": "GoDaddy is the fifth-largest web host.",
                  "url": "https://en.wikipedia.org/wiki/GoDaddy",
                  "site": "wikipedia.org", "kind": "wiki"}], "ok")

    def _fake_web(topic, budget=25.0, max_pages=3):
        _calls["web"] += 1
        return (list(_RICH), "ok")

    _g, _w, _v = rs._gemini_facts, rs._wiki_facts, rs._web_facts
    rs._gemini_facts, rs._wiki_facts, rs._web_facts = (
        _fake_gemini, _fake_wiki, _fake_web)
    _topic = "Cache Law Probe Topic"
    try:
        sa.brain_spent = lambda b: False
        # File a weak brief by hand, the way the outage did.
        rs.save(_topic, [{"text": "GoDaddy is the fifth-largest web host.",
                          "url": "https://x", "site": "wikipedia.org",
                          "kind": "wiki"}], "- fact", "wikipedia")
        _calls.update(gemini=0, wiki=0, web=0)
        _res = rs.gather(_topic, "Business")
        check("a cached wikipedia brief does not stop the search tier",
              _calls["gemini"] == 1, str(_calls))
        check("and the free page lane runs in the same breath",
              _calls["web"] == 1, str(_calls))
        check("the new brief carries the search answer AND the vendor's page",
              _res.get("engine") == "gemini-search+vendor-pages",
              str(_res.get("engine")))
        _urls = [str(f.get("url") or "") for f in (_res.get("facts") or [])]
        check("both lanes are on the shelf for the honesty gate",
              len(_urls) == 5 and _urls[0].endswith("/help")
              and _urls[1].endswith("/contact-us"), str(_urls))
        _many = [{"text": f"Search answer number {i} names the plan and its "
                          "usage limit.",
                  "url": f"https://www.godaddy.com/help/a{i}",
                  "site": "godaddy.com", "kind": "web"} for i in range(8)]
        rs._gemini_facts = lambda *a, **k: (list(_many), "ok")
        _res_w = rs.gather("Weave Law Topic", "Tech")
        rs._gemini_facts = _fake_gemini
        _win = rs.evidence_sources(_res_w)
        check("planted: a full search lane cannot push every page-read line "
              "out of the eight-line window",
              sum(1 for _s in _win if _s["url"].endswith("/contact-us")
                  or _s["url"].endswith("/pricing")) >= 2,
              str([s["url"] for s in _win]))
        check("the refreshed brief replaced the weak one on disk",
              rs.load_cached(_topic).get("engine")
              == "gemini-search+vendor-pages")

        _calls.update(gemini=0, wiki=0, web=0)
        _res2 = rs.gather(_topic, "Business")
        check("a cached brief that read the pages IS honored — zero calls",
              _calls["gemini"] == 0 and _calls["wiki"] == 0
              and _calls["web"] == 0, str(_calls))
        check("and it is marked cached", _res2.get("cached") is True,
              str(_res2.get("cached")))

        # Now the same topic with every cloud brain banked. Reading pages
        # needs no key, so the page lane still goes out.
        rs.save("Banked Probe Topic", [{"text": "x", "url": "y",
                                        "site": "wikipedia.org",
                                        "kind": "wiki"}], "- x", "wikipedia")
        sa.brain_spent = lambda b: True
        _calls.update(gemini=0, wiki=0, web=0)
        _res3 = rs.gather("Banked Probe Topic", "Business")
        check("the search tier is asked once and answers nothing while banked",
              _calls["gemini"] == 1 and "gemini-search+" not in str(
                  _res3.get("engine")), f"{_calls} engine={_res3.get('engine')}")
        check("but the free page lane still corrects the encyclopedia brief",
              _calls["web"] == 1 and "vendor-pages" in str(
                  _res3.get("engine")), str(_res3.get("engine")))

        sa.brain_spent = lambda b: False
        _calls.update(gemini=0, wiki=0, web=0)
    finally:
        sa.brain_spent = _orig_spent
        rs._gemini_facts, rs._wiki_facts, rs._web_facts = _g, _w, _v

    print("\n[3] the facts still reach the drafting prompt")
    _blk = rs.as_prompt_block({"facts": [{"text": "answers in 2 minutes",
                                          "url": "https://www.godaddy.com/help",
                                          "site": "godaddy.com"}]})
    check("a real fact appears in the prompt block", "2 minutes" in _blk)
    check("its source travels with it", "godaddy.com" in _blk, _blk[:200])
    check("no facts still means the no-numbers law",
          "NO numbers" in rs.as_prompt_block({"facts": []}))

    print("\n[4] the probes wrote only to scratch")
    # (A live render may legitimately refresh the real topic cache while this
    # runs, so the claim is about the probe topics, not every byte.)
    _probe_leaks = [p.name for p in
                    ((_real_dir.glob("*.json") if _real_dir.exists() else []))]
    _probe_leaks = [n for n in _probe_leaks
                    if "cache-law-probe" in n or "banked-probe" in n]
    check("no probe brief landed in the real .topicfacts", not _probe_leaks,
          str(_probe_leaks))
    _in_scratch = sorted(p.name for p in _scratch.glob("*.json"))
    check("both probe briefs landed in the scratch folder instead",
          len([n for n in _in_scratch if "probe" in n]) == 2,
          str(_in_scratch))

    # -----------------------------------------------------------------------
    # THE SANDBOX POINTER MOVES THE CACHE
    # CACHE_DIR was `BASE/output/.topicfacts` computed at import, so a suite
    # that never assigns it -- or a probe run under run_tests.py, which points
    # JOJO_STATE_DIR at a fresh temp folder for every child -- wrote its briefs
    # into the live channel's cache and gave them a 7-day shelf there. Measured
    # 2026-12-16: 108 rows in output/.topicfacts on the owner's machine. The
    # module constant stays an override seam (the suites above assign it), but
    # the location is now resolved per call from the same pointer director,
    # image_engine and studio_agents already honour.
    # -----------------------------------------------------------------------
    _env_held = os.environ.get("JOJO_STATE_DIR", "")
    _sbx = pathlib.Path(tempfile.mkdtemp(prefix="state_sbx_"))
    rs.CACHE_DIR = None
    os.environ["JOJO_STATE_DIR"] = str(_sbx)
    try:
        _live_before = len(list(_real_dir.glob("*.json"))) if _real_dir.exists() else 0
        rs.save("Sandbox Pointer Probe", ["a fact"], "a brief", "probe")
        check("PLANTED: an assigned CACHE_DIR is not the only way to move it",
              (str(rs._cache_dir())).replace("\\", "/").endswith(
                  f"{_sbx.name}/output/.topicfacts"), str(rs._cache_dir()))
        check("and the brief lands in the sandbox the runner asked for",
              any("sandbox-pointer-probe" in p.name
                  for p in (_sbx / "output" / ".topicfacts").glob("*.json")),
              str(sorted(p.name for p in
                         (_sbx / "output" / ".topicfacts").glob("*.json"))))
        _live_after = len(list(_real_dir.glob("*.json"))) if _real_dir.exists() else 0
        check("the live cache gains no row from a sandboxed suite",
              _live_after == _live_before, f"{_live_before} -> {_live_after}")
        rs.CACHE_DIR = _scratch
        check("an explicit CACHE_DIR still wins over the pointer",
              rs._cache_dir() == _scratch, str(rs._cache_dir()))
        os.environ.pop("JOJO_STATE_DIR", None)
        rs.CACHE_DIR = None
        check("with neither pointer nor override it is the machine's own folder",
              rs._cache_dir() == _root / "output" / ".topicfacts",
              str(rs._cache_dir()))
    finally:
        os.environ["JOJO_STATE_DIR"] = _env_held
        rs.CACHE_DIR = _scratch
        import shutil as _sh_sb
        _sh_sb.rmtree(_sbx, ignore_errors=True)

    # --- a bot-wall is not a missing source (measured 2026-12-17) -----------
    # The live ship shift parked all three attempts on an "evidence drought".
    # The topic did have citable pages: the two at the top of the result list
    # answered 403, the read window was six links wide, and everything that
    # actually answered the query sat at positions 7 to 12. Widen the window to
    # the candidate list and the same query returns 8 facts in ten seconds.
    _real_post, _real_get = rs._web_post, rs._web_get
    _links = [f"https://site{n}.com/how-to-guide/{n}" for n in range(1, 13)]

    class _Resp17:
        def __init__(self, code, text=""):
            self.status_code, self.text, self.headers = code, text, {}

    def _wall_post(url, data=None, timeout=None, **kw):
        return _Resp17(200, "".join(f'<a href="{u}">x</a>' for u in _links))

    _PAGE = ("<p>The dry fruits business began with two brothers, one stall and "
             "a tea cup of capital. A single stall of the dry fruits business "
             "costs about 15000 rupees a month. Every dry fruits business on the "
             "street keeps its tea cup stock covered with a cotton cloth, said "
             "the brothers, who start trading before six. Almonds, cashews and "
             "raisins are weighed into paper cones at the same dry fruits stall, "
             "and the tea cup counter takes about forty minutes to wipe down "
             "before the morning rush, which is when most of the business is "
             "actually done in a week of trading. They bought the first stock "
             "with a loan from a cooperative, then reinvested the profit of the "
             "dry fruits business into a second crate of dates and a weigh scale "
             "for the tea cup side of the counter, which doubled the brothers' "
             "footfall within months of the opening of the small business.</p>")

    def _wall_get(url, timeout=None, **kw):
        return _Resp17(200, _PAGE) if int(url.rsplit("/", 1)[1]) > 6 else _Resp17(403)

    rs._web_post, rs._web_get = _wall_post, _wall_get
    try:
        _wf, _ww = rs._web_facts(
            "two brothers start dry fruits business in tea cup",
            budget=40, max_pages=3)
        _wfrom = {int(str(_f.get("url", "")).rsplit("/", 1)[1]) for _f in _wf}
        check("the page lane reads past the sites that wall it off",
              len(_wf) > 0, f"{len(_wf)} facts (why: {str(_ww)[:60]})")
        check("PLANTED: every excerpt came from behind the six blocked links",
              bool(_wfrom) and min(_wfrom) > 6, sorted(_wfrom))
        check("a walled page is filed as a wall, not as the topic's own failure",
              "403" in str(_ww), str(_ww)[:70])
    finally:
        rs._web_post, rs._web_get = _real_post, _real_get

    if FAILS:
        print(f"\nRESEARCH CACHE LAW: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\nresearch cache: an outage snapshot cannot outlive the outage.")
    sys.exit(0)


if __name__ == "__main__":
    main()
