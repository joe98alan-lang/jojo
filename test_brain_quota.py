"""Brain-quota law: a vendor's own 429 clock is read correctly, banked,
honoured, and told to the owner. Offline: zero API calls, and the ledger
lives in a temp file so a live render's notes are never touched.
Exit codes (house skip-severity law): 0 pass, 1 fail.
TEST_FORCE_FAIL=1 forces one red (proves red blocks produce).
Run: python test_brain_quota.py
"""
import os
import pathlib as _pl
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:110])
    if not cond:
        fails.append(name)


import script_ai as sa

# This file tests the CLOUD quota law, and its own docstring promises
# "zero API calls". Since 2026-11-06 the laptop has a brain of its own, and
# a live qwen3:4b answers a translation ask in 45-180 s — which made two of
# the checks below measure the local model instead of the vendor clock they
# were written to test. Pinning the local lane out is what the file always
# meant; the local brain has its own tests in test_local_critic_lane.py.
sa._OLLAMA_OFF["down"] = True

GEM = ("429 RESOURCE_EXHAUSTED. {'error': {'message': 'You exceeded your "
       "current quota. Generate content requests per day limit exceeded on "
       "Free Tier. Please retry in 4h53m3.532067819s.', 'details': ["
       "{'@type': 'type.googleapis.com/google.rpc.RetryInfo', "
       "'retryDelay': '17583s'}]}}")
TPD = ("Error code: 429 - {'error': {'message': 'Rate limit reached for "
       "model `openai/gpt-oss-120b` on tokens per day (TPD): Limit 200000, "
       "Used 199899, Requested 728. Please try again in 6m49.551s.'}}")
RPM = ("Error code: 429 - {'error': {'message': 'Rate limit reached for "
       "requests per minute (RPM): Limit 30, Used 30. Please try again in "
       "19.973s.'}}")

check("Gemini day window -> seconds", sa._retry_secs(GEM) == 17583,
      str(sa._retry_secs(GEM)))
check("Groq TPD prose 6m49s -> 409", sa._retry_secs(TPD) == 409,
      str(sa._retry_secs(TPD)))
check("Groq RPM prose 19.9s -> 19", sa._retry_secs(RPM) == 19,
      str(sa._retry_secs(RPM)))
check("no clock -> 0", sa._retry_secs("boom") == 0)
check("None never raises", sa._retry_secs(None) == 0
      and sa._retry_hint(None) == "")
check("day cap named", "daily cap" in sa._retry_hint(GEM),
      sa._retry_hint(GEM))
check("minute window not called a day", "daily" not in sa._retry_hint(RPM),
      sa._retry_hint(RPM))

