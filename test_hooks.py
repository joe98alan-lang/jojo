"""P8: the hook lab answers to one rule, and the new rules are measured
before they are allowed to park anything.

Written against what was found on 2026-11-03: two scoring implementations
(hook_factory and arabic_hook_factory) disagreed with each other and one of
them printed DEBUG lines into the owner's console; the Arabic twin of the
gate could not read an English topic, so a cross-tongue hook failed a word
test nobody could pass; 48 shapes were ranked by taste with no tag for what
kind of promise each one was; and the join that already sat in
outcomes.jsonl (hook line vs early-watch retention) had never been computed,
so no hook rule had ever earned a tooth. Every check here is either the
duplicate being gone, the rule reading all three tongues, or a new rule
proving it stays reported-only until the join shows lift.

Run: python test_hooks.py (exit 0 = pass).
"""
import ast
import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
os.environ["JOJO_TEST"] = "1"

TMP = Path(tempfile.mkdtemp(prefix="jojo_hooks_"))
# A private state dir, set before anything imports research_engine. Measured
# 2026-12-16: run_tests.py gives every suite its own empty JOJO_STATE_DIR, and
# this suite read the owner's live shelf when run by hand -- so B48's story
# checks passed on the laptop and failed in the battery. The shelf a check
# judges is now planted by the check, in this directory, which is deleted at
# the end.
os.environ["JOJO_STATE_DIR"] = str(TMP / "state")
FAILS = []
NAMES = []
_FAMILIES = ("question", "secret", "ranking", "mistake", "cost",
             "duration", "count", "plain")
_CTX = dict(core="reselling", core_cap="Reselling", core_year="2026",
            who=" for teens", where=" in small towns", geo_tail="",
            folks="Students")


def check(name, cond, detail=""):
    NAMES.append(name)
    if cond:
        print(f"  ok   {name}")
        return True
    print(f"  FAIL {name}\n       {detail}")
    FAILS.append(name)
    return False


print("P8a — one rule, three tongues")
try:
    import content_gen as _cg

    check("hook_script names the Latin line",
          _cg.hook_script("Start reselling with $0 tonight.") == "latin",
          _cg.hook_script("Start reselling with $0 tonight."))
    check("and the Arabic line",
          _cg.hook_script("ابدأ البيع بصفر جنيه وساعتين بالليل") == "arabic",
          _cg.hook_script("ابدأ البيع بصفر جنيه وساعتين بالليل"))
    check("and the Devanagari line",
          _cg.hook_script("एक तरीका जो आज बीस मिनट में हो") == "devanagari",
          _cg.hook_script("एक तरीका जो आज बीस मिनट में हो"))
    check("and calls a mixed line mixed",
          _cg.hook_script("Start البيع with tonight hours and $0") == "mixed",
          _cg.hook_script("Start البيع with tonight hours and $0"))
    check("hook_words reads Arabic words, not only Latin",
          len(_cg.hook_words("ابدأ البيع بصفر جنيه")) >= 3,
          str(_cg.hook_words("ابدأ البيع بصفر جنيه")))
    _ok_ar, _why_ar = _cg.hook_judge(
        "ابدأ البيع بصفر جنيه وساعتين بالليل.", "البيع على Etsy")
    check("an Arabic hook with a cost passes its own topic", _ok_ar, _why_ar)
    _ok_dry, _why_dry = _cg.hook_judge(
        "ابدأ البيع على الإنترنت.", "البيع على Etsy")
    check("an Arabic hook with no promise still fails", not _ok_dry, _why_dry)
    _ok_x, _why_x = _cg.hook_judge(
        "ابدأ البيع بـ$0 وساعتين كل ليلة.", "Selling prints online")
    check("an Arabic hook under a Latin topic is not failed for words",
          _ok_x and "tongues differ" in _why_x, _why_x)
    _ok_hi, _why_hi = _cg.hook_judge(
        "रीसेलिंग $0 और दो घंटे हर रात शुरू करें।", "रीसेलिंग करना")
    check("a Hindi hook with a cost passes its Hindi topic", _ok_hi, _why_hi)
    _ok_long, _why_long = _cg.hook_judge("a" * 130, "reselling")
    check("the 110-character ceiling still applies to every tongue",
          not _ok_long and "110" in _why_long, _why_long)
    check("_arabic_hook_ok is a wrapper, not a second law",
          len(ast.parse(
              __import__("inspect").getsource(
                  _cg._arabic_hook_ok)).body[-1].body) <= 2,
          "the Arabic gate still carries its own scoring")
    _src = (BASE / "content_gen.py").read_text(encoding="utf-8")
    _ar_f = _src.split("def arabic_hook_factory", 1)[-1].split(
        "\ndef ", 1)[0]
    check("the Arabic factory scores through the one judge",
          "hook_judge" in _ar_f and "hook_ok_ar" not in _ar_f)
    _noisy = []
    for _nd in ast.walk(ast.parse(
            __import__("inspect").getsource(
                _cg.arabic_hook_factory))):
        if isinstance(_nd, ast.Call) and getattr(_nd.func, "id", "") == \
                "print":
            if "DEBUG" in ast.dump(_nd):
                _noisy.append(_nd.lineno)
    check("the Arabic factory prints no DEBUG lines any more", not _noisy,
          f"print(DEBUG) at line(s) {_noisy}")
    check("hook_plain sees through a pointed Arabic word",
          _cg.hook_plain("يكلّف") == "يكلف"
          and "كلف" in _cg.hook_plain("ما بيكلّف شي"),
          _cg.hook_plain("يكلّف"))
    _ar_shapes = [
        "ابدأ البيع بـ$0 وساعتين كل ليلة. جرّب خطوة واحدة الليلة.",
        "خطأ واحد في البيع يكلّفك أسبوعين. تصلحه في 20 دقيقة.",
        "رتّبنا البيع من الأسوأ إلى الأفضل. الأول لا يكلّف شيئاً.",
        "ابدأ البيع بصفر جنيه وساعتين بالليل. جرّب خطوة النهاردة.",
        "رتّبنا البيع من أسوأ لأحسن. الأول مكلفش حاجة.",
        "بلّش البيع بصفر دولار وساعتين كل ليلة. جرّب وحدة الليلة.",
        "رتّبنا البيع من الأسوأ للأفضل. الأول ما بيكلّف شي.",
        "غلطة وحدة في البيع تكلّفك أسبوعين. تصلحها في 20 دقيقة.",
        "ابدأ البيع بصفر ريال وساعتين كل ليلة. جرّب وحدة الليلة.",
        "رتّبنا البيع من الأسوأ للأفضل. أول ما يكلّف شي.",
    ]
    _ar_dead = [_sh for _sh in _ar_shapes
                if not _cg.hook_judge(_sh, "البيع على Etsy")[0]]
    check("every Arabic shape passes the one rule it was written for",
          not _ar_dead, " || ".join(_ar_dead)[:200])
    check("the dead Arabic twin of the lab is gone from disk",
          not (BASE / "debug_factory.py").exists())
    check("and the surgical line-number editor is gone too",
          not (BASE / "fix_v4.py").exists())
    _qg = (BASE / "quality_gate.py").read_text(encoding="utf-8")
    check("the gate's hook tooth delegates to the same judge",
          "from content_gen import hook_judge" in _qg
          or "hook_judge(" in _qg)
except Exception as _e:  # noqa: BLE001
    check("P8a checks ran", False, str(_e))

print("\nP8b — every shape tagged by the promise it leads with")
try:
    _eng = list(_cg.ContentGenerator.UNI_HOOKS) + \
        list(_cg.ContentGenerator.GIFT_HOOKS)
    _fams = [_cg.hook_family(_t.format(**_CTX)) for _t in _eng]
    check("all 28 English shapes carry a family", len(_fams) == 28, str(_fams))
    check("every family is one of the seven plus plain",
          all(_f in _FAMILIES for _f in _fams),
          ",".join(sorted(set(_fams) - set(_FAMILIES))))
    check("no English shape is left unclassified",
          "plain" not in _fams,
          ",".join(f"{_c}:{_t[:26]}" for _t, _c in zip(_eng, _fams)
                   if _c == "plain"))
    check("cost and duration are the two shapes this lab leans on",
          _fams.count("cost") >= 5 and _fams.count("duration") >= 5,
          str({k: _fams.count(k) for k in set(_fams)}))
    _ar_msa = ["ابدأ البيع بـ$0 وساعتين كل ليلة. جرّب خطوة واحدة الليلة.",
               "خطأ واحد في البيع يكلّفك أسبوعين. تصلحه في 20 دقيقة.",
               "٥ طرق لـالبيع، كل واحدة ٣ خطوات. ابدأ بواحدة الليلة.",
               "رتّبنا البيع من أسوأ لأحسن. الأول مكلفش حاجة."]
    _ar_fams = [_cg.hook_family(_t) for _t in _ar_msa]
    check("Arabic shapes get families too",
          "plain" not in _ar_fams, ",".join(_ar_fams))
    check("a line of Arabic-Indic numerals reads as a count",
          _cg.hook_family("٥ طرق لـالبيع، كل واحدة ٣ خطوات.") == "count",
          _cg.hook_family("٥ طرق لـالبيع، كل واحدة ٣ خطوات."))
    check("an Arabic worst-to-best line reads as a ranking",
          _ar_fams[3] == "ranking", _ar_fams[3])
    check("an empty line is plain, never a crash",
          _cg.hook_family("") == "plain")
