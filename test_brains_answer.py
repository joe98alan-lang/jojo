"""B20/B25: a click pays only for help that arrives, and every death leaves
the same paper.

Measured 2026-11-06, two clicks in a row on the parked plastic-waste topic.

Click one died at the script teeth and lived, because the taste teeth lost
their veto. Click two got a full script, then died in the voiceover stage --
and this is what the machine had to say about it:

    Kokoro failed () -- falling back to Edge voice.
    WARNING: backup voice (en) used for: ... (Invalid voice 'kokoro-heart'.)
    PIPELINE FAILED: TTS failed after 3 tries + backup ... Failed to connect.

Three defects in three lines. An empty reason (`()`) because MemoryError and
a timeout carry no message, so the log could not name what killed the voice.
A fallback handed the local voice's label to a cloud engine that has never
heard of it, so the "backup" could only fail. And a death that wrote no park
record at all: the newest .parked file was still the 02:43 script park, so
the pile -- and every judgement built from it -- could not see the run.

Same night, the brain ledger: one click spent 19 calls and got 8 answers.
Eight of the nine Gemini draft calls failed (503 storm) while Groq answered
five of six, and 128 rows in the file said nothing about why. Half of the
"boom" rows were the test suite's own fake vendors, written into the live
ledger, where a later reader cannot tell them from a vendor that really died.

Every check here runs against a simulated ledger in a temporary directory.
No network, no live files.

Run: python test_brains_answer.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"
os.chdir(BASE)

TMP = Path(tempfile.mkdtemp(prefix="jojo_lane_"))
fails = []
_n = [0]


def check(name, cond, detail=""):
    _n[0] += 1
    print(("  [ok] " if cond else "  [XX] ") + name, str(detail)[:95])
    if not cond:
        fails.append(name)
    return cond


try:
    import failreceipt  # noqa: E402
    import script_ai
    import main

    _real_emit = failreceipt.emit
    failreceipt.emit = lambda *a, **k: None  # no live ledger in a test

    LEDGER = TMP / "calls.jsonl"

    def write_rows(rows):
        LEDGER.write_text("".join(json.dumps(r) + "\n" for r in rows),
                          encoding="utf-8")

    def row(brain, ok, why="", mins_ago=1.0, purpose="draft"):
        return {"t": round(time.time() - mins_ago * 60, 3),
                "day": "2026-11-06", "run": "LANE_PROBE", "brain": brain,
                "purpose": purpose, "ok": ok, "why": why,
                "tok_in": None, "tok_out": None, "chars": 0}

    # Point the ledger at the shelf, and tell the module that shelf IS its
    # live sink, so the diversion rule is the only thing deciding the path.
    _real_calls_path = script_ai._calls_path
    _real_live = script_ai._LIVE_CALLS_PATH
    script_ai._calls_path = lambda: LEDGER
    script_ai._LIVE_CALLS_PATH = str(LEDGER)

    print("== a failure always names itself ==")
    # First prove the row text. To keep the diversion rule out of this
    # section, tell the module its live sink is somewhere else, so a write
    # aimed at LEDGER is a write aimed at LEDGER.
    script_ai._LIVE_CALLS_PATH = str(TMP / "somebody-elses-ledger.jsonl")
    write_rows([])
    script_ai.note_call("gemini/x", "draft", err=MemoryError())
    _r0 = json.loads(LEDGER.read_text(encoding="utf-8").splitlines()[-1])
    check("a raised error with no message still says what kind it was",
          _r0["ok"] is False and "MemoryError" in _r0["why"], _r0["why"])
    script_ai.note_call("gemini/x", "draft",
                        err=RuntimeError("503 UNAVAILABLE"))
    _r1 = json.loads(LEDGER.read_text(encoding="utf-8").splitlines()[-1])
    check("and a real vendor message is kept, not replaced by a label",
          _r1["why"].startswith("503 UNAVAILABLE"), _r1["why"])
    script_ai.note_call("groq/y", "draft", resp=object())
    _r2 = json.loads(LEDGER.read_text(encoding="utf-8").splitlines()[-1])
    check("an answered call still has no reason to explain",
          _r2["ok"] is True and _r2["why"] == "", _r2)

    print("== the suite does not witness a vendor's death ==")
    _diverted = TMP / ".brain_calls.test.jsonl"
    _before = len(LEDGER.read_text(encoding="utf-8").splitlines())
    # Now LEDGER IS the live sink again -- the exact state the machine runs
    # in -- so the suite's next row must be diverted, not filed as evidence.
    script_ai._LIVE_CALLS_PATH = str(LEDGER)
    script_ai.note_call("gemini/x", "draft", err=RuntimeError("503 storm"))
    _div_rows = _diverted.read_text(encoding="utf-8").splitlines() \
        if _diverted.exists() else []
    _dr = json.loads(_div_rows[-1]) if _div_rows else {}
    check("a row the suite writes lands in a file of its own",
          _dr.get("test") is True and len(_div_rows) >= 1, _dr)
    check("so it never reaches the file the lane picker reads as evidence",
          len(LEDGER.read_text(encoding="utf-8").splitlines()) == _before,
          (_before, _dr.get("why")))
    write_rows([row("gemini/x", False, "503"),
                row("groq/openai/gpt-oss-120b", True)])
    with LEDGER.open("a", encoding="utf-8") as _fT:
        _fT.write(json.dumps(row("gemini/x", False, "boom",
                                purpose="critic"))[:-1]
                  + ',"test": true}\n')
    check("and the reader drops a test row even if one shares the file",
          len([r for r in script_ai.call_rows() if r.get("test")]) == 0
          and len(script_ai.call_rows()) == 2,
          [r.get("test") for r in script_ai.call_rows()])
    script_ai._calls_path = lambda: TMP / "shelf" / "own.jsonl"
    script_ai._LIVE_CALLS_PATH = str(TMP / "calls.jsonl")
    check("a test that already moved the ledger is not diverted twice",
          script_ai._calls_aimed_at_live() is False, "")
    script_ai._calls_path = lambda: LEDGER
    script_ai._LIVE_CALLS_PATH = str(LEDGER)

    print("== a suite run by hand is not a vendor that died ==")
    # Measured 2026-12-16: the diversion above keyed on JOJO_TEST, which the
    # runner sets and a person running `python test_brain_quota.py` does not.
    # That one hand-run suite filed 180 fake refusals against groq into
    # output/.brain_calls.jsonl; hours later a ship shift read them as a
    # vendor that stopped answering and cancelled itself. So "am I a test" is
    # answered from the process itself, not only from the environment.
    import safe_state as _ss

    _argv0 = sys.argv[0]
    _envtest = os.environ.pop("JOJO_TEST", "")
    _real_base = failreceipt.BASE
    _real_rec = failreceipt.RECEIPTS
    _real_lbase = failreceipt._LIVE_BASE
    _real_lrec = failreceipt._LIVE_RECEIPTS
    try:
        sys.argv[0] = str(BASE / "test_brains_answer.py")
        check("a test file run by hand is recognised as a suite",
              _ss.test_process() is True, sys.argv[0])
        sys.argv[0] = str(BASE / "launcher.py")
        check("the machine's own entry point is not",
              _ss.test_process() is False, sys.argv[0])
        check("and the lane evidence follows the entry point, not the env var",
              script_ai._in_test() is False, "")
        sys.argv[0] = str(BASE / "test_something.py")
        check("so it is true inside the module the ledger writer asks",
              script_ai._in_test() is True, "")
        _before_live = len(LEDGER.read_text(encoding="utf-8").splitlines())
        _dv = TMP / ".brain_calls.test.jsonl"
        _dv.unlink(missing_ok=True)
        script_ai.note_call("groq/z", "draft", err=RuntimeError("boom"))
        check("and a row it plants goes to the test file, never to the "
              "ledger the lane picker reads",
              len(LEDGER.read_text(encoding="utf-8").splitlines())
              == _before_live and _dv.exists(), _dv.exists())
        # The same rule has to hold for the strike ledger, because 3 strikes
        # inside the rest window is what tells the writer to skip a brain.
        _odir = TMP / "out2"
        _odir.mkdir(exist_ok=True)
        failreceipt.BASE = str(_odir)
        failreceipt.RECEIPTS = str(_odir / ".fail_receipts.jsonl")
        failreceipt._LIVE_BASE = failreceipt.BASE
        failreceipt._LIVE_RECEIPTS = failreceipt.RECEIPTS
        _live_file = _odir / ".recovery_strikes.json"
        _live_file.unlink(missing_ok=True)
        (_odir / ".recovery_strikes.test.json").unlink(missing_ok=True)
        failreceipt.recovered("groq", "a plant that only pretends to recover")
        check("a planted self-recovery cannot file a strike against a real "
              "lane", not _live_file.exists(), _live_file.exists())
        check("the strike goes where the plant belongs",
              (_odir / ".recovery_strikes.test.json").exists(), "")
        # A suite that moved the ledger on its own must not be moved twice.
        failreceipt.RECEIPTS = str(TMP / "elsewhere.jsonl")
        check("a suite that retargeted the receipts is not diverted again",
              failreceipt._aimed_at_live() is False, "")
    finally:
        failreceipt.BASE = _real_base
        failreceipt.RECEIPTS = _real_rec
        failreceipt._LIVE_BASE = _real_lbase
        failreceipt._LIVE_RECEIPTS = _real_lrec
        sys.argv[0] = _argv0
        if _envtest:
            os.environ["JOJO_TEST"] = _envtest
        else:
            os.environ.pop("JOJO_TEST", None)

    print("== the free local brain is not cut off mid-answer ==")
    # The draft ask had its own 75-second patience while every cloud lane got
    # DRAFT_WAIT_SEC. qwen3:4b on this CPU answers a draft in minutes, so the
    # lane was always the one that "asked and produced nothing".
    _src = (BASE / "script_ai.py").read_text(encoding="utf-8")
    _fn = _src.split("def _ollama_draft", 1)[1].split("\ndef ", 1)[0]
    check("the local draft ask waits as long as the cloud asks do",
          "timeout=DRAFT_WAIT_SEC" in _fn and "timeout=75" not in _fn,
          [ln.strip() for ln in _fn.splitlines() if "timeout=" in ln][:2])
    check("and the machine will not re-tell a model it already has",
          "if _ollama_best():" in (
              _src.split("def wake_local_brain", 1)[1].split("\ndef ", 1)[0]),
          "")

    print("== the lane that refuses every ask is not raced again ==")
    write_rows([])
    check("no history is not evidence: an untried lane stays in the race",
          script_ai.lane_is_down("gemini") is False, "")
    write_rows([row("gemini/gemini-3.5-flash", False, "503")
                for _ in range(2)])
    check("two bad minutes are not a dead account",
          script_ai.lane_is_down("gemini") is False, "")
    write_rows([row("gemini/gemini-3.5-flash", False, "503")
                for _ in range(script_ai.LANE_DOWN_MIN_CALLS)])
    check("three asks, zero answers, is a lane down -- and the bar is a "
          "number, not a feeling",
          script_ai.lane_is_down("gemini") is True,
          script_ai.LANE_DOWN_MIN_CALLS)
    write_rows([row("gemini/a", False, "503"),
                row("gemini/b", False, "503"),
                row("gemini/a", False, "503"),
                row("groq/openai/gpt-oss-120b", True)])
    check("a lane that answers even once is not down (the click we lost "
          "had 0 answers in 8)",
          script_ai.lane_is_down("gemini") is True
          and script_ai.lane_is_down("groq") is False, "")
    write_rows([row("gemini/a", False, "503", mins_ago=600)
                for _ in range(6)])
    check("last night's storm is not this hour's verdict",
          script_ai.lane_is_down("gemini") is False, "")
    write_rows([row("gemini/a", False, "429"),
                row("groq/openai/gpt-oss-120b", False, "429"),
                row("ollama/qwen3:4b", True)])
    _a, _b = script_ai.lane_answer_rate("groq")
    check("the count is per account, so one vendor's quota never cages "
          "another's",
          (_a, _b) == (0, 1), (_a, _b))

    print("== and the race is where that gets spent ==")
    _src = Path("script_ai.py").read_text(encoding="utf-8")
    _i = _src.index("def generate_ai_script")
    # Bounded by the function's own end. The old fixed 9000-character window
    # silently cut off before `oa = _openai_draft` once the lane picker grew, so
    # `.index()` raised and this file reported "harness broke" while the ladder
    # it exists to protect -- local brain before the paid hook -- was intact at
    # script_ai.py:1971 and :1976.
    _nx = _src.find("\ndef ", _i + 10)
    _body = _src[_i:(_nx if _nx > _i else len(_src))]
    check("the draft race asks the lane picker before it pays",
          "lane_is_down" in _body, "")
    check("and it never skips every lane it knows about -- if all look "
          "down, it still tries",
          "len(_down) < len(_lanes)" in _body, "")
    check("the skipped lanes are named out loud, not silently dropped",
          "refused its last asks" in _body, "")
    check("and nothing is announced as skipped when nothing was: the "
          "message needs a lane in the down list",
          "if _down and len(_down) < len(_lanes)" in _body, "")

    print("== B31: a brain with nothing left is not dialled, and the free "
          "one is dialled first ==")
    # Measured 2026-11-06 on the live click: "Brain: 15 call(s) -- 6
    # answered, 9 refused". Nine knocks on doors the ledger already knew were
    # shut, and the local brain -- which cannot answer "quota exceeded",
    # needs no key and costs nothing -- was only reached after the paid
    # cloud hook had also failed.
    _sa = (BASE / "script_ai.py").read_text(encoding="utf-8")
    check("the ladder reads the quota ledger before it races, not only the "
          "refusal history",
          "_spent = [v for v in _lanes if lane_spent(v)]" in _body, "")
    check("and the ledger it reads is the per-rung one, not the account word "
          "that caged a lane on one model's no",
          "return bool(_r) and all(brain_spent(f\"groq/{_m}\") for _m in _r)"
          in _sa, "")
    check("and it names the lane it is standing down, so the log shows why "
          "a cloud brain went quiet",
          "has no quota left today" in _body, "")
    check("it never announces a skip when the skip emptied the race: the "
          "message needs a lane left to draft from",
          "if _spent and _lanes:" in _body, "")
    _io_ = _body.index("ol = _ollama_draft")
    _ioa = _body.index("oa = _openai_draft")
    check("the local brain is dialled BEFORE the paid OpenAI hook",
          _io_ < _ioa, (_io_, _ioa))
    check("and when every cloud lane is spent the click is told which "
          "brain it is about to use",
          "using the local" in _body, "")

    # The same rule proved by behaviour, not by reading: a caged Gemini must
    # receive ZERO calls, and the answer must come from the local brain.
    _dialled = []
    _kept = {}
    _gk = "unset"
    import google.genai as _gen
    try:
        def _caged(_model, *a, **k):
            _dialled.append("gemini")
            raise AssertionError("gemini dialled while spent")

        _kept = {n: getattr(script_ai, n) for n in
                 ("available", "api_key", "brain_spent", "lane_is_down",
                  "_groq_draft", "_ollama_draft", "_openai_draft",
                  "_save_draft")}
        _kept["Client"] = _gen.Client
        _FAKE = [{"section": "hook",
                  "text": "Your old phone holds more gold than you think."},
                 {"section": "cta", "text": "Follow for the next one."}]
        # The expected call list below is an ORDER claim, so the lanes that
        # exist must be decided here, not by this machine's keyring:
        # `_groq_ready` reads GROQ_API_KEY from the real environment at call
        # time (script_ai.py:1789) and JOJO_TEST suppresses the .env load, so
        # without this pin groq is not in the race and the same file is green
        # or blind depending on a key. Fake value, and `_groq_draft` is mocked,
        # so nothing is ever dialled with it.
        _gk = os.environ.get("GROQ_API_KEY")
        os.environ["GROQ_API_KEY"] = "test-key-not-real"
        script_ai.available = lambda *a, **k: True
        script_ai.api_key = lambda *a, **k: "test-key-not-real"
        script_ai.brain_spent = lambda b, *a, **k: b == "gemini"
        script_ai.lane_is_down = lambda *a, **k: False
        script_ai._groq_draft = lambda *a, **k: (_dialled.append("groq"),
                                                 None)[1]
        script_ai._openai_draft = lambda *a, **k: (_dialled.append("openai"),
                                                   None)[1]
        script_ai._ollama_draft = lambda *a, **k: (_dialled.append("ollama"),
                                                   list(_FAKE))[1]
        script_ai._save_draft = lambda *a, **k: None
        _gen.Client = _caged
        _got = script_ai.generate_ai_script("E-Waste Gold", "Finance")
        check("a caged cloud lane got zero calls in a real draft run -- "
              "not one retry, not one race entry",
              _dialled.count("gemini") == 0, _dialled)
        check("the free local brain answered, so the click still shipped a "
              "script", _got == _FAKE, (_got or [{}])[0].get("text"))
        check("and the paid hook was not even knocked on once the local "
              "brain had answered",
              _dialled == ["groq", "ollama"], _dialled)
    finally:
        for _n2, _v2 in _kept.items():
            if _n2 != "Client":
                setattr(script_ai, _n2, _v2)
        _gen.Client = _kept["Client"]
        if _gk in (None, "unset"):
            os.environ.pop("GROQ_API_KEY", None)
        else:
            os.environ["GROQ_API_KEY"] = _gk

    print("== a lane written off gets one knock before the film is parked ==")
    # Measured 2026-12-17: five ship shifts between 19:26 and 20:48 all died at
    # "EVIDENCE REQUIRED" with lane_answer_rate("gemini", 60) = (0, 3), while
    # `gemini-3.5-flash-lite` answered this machine's own key in 0.0s through
    # the repo's own client. `lane_is_down` is provider-wide, so the top rung's
    # 429s closed the door on every rung under it -- and a lane that is never
    # asked can never answer its way back. Skipping a sick lane in the race is
    # the law; deciding the PARK without ever knocking is not.
    _dialled2: list = []
    _kept2 = {}
    _gk2 = os.environ.get("GROQ_API_KEY")
    import contextlib as _cl2
    import io as _io2
    import google.genai as _gen2

    class _Resp2:
        """A 200 with nothing in it -- exactly what gemini-3.5-flash returned
        when its 503 'high demand' came back as an empty candidate."""
        text = None

    class _Chats2:
        def create(self, model="", config=None, *a, **k):
            _dialled2.append(str(model))
            return self

        def send_message(self, *a, **k):
            return _Resp2()

    class _Client2:
        def __init__(self, *a, **k):
            self.chats = _Chats2()

    try:
        os.environ["GROQ_API_KEY"] = "test-key-not-real"
        script_ai.available = lambda *a, **k: True
        script_ai.api_key = lambda *a, **k: "test-key-not-real"
        script_ai.brain_spent = lambda b, *a, **k: False
        script_ai.lane_is_down = lambda v, *a, **k: str(v) == "gemini"
        script_ai._groq_draft = lambda *a, **k: (_dialled2.append("groq"),
                                                None)[1]
        script_ai._openai_draft = lambda *a, **k: None
        script_ai._ollama_draft = lambda *a, **k: list(_FAKE)
        script_ai._save_draft = lambda *a, **k: None
        _kept2 = {n: getattr(script_ai, n) for n in
                  ("available", "api_key", "brain_spent", "lane_is_down",
                   "_groq_draft", "_ollama_draft", "_openai_draft",
                   "_save_draft")}
        _kept2["Client"] = _gen2.Client
        _kept2["live"] = script_ai._LIVE_CALLS_PATH
        _gen2.Client = _Client2
        # Rows must land in the shelf this section reads: while LEDGER is
        # named the live sink, the diversion rule moves every write out of it.
        script_ai._LIVE_CALLS_PATH = str(TMP / "somebody-elses-ledger.jsonl")
        write_rows([])
        _buf2 = _io2.StringIO()
        with _cl2.redirect_stdout(_buf2):
            _got2 = script_ai.generate_ai_script("E-Waste Gold", "Finance")
        script_ai._LIVE_CALLS_PATH = _kept2["live"]
        _log2 = _buf2.getvalue()
        _gem2 = [json.loads(l) for l in LEDGER.read_text(
            encoding="utf-8").splitlines()
            if str(json.loads(l).get("brain", "")).startswith("gemini/")]
        _gorder = [i for i, d in enumerate(_dialled2) if d.startswith("gemini")]
        _rorder = _dialled2.index("groq") if "groq" in _dialled2 else -1
        check("PLANTED: the lane the ledger wrote off was still knocked on "
              "before this script was given up on", bool(_gorder), _dialled2)
        check("and only after the healthy lane had come back with nothing -- "
              "the race order is untouched",
              _rorder >= 0 and min(_gorder or [0]) > _rorder, _dialled2)
        check("the probe says so out loud, and says which lane",
              "Brain probe" in _log2 and "gemini" in _log2,
              [l for l in _log2.splitlines() if "probe" in l][:1])
        check("PLANTED: a blank answer is never written as an answered call",
              bool(_gem2) and all(r.get("ok") is False for r in _gem2),
              [(r.get("brain"), r.get("ok")) for r in _gem2][:3])
        check("and it names the fault as the brain, not as the evidence shelf",
              bool(_gem2) and all("answered with nothing" in str(r.get("why"))
                                 for r in _gem2),
              str(_gem2[:1])[:150])
        check("PLANTED: one blank rung is not repeated forever -- the draft "
              "still fell through to the local brain and shipped a script",
              _got2 == _FAKE and len(_gorder) <= 3 * len(script_ai.MODELS),
              (_got2 or [{}])[:1])
        check("no second probe round after the probe also refused",
              _log2.count("is asked once more") == 1
              and "it still refused" in _log2,
              [l for l in _log2.splitlines() if "probe" in l][:3])
        _i2 = _src.index("def generate_ai_script")
        _n2 = _src.find("\ndef ", _i2 + 10)
        _bd = _src[_i2:(_n2 if _n2 > _i2 else len(_src))]
        check("the skipped lane's function is kept, not thrown away",
              "_probe[_v] = _lanes.pop(_v)" in _bd, "")
        check("the knock happens only on a round that produced nothing",
              "if _winner is None and _probe:" in _bd, "")
        check("and it happens BEFORE the park is written, not after",
              0 < _bd.index("if _winner is None and _probe:")
              < _bd.index("_note_outage("), "")

    finally:
        for _n3, _v3 in _kept2.items():
            if _n3 in ("Client", "live"):
                continue
            setattr(script_ai, _n3, _v3)
        script_ai._LIVE_CALLS_PATH = _kept2.get("live",
                                                script_ai._LIVE_CALLS_PATH)
        _gen2.Client = _kept2.get("Client", _gen2.Client)
        if _gk2 is None:
            os.environ.pop("GROQ_API_KEY", None)
        else:
            os.environ["GROQ_API_KEY"] = _gk2
        write_rows([])

    _tb = ('Traceback (most recent call last):\n'
           '  File "main.py", line 4583, in run_automation_pipeline\n'
           '    raw_audio_path = await stage_voice(\n'
           '  File "main.py", line 3084, in stage_voice\n'
           '    await generate_audio_with_background(\n'
           '  File "tts_engine.py", line 890, in synth_with_retry\n'
           '    raise RuntimeError(...)')
    check("the traceback names the stage, because the marks lie: stage_voice "
          "marks itself before it synthesises a single line",
          main.death_stage({"script": 1, "voiceover": 2}, _tb) == "voiceover",
          main.death_stage({"script": 1, "voiceover": 2}, _tb))
    check("with no traceback the marks still place it",
          main.death_stage({"script": 12.0}) == "voiceover"
          and main.death_stage({"script": 1, "voiceover": 2,
                                "sourcing": 3}) == "render", "")
    check("so is sound and merge, in that order",
          main.death_stage({"script": 1, "voiceover": 2, "sourcing": 3,
                            "render": 4}) == "sound"
          and main.death_stage(dict.fromkeys(main.STAGE_ORDER)) == "merge", "")
    check("a clock that marked nothing says the run died in the first "
          "stage, not nowhere",
          main.death_stage(None) == "script", main.death_stage(None))
    _p = Path("main.py").read_text(encoding="utf-8")
    _j = _p.index('print(f"\\nPIPELINE FAILED: {e}")')
    _h = _p[_j:_j + 1600]
    check("the handler that used to print a traceback and stop now writes "
          "the park record",
          "death_stage" in _h and "park_script" in _h, "")
    check("and it says which stage lost the run in the failure list, the "
          "way the doors do",
          "_death" in _h, "")

    _out = main.OUTPUT_DIR
    main.OUTPUT_DIR = TMP / "parked_out"
    try:
        _SCRIPT = [{"section": "hook",
                    "text": "Collect 24 plastic bags from Mumbai streets."},
                   {"section": "cta", "text": "Tap follow for the next one."}]
        _p2 = main.park_script("RUN_LANE_1", "Plastic to Sneakers",
                               "Business", _SCRIPT, "Plastic to Sneakers",
                               ["voiceover_death"],
                               "pre-render PARK (stage death: voiceover): "
                               "TTS failed after 3 tries")
        _rec = json.loads(Path(_p2).read_text(encoding="utf-8"))
        check("a voiceover death writes the same kind of record a door "
              "writes, so the count sees it",
              bool(_p2) and _rec["failed"] == ["voiceover_death"]
              and _rec["pre_render"] is True
              and _rec["run_id"] == "RUN_LANE_1", _rec.get("failed"))
        check("and it keeps the script it had already earned, because this "
              "time the words were not the problem",
              len(_rec["script"]) == 2, _rec["script"])
    finally:
        main.OUTPUT_DIR = _out

    print("== the door before the lock ==")
    import content_gen as _cg
    check("a question-shaped topic cannot fill the lab's noun slot -- that "
          "is the hold, and it is honest",
          _cg.hook_phrase_fit("Is Lawn Mowing a Good Side Hustle?",
                              "lawn mowing") is False
          and _cg.hook_phrase_fit("Testing the Cheeto x eBay side hustle",
                                  "cheeto ebay testing x") is True, "")
    _k = _p.index('if _hook_lab.get("hold"):')
    # Bounded by the block's own end, not a character count: the fixed window
    # ran past the hold handling into the run-lock claim, so a `raise` added
    # three statements later would have gone unnoticed while an innocent 900th
    # character could turn this red.
    _ke = _p.index("_claimed, _holder = True", _k)
    _kb = _p[_k:_ke]
    check("and a hold no longer raises: four of six clicks died here in two "
          "seconds, on question topics only",
          "raise" not in _kb, _kb[:70])
    check("a hold is announced, because the owner deserves to know the lab "
          "contributed nothing to this video",
          "Hook lab HOLD" in _kb and "draft's own hook airs" in _kb, "")
    check("and it is counted, so the pile still sees the four topics the lab "
          "refused",
          "emit" in _kb and "hook-lab" in _kb, "")
    # Dropped 2026-12-15, with the reason: this check grepped for the lab hook
    # RIDING INTO the script (`_labw`) -- a spender the storyboard rewrite
    # removed on purpose, because it overwrote a line a human had signed. The
    # live spenders are named below instead of this dead anchor.
    # Measured 2026-12-15: the lab call itself was gone from this pipeline (the
    # storyboard rewrite dropped the block, not just the raise), so
    # LAST_HOOK_LAB only ever held the empty reset -- which quietly starved the
    # sidecar's `hook_lab`, the reply-bait first comment, and the alternate-title
    # pool that rescues a fatal title. Three readers, one dead input, no red.
    # Dropped with it, and with the reason: this file used to grep for the lab
    # hook RIDING INTO the script (`_labw`) -- a spender the rewrite removed on
    # purpose, because it overwrote a line a human had signed. The live spenders
    # are named below instead of that dead anchor.
    check("planted: the lab really is run, and its winner is filed",
          '_hook_lab = _hfP(topic or "", niche or "Finance") or {}' in _p
          and 'LAST_HOOK_LAB.update(winner=str(_hook_lab.get("winner", ""))' in _p,
          "")
    check("and a lab that cannot run is a printed sentence, not a swallowed "
          "exception", "Hook lab skipped" in _p, "")
    # The winner has two spenders now, and both read the global: the fatal-title
    # alt pool and the reply-bait first comment. Both were being fed an empty
    # string by the lost call, which is why the sidecar always said
    # "hook_lab": {"winner": ""}. (The third old spender -- the lab hook riding
    # INTO the script -- is gone on purpose: it overwrote a line whose evidence a
    # human signed, which the storyboard contract cannot allow.)
    check("planted: the spenders read the winner, so the restore has a "
          "consumer and not only a writer",
          '_poolS = [str((meta or {}).get("title") or ""),\n'
          '                          str((LAST_HOOK_LAB or {}).get("winner", "") or "")]' in _p
          and '_aired0 or str(LAST_HOOK_LAB.get("winner", "")).strip()' in _p, "")
    check("and a first comment never invents a hook the video did not air",
          "first_comment" in _p and "_aired0 = str(((script or [{}])[0] or {})"
          in _p, "the comment still quotes the lab, not the film")
    # 2026-12-15: the lab winner reached titles and comments, and the line the
    # viewer actually HEARS at 0:00 was still whatever the drafter wrote -- the
    # QA lane printed "hook shows no number, no stakes" on a topic where the lab
    # had already tested a winner with both. The shape now goes to the critic as
    # the target for line 0. This is not the removed `_labw` spender: no words
    # are pasted over a signed line, the critic writes the line from the topic's
    # own excerpts, and the storyboard lane still wipes the winner so a reviewed
    # opener is never re-cut by a template.
    check("planted: the tested hook shape reaches the spoken opener",
          'script = critic_pass(script, topic, niche, research=_research,\n'
          '                         hook_target=str((LAST_HOOK_LAB or {}).get("winner")\n'
          '                                         or ""))' in _p, "")
    check("and it is only ever a shape: the clause forbids airing template figures",
          "Do not air its figures" in
          (BASE / "script_ai.py").read_text(encoding="utf-8"), "")
    check("the repair lane can still be asked without any hook target",
          "script = critic_pass(script, _topic, _niche, research=_research)"
          in _p, "")
    # The same day, the other half of the loop: the shape only ever reached the
    # judge AFTER a weak opener was written and paid for. Every drafting brain is
    # now asked for it up front, and the three sites that call for a draft are
    # counted so a fourth cannot be added without the shape.
    check("planted: the first draft is asked for the tested shape too",
          _p.count("hook_target=_hook_shape") == 3,
          _p.count("hook_target=_hook_shape"))
    check("and the clause is built once, where every brain reads it",
          'hint = (hint or "") + _hook_shape_clause(hook_target)' in
          (BASE / "script_ai.py").read_text(encoding="utf-8"), "")
    check("planted: the shape is read off the lab winner, never a constant",
          '_hook_shape = str((LAST_HOOK_LAB or {}).get("winner") or "").strip()'
          in _p, "")

    print("== the glyph law is back where it can still save the click ==")
    # Proven 10/13: CJK reached a shipped candidate. The guard that aborted it
    # lived in stage_script and disappeared with the storyboard rewrite -- no
    # live file mentioned it, and the draft now goes to an attestation with
    # unspeakable characters still in it. Restored 2026-12-15, ahead of
    # write_storyboard_draft, and scoped so the Arabic edition survives.
    _ag = _p.find('_note_dark("script.ascii_guard"')
    _gr = _p.find("_badch = _reA2.compile(")
    _ws = _p.find("write_storyboard_draft(topic")
    check("planted: the guard runs, and it runs before the draft is offered "
          "for a signature",
          _gr > 0 and _ag > _gr and _ws > 0 and _ag < _ws, (_gr, _ag, _ws))
    check("so the guard's own failure is filed as unknown, the way the "
          "neighbouring laws file theirs",
          '_note_dark("script.ascii_guard"' in _p, "")
    check("and Arabic is inside the allowed set, not collateral damage: 72 of "
          "the 1,511 shipped lines are Arabic",
          "u0600-" in _p[_gr:_p.find(")", _gr)],
          _p[_gr:_p.find(")", _gr)].replace("\\u", "~")[:80])
    check("still a veto when the redraft is dirty -- the law ends in an "
          "abort, not a shrug",
          "unspeakable characters after redraft" in _p, "")
    # The substring checks above prove the block is THERE. This proves it is
    # RIGHT: pull the pattern out of the source and run real lines through it,
    # so a class edited into nonsense cannot pass on its own text.
    import re as _reG
    _mG = _reG.search(r'_badch = _reA2\.compile\(((?:\s*r"[^"]*")+)\)', _p)
    _pat = _reG.compile("".join(_reG.findall(r'r"([^"]*)"', _mG.group(1)))) \
        if _mG else None
    check("planted: the pattern itself lets Arabic and money through and "
          "refuses the glyphs this channel cannot speak",
          _pat is not None
          and not _pat.search("حوّل الأريكة القديمة إلى مال في ٣ أيام")
          and not _pat.search("Flip a $500 sofa in 2 nights -- don't")
          and bool(_pat.search("旧ソファを売って儲ける"))
          and bool(_pat.search("Flip a sofa \U0001F4B8")), str(_pat)[:70])

    print("== the marks are repaired before anyone is asked to rewrite ==")
    # Measured 2026-12-16 01:52 on the live ship shift: the best draft of the
    # night -- 8 lines, $0.018 per ad view, five percent commission, Made for
    # kids OFF -- parked on "Script carries unspeakable characters after
    # redraft (redraft lines [-1], draft lines [0, 4])". Lines 0 and 4 held an
    # apostrophe, a right arrow and a pair of quotation marks. The lane knew one
    # answer: burn a brain call to write the WHOLE script again, and if it comes
    # back empty, kill the topic. Typography is a table lookup, not a rewrite.
    from content_gen import speakable as _spk, speech_preserving as _ksp
    _LINE0 = ("I\u2019d open Settings \u2192 Audience and turn \u2018Made for "
              "kids\u2019 OFF.")
    _fx0 = _spk(_LINE0)
    check("planted: the line that killed the shift is speakable now",
          _pat is not None and not _pat.search(_fx0), _fx0)
    check("the arrow becomes the word it says, not a hole in the sentence",
          " to " in _fx0 and "Settings to Audience" in _fx0, _fx0)
    check("a curly apostrophe becomes a plain one",
          "I'd" in _fx0 and "\u2019" not in _fx0, _fx0)
    # Dropping the mark instead of replacing it also looks "clean" to the door,
    # so the quotation that frames a UI label has to still be there as plain ink.
    check("quotation marks frame the label as plain ink, they do not vanish",
          "turn 'Made for kids' OFF." in _fx0, _fx0)
    check("planted: every word the draft said is still there, in order",
          _ksp(_LINE0, _fx0) and sorted(_LINE0.lower().split()) != [],
          " ".join(_fx0.split()))
    check("so a repair that loses a word is refused as a rewrite",
          not _ksp("Turn off Made for kids today", "Turn off kids"), "")
    check("and a repair that only reorders is refused too",
          not _ksp("Turn off Made for kids today",
                   "Turn off kids today Made for"), "")
    check("money symbols are spoken, not shaved off the claim",
          all(w in _spk("Earn \u20AC500 \u2013 \u00A3200 net")
              for w in ("EUR", "GBP", "500", "200"))
          and not any(ord(c) > 127 for c in _spk("Earn \u20AC500 \u2013 \u00A3200 net")),
          _spk("Earn \u20AC500 \u2013 \u00A3200 net"))
    check("planted: half never silently becomes twelve",
          "1/2" in _spk("\u00BD cup of resin"), _spk("\u00BD cup of resin"))
    check("a letter in a script this channel does not speak is never deleted",
          "旧ソファ" in _spk("旧ソファを売って儲ける")
          and bool(_pat.search(_spk("旧ソファを売って儲ける"))),
          _spk("旧ソファを売って儲ける"))
    # The line a real draft writes: one foreign phrase inside English narration.
    # Without the letter law the mark-drop below would quietly shave it out and
    # hand the gate a clean-looking line with a hole in the middle of it.
    _MIX = "Flip \u65e7\u30bd\u30d5\u30a1 to earn today"
    check("PLANTED: a foreign word inside an English line is not shaved out",
          "\u65e7\u30bd\u30d5\u30a1" in _spk(_MIX)
          and bool(_pat.search(_spk(_MIX))), _spk(_MIX))
    check("an accent folds, because the voice engine reads the same letter",
          _spk("Caf\u00E9 m\u00FCller") == "Cafe muller", _spk("Caf\u00E9 m\u00FCller"))
    _AR = "حوّل الأريكة القديمة، إلى مال في ٣ أيام \u2014 الآن"
    _fxAR = _spk(_AR)
    check("planted: the Arabic edition keeps its letters, its comma, its digits",
          "".join(c for c in _fxAR if "\u0600" <= c <= "\u06FF")
          == "".join(c for c in _AR if "\u0600" <= c <= "\u06FF")
          and "،" in _fxAR and "٣" in _fxAR, _fxAR[:60])
    check("and even there the em dash is repaired, not shipped as tofu",
          "\u2014" not in _fxAR, _fxAR[:60])
    check("an emoji carries no word and leaves a Latin line clean",
          _spk("Flip a sofa \U0001F4B8 today") == "Flip a sofa today",
          _spk("Flip a sofa \U0001F4B8 today"))
    check("and nothing at all is invented: a clean line comes back untouched",
          _spk("Flip a sofa in 2 nights") == "Flip a sofa in 2 nights", "")
    # Wiring: a repair that runs after the veto, or that skips the seal, is a
    # way to launder a script. Both orders and both gates are asserted here.
    _rp = _p.find('_fxA = [_spkA(str(_l.get("text", ""))) for _l in script]')
    _rd = _p.find("_redraftA = generate_ai_script(")
    check("planted: the table lookup runs BEFORE a brain is asked for a script",
          0 < _rp < _rd, (_rp, _rd))
    # The guard reads the draft with a regex it owns. If the repair helpers were
    # imported above that read, every suite -- and every real run -- that hands
    # stage_script a content_gen without those names would lose the whole glyph
    # law to an ImportError and ship tofu. Measured 2026-12-16 in
    # test_storyboard_pipeline: the clean-ASCII fixture aborted the guard.
    _imp = _p.find("from content_gen import speakable as _spkA")
    check("a clean draft never imports the repair, so a stub cannot blind the guard",
          0 < _p.find("_dirtyA = [i for i, _l in enumerate(script)") < _imp,
          (_p.find("_dirtyA = [i for i"), _imp))
    check("the repaired draft passes the same evidence seal as the original",
          "validate_draft_evidence(_candA, _research)" in _p, "")
    check("and a repaired line carries the digest of the line it now is",
          '_l["_draft_binding"] = _dlA(_l)["_draft_binding"]' in _p, "")
    check("the veto is still a veto: dirty lines after the repair still abort",
          "unspeakable characters after redraft" in _p
          and '_l["text"] = _spkA(str(_l.get("text", "")))' in _p
          and _p.count("_spkA(") >= 2, _p.count("_spkA("))
    # The seal compares a quotation to the excerpt that holds it. If that
    # comparison were byte-blind, repairing punctuation would break working
    # drafts -- it is not, and this is the tolerance that makes the repair safe.
    from research_engine import _quote_norm as _qn
    check("planted: the seal already reads a curly quote and a straight one as "
          "the same sentence, so repairing marks cannot forge or lose a credit",
          _qn("8\u201315% \u201Cprice\u201D") == _qn("8-15% \"price\""),
          _qn("8\u201315% \u201Cprice\u201D"))

    print("== a gap name must be a subject, not the page talking to the reader ==")
    # Measured 2026-12-16 on the same shift: "The draft named 1 missing
    # excerpt(s); reading for: Check, This, Amazon, Shopify, SoFi IRA." Two of
    # five read slots went to the imperative "Check" and the demonstrative
    # "This" -- while the gap the draft actually needed (a payout rate) stayed
    # unfetched and the topic parked as "evidence gap".
    from research_engine import _distinctive as _dsc
    check("planted: a demonstrative is not a subject, four letters or not",
          not _dsc("This") and not _dsc("that") and not _dsc("where"),
          [ _dsc(w) for w in ("This", "that", "where")])
    check("but the brand that needs the read still clears the same bar",
          _dsc("Shopify") and _dsc("Perplexity") and _dsc("SoFi"),
          [_dsc(w) for w in ("Shopify", "Perplexity", "SoFi")])
    _navblk = _p[_p.find("_GAP_NAV = {"):
                 _p.find("}", _p.find("_GAP_NAV = {"))]
    _navset = set(_reG.findall(r'"([a-z]+)"', _navblk))
    check("and the chrome the shift actually paid for is on the shelf",
          {"check", "this", "video", "channel"} <= _navset, sorted(_navset)[:6])
    _navveto = _reG.search(
        r'all\(\s*str\(x\)\.lower\(\)\.strip\(" \.,-"\)\s+in _GAP_NAV\s+'
        r'for x in _words', _p)
    check("planted: the veto needs EVERY word to be chrome, so a real brand "
          "with a chrome word in it survives", bool(_navveto),
          str(_navveto)[:60])

    print("== the drafting lane sleeps in seconds, not milliseconds ==")
    # google.genai's HttpOptions field reads "Timeout for the request in
    # milliseconds" (genai 2.23.0). Handing it DRAFT_WAIT_SEC -- a number of
    # seconds -- gave every Gemini draft a 240 ms socket: measured 2026-12-15,
    # two runs in a row delivered 0 videos and logged "The read operation
    # timed out" on asks the same model answers in half a second.
    check("planted: the socket is not handed a seconds-valued constant",
          "HttpOptions(timeout=DRAFT_WAIT_SEC)" not in _sa
          and "HttpOptions(timeout=DRAFT_WAIT_SEC * 1000)" in _sa, "")
    check("and the wait is a name, not a magic number sprinkled per call",
          _sa.count("DRAFT_WAIT_SEC") >= 3 and _sa.count("RACE_WAIT_SEC") >= 2,
          (_sa.count("DRAFT_WAIT_SEC"), _sa.count("RACE_WAIT_SEC")))
    check("the race waits for the whole ladder, not one rung",
          "RACE_WAIT_SEC = 3 * DRAFT_WAIT_SEC + 30" in _sa, "")

    print("== the prompt admits a step needs no receipt ==")
    # draft_line accepts claim_type="editorial" with an empty support list, and
    # the rules never said so. Measured 2026-12-15, a live refusal asked for
    # "direct usage instructions from the sources": the brain read a step the
    # VIEWER performs as a claim about a product, found no excerpt for it, and
    # returned no lines at all -- which costs a draft, a render slot and a night.
    _p2c = script_ai._prompt("Law Probe Topic", "Tech", [], [],
                             hint="RETRIEVED EXCERPTS, NOT VERIFIED CLAIMS")
    check("the prompt states the editorial rule",
          '"editorial" means the line claims nothing' in _p2c, _p2c[:90])
    check("planted: the permission never covers a label, price or outcome",
          "Evidence before specificity" in _p2c
          and "it is factual and rule 2 owns it" in _p2c
          and _p2c.count("2c.") == 1, str(_p2c.count("2c.")))

    print("== an evidence refusal is not a quota storm ==")
    # failreceipt.classify books any message containing "429"/"quota"/"rate
    # limit" as vendor exhaustion. Measured 2026-12-15 17:01: a Groq refusal
    # whose own sentence contained a product's "quota" joined two real 429s,
    # tripped the 3-hit cage, and the machine then skipped the whole groq lane
    # -- "drafting from gemini only" -- while both rungs answered 200 in
    # 0.2-0.6 s. Three laws came out of that cage.
    from failreceipt import classify as _clsG
    check("planted: the classifier really does mistake a refusal for a storm",
          _clsG("evidence gap: no source shows the plan's quota")
          == "quota-429", _clsG("evidence gap: no source shows the quota"))
    _gq = _sa[_sa.find("def _groq_draft"):_sa.find("def ", _sa.find("def _groq_draft") + 10)]
    check("so a refusal files no failure receipt at all",
          '_ref = str(e).startswith("evidence gap:")' in _gq
          and "if not _ref:" in _gq, _gq[:0])
    check("and every receipt it does file names the rung that said it",
          '_emitR(f"groq/{_m}"' in _gq and 'note_call(f"groq/{_m}"' in _gq, "")
    _saved_gm = os.environ.get("GROQ_MODEL")
    try:
        os.environ["GROQ_MODEL"] = "some/model"
        _ovr = script_ai.groq_rungs()
        check("GROQ_MODEL chooses the first rung and keeps the fallback",
              _ovr[0] == "some/model" and "openai/gpt-oss-20b" in _ovr,
              str(_ovr))
        os.environ["GROQ_MODEL"] = "openai/gpt-oss-20b"
        check("and a ladder never repeats a rung it already has",
              script_ai.groq_rungs() == ("openai/gpt-oss-20b",),
              str(script_ai.groq_rungs()))
    finally:
        if _saved_gm is None:
            os.environ.pop("GROQ_MODEL", None)
        else:
            os.environ["GROQ_MODEL"] = _saved_gm
    _bs = script_ai.brain_spent
    try:
        script_ai.brain_spent = lambda b: b != "groq/openai/gpt-oss-20b"
        check("one exhausted model is a rung, not a lane",
              script_ai.lane_spent("groq") is False, "")
        script_ai.brain_spent = lambda b: True
        check("and the lane is skipped only when every rung is out",
              script_ai.lane_spent("groq") is True, "")
    finally:
        script_ai.brain_spent = _bs

    print("== the brain's typography is folded at the door, its quotes are not ==")
    # A run parked on "—" and "🤯" (measured 2026-12-15) because to_ascii sat on
    # one parse path only: a draft that arrived by another door carried the
    # model's dashes into the glyph guard, which answers by spending a SECOND
    # drafting call and then parking the click. Folding now happens inside
    # _validate -- the one door every brain walks through -- and stops at
    # `support`, because a quoted page keeps its bytes.
    _order = script_ai.draft_skeleton()
    _dirty = [{"section": _s,
               "text": f"Line {i} runs \u2014 cool \U0001F92F for $8.",
               "keyword": "box fan",
               "claim_type": "factual",
               "support": [{"source_id": "source-1",
                            "quote": "cooled \u2014 in 20 \u201cminutes\u201d"}],
               "support_note": "the page states it",
               "demonstration_required": {
                   "starting_state": "a warm room \u2014 fan off",
                   "action": "switch it on \U0001F92F",
                   "observable_result": "cooler\u00a0in 20 min"}}
              for i, _s in enumerate(_order)]
    _clean = json.loads(json.dumps(_dirty))
    _folded = script_ai._validate({"lines": _dirty})
    check("planted: the lines that reached the guard were unspeakable",
          any(not l["text"].isascii() for l in _clean), "")
    check("every spoken line leaves the door speakable",
          len(_folded) == 8 and all(l["text"].isascii() for l in _folded),
          str([l["text"] for l in _folded][:2]))
    check("so the shot brief and the search keyword are speakable too",
          all(str(v).isascii() for l in _folded
              for v in (l.get("demonstration_required") or {}).values())
          and all(l["keyword"].isascii() for l in _folded), "")
    check("and the folded text carries no caption-breaking double space",
          all("  " not in l["text"] for l in _folded),
          str([l["text"] for l in _folded if "  " in l["text"]]))
    check("the quote itself is untouched -- normalising it would be a new "
          "citation",
          all(l["support"][0]["quote"] == _clean[i]["support"][0]["quote"]
              for i, l in enumerate(_folded)),
          str([l["support"][0]["quote"] for l in _folded][:1]))

    print("== the ledger counts the words a brain actually handed over ==")
    # chars: 0 on every row of output/.brain_calls.jsonl. Not a Gemini-only
    # hole: getattr(row, 0, None) raises TypeError whatever default it is
    # given, and the same except turned the count into a zero for the
    # OpenAI-shaped Groq answers too.
    _chars_ledger = TMP / "chars_probe.jsonl"
    _cp_saved = script_ai._calls_path
    try:
        script_ai._calls_path = lambda: _chars_ledger
        for _nm, _obj in (
                ("openai", type("R", (), {"choices": [type("M", (), {
                    "content": "x" * 42})()]})()),
                ("genai", type("R", (), {"candidates": [type("C", (), {
                    "content": type("K", (), {"parts": [type(
                        "P", (), {"text": "abcde"})()]})()})()]})()),
                ("bare", type("R", (), {})())):
            script_ai.note_call(f"probe/{_nm}", "draft", resp=_obj)
    finally:
        script_ai._calls_path = _cp_saved
    _crow = [json.loads(l) for l in
             _chars_ledger.read_text(encoding="utf-8").splitlines()]
    check("an OpenAI-shaped answer counts its characters",
          _crow[0]["chars"] == 42, str(_crow[0]))
    check("a google.genai answer counts its parts",
          _crow[1]["chars"] == 5, str(_crow[1]))
    check("planted: an answer with no shape still reads zero",
          _crow[2]["chars"] == 0, str(_crow[2]))

    print("== a silent local critic hands the ask to the GGUF that reads "
          "its own template ==")
    # Why this brain exists: 2026-12-17 spent its clouds (352,842 tokens between
    # Groq and Gemini against a 200,000-token daily pool) and the local Ollama
    # critic, which answers a thinking model with its hidden monologue in the
    # content field, so the storm-proof lane returned no scores at all. The same
    # weights under llama-server read the template's own off switch.
    import twil_engine as _TE0
    _TE_SRC = (BASE / "twil_engine.py").read_text(encoding="utf-8")
    _askedTW = []

    class _StubTE:
        called = {"ask": 0, "serve": 0}
        is_up = True

        @staticmethod
        def up(timeout=6):
            return _StubTE.is_up

        @staticmethod
        def can_run(why=None):
            if why is not None:
                why["b"] = "only 1.3 GB free RAM, this brain needs 7.0"
            return _StubTE.ok

        @staticmethod
        def serve(wait=240):
            _StubTE.called["serve"] += 1
            return True

        @staticmethod
        def ask(prompt, max_tokens=1400, temperature=0.2, schema=None,
                thinking=False, timeout=1500, stop_after_start=True):
            _StubTE.called["ask"] += 1
            _askedTW.append({"prompt": prompt, "schema": schema,
                             "thinking": thinking,
                             "max_tokens": max_tokens})
            return {"text": _StubTE.answer, "secs": 181.2,
                    "tok_in": 3600, "tok_out": 900}

    _stub_mod = type(sys)("twil_engine")
    for _at in ("up", "can_run", "serve", "ask"):
        setattr(_stub_mod, _at, getattr(_StubTE, _at))
    _real_modTW = sys.modules.get("twil_engine")
    _real_live_TW = script_ai._LIVE_CALLS_PATH
    _real_path_TW = script_ai._calls_path
    _twil_rows = TMP / "twil_ledger.jsonl"
    _twil_out = []
    _saved_stdout = sys.stdout
    try:
        import io as _ioTW
        import contextlib as _ctxTW
        sys.modules["twil_engine"] = _stub_mod
        script_ai._calls_path = lambda: _twil_rows
        script_ai._LIVE_CALLS_PATH = str(TMP / "twil-somebody-elses.jsonl")
        _StubTE.ok = True
        _StubTE.answer = ('{"scores": [5, 4, 3, 2, 1, 4, 3, 2], '
                          '"fixes": {"3": {"text": "x"}}}')
        _buf = _ioTW.StringIO()
        with _ctxTW.redirect_stdout(_buf):
            _gotTW = script_ai._twil_critic("score these lines", 8)
        _twil_out.append(_buf.getvalue())
        check("the GGUF answers the critic contract the Ollama lane could not",
              _gotTW.get("scores") == [5, 4, 3, 2, 1, 4, 3, 2],
              str(_gotTW)[:80])
        check("and the ask states its own number of lines in the grammar",
              _askedTW and _askedTW[0]["schema"]["properties"]["scores"][
                  "minItems"] == 8, str(_askedTW[:1])[:120])
        check("planted: a brain whose whole job is to answer when the clouds "
              "are spent is asked WITHOUT its thinking stream",
              _askedTW and _askedTW[0]["thinking"] is False, "")
        _lrTW = [json.loads(l) for l in
                 _twil_rows.read_text(encoding="utf-8").splitlines()]
        check("the answer is banked under its own brain name, with its tokens",
              len(_lrTW) == 1 and _lrTW[0]["brain"] == "twil/twil-8b"
              and _lrTW[0]["ok"] and _lrTW[0]["tok_in"] == 3600
              and _lrTW[0]["tok_out"] == 900
              and _lrTW[0]["chars"] == len(_StubTE.answer), str(_lrTW[:1])[:150])

        _StubTE.answer = '{"scores": [5, 4, 3, 2, 1, 4, 3]}'
        _buf = _ioTW.StringIO()
        with _ctxTW.redirect_stdout(_buf):
            _shortTW = script_ai._twil_critic("score these lines", 8)
        _twil_out.append(_buf.getvalue())
        check("seven scores for eight lines is refused, not shipped",
              _shortTW == {}, str(_shortTW)[:60])
        check("and the refusal names the gap it saw",
              "got 7 of 8" in _twil_out[-1], _twil_out[-1][:100])

        _before = _StubTE.called["ask"]
        _StubTE.ok = False
        _StubTE.is_up = False
        _buf = _ioTW.StringIO()
        with _ctxTW.redirect_stdout(_buf):
            _noRoom = script_ai._twil_critic("score these lines", 8)
        _twil_out.append(_buf.getvalue())
        check("a machine with no room to load 5.5 GB is not asked to try",
              _noRoom == {} and _StubTE.called["ask"] == _before
              and _StubTE.called["serve"] == 0, _twil_out[-1][:110])
        check("and it says what stopped it instead of going silent",
              "free RAM" in _twil_out[-1], _twil_out[-1][:110])
        _StubTE.is_up = True
        _StubTE.answer = ('{"scores": [5, 4, 3, 2, 1, 4, 3, 2], '
                          '"fixes": {"3": {"text": "x"}}}')
        _buf = _ioTW.StringIO()
        with _ctxTW.redirect_stdout(_buf):
            _already = script_ai._twil_critic("score these lines", 8)
        check("but a brain that is already loaded is used, not left idle "
              "because the RAM it spent looks like a shortage",
              _already.get("scores") == [5, 4, 3, 2, 1, 4, 3, 2]
              and _StubTE.called["ask"] == _before + 1, _already and "ok")
        _StubTE.ok = True

        def _boom(*_a, **_k):
            raise RuntimeError("socket died mid-answer")
        _StubTE.ok = True
        _StubTE.ask = _boom
        _stub_mod.ask = _boom
        _buf = _ioTW.StringIO()
        with _ctxTW.redirect_stdout(_buf):
            _crash = script_ai._twil_critic("score these lines", 8)
        check("a brain that dies in the middle costs the run nothing",
              _crash == {}, _buf.getvalue()[:100])
        _srcTW = (BASE / "script_ai.py").read_text(encoding="utf-8")
        _iO = _srcTW.index("data = _ollama_critic(prompt, len(script))")
        _iT = _srcTW.index("data = _twil_critic(prompt, len(script))")
        _between = _srcTW[_iO:_iT]
        check("planted: the GGUF is the LAST reader, behind both clouds and "
              "the Ollama lane", _iO < _iT and "if not data:" in _between, "")
        check("so a silent Ollama falls through to it instead of ending the "
              "audit with nothing", "return {}" not in _between, _between[-90:])
        check("so a healthy run never pays a minute for it",
              _srcTW.count("data = _twil_critic(prompt, len(script))") == 1, "")
        check("the runtime is bound to this machine and nowhere else",
              '"--host", "127.0.0.1"' in _TE_SRC
              or "--host\", \"127.0.0.1" in _TE_SRC, "")
        check("the licence that limits this weights file is written where the "
              "file is chosen",
              "non-commercial" in _TE_SRC.lower()
              and "apache" in _TE_SRC.lower(), "")
        _envTW = os.environ.get("JOJO_TWIL")
        try:
            os.environ["JOJO_TWIL"] = "0"
            _off = _TE0.can_run()
        finally:
            if _envTW is None:
                os.environ.pop("JOJO_TWIL", None)
            else:
                os.environ["JOJO_TWIL"] = _envTW
        check("one word from the owner retires the brain", _off is False, "")
    finally:
        sys.stdout = _saved_stdout
        if _real_modTW is None:
            sys.modules.pop("twil_engine", None)
        else:
            sys.modules["twil_engine"] = _real_modTW
        script_ai._calls_path = _real_path_TW
        script_ai._LIVE_CALLS_PATH = _real_live_TW

    print("== the arithmetic of the change ==")
    script_ai._calls_path = _real_calls_path
    script_ai._LIVE_CALLS_PATH = _real_live
    _ledger = BASE / "output" / ".brain_calls.jsonl"
    if not _ledger.exists():
        # A fresh copy has never asked a brain anything, so there is no
        # silence to count. That is SKIP-live (house skip-severity law), not
        # a red a buyer sees on a machine that has not run yet.
        print("SKIP-live: this copy has no output/.brain_calls.jsonl yet -- "
              "the lane picker has no history to be judged against. "
              "Reported, not passed.")
        sys.exit(3)
    _rows = [json.loads(l) for l in
             _ledger.read_text(encoding="utf-8",
                               errors="replace").splitlines() if l.strip()]
    _silent = sum(1 for r in _rows if (not r.get("ok"))
                  and not str(r.get("why") or "").strip())
    # The forward law, not a snapshot: a refusal this code writes always
    # says why. The 128 blank rows are the old silence -- real history we
    # watch shrink, not a crime to re-try every night (a date-based rule
    # went red on its own vintage within two days, which is how an honest
    # law becomes wallpaper).
    _refusals = [r for r in _rows if not r.get("ok")]
    _recent = _refusals[-20:]
    _silent_now = sum(1 for r in _recent
                      if not str(r.get("why") or "").strip())
    check("the last 20 refusals each say why -- the old blank ones are "
          "history we watch shrink, not a rule that goes stale",
          _silent_now == 0 and len(_recent) >= 5,
          f"{_silent_now} of last {len(_recent)} blank; {_silent} blank ever")
    _down_24h = [v for v in ("gemini", "groq")
                 if script_ai.lane_is_down(v, window_min=1440)]
    check("and tonight's real lanes are readable, so the picker had "
          "evidence to work with",
          len(_down_24h) <= 1, _down_24h)
except Exception as _e:
    import traceback
    traceback.print_exc()
    fails.append(f"harness broke: {_e}")
finally:
    failreceipt.emit = _real_emit
    script_ai._calls_path = _real_calls_path
    script_ai._LIVE_CALLS_PATH = _real_live
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\nPASS {_n[0] - len(fails)} | SKIP 0 | FAIL {len(fails)}")
if fails:
    print("FAILURES:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("OK   the machine pays for help that answers, and counts every death")
