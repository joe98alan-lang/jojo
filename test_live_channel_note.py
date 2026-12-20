"""The laptop helper reads its own channel, live, before it writes.

Why this exists: the script prompt carried one number about this
channel -- "15 uploads, 0.72 vs 0.81" -- typed by hand in a rules block
and frozen there ever since. Every draft after October was steered by a
stat that could not move, while the ledger on disk (`outcomes.jsonl`)
gained uploads and the lesson ledger gained post-mortems the trained
student only sees when someone finds time to retrain it. These checks
prove the numbers in the prompt are computed from the files, not
remembered from the rules, and that an empty or missing ledger produces
no invented measurement.
"""
import json
import os
import statistics
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILS = []

ASK = ("how", "why", "what", "is", "can", "does", "should")


def check(name, ok, detail=""):
    print(f"  [{'ok' if ok else 'FAIL'}] {name}"
          + (f" -- {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


def row(title, hook, avg):
    return {"title": title, "views": 120,
            "retention": {"hook30": hook, "avg": avg, "n": 100}}


SMALL = [
    row("How to flip a sofa for cash", 0.90, 0.50),
    row("What airlines hide in seat fees", 0.60, 0.30),
    row("Why your first market stall fails when the painted sign is far "
        "too small to read", 0.90, 0.40),
    {"title": "a video the curve never reached", "views": 12,
     "retention": {}},
]

BIG = SMALL[:3] + [
    row("Nobody reads the terms page", 0.80, 0.60),
    row("The listing photo mistake", 0.70, 0.35),
    row("Printers are the quiet money sink in every shop on the block "
        "today", 0.50, 0.20),
    {"title": "no curve here at all", "views": 12, "retention": {}},
]

LESSONS = [
    {"agent": "crew", "lesson": "drafted slogans (teach 7/8, concrete 4/8)"},
    {"agent": "crew", "lesson": "drafted slogans (teach 3/8, concrete 1/8)"},
    {"agent": "QA", "lesson": "post-mortem: hook names no number, viewer "
                              "scrolls at 0:03"},
    {"agent": "crew", "lesson": "shipped 'Print on demand' with an income "
                                "claim ($3,200/month) and got parked"},
]


def _lesson_target():
    """Where the reader will actually look for the lesson ledger.

    script_ai._recent_lessons resolves JOJO_STATE_DIR FIRST and only falls back
    to `_BASE/output` (script_ai.py:275-279), so a fixture that writes beside
    `_BASE` is invisible to a sandboxed run. Measured 2026-12-15: under
    `python run_tests.py` that mismatch printed two reds for lessons the reader
    was never given, while on the unsandboxed owner box the same two checks went
    GREEN by reading the channel's real ledger instead of the fixture -- a test
    that passed for the wrong reason. Feed the path the code asks for, and prove
    the precedence below."""
    _env = (os.getenv("JOJO_STATE_DIR", "") or "").strip()
    if _env:
        return Path(_env) / ".agent_lessons.json"
    return None


def _forge(tmp, rows, lessons):
    d = Path(tmp) / "output" / ".forge"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "outcomes.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    (Path(tmp) / "output" / ".agent_lessons.json").write_text(
        json.dumps(lessons), encoding="utf-8")
    _sd = _lesson_target()
    if _sd is not None:
        _sd.parent.mkdir(parents=True, exist_ok=True)
        _sd.write_text(json.dumps(lessons), encoding="utf-8")
    return Path(tmp)


def _line_for(note, needle):
    for ln in note.splitlines():
        if needle in ln:
            return ln
    return "(no such line)"


def _curved(rows):
    return [r for r in rows if (r.get("retention") or {}).get("hook30")]


def main():
    import script_ai as sa

    print("--- the numbers in the prompt come from the files ---")
    real_base = sa._BASE
    tmp = tempfile.mkdtemp(prefix="livechannel")
    try:
        sa._BASE = _forge(tmp, SMALL, LESSONS)
        sa._live_channel_note._cache = None
        note = sa._live_channel_note()
        curved = _curved(SMALL)
        check("counts only the uploads with a real curve",
              f"{len(curved)} uploads with a real 0-30s curve" in note,
              _line_for(note, "uploads with a real"))
        want_h = f"{statistics.median([r['retention']['hook30'] for r in curved]):.2f}"
        want_a = f"{statistics.median([r['retention']['avg'] for r in curved]):.2f}"
        check("the medians are measured, not remembered",
              want_h in note and want_a in note,
              _line_for(note, "uploads with a real"))
        check("three videos is not enough to compare opener shapes",
              "Openers that ask" not in note and
              "55 characters" not in note, note)

        sa._BASE = _forge(tmp, BIG, LESSONS)
        sa._live_channel_note._cache = None
        note = sa._live_channel_note()
        curved = _curved(BIG)
        asks = [r["retention"]["hook30"] for r in curved
                if r["title"].split(" ")[0].lower() in ASK]
        others = [r["retention"]["hook30"] for r in curved
                  if r["title"].split(" ")[0].lower() not in ASK]
        short = [r["retention"]["hook30"] for r in curved
                 if len(r["title"]) <= 55]
        long = [r["retention"]["hook30"] for r in curved
                if len(r["title"]) > 55]
        check("a bigger ledger reports more uploads",
              f"{len(curved)} uploads with a real 0-30s curve" in note,
              _line_for(note, "uploads with a real"))
        check("the asking-vs-not comparison appears once there are two sides",
              f"hold {statistics.mean(asks):.2f} across {len(asks)} videos" in
              note and
              f"{statistics.mean(others):.2f} across {len(others)}" in note,
              _line_for(note, "Openers that ask"))
        check("and so does the length split",
              f"{statistics.mean(short):.2f} ({len(short)} videos)" in note and
              f"{statistics.mean(long):.2f} ({len(long)})" in note,
              _line_for(note, "Title/opener"))

        print("--- the lessons ride along, deduped and money-free ---")
        lesson_lines = [ln for ln in note.splitlines() if ln.startswith("* ")]
        check("the repeated lesson is told once",
              len([ln for ln in lesson_lines
                   if "drafted slogans" in ln]) == 1, str(lesson_lines))
        check("the newest lesson is in there",
              any("post-mortem" in ln for ln in lesson_lines),
              str(lesson_lines))
        check("no dollar figure is handed to a model banned from writing one",
              "$" not in note, note)

        # Planted, and only when the sandbox pointer is a different directory
        # than the fixture channel: make the two ledgers disagree and see which
        # one the note repeats. This is the precedence the two reds above were
        # really about, so it gets proven rather than assumed.
        _sd = _lesson_target()
        if _sd is not None and _sd != (sa._BASE / "output" / ".agent_lessons.json"):
            (sa._BASE / "output" / ".agent_lessons.json").write_text(
                json.dumps([{"agent": "QA",
                             "lesson": "the fixture-channel copy must lose"}]),
                encoding="utf-8")
            sa._live_channel_note._cache = None
            _ll2 = [ln for ln in sa._live_channel_note().splitlines()
                    if ln.startswith("* ")]
            check("planted: the state-dir ledger outranks the _BASE one",
                  any("post-mortem" in ln for ln in _ll2)
                  and not any("must lose" in ln for ln in _ll2), str(_ll2))

        print("--- it reaches the brain that writes the script ---")
        prompt = sa._prompt("print on demand margins", "money", [], [])
        check("the live block is pasted into the draft prompt",
              "MEASURES RIGHT NOW" in prompt)
        check("carrying the measured number, not the hand-typed one",
              f"{statistics.mean(asks):.2f}" in prompt, f"{len(prompt)} chars")
        # "Fits a small laptop model" measured rather than guessed, 2026-12-15:
        # `ollama ps` reports CONTEXT 4096 for qwen3:4b on Ollama 0.40.13 with
        # no OLLAMA_CONTEXT_LENGTH set, this prompt family costs ~4.0
        # chars/token (12,156 chars measured 3,008 prompt tokens), and the draft
        # lane asks 1,200 tokens of script back. The old `len(prompt) < 9000`
        # proxy could not describe what actually breaks, and it missed the real
        # production shape entirely: with 40 taken lines the ask measured
        # 12,156 chars, so the head of the rules was being evicted by Ollama
        # while the check still reported green. The check is the lane's own
        # arithmetic now.
        _np = 1200
        _ask = prompt + "\nRETURN ONLY JSON."
        _ctx = sa._local_ctx(len(_ask), _np)
        check("the prompt plus its answer fits the window the lane is given",
              sa._est_tokens(_ask) + _np + sa.LOCAL_CTX_MARGIN <= _ctx,
              f"{len(prompt)} chars -> {_ctx} of {sa.LOCAL_NUM_CTX_CEIL} max")
        check("and the lane states that window instead of taking the default",
              sa._brain_body({"model": "qwen3:4b",
                              "options": {"num_predict": _np},
                              "messages": [{"role": "user",
                                            "content": _ask}]})
              ["options"].get("num_ctx") == _ctx, f"num_ctx {_ctx}")
        check("planted: an ask the window cannot hold is caught, not hidden",
              sa._est_tokens("x" * 40000) + _np + sa.LOCAL_CTX_MARGIN
              > sa.LOCAL_NUM_CTX_CEIL
              and sa._local_ctx(40000, _np) == sa.LOCAL_NUM_CTX_CEIL,
              f"ceiling {sa.LOCAL_NUM_CTX_CEIL}")

        # PLANTED: an oversized ask must shed its memory before its rules.
        # Nothing else in this file would notice if the trim were deleted,
        # because the fixture prompt alone fits every window.
        _huge = [f"An earlier spoken line about margins, fees and returns "
                 f"number {i}" for i in range(400)]
        _titles = [f"Old Title Number {i}" for i in range(60)]
        _loose = sa._prompt("print on demand margins", "money", _huge,
                            _titles, max_chars=10 ** 9)
        _tight = sa._local_prompt_budget(_np, sa.LOCAL_NUM_CTX_DEFAULT)
        _shed = sa._prompt("print on demand margins", "money", _huge, _titles,
                           max_chars=_tight)
        check("planted: the trimmed ask is genuinely smaller",
              len(_shed) < len(_loose), f"{len(_loose)} -> {len(_shed)}")
        check("planted: it gives up the live note and the OLDEST lines first",
              "MEASURES RIGHT NOW" not in _shed
              and "returns number 0" not in _shed
              and "returns number 399" in _shed,
              f"{len(_shed)} chars, budget {_tight}")
        check("planted: and NEVER the numbered rules it drafts by",
              "Every line must teach something SPECIFIC" in _shed
              and "review approval" in _shed,
              "rules are the contract; the window grows instead")

        print("--- no ledger: say nothing, invent nothing ---")
        sa._BASE = _forge(tempfile.mkdtemp(prefix="nochannel"), [], [])
        sa._live_channel_note._cache = None
        check("an empty ledger is an empty note, not a crash",
              sa._live_channel_note() == "")
        prompt2 = sa._prompt("vending machine placement", "money", [], [])
        check("and the prompt carries no measurement at all",
              "MEASURES RIGHT NOW" not in prompt2)
        check("the frozen October baseline stays as the fallback",
              "0.72 vs 0.81" in prompt2)
    finally:
        sa._BASE = real_base
        sa._live_channel_note._cache = None

    print("--- the real channel, as it stands on disk ---")
    ledger = sa._BASE / "output" / ".forge" / "outcomes.jsonl"
    note = sa._live_channel_note()
    if not ledger.exists():
        # A buyer's fresh folder has uploaded nothing, so there is nothing
        # to measure. Demanding a number here would test the owner's
        # history instead of the shipped copy.
        print("  [skip] no upload ledger in this folder yet -- the first "
              "measured line appears by itself after the first upload")
    else:
        check("the shipped ledger is readable by the shipped code",
              "uploads with a real 0-30s curve" in note,
              note.splitlines()[0] if note else "(empty)")

    print()
    if FAILS:
        print(f"RESULT: {len(FAILS)} FAILING -> {FAILS}")
        sys.exit(1)
    print("RESULT: all green")
    sys.exit(0)


if __name__ == "__main__":
    main()