except Exception as _e:  # noqa: BLE001
    check("P8b checks ran", False, str(_e))

print("\nP8c — the two new laws report, they do not judge")
try:
    check("hook_gap names what the open leaves unanswered",
          _cg.hook_gap("How to start reselling tonight with $0.") in
          ("how", "why", "what", "secret", ""),
          repr(_cg.hook_gap("How to start reselling tonight with $0.")))
    check("title_shape separates a question from a statement",
          _cg.title_shape("Is Gold Prospecting a Good Side Hustle?") ==
          "question" and _cg.title_shape(
              "Gold prospecting: the $0 start") == "statement")
    _scr = [
        {"section": "hook", "text": "Start reselling with $0 and 2 "
                                    "hours a night. Here is how."},
        {"section": "method", "text": "Three steps, $0 to start. Do step 1 "
                                      "tonight and it pays off in 20 minutes."},
        {"section": "step", "text": "Pick one item today and list it "
                                    "tonight in 20 minutes."},
    ]
    _pre = _cg and __import__("quality_gate").script_teeth(
        _scr, "Finance", "reselling", "Reselling: the $0 start")
    check("script_teeth reports a telemetry block beside its teeth",
          isinstance(_pre.get("telemetry"), dict), str(_pre)[:200])
    _tele = _pre.get("telemetry") or {}
    check("the hook-gap row says it is not enforced",
          (_tele.get("hook_gap") or {}).get("enforced") is False,
          str(_tele.get("hook_gap")))
    check("the title-shape row says it is not enforced",
          (_tele.get("title_shape") or {}).get("enforced") is False,
          str(_tele.get("title_shape")))
    check("and neither can ever appear in the park list",
          not any("hook_gap" in str(f) or "title_shape" in str(f)
                  for f in (_pre.get("failed") or [])),
          str(_pre.get("failed")))
    _bad_title = __import__("quality_gate").script_teeth(
        _scr, "Finance", "gold prospecting",
        "Is Gold Prospecting a Good Side Hustle?")
    check("a question-shaped title is reported, not parked",
          (_bad_title.get("telemetry") or {}).get("title_shape",
                                                  {}).get("shape") ==
          "question", str(_bad_title)[:200])
    check("the teeth still bite on what they always bit on",
          set(_pre.get("checks") or {}) >= {"hook_30s", "story_chain",
                                            "twist", "credibility"},
          str(sorted((_pre.get("checks") or {}).keys()))[:200])
except Exception as _e:  # noqa: BLE001
    check("P8c checks ran", False, str(_e))

print("\nP8f — the first two seconds answer to the line being spoken")
try:
    _vemod = __import__("video_engine")
    _qgmod = __import__("quality_gate")
    # Its own fixture, not output/test_video_cuts.json: that file is
    # rewritten by whichever render ran last, and a test that reads it
    # flips green/red with suite order. The real sheet this replaced had
    # rows for lines 1,2,3,4,7 and NO row for line 0 -- the hook. That is
    # the hole P8f exists to see, so both shapes are pinned here.
    _HOOK0 = ("Start the ai agency side with $0 and 2 hours a night. "
              "Try one client tonight.")
    _cuts = [{"t": 0.0, "dur": 1.34,
              "src": "clips/modern_ai_agency_office_8035028.mp4",
              "text": _HOOK0},
             {"t": 1.34, "dur": 2.6,
              "src": "clips/office_desk_call_112233.mp4", "text": ""}]
    _sb = TMP / "hs"
    _sb.mkdir(parents=True, exist_ok=True)
    _script = [{"section": "hook", "text": _HOOK0,
                "keyword": "modern ai agency office"},
               {"section": "body", "text": "One call, one invoice."}]

    def _sheet(match):
        _p = _sb / "hs_cuts.json"
        _p.write_text(json.dumps({"cuts": _cuts, "lines": [],
                                  "match": match}, indent=1),
                      encoding="utf-8")
        return _sb / "hs_final.mp4"

    _fp = _sheet([{"line": 0,
                   "clip": "modern_ai_agency_office_8035028.mp4",
                   "query": "modern ai agency office",
                   "clip_score": "pass(>=0.20)"}])
    _vh = _qgmod.visual_handshake(_cuts, _script, str(_fp))
    check("the handshake finds the sidecar and reads the query",
          _vh.get("query") == "modern ai agency office", str(_vh)[:200])
    check("it reports how long the first clip holds",
          isinstance(_vh.get("on_screen_s"), float)
          and _vh.get("on_screen_s") > 0, str(_vh)[:120])
    check("and admits a 1.3s opener does not cover two seconds",
          _vh.get("covers_2s") is False and _vh.get("clips_in_2s") == 2,
          str(_vh)[:200])
    check("the picture that names the hook shares its words",
          bool(_vh.get("shared_words")), str(_vh)[:200])
    check("the clip's own score travels with the row",
          str(_vh.get("clip_score")).startswith("pass"), str(_vh)[:160])

    _fp2 = _sheet([{"line": 1, "clip": "office_desk_call_112233.mp4",
                    "query": "office desk call",
                    "clip_score": "pass(>=0.20)"}])
    _no0 = _qgmod.visual_handshake(_cuts, _script, str(_fp2))
    check("a sheet that skipped line 0 is named, not papered over",
          "never queried" in (_no0.get("note") or "")
          and not _no0.get("query"), str(_no0)[:200])

    # The defect that produced that sheet: render_cut returned early on a
    # clip-cache hit and wrote no row, so every cached line -- hook
    # included -- vanished from the sheet. The cached take still has an
    # answer, and it says so instead of claiming a fresh pass.
    _row = _vemod.cut_match_row(_script, 0, "x/modern_ai_agency_office_a.mp4",
                               "cached(passed-once)")
    check("a cached cut still writes its line-0 row",
          bool(_row) and _row.get("line") == 0
          and _row.get("query") == "modern ai agency office", str(_row)[:160])
    check("and says cached, never a fresh pass it did not earn",
          str(_row.get("clip_score")) == "cached(passed-once)",
          str(_row)[:160])
    check("a row survives an out-of-range line instead of raising",
          (_vemod.cut_match_row(_script, 99, "x/a.mp4") or {}).get("query")
          == "", str(_vemod.cut_match_row(_script, 99, "x/a.mp4"))[:120])
    check("and survives no script at all",
          _vemod.cut_match_row([], 0, "x/a.mp4") is not None,
          "returns a row with an empty query")

    _fp3 = _sheet([{"line": 0, "clip": "modern_ai_agency_office_8035028.mp4",
                    "query": "vintage poster wall",
                    "clip_score": "pass(>=0.20)"}])
    _off = _qgmod.visual_handshake(_cuts, [{"section": "hook",
                                            "text": _HOOK0}], str(_fp3))
    check("a picture fetched for other words is called out",
          "never says" in (_off.get("note") or "")
          or _off.get("shared_words") == [], str(_off)[:200])

    _no_side = _qgmod.visual_handshake(
        _cuts, _script, str(TMP / "nothing_final.mp4"))
    check("a run with no sidecar says unknown instead of pretending",
          "never queried" in (_no_side.get("note") or "")
          or "skipped" in (_no_side.get("note") or ""), str(_no_side)[:160])
    check("no cut sheet is also not a crash",
          _qgmod.visual_handshake([], [], "").get("note") ==
          "no cut sheet on this run")
except Exception as _e:  # noqa: BLE001
    check("P8f checks ran", False, str(_e))

