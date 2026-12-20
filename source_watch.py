"""Watch the video that earned the views before writing one word about it.

The owner's question on 2026-12-17 was not a feature request, it was an
audit: "Can't Jojo get the source that is getting millions of views and learn
it, understand the context, and use that to generate the video about that
source video, instead of getting the title of something that the machine didn't
even watch, didn't even understand the context of, and didn't know why it went
viral?"

It was true, and the cause was one field. `niche_views` asks the YouTube Data
API for viral videos, receives each item's id, and -- until tonight -- dropped
that id while building the row. Every lane downstream therefore held a title
string and a view count and nothing that could be opened. The proof was the
shift that ran at 00:06: the pick was "best mechanic seriously, 23.3M views",
and the finished script's only citation was an article about how to find a
trustworthy mechanic. The machine cited the internet about a video it never
saw.

This is the missing stage. It downloads the source under a reference-study
rights record, transcribes it offline, measures how the thing is actually cut,
and writes a dossier of what it learned: the hook as spoken, where the open
question lands, how often the picture changes, how fast the person talks, where
the payoff arrives, and which seconds are worth clipping. The dossier is text
and numbers. It is not a licence: clip_engine refuses to render an export from
a reference-study project, so a watched source cannot leak other people's
frames onto this channel by accident.

Offline contract: nothing in here raises into the spine. A source that cannot be
downloaded, decoded or transcribed returns `status: "unwatched"` with the real
reason, and the pick that follows is labelled with what the machine did not see.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
DOSSIER_DIR = BASE / "output" / "source_watch"

# A short's first seconds decide the watch; these windows are what the dossier
# measures rather than assumes.
HOOK_SECONDS = 3.0
QUESTION_WORDS = 12
_MAX_NOTE = 240

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
# A question counts when it is ASKED: a mark, or an interrogative that opens the
# sentence. Matching "which" anywhere read a relative clause ("nickers, which is
# a British term") as a planted question, and a bar the writer cannot satisfy is
# worse than no bar at all.
_INTERROGATIVE = re.compile(
    r"^\s*[\"']?(who|what|when|where|why|how|is|are|do|does|did|can|could|"
    r"should|would|will|have|has|was|were)\b", re.I)
_ANSWERISH = re.compile(r"\b(because|so that|it means|the reason|turns out|"
                        r"actually|here.s the|the trick|the fix|ends up)\b", re.I)
_NUMBERS = re.compile(r"\b\d[\d.,]*\s*(%|percent|x|k|m|b|hours?|minutes?|"
                      r"seconds?|days?|dollars?|\$)\b", re.I)

#: Headline furniture: words a title wears to hold a question together, or to
#: point at the shelf it sits on. None of them says what the film shows.
_PAIR_STOP = frozenset("""
about with that this these those your you yours from into have has had are were
what how why when which who could should would dont didnt isnt cant than then
them they their there here themself very really just also even only still
""".split())

#: Words that describe HOW a thing is, never WHICH thing it is -- the same class
#: that costs the footage lane a coding screen under a car line
#: (`storyboard_review._FLOAT_MODS`). Tonight it cost the source lane its watch:
#: "recycle Dana marking plastic ki small business ideas" was matched to
#: "Notebook Making in Small Industries | Low-Cost Business Idea" on
#: {small, business, ideas}, and all three are frame. Removing this class is what
#: separates a genuine one-word bridge ("Sunroof maintenance" <->
#: "Car Tricks and Clever Ideas for Easier Maintenance") from a genre collision.
_PAIR_DEGREE = frozenset("""
fast quick slow easy simple hard soft strong weak big small tiny huge great
long short hot cold warm cool new old fresh clean dirty cheap costly free full
empty best worst top real true fake first last next more most much many super
ultra wild crazy insane secret hidden basic daily weekly low high simple
""".split())

#: Category tails: words that name the SHELF a video sits on and can never be the
#: thing a film shows. Measured across the 88 topics on this machine's demand
#: shelf -- "business" 8%, "ideas" 3%, "tips"/"tricks"/"hacks" a row each -- they
#: are the reason a 5.4M-view plastic-recycling headline paired with a silent
#: notebook film: their only shared words were {business, ideas, small}.
#:
#: Deliberately absent: "facts", "money", "story", "animal". Those name real
#: subjects in this channel's lanes -- "INSANE CRAZY FACTS YOU DIDN'T KNOW" is a
#: fair source film for a facts topic -- so putting them here would blind the
#: lane. A shelf-derived document-frequency set (`shelf_for`) is what drops a word
#: that labels one particular shelf.
_FRAME_WORDS = frozenset("""
business businesses ideas idea tips trick tricks hack hacks side hustle videos
video shorts part tutorial tutorials advice guide guidebook full best top new
ways way things thing list ranking level basic pro
""".split())


def _stem(w: str) -> str:
    """Fold a plural to the shape a headline would use for it, naively.

    "ideas" answers "idea" and "animals" answers "animal"; nothing subtler is
    needed to decide whether two titles are about the same thing, and this lane
    must not import the render stack to find out.
    """
    w = str(w or "")
    return w[:-1] if len(w) > 4 and w.endswith("s") else w


def pair_tokens(text: str) -> set:
    """The words of a title that could name a subject, stemmed and lower-cased."""
    return {_stem(w) for w in re.findall(r"[a-z]{4,}", str(text or "").lower())
            if w not in _PAIR_STOP and w not in _PAIR_DEGREE}


def subject_bridge(topic: str, title: str, frames=()) -> list:
    """Words the topic and this title both name, after frames are taken out.

    `frames` is the shelf's own vocabulary -- tokens that appear in most of its
    titles, which therefore label the lane rather than the video. Measured on the
    six dossiers this machine has actually watched: four pairs are genuine, one
    (Ladybugs/Animals) bridges on {animal, fact}, and the false one -- a silent
    notebook-making film standing in for a plastic-recycling topic -- is left with
    nothing once {business: 5/5, ideas: 3/5} go as frames and {small} goes as a
    degree word. Empty means: this film is not about this subject.
    """
    _a, _b = pair_tokens(topic), pair_tokens(title)
    _skip = {_stem(str(f)) for f in (frames or ())} | {
        _stem(str(f)) for f in _FRAME_WORDS}
    return sorted((_a & _b) - _skip)


def _state_root() -> Path:
    """The same sandbox pointer every state-backed module honours.

    A probe with JOJO_STATE_DIR must not stamp dossiers into the live shelf, and
    a shipped run must not read a fixture left behind by a suite.
    """
    raw = str(os.getenv("JOJO_STATE_DIR", "") or "").strip()
    return Path(raw).resolve() if raw else BASE / "output"


def dossier_dir() -> Path:
    return _state_root() / "source_watch"


def vid_of(url_or_vid: str) -> str:
    s = str(url_or_vid or "").strip()
    if not s:
        return ""
    for key in ("v=", "vi=", "shorts/", "embed/", "reel/"):
        if key in s:
            tail = s.split(key, 1)[1]
            head = re.split(r"[&?/#]", tail, 1)[0]
            if head:
                return head[:120]
    return re.sub(r"[^A-Za-z0-9_-]", "", s)[:120]


def dossier_path(url_or_vid: str) -> Path:
    return dossier_dir() / (vid_of(url_or_vid) + ".json")


def load_dossier(url_or_vid: str) -> dict:
    p = dossier_path(url_or_vid)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def watched(url_or_vid: str) -> bool:
    d = load_dossier(url_or_vid)
    return bool(d) and d.get("status") == "watched"


def _finite(x, default=0.0):
    try:
        v = float(x)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def _sentences(segments):
    """Flatten transcript segments into timed sentences.

    Timing is kept with the words: a hook without a timestamp is a quote, not a
    measurement, and the point of this file is to measure the source.
    """
    out = []
    for seg in segments or []:
        if not isinstance(seg, dict):
            continue
        text = str(seg.get("text") or "").strip()
        start = _finite(seg.get("start", seg.get("from")), 0.0)
        end = _finite(seg.get("end", seg.get("to")), start)
        if not text:
            continue
        for piece in _SENT_SPLIT.split(text):
            piece = piece.strip()
            if piece:
                out.append({"text": piece, "start": start, "end": max(end, start)})
    return out


def _word_count(seg_list):
    n = 0
    for s in seg_list or []:
        if isinstance(s, dict):
            n += len(str(s.get("text") or "").split())
    return n


def measure_pace(project, signals):
    """Cuts per minute and the longest unbroken take, from measured scene cuts.

    Never a guess: a source with no scene-cut signal reports an empty pace, and
    the brief then says the pacing was not measured instead of inventing a
    rhythm for the script to copy.
    """
    duration = _finite(project.get("duration"), 0.0)
    cuts = []
    for item in (signals or {}).get("scene_cuts", []) or []:
        t = item.get("timestamp", item.get("time")) if isinstance(item, dict) else item
        v = _finite(t, -1.0)
        if v >= 0:
            cuts.append(v)
    cuts = sorted(set(cuts))
    if duration <= 0:
        return {"measured": False, "cuts": len(cuts), "cuts_per_minute": None,
                "longest_take_s": None, "note": "no duration"}
    if not cuts:
        # Zero detections is not proof of one continuous take: the scene
        # detector misses soft cuts on a 480p study copy. Saying "measured 0
        # cuts/min" would teach a script to hold one shot for the whole
        # runtime, which is the opposite of what shorts do.
        return {"measured": False, "cuts": 0, "cuts_per_minute": None,
                "longest_take_s": None,
                "note": "the scene detector found no cuts in "
                        f"{duration:.1f}s (soft cuts or one take)"}
    gaps = []
    marks = [0.0] + cuts + [duration]
    for a, b in zip(marks, marks[1:]):
        if b > a:
            gaps.append(b - a)
    return {"measured": True, "cuts": len(cuts),
            "cuts_per_minute": round(len(cuts) / (duration / 60.0), 1),
            "longest_take_s": round(max(gaps), 1) if gaps else round(duration, 1),
            "first_cut_s": round(min(cuts), 2) if cuts else None}


def read_structure(sentences, pace, duration):
    """What the source does, stated as things a script can be held to.

    Each rule is measured from this video. A lane that cannot see something says
    so in `unknown` rather than writing a platitude about good hooks.
    """
    rules, unknown = [], []
    if duration > 0:
        # Proven 2026-12-17: the top Auto pick was an 8-second wordless
        # compilation, and the machine answered it with a 45-second voiceover.
        # The runtime of the thing that earned the views is a fact about the
        # shape, and a script that ignores it is not copying the source.
        rules.append({
            "name": "source_runtime",
            "learned": f"The viral source runs {duration:.1f}s.",
            "bar": f"Keep this within {max(15.0, round(duration * 1.35)):.0f}s "
                   "unless a second beat is added; the proven shape is that "
                   "short for a reason.",
        })
    if not sentences:
        rules.append({
            "name": "no_speech_track",
            "learned": "The source carries no spoken words at all"
                       + (f" across {duration:.1f}s." if duration > 0 else "."),
            "bar": "Its hook is visual, not verbal: name what the eye is "
                   "already seeing in one line, then stop. Do not model a "
                   "long spoken essay on a wordless clip.",
        })
        if pace.get("measured"):
            rules.append({
                "name": "cut_rate",
                "learned": f"The picture changes {pace['cuts_per_minute']} times "
                           f"a minute; the longest take is {pace['longest_take_s']}s.",
                "bar": f"Never hold one shot past {max(2.0, float(pace['longest_take_s']) or 2.0):.0f}s.",
            })
        return {"rules": rules,
                "unknown": [str(pace.get("note") or "cut rhythm was not measured")]
                           + ([] if pace.get("measured") else
                              ["no transcript exists to read a hook from"])}
    first = sentences[0]
    spoken_by = round(first["end"], 2)
    hook_words = first["text"].split()
    rules.append({
        "name": "hook_lands_early",
        "learned": f"The source's first sentence finishes at {spoken_by}s "
                   f"({len(hook_words)} words).",
        "bar": f"Say the whole hook inside {max(HOOK_SECONDS, spoken_by + 0.5):.1f}s.",
    })
    q = (next((s for s in sentences if s["text"].rstrip().endswith("?")), None)
         or next((s for s in sentences if _INTERROGATIVE.match(s["text"])), None))
    if q:
        rules.append({
            "name": "open_question_planted",
            "learned": f"It plants a question at {q['start']:.1f}s: "
                       f"{q['text'][:_MAX_NOTE]}",
            "bar": "Ask the audience something they cannot leave unanswered, "
                   "inside the same window.",
        })
    else:
        unknown.append("no open question (the hook is a statement)")
    answer = next((s for s in sentences if _ANSWERISH.search(s["text"])
                   or _NUMBERS.search(s["text"])), None)
    if answer and duration:
        rules.append({
            "name": "payoff_position",
            "learned": f"It pays at {answer['start']:.1f}s of {duration:.0f}s "
                       f"({answer['start'] / max(duration, 0.1) * 100:.0f}% in): "
                       f"{answer['text'][:_MAX_NOTE]}",
            "bar": "Put the real answer at the same share of the runtime, not "
                   "saved for the end.",
        })
    last = sentences[-1]
    rules.append({
        "name": "ending_move",
        "learned": f"It closes on: {last['text'][:_MAX_NOTE]}",
        "bar": "End on a line that gives the viewer something to do or say, "
               "never on a summary.",
    })
    if pace.get("measured"):
        rules.append({
            "name": "cut_rate",
            "learned": f"The picture changes {pace['cuts_per_minute']} times a "
                       f"minute; the longest take is {pace['longest_take_s']}s.",
            "bar": f"Never hold one shot past {max(2.0, float(pace['longest_take_s']) or 2.0):.0f}s.",
        })
    else:
        unknown.append("cut rhythm was not measured")
    words = sum(len(s["text"].split()) for s in sentences)
    if duration > 0:
        rules.append({
            "name": "speech_rate",
            "learned": f"It speaks {words / (duration / 60.0):.0f} words a minute "
                       f"for {duration:.0f}s.",
            "bar": f"Write about {words} words, not more, for this runtime.",
        })
    return {"rules": rules, "unknown": unknown,
            "hook_seconds": spoken_by, "hook_words": hook_words[:12],
            "question": (q or {}).get("text", ""),
            "payoff": (answer or {}).get("text", ""),
            "words": words}


def _transcript_lines(sentences, limit=40):
    return [{"start": round(s["start"], 2), "end": round(s["end"], 2),
             "text": s["text"][:_MAX_NOTE]} for s in sentences[:limit]]


def _clip_windows(candidates, limit=5):
    rows = []
    for c in candidates or []:
        if not isinstance(c, dict):
            continue
        st, en = _finite(c.get("start"), -1), _finite(c.get("end"), -1)
        if st < 0 or en <= st:
            continue
        why = str(c.get("reason") or "")
        head = str(c.get("title") or "").strip()
        rows.append({"start": round(st, 2), "end": round(en, 2),
                     "seconds": round(en - st, 1),
                     "spoken_open": head[:_MAX_NOTE],
                     "priority": _finite(c.get("priority_score"), 0.0),
                     "why": (why[:_MAX_NOTE] if why else
                             str(c.get("label") or c.get("score") or ""))})
    return rows[:limit]


def brief_for_script(url_or_vid: str, limit_rules=6) -> str:
    """The dossier as the writing lane can consume it: a short, factual brief.

    Returns "" when nothing was watched. The caller must then say the video was
    written without watching a source -- it must not stay silent about it.
    """
    d = load_dossier(url_or_vid)
    if not d or d.get("status") != "watched":
        return ""
    _v = _finite(d.get("views"), 0)
    lines = [f"SOURCE WATCHED: {d.get('url', '')} "
             f"({d.get('source_title', '')[:90]}, "
             f"{(f'{int(_v):,} views' if _v else 'views not read')}, "
             f"{_finite(d.get('duration')):.0f}s, "
             + ("no spoken words" if d.get("speech") is False
                else f"{d.get('words', 0)} words spoken") + ")"]
    if str(d.get("pairing") or "") == "neighbour":
        # The writer's one chance to know it is reading a stranger's rhythm.
        lines.append("- THIS SOURCE IS NOT A FILM ABOUT THE TOPIC: it shares no "
                     "subject word with it. Copy its pacing only; invent nothing "
                     "about its subject and do not name it in the script.")
    for r in (d.get("structure", {}).get("rules") or [])[:limit_rules]:
        lines.append(f"- {r['learned']} => {r['bar']}")
    for u in (d.get("structure", {}).get("unknown") or [])[:2]:
        lines.append(f"- not measured: {u}")
    lines.append("- COPY THE SHAPE ONLY: never reuse this channel's footage, "
                 "voice or sentences; write new words over our own footage.")
    lines.append("- NEVER NARRATE THE SOURCE: its runtime, views, word count and "
                 "cut rhythm are measurements of the film we read, not facts for "
                 "the viewer. No line of the script describes any video.")
    return "\n".join(lines)


def watch(url_or_vid: str, *, topic: str = "", niche: str = "",
          model: str = "small", emit=None, timeout: int = 2400,
          source_meta: dict | None = None) -> dict:
    """Acquire, transcribe, measure and write one dossier. Never raises.

    `source_meta` is what the scout already knew (title, views, channel) so the
    dossier can be read back beside the claim that made us watch it.
    """
    url = str(url_or_vid or "").strip()
    vid = vid_of(url)
    started = time.time()
    out = {"status": "unwatched", "vid": vid, "url": url,
           "topic": str(topic or "")[:120], "niche": str(niche or "")[:40],
           "reason": "no source address was handed to the watch stage",
           "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if not vid:
        # Nothing to key a dossier by: answer the caller, write no file. An
        # "unknown.json" in the shelf reads later like a real source that
        # failed, which is a story the machine has no evidence for.
        return out
    meta = source_meta or {}
    out["source_title"] = str(meta.get("title") or "")[:200]
    out["views"] = meta.get("views")
    out["channel"] = str(meta.get("channel") or "")
    try:
        import clip_engine as CE
        import clip_signals as CS
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"clip lane unavailable: {exc.__class__.__name__}: {str(exc)[:120]}"
        return _save(out)

    def _emit(message, progress=None):
        if emit:
            try:
                emit(str(message)[:180], progress)
            except Exception:  # noqa: BLE001
                pass

    ctx = CE.Context(emit=_emit, timeout=timeout)
    try:
        note = (f"Reference study of {url} for topic '{topic or out['source_title']}'. "
                "Analysis only: the transcript and the edit rhythm are measured to "
                "learn why this video worked. No frame, clip or sentence of this "
                "source is published; clip_engine refuses to export a "
                "reference-study project.")
        CE.import_source({"source": url,
                          "rights": {"basis": "reference_study", "note": note}}, ctx)
        project = ctx.project or {}
        out["duration"] = _finite(project.get("duration"))
        out["width"] = project.get("width")
        out["height"] = project.get("height")
        out["fps"] = project.get("fps")
        out["has_audio"] = bool(project.get("has_audio"))
        out["source_sha256"] = str(project.get("id") or "")
        out["project_path"] = ctx.project_path
        if not out["has_audio"]:
            # No audio track is not a failure to watch. It is the finding: the
            # thing that earned millions of views says nothing, so the shape is
            # visual and a voiceover-first script would not be copying it.
            out["speech"] = False
            out["structure"] = read_structure([], {"measured": False,
                                                   "note": "no audio track"},
                                             out["duration"])
            out["status"] = "watched" if out["duration"] > 0 else "unwatched"
            out["reason"] = "" if out["duration"] > 0 else "the source could not be decoded"
            out["seconds_spent"] = round(time.time() - started, 1)
            return _save(out)
        CE.transcribe({"project_path": ctx.project_path, "model": model}, ctx)
        project = CE.load_project(ctx.project_path)
        segments = (project.get("transcript") or {}).get("segments") or []
        # A segment the model could not measure is dropped by the transcribe lane
        # instead of ending the watch. The dossier carries the count so a
        # transcript with holes reads as holes rather than as a quiet film.
        out["segments_unmeasured"] = int(
            (project.get("transcript") or {}).get("unmeasured_segments") or 0)
        sentences = _sentences(segments)
        out["words"] = _word_count(segments) or sum(
            len(s["text"].split()) for s in sentences)
        try:
            signals = CS.analyze(project, ctx) or {}
        except Exception as exc:  # noqa: BLE001
            signals = {}
            out["signals_error"] = f"{exc.__class__.__name__}: {str(exc)[:120]}"
        pace = measure_pace(project, signals)
        out["pace"] = pace
        out["structure"] = read_structure(sentences, pace, out["duration"])
        out["transcript"] = _transcript_lines(sentences)
        out["transcript_sha256"] = str(
            (project.get("transcript") or {}).get("sha256", ""))[:64]
        try:
            cands = CE.select_event_candidates(project, 3, 45, 8, signals=signals)
        except Exception:  # noqa: BLE001
            cands = []
        out["clip_windows"] = _clip_windows(cands)
        # "Watched" means the machine opened the source and measured it, which
        # includes learning that it says nothing. A wordless viral clip is a
        # finding about the shape, not a failure to transcribe; only a source we
        # could not decode counts as unwatched.
        out["speech"] = bool(sentences)
        out["status"] = "watched" if out["duration"] > 0 else "unwatched"
        out["reason"] = "" if out["duration"] > 0 else "transcription returned no speech and no measurable runtime"
        out["seconds_spent"] = round(time.time() - started, 1)
        return _save(out)
    except CE.Cancelled:
        out["reason"] = "the watch was stopped on purpose"
        return _save(out)
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"{exc.__class__.__name__}: {str(exc)[:180]}"
        out["seconds_spent"] = round(time.time() - started, 1)
        return _save(out)


def _save(dossier: dict) -> dict:
    try:
        d = dossier_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = d / (str(dossier.get("vid") or "unknown") + ".json")
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(dossier, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        pass  # A dossier that cannot be written still answers the caller honestly.
    return dossier


def shelf_for(topic: str, niche: str = "", limit=6, report: dict | None = None
              ) -> list:
    """The viral rows that actually speak this topic, best-matching first.

    The watch must follow the pick, not the biggest number on the shelf: the
    highest-view row in Auto was a 139M-view dent-restoration clip, and a script
    about mechanics learning from IT would copy the wrong shape. Word overlap
    ranks, views break ties.

    There used to be a tail on the end of this: when NO row shared a word with the
    topic, the function returned the shelf's biggest rows anyway, documented as
    "an exact-title miss still gets a watched source". That is the sentence that
    put a silent notebook-making film into the provenance of a plastic-recycling
    short at 03:37 on 2026-12-17 -- the shift printed "source watched", the
    dossier stored this topic next to an unrelated title, and the writer was
    handed the cut rhythm of a film about something else. A row that shares no
    subject word is not a near miss, it is a different video, so it is not
    returned. `report` says which of the two empty cases happened: a shelf with no
    addresses at all (a dark lane, which no further pick fixes) and a shelf that
    is full of films about other things (a bad pairing, which the next pick may
    well fix).
    """
    words = {w for w in str(topic or "").lower().split() if len(w) > 3}
    words -= {"with", "from", "that", "this", "your", "2026", "2025"}
    rows: list = []
    try:
        from niche_views import fetch_niche_views as _fv
        rows = _fv(niche or "") or []
    except Exception:  # noqa: BLE001
        rows = []
    _seen = len([r for r in rows if isinstance(r, dict)])
    rows = [r for r in rows if isinstance(r, dict) and (r.get("url")
                                                        or r.get("vid"))]
    # The shelf's own vocabulary: a word most of these titles carry labels the
    # lane, not the video, so it cannot be the thing that pairs a topic to a film.
    _df: dict = {}
    for r in rows:
        for _w in pair_tokens(r.get("title")):
            _df[_w] = _df.get(_w, 0) + 1
    _n = len(rows)
    # Only a thick shelf earns the right to define vocabulary. On a one-row shelf
    # every word in that row is "in 100% of rows", so the frame test alone refused
    # the honest 02:34 pairing -- the pick "Car Tricks and Clever Ideas" and the
    # Devanagari-titled sunroof clip that is genuinely about the same subject.
    # Three rows agreeing on a word is the smallest majority that means anything.
    _frames = ({w for w, c in _df.items() if c >= 3 and c / _n >= 0.6}
               if _n >= 4 else set())
    scored = []
    for r in rows:
        tw = set(str(r.get("title") or "").lower().split())
        overlap = len(words & tw)
        scored.append((-overlap, -_finite(r.get("views"), 0), r))
    scored.sort(key=lambda x: (x[0], x[1]))
    hits = [r for ov, _v, r in scored if ov < 0
            and subject_bridge(topic, r.get("title"), _frames)][:limit]
    if report is not None:
        try:
            report["rows_read"] = len(rows)
            report["rows_seen"] = _seen
            report["frames"] = sorted(_frames)
            report["bridged"] = len(hits)
        except Exception:  # noqa: BLE001
            pass
    return hits


def watch_for_pick(topic: str, niche: str = "", sources=None,
                   model: str = "small", emit=None, tries: int = 3,
                   timeout: int = 900) -> dict:
    """Watch the source behind a pick, falling back to its neighbours.

    One viral row is not one downloadable video: measured 2026-12-17, the top
    Auto pick "this is why mechanics are leaving the business" (12.6M views)
    refused the fetch outright -- YouTube blocks automated access on some
    videos -- while its neighbours downloaded fine. A lane that tries one URL
    and gives up reports "unwatched" for a topic it could have learned from, so
    the scout's ranked neighbours are tried in order and every failure is kept.

    `sources` is the shelf the scout already ranked ([{vid,url,title,views}...]);
    when it is empty the niche's own viral shelf is refetched (7-day cache, no
    new quota on a warm shelf). Returns the dossier of the first source that was
    actually watched, or the last failure, always with `tried`.
    """
    rows = [r for r in (sources or []) if isinstance(r, dict)
            and (r.get("url") or r.get("vid"))]
    # The caller's list arrives best-first with the pick's OWN video at the head
    # (`director.decide` puts the diet row's `src` there), so index 0 is the only
    # row that can be called the topic's own film. Counting every handed address
    # as "own" would let a ranked neighbour claim it.
    _own = ({str(rows[0].get("vid") or vid_of(rows[0].get("url") or ""))}
            if rows else set()) - {""}
    _rep: dict = {}
    if not rows:
        # The pick's own shelf, word-ranked: watching the biggest number in the
        # niche instead would teach this script the shape of an unrelated film.
        rows = shelf_for(topic, niche, limit=max(tries, 3), report=_rep)
    # The video the topic was read off leads the queue; neighbours only get their
    # turn after it refused the fetch. Sorting by views alone could bury it.
    rows = sorted(rows, key=lambda r: (
        0 if str(r.get("vid") or vid_of(r.get("url") or "")) in _own else 1,
        -_finite(r.get("views"), 0)))
    # The caller has to tell two failures apart: a viral row whose address the
    # fetch refused (try another pick — the pick was fine, the download was not)
    # and a shelf that carries no address at all (no pick will fix that, so a
    # shift that burns its three attempts hunting on a blind shelf ships nothing
    # and says nothing happened). Measured 2026-12-17: on a blind shelf the ship
    # shift spent every attempt on this lane and never woke the crew.
    tried, last = [], {}
    if not rows:
        if int(_rep.get("rows_read") or 0) > 0:
            # The third case, and the one that used to be a lie: the shelf is
            # full of addresses and every film on it is about something else.
            # That is a bad pairing, not a dark lane -- `candidates` stays
            # non-zero so the shift spends its next attempt on another pick.
            return {"status": "unwatched", "vid": "",
                    "topic": str(topic or "")[:120],
                    "candidates": int(_rep.get("rows_read") or 0),
                    "pairing": "none", "tried": [],
                    "reason": (f"none of the {int(_rep.get('rows_read') or 0)} "
                               f"videos on the '{niche or '?'}' shelf name this "
                               "subject"
                               + (f"; the words all of them carry were "
                                  f"{', '.join((_rep.get('frames') or [])[:4])}"
                                  if _rep.get("frames") else ""))}
        return {"status": "unwatched", "vid": "", "topic": str(topic or "")[:120],
                "candidates": 0, "tried": [],
                "reason": "no viral row for this niche had a video address"}
    for row in rows[:max(1, tries)]:
        url = str(row.get("url") or "") or ("https://www.youtube.com/watch?v="
                                            + str(row.get("vid") or ""))
        d = watch(url, topic=topic, niche=niche, model=model, emit=emit,
                  timeout=timeout, source_meta=row)
        tried.append({"vid": d.get("vid"), "status": d.get("status"),
                      "reason": str(d.get("reason") or "")[:140]})
        last = d
        if d.get("status") == "watched":
            _br = subject_bridge(topic, d.get("source_title") or "",
                                 _rep.get("frames") or ())
            # "own" is the film this headline was read off. "subject" is a
            # same-niche film that names the same thing. "neighbour" is a film
            # that shares no subject word with the topic, which the scout can
            # still hand this lane by address -- and which the log then says out
            # loud, because learning why THIS video went viral and copying a
            # stranger's cut rhythm are different jobs.
            #
            # "own" is not granted on the address alone. Measured 2026-12-17,
            # shift 8: the director's pointer put
            #   topic  "I just made the BIGGEST MISTAKE with my small business"
            #   source "Top 20 Best Small Business Ideas for Beginners in 2026"
            # at index 0, so the run printed "watched, the pick's own film" for a
            # pair the subject test calls unbridged once the lane labels
            # (business, ideas) are removed -- and the draft went on to cite that
            # stranger's subject ("covering startup plans"). An address proves
            # where a row was cut from, not what a film is about, so the claim
            # follows the subject test and an unbridged pointer is labelled for
            # what it is: a same-niche substitute whose pacing only is evidence.
            d["pairing"] = ("own" if (str(d.get("vid") or "") in _own and _br)
                            else ("subject" if _br else "neighbour"))
            d["bridge"] = _br[:6]
            d["tried"] = tried
            d["candidates"] = len(rows)
            return _save(d)
        if emit:
            try:
                emit(f"source {d.get('vid')} could not be watched; "
                     "trying the next viral row", None)
            except Exception:  # noqa: BLE001
                pass
    out = dict(last or {})
    out["tried"] = tried
    out["candidates"] = len(rows)
    out["topic"] = out.get("topic") or str(topic or "")[:120]
    if not out.get("vid"):
        # No dossier is written for a shelf that carried no address: the honest
        # record belongs to the pick, not to a file named "unknown".
        out["status"] = "unwatched"
        out["reason"] = out.get("reason") or "no viral row for this niche had a video address"
        return out
    return _save(out)


def as_excerpt(dossier: dict, limit_lines=8) -> str:
    """The dossier written as what it is: an excerpt of the source page.

    The research lane may only be quoted byte-for-byte, so the spoken lines are
    copied verbatim from the transcript rather than paraphrased. The measured
    numbers ride under their own labels -- never written as a sentence.

    Measured 2026-12-17 on ship shift 8, and this is the whole reason for the
    shape. This function used to open with "This YouTube short (<url>, 1,736,592
    views) runs 264.3 seconds and says, verbatim: ...". The writer is instructed
    to copy the excerpt it is given, and two consecutive picks aired line 1 as
    "This YouTube short runs 264.3 seconds covering startup plans." A measurement
    written as narration is a sentence the writer is rewarded for repeating, so
    the film's numbers are fields here: its shape is evidence, its runtime is not
    content for a viewer who is watching a different film.
    """
    if not dossier or dossier.get("status") != "watched":
        return ""
    rows = [str(t.get("text") or "").strip() for t in
            (dossier.get("transcript") or [])[:limit_lines]]
    spoken = [r for r in rows if r]
    dur = _finite(dossier.get("duration"))
    _v = _finite(dossier.get("views"), 0)
    fields = [f"url {dossier.get('url')}",
              (f"views {int(_v):,} views" if _v else "views not read"),
              f"runtime {dur:.1f} seconds"]
    pace = dossier.get("pace") or {}
    if pace.get("measured"):
        fields.append(f"picture {pace['cuts_per_minute']} cuts per minute, "
                      f"longest unbroken take {pace['longest_take_s']} seconds")
    else:
        fields.append(f"cut rhythm not measured: {pace.get('note', 'no signal')}")
    st = dossier.get("structure") or {}
    if st.get("hook_seconds") is not None:
        fields.append(f"opening line finishes at {st['hook_seconds']} seconds")
    if str(dossier.get("pairing") or "") == "neighbour":
        fields.append("PAIRING: this film shares no subject word with the topic "
                      "it was watched for; its pacing only is evidence here")
    head = ("[MEASUREMENTS OF THE SOURCE FILM -- a shape to copy, never words to "
            "speak] " + "; ".join(fields))
    if dossier.get("speech") is False or not spoken:
        head += " || SPOKEN WORDS: none in this film"
    else:
        head += (" || SPOKEN WORDS, verbatim and quotable (these are what the "
                 "film says about ITS subject, not what our script may say about "
                 "this film): " + " ".join(spoken)[:900])
    return head[:1800]


def set_active(url_or_vid: str, topic: str = "", niche: str = "") -> dict:
    """Record WHICH source this run watched, so the writing lane can find the
    dossier by pick instead of by hash. One file, overwritten each pick."""
    d = load_dossier(url_or_vid)
    try:
        p = _state_root() / ".active_source.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        body = {"vid": d.get("vid") or vid_of(url_or_vid),
                "url": d.get("url") or "", "topic": str(topic or d.get("topic") or ""),
                "niche": str(niche or d.get("niche") or ""),
                "status": d.get("status") or "unwatched",
                "reason": str(d.get("reason") or "")[:200],
                "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(body, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        pass
    return d


def active() -> dict:
    p = _state_root() / ".active_source.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def graft_into_research(research: dict, topic: str = "",
                        url_or_vid: str = "") -> dict:
    """Put the watched source into the evidence pack the writer must cite.

    Returns the same pack with one more excerpt whose URL is the video itself.
    Nothing is claimed here that the machine did not measure, and nothing is
    removed: a run that watched nothing, or watched a different topic's source,
    gets its research back untouched.
    """
    act = active()
    if not url_or_vid:
        if not act or act.get("status") != "watched":
            return research
        if topic and str(act.get("topic") or "").strip().lower() != \
                str(topic).strip().lower():
            return research  # a stale watch from an earlier pick never rides along
        url_or_vid = act.get("url") or act.get("vid") or ""
    d = load_dossier(url_or_vid)
    text = as_excerpt(d, limit_lines=(8 if d.get("speech") is not False else 2))
    url = str(d.get("url") or "").strip()
    if not text or not url:
        return research
    out = dict(research or {})
    facts = [f for f in (out.get("facts") or []) if isinstance(f, dict)
             and str(f.get("url") or "") != url]
    facts.insert(0, {"url": url, "text": text,
                     "origin": "watched source video",
                     "title": str(d.get("source_title") or "")[:120]})
    out["facts"] = facts
    out["source_watch"] = {"vid": d.get("vid"), "url": url,
                           "status": d.get("status"),
                           "pairing": d.get("pairing") or "",
                           "duration": d.get("duration"),
                           "speech": d.get("speech"),
                           "words": d.get("words"),
                           "pace": d.get("pace"),
                           "tried": d.get("tried") or []}
    return out


def summary_line(url_or_vid: str) -> str:
    """One honest sentence for a screen or a log: what the machine watched."""
    d = load_dossier(url_or_vid)
    if not d:
        return "no source was watched for this pick"
    if d.get("status") != "watched":
        return "the source could not be watched: " + str(
            d.get("reason") or "reason unknown")[:120]
    pace = d.get("pace") or {}
    bits = [f"{_finite(d.get('duration')):.0f}s",
            ("no spoken words" if d.get("speech") is False
             else f"{d.get('words', 0)} words spoken")]
    if pace.get("measured"):
        bits.append(f"{pace['cuts_per_minute']} cuts/min")
    for u in (d.get("structure") or {}).get("unknown", [])[:1]:
        bits.append("unmeasured: " + str(u)[:40])
    #: Which film this was, in the one line the shift prints. A watch that is not
    #: the pick's own source has to say so here or the log claims a thing the
    #: machine did not do.
    _how = {"own": "the film this topic came from",
            "subject": "a same-subject film, not this topic's own source",
            "neighbour": "SAME-NICHE SUBSTITUTE: shares no subject word with the "
                         "topic"}.get(str(d.get("pairing") or ""),
                                       "pairing unrecorded")
    return ("watched " + str(d.get("source_title") or d.get("vid"))[:60]
            + " — " + _how + " — " + ", ".join(bits))
