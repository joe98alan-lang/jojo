"""The local critic lane: the brain on this laptop judges the draft.

Why this exists: on 2026-11-03 an Arabic run spent 1746 of its 1823
seconds asleep in vendor rate-limit windows and still PARKED, because
the script critic only knew two clouds (Groq, then Gemini). When both
were capped, `audit_script` returned {} -- "critic unreachable" -- and
the gate judged an unjudged draft on the numeric floor. A local model
has no window to wait out. These checks prove the lane answers the JSON
contract, refuses a partial one, and stays out of the way when no brain
is installed.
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


def main():
    import requests  # noqa: F401  (so the fake can be swapped and restored)
    import script_ai as sa
    # An explicit OLLAMA_MODEL short-circuits the ranking under test.
    os.environ.pop("OLLAMA_MODEL", None)

    print("--- no brain installed: cost nothing ---")
    sa._OLLAMA_OFF["down"] = False
    real_pf = sa._ollama_preflight
    sa._ollama_preflight = lambda: False
    posts = []
    try:
        check("nothing to ask about", sa._local_critic_ready() is False)
        check("and the critic does not dial",
              sa._ollama_critic("judge this", 8) == {})
    finally:
        sa._ollama_preflight = real_pf
        sa._OLLAMA_OFF["down"] = False

    print("--- the brain answers ---")
    good = {"scores": [4, 2, 5, 3, 4, 1, 4, 3],
            "fixes": {"1": {"text": "Open the ticket form and hit submit.",
                            "visual": "a support ticket form"}},
            "visuals": {}}
    replies = []

    class Resp:
        def __init__(self, payload, status=200):
            self.status_code = status
            self._p = payload
            self.text = ""

        def json(self):
            return self._p

    def fake_post(url, json=None, timeout=None, **kw):
        posts.append((url, json, timeout))
        return Resp(replies.pop(0))

    class FakeReq:
        @staticmethod
        def post(url, **kw):
            return fake_post(url, **kw)

        @staticmethod
        def get(url, **kw):
            return Resp({"models": [{"name": "qwen3:4b", "size": 2_500_000_000}]})

    real_requests = sys.modules.get("requests")
    sys.modules["requests"] = FakeReq
    sa._ollama_preflight = lambda: True
    sa._OLLAMA_OFF["down"] = False
    try:
        replies = [{"message": {"content": json.dumps(good)}}]
        out = sa._ollama_critic("judge these 8 lines", 8)
        check("scores come back whole", out.get("scores") == good["scores"],
              str(out.get("scores")))
        check("asked the local port", posts
              and posts[-1][0].endswith("/api/chat"))
        check("with a real timeout, not forever",
              isinstance(posts[-1][2], int) and posts[-1][2] > 30)
        # Measured 2026-11-06, minutes after qwen3:4b landed: the first real
        # ask took 187 s and answered "no usable scores (got 0 of 5)". The
        # model had written 1075 tokens of hidden reasoning into a "thinking"
        # field and left "content" empty -- the exact field every local lane
        # reads. A storm-proof lane that answers in a field nobody reads is
        # not storm-proof, so the body must say think=false.
        _b = posts[-1][1]
        check("a thinking model is told to answer in content",
              _b.get("think") is False, str(_b.get("think")))
        # Words lose to a small model: the same prompt asked for 8 scores and
        # the local brain answered 7 (measured 2026-11-06), which the partial
        # rule then refused. A schema cannot be miscounted.
        _sc = ((_b.get("format") or {}).get("properties") or {}).get("scores") or {}
        check("the score list is forced by schema, not by asking",
              _sc.get("minItems") == 8 and _sc.get("maxItems") == 8,
              json.dumps(_sc))
        n0 = len(posts)
        replies = [{"message": {"content": json.dumps(
            {"scores": [3, 3, 3, 3, 3]})}}]
        check("a partial score list is refused",
              sa._ollama_critic("judge these 8 lines", 8) == {})
        check("the refusal costs one call, no retries", len(posts) == n0 + 1)
        replies = [{"message": {"content": "I cannot judge this."}}]
        check("prose instead of JSON is refused",
              sa._ollama_critic("judge these 8 lines", 8) == {})
        FakeReq.post = lambda url, **kw: Resp({}, 500)
        check("an http error is a silent no, not a crash",
              sa._ollama_critic("judge these 8 lines", 8) == {})
        FakeReq.post = fake_post

        print("--- which model is 'the local brain' ---")
        real_get = FakeReq.get

        def tags(models):
            def _g(url, **kw):
                return Resp({"models": models})
            return _g

        try:
            def _clear():
                try:
                    del sa._ollama_best._cache
                except Exception:  # noqa: BLE001
                    pass

            FakeReq.get = tags([{"name": "qwen3:4b", "size": 2_500_000_000},
                                {"name": "qwen2.5:7b",
                                 "size": 4_700_000_000}])
            _clear()
            check("the newest strong tag wins over a bigger legacy one",
                  sa._ollama_best() == "qwen3:4b", sa._ollama_best())

            # A buyer who installed anything at all must not be asked for a
            # model he has never heard of (the old code always answered
            # qwen2.5:1.5b and then dialed a model that did not exist).
            FakeReq.get = tags([{"name": "qwen2.5:1.5b-q4_K_M",
                                 "size": 1_000_000_000}])
            _clear()
            check("a real installed tag is answered with its real name",
                  sa._ollama_best() == "qwen2.5:1.5b-q4_K_M",
                  sa._ollama_best())
            FakeReq.get = tags([{"name": "llama3.1:8b",
                                 "size": 4_700_000_000},
                                {"name": "mistral:7b", "size": 4_100_000_000}])
            _clear()
            check("an unknown install still counts, biggest first",
                  sa._ollama_best() == "llama3.1:8b", sa._ollama_best())
            FakeReq.get = tags([])
            _clear()
            check("no model installed answers with nothing, not a guess",
                  sa._ollama_best() == "", repr(sa._ollama_best()))
            # think=false is a thinking-model switch. Ollama refuses it on a
            # model that has no thinking, so a buyer's llama must be asked
            # without it -- otherwise the fix for one install breaks another.
            replies = [{"message": {"content": json.dumps(good)}}]
            FakeReq.get = tags([{"name": "llama3.1:8b",
                                 "size": 4_700_000_000}])
            _clear()
            sa._ollama_critic("judge these 8 lines", 8)
            check("a model that does not think is not told to stop",
                  "think" not in (posts[-1][1] or {}), str(posts[-1][1]))
            _clear()
            FakeReq.get = tags([])
            n1 = len(posts)
            check("and the critic does not dial a model that is not there",
                  sa._ollama_critic("judge these 8 lines", 8) == {}
                  and len(posts) == n1)
            # A name in .env that this machine does not have is a typo, not
            # a brain. Honouring it used to fail every local call.
            FakeReq.get = tags([{"name": "qwen3:4b", "size": 2_500_000_000}])
            os.environ["OLLAMA_MODEL"] = "qwen2.5:7b"
            _clear()
            check("a .env model that is not installed is not dialled",
                  sa._ollama_best() == "qwen3:4b", sa._ollama_best())
            os.environ["OLLAMA_MODEL"] = "qwen3:4b"
            _clear()
            check("an installed .env model is honoured",
                  sa._ollama_best() == "qwen3:4b", sa._ollama_best())
            os.environ.pop("OLLAMA_MODEL", None)
        finally:
            FakeReq.get = real_get
            _clear()
    finally:
        sys.modules["requests"] = real_requests
        sa._ollama_preflight = real_pf
        sa._OLLAMA_OFF["down"] = False

    print("--- the critic actually asks it ---")
    src = inspect.getsource(sa.audit_script)
    body = src.split('"""', 2)[2] if '"""' in src else src
    check("the local lane is called when both clouds are silent",
          "data = _ollama_critic(prompt, len(script))" in body)
    check("and only after the clouds had their turn",
          body.index("Critic Gemini lane") < body.index("_ollama_critic("))
    check("a live local brain stops the wait-out sleep",
          "not _home" in body and "_home = _local_critic_ready()" in body)
    check("the sleep itself is still reachable with no brain at home",
          '_brain_sleep(_wait + 5, "Groq window")' in body)
    # Measured 2026-11-03 (Egyptian GoDaddy run): the lane slept a vendor's
    # "3m21s" that its own body said was the last 44 tokens of a spent day --
    # 574s swallowed for one ~500-token verdict, then the same refusal.
    check("the ledger outranks a sliver inside a spent day",
          '_day_left = banked_left("groq")' in body
          and "if _day_left > _wait + 60:" in body)
    check("a brain the ledger already refused is not dialled again",
          'elif brain_spent("groq")' in body and "if brain_spent(_mC):" in body)
    check("and the run stops buying verdicts past its cloud budget",
          "if not _critic_charged():" in body
          and "CRITIC_CALLS_PER_RUN" in inspect.getsource(sa))
    # The empty-content bug is not the critic's alone: every call site reads
    # message.content, so fixing one of them leaves the rest silent no-answers.
    # The law is "no local call is unwrapped", not "there are exactly six" --
    # the count was pinned to 6 and went red the day the seventh lane landed,
    # which is a fence around the past, not around the bug. The floor stays so
    # a mass deletion cannot pass by shrinking the denominator.
    _full = inspect.getsource(sa)
    _sites = _full.count('"/api/chat"')
    _wrapped = _full.count('"/api/chat", json=_brain_body(')
    check("every local call goes through the body fix",
          _sites >= 6 and _wrapped == _sites, f"{_wrapped} of {_sites}")
    # The owner's AR_GEMINI_ONLY decree gates the translation race, and the
    # tashkeel redraw ladder used to sit outside it — so a release-grade
    # Arabic edition told to wait for Gemini still asked the laptop four
    # times (179.8 s, all four answers thrown away by the line-count
    # validator). Same decree, same door.
    _rdraw = _full.split('Translation ar redraw')[0]
    _guard = _rdraw.rsplit('if (lang or "").lower() == "ar"', 1)[-1]
    check("the redraw ladder obeys the gemini-only decree",
          '_gemini_only()' in _guard.split('{', 1)[0], _guard[:90])
    # A small model asked in prose miscounts lines: 9, 7, 12 and 8 answers
    # for ONE source line, each refused for the wrong count. The array
    # schema makes the count something the decoder cannot violate.
    _sch = sa._tr_schema(8)
    check("a local translation is forced to the source line count",
          _sch.get("minItems") == 8 and _sch.get("maxItems") == 8
          and _sch.get("items") == {"type": "string"}, json.dumps(_sch))
    check("and one source line still asks for one line back",
          sa._tr_schema(1).get("maxItems") == 1)
    _arr = json.dumps(["سطر واحد", "سطر اثنين"])
    check("the array answer becomes lines the validator already reads",
          sa._brain_text({"message": {"content": _arr}}) == "سطر واحد\nسطر اثنين")
    check("a plain answer is passed through untouched",
          sa._brain_text({"message": {"content": "سطر واحد"}}) == "سطر واحد")

    print("--- the critic reads its verdict past bad punctuation ---")
    # Measured live 2026-12-15 21:48 (output/.heal_topic.log line 19): the
    # cloud critic answered all eight lines and json.loads threw the whole
    # verdict away over one comma -- "Expecting property name enclosed in
    # double quotes: line 2 column 1 (char 739)". The run then spent a second
    # cloud call to re-ask the identical question, and a run whose first two
    # answers mis-park judges nothing at all.
    _eight = [2, 1, 2, 2, 5, 2, 1, 2]
    _verdict = '{"scores": ' + json.dumps(_eight) + \
               ', "fixes": {"0": {"text": "Open the form and hit submit."}}}'
    check("a whole verdict parses", sa._critic_json(_verdict).get("scores") == _eight)
    check("the comma before the closing brace is not a verdict",
          sa._critic_json(_verdict[:-1] + ",\n}").get("scores") == _eight)
    check("nor is one inside the score list",
          sa._critic_json('{"scores": [2,1,2,2,5,2,1,2,]}').get("scores") == _eight)
    check("fenced JSON parses", sa._critic_json(
        "```json\n" + _verdict + "\n```").get("scores") == _eight)
    check("and the outermost object survives a sentence either side",
          sa._critic_json("Here is my read:\n" + _verdict +
                          "\nHope that helps.").get("scores") == _eight)
    check("no score value is invented or altered by the repair",
          sa._critic_json(_verdict[:-1] + ",}") == json.loads(_verdict))
    check("a comma inside a quoted fix is left where it was",
          sa._critic_json('{"scores": [1,2,3,4,5,6,7,8], "note": '
                          '"slow, flat, keep"}').get("note") == "slow, flat, keep")
    # The repair is punctuation only: nothing here rescues a half-written
    # claim the way the draft path must never do.
    check("a repaired answer gains no field it was not sent",
          "scores" not in sa._critic_json('{"fixes": {"0": {"text": "x"}},}'),
          json.dumps(sa._critic_json('{"fixes": {"0": {"text": "x"}},}'))[:40])
    check("an unreadable answer comes back empty, not as a crash",
          sa._critic_json('{"scores": [1,2,3,4,5,6,7') == {})
    for _bad, _why in (("{'scores': [1,2,3,4,5,6,7,8]}", "single quotes"),
                       ('{"scores": [1,2,3,4,5,6,7', "truncated list"),
                       ("I cannot judge this script.", "prose with no object"),
                       ("[1,2,3,4,5,6,7,8]", "not an object"),
                       ('{"fixes": {"0": {}}}', "object with no scores")):
        try:
            _got = sa._critic_json(_bad)
            _ok = not _got or not isinstance(_got.get("scores"), list)
        except Exception:  # noqa: BLE001
            _ok = True
        check(f"{_why} is refused, not guessed", _ok, _bad[:34])
    check("a repaired verdict still fails the line-count rule",
          sa._critic_json('{"scores": [3,3,3,3,3,]}').get("scores") != _eight)
    check("the draft path keeps its own door, never the tolerant one",
          "_validate(_draft_json(" in inspect.getsource(sa)
          and "_validate(_critic_json(" not in inspect.getsource(sa))
    check("and that door is strict before it rescues anything",
          "return _parse_json(text)" in inspect.getsource(sa._draft_json))
    _body = inspect.getsource(sa.audit_script)
    check("both cloud critics read through the tolerant door",
          _body.count("data = _critic_json(") == 2
          and "_parse_json(" not in _body)
    check("so does the local one",
          "data = _critic_json((_jj" in inspect.getsource(sa._ollama_critic))
    # One model's stray brace used to raise past the per-model handler and
    # skip every remaining cloud alias.
    check("an unreadable cloud answer moves to the next brain",
          "trying the next brain" in _body
          and _body.index("_critic_json(_rawC)")
          < _body.index("trying the next brain")
          < _body.index("Critic Gemini lane"), "loop continues per model")

    print()
    print("FAILURES: none — the draft is never left unjudged"
          if not FAILS else "FAILURES: " + ", ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