print("\nP8d — the hook joins its own retention number")
try:
    _an = __import__("analytics_engine")
    check("the normaliser keeps Arabic and Devanagari words",
          _an.hook_norm("24:7 Online Business Support With GoDaddy!") ==
          "24 7 online business support with godaddy"
          and "بيع" in _an.hook_norm("البيع على Etsy"),
          _an.hook_norm("24:7 Online Business Support With GoDaddy!"))
    _idx = _an.load_hook_ledger()
    check("the choice ledger loads", len(_idx) > 10, str(len(_idx)))
    _hit = _an.hook_for_title("Build a Micro-SaaS in 14 Days (No Code)", _idx)
    check("a shipped title finds the line its topic chose",
          len(_hit) > 10, repr(_hit))
    check("a title that is merely close gets nothing",
          _an.hook_for_title("Build a Micro-SaaS in 91 Days", _idx) == "",
          "the join is allowed to guess")
    check("a missing ledger reads empty, not fatal",
          _an.load_hook_ledger(TMP / "nope.jsonl") == {})
    _rows = [
        {"video_id": "a", "hook_text": "Start reselling with $0 tonight.",
         "hook_family": "cost", "hook30": 0.90, "avg_view_pct": 60},
        {"video_id": "b", "hook_text": "5 plays, 3 steps each.",
         "hook_family": "count", "hook30": 0.70, "avg_view_pct": 40},
        {"video_id": "c", "hook_text": "", "hook_family": "",
         "hook30": 0.80, "avg_view_pct": 50},
        {"video_id": "d", "hook_text": "another cost line, $0 start",
         "hook_family": "cost", "hook30": None, "avg_view_pct": 0},
    ]
    _gr = _an.grade_hook_families(_rows)
    check("only rows with a hook AND a curve get graded",
          _gr.get("graded") == 2 and _gr.get("with_hook") == 3
          and _gr.get("with_hook30") == 3, str(_gr)[:220])
    check("the baseline is the mean of graded rows",
          _gr.get("baseline") == 0.8, str(_gr.get("baseline")))
    check("a family of two is reported and explicitly not judged",
          _gr["families"]["cost"]["n"] == 1
          and _gr["families"]["cost"]["enough_to_judge"] is False,
          str(_gr["families"])[:200])
    check("the table says how thin it is",
          any("no opinion" in _ln for _ln in _gr.get("table", [])),
          str(_gr.get("table")))
    check("nothing is enforced anywhere in the grade",
          "enforced" not in json.dumps(
              {k: v for k, v in _gr.items() if k != "families"})
          and _gr["families"]["cost"]["hook30_min"] == 0.9
          and _gr["families"]["cost"]["hook30_max"] == 0.9,
          str(_gr["families"])[:200])
    _blind = _an.grade_hook_families([{"video_id": "x", "hook_text": "",
                                       "hook30": None}])
    check("an empty join announces that it is still blind",
          _blind.get("graded") == 0 and "blind" in (_blind.get("note") or ""),
          str(_blind)[:200])
    _a_src = (BASE / "analytics_engine.py").read_text(encoding="utf-8")
    check("outcomes rows carry the provenance of their hook",
          '"hook_source"' in _a_src and '"hook_family"' in _a_src)
    check("and the grade is written next to the outcomes it came from",
          "hook_grade.json" in _a_src)
except Exception as _e:  # noqa: BLE001
    check("P8d checks ran", False, str(_e))

print("\nP8e — the hook lane has its own small ceiling")
try:
    _sa = __import__("script_ai")
    _rows_real = _sa.call_rows()
    check("the hook lane is capped at 2 calls a run",
          _sa.HOOK_CALLS_PER_RUN == 2, str(_sa.HOOK_CALLS_PER_RUN))
    _rows = [{"purpose": "hook"}, {"purpose": "hook_cands"},
             {"purpose": "critic"}, {"purpose": "draft"}]
    _sa_call_rows = _sa.call_rows
    _sa.call_rows = lambda run="", day="": _rows
    _lane = _sa.hook_lane()
    check("it counts only the calls tagged for the hook",
          _lane.get("spent") == 2 and _lane.get("open") is False,
          str(_lane))
    _sa.call_rows = lambda run="", day="": _rows[:1]
    check("and stays open below the cap",
          _sa.hook_lane().get("open") is True, str(_sa.hook_lane()))
    _sa.call_rows = lambda run="", day="": [{"purpose": "draft",
                                              "ok": True, "day": "x",
                                              "brain": "groq", "run": "r"}]
    _line = _sa.sheet_line(_sa.brain_sheet())
    check("the wallet line shows the lane even when it spent nothing",
          "hook lane 0/2" in _line, _line)
    _sa.call_rows = _sa_call_rows
    check("the real ledger is untouched by the sandbox rows",
          len(_sa.call_rows()) == len(_rows_real),
          f"{len(_sa.call_rows())} vs {len(_rows_real)}")
    check("measured today: the lab spends no cloud calls on hooks",
          _sa.hook_lane().get("spent") == 0, str(_sa.hook_lane()))
    _lab_src = (BASE / "content_gen.py").read_text(encoding="utf-8")
    _lab_body = _lab_src.split("def hook_factory", 1)[1].split("\ndef ", 1)[0]
    check("hook_factory asks no brain for its candidates",
          not any(m in _lab_body for m in ("_groq_draft", "_openai_draft",
                                           "note_call", "_critic_send")),
          "the lab is quietly spending calls again")
except Exception as _e:  # noqa: BLE001
    check("P8e checks ran", False, str(_e))

print("\nThe lab reads the lane before it picks a pool")
# Measured 2026-12-16 07:52: the log filed
#   Hook lab: 10 tested, winner: Man visits scary inbred: the $0 start I
#   would use, step by step.
# for a Stories topic. hook_factory() tested one pool for every lane -- the
# universal pool, whose shapes are instructions to START something and eight
# of which carry "$0" -- while the script writer had split story/hustle/gift
# frames long before. So the sidecar, the first pinned comment and the draft
# prompt all inherited a side-hustle sentence glued to a horror story. The
# pool must follow the lane here exactly as it does in generate().
_MONEY_TONES = ("$", "earn", "costs", "pay", "income", "hustle", "budget")
try:
    _sb3 = TMP / "sb3"
    (_sb3 / "output").mkdir(parents=True)
    _cwd3 = os.getcwd()

    def _lab(topic, niche):
        """Run the real lab inside a sandbox so its evidence file, not the
        repo, takes the write."""
        _o = io.StringIO()
        try:
            os.chdir(_sb3)
            with contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(_o):
                return _cg.hook_factory(topic, niche)
        finally:
            os.chdir(_cwd3)

    def _money(text):
        _l = str(text or "").lower()
        return [w for w in _MONEY_TONES if w in _l]

    _story_win = _lab("Garrett Reisman's scary story about the seafloor",
                      "Stories").get("winner") or ""
    check("a story lane winner is told as a story, not sold as a start",
          bool(_story_win) and not _money(_story_win),
          f"{_money(_story_win)} in {_story_win[:140]}")
    _task_win = _lab("best side hustles for women 2026",
                     "Finance").get("winner") or ""
    check("and the money lane still sounds like money",
          bool(_task_win) and bool(_money(_task_win)), _task_win[:140])
    _gift_win = _lab("best gift ideas for a new mum", "Gifts").get("winner") or ""
    check("a gift topic is read as a gift topic",
          bool(_gift_win) and "gift" in _gift_win.lower(), _gift_win[:140])

    # Source region: the split is the mechanism, so deleting the branch --
    # the way the lab was left blind -- has to fail here and not in a log.
    _src3 = (BASE / "content_gen.py").read_text(encoding="utf-8")
    _body3 = _src3.split("def hook_factory", 1)[1].split("\ndef ", 1)[0]
    check("the lab reads the story lanes and the pools they own",
          all(k in _body3 for k in ("script_grammar", "NARR_HOOKS",
                                    "GIFT_HOOKS", "NEWS_HOOKS")),
          _body3[:160])

    # Plant: the lab asks ONE function which grammar a topic gets, and that
    # function is the only place the lane table is read. Forcing it to answer
    # "action" is what a lab without the branch looks like: the $0 sentence
    # comes straight back. (Blanking ContentGenerator.STORY_LANES is no longer
    # the plant -- the headline shape "scary story about" independently says
    # story, so a blanked table would not blind the lab and the check would be
    # watching nothing.) If this plant ever fails to produce garbage, the check
    # above is decoration.
    _real_sg = _cg.script_grammar
    _cg.script_grammar = lambda t, n: "action"
    try:
        _blind = _lab("Garrett Reisman's scary story about the seafloor",
                      "Stories").get("winner") or ""
    finally:
        _cg.script_grammar = _real_sg
    check("and the law bites: blind the lanes and the hustle voice returns",
          bool(_money(_blind)) or _blind != _story_win,
          f"blind winner={_blind[:120]!r} still money-free")
    check("with the table restored the lab is deterministic again",
          (_lab("Garrett Reisman's scary story about the seafloor",
                "Stories").get("winner") or "") == _story_win,
          "the lane split changed the answer after the plant")
except Exception as _e:  # noqa: BLE001
    check("B46 checks ran", False, str(_e))