# --- ledger, in a temp file so a live render keeps its own notes --------
_tmp = _pl.Path(BASE) / "scratch" / "_quota_test.json"
_tmp.parent.mkdir(parents=True, exist_ok=True)
_env_keep = {k: os.environ.get(k) for k in ("AR_GEMINI_ONLY", "GROQ_API_KEY")}
_real = sa._quota_path
# brain_spent now also honours the vendor cage, which normally lives in the
# real output/.quota_freeze.json. A test that reads the live cage inherits
# whatever today's weather did to it, and then measures the day instead of
# the law -- point it at a file that does not exist (fail open).
_real_fp = sa._freeze_path
_no_cage = _tmp.parent / "_no_such_cage.json"
sa._quota_path = lambda: _tmp
sa._freeze_path = lambda: _no_cage
try:
    if os.path.exists(_tmp):
        _tmp.unlink(missing_ok=True)
    sa.note_quota("gemini-3.5-flash", RuntimeError(GEM))
    sa.note_quota("groq", RuntimeError(TPD))
    sa.note_quota("ollama", RuntimeError(RPM))
    check("day cap banked", sa.brain_spent("gemini-3.5-flash") is True)
    check("TPD banked (sliding day)", sa.brain_spent("groq") is True)
    check("a 19s blip is not banked", sa.brain_spent("ollama") is False,
          "RPM must not silence a brain")
    _n = sa.quota_note()
    check("note names the brain and the clock",
          "gemini-3.5-flash" in _n and "answers again" in _n, _n)
    import json as _j
    _d = _j.loads(_tmp.read_text(encoding="utf-8"))
    # One free key, several aliases: the cap is banked on the account too,
    # so an alias that never answered is not offered into the same 429.
    check("the account the key belongs to is banked with the alias",
          "gemini" in _d, str(sorted(_d)))
    _d["gemini-3.5-flash"]["until"] = time.time() - 5
    _tmp.write_text(_j.dumps(_d), encoding="utf-8")
    check("an alias still under its account cap stays out of the race",
          sa.brain_spent("gemini-flash-latest") is True)
    _d = _j.loads(_tmp.read_text(encoding="utf-8"))
    for _k in ("gemini", "gemini-3.5-flash"):
        if _k in _d:
            _d[_k]["until"] = time.time() - 5
    _tmp.write_text(_j.dumps(_d), encoding="utf-8")
    check("window reopened -> brain is usable again",
          sa.brain_spent("gemini-3.5-flash") is False)
    check("expired note leaves the sentence",
          "gemini-3.5-flash" not in sa.quota_note(), sa.quota_note())
    _junk = _pl.Path(BASE) / "scratch" / "_quota_junk.json"
    _junk.write_text("{not json", encoding="utf-8")
    sa._quota_path = lambda: _junk
    check("unreadable ledger fails open",
          sa.brain_spent("groq") is False and sa.quota_note() == "")
    _junk.unlink(missing_ok=True)
    # A spent lane must be skipped WITHOUT a network call.
    sa._quota_path = lambda: _tmp
    # Seeded the way a real refusal writes the ledger -- the alias that
    # refused plus the short account echo -- not by hand. The hand-written
    # version named two aliases and no account, so the THIRD name in MODELS
    # walked into a real request and this check was timed on network latency
    # while claiming "without dialling" (caught 2026-12-15 07:44 by pinning
    # the transport: dials=1, 2.1s of live round-trip inside a file whose
    # docstring promises zero API calls).
    _tmp.write_text("{}", encoding="utf-8")
    for _mn in sa.MODELS:
        sa.note_quota(_mn, RuntimeError(GEM))
    os.environ["AR_GEMINI_ONLY"] = "1"
    os.environ["GROQ_API_KEY"] = ""
    # "without dialling" has to be counted, not timed. The old bound was 3.0s
    # against a 2.1s machine: on 2026-12-15 07:42 the same code read red once
    # and green twice, which trains everyone to ignore a red. The transport is
    # pinned with a counter now, so a banked lane that dials is a number.
    _dials = []

    class _DialClient:
        def __init__(self, *a, **k):
            _dials.append(str(a) + str(sorted(k)))
            raise AssertionError("a banked lane dialled the vendor")

    _keep_g0 = {m: sys.modules.get(m) for m in ("google", "google.genai")}
    import types as _ty0
    _pkg0 = _ty0.ModuleType("google")
    _mod0 = _ty0.ModuleType("google.genai")
    _mod0.Client = _DialClient
    _pkg0.genai = _mod0
    sys.modules["google"] = _pkg0
    sys.modules["google.genai"] = _mod0
    _t0 = time.time()
    try:
        _r = sa.translate_fast(["I made $40 in two hours."], "ar", budget=30)
    finally:
        for _m0, _v0 in _keep_g0.items():
            if _v0 is None:
                sys.modules.pop(_m0, None)
            else:
                sys.modules[_m0] = _v0
    _el = time.time() - _t0
    check("spent lane skipped without dialling",
          _r is None and not _dials and _el < 8.0,
          f"{_el:.1f}s dials={len(_dials)}")
    os.environ.pop("AR_GEMINI_ONLY", None)
finally:
    sa._quota_path = _real
    sa._freeze_path = _real_fp
    _tmp.unlink(missing_ok=True)


# --- the vendor cage law (2026-11-03): rest by the clock, and obey it ----
# The old rule froze a vendor for a flat 24 hours and rewrote that expiry
# to now+24h on every later refusal -- while nothing on the call path ever
# read the cage. So the machine knocked on a dead quota all day, each knock
# pushed the fence out again, and a busy afternoon silenced both brains
# until the next day. That is what "jojo can't generate any video" was.
import json as _j2
import failreceipt as fr

