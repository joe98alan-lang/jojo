"""B27: a title that claims a life gets rewritten, not buried.

Measured 2026-11-06 at 14:34, on the fifth click of the afternoon. The
machine wrote out "I Tried 5 Side Hustles In 1 Year: $0 Start, 2 Nights a
Week" in full: seven teeth said yes, and the biography tooth said no because
the TITLE says the channel tried five side hustles, which it has not. The run
parked. No voice, no clips, no video -- and no repair attempt either, because
the repair rounds only force SCRIPT LINES. The title is chosen after they
finish and is never handed to them. So for every first-person title shape --
which is the shape this channel's own best videos use -- the answer was always
going to be the same park, forever.

The tooth is right. A channel that has not lived something must not say it
lived it, and that rule keeps its veto. What was missing is the same thing
every lying LINE gets: one honest rewrite and a second verdict. "I Tried 5
Side Hustles In 1 Year" and "5 Side Hustles In 1 Year" make the same promise
to the same viewer; only one of them is a lie about us.

Every check here is offline: no network, no audio, no render, no live files.

Run: python test_title_reframe.py
"""
import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
os.chdir(BASE)

fails = []
_skip_live = []
_n = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


try:
    import main
    from quality_gate import checks_first_person, honest_title, script_teeth

    print("== the reframe drops the claimant and keeps the claim ==")
    _TYPED = ("I Tried 5 Side Hustles In 1 Year: $0 Start, 2 Nights a Week")
    _h = honest_title(_TYPED)
    check("the real title that parked at 14:34 reframes",
          bool(_h), _h)
    check("and what is left is the same offer, with the number and the "
          "deadline and the money still in it",
          _h.startswith("5 Side Hustles") and "$0" in _h
          and "2 Nights" in _h, _h)
    check("with nothing claiming a life",
          checks_first_person([{"section": "title", "text": _h}])[0], _h)
    check("a money title hands its verb to the viewer instead of eating it",
          honest_title("How I Made $500 A Month Flipping Sofas")
          == "How To Make $500 A Month Flipping Sofas",
          honest_title("How I Made $500 A Month Flipping Sofas"))

    print("== a title that is already honest is not touched ==")
    for _t in ("5 Side Hustles You Can Start Tonight",
               "Is Lawn Mowing a Good Side Hustle?",
               "Thrift Store Furniture Flipping For Cash", ""):
        check(f"no rewrite offered for {_t[:38]!r}",
              honest_title(_t) == "", honest_title(_t))

    print("== the click this actually saves ==")
    _parked = sorted(Path("output/.parked").glob("*.json"))
    _victim = None
    for _p in _parked:
        try:
            _d = json.loads(_p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        _f = [str(x) for x in (_d.get("failed") or [])]
        _det = str((((_d.get("checks") or {}).get("lived_claim") or {})
                    .get("detail") or ""))
        if _f == ["lived_claim"] and "title" in _det:
            _victim = _d
            break
    if _victim is None:
        # Not a red: this assertion is about a click that really happened on
        # THIS machine. A fresh copy has no such park, so the honest report
        # is SKIP-live (house skip-severity law), never a failure a buyer
        # sees and never a pass that measured nothing. It no longer exits the
        # file: the veto checks below are machine-independent and used to be
        # lost along with it.
        _skip_live.append("no lived_claim/title park among "
                          f"{len(_parked)} parks on this copy")
        print("SKIP-live: " + _skip_live[-1] + " -- the reframe has no real "
              "victim to re-verify here. Reported, not passed.")
    if _victim:
        _tr0, _ = main.teeth_split([str(x) for x in
                                    (_victim.get("failed") or [])])
        check("so as it stands it is a truth fail, which means a veto",
              _tr0 == ["lived_claim"], _tr0)
        _scr = _victim.get("script") or []
        _attested = bool(_scr) and any("_storyboard" in (l or {})
                                       for l in _scr)
        if not _attested:
            # Measured 2026-12-15: 0 of the 23 parked scripts on this machine
            # carry `_storyboard`, and the newest park is 2026-11-20 -- every
            # one of them predates the evidence contract. Re-running the gate
            # on such a file fails `evidence` for the missing attestation,
            # which says nothing about the title either way. Saying "pass"
            # here would be the definition of a proxy pass, and saying "FAIL"
            # blames the product for a file that is simply too old to test.
            _skip_live.append(
                "newest lived_claim park predates the evidence contract "
                "(0/23 parked scripts carry _storyboard) -- an honest-title "
                "re-verify needs a post-contract park")
            print("SKIP-live: " + _skip_live[-1] + ". Reported, not passed.")
        else:
            _again = honest_title(str(_victim.get("title") or ""))
            _re = script_teeth(_victim.get("script") or [], "Finance",
                               str(_victim.get("topic") or ""), _again) or {}
            _tr1, _ = main.teeth_split([str(x) for x in
                                        (_re.get("failed") or [])])
            check("re-verified with the honest title it has no truth fail left",
                  bool(_re.get("checks")) and not _tr1, _tr1)
            check("and that re-check is a real verdict, not an empty dict "
                  "dressed up as a pass",
                  _re.get("checks") is not None
                  and len(_re.get("checks") or {}) >= 5,
                  len(_re.get("checks") or {}))

    print("== the veto itself is still a veto ==")
    _src = Path("main.py").read_text(encoding="utf-8")
    # The anchor moved when the veto gained a `not _review_bound` guard and
    # wrapped onto three lines; searching for the old single line `if (_truth ==
    # [...` made this file crash with ValueError while the veto it exists to
    # protect was intact and STRICTER. Anchor on the condition itself and reach
    # back far enough to hold the `if (` that opens it.
    _i = _src.index('_truth == ["lived_claim"]')
    # Bounded by the block's own end, not a character count: a window wide enough
    # to swallow the code after the reframe would let a check pass on text that
    # the veto never touches.
    _j = _src.index("_fatal_title = _fatal_title_check(", _i)
    _blk = _src[_i - 120:_j]
    check("the reframe only runs when lived_claim is the ONLY truth fail",
          '_truth == ["lived_claim"]' in _blk and "if (" in _blk, "")
    check("and only when the tooth named the title, not a spoken line",
          '"title" in str(' in _blk, "")
    check("the re-run verdict must carry its checks, so a gate that failed "
          "to run cannot clear a truth fail",
          "_re.get(\"checks\") and not _rt" in _blk, "")
    check("if the honest title still fails, the run still parks",
          "the original stands and the run parks" in _blk, "")
    check("and the swap is said out loud, with both titles",
          "reframed to what the pages say" in _blk, "")
    # Measured 2026-12-15, and this is the one that mattered. The evidence tooth
    # refuses ANY title that differs from the storyboard a human signed, and this
    # block only runs when the honest title differs -- so before the fix the
    # reframe could not fire on a single run, and the log accused the new title
    # of lying when the only thing missing was a signature.
    _rs = Path("research_engine.py").read_text(encoding="utf-8")
    check("planted: the evidence tooth really does refuse an unsigned title",
          'if title is not None and title != plan["metadata"]["title"]' in _rs,
          "this is why the old reframe was dead code")
    check("so an attestation gap is now named as one, not as a lie",
          "changed after review" in _blk and "_reattest" in _blk, "")
    check("and the honest title is re-measured with the signature out of it",
          '_pre_teeth(script, niche, topic, "")' in _blk, "")
    check("planted: a reframe still cannot buy its way past a real lie",
          "needs_reattest" in _blk and _blk.count(
              "the original stands and the run") >= 1
          and "_rn.get(\"checks\") and not _rn_truth" in _blk,
          "an empty verdict cannot clear the fail either")
    check("and the park it writes says which door to knock on",
          "approve" in _blk or "attest" in _blk, "")
    check("lived_claim is still in SCRIPT_TRUTH_TEETH -- the tooth was not "
          "demoted to buy clicks",
          "lived_claim" in main.SCRIPT_TRUTH_TEETH, main.SCRIPT_TRUTH_TEETH)
    check("the reframe is not allowed to invent: a rewritten money title "
          "cannot carry a figure the typed one did not have",
          "$3000" not in honest_title("How I Made $500 A Month").replace(
              ",", ""), honest_title("How I Made $500 A Month"))
    _after = honest_title(_TYPED).lower().split()
    _added = [w for w in _after if w not in _TYPED.lower().split()]
    check("word for word, nothing new entered the title",
          not _added, _added)
except Exception as _e:
    import traceback
    traceback.print_exc()
    fails.append(f"harness broke: {_e}")

print(f"\nPASS {_n[0] - len(fails)} | SKIP {len(_skip_live)} | FAIL {len(fails)}")
if _skip_live:
    print("SKIPPED (could not run here, so not counted as a pass):")
    for s in _skip_live:
        print("  -", s)
if fails:
    print("FAILURES:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("OK   a title can lie, and now it gets the one rewrite a line always got")
