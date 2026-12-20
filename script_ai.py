"""Draft and critique scripts from retrieved evidence; model output still requires review."""
import json
import os
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

_BASE = Path(__file__).resolve().parent
if os.environ.get("JOJO_TEST") != "1":
    load_dotenv(_BASE / ".env")

# Pinned proven model first, evergreen alias next. Dead pins removed
# (gemini-2.5-flash 404s for new users — it only wasted retries).
# Measured 2026-12-15 07:18 overnight: the drafting lane returned NOTHING on a
# run that had a key and a quota bank. The two aliases on this key answered
# 503 "high demand" and a 90s stall, so a spent rung was the end of the ladder
# and every topic parked with "no supported draft returned". The free lite tier
# on the SAME key answered the same probe in 0.8s, so the ladder now has a third
# rung: weaker prose, but prose that arrives beats a script that never does.
# Order is measured, not assumed — 3.5-flash first (best), lite second (fast,
# reliable), the evergreen alias last (it is the one that hung).
MODELS = ("gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-flash-latest")

#: How long one draft ask may take before its rung is called dead, and how long
#: the socket itself is allowed to stay open. Measured 2026-12-15 on this key:
#: the 25s cap killed every gemini draft ask while the same calls answered at
#: 100-170s (6466 output tokens of thinking on one), and one ask that answered
#: nothing held its socket open for 13 minutes because the SDK had no timeout of
#: its own -- the future gave up, the connection did not. An unattended factory
#: can pay two and a half minutes for the better prose; it cannot pay a hung
#: socket, and a ladder that quits before the answer lands is how a night
#: delivers 0/4. The race cap is the whole ladder, not one rung.
#: Re-measured the same evening on the widened eight-excerpt prompt: every
#: gemini ask still died at 150s, so the cap was shorter than the ask, not
#: longer than the patience of an unattended night. 240s covers the tail the
#: free tier actually shows; the two-hang break keeps a sick rung from being
#: dialled a third time.
DRAFT_WAIT_SEC = 240
RACE_WAIT_SEC = 3 * DRAFT_WAIT_SEC + 30

#: How soon a defeated draft ladder may be worth asking again when no lane is
#: on a strike or a silence snooze. Measured 2026-12-16 15:44 with all three
#: lanes healthy: the outage record the shift reads said "first lane opens in
#: 0m", which is not a clock -- the shift stopped, and the next shift started
#: straight into the same exhausted lanes. One ask costs minutes of wall clock,
#: so an answer sooner than this cannot have learned anything new.
OUTAGE_FLOOR_SEC = 300

SECTIONS = ["hook", "method", "step", "step", "step", "step", "proof", "cta"]

# UNSTOCK-1 skeleton variety: hook-method-4proof-cta stops being the
# only skeleton. Rotations use the same 8-line, same-section vocabulary
# (prosody/gate/teeth stay label-based) in different orders. Same
# skeleton twice in a row equals rework. Predictable equals skippable.
SKELETONS = {
    "standard": ["hook", "method", "step", "step", "step", "step",
                 "proof", "cta"],
    "proof-first": ["hook", "proof", "step", "step", "step", "step",
                    "method", "cta"],
    "fail-first": ["hook", "step", "method", "step", "step", "proof",
                   "step", "cta"],
}


def pick_skeleton(avoid=()) -> str:
    """Rotate skeletons: never the last one used, and never one already in
    `avoid` -- a pile of competing drafts needs different shapes, not the
    same shape four times (measured 2026-11-06: all four drafts of one run
    came back "standard", because nothing told this function what the pile
    had already taken). Returns the name. Never raises."""
    try:
        import json as _jsS
        import os as _oS
        _p = str(_BASE / "output" / ".last_skeleton.json")
        _last = ""
        try:
            _last = str((_jsS.loads(open(_p, encoding="utf-8").read())
                         or {}).get("skeleton", ""))
        except Exception:  # noqa: BLE001
            pass
        _ban = {str(a) for a in (avoid or ())}
        for _name in ("standard", "proof-first", "fail-first"):
            if _name != _last and _name not in _ban:
                return _name
        for _name in ("standard", "proof-first", "fail-first"):
            if _name != _last:
                return _name
        return "standard"
    except Exception:  # noqa: BLE001
        return "standard"


def mark_skeleton(name: str) -> None:
    """Record the used skeleton. Never raises."""
    try:
        import json as _jsM
        import os as _oM
        _b = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(_b, "output", ".last_skeleton.json"),
                  "w", encoding="utf-8") as _f:
            _f.write(_jsM.dumps({"skeleton": str(name or "standard")}))
    except Exception:  # noqa: BLE001
        pass


_DRAFT_SKELETON = "standard"


def begin_draft(avoid=()) -> str:
    """Open a draft: rotate the skeleton (never last, never one in `avoid`),
    set it active for _prompt/_validate, return its name. Same skeleton twice
    in a row equals rework — rotation makes repeats impossible. Never
    raises."""
    global _DRAFT_SKELETON
    try:
        _DRAFT_SKELETON = pick_skeleton(avoid)
    except Exception:  # noqa: BLE001
        _DRAFT_SKELETON = "standard"
    try:
        _CTA_GOAL[0] = pick_cta_goal()
    except Exception:  # noqa: BLE001
        pass
    return _DRAFT_SKELETON


_CTA_GOAL = ["follow"]


def pick_cta_goal() -> str:
    """UNSTOCK-3 CTA rotation: follow/save/comment cycle, never the
    last one used. The rotation learns (conversion tracked per goal in
    cta_track.jsonl) instead of cycling blind. Never raises."""
    try:
        import json as _jsC
        import os as _oC
        _b = os.path.dirname(os.path.abspath(__file__))
        _p = os.path.join(_b, "output", ".last_cta.json")
        _last = ""
        try:
            _last = str((_jsC.loads(open(_p, encoding="utf-8").read())
                         or {}).get("goal", ""))
        except Exception:  # noqa: BLE001
            pass
        for _g in ("follow", "save", "comment"):
            if _g != _last:
                return _g
        return "follow"
    except Exception:  # noqa: BLE001
        return "follow"


def mark_cta_goal(goal: str) -> None:
    """Record the used CTA goal. Never raises."""
    try:
        import json as _jsCG
        import os as _oCG
        _b = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(_b, "output", ".last_cta.json"),
                  "w", encoding="utf-8") as _f:
            _f.write(_jsCG.dumps({"goal": str(goal or "follow")}))
    except Exception:  # noqa: BLE001
        pass


def cta_goal() -> str:
    """Active CTA goal for this draft. Never raises."""
    try:
        return str(_CTA_GOAL[0] or "follow")
    except Exception:  # noqa: BLE001
        return "follow"


def draft_skeleton() -> list:
    """Active section order. Never raises."""
    try:
        return list(SKELETONS.get(_DRAFT_SKELETON, SECTIONS))
    except Exception:  # noqa: BLE001
        return list(SECTIONS)


def api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip().strip("\"'")


def available() -> bool:
    return bool(api_key())


def _mean(vals):
    return (sum(vals) / len(vals)) if vals else None


def _median(vals):
    """The headline stat is a median on purpose: one 97%-retention outlier
    among three videos should not tell the brain what a hook usually
    holds, and the label the model reads says 'median'."""
    try:
        import statistics
        return statistics.median(vals) if vals else None
    except Exception:  # noqa: BLE001
        return _mean(vals)


def _loop_history(limit: int = 8) -> str:
    """The channel's own recent films on the tension meter, for the writer.

    Nothing here measures a new thing: `quality_gate` already writes
    `telemetry.loop_chain` into every sidecar. This only puts that reading in
    front of the next draft, because rule 9b asks the writer for a shape it has
    never been scored on. Measured 2026-12-17: the newest shipped film reads
    0/8 beats breaking an expectation -- a flat list, aired. Below three films
    the sample is too small to call a median, so the block stays silent.
    """
    try:
        import glob as _gl
        _fs = sorted(_gl.glob(str(_BASE / "output" / "*.gate.json")),
                     key=lambda p: os.path.getmtime(p))[-limit:]
        ratios, flat, n = [], 0, 0
        for _f in reversed(_fs):
            try:
                with open(_f, encoding="utf-8", errors="replace") as _fh:
                    _lc = (json.loads(_fh.read()).get("telemetry")
                           or {}).get("loop_chain") or {}
                if not _lc.get("measured"):
                    continue
                _r = float(_lc.get("violation_ratio") or 0.0)
                ratios.append(_r)
                n += 1
                flat += 1 if _r <= 0.0 else 0
            except Exception:  # noqa: BLE001
                continue
        if n < 3:
            return ""
        return ("- Tension, measured on your last %d films: %d of them had ZERO "
                "beats that break an expectation (median %.2f of beats breaking "
                "one). That is the flat list rule 9b exists to stop. One beat "
                "built from a contradiction your own excerpts already contain "
                "pulls harder than one more shared noun." % (n, flat,
                                                             _median(ratios)))
    except Exception:  # noqa: BLE001
        return ""


def _live_channel_note() -> str:
    """What this channel measures tonight, recomputed from its own upload
    ledger at every draft.

    Why: rule 12 below was typed by hand in October and froze there. A
    model steered by a stale number obeys history that may no longer be
    true, and no one can tell from inside the prompt. This reads the same
    ledger the growth page reads, so the brain and the owner look at one
    measurement. Never raises: a missing, short or malformed ledger means
    an empty string and the prompt behaves exactly as it did before.

    Aggregates only -- no titles, no dollar figures. The ledger is full of
    "$3k/Mo" style titles and rule 10 bans income promises in a script, so
    quoting them here would teach the model to break its own gate.
    """
    try:
        cache = getattr(_live_channel_note, "_cache", None)
        path = _BASE / "output" / ".forge" / "outcomes.jsonl"
        try:
            stamp = (path.stat().st_mtime_ns, path.stat().st_size)
        except Exception:  # noqa: BLE001
            return ""
        if cache is not None and cache[0] == stamp:
            return cache[1]
        rows = []
        for _ln in open(path, encoding="utf-8", errors="replace"):
            try:
                _r = json.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(_r, dict):
                rows.append(_r)
        parts = []
        curved = []
        for _r in rows:
            _rt = _r.get("retention") or {}
            _h = _rt.get("hook30")
            _a = _rt.get("avg")
            try:
                _h = float(_h) if _h is not None else None
                _a = float(_a) if _a is not None else None
            except Exception:  # noqa: BLE001
                continue
            if _h and 0 < _h <= 2 and _a and 0 < _a <= 2:
                curved.append((str(_r.get("title") or ""), _h, _a))
        if len(curved) >= 3:
            _hs = [h for _t, h, _a in curved]
            _as = [a for _t, _h, a in curved]
            _ask = ("how", "why", "what", "is", "can", "does", "should")
            _qv = [(t, h) for t, h, _a in curved
                   if (t.split(" ")[0] or "").lower() in _ask]
            _ov = [(t, h) for t, h, _a in curved
                   if (t.split(" ")[0] or "").lower() not in _ask]
            _short = [h for t, h, _a in curved if len(t) <= 55]
            _long = [h for t, h, _a in curved if len(t) > 55]
            lines = [f"- {len(curved)} uploads with a real 0-30s curve. "
                     f"Median hook hold {_median(_hs):.2f}, median "
                     f"watch-through {_median(_as):.2f}."
                     + ("" if len(curved) >= 8 else
                        " Only this many have reported yet, so it is a "
                        "hint, not a rule.")]
            if len(_qv) >= 2 and len(_ov) >= 2:
                lines.append(
                    f"- Openers that ask (how/why/what/does) hold "
                    f"{_mean([h for _t, h in _qv]):.2f} across "
                    f"{len(_qv)} videos. Other openers hold "
                    f"{_mean([h for _t, h in _ov]):.2f} across "
                    f"{len(_ov)}. Follow the higher one, but do not copy "
                    f"the shape into every video -- the sample is small.")
            if len(_short) >= 2 and len(_long) >= 2:
                lines.append(
                    f"- Title/opener 55 characters or less holds "
                    f"{_mean(_short):.2f} ({len(_short)} videos); longer "
                    f"holds {_mean(_long):.2f} ({len(_long)}).")
            parts.append("\n".join(lines))
        lessons = _recent_lessons()
        if lessons:
            parts.append("- What this channel just learned the hard way "
                         "(do not repeat it):\n" + lessons)
        _lh = _loop_history()
        if _lh:
            parts.append(_lh)
        text = to_ascii("\n".join(parts)).strip() if parts else ""
        try:
            _live_channel_note._cache = (stamp, text)
        except Exception:  # noqa: BLE001
            pass
        return text
    except Exception:  # noqa: BLE001
        return ""