print("\nThe pools keep the honesty rule they were given")
try:
    _pools = list(_cg.ContentGenerator.UNI_HOOKS) + \
        list(_cg.ContentGenerator.GIFT_HOOKS)
    _bad = [t for t in _pools if any(
        m in t.lower() for m in ("paycheck", "pays $", "salary",
                                 "10,000 a month", "make my first $500"))]
    check("no English shape promises earnings", not _bad, str(_bad)[:200])
    check("no shape still recites the old repeated line",
          not any("how I would make my first $500" in t for t in _pools),
          str(_pools[:2]))
    _ar_src_all = (BASE / "content_gen.py").read_text(encoding="utf-8")
    _ar_block = _ar_src_all.split("AR_HOOKS = {", 1)[1].split("}\n", 1)[0]
    _ar_pay = [m for m in ("200 في 7", "10000", "10,000", "راتب",
                           "دخل شهري") if m in _ar_block]
    check("the Arabic pool was held to the same rule as the English one",
          not _ar_pay, str(_ar_pay))
    _sbx = TMP / "sb"
    (_sbx / "output").mkdir(parents=True)
    _cwd = os.getcwd()
    _err, _out = io.StringIO(), io.StringIO()
    try:
        os.chdir(_sbx)
        with contextlib.redirect_stderr(_err), \
                contextlib.redirect_stdout(_out):
            _r = _cg.arabic_hook_factory("البيع على Etsy", "Finance",
                                         "Egyptian")
    finally:
        os.chdir(_cwd)
    check("the Arabic factory returns the same shape as the English one",
          set(_r) >= {"winner", "candidates", "scores", "families", "hold",
                      "dissent", "shorts_test", "dialect"},
          str(sorted(_r))[:200])
    check("an Arabic topic keeps its own words and earns a real winner",
          "البيع" in _cg.readable_core("البيع على Etsy")
          and "etsy" in _cg.readable_core("البيع على Etsy").lower()
          and not _r.get("hold") and bool(_r.get("winner")),
          f"core={_cg.readable_core('البيع على Etsy')!r} hold={_r.get('hold')}")
    check("it writes nothing to the owner's console",
          not _err.getvalue() and not _out.getvalue(),
          (_err.getvalue() or _out.getvalue())[:200])
    check("its word-game result is data with a note, not a verdict",
          "reported only" in str(_r.get("shorts_test")),
          str(_r.get("shorts_test"))[:160])
    _d = _r.get("dissent") or {}
    _lost = sum(1 for _s in (_r.get("scores") or []) if not _s)
    check("dissent rides with the winner, and only when something lost",
          (_lost and _d.get("lost_on") == "house hook gate")
          or (not _lost and not _d),
          f"losers={_lost} dissent={str(_d)[:120]}")
    check("families travel with the candidates",
          len(_r.get("families") or []) == len(_r.get("candidates") or []),
          str(_r)[:160])
    check("hold means nothing scored, not that the lab is grumpy",
          _r.get("hold") is False, str(_r.get("hold")))
except Exception as _e:  # noqa: BLE001
    check("pool-honesty checks ran", False, str(_e))

print("\nP8h — the search door: who the video is for, in its own words")
try:
    check("an audience word in the title is named",
          "audience:women" in _cg.search_open(
              "Work from home for women: four plays that actually pay"),
          str(_cg.search_open("Work from home for women"))[:160])
    check("a country is named, and 'i' does not fire inside 'india'",
          "geo:india" in _cg.search_open("Small business in India")
          and not any(t.startswith("person:") for t in
                      _cg.search_open("Small business in India")),
          str(_cg.search_open("Small business in India")))
    check("a year is a door a viewer types",
          "year:2026" in _cg.search_open("Micro-SaaS in 2026"),
          str(_cg.search_open("Micro-SaaS in 2026")))
    check("Arabic opens the same door",
          any(t.startswith("scenario:") for t in
              _cg.search_open("مشروع من المنزل للمبتدئين")),
          str(_cg.search_open("مشروع من المنزل للمبتدئين"))[:160])
    check("the score counts doors, not hits: two audience words are one "
          "door",
          _cg.search_open_score("women and men working from home") == 2,
          str(_cg.search_open_score("women and men working from home")))
    check("a dresser is not a person: the 59-view title opens nothing",
          _cg.search_open_score(
              "Inspect a $20 thrift-store dresser and locate a loose panel "
              "in 10 seconds") == 0,
          str(_cg.search_open("Inspect a $20 thrift-store dresser"))[:200])
    check("empty and None answer, they do not raise",
          _cg.search_open("") == [] and _cg.search_open(None) == []
          and _cg.search_open_score("!!! ???") == 0)
    _p_w = _cg.parse_topic("best side hustles for women 2026")
    _show_w = _cg.readable_core("best side hustles for women 2026")
    _sl = _cg.audience_slots(_p_w, _show_w)
    check("the doubling guard: a noun the core already says is not said "
          "twice",
          "women" not in _show_w.lower() or _sl["who"] == "",
          f"show={_show_w!r} who={_sl['who']!r}")
    check("and when the core does not say it, the slot fills",
          _cg.audience_slots({"audience": "moms", "geo": "Egypt"},
                             "small business ideas") ==
          {"who": " for moms", "where": " in Egypt",
           "geo_tail": " all over Egypt", "folks": "Moms"},
          str(_cg.audience_slots({"audience": "moms", "geo": "Egypt"},
                                 "small business ideas")))
    check("a topic that names nobody leaves the slots empty",
          _cg.audience_slots(_cg.parse_topic("thrift store furniture"),
                             "thrift store furniture")["who"] == "",
          str(_cg.audience_slots({"audience": "", "geo": ""}, "x")))

    _sbx2 = TMP / "sb2"
    (_sbx2 / "output").mkdir(parents=True)
    _cwd2 = os.getcwd()
    _side_txt = ""
    try:
        os.chdir(_sbx2)
        with contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            _hf = _cg.hook_factory("best side hustles for women 2026",
                                   "Finance")
        # The sidecar path is relative to the run's cwd, so it is read here,
        # inside the sandbox, before the directory changes back.
        try:
            _side_txt = Path(_hf.get("sidecar") or "").read_text(
                encoding="utf-8")
        except Exception:  # noqa: BLE001
            _side_txt = ""
    finally:
        os.chdir(_cwd2)
    _w = _hf.get("winner") or ""
    check("a meaningful year no longer forces the whole hook lab into HOLD",
          "2026" in _show_w and not _hf.get("hold") and bool(_w),
          f"core={_show_w!r} hold={_hf.get('hold')} winner={_w[:120]}")
    check("the lab's winner now says who the video is for",
          any(t.startswith("audience:") for t in _cg.search_open(_w)),
          _w[:180])
    _rep = [w for w in _w.lower().replace(",", " ").split()
            if w.strip(".:!?").isalpha() and _w.lower().count(w) > 2]
    check("and says it once, not three times",
          not _rep, f"repeats={_rep} in {_w[:140]}")
    _side = json.loads(_side_txt) if _side_txt else {}
    check("the sidecar carries the door with the hook, so the join can "
          "grade it",
          "open_tags" in _side and "open_scores" in _side, str(_side)[:200])

    _scr2 = [
        {"section": "hook", "text": "Start reselling with $0 and 2 hours "
                                    "a night. Here is how."},
        {"section": "step", "text": "Reselling for women starts with one "
                                    "bin tonight."},
    ]
    _t2, _n2 = _cg.pick_title(_scr2, "reselling", "Reselling", "")
    check("the title lane picks the candidate a person could search",
          any(t.startswith("audience:") for t in _cg.search_open(_t2)),
          f"{_t2!r} via {_n2}")
    _t3, _n3 = _cg.pick_title([{"section": "hook",
                                 "text": "Start reselling with $0 and 2 "
                                         "hours a night."}],
                               "reselling", "Reselling", "")
    check("with no door to choose it still ships the tested line",
          _t3.startswith("Start reselling"), f"{_t3!r} via {_n3}")
    _post = __import__("quality_gate").script_teeth(
        _scr2, "Finance", "reselling", _t2)
    _sd = (_post.get("telemetry") or {}).get("search_door") or {}
    check("the gate reports the door and says it is not enforced",
          _sd.get("enforced") is False and "doors" in _sd, str(_sd)[:200])
    check("and the door can never park a video",
          not any("search" in str(f) for f in (_post.get("failed") or [])),
          str(_post.get("failed")))
except Exception as _e:  # noqa: BLE001
    check("P8h checks ran", False, str(_e))

