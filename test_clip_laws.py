"""A cut is only a Short if it works alone. These plants prove the laws bite.

Why this exists: measured 2026-12-17, the clip lane has one export in its history
(2026-12-06) and the headless machine has never called it. The lane could rank
what was interesting and could not tell whether the span survived with nothing in
front of it. The Arabic football source sitting in output/clips/projects right now
(c45afb..., 483s, 85 lines) has almost no sentence-final punctuation, which means
every cut boundary this machine ever placed on it was a guess. These checks pin the
three edge laws, the weakest-link hook verdict, the window, and non-overlap.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILS = []


def check(name, ok, detail=""):
    print(f"  [{'ok' if ok else 'FAIL'}] {name}"
          + (f" -- {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


def rows(*lines, step=0.6):
    """Timed transcript rows: (speech, start, end) built from a readable list."""
    out, t = [], 0.0
    for sp in lines:
        d = 3.2 if len(str(sp).split()) > 6 else 1.6
        out.append({"line": len(out), "start": round(t, 2),
                    "end": round(t + d, 2), "speech": sp})
        t += d + step
    return out


def main():
    import clip_laws as L

    print("--- OPEN: a cut cannot start on half a thought ---")
    r = rows("And then the engine just died on the motorway.",
             "The bill came to four thousand dollars.")
    sc = L.score_span(r, 0, 1, 40)
    check("opening on 'and' is refused outright",
          sc["open"] == 0.0 and sc["ok"] is False, sc["why"])
    r2 = rows("The turbo failed at 90 km/h.", "And then the whole truck caught fire.")
    sc2 = L.score_span(r2, 1, 1, 30)
    check("the same words mid-stream are still an illegal opener",
          sc2["open"] == 0.0, sc2["why"])
    r3 = rows("Most drivers never check this hose.",
              "The pump costs nine dollars and takes four minutes to swap.")
    sc3 = L.score_span(r3, 1, 1, 30)
    check("a line after a real breath is allowed to open the clip",
          sc3["open"] == 1.0, sc3["open_why"])
    # A pronoun opener is charged, not refused: "It costs nine dollars" is a whole
    # sentence whose referent the viewer must supply, and banning every one of them
    # would kill the best hooks this channel owns.
    an = rows("Most drivers never check this hose.",
              "It costs nine dollars and takes four minutes to swap.")
    sc_an = L.score_span(an, 1, 1, 30)
    check("a pointer opener is marked and docked, never silently passed",
          0.0 < sc_an["open"] < 1.0 and "pointer" in sc_an["open_why"],
          sc_an["open_why"])
    check("and naming the thing outright still scores the full open",
          sc3["open"] > sc_an["open"])
    ar = rows("والسبب أن الضغط يرتفع داخل الخزان")
    check("Arabic glues 'and' to the next word, and that is still a dangling open",
          L.dangling_open(ar[0]["speech"]) != "", ar[0]["speech"])
    check("a bare Arabic 'لكن' opener is caught too",
          L.dangling_open("لكن هذا لا يحدث") == "لكن")
    check("an ordinary Arabic opening is not",
          L.dangling_open("ثلاثة أشياء تقتل محرك سيارتك") == "")
    # The first line of a clip that begins inside a sentence has no breath and no
    # completed predecessor: 0.45, visible in the reason, never a silent pass.
    r4 = rows("so the pump keeps", "feeding the line until it bursts.")
    tight = [{"line": 0, "start": 0.0, "end": 2.0, "speech": "the pump keeps"},
             {"line": 1, "start": 2.05, "end": 4.0, "speech": "feeding the line"}]
    sc4 = L.score_span(tight, 1, 1, 10)
    check("starting 0.05s into an unfinished line is penalised, not banned",
          0.0 < sc4["open"] < 1.0, sc4["open_why"])

    print("--- CLOSE: the debt gets paid at a breath ---")
    good = [{"line": 0, "start": 0.0, "end": 3.0, "speech": "Nine dollars."}]
    check("sentence-final punctuation closes at full credit",
          L.score_span(good, 0, 0, 60)["close"] == 1.0)
    held = [{"line": 0, "start": 0.0, "end": 3.0, "speech": "and it keeps going"}]
    check("an unpunctuated line that holds a breath is half credit",
          L.score_span(held, 0, 0, 60)["close"] == 0.5)
    cut = [{"line": 0, "start": 0.0, "end": 3.0, "speech": "and it keeps"},
           {"line": 1, "start": 3.05, "end": 6.0, "speech": "going all night."}]
    check("cut off mid-sentence with no breath, the clip is refused",
          L.score_span(cut, 0, 0, 60)["close"] == 0.0
          and L.score_span(cut, 0, 0, 60)["ok"] is False)
    q = [{"line": 0, "start": 0.0, "end": 3.0, "speech": "هل جربت هذا من قبل؟"}]
    check("an Arabic question mark is a real ending",
          L.score_span(q, 0, 0, 60)["close"] == 1.0, str(q))
    quoted = [{"line": 0, "start": 0.0, "end": 3.0, "speech": 'he said "stop".'}]
    check("punctuation inside quotes still ends the line",
          L.sentence_end(quoted[0]["speech"]))

    print("--- HOOK: the weakest property decides, not the average ---")
    balanced = "I tried five side hustles for 30 days so you don't have to."
    dead = "I tried side hustles for days so you don't have to do it and it was fun."
    vb, pb = L.hook_score(balanced)[0], L.hook_props(balanced)
    vd, pd = L.hook_score(dead)[0], L.hook_props(dead)
    check("a number carries specificity the prose line lacks",
          pb["specificity"] > pd["specificity"], f"{pb} vs {pd}")
    check("a hook that answers itself loses curiosity",
          L.hook_props("Why the turbo failed because of pressure")["curiosity"]
          < L.hook_props("Why the turbo fails at 90 km/h")["curiosity"])
    # Length is a property a hook can fail on its own: the same claim cut short
    # must out-score the same claim told slowly, and the reason must name it.
    short = "I paid for 2 hours of work that took 30 minutes."
    long_hook = (short + " and then the manager came out and said it was policy "
                 "and you just stand there in the waiting room with the receipt "
                 "in your hand while other people watch you be angry about it")
    v_s = L.hook_score(short)[0]
    v_l, p_l, weak_l = L.hook_score(long_hook)
    mean_l = sum(p_l.values()) / len(p_l)
    check("the verdict is the mean pulled down by its worst property",
          v_l == round(0.6 * mean_l + 0.4 * min(p_l.values())),
          f"{v_l} vs mean {mean_l:.1f}")
    check("a rambling first line scores below the same line cut short",
          v_l < v_s, f"{v_l} vs {v_s}")
    check("and the property that sank it is named, so the fix is obvious",
          weak_l in p_l and p_l[weak_l] == min(p_l.values()),
          f"{weak_l}={p_l.get(weak_l)}")
    check("40 words of hook is worth almost nothing", p_l["brevity"] <= 12,
          str(p_l))
    check("a hook with no words scores nothing, not a crash",
          L.hook_score("")[0] == 0)
    check("STRONG / WORKABLE / WEAK bands are ordered",
          L.grade(80) == "STRONG" and L.grade(60) == "WORKABLE"
          and L.grade(20) == "WEAK")

    print("--- the window: a beat that fits the format ---")
    r5 = rows(*[f"Line {i} explains a thing about engines." for i in range(40)],
              step=0.4)
    picks = L.pick(r5, float(r5[-1]["end"]), keep=4)
    check("every pick fits 20-55s",
          all(L.SPAN_MIN <= p["seconds"] <= L.SPAN_MAX for p in picks),
          str([p["seconds"] for p in picks]))
    check("no two picks cover the same moment",
          all(not L.overlaps(a, b) for i, a in enumerate(picks)
              for b in picks[i + 1:]), f"{len(picks)} picks")
    check("picks come back best-first",
          [p["total"] for p in picks] == sorted(
              [p["total"] for p in picks], reverse=True))
    check("the number of picks is capped", len(picks) <= 4)
    tiny = rows("It broke.")
    check("a source with no 20s of speech yields no clip instead of a bad one",
          L.pick(tiny, float(tiny[-1]["end"])) == [])
    long_span = [{"line": i, "start": i * 12.0, "end": i * 12.0 + 11.0,
                  "speech": f"Point {i} of the long argument about taxes."}
                 for i in range(8)]
    flagged = L.score_span(long_span, 0, 5, 100.0)
    check("over 60s of borrowed picture is named as Content ID exposure",
          any("Content ID" in f for f in flagged["flags"]), str(flagged["flags"]))

    print("--- auto-captions: a guessed boundary is declared, not hidden ---")
    machine = [{"line": i, "start": i * 4.0, "end": i * 4.0 + 3.4,
                "speech": f"and then we see the thing happening here ok"}
               for i in range(30)]
    human = [{"line": i, "start": i * 4.0, "end": i * 4.0 + 3.4,
              "speech": f"And then we see the thing. It happens here."}
             for i in range(30)]
    check("an unpunctuated machine track is detected", L.unpunctuated(machine))
    check("a punctuated track is not falsely accused", not L.unpunctuated(human))
    m_picks = L.pick(machine, 130.0, keep=2)
    check("and every pick from it carries the guess flag",
          m_picks and all(any("guess" in f for f in p["flags"])
                          for p in m_picks), str(m_picks[:1])[:150])
    check("empty rows are empty, not an error",
          L.pick([], 0) == [] and L.unpunctuated([]) is False)

    print("--- law_block: only a transcript this machine can trust ---")
    proj = {"duration": 10.0, "transcript": {"segments": [
        {"start": 0.0, "end": 2.0, "text": "First."},
        {"start": 4.0, "end": 20.0, "text": "Past the runtime."},
        {"start": "nope", "end": 6.0, "text": "Not a number."},
        {"start": 6.0, "end": 8.0}]}}
    rr, dd = L.law_block(proj)
    check("out-of-range and unreadable segments are dropped",
          [x["speech"] for x in rr] == ["First."], str(rr))
    check("the line numbers still point at the real transcript index",
          rr[0]["line"] == 0)
    check("duration comes back as a number", dd == 10.0)

    print("--- study(): the shape the dossier stores ---")
    st = L.study(human, 120.0, keep=2)
    need = {"start", "end", "seconds", "total", "grade", "hook", "open",
            "close", "spoken_open", "flags", "why"}
    check("every recorded window carries its reason",
          st and need <= set(st[0]), json.dumps(st[:1])[:160])
    check("study output survives JSON, because it goes in a sidecar",
          isinstance(json.dumps(st), str))
    check("a wordless source teaches nothing instead of inventing a lesson",
          L.study([], 30.0) == [])

    print("--- the live Arabic source this machine actually has ---")
    fp = os.path.join("output", "clips", "projects",
                      "c45afb6473669d21ef1b9b8ae74baf36057184b501d9cf3996b46aa12aa41d90.json")
    if os.path.exists(fp):
        proj = json.load(open(fp, encoding="utf-8"))
        rr, dd = L.law_block(proj)
        check("the real 483s source is unreadable punctuation, and says so",
              L.unpunctuated(rr), f"{len(rr)} lines, {dd:.0f}s")
        st = L.study(rr, dd, keep=3)
        check("so any cut offered from it is flagged as a guess",
              st and all(any("guess" in f for f in s["flags"]) for s in st),
              str([s["seconds"] for s in st]))
    else:
        print("  [skip] no clip project on this machine")

    # --- a study record is a restriction, not a per-topic permission ---------
    # Measured 2026-12-17 on the live ship shift: the diet-shelf row had already
    # been watched for a different topic. The notes differed by one phrase, so
    # resolve_rights saw a conflict, the unattended run reported "could not open
    # the source", and it shipped from articles with no watched source -- for a
    # file already sitting on disk.
    import clip_engine as CE17

    class _Ctx17:
        def __init__(self):
            self.lines = []

        def status(self, message, *a, **k):
            self.lines.append(str(message))

    def _study_note(topic):
        return (f"Reference study of https://x.test/v for topic '{topic}'. "
                "No frame, clip or sentence of this source is published.")

    _c17 = _Ctx17()
    _p17 = {"rights": {"basis": CE17.STUDY_BASIS, "note": _study_note("old core")}}
    try:
        CE17.resolve_rights(_p17, {"basis": CE17.STUDY_BASIS,
                                   "note": _study_note("new core")}, {}, _c17)
        check("watching a studied source again for another topic is not a conflict",
              True, "resolve_rights returned")
    except CE17.ClipError as _e17:
        check("watching a studied source again for another topic is not a conflict",
              False, str(_e17)[:90])
    check("the saved study record is kept, never rewritten",
          _p17["rights"]["note"] == _study_note("old core"),
          _p17["rights"]["note"][:60])
    check("and the run is told which record it is standing on",
          any("study record" in _l for _l in _c17.lines), str(_c17.lines)[:90])

    _c18 = _Ctx17()
    try:
        CE17.resolve_rights({"rights": {"basis": "owned", "note": "mine"}},
                            {"basis": "licensed", "note": "mine"}, {}, _c18)
        check("PLANTED: a real basis change still asks the owner", False,
              "it passed silently")
    except CE17.ClipError as _e18:
        check("PLANTED: a real basis change still asks the owner",
              CE17.RIGHTS_CONFLICT in str(_e18), str(_e18)[:70])

    _c19 = _Ctx17()
    try:
        CE17.resolve_rights({"rights": {"basis": "licensed", "note": "licence A"}},
                            {"basis": "licensed", "note": "licence B"}, {}, _c19)
        check("PLANTED: the exemption never spreads to a publishable basis", False,
              "a licence note change passed without asking")
    except CE17.ClipError as _e19:
        check("PLANTED: the exemption never spreads to a publishable basis",
              CE17.RIGHTS_CONFLICT in str(_e19), str(_e19)[:70])

    print()
    print("FAILURES: none — a cut that cannot stand alone never ships"
          if not FAILS else "FAILURES: " + ", ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