def _recent_lessons() -> str:
    """The newest few entries of the crew's own lesson ledger, one line
    each, money figures stripped. This is the memory the trained student
    never got: it updates with every run instead of only when someone
    finds time to retrain a model."""
    try:
        # Resolve the ledger at READ time, in this order:
        #  * JOJO_STATE_DIR, if set -- the sandbox pointer that keeps a test
        #    run out of the file the crew actually learns from (#63);
        #  * otherwise _BASE/output, which is the same default and is the
        #    handle a test swaps to feed the reader a fixture channel
        #    (test_live_channel_note.py proves the numbers come from files).
        # Importing studio_agents.LESSONS_FILE as a fixed constant, which is
        # what the first pass here did, silently pinned the reader to the
        # real ledger and broke that swap.
        _env = (os.getenv("JOJO_STATE_DIR", "") or "").strip()
        if _env:
            _lp = Path(_env) / ".agent_lessons.json"
        else:
            _lp = _BASE / "output" / ".agent_lessons.json"
        data = json.loads(_lp.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(data, list):
            return ""
        seen, picked = set(), []
        for item in reversed(data):
            try:
                txt = str(item.get("lesson") or "").strip()
            except Exception:  # noqa: BLE001
                continue
            if not txt:
                continue
            txt = " ".join(txt.split())[:150]
            try:
                import re as _reL
                # The same lesson with different scores is one lesson; four
                # copies of it in a 4GB model's prompt is four fifths of its
                # memory spent on nothing new.
                _key = txt.split("(", 1)[0][:48].lower()
                txt = _reL.sub(r"\$\s?\d[\d,.]*[kKmM]?(?:/\w{1,6})?",
                               "an income figure", txt)
            except Exception:  # noqa: BLE001
                _key = txt[:48].lower()
            if _key in seen:
                continue
            seen.add(_key)
            picked.append("* " + txt)
            if len(picked) >= 4:
                break
        return "\n".join(reversed(picked))
    except Exception:  # noqa: BLE001
        return ""


#: Measured 2026-12-15 rather than assumed: `ollama ps` reads CONTEXT 4096 for
#: qwen3:4b on Ollama 0.40.13 with no OLLAMA_CONTEXT_LENGTH set, and a
#: production-shaped draft prompt costs 3,008 prompt tokens for 12,156 chars
#: (4.03 chars/token). The draft lane asks 1,200 tokens of script back on top of
#: that, so 3,008 + 1,200 walks past the window the daemon hands it, and Ollama
#: answers by evicting the HEAD of the message -- the numbered rules -- while
#: the caller only sees a script that ignores them. This is the keyless lane, so
#: it is the brain a buyer with no API key actually runs on. Every local call
#: therefore states the window it needs (see `_brain_body`), and a prompt that
#: cannot fit even the ceiling is trimmed by `max_chars` below.
#: LOCAL_CHARS_PER_TOKEN is the pessimistic 3.0 instead of the measured 4.03 so
#: JSON braces, non-ASCII and chat-template overhead stay inside the estimate,
#: and the ceiling is a KV-cache guard: 8,192 costs roughly half a gigabyte
#: more than 4,096 on this model, which a small laptop may not have to spare.
LOCAL_NUM_CTX_DEFAULT = 4096
LOCAL_NUM_CTX_CEIL = 8192
LOCAL_CHARS_PER_TOKEN = 3
LOCAL_CTX_MARGIN = 96


def _est_tokens(text) -> int:
    """Prompt tokens at the pessimistic ratio above. Never raises."""
    try:
        return int(len(str(text or "")) / LOCAL_CHARS_PER_TOKEN) + 1
    except Exception:  # noqa: BLE001
        return 0


def _local_ctx(content_len, num_predict) -> int:
    """The window a local call needs for this much prompt and that much
    answer: never under what the daemon already gives, never over the ceiling
    this machine is willing to hold in its KV cache."""
    try:
        _need = (_est_tokens("x" * int(content_len))
                 + int(num_predict or 0) + LOCAL_CTX_MARGIN)
    except Exception:  # noqa: BLE001
        return LOCAL_NUM_CTX_DEFAULT
    return max(LOCAL_NUM_CTX_DEFAULT, min(LOCAL_NUM_CTX_CEIL, _need))


def _local_prompt_budget(num_predict, num_ctx=LOCAL_NUM_CTX_CEIL) -> int:
    """Chars of prompt that fit beside a `num_predict`-token answer inside
    `num_ctx`, using the same margin the window is sized with."""
    try:
        return max(600, (int(num_ctx) - int(num_predict) - LOCAL_CTX_MARGIN)
                   * LOCAL_CHARS_PER_TOKEN)
    except Exception:  # noqa: BLE001
        return 600


def _prompt(topic: str, niche: str, taken_lines, taken_titles,
            hint: str = "", max_chars: int = 0,
            _no_live: bool = False) -> str:
    try:
        order = ", ".join(draft_skeleton())
    except Exception:  # noqa: BLE001
        order = "hook, method, step, step, step, step, proof, cta"
    try:
        goal = cta_goal()
    except Exception:  # noqa: BLE001
        goal = "follow"
    avoid = ""
    if taken_lines:
        avoid += "\nNEVER reuse these exact lines:\n" + "\n".join(
            f"- {line}" for line in list(taken_lines)[-40:])
    if taken_titles:
        avoid += "\nNEVER reuse these titles:\n" + "\n".join(
            f"- {t}" for t in list(taken_titles)[-20:])
    stories_rules = ""
    if (niche or "").lower() == "stories":
        stories_rules = """
 STORY-HONESTY RULES (this niche lives or dies on trust):
 S1. NEVER invent names, dates, places, or numbers. No haunted house
     names, no years, no body counts, no "based on a true story" claims
     unless supporting excerpts establish them; the topic itself is not evidence.
 S2. Dread, not gore: mood, quiet, wrong details, echoes. One question
     per video, never answered fully (retention lives in the gap).
 S3. keyword must be a FILMABLE dark visual: mood + place + light
     ("dark hallway night", "candle bedroom shadow"). NEVER faces.
 S4. Tell ONE chill per video. Name its shape in the hook or method.
"""
    movie_rules = ""
    if (niche or "").lower() == "movies":
        movie_rules = """
 MOVIE-FACT RESEARCH RULES (this niche lives or dies on truth):
 M1. Every fact needs a relevant source excerpt (interview, making-of or
     box-office record). Model familiarity is not evidence; do not replace
     a missing excerpt with something you remember.
 M2. Name the film early and explain a supported reveal, without inventing
     a shock, year, number or record to fill a slot.
 M3. keyword must be a FILMABLE visual: era + place + object/mood
     ("1970s boxing gym", "spaceship corridor dark", "film set camera").
     NEVER proper names alone ("Tom Hanks") — stock libraries can't match
     faces, and a wrong face is worse than a moody room.
 M4. Tell ONE film's story per video. Name it in the hook or method.
"""
    beats_rules = ""
    try:
        from content_gen import ContentGenerator as _CGB
        _story_lane = ((niche or "").strip().lower()
                       in _CGB.STORY_LANES)
    except Exception:  # noqa: BLE001
        _story_lane = False
    if _story_lane:
        # Measured 2026-12-16 on the swing run: the horror short came back
        # with "Find a large oak tree with a swing and watch it for 30 seconds
        # at dusk" in a step slot, because rule 1 tells every lane to teach a
        # specific and rule 2c calls the viewer's own move a step. A scary
        # story is not the viewer's errand. The slot keeps its label (prosody,
        # the teeth and the title maker all read it) and changes meaning.
        beats_rules = """
 NARRATIVE SLOTS (this lane tells, it does not train):
 B1. "step" and "method" are BEATS of what happened, in the order it
     happened. They are never instructions: no line before the cta tells
     anyone to do, check, watch, try, save or comment anything.
 B2. A beat earns its place by adding one thing the last beat did not -- a
     detail someone could have seen, a turn, a cost. A mood adjective with
     no event in it is not a beat.
 B3. Specificity here is a seen detail: the time, the object, the sound, the
     thing that was missing. Not a number added to look precise, not a
     how-to. Rule 1 is satisfied by the story being checkable, not by the
     viewer being given homework.
 B4. The cta is the only line that may address the viewer.
"""
    live = "" if _no_live else _live_channel_note()
    live_block = ""
    if live:
        live_block = ("\n WHAT THIS CHANNEL MEASURES RIGHT NOW, live from "
                      "its own upload ledger (the newest memory this "
                      "channel has -- recomputed on every draft, so it "
                      "outranks any number written into these rules months "
                      "ago). Follow the pattern; NEVER quote these numbers "
                      "inside a spoken line:\n" + live + "\n")
    _out = f"""You write viral faceless YouTube Shorts for one wide research
channel: the subject may be a person, a match, a film, an animal, an event, a
machine or a way to earn. The NICHE line below owns the grammar of the script --
read it before writing, because a story lane tells a scene and a how-to lane
teaches a move, and neither one borrows the other's shape.
You are a research channel with no past: you read pages, compare them and
report what is on them. You have never done the thing, so you never say you did.
TOPIC: {topic}
NICHE: {niche}
{movie_rules}{stories_rules}{beats_rules}
 RULES (no exceptions):
 1. Every line must teach something SPECIFIC: a mechanism, a number, a named
    technique, a concrete mistake. Generic filler ("stay consistent", "work
    hard", "eat healthy") is FORBIDDEN unless paired with a specific how.
 2. Evidence before specificity: every mechanism, instruction, interface label,
    integration and result needs a supporting excerpt about this exact subject.
    The topic and a familiar product name are NOT evidence. If the excerpts
    cannot support a useful explanation, return no lines and name what is missing.
 2b. A NUMBER ONLY IF YOU HAVE ONE that supports this exact claim in context.
    Otherwise say WHAT CHANGES IT only when the change is also supported.
    Minutes, costs and counts the viewer spends are factual claims too, not
    exemptions. Do not substitute an unrelated receipted number. Never add a
    number, quote or named source merely to satisfy a score.
 2c. "editorial" means the line claims nothing about the world, so it needs no
    excerpt: the move the VIEWER performs on their own screen ("paste the
    essay, ask for a line-by-line critique") is instruction, not evidence.
    Refusing a whole script for want of a receipt for such a step is a wasted
    render -- measured 2026-12-15, a live refusal asked for "direct usage
    instructions from the sources" while the schema already allowed the step.
    But the second a line names a button, a price, a model, a feature, a
    capability or an outcome, it is factual and rule 2 owns it.
 3. Spoken style: contractions, direct "you", short punchy sentences.
 4. Each line MAX 90 characters (they become on-screen captions).
  5. Hook = curiosity gap naming the exact topic. CTA = one action
     driving ONE goal ({goal}): follow asks the follow, save asks
     the save ("save this for payday"), comment asks one question.
     Never two asks.
 6. visual = the required demonstration: starting state, visible action,
    and observable result that would substantiate this line. For software,
    name the actual screen and state change; a laptop, typing hands or an
    abstract animation demonstrates nothing. keyword is a short label only,
    not evidence or permission to substitute stock. Do not claim footage exists.
 7. PAYOFF-FIRST: name the supported result early, with its conditions and
    limitations. Do not promise a time, cost or outcome to create a hook.
    Each step must advance the same explanation; the proof must show its result.
    The proof line also carries its RECEIPT: a figure written the way the page
    above wrote it ("$145 billion", not "huge"), or the name of the page that
    states it. A proof with neither is parked by the gate, and a summary of the
    steps you just sourced still reads as an assertion (measured 2026-12-17:
    "pizza tops money charts, rice tops daily-eater charts" parked the film).
 8. Draft narration in English, preserving correct names and qualifications.
    Unicode is valid JSON; exact source quotations must not be altered.
    No emojis, @handles or #hashtags in spoken narration.
 9. CHAINED, NOT STACKED: every line must share at least one content word
     with an earlier line ("that $2M stunt", "this exact stack"). The proof
     must recall the hook's noun. Eight linked lines feel like one person
     talking; eight stacked lines feel like eight strangers.
 9b. THE LADDER, NOT THE TEASE: a shared noun makes a chain legible, it does not
     make it pull. A beat pulls when it breaks an expectation the viewer already
     holds, and the next beat repairs it in a way that breaks another one. Build
     that ladder out of the CONTRADICTIONS ALREADY IN YOUR SOURCES -- the page
     that calls it a ticket and not a phone, the fee table whose own total
     disagrees with its headline, the step the vendor's instructions skip. Two
     lines cannot be faked into it: never withhold an answer you already have to
     manufacture suspense (rule 7), and never borrow a drama that did not happen
     (rule 13) -- an invented "my brother vanished" is a lie the gate parks and a
     viewer forgives once. Fuel is concreteness: an answer with less detail than
     the question it closes reads as a swindle and costs the follow. The gate
     reports violation_ratio, loops_opened/closed per script as TELEMETRY, so the
     ladder shows in the receipt even though no threshold is proven yet.
 10. NO INCOME PROMISES in hook/method/step/proof lines: never write $ amounts
     tied to per-month, profit, income, earned, made, passive, or guarantee
     ("$3,200/month", "$12,400 profit", "earned $1,200", "$500 a month").
     Spending and timing claims need supporting evidence too. A receipted
     example is not a guaranteed result for the viewer. No line is exempt.
 11. SPEAK, DON'T FILL IN A FORM: never paste the topic phrase into a line.
     "Thrift store furniture flipping for cash method: 2 hrs" is a search
     box, not a person talking. Say the thing the way you'd say it to a
     friend ("that couch", "the chair", "the frame") and let the work carry
     the topic. Every line still has to be ABOUT the topic -- through the
     object, the move, the mistake.
 12. HOOK FORM, MEASURED ON THIS CHANNEL (15 uploads with a real 0-30s
     retention curve, averaged -- an October baseline): open on something
     concrete, never on an article title. A "How / Why / What" opener held
     0.72 vs 0.81. An opener over ~55 characters held 0.69 vs 0.82 -- the
     long one loses the viewer before the second caption lands. NEVER open
     on a command to stop ('Stop trying to...', 'Don't buy...', 'Forget
     talent...'): the owner's words, 2026-11-07 -- 'it is really stupid to
     start all our vids by stop trying to'. Name the cost of the wrong move
     instead of ordering the viewer to quit it. Small
     sample -- obey the FORM, never invent a figure to fill it. Where the
     LIVE LEDGER block below disagrees with these numbers, the live ledger
     wins: it is recomputed from the uploads on disk, these are history.
 13. YOU ARE NOT THE GUY WHO DID THE THING. Nobody here flipped a sofa,
     opened a store, ran a campaign or waited for a support chat, and no
     camera ever saw us do any of it. What this channel sells is FINDING
     and CHECKING, so that is the voice: "GoDaddy's own support page calls
     it a ticket, not a phone number", "the fee list says US$0.20 per
     item", "most resellers skip the weight limit". The only first person
     this script owns is READ / CHECKED / COMPARED / FOUND, and only about
     the pages listed above. Forbidden in every line: a past-tense
     personal result ("I set up", "I refinished", "I turned that couch
     into", "after 12 minutes the agent fixed my site", "my first client
     paid"). That is a lie about a life -- the gate parks it, and a viewer
     who catches it stops believing every other number too. Describing the
     VIEWER's work in second person ("you sand it", "you list it") is fine
     and encouraged: that life is theirs, not ours.
{live_block}{hint}
{avoid}

Return ONLY valid JSON, no markdown fences. Each line makes one supported point.
Use exactly 8 lines in this order only if the evidence supports them: {order}.
Each line has this shape:
{{"section": "hook|method|step|proof|cta", "text": "complete narration",
"keyword": "short subject label", "claim_type": "factual|editorial",
"support": [{{"source_id": "supplied source ID", "quote": "exact excerpt"}}],
"support_note": "why the excerpt supports the WHOLE line, subject, conditions and limits",
"demonstration_required": {{"starting_state": "visible setup and relevant context",
"action": "what visibly happens", "observable_result": "what proves this specific point"}}}}
Return {{"lines": [line objects]}}. Editorial means no factual assertion, including
implied promises; use empty support and explain that classification in support_note.
For an editorial CTA, the shot may hold the preceding demonstrated result, not new stock.
Exact source quotations may contain Unicode; NEVER normalize or paraphrase their bytes.
If evidence is insufficient, return {{"lines": [], "missing_evidence": ["specific gap"]}}.
Do not invent sources, local media paths, observed outcomes or a review approval."""

    if not max_chars or len(_out) <= int(max_chars):
        return _out
    # Over the window a small model can hold. Sacrifice in value order, and
    # rebuild by calling myself with less -- the template stays one template.
    #  1. the live note: aggregate steering. Valuable, but it changes the
    #     shape of a script, it does not make a line true or false.
    #  2. the oldest titles: which topics were already covered. The newest
    #     few carry nearly all of that; the list is ordered oldest first.
    #  3. the exact lines already spoken: LAST and never all at once, because
    #     this is what keeps quality_gate's no_repeat complaint off the render
    #     -- a prompt that re-uses a line is a prompt that loses the gate.
    #  4. NEVER the numbered rules: they are the contract that makes the
    #     script honest, so a caller that still cannot fit grows the window up
    #     to LOCAL_NUM_CTX_CEIL instead of cutting them.
    if live_block:
        return _prompt(topic, niche, taken_lines, taken_titles, hint,
                       max_chars=max_chars, _no_live=True)
    _nt = len(taken_titles or [])
    if _nt > 2:
        return _prompt(topic, niche, taken_lines,
                       list(taken_titles)[-_nt // 2:], hint,
                       max_chars=max_chars, _no_live=True)
    _nl = len(taken_lines or [])
    if _nl > 2:
        return _prompt(topic, niche, list(taken_lines)[-_nl // 2:], [], hint,
                       max_chars=max_chars, _no_live=True)
    return _out


_ASCII_FOLDS = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                "\u2013": "-", "\u2014": "-", "\u2010": "-", "\u2011": "-",
                "\u2012": "-", "\u2212": "-", "\u2026": "...",
                "\u00d7": "x", "\u2044": "/", "\u00a0": " ",
                "\u2028": " ", "\u2029": " ", "\u2032": "'", "\u2033": '"'}


#: A page served as text/html with no charset is decoded as latin-1/cp1252, so
#: its UTF-8 punctuation arrives in the excerpt cache already damaged: "AI’s"
#: reads "AIâs" (measured 2026-12-15, live, in the window handed to the draft).
#: Dropping those bytes would spell "AIs". They are rebuilt here from the
#: encodings that actually produce them, so the repair cannot drift from the
#: damage, and it runs before the fold so the caption reads "AI's".
_MOJIBAKE = {}
for _m_src, _m_fix in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'),
                       ("\u201d", '"'), ("\u2013", "-"), ("\u2014", "-"),
                       ("\u2026", "..."), ("\u2022", "-"), ("\u00a0", " "),
                       ("\u00ad", "")):
    for _m_enc in ("cp1252", "latin-1"):
        try:
            _m_key = _m_src.encode("utf-8").decode(_m_enc, "ignore")
            if len(_m_key) > 1:
                _MOJIBAKE.setdefault(_m_key, _m_fix)
        except Exception:  # noqa: BLE001
            continue


def to_ascii(text: str) -> str:
    """One normalizer: model output -> speakable, displayable ASCII.
    Proven live 2026-10-31: the model writes U+202F (narrow no-break space)
    in front of units -- "30\u202fmin", "15\u202fmin dry". Invisible in every
    log, unreadable by the TTS voice, and the pipeline aborts on it, so a
    genuinely good script ("Add new legs: 4-inch metal hairpin legs cost $8
    each, bolt in 30 sec") died on spaces nobody can see. The parse path
    already folded curly quotes and dashes but nothing folded the space
    family, and the critic's repairs bypassed the parse path entirely.

    Folds what has an ASCII equivalent, drops what has none (zero-width
    joiners, combining marks). Never raises, never returns non-ASCII.
    """
    t = str(text or "")
    try:
        for _moji, _right in _MOJIBAKE.items():
            t = t.replace(_moji, _right)
        t = t.replace("\u202f", " ").replace("\u2009", " ")  # narrow/thin sp
        t = t.replace("\u2007", " ").replace("\u200a", " ")  # figure/punct sp
        t = t.replace("\u200b", "").replace("\ufeff", "")    # zero width
        t = "".join(" " if ord(c) == 0xa0 else c for c in t)
        import unicodedata as _ud
        t = "".join(c for c in _ud.normalize("NFKD", t)
                    if not _ud.combining(c))
        for _k, _v in _ASCII_FOLDS.items():
            t = t.replace(_k, _v)
        t = t.encode("ascii", "ignore").decode("ascii")
    except Exception:  # noqa: BLE001
        try:
            t = t.encode("ascii", "ignore").decode("ascii")
        except Exception:  # noqa: BLE001
            t = ""
    return t


_UNITS = {"s": "second", "sec": "second", "secs": "second",
          "second": "second", "seconds": "second",
          "min": "minute", "mins": "minute",
          "minute": "minute", "minutes": "minute",
          "hr": "hour", "hrs": "hour",
          "hour": "hour", "hours": "hour"}


def expand_units(text: str) -> str:
    """Write every duration the way a person actually says it.

    Render 13's own captions: "SCAN EACH ITEM 30 S", "5 S PER STAPLE", "SAND
    LEGS 2 MIN EACH". The voice reads those letters out loud -- "thirty ess",
    "five ess per staple", "two min" -- and that stumble is the single
    clearest tell that a line was filled into a form rather than said by
    someone who has done the work. The model reaches for shorthand because
    rule 4 caps a line at 90 characters; the cap stays, the shorthand goes.

    Also repairs the lost comma in "staple remover-5 s per staple", which the
    voice runs together as one word. Never raises.
    """
    t = str(text or "")
    try:
        import re as _re

        def _fix(m):
            n, sep, tail = m.group(1), m.group(2) or "", (m.group(3) or "").lower()
            word = _UNITS.get(tail)
            if not word:
                return m.group(0)
            if "-" in sep:
                # "two 30-s coats" is a compound adjective, not a count: the
                # voice needs "thirty-second coats", never "thirty seconds
                # coats".
                return f"{n}-{word}"
            return f"{n} {word}" + ("" if n == "1" else "s")

        # The separator must be real: "90s" (the decade) and "20s" are not
        # "90 seconds", so a bare digit-then-s with nothing between is left
        # exactly as written.
        t = _re.sub(r"\b(\d+(?:\.\d+)?)(\s*-\s*|\s+)"
                    r"(s|secs?|mins?|hrs?|hours?|seconds?)\b", _fix, t)
        t = _re.sub(r"([A-Za-z])-(\d+)(?=[\s.,!?]|$)", r"\1, \2", t)
    except Exception:  # noqa: BLE001
        pass
    return t


def _parse_json(text: str) -> Dict:
    """Unwrap JSON without changing source quotes or rescuing incomplete evidence."""
    text = (text or "").strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("model response must be a JSON object")
    return data


#: Drafts that were only readable after a stray quote was removed.
#: Measured 2026-12-17 00:51, live: groq returned all 7 sections of "why
#: mechanics are leaving the business" and wrote `}},"{"section":` and
#: `},"},"{"section":` where `},{` and `}},` were meant. The strict door died at
#: char 604, three attempts burned, and the shift stopped for an hour on a lane
#: that had just answered. A quote between two structural tokens is formatting;
#: a missing excerpt is a claim. Only the first is repaired here.
_SALVAGE_GAP = frozenset("{}[],:")
_salvage = {"edits": 0, "drafts": 0}


def draft_salvage() -> dict:
    """{"edits", "drafts"} since import — how many drafts were read only after a
    stray quote was dropped. Never raises, never None."""
    try:
        return dict(_salvage)
    except Exception:  # noqa: BLE001
        return {"edits": 0, "drafts": 0}


def _walk_strings(node):
    """Every string in a parsed payload, keys included."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for _k, _v in node.items():
            yield _k
            yield from _walk_strings(_v)
    elif isinstance(node, (list, tuple)):
        for _v in node:
            yield from _walk_strings(_v)


def _loads_or_prefix(text: str):
    """Read a complete envelope, then ignore only surplus closers after it.

    Measured 2026-12-17 on the real bytes this machine banked
    (`output/.ai_fail_groq_1797540378.txt`): after the bracket pass had moved
    its three slips, the eight-line draft parsed cleanly and `json.loads` still
    refused it -- with `Extra data: line 1 column 4344`, one `}` past the end of
    a finished document. Every line the writer produced was thrown away because
    the model pressed the close-brace key once too often, and the shift parked
    on "no supported draft returned".

    Trimming is allowed here and nowhere else: `raw_decode` stops only after a
    *complete* value, so an answer cut off mid-sentence, mid-string or mid-object
    cannot be read this way -- it has no complete value to stop after. The bytes
    that survive are the model's own, in the model's own order, and what is
    dropped is punctuation with nothing left to close.
    """
    try:
        obj, end = json.JSONDecoder().raw_decode(text)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(obj, dict):
        return None
    _tail = str(text[end:] or "")
    if _tail.strip() and any(ch not in " \t\r\n,}]" for ch in _tail):
        return None
    return obj


def _escape_inner_quotes(text: str) -> str:
    """Close a string only where it can legally close; escape the rest.

    The law this machine works under is "quote the excerpt byte-for-byte", so a
    model that obeys it writes the phrase inside its own JSON string and the
    quote has to be escaped by hand. Measured 2026-12-17 on the live ship shift:
    groq lost a draft at char 4,341 and gemini-3.5-flash at char 4,728 with
    `Expecting ',' delimiter`, and the evidence that provoked it was a banked
    excerpt reading `Argentina has "la mordida"` -- the answer was good, the
    punctuation was not, and the whole draft was thrown away.

    `_drop_stray_quotes` cannot serve this case: deleting the quotes around
    `la mordida` changes the quotation, and a draft whose quotes were eaten
    needs more deletions than SLIP_BUDGET allows, so the rescue gives up and
    raises. Here nothing is deleted and no wording is inserted: a `"` is read as
    content when the next non-space character cannot follow a closed string
    (anything but `,` `}` `]` `:` or the end of the bytes), and only the
    backslash that JSON requires is added.
    """
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        ch = text[i]
        if not in_str:
            if ch == '"':
                in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            out.append(ch)
            out.append(text[i + 1])
            i += 2
            continue
        if ch == '"':
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j >= n or text[j] in ",}]:":
                in_str = False
                out.append(ch)
                i += 1
                continue
            out.append('\\"')
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _drop_stray_quotes(text: str) -> str:
    """Delete two kinds of punctuation that cannot carry a claim.

    A: a `"` whose very next character is a structural token. A legal JSON
       string can never begin with `{`, `}`, `[`, `]`, `,` or `:` (those would
       be escaped), and an empty `""` is left alone because its next character
       is a quote.
    B: a `,` that sits outside any string with `}` or `]` as its next non-space
       character — a closer with nothing before it to separate. Measured in
       tonight's bytes, the model writes `items"},"},"{"section":` where
       `items"}},{"section":` was meant: both closers arrive, a comma rides
       between them, and a stray quote rides before each.

    Once a quote is judged real the scanner copies the whole string and honors
    backslash escapes, so no byte inside a value is ever a candidate. Deletion
    only: nothing is inserted, moved, or invented.
    """
    out, i, n, hits = [], 0, len(text), 0
    while i < n:
        ch = text[i]
        if ch != '"':
            if ch == ",":
                j = i + 1
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j < n and text[j] in "}]":
                    hits += 1
                    i += 1
                    continue
            out.append(ch)
            i += 1
            continue
        nxt = text[i + 1] if i + 1 < n else ""
        if nxt in _SALVAGE_GAP:
            hits += 1
            i += 1
            continue
        out.append(ch)
        i += 1
        while i < n:
            if text[i] == "\\" and i + 1 < n:
                out.append(text[i])
                out.append(text[i + 1])
                i += 2
                continue
            out.append(text[i])
            i += 1
            if text[i - 1] == '"':
                break
    if hits > 24:
        # That many stray tokens is not a slip, it is a broken answer.
        return text
    return "".join(out) if hits else text


def _drop_pre_closer_commas(text: str) -> str:
    """Delete a `,` that sits outside every string with `}` or `]` next.

    Run after the quote pass: dropping a stray quote is what exposes the comma
    that was pointing at it. A closer with nothing before it to separate carries
    no claim, so removing it cannot change a value. Same string-aware walking as
    the quote pass, so a comma inside a line of narration is never a candidate.
    """
    out, i, n, hits = [], 0, len(text), 0
    while i < n:
        ch = text[i]
        if ch != '"':
            if ch == ",":
                j = i + 1
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j < n and text[j] in "}]":
                    hits += 1
                    i += 1
                    continue
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
        while i < n:
            if text[i] == "\\" and i + 1 < n:
                out.append(text[i])
                out.append(text[i + 1])
                i += 2
                continue
            out.append(text[i])
            i += 1
            if text[i - 1] == '"':
                break
    return "".join(out) if hits else text


def _rebalance_brackets(text: str) -> tuple:
    """Swap a mismatched closer for the one its open container actually needs.

    Measured 2026-12-17 on output/.ai_fail_groq_1797530582.txt: a complete
    eight-line draft ended `"Button highlighted"}]}]` where the envelope needs
    `}}]}`. No word was missing and no string was wrong -- three brackets sat in
    the wrong order, and the strict reader threw the whole film away at char
    4319. Bracket characters outside strings are the only thing touched, so the
    verbatim-string seal still decides whether the rescue may be used, and an
    answer that needs more than a swap of them loses the format as before.
    """
    out, stack, i, n, hits = [], [], 0, len(text), 0
    while i < n:
        ch = text[i]
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    out.append(text[i])
                    out.append(text[i + 1])
                    i += 2
                    continue
                out.append(text[i])
                i += 1
                if text[i - 1] == '"':
                    break
            continue
        if ch in "{[":
            stack.append(ch)
            out.append(ch)
            i += 1
            continue
        if ch in "}]":
            want = ("}" if stack[-1] == "{" else "]") if stack else None
            if want is None:
                out.append(ch)
                i += 1
                continue
            if want != ch:
                hits += 1
            stack.pop()
            out.append(want)
            i += 1
            continue
        out.append(ch)
        i += 1
    # An open container is left OPEN. Closing it would be the machine guessing
    # the shape of a line the model never finished, which is the law the
    # truncation checks already hold this door to.
    return ("".join(out), hits) if hits else (text, 0)


#: Bytes of a broken draft the machine banks for forensics. Measured 2026-12-17:
#: the writer saved `_raw[:4000]`, and the shifts that parked were failing at
#: char 4258 -- so every banked file ended mid-string, the diagnosis read
#: "unterminated string" (a defect of the SAVE, not the model), and the parser
#: could not be fixed from evidence because the evidence was the part that
#: survived. Whole payloads up to this size, plus the error that was thrown.
FAIL_BANK_BYTES = 60000


def bank_draft_failure(tag: str, raw: str, err) -> str:
    """Keep the bytes and the verdict that a draft will not parse, for the next
    reader -- who is the machine fixing its own parser. Never raises, returns
    the path or ""."""
    try:
        if not str(raw or "").strip():
            return ""
        import time as _t3
        _body = str(raw)[:FAIL_BANK_BYTES]
        _txt = (f"# reader: {str(err)[:200]}\n"
                f"# bytes: {len(_body)} of {len(str(raw or ''))}"
                f"{' (WINDOW ONLY)' if len(_body) < len(str(raw or '')) else ''}\n"
                f"{_body}\n")
        _fp = _BASE / "output" / f".ai_fail_{tag}_{int(_t3.time())}.txt"
        _fp.write_text(_txt, encoding="utf-8", errors="replace")
        return str(_fp)
    except Exception:  # noqa: BLE001
        return ""


#: How many punctuation slips one answer may carry and still read as a slip.
#: A draft with thirty of them is not a model that mistyped; it is a model that
#: lost the format, and rescuing it means the machine guessed the shape of every
#: line in it. Measured 2026-12-17 on the banked bytes: the drafts that were one
#: slip away from shipping needed 3-6 repairs.
SLIP_BUDGET = 16


def _stitch_seams(text: str, budget: int = SLIP_BUDGET):
    """Close the two seams groq writes between list members, punctuation only.

    Measured 2026-12-17 on the payloads the machine itself banked
    (output/.ai_fail_groq_1797461453.txt, _1797395560.txt, _1797395372.txt): the
    model opened every other line object as a STRING -- `}},"{"section":"method"`
    -- and ran two objects together with no comma at all -- `}} {"section"`.
    Both are a quote pair or a missing comma, never a claim. Returns None when
    the answer needs more than `budget` repairs: that is a format collapse, and
    the machine has no business guessing the shape of those lines.
    """
    total = 0
    for _pass in range(6):
        out, i, n, hits = [], 0, len(text), 0
        prev = ""
        in_str = False
        while i < n:
            ch = text[i]
            if in_str:
                if ch == "\\" and i + 1 < n:
                    out.append(text[i])
                    out.append(text[i + 1])
                    i += 2
                    continue
                out.append(ch)
                i += 1
                if ch == '"':
                    in_str = False
                continue
            if ch == '"':
                if prev in ",[" and i + 1 < n and text[i + 1] == "{":
                    # A member position holds a key or an object, never a brace
                    # inside a string: the quote is the slip, the brace is real.
                    hits += 1
                    i += 1
                    continue
                in_str = True
                prev = ch
                out.append(ch)
                i += 1
                continue
            if ch in "}]":
                j = i + 1
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j < n and text[j] == "{":
                    out.append(ch)
                    out.append(",")
                    prev = ch
                    hits += 1
                    i += 1
                    continue
            if ch not in " \t\r\n":
                prev = ch
            out.append(ch)
            i += 1
        total += hits
        if total > budget:
            return None
        text = "".join(out)
        if not hits:
            break
    return text


def _draft_json(text: str) -> Dict:
    """Read a draft envelope without loosening the seal on what it claims.

    Strict first. The rescue deletes stray quotes and the commas left pointing
    at them, stitches the member seams the model leaves open, and the repaired
    object is accepted only when every string in it
    still appears verbatim in the bytes the model sent — so a rescue can fix
    punctuation but cannot write a line the model did not write. Any other
    outcome raises the original error and the run parks exactly as before.
    """
    try:
        return _parse_json(text)
    except Exception as orig:  # noqa: BLE001
        raw = (text or "").strip()
        _q = _drop_pre_closer_commas(_drop_stray_quotes(raw))
        _chain = raw
        for _round in range(3):
            _next = _drop_pre_closer_commas(_stitch_seams(
                _drop_stray_quotes(_chain)) or _chain)
            if _next == _chain:
                break
            _chain = _next
        _br, _br_slips = _rebalance_brackets(raw)
        # Last, not first. Measured the same night this rescue was written: put
        # ahead of the others it hijacked a document whose fault was a stray
        # comma between two closers -- the escape pass made it PARSE, and parsed
        # it into one line whose `demo` object had become a key called `},"`
        # `"{"section`. A parsable lie is worse than a refusal, because the
        # evidence seal then stamps a claim nobody made. The passes that delete
        # and stitch repair that shape correctly, so this one only speaks when
        # they have all refused.
        _esc = _escape_inner_quotes(raw)
        for _kind, _cand, _forced in (
                ("brackets", _br, _br_slips),
                ("seam", _stitch_seams(raw), None),
                ("stray", _q, None),
                ("seam+stray", _stitch_seams(_q), None),
                ("chain", _chain, None),
                ("escape", _esc, max(0, len(_esc) - len(raw)))):
            if not _cand or _cand == raw:
                continue
            # The quote pass deletes bytes; more than a slip of them is a
            # different document, not a typo. Both passes are counted the same
            # way here: a repair is one comma moved or one quote dropped, and an
            # answer that needs SLIP_BUDGET of them lost the format.
            _slips = _forced if _forced is not None else (
                abs(raw.count('"') - _cand.count('"'))
                + abs(raw.count(",") - _cand.count(",")))
            if _slips > SLIP_BUDGET or (_kind != "seam"
                                        and len(raw) - len(_cand) > 24):
                continue
            try:
                data = json.loads(_cand)
            except Exception:  # noqa: BLE001
                data = _loads_or_prefix(_cand)
                if not isinstance(data, dict):
                    continue
            if not isinstance(data, dict):
                continue
            if any(_s and _s not in raw and json.dumps(_s)[1:-1] not in raw
                   for _s in _walk_strings(data)):
                continue
            _salvage["edits"] += _slips
            _salvage["drafts"] += 1
            print(f"  Draft read after {_slips} punctuation repair(s) "
                  f"[{_kind}] — no wording changed.")
            return data
        raise orig


def _critic_json(text: str) -> Dict:
    """Read the critic's verdict even when its punctuation is off.

    The draft path must stay strict -- a rescued brace there can smuggle a
    half-written quote past the evidence seal. The critic carries no evidence:
    its answer is eight integers and an index, so a stray comma is formatting,
    not a claim. Measured 2026-12-15 21:48: gpt-oss-120b sent the whole verdict
    with a trailing comma before the last brace and json.loads died at
    "line 2 column 1 (char 739)", throwing away a complete 8-line judging pass
    and spending a second cloud call to re-ask the same question.

    Repairs only syntax that cannot change a value: fences, prose outside the
    outermost braces, and a comma sitting before } or ]. Never invents a field,
    and never raises: an answer that still cannot be read comes back {} and the
    caller reports "no usable scores", the same as a silent brain.
    """
    import re as _reC
    raw = (text or "").strip()
    try:
        return _parse_json(raw)
    except Exception:  # noqa: BLE001
        pass
    try:
        body = raw
        if "```" in body:
            body = _reC.sub(r"^```[a-zA-Z]*|```$", "", body.strip(),
                            flags=_reC.M).strip()
        _s, _e = body.find("{"), body.rfind("}")
        if _s >= 0 and _e > _s:
            body = body[_s:_e + 1]
        # Drop commas that have nothing after them, ignoring those inside strings.
        out, i, in_str, esc = [], 0, False, False
        while i < len(body):
            ch = body[i]
            if in_str:
                out.append(ch)
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
                out.append(ch)
            elif ch == ",":
                j = i + 1
                while j < len(body) and body[j] in " \t\r\n":
                    j += 1
                if j < len(body) and body[j] in "}]":
                    i = j          # skip the comma, resume at the closer
                else:
                    out.append(ch)
                    i += 1
                continue
            else:
                out.append(ch)
            i += 1
        data = json.loads("".join(out))
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(data, dict):
        return {}
    return data


#: The gaps the brain named, in its own words, on the last draft attempt.
#: Measured 2026-12-15 16:24, live: groq answered a "5 AI tools every student
#: must try" topic in 0.8s with {"lines": [], "missing_evidence": [6 items]} --
#: a correct, useful refusal. It died in stdout; the run parked as "no
#: supported draft returned", the ledger said ok=true, and nothing went back
#: to read what was asked for. A gap the machine can name is a search query.
_GAPS = {"v": []}


def evidence_gaps() -> list:
    """The missing-evidence list from the most recent draft attempt ([] if the
    draft was not refused for evidence). Never raises, never None."""
    try:
        return list(_GAPS.get("v") or [])
    except Exception:  # noqa: BLE001
        return []


def record_evidence_gap(words: str) -> list:
    """File a demand a CHECK raised, in the shape a brain's refusal uses.

    A draft that quoted a sentence no excerpt carries is the same work order as
    `missing_evidence`: it names a claim this window cannot support. Without it
    the refusal ends the topic -- measured 2026-12-15 21:43, groq returned a full
    8-line draft, `validate_draft_evidence` rejected one quote, and the run
    parked with no lookup, no redraft and nothing in the park line about what was
    missing. Newest demand first, same cap and same collapse-whitespace
    normalisation as the refusal path. Never raises.
    """
    try:
        _w = " ".join(str(words or "").split())[:180]
        if not _w:
            return evidence_gaps()
        _old = [g for g in (_GAPS.get("v") or []) if g.lower() != _w.lower()]
        _GAPS["v"] = ([_w] + _old)[:6]
    except Exception:  # noqa: BLE001
        pass
    return evidence_gaps()


def _validate(data: Dict) -> List[Dict]:
    from research_engine import draft_line
    lines = data.get("lines")
    if lines == []:
        gaps = data.get("missing_evidence")
        if not isinstance(gaps, list) or not gaps or any(
                not isinstance(gap, str) or not gap.strip() for gap in gaps):
            raise ValueError("empty draft must identify missing evidence")
        print("   Evidence gaps: " + "; ".join(gaps))
        _GAPS["v"] = [str(g).strip()[:180] for g in gaps if str(g).strip()][:6]
        return []
    if not isinstance(lines, list) or len(lines) != 8:
        raise ValueError("expected 8 evidence-linked lines or an explicit evidence gap")
    try:
        order = draft_skeleton()
    except Exception:  # noqa: BLE001
        order = SECTIONS
    out = []
    for want, got in zip(order, lines):
        # Fold the brain's typography before anything reads the line. Measured
        # 2026-12-15: a run parked on "—" and "🤯" because to_ascii sat on the
        # parse path only, so every draft that arrived through another door
        # carried the model's curly quotes and dashes into the glyph guard --
        # which answers by spending a whole second drafting call, and parks the
        # click when the second call writes the same dash. Folding happens here,
        # at the one door every brain walks through, and it never touches
        # `support`: the quoted bytes are the evidence and stay as written.
        _raw = dict(got) if isinstance(got, dict) else got
        if isinstance(_raw, dict):
            def _fold(_s):
                import re as _rF
                return _rF.sub(r"\s+", " ", to_ascii(_s)).strip()
            for _fk in ("text", "keyword", "support_note"):
                if isinstance(_raw.get(_fk), str):
                    _raw[_fk] = _fold(_raw[_fk])
            _shot = _raw.get("demonstration_required")
            if isinstance(_shot, dict):
                _raw["demonstration_required"] = {
                    _sk: (_fold(_sv) if isinstance(_sv, str) else _sv)
                    for _sk, _sv in _shot.items()}
        line = draft_line(_raw)
        if line["section"] != want:
            raise ValueError(f"section order broke at {line['section']}")
        if not isinstance(line["keyword"], str) or not line["keyword"].strip():
            raise ValueError("empty keyword")
        # B64, restored 2026-12-15: the prompt asks for a 2-4 word search term
        # and the brain still answers with one ("payday", "brush"), which is a
        # query no stock vendor can film. Repair it from the spoken line rather
        # than refuse the draft -- refusing costs a whole click, shaping costs
        # nothing. The storyboard rewrite dropped this repair and the draft lane
        # went back to shipping single words into sourcing.
        if len(line["keyword"].split()) < 2:
            try:
                from content_gen import shot_query as _sqK
                line["keyword"] = _sqK(line["keyword"], line["text"]) \
                    or line["keyword"]
            except Exception:  # noqa: BLE001
                pass
        if len(line["text"]) > 110:
            raise ValueError("narration exceeds 110 characters; rewrite without losing conditions")
        from content_gen import reasoning_leak
        if reasoning_leak(line["text"]):
            raise ValueError("line is the brain's own thinking")
        out.append(line)
    return out


def _cache_path(niche: str) -> Path:
    safe = "".join(c if c.isalnum() else "_" for c in (niche or "misc").lower())
    return _BASE / "output" / f".ai_cache_{safe}.json"


def _save_draft(niche: str, script: List[Dict]) -> None:
    try:
        from safe_state import read_json, write_json
        # G-1: test drafts never cache. A probe script in ai_cache
        # poisons every fallback read after it.
        try:
            from content_gen import is_test_waste as _wD
            from content_gen import reasoning_leak as _wL
            if any(_wD(str((l or {}).get("text", ""))) or _wL(str((l or {})
                                                                 .get("text", "")))
                   for l in (script or [])):
                return
        except Exception:  # noqa: BLE001
            pass
        p = str(_cache_path(niche))
        cache = read_json(p, [])
        cache = [c for c in cache if isinstance(c, list)] + [script]
        write_json(p, cache[-20:])
    except Exception:  # noqa: BLE001
        pass


def cached_fallback(topic: str, niche: str = "Finance") -> Optional[List[Dict]]:
    """Retired 2026-09-24: this returned the last good AI draft VERBATIM
    (the noun-swap was never implemented — new_core was computed then
    discarded), so every storm fallback scored twin 1.0 and aborted the
    batch anyway (proven: Honeygain + AI-Automation reruns). Returning None
    sends the pipeline to the deduped template/universal path, which would
    rather ship a fresh topical script than abort on a copy. Never raises."""
    return None


def groq_rungs() -> tuple:
    """The Groq models the drafting ladder may ask, primary first.

    One source for the list because two decisions depend on it: which model to
    dial, and whether the whole lane is out. Groq's free-tier ceilings are
    per-model token pools (measured 2026-12-15: a `gpt-oss-120b` TPD 429 while
    `gpt-oss-20b` answered 200 in 0.5s), so an account-wide "Groq is done"
    verdict is only honest when every rung is spent."""
    import os as _osG
    _want = (_osG.getenv("GROQ_MODEL", "") or "").strip()
    return tuple(dict.fromkeys([_want or "openai/gpt-oss-120b",
                                "openai/gpt-oss-20b"]))


#: How long a brain rests after earning the hold, and how many self-recoveries
#: earn it. Measured 2026-12-16 14:35, shift 17: the strike file counted
#: recoveries over a ROLLING 24 HOURS, so three rough runs before 07:00 held
#: Groq until tomorrow, Gemini was already snoozed for an hour of silence, and
#: the local brain's server had died with a reboot. Result: a whole ship shift
#: with no writer at all, three picks burned against the same wall, and zero
#: videos. A strike is a rate-limit symptom, and the rate limit it came from
#: opens again in minutes (the vendor's own 429 said "answers again in 18m12s")
#: -- holding the only writer for a day on a minute-scale clock is the machine
#: grounding itself with a hand grenade. The rest is now 45 minutes, which is
#: longer than the storm that caused it and shorter than the shift.
STRIKE_REST_SEC = 45 * 60
STRIKE_HOLD_COUNT = 3


def _strike_file() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "output", ".recovery_strikes.json")


def brain_rest(name: str) -> int:
    """Seconds this brain still owes before it may be asked again; 0 = open.

    Counts SELF-RECOVERIES inside the rest window only. A brain that needed
    three rescues in the last 45 minutes is rested; a brain that needed three
    rescues at 06:00 is asked again at 09:00, because the thing that was true
    about its provider at 06:00 is not true at 09:00. An unreadable ledger
    returns 0: a dark instrument must never cost a draft. Never raises.
    """
    try:
        import json as _jsB
        import time as _tB
        _p = _strike_file()
        if not os.path.exists(_p):
            return 0
        _d = _jsB.loads(open(_p, encoding="utf-8").read()) or {}
        _now = _tB.time()
        _hits = sorted(float(t) for t in (_d.get(str(name), []) or [])
                       if _now - float(t) <= STRIKE_REST_SEC)
        if len(_hits) < STRIKE_HOLD_COUNT:
            return 0
        return int(max(0, _hits[-1] + STRIKE_REST_SEC - _now))
    except Exception:  # noqa: BLE001
        return 0


def _groq_draft(topic: str, niche: str, taken_lines, taken_titles,
                hint: str = "") -> Optional[List[Dict]]:
    """Second brain: Groq (free tier, ~3s). Fleet verified live 09-17
    (llama-3.3 retired): gpt-oss-120b, fallback 20b. Freehand JSON +
    our tolerant parser (constrained mode 400s on this fleet). Needs:
    pip install groq + GROQ_API_KEY in .env (free at console.groq.com).
    Lazy-imported, never raises. Skipped silently when unconfigured."""
    import os as _os
    if not (_os.getenv("GROQ_API_KEY", "").strip()):
        return None
    # H-5 3rd-strike rest: two self-recoveries earn the third a rest of
    # STRIKE_REST_SEC, not of the calendar day (see the constant's measurement).
    # The provider holds; the chain falls through honestly.
    _restG = brain_rest("groq")
    if _restG:
        import datetime as _dtG
        import time as _tG
        print("  Groq on HOLD (3 self-recoveries inside the rest window) — "
              "falling through. Back at "
              + _dtG.datetime.fromtimestamp(_tG.time() + _restG).strftime("%H:%M")
              + f" (in {_restG // 60}m).")
        return None
    try:
        from groq import Groq as _Grog
        from content_gen import extract_keywords as _ek
    except Exception:  # noqa: BLE001
        print("  Groq package missing (pip install groq) — skipping.")
        return None
    try:
        client = _Grog()
        # Live 09-17: llama-3.3-70b-versatile is retired (404). Fleet list
        # pulled from the API: openai/gpt-oss-120b primary, 20b fallback.
        _models = list(groq_rungs())
        _prompt_text = _prompt(topic, niche, taken_lines, taken_titles, hint)
        _last_err = ""
        _refused = False
        for _m in dict.fromkeys(_models):
            _answered = False
            try:
                # Ask the rung that is not resting: Groq's tokens-per-day ceiling
                # is PER MODEL (measured 2026-12-15, the 429 named
                # `openai/gpt-oss-120b` while openai/gpt-oss-20b answered 200 in
                # 0.5s), so burning a whole call to learn this again costs the
                # lane nothing but time, and the time is the race's.
                if brain_spent(f"groq/{_m}"):
                    print(f"  Groq {_m} is resting{_retry_hint(f'groq/{_m}')} "
                          "-- asking the next rung.")
                    continue
            except Exception:  # noqa: BLE001
                pass
            try:
                # No response_format: gpt-oss 400s on constrained JSON,
                # but writes valid JSON freehand (proven live) and our
                # tolerant parser repairs the rest.
                #
                # reasoning_effort=low + 8k budget: gpt-oss is a THINKING
                # model and thinking tokens are billed out of max_tokens. At
                # 3000 with the default effort it spent 2862 of 3000 thinking,
                # hit finish=length and returned 479 chars -- two and a half
                # script lines, cut mid-sentence. Every draft then "failed to
                # parse" and the video silently shipped mad-libs templates.
                # Proven live 2026-10-31; with effort=low all 8 lines arrive
                # (finish=stop).
                _resp = client.chat.completions.create(
                    model=_m,
                    messages=[{"role": "user", "content": _prompt_text}],
                    temperature=0.8, max_tokens=8000, timeout=DRAFT_WAIT_SEC,
                    extra_body={"reasoning_effort": "low"})
                _raw = _resp.choices[0].message.content or ""
                _answered = True
                note_call(f"groq/{_m}", "draft", resp=_resp)
                # F8: the model sometimes answers EMPTY (twice observed,
                # self-recovered on manual retry). One immediate re-ask
                # per model before falling through — cheap, proven.
                if not _raw.strip():
                    print(f"  Groq empty reply ({_m}) — one re-ask.")
                    _resp = client.chat.completions.create(
                        model=_m,
                        messages=[{"role": "user",
                                   "content": _prompt_text}],
                        temperature=0.8, max_tokens=8000, timeout=DRAFT_WAIT_SEC,
                        extra_body={"reasoning_effort": "low"})
                    _raw = _resp.choices[0].message.content or ""
                    note_call(f"groq/{_m}", "draft", resp=_resp)
                try:
                    script = _validate(_draft_json(_raw))
                except Exception as _pe:  # noqa: BLE001
                    # Forensics: non-empty breaks (col-382 family) save raw
                    # bytes so the parser gets fixed from evidence.
                    bank_draft_failure("groq", _raw, _pe)
                    raise _pe
                if not script:
                    # An evidence gap is a refusal, not a draft. Returning []
                    # here used to win the race (main.py's `script is not None`
                    # then parked the run without ever letting the other lane
                    # read the topic).
                    raise ValueError("evidence gap: "
                                     + "; ".join(evidence_gaps())[:220])
                for line in script:
                    line["keywords"] = _ek(line["text"], niche)
                print(f"  AI model rolled to groq/{_m}.")
                return script
            except Exception as e:  # noqa: BLE001
                _last_err = str(e)[:120]
                _ref = str(e).startswith("evidence gap:")
                _refused = _refused or _ref
                if not _answered:
                    # Only a call that never came back is a refusal: a draft
                    # that arrived and would not parse was already counted.
                    note_call(f"groq/{_m}", "draft", err=e)
                if not _ref:
                    # A refusal is the evidence law working, not vendor
                    # weather, so it files no quota receipt. Measured
                    # 2026-12-15 17:01: one gap sentence named a product's
                    # "quota", failreceipt.classify() read the word as a 429,
                    # three such rows caged Groq for an hour, and the lane that
                    # answers in 1s was missing for every redraft that night.
                    try:
                        from failreceipt import emit as _emitR
                        _emitR(f"groq/{_m}", _last_err, "next-model|race", -1.0)
                    except Exception:  # noqa: BLE001
                        pass
                continue
        print(f"  AI draft failed (groq: {_last_err}).")
        if not _refused:
            # Only a provider that would not answer earns a strike. Three
            # honest evidence refusals benched Groq for a day on 2026-12-15.
            try:
                from failreceipt import recovered as _recG
                _recG("groq", _last_err[:80])
            except Exception:  # noqa: BLE001
                pass
        return None
    except Exception as e:  # noqa: BLE001
        print(f"  AI draft failed (groq: {str(e)[:120]}).")
        return None


def _openai_draft(topic: str, niche: str, taken_lines, taken_titles,
                  hint: str = "") -> Optional[List[Dict]]:
    """Third provider hook: OpenAI when OPENAI_API_KEY exists, else None.
    Documented, lazy-imported, never raises. Add your key to .env to arm it —
    Gemini 503 storms then fail over instead of falling to templates."""
    import os as _os
    if not (_os.getenv("OPENAI_API_KEY", "").strip()):
        return None
    _model = (_os.getenv("OPENAI_MODEL", "") or "").strip() or "gpt-4o-mini"
    try:
        prompt = _prompt(topic, niche, taken_lines, taken_titles, hint)
        from openai import OpenAI as _OA
        client = _OA()
        resp = client.chat.completions.create(
            model=_model, temperature=0.8, max_tokens=1200,
            messages=[{"role": "user", "content": prompt + "\nRETURN ONLY JSON."}],
            timeout=25)
        note_call(f"openai/{_model}", "draft", resp=resp)
        script = _validate(_draft_json(resp.choices[0].message.content or ""))
        if not script:
            print("  OpenAI refused to draft without more excerpts.")
            return None
        from content_gen import extract_keywords as _ek
        for line in script:
            line["keywords"] = _ek(line["text"], niche)
        print(f"  AI model rolled to openai/{_model}.")
        return script
    except Exception as e:  # noqa: BLE001
        print(f"  AI draft failed (openai: {str(e)[:120]}).")
        note_call(f"openai/{_model}", "draft", err=e)
        try:
            from failreceipt import emit as _emitR
            _emitR("openai", str(e)[:120], "ideas-next", -1.0)
        except Exception:  # noqa: BLE001
            pass
        return None


def _receipt_block(topic, research=None) -> str:
    """What the research step ACTUALLY read for this topic, verbatim, so the
    critic can tell a looked-up number from a dreamed-up one.

    Until 2026-11-03 the critic was told, in its own prompt, "You have no
    sources" -- and then asked to catch invented figures. It scored run 15's
    "Canva now offers over 200 ready-made Etsy listing designs" a 4 while the
    topic's four receipts said only 2013 and US$0.20. That is not a weak
    judge, it is a blind one. The research ran earlier in the same stage and
    wrote its answer to the topic cache, so this reads a file: no network, no
    quota, no new call. Empty string when the topic was never researched (the
    caller's credibility tooth already owns that case). Never raises.
    """
    try:
        _t = str(topic or "").strip()
        if not _t:
            return ""
        from research_engine import as_prompt_block, load_cached
        snapshot = research if research is not None else (load_cached(_t) or {})
        return as_prompt_block(snapshot)
    except Exception:  # noqa: BLE001
        return ""


def _loop_block(script) -> str:
    """The critic's eyes on tension, from the machine's own instrument.

    The rubric above scores teaching, and a script that hands over its ending
    in line one teaches perfectly and holds nobody. Measured 2026-12-17 on
    tonight's rescued draft: `beats=8 opened=0 closed=0 chain_ratio=-0.14` --
    statistically the flat list the ladder rule exists to prevent -- and the
    critic that judged it was never told to look for a ladder at all. So the
    reading that `quality_gate` already writes into the sidecar goes in front
    of the judge here, where its 1s and 2s land on the beats that are stacked
    and the existing repair path does the rest.

    Returns "" when the instrument cannot read the script: a dark instrument
    stays silent rather than scoring 0, because "0 loops" would tell the critic
    to manufacture tension out of nothing.
    """
    try:
        import loops
        v = loops.loop_map(script)
        if not v.get("measured"):
            return ""
        rows = v.get("beats_detail") or []
        flat = [str(r.get("i")) for r in rows
                if r.get("relation") in ("and_then", "stacked")]
        debts = [str(r.get("i")) for r in rows if r.get("owes")]
        out = ("\n THE MACHINE'S TENSION READING (an instrument, not a style "
               "tip): " + loops.summary(v) + "\n Beat relations in order: "
               + " ".join(f"{r.get('i')}:{r.get('relation')}" for r in rows)
               + ".\n")
        if flat:
            out += (" Beats " + ", ".join(flat[:8]) + " are STACKED: they add to "
                    "the beat before them instead of breaking an expectation "
                    "that beat created. A stacked beat is a 1 or a 2 however "
                    "well it teaches, and its repair keeps the SAME supported "
                    "facts and reframes them so the beat either opens a debt "
                    "(two sourced facts that disagree, a stated rule with an "
                    "exception, a table that contradicts its own headline) or "
                    "repays a debt already open. Reframing claims nothing new, "
                    "so a loop repair may reuse that beat's existing source_id "
                    "and quote; only a repair that ADDS a claim needs its own "
                    "excerpt. ")
        if debts:
            out += (" Beats " + ", ".join(debts[:8]) + " open a debt: the beat "
                    "that pays it must be more concrete than the question that "
                    "opened it, and an unpaid debt by the last beat reads as a "
                    "swindle and costs the follow. ")
        _pf = v.get("payoff_frac")
        if _pf is not None and float(_pf) <= 0.25:
            out += (" The last debt is paid at %.0f%% through -- the film answers "
                    "its own question in the first breath and then talks at the "
                    "viewer for the rest of its runtime. Move what the film is "
                    "actually about to the last third, keeping every fact the "
                    "excerpts support. " % (100 * float(_pf)))
        out += (" Never repair a loop with invented drama, by hiding a fact the "
                "hook promised, or with a number the excerpts do not carry. If "
                "the supplied excerpts hold no contradiction to build a ladder "
                "from, leave the beat alone and say what is missing. ")
        return out
    except Exception:  # noqa: BLE001
        return ""


def _audit_prompt(script, topic, force=(), weak=(), research=None,
                  hook_target="", niche="") -> str:
    """The critic's ONE prompt, verbatim. Pulled out of audit_script so a
    local brain can be judged on the exact words the cloud critic answers --
    a paraphrase in a test drifts, and the drift is the result nobody
    meant to measure. Behaviour of audit_script is unchanged.

    The ask always names the subject. It used to have a label-free variant
    (`cold`) whose scores were compared against the warm ones, and the gap
    was meant to catch lines that only teach to a reader who was handed the
    topic. That measurement died with the numeric repair lane on
    2026-12-08: it fed rounds that no longer exist, and the evidence critic
    -- which reads the sources beside the lines -- is the reader now.
    """
    numbered = "\n".join(
        f"{i}. [{(l.get('section', '') if isinstance(l, dict) else '')}] "
        f"{(l.get('text', '') if isinstance(l, dict) else str(l))}"
        + (f"  (shot: {l.get('visual')})"
           if isinstance(l, dict) and l.get("visual") else "")
        for i, l in enumerate(script))
    prompt = (
        "You are a ruthless YouTube Shorts script critic. Score each line.\n"
        + f"TOPIC: {topic}\nLINES:\n{numbered}\n"
        + "RULES: 5 = teaches ONE doable move with a concrete tool, time, "
        "or number. 1 = slogan, motto, or vague encouragement even WITH "
        "numbers ('zero fluff, just reps' is a 1). Judge teaching, not "
        "vibe. A line with NO figure is not a 2 by default: if it names "
        "the tool or setting AND what changes when the viewer uses it, "
        "that is a teachable move and it is a 4. Each score describes the "
        "line AS YOU HAND IT BACK: if you rewrite a line, score your rewrite, "
        "never the words you were shown -- the gate reads the finished draft.\n"
        "Return ONLY valid JSON, no fences: "
        '{"scores": [' + str(len(script)) + ' integers 1-5], '
        '"fixes": {"line_index": {"text": "complete rewritten narration", '
        '"section": "unchanged section", "keyword": "subject label", '
        '"claim_type": "factual|editorial", "support": [{"source_id": "supplied ID", '
        '"quote": "exact excerpt bytes"}], "support_note": "whole-line support, subject, conditions and limits", '
        '"demonstration_required": {"starting_state": "visible setup", '
        '"action": "visible action", "observable_result": "evidence of this point"}}}}. '
        "Every rewrite needs NEW evidence and demonstration requirements for its exact words. "
        "Do not reuse references solely because the previous line cited them. "
        "Editorial means no factual assertion or implied promise; explain why and use empty support. "
        "Do not normalize source quotations or invent observed footage. At most 5 fixes, only for lines "
        "scoring 1-2 or for lines the caller names below. Each fix: "
        "same slot in the script, one concrete action + tool/time/number, "
        "MAX 90 characters without losing conditions, preserve the narration language, no emojis, and no "
        "@handles or #hashtags (these lines get SPOKEN). "
        "A fix must NEVER promise money: no payoff figure, no earnings "
        "tied to a timeframe ('$200 total within 14 days', 'turn a $20 "
        "sofa into $120', '$500/month'). Cost, count and time YOU SPEND "
        "also require supporting evidence. ")
    try:
        from content_gen import ContentGenerator as _CGA
        _story_a = ((niche or "").strip().lower() in _CGA.STORY_LANES)
    except Exception:  # noqa: BLE001
        _story_a = False
    if _story_a:
        # The same misfire as rule 1 above, and louder here: the critic is
        # told to repair any line scoring 1-2 with "one concrete action +
        # tool/time/number", so on a story it rewrote the beats into viewer
        # instructions -- measured 2026-12-16, the swing run's step slots
        # came out "Find a large oak tree... and watch it for 30 seconds".
        prompt += (
            "On this lane the lines are BEATS of something that happened, not "
            "moves a viewer performs. Judge a beat by whether a witness could "
            "have seen it -- the time, the object, the sound, the thing that "
            "was missing -- not by whether it teaches a task. A 5 here is a "
            "beat that adds one checkable event; a 1 is mood with no event in "
            "it. A fix must NOT tell the viewer to do, check, watch, try, save "
            "or comment anything, and never asks them to imagine: 'one "
            "concrete action + tool/time/number' means an action that happened "
            "inside the story. The cta slot is the only line that may address "
            "the viewer. ")
    _rb = _receipt_block(topic, research)
    if _rb:
        prompt += _rb
    else:
        prompt += ("You have no sources for this topic, so any figure "
                   "you add is a lie the upload gate parks. ")
    prompt += (
        "A fix must retain supported meaning and keep naming the subject. "
        "Do not preserve an unsupported quantity, deadline or mistake merely "
        "because the original carried it. "
        "A hook fix also never opens on a command to stop ('Stop ...', "
        "'Don't ...', 'Forget ...') -- name the cost of the wrong move "
        "instead; the owner called that opener stupid on 2026-11-07. "
        "'That couch was listed and sold after the makeover' is a fix "
        "that destroys a video: no quantity, no stake, unverifiable. "
        "A fix also keeps the channel's voice: it may say the channel "
        "READ, CHECKED or COMPARED pages, and it may tell the viewer "
        "what they do, but it must never claim the channel did the work "
        "('I set up', 'I refinished', 'my site', 'the agent fixed it in "
        "12 minutes') -- that is a borrowed life, and the viewer who "
        "catches it stops believing every other number too.")
    if force:
        prompt += (
            " THESE LINES CARRY FIGURES THE CHANNEL CANNOT RECEIPT "
            "(money promised, or a count of the world we never read): "
            f"{list(force)}. Rewrite every one of them whatever its "
            "score: keep the slot and the teaching, and ")
        prompt += (
            "remove the unsupported assertion. Use a source excerpt only if it "
            "supports this same claim about this subject. DO NOT MAKE A NUMBER UP "
            "and do not force an unrelated figure into the slot. If a supported "
            "change is available, SAY WHAT CHANGES IT. Otherwise state what is "
            "not established; do not invent a replacement tutorial.")
    if weak:
        _mw = [i for i in list(weak) if i not in list(force)]
        if _mw:
            prompt += (
                " THESE OTHER LINES SCORED 1-2 SO THEY TEACH NOTHING: "
                f"{_mw}. Rewrite each into ONE move a viewer can copy "
                "today, with a real tool, a real time or a real count "
                "in it. ")
            prompt += (
                "DO NOT MAKE A NUMBER UP. SAY WHAT CHANGES IT only when the "
                "setting, action and resulting state are supported by the excerpts. "
                "Preserve supported meaning, not unsupported quantities. Describe "
                "the demonstration needed to show the change; generic stock is not "
                "proof. If the evidence cannot support a repair, say what is missing. ")
    # Standing text goes before the optional clause, not after it. The law in
    # test_number_or_change is that a hook target only ever *appends* to the
    # bytes the three-brain race is scored on, so the tension reading -- which
    # every judge call carries -- has to be part of the base.
    prompt += _loop_block(script)
    if str(hook_target or "").strip():
        # The hook lab tests ten openings for every topic before a second
        # burns, and its winner used to be spent on TITLES only: the spoken
        # 0:00 line was whatever the drafter happened to write. Measured
        # 2026-12-15 21:48, the same run shipped a lab hook with a number and
        # a cost and an aired opener the QA lane then described as "hook shows
        # no number, no stakes; I'd leave at 0:06". The winner is a SHAPE that
        # passed the house gate, not a line it may air -- its figures came from
        # a template, so the excerpts still own the numbers.
        prompt += (
            " THE OPENING LINE (line 0) MUST MATCH THE SHAPE OF THIS TESTED HOOK: "
            f"\"{str(hook_target).strip()[:180]}\". Copy its STRUCTURE only -- a "
            "named cost or number in the first breath plus what the viewer loses "
            "by skipping it. Do not air its figures: they came from a template "
            "and carry no receipt. Write line 0 to that shape using only the "
            "supplied excerpts, and if the excerpts cannot support a number or a "
            "cost, say what is missing instead of inventing one. ")
    return prompt


BRAIN_WAIT_S = 0.0
"""Seconds this process has spent asleep waiting for a rate-limited brain.

Run 15 (measured 2026-11-03): the drafter finished an honest 8-line script,
the teeth accepted it, and the run still died — "Budget exceeded at script
(1189s > 240s)". Two Groq windows of 495s and 452s sat inside the stage clock
that was built to catch a HANG, not a machine doing exactly what it was told.
The budget threw away finished work. main.py reads this ledger and charges a
stage only for time the machine spent THINKING, up to a patience cap, so the
anti-hang law keeps its teeth without eating a passing draft.
"""


def brain_wait_s() -> float:
    """Total brain-wait seconds accrued so far. Never raises."""
    try:
        return float(BRAIN_WAIT_S)
    except Exception:  # noqa: BLE001
        return 0.0


BRAIN_WAIT_CAP_SEC = 900.0
"""One run may sleep through at most fifteen minutes of vendor windows.

Measured 2026-11-03 (Arabic GoDaddy run): the critic wait-out had no ceiling,
so each of its 3 attempts in each of 2 audit rounds could swallow a fresh
Groq window -- 441s, 657s, 617s and another -- and the run spent ~30 minutes
asleep and STILL parked, on action_floor, with no video at the end. The sleep
bought nothing because the draft was the problem, not the judgment. A cap
keeps the honest case (one long window, no rival brain) and refuses the
compounding one.
"""


def can_wait_out(secs: float) -> bool:
    """Is there room left in this run's sleep budget for a `secs` wait?"""
    try:
        return brain_wait_s() + float(secs) <= BRAIN_WAIT_CAP_SEC
    except Exception:  # noqa: BLE001
        return False


def _brain_sleep(secs: float, why: str = "") -> None:
    """Sleep, and count it as waiting rather than working."""
    global BRAIN_WAIT_S
    _s = max(0.0, float(secs or 0))
    BRAIN_WAIT_S += _s
    import time as _tB
    _tB.sleep(_s)
    if why:
        print(f"   ({why}: {_s:.0f}s waited, not charged to the "
              "stage budget)")


CRITIC_CALL_CEILING_SEC = 25.0
"""One critic request may not take longer than this, whatever the vendor
does inside the call. Measured 2026-11-03 (Egyptian GoDaddy run): the script
stage was charged 421s of WORK for a script that was already written, because
every one of those seconds went into Gemini 503s that the SDK retried inside
`send_message` -- which has no timeout of its own -- and this clock cannot see
a retry it was never told about. The drafting lane already holds its calls to
25s; the critic was the last unlimited network call in the run."""

_CRITIC_DOWN = {}
_CRITIC_OFF = set()
_CRITIC_CALLS = 0

CRITIC_CALLS_PER_RUN = 10
"""How many cloud critic requests one run may make, all audit rounds and
re-scores counted together.

The critic is one call when it answers -- and main.py re-asks it up to nine
times per run (initial audit, re-score x2, two repair rounds x re-score), with
three Groq attempts plus two Gemini aliases inside each of those, so the
worst case this machine could reach was 45 requests, each under a 25s ceiling,
each able to sleep through a vendor window on the way. Measured 2026-11-03,
Egyptian GoDaddy run: the critic was asked, refused, waited 574s, asked again,
and the run parked with nothing judged. Past this ceiling the run stops paying
for a verdict and `quality_gate`'s numeric judge -- already the no-stamp path
in action_floor -- decides the draft."""


def critic_calls_used() -> int:
    """Cloud critic requests charged to this run so far. Never raises."""
    try:
        return int(_CRITIC_CALLS)
    except Exception:  # noqa: BLE001
        return 0


def reset_critic_calls(why: str = "") -> None:
    """Start a new unit of work inside a process that is still alive.

    The ceiling in CRITIC_CALLS_PER_RUN is per RUN, but the counter is a
    module global: a pipeline run gets a fresh process, so nobody noticed.
    The park-repair door (B49) walks a pile of parks inside ONE process, and
    without this the second park would be told the critic had already spent
    its day and would ship unrepaired. Never raises.
    """
    global _CRITIC_CALLS
    try:
        _CRITIC_CALLS = 0
    except Exception:  # noqa: BLE001
        pass


def _critic_charged() -> bool:
    """Charge one cloud critic request. True while the run still has budget."""
    global _CRITIC_CALLS
    try:
        if _CRITIC_CALLS >= CRITIC_CALLS_PER_RUN:
            return False
        _CRITIC_CALLS += 1
        return True
    except Exception:  # noqa: BLE001
        return True


def _critic_send(genai_mod, model: str, prompt: str) -> str:
    """Ask one Gemini alias for the score sheet and give up on a ceiling."""
    import concurrent.futures as _cfK

    def _one():
        _cl = genai_mod.Client(api_key=api_key())
        _ch = _cl.chats.create(
            model=model,
            config={"response_mime_type": "application/json",
                    "temperature": 0.3,
                    "max_output_tokens": 8192})
        _r = _ch.send_message(prompt)
        note_call(f"gemini/{model}", "critic", resp=_r)
        return _r.text or ""

    _ex = _cfK.ThreadPoolExecutor(max_workers=1)
    try:
        return _ex.submit(_one).result(
            timeout=CRITIC_CALL_CEILING_SEC)
    finally:
        # wait=False: shutdown(wait=True) would block on the very call the
        # ceiling just gave up on, which is the hang this exists to stop.
        _ex.shutdown(wait=False, cancel_futures=True)


def _critic_strike(model: str, err) -> None:
    """A brain that refuses the server twice is not asked again this run.
    The critic lane runs once per audit round and once per re-score, so an
    unavailable model used to be walked into twelve times in one run -- two
    aliases x three attempts x the rounds -- and every walk cost minutes
    (measured 2026-11-03). Retirement is per process, like the Ollama
    retirement; a fresh run gets a fresh try."""
    try:
        # A ceiling hit raises TimeoutError with no message at all, so the
        # class name is part of what this test looks at -- reading only
        # str(err) let every timed-out call slip past the strike count.
        _s = f"{type(err).__name__} {err}"
        if not any(_w in _s for _w in ("503", "UNAVAILABLE",
                                       "500 Internal", "ServerError",
                                       "imeout", "ConnectionError")):
            return
        _CRITIC_DOWN[model] = _CRITIC_DOWN.get(model, 0) + 1
        if _CRITIC_DOWN[model] >= 2 and model not in _CRITIC_OFF:
            _CRITIC_OFF.add(model)
            print(f"   Critic {model}: retired for the rest of this run "
                  "(the server refused it twice) -- later rounds go "
                  "straight to the brain that answers.")
    except Exception:  # noqa: BLE001
        pass


def _audit_result(data, script, research):
    from research_engine import draft_line, validate_draft_evidence
    scores = data.get("scores")
    if (not isinstance(scores, list) or len(scores) != len(script)
            or any(type(score) is not int or not 1 <= score <= 5 for score in scores)):
        raise ValueError("critic must score the exact draft without missing lines")
    out = {"scores": scores, "fixes": {}, "visuals": {}, "replacements": {}, "rejected": {}}
    for key, value in (data.get("fixes") or {}).items():
        try:
            index = int(key)
            if not 0 <= index < len(script):
                raise ValueError("line index outside draft")
            line = draft_line(value)
            if line["section"] != script[index]["section"]:
                raise ValueError("rewrite changed section")
            if len(line["text"]) > 110:
                raise ValueError("rewrite too long; no truncation allowed")
            validate_draft_evidence([line], research)
            out["replacements"][index] = line
            out["fixes"][index] = line["text"]
            out["visuals"][index] = line["visual"]
        except (ValueError, TypeError, KeyError) as exc:
            out["rejected"][str(key)] = str(exc)
    return out


def audit_script(script, topic: str, niche: str = "Finance",
                 force=(), weak=(), research=None,
                 hook_target="") -> Dict:
    """The audit machine: a second brain re-reads a finished draft and
    scores each line 1-5 on ACTIONABILITY (does it teach one doable move
    with a real tool/time/number, or is it a slogan with numbers?).

    `force` is a list of line indexes to rewrite whatever their score: a
    line that invents a payoff figure teaches perfectly well and still
    ships a lie, so scoring alone cannot catch it (proven 2026-10-31: the
    redraft's "cash box grew to $63" scored 5 and parked the render).

    `weak` is a list of indexes the caller already knows sit below the
    teaching floor, asked for by name. Without it the critic scores a flat
    line, offers no fix, and the caller has to park on that score (proven
    2026-11-01: the thrift draft held two 1-2 lines, the run died on
    action_floor, and nobody ever asked for those two lines to be rewritten).
    The evidence critic gets ONE ask, so no caller names lines this way yet:
    the critic's own 1-2 scores decide what it offers to replace. The ask is
    here for the day a caller reads the numbers off a gate receipt.
    Returns {"scores": [...], "replacements": {idx: whole_line}} plus
    {"rejected": {idx: why}} for a rewrite the harness refused, or {} when
    the critic is unreachable. Never raises, never blocks — the caller
    applies fixes or logs a warning. One Groq call, ~5s, free tier.

    `research` is the topic's saved snapshot: the critic is shown the exact
    excerpt bytes it may quote, and every rewrite it returns is validated
    against them before it lands (research_engine.validate_draft_evidence).
    """
    import os as _os
    if not script:
        return {}
    _groq_key = _os.getenv("GROQ_API_KEY", "").strip()
    try:
        from groq import Groq as _Grog
    except Exception:  # noqa: BLE001
        _Grog = None
    # The critic used to be Groq-only in the code as well as in practice: a
    # machine holding no Groq key returned {} two lines in, never reaching
    # the Gemini lane further down. So a studio with only a free Gemini key
    # shipped unjudged drafts and parked them on the numeric floor this
    # critic exists to replace. No key now means "skip the Groq attempts",
    # not "no critic".
    _skip_groq = _Grog is None or not _groq_key
    if _skip_groq:
        print("   Critic: no Groq key here — going straight to the "
              "second brain.")
    elif brain_spent("groq"):
        # Knocking on a day the ledger already refused costs a request,
        # re-arms the vendor cage that shuts the OTHER brain, and cannot
        # answer (measured 2026-11-03: 20 Gemini + 16 Groq knocks caged both
        # brains for a rolling 24h). The lane that follows is the one that
        # can still talk.
        print("   Critic: the ledger already has Groq's day — not knocking.")
        _skip_groq = True
    try:
        prompt = _audit_prompt(script, topic, force, weak,
                               research=research, hook_target=hook_target,
                               niche=niche)
        client = None if _skip_groq else _Grog()
        # One shot was the whole critic's failure budget: a 25s timeout or a
        # rate limit under API pressure returned {} and the caller read
        # "critic unreachable, shipping draft as-is" — then the run parked on
        # action_floor with the draft unrepaired (proven 2026-11-03, Arabic
        # edition, while Groq was answering translation calls a minute later).
        # A second attempt costs ~6s and is the difference between a repaired
        # script and a parked render.
        data = {}
        _wait = 0
        _groq_model = _os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        for _try in () if _skip_groq else (1, 2, 3):
            if not _critic_charged():
                print(f"   Critic: this run has already made its "
                      f"{CRITIC_CALLS_PER_RUN} cloud calls — the numeric "
                      "judge in quality_gate decides from here, not another "
                      "request.")
                break
            _answered = False
            try:
                resp = client.chat.completions.create(
                    model=_groq_model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3, max_tokens=4000, timeout=35,
                    extra_body={"reasoning_effort": "low"})
                _answered = True
                note_call(f"groq/{_groq_model}", "critic", resp=resp)
                data = _critic_json(resp.choices[0].message.content or "")
            except Exception as _eC:  # noqa: BLE001
                if not _answered:
                    note_call(f"groq/{_groq_model}", "critic", err=_eC)
                print(f"   Critic attempt {_try} "
                      f"{_eC.__class__.__name__}: {str(_eC)[:110]}"
                      + _retry_hint(_eC))
                _wait = _retry_secs(_eC)
                data = {}
                # Bank what Groq said, the same way the Gemini lane now does.
                # Without this the critic's own refusals never reached the
                # ledger, so the day-cap check below had nothing to check and
                # the lane slept through instalments of a spent day.
                note_quota("groq", _eC)
            _sc = (data or {}).get("scores")
            if isinstance(_sc, list) and len(_sc) == len(script):
                break
            print(f"   Critic attempt {_try}: no usable scores "
                  f"(got {len(_sc or [])} of {len(script)}).")
            data = {}
            if _try < 3:
                import time as _tC
                # Groq names its own window in the 429 body. Sleeping less
                # than it re-opens the same closed door (measured
                # 2026-11-03: window 8s, sleep 5s, both attempts lost and
                # the render parked unrepaired).
                if _wait > 180:
                    # ...and a window longer than three minutes is not a
                    # retry, it is the rest of the render. Hand the job to
                    # the second brain now (measured 2026-11-03: Groq
                    # announced 8m15s on a 200,000-token day).
                    # UNLESS there is no second brain to hand it to.
                    # Breaking out when every other critic is banked for
                    # longer than this wait returned {} -- "critic
                    # unreachable, shipping draft as-is" -- and the gate
                    # then parked an unjudged draft on the numeric floor
                    # this critic exists to replace (measured 2026-11-03,
                    # Arabic edition: Groq window 241s, both Gemini aliases
                    # capped 4h23m, run PARKED on action_floor with a
                    # script that needed no repair).
                    _rivals = [m for m in MODELS
                               if not brain_spent(m)] if available() else []
                    # A local brain is a rival too, and the better kind: it
                    # never has a window to wait out. Sleeping here while a
                    # model sits on this laptop is the 1746-second bug.
                    _home = _local_critic_ready()
                    # THE LEDGER OUTRANKS THE SLIVER. A vendor clock of
                    # "3m21s" inside a body that also says 199,956 of 200,000
                    # tokens are gone is not a door reopening -- see
                    # note_quota/day_is_gone, measured 2026-11-03. Sleeping
                    # the sliver was the single biggest cost in the Egyptian
                    # GoDaddy run: 574s swallowed for one ~500-token verdict,
                    # then the same refusal, then a park anyway.
                    _day_left = banked_left("groq")
                    if _day_left > _wait + 60:
                        print(f"   Critic: Groq named a {_wait}s window, but "
                              f"its own arithmetic banked the day for "
                              f"{_day_left}s -- the window is the next "
                              "instalment of a spent day, so sleeping it "
                              "buys a knock, not a judge. "
                              + ("The local brain decides." if _home else
                                 "The numeric judge in quality_gate decides "
                                 "this draft."))
                        break
                    if not _rivals and not _home and _wait <= 900 \
                            and can_wait_out(_wait + 5):
                        print(f"   Critic: Groq's window is {_wait}s and no "
                              "other brain is answering today — waiting it "
                              "out rather than parking an unjudged draft.")
                        _brain_sleep(_wait + 5, "Groq window")
                        _wait = 0
                        continue
                    if not _rivals:
                        print(f"   Critic: window {_wait}s and no cloud "
                              "brain answers today — "
                              + ("the local brain judges it next." if _home
                                 else f"this run already slept "
                                      f"{brain_wait_s():.0f}s of its "
                                      f"{BRAIN_WAIT_CAP_SEC:.0f}s budget, so "
                                      "it ships the judged lines it has "
                                      "rather than park in sleep."))
                    print(f"   Critic: Groq's window is {_wait}s — not "
                          f"waiting it out, trying the second brain.")
                    break
                _brain_sleep(max(6, min(120, _wait + 4)), "429 retry")
                _wait = 0
        if not data:
            # Groq used to be the ONLY critic brain, so a Groq rate limit
            # parked the render while Gemini answered a translation call
            # one minute later (proven 2026-11-03, Arabic edition). Same
            # prompt, same JSON contract, second vendor.
            try:
                if available():
                    from google import genai as _genaiC
                    for _mC in MODELS:
                        if _mC in _CRITIC_OFF:
                            continue
                        if brain_spent(_mC):
                            # The ledger already saw this cap. Knocking again
                            # costs a request, re-arms the vendor cage that
                            # shuts the OTHER brain, and cannot answer --
                            # which is how both brains ended a rolling 24h
                            # lockout on 2026-11-03. A skipped brain cannot
                            # re-arm itself.
                            print(f"   Critic {_mC}: the ledger says its "
                                  "day is spent — not knocking.")
                            continue
                        try:
                            if not _critic_charged():
                                print(f"   Critic: the run's "
                                      f"{CRITIC_CALLS_PER_RUN} cloud calls "
                                      "are spent — the numeric judge decides "
                                      "from here.")
                                break
                            _rawC = _critic_send(_genaiC, _mC, prompt)
                        except Exception as _eG2:  # noqa: BLE001
                            note_call(f"gemini/{_mC}", "critic", err=_eG2)
                            print(f"   Critic {_mC}: "
                                  f"{_eG2.__class__.__name__} "
                                  f"{str(_eG2)[:90]}"
                                  + _retry_hint(_eG2))
                            _critic_strike(_mC, _eG2)
                            # Bank what the vendor said. The critic reads
                            # the quota ledger to decide whether a Groq
                            # window is worth sleeping through, and a
                            # fifteen-hour Gemini cap it just watched
                            # answer was not in that ledger -- so the
                            # decision saw a rival that did not exist,
                            # refused the 355s Groq window, got a 503 from
                            # the cap it had just been shown, and parked a
                            # drafted script on an unjudged score (measured
                            # 2026-11-03, Egyptian GoDaddy run).
                            note_quota(_mC, _eG2)
                            continue
                        data = _critic_json(_rawC)
                        _sc = (data or {}).get("scores")
                        if (isinstance(_sc, list)
                                and len(_sc) == len(script)):
                            print(f"   Critic answered on {_mC}.")
                            break
                        if str(_rawC or "").strip():
                            # An unreadable verdict is one model's bad answer,
                            # not the lane's. json.loads used to raise straight
                            # out of this loop, so one stray brace skipped every
                            # remaining cloud alias and the draft was judged on
                            # the numeric floor instead of by a reader.
                            print(f"   Critic {_mC}: answer arrived but no "
                                  f"usable scores ({len(_sc or [])} of "
                                  f"{len(script)}) — trying the next brain.")
                        data = {}
            except Exception as _eG3:  # noqa: BLE001
                print(f"   Critic Gemini lane: {_eG3.__class__.__name__} "
                      f"{str(_eG3)[:90]}")
        if not data:
            # Both clouds silent: ask the machine itself. This is the lane
            # that turns "critic unreachable, park the render" into a
            # judged draft.
            data = _ollama_critic(prompt, len(script))
        if not data:
            # The Ollama transport has no honest off switch for a thinking
            # model, so a silent local critic is a transport failure, not a
            # missing brain. Ask the GGUF that reads its own template.
            data = _twil_critic(prompt, len(script))
        if not data:
            return {}
        return _audit_result(data, script, research)
    except Exception:  # noqa: BLE001
        return {}


_OLLAMA_OFF = {"down": False}
_OLLAMA_WAKE = {"done": False}

# A refused loopback connect is not free on this laptop: requests reports
# WinError 10061 only after 2.0-4.1s of trying (measured 2026-11-03), so the
# socket is asked before any /api/chat call — it answers in ~ms when the
# daemon is actually listening.
_OLLAMA_PROBE_SECS = 0.5


def _ollama_down() -> bool:
    """True once the local brain has proven nothing is listening for it."""
    try:
        return bool(_OLLAMA_OFF["down"])
    except Exception:  # noqa: BLE001
        return False


def _note_ollama_down(err) -> None:
    """Retire the local brain for the rest of this run on one honest
    connection failure, and say so exactly once. Never raises: a brain that
    is not running must cost nothing, not crash the render."""
    try:
        if _OLLAMA_OFF["down"]:
            return
        _low = str(err or "").lower()
        _marks = ("winerror 10061", "no connection could be made",
                  "actively refused", "connection refused",
                  "connectionrefused", "failed to establish a new connection",
                  "connecttimeout", "connect timeout", "unreachable")
        if not any(_m in _low for _m in _marks):
            return
        _OLLAMA_OFF["down"] = True
        print("   Ollama: nothing is listening on the local port, so the "
              "local brain is retired for the rest of this run — starting "
              "the Ollama app brings it back.")
    except Exception:  # noqa: BLE001
        pass


def _ollama_preflight() -> bool:
    """True = worth dialling, False = retired (receipt already printed).
    Only a loopback host gets this verdict: a remote OLLAMA_HOST can be slow
    without being dead, so it always answers True."""
    if _ollama_down():
        return False
    import os as _osP
    import socket as _skP
    try:
        _host = (_osP.getenv("OLLAMA_HOST", "") or
                 "http://localhost:11434").strip()
        _netloc = _host.split("//", 1)[-1].split("/", 1)[0]
        if "@" in _netloc:
            _netloc = _netloc.rsplit("@", 1)[-1]
        if ":" in _netloc.rsplit("]", 1)[-1]:
            _h, _p = _netloc.rsplit(":", 1)
            _port = int(_p)
        else:
            _h, _port = _netloc, 11434
        _h = _h.strip("[]") or "localhost"
        if _h.lower() not in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
            return True
    except Exception:  # noqa: BLE001
        return True
    try:
        _s = _skP.create_connection((_h, _port), timeout=_OLLAMA_PROBE_SECS)
        _s.close()
        return True
    except Exception as _eP:  # noqa: BLE001
        if isinstance(_eP, (TimeoutError, _skP.timeout)):
            _note_ollama_down(f"Connection to {_h}:{_port} timed out "
                              f"(connect timeout={_OLLAMA_PROBE_SECS})")
        else:
            _note_ollama_down(_eP)
        return False


#: Measured 2026-12-16: the laptop's Ollama tray app was not running after a
#: reboot, and the machine's only message about it told the OWNER to start it --
#: a chore handed to a man who cannot code and did not install these services.
#: The port is cheap to check and the binary is on every machine this channel
#: runs on, so starting it is the machine's job.


def _ollama_bin_paths() -> tuple:
    """Candidate paths to the `ollama` executable, this platform first."""
    import os as _osB
    out = []
    try:
        _lad = _osB.path.join(_osB.path.expanduser("~"), "AppData", "Local",
                              "Programs", "Ollama", "ollama.exe")
        out.append(_lad)
    except Exception:  # noqa: BLE001
        pass
    out.append("/Applications/Ollama.app/Contents/Resources/ollama")
    out.append("/usr/local/bin/ollama")
    out.append("/usr/bin/ollama")
    return tuple(out)


def wake_local_brain(wait_secs: float = 20.0) -> bool:
    """Start `ollama serve` when nothing listens and the program exists.

    Detached (it must outlive the run that noticed), tried ONCE per process,
    silent when there is no Ollama installed. Never raises, and never runs
    under the house test flag: a test may not start a server on the owner's
    box — the suites plant a listening port or patch this function instead.
    """
    if _in_test():
        # Measured 2026-12-16: the guard read only JOJO_TEST, which a suite run
        # by hand never sets -- so `python test_x.py` could start a server on
        # the owner's machine, the one thing this function's own promise
        # forbids. `_in_test` now knows a test file by its entry point.
        return False
    if _OLLAMA_WAKE["done"]:
        return not _ollama_down()
    _OLLAMA_WAKE["done"] = True
    try:
        import subprocess as _spW
        import time as _tW
        if _ollama_preflight():
            return True
        import shutil as _shW
        _bin = _shW.which("ollama") or next(
            (p for p in _ollama_bin_paths() if os.path.exists(p)), "")
        if not _bin:
            return False
        _kw = {}
        if os.name == "nt":
            _kw["creationflags"] = (
                getattr(_spW, "DETACHED_PROCESS", 0)
                | getattr(_spW, "CREATE_NEW_PROCESS_GROUP", 0))
        else:
            _kw["start_new_session"] = True
        with open(os.devnull, "wb") as _dn:
            _spW.Popen([_bin, "serve"], stdout=_dn, stderr=_dn, stdin=_dn,
                       **_kw)
        _deadline = _tW.time() + max(1.0, wait_secs)
        while _tW.time() < _deadline:
            _tW.sleep(1.0)
            _OLLAMA_OFF["down"] = False
            if _ollama_preflight():
                print("   Local brain: nothing was listening, so the machine "
                      "started `ollama serve` itself.")
                # The port answers before the daemon has read its model store,
                # and a single early /api/tags answers [] -- which this lane
                # reports as "has no model, run ollama pull". Measured
                # 2026-12-16: the pull the machine told the owner to redo was
                # already on disk (qwen3:4b, 2.5 GB); the store simply needed
                # a moment. Ask a few times before saying it.
                for _ in range(6):
                    if _ollama_best():
                        break
                    _tW.sleep(2.0)
                return True
        _OLLAMA_OFF["down"] = True
        return False
    except Exception:  # noqa: BLE001
        return False


def _ollama_best() -> str:
    """The strongest model actually installed on this machine ("" when
    there is none, or the local brain is retired). Queries the daemon once
    (~ms), caches for the process. Never raises."""
    try:
        if _ollama_down():
            return ""
    except Exception:  # noqa: BLE001
        pass
    # The socket is asked before the cache: trusting a stale "alive" answer
    # buys a doomed request every time, measured 2026-11-03 at 4.1s apiece.
    if not _ollama_preflight():
        return ""
    try:
        if getattr(_ollama_best, "_cache", None):
            return _ollama_best._cache
    except Exception:  # noqa: BLE001
        pass
    import os as _osB
    _want = (_osB.getenv("OLLAMA_MODEL", "") or "").strip()
    try:
        import requests as _rqB
        _host = (_osB.getenv("OLLAMA_HOST", "") or
                 "http://localhost:11434").strip()
        _tags = _rqB.get(_host + "/api/tags", timeout=5).json().get(
            "models", [])
    except Exception as _eB:  # noqa: BLE001
        _note_ollama_down(_eB)
        _tags = []
    # An OLLAMA_MODEL that is not on this machine is a typo in .env, not a
    # brain: honouring it made every local call fail with model-not-found
    # and the lane gave up. Ask the daemon what it has first.
    if _want and any(_want in ((_m.get("name", "") or "")) for _m in _tags):
        try:
            _ollama_best._cache = _want
        except Exception:  # noqa: BLE001
            pass
        return _want
    if _want:
        print(f"   OLLAMA_MODEL={_want} is not installed here — using the "
              "strongest model this machine actually has.")
    # Installed models only, strongest first. The old two-name shortlist
    # answered "qwen2.5:1.5b" on a machine that had never heard of it, so
    # every local dial failed with a model-not-found and the lane that
    # exists to be storm-proof was storm-proof only in the comment. A
    # buyer's llama3 or gemma now counts, and the biggest installed model
    # wins because on this hardware size is the only honest quality proxy.
    _found = []
    for _m in (_tags or []):
        _nm = (_m.get("name", "") or "").strip()
        if _nm:
            _found.append((int(_m.get("size", 0) or 0), _nm))
    if not _found:
        print("   Ollama is running but has no model. One command fixes it "
              "for good: ollama pull qwen3:4b (~2.5 GB, free, Apache "
              "licence, speaks Arabic).")
        _pick = ""
    else:
        # Prefer the known-good tags, but answer with the name this machine
        # actually uses ("qwen3:4b" vs the "qwen3:4b-q4_K_M" a pull may
        # have left) and rank strongest-installed first.
        _by_size = sorted(_found, reverse=True)
        _pick = ""
        for _pref in ("qwen3:4b", "qwen2.5:7b", "gemma3:4b", "qwen2.5:1.5b"):
            for _s, _nm in _by_size:
                if _pref in _nm:
                    _pick = _nm
                    break
            if _pick:
                break
        if not _pick:
            _pick = _by_size[0][1]
    try:
        _ollama_best._cache = _pick
    except Exception:  # noqa: BLE001
        pass
    return _pick


def _local_critic_ready() -> bool:
    """Is there a brain on this machine the critic can ask? Socket probe
    only — no model call, no cost, answers in milliseconds. Never raises."""
    try:
        return _ollama_preflight()
    except Exception:  # noqa: BLE001
        return False


def _brain_body(body: dict, want_json=False) -> dict:
    """Make a local Ollama request body answer in the field we read.

    qwen3:4b -- the model this lane now runs -- is a thinking model. By
    default it spends the whole token budget inside a "thinking" field and
    leaves "content" EMPTY: measured 2026-11-06 on the first real ask after
    the pull, 187 s, content "" , 1075 tokens of hidden reasoning, so the
    critic reported "no usable scores (got 0 of 5)" and every one of the
    six local lanes (critic, draft, ideas, three translation paths) was
    dead on arrival -- the same silent-empty-answer shape for a lane whose
    whole job is to be alive when the clouds are not. think=false moves the
    answer into "content". Non-thinking models are left untouched: Ollama
    rejects think on them.

    want_json picks the shape of the answer: True asks Ollama for any JSON,
    a dict hands it a JSON SCHEMA, which the decoder cannot violate. The
    critic uses a schema because the same model, told in words to return 8
    scores, returned 7 (measured 2026-11-06, real 8-line GoDaddy script,
    27 s) and a 7-of-8 list is refused as a partial -- the lane answered and
    the run still went unjudged. With minItems/maxItems on the array the
    identical prompt returned 8 of 8 in 9 s. Never raises.
    """
    try:
        _nm = str(body.get("model", "") or "").lower()
        # "twil" joins this list before it is ever pulled, not after: TwIL-8B is
        # an 8.8B *reasoning* model (webAI, post-trained from granite-4.2-8b), so
        # it has the same silent death qwen3:4b had on 2026-11-06 -- 187 s, an
        # entire budget spent in "thinking", "content" empty, and all six local
        # lanes reported "no usable scores" while the brain was answering.
        if any(_k in _nm for _k in ("qwen3", "deepseek-r1", "thinking", "twil")):
            body["think"] = False
        if want_json:
            body["format"] = ("json" if want_json is True else want_json)
        # State the window instead of inheriting the daemon's 4096, which a
        # draft prompt plus its answer walks straight past -- and Ollama's
        # response to that is to drop the head of the rules, silently. A lane
        # that already named a num_ctx keeps its own number.
        _op = body.get("options")
        if isinstance(_op, dict):
            _txt = "".join(str((m.get("content") or ""))
                           for m in (body.get("messages") or [])
                           if isinstance(m, dict))
            _op.setdefault("num_ctx", _local_ctx(len(_txt),
                                                 _op.get("num_predict")))
            body["options"] = _op
    except Exception:  # noqa: BLE001
        pass
    return body


def _tr_schema(n_lines: int) -> dict:
    """Force a local translation answer to the right NUMBER of lines.

    Measured 2026-11-06 in the test suite: one English line went to the
    local brain, and the four redraws came back with 9, 7, 12 and 8 lines.
    `_clean_tr` refuses a count change -- correctly, because a translation
    that merges or splits lines desynchronises every caption and every
    shot -- so all four draws were thrown away and the click spent 179.8 s
    getting nothing. A small model will miscount when it is asked in prose;
    an array schema it cannot violate does not. Never raises.
    """
    _n = max(1, int(n_lines or 1))
    return {"type": "array", "minItems": _n, "maxItems": _n,
            "items": {"type": "string"}}


def _brain_text(jj: dict) -> str:
    """The local brain's answer as plain lines, JSON array unwrapped.

    `_clean_tr` splits on newlines, so an array of N strings becomes N
    lines here rather than a new parser down the translation ladder. If the
    reply is not an array of strings it is returned untouched, and the
    existing validator decides. Never raises.
    """
    try:
        _c = ((jj or {}).get("message") or {}).get("content", "") or ""
        if _c.lstrip().startswith("["):
            _a = json.loads(_c)
            if isinstance(_a, list) and _a and all(
                    isinstance(_x, str) for _x in _a):
                return "\n".join(_a)
        return _c
    except Exception:  # noqa: BLE001
        return str(((jj or {}).get("message") or {}).get("content", "")
                   or "")


def _ollama_critic(prompt: str, n_lines: int,
                   budget: int = 240) -> dict:
    """Third critic brain: the model that lives on this laptop.

    The two cloud brains are the reason a run slept 1746 of its 1823
    seconds and then parked with a script nobody had judged (measured
    2026-11-03, Arabic edition: Groq 30 RPM/1K RPD with 400-700 s
    windows, both Gemini aliases at their daily cap). The local brain
    has no window, no key and no storm: it answers or it does not, in
    about a minute. Returns {} unless the JSON contract is met exactly,
    because a half-scored draft is worse than an unjudged one -- the
    caller ships the numeric floor for that, and never a repair built on
    scores for lines that are not there. Never raises."""
    if not _ollama_preflight():
        return {}
    import os as _osC2
    import requests as _rqC2
    model = _ollama_best()
    if _ollama_down() or not model:
        return {}
    host = (_osC2.getenv("OLLAMA_HOST", "") or
            "http://localhost:11434").strip()
    # One score per line, and nothing else the decoder is allowed to write.
    _schema = {
        "type": "object",
        "properties": {
            "scores": {"type": "array", "minItems": max(0, int(n_lines)),
                       "maxItems": max(0, int(n_lines)),
                       "items": {"type": "integer", "minimum": 1,
                                 "maximum": 5}},
            "fixes": {"type": "object"}},
        "required": ["scores"], "additionalProperties": False}
    try:
        r = _rqC2.post(host + "/api/chat", json=_brain_body({
            "model": model, "stream": False,
            "options": {"temperature": 0.2, "num_predict": 1400},
            "messages": [{"role": "user",
                          "content": prompt + "\nRETURN ONLY JSON."}]},
            _schema), timeout=budget)
        if r.status_code != 200:
            note_call(f"ollama/{model}", "critic",
                      err=f"http {r.status_code}")
            return {}
        _jj = r.json()
        note_call(f"ollama/{model}", "critic", resp=_jj)
        data = _critic_json((_jj.get("message") or {}).get(
            "content", "") or "")
    except Exception as _eC2:  # noqa: BLE001
        _note_ollama_down(_eC2)
        print(f"   Critic local {model}: {_eC2.__class__.__name__} "
              f"{str(_eC2)[:90]}")
        return {}
    _sc = (data or {}).get("scores")
    if isinstance(_sc, list) and len(_sc) == n_lines:
        print(f"   Critic answered on local {model} "
              f"({brain_wait_s():.0f}s of cloud waiting avoided).")
        return data
    print(f"   Critic local {model}: no usable scores "
          f"(got {len(_sc or [])} of {n_lines}).")
    return {}


def _ollama_draft(topic: str, niche: str, taken_lines, taken_titles,
                  hint: str = "") -> Optional[List[Dict]]:
    """Fourth brain: local Ollama (free forever, zero keys, zero storms).
    Needs the Ollama app running (ollama.com, one install) plus one small
    model pulled once: `ollama pull qwen2.5:1.5b` (~1GB). Model overridable
    via OLLAMA_MODEL. Slower than cloud (~30-60s on CPU) but NEVER down
    for rate limits, billing, or outages — the storm-proof fallback.
    Plain requests (no new dependency), never raises. Skips in ~1s when
    Ollama isn't installed (localhost refuses instantly)."""
    if _ollama_down():
        return None
    import os as _os
    model = _ollama_best()
    if _ollama_down() or not model:
        return None
    host = (_os.getenv("OLLAMA_HOST", "") or "http://localhost:11434").strip()
    try:
        import requests as _rq
        from content_gen import extract_keywords as _ek
    except Exception:  # noqa: BLE001
        return None
    try:
        # Budgeted against the widest window this machine will hold, so the
        # expandable sections (live note, then the taken lists) give way before
        # the rules are ever pushed out of the model's sight.
        _dp = _prompt(topic, niche, taken_lines, taken_titles, hint,
                      max_chars=_local_prompt_budget(1200))
        # A draft gets the same patience the cloud lanes get. This lane runs a
        # 4B thinking model on CPU: measured 2026-12-16, the ask that the old
        # 75-second cut threw away was still answering minutes later, and the
        # outage record said "ollama: asked" while the lane had in fact been
        # interrupted by its own caller. The local brain has no rate limit to
        # protect — only the wall clock, which the shift already budgets.
        r = _rq.post(host + "/api/chat", json=_brain_body({
            "model": model, "stream": False,
            "options": {"temperature": 0.8, "num_predict": 1200},
            "messages": [{"role": "user",
                          "content": _dp
                          + "\nRETURN ONLY JSON."}]}, True),
            timeout=DRAFT_WAIT_SEC)
        if r.status_code != 200:
            note_call(f"ollama/{model}", "draft", err=f"http {r.status_code}")
            try:
                from failreceipt import emit as _emitR
                _emitR("ollama", f"http {r.status_code}",
                       "openai-then-ideas", -1.0)
            except Exception:  # noqa: BLE001
                pass
            return None
        _jj = r.json()
        note_call(f"ollama/{model}", "draft", resp=_jj)
        script = _validate(_draft_json(
            (_jj.get("message") or {}).get("content", "")))
        if not script:
            # Named gaps, not a broken brain: fall through WITHOUT marking
            # Ollama down, which a raise would do through this except clause.
            print("  Local brain refused to draft without more excerpts.")
            return None
        for line in script:
            line["keywords"] = _ek(line["text"], niche)
        print(f"  AI model rolled to ollama/{model} (local, free).")
        return script
    except Exception as _eO:  # noqa: BLE001
        _note_ollama_down(_eO)
        try:
            from failreceipt import emit as _emitR
            _emitR("ollama", str(_eO)[:120], "ideas-next", -1.0)
        except Exception:  # noqa: BLE001
            pass
        try:
            from failreceipt import recovered as _recO
            _recO("ollama", str(_eO)[:80])
        except Exception:  # noqa: BLE001
            pass
        return None


def _twil_critic(prompt: str, n_lines: int, budget: int = 300) -> dict:
    """Fifth critic brain: the GGUF that lives on this laptop's GPU.

    Why a second local brain exists at all, measured 2026-12-17 rather than
    assumed. The clouds spent the day -- 352,842 tokens between Groq and Gemini
    against a 200,000-token-per-day Groq pool, 22 of 74 Gemini asks answered --
    and the local Ollama brain answers the same contract by writing its hidden
    reasoning into the answer field, because Ollama serves a thinking model
    without a way to close the block (measured 2026-12-15 on this box: empty
    content at a 1200 and a 3000-token cap, `think:false` moved the monologue
    into content instead of silencing it). So the lane built to be storm-proof
    is storm-proof only in the comment: 8 draft rejects, 0 judged repairs.

    `llama-server` reads the model's own chat template, which carries an
    explicit off switch (`enable_thinking`), so the same hardware answers in the
    contract shape. Measured 2026-12-17 on the machine's own critic prompt:
    prompt evaluation 174 tok/s, generation 4.4 tok/s, RSS 5.50 GB, and the
    laptop down to 1.2 GB free RAM mid-answer -- which is why this brain is
    asked OFFLINE jobs only (a parked film, a repair) and why `twil_engine`
    refuses to load it while the machine has no room to breathe.

    The shape of the ask is what makes it affordable: the critic answers in
    dozens of tokens, not thousands. Measured on the machine's own production
    critic prompt (8,474 chars, 2,214 prompt tokens) with thinking closed and
    the contract handed to the decoder as a grammar: 34 tokens out, exactly 8
    scores, 28.0 s, zero cloud tokens. The draft ask on the same box answered
    2,096 tokens in 545 s -- same brain, same teeth, twenty times the wall
    clock -- which is why this function is a critic and not a writer. The
    budget below is ten times the measured ask, so a slow cold load still
    answers and a hung one still yields the run back.

    Returns {} unless the scores are exactly one per line, the same door
    `_ollama_critic` holds: a half-scored draft is worse than an unjudged one.
    Never raises.
    """
    try:
        import twil_engine as _TE
    except Exception:  # noqa: BLE001
        return {}
    _why = {}
    if not _TE.up() and not _TE.can_run(_why):
        print(f"   Critic twil: not asked ({_why.get('b', 'unavailable')}).")
        return {}
    _schema = {
        "type": "object",
        "properties": {
            "scores": {"type": "array", "minItems": max(0, int(n_lines)),
                       "maxItems": max(0, int(n_lines)),
                       "items": {"type": "integer", "minimum": 1,
                                 "maximum": 5}},
            "fixes": {"type": "object"}},
        "required": ["scores"], "additionalProperties": False}
    try:
        r = _TE.ask(prompt + "\nRETURN ONLY JSON.", max_tokens=1400,
                    temperature=0.2, schema=_schema, timeout=budget)
    except Exception as _eT:  # noqa: BLE001
        note_call("twil/twil-8b", "critic", err=_eT)
        print(f"   Critic twil: {_eT.__class__.__name__} {str(_eT)[:90]}")
        return {}
    if r.get("error"):
        note_call("twil/twil-8b", "critic", err=r["error"])
        print(f"   Critic twil: {str(r['error'])[:110]}")
        return {}
    note_call("twil/twil-8b", "critic",
              resp={"prompt_tokens": r.get("tok_in"),
                    "completion_tokens": r.get("tok_out")},
              text=r.get("text"))
    data = _critic_json(r.get("text") or "")
    _sc = (data or {}).get("scores")
    if isinstance(_sc, list) and len(_sc) == n_lines:
        print(f"   Critic answered on twil-8b (local, no quota, "
              f"{r.get('secs')}s).")
        return data
    print(f"   Critic twil: no usable scores (got {len(_sc or [])} of "
          f"{n_lines}) in {r.get('secs')}s.")
    return {}


def _ollama_ideas(topic: str, niche: str) -> list:
    """Small-model-friendly fallback: asks for 4 plain numbered steps
    (no JSON — tiny models mangle schemas but write fine ideas), returns
    [(idea, keyword)] or []. Never raises."""
    if _ollama_down():
        return []
    import os as _os
    model = _ollama_best()
    if _ollama_down() or not model:
        return []
    host = (_os.getenv("OLLAMA_HOST", "") or "http://localhost:11434").strip()
    try:
        import requests as _rq
        from content_gen import extract_keywords as _ek
        from content_gen import reasoning_leak as _leaky
        r = _rq.post(host + "/api/chat", json=_brain_body({
            "model": model, "stream": False,
            "options": {"temperature": 0.9, "num_predict": 300},
            "messages": [{"role": "user", "content":
                          f"List 4 short concrete beginner steps for: {topic} "
                          f"({niche}). One step per line, each under 15 words. "
                          f"Numbers and specifics, no fluff. Plain lines only, "
                          f"no numbering needed. Write only what the voice reads "
                          f"to the viewer: never your own thinking, never the "
                          f"words \"the user\" or \"this request\"."}]}), timeout=90)
        if r.status_code != 200:
            note_call(f"ollama/{model}", "ideas", err=f"http {r.status_code}")
            return []
        _jj = r.json()
        note_call(f"ollama/{model}", "ideas", resp=_jj)
        lines = [ln.strip(" -0123456789.)(").strip()
                 for ln in (_jj.get("message") or {}).get(
                     "content", "").split("\n")]
        out = []
        _dropped = 0
        for ln in lines:
            if len(ln.split()) < 4:
                continue
            if _leaky(ln):
                # B36: this lane asks in plain text and kept any 4-word
                # string, so a small model's deliberation went out as a
                # spoken step ("Hmm, the user is asking for 4 short steps
                # for organising garages..."). Four such lines carried a
                # whole click that the owner would have had to watch.
                _dropped += 1
                continue
            kws = _ek(ln, niche) or ["working"]
            out.append((ln[:110], kws[0]))
            if len(out) >= 4:
                break
        if _dropped:
            print(f"  Ideas: {_dropped} line(s) refused -- the brain wrote "
                  "its own thinking instead of a step.")
        # B64: the fallback used to pick the LONGEST SINGLE WORD, which is
        # where "numbering", "specifics" and "concrete" came from -- 84 of
        # 576 archived lines were searched with one word and wore whatever
        # footage the vendor felt like returning. A shot needs a subject and
        # a detail, so the idea's own words build it.
        fixed = []
        for idea, kw in out:
            if len(str(kw or "").split()) < 2:
                from content_gen import shot_query as _sqI
                kw = _sqI(kw, idea) or "person working"
            fixed.append((idea, kw))
        return fixed
    except Exception as _eI:  # noqa: BLE001
        _note_ollama_down(_eI)
        return []


def title_variants(topic: str, niche: str, facts: str = "") -> list:
    """Six candidate titles written from the research, or []. Local brain only.

    The ship path had no authoring step at all -- draft_metadata handed back
    the topic string, which on the diet path is another channel's headline --
    so this is the one place a language model gets to write the click, and it
    writes it from the excerpt text the run already read. It uses the local
    model deliberately: cloud rungs are budgeted for the draft and the critic,
    and a title that cannot be written locally is not worth holding a render
    queue for. Every line comes back through content_gen's doors, so a small
    model that writes its own thinking (B36) or a shout gets dropped there, not
    here. Never raises, never blocks longer than its own 30s timeout.
    """
    if _ollama_down():
        return []
    import os as _os
    model = _ollama_best()
    if _ollama_down() or not model:
        return []
    host = (_os.getenv("OLLAMA_HOST", "") or "http://localhost:11434").strip()
    try:
        import requests as _rq
        from content_gen import reasoning_leak as _leakyT
        _mat = " ".join(str(facts or "").split())[:900]
        # Measured 2026-12-16 on qwen3:4b, six asks of the prose prompt below:
        # ZERO usable lines. The model answered the request by restating it --
        # "Each title must be under 60 characters", "Never ALL CAPS words" --
        # which is the B36 disease in a new uniform, and every line it wrote
        # about the craft died at content_gen's doors. The same model, asked
        # with a JSON schema (the critic's measured fix: 7-of-8 lines became
        # 8-of-8, 27 s became 9 s), returned four titles in 6.2 s and all four
        # cleared the shape door. A small model does not follow instructions;
        # it fills a form. So this lane sends a form and keeps the prose ask as
        # the fallback, for a model that cannot render one.
        _ask = ("A YouTube title names the subject of the video and leaves one "
                "thing unanswered. Write 6 titles for this video. Each title: "
                "under 60 characters, at least 3 words, no emoji, no ALL CAPS "
                "word, and nothing invented -- use only what the facts say. "
                "Each line is a named thing DOING something or a specific thing "
                "somebody could have SEEN. Never a genre label followed by a "
                "restatement; if a line uses a colon, everything after the "
                "colon must be a number, a question, or what happened.")
        _schema = {
            "type": "object",
            "properties": {"titles": {
                "type": "array", "minItems": 4, "maxItems": 6,
                "items": {"type": "string", "minLength": 14,
                          "maxLength": 60}}},
            "required": ["titles"]}
        out = []
        try:
            r = _rq.post(host + "/api/chat", json=_brain_body({
                "model": model, "stream": False,
                "options": {"temperature": 0.85, "num_predict": 220},
                "messages": [{"role": "user", "content":
                              f"Video topic: {topic}\nLane: {niche}\n"
                              f"Facts from the sources: "
                              f"{_mat or 'none read'}\n\n{_ask}"}]},
                want_json=_schema), timeout=45)
            if r.status_code != 200:
                note_call(f"ollama/{model}", "title",
                          err=f"http {r.status_code}")
                raise RuntimeError(f"http {r.status_code}")
            _jj = r.json()
            note_call(f"ollama/{model}", "title", resp=_jj)
            _got = json.loads((_jj.get("message") or {}).get(
                "content", "") or "{}")
            for ln in (_got.get("titles") or []):
                ln = " ".join(str(ln).split()).strip(" -0123456789.)(\"'“”).")
                if not (12 <= len(ln) <= 78) or len(ln.split()) < 3:
                    continue
                if _leakyT(ln):
                    continue
                out.append(ln)
                if len(out) >= 6:
                    break
        except Exception:  # noqa: BLE001
            out = []
        if out:
            return out
        try:
            r = _rq.post(host + "/api/chat", json=_brain_body({
                "model": model, "stream": False,
                "options": {"temperature": 0.8, "num_predict": 160},
                "messages": [{"role": "user", "content":
                              f"Video topic: {topic}\nLane: {niche}\n"
                              f"Facts from the sources: "
                              f"{_mat or 'none read'}\n\n"
                              "Write 6 YouTube titles for THIS video. Each "
                              "under 60 characters. Each must name the subject "
                              "the topic names and carry one open question or "
                              "one concrete detail taken from the facts above. "
                              "Never a genre label followed by a restatement: "
                              "after a colon comes a number, a question, or "
                              "what happened. "
                              "No emoji except at most one. Never ALL CAPS "
                              "words. Never a promise about money, results or "
                              "a life you do not have. Plain lines, one title "
                              "per line, no numbering, no commentary, no "
                              "quotation marks."}]}), timeout=30)
            if r.status_code != 200:
                return out
            _jj = r.json()
            note_call(f"ollama/{model}", "title-prose", resp=_jj)
            for ln in (_jj.get("message") or {}).get("content", "").split(
                    "\n"):
                ln = ln.strip(" -0123456789.)(\"'“”).").strip()
                if not (12 <= len(ln) <= 78) or len(ln.split()) < 3:
                    continue
                if _leakyT(ln):
                    continue
                out.append(ln)
                if len(out) >= 6:
                    break
        except Exception as _eT2:  # noqa: BLE001
            _note_ollama_down(_eT2)
        return out
    except Exception as _eT:  # noqa: BLE001
        _note_ollama_down(_eT)
        return []


def _hook_shape_clause(hook_target: str) -> str:
    """The tested opening shape, written as an instruction and nothing else.

    Returns "" when no shape was tested so the draft prompt stays byte-identical
    to the run before this existed. Empty is the common case on a topic where no
    template passed the hook gate, and a silently widened prompt would make the
    draft uncomparable with every earlier one.
    """
    _t = str(hook_target or "").strip()
    if not _t:
        return ""
    return (" TESTED OPENING SHAPE: the strongest opening this channel tested "
            f"for this topic reads \"{_t[:180]}\". Write "
            "line 0 in its SHAPE only -- a named cost, number or deadline in "
            "the first breath plus what the viewer loses by skipping it. Do "
            "not copy its words and do not air its figures: they came from a "
            "template and carry no receipt. Every number you state must come "
            "from the supplied excerpts; if they support no cost or count, "
            "open on the concrete thing they do name instead of inventing one. ")


#: Why the LAST draft ask produced nothing, lane by lane. The ship shift reads
#: this to separate "this topic cannot be written" from "no brain on this
#: machine can write anything right now" -- the first is a pick problem, the
#: second is a clock, and spending three picks on a clock writes no video.
_OUTAGE = {"state": {}}


def writer_outage() -> dict:
    """{"all_down", "again_in_s", "lanes", "why"} for the last failed draft
    ask; {"all_down": False} when the last ask worked or none has run.
    Never raises."""
    try:
        return dict(_OUTAGE.get("state") or {}) or {"all_down": False}
    except Exception:  # noqa: BLE001
        return {"all_down": False}


def _note_outage(errs) -> None:
    """Write the outage record at the one place the ladder admits defeat."""
    try:
        _gr = brain_rest("groq")
        _lr = brain_rest("ollama")
        _l = {}
        if not api_key():
            _l["gemini"] = "no key"
        elif lane_spent("gemini"):
            _l["gemini"] = "quota spent today"
        elif lane_is_down("gemini"):
            _l["gemini"] = "silent for an hour"
        else:
            _l["gemini"] = "asked"
        if not (os.getenv("GROQ_API_KEY", "") or "").strip():
            _l["groq"] = "no key"
        elif _gr:
            _l["groq"] = f"resting {_gr}s"
        elif lane_spent("groq"):
            _l["groq"] = "quota spent today"
        elif lane_is_down("groq"):
            _l["groq"] = "silent for an hour"
        else:
            _l["groq"] = "asked"
        _l["ollama"] = ("nothing listening / no model" if (_ollama_down()
                        or not _ollama_best()) else
                        (f"resting {_lr}s" if _lr else "asked"))
        # The strike rest of the FREE lane counts as much as groq's: measured
        # 2026-12-16 the ledger held two ollama recoveries inside the rest
        # window while the outage record ignored them, so the shift was told a
        # lane was closed when the only lane that could answer was sleeping.
        _again = int(max([_gr, _lr, OUTAGE_FLOOR_SEC,
                          3600 if "silent" in _l["gemini"] else 0,
                          3600 if "silent" in _l["groq"] else 0]))
        # A lane that ANSWERED is not a closed door. Measured 2026-12-17 00:51,
        # live: groq and ollama both reported "asked", the draft died in our own
        # parser, and the shift was told "no writer lane is open — first lane
        # opens in 60m" because gemini was snoozed. That stopped a shift that had
        # a working writer; an unreadable answer is our defect, not vendor weather.
        # The clock is NOT zeroed here: a defeated ladder always names when the
        # first resting lane opens again (test_recovery_spine), and only
        # `all_down` decides whether the shift stops.
        _answered = [k for k, v in _l.items() if v == "asked"]
        if _answered:
            _OUTAGE["state"] = {"all_down": False, "again_in_s": _again,
                                "lanes": _l,
                                "why": ("answered-unreadable: "
                                        + ",".join(_answered) + " | "
                                        + str(errs)[:180])}
            return
        _OUTAGE["state"] = {"all_down": True, "again_in_s": _again,
                            "lanes": _l, "why": str(errs)[:200]}
    except Exception:  # noqa: BLE001
        pass


def generate_ai_script(topic: str, niche: str = "Finance",
                       taken_lines=(), taken_titles=(),
                       tries: int = 1, hint: str = "",
                       hook_target: str = "") -> Optional[List[Dict]]:
    """Return an unverified draft or None; never substitute a retargeted template.

    `hook_target` is the hook-lab winner for this topic: a tested SHAPE, not a
    line to copy. Measured 2026-12-15, the merge gate failed the same way three
    runs in a row -- "hook names the topic but promises no number, deadline or
    loss" -- while the lab had already ranked a shape that does hold attention
    and the draft never saw it. The figures in the tested line come from a
    template, so they are explicitly barred from the script: only the supplied
    excerpts may state a number.
    """
    hint = (hint or "") + _hook_shape_clause(hook_target)
    _OUTAGE["state"] = {}
    _GAPS["v"] = []
    _gemini_ready = bool(api_key())
    _groq_ready = bool((os.getenv("GROQ_API_KEY", "") or "").strip())
    if _gemini_ready:
        try:
            from google import genai
            from content_gen import extract_keywords
        except Exception:  # noqa: BLE001
            _gemini_ready = False
    if not (_gemini_ready or _groq_ready):
        # Keyless/local/OpenAI alternatives are independent of Gemini.
        _gemini_run = None
        _groq_run = None
    else:
        try:
            from content_gen import extract_keywords
        except Exception:  # noqa: BLE001
            if _gemini_ready:
                return None
    import concurrent.futures as _cf
    import time as _time

    def _gemini_run():
        """Gemini chain in its own thread (race-safe: own client). Returns
        (script|None, errors_str). Never raises."""
        import time as _t3
        _errors, _last = [], "unknown"
        _prompt_text = _prompt(topic, niche, taken_lines, taken_titles, hint)

        def _one(model: str):
            try:
                # A socket timeout, not only a future timeout: the SDK's own
                # default waits forever, so a hung ask outlives the rung that
                # gave up on it (measured 2026-12-15: 13 minutes, still open).
                # HttpOptions.timeout is documented in MILLISECONDS by the
                # installed SDK (google.genai 2.23.0: "Timeout for the request
                # in milliseconds"). Passing seconds here silently asked for a
                # 240-millisecond socket and every gemini draft rung died with
                # "The read operation timed out" before the first byte -- that
                # is what made the 2026-12-15 evening deliver 0/3 twice.
                from google.genai import types as _gt
                client = genai.Client(
                    api_key=api_key(),
                    http_options=_gt.HttpOptions(timeout=DRAFT_WAIT_SEC * 1000))
            except Exception:  # noqa: BLE001
                client = genai.Client(api_key=api_key())
            chat = client.chats.create(
                model=model,
                config={"response_mime_type": "application/json",
                        "temperature": 0.8, "max_output_tokens": 8192},
            )
            _r = chat.send_message(_prompt_text)
            if not str(getattr(_r, "text", "") or "").strip():
                # An empty candidate is not an answer. Measured 2026-12-17 on
                # this key: gemini-3.5-flash returned HTTP 200 with `.text`
                # None -- the 503 "This model is currently experiencing high
                # demand" arriving as a blank reply -- while
                # gemini-3.5-flash-lite answered the same prompt in 0.0s. Read
                # as an answer, that rung looks healthy, the draft below it
                # dies as "evidence gap", and the shelf is blamed for a brain.
                raise RuntimeError(f"{model} answered with nothing "
                                   "(empty candidate, not a draft)")
            _answered["v"] = True
            note_call(f"gemini/{model}", "draft", resp=_r)
            return _r

        _responses: dict = {}
        _answered = {"v": False}
        _hangs = 0
        _ex = _cf.ThreadPoolExecutor(max_workers=1)
        try:
            for model in MODELS:
                for _ in range(tries):
                    _answered["v"] = False
                    try:
                        resp = _ex.submit(_one, model).result(
                            timeout=DRAFT_WAIT_SEC)
                        try:
                            _responses[model] = (resp.text or "")[:4000]
                        except Exception:  # noqa: BLE001
                            pass
                        script = _validate(_draft_json(resp.text))
                        if not script:
                            raise ValueError("evidence gap: "
                                             + "; ".join(evidence_gaps())[:220])
                        for line in script:
                            line["keywords"] = extract_keywords(
                                line["text"], niche)
                        if model != MODELS[0]:
                            print(f"  AI model rolled to {model}.")
                        return script, ""
                    except Exception as e:  # noqa: BLE001
                        if not _answered["v"]:
                            note_call(f"gemini/{model}", "draft", err=e)
                        _last = f"{model}: " + str(e)[:160].replace("\n", " ")
                        if ("timed out" in _last.lower()
                                or e.__class__.__name__ in (
                                    "TimeoutError", "APITimeoutError")):
                            # A lane that hangs twice is hanging, not slow.
                            # Measured 2026-12-15: every gemini rung timed out
                            # on both attempts for one topic while groq answered
                            # in 0.8s -- paying the third rung 150s buys a
                            # receipt, not a script.
                            _hangs += 1
                        try:
                            from failreceipt import emit as _emitR
                            _emitR("gemini", _last, "next-model|race", -1.0)
                        except Exception:  # noqa: BLE001
                            pass
                        try:
                            # Forensics: the col-180 family keeps beating the
                            # repairs. Save the raw bytes once per failure so
                            # the parser gets fixed from evidence, not guesses.
                            # (Empty = transport error like 503/timeout —
                            # nothing to parse, nothing to learn.)
                            bank_draft_failure(model, _responses.get(model, ""),
                                               _last)
                        except Exception:  # noqa: BLE001
                            pass
                        if "404" in _last or "not found" in _last.lower():
                            break  # dead model name: try next, don't waste retries
                _errors.append(_last)
                if _hangs >= 2:
                    _errors.append("gemini: hung twice, not asked again "
                                   "this attempt")
                    break
                _brain_sleep(2, "rate-limit storm")  # counted, not worked
        finally:
            _ex.shutdown(wait=False, cancel_futures=True)
        return None, " | ".join(_errors)

    def _groq_run():
        """Groq chain in its own thread. Returns (script|None, errors_str)."""
        import io as _io
        import contextlib as _cl
        _buf = _io.StringIO()
        try:
            with _cl.redirect_stdout(_buf):
                script = _groq_draft(topic, niche, taken_lines, taken_titles,
                                   hint=hint)
        except Exception:  # noqa: BLE001
            script = None
        return script, _buf.getvalue().strip()

    # THE RACE: Gemini and Groq run side by side, first valid draft wins.
    # Loser is abandoned (its prints were captured, replayed only if it won
    # to keep the log honest about which brain wrote the script). The pool
    # shuts down WITHOUT waiting — a storming loser self-terminates on its
    # own 25s timeouts instead of holding the winner hostage.
    # A lane that has refused every recent ask is not raced: measured
    # 2026-11-06, one click spent 8 Gemini draft calls and got zero answers
    # while Groq answered 5 of 6 in the same window. The race is what stops
    # the machine waiting on one sick brain -- it is not a reason to pay a
    # sick brain nine times per video. If BOTH lanes look dead, race anyway:
    # silence from a ledger we cannot read must never cost a draft.
    _lanes = {}
    if _gemini_ready:
        _lanes["gemini"] = _gemini_run
    if _groq_ready:
        _lanes["groq"] = _groq_run
    # A lane the ledger already knows is out of room today (banked daily cap
    # or an active vendor cage) is not dialled either. lane_is_down only
    # proves "it refused its last asks"; brain_spent proves "it has nothing
    # to give until a time we recorded". Measured 2026-11-06: one click spent
    # 15 calls and got 9 refusals -- knocking on a door the ledger already
    # closed is not racing, it is paying for a "no".
    # brain_spent fails open: an unreadable ledger means "try it".
    _spent = [v for v in _lanes if lane_spent(v)]
    for _v in _spent:
        _lanes.pop(_v, None)
    if _spent and _lanes:
        print(f"  Brain {', '.join(_spent)} has no quota left today -- "
              f"drafting from {', '.join(_lanes)} only.")
    _down = [v for v in _lanes if lane_is_down(v)]
    _probe: dict = {}
    if _down and len(_down) < len(_lanes):
        for _v in _down:
            _probe[_v] = _lanes.pop(_v)
        print(f"  Brain lane {', '.join(_down)} refused its last asks "
              f"(0 answers in the last hour) -- drafting from "
              f"{', '.join(_lanes)} only.")

    def _race(_fns):
        """One round of the knock. Returns (winner|None, errors, loser log).

        F6: the outer cap is on the race itself, sized to the ladder rather than
        to one rung: three rungs may each wait DRAFT_WAIT_SEC, and the night's
        work is a script that arrives, not a click that returns fast. Measured
        2026-12-15: with a 60s cap the race closed while gemini was still
        thinking."""
        _win, _errs, _log = None, [], ""
        _p = _cf.ThreadPoolExecutor(max_workers=max(1, len(_fns)))
        try:
            _futs = {_p.submit(_fn): _v for _v, _fn in _fns.items()}
            try:
                _iter = _cf.as_completed(_futs, timeout=RACE_WAIT_SEC)
            except TypeError:  # noqa: BLE001
                _iter = _cf.as_completed(_futs)
            try:
                for _fut in _iter:
                    try:
                        _script, _err = _fut.result()
                    except Exception as e:  # noqa: BLE001
                        _script, _err = None, str(e)[:120]
                    if _err:
                        _errs.append(_err)
                    if _script is not None and _win is None:
                        _win = _script
                        _log = _err
                        break
            except TimeoutError:  # noqa: BLE001
                _errs.append(f"race outer {RACE_WAIT_SEC}s cap hit "
                             "(both brains hanging)")
        finally:
            try:
                _p.shutdown(wait=False, cancel_futures=True)
            except Exception:  # noqa: BLE001
                pass
        return _win, _errs, _log

    _winner, _win_errs, _win_log = _race(_lanes)
    if _winner is None and _probe:
        # A lane the ledger wrote off gets ONE knock before the film is parked.
        # `lane_is_down` is provider-level, so the 429s of the top rung close
        # the door on every rung beneath it -- and a lane that is never asked
        # can never answer its way back. Measured 2026-12-17: five ship shifts
        # 19:26-20:48 parked on "EVIDENCE REQUIRED" with lane_answer_rate
        # ("gemini", 60) = (0 answers, 3 asks), while
        # `gemini-3.5-flash-lite` answered this same key in 0.0s through the
        # repo's own client. One call, only on the round that was about to
        # lose the film, so the law above (never pay a sick brain nine calls
        # per video) still holds.
        print(f"  Brain probe: {' | '.join(_win_errs)[:110]} -- the lane that "
              f"was skipped ({', '.join(_probe)}) is asked once more before "
              f"this script is parked.")
        _w2, _e2, _l2 = _race(_probe)
        _win_errs += _e2
        if _w2 is not None:
            _winner, _win_log = _w2, _l2
        else:
            print("  Brain probe: it still refused. Not asked again this draft.")
    if _winner is not None:
        if _win_log:
            print(_win_log)
        if _winner:
            _save_draft(niche, _winner)
        return _winner
    if not _lanes:
        print("  Both cloud brains are out of room today -- using the local "
              "brain on this pc (free, no key, no rate limit).")
    # Both brains down: local Ollama -> OpenAI hook -> template.
    # Ollama runs on YOUR pc: no keys, no billing, no rate limits. It is
    # dialled FIRST because it is the only brain in this ladder that cannot
    # answer "quota exceeded" -- a cloud key that has nothing left costs the
    # click 25s and a receipt, while the local answer costs nothing.
    # Nothing was listening is not the same as nothing installed: ask the
    # program itself before declaring the free brain dead.
    wake_local_brain()
    ol = _ollama_draft(topic, niche, taken_lines, taken_titles, hint=hint)
    if ol is not None:
        if ol:
            _save_draft(niche, ol)
        return ol
    oa = _openai_draft(topic, niche, taken_lines, taken_titles, hint=hint)
    if oa is not None:
        if oa:
            _save_draft(niche, oa)
        return oa
    _note_outage(" | ".join(_win_errs) or "no brains responded")
    print(f"  Draft unavailable ({' | '.join(_win_errs) or 'no brains responded'}). "
          "No template or retargeted cached tutorial substituted.")
    return None


LANG_NAMES = {"es": "Spanish", "hi": "Hindi", "ar": "Arabic"}

# Which tongue a line is actually written in. The machine only knew two
# kinds of evidence: Arabic/Hindi by script, and "ASCII letters = English".
# Spanish shares the alphabet, so it was invisible: measured 2026-11-07,
# output/.preview_text_es.txt holds the English sample word for word and the
# translation cache's only "es" entry holds the same line, so the Spanish
# Preview spoke English through Dalia while Arabic and Hindi came out
# correctly translated — the owner's "voices are not true to what they are
# supposed to say". Script evidence cannot separate English from Spanish;
# closed-class words can. "el/está/con/dinero" appear in Spanish speech and
# never in English, "the/while/you/money" the other way round, and a brand
# or a number is no word either list counts.
_EN_FUNC = frozenset("""a an the and or but if so because as of to in on at by
for with without from into onto out over under than that this these those it
its i me my we us our you your he him his she her they them their there here
is are was were be been being do does did done have has had having will would
can could should shall may might must not no yes all any each other one two
three more most much many very just also still yet again once while when
where what which who whom whose how why too own same real make making get
getting money time work working day days way thing things lot help helping
""".split())

_ES_FUNC = frozenset("""el la los las un una unos unas de del desde a al ante
con sin para por en y o u que quien quienes cual cuales es son era fue fueron
ser estar ha he han habia hay este esta estos estas ese esa esos esas eso mi
mis tu tus su sus nuestro nuestra el yo ella ello ellos ellas nosotros
se me te le les lo los como mas menos muy mucho mucha muchos pocas tambien
todavia aun ya aqui ahi ahora entonces porque aunque sino cada todo toda todos
otro otra otras mismo misma mientras cuando donde cuyo""".split())


def _latin_tokens(text):
    """Lowercase, accent-free word tokens: "está" and "esta" are the same
    word to an ear, and a matcher that splits on accents counts a correct
    Spanish line as unknown."""
    try:
        import re as _reT
        import unicodedata as _ud
        _s = _ud.normalize("NFD", str(text or ""))
        _s = "".join(c for c in _s if _ud.category(c) != "Mn")
        return _reT.findall(r"[a-z']+", _s.lower())
    except Exception:  # noqa: BLE001
        return []


def _es_evidence(text) -> int:
    """How Spanish a line looks: closed-class words, plus the letters
    English never writes (á é í ó ú ñ ¿ ¡). "Hola amigos" carries neither,
    and that is fine — an answer with no evidence anywhere is judged by the
    English side of the comparison, not by the absence of Spanish. Never
    raises."""
    try:
        _n = sum(1 for t in _latin_tokens(text) if t in _ES_FUNC)
        if any(c in str(text or "") for c in "áéíóúñ¿¡ÁÉÍÓÚÑ"):
            _n += 1
        return _n
    except Exception:  # noqa: BLE001
        return 0


def lang_of(text) -> str:
    """(es|hi|ar|en) — the tongue a line is written in, never raises.

    Arabic and Hindi answer from their own letters. Latin text is decided
    by counting closed-class words: the argmax, with English taking a line
    nothing claims (the machine's source language always is English, and a
    silent "unknown" would wave an untranslated line through a foreign
    voice)."""
    try:
        _blob = text if isinstance(text, str) else " ".join(
            str(t or "") for t in (text or []))
        import re as _reL
        if len(_reL.findall(r"[؀-ۿ]", _blob)) >= 5:
            return "ar"
        if len(_reL.findall(r"[ऀ-ॿ]", _blob)) >= 2:
            return "hi"
        _toks = _latin_tokens(_blob)
        _en = sum(1 for t in _toks if t in _EN_FUNC)
        _es = _es_evidence(_blob)
        return "es" if _es > _en else "en"
    except Exception:  # noqa: BLE001
        return "en"


def still_english(line, src=None) -> bool:
    """True when a line a foreign voice was handed is English after all.

    Two ways to be a lie: the answer repeats its source (the echo this
    machine actually shipped), or it carries at least two English
    closed-class words and no more Spanish ones. A borrowed brand ("GoDaddy",
    "Stripe"), a currency, or a bare number is not evidence either way, so
    an honest translated line never trips it."""
    try:
        _s = str(line or "").strip()
        if not _s:
            return False
        if src is not None and _s == str(src or "").strip():
            return True
        _en = sum(1 for t in _latin_tokens(_s) if t in _EN_FUNC)
        return _en >= 2 and _en > _es_evidence(_s)
    except Exception:  # noqa: BLE001
        return False


def looks_english(text: str) -> bool:
    """True when the text is plain English (ASCII letters dominate). A
    voice may only speak its own language — English lines through an
    Arabic voice come out as accent-reading robots (proven live: the
    pets video). Never raises.

    Kept as the cheap pre-translation question it always was ("is there
    anything here to translate?"), which is why Spanish answers it True on
    purpose. Anything that must know which tongue a line is WORTH saying in
    uses lang_of / still_english instead."""
    try:
        letters = [c for c in (text or "") if c.isalpha()]
        if len(letters) < 10:
            return True
        ascii_n = sum(1 for c in letters if ord(c) < 128)
        return ascii_n / len(letters) >= 0.85
    except Exception:  # noqa: BLE001
        return True


def _gemini_only() -> bool:
    """True when the owner demands Gemini-or-nothing for translation
    (AR_GEMINI_ONLY=1 in .env). Local fallbacks are storm-proof but
    visibly weaker — for release-grade foreign editions, waiting out
    the storm beats shipping a rough draft. Never raises."""
    try:
        import os as _osG
        return (_osG.getenv("AR_GEMINI_ONLY", "") or "").strip() in (
            "1", "true", "yes", "on")
    except Exception:  # noqa: BLE001
        return False


_AR_REGIONS = {
    "EG": "Egyptian dialect",
    "AE": "Gulf dialect", "KW": "Gulf dialect", "QA": "Gulf dialect",
    "BH": "Gulf dialect", "SA": "Gulf dialect", "OM": "Gulf dialect",
    "LB": "Levantine dialect", "SY": "Levantine dialect",
    "JO": "Levantine dialect", "PS": "Levantine dialect",
    "IL": "Levantine dialect",
}


def _arabic_register() -> str:
    """Which Arabic the translation is asked to write, in one place.

    Two copies of this rule already existed (the prompt builder and the
    cache key read the same env flag separately), and the register is not a
    style note -- it is the difference between a line an Egyptian speaks and
    a line a newsreader recites. So: AR_DIALECT still wins when the owner
    sets it; otherwise the register FOLLOWS THE VOICE (tts_engine publishes
    AR_VOICE once the voice is resolved, because a Gulf mouth reading
    Egyptian words is the accent-reading bug wearing a new costume); and
    with neither set it defaults to Egyptian, the market the owner named and
    the one free voice on this machine that speaks it.

    Cache keys hash this resolved string, never the raw env, so a voice swap
    can never be served an old register. Never raises.
    """
    try:
        import os as _osR
        _dial = (_osR.getenv("AR_DIALECT", "") or "").strip().lower()
        if _dial:
            if "egypt" in _dial:
                return "Egyptian dialect"
            if "levant" in _dial:
                return "Levantine dialect"
            if "gulf" in _dial or "khaleeji" in _dial:
                return "Gulf dialect"
            if "msa" in _dial or "standard" in _dial:
                return "Modern Standard Arabic (MSA)"
        _voice = (_osR.getenv("AR_VOICE", "") or "").strip().upper()
        _reg = _AR_REGIONS.get(_voice[3:5] if len(_voice) >= 5 else "")
        if _reg:
            return _reg
        return "Egyptian dialect"
    except Exception:  # noqa: BLE001
        return "Egyptian dialect"


def _tr_prompt(clean, name: str) -> str:
    """Idiomatic (never literal) translation prompt. Never raises.

    The Arabic half used to ask for two things that cancel each other out:
    "Egyptian dialect" and "tashkeel on every word". Vowel-marking every word
    is how a printed page is written, so the model answered in the register
    the vowels belong to -- measured 2026-11-03 on the first Arabic edition,
    which came out in MSA (the gate reported "arabic_dialect :: MSA") while
    the whole point of the edition is an Egyptian mouth. The spoken grammar is
    now named word by word, and the vowel ask is limited to the words a
    stranger could misread; the validator's floor is 5 marks across a script,
    which lightly-voweled Egyptian clears easily.
    """
    try:
        _extra = ""
        _lname = (name or "").lower()
        if _lname == "arabic":
            _reg = _arabic_register()
            _colloquial = "MSA" not in _reg
            _extra = (f" Register: {_reg}."
                      + (" Write it the way a Cairo creator talks on camera: "
                         "the spoken grammar is REQUIRED, not a flavour -- "
                         " imperfect present with the بـ prefix (بيعمل, not "
                         "يقوم بـ), future with the هـ prefix (هيخلص, not "
                         "سوف يخلص), عايز for want, ده/دي/دول for this/these, "
                         "اللي for who/which, مش for not, أوي for very, "
                         "دلوقتي for now, إزاي for how, كده for like that. "
                         "If a sentence could appear in a newspaper, rewrite "
                         "it until it could not."
                         if _colloquial else
                         " Modern Standard Arabic: the formal written register."))
            _extra += (" Add only tashkeel that removes a genuine reading "
                       "ambiguity; never vowel every word or add formal case "
                       "endings. Units spelled natively (hour=ساعة, month=شهر, "
                       "minute=دقيقة, day=يوم, week=أسبوع).")
        elif _lname == "spanish":
            _extra = (" Units spelled natively (hour=hora, month=mes, "
                      "minute=minuto, day=día, week=semana).")
        elif _lname == "hindi":
            _extra = (" Units spelled natively (hour=घंटा, month=महीना, "
                      "minute=मिनट, day=दिन, week=सप्ताह).")
        return (
            f"Translate each line below to natural, idiomatic {name} — the way "
            f"a native creator actually speaks on camera, NOT word-for-word. "
            f"English idioms and slang must be re-expressed with their real "
            f"{name} equivalents (never literal translations that sound "
            f"foreign).{_extra} Rules: keep EXACTLY {len(clean)} lines in the SAME "
            f"order, one translated line per input line. No numbering, no "
            f"quotes, no explanations. Each line MAX 90 characters, plain "
            f"spoken style with contractions. Numbers and $ amounts stay "
            f"identical.\n"
            + "\n".join(f"{i + 1}. {t}" for i, t in enumerate(clean))
            + f"\n\nReply with ONLY the {len(clean)} {name} lines, in "
            f"order, one per line. Every line must be written in {name} — "
            f"replying in English is a failure, not a translation. No "
            f"analysis, no markdown, no quotes, no numbering, nothing "
            f"before the first line or after the "
            f"last. Any other reply is a failure.")
    except Exception:  # noqa: BLE001
        return ""


def _arabic_vowel_prompt(lines) -> str:
    return ("Add only Arabic diacritics needed to remove a genuine reading "
            "ambiguity in each line. Keep every word, the Egyptian grammar, "
            "the order and the line count exactly. Do not fully vowelise, do "
            "not add formal case endings, and do not turn the wording into "
            "MSA. No numbering, quotes or explanations:\n" +
            "\n".join(lines))


def _retry_secs(err) -> int:
    """Seconds a vendor said to wait, 0 when it said nothing. Measured
    2026-11-03: Groq's window was 8s and the retry slept 5s, so the retry
    hit the same closed door and the run lost its critic."""
    try:
        import re as _rS
        _s = str(err or "")
        for _pat in (r"'retryDelay':\s*'(\d+)",
                     r'"retryDelay"\s*:\s*"(\d+)',
                     r"retry_after['\" :=]+(\d+)"):
            _m = _rS.search(_pat, _s, _rS.IGNORECASE)
            if _m:
                return max(0, int(_m.group(1)))
        # Prose windows: Groq says "Please try again in 6m49.551s", Gemini
        # says "Please retry in 4h53m3.5s". Reading only the leading number
        # turns 6m49s into 6 seconds and the retry walks straight back into
        # the same closed door.
        _m = _rS.search(r"(?:retry in|retry after|try again in)\s+"
                        r"(?:(\d+)\s*h)?(?:(\d+)\s*m)?"
                        r"(?:([\d.]+)\s*s)?", _s, _rS.IGNORECASE)
        if _m and any(_m.groups()):
            _h, _mi, _sc = _m.groups()
            return int(int(_h or 0) * 3600 + int(_mi or 0) * 60 +
                       float(_sc or 0))
        return 0
    except Exception:  # noqa: BLE001
        return 0


def _retry_hint(err) -> str:
    """When a brain says 429, say WHEN it answers again. Free-tier windows
    are minutes for some vendors and a whole day for others; without a
    clock the owner reads "broken", with a clock he reads "wait until
    09:50". Measured 2026-11-03: the Gemini free key is capped at 20
    requests per DAY per model family, and both shipped aliases share the
    counter, so one busy evening closes the lane until tomorrow.
    Never raises; '' when the vendor gave no clock."""
    try:
        _s = str(err or "")
        _n = _retry_secs(err)
        if not _n:
            return ""
        _what = ("daily cap" if "per day limit" in _s.lower() or
                 "Day-FreeTier" in _s else "rate limit")
        if _n >= 3600:
            return (f" [{_what}: answers again in {_n // 3600}h"
                    f"{(_n % 3600) // 60:02d}m]")
        if _n >= 60:
            return f" [{_what}: answers again in {_n // 60}m{_n % 60:02d}s]"
        return f" [{_what}: answers again in {_n}s]"
    except Exception:  # noqa: BLE001
        return ""


def _quota_path():
    from pathlib import Path as _P
    return _P(__file__).resolve().parent / "output" / ".brain_quota.json"


def _freeze_path():
    from pathlib import Path as _P
    return _P(__file__).resolve().parent / "output" / ".quota_freeze.json"


def _tier_of(name) -> str:
    """Which free-tier bucket a brain name draws on: "lite" or "full".

    Google counts the daily ceiling PER MODEL (measured 2026-12-15, twice, in
    the same minute: gemini-3.5-flash returned "You exceeded your current
    quota" while gemini-3.5-flash-lite answered the same key in 0.8s), so a
    refusal by one tier says nothing about the other. Label variants of the
    SAME tier do share a ceiling -- "gemini/gemini-3.5-flash" and
    "gemini-3.5-flash" walked into the identical 429 on 2026-11-03 -- and that
    storm is exactly what the account echo exists to stop. Never raises."""
    try:
        return "lite" if "lite" in str(name or "").lower() else "full"
    except Exception:  # noqa: BLE001
        return "full"


def _cage_source(vendor) -> str:
    """The model a vendor-wide cage was written down as coming from, "" if the
    ledger never said. Read from the quota file, never the network."""
    try:
        import json as _JC
        _p = _quota_path()
        if not _p.exists():
            return ""
        _d = _JC.loads(_p.read_text(encoding="utf-8") or "{}")
        _e = _d.get(str(vendor or "").strip().lower()) if isinstance(_d, dict) else None
        return str((_e or {}).get("echo") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _vendor_frozen(brain) -> bool:
    """True while failreceipt's vendor cage for this brain is still on.

    The cage used to be written and read by nobody on the call path: every
    run kept asking a dead quota for free, and each refusal re-armed the
    lock, so the "rest" could never end (17 Gemini + 10 Groq hits on
    2026-11-03 caged both brains for a rolling 24 hours). Honouring it here
    is what makes the lockout expire at all -- a skipped brain cannot
    re-arm itself.

    Matches on the vendor word so aliases under one account are covered:
    "gemini-3.5-flash" and "gemini/gemini-flash-latest" both answer to the
    gemini bucket. Missing or corrupt file = clear (a broken ledger must
    not silence the brains). Never raises.
    """
    try:
        import json as _JF
        import time as _tF
        _n = str(brain or "").strip().lower()
        if not _n:
            return False
        _p = _freeze_path()
        if not _p.exists():
            return False
        _fz = _JF.loads(_p.read_text(encoding="utf-8") or "{}") or {}
        _bk = _fz.get("frozen")
        if not isinstance(_bk, dict):
            return False
        for _prov, _b in _bk.items():
            _pv = str(_prov or "").strip().lower()
            if _pv == _n or _n.startswith(_pv) or _pv in _n.split("/"):
                try:
                    if float((_b or {}).get("until", 0) or 0) > _tF.time():
                        # A cage keyed by the VENDOR word alone was earned by
                        # whichever models were dialled, and the free-tier
                        # ceiling is counted per TIER (see _tier_of). Measured
                        # twice on this key: 2026-12-15 16:12, and again
                        # 2026-12-16 01:52 when the whole gemini lane sat out a
                        # shift on a cage the full-tier 429s had earned while
                        # gemini-3.5-flash-lite was answering in 0.8s. A cage
                        # that can name its source cages that tier only; one
                        # that cannot is a genuine account-wide refusal and
                        # keeps its full reach.
                        if _pv == _vendor_of(_pv):
                            _src = _cage_source(_pv)
                            if _src and _tier_of(_src) != _tier_of(_n):
                                continue
                        return True
                except Exception:  # noqa: BLE001
                    continue
        return False
    except Exception:  # noqa: BLE001
        return False


SPENT_DAY_REST_SEC = 3600
"""The shortest honest rest for "the day is gone", and the number the machine
sleeps when a day cap names no clock at all."""


VENDOR_ECHO_SEC = 600
"""How long a model's refusal may be echoed onto the SIBLING models under the
same key. Ten minutes, not the model's own hour: Google's free-tier days are
counted per model (measured 2026-12-15 07:18: gemini-3.5-flash returned a bare
"You exceeded your current quota" while gemini-3.5-flash-lite answered the SAME
key in 0.8s, and again at 07:40 in the same minute). The echo is still worth
keeping — it is what stops the ladder from storming the same dead door every
alias in turn — but an hour-long blanket is what left tonight's run with no
brain at all: four topics parked, zero renders, while a healthy tier sat
silenced on the strength of a message that named no model."""


def day_headroom(err):
    """(limit, used, requested) read out of a vendor's own quota arithmetic,
    or None when the refusal names no numbers.

    Groq spells the hole in the body: "on tokens per day (TPD): Limit 200000,
    Used 199956, Requested 511. Please try again in 3m21.744s". The clock is
    real and the day is over at the same time -- 44 tokens of headroom cannot
    answer a 511-token request -- so the clock alone lies about how much brain
    is left. Never raises.
    """
    try:
        import re as _rH
        _s = str(err or "")
        _lim = _rH.search(r"Limit\s+(\d+)", _s, _rH.IGNORECASE)
        _use = _rH.search(r"Used\s+(\d+)", _s, _rH.IGNORECASE)
        if not (_lim and _use):
            return None
        _req = _rH.search(r"Requested\s+(\d+)", _s, _rH.IGNORECASE)
        return (int(_lim.group(1)), int(_use.group(1)),
                int(_req.group(1)) if _req else 0)
    except Exception:  # noqa: BLE001
        return None


def day_is_gone(err) -> bool:
    """True when the refusal names a DAY and its own arithmetic says that
    day has less room left than one more call.

    The day word is required: the same `Limit/Used/Requested` shape appears
    in a per-minute refusal ("requests per minute (RPM): Limit 30, Used 30"),
    which is a 20-second pause and not a lost day. Measured 2026-11-03,
    Groq: "tokens per day (TPD): Limit 200000, Used 199956, Requested 511"
    -- 44 short of a single critic call. A 2% margin below that is still
    treated as room, so a call that genuinely fits is not written off.
    Fail-open (False) on anything unreadable."""
    try:
        _low = str(err or "").lower()
        if not any(_w in _low for _w in ("per day", "daily", "day-freetier",
                                         "free tier")):
            return False
        _t = day_headroom(err)
        if not _t:
            return False
        _lim, _use, _req = _t
        if _lim <= 0:
            return False
        return (_lim - _use) < max(_req, 0.02 * _lim)
    except Exception:  # noqa: BLE001
        return False


def _day_pool_gone(err) -> bool:
    """True when the refusal says a DAY pool is empty — the shape that means
    "this model owes you a day", as opposed to a per-minute window a short
    sleep walks through. Groq's own words: "on tokens per day (TPD): Limit
    200000, Used 199521, Requested 1889" and "Run limit `200000` reached in
    session reset window". Its per-minute shape ("with limits: rpm `6`, tpm
    `8000`") never matches, so a 20-second pause is never treated as a day.
    Fail-closed (False) on anything unreadable: an unknown refusal is waited
    out, not written off."""
    try:
        _low = str(err or "").lower()
        return any(_w in _low for _w in ("per day", "(tpd)", "daily",
                                         "session reset", "run limit"))
    except Exception:  # noqa: BLE001
        return False


def _model_scoped(text) -> bool:
    """True when a refusal names the ONE model it is about, which means the
    ceiling that filled belongs to that model and not to the account behind
    it. Groq writes this shape in its own words: "Rate limit reached for
    model `openai/gpt-oss-120b` on tokens per day (TPD): Limit 200000" — its
    day pool is per model (measured 2026-11-04: with gpt-oss-120b at
    199,521/200,000 the same key answered the same Arabic call on
    openai/gpt-oss-20b and again on allam-2-7b). Google's key-wide shape ("You
    exceeded your current quota ... Free Tier") names no model at all, so it
    never matches here and still banks the account. Fail-closed (False) on
    anything unreadable: an unknown refusal cascades the way it always did."""
    try:
        _low = str(text or "").lower()
        return ("for model" in _low or "model `" in _low
                or "model '" in _low or 'model "' in _low)
    except Exception:  # noqa: BLE001
        return False


def lane_spent(lane) -> bool:
    """True only when NOTHING under a lane's account can answer.

    The drafting race names its lanes by ACCOUNT ("gemini", "groq"), so asking
    brain_spent() on the account word let one model's refusal drop the whole
    lane -- and after the vendor echo landed on that same key, a 429 from
    gemini-3.5-flash was enough to skip gemini-3.5-flash-lite, which was
    answering in 2s on the same key (measured 2026-12-15 16:12: "Brain gemini
    has no quota left today -- drafting from groq only", then 0/4 delivered).
    A lane is out when every rung it would offer is out. Never raises."""
    try:
        _n = str(lane or "").strip().lower()
        if _n == "gemini":
            return bool(MODELS) and all(brain_spent(m) for m in MODELS)
        if _n == "groq":
            # Same law as gemini's aliases: Groq's free tiers are per-model
            # pools, so one exhausted model is a rung, not a lane. Measured
            # 2026-12-15: a caged `gpt-oss-120b` skipped the lane while
            # `gpt-oss-20b` was answering 200s in half a second, and every
            # topic that night parked with the race dialling nobody.
            _r = groq_rungs()
            return bool(_r) and all(brain_spent(f"groq/{_m}") for _m in _r)
        return brain_spent(_n)
    except Exception:  # noqa: BLE001
        return False


def note_quota(brain, err) -> None:
    """Bank the clock a vendor just showed us. Free tiers are not "slow",
    they are DONE FOR THE DAY (measured 2026-11-03: Gemini 20 requests/day
    shared by both aliases, Groq 200,000 tokens/day). Without a ledger the
    pipeline grinds four translation tiers for twelve minutes and aborts
    with "translation is down", which reads as broken code to the owner
    and to whoever bought the copy. Never raises."""
    try:
        import json as _JQ
        import time as _tQ
        _s = str(err or "")
        _low = _s.lower()
        _daily = ("per day" in _low or "day-FreeTier" in _s
                  or "daily" in _low
                  # Google's bare account exhaustion says "You exceeded your
                  # current quota ... check your plan and billing details"
                  # and names no day at all. It is still a day of requests
                  # gone (measured 2026-11-03, and it is the shape that kept
                  # re-arming the vendor cage).
                  or "current quota" in _low or "free tier" in _low)
        _n = _retry_secs(err)
        # Kept beside the banked rest, because the two are not always the
        # same number and tonight the difference cost an hour: the ledger
        # read "groq: spent for today, answers again in 0h58m" while that
        # vendor's own headers were handing out 7,922 tokens a minute
        # (measured 2026-11-04 04:22, two real calls answered). With only
        # the rest on paper, no reader — auditor or owner — can tell a
        # vendor-named 3-minute window from a day that is truly gone.
        _clock = int(_n)
        if (not _daily and _n > 120
                and any(_w in _low for _w in ("per minute", "(tpm)", "rpm"))):
            # A minutes-wide window cannot owe an hour of rest. Measured
            # 2026-11-03: Groq refused for 8 tokens over its per-minute
            # ceiling (6,450 used + 1,558 requested against 8,000), the
            # lane read that as "answers again in 1h00m", banked the ONLY
            # brain still answering, and the Arabic edition died with
            # "translation is down" while a 60-second pause was the whole
            # problem.
            _n = 120
        if not (_daily or _n >= 300):
            return  # an ordinary per-minute blip is not a day lost
        if (_daily and day_is_gone(err) and _n < SPENT_DAY_REST_SEC
                and _clock < 300):
            # The vendor's clock is true and useless at the same time. Groq
            # said "Limit 200000, Used 199956, Requested 511. Please try
            # again in 3m21.744s" (measured 2026-11-03): 44 tokens of headroom
            # against a 511-token call, so 3m21s is the next instalment of a
            # spent day, not a door reopening. Banking the sliver is what made
            # the run "take forever": sleep four minutes, knock again, get
            # refused again, and EVERY knock re-arms the vendor cage that
            # shuts the other brain too (measured: 20 Gemini + 16 Groq hits,
            # both brains caged for a rolling 24h). A brain the ledger
            # already refuses cannot knock, so an hour here is what stops the
            # loop -- and `brain_spent` skips it instead of waiting on it.
            # The five-minute floor is what keeps that law from eating the
            # OTHER shape. Measured 2026-11-04 04:32 (Arabic attempt #4):
            # "on tokens per day (TPD): Limit 200000, Used 199521, Requested
            # 1889. Please try again in 10m9.12s". Groq's day pool rolls, so
            # ten minutes later the tokens spent ten minutes earlier drop off
            # and the call fits: a clock the vendor spelled out in MINUTES is
            # a door reopening, and banking an hour in front of it is how a
            # run stands waiting for 51 minutes and then re-banks the hour for
            # the next run.
            _n = SPENT_DAY_REST_SEC
        if _daily and not _n:
            # A day cap that shows no clock used to bank until=0.0, and
            # brain_spent reads 0 as "never spent" -- so the machine knocked
            # on the same dead quota all day, each knock costing a request
            # and re-arming the vendor cage. An hour is the shortest honest
            # rest for "done for the day, come back later".
            _n = SPENT_DAY_REST_SEC
        _p = _quota_path()
        _d = {}
        try:
            if _p.exists():
                _d = _JQ.loads(_p.read_text(encoding="utf-8") or "{}")
                if not isinstance(_d, dict):
                    _d = {}
        except Exception:  # noqa: BLE001
            _d = {}
        # A "+purpose" label banks ONE capability, never the model and never
        # the account: "gemini-3.5-flash+search" says the grounded ask is
        # refused, and says nothing about a plain chat ask on the same key
        # (measured 2026-12-15 16:02: the lite model refused the search-
        # grounded call in 0.2s and answered "Say exactly: OK" in 2.1s).
        _scoped = "+" in str(brain)
        if _scoped and _n > VENDOR_ECHO_SEC:
            _n = VENDOR_ECHO_SEC
        _ent = {"daily": bool(_daily), "clock": _clock,
                "until": (_tQ.time() + _n) if _n else 0.0,
                "secs": int(_n), "why": _s[:700]}
        _d[str(brain)] = _ent
        # An account-wide refusal says something about every alias under that
        # account. "You exceeded your current quota ... on Free Tier" is about
        # the key, not about one model name -- and the drafting path offers
        # several aliases, so banking only the alias that answered let the
        # next one walk into the identical 429 (measured 2026-11-03:
        # "gemini/gemini-3.5-flash" banked while "gemini-3.5-flash" kept
        # being offered on the same key). The echo is short (VENDOR_ECHO_SEC)
        # because it is a shield against the storm, not a verdict on the
        # siblings' health.
        #
        # The other shape exists and must NOT cascade. Groq writes its daily
        # ceilings per MODEL: "Rate limit reached for model
        # `openai/gpt-oss-120b` on tokens per day (TPD): Limit 200000" (the
        # exact words that killed Arabic attempts #4 and #5). Banking that on
        # the account -- and _vendor_of() reads "openai/gpt-oss-120b" as
        # "openai", so the account key is a lie twice over -- banked every
        # sibling model too, which turned the tier's own brain_spent(model)
        # guard into a door that slams shut on the next model the moment the
        # first one fills. A refusal that names one model is a fact about
        # that model and is written about that model alone.
        if (any(_w in _low for _w in ("current quota", "your plan",
                                      "billing", "free tier", "per day"))
                and not _model_scoped(_s) and not _scoped):
            _v = _vendor_of(brain)
            if _v:
                # The echo is bounded by VENDOR_ECHO_SEC, not by the refusing
                # model's rest. An hour on the account name is what silenced
                # the healthy lite tier tonight; ten minutes still stops the
                # alias-storm the 2026-11-03 measurement bought this rule for.
                _ec = dict(_ent)
                _ec["secs"] = int(min(float(_ent.get("secs") or 0),
                                      VENDOR_ECHO_SEC))
                _ec["until"] = _tQ.time() + _ec["secs"]
                _ec["echo"] = str(brain)
                _ec["why"] = (f"echo of {brain}: {_s}")[:700]
                # An echo may only ever EXTEND the rest already on that key.
                # A single-vendor brain -- "groq" -- resolves to its own name,
                # so this write lands on the entry the sliver rule banked a
                # full hour into; letting the shorter echo overwrite it un-banks
                # the loop guard and the run knocks every ten minutes, each
                # knock re-arming the vendor cage that locks the other brain
                # (measured 2026-12-15 against the 2026-11-03 sliver receipt:
                # the honest 3600 became 600 on the key the lane reads).
                _was = _d.get(_v) if isinstance(_d.get(_v), dict) else None
                if float((_was or {}).get("until") or 0.0) > _ec["until"]:
                    _ec = _was
                _d[_v] = _ec
        _p.parent.mkdir(parents=True, exist_ok=True)
        _tmp = _p.with_suffix(".tmp")
        _tmp.write_text(_JQ.dumps(_d), encoding="utf-8")
        os.replace(_tmp, _p)
    except Exception:  # noqa: BLE001
        pass


_CALLS_FILE = "output/.brain_calls.jsonl"
"""Every outbound brain call, answered or refused, one line per call.

`output/.quota_log.jsonl` only ever recorded refusals, so the one number the
wallet needs -- calls per shipped video -- was not on disk anywhere, and
analytics_engine filled the gap with the literal 1600 (proven 2026-11-03:
unit_economics.json priced every video at the same invented figure and derived
`u_per_view` from it). This file is the measurement that replaces it."""

_CURRENT_RUN = {"id": ""}
_CALLS_LOCK = None


def set_run(run_id: str) -> None:
    """Tag every brain call this process makes with the run that made it.

    Called once from main.py right after the run id is minted. Without it the
    ledger says 71 refusals and cannot say whose. Never raises."""
    try:
        _CURRENT_RUN["id"] = str(run_id or "")[:80]
    except Exception:  # noqa: BLE001
        pass


def _calls_path():
    from pathlib import Path as _P
    return _P(__file__).resolve().parent / _CALLS_FILE


_LIVE_CALLS_PATH = str(_calls_path())


def _in_test() -> bool:
    """True when the suite, not the machine, is driving.

    The env var is the runner's signal; safe_state.test_process() adds the
    case the runner cannot see -- a suite started by hand, with no env at
    all. Both count, because the thing being protected is the ledger the
    lane picker reads as evidence about real vendor accounts."""
    try:
        from safe_state import test_process as _tp
        if _tp():
            return True
    except Exception:  # noqa: BLE001
        pass
    return (os.getenv("JOJO_TEST", "") or "").strip().lower() in (
        "1", "true", "yes", "on")


def _calls_aimed_at_live() -> bool:
    """True while the brain ledger still points at the file the machine reads.

    A test that redirects the sink has already isolated itself and needs no
    second diversion; an undirected sink does, because the lane picker below
    reads this file as evidence about real vendors."""
    try:
        return str(_calls_path()) == _LIVE_CALLS_PATH
    except Exception:  # noqa: BLE001
        return True


def _num(obj, *names):
    """First integer found under one of these names on `obj` (attribute or
    dict key), or None. Vendor SDKs disagree on the field name and some hand
    back a plain dict; a missing number stays None rather than becoming 0,
    because 0 tokens read as "free" to the wallet."""
    for _n in names:
        _v = None
        try:
            _v = getattr(obj, _n, None)
            if _v is None and isinstance(obj, dict):
                _v = obj.get(_n)
        except Exception:  # noqa: BLE001
            _v = None
        if _v is None:
            continue
        try:
            return int(_v)
        except Exception:  # noqa: BLE001
            continue
    return None


def _tokens(resp):
    """(prompt, completion) tokens the vendor itself reported.

    Groq and OpenAI put them on `resp.usage`, Google's SDK on
    `resp.usage_metadata`, and Ollama returns a plain dict with
    `prompt_eval_count`/`eval_count`. Google bills the model's hidden
    reasoning too, so `thoughts_token_count` is added to the answer side.
    Everything comes back None when the response carries no usage -- and stays
    None: an estimate here is the 1600 mistake wearing different clothes."""
    try:
        _cands = [getattr(resp, "usage", None),
                  getattr(resp, "usage_metadata", None)]
        if isinstance(resp, dict):
            _cands.append(resp)
        for _u in _cands:
            if _u is None:
                continue
            _in = _num(_u, "prompt_tokens", "prompt_token_count",
                       "input_tokens", "prompt_eval_count")
            _out = _num(_u, "completion_tokens", "candidates_token_count",
                        "output_tokens", "eval_count")
            if _out is None:
                _out = _num(_u, "total_tokens", "total_token_count")
            elif _u is not _cands[0]:
                _th = _num(_u, "thoughts_token_count")
                if _th:
                    _out += _th
            if _in is not None or _out is not None:
                return (_in, _out)
    except Exception:  # noqa: BLE001
        pass
    return (None, None)


def note_call(brain, purpose, resp=None, err=None, text=None) -> None:
    """Count one outbound brain call -- including the ones that failed.

    A refusal is the expensive kind: it burns a request, costs the wait it
    triggers, and returns nothing (measured 2026-11-03: 21 Gemini + 17 Groq
    refusals in one day, both brains caged, one parked run with nothing
    judged). So the ledger keeps both sides, tagged with the run, the brain and
    the reason for the call. Never raises: a broken counter must not be the
    reason a video is not made."""
    global _CALLS_LOCK
    try:
        import json as _JC
        import time as _tC
        import datetime as _dC
        if _CALLS_LOCK is None:
            import threading as _thC
            _CALLS_LOCK = _thC.Lock()
        _ti, _to = _tokens(resp)
        _chars = 0
        if text is not None:
            _chars = len(str(text))
        elif resp is not None:
            try:
                # getattr takes an ATTRIBUTE name, and getattr(row, 0, None)
                # raises TypeError whatever default it is handed. Measured
                # 2026-12-15: every row of output/.brain_calls.jsonl says
                # chars: 0 -- not just Gemini, the OpenAI-shaped Groq answers
                # too -- because that TypeError was swallowed by this same
                # except. Indexing is what a choices list needs.
                _choices = list(getattr(resp, "choices", None) or [])
                _msg = _choices[0] if _choices else None
                _body = (getattr(_msg, "content", None)
                         if _msg is not None else None)
                _body = _body or getattr(resp, "text", None)
                _chars = len(str(_body or ""))
            except Exception:  # noqa: BLE001
                _chars = 0
            if not _chars:
                # google.genai answers are neither .choices nor .text: the prose
                # lives at resp.candidates[0].content.parts[*].text. Measured
                # 2026-12-15, every Gemini row in output/.brain_calls.jsonl
                # logged chars: 0 while it reported real token counts, so the
                # one column that says "this brain actually handed us words"
                # was blank for the brain that hands over the most.
                try:
                    _txt = ""
                    for _cand in (getattr(resp, "candidates", None) or []):
                        _cont = getattr(_cand, "content", None)
                        for _part in (getattr(_cont, "parts", None) or []):
                            _txt += str(getattr(_part, "text", "") or "")
                    _chars = len(_txt)
                except Exception:  # noqa: BLE001
                    _chars = 0
        _why = ""
        if err is not None:
            # A ceiling timeout raises with no message at all, and so do some
            # vendor SDKs: measured 2026-11-06, 128 failure rows in this
            # ledger said nothing, so nobody could tell a timeout from a
            # refusal. Every failed row now names at least the kind.
            _w = str(err).strip()
            _why = (_w or f"{type(err).__name__} (no message)")[:140]
        _row = {"t": round(_tC.time(), 3),
                "day": _dC.datetime.now().strftime("%Y-%m-%d"),
                "run": _CURRENT_RUN["id"],
                "brain": str(brain or "")[:48],
                "purpose": str(purpose or "")[:16],
                "ok": err is None,
                "tok_in": _ti, "tok_out": _to, "chars": _chars,
                "why": _why}
        _p = _calls_path()
        if _in_test() and _calls_aimed_at_live():
            # A test that simulates a dead vendor is not a vendor that died.
            # The lane picker reads this file as evidence about real
            # accounts, so the suite's rows go to a file of their own -- the
            # rule the failure ledger already follows.
            _row["test"] = True
            _p = _p.parent / ".brain_calls.test.jsonl"
        _p.parent.mkdir(parents=True, exist_ok=True)
        with _CALLS_LOCK:
            with open(_p, "a", encoding="utf-8") as _f:
                _f.write(_JC.dumps(_row) + "\n")
    except Exception:  # noqa: BLE001
        pass


def call_rows(run: str = "", day: str = "") -> list:
    """The brain ledger, oldest first, optionally filtered to one run or one
    day. A line that will not parse is skipped, not fatal, and so is a line
    the test suite wrote: a simulated refusal is not a vendor that refused.
    Never raises."""
    out = []
    try:
        import json as _JR
        _p = _calls_path()
        if not _p.exists():
            return out
        for _ln in _p.read_text(encoding="utf-8",
                                errors="replace").splitlines():
            _ln = _ln.strip()
            if not _ln:
                continue
            try:
                _r = _JR.loads(_ln)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(_r, dict):
                continue
            if _r.get("test"):
                continue
            if run and str(_r.get("run", "")) != str(run):
                continue
            if day and str(_r.get("day", "")) != str(day):
                continue
            out.append(_r)
    except Exception:  # noqa: BLE001
        pass
    return out


def lane_answer_rate(vendor: str, window_min: int = 60) -> tuple:
    """(answered, refused) for one vendor over the last window, from the
    brain ledger the machine itself wrote.

    This is the only place the ledger is read as evidence about a live
    account rather than as a bill. Rows the suite wrote are already gone --
    `call_rows` skips them -- so a test that fakes a 429 cannot cage a brain
    that answers. Never raises: no ledger reads (0, 0), which means 'try it'.
    """
    try:
        import time as _tL
        _cut = _tL.time() - max(1, int(window_min)) * 60
        _a = _b = 0
        for _r in call_rows():
            try:
                if float(_r.get("t") or 0) < _cut:
                    continue
            except Exception:  # noqa: BLE001
                continue
            if _vendor_of(_r.get("brain")) != str(vendor or ""):
                continue
            if _r.get("ok"):
                _a += 1
            else:
                _b += 1
        return _a, _b
    except Exception:  # noqa: BLE001
        return 0, 0


# How many refusals in a row, with no answer between them, count as "this
# lane is down". Two would trip on a single unlucky pair; the measured storm
# that this exists for was 8 straight Gemini failures in one click while Groq
# answered 5 of 6 (2026-11-06, run From_Plastic_Waste_To_MultiCrore).
LANE_DOWN_MIN_CALLS = 3


def lane_is_down(vendor: str, window_min: int = 60) -> bool:
    """True only when the lane was asked >= 3 times recently and answered
    zero. A lane with no recent history is NOT down: silence is not evidence.
    Never raises."""
    try:
        _a, _b = lane_answer_rate(vendor, window_min)
        return _a == 0 and _b >= LANE_DOWN_MIN_CALLS
    except Exception:  # noqa: BLE001
        return False


# The hook lane's own ceiling. The lab spends no cloud calls of its own: its
# shapes are on disk and its judge is arithmetic, so the wallet reads 0/2
# today. The number exists so that the day a hook candidate is asked of a
# brain, the call is tagged purpose="hook", counted here, and capped here —
# instead of quietly eating the draft's or the critic's budget.
HOOK_CALLS_PER_RUN = 2


def hook_lane(run: str = "", day: str = "") -> dict:
    """What the hook cost the brains: {"cap", "spent", "open"}. Reads the
    same call ledger as the wallet, so it cannot disagree with the bill.
    A caller asking a brain for hook candidates checks `open` first and
    tags the call `purpose="hook"`. Never raises."""
    _spent = 0
    try:
        _spent = sum(1 for _r in call_rows(run, day)
                     if str(_r.get("purpose", "")).startswith("hook"))
    except Exception:  # noqa: BLE001
        _spent = 0
    return {"cap": HOOK_CALLS_PER_RUN, "spent": _spent,
            "open": _spent < HOOK_CALLS_PER_RUN}


def brain_sheet(run: str = "", day: str = "") -> dict:
    """What a run (or a day) cost the free tiers: calls answered, calls
    refused, tokens read and written, split by brain and by reason.

    Tokens that no vendor reported stay a count of None, and the sheet says
    `tok_unknown` instead of quietly calling them zero. Never raises."""
    _rows = call_rows(run, day)
    _s = {"calls": 0, "answered": 0, "refused": 0,
          "tok_in": 0, "tok_out": 0, "tok_unknown": 0,
          "by_brain": {}, "by_purpose": {}, "by_day": {}, "wait_s": 0.0,
          "hook_lane": {"cap": HOOK_CALLS_PER_RUN, "spent": 0,
                        "open": True}}
    try:
        for _r in _rows:
            _s["calls"] += 1
            _ok = bool(_r.get("ok"))
            _s["answered" if _ok else "refused"] += 1
            _ti, _to = _r.get("tok_in"), _r.get("tok_out")
            if _ok and _ti is None and _to is None:
                # A refusal has no usage because it has no answer: counting
                # it here would read as "the vendor hid the numbers".
                _s["tok_unknown"] += 1
            _s["tok_in"] += int(_ti or 0)
            _s["tok_out"] += int(_to or 0)
            _b = str(_r.get("brain", "") or "?").split("/")[-1] or "?"
            _vb = _vendor_of(_r.get("brain", "")) or _b
            _s["by_brain"][_vb] = _s["by_brain"].get(_vb, 0) + 1
            _pu = str(_r.get("purpose", "") or "?")
            _s["by_purpose"][_pu] = _s["by_purpose"].get(_pu, 0) + 1
            _d = str(_r.get("day", "") or "?")
            _s["by_day"][_d] = _s["by_day"].get(_d, 0) + 1
        _s["wait_s"] = brain_wait_s()
        _s["hook_lane"] = hook_lane(run, day)
    except Exception:  # noqa: BLE001
        pass
    return _s


def sheet_line(sheet: dict) -> str:
    """One plain-English line: what this run cost the free brains.

    The owner reads this, not the JSON. Numbers are thousands-separated and
    the refused calls come out by name, because a run that was refused 9 times
    is a different machine than one that was answered 9 times."""
    try:
        _s = sheet or {}
        _c = int(_s.get("calls", 0) or 0)
        if not _c:
            return ("Brain: no cloud calls were made this run "
                    "(nothing to bill the free tiers).")
        _pur = ", ".join(f"{k} {v}" for k, v in
                         sorted(_s.get("by_purpose", {}).items(),
                                key=lambda x: -x[1]))
        _br = " / ".join(f"{k} {v}" for k, v in
                         sorted(_s.get("by_brain", {}).items(),
                                key=lambda x: -x[1]))
        _tok = (f"{int(_s.get('tok_in', 0)):,}+{int(_s.get('tok_out', 0)):,}"
                f" tokens"
                + (f" ({_s['tok_unknown']} call(s) sent no usage)"
                   if _s.get("tok_unknown") else ""))
        _ref = int(_s.get("refused", 0) or 0)
        _wait = float(_s.get("wait_s", 0) or 0)
        _line = (f"Brain: {_c} call(s) -- {_c - _ref} answered"
                 f"{f', {_ref} refused' if _ref else ''} | {_tok} | "
                 f"{_br} | by job: {_pur}")
        _hl = _s.get("hook_lane") or {}
        if _hl:
            _line += (f" | hook lane {int(_hl.get('spent', 0))}/"
                      f"{int(_hl.get('cap', 0))} cloud calls")
        if _wait:
            _line += f" | {_wait:.0f}s spent waiting for a window"
        return _line
    except Exception:  # noqa: BLE001
        return "Brain: the call ledger could not be read."


def _vendor_of(brain) -> str:
    """The account a brain name belongs to: 'gemini/gemini-flash-latest'
    and 'gemini-3.5-flash' are the same free key, and a cap on it covers
    every alias under it. "" when no known vendor is in the name."""
    _n = str(brain or "").strip().lower()
    for _v in ("gemini", "groq", "openai", "ollama"):
        if _v in _n:
            return _v
    return ""


def brain_spent(brain) -> bool:
    """True when this brain is not going to answer: a banked daily cap that
    has not reopened, the same cap banked on its account, or an active
    vendor cage from the failure ledger.
    Fail open: a missing or unreadable ledger means 'try it'."""
    try:
        import json as _J2
        import time as _t2
        if _vendor_frozen(brain):
            return True
        _p = _quota_path()
        if not _p.exists():
            return False
        _d = _J2.loads(_p.read_text(encoding="utf-8") or "{}")
        if not isinstance(_d, dict):
            return False

        def _banked(_e):
            if not isinstance(_e, dict) or not _e.get("daily"):
                return False
            try:
                _u = float(_e.get("until") or 0)
            except Exception:  # noqa: BLE001
                return False
            return bool(_u) and _t2.time() < _u

        if _banked(_d.get(str(brain))):
            return True
        if "+" in str(brain):
            # A capability bank ("model+search") speaks for that capability
            # alone. Cascading it to the account, or reading the account's
            # echo back onto it, is how a refused search ask would silence a
            # chat model that answers in two seconds (measured 2026-12-15).
            return False
        # A cap banked on the account speaks for the aliases under it -- but an
        # ECHO speaks only inside its own tier. The refusing model's rest is
        # hours; a healthy tier under the same key must not inherit it
        # (measured 2026-12-15: the blanket echo is what left four topics
        # parked with no facts while gemini-3.5-flash-lite sat answering in
        # 0.8s). An account entry with no named source is a genuine
        # account-wide refusal and keeps its full reach.
        _ve = _d.get(_vendor_of(brain))
        if not _banked(_ve):
            return False
        _src = str((_ve or {}).get("echo") or "")
        if _src and _tier_of(_src) != _tier_of(brain):
            return False
        return True
    except Exception:  # noqa: BLE001
        return False


def banked_left(brain) -> int:
    """Seconds this brain's banked DAILY cap still has to run; 0 when it has
    none. The critic's wait-out math needs the ledger, not only the clock in
    the last error body: `note_quota` rewrites a spent day into an honest
    rest, and a sleep shorter than that rest is a knock on a door the machine
    already knows is shut. Never raises."""
    try:
        import json as _JB
        import time as _tB
        _p = _quota_path()
        if not _p.exists():
            return 0
        _d = _JB.loads(_p.read_text(encoding="utf-8") or "{}")
        if not isinstance(_d, dict):
            return 0

        def _left(_e):
            if not isinstance(_e, dict) or not _e.get("daily"):
                return 0
            try:
                return max(0, int(float(_e.get("until") or 0) - _tB.time()))
            except Exception:  # noqa: BLE001
                return 0

        return max(_left(_d.get(str(brain))),
                   _left(_d.get(_vendor_of(brain))))
    except Exception:  # noqa: BLE001
        return 0


def quota_note() -> str:
    """One honest sentence about which brains are spent and when they
    answer again. Used in the abort message so the owner sees 'Gemini's
    free key gives 20 requests a day; back at 09:52' instead of a
    mystery. Never raises."""
    try:
        import json as _J3
        import time as _t3
        import datetime as _dt
        _p = _quota_path()
        if not _p.exists():
            return ""
        _d = _J3.loads(_p.read_text(encoding="utf-8") or "{}")
        if not isinstance(_d, dict):
            return ""
        _now = _t3.time()
        _parts = []
        for _k, _e in sorted(_d.items()):
            try:
                if not isinstance(_e, dict) or not _e.get("daily"):
                    continue
                _u = float(_e.get("until") or 0)
                if not _u or _u <= _now:
                    continue
                _left = int(_u - _now)
                _when = _dt.datetime.fromtimestamp(_u).strftime("%H:%M")
                _parts.append(f"{_k}: spent for today, answers again in "
                              f"{_left // 3600}h{(_left % 3600) // 60:02d}m"
                              f" ({_when})")
            except Exception:  # noqa: BLE001
                continue
        return "; ".join(_parts)
    except Exception:  # noqa: BLE001
        return ""


# Brand tokens known to be legal inside Arabic/Hindi lines: short product
# names Egyptians/Indians say aloud daily (code-switching, not garbage).
# The list is a fast path, not the rule — the rule itself is the Latin
# dominance test inside _clean_tr, because a closed list bans reality
# (proven twice: Stripe/SaaS 10/16, GoDaddy/DNS 2026-11-03).
_BRAND_LATIN = frozenset({
    "stripe", "google", "canva", "saas", "zapier", "twilio", "colab",
    "make", "sms", "ebay", "youtube", "gmail", "stripe", "paypal",
    "shopify", "tiktok", "shorts", "reels", "notion", "airtable",
    "chatgpt", "openai", "github", "vscode", "excel", "drive",
})

# Prompt-echo vocabulary: words that belong to the translation INSTRUCTION
# and to no caption a creator would speak. A Latin token from this list
# inside an "Arabic" line means a brain echoed its own prompt under storm
# pressure (proven live: "Without diacritics: ..." reached a voiceover).
_ECHO_WORDS = frozenset({
    "translate", "translation", "diacritics", "tashkeel", "vowelize",
    "numbering", "explanation", "explanations", "instruction", "prompt",
    "output", "input", "identical", "order", "below", "above",
    "following", "requested",
})


def _num_tokens(texts, ratios_ok: bool = False):
    """Multiset of numeric values in these lines, normalised so that
    "1,000", "1000" and "١٬٠٠٠" are the SAME number.

    The check this replaces compared digit strings literally, so a source
    "20,000" against an output "٢٠٬٠٠٠" (or "3.5" against "٣٫٥") read as a
    lost figure and the whole edition got refused for a punctuation
    difference. Measured 2026-11-03 on the GoDaddy Arabic run: groq answered,
    the validator said "source number 2 lost".
    """
    import collections as _coN
    import re as _rN
    _tr = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
    _c = _coN.Counter()
    for _s in (texts or []):
        _t = str(_s or "").translate(_tr)
        if ratios_ok:
            # "24/7" is a way of saying "always on", not a figure a viewer
            # can hold the channel to; a native creator says مدار الساعة.
            _t = _rN.sub(r"\d+\s*/\s*\d+", " ", _t)
        for _m in _rN.findall(r"\d+(?:\.\d+)?", _t.replace(",", "")):
            try:
                _f = float(_m)
                _c[str(int(_f)) if _f == int(_f) else _m] += 1
            except Exception:  # noqa: BLE001
                continue
    return _c


# Arabic writes small counts and clock units as WORDS — and the dual form
# ("دقيقتين" = two minutes) is the most natural way to say it. A translation
# that does that is better Arabic, not a lost figure, so a missing digit is
# excused when its word is on the page. Invented numbers stay hard-refused
# (that is the lie this lane exists to stop).
_AR_NUM_WORDS = {
    "0": ["صفر"], "1": ["واحد", "واحدة", "وحدة"],
    "2": ["اثنين", "اثنين", "اتنين", "اثنتان", "اثنتين", "دقيقت", "دقيقة"],
    "3": ["ثلاث", "ثلاثة", "تلات", "تلاتة", "دقائق"],
    "4": ["اربع", "أربع", "أربعة", "اربعة", "أربعت"],
    "5": ["خمس", "خمسة", "خمس", "خمست", "دقائق"],
    "6": ["ست", "ستة", "سات"], "7": ["سبع", "سبعة", "سبعت"],
    "8": ["ثمان", "ثماني", "ثمانية", "تمن", "تمانية"],
    "9": ["تسع", "تسعة", "تسعت"], "10": ["عشر", "عشرة"],
    "11": ["احد عشر", "أحد عشر"], "12": ["اثنتا عشر", "اثني عشر", "اتنين عشر"],
    "20": ["عشرون", "عشرين"], "30": ["ثلاثون", "ثلاثين", "دقيقة"],
    "40": ["اربعون", "أربعون", "أربعين"], "50": ["خمسون", "خمسين"],
    "100": ["مئة", "مائة", "مية", "مئت"], "1000": ["الف", "ألف", "آلاف", "الوف"],
    "1000000": ["مليون", "ملايين"], "1000000000": ["مليار", "مليارات"],
}


# English counts spelled out (a source line may say "two minutes", and then
# the Arabic dual is a faithful translation, not an invented figure).
_EN_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "hundred": 100, "thousand": 1000, "million": 1000000,
    "billion": 1000000000,
}

# Arabic count words the lane treats as a CLAIMED FIGURE. Deliberately
# narrow: only forms that cannot mean anything else — the duals (دقيقتين is
# exactly two minutes, ساعتين exactly two hours) and the magnitude words.
# The bare cardinals stay out: واحد reads as "a" in Egyptian speech and
# اثنين collides with الاثنين (Monday), so scanning them would refuse good
# Arabic — the exact mistake the digit check just made.
# Forms are listed already folded (no harakat, plain alef) because that is
# what the scanner compares. The duals match whole tokens only: the stem
# "ساعت" also opens ساعات (hours) and ساعتنا (our hour), and refusing a
# good edition because "hours" was read as "two" is the same class of bug
# this file has now been bitten by three times.
_AR_FIGURE_WORDS = {
    "2": ["دقيقتين", "دقيقتان", "ساعتين", "ساعتان", "يومين", "يومان",
          "اسبوعين", "اسبوعان", "شهرين", "شهران", "سنتين", "سنتان",
          "عامين", "عامان"],
    "100": ["مئة", "مائة", "مية", "مئتان", "ماتان"],
    "1000": ["الف", "الاف", "الوف", "الفان", "الفين"],
    "1000000": ["مليون", "ملايين", "مليونان", "ملايينين"],
    "1000000000": ["مليار", "مليارات", "ملياران"],
}

# Magnitude words take case and number suffixes that all still mean the
# same figure (ملايينه, مليونين), so a stem match is safe for these and
# these only. "ألف" is deliberately NOT a stem: الفصل (chapter/term) begins
# with the same four letters, and a stem match there would invent a
# thousand out of a word about school.
_AR_FIGURE_STEMS = {"مليون": "1000000", "ملايين": "1000000",
                    "مليار": "1000000000", "مليارات": "1000000000"}


def _fold_ar(_s) -> str:
    """Strip tashkeel and fold the alef/waw/ya variants so stems compare.

    The ranges are spelled with escapes on purpose. Written as literal
    Arabic marks they came out reversed on a Windows console and this fold
    deleted the letters instead of the vowels — every folded token came
    back empty, so no word-form figure could ever be seen (measured
    2026-11-03: _fold_ar("دقيقتين") == "")."""
    try:
        import re as _rF
        # harakat + superscript alef + tatweel + quranic marks
        _t = _rF.sub("[\\u064b-\\u0652\\u0670\\u0640\\u06d6-\\u06ed]",
                     "", str(_s or ""))
        for _a, _b in (("أ", "ا"), ("إ", "ا"),
                       ("آ", "ا"), ("ئ", "ي"),
                       ("ؤ", "و"), ("ة", "ه")):
            _t = _t.replace(_a, _b)
        return _t
    except Exception:  # noqa: BLE001
        return str(_s or "")


def _ar_figure_values(lines) -> set:
    """Which claimed figures the Arabic states as WORDS.

    The digit scan one line below cannot see a number written in letters,
    so before this existed an edition could invent "دقيقتين" out of a source
    that only said "in minutes" and pass. Exact token match for the duals,
    stem match for the magnitudes (see _AR_FIGURE_WORDS for why)."""
    _found = set()
    try:
        import re as _rG
        _toks = set()
        for _ln in (lines or []):
            _toks.update(_rG.findall("[\\u0621-\\u064a]{2,}",
                                     _fold_ar(_ln)))
        for _v, _forms in _AR_FIGURE_WORDS.items():
            if _toks & set(_forms):
                _found.add(str(_v))
        for _t in _toks:
            for _st, _val in _AR_FIGURE_STEMS.items():
                if _t.startswith(_st):
                    _found.add(_val)
                    break
    except Exception:  # noqa: BLE001
        return set()
    return {v for v in _found if v}


def _en_figure_values(src) -> set:
    """Figures the English source states, as digits or as words."""
    _found = {k for k in _num_tokens(src, ratios_ok=True)}
    try:
        import re as _rE
        for _s in (src or []):
            for _w in _rE.findall(r"[A-Za-z']+", _fold_ar(str(_s or "")).lower()):
                if _w in _EN_NUM_WORDS:
                    _found.add(str(_EN_NUM_WORDS[_w]))
    except Exception:  # noqa: BLE001
        pass
    return _found


def _spelled_in_arabic(value: str, lines) -> bool:
    _words = _AR_NUM_WORDS.get(str(value), [])
    if not _words:
        return False
    try:
        import re as _rW
        # The lane asks for tashkeel, so the answer arrives vocalised:
        # "دَقِيقَتَانِ" contains no literal "دقيقت". Strip the marks and
        # fold the alef variants before comparing stems.
        _blob = " ".join(str(ln or "") for ln in (lines or []))
        _blob = _rW.sub("[\u064b-\u0652]", "", _blob)
        _blob = _blob.replace("أ", "ا").replace("إ", "ا").replace(
            "آ", "ا").replace("ئ", "ي").replace("ؤ", "و")
    except Exception:  # noqa: BLE001
        return False

    def _fold(_s):
        return (str(_s).replace("أ", "ا").replace("إ", "ا").replace(
            "آ", "ا").replace("ئ", "ي").replace("ؤ", "و"))

    return any(_fold(_w) in _blob for _w in _words)


def _arabic_words_unchanged(before, after) -> bool:
    """Compare vocalizer input/output after removing only Arabic marks."""
    try:
        import re as _reW
        _marks = "[\\u064b-\\u0652\\u0670\\u0640\\u06d6-\\u06ed]"
        def _words(value):
            text = _reW.sub(_marks, "", str(value))
            return " ".join(_reW.sub(r"[^\w\s]+", "", text).split())
        return (len(before) == len(after)
                and all(_words(_a) == _words(_b)
                        for _a, _b in zip(before, after)))
    except Exception:  # noqa: BLE001
        return False


def _clean_tr(raw: str, n: int, lang: str = "", src=None,
              need_vowels: bool = True, require_line_marks: bool = True):
    """Validate translated lines: count+order preserved, sane lengths,
    and (Arabic only) a tashkeel mark on every line. This checks Unicode marks, not
    whether their vowels are correct or whether the voice sounds Egyptian.
    src (optional English source lines) enables the digit-preservation
    check: every digit group in the source must survive in the output
    (Arabic-Indic digits count), except a ratio idiom like "24/7", which a
    native creator says as words. Proven 10/16: "$3k" became "three
    kilos" and aired — meaning is now audited, not just shape.
    need_vowels=False drops ONLY the two tashkeel bars, for the plain half
    of a two-pass translation: the answer is not shipped through this door,
    it is handed to the vocalizer, which re-validates with the bars ON.
    Returns list or None. Never raises. Every refusal says WHY: a silent
    validator is how a whole edition died while six brains were still
    answering (proven 2026-11-03)."""
    _seen = {}

    def _no(_reason):
        if not _seen.get("r"):
            _seen["r"] = _reason
            try:
                print(f"   Translation validator: refused ({_reason}).")
            except Exception:  # noqa: BLE001
                pass
        return None

    try:
        import re as _re2
        lines = [ln.strip() for ln in (raw or "").strip().split("\n")
                 if ln.strip()]
        lines = [_re2.sub(r"^[\d]+[.)\-:]+\s*", "", ln) for ln in lines]
        lines = [ln for ln in lines if ln]
        if len(lines) != n:
            return _no(f"line count {len(lines)} != {n}")
        # Length counts LETTERS, not codepoints. Tashkeel hangs a mark on
        # nearly every word, so a correctly vocalized line of 81 letters
        # arrives at 139 chars and this guard was refusing the best Arabic
        # the pipeline ever produced (proven 2026-11-03: the GoDaddy
        # edition died here after 3 translation tiers had already failed).
        def _tl(_ln):
            try:
                from quality_gate import spoken_len as _sl
                return _sl(_ln)
            except Exception:  # noqa: BLE001
                return len(_re2.sub("[\u064b-\u0652]", "", _ln))
        if any((not ln) or _tl(ln) > 120 for ln in lines):
            return _no("a line is empty or over 120 letters")
        # Hollow-line guard (every language): a line that is only
        # punctuation/quotes after stripping is a fragment, not a line.
        # (The Latin-word rule below stays Arabic-only: Latin is legal
        # in Spanish/Hindi output. Franken-token mixing is guarded for
        # ar+hi where live evidence exists.)
        for _ln in lines:
            if not _ln.strip("\"'«»'\"‘’:؛—- "):
                return _no("a line is only punctuation")
        # TONGUE LAW (every foreign language, not just Arabic): a voice may
        # only be handed its own language. This door used to be the whole
        # defect — the guards below Arabic/Hindi only, and any answer that
        # was "the right shape" was accepted, so a brain that echoed the
        # English was validated, banked in the cache, and read aloud by the
        # Spanish voice (measured 2026-11-07: the cached es answer and the
        # es preview text are the English sample, word for word). A line
        # that repeats its source or carries more English closed-class
        # words than Spanish is not a translation; it is the source.
        _tgt = (lang or "").lower()
        if _tgt and _tgt != "en":
            _srcs = list(src or [])
            for _i, _ln in enumerate(lines):
                if still_english(_ln, _srcs[_i] if _i < len(_srcs)
                                 else None):
                    return _no(f"line {_i + 1} came back English "
                               f"({_ln[:48]!r}) — {_tgt} voice would "
                               f"accent-read it")
            # A whole answer that carries English words and not one piece
            # of Spanish evidence is an untranslated script wearing the
            # right line count. Judged across all lines, because a single
            # honest Spanish line can be pure content ("Hola amigos") and
            # must not be refused for what it does not say.
            if len(lines) >= 2:
                _blob = " ".join(lines)
                _en_t = sum(1 for t in _latin_tokens(_blob)
                            if t in _EN_FUNC)
                if _en_t >= 2 and _es_evidence(_blob) == 0:
                    return _no(f"{_en_t} English words and no Spanish word "
                               f"anywhere in the answer")
        # Franken-token guard (ar + hi): a single token mixing native script
        # with ASCII letters ("नights") is a transliteration misfire, never
        # a legitimate register — pure-English tokens (GO, YouTube) are
        # ASCII-only runs and pass untouched. Proven live: Ollama Hindi.
        # CJK leak guard (same lanes): storm brains smuggle Chinese words
        # and CJK punctuation ("节省3块钱每天", 。) into Arabic/Hindi output —
        # proven live in a shipped-to-disk render. No legitimate Arabic or
        # Hindi line carries Han characters or CJK punctuation, ever.
        if (lang or "").lower() in ("ar", "hi"):
            for _ln in lines:
                if _re2.search(r"[ء-يऀ-ॿ][A-Za-z]|[A-Za-z][ء-يऀ-ॿ]", _ln):
                    return _no("a token mixes Arabic/Hindi letters with ASCII")
                if _re2.search(r"[぀-ヿ一-鿿㐀-䶿豈-﫿、。！？；：「」『』（）]", _ln):
                    return _no("CJK characters leaked into the answer")
        if (lang or "").lower() == "ar":
            _marks = sum(1 for ln in lines for c in ln
                         if "\u064b" <= c <= "\u0652")
            try:
                _bare = sum(
                    1 for ln in lines
                    if not any("\u064b" <= c <= "\u0652" for c in ln))
                if require_line_marks and need_vowels and _bare:
                    for _i, _ln in enumerate(lines):
                        if not any("\u064b" <= c <= "\u0652" for c in _ln):
                            return _no(f"vocalized line {_i + 1} has no "
                                       "ambiguity-clearing mark")
                elif need_vowels and (_marks < 5 or _bare > 2):
                    return _no(f"only {_marks} marks; {_bare} bare lines")
            except Exception:  # noqa: BLE001
                return _no("the vowel count itself crashed")
            # Digit preservation (needs src): "$3k" must not become
            # "three kilos". Arabic-Indic digits count as digits.
            # Ratio idioms are the exception: "24/7" is a way of saying
            # "always on", not a figure a viewer can hold the channel to,
            # and a native creator says مدار الساعة instead of reading two
            # numbers aloud. Proven 2026-11-03: the best Arabic this lane
            # has ever produced (381 tashkeel marks, every money and count
            # figure intact) was refused here for rendering "24/7" as an
            # idiom — the guard was banning the figure that was never a
            # promise. Money and counts stay strict.
            try:
                if src:
                    _wc = _num_tokens(src, ratios_ok=True)
                    _gc = _num_tokens(lines)
                    _sv = _en_figure_values(src)
                    # Invention first: a number the English source never had
                    # is a fabricated figure, and that is unforgivable.
                    _inv = sorted(k for k in _gc if _gc[k] > _wc.get(k, 0))
                    # ...and a figure stated in LETTERS is the same lie.
                    # The digit scan is blind to "دقيقتين" (two minutes)
                    # where the source only said "in minutes" — proven
                    # 2026-11-03 in test_translation_validator section [3].
                    _inv += sorted(v for v in _ar_figure_values(lines)
                                   if v not in _wc and v not in _sv)
                    if _inv:
                        return _no(f"invented numbers not in the source: "
                                   f"{', '.join(_inv[:3])}")
                    _lost = [k for k in _wc if _gc.get(k, 0) < _wc[k]]
                    # A count the Arabic says as a word (or the dual
                    # "دقيقتين") is not a lost figure.
                    _lost = [k for k in _lost
                             if not _spelled_in_arabic(k, lines)]
                    if _lost:
                        return _no(f"source number {_lost[0]} lost")
            except Exception:  # noqa: BLE001
                pass
            # Meta-echo guard: brains under storm pressure echo the prompt's
            # own instructions ("Without diacritics: ...") or emit fragments
            # starting mid-word. Proven live: race-passed garbage that would
            # have been read aloud as the video.
            for _ln in lines:
                # Brand code-switching is authentic Egyptian Arabic
                # ("افتح Stripe", "نزّل Canva") — Multilingual-v2 reads
                # short brand tokens natively.
                _bare = _ln
                try:
                    for _bt in sorted(_BRAND_LATIN, key=len, reverse=True):
                        _bare = _re2.sub(
                            r"(?i)\b" + _re2.escape(_bt) + r"\b", " ",
                            _bare)
                except Exception:  # noqa: BLE001
                    pass
                if _re2.search(r"[A-Za-z]{3,}", _bare):
                    # The whitelist above has been removed from the line, so
                    # what is left is unlisted Latin. That is not automatically
                    # garbage: judge the MIXTURE, not the presence. Egyptian
                    # Arabic code-switches by accident of technology ("افتح
                    # GoDaddy", "فحص DNS"), while a line that was never
                    # translated, or one that echoes its own prompt, is Latin-
                    # heavy. Proven 2026-11-03: the GoDaddy edition was refused
                    # here on 3 unlisted brand tokens carrying 34 Arabic words.
                    _latin = _re2.findall(r"[A-Za-z][A-Za-z'’]{2,}", _bare)
                    _ar_w = len(_re2.findall(r"[\u0621-\u064a]{2,}", _ln))
                    if _latin and len(_latin) > _ar_w:
                        return _no(f"{len(_latin)} unlisted Latin words vs {_ar_w} Arabic")
                    if any(str(w).lower() in _ECHO_WORDS for w in _latin):
                        return _no("the answer echoed its own prompt")
                _head = _ln.lstrip("\"'«»'\"‘’:؛—- ")
                if not _head or not _re2.match(r"[ء-ي0-9$]", _head[0]):
                    return _no(f"a line starts with {_head[:1]!r}")
            return lines
        # Non-Arabic lanes fall through every guard above and land here:
        # validated lines return. (Missing `return` here once made Hindi
        # and Spanish validation ALWAYS fail — every translation rejected
        # no matter how clean. Proven live while matrix-testing voices.)
        return lines
    except Exception as _eV:  # noqa: BLE001
        return _no(f"validator crashed: {_eV.__class__.__name__}")


def localize_hi(title: str, description: str):
    """G-2: Hindi title+description for the multi-region lane. One
    translate_fast race (title + description sentences as lines),
    idiomatic-never-literal prompt, search-shaped by preserved
    numbers/$/names. Returns {"hi": {"title","description"}} or {}.
    Never raises."""
    try:
        import re as _reL
        _t = (title or "").strip()
        if not _t:
            return {}
        _sents = [_t]
        for _s in _reL.split(r"(?<=[.!?])\\s+", str(description or "")):
            _s = _s.strip()
            if _s and len(_s) <= 120:
                _sents.append(_s)
            if len(_sents) >= 12:
                break
        _out = translate_fast(_sents, "hi", budget=25)
        if not _out or len(_out) != len(_sents):
            return {}
        return {"hi": {"title": _out[0][:100],
                       "description": "\n".join(_out[1:])[:5000]}}
    except Exception:  # noqa: BLE001
        return {}


def _tr_cache_key(texts, lang: str) -> str:
    """Cache identity: language + resolved dialect + exact input lines. A
    dialect flip or one-word change is a different key — stale hits are
    impossible by construction, and reads re-validate anyway. The key hashes
    _arabic_register()'s answer, not the raw env, so a voice swap that moves
    the register cannot be served the previous register's lines."""
    import hashlib as _hhC
    _h = _hhC.sha256()
    _flag = _arabic_register() if (lang or "") == "ar" else ""
    _h.update(("%s|%s|" % (lang, _flag)).encode("utf-8"))
    for _t in (texts or []):
        _h.update((_t or "").strip().encode("utf-8") + b"\x00")
    return _h.hexdigest()[:32]


def _tr_cache_path():
    import os as _osP
    return _osP.path.join(
        _osP.path.dirname(_osP.path.abspath(__file__)),
        "output", ".forge", "translate_cache.json")


def tr_cache_get(texts, lang: str):
    """Validated cache read: age <= 30d, count matches, _clean_tr passes.
    Translations don't rot (same words, same dialect flag = same answer),
    so the TTL is calendar hygiene, not freshness. Anything doubtful
    returns None (re-translate, never poison)."""
    import json as _jsG
    import os as _osG
    import time as _tG
    try:
        _p = _tr_cache_path()
        if not _osG.path.exists(_p):
            return None
        _d = _jsG.loads(open(_p, encoding="utf-8").read()) or {}
        _e = _d.get(_tr_cache_key(texts, lang))
        if not isinstance(_e, dict):
            return None
        if _tG.time() - float(_e.get("at", 0) or 0) > 30 * 86400:
            return None
        _out = _e.get("out")
        if not isinstance(_out, list) or len(_out) != len(texts or []):
            return None
        return _clean_tr("\n".join(str(x) for x in _out),
                         len(texts or []), lang, src=texts)
    except Exception:  # noqa: BLE001
        return None


def tr_cache_put(texts, lang: str, out) -> None:
    """Cache a validated win. Cap 200 entries (oldest dropped). Never raises,
    never blocks the render on I/O trouble."""
    import json as _jsP
    import os as _osP
    import time as _tP
    try:
        if not isinstance(out, list) or len(out) != len(texts or []):
            return
        _p = _tr_cache_path()
        try:
            _d = _jsP.loads(open(_p, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            _d = {}
        if not isinstance(_d, dict):
            _d = {}
        _d[_tr_cache_key(texts, lang)] = {
            "at": _tP.time(), "lang": lang, "out": [str(x) for x in out]}
        while len(_d) > 200:
            _oldest = min(_d, key=lambda _k: float(
                (_d.get(_k) or {}).get("at", 0) or 0))
            _d.pop(_oldest, None)
        _osP.makedirs(_osP.path.dirname(_p), exist_ok=True)
        _jsP.dump(_d, open(_p, "w", encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass


def translate_fast(texts, lang: str, budget: int = 25):
    """Race all brains at once (Gemini models + Groq + Ollama), first
    valid translation wins, hard-capped at budget seconds total. For
    previews: waiting a minute in silence reads as broken. None when
    all brains are down. Never raises."""
    import concurrent.futures as _cf3
    clean = [(t or "").strip() for t in (texts or [])]
    if not clean or lang not in LANG_NAMES:
        return None
    prompt = _tr_prompt(clean, LANG_NAMES[lang])
    if not prompt:
        return None
    # Validated cache: identical lines served zero brains, zero quota.
    # Misses, stale entries and dialect flips fall through honestly.
    _hit = tr_cache_get(clean, lang)
    if _hit:
        return _hit

    def _gemini_once(model: str):
        from google import genai as _genai2
        client = _genai2.Client(api_key=api_key())
        _cfg = {"temperature": 0.3,
                "max_output_tokens": min(8192, max(2000, 600 * len(clean)))}
        # A thinking model spends part of the SAME ceiling on its hidden
        # reasoning. Left at 1200, an 8-line Arabic translation came back
        # cut off at line 4 with the rest still inside the model's head,
        # and one earlier reply arrived as an English essay about the
        # prompt (proven 2026-11-03, gemini-3.5-flash). Ask for low
        # thinking; if this SDK build has no such knob, the bigger ceiling
        # still carries the answer.
        try:
            _chat = client.chats.create(
                model=model,
                config={**_cfg,
                        "thinking_config": {"thinking_level": "low"}})
            _r = _chat.send_message(prompt)
            note_call(f"gemini/{model}", "translate", resp=_r)
            return _r.text or ""
        except Exception as _eK:  # noqa: BLE001
            _msg = str(_eK).lower()
            if "thinking" not in _msg and "config" not in _msg:
                note_call(f"gemini/{model}", "translate", err=_eK)
                raise
            _chat = client.chats.create(model=model, config=_cfg)
            _r = _chat.send_message(prompt)
            note_call(f"gemini/{model}", "translate", resp=_r)
            return _r.text or ""

    def _groq():
        import os as _os5
        from groq import Groq as _Grog3
        client = _Grog3()
        _gm = _os5.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        try:
            # Budget scales with the line count: gpt-oss pays for thinking
            # first and a starved call returns a truncated tail, which the
            # count validator then refuses (600 gave 5 of 9 lines, 1200 gave
            # all 9 -- and a 16-line script needs more than 1200).
            resp = client.chat.completions.create(
                model=_gm,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=min(4000, max(1200, 200 * len(clean))),
                timeout=budget)
        except Exception as _eT:  # noqa: BLE001
            note_call(f"groq/{_gm}", "translate", err=_eT)
            raise
        note_call(f"groq/{_gm}", "translate", resp=resp)
        return resp.choices[0].message.content or ""

    def _ollama():
        if _ollama_down():
            return ""
        import os as _os6
        import requests as _rq3
        _model = _ollama_best()
        if _ollama_down():
            return ""
        _host = (_os6.getenv("OLLAMA_HOST", "") or
                 "http://localhost:11434").strip()
        try:
            _r = _rq3.post(_host + "/api/chat", json=_brain_body({
                "model": _model, "stream": False,
                "options": {"temperature": 0.3, "num_predict": 600},
                "messages": [{"role": "user", "content": prompt}]},
                _tr_schema(len(clean))), timeout=budget)
        except Exception as _eO6:  # noqa: BLE001
            # Re-raised on purpose: the race still receipts the failure and
            # notes the quota — only the next probe gets cheaper.
            _note_ollama_down(_eO6)
            raise
        if _r.status_code == 200:
            return _brain_text(_r.json())
        return ""

    _jobs = []
    if available():
        # ONE Gemini lane, not two: the race fires all brains at once and
        # parallel same-vendor calls self-inflict per-minute 429s — proven
        # live (two-model race + render traffic = RESOURCE_EXHAUSTED on the
        # 8-line call while 1-liners passed). Same validation, less
        # self-competition.
        # Inside the lane the names run SEQUENTIALLY, newest first. Pinning
        # the lane to one alias is how whole editions died: this lane asked
        # for gemini-flash-latest only, and that alias is measured
        # 429 RESOURCE_EXHAUSTED on 2026-11-03 while gemini-3.5-flash
        # answered the same key in the same minute.
        def _gemini_lane():
            _why = []
            _share = max(20, (int(budget) - 10) // max(1, len(MODELS)))
            for _m in MODELS:
                if brain_spent(_m):
                    _why.append(f"{_m}: skipped (banked daily cap)")
                    continue
                _sx = _cf3.ThreadPoolExecutor(max_workers=1)
                _raw = ""
                try:
                    # Per-model ceiling, not the whole budget: one hung
                    # alias must not drink the race and starve the healthy
                    # model behind it. wait=False so a stalled socket can't
                    # block the tier behind it.
                    _f = _sx.submit(_gemini_once, _m)
                    _raw = _f.result(timeout=_share)
                    _sx.shutdown(wait=False, cancel_futures=True)
                except _cf3.TimeoutError:
                    _sx.shutdown(wait=False, cancel_futures=True)
                    _why.append(f"{_m}: no reply in {_share}s")
                    continue
                except Exception as _eG:  # noqa: BLE001
                    _sx.shutdown(wait=False, cancel_futures=True)
                    note_quota(_m, _eG)
                    _why.append(f"{_m}: {_eG.__class__.__name__} "
                                f"{str(_eG)[:60]}" + _retry_hint(_eG))
                    continue
                # VALIDATE INSIDE THE LANE. Returning the first non-empty
                # answer is how a thinking model that writes an essay about
                # the prompt ("*Egyptian draft:*") black-holed the whole
                # Arabic edition: its essay passed the "got text" test, the
                # lane stopped, and the healthy model behind it never ran.
                # Proven 2026-11-03 on gemini-3.5-flash, 8 lines.
                _ok = _clean_tr(_raw, len(clean), lang, src=clean)
                if _ok:
                    return "\n".join(_ok)
                _why.append(f"{_m}: answer did not pass the validator")
            raise RuntimeError("Gemini translation lane: " + "; ".join(_why))
        _jobs += [("gemini/" + MODELS[0], _gemini_lane, ())]
    try:
        import os as _os7
        if (_os7.getenv("GROQ_API_KEY", "").strip()):
            _jobs.append(("groq", _groq, ()))
    except Exception:  # noqa: BLE001
        pass
    # The socket is asked before the job is hired: a retired brain that
    # enters the race only prints a misleading "answer refused" receipt.
    if _ollama_preflight():
        _jobs.append(("ollama", _ollama, ()))
    # A brain that banked a daily cap does not get retried for the rest of
    # the day: every attempt costs a request, buys nothing, and the tier
    # ladder fires four of them per foreign edition.
    _jobs = [(_n, _fn, _a) for _n, _fn, _a in _jobs
             if not brain_spent(_n)]
    if _gemini_only():
        # Owner decree: release-grade foreign editions wait for Gemini.
        # Local brains stay out of this run (storm-proof but rougher).
        _jobs = [(n, fn, a) for n, fn, a in _jobs
                 if n.startswith("gemini/")]
    if not _jobs:
        return None
    try:
        with _cf3.ThreadPoolExecutor(max_workers=len(_jobs)) as _ex:
            _futs = { _ex.submit(fn, *a): n for n, fn, a in _jobs }
            try:
                for _fut in _cf3.as_completed(_futs, timeout=budget):
                    _name = _futs.get(_fut, "?")
                    try:
                        # Same validation as every other tier: the digits
                        # in the source must survive into the translation.
                        # This lane used to skip it, so tier 1 could accept
                        # a script the lower tiers would rightly refuse.
                        out = _clean_tr(_fut.result(), len(clean), lang,
                                        src=clean)
                    except Exception as _eF:  # noqa: BLE001
                        note_quota(_name, _eF)
                        print(f"   Translation {_name}: "
                              f"{_eF.__class__.__name__} "
                              f"{str(_eF)[:240]}" + _retry_hint(_eF))
                        continue
                    if out:
                        print(f"   Translation {_name}: accepted.")
                        tr_cache_put(clean, lang, out)
                        return out
                    print(f"   Translation {_name}: answer refused "
                          f"by the validator.")
            except Exception as _eT:  # noqa: BLE001
                print(f"   Translation race ended after {budget}s: "
                      f"{_eT.__class__.__name__} {str(_eT)[:80]}")
    except Exception as _eX:  # noqa: BLE001
        print(f"   Translation race could not start: "
              f"{_eX.__class__.__name__} {str(_eX)[:80]}")
    # measured 2026-11-03: this block burned four doomed probes of 4.1s each
    # when Ollama is not installed at all — a retired brain skips it whole.
    # 2026-11-06: it also ignored the owner's AR_GEMINI_ONLY decree. The
    # race above honours it and the redraw ladder did not, so a release-grade
    # Arabic edition that was told to wait for Gemini went and asked the
    # laptop anyway — four times, 179.8s, every answer then thrown away by
    # the line-count validator (measured inside the test suite itself).
    if (lang or "").lower() == "ar" and not _ollama_down() \
            and not _gemini_only():
        # Diacritics redraws: local Ollama emits valid structure with
        # thin tashkeel (proven 10/16: 3 marks on 8 lines vs bar 5).
        # Four hotter redraws, validated identically. Validation is a
        # dice roll per draw (proven: same prompt VALID once, NONE
        # next) — coverage beats luck. Local = free, bounded (~8 min
        # worst case), receipted. Storm-proof by construction.
        try:
            import requests as _rqR
            _modelR = _ollama_best()
            _hostR = (os.getenv("OLLAMA_HOST", "") or
                      "http://localhost:11434").strip()
            for _temp in (0.3, 0.5, 0.8, 1.0):
                if _ollama_down():
                    break
                try:
                    _rr = _rqR.post(_hostR + "/api/chat", json=_brain_body({
                        "model": _modelR, "stream": False,
                        "options": {"temperature": _temp,
                                    "num_predict": 600},
                        "messages": [{"role": "user",
                                      "content": prompt}]},
                        _tr_schema(len(clean))), timeout=150)
                    if _rr.status_code == 200:
                        _out = _clean_tr(_brain_text(_rr.json()),
                                         len(clean), lang, src=clean)
                        if _out:
                            print(f"   Translation ar redraw "
                                  f"(temp {_temp}): VALID.")
                            try:
                                tr_cache_put(clean, lang, _out)
                            except Exception:  # noqa: BLE001
                                pass  # cache bonus; the win is _out
                            return _out
                        print(f"   Translation ar redraw "
                              f"(temp {_temp}): invalid, next.")
                except Exception as _eR:  # noqa: BLE001
                    _note_ollama_down(_eR)
                    continue
        except Exception:  # noqa: BLE001
            pass
    return None


def translate_groq_twopass(texts, lang: str, each: int = 25,
                           wall: int = 600):
    """Last-tier translation: plain pass (no tashkeel demand) then a
    diacritics pass in 3-line chunks. Both halves of the old shape were
    measured broken on 2026-11-03 (GoDaddy edition):
      * max_tokens=600 starves a reasoning model — gpt-oss spends the
        budget on thinking tokens and hands back content='' or a truncated
        tail (9-line script returned 5 lines at 600, all 9 from 1200 up);
      * one diacritics demand over the WHOLE script returns empty at every
        budget tried (600/1200/2000/3000/6000), while 3-line chunks return
        dense tashkeel and needed at most one retry each.
    Same _clean_tr validation as every other lane: unvalidated output never
    returns, and a chunk that refuses to mark each line fails the whole tier.
    The second pass may add ambiguity-clearing marks only; it cannot rewrite
    the Egyptian words. Bounded by `wall` seconds of API time total (a chunk
    that must sleep a vendor window does NOT burn this wall — measured
    2026-11-04: the windows Groq named were 195s and 451s against a 300s
    tier, so the sleep ate the budget and the last two chunks died of
    starvation, not rate limits). Two-tier never raises: None on any
    failure."""
    import os as _osT
    import re as _reT
    import time as _tT
    clean = [(t or "").strip() for t in (texts or [])]
    if not clean or lang not in LANG_NAMES:
        return None
    if lang != "ar":
        return None  # proven lane is Arabic-only; other lanes unproven
    if not (_osT.getenv("GROQ_API_KEY", "").strip()):
        return None
    _hit2 = tr_cache_get(clean, lang)
    if _hit2:
        return _hit2
    _n = len(clean)

    def _unnum(_s):
        _o = []
        for _l in (_s or "").split("\n"):
            _l = _l.strip()
            if _l:
                _o.append(_reT.sub(r"^[\d]+[.)\-:]+\s*", "", _l).strip())
        return _o

    def _mk(_s):
        return sum(1 for c in (_s or "") if "\u064b" <= c <= "\u0652")

    try:
        from groq import Groq as _Gr2
        _client = _Gr2()
        # Groq's free-tier day pool is PER MODEL, and this tier used to know
        # only one name. Measured 2026-11-04 04:47: gpt-oss-120b had 479 of
        # its 200,000 daily tokens left ("tokens per day (TPD): Limit 200000,
        # Used 199521") while, on the same key and in the same minute,
        # openai/gpt-oss-20b answered the full 8-line Arabic and allam-2-7b
        # answered it for a third of the tokens. So "Groq is spent" was never
        # about Groq — it was about one model's pool, and the edition died
        # standing next to two live doors. `GROQ_MODEL` still leads when the
        # owner sets it; the rest of the list is the key's own Arabic shelf.
        _cands = []
        for _cm in [((_osT.getenv("GROQ_MODEL", "") or "").strip() or
                    "openai/gpt-oss-120b"),
                    "openai/gpt-oss-20b", "allam-2-7b"]:
            if _cm and _cm not in _cands:
                _cands.append(_cm)
        _ci = [0]
        _model = _cands[0]
        _dead = _tT.time() + max(30, int(wall))

        def _ask(_prompt, _mt, _temp, _tag):
            # A vendor window is WAITING, not working: the sleep gives its own
            # seconds back to this tier's clock, so a 3-minute rate limit
            # cannot spend the 10 minutes of API time the chunks still need.
            nonlocal _dead, _model
            if _tT.time() > _dead:
                print(f"   Translation Groq {lang}: out of time, "
                      f"stopping at {_tag}.")
                return ""
            if brain_spent(_model):
                # Do not knock on a closed door. Measured 2026-11-04 (Arabic
                # ship attempt #3): the chunk ladder kept asking Groq through
                # its windows, and every knock on a rate-limited model writes
                # a fresh hour into the vendor cage — the run re-armed its own
                # freeze and the next brain inherited a longer lock than the
                # one it found.
                print(f"   Translation Groq {lang}: {_model} is spent, "
                      f"stopping at {_tag} instead of re-arming the cage.")
                return ""
            try:
                _r = _client.chat.completions.create(
                    model=_model,
                    messages=[{"role": "user", "content": _prompt}],
                    temperature=_temp, max_tokens=_mt, timeout=each)
                note_call(f"groq/{_model}", "translate", resp=_r)
                return ((_r.choices[0].message.content) or "").strip()
            except Exception as _eA:  # noqa: BLE001
                note_call(f"groq/{_model}", "translate", err=_eA)
                _cls = _eA.__class__.__name__
                # Bank the MODEL that refused, not "groq/ar". A refusal here
                # is a fact about one model's rolling day pool; banking it
                # under a lane name made `_vendor_of` read the entry as the
                # whole Groq account, which is how a filled gpt-oss-120b used
                # to write off every other Groq model — and the next tier —
                # for the rest of the day.
                note_quota(_model, _eA)
                print(f"   Translation Groq {lang}: {_cls} at {_tag} "
                      f"({str(_eA)[:90]})." + _retry_hint(_eA))
                # A rate limit answers in milliseconds, so the sleep has to
                # be the window the VENDOR named — and it has to be counted
                # as waiting, not working. Measured 2026-11-04 (attempt #3):
                # Groq said "answers again in 3m15s" and "7m31s" and this
                # code slept at most 60s, retried into the same closed door,
                # and dropped a tier that was ONE WAIT from finishing; three
                # nights of Arabic failures all died on that 60s cap.
                if "RateLimit" in _cls or "429" in str(_eA):
                    if (_day_pool_gone(_eA)
                            and _ci[0] + 1 < len(_cands)):
                        # The day is gone for THIS model, not for the key.
                        # Waiting ten rolling minutes for a 479-token sliver
                        # is how three Arabic editions died; the next model
                        # on the same key answers now.
                        _was = _model
                        _ci[0] += 1
                        _model = _cands[_ci[0]]
                        _dead = _tT.time() + max(30, int(wall))
                        print(f"   Translation Groq {lang}: {_was} has no "
                              "tokens left in its day pool — moving to "
                              f"{_model} on the same key (every model "
                              "carries its own daily ceiling) with a "
                              "fresh clock.")
                        return ""
                    _want = _retry_secs(_eA) + 3
                    _left = _dead - _tT.time()
                    if (0 < _want <= BRAIN_WAIT_CAP_SEC
                            and can_wait_out(_want)):
                        _brain_sleep(_want, f"groq's own window at {_tag}")
                        _dead += _want
                    elif _left > 2:
                        # No room in this run's sleep budget for the window
                        # the vendor named: say so and stop the tier, so the
                        # next brain gets a fresh clock instead of a run that
                        # sleeps its way past the stage budget.
                        print(f"   Translation Groq {lang}: window is "
                              f"{_want:.0f}s and this run's sleep budget is "
                              f"spent — leaving it for the next brain.")
                        _dead = _tT.time()
                    else:
                        _brain_sleep(6, f"backoff at {_tag}")
                return ""

        # Budget scales with the script: reasoning overhead is fixed, the
        # answer grows line by line, and a starved call returns empty.
        _p1 = ("Translate each line to natural, idiomatic " +
               LANG_NAMES[lang] + " — the way a native creator speaks, " +
               "NOT word-for-word. " +
               ("Register: " + _arabic_register() + " -- use the spoken "
                "grammar (عايز, ده, اللي, مش, بـ imperfect, هـ future), "
                "never the newspaper one. " if lang == "ar" else "") +
               "Keep EXACTLY " + str(_n) +
               " lines in the SAME order, one per input line. Every " +
               "number stays a number. No numbering, no quotes, no " +
               "explanations.\n" +
               "\n".join("%d. %s" % (i + 1, t)
                         for i, t in enumerate(clean)))
        _lines1 = []
        for _try in (1, 2):
            _plain = _ask(_p1, min(4000, max(1200, 200 * _n)) * _try,
                          0.3, "pass 1")
            _lines1 = _unnum(_plain)
            if len(_lines1) == _n:
                break
            print(f"   Translation Groq {lang}: plain pass returned "
                  f"{len(_lines1)} of {_n} lines, retrying wider.")
        if len(_lines1) != _n:
            return None
        _out = []
        for _i in range(0, _n, 3):
            _ch = _lines1[_i:_i + 3]
            _p2 = _arabic_vowel_prompt(_ch)
            _done = None
            for _t2 in range(3):
                _d = _ask(_p2, min(2400, 700 + 300 * len(_ch)),
                          0.1 + 0.2 * _t2, "tashkeel")
                _g = _unnum(_d)
                if (len(_g) == len(_ch) and _mk(_d) >= len(_ch)
                        and all(any("\u064b" <= c <= "\u0652" for c in ln)
                                for ln in _g)
                        and _arabic_words_unchanged(_ch, _g)):
                    _done = _g
                    break
            if _done is None:
                print(f"   Translation Groq {lang}: chunk at line {_i + 1} "
                      "did not return unchanged words with a mark on every "
                      "line — dropping the tier.")
                return None
            if _t2:
                print(f"   Translation Groq {lang}: line {_i + 1} chunk "
                      f"needed {_t2 + 1} tries to vocalize.")
            _out.extend(_done)
        _win = _clean_tr("\n".join(_out), _n, lang, src=clean,
                         require_line_marks=True)
        if _win:
            tr_cache_put(clean, lang, _win)
        return _win
    except Exception:  # noqa: BLE001
        return None


def translate_gemini_twopass(texts, lang: str, wall: int = 300,
                             each: int = 75):
    """Arabic rescue when every Groq-shaped lane is dead: one plain call and
    one diacritics call on Gemini, no chunk ladder.

    Measured 2026-11-04 (Arabic ship attempt #2): the tashkeel pass lived
    ONLY inside translate_groq_twopass, so three Groq 429s inside one minute
    dropped the whole edition while a healthy Gemini sat in the cage next
    door — a foreign video rode on one vendor's rate window. The faster tiers
    were no help either: they throw away a perfectly good bare translation
    because it has no vowels, which is precisely the thing a second call can
    add. So this tier keeps the bare half (need_vowels=False is legal only
    here, on the way to the vocalizer) and pays for the marks once.

    The output still clears the FULL Arabic bar (vowels included) before it
    leaves, so nothing flatter than the gate allows can ship through this
    door either. Gemini gets the whole script in one call because the
    empty-answer disease this tier exists to dodge is a Groq-thinking-model
    disease, not a Gemini one. Never raises: None on any failure."""
    import concurrent.futures as _cfT5
    import time as _tT5
    clean = [(t or "").strip() for t in (texts or [])]
    if not clean or lang not in LANG_NAMES or lang != "ar":
        return None
    if not available():
        # Silent abstain is how a whole edition vanished with no paper: the
        # owner read "translation is down" and had no idea which door had been
        # tried (measured 2026-11-04, Arabic attempt #3 — tier five returned
        # None without one word because no Gemini key was answering).
        print(f"   Translation Gemini {lang}: no Gemini key linked, "
              "tier skipped.")
        return None
    _hit5 = tr_cache_get(clean, lang)
    if _hit5:
        return _hit5
    _n = len(clean)
    _dead5 = _tT5.time() + max(30, int(wall))

    def _ask5(model: str, prompt: str, maxtok: int):
        """One Gemini call, capped, receipted. Raises so the caller can
        note the quota and move to the next alias."""
        def _one5():
            from google import genai as _g5
            _cl = _g5.Client(api_key=api_key())
            _ch = _cl.chats.create(model=model, config={
                "temperature": 0.1, "max_output_tokens": maxtok})
            _r = _ch.send_message(prompt)
            note_call(f"gemini/{model}", "translate", resp=_r)
            return _r.text or ""

        _ex5 = _cfT5.ThreadPoolExecutor(max_workers=1)
        try:
            _left = _dead5 - _tT5.time()
            return _ex5.submit(_one5).result(
                timeout=max(10, min(int(each), int(_left))))
        finally:
            # wait=False: the ceiling exists to stop waiting on a call that
            # stopped answering; blocking on shutdown would undo it.
            _ex5.shutdown(wait=False, cancel_futures=True)

    def _unnum5(_s):
        import re as _re5
        _o = []
        for _l in (_s or "").split("\n"):
            _l = _l.strip()
            if _l:
                _o.append(_re5.sub(r"^[\d]+[.)\-:]+\s*", "", _l).strip())
        return _o

    try:
        _skipped = 0
        for _m5 in MODELS:
            if brain_spent(_m5) or _tT5.time() > _dead5:
                _skipped += 1
                continue
            try:
                _raw1 = _ask5(_m5, _tr_prompt(clean, LANG_NAMES[lang]),
                              min(8192, max(2000, 700 * _n)))
            except Exception as _e1:  # noqa: BLE001
                note_quota(_m5, _e1)
                print(f"   Translation Gemini {lang}: {_m5} "
                      f"{_e1.__class__.__name__} {str(_e1)[:80]}"
                      + _retry_hint(_e1))
                continue
            # Bare Arabic is allowed HERE ONLY, as input to the vocalizer.
            _bare5 = _clean_tr(_raw1, _n, lang, src=clean,
                               need_vowels=False)
            if not _bare5:
                print(f"   Translation Gemini {lang}: {_m5} plain answer "
                      "refused by the validator.")
                continue
            try:
                _raw2 = _ask5(
                    _m5,
                    _arabic_vowel_prompt(_bare5),
                    min(8192, max(2400, 900 * _n)))
            except Exception as _e2:  # noqa: BLE001
                note_quota(_m5, _e2)
                print(f"   Translation Gemini {lang}: {_m5} "
                      f"{_e2.__class__.__name__} at tashkeel "
                      f"{str(_e2)[:80]}" + _retry_hint(_e2))
                continue
            # Mark presence is only a text check, never pronunciation proof.
            _win5 = _clean_tr(_raw2, _n, lang, src=clean,
                              require_line_marks=True)
            if _win5 and _arabic_words_unchanged(_bare5, _win5):
                tr_cache_put(clean, lang, _win5)
                print(f"   Translation Gemini {lang}: {_m5} two-pass "
                      "accepted.")
                return _win5
            print(f"   Translation Gemini {lang}: {_m5} vocalized answer "
                  "refused by the validator.")
        if _skipped:
            print(f"   Translation Gemini {lang}: {_skipped} alias(es) "
                  "banked for the day or caged — knocks saved, nothing "
                  "asked.")
        return None
    except Exception:  # noqa: BLE001
        return None


def translate_lines(texts, lang: str, timeout: int = 20):
    """Translate short caption lines to es/hi/ar, count+order preserved.
    Patient sequential version for full renders (generous per-brain
    timeouts). Previews use translate_fast instead. None when all
    brains are down (caller falls back to an English voice — never
    accent-reads). Never raises."""
    import concurrent.futures as _cf2
    clean = [(t or "").strip() for t in (texts or [])]
    if not clean or lang not in LANG_NAMES:
        return None
    prompt = _tr_prompt(clean, LANG_NAMES[lang])
    if not prompt:
        return None

    def _gemini_once(model: str):
        from google import genai as _genai
        client = _genai.Client(api_key=api_key())
        _cfg = {"temperature": 0.3,
                "max_output_tokens": min(8192, max(2000, 600 * len(clean)))}
        # A thinking model spends part of the SAME ceiling on its hidden
        # reasoning. Left at 1200, an 8-line Arabic translation came back
        # cut off at line 4 with the rest still inside the model's head,
        # and one earlier reply arrived as an English essay about the
        # prompt (proven 2026-11-03, gemini-3.5-flash). Ask for low
        # thinking; if this SDK build has no such knob, the bigger ceiling
        # still carries the answer.
        try:
            _chat = client.chats.create(
                model=model,
                config={**_cfg,
                        "thinking_config": {"thinking_level": "low"}})
            _r = _chat.send_message(prompt)
            note_call(f"gemini/{model}", "translate", resp=_r)
            return _r.text or ""
        except Exception as _eK:  # noqa: BLE001
            _msg = str(_eK).lower()
            if "thinking" not in _msg and "config" not in _msg:
                note_call(f"gemini/{model}", "translate", err=_eK)
                raise
            _chat = client.chats.create(model=model, config=_cfg)
            _r = _chat.send_message(prompt)
            note_call(f"gemini/{model}", "translate", resp=_r)
            return _r.text or ""

    def _groq():
        import os as _os2
        from groq import Groq as _Grog2
        client = _Grog2()
        _gm = _os2.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        try:
            resp = client.chat.completions.create(
                model=_gm,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=min(4000, max(1200, 200 * len(clean))),
                timeout=timeout)
        except Exception as _eT:  # noqa: BLE001
            note_call(f"groq/{_gm}", "translate", err=_eT)
            raise
        note_call(f"groq/{_gm}", "translate", resp=resp)
        return resp.choices[0].message.content or ""

    if available():
        for _m in MODELS:
            try:
                with _cf2.ThreadPoolExecutor(max_workers=1) as _ex:
                    out = _clean_tr(_ex.submit(_gemini_once, _m).result(
                        timeout=timeout), len(clean), lang, src=clean)
                if out:
                    return out
            except Exception:  # noqa: BLE001
                continue
    if _gemini_only():
        return None  # owner waits out the storm; caller aborts loudly
    try:
        import os as _os3
        if (_os3.getenv("GROQ_API_KEY", "").strip()):
            with _cf2.ThreadPoolExecutor(max_workers=1) as _ex:
                out = _clean_tr(_ex.submit(_groq).result(
                    timeout=timeout + 5), len(clean), lang, src=clean)
            if out:
                return out
    except Exception:  # noqa: BLE001
        pass
    # Storm-proof third brain: local Ollama (free, zero keys, zero rate
    # limits). qwen2.5:7b when installed, else the small default.
    # Skipped under AR_GEMINI_ONLY. Never raises.
    if _gemini_only():
        return None
    if not _ollama_down():
        try:
            import os as _os4
            import requests as _rq2
            _model = _ollama_best()
            _host = (_os4.getenv("OLLAMA_HOST", "") or
                     "http://localhost:11434").strip()
            if not _ollama_down():
                _r = _rq2.post(_host + "/api/chat", json=_brain_body({
                    "model": _model, "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 600},
                    "messages": [{"role": "user",
                                  "content": prompt}]},
                    _tr_schema(len(clean))), timeout=60)
                if _r.status_code == 200:
                    out = _clean_tr(_brain_text(_r.json()),
                                    len(clean), lang, src=clean)
                    if out:
                        print(f"  Translation via local ollama/{_model}.")
                        return out
        except Exception as _eL:  # noqa: BLE001
            _note_ollama_down(_eL)
    # Chunked fallback: brains sometimes merge long lists (8 in, 3 out).
    # Halves recurse until each chunk validates — count guaranteed
    # structurally, never by hoping. Proven need: 8-line HI dub.
    if len(clean) > 2:
        try:
            _mid = len(clean) // 2
            _a = translate_lines(clean[:_mid], lang, timeout)
            _b = translate_lines(clean[_mid:], lang, timeout)
            if _a and _b and len(_a) + len(_b) == len(clean):
                print(f"  Translation chunked 2x{len(_a)}/{len(_b)} "
                      f"({lang}).")
                return _a + _b
        except Exception:  # noqa: BLE001
            pass
    return None


if __name__ == "__main__":
    print("gemini key present:", available())