print("\nP8i — the promise line is found by its label, not its seat")
try:
    import quality_gate as _qgi
    # UNSTOCK-1 rotates three skeletons so the channel stops opening every
    # video the same way, and "proof-first" moves the method to slot 7. The
    # hook tooth read index 1 and called it the method, so the rotation and
    # the tooth never met: measured live 2026-11-06 on the plastic-waste run
    # -- a real promise ("set auto-fulfill to ship within 24 hours") parked
    # on "method line has no payoff", quoting the proof line back as the
    # method. Fixture pinned here, not read from output/.parked, because the
    # janitor sweeps that folder and a test must not judge a file that may
    # one day not exist.
    _PF = [
        {"section": "hook", "text": "How you can turn 10 plastic bottles "
                                    "into a sneaker brand in Mumbai."},
        {"section": "proof", "text": "Search Facebook for Ashay Bhave "
                                     "Thaely shoes video to see plastic-bag "
                                     "soles."},
        {"section": "step", "text": "Gather discarded plastic bottles from "
                                    "local bins each morning."},
        {"section": "step", "text": "Rinse, shred, and melt the bottles into "
                                    "granules using a low-cost furnace."},
        {"section": "step", "text": "Inject the granules into a sneaker mold "
                                    "with a simple injection press."},
        {"section": "step", "text": "Print your logo on the shoe upper and "
                                    "pack it for shipping from a 24-hour "
                                    "hub."},
        {"section": "method", "text": "Open a free Shopify store, upload a "
                                      "shoe listing, and set auto-fulfill to "
                                      "ship within 24 hours."},
        {"section": "cta", "text": "Bookmark this tip, collect 10 plastic "
                                   "bottles today, and start your first "
                                   "shoe batch."}]
    _PF_TOPIC = "From Plastic Waste To MultiCrore Brand"
    _PF_OK, _PF_DET = _qgi._hook_ok([l["text"] for l in _PF], "Business",
                                    _PF_TOPIC, script=_PF)
    check("a proof-first script whose promise sits in slot 7 passes the "
          "hook tooth", _PF_OK is True, _PF_DET)
    _PF_FLAT = [dict(l) for l in _PF]
    _PF_FLAT[6]["text"] = ("Open a Shopify store, upload your shoe listing "
                           "and wait for the first order.")
    _FL_OK, _FL_DET = _qgi._hook_ok([l["text"] for l in _PF_FLAT],
                                    "Business", _PF_TOPIC,
                                    script=_PF_FLAT)
    check("and the tooth still bites when the labelled method pays nothing",
          _FL_OK is False, _FL_DET)
    check("naming the seat it read and the line it judged, not a "
          "neighbour's words",
          "slot 7" in _FL_DET and "Shopify" in _FL_DET, _FL_DET)
    check("an unlabelled draft keeps the old positional read",
          _qgi._method_line(None, ["a", "b", "c"]) == ("b", 1),
          str(_qgi._method_line(None, ["a", "b", "c"])))
    # The rotation itself is what made the seat move, so the invariant the
    # label read depends on gets pinned: every skeleton carries exactly one
    # method line. A future skeleton with none would silently send every
    # script back to index 1 -- the bug this section exists to remember.
    import script_ai as _sai
    check("every skeleton the rotation can pick names exactly one method "
          "line",
          all(sum(1 for s in v if s == "method") == 1
              for v in _sai.SKELETONS.values()),
          str({k: v.count("method") for k, v in _sai.SKELETONS.items()}))
    check("and the QA viewer stops docking points from the proof line",
          "method pays nothing concrete" not in "; ".join(
              (__import__("studio_agents").QAAgent.review_like_viewer(
                  _PF, "", _PF_TOPIC).get("notes") or [])),
          "; ".join(__import__("studio_agents").QAAgent.review_like_viewer(
              _PF, "", _PF_TOPIC).get("notes") or [])[:200])
except Exception as _e:  # noqa: BLE001
    check("P8i checks ran", False, str(_e))

print("\nB45 — no video opens by ordering the viewer to stop")
# The owner's words, 2026-11-07: "it is really stupid to start all our vids
# by 'stop trying to'". Measured over the 77 renders on disk, 3 open with a
# bare command, and the sentence he heard on repeat was the Preview demo
# line the audition clips re-used. Two laws hold the fix: the POOLS may not
# contain the shape, and the DOOR may not become a park tooth.
try:
    import content_gen as _cgb
    from content_gen import opens_as_command as _oac

    _srcb = (BASE / "content_gen.py").read_text(encoding="utf-8",
                                                 errors="replace")

    def _hook_strings():
        for _n, _tp in _cgb.SCRIPT_TEMPLATES.items():
            for _name, _sec in _tp.items():
                for _h in _sec.get("hook", []) or []:
                    if isinstance(_h, str):
                        yield f"{_n}/{_name}", _h
        for _h in _cgb.ContentGenerator.UNI_HOOKS:
            yield "UNI_HOOKS", _h.format(**_CTX)
        for _h in _cgb.ContentGenerator.GIFT_HOOKS:
            yield "GIFT_HOOKS", _h.format(**_CTX)

    _openers = [(w, h) for w, h in _hook_strings() if _oac(h)]
    check("no hook shape in any pool opens with a command to stop",
          not _openers, str(_openers[:3]))

    # The door has to actually bite, or the pool law above is just today's
    # luck: the brain writes its own hooks and no pool edit can bind it.
    check("the door catches the exact sentence he complained about",
          _oac("Stop trying to make money with generic AI prompts."),
          "a blind instrument cannot protect a taste")
    check("and it catches the synonyms a brain reaches for next",
          all(_oac(s) for s in [
              "Don't buy another course.", "Do not order gifts yet.",
              "Forget talent.", "Quit chasing unicorn ideas.",
              "توقف عن تخمين الأسعار.", "रुकिए और एक काम करें।"]),
          "one English word is not a rule")
    check("but it never calls a mid-sentence stake a command",
          not any(_oac(s) for s in [
              "The mistake you can stop making costs 2 weekends.",
              "Stopping by the rack saves 20 minutes.",
              "Guessing on reselling wastes 3 evenings.",
              "ابدأ reselling بـ$0 وساعتين كل ليلة."]),
          "position 0 is the cliché, the word is not")

    # B19c is the standing order: a taste judge may lose a slot, it may not
    # execute a run. hook_judge feeds the post-render hook_30s tooth, so the
    # command-opener rule must live at the pick sites only.
    _jb = _srcb.find("def hook_judge")
    _je = _srcb.find("def opens_as_command")
    _hj = _srcb[_jb:_je] if _jb != -1 and _je > _jb else ""
    check("the taste rule is NOT wired into the post-render hook tooth",
          "opens_as_command" not in _hj and _hj,
          "a command opener may lose the slot, never the video")
    check("and it IS at every door that chooses the first line",
          _srcb.count("opens_as_command(") >= 6,
          f"only {_srcb.count('opens_as_command(')} uses (definition "
          "included)")

    # The brain only obeys what it is told twice: once when it drafts, once
    # when it repairs -- a repair that rewrites a good line into the cliché
    # is how "$200 play works in a weekend" reached two shipped videos.
    _sai = (BASE / "script_ai.py").read_text(encoding="utf-8",
                                              errors="replace")
    # Anchors retargeted 2026-12-15. The repair rules no longer read "A fix must
    # not be FLATTER than the line it replaces" -- under the evidence contract
    # that order was wrong (it told a fix to PRESERVE a figure the pages never
    # supported), so the rule now reads "A fix must retain supported meaning".
    # The window was cut from `find(...)` of the old sentence, which returned -1:
    # the slice became the file's LAST CHARACTER, and the check went red on a law
    # that is intact at script_ai.py:896. Bounded by the block's own end (where the
    # prose stops and code resumes), and the drafting ban is matched at its OWN
    # site -- before either edit, `"on a command to stop" in _sai` was true of the
    # repair rules alone, so the drafting check could never have gone red.
    _i_fix = _sai.find('"A fix must retain supported meaning')
    _i_ends = [x for x in (_sai.find("\n    if ", _i_fix),
                           _sai.find("\ndef ", _i_fix)) if x > _i_fix]
    _fix_rule = _sai[_i_fix:(_i_ends[0] if _i_ends else len(_sai))]
    _i_draft = _sai.find("NEVER open\n     on a command to stop")
    check("the drafting rules ban a command opener",
          0 <= _i_draft < _i_fix, "the brain was never told, or the two "
          "rules are no longer two separate sites")
    check("planted: and so do the repair rules",
          _i_fix > 0 and len(_fix_rule) > 400
          and "command to stop" in _fix_rule,
          f"window {len(_fix_rule)} chars: a repair may not reintroduce what "
          "the pool gave up")

    # The other half of what he kept hearing: the demo line every voice is
    # auditioned on. It must not be a guru command, and it must be a line a
    # foreign tongue cannot fake by echoing English (B42's instrument needs
    # a number and a clause to read).
    import ast as _astb
    _tree = _astb.parse((BASE / "tts_engine.py").read_text(
        encoding="utf-8", errors="replace"))
    _demo = ""
    for _fn in [n for n in _astb.walk(_tree)
                if isinstance(n, (_astb.FunctionDef, _astb.AsyncFunctionDef))
                and n.name == "preview_voice"]:
        for _nd in _astb.walk(_fn):
            if (isinstance(_nd, _astb.Assign)
                    and any(getattr(_t, "id", "") == "sample"
                            for _t in _nd.targets)):
                try:
                    _demo = str(_astb.literal_eval(_nd.value))
                except Exception:  # noqa: BLE001
                    _demo = ""
                break
    check("the audition demo line is read from the product, not guessed",
          bool(_demo), "no sample literal found in preview_voice")
    check("the audition demo line is not the sentence he called stupid",
          not _oac(_demo) and "stop trying" not in _demo.lower(), _demo)
    check("and it still carries the number and the count the ear needs",
          "$" in _demo and "weekend" in _demo, _demo)