_cdir = _pl.Path(BASE) / "scratch" / "_cage_test"
(_cdir / "output").mkdir(parents=True, exist_ok=True)
_cfp = _cdir / "output" / ".quota_freeze.json"
_clog = _cdir / "output" / ".quota_log.jsonl"
_keep_paths = (fr.BASE, fr.RECEIPTS)
_keep_fp = sa._freeze_path
fr.BASE = str(_cdir)
fr.RECEIPTS = str(_cdir / "output" / ".fail_receipts.jsonl")
try:
    def _seed(provider, n=3, at=None):
        with open(_clog, "w", encoding="utf-8") as _f:
            for _ in range(n):
                _f.write(_j2.dumps({"at": at or time.time(),
                                    "provider": provider}) + "\n")
        if _cfp.exists():
            _cfp.unlink()

    def _cage(provider):
        return float(((_j2.loads(_cfp.read_text(encoding="utf-8"))
                        .get("frozen") or {}).get(provider) or {})
                     .get("until") or 0)

    _seed("groq")
    _t = time.time()
    fr.emit("groq", "429 rate limit reached. Please try again in 6m49.551s.")
    _c1 = _cage("groq")
    check("cage length is the clock the vendor showed, not a day",
          380 <= _c1 - _t <= 430, f"{_c1 - _t:.0f}s")

    _seed("gemini")
    _t = time.time()
    fr.emit("gemini", "429 RESOURCE_EXHAUSTED. You exceeded your current "
                      "quota, please check your plan and billing details.")
    _c2 = _cage("gemini")
    check("no clock offered: rest an hour, not a day",
          3500 <= _c2 - _t <= 3700, f"{_c2 - _t:.0f}s")
    # The runaway branch: a second hit naming no clock must leave the fence
    # exactly where it is.
    fr.emit("gemini", "429 RESOURCE_EXHAUSTED. You exceeded your current "
                      "quota, please check your plan and billing details.")
    _c3 = _cage("gemini")
    check("a repeat hit with no clock does NOT re-arm the cage",
          abs(_c3 - _c2) < 1.0, f"moved {(_c3-_c2):+.1f}s")
    # Fresher evidence from the vendor may shorten the cage.
    fr.emit("gemini", "429 per day limit exceeded. Please retry in 90s.")
    _c4 = _cage("gemini")
    check("a shorter clock the vendor just gave is believed",
          80 <= _c4 - time.time() <= 120, f"{_c4 - time.time():.0f}s")

    _seed("youtube")
    _t = time.time()
    fr.emit("youtube", "429 quota exhausted")
    _c5 = _cage("youtube")
    check("the upload side still gets the hard 24h rest",
          86300 <= _c5 - _t <= 86460, f"{(_c5-_t)/3600:.1f}h")

    # And the cage is obeyed: a caged brain is not dialled.
    _seed("gemini")
    fr.emit("gemini", "429 RESOURCE_EXHAUSTED. current quota.")
    sa._quota_path = lambda: _cdir / "output" / ".brain_empty.json"
    sa._freeze_path = lambda: _cfp
    check("caged gemini alias is refused without a request",
          sa.brain_spent("gemini-3.5-flash") is True)
    check("a brain under no cage still answers",
          sa.brain_spent("claude-free") is False)
    # Whole lane caged -> the translator gives up in milliseconds instead of
    # burning four tiers for twelve minutes (the original complaint shape).
    _d = _j2.loads(_cfp.read_text(encoding="utf-8"))
    _d["frozen"]["groq"] = {"hits": 3, "until": time.time() + 3600}
    _cfp.write_text(_j2.dumps(_d), encoding="utf-8")
    sa._quota_path = lambda: _cdir / "output" / ".brain_empty.json"
    _t0 = time.time()
    _r = sa.translate_fast(["I made $40 in two hours."], "ar", budget=20)
    check("caged lanes skip without dialling",
          _r is None and (time.time() - _t0) < 5.0,
          f"{time.time()-_t0:.1f}s")
    # An account-wide refusal must bank the account, not just the alias
    # that happened to answer: the ladder offers several names per key.
    _tmp.write_text("{}", encoding="utf-8")
    sa._freeze_path = lambda: _no_cage
    sa.note_quota("gemini-3.5-flash", RuntimeError(GEM))
    check("day cap banks the account too, so the sibling alias is skipped",
          sa.brain_spent("gemini-flash-latest") is True)
    sa.note_quota("openai", RuntimeError("429 RESOURCE_EXHAUSTED. You "
                                         "exceeded your current quota, "
                                         "please check your plan and billing "
                                         "details."))
    check("a day cap with no clock banks an hour instead of nothing",
          sa.brain_spent("openai") is True,
          "until=0 read as 'never spent' and the machine knocked all day")
    # --- THE ECHO IS A SHIELD, NOT A SENTENCE (2026-12-15) -----------------
    # Measured 07:18 and 07:40 the same morning: gemini-3.5-flash returned a
    # bare "You exceeded your current quota" (no model named) while
    # gemini-3.5-flash-lite answered the SAME key in 0.8s. The account-level
    # bank inherited the refusing model's full hour, so brain_spent() called
    # every alias spent, the facts lane and the critic found no cloud brain,
    # and four topics parked with "no supporting excerpts retrieved" while a
    # healthy tier sat silenced. The cascade must stop the alias-storm (law
    # above) and must NOT sentence the siblings for the refusing model's rest.
    _tmp.write_text("{}", encoding="utf-8")
    sa._quota_path = lambda: _tmp
    sa._freeze_path = lambda: _no_cage
    sa.note_quota("gemini-3.5-flash", RuntimeError(GEM))
    _led = _j2.loads(_tmp.read_text(encoding="utf-8"))
    _nowQ = time.time()
    check("the refusing model keeps the rest the vendor showed it",
          _led["gemini-3.5-flash"]["secs"] == 17583,
          str(_led["gemini-3.5-flash"]["secs"]))
    check("the sibling echo is short enough to re-offer a healthy tier",
          0 < (_led["gemini"]["until"] - _nowQ) <= sa.VENDOR_ECHO_SEC + 1,
          f"{_led['gemini']['until'] - _nowQ:.0f}s vs cap "
          f"{sa.VENDOR_ECHO_SEC}s")
    check("an echo says who refused, so the audit can tell the two apart",
          _led["gemini"].get("echo") == "gemini-3.5-flash"
          and "echo of gemini-3.5-flash" in str(_led["gemini"].get("why")),
          str(_led["gemini"].get("echo")))
    check("inside the echo a same-tier alias is still skipped",
          sa.brain_spent("gemini/gemini-3.5-flash") is True,
          "2026-11-03: the identical 429 walked in one label apart")
    check("and a different tier under the same key keeps answering",
          sa.brain_spent("gemini-3.5-flash-lite") is False,
          "2026-12-15: lite answered the refused key in 0.8s, twice")
    _led["gemini"]["until"] = _nowQ - 1
    _tmp.write_text(_j2.dumps(_led), encoding="utf-8")
    check("when the echo expires the same-tier sibling is back too",
          sa.brain_spent("gemini-flash-latest") is False,
          "ten minutes of shield, not the refusing model's hour")
    check("and the model that actually refused stays banked for its rest",
          sa.brain_spent("gemini-3.5-flash") is True)
    # The other shape writes no echo at all: a refusal that names its model is
    # a fact about that model (measured 2026-11-03, Arabic edition).
    _tmp.write_text("{}", encoding="utf-8")
    sa.note_quota("gemini-3.5-flash",
                  RuntimeError("429. Rate limit reached for model "
                               "`gemini-3.5-flash` on requests per day on "
                               "Free Tier. Please retry in 4h53m."))
    _led2 = _j2.loads(_tmp.read_text(encoding="utf-8"))
    check("a model-named cap banks no account echo",
          "gemini" not in _led2 and "gemini-3.5-flash" in _led2,
          str(sorted(_led2)))
    # --- ONE CAPABILITY REFUSED IS NOT THE MODEL SPENT (2026-12-15) ---------
    # research_engine's facts lane is the only place that asks Gemini for a
    # search-GROUNDED answer, and grounding has its own free-tier ceiling.
    # Measured 16:02: gemini-3.5-flash-lite refused the grounded call in 0.2s
    # and answered a plain chat ask on the same key in 2.1s -- but the lane
    # banked the bare model name for an hour, so the drafting path read
    # "Brain gemini has no quota left today -- drafting from groq only" and the
    # series delivered 0/4. The lane now banks "<model>+search" and nothing
    # else: same shield against the storm, no verdict on the model's health.
    _tmp.write_text("{}", encoding="utf-8")
    sa.note_quota("gemini-3.5-flash+search", RuntimeError(GEM))
    _led3 = _j2.loads(_tmp.read_text(encoding="utf-8"))
    check("the grounded refusal banks only the grounded ask",
          sa.brain_spent("gemini-3.5-flash+search") is True
          and sa.brain_spent("gemini-3.5-flash") is False,
          str(sorted(_led3)))
    check("a capability bank never claims the account",
          "gemini" not in _led3, str(sorted(_led3)))
    check("and it re-probes on the short clock, not the vendor's day",
          0 < int(_led3["gemini-3.5-flash+search"]["secs"])
          <= sa.VENDOR_ECHO_SEC,
          str(_led3["gemini-3.5-flash+search"]["secs"]))
    # The other direction: a model whose DAY is truly gone must not be walked
    # into again through a capability door.
    _tmp.write_text("{}", encoding="utf-8")
    sa.note_quota("gemini-3.5-flash", RuntimeError(GEM))
    check("a spent model is still skipped by the facts lane's own check",
          sa.brain_spent("gemini-3.5-flash") is True
          and sa.brain_spent("gemini-3.5-flash+search") is False,
          "the lane asks both names; only the plain one is banked")
    # --- A LANE IS OUT ONLY WHEN EVERY RUNG IS OUT --------------------------
    # The drafting race names its lanes by account, so brain_spent("gemini")
    # was the gate -- and one model's 429 (echoed onto the account key) dropped
    # the whole lane, including the lite rung that answers in 2s. Measured
    # 2026-12-15 16:12: "Brain gemini has no quota left today -- drafting from
    # groq only", series delivered 0/4.
    _tmp.write_text("{}", encoding="utf-8")
    sa.note_quota("gemini-3.5-flash", RuntimeError(GEM))
    sa.note_quota("gemini-flash-latest", RuntimeError(GEM))
    check("one dead rung does not bench the lane",
          sa.lane_spent("gemini") is False
          and sa.brain_spent("gemini-3.5-flash-lite") is False,
          str(sa.quota_note())[:70])
    for _m in sa.MODELS:
        sa.note_quota(_m, RuntimeError(GEM))
    check("a lane with no answering rung is benched",
          sa.lane_spent("gemini") is True)
    check("a single-name lane still answers for itself",
          sa.lane_spent("groq") is False and sa.lane_spent("") is False)
    _srcq = open(os.path.join(BASE, "script_ai.py"), encoding="utf-8").read()
    check("the drafting race benches lanes, not rung names",
          "_spent = [v for v in _lanes if lane_spent(v)]" in _srcq)
    # --- A CAGE MAY NOT SENTENCE A TIER IT NEVER SAW (2026-12-16) ------------
    # The lane rule above reads the QUOTA ledger. The other door into
    # brain_spent is failreceipt's vendor cage, and script_ai files every
    # Gemini refusal under the bare word "gemini" -- so four refusals from the
    # full tier, whose day was genuinely gone, froze a lite tier that had never
    # refused anything. Measured 2026-12-16 01:52 on the live ship shift: the
    # cage was still on for 47 minutes, .brain_quota.json had no lite entry at
    # all, and the race dialled groq alone; the shift's drafts came off weak
    # rungs and every topic parked.
    _cag = _tmp.parent / "_cage_tier_test.json"
    _keep_cag = sa._freeze_path
    try:
        _tmp.write_text("{}", encoding="utf-8")
        sa._freeze_path = lambda: _cag
        _cag.write_text(_j2.dumps({"frozen": {
            "gemini": {"hits": 4, "until": time.time() + 2400}}}),
            encoding="utf-8")
        check("planted: a cage that cannot name its source keeps full reach",
              sa.brain_spent("gemini-3.5-flash-lite") is True,
              "an account-wide refusal is still account-wide")
        _tmp.write_text(_j2.dumps({"gemini": {
            "daily": True, "until": time.time() + 2400, "secs": 2400,
            "echo": "gemini-3.5-flash"}}), encoding="utf-8")
        check("a cage earned by the full tier leaves the lite rung in the race",
              sa.brain_spent("gemini-3.5-flash-lite") is False
              and sa.brain_spent("gemini-3.5-flash") is True,
              "2026-12-16: 47 minutes of cage on a tier that never refused")
        check("so the lane is dialled again while the refused tier rests",
              sa.lane_spent("gemini") is False, str(sa.quota_note())[:70])
        _cag.write_text(_j2.dumps({"frozen": {
            "groq/openai/gpt-oss-20b": {"hits": 3,
                                         "until": time.time() + 600}}}),
            encoding="utf-8")
        _tmp.write_text(_j2.dumps({"groq": {
            "daily": True, "until": time.time() + 2400, "secs": 2400,
            "echo": "openai/gpt-oss-120b"}}), encoding="utf-8")
        check("a cage that names a MODEL is not diluted by the tier rule",
              sa.brain_spent("groq/openai/gpt-oss-20b") is True,
              "the rung that said no keeps its own lock")
        check("and the tier rule never invents a source for another vendor",
              sa._cage_source("ollama") == "", str(sa._cage_source("ollama")))
    finally:
        sa._freeze_path = _keep_cag
        _cag.unlink(missing_ok=True)
    _tmp.write_text("{}", encoding="utf-8")
    # The critic's own second brain has to bank what it watched. Measured
    # 2026-11-03 (Egyptian GoDaddy run): Groq refused for 355s, the critic
    # asked itself "is there a rival?" -- and answered yes, because the
    # fifteen-hour Gemini cap it had just been shown in the SAME call was
    # never written to the ledger. It skipped the wait, got the 429 it had
    # already seen, and parked a drafted script on an unjudged score.
    _tmp.write_text("{}", encoding="utf-8")
    sa._quota_path = lambda: _tmp
    sa._freeze_path = lambda: _no_cage

    class _FakeChats:
        def create(self, *a, **k):
            return self

        def send_message(self, *a, **k):
            raise RuntimeError(GEM)

    class _FakeClient:
        def __init__(self, *a, **k):
            self.chats = _FakeChats()

    import types as _ty
    _keep_mods = {m: sys.modules.get(m)
                  for m in ("google", "google.genai")}
    _pkg = _ty.ModuleType("google")
    _mod = _ty.ModuleType("google.genai")
    _mod.Client = _FakeClient
    _pkg.genai = _mod
    sys.modules["google"] = _pkg
    sys.modules["google.genai"] = _mod
    _keep_avail = (sa.available, sa.api_key)
    sa.available = lambda: True
    sa.api_key = lambda: "key the fake never dials"
    sa._CRITIC_CALLS = 0          # a fresh run gets a fresh call budget
    try:
        sa.audit_script([{"section": "hook", "text": "Does it answer?"},
                         {"section": "method", "text": "Open the help page."}],
                        "24:7 Support", niche="Business")
    finally:
        for _m, _v in _keep_mods.items():
            if _v is None:
                sys.modules.pop(_m, None)
            else:
                sys.modules[_m] = _v
        sa.available, sa.api_key = _keep_avail
    check("a cap the critic watched is banked, so the next Groq window "
          "is worth waiting out",
          sa.brain_spent("gemini-3.5-flash") is True,
          "the wait-out decision saw a rival that did not exist")
    check("and the sibling alias under the same key is banked too",
          sa.brain_spent("gemini-flash-latest") is True)

    # The critic's own ceiling. Measured 2026-11-03: a Gemini 503 retried
    # inside send_message for minutes at a time, the critic lane called the
    # same two aliases twelve times in one run, and the stage clock charged
    # all of it as work -- 421s "worked" for a script that was already
    # written. Two laws: a call that does not answer gives up on the
    # ceiling, and a model the server refused twice is not asked again.
    class _SlowChats:
        calls = 0

        def create(self, *a, **k):
            return self

        def send_message(self, *a, **k):
            _SlowChats.calls += 1
            time.sleep(30)
            return ""

    class _SlowClient:
        def __init__(self, *a, **k):
            self.chats = _SlowChats()

    _tmp.write_text("{}", encoding="utf-8")
    sa._quota_path = lambda: _tmp
    sa._freeze_path = lambda: _no_cage
    sa._CRITIC_CALLS = 0          # a fresh run gets a fresh call budget
    sa._CRITIC_DOWN.clear()
    sa._CRITIC_OFF.clear()
    _keep_ceiling = sa.CRITIC_CALL_CEILING_SEC
    sa.CRITIC_CALL_CEILING_SEC = 1.0
    _keep_mods2 = {m: sys.modules.get(m)
                   for m in ("google", "google.genai")}
    _pkg2 = _ty.ModuleType("google")
    _mod2 = _ty.ModuleType("google.genai")
    _mod2.Client = _SlowClient
    _pkg2.genai = _mod2
    sys.modules["google"] = _pkg2
    sys.modules["google.genai"] = _mod2
    _keep_avail2 = (sa.available, sa.api_key)
    sa.available = lambda: True
    sa.api_key = lambda: "key the fake never dials"
    try:
        _t0c = time.time()
        for _ in (1, 2, 3):
            sa.audit_script([{"section": "hook", "text": "Does it answer?"},
                             {"section": "method",
                              "text": "Open the help page."}],
                            "24:7 Support", niche="Business")
        _elc = (time.time() - _t0c) / 3.0
    finally:
        sa.CRITIC_CALL_CEILING_SEC = _keep_ceiling
        sa.available, sa.api_key = _keep_avail2
        for _m, _v in _keep_mods2.items():
            if _v is None:
                sys.modules.pop(_m, None)
            else:
                sys.modules[_m] = _v
    check("a critic call that never answers gives up on its ceiling",
          _elc < 12.0, f"{_elc:.1f}s per pass")
    # Two strikes per alias, then silence: three critic passes in one run
    # cost four requests, not six, and every pass after that costs none.
    check("and a model the server refused twice is retired, not walked "
          "into again", _SlowChats.calls == 2 * len(sa.MODELS),
          f"{_SlowChats.calls} calls over 3 passes for "
          f"{len(sa.MODELS)} aliases")
