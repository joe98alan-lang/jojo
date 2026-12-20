"""P7: the wallet is built from measured calls, not from an invented number.

Written against the defect proven on 2026-11-03: analytics_engine priced every
shipped video at a literal `quota_u: 1600` and divided it by views to produce
`u_per_view`, while the only call ledger on disk (.quota_log.jsonl) recorded
REFUSALS and nothing ever counted a call that worked. So the machine could say
"21 Gemini + 17 Groq refusals in a day" and could not say how many calls one
video cost. Each check here is either that fiction being deleted, or the real
measurement being impossible to fake.

Run: python test_wallet.py (exit 0 = pass).
"""
import ast
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"

TMP = Path(tempfile.mkdtemp(prefix="jojo_wallet_"))
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
        return True
    print(f"  FAIL {name}\n       {detail}")
    FAILS.append(name)
    return False


class _Resp:
    """A vendor reply with its own usage block, in the shape each SDK really
    sends: Groq/OpenAI put it on `.usage`, Google's on `.usage_metadata`."""

    def __init__(self, usage=None, meta=None):
        self.usage = usage
        self.usage_metadata = meta


class _Use:
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


try:
    import script_ai as _sa

    # Sandbox: nothing below touches the real output/ ledgers.
    _CALLS = TMP / ".brain_calls.jsonl"
    _sa._calls_path = lambda: _CALLS
    _sa.set_run("Wallet_Test_20261104_101112")

    # ============ 1. an answered call is counted ==============
    # The whole phase exists because this line was never written: refusals
    # reached .quota_log.jsonl and successes reached nobody.
    _sa.note_call("groq/openai/gpt-oss-120b", "draft",
                  resp=_Resp(usage=_Use(prompt_tokens=1200,
                                         completion_tokens=340)))
    _rows = _sa.call_rows()
    check("an answered call writes one ledger line", len(_rows) == 1, _rows)
    check("the line carries the run that made it",
          _rows[0].get("run") == "Wallet_Test_20261104_101112", _rows[0])
    check("and which brain answered it and for what job",
          _rows[0].get("brain") == "groq/openai/gpt-oss-120b"
          and _rows[0].get("purpose") == "draft", _rows[0])
    check("ok=True is how an answered call reads",
          _rows[0].get("ok") is True, _rows[0])
    check("the tokens the vendor reported are the ones kept",
          _rows[0].get("tok_in") == 1200 and _rows[0].get("tok_out") == 340,
          _rows[0])

    # ============ 2. a refusal is counted too, and named ==============
    _sa.note_call("gemini/gemini-flash-latest", "critic",
                  err=RuntimeError("429 RESOURCE_EXHAUSTED: You exceeded "
                                   "your current quota"))
    _rows = _sa.call_rows()
    _ref = [r for r in _rows if not r.get("ok")]
    check("a refused call writes its own line", len(_ref) == 1, _rows)
    check("and says why in the vendor's words",
          "429" in (_ref[0].get("why") or ""), _ref[0])

    # ============ 3. a number nobody sent stays absent ==============
    # This is the 1600 rule: an estimate in the wallet is a fiction with a
    # decimal point. A call whose reply carries no usage must not become 0.
    _sa.note_call("groq/openai/gpt-oss-20b", "translate", resp=_Resp())
    _rows = _sa.call_rows()
    _u = [r for r in _rows if r.get("purpose") == "translate"][0]
    check("a reply with no usage block records NO token count",
          _u.get("tok_in") is None and _u.get("tok_out") is None, _u)
    _sh = _sa.brain_sheet(run="Wallet_Test_20261104_101112")
    check("and the sheet admits it instead of calling it zero",
          _sh.get("tok_unknown") == 1, _sh)

    # ============ 4. the other two vendors' shapes are read ==============
    _CALLS.unlink()
    _sa.note_call("gemini/gemini-3.5-flash", "facts",
                  resp=_Resp(meta=_Use(prompt_token_count=900,
                                       candidates_token_count=210,
                                       thoughts_token_count=40)))
    _r = _sa.call_rows()[0]
    check("Google's usage_metadata is read",
          _r.get("tok_in") == 900 and _r.get("tok_out") == 250, _r)
    check("thinking tokens are billed to the answer side",
          _r.get("tok_out") == 210 + 40, _r)
    _sa.note_call("ollama/qwen2.5:7b", "critic",
                  resp={"prompt_eval_count": 512, "eval_count": 88})
    _r = _sa.call_rows(run="Wallet_Test_20261104_101112")[-1]
    check("a local Ollama reply is read from its own dict shape",
          _r.get("tok_in") == 512 and _r.get("tok_out") == 88, _r)

    # ============ 5. the sheet answers the owner's question ==============
    _CALLS.unlink()
    for _i in range(3):
        _sa.note_call("groq/openai/gpt-oss-120b", "draft",
                      resp=_Resp(usage=_Use(prompt_tokens=100,
                                             completion_tokens=20)))
    _sa.note_call("gemini/gemini-3.5-flash", "critic", err=RuntimeError("503"))
    _sa.note_call("gemini/gemini-flash-latest", "translate",
                  resp=_Resp(meta=_Use(prompt_token_count=60,
                                       candidates_token_count=30)))
    _sh = _sa.brain_sheet(run="Wallet_Test_20261104_101112")
    check("the sheet totals calls, answers and refusals",
          _sh["calls"] == 5 and _sh["answered"] == 4
          and _sh["refused"] == 1, _sh)
    check("it splits by brain (account, not alias)",
          _sh["by_brain"].get("groq") == 3 and _sh["by_brain"].get(
              "gemini") == 2, _sh["by_brain"])
    check("and by job, which is what tells a draft from a repair round",
          _sh["by_purpose"] == {"draft": 3, "critic": 1, "translate": 1},
          _sh["by_purpose"])
    check("tokens add up across the vendors' shapes",
          _sh["tok_in"] == 100 * 3 + 60 and _sh["tok_out"] == 20 * 3 + 30,
          _sh)
    _line = _sa.sheet_line(_sh)
    check("the printed line names the refusals",
          "1 refused" in _line and "5 call(s)" in _line, _line)
    check("and the jobs it was spent on", "draft 3" in _line, _line)
    check("a run that asked nothing says so, instead of printing zeros",
          "no cloud calls" in _sa.sheet_line(_sa.brain_sheet(run="nobody")),
          _sa.sheet_line(_sa.brain_sheet(run="nobody")))

    # ============ 6. another run's calls are not this run's bill =====
    _sa.set_run("Other_Run_20261104_121212")
    _sa.note_call("groq/openai/gpt-oss-120b", "draft",
                  resp=_Resp(usage=_Use(prompt_tokens=1,
                                         completion_tokens=1)))
    check("a second run bills its own calls only",
          _sa.brain_sheet(run="Wallet_Test_20261104_101112")["calls"] == 5,
          _sa.brain_sheet(run="Wallet_Test_20261104_101112"))
    check("and a day filter still sees both",
          len(_sa.call_rows(day=_sa.call_rows()[-1]["day"])) == 6)
    _sa.set_run("Wallet_Test_20261104_101112")

    # ============ 7. a broken ledger cannot silence the brains =====
    _CALLS.write_text(
        _CALLS.read_text(encoding="utf-8") + "{not json at all\n"
        + '"{"run": "x", "brain": "groq", "tok_in": 7}\n',
        encoding="utf-8")
    check("an unreadable line is skipped, not fatal",
          len(_sa.call_rows()) == 6, len(_sa.call_rows()))
    check("note_call survives a ledger it cannot parse",
          _sa.note_call("groq/x", "draft",
                        resp=_Resp(usage=_Use(prompt_tokens=5,
                                               completion_tokens=6))) is None)

    # ============ 8. one row per run lands in the wallet ==============
    import main as _m

    _m.OUTPUT_DIR = TMP / "output"
    _sa.set_run("Wallet_Test_20261104_101112")
    _row = _m._wallet_note("Wallet_Test_20261104_101112", "Wallet topic",
                           "Ecommerce", "shipped")
    check("_wallet_note returns the row it banked",
          _row.get("run_id") == "Wallet_Test_20261104_101112"
          and _row.get("status") == "shipped", _row)
    check("the row carries calls, refusals, tokens and waiting",
          all(k in _row for k in ("calls", "refused", "tok_in", "tok_out",
                                  "wait_s", "by_purpose")), sorted(_row))
    _wp = TMP / "output" / ".forge" / "wallet.jsonl"
    check("and it is on disk where the growth page reads",
          _wp.exists() and len(_wp.read_text(
              encoding="utf-8").strip().splitlines()) == 1, _wp)
    # A resumed run writes again, cumulatively: the LAST row is the story.
    _sa.note_call("groq/openai/gpt-oss-120b", "translate",
                  resp=_Resp(usage=_Use(prompt_tokens=1000,
                                         completion_tokens=500)))
    _m._wallet_note("Wallet_Test_20261104_101112", "Wallet topic",
                    "Ecommerce", "rendered_locally")
    check("a resumed run adds a second row (cumulative, not a new bill)",
          len(_wp.read_text(encoding="utf-8").strip().splitlines()) == 2)

    # ============ 9. the fiction is gone from the growth sheet =====
    # Priced from the AST and from the JSON the function writes: the prose in
    # the docstring is ALLOWED to name the number it deleted, the code is not.
    import analytics_engine as _ae

    _tree = ast.parse((BASE / "analytics_engine.py").read_text(
        encoding="utf-8"))
    _lits = {getattr(_n, "value", None) for _n in ast.walk(_tree)
             if isinstance(_n, ast.Constant)}
    check("no video is priced at the invented 1600 any more",
          1600 not in _lits and "1600" not in {str(x) for x in _lits},
          sorted(x for x in _lits if isinstance(x, (int, float))))
    _names = {getattr(_n, "attr", None) for _n in ast.walk(_tree)}
    check("the fields that carried it are deleted, not renamed",
          "quota_u" not in _names and "u_per_view" not in _names)

    # Sandboxed base: both the wallet read and the sheet write resolve
    # output/.forge from __file__, and the run rows banked in section 8 are
    # already in TMP/output/.forge/wallet.jsonl -- the real reader over
    # the real rows, not a stub.
    _ae.__file__ = str(TMP / "analytics_engine.py")
    _out_forge = TMP / "output" / ".forge"
    _out_forge.mkdir(parents=True, exist_ok=True)
    (_out_forge / "outcomes.jsonl").write_text(json.dumps({
        "video_id": "abc", "title": "Wallet topic 20261104 101112",
        "views": 25, "subs_net": 1}) + "\n" + json.dumps({
        "video_id": "def", "title": "Old Video 20250101 010101",
        "views": 10, "subs_net": 0}) + "\n", encoding="utf-8")
    _wb = _ae.wallet_by_stamp()
    check("the run ledger is read by the stamp its title carries",
          "20261104101112" in _wb, sorted(_wb))
    check("and the LAST row of a resumed run wins (cumulative cost)",
          _wb.get("20261104101112", {}).get("calls") == 7
          and _wb.get("20261104101112", {}).get("status")
          == "rendered_locally", _wb.get("20261104101112"))
    _ue = _ae.unit_economics()
    _byT = {v["title"]: v for v in _ue["videos"]}
    _meas = _byT.get("Wallet topic 20261104 101112")
    check("a video the ledger saw is priced from its measured tokens",
          _meas and _meas.get("tokens") == 1961 and _meas.get("calls") == 7
          and _meas.get("refused") == 1, _meas)
    check("cost per view is now arithmetic on a real number",
          _meas and _meas.get("tokens_per_view") == 78.44, _meas)
    _old = _byT.get("Old Video 20250101 010101")
    check("a video from before the ledger reads None, never a guess",
          _old and _old.get("tokens") is None
          and _old.get("tokens_per_view") is None, _old)
    check("and the sheet says how much of it is measured",
          "1 of 2" in _ue.get("note", ""), _ue.get("note"))
    check("cash stays a real zero (nothing here is paid)",
          all(v.get("cash_usd") == 0.0 for v in _ue["videos"]))
    check("the sheet on disk carries the measured fields, not the old ones",
          "tokens" in (_meas or {}) and "quota_u" not in (_meas or {}),
          _meas)

    # ============ 9b. the join key ==============
    check("a stamp is the 14 digits a title and a run id agree on",
          _ae._stamp_of("Wallet_Test_20261104_101112") == "20261104101112"
          and _ae._stamp_of("Wallet topic 20261104 101112")
          == "20261104101112")
    check("a title with no stamp joins to nothing",
          _ae._stamp_of("Old Video") == "")

    # ============ 10. every cloud call is metered (wiring) ==============
    # The rule that makes the rest of this file true: a call that is not
    # counted is a cost the wallet cannot see. Checked on the AST, so a new
    # lane that forgets its meter fails here rather than in a parked run.
    def _metered(_path):
        _bad = []
        _tree = ast.parse(Path(_path).read_text(encoding="utf-8"))
        for _n in ast.walk(_tree):
            if not isinstance(_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            _cloud = []
            _has = []
            for _c in ast.walk(_n):
                if isinstance(_c, ast.Call):
                    _f = _c.func
                    _name = _f.attr if isinstance(_f, ast.Attribute) else \
                        (getattr(_f, "id", "") or "")
                    if _name in ("create", "send_message", "generate_content"):
                        # chat.completions.create / models.generate_content /
                        # chats.create(...) alone is a config call, not a
                        # request: only a send or a completions.create is one.
                        if _name == "create" and isinstance(_f, ast.Attribute) \
                                and _f.attr == "create":
                            _base = _f.value
                            _chain = ""
                            while isinstance(_base, ast.Attribute):
                                _chain = _base.attr + "." + _chain
                                _base = _base.value
                            if "completions" not in _chain:
                                continue
                        _cloud.append(_c)
                    if _name == "note_call":
                        _has.append(_c)
            if _cloud and not _has:
                _bad.append(_n.name)
        return _bad

    _un = (_metered(BASE / "script_ai.py")
           + _metered(BASE / "research_engine.py"))
    check("every cloud call in the drafting, critic, translation and facts "
          "lanes writes to the wallet", not _un, f"unmetered: {_un}")
    check("the run tag is set before the first call is asked",
          "set_run" in (BASE / "main.py").read_text(encoding="utf-8")
          and "set_run" in (BASE / "studio_agents.py").read_text(
              encoding="utf-8"))

    # ============ 11. the owner can read it ==============
    # A second video that reached "shipped", so the sheet has a denominator.
    _sa.set_run("Wallet_Two_20261104_131415")
    _sa.note_call("groq/openai/gpt-oss-120b", "draft",
                  resp=_Resp(usage=_Use(prompt_tokens=500,
                                         completion_tokens=100)))
    _sa.note_call("gemini/gemini-3.5-flash", "translate",
                  resp=_Resp(meta=_Use(prompt_token_count=300,
                                       candidates_token_count=200)))
    _m._wallet_note("Wallet_Two_20261104_131415", "Wallet two", "Ecommerce",
                    "shipped")
    _mout = _m.print_wallet(days=7)
    # The day the writes really landed on, not the day this test was typed:
    # the hardcoded 2026-11-04 passed for one calendar day and has reported
    # FAIL every day since, which is an instrument defect, not a machine one.
    import datetime as _dtW
    check("--wallet prints the day it measured",
          "WALLET" in _mout and _dtW.date.today().isoformat() in _mout,
          _mout)
    check("it reports shipped vs parked, not just spend",
          "1 shipped" in _mout and "refused" in _mout, _mout)
    check("and gives the one number the free-tier decision needs",
          "Per shipped video" in _mout, _mout)
    check("the day line counts the calls the ledger really saw",
          "9 calls" in _mout, _mout)
    _saved = _wp.read_text(encoding="utf-8")
    _wp.unlink()
    check("with no ledger it says so instead of printing a zero bill",
          "no run ledger yet" in _m.print_wallet())
    _wp.write_text(_saved, encoding="utf-8")
    _msrc = (BASE / "main.py").read_text(encoding="utf-8")
    check("--wallet is a real flag on the pipeline entry",
          '"--wallet"' in _msrc and "args.wallet" in _msrc)
    print()
    if FAILS:
        print(f"FAIL {len(FAILS)} | " + "; ".join(FAILS))
        sys.exit(1)
    print("PASS 47 | SKIP 0 | FAIL 0")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