except Exception as _e:  # noqa: BLE001
    check("B45 checks ran", False, str(_e))

print("\nB47 — the hook rule knows which lane it is judging")
try:
    import content_gen as _cg47
    import controller_qt as _cq47
    import quality_gate as _qg47
    from content_gen import ContentGenerator as _CG47
    from content_gen import hook_judge as _hj47
    _src47 = pathlib.Path(_cg47.__file__).read_text(encoding="utf-8")

    # Measured 2026-12-16 on the shipped swing short (gate.json: hook_score 0,
    # score 62 against a bar of 70, then parked). The line was not weak; the
    # rule was money-shaped. Same line, two lanes, two answers -- and the money
    # answer had to stay exactly the old answer.
    _swing = "Why was the kid still swinging when the party started?"
    _stop = "The kid who kept swinging"
    _lanes = [str(n).strip().lower() for n in _CG47.STORY_LANES]
    _no = [n for n in _lanes if not _hj47(_swing, _stop, n)[0]]
    check("every event lane admits the question the story answers",
          not _no, "no-pass on: " + ", ".join(_no))
    check("and takes the lane name as the app spells it",
          all(_hj47(_swing, _stop, n.title())[0] for n in _lanes),
          "title-case lane names refused")
    _out = [n for n in ("finance", "money", "howto", "tech", "")
            if _hj47(_swing, _stop, n)[0]]
    check("the outcome lanes still demand a number, deadline or loss",
          not _out, "story clause leaked into: " + ", ".join(_out))
    _img = "The last swing still moving after the park shut down."
    check("a hook that carries the image that cannot be passes on its lane",
          _hj47(_img, "the empty swing", "stories")[0],
          _hj47(_img, "the empty swing", "stories")[1])
    check("but not on the money lane",
          not _hj47(_img, "the empty swing", "finance")[0],
          _hj47(_img, "the empty swing", "finance")[1])

    # A question about what people think is not an event. This is the shape the
    # owner rejected; a lane must not buy it a pass.
    _guru = "Why does everyone talk about the empty swing?"
    _g = _hj47(_guru, "the empty swing", "stories")
    check("the story lane still refuses a hook about what people think",
          not _g[0], _g[1])
    _noop = _hj47("Why is this thing such a thing?", "the empty swing",
                  "stories")
    check("and refuses a question that carries no image at all",
          not _noop[0], _noop[1])

    # One list, not two.
    _niches = {str(n).strip().lower() for n in _cq47.NICHES}
    check("the clause reads the writers' own lane list, not a copy of it",
          "in ContentGenerator.STORY_LANES" in _src47,
          "hook_judge hard-codes its own lane tuple")
    check("and every lane it opens is a lane the app can actually run",
          set(_lanes) <= _niches,
          "not app lanes: " + ", ".join(sorted(set(_lanes) - _niches)))

    # The wiring moves the gate's verdict, not just the source text.
    _lines = [_swing, "He swung for 40 minutes while 200 people watched."]
    _on = _qg47._hook_ok(_lines, "Stories", _stop)
    _off = _qg47._hook_ok(_lines, "Finance", _stop)
    check("the gate asks the lane before it fails a hook",
          _on[0] and not _off[0] and _off[1].startswith("hook:"),
          f"stories={_on} finance={_off}")
    check("the english door passes its own lane down",
          'return hook_judge(text, topic, getattr(self, "niche", ""))[0]'
          in _src47, "ContentGenerator._hook_ok lost the lane")
    check("every arabic door passes it too",
          "_arabic_hook_ok(_c, topic or \"\", niche or \"\")" in _src47
          and "def _arabic_hook_ok(text: str, topic: str, niche: str = \"\")"
          in _src47, "the arabic hook door lost the lane")

    # Plant: blank the lane table and the clause is gone -- the same line is
    # refused with the old money reason. Without this the checks above could be
    # watching a rule that already let the line through for some other reason.
    _real47 = _CG47.STORY_LANES
    _CG47.STORY_LANES = type(_real47)()
    try:
        _blind = _hj47(_swing, _stop, "stories")
        _blind_gate = _qg47._hook_ok(_lines, "Stories", _stop)
    finally:
        _CG47.STORY_LANES = _real47
    check("planted: blind the lanes and the money rule bites again",
          not _blind[0] and "number, deadline or loss" in _blind[1]
          and not _blind_gate[0],
          f"blind={_blind} blind_gate={_blind_gate}")
    check("with the table restored the lane answer returns",
          _hj47(_swing, _stop, "stories")[0],
          "restoring STORY_LANES did not restore the pass")
except Exception as _e:  # noqa: BLE001
    check("B47 checks ran", False, str(_e))