finally:
    fr.BASE, fr.RECEIPTS = _keep_paths
    sa._freeze_path = _keep_fp
    sa._quota_path = _real
    for _f in (_cfp, _clog,
               _cdir / "output" / ".fail_receipts.jsonl", _tmp):
        try:
            if _f.exists():
                _f.unlink()
        except OSError:
            pass
    # A test that leaks env poisons every test that follows it in the same
    # run_tests.py process.
    for _k, _v in _env_keep.items():
        if _v is None:
            os.environ.pop(_k, None)
        else:
            os.environ[_k] = _v

# --- the day is gone, whatever the vendor's clock says (2026-11-03) -------
# Measured live in the Egyptian GoDaddy run: Groq refused a critic-sized call
# with "on tokens per day (TPD): Limit 200000, Used 199956, Requested 511.
# Please try again in 3m21.744s". The lane banked that sliver as if the door
# reopened, slept it, and knocked again -- and every knock re-arms the vendor
# cage that shuts GEMINI too, so 20 + 16 knocks later both brains sat in a
# rolling 24h lockout and the run had slept 574s for one ~500-token verdict.
# Three laws: read the vendor's own arithmetic, honour the ledger instead of
# the sliver, and stop paying cloud calls for a verdict this run cannot get.
SPENT = ("Error code: 429 - {'error': {'message': 'Rate limit reached for "
         "model `openai/gpt-oss-120b` in organization `org_x` service tier "
         "`on_demand` on tokens per day (TPD): Limit 200000, Used 199956, "
         "Requested 511. Please try again in 3m21.744s.'}}")
