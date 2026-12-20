"""Reading a draft the model actually sent, without loosening the evidence seal.

Why this exists: at 00:51 on 2026-12-17 the machine watched its source, wrote a
topic a person would read, and then shipped nothing. groq returned all seven
sections of "why mechanics are leaving the business" and typed
`}},"{"section":` where `},{` was meant, and `items"},"},"{"section":` where
`items"}},{"section":` was meant. The strict door died at char 604, three
attempts burned on the same slip, and the shift then filed "no writer lane is
open -- first lane opens in 60m" and stopped, on a lane that had just answered.

Two separate lies were in that log. A punctuation slip was treated as a missing
claim, and an open lane was reported as a closed door. These checks pin both: the
rescue may delete punctuation that cannot carry a claim, must refuse anything
that could, and may never call an answered lane an outage.

Added the same night, from the banked bytes: a third family (two members with no
comma between them), a slip budget so a format collapse is still refused, and a
forensics law -- the writers saved `_raw[:4000]` while the failures landed at
char 4258, so the evidence for the fix was exactly the part that was thrown away.
"""
import inspect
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


def _refuses(fn, text):
    try:
        fn(text)
        return False, "parsed"
    except Exception as e:  # noqa: BLE001
        return True, f"{type(e).__name__}"


def main():
    import script_ai as sa
    src = inspect.getsource(sa)

    print("--- the two slip families, from tonight's bytes ---")
    a = '{"lines":[{"section":"hook","text":"Shows the flat rate ' \
        'undermining income"},"{"section":"method","text":"Low wages are a ' \
        'primary driver"}]}'
    got = sa._draft_json(a)
    check("a stray quote before an item is read, not refused",
          [l["text"] for l in got["lines"]]
          == ["Shows the flat rate undermining income",
              "Low wages are a primary driver"], str(got)[:70])
    check("...and it never touches the claim text",
          all(l["text"] in a for l in got["lines"]))

    b = '{"lines":[{"section":"step","text":"x","demo":{"o":"Shows high ' \
        'cost items"},"},"{"section":"proof","text":"y","demo":{"o":"two"}}]}'
    got = sa._draft_json(b)
    check("two closers split by a stray comma are rejoined",
          [l["section"] for l in got["lines"]] == ["step", "proof"], str(b)[:0])
    check("...with the nested evidence object intact",
          got["lines"][0]["demo"]["o"] == "Shows high cost items"
          and got["lines"][1]["demo"]["o"] == "two")

    print("--- the third family: two members with no seam at all ---")
    # Measured 2026-12-17 on output/.ai_fail_groq_1797395372.txt: the model
    # closed one line object and opened the next on a new line with no comma,
    # so json stopped at "line 3 column 1" and a complete 8-line draft died.
    c = ('{"lines":[{"section":"hook","text":"a"},\n'
         '{"section":"proof","text":"b"}]}')
    got = sa._draft_json(c)
    check("a missing member comma is stitched",
          [l["text"] for l in got["lines"]] == ["a", "b"], str(got)[:70])
    check("...and the words were not rewritten",
          all(l["text"] in c for l in got["lines"]))
    crowd = '{"lines":[' + ",".join(
        '"{"section":"s%d","text":"t%d"}' % (i, i) for i in range(30)) + ']}'
    ok, detail = _refuses(sa._draft_json, crowd)
    check(f"more than SLIP_BUDGET={sa.SLIP_BUDGET} slips is a format collapse, "
          "not a draft", ok, detail)
    prose = '{"lines":[{"section":"step","text":"the shop says }, { not oil ' \
            'change","n":{"a":"x"},"b":1}]}'
    got = sa._draft_json(prose)
    check("braces that live inside narration are never seams",
          got["lines"][0]["text"].endswith("not oil change")
          and got["lines"][0]["b"] == 1, str(got)[:90])

    print("--- the forensics have to survive their own writer ---")
    # Measured 2026-12-17: both writers saved `_raw[:4000]`, and the shifts that
    # parked were failing at char 4258 -- so every banked file ended mid-string
    # and the diagnosis read "unterminated string", which was a defect of the
    # SAVE, not of the model. The evidence was the part that survived.
    _big = '{"lines":[{"section":"hook","text":"' + ("z" * 5000) + '"}]}'
    _p = sa.bank_draft_failure("fixture", _big,
                               "Expecting ',' delimiter: line 1 column 4259")
    _saved = open(_p, encoding="utf-8").read() if _p else ""
    check("the whole answer is banked, not its first 4000 bytes",
          _saved.count("z") == 5000, f"{len(_saved)} saved")
    check("and the file says what the reader threw",
          "column 4259" in _saved.splitlines()[0], _saved.splitlines()[:1])
    check("an empty answer banks nothing",
          sa.bank_draft_failure("fixture", "   ", "empty") == "")
    for _f in (_p,):
        try:
            os.remove(_f)
        except Exception:  # noqa: BLE001
            pass

    print("--- what the rescue may not do ---")
    for text, why in (
            ("{'lines':[{'section':'a'}]}", "single quotes"),
            ('{"lines":[{"section":"a","text":"one"', "a truncated answer"),
            ("I cannot draft this without more excerpts.", "prose"),
            ('{"lines":[{"section":"a"}', "an unclosed object"),
            ('{"lines":undefined}', "a bare word as a value"),
    ):
        ok, detail = _refuses(sa._draft_json, text)
        check(f"{why} is still refused, not guessed", ok, detail)
    check("the strict door stays strict: _parse_json rejects what the draft "
          "door reads", _refuses(sa._parse_json, a)[0], "family A bytes")

    messy = '{"lines":[' + ",".join(
        '"{"section":"s%d","text":"t%d"}' % (i, i) for i in range(30)) + ']}'
    ok, detail = _refuses(sa._draft_json, messy)
    check("thirty stray quotes is a broken answer, not a slip", ok, detail)

    print("--- punctuation that carries meaning is never a candidate ---")
    keep = '{"lines":[{"section":"hook","text":"One, two, three — then ' \
           'stop","kw":[],"empty":"","json":"he said \\"{go}\\" ok"}],' \
           '"title":"Still here"}'
    got = sa._draft_json(keep)
    line = got["lines"][0]
    check("a comma inside narration survives",
          line["text"] == "One, two, three — then stop", line["text"])
    check("an empty string stays empty", line["empty"] == "")
    check("an escaped brace inside a value survives",
          line["json"] == 'he said "{go}" ok', line["json"])
    check("an empty list stays a list", line["kw"] == [])
    check("nothing after the array is lost", got["title"] == "Still here")

    print("--- counters, so a rescue is visible and not silent ---")
    before = sa.draft_salvage()
    sa._draft_json(a)
    after = sa.draft_salvage()
    check("a rescue is counted", after["drafts"] == before["drafts"] + 1
          and after["edits"] > before["edits"], f"{before} -> {after}")
    check("the counter never raises and never returns None",
          isinstance(sa.draft_salvage().get("edits"), int))

    print("--- the doors are wired where the drafts are read ---")
    check("every draft lane reads through the draft door",
          src.count("_validate(_draft_json(") >= 4,
          f'{src.count("_validate(_draft_json(")} call sites')
    check("no draft ever reads through the tolerant critic door",
          "_validate(_critic_json(" not in src)
    check("the critic door keeps its own scope",
          "data = json.loads(\"\".join(out))" in src
          and "_parse_json(raw)" in src)
    check("the evidence seal is still applied after the door",
          "_validate(_draft_json(_raw))" in src
          and 'raise ValueError("evidence gap:' in src)

    print("--- an answered lane is not a closed door ---")
    real = {k: getattr(sa, k) for k in
            ("api_key", "lane_spent", "lane_is_down", "brain_rest",
             "_ollama_down", "_ollama_best")}
    saved = dict(sa._OUTAGE.get("state") or {})
    try:
        sa.api_key = lambda: "k"
        sa.brain_rest = lambda _n: 0
        sa.lane_spent = lambda _n: False
        sa.lane_is_down = lambda _n: False
        sa._ollama_down = lambda: False
        sa._ollama_best = lambda: "qwen"
        sa._note_outage("Expecting ',' delimiter: line 1 column 605")
        st = sa.writer_outage()
        check("a lane that answered is not filed as an outage",
              st.get("all_down") is False, str(st.get("lanes")))
        check("...and the reason says the fault is ours",
              str(st.get("why", "")).startswith("answered-unreadable"),
              str(st.get("why"))[:60])
        # Honesty about the door is not permission to lose the clock: the ship
        # shift still has to know when the resting lane reopens (recovery spine).
        check("the defeated ladder still names a positive wait",
              isinstance(st.get("again_in_s"), int)
              and st["again_in_s"] >= sa.OUTAGE_FLOOR_SEC,
              str(st.get("again_in_s")))
        check("the shift keeps the lane names it could re-ask",
              set(st.get("lanes") or {}) == {"gemini", "groq", "ollama"})

        sa.api_key = lambda: ""
        sa.lane_is_down = lambda _n: True
        sa.brain_rest = lambda n: 0 if n == "gemini" else 900
        sa._ollama_down = lambda: True
        sa._ollama_best = lambda: ""
        sa._note_outage("no brains responded")
        st = sa.writer_outage()
        check("a genuinely dark floor still stops the shift",
              st.get("all_down") is True and int(st.get("again_in_s") or 0) > 0,
              str(st.get("lanes"))[:80])
    finally:
        for k, v in real.items():
            setattr(sa, k, v)
        sa._OUTAGE["state"] = saved

    print("--- closers in the wrong order ---")
    # Measured 2026-12-17, output/.ai_fail_groq_1797530582.txt: the "Hello around
    # the world" draft was eight complete lines -- hook, proof, four steps,
    # method, cta -- and the model closed its envelope `}]}]` where the shape
    # needs `}}]}`. Three brackets in the wrong order cost the whole film: the
    # strict reader died at char 4319, the shift parked with no script, and the
    # banked bytes proved nothing was truncated (`# bytes: 4322 of 4322`).
    _GOOD = {"lines": [{"section": "hook", "text": "Hello around the world"},
                       {"section": "cta", "text": "Follow for more",
                        "demo": {"action": "Hover over follow button"}}]}
    _txt = json.dumps(_GOOD, separators=(",", ":"))
    _swapped = _txt[:-4] + "}]}]"
    check("planted: closers out of order are read, not thrown away",
          sa._draft_json(_swapped) == _GOOD,
          f"{_swapped[-12:]} -> {str(sa._draft_json(_swapped))[:60]}")
    check("and the rescue says how many brackets it moved",
          sa._rebalance_brackets(_swapped)[1] == 3,
          str(sa._rebalance_brackets(_swapped)[1]))
    check("a draft that is already sealed is not touched at all",
          sa._rebalance_brackets(_txt) == (_txt, 0), _txt[-12:])
    # The seal is the point, so plant the two ways a swap could lie: bytes cut
    # inside a sentence, and an answer that was never JSON.
    _cut = _txt[:len(_txt) // 2]
    try:
        sa._draft_json(_cut)
        _cutread = True
    except Exception:  # noqa: BLE001
        _cutread = False
    check("PLANTED: a draft cut off mid-sentence is still refused",
          _cutread is False, "rescue invented an ending")
    try:
        sa._draft_json("I cannot help with that.")
        _prose = True
    except Exception:  # noqa: BLE001
        _prose = False
    check("PLANTED: prose with no envelope is still refused",
          _prose is False, "rescue read prose as a script")
    _words = sa._walk_strings(sa._draft_json(_swapped))
    check("no word in the rescued draft is a word the model did not send",
          all((str(w) in _swapped) for w in _words), str(list(_words))[:80])

    print("--- live bytes, when this machine has them ---")
    fp = None
    try:
        cands = sorted(
            (os.path.join("output", f) for f in os.listdir("output")
             if f.startswith(".ai_fail_groq_")),
            key=os.path.getmtime)
        fp = cands[-1] if cands else None
    except Exception:  # noqa: BLE001
        fp = None
    if fp:
        raw = open(fp, encoding="utf-8", errors="replace").read()
        # `bank_draft_failure` prefixes the payload with two comment lines naming
        # the verdict and the byte count, so the draft is everything after them.
        # This used to cut the file at its LAST `"}}` and re-close it by hand,
        # which on tonight's capture deleted 333 bytes of a complete eight-line
        # draft and then reported the door as blind. Measured 2026-12-17 on the
        # real bytes: one punctuation repair, eight lines, every text verbatim.
        body = raw
        while body.lstrip().startswith(("# reader:", "# bytes:")):
            body = body.lstrip().split("\n", 1)[-1]
        if '"lines"' in body:
            try:
                got = sa._draft_json(body)
                lines = got.get("lines") or []
                check("tonight's captured draft is readable by this door",
                      bool(lines)
                      and all((l.get("text") or "") in raw for l in lines),
                      f"{len(lines)} lines from {os.path.basename(fp)}")
            except Exception as e:  # noqa: BLE001
                check("tonight's captured draft is readable by this door",
                      False, f"{type(e).__name__}: {str(e)[:60]}")
        else:
            print("  [skip] newest capture holds no draft body")
    else:
        print("  [skip] no .ai_fail capture on this machine")

    print("\nFAILURES:", len(FAILS))
    for f in FAILS:
        print("   -", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