print("\nB48 — the viewer in QA reads words the way ears hear them")
try:
    import studio_agents as _sa48
    _SW_TOPIC = "Scary Story About The Swing"
    _SW_TITLE = "Why the Swing Stops Moving"
    _SW = [
        {"section": "hook", "text": "Why was the kid still swinging when the "
                                    "party started?"},
        {"section": "proof", "text": "The kid was swinging when they first "
                                     "got there, too."},
        {"section": "method", "text": "At 2:14 the swing stopped in midair "
                                      "for nine seconds, then kept going."},
        {"section": "step", "text": "The swing swung without a breeze and "
                                    "without anyone on it."},
        {"section": "cta", "text": "Follow for the next one."}]

    # Measured 2026-12-16: the swing run scored 45 and was parked on "hook
    # never names the subject". The hook said "swinging"; the topic said
    # "Swing". The set intersection compared them as whole tokens.
    #
    # The shelf this block judges is planted here rather than inherited.
    # `concrete_lines` credits a hook only for a term the research step read
    # off a page for THIS topic (read_terms is cache-only: a gate must never
    # wake the network), so an unplanted shelf means the story branch is
    # judged against nothing and the notes describe the cache, not the copy.
    import research_engine as _re48
    _re48.save(_SW_TOPIC, [
        {"kind": "web", "url": "https://www.creepypasta.com/the-swing/",
         "text": "I said, \"that kid was swinging already,\" and Dan looked up "
                 "from his phone."},
        {"kind": "web", "url": "https://storymirror.com/read/english/story/"
                               "the-swing/mwsyrul4",
         "text": "But that night she woke up to a creaking, squeaking sound; "
                 "the swing was swinging again at Memorial Park."},
    ], "A swing that moves with nobody on it.", "hooks-test")
    check("the planted shelf names a thing the hook can be believed against",
          "kid" in _re48.read_terms(_SW_TOPIC),
          str(sorted(_re48.read_terms(_SW_TOPIC)))[:90])
    _st = _sa48.QAAgent.review_like_viewer(_SW, _SW_TITLE, _SW_TOPIC,
                                           "Stories")
    check("the hook that says the subject in another shape is not called "
          "unnamed",
          "I'd scroll: hook never names the subject" not in _st["notes"],
          "; ".join(_st["notes"])[:120])
    check("so the swing script is worth watching", _st["watch"] is True,
          "score %s: %s" % (_st["score"], "; ".join(_st["notes"])[:110]))
    check("and it says which beat held it, in order",
          _st["notes"][0] == "hook holds me past 0:03", _st["notes"][0])
    _unshelved = _sa48.QAAgent.review_like_viewer(
        _SW, _SW_TITLE, "The Swing That Moved By Itself", "Stories")
    check("a hook with no page behind it still gets docked, so the term "
          "route is a door and not a decoration",
          "I'd scroll: the hook shows nothing I could have seen"
          in _unshelved["notes"] and _unshelved["score"] < _st["score"],
          "score %s: %s" % (_unshelved["score"],
                            "; ".join(_unshelved["notes"])[:110]))

    # The stems, named -- the law is the mapping, not this one script.
    check("swinging is swing to the test the way it is to the ear",
          "swing" in _sa48._viewer_stems({"swinging"}),
          str(sorted(_sa48._viewer_stems({"swinging"}))))
    check("stories is story, started is start, services is service",
          all(w in _sa48._viewer_stems({"stories", "started", "services"})
              for w in ("story", "start", "service")),
          str(sorted(_sa48._viewer_stems({"stories", "started", "services"})))
          [:90])

    # Plant: a hook that truly never names the subject must still dock 30, on
    # both lanes. Without this the fix above could be a mute switch.
    _vague = [{"section": "hook", "text": "You will not believe what happened "
                                          "next, and it changed everything."},
              {"section": "method", "text": "At 2:14 it stopped for nine "
                                            "seconds."}]
    for _lane in ("Stories", "Finance", ""):
        _v = _sa48.QAAgent.review_like_viewer(_vague, _SW_TITLE, _SW_TOPIC,
                                              _lane)
        check("an unnamed hook still docks thirty on lane %r" % _lane,
              "I'd scroll: hook never names the subject" in _v["notes"],
              "; ".join(_v["notes"])[:110])

    # Function words are not the subject. The old set intersection let a hook
    # pass on sharing the word "about" with the topic.
    _echo = [{"section": "hook", "text": "It started about midnight, and "
                                         "nobody had seen it move before."}]
    _e = _sa48.QAAgent.review_like_viewer(_echo, _SW_TITLE,
                                          "The Swing About Night", "Stories")
    check("sharing only a function word does not count as naming it",
          "I'd scroll: hook never names the subject" in _e["notes"],
          "; ".join(_e["notes"])[:110])
    check("and a topic of short words abstains instead of blaming the hook",
          "I'd scroll: hook never names the subject" not in
          _sa48.QAAgent.review_like_viewer(_SW, "", "JBL", "Stories")["notes"],
          "; ".join(_sa48.QAAgent.review_like_viewer(
              _SW, "", "JBL", "Stories")["notes"])[:110])

    # The lane split, both directions. This fixture's second line carries no
    # digit, so it is exactly the line the money reading docks twenty-five from
    # and the story reading judges as a beat instead.
    _mood = [
        {"section": "hook", "text": "Why was the kid still swinging when the "
                                    "party started?"},
        {"section": "method", "text": "The night felt heavy and the empty "
                                      "park looked lonely."}]
    _m = _sa48.QAAgent.review_like_viewer(_mood, _SW_TITLE, _SW_TOPIC,
                                          "Stories")
    _mf = _sa48.QAAgent.review_like_viewer(_mood, _SW_TITLE, _SW_TOPIC,
                                           "Finance")
    check("the story lane is not judged by a figure it has no reason to own",
          "method pays nothing concrete" in "; ".join(_mf["notes"])
          and "method pays nothing concrete" not in "; ".join(_m["notes"])
          and "nothing I could have seen" in "; ".join(_m["notes"]),
          "finance=[%s] stories=[%s]" % ("; ".join(_mf["notes"])[:60],
                                         "; ".join(_m["notes"])[:60]))
    _fin = _sa48.QAAgent.review_like_viewer(_SW, _SW_TITLE, _SW_TOPIC,
                                            "Finance")
    check("and the money lane still reads a figure as a payoff, in the same "
          "words it used before this lane existed",
          "method pays — I stay" in _fin["notes"]
          and "method pays — I stay" not in _st["notes"]
          and "second beat shows something — I stay" in _st["notes"],
          "; ".join(_fin["notes"])[:90])
    _un = _sa48.QAAgent.review_like_viewer(_SW, _SW_TITLE, _SW_TOPIC, "")
    check("an unlabelled run keeps the strict reading, so a forgotten lane "
          "cannot buy a pass",
          _un["score"] < _st["score"]
          and "I'd scroll: hook shows no number, no stakes" in _un["notes"],
          "blank %s vs stories %s" % (_un["score"], _st["score"]))

    # The story second-breath rule can still fire: mood with no event in it.
    check("a second beat that shows nothing a witness could have seen still "
          "costs twenty-five",
          "I'd leave at 0:06: the next beat shows nothing I could have seen"
          in _m["notes"], "; ".join(_m["notes"])[:120])

    # Plant: blank the lane table and the story branch is gone -- the swing
    # hook is docked again for having no digit. Proves the branch is live.
    _CG48 = _cg47.ContentGenerator
    _real48 = _CG48.STORY_LANES
    _CG48.STORY_LANES = type(_real48)()
    try:
        _blind = _sa48.QAAgent.review_like_viewer(_SW, _SW_TITLE, _SW_TOPIC,
                                                  "Stories")
        check("with the lane table emptied the story reading is gone, not "
              "silently kept",
              "I'd scroll: hook shows no number, no stakes"
              in _blind["notes"], "; ".join(_blind["notes"])[:120])
    finally:
        _CG48.STORY_LANES = _real48
    check("and the swing reads as a story again once the table is back",
          _sa48.QAAgent.review_like_viewer(
              _SW, _SW_TITLE, _SW_TOPIC, "Stories")["watch"] is True,
          "restoring STORY_LANES did not restore the pass")

    # The lane has to reach the viewer from the crew step, not just from a
    # test. Stubbed employee, real run_step, captured arguments.
    _seen48 = {}

    class _Stub48:
        def own_mistake(self, msg):
            _seen48["mistake"] = msg

        def review_like_viewer(self, lines, title="", topic="", niche=""):
            _seen48["niche"] = niche
            return {"score": 90, "watch": True, "notes": ["ok"]}

    _Stub48.run_step = _sa48.QAAgent.run_step
    _r48 = _Stub48().run_step({"script": _SW, "title": _SW_TITLE,
                               "topic": _SW_TOPIC, "niche": "Stories"})
    check("the crew step hands the viewer the lane it was given",
          _seen48.get("niche") == "Stories" and _r48.get("ok") is True,
          str(_seen48)[:110])

    class _Stub48b:
        mistakes = []

        def own_mistake(self, msg):
            _Stub48b.mistakes.append(msg)

        review_like_viewer = staticmethod(_sa48.QAAgent.review_like_viewer)

    _Stub48b.run_step = _sa48.QAAgent.run_step
    _dead = [{"section": "hook", "text": "You will not believe what happened "
                                         "next, and it changed everything."},
             {"section": "method", "text": "The night felt heavy and the "
                                           "empty park looked lonely."}]
    _r48b = _Stub48b().run_step({"script": _dead, "title": _SW_TITLE,
                                 "topic": _SW_TOPIC, "niche": "Stories"})
    check("and the step still refuses the story the viewer would leave",
          _r48b.get("ok") is False
          and "QA viewer: " in str(_r48b.get("notes")),
          str(_r48b)[:130])
except Exception as _e:  # noqa: BLE001
    check("B48 checks ran", False, str(_e))