ROOMY = ("Error code: 429 - {'error': {'message': 'Rate limit reached for "
         "model `openai/gpt-oss-120b` on tokens per day (TPD): Limit 200000, "
         "Used 40000, Requested 511. Please try again in 3m21.744s.'}}")

check("the vendor's own arithmetic is read out of the body",
      sa.day_headroom(SPENT) == (200000, 199956, 511),
      str(sa.day_headroom(SPENT)))
check("44 tokens of headroom against a 511-token call is a spent day",
      sa.day_is_gone(SPENT) is True)
check("a day that can still answer is not written off",
      sa.day_is_gone(ROOMY) is False)
check("a per-minute refusal is never read as a lost day",
      sa.day_is_gone(RPM) is False)
check("a number-free day refusal makes no arithmetic judgement",
      sa.day_is_gone("429 per day limit exceeded on Free Tier. Please retry "
                     "in 90s.") is False)

_q3 = _pl.Path(BASE) / "scratch" / "_quota_day_test.json"
_fp3 = sa._quota_path
_env3 = os.environ.get("GROQ_API_KEY")
_slept = []


class _LaneGroq:
    """The critic's first brain, as a counter that always refuses."""
    calls = 0
    raises = SPENT

    class _C:
        def create(self, *a, **k):
            _LaneGroq.calls += 1
            raise RuntimeError(_LaneGroq.raises)

    def __init__(self, *a, **k):
        self.chat = _NS()
        self.chat.completions = _LaneGroq._C()