# ---------------------------------------------------------------------------
# B49 — the second breath of a story is a scene, not a measurement.
#
# Measured 2026-12-16 on the three scripts that shipped that day: every one of
# them answered payoff_ok False, both Stories runs and the Finance run, and the
# two story runs scored hook 50 against a floor of 70 for it. "The swing swung
# without a breeze and without anyone on it" is the exact beat a scary story is
# supposed to pay at 0:06, and content_gen._payoff_ok could only read it as a
# cliff because it looks for a digit, a currency sign or an instrument unit --
# a rule written while every video on this channel was about money, widened once
# for tech units (2026-12-15) and never for stories. That cap is what fed the
# score under the bar, the bar under the repair loop, and the repair loop into
# the 40-minute shift. So the lane splits here too, and these checks hold the
# split: what a story may now pass, and -- the half that matters more -- what it
# still may not.
# ---------------------------------------------------------------------------
_B49_TOPIC = "Scary Story About The Swing"
try:
    import content_gen as _cg49
    import quality_gate as _qg49

    _B49_SEEN = [
        ("At 2:14 the swing stopped in midair for nine seconds", "a clock"),
        ("On the fourth floor, the door was already open", "a place in a rank"),
        ("In 1994, the habitat logged a pressure alarm at 3 a.m.", "a year"),
        ("He was 11 years old when the tape was found", "an age"),
        ('The report said "unit 7" and nobody corrected it', "a quoted label"),
        ("Nine seconds later the chain went quiet", "a spoken count"),
        ("The swing swung without a breeze and without anyone on it",
         "the subject acting"),
        ("At night, the swing started creaking and squeaking",
         "the subject acting"),
        ("The kid was swinging when they first got there, too",
         "the subject acting"),
        ("The swing stopped twice", "a three-word scene"),
        ("The swing revealed a rusted chain", "something being seen"),
    ]
    _B49_CLIFF = [
        "Three plays that pay",
        "10 tools that changed filming",
        "Here are five things nobody tells you",
        "There are three reasons this happens",
        "It gets darker from here",
        "The story has a twist nobody expects",
        "You won't believe what happens next",
        "The seafloor mystery is real",
        "Nobody expects the ending",
        "The swing.",
        "Here's three signs",
        "A lot of people saw it",
        # Two lines the swing script really shipped, both of which the digit
        # branches used to pay: an errand with a made-up duration, and the cta
        # counted as a checkable line.
        "Find a large oak tree with a swing and watch it for 30 seconds at dusk.",
        "Save this story to check your own backyard tonight.",
        # The machine's own last-resort story line: an honest shape, and still a
        # sentence about the telling rather than the tale.
        "The swing: 3 moments, in order, source named at the end",
        "The swing story stays unfinished and that is the point",
        "The swing: watch till the end",
    ]
    for _ln, _why in _B49_SEEN:
        check("B49 a story beat showing %s pays" % _why,
              _cg49.ContentGenerator("Stories")._payoff_ok(_ln, _B49_TOPIC),
              _ln)
    for _ln in _B49_CLIFF:
        check("B49 the cliff still catches %r" % _ln[:28],
              not _cg49.ContentGenerator("Stories")._payoff_ok(_ln,
                                                               _B49_TOPIC),
              _ln)

    # The other story run that shipped that day, on its own subject. The event
    # list was written from the swing (a thing moving) and could not see the best
    # line in the Reisman script -- "That flashlight beam revealed a huge eyeball
    # in front" -- because there was no verb for a thing being SEEN. Two more
    # shapes matter here: a nine-word line that carries only four content words
    # used to be thrown away by a five-word floor, and a story line still has to
    # name its subject, so the flashlight line on its own is not a beat.
    _B49_RTOPIC = "Garrett Reisman's scary story about seafloor"
    for _ln in ["Reisman put on his mask and switched on a flashlight.",
                "Reisman's flashlight revealed a huge eyeball in front.",
                "Reisman waited outside the habitat and the darkness moved."]:
        check("B49 the Reisman lane sees its own beats: %r" % _ln[:26],
              _cg49.ContentGenerator("Stories")._payoff_ok(_ln, _B49_RTOPIC),
              _ln)
    check("B49 and still refuses a beat that names no subject",
          not _cg49.story_beat_shows("That flashlight beam revealed a huge "
                                    "eyeball in front", _B49_RTOPIC),
          "anaphora is not a scene the title owed")

    # The branch is bound to the lane, not to the words: the same sentences a
    # story earns, the money lane still refuses.
    for _ln, _why in _B49_SEEN:
        if "clock" in _why or "quoted" in _why or "year" in _why \
                or "age" in _why or "spoken" in _why:
            continue          # those carry a number, so money credits them too
        check("B49 Finance still refuses %r" % _ln[:28],
              not _cg49.ContentGenerator("Finance")._payoff_ok(_ln,
                                                               _B49_TOPIC),
              _ln)
    check("B49 the money lane still buys the same seconds the story lane refuses",
          _cg49.ContentGenerator("Finance")._payoff_ok(
              "Set a timer and hold the plank for 30 seconds at dusk.", ""),
          "the errand refusal is lane-bound, not global")
    check("B49 the money path is untouched (dollars pay)",
          _cg49.ContentGenerator("Finance")._payoff_ok(
              "Hostinger pays $140 monthly after 14 days of work.", ""),
          "money")
    check("B49 and so is the tech path (instrument units pay)",
          _cg49.ContentGenerator("Tech")._payoff_ok(
              "It now delivers 67 TOPs and 102 GB/s after a software boost.",
              ""), "tech")
    check("B49 a count with no unit is still no payoff, in any lane",
          not _cg49.ContentGenerator("Tech")._payoff_ok(
              "10 tools that cut render time", "")
          and not _cg49.ContentGenerator("Stories")._payoff_ok(
              "10 tools that cut render time", _B49_TOPIC), "counts")
    check("B49 an empty niche keeps the strict reading",
          not _cg49.ContentGenerator("")._payoff_ok(
              "The swing swung without a breeze", _B49_TOPIC), "blank lane")
    check("B49 no topic cannot be scored on the subject route",
          not _cg49.ContentGenerator("Stories")._payoff_ok(
              "The swing swung without a breeze and without anyone on it"),
          "topicless story beat")
    check("B49 but a clock still pays without one",
          _cg49.ContentGenerator("Stories")._payoff_ok(
              "At 2:14 the swing stopped for nine seconds"), "anchor alone")
    check("B49 a beat made only of shelf words shows nothing",
          not _cg49.story_beat_shows("the true story is a scary tale",
                                     _B49_TOPIC), "shelf words")

    # The scorer is the consumer that matters: it caps the hook at 50, which is
    # what drags a whole video under its bar and into a repair round. Prove the
    # topic actually travels from score_video down to the payoff test, and that
    # it is the topic (not a lucky phrase) doing the work.
    _B49_SW = [
        {"section": "hook", "text": "Why was the kid still swinging when the "
                                    "party started?"},
        {"section": "proof", "text": "The kid was swinging when they first "
                                     "got there, too."},
        {"section": "method", "text": "The swing swung without a breeze and "
                                      "without anyone on it."},
        {"section": "step", "text": "At night, the chain creaked twice with "
                                    "no one near it."},
        {"section": "cta", "text": "Follow for the next one."}]
    _sv49 = _qg49.score_video(_B49_SW, [], "Why the Swing Stops Moving",
                              _B49_TOPIC, "Stories", "kokoro-michael", None)
    check("B49 score_video reads the second breath as a scene",
          (_sv49.get("hook_parts") or {}).get("payoff_ok") is True,
          str(_sv49.get("hook_parts")))
    check("B49 so the hook sub-score reaches its full 100",
          _sv49.get("hook") == 100, _sv49.get("hook"))
    check("B49 and the shape part is paid, not half-credited",
          (_sv49.get("parts") or {}).get("hook_30s") == 25,
          str(_sv49.get("parts")))
    _sv49b = _qg49.score_video(_B49_SW, [], "Why the Swing Stops Moving",
                               "", "Stories", "kokoro-michael", None)
    check("B49 with no topic the same script is not paid on faith",
          (_sv49b.get("hook_parts") or {}).get("payoff_ok") is False,
          str(_sv49b.get("hook_parts")))
    _sv49c = _qg49.score_video(_B49_SW, [], "Earn Money Online", _B49_TOPIC,
                               "Finance", "kokoro-michael", None)
    check("B49 the money lane is not loosened by the story clause",
          (_sv49c.get("hook_parts") or {}).get("payoff_ok") is False,
          str(_sv49c.get("hook_parts")))

    # The QA viewer used to answer this question with its own copy of the rule
    # (a digit counts as concrete), so on the swing run it watched the same
    # method line the scorer refused and called it fine: "Find a large oak tree
    # with a swing and watch it for 30 seconds at dusk" carries "30", and buys a
    # number nobody can go check. Two judges, one line, opposite verdicts, same
    # run. The viewer now reads content_gen.story_beat_shows, so these two
    # answers are pinned to agree in both directions.
    _sa49 = __import__("studio_agents")
    _vw49 = _sa49.QAAgent.review_like_viewer(
        _B49_SW, "Why the Swing Stops Moving", _B49_TOPIC, "Stories")
    check("B49 the viewer stays for the beat the scorer pays",
          "second beat shows something — I stay" in (_vw49.get("notes") or []),
          str(_vw49.get("notes"))[:120])
    _hw49 = [dict(l) for l in _B49_SW]
    _hw49[2]["text"] = ("Find a large oak tree with a swing and watch it for "
                        "30 seconds at dusk.")
    _vw49b = _sa49.QAAgent.review_like_viewer(
        _hw49, "Why the Swing Stops Moving", _B49_TOPIC, "Stories")
    _old_rule = _qg49.concrete_lines([_hw49[2]["text"]], _B49_TOPIC)
    check("B49 a homework line with a number in it is not a beat",
          _cg49.ContentGenerator("Stories")._payoff_ok(_hw49[2]["text"],
                                                       _B49_TOPIC) is False,
          _hw49[2]["text"])
    check("and the viewer leaves on it too",
          any("I'd leave at 0:06" in n for n in (_vw49b.get("notes") or [])),
          str(_vw49b.get("notes"))[:120])
    check("which is the disagreement the old copy caused: digits, not scenes",
          _old_rule >= 1, "concrete_lines(%r)" % _old_rule)

    # The lane list is the only switch: empty it and the story clause stops
    # firing, which proves the rule reads the shared list instead of a copy.
    _CG49 = _cg49.ContentGenerator
    _keep49 = _CG49.STORY_LANES
    try:
        _CG49.STORY_LANES = ()
        check("B49 the clause lives on the shared lane list",
              not _CG49("Stories")._payoff_ok(
                  "The swing swung without a breeze and without anyone on it",
                  _B49_TOPIC), "fired with the lanes emptied")
    finally:
        _CG49.STORY_LANES = _keep49
    check("B49 and the lane list came back whole",
          _CG49("Stories")._payoff_ok(
              "The swing swung without a breeze and without anyone on it",
              _B49_TOPIC), "restored")
    check("B49 nothing raises on garbage input",
          _cg49.story_beat_shows(None, None) is False
          and _CG49("Stories")._payoff_ok(None, None) is False,
          "raises")
except Exception as _e:  # noqa: BLE001
    check("B49 checks ran", False, str(_e))


print()
try:
    if FAILS:
        print(f"FAIL {len(FAILS)} | " + "; ".join(FAILS))
        sys.exit(1)
    print(f"PASS {len(NAMES)} | SKIP 0 | FAIL 0")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