class _NS:
    pass


class _LaneGem:
    calls = 0

    def __init__(self, *a, **k):
        pass

    @property
    def chats(self):
        class _Ch:
            def create(self, *a, **k):
                return self

            def send_message(self, *a, **k):
                _LaneGem.calls += 1
                raise RuntimeError(GEM)
        return _Ch()


import types as _ty3
_gpkg3 = _ty3.ModuleType("groq")
_gpkg3.Groq = _LaneGroq
_upkg3 = _ty3.ModuleType("google")
_umod3 = _ty3.ModuleType("google.genai")
_umod3.Client = _LaneGem
_upkg3.genai = _umod3
_keep3 = {m: sys.modules.get(m) for m in ("groq", "google", "google.genai")}
_keepfn3 = (sa._brain_sleep, sa._local_critic_ready, sa._ollama_critic,
            sa.available, sa.api_key, sa.CRITIC_CALLS_PER_RUN)
try:
    sa._quota_path = lambda: _q3
    sa._freeze_path = lambda: _no_cage
    sys.modules["groq"] = _gpkg3
    sys.modules["google"] = _upkg3
    sys.modules["google.genai"] = _umod3
    sa._brain_sleep = lambda s, w="": _slept.append(float(s))
    sa._local_critic_ready = lambda: False
    sa._ollama_critic = lambda *a, **k: {}
    sa.available = lambda: True
    sa.api_key = lambda: "key the fakes never dial"
    os.environ["GROQ_API_KEY"] = "test key the fake answers for"
    _draft = [{"section": "hook", "text": "Does it answer in 7 minutes?"},
              {"section": "method", "text": "Open the help page."}]

    # (A) a brain the ledger already refused is skipped, not knocked.
    import json as _j3
    import time as _t3
    _q3.write_text(_j3.dumps({
        "groq": {"daily": True, "until": _t3.time() + 3600, "secs": 3600},
        "gemini": {"daily": True, "until": _t3.time() + 3600, "secs": 3600},
        "gemini-3.5-flash": {"daily": True,
                             "until": _t3.time() + 3600, "secs": 3600},
        "gemini-flash-latest": {"daily": True,
                                "until": _t3.time() + 3600, "secs": 3600}}),
        encoding="utf-8")
    sa._CRITIC_CALLS = 0
    _slept.clear()
    _LaneGroq.calls = _LaneGem.calls = 0
    _t0d = time.time()
    _rd = sa.audit_script(_draft, "24:7 Support", niche="Business")
    _eld = time.time() - _t0d
    check("a fully spent cloud returns no verdict, quickly", _rd == {},
          str(_rd)[:80])
    check("a ledger-spent Groq is never dialled", _LaneGroq.calls == 0,
          f"{_LaneGroq.calls} calls")
    check("a ledger-spent Gemini is never dialled", _LaneGem.calls == 0,
          f"{_LaneGem.calls} calls")
    check("and nothing slept", _slept == [] and _eld < 5.0,
          f"slept {_slept} in {_eld:.1f}s")

    # (B) the sliver is not slept when the day is banked behind it.
    _q3.write_text("{}", encoding="utf-8")
    sa._CRITIC_CALLS = 0
    sa._CRITIC_DOWN.clear()
    sa._CRITIC_OFF.clear()
    _slept.clear()
    _LaneGroq.calls = 0
    _LaneGem.calls = 0
    _t0d = time.time()
    sa.audit_script(_draft, "24:7 Support", niche="Business")
    _eld = time.time() - _t0d
    check("a real day refusal is banked as a day, not as its own clock",
          sa.banked_left("groq") >= 3000, f"{sa.banked_left('groq')}s")
    check("the run did not sleep through the vendor's 201s sliver",
          not any(_x > 120 for _x in _slept), f"slept {_slept}")

    # (C) the per-run cloud budget: three critic passes may not become nine
    # rounds x three attempts x two aliases.
    _q3.write_text("{}", encoding="utf-8")
    sa._CRITIC_CALLS = 0
    sa.CRITIC_CALLS_PER_RUN = 3
    sa.available = lambda: False          # only the first brain is dialled
    _slept.clear()
    _LaneGroq.calls = 0
    _LaneGroq.raises = "boom"             # no clock, so nothing is banked
    for _ in (1, 2, 3):
        sa.audit_script(_draft, "24:7 Support", niche="Business")
    check("a run stops paying for a verdict past its cloud budget",
          _LaneGroq.calls == 3 and sa.critic_calls_used() == 3,
          f"{_LaneGroq.calls} calls over 3 passes")
finally:
    sa._quota_path = _fp3
    sa._brain_sleep, sa._local_critic_ready = _keepfn3[0], _keepfn3[1]
    sa._ollama_critic, sa.available = _keepfn3[2], _keepfn3[3]
    sa.api_key = _keepfn3[4]
    sa.CRITIC_CALLS_PER_RUN = _keepfn3[5]
    sa._CRITIC_CALLS = 0
    sa._CRITIC_DOWN.clear()
    sa._CRITIC_OFF.clear()
    for _m, _v in _keep3.items():
        if _v is None:
            sys.modules.pop(_m, None)
        else:
            sys.modules[_m] = _v
    if _env3 is None:
        os.environ.pop("GROQ_API_KEY", None)
    else:
        os.environ["GROQ_API_KEY"] = _env3
    try:
        if _q3.exists():
            _q3.unlink()
    except OSError:
        pass

if os.getenv("TEST_FORCE_FAIL", "") == "1":
    check("forced red (proves red blocks produce)", False, "TEST_FORCE_FAIL")

print("FAILURES:", fails if fails else "none — brain-quota law holds")
sys.exit(1 if fails else 0)
